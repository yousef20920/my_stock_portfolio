"""
Unified Investment Policy Pipeline.

4-step quant workflow:
  1. Risk Parity     – inverse-volatility weighting (equal risk contribution)
  2. MVO Refinement  – Dirichlet-anchored mean-variance tilt on RP base
  3. Kelly Criterion – fractional Kelly position sizing
  4. Monte Carlo     – validation with drawdown distribution
"""

from datetime import datetime
import numpy as np
import pandas as pd

from services.analytics import (
    _build_returns_df,
    _build_portfolio_return_series,
    _compute_portfolio_stats_from_weights,
    _load_portfolio_positions,
    _build_sandbox_positions_from_allocations,
    _apply_price_shocks,
    _infer_sector_or_category,
    _downsample_frontier,
    _weights_payload,
)
from services.market_data import CRYPTO_SYMBOLS
from services.fundamentals import get_company_profile


# ---------------------------------------------------------------------------
# Step 1: Risk Parity
# ---------------------------------------------------------------------------

def _compute_risk_parity_weights(
    returns_df: pd.DataFrame,
    tickers: list[str],
    use_sector_groups: bool = True,
) -> dict:
    """
    Compute inverse-volatility weights so each asset contributes roughly
    equal risk to the portfolio.
    """
    usable = [t for t in tickers if t in returns_df.columns and int(returns_df[t].dropna().shape[0]) >= 20]
    if len(usable) < 2:
        return {
            "weights": [],
            "portfolio_volatility": None,
            "equal_risk_achieved": False,
            "warning": "Need at least 2 assets with sufficient history for Risk Parity.",
        }

    # Per-asset annualized volatility
    daily_std = returns_df[usable].std(skipna=True).to_numpy(dtype=float)
    ann_vol = daily_std * np.sqrt(252)

    # Replace zero/nan vol with a high placeholder so it gets near-zero weight
    safe_vol = np.where((ann_vol > 0) & np.isfinite(ann_vol), ann_vol, 999.0)

    if use_sector_groups:
        # Group tickers by sector, apply two-level inverse-vol
        sector_map: dict[str, list[int]] = {}
        for i, ticker in enumerate(usable):
            profile = get_company_profile(ticker)
            sector = _infer_sector_or_category(ticker, profile)
            sector_map.setdefault(sector, []).append(i)

        # Group-level volatility = average of member vols
        group_vols: dict[str, float] = {}
        for sector, indices in sector_map.items():
            group_vols[sector] = float(np.mean(safe_vol[indices]))

        # Inverse-vol across groups
        inv_group = {s: 1.0 / v for s, v in group_vols.items()}
        inv_group_total = sum(inv_group.values())
        group_weights = {s: v / inv_group_total for s, v in inv_group.items()}

        # Within each group, inverse-vol across members
        raw_weights = np.zeros(len(usable), dtype=float)
        for sector, indices in sector_map.items():
            member_inv = 1.0 / safe_vol[indices]
            member_total = float(np.sum(member_inv))
            if member_total > 0:
                for j, idx in enumerate(indices):
                    raw_weights[idx] = group_weights[sector] * (member_inv[j] / member_total)
    else:
        # Simple inverse-vol
        inv_vol = 1.0 / safe_vol
        raw_weights = inv_vol / np.sum(inv_vol)

    # Normalize
    total = float(np.sum(raw_weights))
    if total > 0:
        raw_weights = raw_weights / total

    # Compute risk contributions: RC_i = w_i * sigma_i / sigma_portfolio
    # Using the covariance matrix for proper risk contribution
    cov = returns_df[usable].cov(min_periods=20).fillna(0.0).to_numpy(dtype=float) * 252
    port_var = float(raw_weights @ cov @ raw_weights)
    port_vol = float(np.sqrt(max(port_var, 0.0)))

    risk_contributions = []
    marginal = cov @ raw_weights
    for i, ticker in enumerate(usable):
        rc_abs = float(raw_weights[i] * marginal[i])
        rc_pct = float(rc_abs / port_var) if port_var > 0 else 0.0
        risk_contributions.append({
            "ticker": ticker,
            "weight": round(float(raw_weights[i]), 6),
            "annualized_volatility": round(float(ann_vol[i]), 6),
            "risk_contribution": round(rc_pct, 6),
            "sector": _infer_sector_or_category(ticker, get_company_profile(ticker)),
        })

    # Check if risk contributions are roughly equal
    rc_values = [r["risk_contribution"] for r in risk_contributions if r["risk_contribution"] > 0]
    rc_std = float(np.std(rc_values)) if len(rc_values) > 1 else 0.0
    equal_risk = rc_std < 0.05  # within 5% std

    risk_contributions.sort(key=lambda r: r["weight"], reverse=True)

    return {
        "weights": risk_contributions,
        "portfolio_volatility": round(port_vol, 6) if np.isfinite(port_vol) else None,
        "equal_risk_achieved": equal_risk,
        "warning": None,
    }


