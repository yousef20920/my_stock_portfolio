"""
Fundamentals Service — Financial Modeling Prep (FMP)

Fetches company profiles, key metrics, and financial data from FMP's stable API,
and caches them in Postgres to respect the 250 requests/day limit.

FMP Stable API base: https://financialmodelingprep.com/stable/
Auth: header `apikey: KEY` or query param `?apikey=KEY`
Symbol: passed as query param `?symbol=AAPL`
"""

import os
import json
import httpx
from datetime import datetime, timedelta
from db import get_cursor
from dotenv import load_dotenv

load_dotenv()

FMP_API_KEY = os.getenv("FMP_API_KEY", "")
FMP_BASE = "https://financialmodelingprep.com/stable"

# Cache fundamentals for 24 hours (they don't change that often)
CACHE_TTL_HOURS = 24


def get_company_profile(ticker: str) -> dict | None:
    """
    Get company profile: name, sector, industry, description, market cap, etc.
    Endpoint: /stable/profile?symbol=AAPL
    """
    ticker = ticker.upper()

    # 1. Check cache
    cached = _get_cached_fundamentals(ticker)
    if cached and cached.get("profile"):
        return cached["profile"]

    # 2. Fetch from FMP
    if not FMP_API_KEY:
        return None

    try:
        url = f"{FMP_BASE}/profile"
        resp = httpx.get(
            url,
            params={"symbol": ticker},
            headers={"apikey": FMP_API_KEY},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        if not data or len(data) == 0:
            return None

        profile = data[0]
        result = {
            "ticker": profile.get("symbol"),
            "name": profile.get("companyName"),
            "sector": profile.get("sector"),
            "industry": profile.get("industry"),
            "description": profile.get("description"),
            "market_cap": profile.get("mktCap"),
            "price": profile.get("price"),
            "beta": profile.get("beta"),
            "vol_avg": profile.get("volAvg"),
            "exchange": profile.get("exchangeShortName"),
            "country": profile.get("country"),
            "image": profile.get("image"),
            "website": profile.get("website"),
            "ipo_date": profile.get("ipoDate"),
            "ceo": profile.get("ceo"),
            "full_time_employees": profile.get("fullTimeEmployees"),
        }

        # Cache it
        _cache_fundamentals(ticker, profile=result)
        return result

    except Exception as e:
        print(f"[FMP] Error fetching profile for {ticker}: {e}")
        return None


def get_key_metrics(ticker: str) -> dict | None:
    """
    Get key financial metrics (TTM): P/E, EPS, ROE, debt/equity, dividend yield, etc.
    Endpoint: /stable/key-metrics-ttm?symbol=AAPL
    """
    ticker = ticker.upper()

    # 1. Check cache
    cached = _get_cached_fundamentals(ticker)
    if cached and cached.get("metrics"):
        return cached["metrics"]

    # 2. Fetch from FMP
    if not FMP_API_KEY:
        return None

    try:
        url = f"{FMP_BASE}/key-metrics-ttm"
        resp = httpx.get(
            url,
            params={"symbol": ticker},
            headers={"apikey": FMP_API_KEY},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        if not data or len(data) == 0:
            return None

        m = data[0]

        # Compute P/E from earnings yield (P/E = 1 / earningsYield)
        earnings_yield = m.get("earningsYieldTTM")
        pe_ratio = round(1 / earnings_yield, 2) if earnings_yield and earnings_yield != 0 else None

        result = {
            "pe_ratio": pe_ratio,
            "eps": None,  # not directly in key-metrics-ttm, could get from profile
            "roe": m.get("returnOnEquityTTM"),
            "debt_to_equity": m.get("netDebtToEBITDATTM"),
            "dividend_yield": m.get("freeCashFlowYieldTTM"),  # closest proxy on free tier
            "revenue_per_share": None,
            "book_value_per_share": None,
            "free_cash_flow_per_share": None,
            "price_to_book": None,
            "price_to_sales": m.get("evToSalesTTM"),
            "ev_to_ebitda": m.get("evToEBITDATTM"),
            "current_ratio": m.get("currentRatioTTM"),
            # Extra metrics available from this endpoint
            "return_on_assets": m.get("returnOnAssetsTTM"),
            "return_on_capital": m.get("returnOnCapitalEmployedTTM"),
            "capex_to_revenue": m.get("capexToRevenueTTM"),
            "market_cap": m.get("marketCap"),
            "enterprise_value": m.get("enterpriseValueTTM"),
            "operating_cycle": m.get("operatingCycleTTM"),
            "ev_to_fcf": m.get("evToFreeCashFlowTTM"),
        }

        _cache_fundamentals(ticker, metrics=result)
        return result

    except Exception as e:
        print(f"[FMP] Error fetching metrics for {ticker}: {e}")
        return None


# --- Cache Helpers ---

def _get_cached_fundamentals(ticker: str) -> dict | None:
    """Check if we have recent cached fundamentals."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT fundamentals_json
            FROM company_cache
            WHERE ticker = %s
              AND updated_at > %s
              AND fundamentals_json IS NOT NULL
            """,
            (ticker, datetime.now() - timedelta(hours=CACHE_TTL_HOURS)),
        )
        row = cur.fetchone()
        if row and row["fundamentals_json"]:
            return row["fundamentals_json"]
    return None


def _cache_fundamentals(ticker: str, profile: dict | None = None, metrics: dict | None = None):
    """Upsert fundamentals data into company_cache.fundamentals_json."""
    existing = {}
    with get_cursor() as cur:
        cur.execute(
            "SELECT fundamentals_json FROM company_cache WHERE ticker = %s",
            (ticker,),
        )
        row = cur.fetchone()
        if row and row["fundamentals_json"]:
            existing = row["fundamentals_json"]

    if profile:
        existing["profile"] = profile
    if metrics:
        existing["metrics"] = metrics

    with get_cursor(commit=True) as cur:
        cur.execute(
            """
            INSERT INTO company_cache (ticker, fundamentals_json, updated_at)
            VALUES (%s, %s::jsonb, NOW())
            ON CONFLICT (ticker)
            DO UPDATE SET fundamentals_json = %s::jsonb, updated_at = NOW()
            """,
            (ticker, json.dumps(existing), json.dumps(existing)),
        )
