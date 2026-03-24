"""
Major market dates service.

Fetches upcoming macro events (Fed/CPI/jobs/etc.) from FMP economic calendar,
with persistent cache keyed by the market refresh cycle.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import httpx
from dotenv import load_dotenv

from services.app_cache import get_cache, set_cache
from services.news import get_market_news_cycle_id

load_dotenv()

FMP_API_KEY = os.getenv("FMP_API_KEY", "").strip()
FMP_BASE = "https://financialmodelingprep.com/stable"

MAJOR_EVENT_KEYWORDS = (
    "fomc",
    "federal reserve",
    "interest rate",
    "rate decision",
    "cpi",
    "core cpi",
    "pce",
    "core pce",
    "nonfarm",
    "payroll",
    "unemployment",
    "jobs",
    "gdp",
)


def _parse_event_datetime(raw: str) -> datetime | None:
    if not raw:
        return None
    value = str(raw).strip()
    if not value:
        return None

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(value, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def _is_major_event(event: dict) -> bool:
    event_name = str(event.get("event") or event.get("title") or "").strip().lower()
    if not event_name:
        return False

    impact = str(event.get("impact") or "").lower()
    country = str(event.get("country") or event.get("currency") or "").upper()

    has_keyword = any(k in event_name for k in MAJOR_EVENT_KEYWORDS)
    major_country = country in {"US", "USD", "UNITED STATES"}
    major_impact = ("high" in impact) or ("medium" in impact)

    if has_keyword and (major_country or not country):
        return True
    if major_impact and has_keyword:
        return True
    return False


def _fetch_fmp_calendar_rows(start_date: str, end_date: str) -> list[dict]:
    """
    FMP has multiple calendar endpoint shapes across versions.
    Try stable first, then v3 fallback.
    """
    # Attempt 1: stable endpoint with header key.
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(
                f"{FMP_BASE}/economic-calendar",
                params={"from": start_date, "to": end_date},
                headers={"apikey": FMP_API_KEY},
            )
            if resp.status_code == 200:
                payload = resp.json()
                if isinstance(payload, list):
                    return payload
    except Exception:
        pass

    # Attempt 2: classic v3 endpoint with query apikey.
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(
                "https://financialmodelingprep.com/api/v3/economic_calendar",
                params={"from": start_date, "to": end_date, "apikey": FMP_API_KEY},
            )
            if resp.status_code == 200:
                payload = resp.json()
                if isinstance(payload, list):
                    return payload
    except Exception:
        pass

    return []


def get_major_market_dates(days_ahead: int = 21, limit: int = 8) -> list[dict]:
    cycle_id = get_market_news_cycle_id()
    cache_key = f"major_market_dates_v1:{cycle_id}:{max(1, min(int(days_ahead), 60))}:{max(1, min(int(limit), 20))}"
    cached = get_cache(cache_key, max_age_seconds=10 * 24 * 3600)
    if isinstance(cached, list) and cached:
        return cached[:limit]

    if not FMP_API_KEY:
        return []

    now = datetime.now(timezone.utc)
    start_date = now.date().isoformat()
    end_date = (now.date() + timedelta(days=max(1, min(int(days_ahead), 60)))).isoformat()

    payload = _fetch_fmp_calendar_rows(start_date, end_date)
    if not payload:
        print("[Calendar] No rows returned from FMP economic calendar endpoints.")
        return []

    upcoming: list[dict] = []
    for row in payload:
        if not isinstance(row, dict) or not _is_major_event(row):
            continue

        dt = _parse_event_datetime(str(row.get("date") or ""))
        if dt and dt < now - timedelta(hours=6):
            continue

        event_name = str(row.get("event") or row.get("title") or "").strip()
        if not event_name:
            continue

        upcoming.append(
            {
                "date": dt.isoformat() if dt else str(row.get("date") or ""),
                "event": event_name,
                "impact": str(row.get("impact") or ""),
                "country": str(row.get("country") or row.get("currency") or ""),
                "source": "FMP Economic Calendar",
            }
        )

    upcoming.sort(key=lambda x: str(x.get("date") or ""))
    result = upcoming[:limit]
    # Cache even empty results to avoid repeated upstream calls on each refresh.
    set_cache(cache_key, result)
    return result
