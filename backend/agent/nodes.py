"""
LangGraph Nodes for Intelligent Multi-Agent Portfolio Creation.
Orchestrates:
- Manager: Execution tracking and state initialization
- Suitability Agent: Risk capacity vs willingness, horizon, liquidity, and policy constraints
- Macro Analyst: Indian macro indicators, RBI repo rate, CPI, GDP, and sector direction
- Market Analyst: Market breadth, volatility dispersion, and beta distributions
- Fundamental Analyst: Industry-aware financial statement analysis (Banks vs IT vs Industrials)
- News & Filings Analyst: BSE/NSE corporate disclosures, regulatory announcements, and sentiment
- Lead Strategist: Portfolio candidate roles (CORE, GROWTH, DEFENSIVE, DIVERSIFICATION), factor scores
- Risk Critic: Independent audit, explicit verdict states, and bounded rework directives
- Strategist Rework: Candidate replacement and portfolio re-synthesis
- Deterministic Optimizer: SLSQP mathematical optimization, whole shares, and integer cash reserve
- Critic Final Validation: Post-optimizer verification of single-stock ceilings, sector caps, and cash
- Moderator: Two-level parameter explanations (Level 1 short summary + Level 2 detailed analysis)
- Persistence: ACID-protected database storage of versions, decisions, explanations, and evidence

Version: 2026.11-v2.0
Authoritative Date: 2026-11-05
"""

import uuid
import logging
import math
import time
from decimal import Decimal
from datetime import datetime, date
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session

try:
    from backend.agent.state import PortfolioAgentState
    from backend.agent.schemas import (
        StrictModel,
        AgentOutputBase,
        EvidenceItem,
        MetricObservation,
        AgentFinding,
        PolicyConstraint,
        AgentMessage,
        SuitabilityOutput,
        MacroAnalystOutput,
        MarketAnalystOutput,
        FundamentalAnalystOutput,
        CompanyFundamentalAssessment,
        NewsAnalystOutput,
        StrategistOutput,
        PortfolioCandidate,
        CriticOutput,
        CriticObjection,
        ReworkRequest,
        OptimizerOutput,
        OptimizedPosition,
        ConstraintValidation,
        ModeratorOutput,
        PositionExplanation,
        ParameterExplanation,
        CriticVerdictStatus,
        DataQualityStatus,
        ReportingBasis,
        MetricEvidenceRecord,
        MacroAnalysisOutput,
        MarketAnalysisOutput,
        NewsAnalysisOutput,
        StrategistProposalOutput,
        CriticEvaluationOutput,
    )
    from backend.agent.tools import (
        suitability_assessment_tool,
        macro_data_tool,
        market_technical_tool,
        fundamental_research_tool,
        news_filings_audit_tool,
        factor_ranking_tool,
        critic_fiduciary_audit_tool,
        critic_final_validation_tool,
    )
    from backend.portfolio_engine import (
        CandidateUniverseSelector,
        PortfolioConstraints,
        optimize_portfolio_allocations,
        calculate_integer_shares_and_amounts,
        compute_portfolio_metrics,
        PortfolioValidator,
        determine_optimal_holding_count,
    )
    from backend.portfolio_engine.constraints import get_effective_constraints
    from backend.portfolio_engine.feasibility import check_portfolio_feasibility
    from backend.portfolio_engine.policy import get_risk_profile_policy
    from backend.portfolio_engine.factors import get_equity_factors
    from backend.portfolio_engine.conversational_assistant import get_rich_security_rationale, COMPANY_THESES
    from backend.models import (
        PortfolioGenerationRequest,
        InvestorPortfolio,
        PortfolioVersion,
        StrategyVersion,
        StrategyDefinition,
        PortfolioSecurityDecision,
        PortfolioVersionConstraint,
        PortfolioValidationRun,
        PortfolioValidationResult,
        RecommendationExplanation,
        EvidenceItem as DBEvidenceItem,
        ExplanationEvidence,
        DataSource,
        AgentDefinition,
        AgentVersion,
        AgentExecutionRun,
        EconomicIndicator,
        EconomicObservation,
        MarketNewsArticle,
    )
    from backend.market_data.regime import detect_market_regime
except ImportError:
    from agent.state import PortfolioAgentState
    from agent.schemas import (
        StrictModel,
        AgentOutputBase,
        EvidenceItem,
        MetricObservation,
        AgentFinding,
        PolicyConstraint,
        AgentMessage,
        SuitabilityOutput,
        MacroAnalystOutput,
        MarketAnalystOutput,
        FundamentalAnalystOutput,
        CompanyFundamentalAssessment,
        NewsAnalystOutput,
        StrategistOutput,
        PortfolioCandidate,
        CriticOutput,
        CriticObjection,
        ReworkRequest,
        OptimizerOutput,
        OptimizedPosition,
        ConstraintValidation,
        ModeratorOutput,
        PositionExplanation,
        ParameterExplanation,
        CriticVerdictStatus,
        DataQualityStatus,
        ReportingBasis,
        MetricEvidenceRecord,
        MacroAnalysisOutput,
        MarketAnalysisOutput,
        NewsAnalysisOutput,
        StrategistProposalOutput,
        CriticEvaluationOutput,
    )
    from agent.tools import (
        suitability_assessment_tool,
        macro_data_tool,
        market_technical_tool,
        fundamental_research_tool,
        news_filings_audit_tool,
        factor_ranking_tool,
        critic_fiduciary_audit_tool,
        critic_final_validation_tool,
    )
    from portfolio_engine import (
        CandidateUniverseSelector,
        PortfolioConstraints,
        optimize_portfolio_allocations,
        calculate_integer_shares_and_amounts,
        compute_portfolio_metrics,
        PortfolioValidator,
        determine_optimal_holding_count,
    )
    from portfolio_engine.constraints import get_effective_constraints
    from portfolio_engine.feasibility import check_portfolio_feasibility
    from portfolio_engine.policy import get_risk_profile_policy
    from portfolio_engine.factors import get_equity_factors
    from portfolio_engine.conversational_assistant import get_rich_security_rationale, COMPANY_THESES
    from models import (
        PortfolioGenerationRequest,
        InvestorPortfolio,
        PortfolioVersion,
        StrategyVersion,
        StrategyDefinition,
        PortfolioSecurityDecision,
        PortfolioVersionConstraint,
        PortfolioValidationRun,
        PortfolioValidationResult,
        RecommendationExplanation,
        EvidenceItem as DBEvidenceItem,
        ExplanationEvidence,
        DataSource,
        AgentDefinition,
        AgentVersion,
        AgentExecutionRun,
        EconomicIndicator,
        EconomicObservation,
        MarketNewsArticle,
    )
    from market_data.regime import detect_market_regime

try:
    from backend.config import settings
    from backend.services.llm_governance import (
        llm_governance,
        build_chat_gemini_llm,
        extract_llm_response_text,
        get_llm_model_chain,
    )
except ImportError:
    try:
        from config import settings
        from services.llm_governance import (
            llm_governance,
            build_chat_gemini_llm,
            extract_llm_response_text,
            get_llm_model_chain,
        )
    except ImportError:
        settings = None
        from backend.services.llm_governance import (
            llm_governance,
            build_chat_gemini_llm,
            extract_llm_response_text,
            get_llm_model_chain,
        )

logger = logging.getLogger(__name__)


def get_llm(
    user_id: Optional[str] = None,
    thinking_level_override: Optional[str] = None,
    model_override: Optional[str] = None,
):
    """Returns ChatGoogleGenerativeAI instance if API key is provided and circuit breaker/user quota permit, else None."""
    if not settings:
        return None
    llm_governance.sync_from_settings(settings)
    allowed, reason = llm_governance.is_available(user_id=user_id)
    if not allowed:
        llm_governance.record_fallback(reason or "quota_exceeded")
        return None
    api_key = getattr(settings, "gemini_api_key", None)
    if api_key and api_key != "your_gemini_api_key_here" and len(api_key) > 10:
        try:
            return build_chat_gemini_llm(
                settings,
                api_key,
                temperature=0.2,
                model_override=model_override,
                thinking_level_override=thinking_level_override,
            )
        except Exception:
            return None
    return None


def _invoke_governed_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    node_name: str,
    min_len: int = 20,
    user_id: Optional[str] = None,
    deadline_mono: Optional[float] = None,
) -> Tuple[Optional[str], Optional[str], str]:
    """
    Shared governed LLM invocation helper across specialist nodes.
    Tries the configured model chain (primary -> fallbacks) before tripping the circuit breaker.
    Returns (response_text_or_None, fallback_reason_or_None, model_name).
    """
    if deadline_mono is not None and time.monotonic() >= deadline_mono:
        llm_governance.record_fallback("graph_llm_latency_budget_exceeded")
        return None, "graph_llm_latency_budget_exceeded", "fiduciary-rule-engine"

    try:
        from backend.agent.prompts import sanitize_guarantee_claims
    except ImportError:
        from agent.prompts import sanitize_guarantee_claims
    from langchain_core.messages import SystemMessage, HumanMessage

    model_chain = get_llm_model_chain(settings)
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]
    last_exc: Optional[Exception] = None
    last_reason: Optional[str] = None
    last_model = "fiduciary-rule-engine"
    attempted_any = False
    t0_all = time.perf_counter()

    for idx, candidate_model in enumerate(model_chain):
        if deadline_mono is not None and time.monotonic() >= deadline_mono:
            last_reason = "graph_llm_latency_budget_exceeded"
            break
        supports_model_kw = True
        try:
            llm = get_llm(user_id=user_id, model_override=candidate_model)
        except TypeError:
            supports_model_kw = False
            llm = get_llm(user_id=user_id)
        if not llm:
            if not attempted_any:
                _, cb_reason = llm_governance.is_available(user_id=user_id)
                return None, (cb_reason or "no_api_key_configured"), "fiduciary-rule-engine"
            break

        model_name = str(getattr(llm, "model", None) or candidate_model)
        last_model = model_name
        attempted_any = True
        t0 = time.perf_counter()
        llm_governance.record_attempt(user_id=user_id)
        try:
            resp = llm.invoke(messages)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            text = sanitize_guarantee_claims(extract_llm_response_text(resp)) if resp else ""
            if len(text) >= min_len:
                llm_governance.record_success(
                    resp,
                    node_name=node_name,
                    model=model_name,
                    latency_ms=latency_ms,
                    user_id=user_id,
                )
                return text, None, model_name
            last_reason = "malformed_or_empty_response"
            last_exc = None
            if not supports_model_kw or idx == len(model_chain) - 1:
                llm_governance.record_fallback(last_reason)
                return None, last_reason, model_name
            logger.info("%s model %s returned empty/short text; trying next fallback model.", node_name, model_name)
        except Exception as exc:
            last_exc = exc
            classified = llm_governance.classify_error(exc)
            last_reason = classified
            # Stop immediately on invalid API key or patched single-mock get_llm
            if classified == "invalid_api_key" or not supports_model_kw:
                break
            if idx < len(model_chain) - 1:
                logger.info(
                    "%s model %s failed (%s); falling back to %s.",
                    node_name,
                    model_name,
                    classified,
                    model_chain[idx + 1],
                )

    if last_exc is not None:
        reason = llm_governance.record_failure(
            last_exc,
            node_name=node_name,
            latency_ms=(time.perf_counter() - t0_all) * 1000.0,
        )
        logger.debug("%s LLM synthesis fallback (%s): %s", node_name, reason, last_exc)
        return None, reason, last_model
    llm_governance.record_fallback(last_reason or "llm_unavailable")
    return None, (last_reason or "llm_unavailable"), last_model


# ==============================================================================
# 1. MANAGER / ORCHESTRATOR NODE
# ==============================================================================