# ---------------------------------------------------------------------------
# Step 2: Anchored MVO Refinement
# ---------------------------------------------------------------------------

def _compute_anchored_mvo(
    returns_df: pd.DataFrame,
    tickers: list[str],
    anchor_weights: np.ndarray,
    current_weight_map: dict[str, float],
    max_weight: float = 0.35,
    crypto_max_weight: float = 0.25,
    risk_free_rate: float = 0.0,
    mean_shrinkage: float = 0.5,
    anchor_strength: float = 0.5,
    samples: int = 12000,
) -> dict:
    """
    MVO refinement anchored to Risk Parity weights via Dirichlet sampling.
    """
    usable = [t for t in tickers if t in returns_df.columns and int(returns_df[t].dropna().shape[0]) >= 20]
    if len(usable) < 2:
        return {
            "policy_optimal": None,
            "min_variance": None,
            "max_sharpe": None,
            "efficient_frontier": [],
            "sample_count": 0,
            "warning": "Need at least 2 assets for MVO refinement.",
        }

    n_assets = len(usable)
    aligned = returns_df[usable]
    if aligned.dropna(how="all").shape[0] < 30:
        return {
            "policy_optimal": None,
            "min_variance": None,
            "max_sharpe": None,
            "efficient_frontier": [],
            "sample_count": 0,
            "warning": "Insufficient return history for MVO.",
        }

    raw_mu = aligned.mean(axis=0, skipna=True).to_numpy(dtype=float)
    mu_anchor = float(np.nanmedian(raw_mu)) if np.isfinite(raw_mu).any() else 0.0
    mu_daily = (1.0 - mean_shrinkage) * raw_mu + (mean_shrinkage * mu_anchor)

    cov_daily = aligned.cov(min_periods=40).fillna(0.0).to_numpy(dtype=float)
    if not np.all(np.isfinite(mu_daily)) or not np.all(np.isfinite(cov_daily)):
        return {
            "policy_optimal": None,
            "min_variance": None,
            "max_sharpe": None,
            "efficient_frontier": [],
            "sample_count": 0,
            "warning": "Could not compute stable return statistics.",
        }

    # Ensure anchor_weights aligns with usable tickers
    anchor = anchor_weights[:n_assets].copy() if len(anchor_weights) >= n_assets else np.ones(n_assets) / n_assets
    anchor = np.clip(anchor, 1e-6, None)
    anchor = anchor / anchor.sum()

    crypto_indices = [i for i, t in enumerate(usable) if t in CRYPTO_SYMBOLS or t.endswith("-USD")]

    rng = np.random.default_rng()
    requested_samples = max(1000, min(int(samples), 120000))

    # Uniform random sampling (unbiased across the simplex)
    raw_samples = rng.random((requested_samples * 2, n_assets))
    raw_samples = raw_samples / raw_samples.sum(axis=1, keepdims=True)

    # Apply constraints
    constrained_max_weight = float(max(0.05, min(float(max_weight), 1.0)))
    if constrained_max_weight < (1.0 / n_assets):
        constrained_max_weight = 1.0 / n_assets

    mask = np.max(raw_samples, axis=1) <= (constrained_max_weight + 1e-12)
    if crypto_indices and crypto_max_weight < 0.999:
        crypto_sum = raw_samples[:, crypto_indices].sum(axis=1)
        mask = mask & (crypto_sum <= (crypto_max_weight + 1e-12))

    weights = raw_samples[mask]
    if weights.shape[0] > requested_samples:
        weights = weights[:requested_samples]

    if weights.shape[0] < 10:
        # Fallback: double sample count if constraints are very tight
        fallback = rng.random((requested_samples * 4, n_assets))
        fallback = fallback / fallback.sum(axis=1, keepdims=True)
        mask2 = np.max(fallback, axis=1) <= (constrained_max_weight + 1e-12)
        if crypto_indices and crypto_max_weight < 0.999:
            crypto_sum2 = fallback[:, crypto_indices].sum(axis=1)
            mask2 = mask2 & (crypto_sum2 <= (crypto_max_weight + 1e-12))
        weights = fallback[mask2]
        if weights.shape[0] > requested_samples:
            weights = weights[:requested_samples]

    if weights.shape[0] == 0:
        return {
            "policy_optimal": None,
            "min_variance": None,
            "max_sharpe": None,
            "efficient_frontier": [],
            "sample_count": 0,
            "warning": "Could not find feasible portfolios under constraints.",
        }

    # Include anchor itself at a known index (excluded from policy_idx selection)
    anchor_row = weights.shape[0]
    weights = np.vstack([weights, anchor.reshape(1, -1)])

    annual_ret, annual_vol, sharpe = _compute_portfolio_stats_from_weights(
        weights=weights, mu_daily=mu_daily, cov_daily=cov_daily, risk_free_rate=risk_free_rate,
    )

    valid_mask = np.isfinite(annual_ret) & np.isfinite(annual_vol)
    annual_ret = annual_ret[valid_mask]
    annual_vol = annual_vol[valid_mask]
    sharpe = sharpe[valid_mask]
    weights = weights[valid_mask]

    # Recompute anchor's index after filtering
    valid_indices = np.where(valid_mask)[0]
    anchor_idx_in_pool = int(np.searchsorted(valid_indices, anchor_row)) if anchor_row in valid_indices else -1

    if annual_ret.size == 0:
        return {
            "policy_optimal": None,
            "min_variance": None,
            "max_sharpe": None,
            "efficient_frontier": [],
            "sample_count": 0,
            "warning": "No valid MVO samples computed.",
        }

    min_var_idx = int(np.argmin(annual_vol))
    max_sharpe_idx = int(np.nanargmax(sharpe)) if np.any(np.isfinite(sharpe)) else min_var_idx

    # Policy optimal: balance Sharpe with proximity to RP anchor
    distances = np.linalg.norm(weights - anchor.reshape(1, -1), axis=1)
    max_dist = float(np.max(distances)) if np.max(distances) > 0 else 1.0
    norm_dist = distances / max_dist

    safe_sharpe = np.where(np.isfinite(sharpe), sharpe, np.nanmin(sharpe[np.isfinite(sharpe)]) if np.any(np.isfinite(sharpe)) else 0.0)
    sharpe_range = float(np.max(safe_sharpe) - np.min(safe_sharpe))
    if sharpe_range > 0:
        norm_sharpe = (safe_sharpe - np.min(safe_sharpe)) / sharpe_range
    else:
        norm_sharpe = np.zeros_like(safe_sharpe)

    policy_score = (1.0 - anchor_strength) * norm_sharpe - anchor_strength * norm_dist
    # Exclude the anchor row itself so policy_optimal is always a genuine MVO tilt
    policy_candidates = np.arange(len(policy_score))
    policy_candidates = policy_candidates[policy_candidates != anchor_idx_in_pool]
    if len(policy_candidates) == 0:
        policy_candidates = np.arange(len(policy_score))
    policy_idx = int(policy_candidates[np.argmax(policy_score[policy_candidates])])

    def _build_portfolio_payload(idx: int, label: str) -> dict:
        w = weights[idx]
        rp_map = {usable[i]: float(anchor[i]) for i in range(n_assets)}
        weight_rows = []
        for i, ticker in enumerate(usable):
            weight_rows.append({
                "ticker": ticker,
                "weight": round(float(w[i]), 6),
                "rp_weight": round(float(rp_map.get(ticker, 0.0)), 6),
                "current_weight": round(float(current_weight_map.get(ticker, 0.0)), 6),
                "delta_from_rp": round(float(w[i]) - float(rp_map.get(ticker, 0.0)), 6),
            })
        weight_rows.sort(key=lambda r: r["weight"], reverse=True)
        return {
            "expected_annual_return": round(float(annual_ret[idx]), 6),
            "annual_volatility": round(float(annual_vol[idx]), 6),
            "sharpe_ratio": round(float(sharpe[idx]), 6) if np.isfinite(sharpe[idx]) else None,
            "weights": weight_rows,
        }

    # Efficient frontier
    order = np.argsort(annual_vol)
    frontier: list[dict] = []
    best_return = -np.inf
    for idx in order:
        r = float(annual_ret[idx])
        v = float(annual_vol[idx])
        if r > (best_return + 1e-4):
            frontier.append({"annual_return": round(r, 6), "annual_volatility": round(v, 6)})
            best_return = r
    frontier = _downsample_frontier(frontier, limit=40)

    return {
        "policy_optimal": _build_portfolio_payload(policy_idx, "policy_optimal"),
        "min_variance": _build_portfolio_payload(min_var_idx, "min_variance"),
        "max_sharpe": _build_portfolio_payload(max_sharpe_idx, "max_sharpe"),
        "efficient_frontier": frontier,
        "sample_count": int(weights.shape[0]),
        "warning": None,
    }


