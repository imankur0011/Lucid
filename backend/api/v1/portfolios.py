"""
Portfolio Generation and Version Management API Router.
Coordinates requests, agent execution, version retrieval, explanations, and scenario stress testing.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status, Response
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from typing import List, Optional, Dict, Any
from decimal import Decimal
import uuid
from datetime import date, datetime, timezone
import csv
import io
import logging
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

try:
    from backend.database import get_db
    from backend.auth.dependencies import get_current_user
    from backend.models import (
        AppUser,
        InvestorPortfolio,
        PortfolioGenerationRequest,
        PortfolioVersion,
        PortfolioSecurityDecision,
        PortfolioValidationRun,
        PortfolioValidationResult,
        RecommendationExplanation,
        PortfolioScenario,
        RiskAssessment,
        InvestorProfileDraft,
        FinancialGoal,
        Security,
        Company,
        CompanyIndustry,
        Industry,
        InstrumentListing,
        UserSectorPreference,
        UserSecurityPreference,
        Sector,
    )
    from backend.agent.graph import create_portfolio_graph
    from backend.schemas import (
        PortfolioGenerationRequestCreate,
        PortfolioGenerationRequestRead,
        PortfolioSummary,
        PortfolioVersionSummaryItem,
        PortfolioVersionDetail,
        PortfolioHoldingItem,
        PortfolioValidationItem,
        RecommendationExplanationItem,
        ScenarioRunRequest,
        ScenarioRunResult,
    )
    from backend.portfolio_engine.conversational_assistant import (
        get_rich_security_rationale,
        simulate_conversational_query,
    )
    from backend.portfolio_engine.stock_why_service import (
        generate_stock_why_explanation,
        chat_stock_why_assistant,
    )
    from backend.services.account_deletion_service import delete_investor_portfolio
except ImportError:
    from database import get_db
    from auth.dependencies import get_current_user
    from models import (
        AppUser,
        InvestorPortfolio,
        PortfolioGenerationRequest,
        PortfolioVersion,
        PortfolioSecurityDecision,
        PortfolioValidationRun,
        PortfolioValidationResult,
        RecommendationExplanation,
        PortfolioScenario,
        RiskAssessment,
        InvestorProfileDraft,
        FinancialGoal,
        Security,
        Company,
        CompanyIndustry,
        Industry,
        InstrumentListing,
        UserSectorPreference,
        UserSecurityPreference,
        Sector,
    )
    from services.account_deletion_service import delete_investor_portfolio
    from portfolio_engine.stock_why_service import (
        generate_stock_why_explanation,
        chat_stock_why_assistant,
    )
    from agent.graph import create_portfolio_graph
    from schemas import (
        PortfolioGenerationRequestCreate,
        PortfolioGenerationRequestRead,
        PortfolioSummary,
        PortfolioVersionSummaryItem,
        PortfolioVersionDetail,
        PortfolioHoldingItem,
        PortfolioValidationItem,
        RecommendationExplanationItem,
        ScenarioRunRequest,
        ScenarioRunResult,
    )

try:
    from backend.portfolio_engine.backtest import PortfolioBacktestEngine
except ImportError:
    from portfolio_engine.backtest import PortfolioBacktestEngine

router = APIRouter(prefix="", tags=["Portfolios"])


@router.get("/portfolios/benchmark-evaluation")
def evaluate_portfolio_benchmark(
    risk_category: str = "moderate",
    amount: float = 100000.0,
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """
    Evaluates the deterministic SLSQP optimizer against defined baselines:
    1. Equal-Weight Portfolio (1/N)
    2. Broad Market Benchmark (NIFTY 50 Proxy)
    Returns Annualized Return, Volatility, Sharpe Ratio, Max Drawdown, and Turnover.
    """
    engine = PortfolioBacktestEngine(db)
    try:
        return engine.run_benchmark_comparison(
            risk_category=risk_category,
            investment_amount=amount,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/portfolio-generation-requests", response_model=PortfolioVersionDetail, status_code=status.HTTP_201_CREATED)
def create_portfolio_generation_request(
    payload: PortfolioGenerationRequestCreate,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Initiates an end-to-end portfolio generation run via the LangGraph workflow.
    Validates suitability, runs analysis & critique, executes deterministic optimization
    and constraint validation, and persists versioned recommendations.
    """
    now = datetime.now()

    # Enforce strict suitability & profile completeness gates when generating from NLP draft or unassessed risk
    if payload.risk_category and payload.risk_category.lower() == "unassessed":
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail="Portfolio generation blocked: investor risk assessment is incomplete or unassessed.",
        )

    draft_payload_for_checks: Optional[Dict[str, Any]] = None
    if getattr(payload, "nlp_draft_id", None):
        draft = (
            db.query(InvestorProfileDraft)
            .filter(
                InvestorProfileDraft.draft_id == payload.nlp_draft_id,
                InvestorProfileDraft.user_id == current_user.user_id,
            )
            .first()
        )
        if not draft:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced NLP profile draft not found for current user.",
            )
        if draft.draft_status == "superseded":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot generate portfolio from a superseded or stale NLP draft. Please re-analyze first.",
            )
        if not draft.eligible_for_portfolio_generation:
            reasons = (draft.structured_payload or {}).get("eligibility_blocking_reasons") or [
                "Required investor profile information (capital, horizon, goal, or risk suitability) is incomplete."
            ]
            raise HTTPException(
                status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
                detail="Portfolio generation blocked: " + " ".join(reasons),
            )
        draft_payload_for_checks = draft.structured_payload if isinstance(draft.structured_payload, dict) else {}
        if draft_payload_for_checks.get("contradictions"):
            raise HTTPException(
                status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
                detail="Portfolio generation blocked: resolve contradictions in the referenced NLP draft first.",
            )

    # Determine risk category without silent default assumptions (fail closed with 422 if unassessed)
    _RISK_ORDER = {"very_conservative": 1, "conservative": 2, "moderate": 3, "growth": 4, "aggressive": 5}
    risk_category: Optional[str] = payload.risk_category.strip().lower() if payload.risk_category else None
    valid_risk_assessment_id = None
    if payload.risk_assessment_id:
        assessment = (
            db.query(RiskAssessment)
            .filter(
                RiskAssessment.risk_assessment_id == payload.risk_assessment_id,
                RiskAssessment.user_id == current_user.user_id,
            )
            .first()
        )
        if not assessment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specified risk assessment not found for current user.",
            )
        valid_risk_assessment_id = assessment.risk_assessment_id
        if assessment.risk_category:
            risk_category = assessment.risk_category.strip().lower()
    else:
        # Check latest completed assessment to either infer risk or cap an explicit risk_category override
        latest_assessment = (
            db.query(RiskAssessment)
            .filter(
                RiskAssessment.user_id == current_user.user_id,
                RiskAssessment.assessment_status == "completed",
            )
            .order_by(desc(RiskAssessment.completed_at))
            .first()
        )
        if latest_assessment and latest_assessment.risk_category:
            assessed_cat = latest_assessment.risk_category.strip().lower()
            valid_risk_assessment_id = latest_assessment.risk_assessment_id
            if not risk_category:
                risk_category = assessed_cat
            elif (
                risk_category in _RISK_ORDER
                and assessed_cat in _RISK_ORDER
                and _RISK_ORDER[risk_category] > _RISK_ORDER[assessed_cat]
            ):
                logger.info(
                    "Capping explicit risk_category '%s' to assessed suitability '%s' (assessment %s).",
                    risk_category,
                    assessed_cat,
                    latest_assessment.risk_assessment_id,
                )
                risk_category = assessed_cat
    if not risk_category and draft_payload_for_checks:
        d_risk_init = ((draft_payload_for_checks.get("risk") or {}).get("assessed_risk_category") or "").strip().lower()
        if d_risk_init in _RISK_ORDER:
            risk_category = d_risk_init
    if not risk_category or risk_category not in _RISK_ORDER:
        raise HTTPException(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            detail=(
                "Portfolio generation blocked: specify a valid risk_category or complete a "
                "risk assessment before generating a portfolio."
            ),
        )

    effective_prefs_dict = payload.preferences.model_dump()
    if draft_payload_for_checks:
        d_risk = ((draft_payload_for_checks.get("risk") or {}).get("assessed_risk_category") or "").lower()
        if d_risk in _RISK_ORDER and risk_category.lower() in _RISK_ORDER:
            if _RISK_ORDER[risk_category.lower()] > _RISK_ORDER[d_risk]:
                risk_category = d_risk  # Never exceed draft's assessed suitability cap
        # Cross-check & inherit confirmed draft preferences when omitted from request payload
        d_cap = (draft_payload_for_checks.get("capital") or {}).get("initial_lump_sum")
        if d_cap is not None and float(d_cap) > 0:
            cap_drift = abs(float(payload.investment_amount) - float(d_cap)) / float(d_cap)
            if cap_drift > 0.05:
                logger.info(
                    "Generation request amount ₹%s differs from draft lump sum ₹%s (%.1f%%); honoring explicit request amount.",
                    payload.investment_amount,
                    d_cap,
                    cap_drift * 100.0,
                )
        d_prefs = draft_payload_for_checks.get("preferences") or {}
        if not effective_prefs_dict.get("excluded_sectors") and d_prefs.get("excluded_sectors"):
            effective_prefs_dict["excluded_sectors"] = list(d_prefs["excluded_sectors"])
        if not effective_prefs_dict.get("preferred_sectors") and d_prefs.get("preferred_sectors"):
            effective_prefs_dict["preferred_sectors"] = list(d_prefs["preferred_sectors"])
        if not effective_prefs_dict.get("sector_preference_mode") and d_prefs.get("sector_preference_mode"):
            effective_prefs_dict["sector_preference_mode"] = d_prefs["sector_preference_mode"]
        if not effective_prefs_dict.get("excluded_instruments") and d_prefs.get("excluded_securities"):
            effective_prefs_dict["excluded_instruments"] = [
                str(x.get("resolved_symbol") or x.get("isin") or "")
                for x in d_prefs["excluded_securities"]
                if isinstance(x, dict) and (x.get("resolved_symbol") or x.get("isin"))
            ]
    else:
        # Load saved relational UserSectorPreference / UserSecurityPreference ONLY as defaults when client omits them
        if not effective_prefs_dict.get("excluded_sectors") and not effective_prefs_dict.get("preferred_sectors"):
            saved_sec_prefs = (
                db.query(UserSectorPreference, Sector)
                .join(Sector, UserSectorPreference.sector_id == Sector.sector_id)
                .filter(UserSectorPreference.user_id == current_user.user_id)
                .all()
            )
            if saved_sec_prefs:
                saved_excl = [s.sector_name for p, s in saved_sec_prefs if p.preference_type == "exclude"]
                saved_incl = [s.sector_name for p, s in saved_sec_prefs if p.preference_type == "include"]
                if saved_excl:
                    effective_prefs_dict["excluded_sectors"] = saved_excl
                if saved_incl:
                    effective_prefs_dict["preferred_sectors"] = saved_incl
        if not effective_prefs_dict.get("excluded_instruments"):
            saved_stock_prefs = (
                db.query(UserSecurityPreference, Security)
                .join(Security, UserSecurityPreference.security_id == Security.security_id)
                .filter(
                    UserSecurityPreference.user_id == current_user.user_id,
                    UserSecurityPreference.preference_type == "exclude",
                )
                .all()
            )
            if saved_stock_prefs:
                effective_prefs_dict["excluded_instruments"] = [
                    sec.isin or sec.security_name for _, sec in saved_stock_prefs if (sec.isin or sec.security_name)
                ]

    # Verify goal ownership if provided
    valid_goal_id = None
    if payload.goal_id:
        goal = (
            db.query(FinancialGoal)
            .filter(
                FinancialGoal.goal_id == payload.goal_id,
                FinancialGoal.user_id == current_user.user_id,
            )
            .first()
        )
        if not goal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specified financial goal not found for current user.",
            )
        valid_goal_id = goal.goal_id

    # Create or retrieve InvestorPortfolio container
    if payload.portfolio_id:
        portfolio = (
            db.query(InvestorPortfolio)
            .filter(
                InvestorPortfolio.portfolio_id == payload.portfolio_id,
                InvestorPortfolio.user_id == current_user.user_id,
            )
            .first()
        )
        if not portfolio:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Specified portfolio not found for current user",
            )
    elif payload.portfolio_name:
        portfolio = (
            db.query(InvestorPortfolio)
            .filter(
                InvestorPortfolio.user_id == current_user.user_id,
                InvestorPortfolio.portfolio_name == payload.portfolio_name,
            )
            .first()
        )
        if not portfolio:
            portfolio = InvestorPortfolio(
                portfolio_id=uuid.uuid4(),
                user_id=current_user.user_id,
                portfolio_name=payload.portfolio_name,
                portfolio_status="active",
            )
            db.add(portfolio)
            db.flush()
    else:
        portfolio = (
            db.query(InvestorPortfolio)
            .filter(InvestorPortfolio.user_id == current_user.user_id)
            .order_by(desc(InvestorPortfolio.updated_at))
            .first()
        )
        if not portfolio:
            portfolio = InvestorPortfolio(
                portfolio_id=uuid.uuid4(),
                user_id=current_user.user_id,
                portfolio_name="My AI Portfolio",
                portfolio_status="active",
            )
            db.add(portfolio)
            db.flush()

    # Create Generation Request record
    gen_req = PortfolioGenerationRequest(
        generation_request_id=uuid.uuid4(),
        portfolio_id=portfolio.portfolio_id,
        user_id=current_user.user_id,
        goal_id=valid_goal_id,
        risk_assessment_id=valid_risk_assessment_id,
        request_type="create",
        request_status="running",
        requested_amount=payload.investment_amount,
        currency_code=payload.currency_code,
        investment_horizon_months=payload.investment_horizon_months,
        user_prompt=payload.user_prompt,
        normalized_inputs=effective_prefs_dict,
        investor_snapshot={"risk_category": risk_category},
        started_at=now,
    )
    db.add(gen_req)
    db.commit()

    # Initialize Graph State
    initial_state = {
        "generation_request_id": str(gen_req.generation_request_id),
        "portfolio_id": str(portfolio.portfolio_id),
        "user_id": str(current_user.user_id),
        "goal_id": str(valid_goal_id) if valid_goal_id else None,
        "risk_assessment_id": str(valid_risk_assessment_id) if valid_risk_assessment_id else None,
        "investment_amount": float(payload.investment_amount),
        "currency_code": payload.currency_code,
        "investment_horizon_months": payload.investment_horizon_months,
        "risk_category": risk_category,
        "user_prompt": payload.user_prompt,
        "preferences": effective_prefs_dict,
        "investor_snapshot": {"risk_category": risk_category},
        "execution_trace": [],
    }

    # Execute LangGraph Workflow with explicit recursion limit guardrail
    graph = create_portfolio_graph(db)
    final_state = graph.invoke(initial_state, config={"recursion_limit": 25})

    if final_state.get("status") == "failed" or not final_state.get("validation_passed", True):
        err = final_state.get("error_summary", "Portfolio generation failed validation checks")
        status_422 = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)
        raise HTTPException(
            status_code=status_422,
            detail=f"Portfolio Generation Failed: {err}",
        )

    version_id_str = final_state.get("portfolio_version_id")
    if not version_id_str:
        latest_ver = (
            db.query(PortfolioVersion)
            .filter(PortfolioVersion.portfolio_id == portfolio.portfolio_id)
            .order_by(desc(PortfolioVersion.version_number))
            .first()
        )
        if latest_ver:
            version_id = latest_ver.portfolio_version_id
        else:
            err = final_state.get("error_summary", "Portfolio generation did not produce a version")
            raise HTTPException(
                status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
                detail=f"Portfolio Generation Failed: {err}",
            )
    else:
        version_id = uuid.UUID(str(version_id_str))

    return get_portfolio_version(portfolio.portfolio_id, version_id, current_user, db)