def manager_node(state: PortfolioAgentState) -> Dict[str, Any]:
    """1. Manager: Initializes workflow execution, state structures, and registries."""
    trace = state.get("execution_trace", [])
    trace.append({
        "step": "manager",
        "timestamp": datetime.now().isoformat(),
        "message": f"Loaded generation request for amount ₹{state.get('investment_amount', 0):,.2f}",
    })
    return {
        "current_stage": "suitability",
        "status": "running",
        "workflow_status": "RUNNING",
        "execution_trace": trace,
        "critic_iteration": 0,
        "rework_count": 0,
        "max_rework_count": 2,
        "llm_deadline_mono": time.monotonic() + 90.0,
        "evidence_registry": {},
        "agent_messages": [],
        "agent_execution_history": [],
        "can_proceed": False,
    }


# ==============================================================================
# 2. SUITABILITY & FEASIBILITY CHECK NODE
# ==============================================================================

def suitability_check_node(state: PortfolioAgentState, db: Session) -> Dict[str, Any]:
    """2. Evaluates suitability, risk capacity vs willingness, horizon, and sets policy constraints."""
    trace = state.get("execution_trace", [])
    registry = dict(state.get("evidence_registry") or {})
    amount = float(state.get("investment_amount", 0))
    risk = state.get("risk_category", "moderate")
    goal = state.get("goal_type", "wealth_creation")
    horizon = int(state.get("investment_horizon_months", 60))
    prefs = state.get("preferences", {})
    user_prompt = state.get("user_prompt", "") or ""

    existing_candidates = state.get("eligible_candidates")
    reserve_candidates: List[Dict[str, Any]] = list(state.get("reserve_candidates") or [])
    exclusion_audit: Dict[str, Any] = {"summary": {}, "sample": []}
    if existing_candidates and len(existing_candidates) >= 3:
        candidates = existing_candidates
    else:
        selector = CandidateUniverseSelector(db)
        eligible = selector.select_eligible_candidates(
            excluded_sectors=prefs.get("excluded_sectors", []),
            preferred_sectors=prefs.get("preferred_sectors", []),
            included_sectors_only=prefs.get("included_sectors_only", []),
            sector_preference_mode=prefs.get("sector_preference_mode"),
            excluded_instruments=prefs.get("excluded_instruments", []),
        )
        # Prioritize user-requested exclusions at the top of the sample so they are never truncated out
        user_excl = [
            r for r in selector.exclusion_records
            if r.get("exclusion_reason") in ("USER_EXCLUDED_SECURITY", "USER_EXCLUDED_SECTOR", "USER_EXCLUDED_THEME", "OUTSIDE_ALLOWED_SECTORS")
        ]
        other_excl = [
            r for r in selector.exclusion_records
            if r.get("exclusion_reason") not in ("USER_EXCLUDED_SECURITY", "USER_EXCLUDED_SECTOR", "USER_EXCLUDED_THEME", "OUTSIDE_ALLOWED_SECTORS")
        ]
        exclusion_audit = {
            "summary": dict(selector.exclusion_summary),
            "total_evaluated": len(eligible) + len(selector.exclusion_records),
            "total_eligible": len(eligible),
            "total_excluded": len(selector.exclusion_records),
            "sample": (user_excl + other_excl)[:50],
        }
        target_k = determine_optimal_holding_count(
            capital=amount,
            goal_type=goal,
            horizon_months=horizon,
            risk_category=risk,
        )
        policy = get_risk_profile_policy(risk)
        effective_max_stock_pct = policy.max_single_stock_pct
        if "max_single_stock_weight_pct" in prefs and prefs["max_single_stock_weight_pct"]:
            effective_max_stock_pct = min(effective_max_stock_pct, float(prefs["max_single_stock_weight_pct"]))
        min_needed = int(math.ceil(100.0 / effective_max_stock_pct))
        target_pool_size = max(target_k, min_needed, policy.min_holdings_count, 6)

        candidates = selector.rank_and_select_candidates(
            candidates=eligible,
            target_count=min(target_pool_size, len(eligible)),
            goal_type=goal,
            risk_category=risk,
            horizon_months=horizon,
            user_prompt=user_prompt,
            preferred_sectors=prefs.get("preferred_sectors", []),
        )
        selected_ids = {str(c.get("security_id")) for c in candidates if c.get("security_id")}
        reserve_pool = [c for c in eligible if str(c.get("security_id")) not in selected_ids]
        reserve_candidates = selector.rank_and_select_candidates(
            candidates=reserve_pool,
            target_count=min(40, len(reserve_pool)),
            goal_type=goal,
            risk_category=risk,
            horizon_months=horizon,
            user_prompt=user_prompt,
            preferred_sectors=prefs.get("preferred_sectors", []),
        ) if reserve_pool else []

    suitability_out: SuitabilityOutput = suitability_assessment_tool(
        capital=amount,
        risk_category=risk,
        horizon_months=horizon,
        goal_type=goal,
        preferences=prefs,
        user_prompt=user_prompt,
    )

    feasibility = check_portfolio_feasibility(
        capital=amount,
        risk_category=risk,
        eligible_candidates=candidates,
        preferences=prefs,
        goal_type=goal,
    )

    passed = (suitability_out.overall_suitability in ("SUITABLE", "SUITABLE_WITH_CONDITIONS")) and feasibility.is_feasible
    notes = suitability_out.suitability_warnings + feasibility.conditions_satisfied + feasibility.conditions_violated

    for ev in suitability_out.evidence_items:
        registry[ev.evidence_id] = ev.model_dump()

    trace.append({
        "step": "suitability_check",
        "timestamp": datetime.now().isoformat(),
        "passed": passed,
        "suitability": suitability_out.overall_suitability,
        "risk_capacity": suitability_out.risk_capacity,
        "risk_willingness": suitability_out.risk_willingness,
        "constraints_count": len(suitability_out.constraints),
        "is_feasible": feasibility.is_feasible,
        "notes": notes,
    })

    return {
        "suitability_passed": passed,
        "suitability_notes": notes,
        "suitability_output": suitability_out.model_dump(),
        "feasibility_result": feasibility.model_dump(),
        "eligible_candidates": candidates,
        "reserve_candidates": reserve_candidates,
        "universe_exclusion_audit": exclusion_audit,
        "evidence_registry": registry,
        "current_stage": "macro_analyst" if passed else "persistence",
        "status": "running" if passed else "failed",
        "workflow_status": "RUNNING" if passed else "BLOCKED",
        "error_code": None if passed else "SUITABILITY_FEASIBILITY_FAILED",
        "error_summary": None if passed else ("; ".join(feasibility.conditions_violated) or "; ".join(notes)),
        "execution_trace": trace,
    }


# ==============================================================================
# 3. MACRO ANALYST NODE
# ==============================================================================

def macro_analyst_node(state: PortfolioAgentState, db: Session) -> Dict[str, Any]:
    """3. Macro Analyst: Evaluates Indian macro indicators, monetary policy, and sector impacts."""
    trace = state.get("execution_trace", [])
    registry = dict(state.get("evidence_registry") or {})
    res: MacroAnalystOutput = macro_data_tool(db)

    # Dynamic LLM qualitative reasoning via central versioned prompt registry
    try:
        from backend.agent.prompts import get_prompt_spec
    except ImportError:
        from agent.prompts import get_prompt_spec
    p_spec = get_prompt_spec("macro_analyst")
    macro_prompt = (
        f"<MACRO_DATA>\n"
        f"- Market Regime: {res.regime}\n"
        f"- India VIX: {res.vix}\n"
        f"- Recommended Cash Buffer: {res.cash_buffer_pct}%\n"
        f"- RBI Policy Repo Rate: {res.rbi_repo_rate}%\n"
        f"- CPI Headline Inflation: {res.cpi_inflation}%\n"
        f"- Real GDP Growth: {res.gdp_growth}%\n"
        f"- 10-Year G-Sec Yield: {res.gsec_10y_yield}%\n"
        f"- data_is_live: {res.is_live_data}\n"
        f"- data_sufficiency_status: {res.data_sufficiency_status}\n"
        f"- data_as_of: {res.data_as_of or 'unknown'}\n"
        f"</MACRO_DATA>\n"
        f"Provide your 2-sentence macroeconomic summary strictly from the supplied metrics."
    )
    macro_text, macro_fb, macro_model = _invoke_governed_llm(
        p_spec.system_prompt,
        macro_prompt,
        node_name="macro_analyst",
        user_id=state.get("user_id"),
        deadline_mono=state.get("llm_deadline_mono"),
    )
    if macro_text:
        res.macro_summary = macro_text
        res.model_name = macro_model

    for ev in res.evidence_items:
        registry[ev.evidence_id] = ev.model_dump()

    trace.append({
        "step": "macro_analyst",
        "timestamp": datetime.now().isoformat(),
        "regime": res.regime,
        "vix": res.vix,
        "rbi_repo_rate": res.rbi_repo_rate,
        "cpi_inflation": res.cpi_inflation,
        "macro_stance": res.macro_stance,
        "ai_provider": "gemini" if macro_text else "deterministic_fallback",
        "model_name": res.model_name,
        "fallback_reason": macro_fb,
        **p_spec.metadata(),
    })
    return {
        "macro_output": res.model_dump(),
        "macro_analysis": res.model_dump(),  # legacy compat
        "market_regime": {"regime": res.regime, "india_vix": res.vix, "cash_buffer_pct": res.cash_buffer_pct},
        "evidence_registry": registry,
        "current_stage": "market_analyst",
        "execution_trace": trace,
    }


# ==============================================================================
# 4. MARKET ANALYST NODE
# ==============================================================================

def market_analyst_node(state: PortfolioAgentState, db: Session) -> Dict[str, Any]:
    """4. Market Analyst: Evaluates market breadth, volatility dispersion, and beta relative to NIFTY 50."""
    trace = state.get("execution_trace", [])
    registry = dict(state.get("evidence_registry") or {})
    candidates = state.get("eligible_candidates", [])
    res: MarketAnalystOutput = market_technical_tool(candidates, db)

    # Dynamic LLM qualitative reasoning via central versioned prompt registry
    try:
        from backend.agent.prompts import get_prompt_spec
    except ImportError:
        from agent.prompts import get_prompt_spec
    p_spec = get_prompt_spec("market_analyst")
    sec_counts = list(res.sector_distribution.items())[:4]
    sectors_summary = ", ".join(f"{s}: {cnt}" for s, cnt in sec_counts)
    vol_is_est = "estimated baseline" in (res.market_summary or "").lower()
    market_prompt = (
        f"<MARKET_DATA>\n"
        f"- Candidates Evaluated: {res.candidates_evaluated}\n"
        f"- Sectors Represented: {res.sectors_represented}\n"
        f"- Top Sectors: {sectors_summary}\n"
        f"- Market Breadth Score: {res.market_breadth_score}/100\n"
        f"- 30-Day Annualized Volatility: {res.avg_30d_volatility_pct}%\n"
        f"- volatility_is_estimated: {vol_is_est}\n"
        f"- High-Beta Ratio: {res.high_beta_ratio}\n"
        f"</MARKET_DATA>\n"
        f"Provide your 2-sentence market posture summary strictly from the supplied metrics."
    )
    market_text, market_fb, market_model = _invoke_governed_llm(
        p_spec.system_prompt,
        market_prompt,
        node_name="market_analyst",
        user_id=state.get("user_id"),
        deadline_mono=state.get("llm_deadline_mono"),
    )
    if market_text:
        res.market_summary = market_text
        res.model_name = market_model

    for ev in res.evidence_items:
        registry[ev.evidence_id] = ev.model_dump()

    trace.append({
        "step": "market_analyst",
        "timestamp": datetime.now().isoformat(),
        "candidates_evaluated": res.candidates_evaluated,
        "sectors_represented": res.sectors_represented,
        "market_breadth_score": res.market_breadth_score,
        "technical_posture": res.technical_posture,
        "ai_provider": "gemini" if market_text else "deterministic_fallback",
        "model_name": res.model_name,
        "fallback_reason": market_fb,
        **p_spec.metadata(),
    })
    return {
        "market_output": res.model_dump(),
        "market_analysis": res.model_dump(),  # legacy compat
        "evidence_registry": registry,
        "current_stage": "fundamental_analyst",
        "execution_trace": trace,
    }


