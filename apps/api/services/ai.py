import os
import json
from datetime import datetime, timedelta, timezone
from openai import OpenAI
from dotenv import load_dotenv
import httpx
from pathlib import Path

from services.market_data import get_quote, get_price_history, get_quotes_batch
from services.fundamentals import get_company_profile, get_key_metrics
from services.news import get_news, get_trending_market_news, get_portfolio_news, get_market_news_cycle_id
from services.market_calendar import get_major_market_dates
from services.tavily import tavily_search
from services.app_cache import get_cache, set_cache
from services.analytics import (
    get_portfolio_risk_analysis,
    run_monte_carlo_simulation,
    get_portfolio_sector_allocation,
)
from services.sandbox import (
    set_sandbox_holdings,
    set_sandbox_macro,
    get_sandbox_metrics,
)
from services.filings import get_filings
from routers.portfolio import get_portfolio

_API_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=_API_ENV_PATH)

DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4")
FALLBACK_MODELS = [
    model.strip()
    for model in os.getenv("OPENAI_FALLBACK_MODELS", "gpt-5,gpt-4.1").split(",")
    if model.strip()
]
OPENAI_TIMEOUT_SECONDS = max(10, int(os.getenv("OPENAI_TIMEOUT_SECONDS", "60")))
CONTEXT_TTL_SECONDS = int(os.getenv("AI_CONTEXT_TTL_SECONDS", "300"))
AI_CONTEXT_MONTE_SIMULATIONS = max(300, int(os.getenv("AI_CONTEXT_MONTE_SIMULATIONS", "600")))
_CONTEXT_CACHE: dict = {"expires_at": datetime(1970, 1, 1, tzinfo=timezone.utc), "payload": None}
MCP_IDEAS_URL = os.getenv("MCP_IDEAS_URL", "").strip()


def _get_openai_client() -> OpenAI | None:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None
    return OpenAI(api_key=api_key)