# ---------------------------------------------------------------------------
# Step 3: Kelly Criterion
# ---------------------------------------------------------------------------

def _compute_kelly_fraction(
    portfolio_returns: np.ndarray,
    risk_free_rate: float = 0.0,
    kelly_fraction: float = 0.5,
    portfolio_value: float = 0.0,
) -> dict:
    """
    Compute Kelly Criterion sizing from historical portfolio returns.
    Uses the continuous Kelly formula: f* = (mu - rf) / sigma^2
    Also computes win-rate based discrete Kelly for reference.
    """
    if len(portfolio_returns) < 20:
        return {
            "kelly_full": None,
            "kelly_fraction_used": kelly_fraction,
            "kelly_final": None,
            "win_rate": None,
            "avg_win": None,
            "avg_loss": None,
            "win_loss_ratio": None,
            "recommended_allocation_pct": None,
            "recommended_dollar_amount": None,
            "warning": "Insufficient return history for Kelly calculation.",
        }

    mu = float(np.mean(portfolio_returns))
    sigma = float(np.std(portfolio_returns, ddof=1))

    # Annualize for the Kelly formula
    mu_annual = float((1 + mu) ** 252 - 1)
    sigma_annual = sigma * np.sqrt(252)

    # Continuous Kelly: f* = (mu - rf) / sigma^2
    if sigma_annual > 0:
        kelly_full = (mu_annual - risk_free_rate) / (sigma_annual ** 2)
    else:
        kelly_full = 0.0

    # Clamp to reasonable range
    kelly_full = float(np.clip(kelly_full, -2.0, 5.0))

    # Win/loss stats (discrete)
    wins = portfolio_returns[portfolio_returns > 0]
    losses = portfolio_returns[portfolio_returns < 0]

    win_rate = float(len(wins) / len(portfolio_returns)) if len(portfolio_returns) > 0 else 0.0
    avg_win = float(np.mean(wins)) if len(wins) > 0 else 0.0
    avg_loss = float(np.mean(np.abs(losses))) if len(losses) > 0 else 0.0
    win_loss_ratio = float(avg_win / avg_loss) if avg_loss > 0 else None

    # Apply fractional Kelly
    kelly_final = kelly_full * kelly_fraction
    kelly_final = float(np.clip(kelly_final, 0.0, 1.0))

    recommended_pct = round(kelly_final * 100, 2)
    recommended_dollar = round(portfolio_value * kelly_final, 2) if portfolio_value > 0 else None

    return {
        "kelly_full": round(kelly_full, 6),
        "kelly_fraction_used": kelly_fraction,
        "kelly_final": round(kelly_final, 6),
        "win_rate": round(win_rate, 6),
        "avg_win": round(avg_win, 6),
        "avg_loss": round(avg_loss, 6),
        "win_loss_ratio": round(win_loss_ratio, 4) if win_loss_ratio is not None else None,
        "recommended_allocation_pct": recommended_pct,
        "recommended_dollar_amount": recommended_dollar,
        "warning": "Full Kelly > 100% — highly aggressive. Use fractional Kelly." if kelly_full > 1.0 else None,
    }


