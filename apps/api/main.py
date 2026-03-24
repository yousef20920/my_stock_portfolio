import sys
import os
import asyncio
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from pydantic import BaseModel, Field

from dotenv import load_dotenv
load_dotenv()

from routers.portfolio import router as portfolio_router
from routers.chat import router as chat_router
from services.market_data import get_quote, get_price_history, get_quotes_batch_live
from services.fundamentals import get_company_profile, get_key_metrics
from services.news import get_news, get_portfolio_news, get_trending_market_news
from services.market_calendar import get_major_market_dates
from services.filings import get_filings
from services.analytics import (
    get_portfolio_risk_analysis,
    run_monte_carlo_simulation,
    get_portfolio_sector_allocation,
    run_sandbox_analytics,
    get_portfolio_mvo_analysis,
    run_sandbox_mvo_analysis,
)
from services.investment_policy import (
    run_investment_policy_pipeline,
    run_sandbox_investment_policy_pipeline,
)
from services.sandbox import (
    create_sandbox_session,
    get_sandbox_state,
    set_sandbox_holdings,
    set_sandbox_macro,
    get_sandbox_metrics,
)
from db import get_cursor

WS_DEFAULT_INTERVAL_SECONDS = float(os.getenv("WS_PRICE_INTERVAL_SECONDS", "8"))
WS_MAX_TICKERS = int(os.getenv("WS_MAX_TICKERS", "120"))


def _parse_ws_tickers(raw: str) -> list[str]:
    seen = set()
    tickers: list[str] = []
    for part in (raw or "").split(","):
        ticker = part.strip().upper()
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        tickers.append(ticker)
    return tickers