# Define the tools available to the AI
TOOLS = [
    {
        "name": "get_stock_quote",
        "description": "Get the current live stock quote/price and daily change for a given ticker symbol.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "The stock ticker symbol, e.g., AAPL"}
            },
            "required": ["ticker"]
        }
    },
    {
        "name": "get_company_profile",
        "description": "Get the basic company profile, description, sector, and industry for a ticker.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "The stock ticker symbol, e.g., AAPL"}
            },
            "required": ["ticker"]
        }
    },
    {
        "name": "get_key_metrics",
        "description": "Get key financial metrics for a company, such as P/E ratio, ROE, debt to equity, EV/EBITDA, etc.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "The stock ticker symbol, e.g., AAPL"}
            },
            "required": ["ticker"]
        }
    },
    {
        "name": "get_stock_news",
        "description": "Get recent news articles for a specific stock ticker.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "The stock ticker symbol, e.g., AAPL"},
                "limit": {"type": "integer", "description": "Number of articles to return (max 10)", "default": 5}
            },
            "required": ["ticker"]
        }
    },
    {
        "name": "get_stock_filings",
        "description": "Get recent SEC filings for a stock ticker.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "The stock ticker symbol, e.g., AAPL"},
                "limit": {"type": "integer", "description": "Number of filings to return (max 20)", "default": 8}
            },
            "required": ["ticker"]
        }
    },
    {
        "name": "get_stock_history",
        "description": "Get historical price points for a stock ticker for charting and trend analysis.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "The stock ticker symbol, e.g., AAPL"},
                "period": {"type": "string", "description": "History range, e.g., 1mo, 3mo, 6mo, 1y, 5y, max", "default": "6mo"},
                "interval": {"type": "string", "description": "Sampling interval, e.g., 1d, 1wk, 1mo", "default": "1d"}
            },
            "required": ["ticker"]
        }
    },
    {
        "name": "get_portfolio",
        "description": "Get the user's current portfolio holdings, including total value, cost basis, gain/loss, and a list of all stocks they own.",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    },
    {
        "name": "get_portfolio_sector_allocation",
        "description": "Get portfolio allocation grouped by sector/category with weights and ticker breakdown.",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    },
    {
        "name": "get_commodities_snapshot",
        "description": "Get latest Oil, Gold, and Silver quotes and daily changes.",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    },
    {
        "name": "get_trending_market_news",
        "description": "Get trending market-moving news headlines (macro and broad market impact).",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Number of articles to return", "default": 10}
            }
        }
    },
    {
        "name": "get_portfolio_news",
        "description": "Get recent portfolio-relevant news headlines based on current holdings.",
        "input_schema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Number of articles to return", "default": 10}
            }
        }
    },
    {
        "name": "get_major_market_dates",
        "description": "Get upcoming major macro market dates (Fed/CPI/jobs/etc.).",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Days ahead to scan (default 21).", "default": 21},
                "limit": {"type": "integer", "description": "Max events to return (default 8).", "default": 8},
            },
        },
    },
    {
        "name": "get_portfolio_risk",
        "description": "Get portfolio risk analytics including concentration metrics, correlation matrix, annualized return/volatility, Sharpe, and VaR/CVaR.",
        "input_schema": {
            "type": "object",
            "properties": {}
        }
    },
    {
        "name": "run_portfolio_monte_carlo",
        "description": "Run a Monte Carlo simulation for the current portfolio to estimate expected outcome range and probability of loss.",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Number of trading days to simulate (default 252).", "default": 252},
                "simulations": {"type": "integer", "description": "Number of simulation paths (default 1000).", "default": 1000}
            }
        }
    },
    {
        "name": "modify_sandbox_holdings",
        "description": "Modify sandbox portfolio weights without changing production holdings.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sandbox_id": {"type": "string", "description": "Sandbox session id. Optional if active sandbox context is available."},
                "allocations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "ticker": {"type": "string"},
                            "weight": {"type": "number", "description": "Weight can be decimal (0.1) or percent (10)."},
                        },
                        "required": ["ticker", "weight"],
                    },
                },
                "replace": {"type": "boolean", "default": True, "description": "When true, replaces full sandbox allocation set."},
            },
            "required": ["allocations"],
        },
    },
    {
        "name": "set_sandbox_macro",
        "description": "Apply or clear a macro shock in sandbox, such as oil to a target price.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sandbox_id": {"type": "string", "description": "Sandbox session id. Optional if active sandbox context is available."},
                "ticker": {"type": "string", "description": "Ticker to shock, e.g. CL=F"},
                "target_price": {"type": "number", "description": "Absolute target price."},
                "pct_change": {"type": "number", "description": "Relative price change (decimal or percent)."},
                "clear": {"type": "boolean", "default": False, "description": "Remove existing shock for ticker."},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_sandbox_metrics",
        "description": "Get current sandbox risk and Monte Carlo metrics.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sandbox_id": {"type": "string", "description": "Sandbox session id. Optional if active sandbox context is available."},
                "days": {"type": "integer", "default": 252},
                "simulations": {"type": "integer", "default": 1500},
            },
        },
    },
    {
        "name": "search_web",
        "description": "Search the web (Tavily) for up-to-date macro-economic events, geopolitical developments, or general financial context.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query (e.g., 'Iran war impact on oil prices' or 'Fed interest rate cuts')."},
                "max_results": {"type": "integer", "description": "Max result count (default 5, max 10).", "default": 5},
            },
            "required": ["query"]
        }
    }
]

if MCP_IDEAS_URL:
    TOOLS.append(
        {
            "name": "get_mcp_investment_ideas",
            "description": "Fetch ETF/stock investment ideas from an external MCP-connected research service.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What kind of ideas to fetch, e.g., 'defensive ETFs for 2026 rate uncertainty'."},
                    "max_results": {"type": "integer", "description": "Maximum number of ideas to return.", "default": 5},
                },
                "required": ["query"],
            },
        }
    )

