"""
Mode B — Zero-Look-Ahead Point-in-Time (PIT) Strategy Evaluation & Rebalance Engine.

Coordinates all 5 anti-bias pillars:
1. Point-in-Time Fundamentals (`fundamental_metrics.reported_at <= signal_dt 15:30 IST`)
2. Survivorship-Bias-Free Universe (includes suspended/delisted stocks across active spells)
3. Historical Index Membership Archives (`index_constituent_history` as-of `signal_dt`)
4. Historical Regime Replay (`^INDIAVIX` & `^NSEI` 50/200-DMA strictly `<= signal_dt`)
5. Style- & Cap-Matched Benchmark Awareness (`NIFTY_MIDCAP_150`, `NIFTY_SMALLCAP_250`)
"""

from __future__ import annotations

import logging
import math
import uuid
from datetime import date, datetime, time as dt_time, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from backend.market_data.historical_regime_service import (
        check_historical_regime_coverage,
        get_regime_series_as_of,
    )
    from backend.market_data.index_history_service import get_index_constituents_as_of
    from backend.market_data.pit_fundamentals_service import get_pit_fundamentals_as_of
    from backend.models import FundamentalMetric, IndexConstituentHistory
    from backend.portfolio_engine.optimizer import optimize_portfolio_allocations
except ImportError:
    from market_data.historical_regime_service import (
        check_historical_regime_coverage,
        get_regime_series_as_of,
    )
    from market_data.index_history_service import get_index_constituents_as_of
    from market_data.pit_fundamentals_service import get_pit_fundamentals_as_of
    from models import FundamentalMetric, IndexConstituentHistory
    from portfolio_engine.optimizer import optimize_portfolio_allocations

logger = logging.getLogger("lucid.mode_b")
IST_TZ = ZoneInfo("Asia/Kolkata")