class SandboxAllocation(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    weight: float = Field(..., gt=0)


class SandboxShock(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    target_price: float | None = Field(default=None, gt=0)
    pct_change: float | None = None


class SandboxAnalyticsRequest(BaseModel):
    allocations: list[SandboxAllocation] = Field(default_factory=list)
    days: int = Field(default=252, ge=30, le=2520)
    simulations: int = Field(default=1500, ge=200, le=10000)
    base_portfolio_value: float | None = Field(default=None, gt=0)
    shocks: list[SandboxShock] = Field(default_factory=list)


class SandboxSessionCreateRequest(BaseModel):
    base_portfolio_value: float | None = Field(default=None, gt=0)


class SandboxHoldingsUpdateRequest(BaseModel):
    allocations: list[SandboxAllocation] = Field(default_factory=list)
    replace: bool = True


class SandboxMacroUpdateRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    target_price: float | None = Field(default=None, gt=0)
    pct_change: float | None = None
    clear: bool = False


class InvestmentPolicyRequest(BaseModel):
    # Risk Parity
    use_sector_groups: bool = True
    # MVO
    max_weight: float = Field(default=0.35, ge=0.05, le=1.0)
    crypto_max_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    risk_free_rate: float = Field(default=0.0, ge=-0.5, le=0.5)
    mean_shrinkage: float = Field(default=0.5, ge=0.0, le=1.0)
    anchor_strength: float = Field(default=0.5, ge=0.0, le=1.0)
    mvo_samples: int = Field(default=12000, ge=1000, le=120000)
    # Kelly
    kelly_fraction: float = Field(default=0.5, ge=0.1, le=1.0)
    # Monte Carlo
    mc_days: int = Field(default=252, ge=30, le=2520)
    mc_simulations: int = Field(default=2000, ge=200, le=10000)
    # Sandbox
    is_sandbox: bool = False
    sandbox_id: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting up Portfolio Intelligence API...")
    yield
    print("Shutting down...")


app = FastAPI(
    title="Portfolio Intelligence API",
    description="Backend for personal AI-powered portfolio tracker, analytics, and tool-calling.",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins_env = os.getenv("CORS_ALLOW_ORIGINS", "").strip()
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://0.0.0.0:3000",
]
if cors_origins_env:
    for origin in cors_origins_env.split(","):
        o = origin.strip()
        if o and o not in origins:
            origins.append(o)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    # Allow common dev LAN origins (10.x/192.168.x/172.16-31.x).
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|0\.0\.0\.0|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Routers ---
app.include_router(portfolio_router)
app.include_router(chat_router)

# --- Health Check ---
@app.get("/")
def read_root():
    return {"status": "ok", "message": "Portfolio Intelligence API is running."}


# --- Stock Endpoints ---

@app.get("/stocks/{ticker}/quote")
def stock_quote(ticker: str):
    """Get quote for a stock via Polygon."""
    quote = get_quote(ticker.upper())
    if not quote:
        return {"ticker": ticker.upper(), "quote": None, "message": "No quote available."}
    return {"ticker": ticker.upper(), "quote": quote}


@app.get("/stocks/{ticker}/profile")
def stock_profile(ticker: str):
    """Get company profile from FMP."""
    profile = get_company_profile(ticker.upper())
    if not profile:
        return {"ticker": ticker.upper(), "profile": None}
    return {"ticker": ticker.upper(), "profile": profile}


@app.get("/stocks/{ticker}/metrics")
def stock_metrics(ticker: str):
    """Get key financial metrics (TTM) from FMP."""
    metrics = get_key_metrics(ticker.upper())
    if not metrics:
        return {"ticker": ticker.upper(), "metrics": None}
    return {"ticker": ticker.upper(), "metrics": metrics}


@app.get("/stocks/{ticker}/financials")
def get_financials(ticker: str):
    """Combined profile + metrics for a stock."""
    profile = get_company_profile(ticker.upper())
    metrics = get_key_metrics(ticker.upper())
    return {"ticker": ticker.upper(), "profile": profile, "metrics": metrics}


@app.get("/stocks/{ticker}/news")
def stock_news(ticker: str, limit: int = 10):
    """Get recent news articles for a stock (Tavily-backed)."""
    articles = get_news(ticker.upper(), limit=limit)
    return {"ticker": ticker.upper(), "news": articles}


@app.get("/stocks/{ticker}/filings")
def stock_filings(ticker: str, limit: int = 10):
    """Get recent SEC filings for a stock from EDGAR."""
    filing_list = get_filings(ticker.upper(), limit=limit)
    return {"ticker": ticker.upper(), "filings": filing_list}


@app.get("/stocks/{ticker}/detail")
def stock_detail(ticker: str):
    """Get everything for the stock detail page in one call."""
    t = ticker.upper()
    quote = get_quote(t)
    profile = get_company_profile(t)
    metrics = get_key_metrics(t)
    articles = get_news(t, limit=8)
    filing_list = get_filings(t, limit=8)
    return {
        "ticker": t,
        "quote": quote,
        "profile": profile,
        "metrics": metrics,
        "news": articles,
        "filings": filing_list,
    }


@app.get("/stocks/{ticker}/history")
def stock_history(ticker: str, period: str = "6mo", interval: str = "1d"):
    """Get historical price series for charting."""
    t = ticker.upper()
    history = get_price_history(t, period=period, interval=interval)
    return {"ticker": t, "period": period, "interval": interval, "history": history}


# --- Portfolio-wide News ---
@app.get("/portfolio/news")
def portfolio_news_feed(limit: int = 20):
    """Get combined news for all portfolio holdings."""
    with get_cursor() as cur:
        cur.execute("SELECT ticker FROM holdings")
        rows = cur.fetchall()
    tickers = [r["ticker"] for r in rows]
    if not tickers:
        return {"news": []}
    articles = get_portfolio_news(tickers, limit=limit)
    return {"news": articles}


@app.get("/market/news/trending")
def market_trending_news(limit: int = 20):
    """Get trending market-moving news headlines (Tavily-backed)."""
    articles = get_trending_market_news(limit=limit)
    return {"news": articles}


@app.get("/market/calendar/major")
def market_major_dates(days: int = 21, limit: int = 8):
    """Get upcoming major macro dates (Fed/CPI/jobs/etc.)."""
    days = max(1, min(days, 60))
    limit = max(1, min(limit, 20))
    events = get_major_market_dates(days_ahead=days, limit=limit)
    return {"events": events}


@app.get("/portfolio/allocation/sectors")
def portfolio_sector_allocation():
    """Get portfolio allocation grouped by sector/category."""
    return get_portfolio_sector_allocation()


# --- Commodities ---
@app.get("/market/commodities")
def get_commodities():
    """Fetch live prices for Oil, Gold, Silver, and S&P 500."""
    from services.market_data import get_quotes_batch
    # CL=F: Crude Oil, GC=F: Gold, SI=F: Silver, ^GSPC: S&P 500 Index
    tickers = ["CL=F", "GC=F", "SI=F", "^GSPC"]
    quotes = get_quotes_batch(tickers)
    
    return {
        "oil": quotes.get("CL=F"),
        "gold": quotes.get("GC=F"),
        "silver": quotes.get("SI=F"),
        "sp500": quotes.get("^GSPC"),
    }


# --- Phase 4 Analytics ---

@app.post("/analytics/monte-carlo")
def run_monte_carlo(days: int = 252, simulations: int = 1000, is_sandbox: bool = False, sandbox_id: str | None = None):
    """Run portfolio Monte Carlo simulation."""
    days = max(30, min(days, 2520))
    simulations = max(200, min(simulations, 10000))
    if is_sandbox:
        if not sandbox_id:
            raise HTTPException(status_code=400, detail="sandbox_id is required when is_sandbox=true")
        try:
            return get_sandbox_metrics(sandbox_id, days=days, simulations=simulations)["monte_carlo"]
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
    return run_monte_carlo_simulation(days=days, simulations=simulations)


@app.get("/analytics/mvo")
def get_mvo(
    max_weight: float = 0.35,
    crypto_max_weight: float = 0.25,
    samples: int = 12000,
    risk_free_rate: float = 0.0,
    mean_shrinkage: float = 0.5,
    is_sandbox: bool = False,
    sandbox_id: str | None = None,
):
    """Run Mean-Variance Optimization and return efficient frontier + optimal weights."""
    if is_sandbox:
        if not sandbox_id:
            raise HTTPException(status_code=400, detail="sandbox_id is required when is_sandbox=true")
        try:
            state = get_sandbox_state(sandbox_id)
            return run_sandbox_mvo_analysis(
                allocations=state.get("allocations", []),
                base_portfolio_value=state.get("base_portfolio_value"),
                shocks=state.get("shocks", []),
                max_weight=max_weight,
                crypto_max_weight=crypto_max_weight,
                samples=samples,
                risk_free_rate=risk_free_rate,
                mean_shrinkage=mean_shrinkage,
            )
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))

    return get_portfolio_mvo_analysis(
        max_weight=max_weight,
        crypto_max_weight=crypto_max_weight,
        samples=samples,
        risk_free_rate=risk_free_rate,
        mean_shrinkage=mean_shrinkage,
    )