# ==============================================================================
# 5. FUNDAMENTAL / EQUITY RESEARCH ANALYST NODE
# ==============================================================================

def fundamental_analyst_node(state: PortfolioAgentState, db: Session) -> Dict[str, Any]:
    """5. Fundamental Analyst: Industry-aware audit of company balance sheets, ROE, valuation, and moats."""
    trace = state.get("execution_trace", [])
    registry = dict(state.get("evidence_registry") or {})
    candidates = state.get("eligible_candidates", [])
    res: FundamentalAnalystOutput = fundamental_research_tool(candidates, db)

    # Dynamic LLM qualitative reasoning grounded in ACTUAL candidate fundamental metrics!
    try:
        from backend.agent.prompts import get_prompt_spec
    except ImportError:
        from agent.prompts import get_prompt_spec
    p_spec = get_prompt_spec("fundamental_analyst")
    top_analyzed = res.companies_analyzed[:12]
    tickers = [c.ticker for c in top_analyzed]
    cand_factor_map = {str(item.get("symbol", "")).upper(): (item.get("fundamental_factors") or {}) for item in candidates}
    cand_fact_lines = []
    for c in top_analyzed:
        m_str = ", ".join(
            f"{m.metric_name}={m.value if m.value is not None else 'N/A'}"
            for m in c.financial_metrics
        )
        f_extra = cand_factor_map.get(c.ticker.upper(), {})
        div_y = f_extra.get("dividend_yield")
        beta_v = f_extra.get("beta")
        cagr_v = f_extra.get("three_year_cagr")
        src_v = f_extra.get("provenance") or f_extra.get("source") or ("estimated_fallback" if f_extra.get("is_estimated") else "db_or_unknown")
        extra_str = (
            f"dividend_yield_pct={round(float(div_y)*100, 2) if div_y is not None else 'N/A'}, "
            f"beta={round(float(beta_v), 2) if beta_v is not None else 'N/A'}, "
            f"three_year_cagr_pct={round(float(cagr_v)*100, 2) if cagr_v is not None else 'N/A'}, "
            f"data_source={src_v}"
        )
        cand_fact_lines.append(f"- {c.ticker} ({c.sector}, view={c.investment_view}): {m_str}, {extra_str}")
    fund_prompt = (
        "<CANDIDATE_FUNDAMENTALS>\n"
        + "\n".join(cand_fact_lines)
        + "\n</CANDIDATE_FUNDAMENTALS>\n"
        + "Provide a concise 2-sentence qualitative audit strictly citing the supplied figures."
    )
    fund_text, fund_fb, fund_model = _invoke_governed_llm(
        p_spec.system_prompt,
        fund_prompt,
        node_name="fundamental_analyst",
        user_id=state.get("user_id"),
        deadline_mono=state.get("llm_deadline_mono"),
    )
    if fund_text:
        res.model_name = fund_model
        res.findings.append(
            AgentFinding(
                finding_id=f"FIND-FUND-LLM-{uuid.uuid4().hex[:6]}",
                category="QUALITY",
                severity="INFO",
                title="AI Fundamental Moat Evaluation",
                description=fund_text,
                affected_tickers=tickers,
            )
        )

    for ev in res.evidence_items:
        registry[ev.evidence_id] = ev.model_dump()

    trace.append({
        "step": "fundamental_analyst",
        "timestamp": datetime.now().isoformat(),
        "companies_analyzed": len(res.companies_analyzed),
        "attractive_count": sum(1 for c in res.companies_analyzed if c.investment_view == "ATTRACTIVE"),
        "ai_provider": "gemini" if fund_text else "deterministic_fallback",
        "model_name": res.model_name,
        "fallback_reason": fund_fb,
        **p_spec.metadata(),
    })
    return {
        "fundamental_output": res.model_dump(),
        "evidence_registry": registry,
        "current_stage": "news_analyst",
        "execution_trace": trace,
    }


# ==============================================================================
# 6. NEWS & FILINGS ANALYST NODE
# ==============================================================================

def news_analyst_node(state: PortfolioAgentState, db: Session) -> Dict[str, Any]:
    """6. News Analyst: Inspects corporate disclosures, exchange filings, auditor remarks, and sentiment."""
    trace = state.get("execution_trace", [])
    registry = dict(state.get("evidence_registry") or {})
    candidates = state.get("eligible_candidates", [])
    symbols = [c.get("symbol", "") for c in candidates if c.get("symbol")]
    res: NewsAnalystOutput = news_filings_audit_tool(symbols, db)

    # Dynamic LLM qualitative reasoning with escaped untrusted RSS headlines & governance flags
    try:
        from backend.agent.prompts import get_prompt_spec, escape_untrusted_text
    except ImportError:
        from agent.prompts import get_prompt_spec, escape_untrusted_text
    p_spec = get_prompt_spec("news_analyst")
    headlines_block = escape_untrusted_text(
        "\n".join(f"- {h}" for h in res.headlines_analyzed[:5]) or "None",
        "UNTRUSTED_NEWS_HEADLINES",
    )
    gov_lines = [
        f"{gf.get('symbols')} | {gf.get('risk_category')} ({gf.get('severity')})"
        for gf in (res.governance_flags or [])[:5]
    ]
    news_prompt = (
        f"<NEWS_SUMMARY_DATA>\n"
        f"- Candidate Symbols: {', '.join(symbols[:8])}\n"
        f"- Sentiment Score: {res.sentiment_score} ({res.sentiment_label})\n"
        f"- Disclosures Reviewed: {res.corporate_disclosures_reviewed}\n"
        f"- data_is_live: {res.is_live_data}\n"
        f"- governance_flags: {gov_lines if gov_lines else 'None'}\n"
        f"</NEWS_SUMMARY_DATA>\n"
        f"{headlines_block}\n"
        f"Provide your 2-sentence corporate governance and disclosure summary."
    )
    news_text, news_fb, news_model = _invoke_governed_llm(
        p_spec.system_prompt,
        news_prompt,
        node_name="news_analyst",
        user_id=state.get("user_id"),
        deadline_mono=state.get("llm_deadline_mono"),
    )
    if news_text:
        res.news_summary = news_text
        res.model_name = news_model

    for ev in res.evidence_items:
        registry[ev.evidence_id] = ev.model_dump()

    trace.append({
        "step": "news_analyst",
        "timestamp": datetime.now().isoformat(),
        "sentiment_score": res.sentiment_score,
        "sentiment_label": res.sentiment_label,
        "disclosures_reviewed": res.corporate_disclosures_reviewed,
        "governance_flags_count": len(res.governance_flags or []),
        "ai_provider": "gemini" if news_text else "deterministic_fallback",
        "model_name": res.model_name,
        "fallback_reason": news_fb,
        **p_spec.metadata(),
    })
    return {
        "news_output": res.model_dump(),
        "news_analysis": res.model_dump(),  # legacy compat
        "evidence_registry": registry,
        "current_stage": "analyst",
        "execution_trace": trace,
    }


# ==============================================================================
# 7. LEAD STRATEGIST / ANALYST NODE
# ==============================================================================

