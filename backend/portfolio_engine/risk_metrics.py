"""
Portfolio Risk and Diversification Metrics Calculator.
Computes Expected Return, Annualized Volatility, Sharpe Ratio, and Herfindahl Diversification Score
using empirical DB price histories (when available) or deterministic factor/CAPM fundamentals.
"""

from typing import List, Dict, Any, Optional, Tuple
import numpy as np

try:
    from backend.config import settings
    from backend.portfolio_engine.factors import get_equity_factors
    DEFAULT_RF = getattr(settings, "risk_free_rate_pct", 7.0)
except ImportError:
    from portfolio_engine.factors import get_equity_factors
    DEFAULT_RF = 7.0


def _compute_empirical_moments(
    symbols: List[str],
    db: Any,
    lookback_days: int = 252,
) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """
    Computes annualized mean returns (%) and annualized covariance matrix (%^2)
    from aligned DB MarketPrice histories when all symbols share >= 20 daily returns.
    """
    if db is None or not symbols:
        return None
    try:
        try:
            from backend.models import InstrumentListing
            from backend.market_data.quality import get_deduped_price_series_by_listing
        except ImportError:
            from models import InstrumentListing
            from market_data.quality import get_deduped_price_series_by_listing

        clean_syms = [str(s or "").strip().upper() for s in symbols]
        series_map: Dict[str, Dict[Any, float]] = {}

        listings = (
            db.query(InstrumentListing)
            .filter(InstrumentListing.symbol.in_(clean_syms))
            .all()
        )
        listing_by_sym: Dict[str, Any] = {}
        for l in listings:
            sym_u = l.symbol.upper()
            if sym_u not in listing_by_sym or getattr(l, "is_primary", False):
                listing_by_sym[sym_u] = l.listing_id

        if len(listing_by_sym) != len(set(clean_syms)):
            return None

        deduped = get_deduped_price_series_by_listing(
            db,
            list(listing_by_sym.values()),
            limit_per_listing=lookback_days + 1,
            use_adjusted=True,
            single_source=True,
            min_bars=21,
        )
        for sym_u in set(clean_syms):
            lid = listing_by_sym[sym_u]
            bars = deduped.get(lid, [])
            if len(bars) < 21:
                return None
            pts = {p_date: px for p_date, px, _src in bars if px > 0}
            if len(pts) < 21:
                return None
            series_map[sym_u] = pts

        # Intersect dates across distinct symbols
        common_dates = sorted(set.intersection(*(set(m.keys()) for m in series_map.values())))
        if len(common_dates) < 21:
            return None

        ret_cols = []
        for sym_u in clean_syms:
            prices = np.array([series_map[sym_u][d] for d in common_dates], dtype=float)
            daily_rets = np.diff(prices) / prices[:-1]
            ret_cols.append(daily_rets)

        mat = np.column_stack(ret_cols)
        ann_returns_pct = np.mean(mat, axis=0) * 252.0 * 100.0
        # Clamp extreme short-window empirical drifts to realistic retail bounds
        ann_returns_pct = np.clip(ann_returns_pct, -15.0, 35.0)
        cov_daily = np.cov(mat, rowvar=False, ddof=1)
        if cov_daily.ndim == 0:
            cov_daily = np.array([[float(cov_daily)]])
        ann_cov_pct2 = cov_daily * 252.0 * (100.0 ** 2)
        return ann_returns_pct, ann_cov_pct2
    except Exception:
        return None