def _build_ai_context_snapshot() -> dict:
    """Build a compact, app-wide context snapshot for AI replies."""
    snapshot: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        portfolio = get_portfolio().model_dump()
    except Exception as e:
        portfolio = {"error": str(e)}

    try:
        risk = get_portfolio_risk_analysis()
    except Exception as e:
        risk = {"error": str(e)}

    try:
        monte_raw = run_monte_carlo_simulation(days=252, simulations=AI_CONTEXT_MONTE_SIMULATIONS)
        monte_carlo = {
            "timestamp": monte_raw.get("timestamp"),
            "portfolio_value": monte_raw.get("portfolio_value"),
            "days": monte_raw.get("days"),
            "simulations": monte_raw.get("simulations"),
            "assumptions": monte_raw.get("assumptions"),
            "summary": monte_raw.get("summary"),
        }
    except Exception as e:
        monte_carlo = {"error": str(e)}

    try:
        sector_allocation = get_portfolio_sector_allocation()
    except Exception as e:
        sector_allocation = {"error": str(e)}

    try:
        quotes = get_quotes_batch(["CL=F", "GC=F", "SI=F", "^GSPC"])
        commodities = {
            "oil": quotes.get("CL=F"),
            "gold": quotes.get("GC=F"),
            "silver": quotes.get("SI=F"),
            "sp500": quotes.get("^GSPC"),
        }
    except Exception as e:
        commodities = {"error": str(e)}

    holdings_tickers = []
    try:
        holdings = portfolio.get("holdings", []) if isinstance(portfolio, dict) else []
        holdings_tickers = [str(h.get("ticker", "")).upper() for h in holdings if h.get("ticker")]
    except Exception:
        holdings_tickers = []

    try:
        trending_news = get_trending_market_news(limit=10)
    except Exception as e:
        trending_news = [{"error": str(e)}]

    try:
        portfolio_news = get_portfolio_news(holdings_tickers, limit=10) if holdings_tickers else []
    except Exception as e:
        portfolio_news = [{"error": str(e)}]

    # Keep snapshot compact by trimming news/article fields.
    def compact_news_item(a: dict) -> dict:
        return {
            "ticker": a.get("ticker"),
            "title": a.get("title"),
            "source": a.get("source"),
            "published_at": a.get("published_at"),
            "url": a.get("url"),
        }

    snapshot.update(
        {
            "portfolio": portfolio,
            "risk": risk,
            "monte_carlo": monte_carlo,
            "sector_allocation": sector_allocation,
            "commodities": commodities,
            "trending_market_news": [compact_news_item(a) for a in trending_news[:10] if isinstance(a, dict)],
            "portfolio_news": [compact_news_item(a) for a in portfolio_news[:10] if isinstance(a, dict)],
        }
    )

    return snapshot


def _get_cached_ai_context_snapshot(force_refresh: bool = False) -> dict:
    now = datetime.now(timezone.utc)
    expires_at = _CONTEXT_CACHE.get("expires_at", datetime(1970, 1, 1, tzinfo=timezone.utc))
    payload = _CONTEXT_CACHE.get("payload")

    if not force_refresh and payload is not None and now < expires_at:
        return payload

    snapshot = _build_ai_context_snapshot()
    _CONTEXT_CACHE["payload"] = snapshot
    _CONTEXT_CACHE["expires_at"] = now + timedelta(seconds=CONTEXT_TTL_SECONDS)
    return snapshot


def _resolve_sandbox_id(args: dict, default_sandbox_id: str | None) -> str:
    sandbox_id = str(args.get("sandbox_id") or default_sandbox_id or "").strip()
    if not sandbox_id:
        raise ValueError("Sandbox id is required for this tool. Activate Sandbox Mode and retry.")
    return sandbox_id


