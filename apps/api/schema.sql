-- Database Schema for Portfolio Intelligence App

-- Holds user stock positions
CREATE TABLE IF NOT EXISTS holdings (
    id SERIAL PRIMARY KEY,
    ticker VARCHAR(10) NOT NULL UNIQUE,
    quantity NUMERIC(15, 6) DEFAULT 0,
    avg_cost NUMERIC(15, 6) DEFAULT 0,
    thesis TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Holds individual buy/sell actions
CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    ticker VARCHAR(10) NOT NULL,
    side VARCHAR(10) NOT NULL CHECK (side IN ('BUY', 'SELL')),
    quantity NUMERIC(15, 6) NOT NULL,
    price NUMERIC(15, 6) NOT NULL,
    executed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Caches data from FMP/Polygon to avoid rate limits
CREATE TABLE IF NOT EXISTS company_cache (
    ticker VARCHAR(10) PRIMARY KEY,
    profile_json JSONB,
    fundamentals_json JSONB,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Caches news articles relevant to holdings
CREATE TABLE IF NOT EXISTS news_events (
    id SERIAL PRIMARY KEY,
    ticker VARCHAR(10) NOT NULL,
    title TEXT NOT NULL,
    summary TEXT,
    source VARCHAR(255),
    published_at TIMESTAMP WITH TIME ZONE,
    url TEXT UNIQUE
);

-- Caches filings from SEC EDGAR
CREATE TABLE IF NOT EXISTS filings (
    id SERIAL PRIMARY KEY,
    ticker VARCHAR(10) NOT NULL,
    form_type VARCHAR(20) NOT NULL,
    filed_at TIMESTAMP WITH TIME ZONE,
    source_url TEXT UNIQUE,
    summary TEXT
);

-- Keeps the chat thread history
CREATE TABLE IF NOT EXISTS chat_history (
    id SERIAL PRIMARY KEY,
    role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