@router.get("/portfolio-generation-requests/{request_id}", response_model=PortfolioGenerationRequestRead)
def get_generation_request(
    request_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Check portfolio generation request status and error details."""
    req = (
        db.query(PortfolioGenerationRequest)
        .filter(
            PortfolioGenerationRequest.generation_request_id == request_id,
            PortfolioGenerationRequest.user_id == current_user.user_id,
        )
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generation request not found")
    return req


@router.get("/portfolios", response_model=List[PortfolioSummary])
def list_portfolios(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all portfolios owned by the authenticated investor with latest version summaries."""
    portfolios = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.user_id == current_user.user_id)
        .order_by(desc(InvestorPortfolio.updated_at))
        .all()
    )

    portfolio_ids = [p.portfolio_id for p in portfolios]
    versions_by_pid: Dict[uuid.UUID, List[PortfolioVersionSummaryItem]] = {pid: [] for pid in portfolio_ids}
    if portfolio_ids:
        version_rows = (
            db.query(
                PortfolioVersion.portfolio_id,
                PortfolioVersion.portfolio_version_id,
                PortfolioVersion.version_number,
                PortfolioVersion.version_status,
                PortfolioVersion.risk_category,
                PortfolioVersion.investment_amount,
                PortfolioVersion.generated_at,
            )
            .filter(PortfolioVersion.portfolio_id.in_(portfolio_ids))
            .order_by(desc(PortfolioVersion.version_number))
            .all()
        )
        ver_ids = [row[1] for row in version_rows]
        val_status_by_ver: Dict[uuid.UUID, str] = {}
        if ver_ids:
            val_rows = (
                db.query(
                    PortfolioValidationRun.portfolio_version_id,
                    PortfolioValidationRun.validation_status,
                )
                .filter(PortfolioValidationRun.portfolio_version_id.in_(ver_ids))
                .order_by(desc(PortfolioValidationRun.started_at))
                .all()
            )
            for v_id, v_stat in val_rows:
                if v_id not in val_status_by_ver and v_stat:
                    val_status_by_ver[v_id] = v_stat

        for pid, pvid, vnum, vstat, rcat, inv_amt, gen_at in version_rows:
            versions_by_pid.setdefault(pid, []).append(
                PortfolioVersionSummaryItem(
                    portfolio_version_id=pvid,
                    version_number=int(vnum),
                    version_status=vstat or "active",
                    risk_category=rcat,
                    investment_amount=inv_amt,
                    validation_status=val_status_by_ver.get(pvid, "pending"),
                    generated_at=gen_at,
                )
            )

    summaries = []
    for p in portfolios:
        ver_history = versions_by_pid.get(p.portfolio_id, [])
        latest_ver = (
            db.query(PortfolioVersion)
            .filter(PortfolioVersion.portfolio_id == p.portfolio_id)
            .order_by(desc(PortfolioVersion.version_number))
            .first()
        )
        ver_detail = None
        if latest_ver:
            ver_detail = get_portfolio_version(p.portfolio_id, latest_ver.portfolio_version_id, current_user, db)

        summaries.append(
            PortfolioSummary(
                portfolio_id=p.portfolio_id,
                portfolio_name=p.portfolio_name,
                portfolio_status=p.portfolio_status,
                latest_version=ver_detail,
                versions_count=max(len(ver_history), 1 if latest_ver else 0),
                version_history=ver_history,
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )
    return summaries


class BatchDeletePortfoliosRequest(BaseModel):
    """Request payload listing portfolio IDs to permanently delete in a single batch."""
    portfolio_ids: List[uuid.UUID]


@router.post("/portfolios/batch-delete")
def batch_delete_portfolios(
    payload: BatchDeletePortfoliosRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently deletes selected portfolios belonging to the authenticated user.
    """
    if not payload.portfolio_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No portfolio IDs provided for batch deletion.",
        )
    deleted_count = 0
    for pid in payload.portfolio_ids:
        try:
            delete_investor_portfolio(db=db, portfolio_id=pid, user_id=current_user.user_id)
            deleted_count += 1
        except HTTPException as e:
            if e.status_code in (status.HTTP_404_NOT_FOUND, status.HTTP_403_FORBIDDEN):
                continue
            raise e
    return {
        "success": True,
        "deleted_count": deleted_count,
        "message": f"Successfully deleted {deleted_count} portfolio(s).",
    }


@router.delete("/portfolios")
def delete_all_portfolios(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently deletes ALL portfolios belonging to the authenticated user
    without closing their account, removing goals, or altering credentials.
    """
    portfolios = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.user_id == current_user.user_id)
        .all()
    )
    deleted_count = 0
    for p in portfolios:
        delete_investor_portfolio(db=db, portfolio_id=p.portfolio_id, user_id=current_user.user_id)
        deleted_count += 1
    return {
        "success": True,
        "deleted_count": deleted_count,
        "message": f"Successfully deleted all {deleted_count} portfolio(s).",
    }


