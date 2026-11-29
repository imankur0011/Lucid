"""
Alternative Portfolio Scenarios Service (FR-D03).
Generates 3 deterministic, policy-compliant optimization alternatives (Defensive,
Balanced Core, High-Conviction Growth) alongside a user's base portfolio and supports
1-click scenario adoption into a new tracked PortfolioVersion.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy.orm import Session

try:
    from backend.models import (
        AppUser,
        AuditEvent,
        InvestorPortfolio,
        PortfolioGenerationRequest,
        PortfolioSecurityDecision,
        PortfolioVersion,
        PortfolioVersionConstraint,
    )
    from backend.portfolio_engine.candidate_selection import CandidateUniverseSelector
    from backend.portfolio_engine.constraints import PortfolioConstraints
    from backend.portfolio_engine.risk_metrics import compute_portfolio_metrics
    from backend.portfolio_engine.optimizer import optimize_portfolio_allocations
    from backend.portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts
except ImportError:
    from models import (
        AppUser,
        AuditEvent,
        InvestorPortfolio,
        PortfolioGenerationRequest,
        PortfolioSecurityDecision,
        PortfolioVersion,
        PortfolioVersionConstraint,
    )
    from portfolio_engine.candidate_selection import CandidateUniverseSelector
    from portfolio_engine.constraints import PortfolioConstraints
    from portfolio_engine.risk_metrics import compute_portfolio_metrics
    from portfolio_engine.optimizer import optimize_portfolio_allocations
    from portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts


ALTERNATIVE_PROFILES: Dict[str, Dict[str, Any]] = {
    "defensive": {
        "strategy_key": "defensive",
        "label": "Defensive Capital Shield",
        "risk_category": "conservative",
        "max_single_stock_pct": 20.0,
        "max_sector_pct": 35.0,
        "target_count": 8,
        "goal_type": "capital_preservation",
        "summary": "Lower-beta defensive compounders (Healthcare, FMCG, Utilities) with tighter 20% single-stock cap for drawdown containment.",
    },
    "balanced": {
        "strategy_key": "balanced",
        "label": "Balanced Core Equilibrium",
        "risk_category": "moderate",
        "max_single_stock_pct": 25.0,
        "max_sector_pct": 40.0,
        "target_count": 8,
        "goal_type": "wealth_creation",
        "summary": "Sharpe-ratio maximizing equilibrium core balancing compounding profitability with strict <=25% stock & <=40% sector caps.",
    },
    "aggressive": {
        "strategy_key": "aggressive",
        "label": "High-Conviction Growth",
        "risk_category": "aggressive",
        "max_single_stock_pct": 25.0,
        "max_sector_pct": 40.0,
        "target_count": 7,
        "goal_type": "high_growth",
        "summary": "Higher-ROE, high-CAGR growth leaders within full SEBI fiduciary concentration ceilings to maximize long-term upside.",
    },
}


def generate_alternative_scenarios(
    base_version: PortfolioVersion,
    db: Session,
) -> Dict[str, Any]:
    """
    Runs 3 parallel constrained solver passes (Defensive, Balanced, Aggressive) using
    the same capital budget and candidate universe as `base_version`.
    """
    capital = float(base_version.investment_amount or 100000.0)
    horizon_months = int(base_version.investment_horizon_months or 60)

    selector = CandidateUniverseSelector(db)
    eligible = selector.select_eligible_candidates()
    if len(eligible) < 3:
        raise ValueError("Insufficient eligible market securities to generate alternative scenarios.")

    base_holdings_syms: set[str] = set()
    if isinstance(base_version.generation_context, dict) and base_version.generation_context.get("allocations"):
        base_holdings_syms = {
            str(a.get("symbol", "")).upper()
            for a in base_version.generation_context["allocations"]
            if isinstance(a, dict) and a.get("symbol")
        }

    scenarios: List[Dict[str, Any]] = []
    for key in ("defensive", "balanced", "aggressive"):
        spec = ALTERNATIVE_PROFILES[key]
        ranked = selector.rank_and_select_candidates(
            eligible,
            target_count=min(spec["target_count"], len(eligible)),
            goal_type=spec["goal_type"],
            risk_category=spec["risk_category"],
            horizon_months=horizon_months,
        )
        constraints = PortfolioConstraints(
            max_single_stock_pct=spec["max_single_stock_pct"],
            max_sector_pct=spec["max_sector_pct"],
            min_stocks_count=min(5, len(ranked)),
        )
        ok, raw_allocs, _ = optimize_portfolio_allocations(
            candidates=ranked,
            risk_category=spec["risk_category"],
            constraints=constraints,
            db=db,
        )
        if not ok or not raw_allocs:
            continue

        integer_holdings, total_invested, unallocated_cash = calculate_integer_shares_and_amounts(
            raw_allocs,
            Decimal(str(capital)),
        )
        active_holdings = [h for h in integer_holdings if int(h.get("shares_quantity", 0)) > 0]
        if not active_holdings:
            active_holdings = integer_holdings
        else:
            # Recompute realized equity weights cleanly after filtering zero-share micro-positions
            active_total = float(sum(float(h.get("actual_invested_amount", 0.0)) for h in active_holdings))
            if active_total > 0 and len(active_holdings) < len(integer_holdings):
                for h in active_holdings:
                    h["target_weight_pct"] = round(
                        (float(h.get("actual_invested_amount", 0.0)) / float(capital)) * 100.0,
                        4,
                    )
        metrics = compute_portfolio_metrics(active_holdings, risk_free_rate_pct=7.0, db=db)

        exp_ret = float(metrics.get("expected_return_pct", 12.0))
        exp_vol = float(metrics.get("expected_volatility_pct", 15.0))
        sharpe = round((exp_ret - 7.0) / exp_vol, 2) if exp_vol > 0 else 0.0

        alt_syms = {str(h.get("symbol", "")).upper() for h in active_holdings}
        overlap_count = len(alt_syms & base_holdings_syms)

        sector_breakdown: Dict[str, float] = {}
        formatted_holdings = []
        for h in active_holdings:
            sec = h.get("sector_name", "General")
            wt = round(float(h.get("target_weight_pct", 0.0)), 2)
            sector_breakdown[sec] = round(sector_breakdown.get(sec, 0.0) + wt, 2)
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
            })

        formatted_holdings.sort(key=lambda x: x["target_weight_pct"], reverse=True)

        scenarios.append({
            "strategy_key": spec["strategy_key"],
            "label": spec["label"],
            "risk_category": spec["risk_category"],
            "summary": spec["summary"],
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
            "sector_breakdown": sector_breakdown,
            "holdings": formatted_holdings,
        })

    return {
        "portfolio_id": str(base_version.portfolio_id),
        "base_version_id": str(base_version.portfolio_version_id),
        "base_version_number": int(base_version.version_number),
        "investment_amount": capital,
        "alternatives": scenarios,
    }


def adopt_alternative_scenario(
    portfolio: InvestorPortfolio,
    base_version: PortfolioVersion,
    strategy_key: str,
    user: AppUser,
    db: Session,
) -> PortfolioVersion:
    """
    Promotes a chosen alternative portfolio variant into a brand-new immutable
    PortfolioVersion (version_number + 1) with full constraint & audit traceability.
    """
    key = (strategy_key or "").strip().lower()
    if key not in ALTERNATIVE_PROFILES:
        raise ValueError(f"Unknown alternative strategy '{strategy_key}'. Choose defensive, balanced, or aggressive.")

    generated = generate_alternative_scenarios(base_version, db)
    chosen = next((s for s in generated["alternatives"] if s["strategy_key"] == key), None)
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
        normalized_inputs={"adopted_strategy_key": key, "from_version": base_version.version_number},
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
            },
            "unallocated_cash": chosen["unallocated_cash"],
            "allocations": chosen["holdings"],
            "trace": [
                {
                    "step": "alternative_scenario_adoption",
                    "strategy_key": key,
                    "label": chosen["label"],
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
                    f"at {h['target_weight_pct']:.2f}% weight."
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
            },
        )
    )

    db.commit()
    db.refresh(new_pv)
    return new_pv
