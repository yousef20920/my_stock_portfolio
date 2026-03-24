"""
State-aware sandbox session store for non-destructive what-if simulations.

This store is intentionally separate from production holdings and is only used for
sandbox analytics + AI-controlled scenario mutations.
"""

from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

from services.analytics import _load_portfolio_positions, run_sandbox_analytics


_SANDBOX_LOCK = Lock()
_SANDBOX_STORE: dict[str, dict] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_weight_input(weight: float) -> float:
    value = float(weight)
    if value > 1:
        value = value / 100.0
    return value


def _normalize_allocations(allocations: list[dict]) -> list[dict]:
    raw: dict[str, float] = {}

    for row in allocations:
        ticker = str(row.get("ticker", "")).upper().strip()
        if not ticker:
            continue

        weight = row.get("weight")
        if weight is None:
            continue

        try:
            normalized = _normalize_weight_input(float(weight))
        except Exception:
            continue

        if normalized <= 0:
            continue

        raw[ticker] = raw.get(ticker, 0.0) + normalized

    total = float(sum(raw.values()))
    if total <= 0:
        return []

    return [{"ticker": ticker, "weight": weight / total} for ticker, weight in raw.items()]


def _serialize_session(session: dict) -> dict:
    return {
        "sandbox_id": session["id"],
        "created_at": session["created_at"],
        "updated_at": session["updated_at"],
        "base_portfolio_value": round(float(session["base_portfolio_value"]), 2),
        "allocations": [
            {
                "ticker": str(item["ticker"]).upper(),
                "weight": round(float(item["weight"]) * 100, 6),
            }
            for item in session.get("allocations", [])
        ],
        "shocks": session.get("shocks", []),
    }


def _require_session(sandbox_id: str) -> dict:
    sid = str(sandbox_id).strip()
    if not sid:
        raise ValueError("Sandbox id is required")

    session = _SANDBOX_STORE.get(sid)
    if not session:
        raise ValueError("Sandbox session not found")

    return session


def create_sandbox_session(base_portfolio_value: float | None = None) -> dict:
    positions, live_value = _load_portfolio_positions()
    allocations = [{"ticker": pos["ticker"], "weight": float(pos.get("weight", 0.0))} for pos in positions if pos.get("weight", 0) > 0]

    if base_portfolio_value is None or float(base_portfolio_value) <= 0:
        base_value = float(live_value if live_value > 0 else 10000.0)
    else:
        base_value = float(base_portfolio_value)

    sid = uuid4().hex
    now = _now_iso()

    session = {
        "id": sid,
        "created_at": now,
        "updated_at": now,
        "base_portfolio_value": base_value,
        "allocations": allocations,
        "shocks": [],
    }

    with _SANDBOX_LOCK:
        _SANDBOX_STORE[sid] = session

    return _serialize_session(session)


def get_sandbox_state(sandbox_id: str) -> dict:
    with _SANDBOX_LOCK:
        session = dict(_require_session(sandbox_id))
    return _serialize_session(session)


def set_sandbox_holdings(sandbox_id: str, allocations: list[dict], replace: bool = True) -> dict:
    normalized = _normalize_allocations(allocations)
    if not normalized:
        raise ValueError("Sandbox allocations must contain at least one positive weight")

    with _SANDBOX_LOCK:
        session = _require_session(sandbox_id)

        if replace:
            session["allocations"] = normalized
        else:
            merged = {str(item["ticker"]).upper(): float(item["weight"]) for item in session.get("allocations", [])}
            for item in normalized:
                merged[str(item["ticker"]).upper()] = float(item["weight"])
            merged_rows = [{"ticker": ticker, "weight": weight} for ticker, weight in merged.items()]
            session["allocations"] = _normalize_allocations(merged_rows)

        session["updated_at"] = _now_iso()
        snapshot = dict(session)

    return _serialize_session(snapshot)


def set_sandbox_macro(
    sandbox_id: str,
    ticker: str,
    target_price: float | None = None,
    pct_change: float | None = None,
    clear: bool = False,
) -> dict:
    t = str(ticker).upper().strip()
    if not t:
        raise ValueError("Ticker is required for sandbox macro shock")

    with _SANDBOX_LOCK:
        session = _require_session(sandbox_id)
        shocks: list[dict] = [dict(s) for s in session.get("shocks", [])]
        by_ticker = {str(s.get("ticker", "")).upper(): s for s in shocks}

        if clear:
            by_ticker.pop(t, None)
        else:
            payload: dict = {"ticker": t}
            if target_price is not None:
                payload["target_price"] = float(target_price)
            if pct_change is not None:
                payload["pct_change"] = float(pct_change)

            if "target_price" not in payload and "pct_change" not in payload:
                raise ValueError("Provide target_price or pct_change for sandbox macro shock")

            by_ticker[t] = payload

        session["shocks"] = list(by_ticker.values())
        session["updated_at"] = _now_iso()
        snapshot = dict(session)

    return _serialize_session(snapshot)


def get_sandbox_metrics(sandbox_id: str, days: int = 252, simulations: int = 1500) -> dict:
    with _SANDBOX_LOCK:
        session = dict(_require_session(sandbox_id))

    result = run_sandbox_analytics(
        allocations=session.get("allocations", []),
        days=max(30, min(int(days), 2520)),
        simulations=max(200, min(int(simulations), 10000)),
        base_portfolio_value=float(session.get("base_portfolio_value") or 0),
        shocks=session.get("shocks", []),
    )

    result["sandbox"]["sandbox_id"] = session["id"]
    result["sandbox"]["updated_at"] = session["updated_at"]
    return result
