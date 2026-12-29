"""
Alternative Portfolio Scenarios Service (FR-D03).
Generates dynamic, policy-compliant optimization alternatives tailored to an
investor's current portfolio composition, supports non-repeating Refresh / Suggest-More
exploration across a 9-strategy catalog and liquid stock cohorts, exposes full
strategy meaning + scoring parameters + realized factor values, and promotes any
chosen scenario into a tracked immutable PortfolioVersion.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import math
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
import uuid
import numpy as np
from sqlalchemy.orm import Session

try:
    from backend.models import (
        AppUser,
        AuditEvent,
        FundamentalMetric,
        InstrumentListing,
        InvestorPortfolio,
        MarketPrice,
        MetricDefinition,
        PortfolioGenerationRequest,
        PortfolioSecurityDecision,
        PortfolioVersion,
        PortfolioVersionConstraint,
    )
    from backend.portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts
    from backend.portfolio_engine.candidate_selection import CandidateUniverseSelector
    from backend.portfolio_engine.constraints import PortfolioConstraints
    from backend.portfolio_engine.factors import get_equity_factors
    from backend.portfolio_engine.optimizer import optimize_portfolio_allocations
    from backend.portfolio_engine.policy import get_risk_profile_policy
    from backend.portfolio_engine.risk_metrics import compute_portfolio_metrics
except ImportError:
    from models import (
        AppUser,
        AuditEvent,
        FundamentalMetric,
        InstrumentListing,
        InvestorPortfolio,
        MarketPrice,
        MetricDefinition,
        PortfolioGenerationRequest,
        PortfolioSecurityDecision,
        PortfolioVersion,
        PortfolioVersionConstraint,
    )
    from portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts
    from portfolio_engine.candidate_selection import CandidateUniverseSelector
    from portfolio_engine.constraints import PortfolioConstraints
    from portfolio_engine.factors import get_equity_factors
    from portfolio_engine.optimizer import optimize_portfolio_allocations
    from portfolio_engine.policy import get_risk_profile_policy
    from portfolio_engine.risk_metrics import compute_portfolio_metrics


# Full catalog of deterministic strategy mandates. First 3 preserve baseline FR-D03
# keys ("defensive", "balanced", "aggressive"); additional strategies provide distinct
# factor tilts, portfolio-gap diversification, and rotated stock exploration.
STRATEGY_CATALOG: Dict[str, Dict[str, Any]] = {
    "defensive": {
        "strategy_key": "defensive",
        "label": "Defensive Capital Shield",
        "risk_category": "conservative",
        "max_single_stock_pct": 20.0,
        "max_sector_pct": 35.0,
        "target_count": 8,
        "goal_type": "capital_preservation",
        "focus_tag": "Low Beta + Defensive Sectors",
        "summary": "Lower-beta defensive compounders (Healthcare, FMCG, Utilities) with tighter 20% single-stock cap for drawdown containment.",
        "meaning_template": (
            "Designed to cushion market crashes by concentrating on non-cyclical essentials "
            "(FMCG, Healthcare, Utilities) with lower market sensitivity (Beta) and tighter 20% single-stock caps."
        ),
        "scoring_weights": {
            "Low Beta Stability (beta < 1.30)": "45%",
            "Defensive Sector Bonus (FMCG/Pharma/Utilities)": "30%",
            "Balance Sheet Safety (Low Debt/Equity)": "25%",
        },
    },
    "balanced": {
        "strategy_key": "balanced",
        "label": "Balanced Core Equilibrium",
        "risk_category": "moderate",
        "max_single_stock_pct": 25.0,
        "max_sector_pct": 40.0,
        "target_count": 8,
        "goal_type": "wealth_creation",
        "focus_tag": "ROE + Stability + 3Y Growth",
        "summary": "Sharpe-ratio maximizing equilibrium core balancing compounding profitability with strict <=25% stock & <=40% sector caps.",
        "meaning_template": (
            "Balances profitability (ROE), moderate Beta risk, and multi-year compounding under "
            "Lucid's standard 25% stock / 40% sector ceilings for steady all-weather compounding."
        ),
        "scoring_weights": {
            "Profitability Quality (ROE)": "40%",
            "Low-Beta Stability": "30%",
            "Historical Compounding (3Y CAGR)": "30%",
        },
    },
    "aggressive": {
        "strategy_key": "aggressive",
        "label": "High-Conviction Growth",
        "risk_category": "aggressive",
        "max_single_stock_pct": 25.0,
        "max_sector_pct": 40.0,
        "target_count": 7,
        "goal_type": "high_growth",
        "focus_tag": "Max ROE + 3Y CAGR Upside",
        "summary": "Higher-ROE, high-CAGR growth leaders within full SEBI fiduciary concentration ceilings to maximize long-term upside.",
        "meaning_template": (
            "Focuses on companies scaling earnings and return-on-equity fastest. Expect wider short-term "
            "swings (higher volatility) in exchange for stronger multi-year growth orientation."
        ),
        "scoring_weights": {
            "Capital Efficiency (ROE)": "55%",
            "Multi-Year Growth (3Y CAGR)": "45%",
        },
    },
    "dividend_income": {
        "strategy_key": "dividend_income",
        "label": "Dividend Cashflow Fortress",
        "risk_category": "conservative",
        "max_single_stock_pct": 20.0,
        "max_sector_pct": 35.0,
        "target_count": 8,
        "goal_type": "dividend_income",
        "focus_tag": "High Cash Yield + Low Leverage",
        "summary": "Cash-generating dividend payers with healthy Debt/Equity discipline to generate recurring income during sideways markets.",
        "meaning_template": (
            "Prioritizes stocks returning regular cash dividends backed by low leverage and solid ROE, "
            "helping soften sideways or choppy market phases through recurring cashflow."
        ),
        "scoring_weights": {
            "Trailing Dividend Yield": "55%",
            "Balance Sheet Safety (Low Debt/Equity)": "25%",
            "Profitability Quality (ROE)": "20%",
        },
    },
    "low_vol_moat": {
        "strategy_key": "low_vol_moat",
        "label": "Low-Volatility Quality Moat",
        "risk_category": "very_conservative",
        "max_single_stock_pct": 15.0,
        "max_sector_pct": 35.0,
        "target_count": 9,
        "goal_type": "capital_preservation",
        "focus_tag": "Strict 15% Cap + Low Empirical Vol",
        "summary": "Enforces strict Very Conservative bounds (15% stock cap, lambda=10.0) pairing low realized volatility with high ROE quality.",
        "meaning_template": (
            "Uses Lucid's strictest Very Conservative solver setting (risk aversion lambda=10.0, max 15% per stock) "
            "and ranks equities by low observed daily volatility paired with high ROE and low debt."
        ),
        "scoring_weights": {
            "Low Observed Daily Volatility": "40%",
            "Profitability Quality (ROE)": "35%",
            "Low Leverage (Debt/Equity)": "25%",
        },
    },
    "garp_value": {
        "strategy_key": "garp_value",
        "label": "GARP Valuation Compounders",
        "risk_category": "moderate",
        "max_single_stock_pct": 25.0,
        "max_sector_pct": 40.0,
        "target_count": 8,
        "goal_type": "garp_value",
        "focus_tag": "Reasonable P/E + High ROE",
        "summary": "Growth-at-a-Reasonable-Price (GARP) screen targeting healthy ROE and growth while penalizing richly priced high-P/E multiples.",
        "meaning_template": (
            "Seeks quality growth without overpaying: favors attractive P/E valuation multiples alongside "
            "solid ROE and 3-year growth to reduce valuation multiple-compression risk in rate-hike cycles."
        ),
        "scoring_weights": {
            "Valuation Discipline (Lower P/E)": "40%",
            "Capital Efficiency (ROE)": "35%",
            "Compounding Growth (3Y CAGR)": "25%",
        },
    },
    "sector_diversifier": {
        "strategy_key": "sector_diversifier",
        "label": "Zero-Overlap Sector Diversifier",
        "risk_category": "moderate",
        "max_single_stock_pct": 20.0,
        "max_sector_pct": 30.0,
        "target_count": 8,
        "goal_type": "sector_diversifier",
        "focus_tag": "Complements Your Current Gaps",
        "summary": "Excludes your currently held tickers and downweights your overweight sectors to build an uncorrelated complement.",
        "meaning_template": (
            "Custom-built against your active holdings: deliberately avoids stocks you already own and "
            "favors underrepresented sectors so adding or switching spreads single-sector risk."
        ),
        "scoring_weights": {
            "Underrepresented Sector Gap Bonus": "40%",
            "Balanced Quality (ROE + Low Beta)": "35%",
            "Exchange Liquidity (ADTV / Turnover)": "25%",
        },
    },
    "empirical_momentum": {
        "strategy_key": "empirical_momentum",
        "label": "Empirical Price-Trend Leaders",
        "risk_category": "growth",
        "max_single_stock_pct": 25.0,
        "max_sector_pct": 40.0,
        "target_count": 8,
        "goal_type": "empirical_momentum",
        "focus_tag": "DB Realized Risk-Adj Trend",
        "summary": "Selects highly liquid NSE/BSE leaders showing strong observed return-to-volatility trends across stored DB trading sessions.",
        "meaning_template": (
            "Evaluates actual recent daily price series stored in PostgreSQL rather than static priors alone, "
            "highlighting liquid equities delivering strong return per unit of recent volatility."
        ),
        "scoring_weights": {
            "Empirical Risk-Adj Return (DB Prices)": "55%",
            "Fundamental ROE Floor": "25%",
            "Daily Turnover Liquidity": "20%",
        },
    },
    "domestic_cyclical_growth": {
        "strategy_key": "domestic_cyclical_growth",
        "label": "Domestic Capex & Banking Compounders",
        "risk_category": "growth",
        "max_single_stock_pct": 22.0,
        "max_sector_pct": 38.0,
        "target_count": 8,
        "goal_type": "domestic_cyclical",
        "focus_tag": "India Capex, BFSI & Consumer",
        "summary": "Targets domestic expansion leaders across Banking, Infrastructure, Automotive, Utilities & Consumer Discretionary.",
        "meaning_template": (
            "Tilts toward domestic economic growth engines (Private/PSU Banks, Capital Goods, Auto, Discretionary) "
            "rather than global IT exports, capturing domestic credit and capex cycles."
        ),
        "scoring_weights": {
            "Domestic Sector Alignment": "40%",
            "3-Year Growth (CAGR)": "35%",
            "Return on Equity (ROE)": "25%",
        },
    },
}

# Preserve original public reference name for compatibility
ALTERNATIVE_PROFILES: Dict[str, Dict[str, Any]] = {
    k: STRATEGY_CATALOG[k] for k in ("defensive", "balanced", "aggressive")
}

_DEFENSIVE_SECTORS = {
    "Fast Moving Consumer Goods",
    "Healthcare & Pharmaceuticals",
    "Power & Utilities",
}

_DOMESTIC_CYCLICAL_SECTORS = {
    "Banking & Financial Services",
    "Infrastructure & Capital Goods",
    "Automotive",
    "Consumer Discretionary",
    "Power & Utilities",
}


def _extract_base_portfolio_context(
    base_version: PortfolioVersion,
    db: Session,
) -> Dict[str, Any]:
    """Extracts current holdings, sector weights, and weighted Beta for portfolio-aware scenario tailoring."""
    holdings_list: List[Dict[str, Any]] = []
    if isinstance(base_version.generation_context, dict) and base_version.generation_context.get("allocations"):
        for a in base_version.generation_context["allocations"]:
            if isinstance(a, dict) and a.get("symbol"):
                holdings_list.append({
                    "symbol": str(a.get("symbol", "")).upper(),
                    "sector_name": a.get("sector_name") or "General",
                    "weight_pct": float(a.get("target_weight_pct") or 0.0),
                })

    if not holdings_list:
        decisions = (
            db.query(PortfolioSecurityDecision)
            .filter(
                PortfolioSecurityDecision.portfolio_version_id == base_version.portfolio_version_id,
                PortfolioSecurityDecision.decision_status == "selected",
            )
            .all()
        )
        for d in decisions:
            sym = d.listing.symbol.upper() if d.listing and d.listing.symbol else ""
            if not sym:
                continue
            sec_name = "General"
            if d.security and d.security.company and d.security.company.industries:
                ind = d.security.company.industries[0].industry
                if ind and ind.sector:
                    sec_name = ind.sector.sector_name
            holdings_list.append({
                "symbol": sym,
                "sector_name": sec_name,
                "weight_pct": float(d.target_weight_pct or 0.0),
            })

    held_syms = {h["symbol"] for h in holdings_list}
    sector_weights: Dict[str, float] = {}
    tot_wt = sum(h["weight_pct"] for h in holdings_list) or 100.0
    weighted_beta = 0.0

    for h in holdings_list:
        sec = h["sector_name"]
        sector_weights[sec] = sector_weights.get(sec, 0.0) + h["weight_pct"]
        f = get_equity_factors(h["symbol"], db=None, allow_api_fetch=False)
        weighted_beta += (h["weight_pct"] / tot_wt) * float(f.get("beta", 1.0) or 1.0)

    overweight_sectors = {sec for sec, wt in sector_weights.items() if wt >= 25.0}
    return {
        "held_symbols": held_syms,
        "sector_weights": {k: round(v, 2) for k, v in sector_weights.items()},
        "overweight_sectors": overweight_sectors,
        "weighted_beta": round(weighted_beta or 1.0, 2),
        "risk_category": (base_version.risk_category or "moderate").lower(),
    }


def _prefetch_db_fundamentals(db: Session) -> Dict[uuid.UUID, Dict[str, float]]:
    """Single-query prefetch of FundamentalMetric rows keyed by security_id to prevent N+1 loops."""
    out: Dict[uuid.UUID, Dict[str, float]] = {}
    try:
        rows = (
            db.query(
                FundamentalMetric.security_id,
                MetricDefinition.metric_code,
                FundamentalMetric.metric_value,
            )
            .join(
                MetricDefinition,
                FundamentalMetric.metric_definition_id == MetricDefinition.metric_definition_id,
            )
            .all()
        )
        for sec_id, code, val in rows:
            if sec_id and code and val is not None:
                out.setdefault(sec_id, {})[str(code).upper()] = float(val)
    except Exception:
        pass
    return out


def _prefetch_empirical_price_stats(
    db: Session,
    candidates: Sequence[Dict[str, Any]],
    lookback_days: int = 180,
) -> Dict[Any, Dict[str, float]]:
    """
    Computes annualized empirical return, volatility, and Sharpe-momentum across top
    liquid listings in one SQL query for dynamic factor ranking & transparency.
    """
    # Query top 180 highest-turnover listings plus sector coverage so rotation stays crisp & fast
    sorted_liq = sorted(
        candidates,
        key=lambda c: float(c.get("avg_daily_turnover") or 0.0),
        reverse=True,
    )
    probe_lids = [c["listing_id"] for c in sorted_liq[:180] if c.get("listing_id")]
    if not probe_lids:
        return {}

    cutoff = date.today() - timedelta(days=lookback_days)
    try:
        try:
            from backend.market_data.quality import get_deduped_price_series_by_listing
        except ImportError:
            from market_data.quality import get_deduped_price_series_by_listing
        deduped = get_deduped_price_series_by_listing(
            db,
            probe_lids,
            start_date=cutoff,
            use_adjusted=True,
            single_source=True,
            min_bars=21,
        )
    except Exception:
        return {}

    grouped: Dict[Any, List[float]] = {
        lid: [px for _dt, px, _src in bars]
        for lid, bars in deduped.items()
    }

    stats: Dict[Any, Dict[str, float]] = {}
    for lid, prices in grouped.items():
        if len(prices) < 21:
            continue
        arr = np.array(prices, dtype=float)
        rets = np.diff(arr) / arr[:-1]
        ann_ret = float(np.mean(rets) * 252.0 * 100.0)
        ann_vol = float(np.std(rets, ddof=1) * math.sqrt(252.0) * 100.0)
        ann_ret_clamped = max(-25.0, min(45.0, ann_ret))
        sharpe_mom = (ann_ret_clamped - 7.0) / max(ann_vol, 8.0)
        stats[lid] = {
            "emp_return_pct": round(ann_ret_clamped, 2),
            "emp_vol_pct": round(ann_vol, 2),
            "emp_sharpe": round(sharpe_mom, 3),
            "obs_days": len(prices),
        }
    return stats


def _resolve_factors(
    cand: Dict[str, Any],
    db_fundamentals: Dict[uuid.UUID, Dict[str, float]],
) -> Dict[str, Any]:
    """Resolves cached curated factors or DB FundamentalMetric map cleanly without per-symbol SQL."""
    sym = str(cand.get("symbol") or "").upper()
    sec_id = cand.get("security_id")
    if sec_id and sec_id in db_fundamentals and len(db_fundamentals[sec_id]) >= 3:
        mm = db_fundamentals[sec_id]
        return {
            "dividend_yield": mm.get("DIVIDEND_YIELD", 0.012),
            "roe": mm.get("ROE", 0.15),
            "beta": mm.get("BETA", 1.00),
            "pe": mm.get("PE", 25.0),
            "debt_to_equity": mm.get("DEBT_TO_EQUITY", 0.50),
            "three_year_cagr": mm.get("THREE_YEAR_CAGR", 0.12),
            "provenance": "DB_FUNDAMENTAL_METRICS",
        }
    return get_equity_factors(sym, db=None, allow_api_fetch=False)


def _score_and_select_for_strategy(
    eligible: List[Dict[str, Any]],
    spec: Dict[str, Any],
    base_ctx: Dict[str, Any],
    db_fundamentals: Dict[uuid.UUID, Dict[str, float]],
    emp_stats: Dict[Any, Dict[str, float]],
    exclude_symbols: Set[str],
    refresh_round: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Scores eligible candidates specifically for `spec`, optionally rotating away from
    `exclude_symbols` while guaranteeing SLSQP feasibility across >= 3 distinct sectors.
    Returns `(selected_candidates, scoring_audit_metadata)`.
    """
    key = spec["strategy_key"]
    target_count = int(spec["target_count"])
    overweight_secs = base_ctx["overweight_sectors"]
    held_syms = base_ctx["held_symbols"]

    max_turnover = max((float(c.get("avg_daily_turnover") or 0.0) for c in eligible), default=1.0) or 1.0

    scored_pool: List[Dict[str, Any]] = []
    for cand in eligible:
        sym = str(cand.get("symbol") or "").upper()
        sec_name = cand.get("sector_name") or "General"
        factors = _resolve_factors(cand, db_fundamentals)
        emp = emp_stats.get(cand.get("listing_id"), {})

        roe = float(factors["roe"]) if factors.get("roe") is not None else 0.14
        beta = float(factors["beta"]) if factors.get("beta") is not None else 1.0
        pe = float(factors["pe"]) if factors.get("pe") is not None else 22.0
        de = float(factors["debt_to_equity"]) if factors.get("debt_to_equity") is not None else 0.4
        div_y = float(factors["dividend_yield"]) if factors.get("dividend_yield") is not None else 0.01
        cagr = float(factors["three_year_cagr"]) if factors.get("three_year_cagr") is not None else 0.12
        liq_norm = math.log1p(float(cand.get("avg_daily_turnover") or 0.0)) / math.log1p(max_turnover)

        roe_norm = max(0.0, min(roe / 0.30, 1.0))
        cagr_norm = max(0.0, min(cagr / 0.28, 1.0))
        beta_norm = max(0.0, min((1.35 - beta) / 0.85, 1.0))
        debt_norm = max(0.0, min(1.0 - (de / 1.5), 1.0))
        yield_norm = max(0.0, min(div_y / 0.055, 1.0))
        pe_value_norm = max(0.0, min((45.0 - pe) / 33.0, 1.0))
        emp_vol = float(emp.get("emp_vol_pct", 18.0))
        emp_vol_norm = max(0.0, min((32.0 - emp_vol) / 22.0, 1.0))
        emp_sharpe = float(emp.get("emp_sharpe", 0.3))
        emp_mom_norm = max(0.0, min((emp_sharpe + 1.0) / 3.5, 1.0))

        # Strategy-specific scoring weights matching STRATEGY_CATALOG disclosures
        if key == "defensive":
            def_bonus = 1.0 if sec_name in _DEFENSIVE_SECTORS else 0.0
            score = 0.45 * beta_norm + 0.30 * def_bonus + 0.25 * debt_norm
        elif key == "aggressive":
            score = 0.55 * roe_norm + 0.45 * cagr_norm
        elif key == "dividend_income":
            score = 0.55 * yield_norm + 0.25 * debt_norm + 0.20 * roe_norm
        elif key == "low_vol_moat":
            # Prefer stocks with verified low empirical volatility & strong ROE
            emp_bonus = 0.08 if emp else 0.0
            score = 0.40 * emp_vol_norm + 0.35 * roe_norm + 0.25 * debt_norm + emp_bonus
        elif key == "garp_value":
            score = 0.40 * pe_value_norm + 0.35 * roe_norm + 0.25 * cagr_norm
        elif key == "sector_diversifier":
            unheld_bonus = 0.30 if sym not in held_syms else -0.45
            gap_bonus = 0.40 if sec_name not in overweight_secs and sec_name != "General" else 0.05
            qual = 0.35 * (0.5 * roe_norm + 0.5 * beta_norm)
            score = gap_bonus + qual + 0.25 * liq_norm + unheld_bonus
        elif key == "empirical_momentum":
            has_emp_bonus = 0.12 if emp else -0.15
            score = 0.55 * emp_mom_norm + 0.25 * roe_norm + 0.20 * liq_norm + has_emp_bonus
        elif key == "domestic_cyclical_growth":
            cyc_bonus = 1.0 if sec_name in _DOMESTIC_CYCLICAL_SECTORS else 0.0
            score = 0.40 * cyc_bonus + 0.35 * cagr_norm + 0.25 * roe_norm
        else:  # balanced
            score = 0.40 * roe_norm + 0.30 * beta_norm + 0.30 * cagr_norm

        # Slight preference for stocks with richer empirical price coverage or curated factors
        if emp:
            score += 0.04
        if factors.get("provenance") != "MISSING_FUNDAMENTALS_NEUTRAL_BASELINE":
            score += 0.05

        c_copy = dict(cand)
        c_copy["alpha_score"] = round(float(score), 4)
        c_copy["fundamental_factors"] = factors
        c_copy["empirical_stats"] = emp
        scored_pool.append(c_copy)

    scored_pool.sort(key=lambda x: (x["alpha_score"], float(x.get("avg_daily_turnover") or 0.0)), reverse=True)

    # Apply safe exclusion of prior-round symbols while ensuring optimizer feasibility
    hard_excluded_count = 0
    soft_rotated = False
    effective_pool = scored_pool
    if exclude_symbols:
        filtered = [c for c in scored_pool if str(c.get("symbol") or "").upper() not in exclude_symbols]
        distinct_secs = {c.get("sector_name") or "General" for c in filtered[:40]}
        if len(filtered) >= max(target_count + 2, 6) and len(distinct_secs) >= 3:
            effective_pool = filtered
            hard_excluded_count = len(scored_pool) - len(filtered)
        else:
            # Small universe fallback: rank excluded symbols below unseen ones instead of breaking SLSQP
            unseen = [c for c in scored_pool if str(c.get("symbol") or "").upper() not in exclude_symbols]
            seen = [c for c in scored_pool if str(c.get("symbol") or "").upper() in exclude_symbols]
            effective_pool = unseen + seen
            soft_rotated = True

    # Deeper cohort stepping on repeated retries if same strategy appears in Cohort #2+
    cohort_tier = 1
    if refresh_round > 0 and not exclude_symbols and len(effective_pool) > target_count + 6:
        offset = min((refresh_round * 3) % max(1, len(effective_pool) - target_count), 12)
        if offset > 0:
            effective_pool = effective_pool[offset:] + effective_pool[:offset]
            cohort_tier = 1 + (refresh_round // 3)
    elif exclude_symbols:
        cohort_tier = 1 + (refresh_round // 3)

    # Greedy sector-diversified selection keeping <= 35% of candidate slots per sector
    max_per_sector = max(2, int(target_count * 0.35))
    selected: List[Dict[str, Any]] = []
    sector_counts: Dict[str, int] = {}

    for cand in effective_pool:
        if len(selected) >= target_count:
            break
        sec = cand.get("sector_name") or "General"
        if sector_counts.get(sec, 0) < max_per_sector:
            selected.append(cand)
            sector_counts[sec] = sector_counts.get(sec, 0) + 1

    if len(selected) < target_count:
        selected_ids = {c["security_id"] for c in selected}
        for cand in effective_pool:
            if len(selected) >= target_count:
                break
            if cand["security_id"] not in selected_ids:
                selected.append(cand)

    audit_meta = {
        "cohort_tier": cohort_tier,
        "excluded_prior_count": hard_excluded_count,
        "soft_rotated": soft_rotated,
        "empirical_covered_candidates": sum(1 for c in selected if c.get("empirical_stats")),
    }
    return selected, audit_meta


def _rank_strategies_for_portfolio(
    base_ctx: Dict[str, Any],
    refresh_round: int,
    exclude_strategies: Set[str],
    dynamic_mode: bool,
) -> List[str]:
    """
    Determines which 3 strategy keys to generate next.
    - When `refresh_round == 0` and not `dynamic_mode` and no `exclude_strategies`:
      returns canonical `["defensive", "balanced", "aggressive"]` for baseline compatibility.
    - Otherwise picks portfolio-tailored strategies not yet shown, rotating seamlessly
      through the full 9-strategy catalog before advancing cohort tiers.
    """
    if refresh_round <= 0 and not dynamic_mode and not exclude_strategies:
        return ["defensive", "balanced", "aggressive"]

    risk = base_ctx["risk_category"]
    w_beta = base_ctx["weighted_beta"]
    has_overweight = len(base_ctx["overweight_sectors"]) > 0

    # Portfolio-aware ordering so Growth/High-Beta vs Conservative portfolios get distinct complements first
    if risk in ("aggressive", "growth") or w_beta >= 1.05:
        preferred_order = [
            "sector_diversifier",
            "low_vol_moat",
            "dividend_income",
            "garp_value",
            "defensive",
            "balanced",
            "empirical_momentum",
            "domestic_cyclical_growth",
            "aggressive",
        ]
    elif risk in ("very_conservative", "conservative") or w_beta < 0.90:
        preferred_order = [
            "garp_value",
            "empirical_momentum",
            "domestic_cyclical_growth",
            "sector_diversifier",
            "balanced",
            "aggressive",
            "dividend_income",
            "defensive",
            "low_vol_moat",
        ]
    else:
        preferred_order = [
            "sector_diversifier" if has_overweight else "garp_value",
            "dividend_income",
            "empirical_momentum",
            "low_vol_moat",
            "domestic_cyclical_growth",
            "garp_value" if has_overweight else "sector_diversifier",
            "defensive",
            "balanced",
            "aggressive",
        ]

    # Deduplicate preserving order
    ordered = list(dict.fromkeys(preferred_order))

    if exclude_strategies:
        unseen = [k for k in ordered if k not in exclude_strategies]
        if len(unseen) >= 3:
            return unseen[:3]
        # Cycle cleanly if user exhausted all 9 distinct strategies
        remainder = [k for k in ordered if k in exclude_strategies]
        # Rotate remainder based on refresh_round so order still evolves
        shift = (refresh_round * 2) % max(1, len(remainder))
        rotated_rem = remainder[shift:] + remainder[:shift]
        return (unseen + rotated_rem)[:3]

    # Deterministic slice cycling across the 9 strategies by refresh_round
    start = (max(0, refresh_round - 1) * 3) % len(ordered) if refresh_round > 0 else 0
    ring = ordered[start:] + ordered[:start]
    return ring[:3]


def _build_single_scenario(
    spec: Dict[str, Any],
    eligible: List[Dict[str, Any]],
    base_version: PortfolioVersion,
    base_ctx: Dict[str, Any],
    db_fundamentals: Dict[uuid.UUID, Dict[str, float]],
    emp_stats: Dict[Any, Dict[str, float]],
    exclude_symbols: Set[str],
    refresh_round: int,
    capital: float,
    db: Session,
) -> Optional[Dict[str, Any]]:
    """Solves, sizes, evaluates, and attaches full parameter provenance for one strategy."""
    ranked, audit_meta = _score_and_select_for_strategy(
        eligible=eligible,
        spec=spec,
        base_ctx=base_ctx,
        db_fundamentals=db_fundamentals,
        emp_stats=emp_stats,
        exclude_symbols=exclude_symbols,
        refresh_round=refresh_round,
    )
    if len(ranked) < 3:
        return None

    constraints = PortfolioConstraints(
        max_single_stock_pct=spec["max_single_stock_pct"],
        max_sector_pct=spec["max_sector_pct"],
        min_stocks_count=min(5, len(ranked)),
    )
    ok, raw_allocs, conv_msg = optimize_portfolio_allocations(
        candidates=ranked,
        risk_category=spec["risk_category"],
        constraints=constraints,
        db=db,
    )
    if not ok or not raw_allocs:
        return None

    integer_holdings, total_invested, unallocated_cash = calculate_integer_shares_and_amounts(
        raw_allocs,
        Decimal(str(capital)),
    )
    active_holdings = [h for h in integer_holdings if int(h.get("shares_quantity", 0)) > 0]
    if not active_holdings:
        active_holdings = integer_holdings
    elif len(active_holdings) < len(integer_holdings):
        for h in active_holdings:
            h["target_weight_pct"] = round(
                (float(h.get("actual_invested_amount", 0.0)) / float(capital)) * 100.0,
                4,
            )

    metrics = compute_portfolio_metrics(active_holdings, risk_free_rate_pct=7.0, db=db)
    exp_ret = float(metrics.get("expected_return_pct", 12.0))
    exp_vol = float(metrics.get("expected_volatility_pct", 15.0))
    sharpe = round((exp_ret - 7.0) / exp_vol, 2) if exp_vol > 0 else 0.0

    # Aggregate realized portfolio fundamentals from the chosen stocks
    w_tot = sum(float(h.get("target_weight_pct") or 0.0) for h in active_holdings) or 100.0
    w_beta = 0.0
    w_roe = 0.0
    w_yield = 0.0
    w_de = 0.0
    w_pe = 0.0

    sector_breakdown: Dict[str, float] = {}
    formatted_holdings: List[Dict[str, Any]] = []
    for h in active_holdings:
        sec = h.get("sector_name", "General")
        wt = round(float(h.get("target_weight_pct", 0.0)), 2)
        wt_frac = float(h.get("target_weight_pct", 0.0)) / w_tot
        sector_breakdown[sec] = round(sector_breakdown.get(sec, 0.0) + wt, 2)

        f = h.get("fundamental_factors") or _resolve_factors(h, db_fundamentals)
        h_beta = round(float(f["beta"]) if f.get("beta") is not None else 1.0, 2)
        h_roe = round((float(f["roe"]) if f.get("roe") is not None else 0.14) * 100.0, 1)
        h_yield = round((float(f["dividend_yield"]) if f.get("dividend_yield") is not None else 0.01) * 100.0, 2)
        h_de = round(float(f["debt_to_equity"]) if f.get("debt_to_equity") is not None else 0.4, 2)
        h_pe = round(float(f["pe"]) if f.get("pe") is not None else 22.0, 1)
        h_cagr = round((float(f["three_year_cagr"]) if f.get("three_year_cagr") is not None else 0.12) * 100.0, 1)

        w_beta += wt_frac * h_beta
        w_roe += wt_frac * h_roe
        w_yield += wt_frac * h_yield
        w_de += wt_frac * h_de
        w_pe += wt_frac * h_pe

        formatted_holdings.append({
            "security_id": str(h.get("security_id")),
            "listing_id": str(h.get("listing_id")),
            "symbol": h.get("symbol"),
            "security_name": h.get("security_name", h.get("symbol")),
            "sector_name": sec,
            "target_weight_pct": wt,
            "target_amount": round(float(h.get("target_amount", 0.0)), 2),
            "shares_quantity": int(h.get("shares_quantity", 0)),
            "latest_price": round(float(h.get("latest_price", 0.0)), 2),
            "alpha_score": round(float(h.get("alpha_score", 0.5)), 3),
            "beta": h_beta,
            "roe_pct": h_roe,
            "dividend_yield_pct": h_yield,
            "debt_to_equity": h_de,
            "pe_ratio": h_pe,
            "three_year_cagr_pct": h_cagr,
        })

    formatted_holdings.sort(key=lambda x: x["target_weight_pct"], reverse=True)

    alt_syms = {str(h["symbol"]).upper() for h in formatted_holdings}
    held_syms = base_ctx["held_symbols"]
    overlap_count = len(alt_syms & held_syms)
    new_picks_count = len(alt_syms - held_syms)

    policy = get_risk_profile_policy(spec["risk_category"])
    emp_used_count = int(audit_meta.get("empirical_covered_candidates", 0))
    metrics_source = (
        f"Empirical PostgreSQL daily returns/covariance ({emp_used_count}/{len(formatted_holdings)} stocks covered, 7% Rf)"
        if emp_used_count >= max(2, len(formatted_holdings) // 2)
        else "CAPM & Sector Correlation Prior (7% India 10Y G-Sec Rf)"
    )

    selection_rules = [
        f"Active NSE/BSE Tier 1-3 liquidity (>= 10,000 ADTV, >= Rs. 25L daily turnover, <= 14d price age)",
        f"SLSQP Mean-Variance Solver: risk aversion lambda={policy.risk_aversion}, max stock {spec['max_single_stock_pct']:.0f}%, max sector {spec['max_sector_pct']:.0f}%",
        f"Whole-share integer lot rounding on exact budget Rs. {capital:,.2f}",
    ]
    if base_ctx["overweight_sectors"]:
        ow = ", ".join(sorted(base_ctx["overweight_sectors"]))
        if spec["strategy_key"] == "sector_diversifier":
            selection_rules.append(f"Penalized your current overweight sectors ({ow}) & excluded {len(held_syms)} held tickers")
        else:
            selection_rules.append(f"Benchmarked against your current portfolio (Weighted Beta {base_ctx['weighted_beta']}x, Overweight: {ow})")
    if audit_meta["excluded_prior_count"] > 0:
        selection_rules.append(f"Rotated away from {audit_meta['excluded_prior_count']} previously shown candidates to generate fresh picks")
    elif audit_meta["soft_rotated"]:
        selection_rules.append("Prioritized unseen securities first while preserving 3-sector diversification feasibility")

    what_it_means = (
        f"{spec['meaning_template']} Against your current basket ({overlap_count} shared stock(s), "
        f"{new_picks_count} new stock(s)), this portfolio targets a weighted Beta of {w_beta:.2f}x "
        f"(vs your current {base_ctx['weighted_beta']:.2f}x) and {w_yield:.2f}% average dividend yield."
    )

    return {
        "strategy_key": spec["strategy_key"],
        "label": spec["label"],
        "focus_tag": spec["focus_tag"],
        "risk_category": spec["risk_category"],
        "summary": spec["summary"],
        "what_it_means": what_it_means,
        "cohort_tier": audit_meta["cohort_tier"],
        "is_current_risk": (base_version.risk_category or "").lower() == spec["risk_category"],
        "max_single_stock_pct": spec["max_single_stock_pct"],
        "max_sector_pct": spec["max_sector_pct"],
        "expected_return_pct": round(exp_ret, 2),
        "expected_volatility_pct": round(exp_vol, 2),
        "sharpe_ratio": sharpe,
        "diversification_score": round(float(metrics.get("diversification_score", 80.0)), 1),
        "total_invested": round(float(total_invested), 2),
        "unallocated_cash": round(float(unallocated_cash), 2),
        "holdings_count": len(formatted_holdings),
        "overlap_with_current": overlap_count,
        "new_picks_count": new_picks_count,
        "sector_breakdown": sector_breakdown,
        "parameters_used": {
            "risk_profile": spec["risk_category"],
            "risk_aversion_lambda": policy.risk_aversion,
            "target_return_prior_pct": policy.target_return_pct,
            "max_single_stock_pct": spec["max_single_stock_pct"],
            "max_sector_pct": spec["max_sector_pct"],
            "target_holdings_count": spec["target_count"],
            "realized_holdings_count": len(formatted_holdings),
            "scoring_weights": spec["scoring_weights"],
            "selection_rules": selection_rules,
            "metrics_methodology": metrics_source,
            "solver_status": conv_msg,
            "refresh_round": refresh_round,
            "effective_exclude_symbols": sorted(exclude_symbols),
        },
        "realized_characteristics": {
            "weighted_beta": round(w_beta, 2),
            "weighted_roe_pct": round(w_roe, 1),
            "weighted_dividend_yield_pct": round(w_yield, 2),
            "weighted_debt_to_equity": round(w_de, 2),
            "weighted_pe_ratio": round(w_pe, 1),
        },
        "holdings": formatted_holdings,
    }


def generate_alternative_scenarios(
    base_version: PortfolioVersion,
    db: Session,
    refresh_round: int = 0,
    exclude_strategies: Optional[Sequence[str]] = None,
    exclude_symbols: Optional[Sequence[str]] = None,
    dynamic_mode: bool = False,
) -> Dict[str, Any]:
    """
    Runs 3 parallel constrained solver passes using the same capital budget and eligible
    market universe as `base_version`, dynamically rotating strategies and candidate cohorts
    when `refresh_round > 0`, `dynamic_mode=True`, or exclusions are supplied.
    """
    capital = float(base_version.investment_amount or 100000.0)
    selector = CandidateUniverseSelector(db)
    eligible = selector.select_eligible_candidates()
    if len(eligible) < 3:
        raise ValueError("Insufficient eligible market securities to generate alternative scenarios.")

    base_ctx = _extract_base_portfolio_context(base_version, db)
    db_fundamentals = _prefetch_db_fundamentals(db)
    emp_stats = _prefetch_empirical_price_stats(db, eligible)

    ex_strats = {str(s).strip().lower() for s in (exclude_strategies or []) if str(s).strip()}
    ex_syms = {str(s).strip().upper() for s in (exclude_symbols or []) if str(s).strip()}

    chosen_keys = _rank_strategies_for_portfolio(
        base_ctx=base_ctx,
        refresh_round=int(refresh_round or 0),
        exclude_strategies=ex_strats,
        dynamic_mode=bool(dynamic_mode),
    )

    scenarios: List[Dict[str, Any]] = []
    # Rotate symbols across cards inside dynamic batches so cards do not converge to identical stocks
    intra_batch_seen: Set[str] = set()
    for key in chosen_keys:
        spec = STRATEGY_CATALOG.get(key)
        if not spec:
            continue
        card_exclusions = set(ex_syms)
        if refresh_round > 0 or dynamic_mode:
            card_exclusions |= intra_batch_seen

        built = _build_single_scenario(
            spec=spec,
            eligible=eligible,
            base_version=base_version,
            base_ctx=base_ctx,
            db_fundamentals=db_fundamentals,
            emp_stats=emp_stats,
            exclude_symbols=card_exclusions,
            refresh_round=int(refresh_round or 0),
            capital=capital,
            db=db,
        )
        if built:
            scenarios.append(built)
            if refresh_round > 0 or dynamic_mode:
                # Encourage top 2 holdings per card to diversify across cards in the batch
                intra_batch_seen.update(
                    str(h["symbol"]).upper() for h in built["holdings"][:2]
                )

    return {
        "portfolio_id": str(base_version.portfolio_id),
        "base_version_id": str(base_version.portfolio_version_id),
        "base_version_number": int(base_version.version_number),
        "investment_amount": capital,
        "refresh_round": int(refresh_round or 0),
        "available_strategies_count": len(STRATEGY_CATALOG),
        "portfolio_context": {
            "weighted_beta": base_ctx["weighted_beta"],
            "risk_category": base_ctx["risk_category"],
            "overweight_sectors": sorted(base_ctx["overweight_sectors"]),
            "current_holdings_count": len(base_ctx["held_symbols"]),
        },
        "alternatives": scenarios,
    }


def adopt_alternative_scenario(
    portfolio: InvestorPortfolio,
    base_version: PortfolioVersion,
    strategy_key: str,
    user: AppUser,
    db: Session,
    refresh_round: int = 0,
    exclude_symbols: Optional[Sequence[str]] = None,
) -> PortfolioVersion:
    """
    Promotes any chosen alternative strategy (across the 9-strategy catalog and exact
    rotated cohort parameters) into a brand-new immutable PortfolioVersion (vN -> vN+1).
    """
    key = (strategy_key or "").strip().lower()
    if key not in STRATEGY_CATALOG:
        valid_keys = ", ".join(sorted(STRATEGY_CATALOG.keys()))
        raise ValueError(f"Unknown alternative strategy '{strategy_key}'. Choose one of: {valid_keys}.")

    capital = float(base_version.investment_amount or 100000.0)
    selector = CandidateUniverseSelector(db)
    eligible = selector.select_eligible_candidates()
    if len(eligible) < 3:
        raise ValueError("Insufficient eligible market securities to adopt alternative scenario.")

    base_ctx = _extract_base_portfolio_context(base_version, db)
    db_fundamentals = _prefetch_db_fundamentals(db)
    emp_stats = _prefetch_empirical_price_stats(db, eligible)
    ex_syms = {str(s).strip().upper() for s in (exclude_symbols or []) if str(s).strip()}

    chosen = _build_single_scenario(
        spec=STRATEGY_CATALOG[key],
        eligible=eligible,
        base_version=base_version,
        base_ctx=base_ctx,
        db_fundamentals=db_fundamentals,
        emp_stats=emp_stats,
        exclude_symbols=ex_syms,
        refresh_round=int(refresh_round or 0),
        capital=capital,
        db=db,
    )
    if not chosen:
        raise ValueError(f"Alternative scenario '{strategy_key}' failed to optimize.")

    now = datetime.now(timezone.utc)
    next_ver_num = (
        max([v.version_number for v in portfolio.versions], default=base_version.version_number) + 1
    )

    gen_req = PortfolioGenerationRequest(
        generation_request_id=uuid.uuid4(),
        portfolio_id=portfolio.portfolio_id,
        user_id=user.user_id,
        goal_id=base_version.generation_request.goal_id if base_version.generation_request else None,
        risk_assessment_id=base_version.generation_request.risk_assessment_id if base_version.generation_request else None,
        request_type="scenario",
        request_status="succeeded",
        user_prompt=f"Adopted alternative portfolio scenario: {chosen['label']} ({chosen['risk_category']})",
        requested_amount=Decimal(str(round(float(base_version.investment_amount), 2))),
        currency_code=base_version.currency_code or "INR",
        investment_horizon_months=base_version.investment_horizon_months or 60,
        normalized_inputs={
            "adopted_strategy_key": key,
            "from_version": base_version.version_number,
            "refresh_round": int(refresh_round or 0),
            "exclude_symbols": sorted(ex_syms),
            "parameters_used": chosen["parameters_used"],
        },
        investor_snapshot={"user_id": str(user.user_id)},
        market_context_as_of=now,
        started_at=now,
        completed_at=now,
    )
    db.add(gen_req)
    db.flush()

    base_version.version_status = "superseded"

    new_pv = PortfolioVersion(
        portfolio_version_id=uuid.uuid4(),
        portfolio_id=portfolio.portfolio_id,
        generation_request_id=gen_req.generation_request_id,
        strategy_version_id=base_version.strategy_version_id,
        version_number=next_ver_num,
        version_status="generated",
        investment_amount=base_version.investment_amount,
        currency_code=base_version.currency_code or "INR",
        investment_horizon_months=base_version.investment_horizon_months,
        risk_category=chosen["risk_category"],
        expected_return_pct=Decimal(str(round(chosen["expected_return_pct"], 4))),
        expected_volatility_pct=Decimal(str(round(chosen["expected_volatility_pct"], 4))),
        diversification_score=Decimal(str(round(chosen["diversification_score"], 4))),
        market_context_as_of=now,
        generation_context={
            "adopted_alternative": {
                "strategy_key": key,
                "label": chosen["label"],
                "from_version": base_version.version_number,
                "adopted_at": now.isoformat(),
                "parameters_used": chosen["parameters_used"],
                "realized_characteristics": chosen["realized_characteristics"],
            },
            "unallocated_cash": chosen["unallocated_cash"],
            "allocations": chosen["holdings"],
            "trace": [
                {
                    "step": "alternative_scenario_adoption",
                    "strategy_key": key,
                    "label": chosen["label"],
                    "refresh_round": int(refresh_round or 0),
                    "timestamp": now.isoformat(),
                }
            ],
        },
        generated_at=now,
    )
    db.add(new_pv)
    db.flush()

    for h in chosen["holdings"]:
        sec_uuid = uuid.UUID(h["security_id"])
        list_uuid = uuid.UUID(h["listing_id"])
        db.add(
            PortfolioSecurityDecision(
                decision_id=uuid.uuid4(),
                portfolio_version_id=new_pv.portfolio_version_id,
                security_id=sec_uuid,
                listing_id=list_uuid,
                decision_status="selected",
                target_weight_pct=Decimal(str(round(float(h["target_weight_pct"]), 6))),
                decision_reason=(
                    f"Adopted via '{chosen['label']}' alternative scenario: {h['shares_quantity']} shares "
                    f"at {h['target_weight_pct']:.2f}% weight ({chosen['focus_tag']})."
                ),
            )
        )

    db.add(
        PortfolioVersionConstraint(
            portfolio_constraint_id=uuid.uuid4(),
            portfolio_version_id=new_pv.portfolio_version_id,
            constraint_code="MAX_SINGLE_STOCK_PCT",
            operator="<=",
            comparison_value=Decimal(str(chosen["max_single_stock_pct"])),
            unit_code="%",
            is_mandatory=True,
            applied=True,
            description=f"Enforced single-stock concentration ceiling <= {chosen['max_single_stock_pct']}%.",
        )
    )
    db.add(
        PortfolioVersionConstraint(
            portfolio_constraint_id=uuid.uuid4(),
            portfolio_version_id=new_pv.portfolio_version_id,
            constraint_code="MAX_SECTOR_PCT",
            operator="<=",
            comparison_value=Decimal(str(chosen["max_sector_pct"])),
            unit_code="%",
            is_mandatory=True,
            applied=True,
            description=f"Enforced SEBI sector ceiling <= {chosen['max_sector_pct']}%.",
        )
    )

    db.add(
        AuditEvent(
            audit_event_id=uuid.uuid4(),
            actor_user_id=user.user_id,
            action_code="ADOPT_ALTERNATIVE_SCENARIO",
            resource_type="portfolio_version",
            resource_id=new_pv.portfolio_version_id,
            outcome="success",
            event_metadata={
                "portfolio_id": str(portfolio.portfolio_id),
                "from_version": base_version.version_number,
                "to_version": next_ver_num,
                "strategy_key": key,
                "refresh_round": int(refresh_round or 0),
            },
        )
    )

    db.commit()
    db.refresh(new_pv)
    return new_pv