@app.get("/analytics/risk")
def get_risk(is_sandbox: bool = False, sandbox_id: str | None = None):
    """Get concentration/correlation and portfolio risk metrics."""
    if is_sandbox:
        if not sandbox_id:
            raise HTTPException(status_code=400, detail="sandbox_id is required when is_sandbox=true")
        try:
            return get_sandbox_metrics(sandbox_id)["risk"]
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
    return get_portfolio_risk_analysis()


@app.post("/analytics/sandbox/run")
def run_sandbox(request: SandboxAnalyticsRequest):
    """
    Run non-destructive sandbox analytics with hypothetical allocations and stress shocks.
    """
    allocations = [{"ticker": item.ticker, "weight": item.weight} for item in request.allocations]
    shocks = [
        {
            "ticker": shock.ticker,
            "target_price": shock.target_price,
            "pct_change": shock.pct_change,
        }
        for shock in request.shocks
    ]
    return run_sandbox_analytics(
        allocations=allocations,
        days=request.days,
        simulations=request.simulations,
        base_portfolio_value=request.base_portfolio_value,
        shocks=shocks,
    )


@app.post("/sandbox/session")
def create_sandbox(request: SandboxSessionCreateRequest):
    """Create a stateful sandbox session snapshot from current holdings."""
    return create_sandbox_session(base_portfolio_value=request.base_portfolio_value)


@app.get("/sandbox/{sandbox_id}")
def sandbox_state(sandbox_id: str):
    """Get sandbox session state (allocations + shocks)."""
    try:
        return get_sandbox_state(sandbox_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.put("/sandbox/{sandbox_id}/holdings")
def sandbox_holdings_update(sandbox_id: str, request: SandboxHoldingsUpdateRequest):
    """Set or merge sandbox holdings allocation weights."""
    try:
        return set_sandbox_holdings(
            sandbox_id=sandbox_id,
            allocations=[{"ticker": a.ticker, "weight": a.weight} for a in request.allocations],
            replace=bool(request.replace),
        )
    except ValueError as e:
        detail = str(e)
        status = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=status, detail=detail)


