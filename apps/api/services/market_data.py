"""
Market Data Service — Yahoo first, Polygon fallback.

Primary provider:
- Yahoo Finance (quotes + history)

Fallback provider:
- Polygon (prev-day aggregate quotes)
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

import httpx
from dotenv import load_dotenv

from db import get_cursor

load_dotenv()

POLYGON_API_KEY = os.getenv("POLYGON_API_KEY", "")
POLYGON_BASE = "https://api.polygon.io"

# Cache quotes for dashboard/non-stream requests.
CACHE_TTL_MINUTES = 15
YAHOO_BATCH_ENABLED = os.getenv("YAHOO_BATCH_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
_YAHOO_BATCH_AVAILABLE = YAHOO_BATCH_ENABLED

CRYPTO_SYMBOLS = {
    "BTC",
    "ETH",
    "DOGE",
    "XRP",
    "ADA",
    "SHIB",
    "XLM",
    "PEPE24478",
    "BONK",
    "SOL",
    "LTC",
    "LINK",
    "UNI",
    "BCH",
    "MATIC",
}


def _to_yahoo_symbol(ticker: str) -> str:
    """Map app ticker to Yahoo symbol."""
    t = str(ticker or "").upper().strip()
    if t == "PEPE24478":
        return "PEPE-USD"
    if t in CRYPTO_SYMBOLS:
        return f"{t}-USD"
    if t == "HOU":
        return "HOU.TO"
    return t


def _to_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        if f != f:  # NaN check
            return None
        return f

    s = str(value).strip()
    if not s:
        return None
    s = s.replace(",", "")
    if s.endswith("%"):
        s = s[:-1]
    try:
        return float(s)
    except Exception:
        return None


def _is_yahoo_batch_supported_ticker(ticker: str) -> bool:
    """
    Yahoo v7 quote batch endpoint is inconsistent for some synthetic symbols
    (notably futures like CL=F/GC=F/SI=F). Skip those in batch requests.
    """
    t = str(ticker or "").upper().strip()
    if not t:
        return False
    if t in CRYPTO_SYMBOLS:
        return False
    if "=" in t:
        return False
    return True


def _quote_from_yahoo_item(ticker: str, item: dict) -> dict | None:
    """Normalize Yahoo quote response item into app quote shape."""
    price = _to_float(item.get("regularMarketPrice"))
    if price is None:
        return None

    prev_close = _to_float(item.get("regularMarketPreviousClose"))
    if prev_close in (None, 0):
        prev_close = _to_float(item.get("regularMarketOpen")) or price

    change = _to_float(item.get("regularMarketChange"))
    if change is None:
        change = float(price) - float(prev_close)

    change_pct = _to_float(item.get("regularMarketChangePercent"))
    if change_pct is None:
        change_pct = ((float(change) / float(prev_close)) * 100) if prev_close else 0.0

    return {
        "ticker": str(ticker).upper(),
        "price": float(price),
        "open": float(_to_float(item.get("regularMarketOpen")) or prev_close),
        "high": float(_to_float(item.get("regularMarketDayHigh")) or price),
        "low": float(_to_float(item.get("regularMarketDayLow")) or price),
        "close": float(price),
        "volume": float(_to_float(item.get("regularMarketVolume")) or 0.0),
        "vwap": float(price),
        "change": round(float(change), 4),
        "change_pct": round(float(change_pct), 4),
        "source": "yahoo",
    }


def _fetch_quote_from_yahoo(ticker: str) -> dict | None:
    try:
        yf_ticker = _to_yahoo_symbol(ticker)
        yf_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_ticker}"
        yf_resp = httpx.get(
            yf_url,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
            timeout=10,
        )

        if yf_resp.status_code != 200:
            return None

        yf_data = yf_resp.json()
        result = yf_data.get("chart", {}).get("result", [])
        if not result:
            return None

        meta = result[0].get("meta", {})
        price = _to_float(meta.get("regularMarketPrice"))
        prev_close = _to_float(meta.get("previousClose")) or price
        if price is None or prev_close is None:
            return None

        change = round(float(price) - float(prev_close), 4)
        change_pct = round((change / float(prev_close) * 100) if prev_close else 0.0, 4)

        return {
            "ticker": str(ticker).upper(),
            "price": float(price),
            "open": float(prev_close),
            "high": float(price),
            "low": float(price),
            "close": float(price),
            "volume": float(_to_float(meta.get("regularMarketVolume")) or 0.0),
            "vwap": float(price),
            "change": change,
            "change_pct": change_pct,
            "source": "yahoo",
        }
    except Exception as e:
        print(f"[Yahoo] Error fetching quote for {ticker}: {e}")
        return None


def _fetch_quote_from_polygon(ticker: str) -> dict | None:
    if not POLYGON_API_KEY:
        return None

    polygon_ticker = str(ticker).upper().strip()
    if polygon_ticker in CRYPTO_SYMBOLS:
        polygon_ticker = f"X:{polygon_ticker}USD"

    try:
        url = f"{POLYGON_BASE}/v2/aggs/ticker/{polygon_ticker}/prev"
        params = {"adjusted": "true", "apiKey": POLYGON_API_KEY}
        resp = httpx.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        if data.get("resultsCount", 0) <= 0:
            return None

        result = data["results"][0]
        open_price = float(result.get("o", 0) or 0)
        close_price = float(result.get("c", 0) or 0)
        if close_price == 0:
            return None

        change = close_price - open_price
        change_pct = (change / open_price * 100) if open_price else 0.0

        return {
            "ticker": str(ticker).upper(),
            "price": close_price,
            "open": open_price,
            "high": float(result.get("h", close_price) or close_price),
            "low": float(result.get("l", close_price) or close_price),
            "close": close_price,
            "volume": float(result.get("v", 0) or 0),
            "vwap": float(result.get("vw", close_price) or close_price),
            "change": round(change, 4),
            "change_pct": round(change_pct, 4),
            "source": "polygon",
        }
    except Exception as e:
        print(f"[Polygon] Error fetching quote for {ticker}: {e}")
        return None


def _get_quote_uncached(ticker: str) -> dict | None:
    t = str(ticker).upper().strip()

    # 1) Yahoo first (covers stocks, ETFs, crypto, and futures).
    quote = _fetch_quote_from_yahoo(t)
    if quote:
        return quote

    # 2) Polygon fallback.
    return _fetch_quote_from_polygon(t)


def get_quote(ticker: str, force_refresh: bool = False) -> dict | None:
    """
    Get a quote.
    Returns dict with: price, open, high, low, close, volume, change, change_pct
    """
    t = str(ticker).upper().strip()
    if not t:
        return None

    if not force_refresh:
        cached = _get_cached_quote(t)
        if cached:
            return cached

    quote = _get_quote_uncached(t)
    if quote:
        _cache_quote(t, quote)
    return quote


def _fetch_yahoo_batch_quotes(tickers: list[str]) -> dict[str, dict]:
    global _YAHOO_BATCH_AVAILABLE
    if not _YAHOO_BATCH_AVAILABLE:
        return {}

    candidates = [t for t in tickers if _is_yahoo_batch_supported_ticker(t)]
    if not candidates:
        return {}

    symbol_to_ticker = {_to_yahoo_symbol(t): t for t in candidates}
    symbols = list(symbol_to_ticker.keys())

    try:
        resp = httpx.get(
            "https://query1.finance.yahoo.com/v7/finance/quote",
            params={"symbols": ",".join(symbols)},
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
            timeout=10,
        )
        if resp.status_code == 401:
            _YAHOO_BATCH_AVAILABLE = False
            print("[Yahoo] Batch quote endpoint returned 401. Disabling Yahoo batch quotes for this process.")
            return {}

        resp.raise_for_status()
        payload = resp.json()
        items = payload.get("quoteResponse", {}).get("result", []) or []

        out: dict[str, dict] = {}
        for item in items:
            symbol = str(item.get("symbol", "")).upper()
            ticker = symbol_to_ticker.get(symbol)
            if not ticker:
                continue
            quote = _quote_from_yahoo_item(ticker, item)
            if quote:
                out[ticker] = quote
        return out
    except Exception as e:
        print(f"[Yahoo] Error fetching batch quotes; falling back to per-symbol: {e}")
        return {}


def get_quotes_batch(tickers: list[str], force_refresh: bool = False) -> dict[str, dict]:
    """
    Fetch quotes for a list of tickers.
    Uses cache first unless force_refresh=True, then Yahoo/Polygon network fetch.
    """
    unique_tickers: list[str] = []
    seen = set()
    for ticker in tickers:
        t = str(ticker).upper().strip()
        if not t or t in seen:
            continue
        seen.add(t)
        unique_tickers.append(t)

    results: dict[str, dict] = {}
    missing: list[str] = []

    if not force_refresh:
        for t in unique_tickers:
            cached = _get_cached_quote(t)
            if cached:
                results[t] = cached
            else:
                missing.append(t)
    else:
        missing = list(unique_tickers)

    if not missing:
        return results

    # Try Yahoo batch first (optional).
    batch_quotes = _fetch_yahoo_batch_quotes(missing)
    still_missing: list[str] = []
    for t in missing:
        quote = batch_quotes.get(t)
        if quote:
            results[t] = quote
            _cache_quote(t, quote)
        else:
            still_missing.append(t)

    # Fill remaining with per-symbol fetch (Yahoo then Polygon).
    for t in still_missing:
        quote = _get_quote_uncached(t)
        if quote:
            results[t] = quote
            _cache_quote(t, quote)

    return results


def get_quotes_batch_live(tickers: list[str]) -> dict[str, dict]:
    """
    Fetch near-real-time quotes for WebSocket stream.
    Live path always bypasses cache to pull fresh quotes.
    """
    return get_quotes_batch(tickers, force_refresh=True)


def get_price_history(ticker: str, period: str = "6mo", interval: str = "1d") -> list[dict]:
    """
    Get historical close prices for charting from Yahoo.
    Returns list of points: [{date: ISO_8601, close: number}]
    """
    t = str(ticker).upper().strip()
    if not t:
        return []

    valid_periods = {"1mo", "3mo", "6mo", "1y", "2y", "5y", "max"}
    valid_intervals = {"1d", "1wk", "1mo"}

    if period not in valid_periods:
        period = "6mo"
    if interval not in valid_intervals:
        interval = "1d"

    try:
        yf_ticker = _to_yahoo_symbol(t)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_ticker}"
        params = {"range": period, "interval": interval}
        resp = httpx.get(
            url,
            params=params,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
            timeout=10,
        )
        resp.raise_for_status()
        payload = resp.json()

        results = payload.get("chart", {}).get("result", [])
        if not results:
            return []

        result = results[0]
        timestamps = result.get("timestamp", []) or []
        quote = (result.get("indicators", {}).get("quote", [{}]) or [{}])[0]
        closes = quote.get("close", []) or []

        parsed: list[dict] = []
        for ts, close in zip(timestamps, closes):
            if close is None:
                continue
            parsed.append(
                {
                    "date": datetime.utcfromtimestamp(ts).isoformat() + "Z",
                    "close": round(float(close), 4),
                }
            )
        return parsed
    except Exception as e:
        print(f"[Yahoo] Error fetching history for {t}: {e}")
        return []


# --- Cache Helpers ---

def _get_cached_quote(ticker: str) -> dict | None:
    """Check if we have a recent cached quote in company_cache."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT profile_json
            FROM company_cache
            WHERE ticker = %s
              AND updated_at > %s
              AND profile_json ? 'price'
            """,
            (ticker, datetime.now() - timedelta(minutes=CACHE_TTL_MINUTES)),
        )
        row = cur.fetchone()
        if row and row["profile_json"]:
            quote = dict(row["profile_json"])
            if "source" not in quote or not quote.get("source"):
                quote["source"] = "cache"
            return quote
    return None


def _cache_quote(ticker: str, quote: dict):
    """Upsert quote data into company_cache.profile_json."""
    with get_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO company_cache (ticker, profile_json, updated_at)
            VALUES (%s, %s::jsonb, NOW())
            ON CONFLICT (ticker)
            DO UPDATE SET profile_json = %s::jsonb, updated_at = NOW()
            """,
            (ticker, json.dumps(quote), json.dumps(quote)),
        )
