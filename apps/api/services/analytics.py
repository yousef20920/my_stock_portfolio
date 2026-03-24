"""
Portfolio analytics service (Phase 4).

Computes:
- concentration metrics
- correlation matrix
- annualized return/volatility risk stats
- Monte Carlo simulation bands
"""

from datetime import datetime
import numpy as np
import pandas as pd

from db import get_cursor
from services.market_data import get_quotes_batch, get_price_history, CRYPTO_SYMBOLS
from services.fundamentals import get_company_profile


def _load_portfolio_positions() -> tuple[list[dict], float]:
    """Load holdings and enrich with prices for weight calculations."""
    with get_cursor() as cur:
        cur.execute("SELECT ticker, quantity, avg_cost FROM holdings ORDER BY ticker ASC")
        rows = cur.fetchall()

    if not rows:
        return [], 0.0

    tickers = [row["ticker"].upper() for row in rows]
    quotes = get_quotes_batch(tickers)

    positions: list[dict] = []
    total_value = 0.0

    for row in rows:
        ticker = row["ticker"].upper()
        quantity = float(row["quantity"])
        avg_cost = float(row["avg_cost"])

        quote = quotes.get(ticker)
        price = float(quote["price"]) if quote and quote.get("price") is not None else avg_cost
        market_value = quantity * price

        positions.append(
            {
                "ticker": ticker,
                "quantity": quantity,
                "price": price,
                "market_value": market_value,
            }
        )
        total_value += market_value

    if total_value > 0:
        for pos in positions:
            pos["weight"] = pos["market_value"] / total_value
    else:
        for pos in positions:
            pos["weight"] = 0.0

    return positions, total_value


def _infer_sector_or_category(ticker: str, profile: dict | None) -> str:
    t = ticker.upper()
    if t in CRYPTO_SYMBOLS or t.endswith("-USD"):
        return "Crypto"
    if t.endswith("=F"):
        return "Commodities"

    if profile:
        name = str(profile.get("name") or "").lower()
        industry = str(profile.get("industry") or "").lower()
        sector = str(profile.get("sector") or "").lower()
        blob = f"{name} {industry} {sector}"

        if any(keyword in blob for keyword in ["etf", "fund", "trust", "index", "exchange traded", "shares"]):
            return "ETF / Fund"

        if sector.strip():
            return str(profile.get("sector")).strip()

    return "Unclassified"


def _build_returns_df(tickers: list[str], period: str = "1y") -> pd.DataFrame:
    """Build aligned daily returns dataframe from Yahoo historical prices."""
    returns_list: list[pd.Series] = []

    for ticker in tickers:
        history = get_price_history(ticker, period=period, interval="1d")
        if not history:
            continue

        df = pd.DataFrame(history)
        if df.empty or "date" not in df or "close" not in df:
            continue

        df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
        df["close"] = pd.to_numeric(df["close"], errors="coerce")
        df = df.dropna(subset=["date", "close"]).sort_values("date")
        if df.empty:
            continue

        prices = df.set_index("date")["close"].rename(ticker)
        # Compute returns per ticker before joining across assets; otherwise
        # mismatched timestamps (e.g. crypto midnight vs equities 13:30 UTC)
        # can collapse valid return samples to near-zero.
        returns = prices.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)
        returns_list.append(returns.rename(ticker))

    if not returns_list:
        return pd.DataFrame()

    # Use outer join so one sparse ticker doesn't zero out the full portfolio sample.
    returns = pd.concat(returns_list, axis=1, join="outer").sort_index()
    if returns.shape[0] < 3:
        return pd.DataFrame()

    return returns