def check_mode_b_availability(
    db: Session,
    start_date: date,
    end_date: date,
    universe_index_code: str = "NIFTY_50",
) -> Dict[str, Any]:
    """
    Fails closed when PostgreSQL lacks multi-year Point-in-Time (`reported_at`) filings,
    historical index membership, or historical VIX/Nifty regime coverage for `[start_date, end_date]`.
    """
    gaps: List[str] = []
    warnings: List[str] = []
    norm_index = str(universe_index_code or "NIFTY_50").strip().upper()

    # 1. Check Point-in-Time quarterly fundamentals stamped with reported_at
    pit_rows = (
        db.query(
            func.count(func.distinct(FundamentalMetric.security_id)),
            func.count(func.distinct(FundamentalMetric.period_end_date)),
            func.min(FundamentalMetric.reported_at),
            func.max(FundamentalMetric.reported_at),
        )
        .filter(
            FundamentalMetric.period_type == "quarterly",
            FundamentalMetric.reported_at.isnot(None),
        )
        .one()
    )
    pit_secs = int(pit_rows[0] or 0)
    pit_quarters = int(pit_rows[1] or 0)
    earliest_rep: Optional[datetime] = pit_rows[2]
    latest_rep: Optional[datetime] = pit_rows[3]

    span_days = max(1, (end_date - start_date).days)
    min_secs = 3 if span_days <= 400 else 5
    min_quarters = 2 if span_days <= 180 else 3

    pit_ok = False
    if pit_secs < min_secs or pit_quarters < min_quarters or earliest_rep is None:
        gaps.append(
            f"Point-in-time NSE XBRL quarterly fundamentals with filing timestamps (`reported_at`) "
            f"insufficient in DB ({pit_secs} securities, {pit_quarters} quarters; require >= {min_secs} securities and >= {min_quarters} quarters)."
        )
    else:
        earliest_rep_dt = earliest_rep.astimezone(IST_TZ).date() if earliest_rep.tzinfo else earliest_rep.date()
        # Allow a single reporting-season lag (~135 days) around start_date for prior/current quarter availability
        if earliest_rep_dt > (start_date + timedelta(days=135)):
            gaps.append(
                f"Earliest verified XBRL `reported_at` in DB is {earliest_rep_dt.isoformat()}, "
                f"which does not cover start date {start_date.isoformat()}."
            )
        else:
            pit_ok = True

    # 2. Check Historical Index Membership Archives (or SURVIVORSHIP_NSE_ALL)
    index_ok = False
    index_evidence = "unavailable"
    if norm_index == "SURVIVORSHIP_NSE_ALL":
        index_ok = True
        index_evidence = "survivorship_nse_master"
    else:
        idx_count = (
            db.query(func.count(IndexConstituentHistory.membership_id))
            .filter(IndexConstituentHistory.index_code == norm_index)
            .scalar()
            or 0
        )
        if idx_count == 0:
            gaps.append(
                f"Index constituent archive `{norm_index}` has 0 rows in `index_constituent_history`. Run `sync_pit_history.py`."
            )
        else:
            index_ok = True
            ev_rows = (
                db.query(IndexConstituentHistory.evidence_status)
                .filter(IndexConstituentHistory.index_code == norm_index)
                .distinct()
                .all()
            )
            statuses = [r[0] for r in ev_rows]
            index_evidence = "verified" if statuses == ["verified"] else (statuses[0] if statuses else "official_snapshot")
            if index_evidence != "verified":
                warnings.append(
                    f"Index `{norm_index}` uses official archive snapshot `{index_evidence}` rather than full multi-year reconstitution logs; "
                    "non-Nifty50 indices carry residual historical constituent snapshot caveats."
                )

    # 3. Check Historical Regime Replay (^INDIAVIX + ^NSEI)
    regime_cov = check_historical_regime_coverage(db, start_date, end_date)
    regime_ok = bool(regime_cov.get("covered"))
    if not regime_ok:
        gaps.append(
            f"Historical India VIX ({regime_cov.get('vix_observations', 0)} obs) and Nifty 50 (`^NSEI`, "
            f"{regime_cov.get('nsei_observations', 0)} obs) do not fully cover {start_date.isoformat()}..{end_date.isoformat()}."
        )

    available = pit_ok and index_ok and regime_ok
    if available:
        reason = (
            f"Mode B Point-in-Time ready for {norm_index}: {pit_secs} securities with {pit_quarters} "
            f"stamped XBRL quarters, historical regime coverage verified, and survivorship-free universe active."
        )
    else:
        reason = (
            "Mode B gated: "
            + " ".join(gaps)
            + " Mode A (Historical Basket Simulation) will NOT be substituted under a Mode B label."
        )

    return {
        "available": available,
        "reason": reason,
        "gaps": gaps,
        "warnings": warnings,
        "required_components": [
            "point_in_time_quarterly_fundamentals_with_reported_at",
            "survivorship_bias_free_delisted_securities",
            "historical_index_reconstitution_archives",
            "point_in_time_regime_vix_and_nsei_dma",
        ],
        "diagnostics": {
            "universe_index_code": norm_index,
            "pit_securities_count": pit_secs,
            "pit_distinct_quarters": pit_quarters,
            "earliest_reported_at": earliest_rep.isoformat() if earliest_rep else None,
            "latest_reported_at": latest_rep.isoformat() if latest_rep else None,
            "index_evidence_status": index_evidence,
            "regime_coverage": regime_cov,
        },
    }


def _score_pit_candidate(
    pit_metrics: Dict[str, Any],
    trailing_6m_ret: Optional[float],
    trailing_6m_vol: Optional[float],
    defensive_tilt: bool,
) -> float:
    """Computes pure deterministic Point-in-Time alpha score in [0.05, 0.98]."""
    roe = pit_metrics.get("roe")
    pe = pit_metrics.get("pe")
    de = pit_metrics.get("debt_to_equity")
    pm = pit_metrics.get("profit_margins")
    rev_g = pit_metrics.get("revenue_growth")

    # 1. Quality pillar (ROE, Margin, Low Leverage)
    q_roe = min(max(((float(roe) if roe is not None else 0.12) - 0.04) / 0.24, 0.0), 1.0)
    q_pm = min(max((float(pm) if pm is not None else 0.08) / 0.22, 0.0), 1.0)
    q_de = 1.0 - min(max((float(de) if de is not None else 0.5) / 2.0, 0.0), 1.0)
    quality = 0.50 * q_roe + 0.25 * q_pm + 0.25 * q_de

    # 2. Value pillar (earnings yield vs over-priced multiples)
    if pe is not None and pe > 0:
        ey = 1.0 / max(float(pe), 4.0)
        value = min(max((ey - 0.015) / 0.065, 0.05), 1.0)
    else:
        value = 0.40

    # 3. Momentum & Growth strictly <= signal date
    mom_raw = float(trailing_6m_ret) if trailing_6m_ret is not None else 0.05
    momentum = min(max((mom_raw + 0.15) / 0.50, 0.05), 1.0)
    growth = min(max(((float(rev_g) if rev_g is not None else 0.08) + 0.05) / 0.35, 0.05), 1.0)

    # 4. Realized volatility penalty (stronger during VOLATILE / EXTREME market regimes)
    vol = float(trailing_6m_vol) if trailing_6m_vol is not None else 0.22
    low_vol_score = 1.0 - min(max((vol - 0.12) / 0.32, 0.0), 1.0)

    if defensive_tilt:
        composite = 0.42 * quality + 0.28 * low_vol_score + 0.18 * value + 0.12 * growth
    else:
        composite = 0.35 * quality + 0.25 * momentum + 0.20 * value + 0.12 * growth + 0.08 * low_vol_score

    return round(min(max(composite, 0.05), 0.98), 6)


