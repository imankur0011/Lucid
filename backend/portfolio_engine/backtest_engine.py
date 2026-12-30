"""
Deterministic Portfolio Backtesting, Simulation, Performance & Attribution Engine.

Supports:
- Mode A: Historical Basket Simulation (retrospective simulation with mandatory selection-bias disclosures).
- Mode B: Point-in-Time Lucid Strategy Backtest (strictly gated on full historical PIT data availability).
- Whole-share execution on NSE/BSE, cash conservation (>= 0), effective-dated SEBI/exchange fees,
  next-trading-day rebalancing execution (zero look-ahead bias), split-adjusted pricing + explicit
  ex-date dividends (no double counting), dual benchmark TRI alignment (Nifty 50 TRI & Nifty 500 TRI),
  exact P&L reconciliation, and complete PDF/JSON-ready analytics payloads.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import math
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

try:
    from backend.config import settings
    from backend.market_data.historical_data_service import (
        compute_rolling_five_year_bounds,
        fetch_and_cache_benchmark_tri,
        fetch_and_cache_security_history,
        fetch_and_cache_style_benchmark,
        normalize_style_benchmark_code,
        resolve_backtest_securities,
        validate_backtest_date_range,
    )
    from backend.market_data.historical_regime_service import get_regime_series_as_of
    from backend.market_data.index_history_service import get_index_constituents_as_of
    from backend.models import (
        BacktestEquityPoint,
        BacktestRun,
        BacktestStockContribution,
        BacktestTrade,
        FundamentalMetric,
        IndexConstituentHistory,
    )
    from backend.portfolio_engine.mode_b_strategy import (
        check_mode_b_availability as _check_mode_b_availability_impl,
        compute_mode_b_weights_as_of,
    )
    from backend.portfolio_engine.transaction_costs import (
        COST_MODEL_VERSION,
        ExchangeCode,
        TransactionCostEngine,
        build_custom_broker_profile,
    )
except ImportError:
    from config import settings
    from market_data.historical_data_service import (
        compute_rolling_five_year_bounds,
        fetch_and_cache_benchmark_tri,
        fetch_and_cache_security_history,
        fetch_and_cache_style_benchmark,
        normalize_style_benchmark_code,
        resolve_backtest_securities,
        validate_backtest_date_range,
    )
    from market_data.historical_regime_service import get_regime_series_as_of
    from market_data.index_history_service import get_index_constituents_as_of
    from models import (
        BacktestEquityPoint,
        BacktestRun,
        BacktestStockContribution,
        BacktestTrade,
        FundamentalMetric,
        IndexConstituentHistory,
    )
    from portfolio_engine.mode_b_strategy import (
        check_mode_b_availability as _check_mode_b_availability_impl,
        compute_mode_b_weights_as_of,
    )
    from portfolio_engine.transaction_costs import (
        COST_MODEL_VERSION,
        ExchangeCode,
        TransactionCostEngine,
        build_custom_broker_profile,
    )

ENGINE_VERSION = "2.0.0"
METHODOLOGY_VERSION = "LUCID_BT_2026_V2"
MIN_ANNUALIZATION_TRADING_DAYS = 60


def _round2(val: float) -> float:
    """Round a numeric value to 2 decimal places for INR currency and percentage outputs."""
    return round(float(val), 2)


def _round4(val: float) -> float:
    """Round a numeric value to 4 decimal places for weights, ratios, and prices."""
    return round(float(val), 4)


def check_mode_b_availability(
    db: Optional[Session],
    start_date: date,
    end_date: date,
    universe_index_code: str = "NIFTY_50",
) -> Dict[str, Any]:
    """
    Verifies whether genuine Point-in-Time historical fundamentals (`reported_at`),
    historical index constituent membership, and historical VIX/Nifty regime states exist
    for Mode B across the requested window. Fails closed without falling back to Mode A.
    """
    if db is None:
        return {
            "available": False,
            "reason": "Database session required to verify point-in-time historical fundamental and macro snapshots.",
        }
    return _check_mode_b_availability_impl(
        db=db,
        start_date=start_date,
        end_date=end_date,
        universe_index_code=universe_index_code,
    )


def _prepare_target_weights(
    holdings: List[Dict[str, Any]],
    allocation_method: str,
    cash_reserve_pct: float = 0.0,
) -> Tuple[List[Dict[str, Any]], float]:
    """Normalizes and strictly validates portfolio target weights + cash allocation."""
    if not holdings:
        raise ValueError("At least one valid stock is required for backtesting.")
    if cash_reserve_pct < 0 or cash_reserve_pct >= 100:
        raise ValueError("Cash reserve percentage must be between 0% and <100%.")

    investable_pct = 100.0 - float(cash_reserve_pct)
    method = (allocation_method or "lucid_recommended").strip().lower()
    out: List[Dict[str, Any]] = []

    if method == "equal_weight":
        n = len(holdings)
        eq = round(investable_pct / n, 6)
        for i, h in enumerate(holdings):
            w = eq if i > 0 else round(investable_pct - eq * (n - 1), 6)
            out.append({**h, "target_weight_pct": w})
        return out, float(cash_reserve_pct)

    # Custom or Lucid Recommended weights
    explicit_sum = sum(float(h.get("weight_pct") or h.get("target_weight_pct") or 0.0) for h in holdings)
    if explicit_sum <= 0:
        raise ValueError("Total equity allocation weight must be greater than 0%.")

    # When cash_reserve_pct wasn't set explicitly but Lucid whole-share portfolio left unallocated cash
    effective_cash = float(cash_reserve_pct)
    if effective_cash == 0.0 and 0.0 < explicit_sum < 99.5 and method == "lucid_recommended":
        effective_cash = round(100.0 - explicit_sum, 4)
    elif abs((explicit_sum + effective_cash) - 100.0) > 0.5:
        raise ValueError(
            f"Stock weights ({explicit_sum:.2f}%) + cash allocation ({effective_cash:.2f}%) = "
            f"{explicit_sum + effective_cash:.2f}%, which must equal 100% (±0.5%)."
        )

    for h in holdings:
        w = float(h.get("weight_pct") or h.get("target_weight_pct") or 0.0)
        if w < 0 or w > 100:
            raise ValueError(f"Invalid allocation weight {w}% for {h.get('symbol')}.")
        if w == 0:
            continue
        out.append({**h, "target_weight_pct": round(w, 6)})

    if not out:
        raise ValueError("No securities have a positive (>0%) target allocation.")
    return out, effective_cash


def _compute_drawdown_series(values: np.ndarray) -> Tuple[np.ndarray, float, float, Optional[int], Optional[int]]:
    """Computes drawdown % series (<=0), max drawdown magnitude %, average drawdown %, peak idx, trough idx."""
    if len(values) == 0:
        return np.array([]), 0.0, 0.0, None, None
    peaks = np.maximum.accumulate(values)
    dd_pct = np.where(peaks > 0, ((values - peaks) / peaks) * 100.0, 0.0)
    trough_idx = int(np.argmin(dd_pct))
    max_dd_mag = abs(float(dd_pct[trough_idx]))
    peak_idx = int(np.argmax(values[: trough_idx + 1])) if trough_idx >= 0 else 0
    neg_dds = np.abs(dd_pct[dd_pct < 0])
    avg_dd_mag = float(np.mean(neg_dds)) if len(neg_dds) > 0 else 0.0
    return dd_pct, _round4(max_dd_mag), _round4(avg_dd_mag), peak_idx, trough_idx


def _finite_round(val: Optional[float], digits: int = 2) -> Optional[float]:
    """Return round(val, digits) when val is finite, else None."""
    if val is None or not math.isfinite(val):
        return None
    return round(float(val), digits)


def _compute_series_metrics(
    dates_list: List[date],
    values: np.ndarray,
    rf_pct: float,
    bench_values_50: Optional[np.ndarray] = None,
    bench_values_500: Optional[np.ndarray] = None,
    capital_basis: Optional[float] = None,
) -> Dict[str, Any]:
    """Computes comprehensive return and risk metrics, honoring short-period reliability rules."""
    n_obs = len(values)
    empty_rel = {
        "beta_nifty50_tri": None,
        "alpha_nifty50_tri_pct": None,
        "tracking_error_nifty50_tri_pct": None,
        "information_ratio_nifty50_tri": None,
        "beta_nifty500_tri": None,
        "alpha_nifty500_tri_pct": None,
        "tracking_error_nifty500_tri_pct": None,
        "information_ratio_nifty500_tri": None,
    }
    if n_obs < 2 or values[0] <= 0:
        return {
            "initial_value": _finite_round(float(capital_basis) if capital_basis is not None else (float(values[0]) if n_obs else 0.0), 2) or 0.0,
            "final_value": _finite_round(float(values[-1]) if n_obs else 0.0, 2) or 0.0,
            "total_pnl": 0.0,
            "total_return_pct": 0.0,
            "cagr_pct": None,
            "annualized_return_pct": None,
            "ytd_return_pct": None,
            "annualized_volatility_pct": None,
            "max_drawdown_pct": 0.0,
            "average_drawdown_pct": 0.0,
            "max_drawdown_peak_date": None,
            "max_drawdown_trough_date": None,
            "sharpe_ratio": None,
            "sortino_ratio": None,
            "calmar_ratio": None,
            "annualized_metrics_available": False,
            "unavailable_reason": "At least 2 trading days are required to compute return metrics.",
            "trading_days": n_obs,
            "calendar_days": 0,
            **empty_rel,
        }

    initial_val = float(capital_basis) if capital_basis is not None else float(values[0])
    final_val = float(values[-1])
    total_pnl = final_val - initial_val
    total_return_pct = (((final_val / initial_val) - 1.0) * 100.0) if initial_val > 0 else 0.0

    daily_rets = np.diff(values) / np.maximum(values[:-1], 1e-9)
    n_ret_days = len(daily_rets)
    calendar_days = max(1, (dates_list[-1] - dates_list[0]).days)
    years_elapsed = calendar_days / 365.25

    dd_series, max_dd_mag, avg_dd_mag, peak_idx, trough_idx = _compute_drawdown_series(values)
    peak_dt = dates_list[peak_idx].isoformat() if peak_idx is not None else None
    trough_dt = dates_list[trough_idx].isoformat() if trough_idx is not None else None

    # YTD return from last year close (or first date in current year)
    end_yr = dates_list[-1].year
    prev_yr_indices = [i for i, d in enumerate(dates_list) if d.year < end_yr]
    if prev_yr_indices:
        ytd_base = float(values[prev_yr_indices[-1]])
        ytd_ret = ((final_val / ytd_base) - 1.0) * 100.0 if ytd_base > 0 else None
    else:
        ytd_ret = total_return_pct

    ann_available = n_ret_days >= MIN_ANNUALIZATION_TRADING_DAYS
    cagr_pct: Optional[float] = None
    ann_ret_pct: Optional[float] = None
    ann_vol_pct: Optional[float] = None
    sharpe: Optional[float] = None
    sortino: Optional[float] = None
    calmar: Optional[float] = None
    unavailable_reason: Optional[str] = None

    if ann_available and years_elapsed > 0 and initial_val > 0:
        if final_val <= 0:
            cagr_pct = -100.0
            ann_ret_pct = -100.0
        else:
            ratio = final_val / initial_val
            cagr_pct = ((ratio ** (1.0 / years_elapsed)) - 1.0) * 100.0
            # Trading-day annualized compound return for consistency tracking
            ann_ret_pct = ((ratio ** (252.0 / n_ret_days)) - 1.0) * 100.0
        ann_vol_pct = float(np.std(daily_rets, ddof=1) * math.sqrt(252.0) * 100.0) if n_ret_days >= 2 else 0.0

        rf_daily = (rf_pct / 100.0) / 252.0
        excess_daily = daily_rets - rf_daily
        if ann_vol_pct > 1e-6 and math.isfinite(cagr_pct):
            sharpe = (cagr_pct - rf_pct) / ann_vol_pct
        downside_diff = np.minimum(excess_daily, 0.0)
        downside_dev = math.sqrt(float(np.mean(downside_diff ** 2))) * math.sqrt(252.0) * 100.0
        if downside_dev > 1e-6 and math.isfinite(cagr_pct):
            sortino = (cagr_pct - rf_pct) / downside_dev
        if max_dd_mag > 1e-6 and math.isfinite(cagr_pct):
            calmar = cagr_pct / max_dd_mag
    else:
        unavailable_reason = (
            f"Annualized ratios (CAGR, Volatility, Sharpe, Sortino, Calmar, Alpha) are suppressed for short windows "
            f"under {MIN_ANNUALIZATION_TRADING_DAYS} trading days (observed {n_ret_days} trading days) to prevent misleading extrapolation."
        )

    out: Dict[str, Any] = {
        "initial_value": _finite_round(initial_val, 2) or 0.0,
        "final_value": _finite_round(final_val, 2) or 0.0,
        "total_pnl": _finite_round(total_pnl, 2) or 0.0,
        "total_return_pct": _finite_round(total_return_pct, 2) or 0.0,
        "cagr_pct": _finite_round(cagr_pct, 2),
        "annualized_return_pct": _finite_round(ann_ret_pct, 2),
        "ytd_return_pct": _finite_round(ytd_ret, 2),
        "annualized_volatility_pct": _finite_round(ann_vol_pct, 2),
        "max_drawdown_pct": _finite_round(max_dd_mag, 2) or 0.0,
        "average_drawdown_pct": _finite_round(avg_dd_mag, 2) or 0.0,
        "max_drawdown_peak_date": peak_dt,
        "max_drawdown_trough_date": trough_dt,
        "sharpe_ratio": _finite_round(sharpe, 2),
        "sortino_ratio": _finite_round(sortino, 2),
        "calmar_ratio": _finite_round(calmar, 2),
        "annualized_metrics_available": ann_available,
        "unavailable_reason": unavailable_reason,
        "trading_days": n_obs,
        "calendar_days": calendar_days,
    }

    # Benchmark relative risk/return attribution (Beta, Alpha, Tracking Error, Information Ratio)
    for label, b_vals in (("nifty50_tri", bench_values_50), ("nifty500_tri", bench_values_500)):
        if b_vals is not None and len(b_vals) == n_obs and ann_available and b_vals[0] > 0 and years_elapsed > 0 and n_ret_days >= 2:
            b_rets = np.diff(b_vals) / np.maximum(b_vals[:-1], 1e-9)
            b_var = float(np.var(b_rets, ddof=1))
            if b_var > 1e-12:
                cov = float(np.cov(daily_rets, b_rets, ddof=1)[0, 1])
                beta: Optional[float] = cov / b_var
            else:
                beta = None
            b_ratio = max(float(b_vals[-1]) / float(b_vals[0]), 1e-9)
            b_cagr = ((b_ratio ** (1.0 / years_elapsed)) - 1.0) * 100.0
            alpha = (cagr_pct - (rf_pct + beta * (b_cagr - rf_pct))) if (cagr_pct is not None and beta is not None) else None
            active_daily = daily_rets - b_rets
            te = float(np.std(active_daily, ddof=1) * math.sqrt(252.0) * 100.0)
            info_ratio = ((cagr_pct - b_cagr) / te) if (cagr_pct is not None and te > 1e-6) else None
            out[f"beta_{label}"] = _finite_round(beta, 2)
            out[f"alpha_{label}_pct"] = _finite_round(alpha, 2)
            out[f"tracking_error_{label}_pct"] = _finite_round(te, 2)
            out[f"information_ratio_{label}"] = _finite_round(info_ratio, 2)
        else:
            out[f"beta_{label}"] = None
            out[f"alpha_{label}_pct"] = None
            out[f"tracking_error_{label}_pct"] = None
            out[f"information_ratio_{label}"] = None

    return out


def _compute_periodic_returns(
    dates_list: List[date],
    values: np.ndarray,
    capital_basis: Optional[float] = None,
) -> Dict[str, Any]:
    """Computes actual calendar-year and monthly return matrices from portfolio equity curve."""
    if len(dates_list) < 2:
        return {"monthly_grid": [], "annual_returns": [], "best_month": None, "worst_month": None}

    df = pd.DataFrame({"dt": pd.to_datetime(dates_list), "val": values.astype(float)}).set_index("dt")
    # Month-end compounding anchored against prior month-end close (or initial capital basis for first month)
    df["ym"] = df.index.to_period("M")
    grouped = df.groupby("ym")["val"]
    periods = sorted(grouped.groups.keys())

    first_base = float(capital_basis) if capital_basis is not None else float(df["val"].iloc[0])
    monthly_records: List[Dict[str, Any]] = []
    prev_end_val = first_base
    for idx, p in enumerate(periods):
        sub = grouped.get_group(p)
        end_val = float(sub.iloc[-1])
        base_val = first_base if idx == 0 else prev_end_val
        ret_pct = ((end_val / base_val) - 1.0) * 100.0 if base_val > 0 else 0.0
        monthly_records.append({
            "year": int(p.year),
            "month": int(p.month),
            "label": p.strftime("%b %Y"),
            "return_pct": _round2(ret_pct),
        })
        prev_end_val = end_val

    years = sorted({m["year"] for m in monthly_records})
    monthly_grid = []
    annual_returns = []
    prev_yr_end = first_base
    for yr in years:
        months_map = {m["month"]: m["return_pct"] for m in monthly_records if m["year"] == yr}
        yr_vals = df[df.index.year == yr]["val"]
        yr_end = float(yr_vals.iloc[-1])
        yr_base = first_base if yr == years[0] else prev_yr_end
        yr_ret = _round2(((yr_end / yr_base) - 1.0) * 100.0) if yr_base > 0 else 0.0
        prev_yr_end = yr_end
        monthly_grid.append({"year": yr, "months": months_map, "annual_return_pct": yr_ret})
        annual_returns.append({"year": yr, "return_pct": yr_ret})

    best_m = max(monthly_records, key=lambda x: x["return_pct"]) if monthly_records else None
    worst_m = min(monthly_records, key=lambda x: x["return_pct"]) if monthly_records else None
    return {
        "monthly_grid": monthly_grid,
        "monthly_series": monthly_records,
        "annual_returns": annual_returns,
        "best_month": best_m,
        "worst_month": worst_m,
    }


def _should_trigger_rebalance(
    rebalance_frequency: str,
    cur_date: date,
    prev_date: Optional[date],
    last_rebalance_date: date,
    drift_threshold_pct: Optional[float],
    holdings_shares: Dict[str, int],
    latest_prices: Dict[str, float],
    target_weights: Dict[str, float],
    invested_equity_val: float,
    total_portfolio_val: float,
) -> Optional[str]:
    """Determines whether end-of-day close on cur_date triggers a next-trading-day rebalance."""
    freq = (rebalance_frequency or "buy_and_hold").strip().lower()
    if freq == "buy_and_hold" or prev_date is None or total_portfolio_val <= 0:
        return None

    if freq == "monthly":
        if (cur_date.year, cur_date.month) != (prev_date.year, prev_date.month):
            return f"Monthly rebalance check triggered ({cur_date.strftime('%b %Y')})"
    elif freq == "quarterly":
        cur_q = (cur_date.month - 1) // 3
        prev_q = (prev_date.month - 1) // 3
        if (cur_date.year, cur_q) != (prev_date.year, prev_q):
            return f"Quarterly rebalance triggered (Q{cur_q + 1} {cur_date.year})"
    elif freq == "half_yearly":
        cur_h = 0 if cur_date.month <= 6 else 1
        prev_h = 0 if prev_date.month <= 6 else 1
        if (cur_date.year, cur_h) != (prev_date.year, prev_h):
            return f"Half-yearly rebalance triggered (H{cur_h + 1} {cur_date.year})"
    elif freq == "yearly":
        if cur_date.year != prev_date.year:
            return f"Annual rebalance triggered ({cur_date.year})"
    elif freq == "drift_threshold":
        thresh = float(drift_threshold_pct or 5.0)
        if (cur_date - last_rebalance_date).days < 5:
            return None
        max_drift = 0.0
        for sym, target_w in target_weights.items():
            px = latest_prices.get(sym, 0.0)
            actual_w = ((holdings_shares.get(sym, 0) * px) / total_portfolio_val) * 100.0 if px > 0 else 0.0
            drift = abs(actual_w - target_w)
            if drift > max_drift:
                max_drift = drift
        if max_drift >= thresh:
            return f"Drift threshold breached (max drift {max_drift:.2f}% >= {thresh:.2f}%)"
    return None


def _compute_style_benchmark_rel(
    dates_list: List[date],
    port_arr: np.ndarray,
    style_arr: Optional[np.ndarray],
    rf_pct: float,
) -> Dict[str, Optional[float]]:
    """Computes relative beta, Jensen alpha, tracking error, and IR vs a style benchmark."""
    empty = {
        "beta_style": None,
        "alpha_style_pct": None,
        "tracking_error_style_pct": None,
        "information_ratio_style": None,
    }
    if style_arr is None or len(port_arr) < 10 or len(style_arr) != len(port_arr):
        return empty
    p_ret = np.diff(port_arr) / port_arr[:-1]
    b_ret = np.diff(style_arr) / style_arr[:-1]
    mask = np.isfinite(p_ret) & np.isfinite(b_ret)
    p_ret = p_ret[mask]
    b_ret = b_ret[mask]
    if len(p_ret) < 10:
        return empty
    var_b = float(np.var(b_ret, ddof=1))
    if var_b <= 1e-12:
        return empty
    cov_pb = float(np.cov(p_ret, b_ret, ddof=1)[0, 1])
    beta_v = cov_pb / var_b
    rf_daily = (float(rf_pct) / 100.0) / 252.0
    alpha_ann = (float(np.mean(p_ret)) - rf_daily - beta_v * (float(np.mean(b_ret)) - rf_daily)) * 252.0 * 100.0
    diff_ret = p_ret - b_ret
    te_ann = float(np.std(diff_ret, ddof=1)) * math.sqrt(252.0) * 100.0
    ir_v = ((float(np.mean(diff_ret)) * 252.0 * 100.0) / te_ann) if te_ann > 1e-8 else None
    return {
        "beta_style": _finite_round(beta_v, 4),
        "alpha_style_pct": _finite_round(alpha_ann, 2),
        "tracking_error_style_pct": _finite_round(te_ann, 2),
        "information_ratio_style": _finite_round(ir_v, 4),
    }


def simulate_backtest(
    holdings: List[Dict[str, Any]],
    price_frames: Dict[str, pd.DataFrame],
    requested_start_date: date,
    requested_end_date: date,
    initial_capital: float = 100000.0,
    cash_reserve_pct: float = 0.0,
    allocation_method: str = "lucid_recommended",
    rebalance_frequency: str = "buy_and_hold",
    drift_threshold_pct: Optional[float] = 5.0,
    dividend_handling: str = "reinvest_pro_rata",
    include_transaction_costs: bool = True,
    broker_profile_id: str = "zerodha",
    custom_brokerage_pct: Optional[float] = None,
    custom_brokerage_flat: Optional[float] = None,
    slippage_bps: float = 5.0,
    include_dp_charges: bool = True,
    dp_account_type: str = "standard",
    custom_dp_charge: Optional[float] = None,
    risk_free_rate_pct: Optional[float] = None,
    benchmark_series: Optional[Dict[str, Dict[date, float]]] = None,
    benchmark_metadata: Optional[Dict[str, Any]] = None,
    missing_data_policy: str = "common_start",
    portfolio_generated_at: Optional[datetime] = None,
    coverage_report: Optional[List[Dict[str, Any]]] = None,
    data_provenance: Optional[Dict[str, Any]] = None,
    backtest_mode: str = "MODE_A_HISTORICAL_BASKET",
    style_benchmark_series: Optional[Dict[date, float]] = None,
    style_benchmark_meta: Optional[Dict[str, Any]] = None,
    regime_series: Optional[Dict[date, Dict[str, Any]]] = None,
    target_weight_resolver: Optional[
        Callable[[date, Dict[str, float]], Tuple[Dict[str, float], float, Dict[str, Any]]]
    ] = None,
    universe_index_code: Optional[str] = None,
    risk_category: Optional[str] = None,
    regime_tilt_enabled: bool = True,
) -> Dict[str, Any]:
    """
    Deterministic historical equity backtesting engine supporting both:
    - Mode A: Historical Basket Simulation
    - Mode B: Point-in-Time Reconstituted Strategy Backtest (strictly zero look-ahead)
    """
    if initial_capital < 1000:
        raise ValueError("Initial investment capital must be at least ₹1,000.")
    if requested_start_date > requested_end_date:
        raise ValueError("Start date cannot be after end date.")

    is_mode_b = (backtest_mode == "MODE_B_POINT_IN_TIME") or (target_weight_resolver is not None)
    rf = float(settings.risk_free_rate_pct if risk_free_rate_pct is None else risk_free_rate_pct)
    if target_weight_resolver is not None:
        if not holdings:
            raise ValueError("At least one eligible universe security is required for Mode B backtesting.")
        norm_holdings = [{**h, "target_weight_pct": float(h.get("weight_pct") or 0.0)} for h in holdings]
        effective_cash_pct = float(cash_reserve_pct)
    else:
        norm_holdings, effective_cash_pct = _prepare_target_weights(holdings, allocation_method, cash_reserve_pct)
    broker_profile = build_custom_broker_profile(
        broker_profile_id=broker_profile_id,
        custom_brokerage_pct=custom_brokerage_pct,
        custom_brokerage_flat=custom_brokerage_flat,
    )

    warnings: List[str] = []
    # Check each holding has data in requested window
    per_stock_dates: Dict[str, List[date]] = {}
    all_stock_dates: set[date] = set()
    active_pool_holdings: List[Dict[str, Any]] = []
    for h in norm_holdings:
        sym = h["symbol"].upper()
        df = price_frames.get(sym)
        if df is None or df.empty:
            if is_mode_b:
                continue
            raise ValueError(f"Security '{sym}' has zero historical observations in {requested_start_date}..{requested_end_date}.")
        dts = sorted([d for d in df.index if requested_start_date <= d <= requested_end_date and float(df.loc[d, "close"]) > 0])
        if not dts:
            if is_mode_b:
                continue
            raise ValueError(f"Security '{sym}' has no valid trading closes inside {requested_start_date}..{requested_end_date}.")
        per_stock_dates[sym] = dts
        all_stock_dates.update(dts)
        active_pool_holdings.append(h)

    if not active_pool_holdings:
        raise ValueError(f"No securities with valid historical observations in {requested_start_date}..{requested_end_date}.")
    norm_holdings = active_pool_holdings

    b_series = benchmark_series or {}
    n50_map = b_series.get("NIFTY_50_TRI", {})
    n500_map = b_series.get("NIFTY_500_TRI", {})

    # Master trading calendar: intersect stock universe with ALL active benchmark TRI calendars
    cal_candidates = set(all_stock_dates)
    bench_window_dates: Dict[str, set] = {}
    for b_code, b_map in (("NIFTY_50_TRI", n50_map), ("NIFTY_500_TRI", n500_map)):
        if b_map:
            b_dts = {d for d in b_map.keys() if requested_start_date <= d <= requested_end_date}
            bench_window_dates[b_code] = b_dts
            if b_dts:
                cal_candidates = (cal_candidates & b_dts) or cal_candidates
    master_dates = sorted(cal_candidates)
    if len(master_dates) < 2:
        raise ValueError("Insufficient overlapping trading sessions inside the selected date range.")

    # Align start date cleanly (Mode A shifts to latest stock start; Mode B preserves start so future IPOs enter dynamically)
    if is_mode_b:
        earliest_stock_start = master_dates[0]
        if n50_map:
            n50_in_win = [d for d in n50_map.keys() if requested_start_date <= d <= requested_end_date]
            if n50_in_win:
                earliest_stock_start = max(earliest_stock_start, min(n50_in_win))
        if n500_map:
            n500_in_win = [d for d in n500_map.keys() if requested_start_date <= d <= requested_end_date]
            if n500_in_win:
                earliest_stock_start = max(earliest_stock_start, min(n500_in_win))
    else:
        earliest_stock_start = max(min(dts) for dts in per_stock_dates.values())
        if n50_map:
            earliest_stock_start = max(earliest_stock_start, min(n50_map.keys()))
        if n500_map:
            earliest_stock_start = max(earliest_stock_start, min(n500_map.keys()))

    if earliest_stock_start > master_dates[0]:
        if missing_data_policy == "strict_fail" and not is_mode_b:
            culprits = [s for s, dts in per_stock_dates.items() if min(dts) > master_dates[0]]
            raise ValueError(
                f"Incomplete history under strict policy: securities {culprits} lack observations back to "
                f"{master_dates[0].isoformat()} (earliest common start: {earliest_stock_start.isoformat()})."
            )
        warnings.append(
            f"Effective start shifted from {requested_start_date.isoformat()} to common trading date "
            f"{earliest_stock_start.isoformat()} because one or more securities or benchmarks began later."
        )
        master_dates = [d for d in master_dates if d >= earliest_stock_start]

    if len(master_dates) < 2:
        raise ValueError("Fewer than 2 overlapping trading dates remain after aligning incomplete stock histories.")

    effective_start = master_dates[0]
    effective_end = master_dates[-1]
    if effective_start > requested_start_date and not warnings:
        warnings.append(
            f"Requested start date {requested_start_date.isoformat()} fell on a non-trading day or before earliest data; "
            f"execution started on {effective_start.isoformat()}."
        )

    master_set = set(master_dates)
    all_bench_window = bench_window_dates.get("NIFTY_50_TRI", set()) | bench_window_dates.get("NIFTY_500_TRI", set())
    bench_dates_without_stock = sorted(
        d for d in (all_bench_window - all_stock_dates) if effective_start <= d <= effective_end
    )
    stock_dates_excluded = sorted(
        d for d in (all_stock_dates - master_set) if effective_start <= d <= effective_end
    )
    if bench_dates_without_stock:
        sample_dts = ", ".join(d.isoformat() for d in bench_dates_without_stock[:6])
        suffix_more = "..." if len(bench_dates_without_stock) > 6 else ""
        warnings.append(
            f"{len(bench_dates_without_stock)} special NSE session(s) in benchmark TRI ({sample_dts}{suffix_more}) "
            "have no corresponding equity feed bar (e.g., Muhurat/DR weekend sessions) and were excluded from the aligned "
            "equity calendar without affecting start-to-end TRI returns."
        )
    calendar_reconciliation = {
        "raw_stock_union_count": len(all_stock_dates),
        "benchmark_nifty50_raw_count": len(bench_window_dates.get("NIFTY_50_TRI", set())),
        "benchmark_nifty500_raw_count": len(bench_window_dates.get("NIFTY_500_TRI", set())),
        "aligned_master_count": len(master_dates),
        "benchmark_dates_without_stock_bars": [d.isoformat() for d in bench_dates_without_stock],
        "stock_dates_excluded_by_benchmark_calendar": [d.isoformat() for d in stock_dates_excluded],
    }

    target_weights: Dict[str, float] = {h["symbol"].upper(): float(h["target_weight_pct"]) for h in norm_holdings}
    exchange_by_sym: Dict[str, str] = {h["symbol"].upper(): str(h.get("exchange") or "NSE").upper() for h in norm_holdings}
    sector_by_sym: Dict[str, str] = {h["symbol"].upper(): str(h.get("sector_name") or "Indian Equities") for h in norm_holdings}
    isin_by_sym: Dict[str, Optional[str]] = {h["symbol"].upper(): h.get("isin") for h in norm_holdings}
    bse_group_by_sym: Dict[str, Optional[str]] = {h["symbol"].upper(): h.get("bse_group") for h in norm_holdings}
    bse_excl_by_sym: Dict[str, Optional[bool]] = {h["symbol"].upper(): h.get("bse_exclusive") for h in norm_holdings}
    bse_hist_by_sym: Dict[str, Optional[List[Dict[str, Any]]]] = {
        h["symbol"].upper(): h.get("bse_group_history") for h in norm_holdings
    }
    last_valid_bar_by_sym: Dict[str, date] = {}
    trading_status_by_sym: Dict[str, str] = {}
    for h in norm_holdings:
        s_u = h["symbol"].upper()
        last_bar = per_stock_dates[s_u][-1]
        delist_raw = h.get("delisted_on")
        if delist_raw:
            delist_dt = delist_raw if isinstance(delist_raw, date) else date.fromisoformat(str(delist_raw)[:10])
            last_bar = min(last_bar, delist_dt)
        last_valid_bar_by_sym[s_u] = last_bar
        trading_status_by_sym[s_u] = str(h.get("trading_status") or "active").lower()

    dp_charged_keys: set[Tuple[str, date, str]] = set()
    cost_evidence_statuses: set[str] = set()
    dp_schedule_ids_used: set[str] = set()

    # Simulation state
    cash_balance = float(initial_capital)
    shares: Dict[str, int] = {sym: 0 for sym in target_weights}
    last_known_price: Dict[str, float] = {}
    stock_gross_buys: Dict[str, float] = {sym: 0.0 for sym in target_weights}
    stock_gross_sells: Dict[str, float] = {sym: 0.0 for sym in target_weights}
    stock_tx_costs: Dict[str, float] = {sym: 0.0 for sym in target_weights}
    stock_dividends: Dict[str, float] = {sym: 0.0 for sym in target_weights}
    stock_missing_days: Dict[str, int] = {sym: 0 for sym in target_weights}
    pending_reinvest: Dict[str, float] = {sym: 0.0 for sym in target_weights}
    pending_reinvest_sig_date: Dict[str, Optional[date]] = {sym: None for sym in target_weights}
    start_price_map: Dict[str, float] = {}
    actual_initial_weight: Dict[str, float] = {sym: 0.0 for sym in target_weights}

    trades_log: List[Dict[str, Any]] = []
    agg_costs = {
        "total_buy_value": 0.0,
        "total_sell_value": 0.0,
        "total_trades": 0,
        "rebalance_events": 0,
        "dividend_events": 0,
        "brokerage": 0.0,
        "stt": 0.0,
        "exchange_charges": 0.0,
        "nse_transaction_charges": 0.0,
        "nse_ipft_charges": 0.0,
        "bse_transaction_charges": 0.0,
        "sebi_charges": 0.0,
        "stamp_duty": 0.0,
        "gst": 0.0,
        "dp_charges": 0.0,
        "dp_depository_component": 0.0,
        "dp_broker_component": 0.0,
        "dp_base_fee": 0.0,
        "dp_gst_component": 0.0,
        "dp_chargeable_scrip_days": 0,
        "slippage_cost": 0.0,
        "total_transaction_costs": 0.0,
        "total_dividends_received": 0.0,
    }

    def _compute_trade_costs(trade_list: List[Dict[str, Any]], exch: str, exec_dt: date) -> Dict[str, Any]:
        """Calculates brokerage, STT, exchange fees, GST, and DP costs for a rebalance trade list."""
        if not include_transaction_costs or not trade_list:
            return {
                "total": 0.0,
                "brokerage": 0.0,
                "stt": 0.0,
                "exchange_charges": 0.0,
                "nse_transaction_charges": 0.0,
                "nse_ipft_charges": 0.0,
                "bse_transaction_charges": 0.0,
                "sebi_charges": 0.0,
                "stamp_duty": 0.0,
                "gst": 0.0,
                "dp_charges": 0.0,
                "dp_depository_component": 0.0,
                "dp_broker_component": 0.0,
                "dp_base_fee": 0.0,
                "dp_gst_component": 0.0,
                "dp_chargeable_scrip_days": 0,
                "dp_schedule_id": "IN_DP_DISABLED",
                "bse_group_used": None,
                "cost_evidence_status": "verified",
                "slippage_cost": 0.0,
                "schedule_id": "DISABLED",
                "warnings": [],
                "items": [],
            }
        exch_enum = ExchangeCode.BSE if exch == "BSE" else ExchangeCode.NSE
        sett_id = f"SETT_{exec_dt.isoformat()}"
        enriched_trades: List[Dict[str, Any]] = []
        apply_dp_for_batch = False
        for tr in trade_list:
            sym = str(tr["symbol"]).upper()
            t_isin = tr.get("isin") or isin_by_sym.get(sym)
            dp_key = (t_isin or sym, exec_dt, sett_id)
            if (
                include_dp_charges
                and str(tr.get("action", "")).upper() == "SELL"
                and dp_key not in dp_charged_keys
            ):
                apply_dp_for_batch = True
            enriched_trades.append({
                **tr,
                "isin": t_isin,
                "settlement_id": tr.get("settlement_id") or sett_id,
                "bse_group": tr.get("bse_group") if tr.get("bse_group") is not None else bse_group_by_sym.get(sym),
                "bse_exclusive": tr.get("bse_exclusive") if tr.get("bse_exclusive") is not None else bse_excl_by_sym.get(sym),
                "bse_group_history": tr.get("bse_group_history") if tr.get("bse_group_history") is not None else bse_hist_by_sym.get(sym),
            })

        bd = TransactionCostEngine.calculate_transaction_costs(
            trades=enriched_trades,
            exchange=exch_enum,
            broker_profile=broker_profile,
            include_dp_charges=apply_dp_for_batch,
            as_of=exec_dt,
            slippage_bps=slippage_bps,
            dp_account_type=dp_account_type,
            custom_dp_charge=custom_dp_charge,
        )
        return {
            "total": bd.total_estimated_costs,
            "brokerage": bd.brokerage,
            "stt": bd.stt,
            "exchange_charges": bd.exchange_charges,
            "nse_transaction_charges": bd.nse_transaction_charges,
            "nse_ipft_charges": bd.nse_ipft_charges,
            "bse_transaction_charges": bd.bse_transaction_charges,
            "sebi_charges": bd.sebi_charges,
            "stamp_duty": bd.stamp_duty,
            "gst": bd.gst,
            "dp_charges": bd.dp_charges,
            "dp_depository_component": bd.dp_depository_component,
            "dp_broker_component": bd.dp_broker_component,
            "dp_base_fee": bd.dp_base_fee,
            "dp_gst_component": bd.dp_gst_component,
            "dp_chargeable_scrip_days": bd.dp_chargeable_scrip_days,
            "dp_schedule_id": bd.dp_schedule_id,
            "bse_group_used": bd.bse_group_used,
            "cost_evidence_status": bd.cost_evidence_status,
            "slippage_cost": bd.slippage_cost,
            "schedule_id": bd.fee_schedule_id,
            "warnings": list(bd.warnings),
            "items": bd.trades,
        }

    def _settle_order(
        order: Dict[str, Any],
        exch: str,
        exec_dt: date,
        sig_dt: date,
        reason_label: str,
        precomputed_cost: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Settle one stock trade so cash, per-stock ledger, and aggregate costs match to Rs 0.00."""
        nonlocal cash_balance
        cres = precomputed_cost or _compute_trade_costs([order], exch, exec_dt)
        sym = order["symbol"]
        action = order["action"]
        qty = int(order["trade_quantity"])
        px = float(order["latest_price"])
        g_amt = qty * px
        it = cres["items"][0] if cres["items"] else None
        t_cost = float(it.total_costs) if it else float(cres["total"])

        if action == "SELL":
            shares[sym] -= qty
            stock_gross_sells[sym] += g_amt
            agg_costs["total_sell_value"] += g_amt
            cash_balance += (g_amt - t_cost)
            net_impact = g_amt - t_cost
            t_isin = (it.isin if it else None) or isin_by_sym.get(sym)
            sett_key = (it.settlement_id if it and it.settlement_id else None) or f"SETT_{exec_dt.isoformat()}"
            dp_amt = float(it.dp_charges if it else cres["dp_charges"])
            if dp_amt > 0:
                dp_key = (t_isin or sym, exec_dt, sett_key)
                if dp_key not in dp_charged_keys:
                    dp_charged_keys.add(dp_key)
                    agg_costs["dp_chargeable_scrip_days"] += 1
        else:
            shares[sym] += qty
            stock_gross_buys[sym] += g_amt
            agg_costs["total_buy_value"] += g_amt
            cash_balance -= (g_amt + t_cost)
            net_impact = -(g_amt + t_cost)

        stock_tx_costs[sym] += t_cost
        agg_costs["total_trades"] += 1
        for k in (
            "brokerage",
            "stt",
            "exchange_charges",
            "nse_ipft_charges",
            "sebi_charges",
            "stamp_duty",
            "gst",
            "dp_charges",
            "dp_depository_component",
            "dp_broker_component",
            "dp_base_fee",
            "dp_gst_component",
            "slippage_cost",
        ):
            agg_costs[k] += float(getattr(it, k, 0.0) if it else cres.get(k, 0.0))
        if exch == "NSE":
            agg_costs["nse_transaction_charges"] += float(it.exchange_charges if it else cres.get("exchange_charges", 0.0))
        else:
            agg_costs["bse_transaction_charges"] += float(it.exchange_charges if it else cres.get("exchange_charges", 0.0))
        agg_costs["total_transaction_costs"] += t_cost

        ev_status = str(it.cost_evidence_status if it else cres.get("cost_evidence_status", "verified"))
        cost_evidence_statuses.add(ev_status)
        dp_sid = (it.dp_schedule_id if it else None) or cres.get("dp_schedule_id")
        if dp_sid:
            dp_schedule_ids_used.add(str(dp_sid))
        for w in cres.get("warnings", []):
            warnings.append(w)

        trades_log.append({
            "signal_date": sig_dt,
            "execution_date": exec_dt,
            "symbol": sym,
            "exchange": exch,
            "action": action,
            "quantity": qty,
            "execution_price": _round4(px),
            "gross_amount": _round2(g_amt),
            "brokerage": _round2(it.brokerage if it else 0.0),
            "stt": _round2(it.stt if it else 0.0),
            "exchange_charges": _round2(it.exchange_charges if it else 0.0),
            "nse_ipft_charges": _round2(it.nse_ipft_charges if it else 0.0),
            "sebi_charges": _round2(it.sebi_charges if it else 0.0),
            "stamp_duty": _round2(it.stamp_duty if it else 0.0),
            "gst": _round2(it.gst if it else 0.0),
            "dp_charges": _round2(it.dp_charges if it else 0.0),
            "dp_depository_component": _round2(it.dp_depository_component if it else 0.0),
            "dp_broker_component": _round2(it.dp_broker_component if it else 0.0),
            "dp_gst_component": _round2(it.dp_gst_component if it else 0.0),
            "bse_group_used": (it.bse_group_used if it else cres.get("bse_group_used")),
            "cost_evidence_status": ev_status,
            "slippage_cost": _round2(it.slippage_cost if it else 0.0),
            "total_cost": _round2(t_cost),
            "net_cash_impact": _round2(net_impact),
            "fee_schedule_id": cres["schedule_id"],
            "reason": reason_label,
        })

    def _execute_rebalance_orders(
        exec_dt: date,
        sig_dt: date,
        desired_weights: Dict[str, float],
        prices_today: Dict[str, float],
        reason_label: str,
    ) -> Optional[Dict[str, Any]]:
        # Total valuation strictly prior to trades at exec_dt prices
        """Applies sell and buy rebalance orders to holdings, cash, and trade history."""
        before_shares = {s: int(shares.get(s, 0)) for s in shares}
        cash_before = float(cash_balance)
        equity_val = sum(shares[s] * prices_today.get(s, last_known_price.get(s, 0.0)) for s in shares)
        total_val = equity_val + cash_before
        if total_val <= 0:
            return None

        trade_log_start_idx = len(trades_log)

        # Group by exchange for accurate statutory charge calculations
        sell_orders: Dict[str, List[Dict[str, Any]]] = {"NSE": [], "BSE": []}
        buy_candidates: Dict[str, List[Dict[str, Any]]] = {"NSE": [], "BSE": []}
        margin_buffer = 0.015 if include_transaction_costs else 0.0

        eval_syms = sorted(set(desired_weights.keys()) | {s for s, sh in before_shares.items() if sh > 0})
        for sym in eval_syms:
            tw = float(desired_weights.get(sym, 0.0))
            px = prices_today.get(sym)
            if not px or px <= 0:
                continue  # Never execute on halted/missing price day
            target_val = total_val * (tw / 100.0)
            target_qty = int(math.floor(target_val / (px * (1.0 + margin_buffer)))) if tw > 0 else 0
            cur_qty = shares.get(sym, 0)
            delta = target_qty - cur_qty
            exch = exchange_by_sym.get(sym, "NSE")
            if delta < 0:
                sell_orders.setdefault(exch, []).append({
                    "symbol": sym,
                    "action": "SELL",
                    "trade_quantity": abs(delta),
                    "latest_price": px,
                })
            elif delta > 0:
                buy_candidates.setdefault(exch, []).append({
                    "symbol": sym,
                    "action": "BUY",
                    "trade_quantity": delta,
                    "latest_price": px,
                })

        # 1. Execute SELLS first to raise proceeds cleanly (exact per-order settlement)
        for exch, orders in sell_orders.items():
            for o in orders:
                _settle_order(o, exch, exec_dt, sig_dt, reason_label)

        # 2. Execute BUYS with strict Cash >= 0 conservation across exchanges
        all_buys: List[Tuple[str, Dict[str, Any]]] = []
        for exch, orders in buy_candidates.items():
            for o in orders:
                all_buys.append((exch, o))

        if all_buys:
            by_order_cost: Dict[str, Dict[str, Any]] = {}
            while True:
                buy_cost_total = 0.0
                buy_gross_total = 0.0
                by_order_cost = {}
                for exch, o in all_buys:
                    if o["trade_quantity"] > 0:
                        cres = _compute_trade_costs([o], exch, exec_dt)
                        by_order_cost[o["symbol"]] = cres
                        buy_cost_total += float(cres["total"])
                        buy_gross_total += o["trade_quantity"] * o["latest_price"]
                if (buy_gross_total + buy_cost_total) <= cash_balance + 1e-6:
                    break
                # Trim 1 share from largest positive buy order
                nonzero = [(idx, o) for idx, (_, o) in enumerate(all_buys) if o["trade_quantity"] > 0]
                if not nonzero:
                    break
                largest_idx, _ = max(nonzero, key=lambda pair: pair[1]["trade_quantity"] * pair[1]["latest_price"])
                all_buys[largest_idx][1]["trade_quantity"] -= 1

            for exch, o in all_buys:
                if o["trade_quantity"] > 0:
                    _settle_order(
                        o,
                        exch,
                        exec_dt,
                        sig_dt,
                        reason_label,
                        precomputed_cost=by_order_cost.get(o["symbol"]),
                    )

        # 3. Record deterministic per-stock and aggregate rebalancing snapshot
        new_trades = trades_log[trade_log_start_idx:]
        trade_stats: Dict[str, Dict[str, float]] = {}
        for tr in new_trades:
            sym_t = tr["symbol"]
            entry = trade_stats.setdefault(sym_t, {"buy_inr": 0.0, "sell_inr": 0.0, "cost_inr": 0.0})
            if tr["action"] == "BUY":
                entry["buy_inr"] += float(tr["gross_amount"])
            elif tr["action"] == "SELL":
                entry["sell_inr"] += float(tr["gross_amount"])
            entry["cost_inr"] += float(tr["total_cost"])

        cash_after = float(cash_balance)
        equity_after = sum(shares[s] * prices_today.get(s, last_known_price.get(s, 0.0)) for s in shares)
        total_after = equity_after + cash_after

        actions: List[Dict[str, Any]] = []
        post_weights: Dict[str, float] = {}
        new_added_cnt = 0
        bought_existing_cnt = 0
        sold_cnt = 0
        exited_cnt = 0
        held_cnt = 0
        uninvested_cnt = 0
        active_cnt = 0
        tot_bought_sh = 0
        tot_sold_sh = 0
        held_unchanged_sh = 0
        tot_buy_inr = 0.0
        tot_sell_inr = 0.0
        tot_cost_inr = 0.0

        snapshot_syms = sorted(set(desired_weights.keys()) | {s for s, sh in before_shares.items() if sh > 0})
        for sym in snapshot_syms:
            tw = float(desired_weights.get(sym, 0.0))
            b_sh = before_shares.get(sym, 0)
            a_sh = int(shares.get(sym, 0))
            if is_mode_b and tw <= 0.0 and b_sh == 0 and a_sh == 0:
                continue
            d_sh = a_sh - b_sh
            px = float(prices_today.get(sym, last_known_price.get(sym, 0.0)))
            b_wt = _round2(((b_sh * px) / total_val) * 100.0) if total_val > 0 else 0.0
            a_wt = _round2(((a_sh * px) / total_after) * 100.0) if total_after > 0 else 0.0
            if a_wt > 0:
                post_weights[sym] = a_wt

            if b_sh == 0 and a_sh > 0:
                status_code = "NEW_ADD"
                new_added_cnt += 1
            elif b_sh > 0 and a_sh == 0:
                status_code = "EXITED"
                exited_cnt += 1
                sold_cnt += 1
            elif d_sh > 0:
                status_code = "BOUGHT"
                bought_existing_cnt += 1
            elif d_sh < 0:
                status_code = "SOLD"
                sold_cnt += 1
            elif b_sh > 0 and a_sh > 0:
                status_code = "HOLD"
                held_cnt += 1
                held_unchanged_sh += a_sh
            else:
                status_code = "UNINVESTED"
                uninvested_cnt += 1

            if a_sh > 0:
                active_cnt += 1
            if d_sh > 0:
                tot_bought_sh += d_sh
            elif d_sh < 0:
                tot_sold_sh += abs(d_sh)

            tstat = trade_stats.get(sym, {"buy_inr": 0.0, "sell_inr": 0.0, "cost_inr": 0.0})
            tot_buy_inr += tstat["buy_inr"]
            tot_sell_inr += tstat["sell_inr"]
            tot_cost_inr += tstat["cost_inr"]

            actions.append({
                "symbol": sym,
                "exchange": exchange_by_sym.get(sym, "NSE"),
                "status": status_code,
                "before_shares": b_sh,
                "after_shares": a_sh,
                "delta_shares": d_sh,
                "execution_price": _round2(px),
                "buy_value_inr": _round2(tstat["buy_inr"]),
                "sell_value_inr": _round2(tstat["sell_inr"]),
                "transaction_cost_inr": _round2(tstat["cost_inr"]),
                "before_weight_pct": b_wt,
                "after_weight_pct": a_wt,
                "target_weight_pct": _round2(tw),
            })

        return {
            "signal_date": sig_dt.isoformat(),
            "execution_date": exec_dt.isoformat(),
            "month_label": exec_dt.strftime("%b %Y"),
            "reason": reason_label,
            "cash_pct": _round2((cash_after / total_after) * 100.0) if total_after > 0 else 0.0,
            "cash_before_inr": _round2(cash_before),
            "cash_after_inr": _round2(cash_after),
            "portfolio_value_before_inr": _round2(total_val),
            "portfolio_value_after_inr": _round2(total_after),
            "new_stocks_added_count": new_added_cnt,
            "stocks_bought_existing_count": bought_existing_cnt,
            "stocks_bought_count": new_added_cnt + bought_existing_cnt,
            "stocks_sold_count": sold_cnt,
            "stocks_exited_count": exited_cnt,
            "stocks_held_count": held_cnt,
            "stocks_uninvested_count": uninvested_cnt,
            "active_positions_count": active_cnt,
            "total_bought_shares": tot_bought_sh,
            "total_sold_shares": tot_sold_sh,
            "held_unchanged_shares": held_unchanged_sh,
            "total_buy_value_inr": _round2(tot_buy_inr),
            "total_sell_value_inr": _round2(tot_sell_inr),
            "turnover_inr": _round2(tot_buy_inr + tot_sell_inr),
            "total_cost_inr": _round2(tot_cost_inr),
            "weights": post_weights,
            "actions": actions,
        }

    # Normalize benchmarks anchored cleanly on effective_start_date
    n50_base = float(n50_map.get(effective_start, 0.0)) if n50_map else 0.0
    n500_base = float(n500_map.get(effective_start, 0.0)) if n500_map else 0.0
    last_n50 = n50_base
    last_n500 = n500_base

    style_map = style_benchmark_series or {}
    style_meta = style_benchmark_meta or {}
    style_code = style_meta.get("index_code")
    style_base = 0.0
    if style_map:
        if effective_start in style_map and float(style_map[effective_start]) > 0:
            style_base = float(style_map[effective_start])
        else:
            prior_style_dts = [d for d in sorted(style_map.keys()) if d <= effective_start and float(style_map[d]) > 0]
            if prior_style_dts:
                style_base = float(style_map[prior_style_dts[-1]])
            else:
                after_style_dts = [d for d in sorted(style_map.keys()) if d >= effective_start and float(style_map[d]) > 0]
                if after_style_dts:
                    style_base = float(style_map[after_style_dts[0]])
    last_style = style_base

    equity_curve_rows: List[Dict[str, Any]] = []
    pending_rebalance_reason: Optional[str] = None
    pending_rebalance_signal_date: Optional[date] = None
    pending_desired_weights: Optional[Dict[str, float]] = None
    pending_pit_meta: Optional[Dict[str, Any]] = None
    last_rebalance_date = effective_start
    initial_alloc_snapshot: Dict[str, Any] = {}
    rebalance_history_snapshots: List[Dict[str, Any]] = []
    cumulative_divs_val = 0.0
    forced_delisting_exits: List[Dict[str, Any]] = []
    regime_counts: Dict[str, int] = {"BULL": 0, "MODERATE": 0, "VOLATILE": 0, "EXTREME": 0}

    for step_idx, cur_dt in enumerate(master_dates):
        prev_dt = master_dates[step_idx - 1] if step_idx > 0 else None

        # Gather actual trading prices on cur_dt (no forward-fill trading!)
        prices_today: Dict[str, float] = {}
        for sym in shares:
            df = price_frames[sym]
            in_life = (per_stock_dates[sym][0] <= cur_dt <= last_valid_bar_by_sym.get(sym, effective_end))
            if cur_dt in df.index:
                cpx = float(df.loc[cur_dt, "close"])
                if cpx > 0:
                    prices_today[sym] = cpx
                    last_known_price[sym] = cpx
                    if sym not in start_price_map:
                        start_price_map[sym] = cpx
                elif in_life or not is_mode_b:
                    stock_missing_days[sym] += 1
            elif in_life or not is_mode_b:
                stock_missing_days[sym] += 1

        # 1. Execute initial portfolio purchase on Day 0 (effective_start)
        if step_idx == 0:
            init_pit_meta: Optional[Dict[str, Any]] = None
            if target_weight_resolver is not None:
                dyn_w, _dyn_cash, init_pit_meta = target_weight_resolver(cur_dt, prices_today)
                target_weights = {str(s).upper(): float(w) for s, w in dyn_w.items() if float(w) > 0}
            init_snap = _execute_rebalance_orders(
                exec_dt=cur_dt,
                sig_dt=cur_dt,
                desired_weights=target_weights,
                prices_today=prices_today,
                reason_label="Initial Portfolio Allocation",
            )
            eq_v0 = sum(shares[s] * prices_today.get(s, 0.0) for s in shares)
            tot_v0 = eq_v0 + cash_balance
            for sym in shares:
                if shares[sym] > 0 or sym in target_weights:
                    actual_initial_weight[sym] = _round2(((shares[sym] * prices_today.get(sym, 0.0)) / tot_v0) * 100.0) if tot_v0 > 0 else 0.0
            initial_alloc_snapshot = {
                **(init_snap or {}),
                "date": cur_dt.isoformat(),
                "cash_pct": _round2((cash_balance / tot_v0) * 100.0) if tot_v0 > 0 else 100.0,
                "weights": {k: v for k, v in actual_initial_weight.items() if (not is_mode_b or v > 0)},
                **({"pit_metadata": init_pit_meta} if init_pit_meta is not None else {}),
            }
        else:
            # 2. Process ex-date cash dividends BEFORE Day-t trades using t-1 settled shareholdings
            newly_queued_reinvest: Dict[str, float] = {}
            for sym in shares:
                df = price_frames[sym]
                if cur_dt in df.index and shares[sym] > 0:
                    div_ps = float(df.loc[cur_dt, "dividend"]) if "dividend" in df.columns else 0.0
                    if div_ps > 0:
                        div_cash = shares[sym] * div_ps
                        cash_balance += div_cash
                        stock_dividends[sym] += div_cash
                        cumulative_divs_val += div_cash
                        agg_costs["total_dividends_received"] += div_cash
                        agg_costs["dividend_events"] += 1
                        if dividend_handling == "reinvest_pro_rata":
                            newly_queued_reinvest[sym] = newly_queued_reinvest.get(sym, 0.0) + div_cash
                        trades_log.append({
                            "signal_date": cur_dt,
                            "execution_date": cur_dt,
                            "symbol": sym,
                            "exchange": exchange_by_sym.get(sym, "NSE"),
                            "action": "DIVIDEND",
                            "quantity": shares[sym],
                            "execution_price": _round4(div_ps),
                            "gross_amount": _round2(div_cash),
                            "brokerage": 0.0,
                            "stt": 0.0,
                            "exchange_charges": 0.0,
                            "nse_ipft_charges": 0.0,
                            "sebi_charges": 0.0,
                            "stamp_duty": 0.0,
                            "gst": 0.0,
                            "dp_charges": 0.0,
                            "dp_depository_component": 0.0,
                            "dp_broker_component": 0.0,
                            "dp_gst_component": 0.0,
                            "bse_group_used": None,
                            "cost_evidence_status": "verified",
                            "slippage_cost": 0.0,
                            "total_cost": 0.0,
                            "net_cash_impact": _round2(div_cash),
                            "fee_schedule_id": "EX_DIVIDEND_CASH",
                            "reason": f"Cash Dividend ₹{div_ps:.2f}/share",
                        })

            # 2b. Forced liquidation on final active trading session prior to suspension / delisting
            for sym in list(shares.keys()):
                if shares[sym] > 0 and cur_dt >= last_valid_bar_by_sym.get(sym, effective_end) and cur_dt < effective_end:
                    px_exit = prices_today.get(sym)
                    if px_exit and px_exit > 0:
                        sh_qty = shares[sym]
                        exit_order = {
                            "symbol": sym,
                            "action": "SELL",
                            "trade_quantity": sh_qty,
                            "latest_price": px_exit,
                        }
                        _settle_order(
                            exit_order,
                            exchange_by_sym.get(sym, "NSE"),
                            cur_dt,
                            prev_dt or cur_dt,
                            f"Forced Delisting / Suspension Exit ({sym})",
                        )
                        target_weights[sym] = 0.0
                        if pending_desired_weights is not None:
                            pending_desired_weights.pop(sym, None)
                        forced_delisting_exits.append({
                            "symbol": sym,
                            "exit_date": cur_dt.isoformat(),
                            "exit_price": _round2(px_exit),
                            "shares_liquidated": sh_qty,
                            "trading_status": trading_status_by_sym.get(sym, "delisted"),
                        })
                        warnings.append(
                            f"Forced exit of {sym} ({trading_status_by_sym.get(sym, 'delisted')}) on "
                            f"{cur_dt.isoformat()} at ₹{px_exit:,.2f} (final active trading bar prior to delisting/suspension)."
                        )

            # 3. Execute scheduled rebalancing queued from previous closing signal (Zero Look-Ahead!)
            if pending_rebalance_reason is not None and pending_rebalance_signal_date is not None:
                if pending_desired_weights is not None:
                    exec_desired = {**{s: 0.0 for s, q in shares.items() if q > 0}, **pending_desired_weights}
                else:
                    exec_desired = target_weights

                rb_snap = _execute_rebalance_orders(
                    exec_dt=cur_dt,
                    sig_dt=pending_rebalance_signal_date,
                    desired_weights=exec_desired,
                    prices_today=prices_today,
                    reason_label=pending_rebalance_reason,
                )
                if pending_desired_weights is not None:
                    target_weights = {str(s).upper(): float(w) for s, w in pending_desired_weights.items() if float(w) > 0}

                agg_costs["rebalance_events"] += 1
                last_rebalance_date = cur_dt
                eq_rb = sum(shares[s] * prices_today.get(s, last_known_price.get(s, 0.0)) for s in shares)
                tot_rb = eq_rb + cash_balance
                if rb_snap is not None:
                    rb_snap["event_number"] = len(rebalance_history_snapshots) + 1
                    if pending_pit_meta is not None:
                        rb_snap["pit_metadata"] = pending_pit_meta
                    rebalance_history_snapshots.append(rb_snap)
                else:
                    rebalance_history_snapshots.append({
                        "event_number": len(rebalance_history_snapshots) + 1,
                        "signal_date": pending_rebalance_signal_date.isoformat(),
                        "execution_date": cur_dt.isoformat(),
                        "month_label": cur_dt.strftime("%b %Y"),
                        "reason": pending_rebalance_reason,
                        "cash_pct": _round2((cash_balance / tot_rb) * 100.0) if tot_rb > 0 else 0.0,
                        "weights": {
                            s: _round2(((shares[s] * prices_today.get(s, last_known_price.get(s, 0.0))) / tot_rb) * 100.0)
                            for s in target_weights
                        },
                        "actions": [],
                        **({"pit_metadata": pending_pit_meta} if pending_pit_meta is not None else {}),
                    })
                pending_rebalance_reason = None
                pending_rebalance_signal_date = None
                pending_desired_weights = None
                pending_pit_meta = None

            # 4. Execute whole-share T+1 dividend reinvestment queued from earlier ex-dates
            if dividend_handling == "reinvest_pro_rata":
                for sym in list(pending_reinvest.keys()):
                    amt = pending_reinvest.get(sym, 0.0)
                    px = prices_today.get(sym)
                    if amt > 0 and px and px > 0 and cash_balance >= amt and cur_dt < last_valid_bar_by_sym.get(sym, effective_end + timedelta(days=1)):
                        qty = int(math.floor(amt / (px * (1.02 if include_transaction_costs else 1.0))))
                        if qty >= 1:
                            exch = exchange_by_sym.get(sym, "NSE")
                            order = {"symbol": sym, "action": "BUY", "trade_quantity": qty, "latest_price": px}
                            cres = _compute_trade_costs([order], exch, cur_dt)
                            tot_out = (qty * px) + float(cres["total"])
                            while qty > 0 and (tot_out > cash_balance or tot_out > amt + 1e-6):
                                qty -= 1
                                if qty == 0:
                                    break
                                order["trade_quantity"] = qty
                                cres = _compute_trade_costs([order], exch, cur_dt)
                                tot_out = (qty * px) + float(cres["total"])
                            if qty >= 1:
                                div_sig_dt = pending_reinvest_sig_date.get(sym) or prev_dt or cur_dt
                                _settle_order(
                                    order,
                                    exch,
                                    cur_dt,
                                    div_sig_dt,
                                    f"Dividend Reinvestment ({sym})",
                                    precomputed_cost=cres,
                                )
                                pending_reinvest[sym] = max(0.0, amt - tot_out)
                for sym, q_amt in newly_queued_reinvest.items():
                    pending_reinvest[sym] = pending_reinvest.get(sym, 0.0) + q_amt
                    pending_reinvest_sig_date[sym] = cur_dt

        # 5. End-of-day mark-to-market equity valuation
        invested_val = sum(shares[s] * prices_today.get(s, last_known_price.get(s, 0.0)) for s in shares)
        total_val = invested_val + cash_balance

        # Benchmark normalized alignment on cur_dt (warn on any stale observation)
        n50_val = None
        if n50_base > 0:
            raw50 = n50_map.get(cur_dt)
            if raw50 and raw50 > 0:
                last_n50 = float(raw50)
            else:
                warnings.append(f"NIFTY 50 TRI missing direct observation on {cur_dt.isoformat()}; carried previous benchmark close.")
            n50_val = _round2(initial_capital * (last_n50 / n50_base)) if step_idx > 0 else _round2(initial_capital)

        n500_val = None
        if n500_base > 0:
            raw500 = n500_map.get(cur_dt)
            if raw500 and raw500 > 0:
                last_n500 = float(raw500)
            else:
                warnings.append(f"NIFTY 500 TRI missing direct observation on {cur_dt.isoformat()}; carried previous benchmark close.")
            n500_val = _round2(initial_capital * (last_n500 / n500_base)) if step_idx > 0 else _round2(initial_capital)

        style_val = None
        if style_base > 0:
            raw_style = style_map.get(cur_dt)
            if raw_style and raw_style > 0:
                last_style = float(raw_style)
            style_val = _round2(initial_capital * (last_style / style_base)) if step_idx > 0 else _round2(initial_capital)

        reg_info = (regime_series or {}).get(cur_dt) or {}
        mkt_regime = reg_info.get("regime")
        vix_val = reg_info.get("vix")
        if mkt_regime in regime_counts:
            regime_counts[mkt_regime] += 1

        equity_curve_rows.append({
            "trade_date": cur_dt,
            "portfolio_value": _round2(total_val),
            "cash_balance": _round2(cash_balance),
            "invested_equity_value": _round2(invested_val),
            "cumulative_dividends": _round2(cumulative_divs_val),
            "cumulative_costs": _round2(agg_costs["total_transaction_costs"]),
            "nifty50_tri_value": n50_val,
            "nifty500_tri_value": n500_val,
            "style_benchmark_code": style_code if style_base > 0 else None,
            "style_benchmark_value": style_val,
            "market_regime": mkt_regime,
            "india_vix": round(float(vix_val), 4) if vix_val is not None else None,
        })

        # 6. Queue rebalance signal at close of cur_dt for T+1 execution (never same-close hindsight!)
        if step_idx > 0 and step_idx < len(master_dates) - 1 and pending_rebalance_reason is None:
            sig_reason = _should_trigger_rebalance(
                rebalance_frequency=rebalance_frequency,
                cur_date=cur_dt,
                prev_date=prev_dt,
                last_rebalance_date=last_rebalance_date,
                drift_threshold_pct=drift_threshold_pct,
                holdings_shares=shares,
                latest_prices={s: prices_today.get(s, last_known_price.get(s, 0.0)) for s in shares},
                target_weights=target_weights,
                invested_equity_val=invested_val,
                total_portfolio_val=total_val,
            )
            if sig_reason:
                pending_rebalance_reason = sig_reason
                pending_rebalance_signal_date = cur_dt
                if target_weight_resolver is not None:
                    dyn_w, _dyn_cash, dyn_meta = target_weight_resolver(cur_dt, prices_today)
                    pending_desired_weights = {str(s).upper(): float(w) for s, w in dyn_w.items() if float(w) > 0}
                    pending_pit_meta = dyn_meta

    # Compute drawdown curves across all benchmark series simultaneously
    port_arr = np.array([r["portfolio_value"] for r in equity_curve_rows], dtype=float)
    port_dd, _, _, _, _ = _compute_drawdown_series(port_arr)

    n50_arr = np.array([r["nifty50_tri_value"] for r in equity_curve_rows], dtype=float) if n50_base > 0 else None
    n50_dd = _compute_drawdown_series(n50_arr)[0] if n50_arr is not None else None

    n500_arr = np.array([r["nifty500_tri_value"] for r in equity_curve_rows], dtype=float) if n500_base > 0 else None
    n500_dd = _compute_drawdown_series(n500_arr)[0] if n500_arr is not None else None

    style_arr = np.array([r["style_benchmark_value"] for r in equity_curve_rows], dtype=float) if style_base > 0 else None
    style_dd = _compute_drawdown_series(style_arr)[0] if style_arr is not None else None

    for idx, row in enumerate(equity_curve_rows):
        row["portfolio_drawdown_pct"] = round(float(port_dd[idx]), 4)
        row["nifty50_drawdown_pct"] = round(float(n50_dd[idx]), 4) if n50_dd is not None else None
        row["nifty500_drawdown_pct"] = round(float(n500_dd[idx]), 4) if n500_dd is not None else None
        row["style_benchmark_drawdown_pct"] = round(float(style_dd[idx]), 4) if style_dd is not None else None

    # Performance metrics
    port_metrics = _compute_series_metrics(
        master_dates,
        port_arr,
        rf,
        bench_values_50=n50_arr,
        bench_values_500=n500_arr,
        capital_basis=initial_capital,
    )
    n50_metrics = _compute_series_metrics(master_dates, n50_arr, rf, capital_basis=initial_capital) if n50_arr is not None else None
    n500_metrics = _compute_series_metrics(master_dates, n500_arr, rf, capital_basis=initial_capital) if n500_arr is not None else None
    style_metrics = None
    if style_arr is not None:
        base_sm = _compute_series_metrics(master_dates, style_arr, rf, capital_basis=initial_capital)
        rel_sm = _compute_style_benchmark_rel(master_dates, port_arr, style_arr, rf)
        excess_style = _round2(port_metrics["total_return_pct"] - base_sm["total_return_pct"])
        cagr_excess_style = (
            _round2(port_metrics["cagr_pct"] - base_sm["cagr_pct"])
            if (port_metrics.get("cagr_pct") is not None and base_sm.get("cagr_pct") is not None)
            else None
        )
        style_metrics = {
            **base_sm,
            **rel_sm,
            "index_code": style_code,
            "index_type": style_meta.get("index_type"),
            "label": style_meta.get("label") or style_code,
            "is_price_only": bool(style_meta.get("is_price_only")),
            "disclosure": style_meta.get("disclosure"),
            "excess_return_pct": excess_style,
            "excess_cagr_pct": cagr_excess_style,
        }
        if style_meta.get("disclosure"):
            warnings.append(str(style_meta["disclosure"]))

    # Excess return comparison
    excess_vs_n50 = _round2(port_metrics["total_return_pct"] - n50_metrics["total_return_pct"]) if n50_metrics else None
    excess_vs_n500 = _round2(port_metrics["total_return_pct"] - n500_metrics["total_return_pct"]) if n500_metrics else None
    cagr_excess_n50 = (
        _round2(port_metrics["cagr_pct"] - n50_metrics["cagr_pct"])
        if (n50_metrics and port_metrics["cagr_pct"] is not None and n50_metrics["cagr_pct"] is not None)
        else None
    )
    cagr_excess_n500 = (
        _round2(port_metrics["cagr_pct"] - n500_metrics["cagr_pct"])
        if (n500_metrics and port_metrics["cagr_pct"] is not None and n500_metrics["cagr_pct"] is not None)
        else None
    )

    periodic_returns = _compute_periodic_returns(master_dates, port_arr, capital_basis=initial_capital)

    # Stock & sector contribution with exact ₹0.00 accounting reconciliation
    final_total_val = float(equity_curve_rows[-1]["portfolio_value"])
    cov_by_sym = {c["symbol"]: c for c in (coverage_report or [])}
    contributions: List[Dict[str, Any]] = []
    sector_rollups: Dict[str, Dict[str, float]] = {}
    unrounded_stock_pnl_sum = 0.0

    contrib_syms = sorted(
        s for s in shares
        if target_weights.get(s, 0.0) > 0
        or stock_gross_buys.get(s, 0.0) > 0
        or stock_gross_sells.get(s, 0.0) > 0
        or shares.get(s, 0) > 0
    )
    for sym in contrib_syms:
        tw = float(target_weights.get(sym, 0.0))
        end_px = last_known_price.get(sym, 0.0)
        start_px = start_price_map.get(sym, end_px)
        end_mkt_val = shares[sym] * end_px
        pnl_inr = end_mkt_val + stock_gross_sells[sym] - stock_gross_buys[sym] + stock_dividends[sym] - stock_tx_costs[sym]
        unrounded_stock_pnl_sum += pnl_inr
        contrib_pct = (pnl_inr / initial_capital) * 100.0
        stock_ret_pct = (((end_px / start_px) - 1.0) * 100.0) if start_px > 0 else 0.0
        end_wt = (end_mkt_val / final_total_val) * 100.0 if final_total_val > 0 else 0.0
        sec_name = sector_by_sym.get(sym, "Indian Equities")
        cov_info = cov_by_sym.get(sym, {})

        if stock_missing_days[sym] > 2 and sym not in [w for w in warnings]:
            warnings.append(
                f"{sym} had {stock_missing_days[sym]} missing trading day(s) inside {effective_start.isoformat()}..{effective_end.isoformat()}; "
                "no synthetic prices were traded on missing dates."
            )

        contributions.append({
            "symbol": sym,
            "isin": isin_by_sym.get(sym),
            "exchange": exchange_by_sym.get(sym, "NSE"),
            "sector_name": sec_name,
            "target_weight_pct": _round4(tw),
            "actual_initial_weight_pct": _round4(actual_initial_weight.get(sym, 0.0)),
            "ending_weight_pct": _round4(end_wt),
            "start_price": _round4(start_px),
            "end_price": _round4(end_px),
            "stock_return_pct": _round2(stock_ret_pct),
            "realized_unrealized_pnl": _round2(pnl_inr),
            "dividend_income": _round2(stock_dividends[sym]),
            "transaction_costs": _round2(stock_tx_costs[sym]),
            "contribution_to_return_pct": _round4(contrib_pct),
            "available_observations": int(cov_info.get("available_observations", len(master_dates) - stock_missing_days[sym])),
            "expected_observations": int(cov_info.get("expected_observations", len(master_dates))),
            "missing_date_ranges": cov_info.get("missing_date_ranges", []),
            "history_status": cov_info.get("history_status", "PARTIAL_GAPS" if stock_missing_days[sym] > 2 else "COMPLETE"),
        })

        sr = sector_rollups.setdefault(sec_name, {"pnl_inr": 0.0, "contribution_pct": 0.0, "ending_weight_pct": 0.0, "stocks_count": 0})
        sr["pnl_inr"] += pnl_inr
        sr["contribution_pct"] += contrib_pct
        sr["ending_weight_pct"] += end_wt
        sr["stocks_count"] += 1

    contributions.sort(key=lambda c: c["realized_unrealized_pnl"], reverse=True)
    sector_contributions = [
        {
            "sector_name": sec_k,
            "pnl_inr": _round2(v["pnl_inr"]),
            "contribution_to_return_pct": _round2(v["contribution_pct"]),
            "ending_weight_pct": _round2(v["ending_weight_pct"]),
            "stocks_count": int(v["stocks_count"]),
        }
        for sec_k, v in sorted(sector_rollups.items(), key=lambda kv: kv[1]["pnl_inr"], reverse=True)
    ]

    sum_stock_pnl = sum(c["realized_unrealized_pnl"] for c in contributions)
    reconciliation_diff = _round2(port_metrics["total_pnl"] - sum_stock_pnl)
    unrounded_reconciliation_diff = round((total_val - initial_capital) - unrounded_stock_pnl_sum, 6)

    # Gross vs net return attribution
    total_costs_val = _round2(agg_costs["total_transaction_costs"])
    gross_pnl = _round2(port_metrics["total_pnl"] + total_costs_val)
    gross_return_pct = _round2((gross_pnl / initial_capital) * 100.0)
    cost_drag_pct = _round2((total_costs_val / initial_capital) * 100.0)
    div_contrib_pct = _round2((agg_costs["total_dividends_received"] / initial_capital) * 100.0)
    avg_cash_pct = _round2(float(np.mean([r["cash_balance"] / max(r["portfolio_value"], 1.0) * 100.0 for r in equity_curve_rows])))

    rebalance_summary = {
        "rebalance_frequency": rebalance_frequency,
        "total_rebalance_events": len(rebalance_history_snapshots),
        "initial_stocks_added": int(initial_alloc_snapshot.get("new_stocks_added_count", 0)),
        "initial_shares_bought": int(initial_alloc_snapshot.get("total_bought_shares", 0)),
        "initial_buy_value_inr": _round2(float(initial_alloc_snapshot.get("total_buy_value_inr", 0.0))),
        "total_new_stocks_added": sum(int(e.get("new_stocks_added_count", 0)) for e in rebalance_history_snapshots),
        "total_stock_buys": sum(int(e.get("stocks_bought_count", 0)) for e in rebalance_history_snapshots),
        "total_stock_sells": sum(int(e.get("stocks_sold_count", 0)) for e in rebalance_history_snapshots),
        "total_stock_exits": sum(int(e.get("stocks_exited_count", 0)) for e in rebalance_history_snapshots),
        "total_stock_holds": sum(int(e.get("stocks_held_count", 0)) for e in rebalance_history_snapshots),
        "total_shares_bought": sum(int(e.get("total_bought_shares", 0)) for e in rebalance_history_snapshots),
        "total_shares_sold": sum(int(e.get("total_sold_shares", 0)) for e in rebalance_history_snapshots),
        "total_buy_value_inr": _round2(sum(float(e.get("total_buy_value_inr", 0.0)) for e in rebalance_history_snapshots)),
        "total_sell_value_inr": _round2(sum(float(e.get("total_sell_value_inr", 0.0)) for e in rebalance_history_snapshots)),
        "total_rebalance_costs_inr": _round2(sum(float(e.get("total_cost_inr", 0.0)) for e in rebalance_history_snapshots)),
        "note": (
            f"Mode B dynamically re-selects and re-weights {universe_index_code or 'NIFTY_50'} constituents at every "
            "scheduled rebalance strictly using NSE XBRL filings, trailing prices, and India VIX/Nifty regime known <= signal_date "
            "(T+1 execution; exits rotated-out or delisted stocks)."
            if is_mode_b
            else (
                "Mode A evaluates a fixed historical equity basket: Day 0 establishes the starting positions, "
                "and each scheduled rebalance records positions newly entered from 0 shares, bought/increased, "
                "trimmed/sold, exited, or held unchanged."
            )
        ),
    }

    final_weights = {c["symbol"]: c["ending_weight_pct"] for c in contributions}
    allocation_snapshots = {
        "recommended": {s: _round2(w) for s, w in target_weights.items()},
        "initial_executed": initial_alloc_snapshot,
        "final": {
            "date": effective_end.isoformat(),
            "cash_pct": _round2((cash_balance / final_total_val) * 100.0) if final_total_val > 0 else 0.0,
            "weights": final_weights,
        },
        "rebalance_snapshots": rebalance_history_snapshots,
        "rebalance_summary": rebalance_summary,
        "avg_cash_pct": avg_cash_pct,
    }

    overall_cost_evidence = (
        "unavailable"
        if "unavailable" in cost_evidence_statuses
        else ("estimated" if "estimated" in cost_evidence_statuses else "verified")
    )

    transaction_summary = {
        "total_purchase_value": _round2(agg_costs["total_buy_value"]),
        "total_sell_value": _round2(agg_costs["total_sell_value"]),
        "number_of_trades": int(agg_costs["total_trades"]),
        "rebalance_events": int(agg_costs["rebalance_events"]),
        "initial_stocks_added": rebalance_summary["initial_stocks_added"],
        "rebalance_new_stocks_added": rebalance_summary["total_new_stocks_added"],
        "rebalance_bought_shares": rebalance_summary["total_shares_bought"],
        "rebalance_sold_shares": rebalance_summary["total_shares_sold"],
        "rebalance_hold_decisions": rebalance_summary["total_stock_holds"],
        "dividend_events": int(agg_costs["dividend_events"]),
        "brokerage": _round2(agg_costs["brokerage"]),
        "stt": _round2(agg_costs["stt"]),
        "exchange_charges": _round2(agg_costs["exchange_charges"]),
        "nse_transaction_charges": _round2(agg_costs["nse_transaction_charges"]),
        "nse_ipft_charges": _round2(agg_costs["nse_ipft_charges"]),
        "bse_transaction_charges": _round2(agg_costs["bse_transaction_charges"]),
        "sebi_charges": _round2(agg_costs["sebi_charges"]),
        "stamp_duty": _round2(agg_costs["stamp_duty"]),
        "gst": _round2(agg_costs["gst"]),
        "dp_charges": _round2(agg_costs["dp_charges"]),
        "dp_depository_component": _round2(agg_costs["dp_depository_component"]),
        "dp_broker_component": _round2(agg_costs["dp_broker_component"]),
        "dp_base_fee": _round2(agg_costs["dp_base_fee"]),
        "dp_gst_component": _round2(agg_costs["dp_gst_component"]),
        "dp_chargeable_scrip_days": int(agg_costs["dp_chargeable_scrip_days"]),
        "statutory_total": _round2(
            agg_costs["stt"]
            + agg_costs["exchange_charges"]
            + agg_costs["nse_ipft_charges"]
            + agg_costs["sebi_charges"]
            + agg_costs["stamp_duty"]
            + agg_costs["gst"]
        ),
        "slippage_cost": _round2(agg_costs["slippage_cost"]),
        "total_transaction_costs": total_costs_val,
        "dividend_receipts": _round2(agg_costs["total_dividends_received"]),
        "gross_pnl_before_costs": gross_pnl,
        "gross_return_pct_before_costs": gross_return_pct,
        "transaction_cost_drag_pct": cost_drag_pct,
        "dividend_contribution_pct": div_contrib_pct,
        "cash_drag_avg_pct": avg_cash_pct,
        "reconciliation_diff_inr": reconciliation_diff,
        "unrounded_reconciliation_diff_inr": unrounded_reconciliation_diff,
        "broker_profile_name": broker_profile.broker_name,
        "costs_included": include_transaction_costs,
        "include_dp_charges": bool(include_dp_charges and include_transaction_costs),
        "dp_account_type": dp_account_type if include_dp_charges else "none",
        "custom_dp_charge": float(custom_dp_charge) if custom_dp_charge is not None else None,
        "cost_evidence_status": overall_cost_evidence,
        "fee_schedule_version": COST_MODEL_VERSION,
        "slippage_bps": float(slippage_bps),
    }

    summary_metrics = {
        **port_metrics,
        "backtest_mode": "MODE_B_POINT_IN_TIME" if is_mode_b else "MODE_A_HISTORICAL_BASKET",
        "universe_index_code": universe_index_code,
        "excess_return_vs_nifty50_tri_pct": excess_vs_n50,
        "excess_return_vs_nifty500_tri_pct": excess_vs_n500,
        "excess_cagr_vs_nifty50_tri_pct": cagr_excess_n50,
        "excess_cagr_vs_nifty500_tri_pct": cagr_excess_n500,
        "outperformed_nifty50_tri": (excess_vs_n50 > 0) if excess_vs_n50 is not None else None,
        "outperformed_nifty500_tri": (excess_vs_n500 > 0) if excess_vs_n500 is not None else None,
        "excess_return_vs_style_pct": style_metrics.get("excess_return_pct") if style_metrics else None,
        "style_benchmark_label": style_metrics.get("label") if style_metrics else None,
        "gross_return_pct": gross_return_pct,
        "transaction_cost_drag_pct": cost_drag_pct,
        "dividend_contribution_pct": div_contrib_pct,
        "cash_balance_final": _round2(cash_balance),
        "cash_pct_final": allocation_snapshots["final"]["cash_pct"],
        "reconciliation_diff_inr": reconciliation_diff,
        "unrounded_reconciliation_diff_inr": unrounded_reconciliation_diff,
        "regime_summary": regime_counts if regime_series else None,
        "forced_delisting_exits": forced_delisting_exits,
    }

    benchmark_metrics = {
        "nifty50_tri": n50_metrics,
        "nifty500_tri": n500_metrics,
        **({"style_benchmark": style_metrics} if style_metrics is not None else {}),
        "metadata": benchmark_metadata or {},
    }

    gen_date_str = portfolio_generated_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if portfolio_generated_at else "user-selected / current date"
    if is_mode_b:
        primary_disclosure = (
            f"MODE B — POINT-IN-TIME ZERO-LOOK-AHEAD STRATEGY SIMULATION: Rebalances across "
            f"{effective_start.isoformat()}..{effective_end.isoformat()} evaluated constituents active on each signal date "
            f"({universe_index_code or 'NIFTY_50'}), quarterly NSE XBRL fundamentals with filing timestamps strictly "
            "<= signal_date 15:30 IST, trailing price volatility strictly <= signal_date, and point-in-time India VIX / Nifty 50 regime states. "
            "Historical news sentiment and Gemini LLM agents are intentionally excluded (free RSS lacks multi-year history and LLMs retain post-training memorization bias); "
            f"a constant {rf:.1f}% risk-free rate is applied across the window."
        )
    else:
        primary_disclosure = (
            f"MODE A — RETROSPECTIVE HISTORICAL BASKET SIMULATION DISCLOSURE: This simulation evaluates a fixed basket of "
            f"stocks (portfolio composition generated/selected around {gen_date_str}) against historical prices from "
            f"{effective_start.isoformat()} to {effective_end.isoformat()}. Applying today's stock selection backwards introduces "
            "look-ahead and selection bias. This simulation MUST NOT be interpreted as a historical investment track record "
            "or proof that Lucid would have recommended these stocks on the start date."
        )

    disclosures = [
        primary_disclosure,
        *(
            [
                f"STYLE BENCHMARK PRICE-INDEX DISCLOSURE: {style_metrics['disclosure']}"
            ]
            if (style_metrics and style_metrics.get("disclosure"))
            else []
        ),
        (
            "HYPOTHETICAL SIMULATION & PAST PERFORMANCE: All portfolio and benchmark figures represent hypothetical simulated "
            "returns under documented execution assumptions. Past performance does not guarantee future results; real execution "
            "varies due to market impact, liquidity, taxes, and price slippage."
        ),
        (
            "REGULATORY NOTICE (SEBI PaRRVA / IA / RA): Lucid is a non-custodial analytical portfolio engineering platform. "
            "This backtest has NOT been verified by SEBI's Past Risk and Return Verification Agency (PaRRVA) and does NOT "
            "constitute SEBI-registered investment advice, performance advertising, or guaranteed return projection."
        ),
        (
            "TRANSACTION LEVIES VS INCOME TAX: Simulated transaction costs include effective-dated Indian equity statutory "
            "levies (STT, Stamp Duty, SEBI fees, NSE/BSE charges, 18% GST), configurable brokerage/DP charges, and slippage. "
            "Capital gains / dividend income taxes are intentionally excluded and vary by investor tax slab and holding period."
        ),
    ]

    data_quality = {
        "requested_start_date": requested_start_date.isoformat(),
        "requested_end_date": requested_end_date.isoformat(),
        "effective_start_date": effective_start.isoformat(),
        "effective_end_date": effective_end.isoformat(),
        "observations_evaluated": len(equity_curve_rows),
        "calendar_reconciliation": calendar_reconciliation,
        "warnings": list(dict.fromkeys(warnings)),
        "has_warnings": len(warnings) > 0,
        "replay_metadata": {
            "replay_type": "CONTROLLED_RESEARCH_REPLAY" if is_mode_b else "RETROSPECTIVE_BASKET_SIMULATION",
            "replay_type_note": (
                "Frozen current deterministic recommendation/optimizer code applied to historical PIT data. "
                "Not a historical production replay (prior release/LLM prompt/model archives are unavailable)."
                if is_mode_b
                else "Today's or user-supplied stock basket simulated backwards over historical prices."
            ),
            "application_version": ENGINE_VERSION,
            "methodology_version": METHODOLOGY_VERSION,
            "optimizer_version": "SLSQP_SCIPY_V1",
            "cost_model_version": COST_MODEL_VERSION,
            "llm_mode": "EXCLUDED_DETERMINISTIC_PIT" if is_mode_b else "NOT_APPLICABLE_FIXED_BASKET",
            "prompt_hash": None,
            "news_archive_mode": "EXCLUDED_NO_MULTIYEAR_ARCHIVE" if is_mode_b else "NOT_USED",
            "investor_profile_used": {
                "profile_mode": "FIXED_PROFILE",
                "risk_category": risk_category or "moderate",
                "universe_index_code": universe_index_code if is_mode_b else "USER_BASKET",
                "regime_tilt_enabled": bool(regime_tilt_enabled) if is_mode_b else False,
                "initial_capital_inr": _round2(initial_capital),
                "cash_reserve_pct": _round2(effective_cash_pct),
                "rebalance_frequency": rebalance_frequency,
                "dividend_handling": dividend_handling,
            },
            "execution_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        },
        "provenance": data_provenance or {
            "provider": "Synthetic / Caller Supplied",
            "provider_tier": "TEST_OR_CUSTOM",
            "is_realtime_licensed": False,
            "commercial_redistribution_permitted": False,
        },
        "benchmark_sources": {
            **(benchmark_metadata or {}),
            **(
                {
                    style_code: {
                        "label": style_meta.get("label") or style_code,
                        "index_code": style_code,
                        "index_type": style_meta.get("index_type"),
                        "is_price_only": bool(style_meta.get("is_price_only")),
                        "source_name": (
                            "NSE Indices Limited (niftyindices.com) — Total Returns Index"
                            if not style_meta.get("is_price_only")
                            else f"Yahoo Finance Price Index ({style_code}, excludes dividends)"
                        ),
                    }
                }
                if (style_code and style_base > 0)
                else {}
            ),
        },
        "assumptions": {
            "timezone": "Asia/Kolkata",
            "whole_shares_enforced": True,
            "no_fractional_shares": True,
            "signal_execution_convention": "Signal evaluated at close(t); trades executed at next valid trading day t+1 (zero look-ahead).",
            "corporate_actions": "Split-adjusted close prices paired with explicit ex-date cash dividend ledger (zero dividend double counting).",
            "dividend_handling": dividend_handling,
            "risk_free_rate_pct": rf,
            "trading_days_per_year": 252,
            "min_days_for_annualization": MIN_ANNUALIZATION_TRADING_DAYS,
            "engine_version": ENGINE_VERSION,
            "methodology_version": METHODOLOGY_VERSION,
        },
        "fee_assumptions": {
            "fee_schedule_version": COST_MODEL_VERSION,
            "cost_evidence_status": overall_cost_evidence,
            "include_dp_charges": bool(include_dp_charges and include_transaction_costs),
            "dp_account_type": dp_account_type if include_dp_charges else "none",
            "custom_dp_charge": float(custom_dp_charge) if custom_dp_charge is not None else None,
            "dp_schedules_applied": sorted(dp_schedule_ids_used),
            "dp_frequency": "Once per ISIN/scrip per chargeable delivery sell settlement day",
            "gst_rule": "18% GST on Brokerage + Exchange Tx + NSE IPFT + SEBI Turnover Fee (DP fee includes its own 18% GST)",
        },
        "limitations": (
            [
                "Mode B enforces point-in-time NSE XBRL filings (`reported_at <= signal_date 15:30 IST`), historical Nifty 50 reconstitution dates, and strict historical regime states; non-Nifty50 indices remain snapshot-constrained where multi-year reconstitution CSVs are not publicly published.",
                "Historical news sentiment and Gemini LLM agents are excluded from Mode B (no free multi-year Indian RSS archive, and LLM pretraining introduces future-outcome memorization bias).",
                f"Risk-adjusted ratios (Sharpe, Sortino, Jensen Alpha) apply a flat {rf:.1f}% risk-free benchmark rather than historical daily 10Y G-Sec yield series.",
                "Historical OHLCV from public research feeds is delayed/EOD and non-commercial unless upgraded to a licensed vendor feed.",
                "Indian capital gains income tax (STCG/LTCG) is excluded from transaction costs.",
            ]
            if is_mode_b
            else [
                "Mode A evaluates today's chosen stock basket retrospectively and contains inherent survivorship and selection bias.",
                "Historical OHLCV from public research feeds is delayed/EOD and non-commercial unless upgraded to a licensed vendor feed.",
                "Indian capital gains income tax (STCG/LTCG) is excluded from transaction costs.",
            ]
        ),
    }

    return {
        "effective_start_date": effective_start,
        "effective_end_date": effective_end,
        "summary_metrics": summary_metrics,
        "benchmark_metrics": benchmark_metrics,
        "returns_breakdown": {
            **periodic_returns,
            "sector_contributions": sector_contributions,
        },
        "transaction_summary": transaction_summary,
        "allocation_snapshots": allocation_snapshots,
        "data_quality": data_quality,
        "disclosures": disclosures,
        "equity_curve": equity_curve_rows,
        "trades": trades_log,
        "contributions": contributions,
        "has_warnings": len(warnings) > 0,
    }


def run_persisted_backtest_job(
    db_session_factory: Any,
    backtest_id: uuid.UUID,
    payload: Dict[str, Any],
) -> None:
    """
    Executes a persisted BacktestRun lifecycle cleanly in a background thread without blocking FastAPI's event loop.
    Updates status step-by-step and rolls back/fails cleanly without publishing partial results on failure.
    """
    db: Session = db_session_factory()
    try:
        run = db.query(BacktestRun).filter(BacktestRun.backtest_id == backtest_id).first()
        if not run or run.status == "cancelled":
            return

        run.started_at = datetime.now(timezone.utc)
        run.status = "validating_securities"
        run.status_message = "Validating selected securities against NSE/BSE universe..."
        db.commit()

        req_start: date = payload["requested_start_date"]
        req_end: date = payload["requested_end_date"]
        validate_backtest_date_range(req_start, req_end)

        backtest_mode = str(
            payload.get("backtest_mode") or getattr(run, "backtest_mode", "MODE_A_HISTORICAL_BASKET") or "MODE_A_HISTORICAL_BASKET"
        )
        pit_universe_code = str(
            payload.get("pit_universe_code") or getattr(run, "pit_universe_code", None) or "NIFTY_50"
        ).strip().upper()
        style_benchmark_req = normalize_style_benchmark_code(
            payload.get("style_benchmark_code") or getattr(run, "style_benchmark_code", None)
        )
        regime_tilt_enabled = bool(
            payload.get("regime_tilt_enabled", getattr(run, "regime_tilt_enabled", True))
        )

        mode_b_warnings: List[str] = []
        raw_holdings_input = list(payload.get("holdings") or [])

        if backtest_mode == "MODE_B_POINT_IN_TIME":
            mode_b_chk = check_mode_b_availability(
                db, req_start, req_end, universe_index_code=pit_universe_code
            )
            if not mode_b_chk["available"]:
                run.status = "failed"
                run.status_message = "Point-in-Time Strategy Backtest (Mode B) unavailable."
                run.error_message = mode_b_chk["reason"]
                db.commit()
                return
            mode_b_warnings.extend(mode_b_chk.get("warnings", []))

            if pit_universe_code != "CUSTOM_BASKET" or not raw_holdings_input:
                if pit_universe_code == "SURVIVORSHIP_NSE_ALL":
                    pool_rows = get_index_constituents_as_of(
                        db, "SURVIVORSHIP_NSE_ALL", req_start, include_inactive=True
                    )
                    end_rows = get_index_constituents_as_of(
                        db, "SURVIVORSHIP_NSE_ALL", req_end, include_inactive=True
                    )
                    # Restrict full-market survivorship pool to stocks with PIT filings or inactive/delisted history
                    pit_sec_set = {
                        r[0]
                        for r in db.query(FundamentalMetric.security_id)
                        .filter(FundamentalMetric.reported_at.isnot(None))
                        .distinct()
                        .all()
                    }
                    merged_pool: Dict[str, Dict[str, Any]] = {}
                    for r in pool_rows + end_rows:
                        if r["security_id"] in pit_sec_set or r["trading_status"] != "active":
                            merged_pool[r["symbol"]] = {
                                "symbol": r["symbol"],
                                "isin": r["isin"],
                                "exchange": "NSE",
                                "weight_pct": 0.0,
                            }
                    raw_holdings_input = list(merged_pool.values())
                else:
                    hist_members = (
                        db.query(IndexConstituentHistory)
                        .filter(
                            IndexConstituentHistory.index_code == pit_universe_code,
                            IndexConstituentHistory.effective_from <= req_end,
                            (
                                IndexConstituentHistory.effective_until.is_(None)
                                | (IndexConstituentHistory.effective_until >= req_start)
                            ),
                        )
                        .all()
                    )
                    dedup_map: Dict[str, Dict[str, Any]] = {}
                    for hm in hist_members:
                        sym_u = hm.symbol.upper()
                        if sym_u not in dedup_map:
                            dedup_map[sym_u] = {
                                "symbol": sym_u,
                                "isin": hm.isin,
                                "exchange": "NSE",
                                "weight_pct": 0.0,
                            }
                    if dedup_map:
                        raw_holdings_input = list(dedup_map.values())

        res_sec = resolve_backtest_securities(
            db,
            raw_holdings_input,
            allow_historical_inactive=(backtest_mode == "MODE_B_POINT_IN_TIME"),
        )
        if backtest_mode == "MODE_B_POINT_IN_TIME" and res_sec["valid_items"]:
            # In Mode B multi-year archive pools, skip failed unmapped symbols gracefully while logging notice
            for k in ("invalid_items", "inactive_items", "unsupported_items"):
                for err in res_sec[k]:
                    mode_b_warnings.append(err["reason"])
        elif not res_sec["can_proceed"]:
            problems = []
            for k in ("invalid_items", "inactive_items", "unsupported_items"):
                for err in res_sec[k]:
                    problems.append(err["reason"])
            run.status = "failed"
            run.status_message = "Security validation failed."
            run.error_message = "; ".join(problems) or "No valid securities provided."
            db.commit()
            return

        valid_items = res_sec["valid_items"]
        # Refresh status -> fetching_data
        run = db.query(BacktestRun).filter(BacktestRun.backtest_id == backtest_id).first()
        if not run or run.status == "cancelled":
            return
        run.status = "fetching_data"
        run.status_message = "Fetching historical stock prices, corporate actions, and Nifty TRI benchmarks..."
        db.commit()

        bench_data = fetch_and_cache_benchmark_tri(
            db,
            start_date=req_start,
            end_date=req_end,
            allow_live_fetch=bool(payload.get("allow_live_fetch", True)),
            allow_price_index_fallback=bool(payload.get("allow_price_index_fallback", False)),
        )
        n50_dates = sorted(bench_data["series"].get("NIFTY_50_TRI", {}).keys())
        n500_dates = sorted(bench_data["series"].get("NIFTY_500_TRI", {}).keys())
        expected_dates = n50_dates or n500_dates

        if not n50_dates and not n500_dates and not payload.get("allow_missing_benchmarks", False):
            run.status = "failed"
            run.status_message = "Nifty 50 TRI & Nifty 500 TRI historical data unavailable."
            run.error_message = "; ".join(bench_data["warnings"]) or "Total Returns Index benchmark data unavailable."
            db.commit()
            return

        hist_fetch_start = (
            req_start - timedelta(days=200)
            if backtest_mode == "MODE_B_POINT_IN_TIME"
            else req_start
        )
        hist_data = fetch_and_cache_security_history(
            db,
            resolved_items=valid_items,
            start_date=hist_fetch_start,
            end_date=req_end,
            expected_trading_dates=expected_dates,
            allow_live_fetch=bool(payload.get("allow_live_fetch", True)),
        )

        # Resolve cap/style-matched benchmark (Nifty Midcap 150 / Smallcap 250) when requested
        style_data: Optional[Dict[str, Any]] = None
        eff_style_code: Optional[str] = None
        if style_benchmark_req == "AUTO":
            if pit_universe_code == "NIFTY_SMALLCAP_250":
                eff_style_code = "NIFTY_SMALLCAP_250"
            elif pit_universe_code in ("NIFTY_MIDCAP_150", "NIFTY_500"):
                eff_style_code = "NIFTY_MIDCAP_150"
            else:
                # For Mode A baskets, auto-attach Midcap 150 when non-Nifty-50 stocks dominate
                n50_syms = {
                    r["symbol"].upper()
                    for r in get_index_constituents_as_of(db, "NIFTY_50", req_end, include_inactive=True)
                }
                if n50_syms:
                    non_n50 = sum(1 for it in valid_items if it["symbol"].upper() not in n50_syms)
                    if non_n50 > len(valid_items) * 0.4:
                        eff_style_code = "NIFTY_MIDCAP_150"
        elif style_benchmark_req in ("NIFTY_MIDCAP_150", "NIFTY_SMALLCAP_250"):
            eff_style_code = style_benchmark_req

        if eff_style_code:
            try:
                style_res = fetch_and_cache_style_benchmark(
                    db,
                    style_code=eff_style_code,
                    start_date=req_start,
                    end_date=req_end,
                    allow_pri_fallback=True,
                    allow_live_fetch=bool(payload.get("allow_live_fetch", True)),
                )
                if style_res.get("series"):
                    style_data = style_res
            except Exception as style_exc:
                logger.debug("Optional style benchmark fetch skipped (%s): %s", eff_style_code, style_exc)

        # Load historical regime replay strictly as-of each calendar date (when synced)
        regime_series_map: Optional[Dict[date, Dict[str, Any]]] = None
        try:
            cal_for_regime = expected_dates or sorted(
                {d for df in hist_data["price_frames"].values() for d in df.index}
            )
            if cal_for_regime:
                reg_tmp = get_regime_series_as_of(db, cal_for_regime)
                if any(r.get("has_vix_observation") or r.get("has_nsei_observation") for r in reg_tmp.values()):
                    regime_series_map = reg_tmp
        except Exception:
            regime_series_map = None

        weight_resolver_fn = None
        if backtest_mode == "MODE_B_POINT_IN_TIME":
            listing_meta_map = {it["symbol"].upper(): it for it in valid_items}
            mode_b_max_h = int(payload.get("mode_b_max_holdings", 12))
            mode_b_risk_cat = str(payload.get("risk_category", "moderate"))
            base_cash = float(run.cash_reserve_pct)

            def _resolve_mode_b(sig_dt: date, _px: Dict[str, float]) -> Tuple[Dict[str, float], float, Dict[str, Any]]:
                """Computes point-in-time Mode B weights strictly from data known on the signal date."""
                reg_state = regime_series_map.get(sig_dt) if regime_series_map else None
                return compute_mode_b_weights_as_of(
                    db=db,
                    signal_date=sig_dt,
                    universe_index_code=pit_universe_code,
                    price_frames=hist_data["price_frames"],
                    listing_meta_by_sym=listing_meta_map,
                    regime_state=reg_state,
                    regime_tilt_enabled=regime_tilt_enabled,
                    base_cash_reserve_pct=base_cash,
                    max_holdings=mode_b_max_h,
                    risk_category=mode_b_risk_cat,
                )

            weight_resolver_fn = _resolve_mode_b

        # Check cancellation before heavy calculation
        db.refresh(run)
        if run.status == "cancelled":
            return
        run.status = "calculating_portfolio"
        run.status_message = "Simulating daily portfolio equity curve, rebalancing, and transaction costs..."
        db.commit()

        sim = simulate_backtest(
            holdings=valid_items,
            price_frames=hist_data["price_frames"],
            requested_start_date=req_start,
            requested_end_date=req_end,
            initial_capital=float(run.initial_capital),
            cash_reserve_pct=float(run.cash_reserve_pct),
            allocation_method=run.allocation_method,
            rebalance_frequency=run.rebalance_frequency,
            drift_threshold_pct=float(run.drift_threshold_pct) if run.drift_threshold_pct is not None else None,
            dividend_handling=run.dividend_handling,
            include_transaction_costs=bool(run.include_transaction_costs),
            broker_profile_id=run.broker_profile_id,
            custom_brokerage_pct=float(run.custom_brokerage_pct) if run.custom_brokerage_pct is not None else None,
            custom_brokerage_flat=float(run.custom_brokerage_flat) if run.custom_brokerage_flat is not None else None,
            slippage_bps=float(run.slippage_bps),
            include_dp_charges=bool(getattr(run, "include_dp_charges", True)),
            dp_account_type=str(getattr(run, "dp_account_type", "standard") or "standard"),
            custom_dp_charge=float(run.custom_dp_charge) if getattr(run, "custom_dp_charge", None) is not None else None,
            risk_free_rate_pct=float(run.risk_free_rate_pct),
            benchmark_series=bench_data["series"],
            benchmark_metadata=bench_data["metadata"],
            missing_data_policy=str(payload.get("missing_data_policy", "common_start")),
            portfolio_generated_at=run.portfolio_generated_at,
            coverage_report=hist_data["coverage"],
            data_provenance=hist_data["data_provenance"],
            backtest_mode=backtest_mode,
            style_benchmark_series=style_data.get("series") if style_data else None,
            style_benchmark_meta=style_data if style_data else None,
            regime_series=regime_series_map,
            target_weight_resolver=weight_resolver_fn,
            universe_index_code=pit_universe_code if backtest_mode == "MODE_B_POINT_IN_TIME" else None,
            risk_category=str(payload.get("risk_category", "moderate")),
            regime_tilt_enabled=regime_tilt_enabled,
        )

        # Merge benchmark + history + Mode B warnings cleanly
        merged_warnings = list(
            dict.fromkeys(
                mode_b_warnings
                + bench_data["warnings"]
                + hist_data["warnings"]
                + sim["data_quality"]["warnings"]
            )
        )
        if res_sec["duplicate_items"]:
            merged_warnings.append(
                f"Removed {len(res_sec['duplicate_items'])} duplicate NSE/BSE listing(s) via ISIN deduplication: "
                + ", ".join(d["symbol"] for d in res_sec["duplicate_items"])
            )
        sim["data_quality"]["warnings"] = merged_warnings
        sim["data_quality"]["has_warnings"] = len(merged_warnings) > 0
        sim["data_quality"]["coverage_by_security"] = hist_data["coverage"]

        db.refresh(run)
        if run.status == "cancelled":
            return
        run.status = "calculating_benchmarks"
        run.status_message = "Aligning Nifty 50 TRI & Nifty 500 TRI comparative returns..."
        db.commit()

        # Persist results atomically cleanly inside single commit
        run.status = "generating_metrics"
        run.status_message = "Storing performance analytics and attribution breakdown..."
        db.commit()

        db.refresh(run)
        if run.status == "cancelled":
            return

        # Clear any stale rows just in case of retry
        db.query(BacktestEquityPoint).filter(BacktestEquityPoint.backtest_id == backtest_id).delete()
        db.query(BacktestTrade).filter(BacktestTrade.backtest_id == backtest_id).delete()
        db.query(BacktestStockContribution).filter(BacktestStockContribution.backtest_id == backtest_id).delete()

        for pt in sim["equity_curve"]:
            db.add(BacktestEquityPoint(backtest_id=backtest_id, **pt))
        for tr in sim["trades"]:
            db.add(BacktestTrade(backtest_id=backtest_id, **tr))
        for ct in sim["contributions"]:
            db.add(BacktestStockContribution(
                backtest_id=backtest_id,
                symbol=ct["symbol"],
                isin=ct["isin"],
                exchange=ct["exchange"],
                sector_name=ct["sector_name"],
                target_weight_pct=ct["target_weight_pct"],
                actual_initial_weight_pct=ct["actual_initial_weight_pct"],
                ending_weight_pct=ct["ending_weight_pct"],
                start_price=ct["start_price"],
                end_price=ct["end_price"],
                stock_return_pct=ct["stock_return_pct"],
                realized_unrealized_pnl=ct["realized_unrealized_pnl"],
                dividend_income=ct["dividend_income"],
                transaction_costs=ct["transaction_costs"],
                contribution_to_return_pct=ct["contribution_to_return_pct"],
                available_observations=ct["available_observations"],
                expected_observations=ct["expected_observations"],
                missing_date_ranges_json=ct["missing_date_ranges"],
                history_status=ct["history_status"],
            ))

        run.fee_schedule_version = COST_MODEL_VERSION
        run.effective_start_date = sim["effective_start_date"]
        run.effective_end_date = sim["effective_end_date"]
        run.input_composition_json = valid_items
        run.summary_metrics_json = sim["summary_metrics"]
        run.benchmark_metrics_json = sim["benchmark_metrics"]
        run.returns_breakdown_json = sim["returns_breakdown"]
        run.transaction_summary_json = sim["transaction_summary"]
        run.allocation_snapshots_json = sim["allocation_snapshots"]
        run.data_quality_json = sim["data_quality"]
        run.disclosures_json = sim["disclosures"]
        run.completed_at = datetime.now(timezone.utc)
        run.status = "completed_with_warnings" if merged_warnings else "completed"
        run.status_message = (
            "Completed with data-quality notices." if merged_warnings else "Backtest completed successfully."
        )
        run.error_message = None
        db.commit()

    except Exception as exc:
        db.rollback()
        try:
            fail_run = db.query(BacktestRun).filter(BacktestRun.backtest_id == backtest_id).first()
            if fail_run and fail_run.status != "cancelled":
                # Guarantee failed run NEVER leaves partial outputs visible as completed
                db.query(BacktestEquityPoint).filter(BacktestEquityPoint.backtest_id == backtest_id).delete()
                db.query(BacktestTrade).filter(BacktestTrade.backtest_id == backtest_id).delete()
                db.query(BacktestStockContribution).filter(BacktestStockContribution.backtest_id == backtest_id).delete()
                fail_run.status = "failed"
                fail_run.status_message = "Backtest simulation failed."
                fail_run.error_message = str(exc)
                fail_run.summary_metrics_json = {}
                fail_run.benchmark_metrics_json = {}
                fail_run.completed_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()