def _build_portfolio_return_series(
    returns_df: pd.DataFrame,
    weight_map: dict[str, float],
    min_points_per_ticker: int = 20,
) -> tuple[pd.Series, list[str]]:
    """
    Build portfolio daily returns while tolerating missing per-ticker observations.

    For each day we normalize weights only across holdings that have a return value
    on that date, instead of requiring all holdings to have data on all dates.
    """
    if returns_df.empty:
        return pd.Series(dtype=float), []

    usable_tickers: list[str] = []
    for ticker in weight_map.keys():
        if ticker not in returns_df.columns:
            continue
        if int(returns_df[ticker].dropna().shape[0]) >= min_points_per_ticker:
            usable_tickers.append(ticker)

    if not usable_tickers:
        return pd.Series(dtype=float), []

    weights = np.array([weight_map[ticker] for ticker in usable_tickers], dtype=float)
    if weights.sum() <= 0:
        weights = np.ones(len(usable_tickers), dtype=float) / len(usable_tickers)
    else:
        weights = weights / weights.sum()

    values = returns_df[usable_tickers].to_numpy(dtype=float)
    valid_mask = np.isfinite(values)
    weighted_values = np.where(valid_mask, values * weights, 0.0)
    weighted_presence = np.where(valid_mask, weights, 0.0)

    numerator = weighted_values.sum(axis=1)
    denominator = weighted_presence.sum(axis=1)
    portfolio_returns = np.divide(
        numerator,
        denominator,
        out=np.full_like(numerator, np.nan),
        where=denominator > 0,
    )

    series = pd.Series(portfolio_returns, index=returns_df.index).dropna()
    return series, usable_tickers


def _empty_risk_payload(portfolio_value: float = 0.0, holdings_count: int = 0) -> dict:
    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "holdings_count": int(holdings_count),
        "concentration": {
            "hhi": 0.0,
            "effective_holdings": 0.0,
            "largest_weight": 0.0,
            "top_holdings": [],
        },
        "risk": {
            "annualized_return": None,
            "annualized_volatility": None,
            "sharpe_ratio": None,
            "daily_var_95": None,
            "daily_cvar_95": None,
        },
        "correlation": {"tickers": [], "matrix": []},
    }


def _empty_monte_payload(portfolio_value: float = 0.0, days: int = 252, simulations: int = 1000) -> dict:
    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "days": int(days),
        "simulations": int(simulations),
        "assumptions": {"daily_mean_return": None, "daily_volatility": None},
        "summary": {
            "expected_final_value": None,
            "median_final_value": None,
            "p5_final_value": None,
            "p95_final_value": None,
            "probability_of_loss": None,
        },
        "path_band": [],
    }


def _empty_mvo_payload(portfolio_value: float = 0.0, holdings_count: int = 0, warning: str | None = None) -> dict:
    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "holdings_count": int(holdings_count),
        "assumptions": {
            "period": "1y",
            "max_weight": None,
            "crypto_max_weight": None,
            "risk_free_rate": 0.0,
            "mean_shrinkage": None,
            "samples": 0,
        },
        "assets": [],
        "current_portfolio": {
            "expected_annual_return": None,
            "annual_volatility": None,
            "sharpe_ratio": None,
        },
        "optimal_min_variance": {
            "expected_annual_return": None,
            "annual_volatility": None,
            "sharpe_ratio": None,
            "weights": [],
        },
        "optimal_max_sharpe": {
            "expected_annual_return": None,
            "annual_volatility": None,
            "sharpe_ratio": None,
            "weights": [],
        },
        "efficient_frontier": [],
        "sample_count": 0,
        "warning": warning,
    }