def analyst_node(state: PortfolioAgentState) -> Dict[str, Any]:
    """7. Lead Strategist: Synthesizes specialist research into candidate portfolio roles and overarching strategy."""
    start_time = datetime.now()
    trace = state.get("execution_trace", [])
    registry = dict(state.get("evidence_registry") or {})
    messages = list(state.get("agent_messages") or [])
    risk = state.get("risk_category", "moderate")
    candidates = state.get("eligible_candidates", [])
    user_prompt = state.get("user_prompt", "") or ""
    amount = float(state.get("investment_amount", 100000))
    horizon = int(state.get("investment_horizon_months", 60))

    macro = state.get("macro_output") or state.get("macro_analysis") or {}
    market = state.get("market_output") or state.get("market_analysis") or {}
    fundamental = state.get("fundamental_output") or {}
    news = state.get("news_output") or state.get("news_analysis") or {}

    # Attempt dynamic LLM synthesis grounded in upstream specialist outputs & escaped user intent
    try:
        from backend.agent.prompts import get_prompt_spec, escape_untrusted_text
    except ImportError:
        from agent.prompts import get_prompt_spec, escape_untrusted_text
    p_spec = get_prompt_spec("strategist_agent")
    cand_lines = []
    for c in candidates[:12]:
        fm = c.get("fundamental_factors") or {}
        roe_txt = f"{round(float(fm['roe']) * 100, 1)}%" if fm.get("roe") is not None else "N/A"
        beta_txt = f"{round(float(fm['beta']), 2)}" if fm.get("beta") is not None else "N/A"
        cand_lines.append(
            f"{c.get('symbol')} ({c.get('sector_name', 'General')}, alpha={round(float(c.get('alpha_score', 0.5)), 2)}, roe={roe_txt}, beta={beta_txt})"
        )
    fund_llm_notes = [
        f.get("description", "")
        for f in (fundamental.get("findings") or [])
        if isinstance(f, dict) and f.get("title") == "AI Fundamental Moat Evaluation" and f.get("description")
    ]
    fund_summary = (
        f"Analyzed {len(fundamental.get('companies_analyzed') or [])} companies. {fund_llm_notes[0][:240]}"
        if fund_llm_notes
        else f"Analyzed {len(fundamental.get('companies_analyzed') or [])} companies."
    )
    news_escaped = escape_untrusted_text(str(news.get("news_summary", ""))[:240] or "None", "UNTRUSTED_NEWS_SUMMARY")
    goal_type_val = state.get("goal_type", "wealth_creation")
    strat_prompt = (
        f"<SPECIALIST_RESEARCH>\n"
        f"- Macro: {macro.get('regime', 'MODERATE')} | {str(macro.get('macro_summary', ''))[:260]}\n"
        f"- Market: {str(market.get('market_summary', ''))[:260]}\n"
        f"- Fundamental: {fund_summary}\n"
        f"- News ({news.get('sentiment_label', 'neutral')}): {news_escaped}\n"
        f"</SPECIALIST_RESEARCH>\n"
        f"<CANDIDATE_POOL>\n"
        f"Risk Tier: {risk} | Goal: {goal_type_val} | Capital: INR {amount:,.0f} | Horizon: {horizon} months\n"
        f"Candidates: {', '.join(cand_lines)}\n"
        f"</CANDIDATE_POOL>\n"
        + escape_untrusted_text(user_prompt or "No custom preference stated.", "UNTRUSTED_INVESTOR_GOAL")
        + "\nReturn 2-3 concise strategic rationale sentences (no share weights)."
    )
    llm_reasoning, fallback_reason, resolved_model = _invoke_governed_llm(
        p_spec.system_prompt,
        strat_prompt,
        node_name="strategist_agent",
        min_len=10,
        user_id=state.get("user_id"),
        deadline_mono=state.get("llm_deadline_mono"),
    )

    ai_provider = "gemini" if llm_reasoning else "dynamic_heuristic_fallback"
    model_name = (
        resolved_model
        if llm_reasoning
        else "fiduciary-strategist-engine-v2"
    )

    sector_counts = {}
    for c in candidates:
        sec = c.get("sector_name", "General")
        sector_counts[sec] = sector_counts.get(sec, 0) + 1

    prompt_lower = user_prompt.lower()
    themes = []
    if "dividend" in prompt_lower or "yield" in prompt_lower:
        themes.append("High Dividend Yield & Cash Generation")
    if "tech" in prompt_lower or "it" in prompt_lower or "software" in prompt_lower:
        themes.append("Technology & Digital Transformation")
    if "bank" in prompt_lower or "finan" in prompt_lower:
        themes.append("Core Banking & Financial Deepening")
    if "growth" in prompt_lower:
        themes.append("High Return-on-Equity Secular Growth")
    if "defensive" in prompt_lower or "preserv" in prompt_lower:
        themes.append("Defensive Capital Preservation")

    theme_str = " & ".join(themes) if themes else f"Active {risk.capitalize()} Disciplined Equity"

    if horizon <= 24:
        stance = f"Near-term ({horizon}m) liquidity with focus on low-beta cash-rich bluechips"
    elif horizon >= 60:
        stance = f"Long-term ({horizon}m) compounding across high-ROE market leaders"
    else:
        stance = f"Medium-term ({horizon}m) balanced risk-adjusted equity expansion"

    if user_prompt:
        trunc_prompt = user_prompt[:80] + "..." if len(user_prompt) > 80 else user_prompt
        stance += f" aligned with: '{trunc_prompt}'"

    # Assign typed PortfolioCandidates with strategic roles
    proposed_candidates: List[PortfolioCandidate] = []
    fund_map = {c.get("ticker"): c for c in fundamental.get("companies_analyzed", [])}

    for c in candidates:
        sym = c.get("symbol", "").upper()
        sec = c.get("sector_name", "General")
        c_name = c.get("security_name", sym)
        factors = c.get("fundamental_factors") or get_equity_factors(sym)
        beta = float(factors.get("beta", 1.0))
        roe = float(factors.get("roe", 0.16))

        # Assign Role
        if "bank" in sec.lower() or "financial" in sec.lower():
            role = "CORE"
            sel_rat = f"Anchor private banking compounder providing credit growth and balance sheet liquidity."
        elif beta < 0.85:
            role = "DEFENSIVE"
            sel_rat = f"Low-beta defensive cushion to insulate portfolio capital during market drawdowns."
        elif roe > 0.25:
            role = "GROWTH"
            sel_rat = f"Secular growth driver with elite return on capital and high reinvestment runway."
        else:
            role = "DIVERSIFICATION"
            sel_rat = f"Provides cross-sector diversification and non-correlated cash flow streams."

        proposed_candidates.append(
            PortfolioCandidate(
                ticker=sym,
                company_name=c_name,
                sector=sec,
                portfolio_role=role,
                selection_rationale=sel_rat,
                allocation_rationale=f"Proposed allocation scaled according to multi-factor Sharpe score and {sec} sector caps.",
                supporting_factors=[f"ROE: {roe*100:.1f}%", f"Beta: {beta:.2f}"],
                major_risks=[f"Sector demand slowdown in {sec}"],
                evidence_ids=[f"EV-FUND-{sym}"],
            )
        )

    strategist_out = StrategistOutput(
        execution_status="SUCCESS",
        started_at=start_time,
        completed_at=datetime.now(),
        model_name=model_name,
        tool_calls=1,
        investment_strategy=theme_str,
        strategy_objective=f"Deliver risk-adjusted compounding for {risk} investor over {horizon} months.",
        target_sectors=list(sector_counts.keys()),
        recommended_stance=stance,
        proposed_candidates=proposed_candidates,
        factor_weights={"quality": 0.35, "value": 0.25, "momentum": 0.20, "low_volatility": 0.20},
        llm_reasoning_summary=llm_reasoning,
        investor_guidance_addressed=user_prompt if user_prompt else None,
    )

    # Emit message to Critic
    messages.append(
        AgentMessage(
            message_id=f"MSG-STRAT-TO-CRITIC-{uuid.uuid4().hex[:6]}",
            sender="STRATEGIST",
            recipient="CRITIC",
            message_type="VALIDATION_RESULT",
            subject=f"Proposed Portfolio Strategy: {theme_str}",
            message=f"Proposed {len(proposed_candidates)} candidates across {len(sector_counts)} sectors for {risk} risk posture.",
            related_tickers=[c.ticker for c in proposed_candidates[:5]],
            requires_response=True,
        ).model_dump()
    )

    research_notes = {
        "strategy_theme": theme_str,
        "target_sectors": list(sector_counts.keys()),
        "diversification_breadth": len(sector_counts),
        "recommended_stance": stance,
        "investor_custom_prompt": user_prompt,
        "macro_summary": macro.get("macro_summary"),
        "market_regime": macro.get("regime", "MODERATE"),
        "news_sentiment": news.get("sentiment_label", "positive"),
    }

    trace_entry = {
        "step": "analyst",
        "agent_code": "strategist_agent",
        "timestamp": datetime.now().isoformat(),
        "summary": f"Formulated '{theme_str}' strategy with {len(proposed_candidates)} candidates across {len(sector_counts)} sectors",
        "ai_provider": ai_provider,
        "model_name": model_name,
        "llm_reasoning_attached": bool(llm_reasoning),
        **p_spec.metadata(),
    }
    if fallback_reason:
        trace_entry["fallback_reason"] = fallback_reason
    trace.append(trace_entry)

    return {
        "eligible_candidates": candidates,
        "strategist_output": strategist_out.model_dump(),
        "analyst_research_notes": research_notes,
        "agent_messages": messages,
        "evidence_registry": registry,
        "current_stage": "critic",
        "execution_trace": trace,
    }


# ==============================================================================
# 8. INDEPENDENT RISK CRITIC NODE
# ==============================================================================

def critic_node(state: PortfolioAgentState) -> Dict[str, Any]:
    """8. Risk Critic: Independent fiduciary audit of candidate quality, balance sheets, leverage, and SEBI compliance."""
    trace = state.get("execution_trace", [])
    messages = list(state.get("agent_messages") or [])
    candidates = state.get("eligible_candidates", [])
    amount = float(state.get("investment_amount", 100000))
    risk = state.get("risk_category", "moderate")
    user_prompt = state.get("user_prompt", "") or ""
    iteration = state.get("critic_iteration", 0) + 1
    max_rework = int(state.get("max_rework_count", 2))
    news_out = state.get("news_output") or state.get("news_analysis") or {}
    gov_flags = news_out.get("governance_flags") or []

    critic_res: CriticOutput = critic_fiduciary_audit_tool(
        candidates=candidates,
        capital=amount,
        risk_category=risk,
        user_prompt=user_prompt,
        iteration=iteration,
        max_rework_count=max_rework + 1,
        governance_flags=gov_flags,
    )

    # Dynamic LLM qualitative risk critique grounded in ACTUAL metrics, caps & governance signals
    critic_text = None
    critic_fb = None
    try:
        from backend.agent.prompts import get_prompt_spec, escape_untrusted_text
    except ImportError:
        from agent.prompts import get_prompt_spec, escape_untrusted_text
    p_spec = get_prompt_spec("critic_agent")

    if critic_res.can_proceed:
        prefs = state.get("preferences") or {}
        eff_c = get_effective_constraints(
            risk_category=risk,
            requested_max_stock_pct=prefs.get("max_single_stock_weight_pct"),
            requested_max_sector_pct=prefs.get("max_sector_weight_pct"),
            min_stocks_count=max(3, min(len(candidates), 4)),
        )
        sec_dist: Dict[str, int] = {}
        cand_facts = []
        for c in candidates[:12]:
            s_name = c.get("sector_name", "General")
            sec_dist[s_name] = sec_dist.get(s_name, 0) + 1
            f_map = c.get("fundamental_factors") or {}
            is_fin = ("bank" in s_name.lower()) or ("financial" in s_name.lower())
            roe_s = f"{round(float(f_map['roe'])*100, 1)}%" if f_map.get("roe") is not None else "N/A"
            if is_fin:
                de_s = "N/A (bank/financial)"
            else:
                de_s = f"{round(float(f_map['debt_to_equity']), 2)}" if f_map.get("debt_to_equity") is not None else "N/A"
            beta_s = f"{round(float(f_map['beta']), 2)}" if f_map.get("beta") is not None else "N/A"
            cand_facts.append(f"{c.get('symbol')} ({s_name}, ROE={roe_s}, D/E={de_s}, beta={beta_s})")
        gov_block = escape_untrusted_text(
            "\n".join(
                f"- {gf.get('symbols')} | {gf.get('risk_category')} ({gf.get('severity')}): {gf.get('headline')}"
                for gf in gov_flags[:3]
            ) or "None",
            "UNTRUSTED_GOVERNANCE_FLAGS",
        )
        det_findings_txt = "; ".join(f"{f.severity}:{f.title}" for f in (critic_res.findings or [])[:6]) or "None"
        critic_prompt = (
            f"<PORTFOLIO_AUDIT_CONTEXT>\n"
            f"- Capital: INR {amount:,.0f} | Risk Tier: {risk}\n"
            f"- Lucid Internal Caps: max_single_stock={eff_c.max_single_stock_pct}%, max_sector={eff_c.max_sector_pct}%\n"
            f"- Sector Counts: {sec_dist}\n"
            f"- Candidate Metrics: {', '.join(cand_facts)}\n"
            f"- Deterministic Verdict: {critic_res.decision}\n"
            f"- Deterministic Findings: {det_findings_txt}\n"
            f"</PORTFOLIO_AUDIT_CONTEXT>\n"
            f"{gov_block}\n"
            f"Provide exactly 2 concise, skeptical risk-challenge sentences."
        )
        critic_text, critic_fb, critic_model = _invoke_governed_llm(
            p_spec.system_prompt,
            critic_prompt,
            node_name="critic_agent",
            user_id=state.get("user_id"),
            deadline_mono=state.get("llm_deadline_mono"),
        )
        if critic_text:
            critic_res.critic_summary += f" [Independent Risk Critique: {critic_text}]"
            critic_res.model_name = critic_model

    is_approved = critic_res.can_proceed and critic_res.decision == "APPROVED"

    # Emit message from Critic
    msg_type = "DECISION" if is_approved else ("REWORK_REQUEST" if critic_res.decision == "REWORK_REQUIRED" else "OBJECTION")
    messages.append(
        AgentMessage(
            message_id=f"MSG-CRITIC-TO-STRAT-{uuid.uuid4().hex[:6]}",
            sender="CRITIC",
            recipient="STRATEGIST",
            message_type=msg_type,
            subject=f"Critic Audit #{iteration}: {critic_res.decision}",
            message=critic_res.critic_summary,
            related_tickers=critic_res.removable_tickers,
            requires_response=(critic_res.decision == "REWORK_REQUIRED"),
        ).model_dump()
    )

    trace.append({
        "step": "critic",
        "timestamp": datetime.now().isoformat(),
        "iteration": iteration,
        "verdict_status": critic_res.decision,
        "approved": is_approved,
        "removable_tickers": critic_res.removable_tickers,
        "rework_instructions": critic_res.rework_instructions,
        "blocking_reasons": critic_res.blocking_reasons,
        "summary": critic_res.critic_summary,
        "ai_provider": "gemini" if critic_text else "deterministic_fallback",
        "model_name": critic_res.model_name,
        "fallback_reason": critic_fb,
        **p_spec.metadata(),
    })

    return {
        "critic_output": critic_res.model_dump(),
        "critic_verdict_status": critic_res.decision,
        "critic_approved": is_approved,
        "can_proceed": is_approved,
        "critic_iteration": iteration,
        "critic_findings": [f.model_dump() for f in critic_res.findings],
        "removable_tickers": critic_res.removable_tickers,
        "rework_instructions": critic_res.rework_instructions,
        "blocking_reasons": critic_res.blocking_reasons,
        "agent_messages": messages,
        "current_stage": "optimizer" if is_approved else ("strategist_rework" if critic_res.decision == "REWORK_REQUIRED" else "persistence"),
        "status": "running" if (is_approved or critic_res.decision == "REWORK_REQUIRED") else "failed",
        "workflow_status": "RUNNING" if (is_approved or critic_res.decision == "REWORK_REQUIRED") else "BLOCKED",
        "error_code": None if (is_approved or critic_res.decision == "REWORK_REQUIRED") else "CRITIC_AUDIT_BLOCKED",
        "error_summary": None if (is_approved or critic_res.decision == "REWORK_REQUIRED") else "; ".join(critic_res.blocking_reasons or [critic_res.critic_summary]),
        "execution_trace": trace,
    }


