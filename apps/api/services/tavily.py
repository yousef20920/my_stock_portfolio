import os
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

load_dotenv()

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
TAVILY_BASE_URL = os.getenv("TAVILY_BASE_URL", "https://api.tavily.com").rstrip("/")
TAVILY_TIMEOUT_SECONDS = float(os.getenv("TAVILY_TIMEOUT_SECONDS", "20"))


def extract_source_from_url(url: str) -> str:
    """Best-effort source label from a URL host."""
    try:
        host = (urlparse(url).netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        return host or "Web"
    except Exception:
        return "Web"


def tavily_search(
    query: str,
    *,
    max_results: int = 10,
    topic: str = "news",
    days: int | None = 7,
    search_depth: str = "advanced",
    include_answer: bool = False,
    include_raw_content: bool = False,
) -> dict:
    """
    Run Tavily Search API and return JSON payload.
    Returns {"results": []} on failures to keep callers resilient.
    """
    if not TAVILY_API_KEY or not query.strip():
        return {"results": []}

    payload: dict = {
        "api_key": TAVILY_API_KEY,
        "query": query.strip(),
        "max_results": max(1, min(int(max_results), 30)),
        "topic": topic,
        "search_depth": search_depth,
        "include_answer": bool(include_answer),
        "include_raw_content": bool(include_raw_content),
    }

    if topic == "news" and days is not None:
        payload["days"] = max(1, min(int(days), 30))

    try:
        with httpx.Client(timeout=TAVILY_TIMEOUT_SECONDS) as client:
            resp = client.post(f"{TAVILY_BASE_URL}/search", json=payload)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict):
                return data
    except Exception as e:
        print(f"[Tavily] Search error: {e}")

    return {"results": []}