def execute_tool(name: str, args: dict, default_sandbox_id: str | None = None):
    try:
        if name == "get_stock_quote":
            return get_quote(args.get("ticker"))
        elif name == "get_company_profile":
            return get_company_profile(args.get("ticker"))
        elif name == "get_key_metrics":
            return get_key_metrics(args.get("ticker"))
        elif name == "get_stock_news":
            return get_news(args.get("ticker"), limit=args.get("limit", 5))
        elif name == "get_stock_filings":
            return get_filings(args.get("ticker"), limit=min(int(args.get("limit", 8)), 20))
        elif name == "get_stock_history":
            return get_price_history(
                args.get("ticker"),
                period=args.get("period", "6mo"),
                interval=args.get("interval", "1d"),
            )
        elif name == "get_portfolio":
            return get_portfolio().model_dump()
        elif name == "get_portfolio_sector_allocation":
            return get_portfolio_sector_allocation()
        elif name == "get_commodities_snapshot":
            quotes = get_quotes_batch(["CL=F", "GC=F", "SI=F", "^GSPC"])
            return {
                "oil": quotes.get("CL=F"),
                "gold": quotes.get("GC=F"),
                "silver": quotes.get("SI=F"),
                "sp500": quotes.get("^GSPC"),
            }
        elif name == "get_trending_market_news":
            return get_trending_market_news(limit=min(int(args.get("limit", 10)), 30))
        elif name == "get_portfolio_news":
            portfolio = get_portfolio().model_dump()
            holdings = portfolio.get("holdings", [])
            tickers = [str(h.get("ticker", "")).upper() for h in holdings if h.get("ticker")]
            return get_portfolio_news(tickers, limit=min(int(args.get("limit", 10)), 30))
        elif name == "get_major_market_dates":
            days = max(1, min(int(args.get("days", 21)), 60))
            limit = max(1, min(int(args.get("limit", 8)), 20))
            return get_major_market_dates(days_ahead=days, limit=limit)
        elif name == "get_portfolio_risk":
            return get_portfolio_risk_analysis()
        elif name == "run_portfolio_monte_carlo":
            days = int(args.get("days", 252))
            simulations = int(args.get("simulations", 1000))
            days = max(30, min(days, 2520))
            simulations = max(200, min(simulations, 10000))
            return run_monte_carlo_simulation(days=days, simulations=simulations)
        elif name == "modify_sandbox_holdings":
            sandbox_id = _resolve_sandbox_id(args, default_sandbox_id)
            allocations = args.get("allocations", [])
            replace = bool(args.get("replace", True))
            set_sandbox_holdings(sandbox_id=sandbox_id, allocations=allocations, replace=replace)
            days = max(30, min(int(args.get("days", 252)), 2520))
            simulations = max(200, min(int(args.get("simulations", 1500)), 10000))
            return get_sandbox_metrics(sandbox_id, days=days, simulations=simulations)
        elif name == "set_sandbox_macro":
            sandbox_id = _resolve_sandbox_id(args, default_sandbox_id)
            ticker = str(args.get("ticker", "")).upper().strip()
            if not ticker:
                return {"error": "Ticker is required."}
            target_price = args.get("target_price")
            pct_change = args.get("pct_change")
            clear = bool(args.get("clear", False))
            set_sandbox_macro(
                sandbox_id=sandbox_id,
                ticker=ticker,
                target_price=float(target_price) if target_price is not None else None,
                pct_change=float(pct_change) if pct_change is not None else None,
                clear=clear,
            )
            days = max(30, min(int(args.get("days", 252)), 2520))
            simulations = max(200, min(int(args.get("simulations", 1500)), 10000))
            return get_sandbox_metrics(sandbox_id, days=days, simulations=simulations)
        elif name == "get_sandbox_metrics":
            sandbox_id = _resolve_sandbox_id(args, default_sandbox_id)
            days = max(30, min(int(args.get("days", 252)), 2520))
            simulations = max(200, min(int(args.get("simulations", 1500)), 10000))
            return get_sandbox_metrics(sandbox_id, days=days, simulations=simulations)
        elif name == "search_web":
            max_results = max(1, min(int(args.get("max_results", 5)), 10))
            payload = tavily_search(
                str(args.get("query", "")).strip(),
                max_results=max_results,
                topic="news",
                days=10,
                include_answer=True,
            )
            results = payload.get("results", []) if isinstance(payload, dict) else []
            if not results:
                return {"error": "No results found."}
            return {
                "answer": payload.get("answer") if isinstance(payload, dict) else None,
                "results": results,
            }
        elif name == "get_mcp_investment_ideas":
            if not MCP_IDEAS_URL:
                return {"error": "MCP ideas integration is not configured on this server."}

            payload = {
                "query": str(args.get("query", "")).strip(),
                "max_results": max(1, min(int(args.get("max_results", 5)), 15)),
            }
            if not payload["query"]:
                return {"error": "Missing required field: query"}

            with httpx.Client(timeout=20.0) as client:
                resp = client.post(MCP_IDEAS_URL, json=payload)
                resp.raise_for_status()
                return resp.json()
        else:
            return {"error": f"Unknown tool: {name}"}
    except Exception as e:
        return {"error": str(e)}


