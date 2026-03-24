"""
News Service — Tavily-backed market and stock news.

Primary source: Tavily Search API (topic=news).
Fallbacks: Google News RSS, then cached rows in Postgres.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Iterable
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import httpx

from db import get_cursor
from services.app_cache import get_cache, set_cache
from services.tavily import extract_source_from_url, tavily_search

MARKET_KEYWORDS = {
    "federal reserve": 5.0,
    "fed": 3.5,
    "interest rate": 4.0,
    "inflation": 4.0,
    "cpi": 3.5,
    "ppi": 2.5,
    "nonfarm payroll": 3.0,
    "treasury yield": 3.0,
    "earnings": 2.0,
    "guidance": 2.0,
    "tariff": 2.5,
    "sanctions": 2.5,
    "opec": 3.0,
    "crude": 2.0,
    "oil": 2.0,
    "geopolitical": 2.5,
    "middle east": 2.5,
    "china": 1.5,
    "recession": 2.5,
    "gdp": 1.5,
}

MARKET_QUERY = (
    "top stock market news today US equities Federal Reserve inflation rates "
    "Treasury yields earnings guidance oil geopolitics"
)

MARKET_NEWS_REFRESH_TZ = ZoneInfo("America/New_York")
MARKET_NEWS_DAILY_CUTOFF = time(13, 0)    # 1:00 PM ET
MARKET_NEWS_SUNDAY_CUTOFF = time(22, 0)   # 10:00 PM ET
MARKET_NEWS_CYCLE_CACHE_KEY = "market_news_refresh_cycle_v1"


def _strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    text = text.replace("&rsquo;", "'").replace("&lsquo;", "'")
    text = text.replace("&rdquo;", '"').replace("&ldquo;", '"')
    text = text.replace("&amp;", "&").replace("&nbsp;", " ")
    return text.strip()


def _normalize_published_at(value: str | None) -> str:
    if not value:
        return ""
    raw = str(value).strip()
    if not raw:
        return ""

    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
    except Exception:
        pass

    try:
        return parsedate_to_datetime(raw).astimezone(timezone.utc).isoformat()
    except Exception:
        return ""


def _article_from_tavily_result(result: dict, default_ticker: str) -> dict | None:
    title = (result.get("title") or "").strip()
    url = (result.get("url") or "").strip()
    if not title or not url:
        return None

    summary = _strip_html(result.get("content") or result.get("raw_content") or "")
    source = (
        (result.get("source") or "").strip()
        or (result.get("domain") or "").strip()
        or extract_source_from_url(url)
    )

    published_raw = (
        result.get("published_date")
        or result.get("publishedDate")
        or result.get("published_at")
        or result.get("date")
    )

    return {
        "ticker": default_ticker,
        "title": title,
        "summary": summary[:380],
        "source": source or "Web",
        "published_at": _normalize_published_at(published_raw),
        "url": url,
        "image": (result.get("image") or "").strip(),
        "_score": float(result.get("score") or 0.0),
    }


def _dedupe_articles(articles: Iterable[dict]) -> list[dict]:
    out: list[dict] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    for a in articles:
        url = (a.get("url") or "").strip()
        title_key = (a.get("title") or "").strip().lower()
        if not title_key:
            continue
        if (url and url in seen_urls) or title_key in seen_titles:
            continue
        out.append(a)
        if url:
            seen_urls.add(url)
        seen_titles.add(title_key)
    return out


def _market_impact_score(article: dict) -> float:
    text = f"{article.get('title', '')} {article.get('summary', '')}".lower()
    score = float(article.get("_score") or 0.0)

    for keyword, weight in MARKET_KEYWORDS.items():
        if keyword in text:
            score += weight

    published = article.get("published_at")
    if published:
        try:
            dt = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
            age_hours = max((datetime.now(timezone.utc) - dt).total_seconds() / 3600.0, 0.0)
            if age_hours <= 12:
                score += 4.0
            elif age_hours <= 24:
                score += 3.0
            elif age_hours <= 48:
                score += 2.0
            elif age_hours <= 72:
                score += 1.0
        except Exception:
            pass

    return score


def _fetch_google_market_rss(limit: int = 20) -> list[dict]:
    queries = [
        "stock market OR federal reserve OR inflation OR interest rates",
        "S&P 500 OR Nasdaq OR Dow OR treasury yields",
        "oil prices OR OPEC OR geopolitics markets",
    ]

    articles: list[dict] = []
    seen_urls: set[str] = set()

    for query in queries:
        if len(articles) >= limit:
            break
        url = (
            "https://news.google.com/rss/search?"
            f"q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
        )

        try:
            resp = httpx.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
        except Exception:
            continue

        for item in root.findall(".//item"):
            if len(articles) >= limit:
                break
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if not title or not link or link in seen_urls:
                continue

            description = _strip_html(item.findtext("description") or "")
            pub_date_raw = (item.findtext("pubDate") or "").strip()
            published_iso = _normalize_published_at(pub_date_raw)
            source = "Google News"
            source_el = item.find("source")
            if source_el is not None and source_el.text:
                source = source_el.text.strip() or source

            articles.append(
                {
                    "ticker": "MARKET",
                    "title": title,
                    "summary": description[:380],
                    "source": source,
                    "published_at": published_iso,
                    "url": link,
                    "image": "",
                }
            )
            seen_urls.add(link)

    return articles


def _infer_ticker(text: str, candidates: set[str]) -> str | None:
    upper_text = (text or "").upper()
    for t in candidates:
        if re.search(rf"\b{re.escape(t)}\b", upper_text):
            return t
    return None


def _previous_weekday(d: date) -> date:
    current = d
    while current.weekday() >= 5:  # Sat/Sun
        current = current - timedelta(days=1)
    return current


def _previous_trading_day(d: date) -> date:
    return _previous_weekday(d - timedelta(days=1))


def get_market_news_cycle_id(now_utc: datetime | None = None) -> str:
    """
    Cycle-based refresh id:
    - One refresh at/after 1:00 PM ET on US trading days (Mon-Fri)
    - One additional refresh on Sunday evening at/after 10:00 PM ET
    """
    now = now_utc or datetime.now(timezone.utc)
    now_et = now.astimezone(MARKET_NEWS_REFRESH_TZ)
    d = now_et.date()
    t = now_et.time()
    weekday = now_et.weekday()  # Mon=0 ... Sun=6

    if weekday == 6:  # Sunday
        if t >= MARKET_NEWS_SUNDAY_CUTOFF:
            return f"sunday-{d.isoformat()}"
        prev_trading = _previous_weekday(d - timedelta(days=1))
        return f"trading-day-{prev_trading.isoformat()}"

    if weekday == 5:  # Saturday
        prev_trading = _previous_weekday(d - timedelta(days=1))
        return f"trading-day-{prev_trading.isoformat()}"

    if t >= MARKET_NEWS_DAILY_CUTOFF:
        return f"trading-day-{d.isoformat()}"

    prev_trading = _previous_trading_day(d)
    return f"trading-day-{prev_trading.isoformat()}"


def _get_latest_cached_market_news(limit: int) -> list[dict]:
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT ticker, title, summary, source, published_at, url
            FROM news_events
            WHERE published_at > %s
            ORDER BY published_at DESC
            LIMIT %s
            """,
            (datetime.now() - timedelta(days=14), limit),
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows] if rows else []