@app.post("/sandbox/{sandbox_id}/macro")
def sandbox_macro_update(sandbox_id: str, request: SandboxMacroUpdateRequest):
    """Apply/remove macro shock in sandbox (target price or pct change)."""
    try:
        return set_sandbox_macro(
            sandbox_id=sandbox_id,
            ticker=request.ticker,
            target_price=request.target_price,
            pct_change=request.pct_change,
            clear=bool(request.clear),
        )
    except ValueError as e:
        detail = str(e)
        status = 404 if "not found" in detail.lower() else 400
        raise HTTPException(status_code=status, detail=detail)


@app.get("/sandbox/{sandbox_id}/metrics")
def sandbox_metrics(sandbox_id: str, days: int = 252, simulations: int = 1500):
    """Get latest risk + Monte Carlo for current sandbox state."""
    try:
        return get_sandbox_metrics(sandbox_id, days=days, simulations=simulations)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/analytics/investment-policy")
def run_investment_policy(request: InvestmentPolicyRequest):
    """Run the unified 4-step investment policy pipeline (Risk Parity -> MVO -> Kelly -> MC)."""
    if request.is_sandbox:
        if not request.sandbox_id:
            raise HTTPException(status_code=400, detail="sandbox_id is required when is_sandbox=true")
        try:
            state = get_sandbox_state(request.sandbox_id)
            return run_sandbox_investment_policy_pipeline(
                allocations=state.get("allocations", []),
                base_portfolio_value=state.get("base_portfolio_value"),
                shocks=state.get("shocks", []),
                use_sector_groups=request.use_sector_groups,
                max_weight=request.max_weight,
                crypto_max_weight=request.crypto_max_weight,
                risk_free_rate=request.risk_free_rate,
                mean_shrinkage=request.mean_shrinkage,
                anchor_strength=request.anchor_strength,
                mvo_samples=request.mvo_samples,
                kelly_fraction=request.kelly_fraction,
                mc_days=request.mc_days,
                mc_simulations=request.mc_simulations,
            )
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))

    return run_investment_policy_pipeline(
        use_sector_groups=request.use_sector_groups,
        max_weight=request.max_weight,
        crypto_max_weight=request.crypto_max_weight,
        risk_free_rate=request.risk_free_rate,
        mean_shrinkage=request.mean_shrinkage,
        anchor_strength=request.anchor_strength,
        mvo_samples=request.mvo_samples,
        kelly_fraction=request.kelly_fraction,
        mc_days=request.mc_days,
        mc_simulations=request.mc_simulations,
    )


@app.websocket("/ws/prices")
async def ws_prices(websocket: WebSocket):
    """
    Stream live quote updates over WebSocket.
    Query params:
      - tickers: comma-separated list (required)
      - interval: seconds between polls (optional, clamped)
    """
    tickers = _parse_ws_tickers(websocket.query_params.get("tickers", ""))
    if not tickers:
        await websocket.close(code=1008, reason="Missing tickers query parameter")
        return

    if len(tickers) > WS_MAX_TICKERS:
        await websocket.close(code=1008, reason=f"Too many tickers (max {WS_MAX_TICKERS})")
        return

    try:
        requested_interval = float(websocket.query_params.get("interval", WS_DEFAULT_INTERVAL_SECONDS))
    except Exception:
        requested_interval = WS_DEFAULT_INTERVAL_SECONDS

    interval_seconds = max(2.0, min(requested_interval, 60.0))
    await websocket.accept()

    last_sent_prices: dict[str, float] = {}

    try:
        while True:
            quotes = get_quotes_batch_live(tickers)
            changed_quotes = {}

            for ticker, quote in quotes.items():
                price = quote.get("price")
                if price is None:
                    continue
                prev = last_sent_prices.get(ticker)
                if prev is None or float(price) != float(prev):
                    changed_quotes[ticker] = quote
                    last_sent_prices[ticker] = float(price)

            if changed_quotes:
                await websocket.send_json(
                    {
                        "type": "price_update",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "quotes": changed_quotes,
                    }
                )

            await asyncio.sleep(interval_seconds)
    except WebSocketDisconnect:
        return


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