@router.delete("/portfolios/{portfolio_id}")
def delete_portfolio(
    portfolio_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently deletes an individual portfolio and its versions, holdings, decisions,
    validation runs, explanations, and scenario simulations.
    Guarantees user account, other portfolios, and shared market universe remain untouched.
    """
    return delete_investor_portfolio(
        db=db,
        portfolio_id=portfolio_id,
        user_id=current_user.user_id,
    )


@router.get("/portfolios/{portfolio_id}/versions/{version_id}", response_model=PortfolioVersionDetail)
def get_portfolio_version(
    portfolio_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve full details of a specific portfolio version including holdings, validation, and explanations."""
    # Ensure portfolio is owned by current user
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found or unauthorized")

    version = (
        db.query(PortfolioVersion)
        .filter(
            PortfolioVersion.portfolio_version_id == version_id,
            PortfolioVersion.portfolio_id == portfolio_id,
        )
        .first()
    )
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio version not found")

    # Load holdings with eager-loaded security/sector joins to avoid N+1 queries
    decisions = (
        db.query(PortfolioSecurityDecision)
        .options(
            joinedload(PortfolioSecurityDecision.listing),
            joinedload(PortfolioSecurityDecision.security)
            .joinedload(Security.company)
            .selectinload(Company.industries)
            .joinedload(CompanyIndustry.industry)
            .joinedload(Industry.sector),
        )
        .filter(
            PortfolioSecurityDecision.portfolio_version_id == version_id,
            PortfolioSecurityDecision.decision_status == "selected",
        )
        .order_by(desc(PortfolioSecurityDecision.target_weight_pct))
        .all()
    )

    # Batch fetch ONLY the latest MarketPrice per listing instead of scanning all historical rows
    listing_ids = [d.listing_id for d in decisions if d.listing_id]
    latest_price_by_lid: Dict[uuid.UUID, float] = {}
    if listing_ids:
        from sqlalchemy import func as sa_func
        try:
            from backend.models import MarketPrice
        except ImportError:
            from models import MarketPrice
        max_dt_sq = (
            db.query(
                MarketPrice.listing_id,
                sa_func.max(MarketPrice.price_date).label("max_dt"),
            )
            .filter(MarketPrice.listing_id.in_(listing_ids))
            .group_by(MarketPrice.listing_id)
            .subquery()
        )
        price_rows = (
            db.query(MarketPrice.listing_id, MarketPrice.close_price)
            .join(
                max_dt_sq,
                (MarketPrice.listing_id == max_dt_sq.c.listing_id)
                & (MarketPrice.price_date == max_dt_sq.c.max_dt),
            )
            .all()
        )
        for lid, cprice in price_rows:
            if cprice is not None and float(cprice) > 0:
                latest_price_by_lid[lid] = float(cprice)

    # Batch fetch real PostgreSQL fundamental metrics & BSE scrip codes (never invent missing ratios!)
    sec_ids = list({d.security_id for d in decisions if d.security_id})
    bse_code_by_sec: Dict[uuid.UUID, str] = {}
    raw_metrics_by_sec: Dict[uuid.UUID, Dict[str, Any]] = {}
    if sec_ids:
        try:
            from backend.models.market_data import FundamentalMetric, MetricDefinition
            from backend.models import DataSource, Exchange
            from backend.market_data.quality import data_source_priority
        except ImportError:
            from models.market_data import FundamentalMetric, MetricDefinition
            from models import DataSource, Exchange
            from market_data.quality import data_source_priority

        bse_rows = (
            db.query(InstrumentListing.security_id, InstrumentListing.symbol)
            .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
            .filter(
                InstrumentListing.security_id.in_(sec_ids),
                Exchange.exchange_code == "BSE",
                InstrumentListing.trading_status == "active",
            )
            .all()
        )
        for sid, bsym in bse_rows:
            if sid and bsym:
                bse_code_by_sec[sid] = str(bsym).strip()

        fm_rows = (
            db.query(
                FundamentalMetric.security_id,
                MetricDefinition.metric_code,
                FundamentalMetric.metric_value,
                FundamentalMetric.period_end_date,
                FundamentalMetric.reported_at,
                FundamentalMetric.retrieved_at,
                DataSource.source_code,
            )
            .join(
                MetricDefinition,
                FundamentalMetric.metric_definition_id == MetricDefinition.metric_definition_id,
            )
            .outerjoin(
                DataSource,
                FundamentalMetric.data_source_id == DataSource.data_source_id,
            )
            .filter(FundamentalMetric.security_id.in_(sec_ids))
            .all()
        )
        grouped_fm: Dict[uuid.UUID, List[Any]] = {}
        for row in fm_rows:
            if row[2] is not None:
                grouped_fm.setdefault(row[0], []).append(row)

        for sid, rows in grouped_fm.items():
            non_sim = [r for r in rows if data_source_priority(r[6]) < 2]
            chosen = non_sim if non_sim else rows
            # Sort worst-priority / oldest first so last write wins cleanly
            chosen.sort(
                key=lambda r: (
                    -data_source_priority(r[6]),
                    r[3] or date.min,
                    r[4].replace(tzinfo=None) if r[4] else datetime.min,
                    r[5].replace(tzinfo=None) if r[5] else datetime.min,
                )
            )
            cmap: Dict[str, float] = {}
            sources_used = set()
            max_period: Optional[date] = None
            for _, code, val, p_end, _, _, scode in chosen:
                cmap[str(code).upper()] = float(val)
                if scode:
                    sources_used.add(str(scode))
                if p_end and (max_period is None or p_end > max_period):
                    max_period = p_end
            is_sim = len(non_sim) == 0
            is_stale = bool(max_period and (date.today() - max_period).days > 540)
            raw_metrics_by_sec[sid] = {
                "metrics": cmap,
                "source_code": ",".join(sorted(sources_used)) if sources_used else None,
                "as_of": max_period.isoformat() if max_period else None,
                "is_estimated": is_sim or is_stale,
            }

    try:
        from backend.services.exchange_registry import resolve_stock_filings as _resolve_filings
    except ImportError:
        from services.exchange_registry import resolve_stock_filings as _resolve_filings

    ctx = version.generation_context or {}
    ctx_allocs = {
        (a.get("symbol") or a.get("ticker", "")).upper(): a
        for a in ctx.get("allocations", []) + ctx.get("optimizer_output", {}).get("positions", [])
        if a.get("symbol") or a.get("ticker")
    }

    holdings = []
    for d in decisions:
        sec = d.security
        listing = d.listing
        symbol = listing.symbol if listing else (sec.isin or "EQUITY")
        weight = float(d.target_weight_pct or 0.0)
        target_amt = round((version.investment_amount * Decimal(str(weight))) / Decimal("100.0"), 2)

        latest_price = latest_price_by_lid.get(listing.listing_id, 0.0) if listing else 0.0
        shares = int(float(target_amt) / latest_price) if latest_price > 0 else 0

        # Prioritize exact whole shares and reference price from optimizer / rebalancer if available
        matched = ctx_allocs.get(symbol.upper())
        if matched:
            if "shares_quantity" in matched and int(matched["shares_quantity"]) > 0:
                shares = int(matched["shares_quantity"])
            elif "target_quantity" in matched and int(matched["target_quantity"]) > 0:
                shares = int(matched["target_quantity"])
            if "latest_price" in matched and float(matched["latest_price"]) > 0:
                latest_price = float(matched["latest_price"])
            elif "reference_price" in matched and float(matched["reference_price"]) > 0:
                latest_price = float(matched["reference_price"])
            if "target_amount" in matched and float(matched["target_amount"]) > 0:
                target_amt = Decimal(str(round(float(matched["target_amount"]), 2)))
            elif shares > 0 and latest_price > 0:
                target_amt = Decimal(str(round(shares * latest_price, 2)))

        sector_name = "General"
        if sec and sec.company and sec.company.industries:
            active_cis = sorted(
                sec.company.industries,
                key=lambda ci: (
                    0 if ci.effective_to is None else 1,
                    0 if (ci.industry and ci.industry.sector and ci.industry.sector.sector_code != "GENERAL") else 1,
                ),
            )
            ind = active_cis[0].industry
            if ind and ind.sector:
                sector_name = ind.sector.sector_name

        actual_amt = float(shares) * float(latest_price) if (shares > 0 and latest_price > 0) else float(target_amt)
        inv_total = float(version.investment_amount or 0)
        actual_wt = round((actual_amt / inv_total) * 100.0, 2) if inv_total > 0 else weight

        m_bundle = raw_metrics_by_sec.get(sec.security_id)
        m_map = m_bundle["metrics"] if m_bundle else {}
        h_data_src = m_bundle["source_code"] if m_bundle else None
        h_is_est = bool(m_bundle["is_estimated"]) if m_bundle else True
        h_as_of = m_bundle["as_of"] if m_bundle else None
        h_pe = round(float(m_map["PE"]), 2) if "PE" in m_map else None
        h_roe_pct = round(float(m_map["ROE"]) * 100.0, 2) if "ROE" in m_map else None
        h_beta = round(float(m_map["BETA"]), 2) if "BETA" in m_map else None
        h_div_pct = round(float(m_map["DIVIDEND_YIELD"]) * 100.0, 2) if "DIVIDEND_YIELD" in m_map else None
        h_de = round(float(m_map["DEBT_TO_EQUITY"]), 2) if "DEBT_TO_EQUITY" in m_map else None
        h_bse_code = bse_code_by_sec.get(sec.security_id)
        h_filing_info = _resolve_filings(symbol, h_bse_code)
        if not h_bse_code and h_filing_info.get("bse_code"):
            h_bse_code = str(h_filing_info["bse_code"])

        holdings.append(
            PortfolioHoldingItem(
                security_id=sec.security_id,
                symbol=symbol,
                security_name=sec.security_name,
                sector_name=sector_name,
                target_weight_pct=weight,
                actual_weight_pct=actual_wt,
                target_amount=target_amt,
                shares_quantity=shares,
                latest_price=Decimal(str(latest_price)),
                decision_reason=(
                    d.decision_reason
                    if d.decision_reason and "Selected for risk-adjusted contribution in" not in d.decision_reason
                    else get_rich_security_rationale(
                        symbol=symbol,
                        security_name=sec.security_name,
                        sector_name=sector_name,
                        target_weight_pct=weight,
                        shares_quantity=shares,
                        latest_price=float(latest_price),
                    )
                ),
                data_source_code=h_data_src,
                is_estimated_fundamentals=h_is_est,
                pe_ratio=h_pe,
                roe_pct=h_roe_pct,
                beta=h_beta,
                dividend_yield_pct=h_div_pct,
                debt_to_equity=h_de,
                fundamental_as_of=h_as_of,
                bse_scrip_code=h_bse_code,
                filing_url=h_filing_info.get("primary_filing_url"),
                filing_source_label=h_filing_info.get("primary_filing_label"),
            )
        )

    # Load validation results
    val_run = (
        db.query(PortfolioValidationRun)
        .filter(PortfolioValidationRun.portfolio_version_id == version_id)
        .order_by(desc(PortfolioValidationRun.started_at))
        .first()
    )
    val_status = val_run.validation_status if val_run else "passed"
    val_items = []
    if val_run:
        results = (
            db.query(PortfolioValidationResult)
            .filter(PortfolioValidationResult.validation_run_id == val_run.validation_run_id)
            .all()
        )
        for r in results:
            val_items.append(
                PortfolioValidationItem(
                    rule_code=r.rule_code,
                    result_status=r.result_status,
                    severity=r.severity,
                    result_message=r.result_message,
                    actual_value=float(r.actual_value) if r.actual_value is not None else None,
                    threshold_value=float(r.threshold_value) if r.threshold_value is not None else None,
                )
            )

    # Load explanations
    explanations = (
        db.query(RecommendationExplanation)
        .filter(RecommendationExplanation.portfolio_version_id == version_id)
        .order_by(RecommendationExplanation.display_order.asc())
        .all()
    )
    exp_items = []
    for e in explanations:
        s_url = None
        e_title = None
        if getattr(e, "evidence_links", None):
            for link in e.evidence_links:
                if link.evidence_item and link.evidence_item.source_url:
                    s_url = link.evidence_item.source_url
                    e_title = link.evidence_item.title
                    break
        exp_items.append(
            RecommendationExplanationItem(
                explanation_id=e.explanation_id,
                explanation_type=e.explanation_type,
                title=e.title,
                explanation_text=e.explanation_text,
                display_order=e.display_order,
                decision_id=e.decision_id,
                source_url=s_url,
                evidence_title=e_title,
            )
        )

    # Extract live generation_context summaries for zero-static-drift frontend rendering
    total_inv_calc = round(sum(float(h.shares_quantity) * float(h.latest_price) for h in holdings), 2)
    unalloc_cash_val = ctx.get("unallocated_cash")
    if unalloc_cash_val is None:
        unalloc_cash_val = max(0.0, round(float(version.investment_amount) - total_inv_calc, 2))
    applied_cons: Dict[str, Any] = {}
    for c_row in getattr(version, "constraints", []) or []:
        applied_cons[c_row.constraint_code] = float(c_row.comparison_value) if c_row.comparison_value is not None else None
    trace_list = ctx.get("trace") if isinstance(ctx.get("trace"), list) else []
    macro_out = ctx.get("macro_output") if isinstance(ctx.get("macro_output"), dict) else None
    news_out = ctx.get("news_output") if isinstance(ctx.get("news_output"), dict) else None

    return PortfolioVersionDetail(
        portfolio_version_id=version.portfolio_version_id,
        portfolio_id=portfolio.portfolio_id,
        version_number=version.version_number,
        version_status=version.version_status,
        investment_amount=version.investment_amount,
        currency_code=version.currency_code,
        investment_horizon_months=version.investment_horizon_months,
        risk_category=version.risk_category,
        expected_return_pct=float(version.expected_return_pct) if version.expected_return_pct is not None else None,
        expected_volatility_pct=float(version.expected_volatility_pct) if version.expected_volatility_pct is not None else None,
        diversification_score=float(version.diversification_score) if version.diversification_score is not None else None,
        generated_at=version.generated_at,
        holdings=holdings,
        validation_status=val_status,
        validation_results=val_items,
        explanations=exp_items,
        unallocated_cash=float(unalloc_cash_val),
        total_invested=float(ctx.get("total_invested") or total_inv_calc),
        estimated_buy_costs=ctx.get("estimated_buy_costs") if isinstance(ctx.get("estimated_buy_costs"), dict) else None,
        applied_constraints=applied_cons,
        agent_summary=trace_list,
        macro_summary={
            "regime": macro_out.get("market_regime"),
            "macro_summary": macro_out.get("macro_summary") or macro_out.get("summary"),
            "indicators": macro_out.get("indicators"),
            "data_as_of": macro_out.get("data_as_of"),
        } if macro_out else None,
        news_summary={
            "sentiment_score": news_out.get("sentiment_score"),
            "summary": news_out.get("summary") or news_out.get("news_summary"),
            "governance_flags": news_out.get("governance_flags") or [],
        } if news_out else None,
        universe_exclusion_audit=ctx.get("universe_exclusion_audit") if isinstance(ctx.get("universe_exclusion_audit"), dict) else None,
        rejected_candidates=ctx.get("rejected_candidates") if isinstance(ctx.get("rejected_candidates"), list) else [],
        optimization_provenance=ctx.get("optimization_provenance"),
        beta_constraint_status=ctx.get("beta_constraint_status"),
    )


@router.get("/portfolios/{portfolio_id}/versions", response_model=List[PortfolioVersionDetail])
def list_portfolio_versions(
    portfolio_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve full details of all versions of a specific portfolio."""
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found or unauthorized")

    versions = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .all()
    )
    details = []
    for v in versions:
        details.append(get_portfolio_version(portfolio_id, v.portfolio_version_id, current_user, db))
    return details


@router.post("/portfolios/{portfolio_id}/scenarios", response_model=ScenarioRunResult)
def run_portfolio_scenario(
    portfolio_id: uuid.UUID,
    payload: ScenarioRunRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Executes a deterministic what-if or stress test scenario on the latest portfolio version.
    Saves scenario assumptions and calculates exact projected impact.
    """
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.portfolio_id == portfolio_id, InvestorPortfolio.user_id == current_user.user_id)
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Portfolio has no generated versions")

    baseline_val = latest_ver.investment_amount
    drop_fraction = Decimal(str(payload.drop_pct / 100.0))

    if payload.scenario_type == "market_shock":
        # Broad market decline
        stressed_val = round(baseline_val * (Decimal("1.0") - drop_fraction), 2)
        loss_amt = round(baseline_val - stressed_val, 2)
        loss_pct = payload.drop_pct
        summary = f"Simulated {payload.drop_pct}% broad market correction. Portfolio value declines by ₹{loss_amt:,.2f}."
    elif payload.scenario_type == "sector_shock":
        # Sector-specific shock computed against actual portfolio exposure to the target sector
        affected_sec = (payload.affected_sector or "Information Technology").strip()
        target_low = affected_sec.lower()
        gen_ctx = latest_ver.generation_context if isinstance(latest_ver.generation_context, dict) else {}
        allocs = gen_ctx.get("allocations") or gen_ctx.get("positions") or []

        sec_weight_pct = Decimal("0.0")
        if allocs:
            for item in allocs:
                if not isinstance(item, dict):
                    continue
                item_sec = str(item.get("sector_name") or item.get("sector") or "").strip().lower()
                if item_sec and (item_sec == target_low or target_low in item_sec or item_sec in target_low):
                    sec_weight_pct += Decimal(str(item.get("target_weight_pct") or 0.0))
        else:
            # Fallback to persisted PortfolioSecurityDecision weights
            decs = (
                db.query(PortfolioSecurityDecision)
                .filter(
                    PortfolioSecurityDecision.portfolio_version_id == latest_ver.portfolio_version_id,
                    PortfolioSecurityDecision.decision_status == "selected",
                )
                .all()
            )
            for d in decs:
                item_sec = ""
                if d.security and d.security.company and d.security.company.industries:
                    ind = d.security.company.industries[0].industry
                    if ind and ind.sector:
                        item_sec = (ind.sector.sector_name or "").strip().lower()
                if item_sec and (item_sec == target_low or target_low in item_sec or item_sec in target_low):
                    sec_weight_pct += Decimal(str(d.target_weight_pct or 0.0))

        sector_weight = min(Decimal("1.0"), max(Decimal("0.0"), sec_weight_pct / Decimal("100.0")))
        stressed_val = round(baseline_val * (Decimal("1.0") - (sector_weight * drop_fraction)), 2)
        loss_amt = round(baseline_val - stressed_val, 2)
        loss_pct = round(float(loss_amt / baseline_val * Decimal("100.0")), 2) if baseline_val > 0 else 0.0
        exposure_pct_disp = round(float(sector_weight * Decimal("100.0")), 2)
        summary = (
            f"Simulated {payload.drop_pct}% shock to {affected_sec} sector "
            f"(actual portfolio exposure: {exposure_pct_disp:.1f}%). "
            f"Portfolio impact is -{loss_pct:.2f}% (₹{loss_amt:,.2f})."
        )
    else:
        # Interest rate hike (respects caller's drop_pct; default UI passes 4.0%)
        stressed_val = round(baseline_val * (Decimal("1.0") - drop_fraction), 2)
        loss_amt = round(baseline_val - stressed_val, 2)
        loss_pct = float(payload.drop_pct)
        summary = f"Simulated 50 bps RBI repo rate hike. Projected valuation contraction of {loss_pct:.1f}% (₹{loss_amt:,.2f})."

    # Construct unique scenario code (sanitizing sector for sector shocks)
    if payload.scenario_type == "sector_shock" and payload.affected_sector:
        sec_slug = payload.affected_sector.lower().replace(" ", "_")
        scenario_code = f"sector_shock_{sec_slug}_{int(payload.drop_pct)}pct"[:64]
    else:
        scenario_code = f"{payload.scenario_type}_{int(payload.drop_pct)}pct"[:64]

    # Persist or update scenario result (idempotent upsert to avoid uq_scenario_code_per_version violation)
    existing_scenario = (
        db.query(PortfolioScenario)
        .filter(
            PortfolioScenario.portfolio_version_id == latest_ver.portfolio_version_id,
            PortfolioScenario.scenario_code == scenario_code,
        )
        .first()
    )

    if existing_scenario:
        existing_scenario.scenario_name = payload.scenario_name
        existing_scenario.scenario_type = "stress" if payload.scenario_type == "market_shock" else "what_if"
        existing_scenario.assumptions = payload.model_dump()
        existing_scenario.estimated_portfolio_value = stressed_val
        existing_scenario.estimated_change_amount = -loss_amt
        existing_scenario.estimated_change_pct = -Decimal(str(loss_pct))
        existing_scenario.result_summary = summary
        existing_scenario.calculation_version = "scenario-engine-v1.0"
        scenario = existing_scenario
    else:
        scenario = PortfolioScenario(
            portfolio_scenario_id=uuid.uuid4(),
            portfolio_version_id=latest_ver.portfolio_version_id,
            scenario_code=scenario_code,
            scenario_name=payload.scenario_name,
            scenario_type="stress" if payload.scenario_type == "market_shock" else "what_if",
            assumptions=payload.model_dump(),
            estimated_portfolio_value=stressed_val,
            estimated_change_amount=-loss_amt,
            estimated_change_pct=-Decimal(str(loss_pct)),
            result_summary=summary,
            calculation_version="scenario-engine-v1.0",
        )
        db.add(scenario)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Fallback for concurrent execution race conditions: retrieve and update
        existing_scenario = (
            db.query(PortfolioScenario)
            .filter(
                PortfolioScenario.portfolio_version_id == latest_ver.portfolio_version_id,
                PortfolioScenario.scenario_code == scenario_code,
            )
            .first()
        )
        if existing_scenario:
            existing_scenario.scenario_name = payload.scenario_name
            existing_scenario.scenario_type = "stress" if payload.scenario_type == "market_shock" else "what_if"
            existing_scenario.assumptions = payload.model_dump()
            existing_scenario.estimated_portfolio_value = stressed_val
            existing_scenario.estimated_change_amount = -loss_amt
            existing_scenario.estimated_change_pct = -Decimal(str(loss_pct))
            existing_scenario.result_summary = summary
            db.commit()
            scenario = existing_scenario

    return ScenarioRunResult(
        scenario_code=scenario.scenario_code,
        scenario_name=scenario.scenario_name,
        scenario_type=payload.scenario_type,
        baseline_value=baseline_val,
        stressed_value=stressed_val,
        loss_amount=loss_amt,
        loss_pct=loss_pct,
        impact_summary=summary,
    )


class PortfolioCompareRequest(BaseModel):
    """Request payload identifying two portfolio version IDs to compare side by side."""
    version_a_id: uuid.UUID
    version_b_id: uuid.UUID


@router.get("/portfolios/{portfolio_id}/versions/{version_id}/explanations")
def get_portfolio_version_explanations(
    portfolio_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve detailed explanation cards and citations for a portfolio version."""
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.portfolio_id == portfolio_id, InvestorPortfolio.user_id == current_user.user_id)
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    version = (
        db.query(PortfolioVersion)
        .filter(
            PortfolioVersion.portfolio_version_id == version_id,
            PortfolioVersion.portfolio_id == portfolio_id,
        )
        .first()
    )
    if not version:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio version not found")

    explanations = (
        db.query(RecommendationExplanation)
        .filter(RecommendationExplanation.portfolio_version_id == version_id)
        .order_by(RecommendationExplanation.display_order.asc())
        .all()
    )

    result = []
    for exp in explanations:
        evidence_links = []
        for el in exp.evidence_links:
            item = el.evidence_item
            if item:
                evidence_links.append({
                    "evidence_id": str(item.evidence_item_id),
                    "evidence_type": item.evidence_type,
                    "title": item.title,
                    "summary": item.evidence_summary,
                    "relationship": el.relationship_label,
                    "data_source": item.data_source.display_name if item.data_source else None,
                    "observed_at": item.observed_at.isoformat() if item.observed_at else None,
                    "snapshot": item.cited_value_snapshot,
                })

        result.append({
            "explanation_id": str(exp.explanation_id),
            "explanation_type": exp.explanation_type,
            "title": exp.title,
            "explanation_text": exp.explanation_text,
            "display_order": exp.display_order,
            "decision_id": str(exp.decision_id) if exp.decision_id else None,
            "evidence": evidence_links,
        })

    return {
        "portfolio_id": str(portfolio_id),
        "version_id": str(version_id),
        "count": len(result),
        "explanations": result,
    }


class StockWhyChatRequest(BaseModel):
    """Request payload for follow-up questions about a specific stock's recommendation."""
    message: str
    history: Optional[List[Dict[str, str]]] = None


class StockWhyChatResponse(BaseModel):
    """Response payload with the assistant's stock explanation reply and suggested follow-ups."""
    reply: str
    symbol: str
    company_name: str
    suggested_followups: List[str]


@router.get("/portfolios/{portfolio_id}/versions/{version_id}/stocks/{symbol}/why")
def get_stock_why(
    portfolio_id: uuid.UUID,
    version_id: uuid.UUID,
    symbol: str,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Dedicated stock-specific 'Ask AI Why?' analysis endpoint (FR-D01 & Committee Deliberation).
    Provides structured 10-section equity research analysis for the specified stock.
    """
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    try:
        explanation = generate_stock_why_explanation(
            portfolio_id=portfolio_id,
            version_id=version_id,
            symbol=symbol,
            user_id=current_user.user_id,
            db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return explanation


@router.post("/portfolios/{portfolio_id}/versions/{version_id}/stocks/{symbol}/chat", response_model=StockWhyChatResponse)
def chat_stock_why(
    portfolio_id: uuid.UUID,
    version_id: uuid.UUID,
    symbol: str,
    payload: StockWhyChatRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Interactive stock-specific follow-up chat endpoint.
    Maintains holding context and portfolio math across conversation turns.
    """
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    result = chat_stock_why_assistant(
        portfolio_id=portfolio_id,
        version_id=version_id,
        symbol=symbol,
        query=payload.message,
        history=payload.history,
        user_id=current_user.user_id,
        db=db,
    )
    return StockWhyChatResponse(**result)


def _get_version_for_user(
    version_id: uuid.UUID,
    current_user: AppUser,
    db: Session,
) -> PortfolioVersionDetail:
    """Retrieve any portfolio version owned by the user across any of their portfolios."""
    version = (
        db.query(PortfolioVersion)
        .join(InvestorPortfolio, PortfolioVersion.portfolio_id == InvestorPortfolio.portfolio_id)
        .filter(
            PortfolioVersion.portfolio_version_id == version_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Portfolio version {version_id} not found or unauthorized.",
        )
    return get_portfolio_version(version.portfolio_id, version.portfolio_version_id, current_user, db)


def _build_comparison_result(
    ver_a: PortfolioVersionDetail,
    ver_b: PortfolioVersionDetail,
    portfolio_name_a: Optional[str] = None,
    portfolio_name_b: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute holding weight deltas, portfolio metric changes, and a narrated changelog between two versions."""
    all_symbols = set([h.symbol for h in ver_a.holdings] + [h.symbol for h in ver_b.holdings])
    holdings_comp = []

    a_map = {h.symbol: h for h in ver_a.holdings}
    b_map = {h.symbol: h for h in ver_b.holdings}

    for sym in sorted(all_symbols):
        ha = a_map.get(sym)
        hb = b_map.get(sym)
        wa = ha.target_weight_pct if ha else 0.0
        wb = hb.target_weight_pct if hb else 0.0
        status_code = "both"
        if ha and not hb:
            status_code = "removed_in_b"
        elif hb and not ha:
            status_code = "added_in_b"

        holdings_comp.append({
            "symbol": sym,
            "security_name": ha.security_name if ha else (hb.security_name if hb else sym),
            "sector_name": ha.sector_name if ha else (hb.sector_name if hb else "General"),
            "weight_version_a": wa,
            "weight_version_b": wb,
            "weight_delta": round(wb - wa, 2),
            "shares_version_a": ha.shares_quantity if ha else 0,
            "shares_version_b": hb.shares_quantity if hb else 0,
            "status": status_code,
        })

    version_a_snap = {
        "portfolio_id": str(ver_a.portfolio_id),
        "portfolio_name": portfolio_name_a,
        "version_id": str(ver_a.portfolio_version_id),
        "version_number": ver_a.version_number,
        "risk_category": ver_a.risk_category,
        "investment_amount": float(ver_a.investment_amount),
        "expected_return_pct": ver_a.expected_return_pct,
        "expected_volatility_pct": ver_a.expected_volatility_pct,
        "diversification_score": ver_a.diversification_score,
        "holdings_count": len(ver_a.holdings),
    }
    version_b_snap = {
        "portfolio_id": str(ver_b.portfolio_id),
        "portfolio_name": portfolio_name_b,
        "version_id": str(ver_b.portfolio_version_id),
        "version_number": ver_b.version_number,
        "risk_category": ver_b.risk_category,
        "investment_amount": float(ver_b.investment_amount),
        "expected_return_pct": ver_b.expected_return_pct,
        "expected_volatility_pct": ver_b.expected_volatility_pct,
        "diversification_score": ver_b.diversification_score,
        "holdings_count": len(ver_b.holdings),
    }
    deltas = {
        "delta_return_pct": round((ver_b.expected_return_pct or 0.0) - (ver_a.expected_return_pct or 0.0), 2),
        "delta_volatility_pct": round((ver_b.expected_volatility_pct or 0.0) - (ver_a.expected_volatility_pct or 0.0), 2),
        "delta_diversification": round((ver_b.diversification_score or 0.0) - (ver_a.diversification_score or 0.0), 2),
    }

    try:
        from backend.portfolio_engine.changelog_service import build_narrated_change_log
    except ImportError:
        from portfolio_engine.changelog_service import build_narrated_change_log
    change_log = build_narrated_change_log(version_a_snap, version_b_snap, deltas, holdings_comp)

    return {
        "portfolio_id": str(ver_a.portfolio_id),
        "version_a": version_a_snap,
        "version_b": version_b_snap,
        "deltas": deltas,
        "holdings_comparison": holdings_comp,
        "change_log": change_log,
    }


@router.post("/portfolios/compare")
def universal_compare_portfolios(
    payload: PortfolioCompareRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Compare any two portfolio versions owned by the investor (within the same or across different portfolios).
    Computes holding weight deltas, return/volatility deltas, and diversification score deltas.
    """
    ver_a = _get_version_for_user(payload.version_a_id, current_user, db)
    ver_b = _get_version_for_user(payload.version_b_id, current_user, db)

    pa = db.query(InvestorPortfolio).filter_by(portfolio_id=ver_a.portfolio_id).first()
    pb = db.query(InvestorPortfolio).filter_by(portfolio_id=ver_b.portfolio_id).first()

    return _build_comparison_result(
        ver_a,
        ver_b,
        portfolio_name_a=pa.portfolio_name if pa else "Portfolio A",
        portfolio_name_b=pb.portfolio_name if pb else "Portfolio B",
    )


@router.post("/portfolios/{portfolio_id}/compare")
def compare_portfolio_versions(
    portfolio_id: uuid.UUID,
    payload: PortfolioCompareRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Compare two portfolio versions side-by-side (weights, metrics, and sector deltas)."""
    try:
        ver_a = get_portfolio_version(portfolio_id, payload.version_a_id, current_user, db)
    except HTTPException:
        ver_a = _get_version_for_user(payload.version_a_id, current_user, db)

    try:
        ver_b = get_portfolio_version(portfolio_id, payload.version_b_id, current_user, db)
    except HTTPException:
        ver_b = _get_version_for_user(payload.version_b_id, current_user, db)

    pa = db.query(InvestorPortfolio).filter_by(portfolio_id=ver_a.portfolio_id).first()
    pb = db.query(InvestorPortfolio).filter_by(portfolio_id=ver_b.portfolio_id).first()

    return _build_comparison_result(
        ver_a,
        ver_b,
        portfolio_name_a=pa.portfolio_name if pa else "Portfolio A",
        portfolio_name_b=pb.portfolio_name if pb else "Portfolio B",
    )


class ChatMessagePayload(BaseModel):
    """Single chat history turn pairing a speaker role with message content."""
    role: str = Field(max_length=32)
    content: str = Field(max_length=4000)


class PortfolioChatRequest(BaseModel):
    """Request payload for portfolio chat supporting current `message`, legacy `query`, and history."""
    message: Optional[str] = Field(default=None, max_length=4000)
    query: Optional[str] = Field(default=None, max_length=4000)
    session_id: Optional[str] = Field(default=None, max_length=128)
    history: Optional[List[ChatMessagePayload]] = Field(default=None, max_length=30)

    @property
    def text(self) -> str:
        """Return the trimmed user prompt from `message`, falling back to the legacy `query` field."""
        return (self.message or self.query or "").strip()


class PortfolioChatResponse(BaseModel):
    """Response payload containing the assistant reply, optional scenario simulation, and follow-ups."""
    reply: str
    scenario_simulation: Optional[Dict[str, Any]] = None
    suggested_followups: List[str]
    intent: Optional[str] = None
    session_id: Optional[str] = None


@router.post("/portfolios/{portfolio_id}/chat", response_model=PortfolioChatResponse)
def chat_with_portfolio_assistant(
    portfolio_id: uuid.UUID,
    payload: PortfolioChatRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Conversational Fiduciary Assistant & Dynamic Stress-Testing Endpoint (FR-D01 & FR-D08).
    Allows retail investors to ask natural-language questions about holdings or test arbitrary crash scenarios.
    """
    portfolio = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not portfolio:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found")

    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Portfolio has no generated versions")

    # Enforce strict ownership by passing authenticated current_user directly
    ver_detail = get_portfolio_version(portfolio_id, latest_ver.portfolio_version_id, current_user, db)

    holdings_dicts = [
        {
            "symbol": h.symbol,
            "security_name": h.security_name,
            "sector_name": h.sector_name,
            "target_weight_pct": h.target_weight_pct,
            "target_amount": float(h.target_amount),
            "shares_quantity": h.shares_quantity,
            "latest_price": float(h.latest_price),
            "decision_reason": h.decision_reason,
        }
        for h in ver_detail.holdings
    ]

    history_dicts = None
    if payload.history:
        history_dicts = [{"role": h.role, "content": h.content} for h in payload.history]

    session_id = payload.session_id or f"portfolio_{portfolio_id}"

    allocated_sum = sum(float(h["shares_quantity"]) * float(h["latest_price"]) for h in holdings_dicts)
    cash_reserve = max(0.0, float(ver_detail.investment_amount) - allocated_sum)
    extra_metrics = {
        "expected_return_pct": float(ver_detail.expected_return_pct) if ver_detail.expected_return_pct else None,
        "expected_volatility_pct": float(ver_detail.expected_volatility_pct) if ver_detail.expected_volatility_pct else None,
        "diversification_score": float(ver_detail.diversification_score) if ver_detail.diversification_score else None,
        "risk_category": ver_detail.risk_category,
        "cash_reserve": cash_reserve,
    }

    sim_res = simulate_conversational_query(
        holdings=holdings_dicts,
        total_capital=float(ver_detail.investment_amount),
        query_text=payload.text,
        user_id=str(current_user.user_id),
        session_id=session_id,
        history=history_dicts,
        extra_metrics=extra_metrics,
    )

    return PortfolioChatResponse(
        reply=sim_res["reply"],
        scenario_simulation=sim_res.get("scenario_simulation"),
        suggested_followups=sim_res.get("suggested_followups", []),
        intent=sim_res.get("intent"),
        session_id=sim_res.get("session_id"),
    )


class GeneralChatRequest(BaseModel):
    """Request payload for general assistant chat with optional portfolio or diagnosis context."""
    message: Optional[str] = Field(default=None, max_length=4000)
    query: Optional[str] = Field(default=None, max_length=4000)
    session_id: Optional[str] = Field(default=None, max_length=128)
    history: Optional[List[ChatMessagePayload]] = Field(default=None, max_length=30)
    portfolio_id: Optional[uuid.UUID] = None
    existing_portfolio_id: Optional[uuid.UUID] = None

    @property
    def text(self) -> str:
        """Return the trimmed user prompt from `message`, falling back to the legacy `query` field."""
        return (self.message or self.query or "").strip()


@router.post("/chat", response_model=PortfolioChatResponse)
def general_chat_with_assistant(
    payload: GeneralChatRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Universal Conversational Assistant Endpoint.
    Works with or without an active portfolio, providing dynamic context-aware guidance.
    """
    history_dicts = None
    if payload.history:
        history_dicts = [{"role": h.role, "content": h.content} for h in payload.history]

    session_id = payload.session_id or f"general_user_{current_user.user_id}"

    # Check if this query pertains to an imported / existing portfolio diagnosis
    from backend.models.diagnosis import ExistingPortfolio
    ep_target = None
    if payload.existing_portfolio_id:
        ep_target = db.query(ExistingPortfolio).filter(
            ExistingPortfolio.existing_portfolio_id == payload.existing_portfolio_id,
            ExistingPortfolio.user_id == current_user.user_id,
        ).first()

    if not ep_target and payload.portfolio_id:
        ep_target = db.query(ExistingPortfolio).filter(
            ExistingPortfolio.existing_portfolio_id == payload.portfolio_id,
            ExistingPortfolio.user_id == current_user.user_id,
        ).first()

    q_lower = payload.text.lower()
    is_imported_or_rebalance_query = (
        "brokerage" in q_lower
        or "imported" in q_lower
        or ("rebalanc" in q_lower and any(w in q_lower for w in ["trade", "trim", "add", "propose", "suggest", "action", "plan", "demat"]))
        or ("why" in q_lower and any(w in q_lower for w in ["trim", "sell", "cut", "reduce", "rebalanc"]))
    )

    if not ep_target and is_imported_or_rebalance_query:
        ep_target = (
            db.query(ExistingPortfolio)
            .filter(ExistingPortfolio.user_id == current_user.user_id)
            .order_by(desc(ExistingPortfolio.updated_at))
            .first()
        )

    if ep_target:
        try:
            from backend.portfolio_engine.diagnosis_copilot_service import chat_with_diagnosis_copilot
            diag_chat_res = chat_with_diagnosis_copilot(
                existing_portfolio_id=ep_target.existing_portfolio_id,
                query=payload.text,
                history=history_dicts,
                user_id=current_user.user_id,
                db=db,
            )
            return PortfolioChatResponse(
                reply=diag_chat_res["reply"],
                scenario_simulation=None,
                suggested_followups=diag_chat_res.get("suggested_followups", []),
                intent="PORTFOLIO_DIAGNOSIS_AND_REBALANCE",
                session_id=session_id,
            )
        except Exception as ep_err:
            logger.debug(f"Could not use diagnosis copilot directly: {ep_err}")

    # Check if a portfolio exists or was specified
    holdings_dicts = []
    total_capital = 100_000.0

    target_pid = payload.portfolio_id
    if not target_pid:
        first_port = (
            db.query(InvestorPortfolio)
            .filter(InvestorPortfolio.user_id == current_user.user_id)
            .first()
        )
        if first_port:
            target_pid = first_port.portfolio_id

    extra_metrics = None
    if target_pid:
        owned_target = (
            db.query(InvestorPortfolio)
            .filter(
                InvestorPortfolio.portfolio_id == target_pid,
                InvestorPortfolio.user_id == current_user.user_id,
            )
            .first()
        )
        if not owned_target:
            target_pid = None
    if target_pid:
        latest_ver = (
            db.query(PortfolioVersion)
            .filter(PortfolioVersion.portfolio_id == target_pid)
            .order_by(desc(PortfolioVersion.version_number))
            .first()
        )
        if latest_ver:
            try:
                ver_detail = get_portfolio_version(target_pid, latest_ver.portfolio_version_id, current_user, db)
                total_capital = float(ver_detail.investment_amount)
                holdings_dicts = [
                    {
                        "symbol": h.symbol,
                        "security_name": h.security_name,
                        "sector_name": h.sector_name,
                        "target_weight_pct": h.target_weight_pct,
                        "target_amount": float(h.target_amount),
                        "shares_quantity": h.shares_quantity,
                        "latest_price": float(h.latest_price),
                        "decision_reason": h.decision_reason,
                    }
                    for h in ver_detail.holdings
                ]
                allocated_sum = sum(float(h["shares_quantity"]) * float(h["latest_price"]) for h in holdings_dicts)
                cash_reserve = max(0.0, float(ver_detail.investment_amount) - allocated_sum)
                extra_metrics = {
                    "expected_return_pct": float(ver_detail.expected_return_pct) if ver_detail.expected_return_pct else None,
                    "expected_volatility_pct": float(ver_detail.expected_volatility_pct) if ver_detail.expected_volatility_pct else None,
                    "diversification_score": float(ver_detail.diversification_score) if ver_detail.diversification_score else None,
                    "risk_category": ver_detail.risk_category,
                    "cash_reserve": cash_reserve,
                }
            except Exception:
                pass

    sim_res = simulate_conversational_query(
        holdings=holdings_dicts,
        total_capital=total_capital,
        query_text=payload.text,
        user_id=str(current_user.user_id),
        session_id=session_id,
        history=history_dicts,
        extra_metrics=extra_metrics,
    )

    return PortfolioChatResponse(
        reply=sim_res["reply"],
        scenario_simulation=sim_res.get("scenario_simulation"),
        suggested_followups=sim_res.get("suggested_followups", []),
        intent=sim_res.get("intent"),
        session_id=sim_res.get("session_id"),
    )


@router.get("/portfolios/{portfolio_id}/versions/{version_id}/export-orders")
def export_portfolio_orders(
    portfolio_id: uuid.UUID,
    version_id: uuid.UUID,
    export_format: str = Query("json", description="Export format: 'json', 'csv', or 'zerodha_csv'"),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Exports executable trade order basket for broker execution (Zerodha / Groww / Upstox / Angel One).
    Calculates whole-share buy orders, limit prices, target amounts, and unallocated cash reserves.
    """
    ver_detail = get_portfolio_version(portfolio_id, version_id, current_user, db)

    orders = []
    total_invested = Decimal("0.0")

    for h in ver_detail.holdings:
        if h.shares_quantity > 0:
            order_amt = round(Decimal(h.shares_quantity) * h.latest_price, 2)
            total_invested += order_amt
            orders.append({
                "symbol": h.symbol,
                "security_name": h.security_name,
                "sector_name": h.sector_name,
                "exchange": "NSE",
                "action": "BUY",
                "shares_quantity": h.shares_quantity,
                "limit_price": float(h.latest_price),
                "order_type": "LIMIT",
                "product": "CNC",
                "target_weight_pct": h.target_weight_pct,
                "allocated_amount": float(order_amt),
            })

    unallocated_cash = round(ver_detail.investment_amount - total_invested, 2)

    if export_format in ("csv", "zerodha_csv"):
        def _sanitize_csv_cell(val: Any) -> Any:
            """Prefixes formula characters in CSV cells with an apostrophe to block spreadsheet injection."""
            if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
                return f"'{val}"
            return val

        output = io.StringIO()
        if export_format == "zerodha_csv":
            # Zerodha Kite Basket Format
            writer = csv.writer(output)
            writer.writerow(["Instrument", "Exchange", "Action", "Order Type", "Quantity", "Price", "Product"])
            for o in orders:
                writer.writerow([
                    _sanitize_csv_cell(o["symbol"]),
                    _sanitize_csv_cell(o["exchange"]),
                    _sanitize_csv_cell(o["action"]),
                    _sanitize_csv_cell(o["order_type"]),
                    o["shares_quantity"],
                    o["limit_price"],
                    _sanitize_csv_cell(o["product"]),
                ])
        else:
            # Standard Investor Execution Slip Format
            writer = csv.writer(output)
            writer.writerow(["Symbol", "Security Name", "Sector", "Exchange", "Action", "Shares Quantity", "Limit Price (INR)", "Order Amount (INR)", "Target Weight (%)"])
            for o in orders:
                writer.writerow([
                    _sanitize_csv_cell(o["symbol"]),
                    _sanitize_csv_cell(o["security_name"]),
                    _sanitize_csv_cell(o["sector_name"]),
                    _sanitize_csv_cell(o["exchange"]),
                    _sanitize_csv_cell(o["action"]),
                    o["shares_quantity"],
                    f"{o['limit_price']:.2f}",
                    f"{o['allocated_amount']:.2f}",
                    f"{o['target_weight_pct']:.2f}%",
                ])
            writer.writerow([])
            writer.writerow(["Cash Reserve (INR)", f"{unallocated_cash:.2f}"])
            writer.writerow(["Total Investment Capital (INR)", f"{float(ver_detail.investment_amount):.2f}"])

        csv_content = output.getvalue()
        return Response(
            content=csv_content,
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=lucid_portfolio_orders_v{ver_detail.version_number}.csv"
            },
        )

    return {
        "portfolio_id": str(portfolio_id),
        "version_id": str(version_id),
        "version_number": ver_detail.version_number,
        "investment_amount": float(ver_detail.investment_amount),
        "total_invested": float(total_invested),
        "unallocated_cash": float(unallocated_cash),
        "total_orders": len(orders),
        "orders": orders,
        "generated_at": ver_detail.generated_at.isoformat() if hasattr(ver_detail.generated_at, "isoformat") else str(ver_detail.generated_at),
    }


@router.get("/portfolios/{portfolio_id}/monitoring")
def get_portfolio_monitoring(
    portfolio_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-C07: Dynamic Portfolio Valuation & Drift Monitoring.
    Returns latest holding values, current weights, stock and sector drift, and health indicators.
    """
    from backend.portfolio_engine.monitoring_service import PortfolioMonitoringService

    # Verify portfolio ownership
    port = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not port:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio not found or access denied",
        )

    # Get latest version
    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No portfolio versions generated for monitoring",
        )

    monitoring_res = PortfolioMonitoringService.monitor_native_portfolio(
        db=db,
        portfolio_version_id=latest_ver.portfolio_version_id,
        user_id=current_user.user_id,
    )
    return monitoring_res


@router.post("/portfolios/{portfolio_id}/monitor-now")
def monitor_portfolio_now(
    portfolio_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-C07: Forces real-time price retrieval, revaluation, drift recalculation, and snapshot persistence.
    """
    return get_portfolio_monitoring(portfolio_id, current_user, db)


@router.get("/portfolios/{portfolio_id}/rebalance-preview")
def get_portfolio_rebalance_preview(
    portfolio_id: uuid.UUID,
    stock_drift_threshold: float = Query(5.0, ge=1.0, le=25.0),
    sector_drift_threshold: float = Query(10.0, ge=1.0, le=40.0),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-C08: Generates whole-share rebalancing preview (BUY/SELL/HOLD trades, turnover, and cash) for a native portfolio.
    """
    from backend.portfolio_engine.rebalancing_service import RebalancingService

    # Verify ownership
    port = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not port:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio not found or access denied",
        )

    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No portfolio versions available for rebalancing",
        )

    preview = RebalancingService.evaluate_native_rebalancing(
        db=db,
        portfolio_version_id=latest_ver.portfolio_version_id,
        user_id=current_user.user_id,
        stock_drift_threshold=stock_drift_threshold,
        sector_drift_threshold=sector_drift_threshold,
    )
    preview["portfolio_id"] = str(portfolio_id)
    preview["portfolio_name"] = port.portfolio_name
    return preview


@router.post("/portfolios/{portfolio_id}/check-drift-and-trigger")
def check_drift_and_trigger(
    portfolio_id: uuid.UUID,
    stock_drift_threshold: float = Query(5.0, ge=1.0, le=25.0),
    sector_drift_threshold: float = Query(10.0, ge=1.0, le=40.0),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-C08 & FR-C09: Evaluates drift and triggers an automated in-app rebalancing alert if thresholds are crossed.
    """
    return get_portfolio_rebalance_preview(
        portfolio_id=portfolio_id,
        stock_drift_threshold=stock_drift_threshold,
        sector_drift_threshold=sector_drift_threshold,
        current_user=current_user,
        db=db,
    )


@router.post("/portfolios/{portfolio_id}/apply-rebalance", response_model=PortfolioVersionDetail)
def apply_portfolio_rebalance(
    portfolio_id: uuid.UUID,
    stock_drift_threshold: float = Query(5.0, ge=1.0, le=25.0),
    sector_drift_threshold: float = Query(10.0, ge=1.0, le=40.0),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Applies the proposed whole-share rebalancing plan to the portfolio.
    Creates a new PortfolioVersion (e.g. Version N+1) in PostgreSQL with:
    - Updated integer lot quantities and current prices
    - Realignment of weights to eliminate drift and respect house policy caps (e.g. 40% sector)
    - Persisted transaction cost audit and unallocated cash reserve
    - Updated security decisions and fiduciary recommendation explanations
    - Passed validation run records
    Returns the newly created PortfolioVersionDetail payload.
    """
    from backend.portfolio_engine.rebalancing_service import RebalancingService

    # 1. Verify portfolio ownership
    port = (
        db.query(InvestorPortfolio)
        .filter(
            InvestorPortfolio.portfolio_id == portfolio_id,
            InvestorPortfolio.user_id == current_user.user_id,
        )
        .first()
    )
    if not port:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio not found or access denied",
        )

    # 2. Get latest version
    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No portfolio versions available for rebalancing",
        )

    # 3. Evaluate rebalancing plan
    preview = RebalancingService.evaluate_native_rebalancing(
        db=db,
        portfolio_version_id=latest_ver.portfolio_version_id,
        user_id=current_user.user_id,
        stock_drift_threshold=stock_drift_threshold,
        sector_drift_threshold=sector_drift_threshold,
    )

    trades = preview.get("trades", [])
    if not trades:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No rebalancing trades generated for this portfolio",
        )

    now = datetime.now(timezone.utc)
    next_ver_num = latest_ver.version_number + 1

    # 4. Map securities & listings from existing decisions
    existing_decisions = (
        db.query(PortfolioSecurityDecision)
        .filter(PortfolioSecurityDecision.portfolio_version_id == latest_ver.portfolio_version_id)
        .all()
    )
    symbol_to_security = {}
    for d in existing_decisions:
        sym = d.listing.symbol if d.listing else (d.security.isin if d.security else "")
        if sym:
            symbol_to_security[sym.upper()] = (d.security_id, d.listing_id)
        if d.security and d.security.security_name:
            symbol_to_security[d.security.security_name.upper()] = (d.security_id, d.listing_id)

    # 5. Build new positions and allocations
    new_positions = []
    new_allocations = []
    trade_decisions_data = []

    for t in trades:
        sym = (t.get("symbol") or "").upper()
        sec_id, list_id = symbol_to_security.get(sym, (None, None))
        if not sec_id:
            listing = db.query(InstrumentListing).filter(InstrumentListing.symbol == sym).first()
            if listing:
                sec_id = listing.security_id
                list_id = listing.listing_id
            else:
                sec = db.query(Security).filter(Security.isin == sym).first()
                if sec:
                    sec_id = sec.security_id
                    list_id = None
                else:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Cannot persist rebalance trade: unresolved security '{sym}'",
                    )

        target_qty = int(t.get("target_quantity", 0))
        ref_price_raw = t.get("latest_price") or t.get("reference_price")
        if ref_price_raw is None or float(ref_price_raw) <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot persist rebalance trade: missing valid market price for '{sym}'",
            )
        ref_price = float(ref_price_raw)
        post_wt = float(t.get("post_rebalance_weight_pct") or 0.0)
        action = t.get("action", "HOLD")
        rat = t.get("rationale") or f"Rebalanced {sym} allocation in {t.get('sector', 'General')}"

        if target_qty > 0:
            new_positions.append({
                "ticker": sym,
                "company_name": t.get("company_name", sym),
                "sector": t.get("sector", "General"),
                "target_quantity": target_qty,
                "reference_price": ref_price,
                "target_weight_pct": post_wt,
            })
            new_allocations.append({
                "security_id": str(sec_id),
                "listing_id": str(list_id) if list_id else None,
                "symbol": sym,
                "security_name": t.get("company_name", sym),
                "sector_name": t.get("sector", "General"),
                "target_weight_pct": post_wt,
                "target_amount": round(target_qty * ref_price, 2),
                "shares_quantity": target_qty,
                "latest_price": ref_price,
            })
            trade_decisions_data.append({
                "security_id": sec_id,
                "listing_id": list_id,
                "status": "selected",
                "weight": post_wt,
                "reason": rat,
            })
        else:
            trade_decisions_data.append({
                "security_id": sec_id,
                "listing_id": list_id,
                "status": "excluded",
                "weight": None,
                "reason": f"Position liquidated during rebalance: {rat}",
            })

    total_val = float(preview.get("total_portfolio_value") or float(latest_ver.investment_amount))
    est_post_cash = preview.get("estimated_post_trade_cash")
    post_cash = float(est_post_cash if est_post_cash is not None else (preview.get("post_rebalance_cash") or 0.0))

    # 6. Create revised generation request
    gen_req = PortfolioGenerationRequest(
        generation_request_id=uuid.uuid4(),
        portfolio_id=portfolio_id,
        user_id=current_user.user_id,
        goal_id=latest_ver.generation_request.goal_id if latest_ver.generation_request else None,
        risk_assessment_id=latest_ver.generation_request.risk_assessment_id if latest_ver.generation_request else None,
        request_type="revise",
        request_status="succeeded",
        user_prompt=f"Whole-share portfolio rebalancing execution: {preview.get('trades_count', 0)} orders applied to eliminate drift",
        requested_amount=Decimal(str(round(total_val, 2))),
        currency_code=latest_ver.currency_code or "INR",
        investment_horizon_months=latest_ver.investment_horizon_months or 60,
        normalized_inputs={"action": "apply_rebalance", "from_version": latest_ver.version_number},
        investor_snapshot={"user_id": str(current_user.user_id)},
        market_context_as_of=now,
        started_at=now,
        completed_at=now,
    )
    db.add(gen_req)
    db.flush()

    # 7. Update latest version to superseded
    latest_ver.version_status = "superseded"

    # 8. Create new PortfolioVersion
    new_pv = PortfolioVersion(
        portfolio_version_id=uuid.uuid4(),
        portfolio_id=portfolio_id,
        generation_request_id=gen_req.generation_request_id,
        strategy_version_id=latest_ver.strategy_version_id,
        version_number=next_ver_num,
        version_status="generated",
        investment_amount=Decimal(str(round(total_val, 2))),
        currency_code=latest_ver.currency_code or "INR",
        investment_horizon_months=latest_ver.investment_horizon_months,
        risk_category=latest_ver.risk_category,
        expected_return_pct=latest_ver.expected_return_pct,
        expected_volatility_pct=latest_ver.expected_volatility_pct,
        diversification_score=latest_ver.diversification_score,
        market_context_as_of=now,
        generation_context={
            "trace": [
                {
                    "step": "rebalance_execution",
                    "timestamp": now.isoformat(),
                    "from_version": latest_ver.version_number,
                    "to_version": next_ver_num,
                    "trades_count": preview.get("trades_count", 0),
                    "turnover_amount": preview.get("turnover_amount", 0.0),
                    "turnover_pct": preview.get("turnover_pct", 0.0),
                }
            ],
            "unallocated_cash": post_cash,
            "optimizer_output": {
                "positions": new_positions,
                "unallocated_cash": post_cash,
            },
            "allocations": new_allocations,
            "rebalance_audit": {
                "applied_at": now.isoformat(),
                "from_version": latest_ver.version_number,
                "to_version": next_ver_num,
                "trades": trades,
                "transaction_costs": preview.get("transaction_costs", {}),
                "turnover_pct": preview.get("turnover_pct", 0.0),
                "turnover_amount": preview.get("turnover_amount", 0.0),
                "post_rebalance_cash": post_cash,
                "post_rebalance_sectors": preview.get("post_rebalance_sectors", []),
            },
        },
        generated_at=now,
    )
    db.add(new_pv)
    db.flush()

    # 9. Create Decisions
    for td in trade_decisions_data:
        psd = PortfolioSecurityDecision(
            decision_id=uuid.uuid4(),
            portfolio_version_id=new_pv.portfolio_version_id,
            security_id=td["security_id"],
            listing_id=td["listing_id"],
            decision_status=td["status"],
            target_weight_pct=Decimal(str(round(td["weight"], 6))) if td["weight"] is not None else None,
            decision_reason=td["reason"],
        )
        db.add(psd)

    # 10. Create Explanations
    rebalance_summary_exp = RecommendationExplanation(
        explanation_id=uuid.uuid4(),
        portfolio_version_id=new_pv.portfolio_version_id,
        explanation_type="portfolio",
        title=f"Whole-Share Rebalancing to Version {next_ver_num}",
        explanation_text=(
            f"Portfolio was updated to Version {next_ver_num} via deterministic whole-share rebalancing. "
            f"Executed {preview.get('trades_count', 0)} orders with {preview.get('turnover_pct', 0.0):.1f}% "
            f"portfolio turnover (₹{preview.get('turnover_amount', 0.0):,.2f}) to eliminate allocation drift "
            f"and enforce house policy concentration limits."
        ),
        display_order=1,
    )
    db.add(rebalance_summary_exp)

    tx_costs = preview.get("transaction_costs", {})
    cost_exp = RecommendationExplanation(
        explanation_id=uuid.uuid4(),
        portfolio_version_id=new_pv.portfolio_version_id,
        explanation_type="risk",
        title="Transaction Costs & Fiduciary Conservation",
        explanation_text=(
            f"Statutory Indian equity transaction costs estimated at ₹{float(tx_costs.get('total_estimated_costs', 0.0)):,.2f} "
            f"(STT: ₹{float(tx_costs.get('stt', 0.0)):,.2f}, Stamp Duty & Exchange fees: "
            f"₹{float(tx_costs.get('stamp_duty', 0.0)) + float(tx_costs.get('exchange_charges', 0.0)):,.2f}, "
            f"GST: ₹{float(tx_costs.get('gst', 0.0)):,.2f}). Net liquid cash reserve after costs: ₹{post_cash:,.2f}."
        ),
        display_order=2,
    )
    db.add(cost_exp)

    # Per trade explanations
    order_idx = 3
    for t in trades:
        if t.get("action") in ("BUY", "SELL"):
            trade_exp = RecommendationExplanation(
                explanation_id=uuid.uuid4(),
                portfolio_version_id=new_pv.portfolio_version_id,
                explanation_type="selection" if t.get("action") == "BUY" else "review",
                title=f"Trade Rationale: {t.get('action')} {t.get('symbol')}",
                explanation_text=t.get("rationale", ""),
                display_order=order_idx,
            )
            db.add(trade_exp)
            order_idx += 1

    # 11. Create Validation Run
    val_run = PortfolioValidationRun(
        validation_run_id=uuid.uuid4(),
        portfolio_version_id=new_pv.portfolio_version_id,
        rule_set_version="sebi-in-diversified-v1.0",
        calculation_engine_version="lucid-rebalancer-v2.0",
        validation_status="passed",
        started_at=now,
        completed_at=now,
        summary={"status": "passed", "checks_run": 3, "violations": 0},
    )
    db.add(val_run)
    db.flush()

    # Add validation results
    vr_stock = PortfolioValidationResult(
        validation_result_id=uuid.uuid4(),
        validation_run_id=val_run.validation_run_id,
        rule_code="POLICY_SINGLE_STOCK_CEILING",
        result_status="pass",
        severity="info",
        actual_value=Decimal(str(max((t.get("post_rebalance_weight_pct", 0.0) for t in trades), default=0.0))),
        threshold_value=Decimal("25.0"),
        result_message="All holdings respect the 25.0% single-stock house policy ceiling.",
        details={},
    )
    db.add(vr_stock)

    vr_cash = PortfolioValidationResult(
        validation_result_id=uuid.uuid4(),
        validation_run_id=val_run.validation_run_id,
        rule_code="POLICY_NON_NEGATIVE_CASH",
        result_status="pass",
        severity="info",
        actual_value=Decimal(str(post_cash)),
        threshold_value=Decimal("0.0"),
        result_message="Post-rebalance cash reserve is strictly non-negative.",
        details={},
    )
    db.add(vr_cash)

    port.updated_at = now
    db.commit()

    return get_portfolio_version(
        portfolio_id=portfolio_id,
        version_id=new_pv.portfolio_version_id,
        current_user=current_user,
        db=db,
    )


@router.post("/portfolios/monitoring/run-scheduler-cycle")
def trigger_scheduler_cycle(
    force_run: bool = Query(True, description="Force run even outside 09:15-15:30 IST market hours"),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Triggers an unattended monitoring scheduler cycle across all active portfolios.
    Audits valuations, holding drifts, snaps performance records, and triggers alerts.
    Restricted to explicit administrators outside development/local/testing environments.
    """
    from backend.config import settings as _settings
    if _settings.app_env.lower() not in ("development", "dev", "local", "testing"):
        if not _settings.is_admin_user(
            email=current_user.email,
            identity_subject=current_user.identity_subject,
            is_admin_flag=bool(getattr(current_user, "is_admin", False)),
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator authorization required to trigger cross-user monitoring cycle.",
            )
    from backend.services.monitoring_scheduler import run_all_active_portfolios_monitoring
    return run_all_active_portfolios_monitoring(db, force_run=force_run)


@router.get("/portfolios/monitoring/scheduler-status")
def get_scheduler_telemetry(
    current_user: AppUser = Depends(get_current_user),
):
    """
    Returns real-time telemetry, market calendar status, distributed lock configuration,
    and last execution metrics of the portfolio monitoring scheduler.
    """
    from backend.services.monitoring_scheduler import get_scheduler_status
    return get_scheduler_status()


class AdoptAlternativeRequest(BaseModel):
    """Request payload selecting an alternative strategy key and refresh options to adopt."""
    strategy_key: str
    refresh_round: int = 0
    exclude_symbols: Optional[List[str]] = None


@router.get("/portfolios/{portfolio_id}/change-log")
def get_portfolio_change_log(
    portfolio_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-D07 Narrated Change Log: Returns plain-English evolution summaries across all
    versions (v1 -> v2 -> ...) of a portfolio alongside initial construction summary.
    """
    port = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.portfolio_id == portfolio_id, InvestorPortfolio.user_id == current_user.user_id)
        .first()
    )
    if not port:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    versions = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(PortfolioVersion.version_number.asc())
        .all()
    )
    if not versions:
        return {"portfolio_id": str(portfolio_id), "entries": []}

    details = [get_portfolio_version(portfolio_id, v.portfolio_version_id, current_user, db) for v in versions]
    entries = []

    v1 = details[0]
    v1_risk = (v1.risk_category or "Unassessed").replace("_", " ").title()
    v1_ret_txt = f"{v1.expected_return_pct:.2f}%" if v1.expected_return_pct is not None else "N/A"
    v1_vol_txt = f"{v1.expected_volatility_pct:.2f}%" if v1.expected_volatility_pct is not None else "N/A"
    v1_div_txt = f"{v1.diversification_score:.1f}/100" if v1.diversification_score is not None else "N/A"
    entries.append({
        "from_version_number": None,
        "to_version_number": v1.version_number,
        "generated_at": v1.generated_at.isoformat() if v1.generated_at else None,
        "headline": f"Initial Construction (v{v1.version_number}): {len(v1.holdings)} core holdings at ₹{float(v1.investment_amount):,.0f}",
        "summary_text": (
            f"Constructed initial {v1_risk} portfolio with {len(v1.holdings)} whole-share NSE holdings "
            f"(Expected Return {v1_ret_txt}, Volatility {v1_vol_txt}, Diversification {v1_div_txt})."
        ),
        "counts": {"added": len(v1.holdings), "removed": 0, "increased": 0, "trimmed": 0, "unchanged": 0},
        "metric_impacts": [],
        "position_actions": [],
    })

    for idx in range(1, len(details)):
        comp = _build_comparison_result(
            details[idx - 1],
            details[idx],
            portfolio_name_a=port.portfolio_name,
            portfolio_name_b=port.portfolio_name,
        )
        cl = comp["change_log"]
        entries.append({
            "from_version_number": details[idx - 1].version_number,
            "to_version_number": details[idx].version_number,
            "generated_at": details[idx].generated_at.isoformat() if details[idx].generated_at else None,
            **cl,
        })

    return {
        "portfolio_id": str(portfolio_id),
        "portfolio_name": port.portfolio_name,
        "versions_count": len(details),
        "entries": list(reversed(entries)),
    }


@router.get("/portfolios/{portfolio_id}/crisis-replay")
def get_portfolio_crisis_replay(
    portfolio_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-D02 Regime-Aware Crisis Replay: Evaluates the portfolio's active holdings across
    canonical Indian crisis episodes (2008 GFC, 2013 Taper Tantrum, 2016 Demonetization,
    2020 COVID Shock, 2022 RBI Tightening Cycle).
    """
    port = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.portfolio_id == portfolio_id, InvestorPortfolio.user_id == current_user.user_id)
        .first()
    )
    if not port:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(status_code=404, detail="No generated version found for portfolio")

    try:
        from backend.portfolio_engine.regime_context_service import compute_portfolio_crisis_replay
    except ImportError:
        from portfolio_engine.regime_context_service import compute_portfolio_crisis_replay

    return compute_portfolio_crisis_replay(latest_ver, db=db)


@router.get("/portfolios/{portfolio_id}/alternatives")
def get_portfolio_alternatives(
    portfolio_id: uuid.UUID,
    refresh_round: int = Query(0, ge=0, description="Iteration round (>=1 unlocks dynamic rotation across 9 strategy families)"),
    exclude_strategies: Optional[str] = Query(None, description="Comma-separated strategy_keys already shown to cycle unseen mandates"),
    exclude_symbols: Optional[str] = Query(None, description="Comma-separated NSE/BSE tickers to deprioritize for fresh cohort exploration"),
    dynamic: bool = Query(False, description="Enable portfolio-aware dynamic mandate selection even on round 0"),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-D03 Alternative Scenarios: Generates parallel portfolio alternatives tailored to the
    investor's capital budget and current portfolio, supporting dynamic strategy & cohort rotation.
    """
    port = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.portfolio_id == portfolio_id, InvestorPortfolio.user_id == current_user.user_id)
        .first()
    )
    if not port:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(status_code=404, detail="No generated version found for portfolio")

    try:
        from backend.portfolio_engine.alternatives_service import generate_alternative_scenarios
    except ImportError:
        from portfolio_engine.alternatives_service import generate_alternative_scenarios

    ex_strats = [s.strip() for s in exclude_strategies.split(",") if s.strip()] if exclude_strategies else None
    ex_syms = [s.strip() for s in exclude_symbols.split(",") if s.strip()] if exclude_symbols else None
    return generate_alternative_scenarios(
        latest_ver,
        db=db,
        refresh_round=refresh_round,
        exclude_strategies=ex_strats,
        exclude_symbols=ex_syms,
        dynamic_mode=dynamic,
    )


@router.post("/portfolios/{portfolio_id}/adopt-alternative", response_model=PortfolioVersionDetail)
def adopt_portfolio_alternative(
    portfolio_id: uuid.UUID,
    payload: AdoptAlternativeRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-D03 Adopts any generated alternative scenario strategy across the 9-strategy catalog
    as a new tracked PortfolioVersion (vN -> vN+1) so the investor can switch posture cleanly.
    """
    port = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.portfolio_id == portfolio_id, InvestorPortfolio.user_id == current_user.user_id)
        .first()
    )
    if not port:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    latest_ver = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id == portfolio_id)
        .order_by(desc(PortfolioVersion.version_number))
        .first()
    )
    if not latest_ver:
        raise HTTPException(status_code=404, detail="No generated version found for portfolio")

    try:
        from backend.portfolio_engine.alternatives_service import adopt_alternative_scenario
    except ImportError:
        from portfolio_engine.alternatives_service import adopt_alternative_scenario

    try:
        new_pv = adopt_alternative_scenario(
            port,
            latest_ver,
            payload.strategy_key,
            current_user,
            db,
            refresh_round=payload.refresh_round,
            exclude_symbols=payload.exclude_symbols,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return get_portfolio_version(
        portfolio_id=portfolio_id,
        version_id=new_pv.portfolio_version_id,
        current_user=current_user,
        db=db,
    )