def _get_cached_market_news(limit: int) -> list[dict]:
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT ticker, title, summary, source, published_at, url
            FROM news_events
            WHERE ticker = 'MARKET'
              AND (published_at IS NULL OR published_at > %s)
            ORDER BY published_at DESC NULLS LAST, id DESC
            LIMIT %s
            """,
            (datetime.now() - timedelta(days=30), limit),
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows] if rows else []


def get_news(ticker: str, limit: int = 10) -> list[dict]:
    ticker = (ticker or "").upper().strip()
    if not ticker:
        return []

    cached = _get_cached_news(ticker, limit)
    if cached:
        return cached

    query = f"{ticker} stock latest market news earnings guidance analyst updates"
    payload = tavily_search(query, max_results=max(limit * 3, 12), topic="news", days=10, include_answer=False)
    results = payload.get("results", []) if isinstance(payload, dict) else []

    articles: list[dict] = []
    for item in results:
        article = _article_from_tavily_result(item, ticker)
        if article:
            articles.append(article)

    articles = _dedupe_articles(articles)[:limit]
    if not articles:
        return get_trending_market_news(limit=limit)

    _cache_news(articles)
    return articles


def get_portfolio_news(tickers: list[str], limit: int = 20) -> list[dict]:
    normalized = sorted({str(t).upper().strip() for t in tickers if str(t).strip()})
    if not normalized:
        return get_trending_market_news(limit=limit)

    focus = normalized[:8]
    tickers_clause = " OR ".join([f"{t} stock" for t in focus])
    query = f"latest news impacting {tickers_clause} and US stock market"
    payload = tavily_search(query, max_results=max(limit * 4, 24), topic="news", days=7, include_answer=False)
    results = payload.get("results", []) if isinstance(payload, dict) else []
    ticker_set = set(normalized)

    matched: list[dict] = []
    general: list[dict] = []
    for item in results:
        article = _article_from_tavily_result(item, "MARKET")
        if not article:
            continue

        text = f"{article['title']} {article['summary']}"
        inferred = _infer_ticker(text, ticker_set)
        if inferred:
            article["ticker"] = inferred
            matched.append(article)
        else:
            general.append(article)

    matched = _dedupe_articles(matched)
    general = _dedupe_articles(general)
    final = matched[:limit]
    if len(final) < limit:
        final.extend(general[: limit - len(final)])

    if not final:
        final = get_trending_market_news(limit=limit)

    _cache_news(final)
    return final[:limit]


def get_trending_market_news(limit: int = 20) -> list[dict]:
    cycle_id = get_market_news_cycle_id()
    cached_cycle = get_cache(MARKET_NEWS_CYCLE_CACHE_KEY, max_age_seconds=90 * 24 * 3600) or {}
    cached_market = _get_cached_market_news(limit=limit)
    if cached_market and isinstance(cached_cycle, dict) and cached_cycle.get("cycle_id") == cycle_id:
        return cached_market[:limit]

    payload = tavily_search(
        MARKET_QUERY,
        max_results=max(limit * 4, 28),
        topic="news",
        days=4,
        include_answer=False,
    )
    results = payload.get("results", []) if isinstance(payload, dict) else []

    articles: list[dict] = []
    for item in results:
        article = _article_from_tavily_result(item, "MARKET")
        if article:
            articles.append(article)

    articles = _dedupe_articles(articles)
    if articles:
        scored = sorted(articles, key=_market_impact_score, reverse=True)
        selected = scored[:limit]
        _cache_news(selected)
        set_cache(
            MARKET_NEWS_CYCLE_CACHE_KEY,
            {
                "cycle_id": cycle_id,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return selected

    rss_fallback = _fetch_google_market_rss(limit)
    if rss_fallback:
        _cache_news(rss_fallback)
        set_cache(
            MARKET_NEWS_CYCLE_CACHE_KEY,
            {
                "cycle_id": cycle_id,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return rss_fallback

    if cached_market:
        return cached_market[:limit]
    return _get_latest_cached_market_news(limit)


def _get_cached_news(ticker: str, limit: int) -> list[dict] | None:
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT ticker, title, summary, source, published_at, url
            FROM news_events
            WHERE ticker = %s
              AND published_at > %s
            ORDER BY published_at DESC
            LIMIT %s
            """,
            (ticker, datetime.now() - timedelta(days=7), limit),
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows] if rows else None


def _cache_news(articles: list[dict]):
    with get_cursor(commit=True) as cur:
        for a in articles:
            if not a.get("url"):
                continue
            try:
                cur.execute(
                    """
                    INSERT INTO news_events (ticker, title, summary, source, published_at, url)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (url) DO NOTHING
                    """,
                    (
                        a.get("ticker") or "MARKET",
                        a.get("title"),
                        a.get("summary"),
                        a.get("source"),
                        a.get("published_at") or None,
                        a.get("url"),
                    ),
                )
            except Exception:
                pass