def compute_mode_b_weights_as_of(
    db: Session,
    signal_date: date,
    universe_index_code: str,
    price_frames: Dict[str, pd.DataFrame],
    listing_meta_by_sym: Dict[str, Dict[str, Any]],
    regime_state: Optional[Dict[str, Any]],
    regime_tilt_enabled: bool = True,
    base_cash_reserve_pct: float = 0.0,
    max_holdings: int = 12,
    risk_category: str = "moderate",
) -> Tuple[Dict[str, float], float, Dict[str, Any]]:
    """
    Computes target portfolio weights and cash reserve strictly as-of `signal_date` using:
    - Index constituents active on `signal_date`
    - NSE XBRL fundamental metrics with `reported_at <= signal_date 15:30 IST`
    - Trailing returns and volatility calculated exclusively from bars `<= signal_date`
    - Historical market regime calculated exclusively from VIX/Nifty observations `<= signal_date`
    """
    constituents = get_index_constituents_as_of(
        db, index_code=universe_index_code, as_of_date=signal_date, include_inactive=True
    )
    if not constituents:
        # Fallback cleanly to supplied listing pool whose listing lifecycle matches signal_date
        constituents = [
            meta
            for meta in listing_meta_by_sym.values()
            if (not meta.get("listed_on") or date.fromisoformat(str(meta["listed_on"])[:10]) <= signal_date)
            and (not meta.get("delisted_on") or date.fromisoformat(str(meta["delisted_on"])[:10]) > signal_date)
        ]

    eligible_pool: List[Dict[str, Any]] = []
    sec_ids: List[uuid.UUID] = []
    price_by_sec: Dict[uuid.UUID, float] = {}
    trail_stats_by_sym: Dict[str, Tuple[Optional[float], Optional[float]]] = {}

    for item in constituents:
        sym = str(item["symbol"]).upper()
        df = price_frames.get(sym)
        if df is None or df.empty:
            continue
        meta = listing_meta_by_sym.get(sym, {})
        delist_raw = item.get("delisted_on") or meta.get("delisted_on")
        if delist_raw:
            delist_dt = delist_raw if isinstance(delist_raw, date) else date.fromisoformat(str(delist_raw)[:10])
            if signal_date >= delist_dt:
                continue

        # Strictly slice history <= signal_date (ZERO look-ahead!)
        hist_slice = df.loc[df.index <= signal_date]
        if hist_slice.empty:
            continue
        valid_closes = hist_slice["close"].dropna()
        valid_closes = valid_closes[valid_closes > 0]
        if valid_closes.empty:
            continue

        # Must be actively trading within the last 10 days (not stale/suspended before signal_date)
        last_bar_dt = valid_closes.index[-1]
        if (signal_date - last_bar_dt).days > 14:
            continue

        cur_close = float(valid_closes.iloc[-1])
        sec_uuid = (
            item["security_id"]
            if isinstance(item.get("security_id"), uuid.UUID)
            else uuid.UUID(str(item.get("security_id") or meta.get("security_id")))
        )
        price_by_sec[sec_uuid] = cur_close
        sec_ids.append(sec_uuid)

        win = valid_closes.tail(126)
        tr_ret: Optional[float] = None
        tr_vol: Optional[float] = None
        if len(win) >= 15 and float(win.iloc[0]) > 0:
            tr_ret = (float(win.iloc[-1]) / float(win.iloc[0])) - 1.0
            rets = np.diff(np.log(win.astype(float).values))
            if len(rets) >= 10:
                tr_vol = float(np.std(rets) * math.sqrt(252.0))
        trail_stats_by_sym[sym] = (tr_ret, tr_vol)

        eligible_pool.append(
            {
                "symbol": sym,
                "security_id": sec_uuid,
                "sector_name": meta.get("sector_name") or item.get("sector_name") or "Indian Equities",
                "cur_close": cur_close,
            }
        )

    pit_map = get_pit_fundamentals_as_of(db, sec_ids, signal_date, price_by_sec=price_by_sec)

    eff_regime = regime_state or {
        "regime": "MODERATE",
        "cash_buffer_pct": base_cash_reserve_pct,
        "defensive_tilt": False,
        "risk_multiplier": 1.0,
    }
    defensive_tilt = bool(eff_regime.get("defensive_tilt", False)) and regime_tilt_enabled
    if regime_tilt_enabled:
        eff_cash = max(float(base_cash_reserve_pct), float(eff_regime.get("cash_buffer_pct", 4.0)))
    else:
        eff_cash = float(base_cash_reserve_pct)
    eff_cash = min(max(eff_cash, 0.0), 45.0)
    investable_pct = 100.0 - eff_cash

    scored_candidates: List[Dict[str, Any]] = []
    pit_covered_count = 0
    for cand in eligible_pool:
        sym = cand["symbol"]
        sec_uuid = cand["security_id"]
        pit_m = pit_map.get(sec_uuid)
        if pit_m:
            pit_covered_count += 1
        elif pit_map:
            # When PIT archive covers universe on this date, prefer stocks with reported PIT financials
            # unless too few candidates have PIT filings yet.
            pass
        tr_ret, tr_vol = trail_stats_by_sym.get(sym, (None, None))
        alpha_sc = _score_pit_candidate(
            pit_m or {},
            trailing_6m_ret=tr_ret,
            trailing_6m_vol=tr_vol,
            defensive_tilt=defensive_tilt,
        )
        beta_proxy = 0.85 if (tr_vol is not None and tr_vol < 0.22) else (1.15 if tr_vol and tr_vol > 0.30 else 1.0)
        scored_candidates.append(
            {
                **cand,
                "has_pit": pit_m is not None,
                "alpha_score": alpha_sc,
                "fundamental_factors": {
                    "roe": float((pit_m or {}).get("roe") or 0.12),
                    "pe": float((pit_m or {}).get("pe") or 22.0),
                    "debt_to_equity": float((pit_m or {}).get("debt_to_equity") or 0.4),
                    "beta": beta_proxy,
                },
            }
        )

    # Prefer candidates with verified PIT filings when enough exist
    with_pit = [c for c in scored_candidates if c["has_pit"]]
    ranked_pool = with_pit if len(with_pit) >= min(5, len(scored_candidates)) else scored_candidates
    ranked_pool.sort(key=lambda c: (c["alpha_score"], c["symbol"]), reverse=True)

    target_k = max(1, min(int(max_holdings), len(ranked_pool)))
    selected = ranked_pool[:target_k]
    if not selected:
        return {}, 100.0, {
            "signal_date": signal_date.isoformat(),
            "eligible_count": 0,
            "selected_count": 0,
            "pit_covered_count": 0,
            "regime": eff_regime.get("regime", "MODERATE"),
            "cash_reserve_pct": 100.0,
        }

    eff_risk_cat = "conservative" if defensive_tilt else risk_category
    opt_ok, opt_res, _ = optimize_portfolio_allocations(
        selected,
        risk_category=eff_risk_cat,
        db=None,
    )

    desired_weights: Dict[str, float] = {}
    if opt_ok and opt_res:
        raw_sum = sum(
            float(r.get("target_weight_pct") or r.get("allocation_pct") or r.get("weight_pct") or 0.0)
            for r in opt_res
        )
        if raw_sum > 0:
            for r in opt_res:
                w = (
                    float(r.get("target_weight_pct") or r.get("allocation_pct") or r.get("weight_pct") or 0.0)
                    / raw_sum
                ) * investable_pct
                if w > 0.01:
                    desired_weights[str(r["symbol"]).upper()] = round(w, 6)

    if not desired_weights:
        eq = round(investable_pct / len(selected), 6)
        for i, c in enumerate(selected):
            w = eq if i > 0 else round(investable_pct - eq * (len(selected) - 1), 6)
            desired_weights[c["symbol"]] = w

    return desired_weights, round(eff_cash, 2), {
        "signal_date": signal_date.isoformat(),
        "eligible_count": len(eligible_pool),
        "pit_covered_count": pit_covered_count,
        "selected_count": len(desired_weights),
        "regime": eff_regime.get("regime", "MODERATE"),
        "india_vix": eff_regime.get("vix"),
        "defensive_tilt": defensive_tilt,
        "cash_reserve_pct": round(eff_cash, 2),
        "top_symbols": sorted(desired_weights.keys()),
    }
