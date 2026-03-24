"""
Filings Service — SEC EDGAR

Fetches recent SEC filings (10-K, 10-Q, 8-K) from the EDGAR submissions API.
Free. No API key needed. Requires User-Agent header.
Rate limit: 10 requests/second.
"""

import os
import httpx
from datetime import datetime
from db import get_cursor
from dotenv import load_dotenv

load_dotenv()

SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "PortfolioApp/1.0 (user@example.com)")

# Cache filings for 24 hours
CACHE_TTL_HOURS = 24


def get_filings(ticker: str, forms: str = "10-K,10-Q,8-K", limit: int = 10) -> list[dict]:
    """
    Get recent SEC filings for a stock via EDGAR submissions API.
    Steps: 1) Look up CIK from ticker, 2) Fetch filings via CIK.
    """
    ticker = ticker.upper()

    # 1. Check cache
    cached = _get_cached_filings(ticker, limit)
    if cached:
        return cached

    # 2. Fetch from EDGAR
    try:
        headers = {"User-Agent": SEC_USER_AGENT}

        # Step 1: Look up CIK from ticker using SEC's company_tickers.json
        cik_resp = httpx.get(
            "https://www.sec.gov/files/company_tickers.json",
            headers=headers,
            timeout=15,
        )
        cik_resp.raise_for_status()
        tickers_data = cik_resp.json()

        cik = None
        company_name = ""
        for entry in tickers_data.values():
            if entry.get("ticker", "").upper() == ticker:
                cik = str(entry.get("cik_str", "")).zfill(10)
                company_name = entry.get("title", "")
                break

        if not cik:
            print(f"[EDGAR] Could not find CIK for {ticker}")
            return []

        # Step 2: Fetch submissions for this CIK
        sub_resp = httpx.get(
            f"https://data.sec.gov/submissions/CIK{cik}.json",
            headers=headers,
            timeout=15,
        )
        sub_resp.raise_for_status()
        sub_data = sub_resp.json()

        company_name = sub_data.get("name", company_name)
        recent = sub_data.get("filings", {}).get("recent", {})
        form_types = recent.get("form", [])
        filing_dates = recent.get("filingDate", [])
        accession_numbers = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])
        primary_desc = recent.get("primaryDocDescription", [])

        allowed_forms = set(forms.split(","))
        cik_num = cik.lstrip("0")  # strip leading zeros for URL
        filings = []

        for i in range(len(form_types)):
            if form_types[i] not in allowed_forms:
                continue

            # Build the correct SEC URL
            acc_no_dashes = accession_numbers[i]  # e.g. "0000320193-26-000009"
            acc_no_clean = acc_no_dashes.replace("-", "")  # for URL path

            primary_doc = primary_docs[i] if i < len(primary_docs) else ""
            description = primary_desc[i] if i < len(primary_desc) else ""

            if primary_doc:
                source_url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_no_clean}/{primary_doc}"
            else:
                # Fallback to the filing index page
                source_url = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik_num}&type={form_types[i]}&dateb=&owner=include&count=10"

            filing = {
                "ticker": ticker,
                "form_type": form_types[i],
                "filed_at": filing_dates[i],
                "source_url": source_url,
                "summary": f"{company_name} — {form_types[i]}",
                "entity_name": company_name,
                "description": description or f"{form_types[i]} Filing",
            }
            filings.append(filing)

            if len(filings) >= limit:
                break

        _cache_filings(filings)
        return filings

    except Exception as e:
        print(f"[EDGAR] Error fetching filings for {ticker}: {e}")
        return []


# --- Cache Helpers ---

def _get_cached_filings(ticker: str, limit: int) -> list[dict] | None:
    """Check Postgres for cached filings."""
    with get_cursor() as cur:
        cur.execute(
            """
            SELECT ticker, form_type, filed_at, source_url, summary
            FROM filings
            WHERE ticker = %s
            ORDER BY filed_at DESC
            LIMIT %s
            """,
            (ticker, limit),
        )
        rows = cur.fetchall()
        if rows and len(rows) > 0:
            return [dict(row) for row in rows]
    return None


def _cache_filings(filings: list[dict]):
    """Insert filings, ignoring duplicates by source_url."""
    with get_cursor(commit=True) as cur:
        for f in filings:
            try:
                cur.execute(
                    """
                    INSERT INTO filings (ticker, form_type, filed_at, source_url, summary)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (source_url) DO NOTHING
                    """,
                    (
                        f.get("ticker"),
                        f.get("form_type"),
                        f.get("filed_at") or None,
                        f.get("source_url"),
                        f.get("summary"),
                    ),
                )
            except Exception:
                pass