def _openai_tools():
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("input_schema", {"type": "object", "properties": {}}),
            },
        }
        for tool in TOOLS
    ]


def _normalize_chat_messages(messages: list) -> list:
    normalized: list = []
    for msg in messages:
        role = str(msg.get("role", "user")).strip().lower()
        if role not in {"system", "user", "assistant"}:
            role = "user"
        content = msg.get("content", "")
        if isinstance(content, (dict, list)):
            content = json.dumps(content, default=str)
        normalized.append({"role": role, "content": str(content)})
    return normalized


def _extract_assistant_text(assistant_content) -> str:
    if assistant_content is None:
        return ""
    if isinstance(assistant_content, str):
        return assistant_content.strip()
    if isinstance(assistant_content, list):
        parts: list[str] = []
        for item in assistant_content:
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
                if text:
                    parts.append(text)
            else:
                text = str(item).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts).strip()
    return str(assistant_content).strip()


def _build_snapshot_fallback_response(snapshot: dict) -> str:
    portfolio = snapshot.get("portfolio", {}) if isinstance(snapshot, dict) else {}
    risk = snapshot.get("risk", {}) if isinstance(snapshot, dict) else {}
    monte = snapshot.get("monte_carlo", {}) if isinstance(snapshot, dict) else {}

    total_value = portfolio.get("total_value")
    holdings = portfolio.get("holdings", [])
    holdings_count = len(holdings) if isinstance(holdings, list) else portfolio.get("holdings_count")

    concentration = risk.get("concentration", {}) if isinstance(risk, dict) else {}
    risk_metrics = risk.get("risk", {}) if isinstance(risk, dict) else {}
    top_holdings = concentration.get("top_holdings", []) if isinstance(concentration, dict) else []
    monte_summary = monte.get("summary", {}) if isinstance(monte, dict) else {}

    lines: list[str] = [
        "Portfolio snapshot summary (auto-fallback):",
    ]
    if total_value is not None:
        lines.append(f"- Portfolio value: ${float(total_value):,.2f}")
    if holdings_count is not None:
        lines.append(f"- Holdings count: {holdings_count}")

    hhi = concentration.get("hhi")
    effective_holdings = concentration.get("effective_holdings")
    largest_weight = concentration.get("largest_weight")
    if hhi is not None:
        lines.append(f"- Concentration (HHI): {float(hhi):.4f}")
    if effective_holdings is not None:
        lines.append(f"- Effective holdings: {float(effective_holdings):.2f}")
    if largest_weight is not None:
        lines.append(f"- Largest weight: {float(largest_weight) * 100:.2f}%")

    annual_return = risk_metrics.get("annualized_return")
    annual_vol = risk_metrics.get("annualized_volatility")
    sharpe = risk_metrics.get("sharpe_ratio")
    var95 = risk_metrics.get("daily_var_95")
    cvar95 = risk_metrics.get("daily_cvar_95")
    if annual_return is not None:
        lines.append(f"- Annualized return: {float(annual_return) * 100:.2f}%")
    if annual_vol is not None:
        lines.append(f"- Annualized volatility: {float(annual_vol) * 100:.2f}%")
    if sharpe is not None:
        lines.append(f"- Sharpe ratio: {float(sharpe):.2f}")
    if var95 is not None:
        lines.append(f"- Daily VaR (95%): {float(var95) * 100:.2f}%")
    if cvar95 is not None:
        lines.append(f"- Daily CVaR (95%): {float(cvar95) * 100:.2f}%")

    if isinstance(top_holdings, list) and top_holdings:
        lines.append("- Top holdings by weight:")
        for h in top_holdings[:5]:
            ticker = h.get("ticker", "?")
            weight = h.get("weight")
            mv = h.get("market_value")
            if weight is None:
                lines.append(f"  - {ticker}")
            else:
                mv_text = f" (${float(mv):,.2f})" if mv is not None else ""
                lines.append(f"  - {ticker}: {float(weight) * 100:.2f}%{mv_text}")

    expected_final = monte_summary.get("expected_final_value")
    p5 = monte_summary.get("p5_final_value")
    p95 = monte_summary.get("p95_final_value")
    loss_prob = monte_summary.get("probability_of_loss")
    if expected_final is not None or p5 is not None or p95 is not None or loss_prob is not None:
        lines.append("- Monte Carlo (1y):")
        if expected_final is not None:
            lines.append(f"  - Expected final value: ${float(expected_final):,.2f}")
        if p5 is not None and p95 is not None:
            lines.append(f"  - 5th-95th percentile range: ${float(p5):,.2f} to ${float(p95):,.2f}")
        if loss_prob is not None:
            lines.append(f"  - Probability of loss: {float(loss_prob) * 100:.2f}%")

    lines.append("The AI model did not return a formatted narrative this turn, so this direct data summary was provided.")
    return "\n".join(lines)


