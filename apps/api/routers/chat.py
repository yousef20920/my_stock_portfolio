from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict, Any
import os
from services.ai import (
    chat_with_tools,
    get_stock_ai_summary,
    get_stock_news_ai_summary,
    get_portfolio_ai_summary,
    get_market_news_ai_summary,
    get_portfolio_improvement_advice,
)
from services.news import get_news, get_trending_market_news

router = APIRouter(prefix="/chat", tags=["AI Chat"])

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    sandbox_id: str | None = None

class ChatResponse(BaseModel):
    reply: str

@router.post("/", response_model=ChatResponse)
def run_chat(request: ChatRequest):
    """
    Run an interactive chat with the AI, enabling it to call tools 
    like get_stock_quote, get_portfolio, etc.
    """
    # Convert Pydantic messages to backend AI message format
    ai_msgs = []
    for msg in request.messages:
        ai_msgs.append({
            "role": msg.role,
            "content": msg.content
        })
        
    ai_reply_text = chat_with_tools(ai_msgs, sandbox_id=request.sandbox_id)
    
    return ChatResponse(reply=ai_reply_text)

@router.get("/summary/portfolio")
def summarize_portfolio():
    """Generates an AI summary of the user's current portfolio."""
    return {"summary": get_portfolio_ai_summary()}

@router.get("/summary/stock/{ticker}")
def summarize_stock(ticker: str):
    """Generates an AI summary for a specific stock ticker."""
    return {"summary": get_stock_ai_summary(ticker)}


@router.get("/summary/stock-news/{ticker}")
def summarize_stock_news(ticker: str):
    """Generates a concise AI stock-news brief for a specific ticker."""
    try:
        summary = get_stock_news_ai_summary(ticker)
        if summary and summary.strip():
            return {"summary": summary}
    except Exception:
        pass

    articles = get_news(ticker.upper(), limit=5)
    if not articles:
        return {"summary": f"No recent {ticker.upper()} news available right now."}

    lines = [
        f"Headline: {ticker.upper()} latest headlines",
        "Why it matters: Recent news can shift near-term sentiment and volatility.",
        "Near-term watchlist:",
    ]
    for item in articles[:5]:
        lines.append(f"- {item.get('title', 'Untitled')} ({item.get('source', 'Web')})")
    return {"summary": "\n".join(lines)}


@router.get("/summary/market-news")
def summarize_market_news():
    """Generates a concise AI explanation for today's market move."""
    try:
        summary = get_market_news_ai_summary()
        if summary and summary.strip():
            return {"summary": summary}
    except Exception:
        pass

    articles = get_trending_market_news(limit=6)
    if not articles:
        return {"summary": "Mixed: No fresh market headlines are available right now, so today's move is inconclusive."}

    top_titles = [str(item.get("title") or "Untitled") for item in articles[:3]]
    driver_text = "; ".join(top_titles)
    return {"summary": f"Mixed: Today's move appears driven by {driver_text}."}


@router.get("/advice/portfolio")
def portfolio_advice():
    """Generates actionable AI portfolio improvement and diversification advice."""
    return {"advice": get_portfolio_improvement_advice()}


@router.get("/capabilities")
def chat_capabilities():
    """Returns AI chat integration capabilities (e.g., MCP ideas connector)."""
    return {"mcp_enabled": bool(os.getenv("MCP_IDEAS_URL", "").strip())}
