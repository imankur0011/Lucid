"""
Regime-Aware Historical Crisis Context & Portfolio Replay Service (FR-D02).
Grounds current live India VIX / Nifty 50 regime signals in canonical Indian market
stress episodes (2008 GFC, 2013 Taper Tantrum, 2016 Demonetization, 2020 COVID Shock,
2022 RBI Rate-Hike Cycle) and computes beta- & sector-calibrated crisis resilience.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

try:
    from backend.market_data.regime import detect_market_regime
    from backend.portfolio_engine.factors import get_equity_factors
    from backend.models import PortfolioVersion, PortfolioSecurityDecision
except ImportError:
    from market_data.regime import detect_market_regime
    from portfolio_engine.factors import get_equity_factors
    from models import PortfolioVersion, PortfolioSecurityDecision


HISTORICAL_CRISIS_EPISODES: List[Dict[str, Any]] = [
    {
        "episode_id": "2020_COVID_CRASH",
        "title": "2020 COVID-19 Pandemic Shock",
        "period": "Feb 2020 - Mar 2020",
        "regime_match": ["EXTREME", "VOLATILE"],
        "nifty50_drawdown_pct": -38.4,
        "peak_india_vix": 83.6,
        "recovery_months": 8,
        "primary_catalyst": "Global lockdowns, sudden earnings halt, FPI capital flight across emerging markets.",
        "defensive_sectors": ["Healthcare & Pharmaceuticals", "Fast Moving Consumer Goods", "Information Technology"],
        "vulnerable_sectors": ["Banking & Financial Services", "Automotive", "Infrastructure & Capital Goods", "Metals & Mining"],
        "sector_shock_multipliers": {
            "Healthcare & Pharmaceuticals": 0.45,
            "Fast Moving Consumer Goods": 0.55,
            "Information Technology": 0.72,
            "Power & Utilities": 0.65,
            "Banking & Financial Services": 1.18,
            "Automotive": 1.25,
            "Metals & Mining": 1.30,
        },
        "play_book": "Overweight zero-debt cash compounders (Pharma/FMCG/IT) and maintain a 7-10% liquidity buffer for staged accumulation.",
    },
    {
        "episode_id": "2022_RBI_RATE_CYCLE",
        "title": "2022 Global Inflation & RBI +250 bps Tightening Cycle",
        "period": "Oct 2021 - Jun 2022",
        "regime_match": ["VOLATILE", "NORMAL", "MODERATE"],
        "nifty50_drawdown_pct": -17.2,
        "peak_india_vix": 28.5,
        "recovery_months": 6,
        "primary_catalyst": "RBI repo rate tightened from 4.00% to 6.50%, FPI outflows, elevated crude oil above $110/bbl.",
        "defensive_sectors": ["Power & Utilities", "Fast Moving Consumer Goods", "Banking & Financial Services"],
        "vulnerable_sectors": ["Information Technology", "Consumer Durables", "Metals & Mining"],
        "sector_shock_multipliers": {
            "Power & Utilities": 0.60,
            "Banking & Financial Services": 0.80,
            "Fast Moving Consumer Goods": 0.72,
            "Information Technology": 1.32,
            "Metals & Mining": 1.22,
        },
        "play_book": "Trim long-duration rich-P/E growth multiples; anchor weights in domestic private banks with expanding NIMs and regulated utilities.",
    },
    {
        "episode_id": "2013_TAPER_TANTRUM",
        "title": "2013 Fed Taper Tantrum & Rupee Depreciation",
        "period": "May 2013 - Aug 2013",
        "regime_match": ["VOLATILE", "NORMAL", "MODERATE"],
        "nifty50_drawdown_pct": -14.8,
        "peak_india_vix": 31.4,
        "recovery_months": 4,
        "primary_catalyst": "USD/INR slid >18% amid high current account deficit; domestic rate-sensitive cyclicals corrected sharply.",
        "defensive_sectors": ["Information Technology", "Healthcare & Pharmaceuticals", "Fast Moving Consumer Goods"],
        "vulnerable_sectors": ["Banking & Financial Services", "Infrastructure & Capital Goods", "Power & Utilities"],
        "sector_shock_multipliers": {
            "Information Technology": 0.35,
            "Healthcare & Pharmaceuticals": 0.45,
            "Fast Moving Consumer Goods": 0.65,
            "Banking & Financial Services": 1.35,
            "Infrastructure & Capital Goods": 1.30,
        },
        "play_book": "Export earners (IT & US-generic Pharma) act as natural INR-depreciation hedges while leveraged infrastructure lags.",
    },
    {
        "episode_id": "2016_DEMONETIZATION",
        "title": "2016 Demonetization & Liquidity Contraction",
        "period": "Nov 2016 - Dec 2016",
        "regime_match": ["BULL", "CALM", "NORMAL", "MODERATE"],
        "nifty50_drawdown_pct": -7.9,
        "peak_india_vix": 22.1,
        "recovery_months": 3,
        "primary_catalyst": "Temporary cash crunch impacting discretionary retail, NBFC collections, and unorganized trade.",
        "defensive_sectors": ["Power & Utilities", "Information Technology", "Metals & Mining"],
        "vulnerable_sectors": ["Automotive", "Fast Moving Consumer Goods", "Banking & Financial Services"],
        "sector_shock_multipliers": {
            "Information Technology": 0.55,
            "Power & Utilities": 0.65,
            "Automotive": 1.28,
            "Fast Moving Consumer Goods": 0.92,
        },
        "play_book": "Stay invested through transient policy shocks; formal organized sector leaders quickly gain market share.",
    },
    {
        "episode_id": "2008_GFC",
        "title": "2008 Global Financial Crisis",
        "period": "Jan 2008 - Mar 2009",
        "regime_match": ["EXTREME"],
        "nifty50_drawdown_pct": -55.2,
        "peak_india_vix": 85.1,
        "recovery_months": 14,
        "primary_catalyst": "Systemic global banking deleveraging, Lehman liquidity freeze, cyclical capex collapse.",
        "defensive_sectors": ["Fast Moving Consumer Goods", "Healthcare & Pharmaceuticals"],
        "vulnerable_sectors": ["Banking & Financial Services", "Infrastructure & Capital Goods", "Metals & Mining"],
        "sector_shock_multipliers": {
            "Fast Moving Consumer Goods": 0.48,
            "Healthcare & Pharmaceuticals": 0.52,
            "Information Technology": 0.82,
            "Infrastructure & Capital Goods": 1.32,
            "Metals & Mining": 1.35,
            "Banking & Financial Services": 1.22,
        },
        "play_book": "Enforcing strict <=25% single-stock & <=40% sector ceilings plus low-debt quality screens cuts systemic drawdown dramatically.",
    },
]


def get_regime_aware_context(db: Optional[Session] = None, current_vix: Optional[float] = None) -> Dict[str, Any]:
    """
    Maps the active market regime (VIX + Nifty 50 50/200-DMA trend) to historical
    Indian precedent regimes and actionable portfolio construction guidance.
    """
    regime_data = detect_market_regime(db=db, current_vix=current_vix)
    regime = regime_data.get("regime", "MODERATE")

    matched = [ep for ep in HISTORICAL_CRISIS_EPISODES if regime in ep["regime_match"]]
    if not matched:
        matched = HISTORICAL_CRISIS_EPISODES[:3]

    posture_map = {
        "BULL": {
            "posture": "Constructive Accumulation",
            "sector_tilt": "Balanced exposure across Quality Growth (IT, Financials) and Domestic Compounders",
            "tactical_guidance": "Uptrend with contained VIX signals benign near-term implied volatility; keep cash buffer minimal (~0-1%) and prioritize high-ROCE earnings compounders.",
        },
        "CALM": {
            "posture": "Constructive Accumulation",
            "sector_tilt": "Balanced exposure across Quality Growth (IT, Financials) and Domestic Compounders",
            "tactical_guidance": "VIX below 13 signals benign near-term implied volatility; keep cash buffer minimal (~0-1%) and prioritize high-ROCE earnings compounders.",
        },
        "NORMAL": {
            "posture": "Core Balanced Discipline",
            "sector_tilt": "Diversified mix anchoring Private Banks, IT Services, Healthcare, and Consumer Staples",
            "tactical_guidance": "Balanced equilibrium allows full equity deployment with ~2% buffer; enforce 25% stock / 40% sector caps.",
        },
        "MODERATE": {
            "posture": "Core Balanced Discipline",
            "sector_tilt": "Diversified mix anchoring Private Banks, IT Services, Healthcare, and Consumer Staples",
            "tactical_guidance": "Normal volatility range allows full equity deployment with ~2% buffer; enforce 25% stock / 40% sector caps.",
        },
        "VOLATILE": {
            "posture": "Defensive Capital Preservation",
            "sector_tilt": "Tilt toward Healthcare, FMCG staples, Regulated Power Utilities, and net-cash IT leaders",
            "tactical_guidance": "Elevated VIX demands pruning high-debt/high-beta cyclicals and maintaining ~5% cash liquidity reserve.",
        },
        "EXTREME": {
            "posture": "Crisis Staged Protection",
            "sector_tilt": "Anchor >60% in low-beta defensive staples, pharma, and debt-free dividend yielders",
            "tactical_guidance": "Stress VIX environment: raise ~10% dry-powder cash reserve and avoid leveraged turnaround stories.",
        },
    }
    posture = posture_map.get(regime, posture_map["NORMAL"])

    return {
        "current_regime": regime_data,
        "strategic_posture": posture["posture"],
        "recommended_sector_tilt": posture["sector_tilt"],
        "tactical_guidance": posture["tactical_guidance"],
        "relevant_historical_analogues": [
            {
                "episode_id": ep["episode_id"],
                "title": ep["title"],
                "period": ep["period"],
                "nifty50_drawdown_pct": ep["nifty50_drawdown_pct"],
                "peak_india_vix": ep["peak_india_vix"],
                "recovery_months": ep["recovery_months"],
                "primary_catalyst": ep["primary_catalyst"],
                "defensive_sectors": ep["defensive_sectors"],
                "vulnerable_sectors": ep["vulnerable_sectors"],
                "play_book": ep["play_book"],
            }
            for ep in HISTORICAL_CRISIS_EPISODES
        ],
        "matched_episode_ids": [ep["episode_id"] for ep in matched],
    }


def compute_portfolio_crisis_replay(
    version: PortfolioVersion,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Replays a generated PortfolioVersion across historical Indian crisis episodes
    using holding-level beta and sector sensitivity multipliers.
    """
    invested_amt = float(version.investment_amount or 100000.0)
    raw_holdings: List[Dict[str, Any]] = []

    if isinstance(version.generation_context, dict) and version.generation_context.get("allocations"):
        for a in version.generation_context["allocations"]:
            if isinstance(a, dict) and float(a.get("target_weight_pct", 0) or 0) > 0:
                raw_holdings.append({
                    "symbol": str(a.get("symbol", "EQUITY")).upper(),
                    "sector_name": a.get("sector_name", "General"),
                    "weight_pct": float(a.get("target_weight_pct", 0.0)),
                })

    if not raw_holdings and db is not None:
        decisions = (
            db.query(PortfolioSecurityDecision)
            .filter(
                PortfolioSecurityDecision.portfolio_version_id == version.portfolio_version_id,
                PortfolioSecurityDecision.decision_status == "selected",
            )
            .all()
        )
        for d in decisions:
            sym = d.listing.symbol if d.listing else "EQUITY"
            sec_name = "General"
            if d.security and d.security.company and d.security.company.industries:
                ind = d.security.company.industries[0].industry
                if ind and ind.sector:
                    sec_name = ind.sector.sector_name
            raw_holdings.append({
                "symbol": sym.upper(),
                "sector_name": sec_name,
                "weight_pct": float(d.target_weight_pct or 0.0),
            })

    total_wt = sum(h["weight_pct"] for h in raw_holdings) or 100.0
    weighted_beta = 0.0
    for h in raw_holdings:
        factors = get_equity_factors(h["symbol"], db=db)
        h["beta"] = float(factors.get("beta", 1.0))
        weighted_beta += (h["weight_pct"] / total_wt) * h["beta"]

    replays: List[Dict[str, Any]] = []
    for ep in HISTORICAL_CRISIS_EPISODES:
        bench_dd = float(ep["nifty50_drawdown_pct"])
        sec_mults = ep.get("sector_shock_multipliers", {})
        holding_impacts = []
        est_port_dd = 0.0

        for h in raw_holdings:
            wt_frac = h["weight_pct"] / total_wt
            sec_mult = float(sec_mults.get(h["sector_name"], 0.95))
            eff_sensitivity = 0.6 * h["beta"] + 0.4 * sec_mult
            h_dd = max(-85.0, min(-1.0, bench_dd * eff_sensitivity))
            est_port_dd += wt_frac * h_dd
            holding_impacts.append({
                "symbol": h["symbol"],
                "sector_name": h["sector_name"],
                "weight_pct": round(h["weight_pct"], 2),
                "estimated_drawdown_pct": round(h_dd, 2),
            })

        est_port_dd = round(est_port_dd, 2)
        alpha_preserved_pct = round(est_port_dd - bench_dd, 2)  # Positive means smaller loss than Nifty
        stressed_value = round(invested_amt * (1.0 + est_port_dd / 100.0), 2)
        holding_impacts.sort(key=lambda x: x["estimated_drawdown_pct"], reverse=True)

        replays.append({
            "episode_id": ep["episode_id"],
            "title": ep["title"],
            "period": ep["period"],
            "nifty50_drawdown_pct": bench_dd,
            "portfolio_estimated_drawdown_pct": est_port_dd,
            "capital_preservation_vs_benchmark_pct": alpha_preserved_pct,
            "estimated_stressed_value": stressed_value,
            "recovery_months": ep["recovery_months"],
            "most_resilient_holdings": holding_impacts[:3],
            "most_sensitive_holdings": list(reversed(holding_impacts[-3:])) if len(holding_impacts) >= 3 else holding_impacts,
            "play_book": ep["play_book"],
        })

    regime_ctx = get_regime_aware_context(db=db)
    return {
        "portfolio_id": str(version.portfolio_id),
        "version_id": str(version.portfolio_version_id),
        "investment_amount": invested_amt,
        "portfolio_weighted_beta": round(weighted_beta, 3),
        "current_regime": regime_ctx["current_regime"],
        "strategic_posture": regime_ctx["strategic_posture"],
        "recommended_sector_tilt": regime_ctx["recommended_sector_tilt"],
        "tactical_guidance": regime_ctx["tactical_guidance"],
        "episode_replays": replays,
    }