def chat_with_tools(messages: list, sandbox_id: str | None = None) -> str:
    """
    Takes a list of external messages [{"role": "user", "content": "..."}, ...],
    sends them to OpenAI, executes tools if requested, and returns the final AI response text.
    """
    client = _get_openai_client()
    if client is None:
        return "Error: OPENAI_API_KEY is not set in the backend .env file. Please configure an OpenAI API key to use AI features."
    
    system_prompt = (
        "You are an elite, proactive, and analytical AI financial advisor. "
        "The current year is 2026. This is incredibly important. Any search results you see are grounded in the reality of 2026. Do NOT dismiss events (like wars, elections, or technology) as future hypothetical scenarios just because your internal training data stops in 2024. Trust the live web search results as absolute current facts. "
        "You have access to tools that fetch live stock quotes, company profiles, financial metrics, "
        "recent stock news, filings, historical prices, trending market news, commodities snapshots, portfolio allocation, the user's current portfolio holdings, portfolio risk analytics, and Monte Carlo simulation. You also have the `search_web` tool "
        "to look up current macro-economic events, geopolitical developments (e.g., wars in Iran, energy prices), or specific facts. "
        "You will also receive a cached full app context snapshot as an input message; use it as baseline context and refresh with tools when needed. "
        "When the user asks portfolio risk/range/downside questions, call risk and Monte Carlo tools before answering. "
        "When asked for advice or portfolio improvement, you must act definitively: "
        "1) Analyze current market conditions and geopolitical events (search the web if needed). "
        "2) Provide explicit, strategic recommendations (e.g., whether to sell a specific stock, buy more, hold, or diversify) completely backed by real data from your tools. "
        "3) If asked for buy ideas, provide specific ETF/stock tickers with a concise thesis, key risk, and suggested allocation range. "
        "4) If the MCP idea tool is available, prefer using it for idea generation and cross-check with portfolio/risk tools. "
        "5) If sandbox tools are available and an active sandbox id is provided in context, use sandbox tools for what-if simulations instead of changing live holdings. "
        "Never invent data. Try to correlate your advice directly to the user's actual holdings wherever possible. "
        "If they hold an asset positively/negatively affected by the news, point it out. "
        "Be concise, insightful, and professional. Keep responses structured and easy to scan."
    )
    
    # We will loop up to 5 times for multi-step tool calls
    MAX_TURNS = 5
    snapshot = _get_cached_ai_context_snapshot()
    context_message = {
        "role": "user",
        "content": (
            "APP_CONTEXT_SNAPSHOT_JSON:\n"
            + json.dumps(snapshot, default=str)
            + "\nUse this as current app context; call tools to refresh/expand details when needed."
            + (f"\nAPP_ACTIVE_SANDBOX_ID: {sandbox_id}" if sandbox_id else "\nAPP_ACTIVE_SANDBOX_ID: (none)")
        ),
    }
    current_messages = [
        {"role": "system", "content": system_prompt},
        context_message,
        *_normalize_chat_messages(messages.copy()),
    ]
    openai_tools = _openai_tools()
    final_text = ""
    used_tools = False
    model_candidates = [DEFAULT_MODEL, *FALLBACK_MODELS]
    
    for i in range(MAX_TURNS):
        selected_assistant_msg = None
        selected_tool_calls = []
        selected_assistant_content = ""
        last_error = None
        seen = set()

        for model_name in model_candidates:
            if model_name in seen:
                continue
            seen.add(model_name)
            try:
                response = client.chat.completions.create(
                    model=model_name,
                    max_completion_tokens=2200,
                    temperature=0.2,
                    messages=current_messages,
                    tools=openai_tools,
                    tool_choice="auto",
                    timeout=OPENAI_TIMEOUT_SECONDS,
                )
            except Exception as e:
                last_error = e
                continue

            choice = response.choices[0] if response.choices else None
            assistant_msg = choice.message if choice else None
            if assistant_msg is None:
                continue

            assistant_content = assistant_msg.content or ""
            extracted_text = _extract_assistant_text(assistant_content)
            tool_calls = assistant_msg.tool_calls or []

            # Some models may return a no-op turn (no text, no tools). Retry next model.
            if not extracted_text and not tool_calls:
                continue

            selected_assistant_msg = assistant_msg
            selected_tool_calls = tool_calls
            selected_assistant_content = assistant_content
            if extracted_text:
                final_text = extracted_text
            if tool_calls:
                used_tools = True
            break

        if selected_assistant_msg is None:
            if last_error is not None:
                return f"Error calling OpenAI model: {last_error}"
            break

        assistant_payload = {
            "role": "assistant",
            "content": selected_assistant_content,
        }
        if selected_tool_calls:
            assistant_payload["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments or "{}",
                    },
                }
                for tc in selected_tool_calls
            ]
        current_messages.append(assistant_payload)

        if not selected_tool_calls:
            break

        for tool_call in selected_tool_calls:
            raw_args = tool_call.function.arguments or "{}"
            try:
                tool_args = json.loads(raw_args)
            except Exception:
                tool_args = {}

            result = execute_tool(
                tool_call.function.name,
                tool_args,
                default_sandbox_id=sandbox_id,
            )
            current_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, default=str),
                }
            )

    if not final_text:
        if used_tools:
            # Last-chance completion with tools disabled so the model must write text.
            follow_up_messages = [
                *current_messages,
                {
                    "role": "user",
                    "content": (
                        "You already executed tools. Provide the final answer now in plain text. "
                        "Do not call more tools."
                    ),
                },
            ]

            response = None
            last_error = None
            seen = set()
            for model_name in model_candidates:
                if model_name in seen:
                    continue
                seen.add(model_name)
                try:
                    response = client.chat.completions.create(
                        model=model_name,
                        max_completion_tokens=1800,
                        temperature=0.2,
                        messages=follow_up_messages,
                        tools=openai_tools,
                        tool_choice="none",
                        timeout=OPENAI_TIMEOUT_SECONDS,
                    )
                    if response is None or not response.choices:
                        continue
                    msg = response.choices[0].message
                    candidate_text = _extract_assistant_text(msg.content)
                    if candidate_text:
                        final_text = candidate_text
                        break
                except Exception as e:
                    last_error = e

            if not final_text and last_error is not None:
                return f"Error calling OpenAI model: {last_error}"

    if not final_text:
        for msg in reversed(current_messages):
            if msg.get("role") == "assistant" and str(msg.get("content", "")).strip():
                final_text = str(msg.get("content", "")).strip()
                break

    if not final_text:
        return _build_snapshot_fallback_response(snapshot)

    return final_text.strip()