# ---------------------------------------------------------------------------
# Step 4: Monte Carlo Validation (enhanced with drawdown stats)
# ---------------------------------------------------------------------------

def _compute_policy_monte_carlo(
    portfolio_value: float,
    kelly_allocation_pct: float,
    portfolio_returns: np.ndarray,
    days: int = 252,
    simulations: int = 2000,
) -> dict:
    """
    Monte Carlo simulation on the Kelly-sized position with drawdown analysis.
    """
    committed_value = portfolio_value * kelly_allocation_pct

    if committed_value <= 0 or len(portfolio_returns) < 10:
        return {
            "committed_value": round(committed_value, 2),
            "days": days,
            "simulations": simulations,
            "summary": {
                "expected_final_value": None,
                "median_final_value": None,
                "p5_final_value": None,
                "p95_final_value": None,
                "probability_of_loss": None,
                "max_drawdown_median": None,
                "max_drawdown_p95": None,
                "probability_drawdown_10pct": None,
                "probability_drawdown_20pct": None,
                "probability_drawdown_30pct": None,
            },
            "path_band": [],
            "warning": "Insufficient data for Monte Carlo validation.",
        }

    mu = float(np.mean(portfolio_returns))
    sigma = float(np.std(portfolio_returns, ddof=1))
    if not np.isfinite(sigma) or sigma <= 0:
        sigma = 0.01

    rng = np.random.default_rng()
    sim_returns = rng.normal(loc=mu, scale=sigma, size=(simulations, days))
    paths = committed_value * np.cumprod(1 + sim_returns, axis=1)

    # Prepend the starting value for drawdown calculation
    full_paths = np.hstack([np.full((simulations, 1), committed_value), paths])

    # Max drawdown per simulation
    running_max = np.maximum.accumulate(full_paths, axis=1)
    drawdowns = (full_paths - running_max) / np.where(running_max > 0, running_max, 1.0)
    max_drawdowns = np.min(drawdowns, axis=1)  # most negative drawdown per sim

    final_values = paths[:, -1]

    p10 = np.percentile(paths, 10, axis=0)
    p50 = np.percentile(paths, 50, axis=0)
    p90 = np.percentile(paths, 90, axis=0)

    # Downsample path band for large day counts
    day_indices = list(range(days))
    if days > 60:
        step = max(1, days // 60)
        day_indices = list(range(0, days, step))
        if (days - 1) not in day_indices:
            day_indices.append(days - 1)

    path_band = [
        {
            "day": int(d + 1),
            "p10": round(float(p10[d]), 2),
            "p50": round(float(p50[d]), 2),
            "p90": round(float(p90[d]), 2),
        }
        for d in day_indices
    ]

    return {
        "committed_value": round(committed_value, 2),
        "days": days,
        "simulations": simulations,
        "assumptions": {
            "daily_mean_return": round(mu, 8),
            "daily_volatility": round(sigma, 8),
        },
        "summary": {
            "expected_final_value": round(float(np.mean(final_values)), 2),
            "median_final_value": round(float(np.median(final_values)), 2),
            "p5_final_value": round(float(np.percentile(final_values, 5)), 2),
            "p95_final_value": round(float(np.percentile(final_values, 95)), 2),
            "probability_of_loss": round(float(np.mean(final_values < committed_value)), 6),
            "max_drawdown_median": round(float(np.median(max_drawdowns)), 6),
            "max_drawdown_p95": round(float(np.percentile(max_drawdowns, 5)), 6),  # 5th percentile = worst 5%
            "probability_drawdown_10pct": round(float(np.mean(max_drawdowns <= -0.10)), 6),
            "probability_drawdown_20pct": round(float(np.mean(max_drawdowns <= -0.20)), 6),
            "probability_drawdown_30pct": round(float(np.mean(max_drawdowns <= -0.30)), 6),
        },
        "path_band": path_band,
        "warning": None,
    }


# ---------------------------------------------------------------------------
# Pipeline Orchestrator
# ---------------------------------------------------------------------------

def run_investment_policy_pipeline(
    positions: list[dict] | None = None,
    portfolio_value: float | None = None,
    # Risk parity
    use_sector_groups: bool = True,
    # MVO
    max_weight: float = 0.35,
    crypto_max_weight: float = 0.25,
    risk_free_rate: float = 0.0,
    mean_shrinkage: float = 0.5,
    anchor_strength: float = 0.5,
    mvo_samples: int = 12000,
    # Kelly
    kelly_fraction: float = 0.5,
    # Monte Carlo
    mc_days: int = 252,
    mc_simulations: int = 2000,
) -> dict:
    """Run the full 4-step unified investment policy pipeline."""

    # Load portfolio
    if positions is None:
        positions, portfolio_value_loaded = _load_portfolio_positions()
        if portfolio_value is None:
            portfolio_value = portfolio_value_loaded
    if portfolio_value is None or portfolio_value <= 0:
        portfolio_value = 0.0

    if not positions or len(positions) < 2:
        return _empty_pipeline_result(
            portfolio_value=portfolio_value,
            holdings_count=len(positions) if positions else 0,
            warning="Need at least 2 holdings to run the investment policy pipeline.",
        )

    tickers = [pos["ticker"] for pos in positions if float(pos.get("weight", 0)) > 0]
    weight_map = {pos["ticker"]: float(pos.get("weight", 0)) for pos in positions}

    # Build returns
    returns_df = _build_returns_df(tickers, period="1y")
    if returns_df.empty:
        return _empty_pipeline_result(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Not enough historical data for the pipeline.",
        )

    # Step 1: Risk Parity
    rp_result = _compute_risk_parity_weights(returns_df, tickers, use_sector_groups=use_sector_groups)

    rp_tickers = [w["ticker"] for w in rp_result.get("weights", [])]
    rp_weight_arr = np.array([w["weight"] for w in rp_result.get("weights", [])], dtype=float)

    if len(rp_tickers) < 2:
        return _empty_pipeline_result(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning=rp_result.get("warning") or "Risk Parity could not produce valid weights.",
            step_1_risk_parity=rp_result,
        )

    # Step 2: Anchored MVO
    mvo_result = _compute_anchored_mvo(
        returns_df=returns_df,
        tickers=rp_tickers,
        anchor_weights=rp_weight_arr,
        current_weight_map=weight_map,
        max_weight=max_weight,
        crypto_max_weight=crypto_max_weight,
        risk_free_rate=risk_free_rate,
        mean_shrinkage=mean_shrinkage,
        anchor_strength=anchor_strength,
        samples=mvo_samples,
    )

    # Determine optimal weights for Kelly
    policy_opt = mvo_result.get("policy_optimal")
    if policy_opt and policy_opt.get("weights"):
        opt_weight_map = {w["ticker"]: w["weight"] for w in policy_opt["weights"]}
    else:
        # Fallback to RP weights
        opt_weight_map = {t: float(w) for t, w in zip(rp_tickers, rp_weight_arr)}

    # Build portfolio return series from optimal weights
    portfolio_series, available = _build_portfolio_return_series(returns_df, opt_weight_map)

    # Step 3: Kelly Criterion
    if not portfolio_series.empty:
        portfolio_daily_returns = portfolio_series.to_numpy(dtype=float)
        kelly_result = _compute_kelly_fraction(
            portfolio_returns=portfolio_daily_returns,
            risk_free_rate=risk_free_rate,
            kelly_fraction=kelly_fraction,
            portfolio_value=portfolio_value,
        )
    else:
        kelly_result = _compute_kelly_fraction(
            portfolio_returns=np.array([]),
            risk_free_rate=risk_free_rate,
            kelly_fraction=kelly_fraction,
            portfolio_value=portfolio_value,
        )

    # Step 4: Monte Carlo Validation
    kelly_alloc = kelly_result.get("kelly_final") or 1.0
    if not portfolio_series.empty:
        mc_result = _compute_policy_monte_carlo(
            portfolio_value=portfolio_value,
            kelly_allocation_pct=kelly_alloc,
            portfolio_returns=portfolio_daily_returns,
            days=mc_days,
            simulations=mc_simulations,
        )
    else:
        mc_result = _compute_policy_monte_carlo(
            portfolio_value=portfolio_value,
            kelly_allocation_pct=kelly_alloc,
            portfolio_returns=np.array([]),
            days=mc_days,
            simulations=mc_simulations,
        )

    # Pipeline summary / verdict
    dd_p95 = mc_result.get("summary", {}).get("max_drawdown_p95")
    prob_loss = mc_result.get("summary", {}).get("probability_of_loss")

    if dd_p95 is not None and abs(dd_p95) > 0.40:
        verdict = "aggressive"
        message = f"Half-Kelly suggests committing {kelly_result.get('recommended_allocation_pct', '?')}% of capital. "
        message += f"Monte Carlo shows {abs(dd_p95)*100:.0f}% worst-case drawdown (95th pctile). Consider reducing exposure or increasing diversification."
    elif dd_p95 is not None and abs(dd_p95) > 0.20:
        verdict = "moderate"
        message = f"Half-Kelly suggests committing {kelly_result.get('recommended_allocation_pct', '?')}% of capital. "
        prob_20 = mc_result.get("summary", {}).get("probability_drawdown_20pct", 0)
        message += f"Monte Carlo shows {prob_20*100:.0f}% chance of >20% drawdown."
    else:
        verdict = "conservative"
        message = f"Half-Kelly suggests committing {kelly_result.get('recommended_allocation_pct', '?')}% of capital. "
        message += "Drawdown risk is manageable based on historical patterns."

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "holdings_count": len(positions),
        "pipeline_params": {
            "use_sector_groups": use_sector_groups,
            "max_weight": max_weight,
            "crypto_max_weight": crypto_max_weight,
            "risk_free_rate": risk_free_rate,
            "mean_shrinkage": mean_shrinkage,
            "anchor_strength": anchor_strength,
            "mvo_samples": mvo_samples,
            "kelly_fraction": kelly_fraction,
            "mc_days": mc_days,
            "mc_simulations": mc_simulations,
        },
        "step_1_risk_parity": rp_result,
        "step_2_mvo_refinement": mvo_result,
        "step_3_kelly": kelly_result,
        "step_4_monte_carlo": mc_result,
        "pipeline_summary": {
            "verdict": verdict,
            "message": message,
        },
        "warning": None,
    }