def _compute_portfolio_stats_from_weights(
    weights: np.ndarray,
    mu_daily: np.ndarray,
    cov_daily: np.ndarray,
    risk_free_rate: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    daily_means = weights @ mu_daily
    cov_w = weights @ cov_daily
    daily_vars = np.einsum("ij,ij->i", cov_w, weights)
    daily_vars = np.clip(daily_vars, 0.0, None)
    annual_vol = np.sqrt(daily_vars) * np.sqrt(252)
    annual_ret = np.power(1 + daily_means, 252) - 1
    sharpe = np.divide(
        annual_ret - risk_free_rate,
        annual_vol,
        out=np.full_like(annual_ret, np.nan, dtype=float),
        where=annual_vol > 0,
    )
    return annual_ret, annual_vol, sharpe


def _weights_payload(
    tickers: list[str],
    weights: np.ndarray,
    current_weight_map: dict[str, float],
) -> list[dict]:
    rows = []
    for i, ticker in enumerate(tickers):
        weight = float(weights[i])
        current_weight = float(current_weight_map.get(ticker, 0.0))
        rows.append(
            {
                "ticker": ticker,
                "weight": round(weight, 6),
                "current_weight": round(current_weight, 6),
                "delta_weight": round(weight - current_weight, 6),
            }
        )
    rows.sort(key=lambda row: row["weight"], reverse=True)
    return rows


def _downsample_frontier(frontier: list[dict], limit: int = 40) -> list[dict]:
    if len(frontier) <= limit:
        return frontier
    idx = np.linspace(0, len(frontier) - 1, num=limit, dtype=int)
    return [frontier[int(i)] for i in idx]


def _compute_mvo_from_positions(
    positions: list[dict],
    portfolio_value: float,
    max_weight: float = 0.35,
    crypto_max_weight: float = 0.25,
    samples: int = 12000,
    risk_free_rate: float = 0.0,
    mean_shrinkage: float = 0.5,
) -> dict:
    if not positions:
        return _empty_mvo_payload(portfolio_value=portfolio_value, holdings_count=0, warning="No holdings available.")

    requested_samples = int(max(1000, min(int(samples), 120000)))
    constrained_max_weight = float(max(0.05, min(float(max_weight), 1.0)))
    constrained_crypto_max_weight = float(max(0.0, min(float(crypto_max_weight), 1.0)))
    constrained_risk_free = float(max(-0.5, min(float(risk_free_rate), 0.5)))
    constrained_mean_shrinkage = float(max(0.0, min(float(mean_shrinkage), 1.0)))
    warning_messages: list[str] = []

    tickers = [str(pos["ticker"]).upper() for pos in positions if float(pos.get("weight", 0)) > 0]
    if len(tickers) < 2:
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Need at least 2 assets with valid weights for optimization.",
        )

    returns_df = _build_returns_df(tickers, period="1y")
    if returns_df.empty:
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Not enough historical data to run optimization.",
        )

    usable = [
        ticker
        for ticker in tickers
        if ticker in returns_df.columns and int(returns_df[ticker].dropna().shape[0]) >= 20
    ]
    usable = list(dict.fromkeys(usable))
    if len(usable) < 2:
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Not enough overlapping return history across holdings for MVO.",
        )

    aligned = returns_df[usable]
    if aligned.dropna(how="all").shape[0] < 30:
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Insufficient return history to estimate covariance reliably.",
        )

    raw_mu = aligned.mean(axis=0, skipna=True).to_numpy(dtype=float)
    mu_anchor = float(np.nanmedian(raw_mu)) if np.isfinite(raw_mu).any() else 0.0
    mu_daily = (1.0 - constrained_mean_shrinkage) * raw_mu + (constrained_mean_shrinkage * mu_anchor)

    cov_df = aligned.cov(min_periods=40).fillna(0.0)
    cov_daily = cov_df.to_numpy(dtype=float)
    if not np.all(np.isfinite(mu_daily)) or not np.all(np.isfinite(cov_daily)):
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Could not compute stable return statistics for MVO.",
        )

    n_assets = len(usable)
    if constrained_max_weight < (1.0 / n_assets):
        constrained_max_weight = 1.0 / n_assets

    crypto_indices = [
        i for i, ticker in enumerate(usable)
        if ticker in CRYPTO_SYMBOLS or ticker.endswith("-USD")
    ]
    non_crypto_indices = [i for i in range(n_assets) if i not in crypto_indices]

    if crypto_indices and not non_crypto_indices and constrained_crypto_max_weight < 0.999999:
        constrained_crypto_max_weight = 1.0
        warning_messages.append(
            "All assets with usable history are crypto; crypto cap cannot be enforced on this run."
        )

    if non_crypto_indices:
        required_non_crypto = max(0.0, 1.0 - constrained_crypto_max_weight)
        needed_max_weight = required_non_crypto / len(non_crypto_indices) if len(non_crypto_indices) > 0 else 1.0
        if needed_max_weight > constrained_max_weight + 1e-12:
            constrained_max_weight = min(1.0, needed_max_weight)
            warning_messages.append(
                "Max per-asset weight was increased automatically to satisfy your crypto cap."
            )

    rng = np.random.default_rng()
    weight_samples: list[np.ndarray] = []
    target_total = requested_samples
    attempts = 0
    max_attempts = 20

    while sum(chunk.shape[0] for chunk in weight_samples) < target_total and attempts < max_attempts:
        attempts += 1
        batch_size = max(8000, target_total)

        if crypto_indices and non_crypto_indices:
            crypto_min = max(0.0, 1.0 - (len(non_crypto_indices) * constrained_max_weight))
            crypto_max = min(constrained_crypto_max_weight, len(crypto_indices) * constrained_max_weight)
            if crypto_min > crypto_max + 1e-12:
                break

            crypto_total = rng.uniform(crypto_min, crypto_max, size=batch_size)
            non_crypto_total = 1.0 - crypto_total

            crypto_raw = rng.random((batch_size, len(crypto_indices)))
            crypto_rows = crypto_raw / crypto_raw.sum(axis=1, keepdims=True)
            crypto_rows = crypto_rows * crypto_total[:, None]

            non_crypto_raw = rng.random((batch_size, len(non_crypto_indices)))
            non_crypto_rows = non_crypto_raw / non_crypto_raw.sum(axis=1, keepdims=True)
            non_crypto_rows = non_crypto_rows * non_crypto_total[:, None]

            rows = np.zeros((batch_size, n_assets), dtype=float)
            rows[:, crypto_indices] = crypto_rows
            rows[:, non_crypto_indices] = non_crypto_rows
        else:
            raw = rng.random((batch_size, n_assets))
            rows = raw / raw.sum(axis=1, keepdims=True)

        mask = np.max(rows, axis=1) <= (constrained_max_weight + 1e-12)
        if crypto_indices and constrained_crypto_max_weight < 0.999999:
            crypto_sum = rows[:, crypto_indices].sum(axis=1)
            mask = mask & (crypto_sum <= (constrained_crypto_max_weight + 1e-12))
        rows = rows[mask]

        if rows.size:
            weight_samples.append(rows)

    if not weight_samples:
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Could not find feasible portfolios under current MVO constraints. Try higher max weight or higher crypto cap.",
        )

    weights = np.vstack(weight_samples)
    if weights.shape[0] > target_total:
        weights = weights[:target_total, :]

    current_weight_map = {str(pos["ticker"]).upper(): float(pos.get("weight", 0.0)) for pos in positions}
    current_vec = np.array([max(current_weight_map.get(t, 0.0), 0.0) for t in usable], dtype=float)
    if current_vec.sum() > 0:
        current_vec = current_vec / current_vec.sum()
        weights = np.vstack([weights, current_vec.reshape(1, -1)])

    annual_ret, annual_vol, sharpe = _compute_portfolio_stats_from_weights(
        weights=weights,
        mu_daily=mu_daily,
        cov_daily=cov_daily,
        risk_free_rate=constrained_risk_free,
    )

    valid_mask = np.isfinite(annual_ret) & np.isfinite(annual_vol)
    annual_ret = annual_ret[valid_mask]
    annual_vol = annual_vol[valid_mask]
    sharpe = sharpe[valid_mask]
    weights = weights[valid_mask]

    if annual_ret.size == 0:
        return _empty_mvo_payload(
            portfolio_value=portfolio_value,
            holdings_count=len(positions),
            warning="Could not compute valid MVO samples.",
        )

    min_var_idx = int(np.argmin(annual_vol))
    if np.all(~np.isfinite(sharpe)):
        max_sharpe_idx = min_var_idx
    else:
        max_sharpe_idx = int(np.nanargmax(sharpe))

    current_ret = None
    current_vol = None
    current_sharpe = None
    if current_vec.sum() > 0:
        current_ret_arr, current_vol_arr, current_sharpe_arr = _compute_portfolio_stats_from_weights(
            weights=current_vec.reshape(1, -1),
            mu_daily=mu_daily,
            cov_daily=cov_daily,
            risk_free_rate=constrained_risk_free,
        )
        current_ret = float(current_ret_arr[0])
        current_vol = float(current_vol_arr[0])
        current_sharpe = float(current_sharpe_arr[0]) if np.isfinite(current_sharpe_arr[0]) else None

    order = np.argsort(annual_vol)
    frontier: list[dict] = []
    best_return = -np.inf
    for idx in order:
        point_ret = float(annual_ret[idx])
        point_vol = float(annual_vol[idx])
        if point_ret > (best_return + 1e-4):
            frontier.append(
                {
                    "annual_return": round(point_ret, 6),
                    "annual_volatility": round(point_vol, 6),
                }
            )
            best_return = point_ret

    frontier = _downsample_frontier(frontier, limit=40)
    diag = np.clip(np.diag(cov_daily), 0.0, None)
    asset_ann_vol = np.sqrt(diag) * np.sqrt(252)
    asset_ann_ret = np.power(1 + mu_daily, 252) - 1

    assets_payload = [
        {
            "ticker": usable[i],
            "current_weight": round(float(current_weight_map.get(usable[i], 0.0)), 6),
            "expected_annual_return": round(float(asset_ann_ret[i]), 6),
            "annual_volatility": round(float(asset_ann_vol[i]), 6),
        }
        for i in range(n_assets)
    ]
    assets_payload.sort(key=lambda row: row["current_weight"], reverse=True)

    min_var_weights = weights[min_var_idx]
    max_sharpe_weights = weights[max_sharpe_idx]

    result = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "holdings_count": len(positions),
        "assumptions": {
            "period": "1y",
            "max_weight": round(constrained_max_weight, 6),
            "crypto_max_weight": round(constrained_crypto_max_weight, 6),
            "risk_free_rate": round(constrained_risk_free, 6),
            "mean_shrinkage": round(constrained_mean_shrinkage, 6),
            "samples": int(requested_samples),
        },
        "assets": assets_payload,
        "current_portfolio": {
            "expected_annual_return": round(current_ret, 6) if current_ret is not None else None,
            "annual_volatility": round(current_vol, 6) if current_vol is not None else None,
            "sharpe_ratio": round(current_sharpe, 6) if current_sharpe is not None else None,
        },
        "optimal_min_variance": {
            "expected_annual_return": round(float(annual_ret[min_var_idx]), 6),
            "annual_volatility": round(float(annual_vol[min_var_idx]), 6),
            "sharpe_ratio": round(float(sharpe[min_var_idx]), 6) if np.isfinite(sharpe[min_var_idx]) else None,
            "weights": _weights_payload(usable, min_var_weights, current_weight_map),
        },
        "optimal_max_sharpe": {
            "expected_annual_return": round(float(annual_ret[max_sharpe_idx]), 6),
            "annual_volatility": round(float(annual_vol[max_sharpe_idx]), 6),
            "sharpe_ratio": round(float(sharpe[max_sharpe_idx]), 6) if np.isfinite(sharpe[max_sharpe_idx]) else None,
            "weights": _weights_payload(usable, max_sharpe_weights, current_weight_map),
        },
        "efficient_frontier": frontier,
        "sample_count": int(weights.shape[0]),
        "warning": " ".join(warning_messages).strip() or None,
    }
    return result


