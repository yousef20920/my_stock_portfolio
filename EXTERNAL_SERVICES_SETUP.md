# External Services & Tools Setup Guide

This document outlines the external services, APIs, and local tools required to build the Portfolio Intelligence App, including how to access them, free tier limitations, and how they integrate into the application.

---

## 1. Market Data: Polygon.io

**Purpose:** Provides real-time and historical stock quotes, candlestick data (daily/minute bars), and company profiles.

- **How to get access:**
  1. Go to [Polygon.io](https://polygon.io/) and click "Sign Up".
  2. Create an account and verify your email.
  3. Navigate to your Dashboard > API Keys to generate your free API key.

- **Free Tier Limits (Basic Plan):**
  - **5 API requests per minute.**
  - Access to 2 years of historical daily aggregates.
  - End-of-Day (EOD) data (15-minute delayed in some contexts or previous day closes).
  - Fine for a personal app if you cache responses and don't make concurrent spam requests.

- **Integration note:** When making requests from the FastAPI backend, you'll pass this key as a query parameter `?apiKey=YOUR_KEY` or as a Bearer token in the `Authorization` header.

## 2. Fundamentals: Financial Modeling Prep (FMP)

**Purpose:** Provides company financial statements (Income Statement, Balance Sheet, Cash Flow), ratios, and key company fundamentals.

- **How to get access:**
  1. Go to [Financial Modeling Prep](https://site.financialmodelingprep.com/) and create a free account.
  2. Once logged in, your API Key will be visible on the main Dashboard.

- **Free Tier Limits:**
  - **250 API requests per day.**
  - Up to 5 years of historical financial data (US exchanges only).
  - 500MB trailing 30-day bandwidth limit.
- *Note: To get earnings call transcripts, you might need a Premium plan depending on the endpoint.*

- **Integration note:** You'll append the key to your requests: `?apikey=YOUR_KEY`.

## 3. News & Real-Time Search: Tavily

**Purpose:** Powers market/stock news retrieval and AI web-search context.

- **How to get access:**
  1. Go to [Tavily](https://tavily.com/) and create an account.
  2. Generate an API key from the dashboard.

- **Integration note:** Backend calls Tavily Search API (`/search`) with `topic="news"` for market and ticker headlines.

## 4. Filings: SEC EDGAR REST API

**Purpose:** The source of truth for 10-K, 10-Q, and 8-K filings.

- **How to get access:**
  - **No API key is required.** The SEC provides this data publicly and for free.

- **Usage Requirements:**
  - You **must** provide a `User-Agent` header with every request.
  - The format must uniquely identify your application and include a contact email.
  - **Example:** `User-Agent: YourName PortfolioApp/1.0 (your.email@example.com)`
  - **Rate Limit:** Maximum of 10 requests per second. Exceeding this will result in a 429 error and a temporary IP block.

- **Integration note:** Use Python's `httpx` or `requests` library in the backend to fetch JSON data from `data.sec.gov` or HTML/TXT from `www.sec.gov/Archives`.

## 5. AI Provider: Anthropic (Claude) or OpenAI

**Purpose:** Powers the "AI Chat" feature, answers Q&A based on the portfolio data, and summarizes filings/earnings.

- **Recommendation:** Claude 3.5 Sonnet (Anthropic) is excellent for coding, text summarization, and strict tool-calling adherence. OpenAI (GPT-4o) is also a strong choice.
- **How to get access (Anthropic):**
  1. Go to [Anthropic Console](https://console.anthropic.com/).
  2. Add a payment method and add a small balance (e.g., $5-$10 - it is Pay-As-You-Go).
  3. Go to API Keys and generate a new key.
  
- **Integration note:** You will need to build Python functions (Tools/Functions) that fetch data from your Postgres DB or your other APIs, and provide those function definitions to the LLM so it can "call" them to answer user questions factually.

## 6. Local Infrastructure Requirements

To run this app locally, you will need to install the following tools on your Mac:

### Node.js & npm (Frontend)
- **Purpose:** Used to run the Next.js React application.
- **Installation:** Download from [nodejs.org](https://nodejs.org/) or use Homebrew: `brew install node`.
- **Command to verify:** `node -v` and `npm -v`

### Python 3.10+ (Backend & Analytics)
- **Purpose:** Runs the FastAPI server, calls the data APIs, and handles Data Science/Analytics packages (Pandas, NumPy, etc.).
- **Installation:** Use Homebrew (`brew install python@3.11`) or download from [python.org](https://python.org/).
- **Dependency Management:** Recommended to use `venv`, `poetry`, or `uv` to manage Python packages locally.

### PostgreSQL (Database)
- **Purpose:** Stores portfolio holdings, cached company data, transaction history, and chat logs.
- **Installation (Mac):** 
  - The easiest local route is [Postgres.app](https://postgresapp.com/).
  - Alternatively, use Homebrew: `brew install postgresql` and start it with `brew services start postgresql`.
- **Viewing Data:** Download [Postico](https://eggerapps.at/postico2/) or [DBeaver](https://dbeaver.io/) for a nice graphical interface to view your tables.

---

## Environment Variables (.env Template)

Once you gather your keys, you will create a `.env` file in your backend folder that looks something like this:

```env
# API Keys
POLYGON_API_KEY=your_polygon_key_here
FMP_API_KEY=your_fmp_key_here
TAVILY_API_KEY=your_tavily_key_here
ANTHROPIC_API_KEY=your_anthropic_key_here

# SEC Identification
SEC_USER_AGENT="MyName PortfolioApp/1.0 (me@example.com)"

# Database
DATABASE_URL=postgresql://localhost:5432/portfolio_app
```
