"""
Pydantic models for request/response validation.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


# --- Holdings ---

class HoldingCreate(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=10, description="Stock ticker symbol")
    quantity: float = Field(..., gt=0, description="Number of shares")
    avg_cost: float = Field(..., gt=0, description="Average cost per share")
    thesis: Optional[str] = Field(None, description="Investment thesis / why you bought")


class HoldingUpdate(BaseModel):
    quantity: Optional[float] = Field(None, gt=0)
    avg_cost: Optional[float] = Field(None, gt=0)
    thesis: Optional[str] = None


class HoldingResponse(BaseModel):
    id: int
    ticker: str
    quantity: float
    avg_cost: float
    thesis: Optional[str]
    created_at: datetime

    # Enrichment fields (filled from market data)
    current_price: Optional[float] = None
    market_value: Optional[float] = None
    cost_basis: Optional[float] = None
    gain_loss: Optional[float] = None
    gain_loss_pct: Optional[float] = None
    daily_gain_loss: Optional[float] = None
    daily_gain_loss_pct: Optional[float] = None
    market_source: Optional[str] = None


class PortfolioSummary(BaseModel):
    total_value: float = 0
    total_cost: float = 0
    total_gain_loss: float = 0
    total_gain_loss_pct: float = 0
    total_daily_gain_loss: float = 0
    total_daily_gain_loss_pct: float = 0
    holdings: list[HoldingResponse] = []