def _compute_risk_from_positions(positions: list[dict], portfolio_value: float) -> dict:
    if not positions:
        return _empty_risk_payload(portfolio_value=portfolio_value, holdings_count=0)

    weight_map = {pos["ticker"]: pos["weight"] for pos in positions}
    hhi = float(sum((pos["weight"] ** 2) for pos in positions))
    effective_holdings = float(1 / hhi) if hhi > 0 else 0.0
    largest_weight = float(max((pos["weight"] for pos in positions), default=0.0))

    top_holdings = sorted(positions, key=lambda x: x["weight"], reverse=True)[:5]
    top_holdings_payload = [
        {
            "ticker": pos["ticker"],
            "weight": round(float(pos["weight"]), 6),
            "market_value": round(float(pos["market_value"]), 2),
        }
        for pos in top_holdings
    ]

    returns_df = _build_returns_df(list(weight_map.keys()), period="1y")

    annualized_return = None
    annualized_volatility = None
    sharpe_ratio = None
    daily_var_95 = None
    daily_cvar_95 = None
    corr_tickers: list[str] = []
    corr_matrix: list[list[float]] = []

    if not returns_df.empty:
        portfolio_series, available = _build_portfolio_return_series(returns_df, weight_map)
        if not portfolio_series.empty:
            portfolio_daily_returns = portfolio_series.to_numpy(dtype=float)
            mu = float(np.mean(portfolio_daily_returns))
            sigma = float(np.std(portfolio_daily_returns, ddof=1)) if len(portfolio_daily_returns) > 1 else 0.0

            annualized_return = float((1 + mu) ** 252 - 1)
            annualized_volatility = float(sigma * np.sqrt(252))
            sharpe_ratio = float(annualized_return / annualized_volatility) if annualized_volatility > 0 else None
            daily_var_95 = float(np.percentile(portfolio_daily_returns, 5))

            tail = portfolio_daily_returns[portfolio_daily_returns <= daily_var_95]
            daily_cvar_95 = float(np.mean(tail)) if tail.size > 0 else daily_var_95

            # Keep matrix readable/stable by focusing on top weighted holdings with usable history.
            corr_tickers = sorted(available, key=lambda t: weight_map.get(t, 0.0), reverse=True)[:8]
            corr = returns_df[corr_tickers].corr(min_periods=20).fillna(0.0)
            corr_matrix = [[round(float(value), 4) for value in row] for row in corr.to_numpy()]

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "holdings_count": len(positions),
        "concentration": {
            "hhi": round(hhi, 6),
            "effective_holdings": round(effective_holdings, 4),
            "largest_weight": round(largest_weight, 6),
            "top_holdings": top_holdings_payload,
        },
        "risk": {
            "annualized_return": round(annualized_return, 6) if annualized_return is not None else None,
            "annualized_volatility": round(annualized_volatility, 6) if annualized_volatility is not None else None,
            "sharpe_ratio": round(sharpe_ratio, 6) if sharpe_ratio is not None else None,
            "daily_var_95": round(daily_var_95, 6) if daily_var_95 is not None else None,
            "daily_cvar_95": round(daily_cvar_95, 6) if daily_cvar_95 is not None else None,
        },
        "correlation": {
            "tickers": corr_tickers,
            "matrix": corr_matrix,
        },
    }