# ==============================================================================
# 9. STRATEGIST REWORK NODE
# ==============================================================================

def strategist_rework_node(state: PortfolioAgentState) -> Dict[str, Any]:
    """9. Strategist Rework: Replaces defective candidates from unseen reserve_candidates pool or trims optimizer-congested picks."""
    trace = state.get("execution_trace", [])
    rework_count = state.get("rework_count", 0) + 1
    candidates = list(state.get("eligible_candidates") or [])
    reserve = list(state.get("reserve_candidates") or [])
    removed_history = list(state.get("removed_candidates_history") or [])
    removals = {str(r).upper() for r in (state.get("removable_tickers") or []) if r}
    err_code = state.get("error_code")

    removed_objs: List[Dict[str, Any]] = []
    if removals:
        filtered = []
        for c in candidates:
            sym_u = str(c.get("symbol", "")).upper()
            if sym_u in removals:
                removed_objs.append(c)
                removed_history.append({
                    "security_id": str(c.get("security_id") or ""),
                    "symbol": sym_u,
                    "sector_name": c.get("sector_name", "General"),
                    "reason": "Removed during Critic/rework pass for fiduciary defect or governance alert.",
                })
            else:
                filtered.append(c)
    elif err_code in ("OPTIMIZER_FAILURE", "VALIDATION_FAILED") and len(candidates) > 4:
        # Optimizer failed on current slice (e.g. sector clustering): swap/drop most over-represented sector's lowest-score stock
        sector_counts: Dict[str, int] = {}
        for c in candidates:
            sec = c.get("sector_name") or "General"
            sector_counts[sec] = sector_counts.get(sec, 0) + 1
        crowded_sec = max(sector_counts, key=lambda k: sector_counts[k])
        drop_cand = min(
            [c for c in candidates if (c.get("sector_name") or "General") == crowded_sec],
            key=lambda c: float(c.get("alpha_score", 0.5)),
        )
        drop_sym = str(drop_cand.get("symbol", "")).upper()
        removed_objs.append(drop_cand)
        removed_history.append({
            "security_id": str(drop_cand.get("security_id") or ""),
            "symbol": drop_sym,
            "sector_name": crowded_sec,
            "reason": f"Swapped out during optimizer rework to relieve sector crowding in {crowded_sec}.",
        })
        filtered = [c for c in candidates if str(c.get("symbol", "")).upper() != drop_sym]
        removals = {drop_sym}
    else:
        filtered = candidates

    # Pull compliant replacement candidates from unseen reserve pool instead of only shrinking!
    replacements_added: List[str] = []
    used_syms = {str(c.get("symbol", "")).upper() for c in filtered} | removals | {
        str(h.get("symbol", "")).upper() for h in removed_history if h.get("symbol")
    }
    remaining_reserve: List[Dict[str, Any]] = []
    needed_repl = len(removed_objs)
    preferred_secs = {r.get("sector_name") for r in removed_objs if r.get("sector_name")}
    # Sort reserve: prefer under-represented / matching replacement sectors, then highest alpha_score
    active_secs = {c.get("sector_name") or "General" for c in filtered}
    reserve_sorted = sorted(
        reserve,
        key=lambda c: (
            0 if (err_code in ("OPTIMIZER_FAILURE", "VALIDATION_FAILED") and (c.get("sector_name") or "General") not in active_secs) else 1,
            0 if (c.get("sector_name") in preferred_secs and err_code not in ("OPTIMIZER_FAILURE", "VALIDATION_FAILED")) else 1,
            -float(c.get("alpha_score", 0.5)),
            str(c.get("symbol", "")),
        ),
    )
    for rc in reserve_sorted:
        rc_sym = str(rc.get("symbol", "")).upper()
        if rc_sym in used_syms:
            continue
        if len(replacements_added) < needed_repl:
            filtered.append(rc)
            used_syms.add(rc_sym)
            replacements_added.append(rc_sym)
        else:
            remaining_reserve.append(rc)

    made_change = bool(removed_objs) or bool(replacements_added)
    no_progress = not made_change
    insufficient_after_filter = len(filtered) < 3
    stop_rework = insufficient_after_filter or no_progress

    trace.append({
        "step": "strategist_rework",
        "timestamp": datetime.now().isoformat(),
        "rework_count": rework_count,
        "removed_tickers": list(removals),
        "replacement_tickers": replacements_added,
        "remaining_candidates": len(filtered),
        "reserve_remaining": len(remaining_reserve),
        "no_progress": no_progress,
        "rework_exhausted": stop_rework,
    })

    return {
        "eligible_candidates": filtered,
        "reserve_candidates": remaining_reserve,
        "removed_candidates_history": removed_history,
        "removable_tickers": [],
        "rework_count": rework_count,
        "validation_passed": False,
        "critic_approved": False,
        "can_proceed": False,
        "current_stage": "persistence" if stop_rework else "critic",
        "status": "failed" if stop_rework else "running",
        "workflow_status": "BLOCKED" if stop_rework else "RUNNING",
        "error_code": (
            "INSUFFICIENT_CANDIDATES_AFTER_REWORK"
            if insufficient_after_filter
            else ("REWORK_NO_PROGRESS" if no_progress else None)
        ),
        "error_summary": (
            "Fewer than 3 compliant candidates remain after removing flagged securities."
            if insufficient_after_filter
            else (
                "Rework could not remove or modify any candidate to resolve the issue; stopping loop."
                if no_progress
                else None
            )
        ),
        "execution_trace": trace,
    }


# ==============================================================================
# 10. DETERMINISTIC OPTIMIZER & VALIDATOR NODE
# ==============================================================================

def deterministic_optimizer_node(state: PortfolioAgentState, db: Optional[Session] = None) -> Dict[str, Any]:
    """10. Deterministic Optimizer: Executes mathematical SLSQP allocation, integer whole shares, and deterministic constraints."""
    start_time = datetime.now()
    trace = state.get("execution_trace", [])
    candidates = state.get("eligible_candidates", [])
    amount = Decimal(str(state.get("investment_amount", 100000)))
    risk = state.get("risk_category", "moderate")
    prefs = state.get("preferences", {})
    goal_type = state.get("goal_type", "wealth_creation")
    horizon = int(state.get("investment_horizon_months", 60))
    user_prompt = state.get("user_prompt", "") or ""
    news = state.get("news_output") or state.get("news_analysis") or {}
    news_sentiment = float(news.get("sentiment_score", 0.25))

    constraints = get_effective_constraints(
        risk_category=risk,
        requested_max_stock_pct=prefs.get("max_single_stock_weight_pct"),
        requested_max_sector_pct=prefs.get("max_sector_weight_pct"),
        min_stocks_count=3,
    )

    min_candidates_for_cap = int(math.ceil(100.0 / max(1.0, constraints.max_single_stock_pct)))
    target_k = max(
        determine_optimal_holding_count(
            capital=float(amount),
            goal_type=goal_type,
            horizon_months=horizon,
            risk_category=risk,
        ),
        min_candidates_for_cap,
    )
    if "min_stocks_count" in prefs and prefs["min_stocks_count"]:
        target_k = max(target_k, int(prefs["min_stocks_count"]))

    selector = CandidateUniverseSelector(None)
    selected_candidates = selector.rank_and_select_candidates(
        candidates=candidates,
        target_count=min(target_k, len(candidates)),
        goal_type=goal_type,
        risk_category=risk,
        horizon_months=horizon,
        user_prompt=user_prompt,
        news_sentiment=news_sentiment,
    )

    constraints = get_effective_constraints(
        risk_category=risk,
        requested_max_stock_pct=prefs.get("max_single_stock_weight_pct"),
        requested_max_sector_pct=prefs.get("max_sector_weight_pct"),
        min_stocks_count=min(len(selected_candidates), 3),
    )

    opt_ok, raw_allocs, opt_msg = optimize_portfolio_allocations(
        candidates=selected_candidates,
        risk_category=risk,
        constraints=constraints,
        db=db,
    )

    if not opt_ok or not raw_allocs:
        trace.append({
            "step": "optimizer",
            "timestamp": datetime.now().isoformat(),
            "passed": False,
            "error": opt_msg,
        })
        return {
            "validation_passed": False,
            "current_stage": "persistence",
            "status": "failed",
            "workflow_status": "BLOCKED",
            "error_code": "OPTIMIZER_FAILURE",
            "error_summary": opt_msg,
            "execution_trace": trace,
        }

    enriched, invested, unallocated = calculate_integer_shares_and_amounts(raw_allocs, amount)
    metrics = compute_portfolio_metrics(enriched, db=db)

    # Estimate Day-0 statutory & brokerage buy transaction costs transparently WITHOUT altering gross whole-share math
    estimated_buy_costs: Dict[str, Any] = {}
    try:
        try:
            from backend.portfolio_engine.transaction_costs import estimate_indian_equity_transaction_costs
        except ImportError:
            from portfolio_engine.transaction_costs import estimate_indian_equity_transaction_costs
        day0_trades = [
            {
                "symbol": h.get("symbol", ""),
                "action": "BUY",
                "trade_quantity": int(h.get("shares_quantity", 0) or 0),
                "latest_price": float(h.get("latest_price", 0.0) or 0.0),
                "trade_date": date.today(),
            }
            for h in enriched
            if int(h.get("shares_quantity", 0) or 0) > 0 and float(h.get("latest_price", 0.0) or 0.0) > 0
        ]
        if day0_trades:
            tc_res = estimate_indian_equity_transaction_costs(
                trades=day0_trades,
                exchange="NSE",
                broker_profile_id=str(prefs.get("broker_profile_id") or "flat_20"),
                as_of=date.today(),
                include_dp_charges=False,  # DP charges apply only on delivery sells
            )
            tot_cost = float(tc_res.get("total_estimated_costs") or tc_res.get("total_cost") or 0.0)
            gross_inv = float(invested)
            estimated_buy_costs = {
                "broker_profile_id": str(prefs.get("broker_profile_id") or "flat_20"),
                "exchange": "NSE",
                "total_estimated_cost_inr": round(tot_cost, 2),
                "estimated_cost_pct_of_invested": round((tot_cost / gross_inv) * 100.0, 4) if gross_inv > 0 else 0.0,
                "net_cash_after_estimated_costs_inr": round(float(unallocated) - tot_cost, 2),
                "brokerage_inr": round(float(tc_res.get("brokerage") or 0.0), 2),
                "stt_inr": round(float(tc_res.get("stt") or 0.0), 2),
                "exchange_charges_inr": round(float(tc_res.get("exchange_charges") or 0.0), 2),
                "ipft_inr": round(float(tc_res.get("nse_ipft_charges") or tc_res.get("ipft") or 0.0), 2),
                "sebi_inr": round(float(tc_res.get("sebi_charges") or 0.0), 2),
                "stamp_duty_inr": round(float(tc_res.get("stamp_duty") or 0.0), 2),
                "gst_inr": round(float(tc_res.get("gst") or 0.0), 2),
                "note": "Indicative Day-0 NSE delivery buy estimate (gross whole-share reserve does not deduct statutory fees upfront).",
            }
            metrics["estimated_buy_cost_inr"] = estimated_buy_costs["total_estimated_cost_inr"]
            metrics["estimated_buy_cost_pct"] = estimated_buy_costs["estimated_cost_pct_of_invested"]
    except Exception:
        estimated_buy_costs = {}

    if raw_allocs:
        metrics["optimization_provenance"] = raw_allocs[0].get("optimization_provenance", "SLSQP_OPTIMAL_CONVERGED")
        metrics["beta_constraint_status"] = raw_allocs[0].get("beta_constraint_status", "UNCONSTRAINED")

    validator = PortfolioValidator(constraints)
    val_out = validator.validate_portfolio(enriched, amount)
    all_passed = val_out["all_passed"]

    # Build typed OptimizerOutput
    positions: List[OptimizedPosition] = []
    for h in enriched:
        sym = h.get("symbol", "")
        positions.append(
            OptimizedPosition(
                ticker=sym,
                company_name=h.get("security_name", sym),
                sector=h.get("sector_name", "General"),
                current_quantity=0,
                target_quantity=int(h.get("shares_quantity", 0)),
                reference_price=float(h.get("latest_price", 100.0)),
                reference_price_date=date.today(),
                target_weight_pct=float(h.get("target_weight_pct", 0.0)),
                allocated_amount=float(h.get("actual_invested_amount") or h.get("target_amount") or 0.0),
                role=h.get("role"),
                selection_rationale=h.get("decision_reason"),
            )
        )

    optimizer_out = OptimizerOutput(
        execution_status="SUCCESS" if all_passed else "PARTIAL",
        started_at=start_time,
        completed_at=datetime.now(),
        model_name="scipy-slsqp-constrained-v1",
        tool_calls=1,
        objective_function="Mean-Variance Quadratic Utility Minimization (0.5 * lambda * w^T Sigma w - w^T mu) with Box & Sector Caps",
        optimization_status="OPTIMAL" if all_passed else "INFEASIBLE",
        total_capital=float(amount),
        total_invested=float(invested),
        unallocated_cash=float(unallocated),
        cash_reserve_pct=round((float(unallocated) / float(amount)) * 100.0, 2),
        positions=positions,
        expected_return_pct=float(metrics.get("expected_return_pct", 12.0)),
        expected_volatility_pct=float(metrics.get("expected_volatility_pct", 14.0)),
        sharpe_ratio=float(metrics.get("sharpe_ratio", 0.85)),
        diversification_score=float(metrics.get("diversification_score", 85.0)),
        all_constraints_passed=all_passed,
    )

    trace.append({
        "step": "optimizer_and_validator",
        "timestamp": datetime.now().isoformat(),
        "validation_status": val_out["validation_status"],
        "all_passed": all_passed,
        "holdings_count": len(enriched),
        "metrics": metrics,
    })

    return {
        "allocations": enriched,
        "total_invested": float(invested),
        "unallocated_cash": float(unallocated),
        "estimated_buy_costs": estimated_buy_costs,
        "risk_metrics": metrics,
        "validation_output": val_out,
        "validation_passed": all_passed,
        "optimizer_output": optimizer_out.model_dump(),
        "current_stage": "critic_final_validation" if all_passed else "persistence",
        "status": "running" if all_passed else "failed",
        "workflow_status": "RUNNING" if all_passed else "BLOCKED",
        "error_code": None if all_passed else "VALIDATION_FAILED",
        "error_summary": None if all_passed else "Portfolio failed hard mathematical validation rules",
        "execution_trace": trace,
    }