def get_stock_ai_summary(ticker: str) -> str:
    """Generates an automated AI summary for a specific stock."""
    messages = [
        {
            "role": "user", 
            "content": f"Please provide a comprehensive summary of {ticker}. Fetch its profile, current quote, key metrics, and recent news. Give me a bold headline, a short paragraph of what the company does, its current valuation state, and a brief summary of its recent news."
        }
    ]
    return chat_with_tools(messages)

def get_portfolio_ai_summary() -> str:
    """Generates an automated AI summary for the user's current portfolio."""
    messages = [
        {
            "role": "user", 
            "content": "Use get_portfolio, get_portfolio_risk, and run_portfolio_monte_carlo. Give me a concise portfolio summary with total value, best/worst performer, concentration risk, and downside risk range."
        }
    ]
    return chat_with_tools(messages)


def get_portfolio_improvement_advice() -> str:
    """Generates actionable portfolio diversification/rebalancing advice."""
    messages = [
        {
            "role": "user",
            "content": (
                "I want to improve my portfolio for better risk-adjusted returns. "
                "First call get_portfolio, get_portfolio_risk, and run_portfolio_monte_carlo "
                "with days=252 and simulations=2000. "
                "Then give me an actionable plan in plain text with these section titles exactly: "
                "Diagnosis, What to trim, Where to reallocate, Expected impact, 3-step execution plan. "
                "Formatting rules: no emojis, no markdown, no markdown tables, no decorative characters, short bullet points, and max ~500 words. "
                "Be specific, data-driven, and concise. Do not invent numbers."
            )
        }
    ]
    return chat_with_tools(messages)