def _compute_monte_from_positions(positions: list[dict], portfolio_value: float, days: int = 252, simulations: int = 1000) -> dict:
    if not positions:
        return _empty_monte_payload(portfolio_value=portfolio_value, days=days, simulations=simulations)

    weight_map = {pos["ticker"]: pos["weight"] for pos in positions}
    returns_df = _build_returns_df(list(weight_map.keys()), period="1y")

    if returns_df.empty:
        return _empty_monte_payload(portfolio_value=portfolio_value, days=days, simulations=simulations)

    portfolio_series, available = _build_portfolio_return_series(returns_df, weight_map)
    if portfolio_series.empty or not available:
        return _empty_monte_payload(portfolio_value=portfolio_value, days=days, simulations=simulations)

    portfolio_daily_returns = portfolio_series.to_numpy(dtype=float)

    mu = float(np.mean(portfolio_daily_returns))
    sigma = float(np.std(portfolio_daily_returns, ddof=1)) if len(portfolio_daily_returns) > 1 else 0.0
    if not np.isfinite(sigma) or sigma <= 0:
        sigma = 0.01

    rng = np.random.default_rng()
    simulated_returns = rng.normal(loc=mu, scale=sigma, size=(simulations, days))
    paths = portfolio_value * np.cumprod(1 + simulated_returns, axis=1)
    final_values = paths[:, -1]

    p10 = np.percentile(paths, 10, axis=0)
    p50 = np.percentile(paths, 50, axis=0)
    p90 = np.percentile(paths, 90, axis=0)

    path_band = [
        {
            "day": int(day + 1),
            "p10": round(float(p10[day]), 2),
            "p50": round(float(p50[day]), 2),
            "p90": round(float(p90[day]), 2),
        }
        for day in range(days)
    ]

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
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
            "probability_of_loss": round(float(np.mean(final_values < portfolio_value)), 6),
        },
        "path_band": path_band,
    }