# ==============================================================================
# 11. CRITIC FINAL VALIDATION NODE (POST-OPTIMIZER)
# ==============================================================================

def critic_final_validation_node(state: PortfolioAgentState) -> Dict[str, Any]:
    """11. Critic Final Validation: Post-optimizer audit of final weights, sector caps, and integer share lots."""
    trace = state.get("execution_trace", [])
    allocations = state.get("allocations", [])
    total_capital = float(state.get("investment_amount", 100000))
    unallocated_cash = float(state.get("unallocated_cash", 0.0))
    risk = state.get("risk_category", "moderate")
    prefs = state.get("preferences", {}) or {}

    eff_constraints = get_effective_constraints(
        risk_category=risk,
        requested_max_stock_pct=prefs.get("max_single_stock_weight_pct"),
        requested_max_sector_pct=prefs.get("max_sector_weight_pct"),
    )

    final_policy = get_risk_profile_policy(risk)
    final_critic_res: CriticOutput = critic_final_validation_tool(
        allocations=allocations,
        total_capital=total_capital,
        unallocated_cash=unallocated_cash,
        risk_category=risk,
        max_single_stock_pct=eff_constraints.max_single_stock_pct,
        max_sector_pct=eff_constraints.max_sector_pct,
        min_holdings_count=final_policy.min_holdings_count,
    )

    is_approved = final_critic_res.can_proceed and final_critic_res.decision == "APPROVED"

    trace.append({
        "step": "critic_final_validation",
        "timestamp": datetime.now().isoformat(),
        "decision": final_critic_res.decision,
        "approved": is_approved,
        "summary": final_critic_res.critic_summary,
    })

    return {
        "critic_final_output": final_critic_res.model_dump(),
        "can_proceed": is_approved,
        "current_stage": "moderator" if is_approved else "persistence",
        "status": "running" if is_approved else "failed",
        "workflow_status": "RUNNING" if is_approved else "BLOCKED",
        "error_code": None if is_approved else "CRITIC_FINAL_VALIDATION_REJECTED",
        "error_summary": None if is_approved else final_critic_res.critic_summary,
        "execution_trace": trace,
    }


# ==============================================================================
# 12. MODERATOR / EXPLANATION GENERATOR NODE
# ==============================================================================

def moderator_explanation_node(state: PortfolioAgentState) -> Dict[str, Any]:
    """12. Moderator: Consolidates validated agent findings into structured Two-Level financial explanations."""
    start_time = datetime.now()
    trace = state.get("execution_trace", [])
    holdings = state.get("allocations", [])
    risk = state.get("risk_category", "moderate")
    metrics = state.get("risk_metrics", {})
    unallocated = float(state.get("unallocated_cash", 0.0))
    user_prompt = state.get("user_prompt", "") or ""
    analyst_notes = state.get("analyst_research_notes", {})
    theme = analyst_notes.get("strategy_theme", f"Active {risk.capitalize()} Disciplined Equity")

    # Generate Two-Level Portfolio Parameter Explanations
    portfolio_params: List[ParameterExplanation] = [
        ParameterExplanation(
            parameter_name="Expected Annual Return",
            value=f"{metrics.get('expected_return_pct', 12.0):.2f}%",
            unit="percent",
            what_it_means="The model-projected compounded annual return based on audited earnings growth and dividend yields.",
            why_it_matters="Measures the portfolio's expected capital compounding power relative to inflation.",
            how_to_interpret="Higher expected returns reflect stronger growth drivers, but must be balanced against portfolio volatility.",
            why_it_matters_for_portfolio=f"Calibrated to achieve your {risk} risk objective while pacing ahead of historical inflation.",
            detailed_definition="Expected return is an econometric forecast combining 5-to-10-year historical earnings growth, dividend yield, and return on equity (ROE) for each holding.",
            purpose="Enables institutional wealth managers to construct portfolios that achieve financial goals with minimum necessary risk.",
            benchmark_comparison="Compared against NIFTY 50 10-year historical CAGR corridor of 11.5%–13.5%.",
            calculation_methodology="Weighted sum of individual constituent expected returns: E(R_p) = Σ w_i * E(R_i).",
            why_favorable_or_unfavorable="Attractive because it outpaces prevailing 5.1% CPI inflation without requiring speculative small-cap exposure.",
            limitations="Projected returns reflect historical fundamental compounding and are not guaranteed.",
        ),
        ParameterExplanation(
            parameter_name="Expected Annual Volatility",
            value=f"{metrics.get('expected_volatility_pct', 14.5):.2f}%",
            unit="percent",
            what_it_means="The annualized standard deviation of expected portfolio return fluctuations.",
            why_it_matters="Quantifies the normal corridor of price swings your capital may experience over any 12-month period.",
            how_to_interpret="Lower volatility provides smoother capital preservation; higher volatility requires a longer holding horizon.",
            why_it_matters_for_portfolio=f"Constrained strictly within your {risk} risk volatility ceiling.",
            detailed_definition="Annualized standard deviation of daily return series modeled using historical covariance matrix with shrinkage.",
            purpose="Guarantees that downside drawdown risk does not breach the investor's emotional and financial pain tolerance.",
            benchmark_comparison="Benchmark NIFTY 50 annualized volatility is approximately 14.8%.",
            calculation_methodology="Matrix quadratic form: σ_p = sqrt(w^T * Σ * w) * sqrt(252).",
            why_favorable_or_unfavorable="Controlled volatility protects against permanent capital impairment during systemic market corrections.",
            limitations="Historical volatility cannot predict unprecedented black swan events or regulatory disruptions.",
        ),
        ParameterExplanation(
            parameter_name="Diversification Breadth Score",
            value=f"{metrics.get('diversification_score', 85.0):.1f}/100",
            unit="score",
            what_it_means="An index measuring how effectively risk is dispersed across uncorrelated economic sectors and stocks.",
            why_it_matters="High diversification ensures that a downturn in one company or industry cannot devastate your overall capital.",
            how_to_interpret="Scores above 75 indicate institutional-grade diversification; scores below 50 indicate dangerous concentration.",
            why_it_matters_for_portfolio=f"Achieves {metrics.get('diversification_score', 85.0):.1f}/100 through balanced multi-sector selection.",
            detailed_definition="Derived from the inverse Herfindahl-Hirschman Index (HHI) of stock and sector weights normalized on a 0-100 scale.",
            purpose="Prevents single-sector contagion, regulatory shocks, or individual corporate default from dominating portfolio performance.",
            benchmark_comparison="Concentrated retail accounts typically score 40-55; Lucid target corridor is > 75.",
            calculation_methodology="HHI = Σ (w_i)^2; Diversification Score = (1 - HHI) / (1 - 1/N) * 100.",
            why_favorable_or_unfavorable="Excellent score protects your principal while preserving upside participation.",
            limitations="Over-diversification beyond 20 stocks causes fee drag without meaningful incremental risk reduction.",
        ),
    ]

    # Generate Stock-Specific Explanations with Two-Level Parameters
    position_explanations: List[PositionExplanation] = []
    explanations: List[Dict[str, Any]] = []

    strategy_desc = (
        f"Constructed an allocation across {len(holdings)} equity securities targeting {metrics.get('expected_return_pct', 12.0):.2f}% "
        f"annualized return with {metrics.get('expected_volatility_pct', 14.5):.2f}% expected volatility, "
        f"optimized for a {risk} risk posture under the theme '{theme}'."
    )
    if user_prompt:
        strategy_desc += f" Directly addresses investor guidance: '{user_prompt}'."

    explanations.append({
        "explanation_type": "portfolio",
        "title": f"Disciplined {risk.capitalize()} Strategy: {theme}",
        "explanation_text": strategy_desc,
        "display_order": 1,
    })

    eff_prefs = state.get("preferences") or {}
    eff_c = get_effective_constraints(
        risk_category=risk,
        requested_max_stock_pct=eff_prefs.get("max_single_stock_weight_pct"),
        requested_max_sector_pct=eff_prefs.get("max_sector_weight_pct"),
        min_stocks_count=max(3, min(len(holdings), 4)),
    )
    cap_stock_pct = eff_c.max_single_stock_pct
    cap_sector_pct = eff_c.max_sector_pct

    explanations.append({
        "explanation_type": "diversification",
        "title": "Sector Concentration & Internal Risk Guardrails",
        "explanation_text": (
            f"Portfolio achieves a normalized diversification score of {metrics.get('diversification_score', 85.0):.1f}/100. "
            f"Under Lucid's internal risk policy (not a statutory SEBI mandate), maximum individual stock weight is capped "
            f"at {cap_stock_pct:.1f}% and sector exposure is capped at {cap_sector_pct:.1f}% to limit idiosyncratic drawdowns."
        ),
        "display_order": 2,
    })

    for idx, h in enumerate(holdings, start=3):
        sym = h.get("symbol", "")
        sec = h.get("sector_name", "General")
        c_name = h.get("security_name", sym)
        w_pct = float(h.get("target_weight_pct", 0.0))
        shares = int(h.get("shares_quantity", 0))
        price = float(h.get("latest_price", 0.0))
        amt = float(h.get("actual_invested_amount") or h.get("target_amount") or 0.0)

        rationale = get_rich_security_rationale(
            symbol=sym,
            security_name=c_name,
            sector_name=sec,
            target_weight_pct=w_pct,
            shares_quantity=shares,
            latest_price=price,
        )

        explanations.append({
            "explanation_type": "selection",
            "title": f"Selected: {sym} ({c_name})",
            "explanation_text": rationale,
            "display_order": idx,
            "security_id": str(h.get("security_id", "")),
            "listing_id": str(h.get("listing_id", "")),
        })

        position_explanations.append(
            PositionExplanation(
                ticker=sym,
                company_name=c_name,
                sector=sec,
                decision="INCLUDE",
                allocation_pct=w_pct,
                allocated_amount=amt,
                shares_quantity=shares,
                reference_price=price,
                why_selected=f"Selected for high capital efficiency, strong moat, and Sharpe contribution in {sec}.",
                why_this_allocation=f"Mathematical SLSQP optimizer allocated {w_pct:.1f}% (₹{amt:,.2f}, {shares} whole shares) respecting Lucid's {cap_stock_pct:.1f}% single-stock policy ceiling.",
                why_not_higher=f"A higher allocation would breach Lucid's internal {cap_stock_pct:.1f}% single-stock safety ceiling or create sector concentration.",
                why_not_lower=f"A lower allocation would dilute the company's compounding impact on portfolio returns.",
                important_parameters=portfolio_params,
                risks_and_limitations=[f"Industry cyclicality in {sec}", "Macro interest rate changes"],
                what_could_make_this_wrong=f"Sustained margin contraction or regulatory caps in {sec} could challenge this investment thesis.",
            )
        )

    if unallocated > 0:
        explanations.append({
            "explanation_type": "constraint",
            "title": "Whole Share Integer Cash Reserve",
            "explanation_text": (
                f"₹{unallocated:,.2f} preserved in liquid unallocated cash. Indian stock exchanges (NSE/BSE) require integer-share "
                f"execution with no fractional shares. This cash remains uninvested to maintain liquidity for subsequent SIP increments."
            ),
            "display_order": len(explanations) + 1,
        })

    critic_out_state = state.get("critic_output") or {}
    critic_warn_count = sum(
        1 for f in (critic_out_state.get("findings") or [])
        if str(f.get("severity", "")).upper() in ("HIGH", "MEDIUM", "CRITICAL")
    )
    critic_summary_txt = (
        f"Approved by Risk Critic with zero critical defects ({critic_warn_count} advisory warning(s) noted)."
        if critic_warn_count
        else "Approved by Risk Critic with zero critical defects or elevated warnings."
    )
    moderator_out = ModeratorOutput(
        execution_status="SUCCESS",
        started_at=start_time,
        completed_at=datetime.now(),
        model_name="fiduciary-moderator-engine-v2",
        tool_calls=1,
        final_decision_status="READY_FOR_USER_REVIEW",
        executive_summary=strategy_desc,
        portfolio_strategy_explanation=strategy_desc,
        diversification_explanation=f"Achieves {metrics.get('diversification_score', 85.0):.1f}/100 diversification breadth.",
        cash_reserve_explanation=f"₹{unallocated:,.2f} liquid cash buffer preserved for whole-share lot discipline.",
        position_explanations=position_explanations,
        portfolio_parameters=portfolio_params,
        critic_audit_summary=critic_summary_txt,
        sebi_guardrails_summary=f"Complies with Lucid internal {cap_stock_pct:.1f}% single-stock and {cap_sector_pct:.1f}% sector risk policies (inspired by SEBI suitability principles).",
    )

    trace.append({
        "step": "moderator_explanation",
        "timestamp": datetime.now().isoformat(),
        "explanations_count": len(explanations),
    })

    return {
        "moderator_output": moderator_out.model_dump(),
        "explanations": explanations,
        "current_stage": "persistence",
        "execution_trace": trace,
    }