def run_sandbox_investment_policy_pipeline(
    allocations: list[dict],
    base_portfolio_value: float | None = None,
    shocks: list[dict] | None = None,
    **pipeline_kwargs,
) -> dict:
    """Run the investment policy pipeline on sandbox (hypothetical) allocations."""
    positions, initial_value = _build_sandbox_positions_from_allocations(
        allocations=allocations,
        base_portfolio_value=base_portfolio_value,
    )
    positions, portfolio_value, applied_shocks = _apply_price_shocks(positions, shocks=shocks)
    effective_value = portfolio_value if portfolio_value > 0 else initial_value

    result = run_investment_policy_pipeline(
        positions=positions,
        portfolio_value=effective_value,
        **pipeline_kwargs,
    )

    # Inject sandbox metadata
    result["sandbox"] = {
        "portfolio_value": round(float(effective_value), 2),
        "applied_shocks": applied_shocks,
    }

    return result


def _empty_pipeline_result(
    portfolio_value: float = 0.0,
    holdings_count: int = 0,
    warning: str | None = None,
    step_1_risk_parity: dict | None = None,
) -> dict:
    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "holdings_count": holdings_count,
        "pipeline_params": {},
        "step_1_risk_parity": step_1_risk_parity or {"weights": [], "portfolio_volatility": None, "equal_risk_achieved": False, "warning": warning},
        "step_2_mvo_refinement": {"policy_optimal": None, "min_variance": None, "max_sharpe": None, "efficient_frontier": [], "sample_count": 0, "warning": warning},
        "step_3_kelly": {"kelly_full": None, "kelly_fraction_used": 0.5, "kelly_final": None, "win_rate": None, "avg_win": None, "avg_loss": None, "win_loss_ratio": None, "recommended_allocation_pct": None, "recommended_dollar_amount": None, "warning": warning},
        "step_4_monte_carlo": {"committed_value": 0, "days": 252, "simulations": 2000, "summary": {}, "path_band": [], "warning": warning},
        "pipeline_summary": {"verdict": "unavailable", "message": warning or "Pipeline could not run."},
        "warning": warning,
    }