def get_portfolio_risk_analysis() -> dict:
    positions, portfolio_value = _load_portfolio_positions()
    return _compute_risk_from_positions(positions, portfolio_value)


def run_monte_carlo_simulation(days: int = 252, simulations: int = 1000) -> dict:
    positions, portfolio_value = _load_portfolio_positions()
    return _compute_monte_from_positions(positions, portfolio_value, days=days, simulations=simulations)


def get_portfolio_mvo_analysis(
    max_weight: float = 0.35,
    crypto_max_weight: float = 0.25,
    samples: int = 12000,
    risk_free_rate: float = 0.0,
    mean_shrinkage: float = 0.5,
) -> dict:
    positions, portfolio_value = _load_portfolio_positions()
    return _compute_mvo_from_positions(
        positions=positions,
        portfolio_value=portfolio_value,
        max_weight=max_weight,
        crypto_max_weight=crypto_max_weight,
        samples=samples,
        risk_free_rate=risk_free_rate,
        mean_shrinkage=mean_shrinkage,
    )


def _normalize_weight(weight: float) -> float:
    """
    Accept either decimal weights (0.25) or percent weights (25).
    """
    value = float(weight)
    if value > 1:
        value = value / 100.0
    return value


def _build_sandbox_positions_from_allocations(
    allocations: list[dict],
    base_portfolio_value: float | None = None,
) -> tuple[list[dict], float]:
    """
    Build synthetic positions from target ticker weights (without writing to DB).
    """
    # Aggregate duplicate tickers.
    raw_weight_map: dict[str, float] = {}
    for row in allocations:
        ticker = str(row.get("ticker", "")).upper().strip()
        if not ticker:
            continue
        weight = row.get("weight")
        if weight is None:
            continue
        try:
            normalized = _normalize_weight(float(weight))
        except Exception:
            continue
        if normalized <= 0:
            continue
        raw_weight_map[ticker] = raw_weight_map.get(ticker, 0.0) + normalized

    if not raw_weight_map:
        return [], 0.0

    total_weight = sum(raw_weight_map.values())
    if total_weight <= 0:
        return [], 0.0

    normalized_weights = {ticker: weight / total_weight for ticker, weight in raw_weight_map.items()}

    if base_portfolio_value is None or float(base_portfolio_value) <= 0:
        _, live_value = _load_portfolio_positions()
        portfolio_value = live_value if live_value > 0 else 10000.0
    else:
        portfolio_value = float(base_portfolio_value)

    quotes = get_quotes_batch(list(normalized_weights.keys()), force_refresh=True)

    positions: list[dict] = []
    for ticker, weight in normalized_weights.items():
        quote = quotes.get(ticker)
        price = float(quote["price"]) if quote and quote.get("price") is not None else 1.0
        if price <= 0:
            price = 1.0
        market_value = portfolio_value * weight
        quantity = market_value / price
        positions.append(
            {
                "ticker": ticker,
                "quantity": quantity,
                "price": price,
                "market_value": market_value,
                "weight": weight,
            }
        )

    return positions, float(sum(pos["market_value"] for pos in positions))