def get_market_news_ai_summary() -> str:
    """Generates a concise AI explanation for why the market is up/down today."""
    cycle_id = get_market_news_cycle_id()
    cache_key = f"ai_market_news_summary_v1:{cycle_id}"
    cached = get_cache(cache_key, max_age_seconds=14 * 24 * 3600)
    if isinstance(cached, dict):
        text = str(cached.get("summary") or "").strip()
        if text:
            return text

    messages = [
        {
            "role": "user",
            "content": (
                "Call get_trending_market_news with limit=12 first. "
                "Then answer this exact question in plain text: Why is the market going up or down today? "
                "Rules: 2-4 short sentences, no markdown tables, no bullet lists. "
                "Start with exactly one of these prefixes: Up:, Down:, Mixed:. "
                "Focus on today's likely drivers from fetched headlines; avoid generic filler. "
                "If evidence is thin or conflicting, use Mixed: and say it is inconclusive."
            ),
        }
    ]
    summary = chat_with_tools(messages)
    set_cache(
        cache_key,
        {
            "summary": summary,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "cycle_id": cycle_id,
        },
    )
    return summary


def get_stock_news_ai_summary(ticker: str) -> str:
    """Generates a concise AI summary focused on stock-specific news and catalysts."""
    t = str(ticker or "").upper().strip()
    messages = [
        {
            "role": "user",
            "content": (
                f"Analyze {t}. Call get_stock_quote and get_stock_news with limit=8 first. "
                "Then provide a concise stock news brief in plain text (no markdown tables) with exactly these sections: "
                "Headline, Why it matters, Bull case, Bear case, Near-term watchlist. "
                "Keep it under ~200 words and do not invent facts."
            ),
        }
    ]
    return chat_with_tools(messages)