def compute_portfolio_metrics(
    allocations: List[Dict[str, Any]],
    risk_free_rate_pct: Optional[float] = None,
    db: Optional[Any] = None,
) -> Dict[str, float]:
    """
    Computes deterministic key risk and return metrics for a set of allocations.
    Uses empirical historical price covariance when DB history is supplied (>= 20 trading days),
    or deterministic fundamental/CAPM factor projections otherwise (never Python hash()).
    """
    rf = DEFAULT_RF if risk_free_rate_pct is None else float(risk_free_rate_pct)
    if not allocations:
        return {
            "expected_return_pct": 0.0,
            "expected_volatility_pct": 0.0,
            "sharpe_ratio": 0.0,
            "diversification_score": 0.0,
            "herfindahl_index": 1.0,
        }

    raw_weights = np.array([max(0.0, float(a.get("target_weight_pct", 0.0))) for a in allocations], dtype=float)
    total_w = float(np.sum(raw_weights))
    weights = (raw_weights / total_w) if total_w > 0 else np.full(len(allocations), 1.0 / len(allocations))
    n = len(weights)

    symbols = [str(a.get("symbol", "")).strip().upper() for a in allocations]
    empirical = _compute_empirical_moments(symbols, db) if db is not None else None

    if empirical is not None:
        returns_pct, cov = empirical
        port_return = float(np.dot(weights, returns_pct))
        port_variance = float(np.dot(weights.T, np.dot(cov, weights)))
        port_volatility = float(np.sqrt(max(0.01, port_variance)))
    else:
        # Deterministic factor/CAPM projection (zero randomized hash usage)
        returns_list = []
        volatilities_list = []
        sectors_list = []
        for a, sym in zip(allocations, symbols):
            factors = a.get("fundamental_factors") or (
                get_equity_factors(sym, db=db, allow_api_fetch=False) if sym else {}
            )
            alpha = float(a.get("alpha_score", 0.5))
            raw_beta = factors.get("beta") if factors.get("beta") is not None else a.get("beta")
            beta = float(raw_beta) if raw_beta is not None else 1.0
            cagr = factors.get("three_year_cagr")
            if a.get("expected_return_pct") is not None:
                exp_ret = float(a["expected_return_pct"])
            elif cagr is not None:
                exp_ret = max(6.0, min(26.0, 0.5 * (float(cagr) * 100.0) + 0.5 * (rf + beta * 5.5 + (alpha - 0.5) * 4.0)))
            else:
                exp_ret = rf + beta * 5.5 + (alpha - 0.5) * 4.0
            returns_list.append(exp_ret)

            vol = max(9.0, min(28.0, 10.0 + abs(beta) * 4.5))
            volatilities_list.append(vol)
            sectors_list.append(a.get("sector_name") or a.get("sector") or "General")

        returns_arr = np.array(returns_list, dtype=float)
        vol_arr = np.array(volatilities_list, dtype=float)
        port_return = float(np.dot(weights, returns_arr))

        corr = np.full((n, n), 0.20, dtype=float)
        for i in range(n):
            for j in range(n):
                if i != j and sectors_list[i] == sectors_list[j]:
                    corr[i, j] = 0.50
        np.fill_diagonal(corr, 1.0)

        cov = np.outer(vol_arr, vol_arr) * corr
        port_variance = float(np.dot(weights.T, np.dot(cov, weights)))
        port_volatility = float(np.sqrt(max(0.01, port_variance)))

    sharpe = (port_return - rf) / port_volatility if port_volatility > 0 else 0.0

    # Herfindahl-Hirschman Index (HHI) for concentration on normalized weights in [0, 1]
    hhi = float(np.sum(weights ** 2))
    if n <= 1:
        diversification_score = 0.0
    else:
        min_hhi = 1.0 / n
        if abs(1.0 - min_hhi) < 1e-6:
            diversification_score = 100.0
        else:
            norm_val = (hhi - min_hhi) / (1.0 - min_hhi)
            diversification_score = round(max(0.0, min(100.0, (1.0 - norm_val) * 100.0)), 2)

    out: Dict[str, float] = {
        "expected_return_pct": round(port_return, 4),
        "expected_volatility_pct": round(port_volatility, 4),
        "sharpe_ratio": round(sharpe, 4),
        "diversification_score": diversification_score,
        "herfindahl_index": round(hhi, 4),
        "raw_diversification_pct": round((1.0 - hhi) * 100.0, 2),
    }

    # Include post-rounding realized concentration metrics when integer lot amounts exist
    realized_amts = [
        float(a["actual_invested_amount"])
        for a in allocations
        if a.get("actual_invested_amount") is not None and float(a.get("actual_invested_amount", 0)) > 0
    ]
    if realized_amts and sum(realized_amts) > 0:
        r_arr = np.array(realized_amts, dtype=float) / sum(realized_amts)
        r_hhi = float(np.sum(r_arr ** 2))
        out["realized_herfindahl_index"] = round(r_hhi, 4)
        if len(r_arr) <= 1:
            out["realized_diversification_score"] = 0.0
        else:
            r_min = 1.0 / len(r_arr)
            r_norm = (r_hhi - r_min) / (1.0 - r_min)
            out["realized_diversification_score"] = round(max(0.0, min(100.0, (1.0 - r_norm) * 100.0)), 2)

    return out