def _apply_price_shocks(
    positions: list[dict],
    shocks: list[dict] | None = None,
) -> tuple[list[dict], float, list[dict]]:
    """
    Apply hypothetical price shocks (target price or pct change) to sandbox positions.
    """
    if not positions:
        return [], 0.0, []

    next_positions = [dict(pos) for pos in positions]
    applied_shocks: list[dict] = []
    shock_map: dict[str, dict] = {}

    for row in (shocks or []):
        ticker = str(row.get("ticker", "")).upper().strip()
        if not ticker:
            continue
        target_price = row.get("target_price")
        pct_change = row.get("pct_change")
        shock_map[ticker] = {"target_price": target_price, "pct_change": pct_change}

    for pos in next_positions:
        ticker = str(pos["ticker"]).upper()
        shock = shock_map.get(ticker)
        if not shock:
            continue

        old_price = float(pos["price"])
        new_price = old_price

        if shock.get("target_price") is not None:
            try:
                candidate = float(shock["target_price"])
                if candidate > 0:
                    new_price = candidate
            except Exception:
                pass
        elif shock.get("pct_change") is not None:
            try:
                pct = float(shock["pct_change"])
                if abs(pct) > 1:
                    pct = pct / 100.0
                new_price = old_price * (1 + pct)
            except Exception:
                pass

        if new_price <= 0:
            continue

        pos["price"] = new_price
        pos["market_value"] = float(pos["quantity"]) * new_price
        applied_shocks.append(
            {
                "ticker": ticker,
                "old_price": round(old_price, 6),
                "new_price": round(float(new_price), 6),
                "pct_change": round(((new_price / old_price) - 1) if old_price > 0 else 0.0, 6),
            }
        )

    portfolio_value = float(sum(pos["market_value"] for pos in next_positions))
    if portfolio_value > 0:
        for pos in next_positions:
            pos["weight"] = float(pos["market_value"]) / portfolio_value
    else:
        for pos in next_positions:
            pos["weight"] = 0.0

    return next_positions, portfolio_value, applied_shocks


