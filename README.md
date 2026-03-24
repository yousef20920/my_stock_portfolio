# Portfolio Intelligence

Portfolio Intelligence is a full-stack personal investing platform for tracking holdings, analyzing risk, and exploring market narratives with an AI assistant.

It combines a FastAPI backend, a Next.js dashboard, live market data, and tool-calling AI to support day-to-day portfolio decision workflows.

## Why This Project

Most retail portfolio apps are either:
- static trackers with limited analytics, or
- broker tools with little customization and weak explainability.

This project is a custom, engineering-first alternative focused on:
- real-time portfolio visibility,
- quantitative risk analytics,
- what-if scenario testing,
- and explainable AI assistance that can call app tools.

## Core Features

- Holdings CRUD with live quote enrichment
- Portfolio summary metrics (value, total P/L, daily move)
- Streaming prices over WebSockets (no page refresh)
- Market snapshot cards (Oil, Gold, Silver, S&P 500)
- Holdings sorting and bulk inline editing
- Sector/category allocation with ticker drilldown
- Risk analytics dashboard (concentration, volatility, VaR/CVaR, Sharpe)
- Monte Carlo simulation for forward portfolio outcomes
- Mean-Variance Optimization (efficient frontier + target weights)
- Sandbox mode for non-destructive allocation and macro-shock testing
- Stateful sandbox sessions (create/load/update/delete)
- Long-term investment projection calculator (5/10/20/30 years)
- Market and ticker news feeds (Tavily-backed)
- SEC filings browser (EDGAR)
- AI market brief and AI stock-news summaries
- Unified AI chat panel with persistent local chat history
- Optional MCP connector for external investment-idea tools

## Tech Stack

- Frontend: Next.js (App Router), TypeScript, Tailwind, Recharts
- Backend: FastAPI, Python
- Database: PostgreSQL (`psycopg2`)
- AI: OpenAI tool-calling through backend services
- Data providers: Yahoo (primary quotes/history), FMP (fundamentals/calendar), Tavily (news/search), SEC EDGAR, Polygon fallback

## Architecture

```text
apps/
  api/    FastAPI backend (portfolio, analytics, AI tools, websocket stream)
  web/    Next.js frontend (dashboard, charts, chat, modals)
```

High-level flow:
1. Frontend calls REST endpoints for portfolio, analytics, and news.
2. Frontend opens `WS /ws/prices` for incremental quote updates.
3. Backend aggregates market/fundamental/news/filings providers.
4. AI chat uses backend tool functions to ground responses in app data.

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- PostgreSQL running locally

### 1) Backend Setup

```bash
cd apps/api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create `apps/api/.env`:

```env
DATABASE_URL=postgresql://localhost:5432/portfolio_app
POLYGON_API_KEY=...
FMP_API_KEY=...
TAVILY_API_KEY=...
SEC_USER_AGENT="YourName PortfolioApp/1.0 (you@example.com)"
OPENAI_API_KEY=...

# Optional tuning
OPENAI_MODEL=gpt-5.4
OPENAI_FALLBACK_MODELS=gpt-5,gpt-4.1
OPENAI_TIMEOUT_SECONDS=60
AI_CONTEXT_TTL_SECONDS=300
AI_CONTEXT_MONTE_SIMULATIONS=600
MCP_IDEAS_URL=
WS_PRICE_INTERVAL_SECONDS=8
WS_MAX_TICKERS=120
YAHOO_BATCH_ENABLED=false
CORS_ALLOW_ORIGINS=
```

Initialize schema:

```bash
psql postgresql://localhost:5432/portfolio_app -f schema.sql
```

Run backend:

```bash
uvicorn main:app --reload --port 8000
```

### 2) Frontend Setup

```bash
cd apps/web
npm install
```

Optional `apps/web/.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Run frontend:

```bash
npm run dev
```

Open: `http://localhost:3000`

### 3) One-Command Local Run (Optional)

From repo root:

```bash
./run.sh
```

This starts backend and frontend together, frees busy ports `8000/3000`, and binds to your LAN IP for phone/device testing.

## API Surface (Main Endpoints)

Portfolio:
- `GET /portfolio/`
- `POST /portfolio/holdings`
- `PATCH /portfolio/holdings/{holding_id}`
- `DELETE /portfolio/holdings/{holding_id}`

Stocks and market:
- `GET /stocks/{ticker}/detail`
- `GET /stocks/{ticker}/quote`
- `GET /stocks/{ticker}/history`
- `GET /stocks/{ticker}/profile`
- `GET /stocks/{ticker}/metrics`
- `GET /stocks/{ticker}/news`
- `GET /stocks/{ticker}/filings`
- `GET /market/commodities`
- `GET /market/news/trending`
- `GET /market/calendar/major`

Portfolio analytics:
- `GET /portfolio/allocation/sectors`
- `GET /analytics/risk`
- `POST /analytics/monte-carlo`
- `GET /analytics/mvo`
- `POST /analytics/sandbox/run`
- `POST /analytics/investment-policy`

Sandbox state:
- `POST /sandbox/session`
- `GET /sandbox/{sandbox_id}`
- `PUT /sandbox/{sandbox_id}/holdings`
- `POST /sandbox/{sandbox_id}/macro`
- `GET /sandbox/{sandbox_id}/metrics`

AI:
- `POST /chat/`
- `GET /chat/summary/portfolio`
- `GET /chat/summary/stock/{ticker}`
- `GET /chat/summary/stock-news/{ticker}`
- `GET /chat/summary/market-news`
- `GET /chat/advice/portfolio`
- `GET /chat/capabilities`

Realtime:
- `WS /ws/prices?tickers=AAPL,MSFT,CL=F&interval=8`

## AI Chat Notes

The dashboard uses a unified AI chat panel that can access app context (portfolio, risk, Monte Carlo, sector mix, market/news context) and call backend tools for grounded responses.

- Chat history is persisted in browser `localStorage`.
- Optional MCP integration adds `get_mcp_investment_ideas` when `MCP_IDEAS_URL` is configured.
- `GET /chat/capabilities` returns whether MCP is enabled.

## News Refresh Behavior

Trending market headlines are cycle-cached server-side to avoid unnecessary refetching.

Refresh windows:
- Each US trading day at/after 1:00 PM ET
- Sunday evening at/after 10:00 PM ET

Outside those windows, dashboard refreshes serve cached headlines.

## Resume-Ready Highlights

If you want concise resume bullets, these are accurate for this codebase:

- Built a full-stack portfolio intelligence platform (Next.js + FastAPI + PostgreSQL) with live quote streaming via WebSockets and interactive analytics dashboards.
- Implemented quantitative portfolio risk tooling (VaR/CVaR, Sharpe, Monte Carlo simulation, and MVO efficient frontier optimization) plus non-destructive sandbox scenario testing.
- Integrated tool-calling AI workflows with market/news/filings data sources to generate grounded portfolio summaries, stock briefs, and actionable investment insights.

## Limitations

- Intended for local/personal use; not production-hardened.
- Relies on external API quotas and availability.
- AI output is advisory and not financial advice.

## External Service Setup

See [EXTERNAL_SERVICES_SETUP.md](./EXTERNAL_SERVICES_SETUP.md) for provider onboarding, keys, and local infrastructure notes.

## License

No license file is currently included. Add one before public distribution if needed.
