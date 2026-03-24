"""
Portfolio holdings CRUD router.
Enriches holdings with real market data from Polygon when available.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__) + "/..")

from fastapi import APIRouter, HTTPException
from models import HoldingCreate, HoldingUpdate, HoldingResponse, PortfolioSummary
from db import get_cursor
from services.market_data import get_quotes_batch

router = APIRouter(prefix="/portfolio", tags=["Portfolio"])


@router.get("/", response_model=PortfolioSummary)
def get_portfolio():
    """Get all holdings with computed portfolio summary, enriched with live quotes."""
    with get_cursor() as cur:
        cur.execute("SELECT * FROM holdings ORDER BY ticker ASC")
        rows = cur.fetchall()

    if not rows:
        return PortfolioSummary()

    # Fetch live quotes for all tickers in one batch
    tickers = [row["ticker"] for row in rows]
    quotes = get_quotes_batch(tickers)

    holdings = []
    total_value = 0.0
    total_cost = 0.0
    total_daily_gain = 0.0
    total_value_prev = 0.0

    for row in rows:
        ticker = row["ticker"]
        qty = float(row["quantity"])
        avg = float(row["avg_cost"])
        cost_basis = qty * avg
        total_cost += cost_basis

        # Enrich with live market data if available
        quote = quotes.get(ticker)
        current_price = quote["price"] if quote else None
        market_value = qty * current_price if current_price else None
        gain_loss = (market_value - cost_basis) if market_value else None
        gain_loss_pct = (gain_loss / cost_basis * 100) if gain_loss is not None and cost_basis > 0 else None

        daily_gain_loss = None
        daily_gain_loss_pct = None

        if quote and "change" in quote and current_price is not None:
            daily_gain_loss = qty * quote["change"]
            daily_gain_loss_pct = quote.get("change_pct", 0.0)
            total_daily_gain += daily_gain_loss
            
        if market_value is not None:
            total_value += market_value
            # For calculating daily % on portfolio level, we need yesterday's value
            if daily_gain_loss is not None:
                total_value_prev += (market_value - daily_gain_loss)
            else:
                total_value_prev += market_value
        else:
            total_value += cost_basis  # fallback to cost basis if no quote
            total_value_prev += cost_basis

        holding = HoldingResponse(
            id=row["id"],
            ticker=ticker,
            quantity=qty,
            avg_cost=avg,
            thesis=row["thesis"],
            created_at=row["created_at"],
            current_price=current_price,
            market_value=market_value,
            cost_basis=cost_basis,
            gain_loss=gain_loss,
            gain_loss_pct=gain_loss_pct,
            daily_gain_loss=daily_gain_loss,
            daily_gain_loss_pct=daily_gain_loss_pct,
            market_source=(quote.get("source") if quote else None),
        )
        holdings.append(holding)

    portfolio_gain = total_value - total_cost
    portfolio_gain_pct = (portfolio_gain / total_cost * 100) if total_cost > 0 else 0
    portfolio_daily_gain_pct = (total_daily_gain / total_value_prev * 100) if total_value_prev > 0 else 0

    return PortfolioSummary(
        total_value=round(total_value, 2),
        total_cost=round(total_cost, 2),
        total_gain_loss=round(portfolio_gain, 2),
        total_gain_loss_pct=round(portfolio_gain_pct, 2),
        total_daily_gain_loss=round(total_daily_gain, 2),
        total_daily_gain_loss_pct=round(portfolio_daily_gain_pct, 2),
        holdings=holdings,
    )


@router.post("/holdings", response_model=HoldingResponse, status_code=201)
def create_holding(holding: HoldingCreate):
    """Add a new holding to the portfolio."""
    with get_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM holdings WHERE UPPER(ticker) = UPPER(%s)", (holding.ticker,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail=f"Holding for {holding.ticker.upper()} already exists. Use PATCH to update.")

        cur.execute(
            """
            INSERT INTO holdings (ticker, quantity, avg_cost, thesis)
            VALUES (UPPER(%s), %s, %s, %s)
            RETURNING *
            """,
            (holding.ticker, holding.quantity, holding.avg_cost, holding.thesis),
        )
        row = cur.fetchone()

    cost_basis = float(row["quantity"]) * float(row["avg_cost"])
    return HoldingResponse(
        id=row["id"],
        ticker=row["ticker"],
        quantity=float(row["quantity"]),
        avg_cost=float(row["avg_cost"]),
        thesis=row["thesis"],
        created_at=row["created_at"],
        cost_basis=cost_basis,
    )


@router.patch("/holdings/{holding_id}", response_model=HoldingResponse)
def update_holding(holding_id: int, holding: HoldingUpdate):
    """Update an existing holding (quantity, avg_cost, or thesis)."""
    with get_cursor(commit=True) as cur:
        cur.execute("SELECT * FROM holdings WHERE id = %s", (holding_id,))
        existing = cur.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Holding not found.")

        updates = {}
        if holding.quantity is not None:
            updates["quantity"] = holding.quantity
        if holding.avg_cost is not None:
            updates["avg_cost"] = holding.avg_cost
        if holding.thesis is not None:
            updates["thesis"] = holding.thesis

        if not updates:
            raise HTTPException(status_code=400, detail="No fields to update.")

        set_clause = ", ".join(f"{key} = %s" for key in updates)
        values = list(updates.values()) + [holding_id]

        cur.execute(
            f"UPDATE holdings SET {set_clause} WHERE id = %s RETURNING *",
            values,
        )
        row = cur.fetchone()

    cost_basis = float(row["quantity"]) * float(row["avg_cost"])
    return HoldingResponse(
        id=row["id"],
        ticker=row["ticker"],
        quantity=float(row["quantity"]),
        avg_cost=float(row["avg_cost"]),
        thesis=row["thesis"],
        created_at=row["created_at"],
        cost_basis=cost_basis,
    )


@router.delete("/holdings/{holding_id}", status_code=200)
def delete_holding(holding_id: int):
    """Remove a holding from the portfolio."""
    with get_cursor(commit=True) as cur:
        cur.execute("SELECT id, ticker FROM holdings WHERE id = %s", (holding_id,))
        existing = cur.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Holding not found.")

        cur.execute("DELETE FROM holdings WHERE id = %s", (holding_id,))

    return {"message": f"Holding {existing['ticker']} removed.", "id": holding_id}
