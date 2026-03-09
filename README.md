# Portfolio Intelligence App

A personal AI-powered portfolio tracker and research app.

This project is for **local use on my own machine**. It is not a production app. The goal is to have one place to:

* track my holdings
* monitor news and filings
* ask AI questions about my portfolio
* understand what changed and why
* run simple risk analytics like Monte Carlo

---

## Goal

This app is **not** a stock-picking bot.

It is a **portfolio intelligence app** that helps me:

* see my portfolio in one dashboard
* track performance and allocation
* read important news for my holdings
* summarize filings and earnings updates
* ask questions like:

  * What happened to my portfolio today?
  * Which holdings had important news?
  * What changed in the latest earnings?
  * What are the biggest risks in my portfolio?
* run portfolio simulations and basic quant analysis

---

## Product Principles

* Use **real financial data**
* Use AI to **explain and summarize**, not invent facts
* Keep the app **simple and reliable**
* Build for **personal use**, not enterprise scale
* Prefer a clean local architecture over overengineering

---

## Recommended Stack

### Frontend

* **React**
* **Next.js**
* **TypeScript**
* **Tailwind CSS**
* **shadcn/ui**
* **Recharts**

### Backend

* **Python**
* **FastAPI**

### Storage

* **PostgreSQL**
* optional: **Redis** for caching

### AI

* **OpenAI API** with tool calling

### Quant / Analytics

* **NumPy**
* **Pandas**
* **SciPy**
* **scikit-learn**

---

## Why This Stack

### Why React + Next.js

This app is a dashboard product.

I need:

* portfolio views
* charts
* tables
* stock pages
* AI chat
* filters and clean UI

React + Next.js is the easiest way to build a polished web interface for that.

### Why Python + FastAPI

The backend needs to do:

* call finance APIs
* process news and filings
* run Monte Carlo simulations
* calculate risk metrics
* power the AI tool layer

Python is the best fit for analytics and AI workflows.

### Why not Go first

Go is great for high-performance infrastructure, but this project is a personal app. The bottleneck is not raw performance. The bottleneck is building the right features quickly and reliably.

### Why not LangChain first

LangChain is optional. For this app, simple tool calling with clean Python functions is better than adding a heavy framework too early.

---

## Data Providers

### 1. Market Data

Use **Polygon / Massive** for:

* quotes
* candles
* historical price data
* watchlist and chart data

### 2. Fundamentals

Use **Financial Modeling Prep (FMP)** for:

* company financials
* ratios
* profiles
* transcripts
* news
* filings metadata

### 3. Filings Source of Truth

Use **SEC EDGAR** for:

* 10-K
* 10-Q
* 8-K
* official filing data

---

## Simple App Architecture

### Frontend

React / Next.js app with:

* portfolio dashboard
* holdings table
* stock detail page
* AI chat panel
* risk page

### Backend

FastAPI app with endpoints for:

* portfolio holdings
* quotes and charts
* stock fundamentals
* filings and news
* AI chat
* Monte Carlo simulation

### Database

Postgres tables for:

* holdings
* transactions
* cached company data
* news events
* filings
* AI chat history

---

## MVP Features

### 1. Portfolio Dashboard

Show:

* holdings
* current value
* gain/loss
* allocation by stock
* allocation by sector
* biggest movers
* recent news for holdings

### 2. Holding Detail Page

Show:

* quote and chart
* key financial metrics
* recent news
* recent filings
* transcript summary
* AI Q&A for this stock

### 3. Portfolio AI Chat

Questions like:

* What happened to my portfolio today?
* Which holdings had important news?
* What changed this week?
* Which holding has the biggest risk?
* Am I too concentrated in one sector?

### 4. Risk Page

Show:

* concentration
* volatility
* correlation
* drawdown
* Monte Carlo simulation

---

## AI Design

The AI should be a **tool-using analyst**, not a guessing chatbot.

It should call tools like:

* get holdings
* get portfolio performance
* get stock quote
* get chart data
* get financials
* get filings
* get news
* run Monte Carlo
* explain portfolio changes

### Rule

The AI should never pretend to know live market facts without calling the data layer.

---

## Suggested Backend Endpoints

### Portfolio

* `GET /portfolio`
* `POST /portfolio/holdings`
* `PATCH /portfolio/holdings/{id}`
* `DELETE /portfolio/holdings/{id}`

### Stocks

* `GET /stocks/{ticker}/quote`
* `GET /stocks/{ticker}/chart`
* `GET /stocks/{ticker}/financials`
* `GET /stocks/{ticker}/news`
* `GET /stocks/{ticker}/filings`

### AI

* `POST /ai/chat`
* `POST /ai/portfolio-summary`
* `POST /ai/stock-summary`

### Analytics

* `POST /analytics/monte-carlo`
* `GET /analytics/risk`

---

## Suggested Database Tables

### `holdings`

* id
* ticker
* quantity
* avg_cost
* thesis
* created_at

### `transactions`

* id
* ticker
* side
* quantity
* price
* executed_at

### `company_cache`

* ticker
* profile_json
* fundamentals_json
* updated_at

### `news_events`

* id
* ticker
* title
* summary
* source
* published_at
* url

### `filings`

* id
* ticker
* form_type
* filed_at
* source_url
* summary

### `chat_history`

* id
* role
* content
* created_at

---

## Recommended Folder Structure

```text
/apps
  /web          # Next.js frontend
  /api          # FastAPI backend
/services
  /market-data
  /fundamentals
  /filings
  /news
  /analytics
  /ai
```

---

## Suggested Development Plan

### Phase 1

* set up repo
* create FastAPI backend
* create Next.js frontend
* add holdings CRUD
* show portfolio dashboard

### Phase 2

* integrate market data API
* integrate fundamentals API
* add stock detail page
* add news and filings

### Phase 3

* add AI chat with tool calling
* add stock summaries
* add portfolio summaries

### Phase 4

* add Monte Carlo
* add correlation and concentration analysis
* improve risk dashboard

---

## What to Keep Out for Now

Do not add yet:

* authentication
* multi-user support
* complicated permissions
* mobile app
* broker integrations
* advanced microservices
* heavy LangChain architecture
* too many quant models

Keep it focused and local.

---

## Personal Build Recommendation

If I were building this for myself, I would use:

* **Next.js + React** for frontend
* **FastAPI** for backend
* **Postgres** for storage
* **Claude API** for AI chat and summaries
* **Polygon / Massive** for market data
* **FMP** for fundamentals, transcripts, and news
* **SEC EDGAR** for filing verification
* **NumPy / Pandas / SciPy** for analytics

That is enough to build a very strong personal portfolio intelligence app.

---

## Product Thesis

The best version of this app is not:

> an AI that magically predicts stocks

The best version is:

> an app that helps me understand my portfolio, my risks, and what changed using real data and AI explanations

---

## Next Step

Use this README as the build spec for Claude, then start by generating:

1. monorepo folder structure
2. FastAPI backend skeleton
3. Next.js frontend skeleton
4. Postgres schema
5. first API integrations