def run_sandbox_analytics(
    allocations: list[dict],
    days: int = 252,
    simulations: int = 1000,
    base_portfolio_value: float | None = None,
    shocks: list[dict] | None = None,
) -> dict:
    positions, initial_value = _build_sandbox_positions_from_allocations(
        allocations=allocations,
        base_portfolio_value=base_portfolio_value,
    )
    positions, portfolio_value, applied_shocks = _apply_price_shocks(positions, shocks=shocks)

    risk = _compute_risk_from_positions(positions, portfolio_value if portfolio_value > 0 else initial_value)
    monte = _compute_monte_from_positions(
        positions,
        portfolio_value if portfolio_value > 0 else initial_value,
        days=days,
        simulations=simulations,
    )

    final_allocations = [
        {
            "ticker": str(pos["ticker"]).upper(),
            "weight": round(float(pos.get("weight", 0.0)), 6),
            "price": round(float(pos.get("price", 0.0)), 6),
            "market_value": round(float(pos.get("market_value", 0.0)), 2),
        }
        for pos in sorted(positions, key=lambda p: p.get("weight", 0.0), reverse=True)
    ]

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "sandbox": {
            "portfolio_value": round(float(portfolio_value if portfolio_value > 0 else initial_value), 2),
            "allocations": final_allocations,
            "applied_shocks": applied_shocks,
        },
        "risk": risk,
        "monte_carlo": monte,
    }


def run_sandbox_mvo_analysis(
    allocations: list[dict],
    base_portfolio_value: float | None = None,
    shocks: list[dict] | None = None,
    max_weight: float = 0.35,
    crypto_max_weight: float = 0.25,
    samples: int = 12000,
    risk_free_rate: float = 0.0,
    mean_shrinkage: float = 0.5,
) -> dict:
    positions, initial_value = _build_sandbox_positions_from_allocations(
        allocations=allocations,
        base_portfolio_value=base_portfolio_value,
    )
    positions, portfolio_value, _ = _apply_price_shocks(positions, shocks=shocks)
    effective_value = portfolio_value if portfolio_value > 0 else initial_value
    return _compute_mvo_from_positions(
        positions=positions,
        portfolio_value=effective_value,
        max_weight=max_weight,
        crypto_max_weight=crypto_max_weight,
        samples=samples,
        risk_free_rate=risk_free_rate,
        mean_shrinkage=mean_shrinkage,
    )


def get_portfolio_sector_allocation() -> dict:
    """Group portfolio market value by sector/category."""
    positions, portfolio_value = _load_portfolio_positions()
    if not positions:
        return {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "portfolio_value": 0.0,
            "sectors": [],
        }

    buckets: dict[str, dict] = {}
    for pos in positions:
        ticker = str(pos["ticker"]).upper()
        profile = get_company_profile(ticker)
        sector = _infer_sector_or_category(ticker, profile)

        if sector not in buckets:
            buckets[sector] = {"value": 0.0, "tickers": set()}

        buckets[sector]["value"] += float(pos["market_value"])
        buckets[sector]["tickers"].add(ticker)

    sectors = []
    for sector, info in buckets.items():
        value = float(info["value"])
        weight = (value / portfolio_value) if portfolio_value > 0 else 0.0
        sectors.append(
            {
                "sector": sector,
                "value": round(value, 2),
                "weight": round(weight, 6),
                "tickers": sorted(list(info["tickers"])),
            }
        )

    sectors.sort(key=lambda x: x["value"], reverse=True)

    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "portfolio_value": round(float(portfolio_value), 2),
        "sectors": sectors,
    }