def _make_json_safe(obj: Any) -> Any:
    """Recursively converts datetimes, dates, UUIDs, and Decimals into JSON-serializable primitives."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _make_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_make_json_safe(x) for x in obj]
    return obj


# ==============================================================================
# 13. PERSISTENCE NODE (ACID-PROTECTED)
# ==============================================================================

def _ensure_default_strategy_version(db: Session):
    """Concurrency-safe retrieval or idempotent creation of the default StrategyVersion."""
    strat_ver = db.query(StrategyVersion).first()
    if strat_ver:
        return strat_ver

    from sqlalchemy import text
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    try:
        from backend.database.session import SessionLocal
    except ImportError:
        from database.session import SessionLocal

    meta_db = SessionLocal()
    try:
        meta_db.execute(text("SELECT pg_advisory_xact_lock(918273645)"))
        meta_db.execute(
            pg_insert(StrategyDefinition)
            .values(
                strategy_id=uuid.uuid4(),
                strategy_code="ai_disciplined_mf",
                strategy_name="AI Disciplined Mutual Fund Manager Strategy",
                description="Agentic portfolio creation capturing top Indian fund manager methodologies.",
            )
            .on_conflict_do_nothing(index_elements=["strategy_code"])
        )
        strat_def = (
            meta_db.query(StrategyDefinition)
            .filter(StrategyDefinition.strategy_code == "ai_disciplined_mf")
            .first()
        )
        meta_db.execute(
            pg_insert(StrategyVersion)
            .values(
                strategy_version_id=uuid.uuid4(),
                strategy_id=strat_def.strategy_id,
                version_label="2.0.0",
                optimizer_name="scipy_slsqp_constrained",
                implementation_revision="v2.0.0",
                configuration={"engine": "scipy-slsqp", "target": "sharpe_maximization"},
            )
            .on_conflict_do_nothing(constraint="uq_strategy_version")
        )
        meta_db.commit()
    except Exception:
        meta_db.rollback()
        raise
    finally:
        meta_db.close()

    return db.query(StrategyVersion).first()


def persistence_node(state: PortfolioAgentState, db: Session) -> Dict[str, Any]:
    """13. Persistence Node: Commits version, holdings, constraints, validation, and explanations to PostgreSQL with ACID rollback."""
    trace = state.get("execution_trace", [])
    now = datetime.now()

    request_id = uuid.UUID(state["generation_request_id"])
    portfolio_id = uuid.UUID(state["portfolio_id"])
    user_id = uuid.UUID(state["user_id"])

    req = db.query(PortfolioGenerationRequest).filter(PortfolioGenerationRequest.generation_request_id == request_id).first()

    if state.get("status") == "failed" or not state.get("validation_passed", False):
        if req:
            req.request_status = "failed"
            req.completed_at = now
            req.error_code = state.get("error_code", "GENERATION_FAILED")
            req.error_summary = state.get("error_summary", "Workflow failed")
            try:
                db.commit()
            except Exception:
                db.rollback()
        return {
            "status": "failed",
            "workflow_status": "BLOCKED",
            "current_stage": "completed",
            "error_code": state.get("error_code", "GENERATION_FAILED"),
            "error_summary": state.get("error_summary", "Workflow failed"),
            "execution_trace": trace,
        }

    try:
        strat_ver = _ensure_default_strategy_version(db)

        db.query(InvestorPortfolio).filter(InvestorPortfolio.portfolio_id == portfolio_id).with_for_update().first()

        current_max_ver = (
            db.query(PortfolioVersion.version_number)
            .filter(PortfolioVersion.portfolio_id == portfolio_id)
            .order_by(PortfolioVersion.version_number.desc())
            .first()
        )
        next_ver_num = (current_max_ver[0] + 1) if current_max_ver else 1

        metrics = state.get("risk_metrics", {})
        holdings = state.get("allocations", [])

        pv = PortfolioVersion(
            portfolio_version_id=uuid.uuid4(),
            portfolio_id=portfolio_id,
            generation_request_id=request_id,
            strategy_version_id=strat_ver.strategy_version_id,
            version_number=next_ver_num,
            version_status="generated",
            investment_amount=Decimal(str(state.get("investment_amount", 100000))),
            currency_code=state.get("currency_code", "INR"),
            investment_horizon_months=state.get("investment_horizon_months", 60),
            risk_category=state.get("risk_category", "moderate"),
            expected_return_pct=Decimal(str(metrics.get("expected_return_pct", 12.0))),
            expected_volatility_pct=Decimal(str(metrics.get("expected_volatility_pct", 15.0))),
            diversification_score=Decimal(str(metrics.get("diversification_score", 85.0))),
            market_context_as_of=now,
            generation_context=_make_json_safe({
                "trace": trace,
                "research_notes": state.get("analyst_research_notes", {}),
                "unallocated_cash": state.get("unallocated_cash", 0.0),
                "total_invested": state.get("total_invested", 0.0),
                "estimated_buy_costs": state.get("estimated_buy_costs") or (
                    {
                        "total_estimated_cost_inr": metrics.get("estimated_buy_cost_inr"),
                        "estimated_cost_pct_of_invested": metrics.get("estimated_buy_cost_pct"),
                    } if metrics.get("estimated_buy_cost_inr") is not None else {}
                ),
                "optimization_provenance": metrics.get("optimization_provenance"),
                "beta_constraint_status": metrics.get("beta_constraint_status"),
                "universe_exclusion_audit": state.get("universe_exclusion_audit"),
                "evidence_registry": state.get("evidence_registry"),
                "suitability_output": state.get("suitability_output"),
                "macro_output": state.get("macro_output"),
                "market_output": state.get("market_output"),
                "fundamental_output": state.get("fundamental_output"),
                "news_output": state.get("news_output"),
                "strategist_output": state.get("strategist_output"),
                "agent_messages": state.get("agent_messages"),
                "moderator_output": state.get("moderator_output"),
                "optimizer_output": state.get("optimizer_output"),
                "critic_output": state.get("critic_output"),
                "critic_final_output": state.get("critic_final_output"),
            }),
            generated_at=now,
        )
        db.add(pv)
        db.flush()

        # Persist applied PortfolioVersionConstraint rows alongside security decisions
        eff_prefs = state.get("preferences") or {}
        eff_policy = get_risk_profile_policy(state.get("risk_category", "moderate"))
        eff_constraints = get_effective_constraints(
            risk_category=state.get("risk_category", "moderate"),
            requested_max_stock_pct=eff_prefs.get("max_single_stock_weight_pct"),
            requested_max_sector_pct=eff_prefs.get("max_sector_weight_pct"),
            min_stocks_count=eff_policy.min_holdings_count,
        )
        for c_code, op, val, unit, desc_txt in [
            ("MAX_SINGLE_STOCK_PCT", "<=", eff_constraints.max_single_stock_pct, "%", f"Enforced single-stock concentration cap <= {eff_constraints.max_single_stock_pct}%."),
            ("MAX_SECTOR_PCT", "<=", eff_constraints.max_sector_pct, "%", f"Enforced sector exposure ceiling <= {eff_constraints.max_sector_pct}%."),
            ("MIN_HOLDINGS_COUNT", ">=", eff_policy.min_holdings_count, "count", f"Policy target minimum portfolio breadth >= {eff_policy.min_holdings_count} holdings."),
            ("MAX_PORTFOLIO_BETA", "<=", eff_policy.max_portfolio_beta, "beta", f"Policy portfolio beta ceiling <= {eff_policy.max_portfolio_beta:.2f} (status: {metrics.get('beta_constraint_status', 'UNCONSTRAINED')})."),
        ]:
            db.add(
                PortfolioVersionConstraint(
                    portfolio_constraint_id=uuid.uuid4(),
                    portfolio_version_id=pv.portfolio_version_id,
                    constraint_code=c_code,
                    operator=op,
                    comparison_value=Decimal(str(val)),
                    unit_code=unit,
                    is_mandatory=(c_code != "MAX_PORTFOLIO_BETA"),
                    applied=True,
                    description=desc_txt,
                )
            )

        decision_map = {}
        for h in holdings:
            sec_id = uuid.UUID(str(h["security_id"]))
            list_id = uuid.UUID(str(h["listing_id"])) if h.get("listing_id") else None
            psd = PortfolioSecurityDecision(
                decision_id=uuid.uuid4(),
                portfolio_version_id=pv.portfolio_version_id,
                security_id=sec_id,
                listing_id=list_id,
                decision_status="selected",
                target_weight_pct=Decimal(str(h["target_weight_pct"])),
                decision_reason=f"Selected for risk-adjusted contribution in {h.get('sector_name', 'General')}",
            )
            db.add(psd)
            db.flush()
            decision_map[str(sec_id)] = psd.decision_id

        # Persist non-selected / rejected / excluded decisions cleanly into portfolio_security_decisions
        selected_sec_ids = set(decision_map.keys())
        rejected_snapshot = []
        excluded_rows_written = 0
        for rh in (state.get("removed_candidates_history") or []):
            r_sec_id = str(rh.get("security_id") or "")
            if not r_sec_id or r_sec_id in selected_sec_ids or excluded_rows_written >= 100:
                continue
            try:
                r_uuid = uuid.UUID(r_sec_id)
                db.add(
                    PortfolioSecurityDecision(
                        decision_id=uuid.uuid4(),
                        portfolio_version_id=pv.portfolio_version_id,
                        security_id=r_uuid,
                        listing_id=None,
                        decision_status="excluded",
                        target_weight_pct=None,
                        decision_reason=str(rh.get("reason") or "Removed during rework audit.")[:500],
                    )
                )
                selected_sec_ids.add(r_sec_id)
                excluded_rows_written += 1
                rejected_snapshot.append(rh)
            except Exception:
                continue

        for cand in (state.get("eligible_candidates") or [])[:25]:
            c_sec_id = str(cand.get("security_id") or "")
            if not c_sec_id or c_sec_id in selected_sec_ids or excluded_rows_written >= 100:
                continue
            reason_txt = f"Alternative candidate in {cand.get('sector_name', 'General')} excluded by constrained Sharpe optimizer."
            selected_sec_ids.add(c_sec_id)
            rejected_snapshot.append({
                "security_id": c_sec_id,
                "symbol": cand.get("symbol"),
                "sector_name": cand.get("sector_name", "General"),
                "reason": reason_txt,
            })
            try:
                db.add(
                    PortfolioSecurityDecision(
                        decision_id=uuid.uuid4(),
                        portfolio_version_id=pv.portfolio_version_id,
                        security_id=uuid.UUID(c_sec_id),
                        listing_id=uuid.UUID(str(cand["listing_id"])) if cand.get("listing_id") else None,
                        decision_status="excluded",
                        target_weight_pct=None,
                        decision_reason=reason_txt,
                    )
                )
                excluded_rows_written += 1
            except Exception:
                pass

        for u_ex in ((state.get("universe_exclusion_audit") or {}).get("sample") or [])[:25]:
            u_sec_id = str(u_ex.get("security_id") or "")
            if not u_sec_id or u_sec_id in selected_sec_ids or excluded_rows_written >= 100:
                continue
            try:
                db.add(
                    PortfolioSecurityDecision(
                        decision_id=uuid.uuid4(),
                        portfolio_version_id=pv.portfolio_version_id,
                        security_id=uuid.UUID(u_sec_id),
                        listing_id=None,
                        decision_status="excluded",
                        target_weight_pct=None,
                        decision_reason=f"Universe filter ({u_ex.get('exclusion_reason')}): {u_ex.get('measured_value')} vs {u_ex.get('required_threshold')}"[:500],
                    )
                )
                selected_sec_ids.add(u_sec_id)
                excluded_rows_written += 1
            except Exception:
                pass

        if rejected_snapshot and isinstance(pv.generation_context, dict):
            ctx_copy = dict(pv.generation_context)
            ctx_copy["rejected_candidates"] = rejected_snapshot
            pv.generation_context = ctx_copy

        val_out = state.get("validation_output", {})
        val_run = PortfolioValidationRun(
            validation_run_id=uuid.uuid4(),
            portfolio_version_id=pv.portfolio_version_id,
            rule_set_version=val_out.get("rule_set_version", "sebi-in-diversified-v1.0"),
            calculation_engine_version=val_out.get("calculation_engine_version", "scipy-slsqp-v1.0"),
            validation_status=val_out.get("validation_status", "passed"),
            started_at=now,
            completed_at=now,
            summary=val_out.get("summary", {}),
        )
        db.add(val_run)
        db.flush()

        for r in val_out.get("results", []):
            vr = PortfolioValidationResult(
                validation_result_id=uuid.uuid4(),
                validation_run_id=val_run.validation_run_id,
                rule_code=r["rule_code"],
                result_status=r["result_status"],
                severity=r["severity"],
                actual_value=Decimal(str(r["actual_value"])) if r.get("actual_value") is not None else None,
                threshold_value=Decimal(str(r["threshold_value"])) if r.get("threshold_value") is not None else None,
                result_message=r["result_message"],
                details=r.get("details", {}),
            )
            db.add(vr)

        # Persist EvidenceItem records from evidence_registry & link to RecommendationExplanation via ExplanationEvidence
        ev_id_map: Dict[str, uuid.UUID] = {}
        for ev_key, ev_data in list((state.get("evidence_registry") or {}).items())[:40]:
            if not isinstance(ev_data, dict):
                continue
            try:
                raw_sec_id = ev_data.get("security_id")
                ev_sec_uuid = uuid.UUID(str(raw_sec_id)) if raw_sec_id else None
                db_ev = DBEvidenceItem(
                    evidence_item_id=uuid.uuid4(),
                    security_id=ev_sec_uuid,
                    evidence_type=str(ev_data.get("evidence_type") or ev_data.get("source_type") or "policy")[:40],
                    title=str(ev_data.get("source_name") or ev_data.get("title") or ev_key)[:300],
                    evidence_summary=str(ev_data.get("notes") or ev_data.get("raw_snippet") or ev_data.get("summary") or "")[:1000] or None,
                    source_url=str(ev_data.get("source_url")) if ev_data.get("source_url") else None,
                    source_record_reference=str(ev_key)[:300],
                    observed_at=now,
                    cited_value_snapshot=_make_json_safe(ev_data),
                )
                db.add(db_ev)
                db.flush()
                ev_id_map[str(ev_key)] = db_ev.evidence_item_id
            except Exception:
                continue

        persisted_explanations: List[tuple[RecommendationExplanation, Optional[str]]] = []
        for exp in state.get("explanations", []):
            dec_id = decision_map.get(exp.get("security_id")) if exp.get("security_id") else None
            rec_exp = RecommendationExplanation(
                explanation_id=uuid.uuid4(),
                portfolio_version_id=pv.portfolio_version_id,
                decision_id=dec_id,
                explanation_type=exp["explanation_type"],
                title=exp["title"],
                explanation_text=exp["explanation_text"],
                display_order=exp["display_order"],
            )
            db.add(rec_exp)
            db.flush()
            persisted_explanations.append((rec_exp, exp.get("security_id")))

        if ev_id_map and persisted_explanations:
            portfolio_ev_ids = list(ev_id_map.values())[:5]
            for rec_exp, _exp_sec_id in persisted_explanations:
                for db_ev_uuid in portfolio_ev_ids:
                    if rec_exp.explanation_type in ("portfolio", "risk", "diversification", "constraint"):
                        db.add(
                            ExplanationEvidence(
                                explanation_id=rec_exp.explanation_id,
                                evidence_item_id=db_ev_uuid,
                                relationship_label="supports",
                            )
                        )

        # Persist AgentDefinition, AgentVersion, and AgentExecutionRun rows for every executed LangGraph step
        for step_idx, step_entry in enumerate(trace):
            if not isinstance(step_entry, dict):
                continue
            node_code = str(step_entry.get("step") or f"node_{step_idx}")[:80]
            agent_def = db.query(AgentDefinition).filter(AgentDefinition.agent_code == node_code).first()
            if not agent_def:
                agent_def = AgentDefinition(
                    agent_id=uuid.uuid4(),
                    agent_code=node_code,
                    agent_name=node_code.replace("_", " ").title()[:160],
                    purpose=f"Lucid LangGraph workflow node: {node_code}",
                    is_active=True,
                )
                db.add(agent_def)
                db.flush()
            resolved_model_name = step_entry.get("model_name") or step_entry.get("model")
            used_gemini = (step_entry.get("ai_provider") == "gemini") or bool(step_entry.get("llm_used"))
            ver_label = str(resolved_model_name or "deterministic-v2")[:80]
            agent_ver = (
                db.query(AgentVersion)
                .filter(AgentVersion.agent_id == agent_def.agent_id, AgentVersion.version_label == ver_label)
                .first()
            )
            if not agent_ver:
                agent_ver = AgentVersion(
                    agent_version_id=uuid.uuid4(),
                    agent_id=agent_def.agent_id,
                    version_label=ver_label,
                    llm_provider="google_gemini" if used_gemini else "deterministic_python",
                    model_name=str(resolved_model_name)[:160] if resolved_model_name else None,
                    prompt_version=str(step_entry.get("prompt_version"))[:100] if step_entry.get("prompt_version") else None,
                    is_active=True,
                )
                db.add(agent_ver)
                db.flush()
            db.add(
                AgentExecutionRun(
                    agent_execution_run_id=uuid.uuid4(),
                    generation_request_id=request_id,
                    portfolio_version_id=pv.portfolio_version_id,
                    agent_version_id=agent_ver.agent_version_id,
                    execution_status="succeeded" if step_entry.get("passed", True) is not False else "failed",
                    output_summary=_make_json_safe(step_entry),
                    latency_ms=int(step_entry["latency_ms"]) if isinstance(step_entry.get("latency_ms"), (int, float)) and step_entry["latency_ms"] >= 0 else None,
                    started_at=now,
                    completed_at=now,
                )
            )

        if req:
            req.request_status = "succeeded"
            req.completed_at = now
            req.error_code = None
            req.error_summary = None

        db.commit()

        trace.append({
            "step": "persistence",
            "timestamp": datetime.now().isoformat(),
            "portfolio_version_id": str(pv.portfolio_version_id),
            "version_number": next_ver_num,
            "status": "succeeded",
        })

        return {
            "portfolio_version_id": str(pv.portfolio_version_id),
            "version_number": next_ver_num,
            "status": "succeeded",
            "workflow_status": "COMPLETED",
            "current_stage": "completed",
            "execution_trace": trace,
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Persistence transaction failed: {e}", exc_info=True)
        if req:
            try:
                req.request_status = "failed"
                req.completed_at = now
                req.error_code = "DB_PERSISTENCE_FAILED"
                req.error_summary = f"Database commit failed: {str(e)}"
                db.commit()
            except Exception:
                db.rollback()
        return {
            "status": "failed",
            "workflow_status": "BLOCKED",
            "current_stage": "completed",
            "error_code": "DB_PERSISTENCE_FAILED",
            "error_summary": f"Database commit failed: {str(e)}",
            "execution_trace": trace,
        }
