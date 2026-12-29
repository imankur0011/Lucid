# What this file is for: Pure-Python suitability brain that keeps risk tolerance separate from
# risk capacity, spots missing or clashing answers, builds follow-up questions, and merges updates.
"""
Deterministic Investor Suitability, Risk Separation, Completeness, Clarification,
Questionnaire Resolution, Continuation, and Profile-Diff Engine.

Enforces strict separation:
- Risk Tolerance (psychological comfort with volatility & losses)
- Risk Capacity (objective financial ability to absorb loss: horizon, emergency reserve, liquidity)
- Risk Requirement (return/risk posture implied by financial objective & timeframe)

Missing or insufficient risk information yields `UNASSESSED` + `pending_insufficient_data`,
NEVER a fabricated default like 'moderate' or 'Conservative'.
"""

from __future__ import annotations

import re
from typing import Dict, Any, List, Optional, Tuple, Set
from sqlalchemy.orm import Session

try:
    from backend.models import RiskQuestion, AppUser, UserProfile, RiskAssessment, FinancialGoal
    from backend.schemas.nlp_profile import (
        ExtractionStatus,
        ValidationStatus,
        FieldCompletenessStatus,
        ContributionType,
        ContributionFrequency,
        CapitalAvailabilityStatus,
        HorizonCategory,
        RiskCategoryEnum,
        SectorPreferenceMode,
        ProfileCompletionStatus,
        RiskAssessmentStatus,
        ExtractedFieldMeta,
        ExtractedCapitalDetails,
        ExtractedRiskDetails,
        ExtractedGoalItem,
        ExtractedInvestorExperience,
        ExtractedPersonalDetails,
        ExtractedInvestmentPreferences,
        MappedQuestionnaireAnswerItem,
        ContradictionItem,
        ClarificationQuestionItem,
        SavedProfileDiffItem,
        StructuredInvestorProfile,
    )
    from backend.portfolio_engine.nlp_normalizers import CANONICAL_SECTORS, extract_experience_years
except ImportError:
    from models import RiskQuestion, AppUser, UserProfile, RiskAssessment, FinancialGoal
    from schemas.nlp_profile import (
        ExtractionStatus,
        ValidationStatus,
        FieldCompletenessStatus,
        ContributionType,
        ContributionFrequency,
        CapitalAvailabilityStatus,
        HorizonCategory,
        RiskCategoryEnum,
        SectorPreferenceMode,
        ProfileCompletionStatus,
        RiskAssessmentStatus,
        ExtractedFieldMeta,
        ExtractedCapitalDetails,
        ExtractedRiskDetails,
        ExtractedGoalItem,
        ExtractedInvestorExperience,
        ExtractedPersonalDetails,
        ExtractedInvestmentPreferences,
        MappedQuestionnaireAnswerItem,
        ContradictionItem,
        ClarificationQuestionItem,
        SavedProfileDiffItem,
        StructuredInvestorProfile,
    )
    from portfolio_engine.nlp_normalizers import CANONICAL_SECTORS, extract_experience_years


CATEGORY_RANKS: Dict[RiskCategoryEnum, int] = {
    RiskCategoryEnum.VERY_CONSERVATIVE: 1,
    RiskCategoryEnum.CONSERVATIVE: 2,
    RiskCategoryEnum.MODERATE: 3,
    RiskCategoryEnum.GROWTH: 4,
    RiskCategoryEnum.AGGRESSIVE: 5,
}
RANK_TO_CATEGORY: Dict[int, RiskCategoryEnum] = {v: k for k, v in CATEGORY_RANKS.items()}
TARGET_VOL_BY_CATEGORY: Dict[RiskCategoryEnum, float] = {
    RiskCategoryEnum.VERY_CONSERVATIVE: 7.5,
    RiskCategoryEnum.CONSERVATIVE: 10.5,
    RiskCategoryEnum.MODERATE: 14.0,
    RiskCategoryEnum.GROWTH: 18.5,
    RiskCategoryEnum.AGGRESSIVE: 24.0,
}


# Reads the user's investing experience and knowledge level (keeps it blank if not stated).
def extract_experience_from_text(text: str) -> Tuple[ExtractedInvestorExperience, FieldCompletenessStatus]:
    """Extracts investment experience & duration strictly from explicit evidence; never equates age to experience."""
    lower = text.lower()
    exp_years, exp_years_span = extract_experience_years(text)
    has_no_experience = any(
        p in lower
        for p in [
            "no experience", "no prior experience", "no prior investment experience",
            "no previous experience", "zero experience", "never invested", "first time", "first-time",
            "new to", "novice", "beginner", "limited experience", "minimal experience",
            "no knowledge", "little to no experience",
            "don't know much about stocks", "do not know much about stocks", "inexperienced",
            "fd only", "only bank fds", "only deposits", "only fixed deposit",
            "bank deposits only", "no previous investment",
        ]
    )
    has_experienced = any(
        w in lower
        for w in [
            "experienced", "actively trade", "direct equity", "direct stocks",
            "seasoned", "advanced", "fund manager", "portfolio manager", "institutional investor",
        ]
    ) or (exp_years is not None and exp_years >= 5.0)
    has_intermediate = (
        any(
            w in lower
            for w in [
                "invest in mutual fund", "have mutual fund", "some experience",
                "invested before", "intermediate", "familiar with stocks",
            ]
        )
        or (any(w in lower for w in ["mutual fund", "mutual funds", "index fund", "sips"]) and not has_no_experience)
        or (exp_years is not None and 1.0 <= exp_years < 5.0)
    )
    # Chronological correction ("initially beginner, now experienced") -> look at tail if present
    corr = re.split(r"\b(?:but\s+now|now\s+i)\b", lower)
    if len(corr) > 1 and any(k in corr[-1] for k in ["beginner", "intermediate", "experienced"]):
        return extract_experience_from_text(corr[-1])

    if has_no_experience or (exp_years is not None and exp_years < 1.0):
        return (
            ExtractedInvestorExperience(
                experience_level="beginner",
                knowledge_level="basic",
                experience_years=exp_years,
                source_span=exp_years_span or "Explicit beginner / no-prior-equity-experience phrase",
            ),
            FieldCompletenessStatus.PROVIDED,
        )
    if has_experienced:
        return (
            ExtractedInvestorExperience(
                experience_level="experienced",
                knowledge_level="advanced",
                experience_years=exp_years,
                source_span=exp_years_span or "Explicit experienced / direct-equity phrase",
            ),
            FieldCompletenessStatus.PROVIDED,
        )
    if has_intermediate:
        return (
            ExtractedInvestorExperience(
                experience_level="intermediate",
                knowledge_level="intermediate",
                experience_years=exp_years,
                source_span=exp_years_span or "Explicit intermediate / mutual-fund experience phrase",
            ),
            FieldCompletenessStatus.PROVIDED,
        )
    return (
        ExtractedInvestorExperience(experience_level="unspecified", knowledge_level="unspecified", experience_years=None, source_span=None),
        FieldCompletenessStatus.NOT_PROVIDED,
    )


# Pulls emergency-fund status (full/partial/none) and any near-term cash needs from text.
def extract_emergency_and_liquidity(text: str) -> Tuple[str, Optional[float], Optional[int], Optional[str], Optional[str]]:
    """Extracts emergency reserve status, months covered, liquidity timeframe, and source span."""
    lower = text.lower()
    m_match = re.search(
        r"\b(\d+(?:\.\d+)?)\s*[-\s]*months?\s*(?:emergency|reserve|living|savings|fund|buffer)\b",
        lower,
    )
    months_mentioned = float(m_match.group(1)) if m_match else None

    has_1yr_savings = bool(
        re.search(r"\b1\s*years?\s+(?:of\s+)?(?:living\s+expenses|emergency|savings|reserve)\b", lower)
    )
    if has_1yr_savings and months_mentioned is None:
        months_mentioned = 12.0

    has_no_emergency = any(
        w in lower
        for w in [
            "no emergency", "zero emergency", "without emergency", "haven't saved emergency",
            "no backup", "no reserve", "do not have any emergency", "don't have any emergency",
            "not have an emergency", "not have any emergency", "no emergency fund",
        ]
    )
    has_partial_emergency = (
        any(w in lower for w in ["1 month", "2 months", "3 months", "4 months", "partial emergency", "some reserve", "small emergency"])
        or bool(re.search(r"\b[1-4]\s*[-\s]*months?\s*(?:emergency|reserve|living|savings|fund|buffer)", lower))
        or (months_mentioned is not None and 0 < months_mentioned < 6)
    )
    has_full_emergency = (
        any(
            w in lower
            for w in [
                "6 months", "6-month", "6+ months", "8 months", "8-month", "9 months", "9-month",
                "full emergency", "have emergency fund", "emergency fund covering",
                "12 months", "dedicated emergency", "adequate emergency",
            ]
        )
        or has_1yr_savings
        or bool(re.search(r"\b(?:full\s*)?([6-9]|\d{2})\s*[-\s]*months?\s*(?:emergency|reserve|living|savings|fund|buffer)", lower))
        or (months_mentioned is not None and months_mentioned >= 6)
    )

    if has_no_emergency:
        emg_status = "none"
        loss_months = 0.0
        span = "No emergency reserve indicated"
    elif has_partial_emergency:
        emg_status = "partial"
        loss_months = months_mentioned if months_mentioned is not None else 3.0
        span = m_match.group(0) if m_match else "Partial emergency reserve"
    elif has_full_emergency:
        emg_status = "full"
        loss_months = months_mentioned if months_mentioned is not None else 6.0
        span = m_match.group(0) if m_match else "Full emergency reserve"
    else:
        emg_status = "unspecified"
        loss_months = None
        span = None

    # Liquidity constraints ("may need money within 1 year", "need liquidity in 6 months")
    liq_months: Optional[int] = None
    liq_notes: Optional[str] = None
    m_liq = re.search(
        r"\b(?:may\s+need|need|require|withdraw)\s+(?:the\s+)?(?:money|funds|cash|liquidity)\s+(?:within|in|before)\s+(\d+)\s*(months?|years?|yrs?)\b",
        lower,
    )
    if m_liq:
        val = int(m_liq.group(1))
        liq_months = val * 12 if "y" in m_liq.group(2) else val
        liq_notes = m_liq.group(0).strip()
    elif any(p in lower for p in ["immediate liquidity", "need liquidity soon", "short-term liquidity"]):
        liq_months = 6
        liq_notes = "Immediate/short-term liquidity requested"

    return emg_status, loss_months, liq_months, liq_notes, span


# Spots conflicting wishes (for example, 'high returns with zero risk' or a short risky goal).
def detect_contradictions(
    text: str,
    *,
    horizon_months: Optional[int] = None,
    stated_tolerance: Optional[RiskCategoryEnum] = None,
    emergency_fund_status: str = "unspecified",
    liquidity_needed_months: Optional[int] = None,
    experience_level: str = "unspecified",
    max_single_stock_pct: Optional[float] = None,
    has_long_term_goal: bool = False,
) -> List[ContradictionItem]:
    """Detects financial, horizon-liquidity, tolerance-capacity, and experience contradictions."""
    clean = text.lower()
    contradictions: List[ContradictionItem] = []

    has_high_returns = any(
        w in clean for w in ["high return", "highest return", "maximum return", "aggressive return", "beat the market"]
    )
    has_zero_risk = any(
        w in clean for w in ["no risk", "zero risk", "without losing money", "cannot afford to lose", "cannot lose", "protect all capital"]
    )
    if has_high_returns and has_zero_risk:
        contradictions.append(
            ContradictionItem(
                conflict_code="CONFLICT_HIGH_RETURNS_ZERO_RISK",
                title="Conflicting Risk-Return Expectations",
                description="You indicated a desire for high returns while stating an unwillingness or inability to bear investment losses.",
                conflicting_elements=["High return expectation", "Zero loss / zero risk"],
                suggested_tradeoff_resolution="Higher expected returns in equities require enduring temporary drawdowns. Would you prefer a Moderate/Growth strategy or a Conservative capital-preservation posture?",
            )
        )

    # Conflict 2: Short horizon or immediate liquidity vs Aggressive/Long-term growth
    if (horizon_months is not None and horizon_months < 18) or (liquidity_needed_months is not None and liquidity_needed_months <= 12):
        if stated_tolerance in (RiskCategoryEnum.AGGRESSIVE, RiskCategoryEnum.GROWTH) or has_long_term_goal or "long-term return" in clean or "long term return" in clean:
            contradictions.append(
                ContradictionItem(
                    conflict_code="CONFLICT_SHORT_HORIZON_HIGH_RISK",
                    title="Time Horizon & Liquidity Conflict",
                    description="You mentioned needing liquidity or investing for a short horizon alongside long-term or high-growth return expectations.",
                    conflicting_elements=[
                        f"Horizon / liquidity: {liquidity_needed_months or horizon_months} months",
                        f"Growth / return posture: {(stated_tolerance.value if stated_tolerance else 'long-term returns')}",
                    ],
                    suggested_tradeoff_resolution="Equities can decline significantly over <24 months. Please clarify whether this capital is truly committed for 3+ years or needs lower-volatility protection.",
                )
            )

    # Conflict 3: Psychological risk comfort ("don't mind volatility") vs financial loss inability ("cannot afford to lose capital")
    comfortable_vol = any(p in clean for p in ["don't mind volatility", "do not mind volatility", "comfortable with volatility", "okay with swings"])
    cannot_afford_loss = any(p in clean for p in ["cannot afford to lose", "can't afford to lose", "cannot lose capital"])
    if comfortable_vol and cannot_afford_loss:
        contradictions.append(
            ContradictionItem(
                conflict_code="CONFLICT_TOLERANCE_VS_CAPACITY",
                title="Risk Tolerance Exceeds Financial Loss Capacity",
                description="You are comfortable with market fluctuations psychologically, but financially cannot afford capital losses.",
                conflicting_elements=["Volatility comfort", "Zero financial loss capacity"],
                suggested_tradeoff_resolution="Fiduciary suitability prioritizes financial capacity over emotional risk appetite. Confirm whether capital protection should cap the strategy to Conservative.",
            )
        )

    # Conflict 4: Inexperienced investor requesting high single-stock concentration (>25%)
    if experience_level == "beginner" and max_single_stock_pct is not None and max_single_stock_pct > 25.0:
        contradictions.append(
            ContradictionItem(
                conflict_code="CONFLICT_BEGINNER_HIGH_CONCENTRATION",
                title="Beginner Experience vs Concentrated Equity Limit",
                description=f"Requested {max_single_stock_pct:.0f}% single-stock exposure exceeds Lucid's 25% prudent ceiling for retail portfolios.",
                conflicting_elements=["Beginner experience", f"{max_single_stock_pct:.0f}% single-stock concentration"],
                suggested_tradeoff_resolution="Lucid caps individual stocks at <=25% (and recommends <=15% for beginners). Confirm using diversified concentration guardrails.",
            )
        )

    return contradictions


# Finds how comfortable the user says they feel with market ups and downs.
def _extract_stated_risk_tolerance(text: str) -> Tuple[Optional[str], RiskCategoryEnum, Optional[float], Optional[str]]:
    """Extracts ONLY explicitly stated psychological risk tolerance / drawdown comfort. Never infers from age/job/capital."""
    lower = text.lower()
    # Handle explicit chronological self-correction ("initially wanted high growth, but now prefer capital preservation")
    corr = re.split(r"\b(?:but\s+now|now\s+i|instead|actually|changed\s+my\s+mind\s+to)\b", lower)
    target = corr[-1] if len(corr) > 1 and any(
        w in corr[-1] for w in ["risk", "conservative", "moderate", "growth", "aggressive", "preservation", "volatility", "safe"]
    ) else lower

    patterns = [
        (["very conservative", "cannot lose", "don't want to lose money", "do not want to lose money", "cannot afford to lose", "no loss", "zero risk", "no risk", "capital preservation", "protect all capital"],
         RiskCategoryEnum.VERY_CONSERVATIVE, 20.0, "Very Conservative (Capital Preservation)"),
        (["conservative", "low risk", "lower volatility", "low volatility", "safety first", "defensive", "stable returns", "something safe", "safe returns", "uncomfortable with market fluctuations", "uncomfortable with volatility"],
         RiskCategoryEnum.CONSERVATIVE, 38.0, "Conservative (Low Volatility)"),
        (["moderately aggressive"],
         RiskCategoryEnum.GROWTH, 78.0, "Growth (Capital Compounding)"),
        (["moderate", "balanced", "medium risk", "moderate risk"],
         RiskCategoryEnum.MODERATE, 60.0, "Moderate (Balanced Growth)"),
        (["aggressive", "maximum return", "high risk", "alpha", "risk seeker", "high drawdown tolerance"],
         RiskCategoryEnum.AGGRESSIVE, 92.0, "Aggressive (High Return Seeking)"),
        (["growth", "high growth", "wealth compounding"],
         RiskCategoryEnum.GROWTH, 78.0, "Growth (Capital Compounding)"),
    ]
    # Check specific compound tiers BEFORE generic substrings ('moderately aggressive' before 'moderate',
    # 'aggressive' before 'growth' so 'aggressive growth' -> AGGRESSIVE), and guard against negations.
    negation_guards = re.compile(
        r"\b(?:not|no|never|avoid|don't\s+want|do\s+not\s+want|without)\s+(?:be(?:ing)?\s+|too\s+)?$"
    )
    for phrases, cat, score, label in patterns:
        for ph in phrases:
            for m in re.finditer(r"\b" + re.escape(ph) + r"\b", target):
                prefix = target[max(0, m.start() - 28):m.start()]
                if negation_guards.search(prefix):
                    continue
                return label, cat, score, ph
    return None, RiskCategoryEnum.UNASSESSED, None, None


# Calculates risk tolerance and risk capacity separately using rules—never lets the LLM decide
# the risk tier, and leaves it unassessed when key information is missing.
def evaluate_separated_risk_assessment(
    *,
    text: str,
    horizon_months: Optional[int],
    goals: List[ExtractedGoalItem],
    emergency_fund_status: str,
    loss_capacity_emergency_months: Optional[float],
    liquidity_needed_months: Optional[int],
    liquidity_notes: Optional[str],
    experience_level: str,
    max_single_stock_pct: Optional[float],
) -> Tuple[ExtractedRiskDetails, List[ContradictionItem], bool]:
    """
    Deterministically computes separated:
    1. Risk Tolerance (stated psychological posture)
    2. Risk Capacity (horizon + emergency reserve + liquidity resilience)
    3. Risk Requirement (implied by stated goals & horizon)
    Returns (ExtractedRiskDetails, contradictions, safety_education_needed).
    """
    stated_label, tol_cat, tol_score, _ = _extract_stated_risk_tolerance(text)
    fiduciary_safeguards: List[str] = []
    safety_education_needed = False

    if any(w in text.lower() for w in ["something safe", "safe returns", "guarantee", "don't want to lose money", "zero risk"]):
        safety_education_needed = True
        fiduciary_safeguards.append(
            "Equity Risk Disclosure: All listed equities involve market price fluctuations and temporary drawdowns; no return or capital guarantee applies."
        )

    # Suitability Knowledge Cap (matches risk_assessments.py Rule 3):
    # Beginner cannot be classified Aggressive based on wish alone (caps tolerance rank at Moderate/3 for suitability)
    effective_tol_rank = CATEGORY_RANKS.get(tol_cat)
    if experience_level == "beginner" and tol_cat in (RiskCategoryEnum.AGGRESSIVE, RiskCategoryEnum.GROWTH):
        fiduciary_safeguards.append(
            "Beginner Suitability Guardrail: Inexperienced investors cannot be assigned an unconstrained Aggressive/Growth equity posture without verified downside capacity and education."
        )
        effective_tol_rank = min(effective_tol_rank or 3, 3)

    # 2. Risk Capacity Evaluation
    cap_cat = RiskCategoryEnum.UNASSESSED
    cap_status = "unknown"
    cap_score: Optional[float] = None

    effective_horizon = liquidity_needed_months if liquidity_needed_months is not None else horizon_months

    if emergency_fund_status == "unspecified" and horizon_months is None and liquidity_needed_months is None:
        cap_status = "unknown"
        cap_cat = RiskCategoryEnum.UNASSESSED
    elif emergency_fund_status == "none":
        cap_status = "low"
        cap_cat = RiskCategoryEnum.VERY_CONSERVATIVE if (effective_horizon is not None and effective_horizon < 12) else RiskCategoryEnum.CONSERVATIVE
        cap_score = 22.0
        if tol_cat in (RiskCategoryEnum.MODERATE, RiskCategoryEnum.GROWTH, RiskCategoryEnum.AGGRESSIVE):
            fiduciary_safeguards.append(
                "Zero emergency reserve detected: Financial risk capacity capped to CONSERVATIVE under loss-protection suitability rules (10.0% Target Volatility)."
            )
    elif effective_horizon is not None and effective_horizon < 12:
        cap_status = "low"
        cap_cat = RiskCategoryEnum.CONSERVATIVE
        cap_score = 32.0
        fiduciary_safeguards.append(
            "Short horizon/liquidity need (<12 months) caps financial loss capacity to CONSERVATIVE."
        )
    elif effective_horizon is not None and effective_horizon < 24:
        cap_status = "low" if emergency_fund_status != "full" else "medium"
        cap_cat = RiskCategoryEnum.CONSERVATIVE
        cap_score = 42.0
        if tol_cat in (RiskCategoryEnum.GROWTH, RiskCategoryEnum.AGGRESSIVE):
            fiduciary_safeguards.append(
                "Short investment horizon (<24 months) limits direct equity volatility corridor to CONSERVATIVE."
            )
    elif emergency_fund_status == "unspecified":
        cap_status = "pending"
        cap_cat = RiskCategoryEnum.UNASSESSED
    elif emergency_fund_status == "partial":
        cap_status = "medium"
        cap_cat = RiskCategoryEnum.MODERATE
        cap_score = 58.0
    elif emergency_fund_status == "full":
        if horizon_months is None:
            cap_status = "pending"
            cap_cat = RiskCategoryEnum.UNASSESSED
        elif horizon_months <= 36:
            cap_status = "medium"
            cap_cat = RiskCategoryEnum.MODERATE
            cap_score = 66.0
        elif horizon_months < 60:
            cap_status = "high"
            cap_cat = RiskCategoryEnum.GROWTH
            cap_score = 80.0
        else:
            cap_status = "high"
            cap_cat = RiskCategoryEnum.AGGRESSIVE
            cap_score = 92.0

    # 3. Risk Requirement (Goal-driven, informational only — NEVER upgrades final risk above capacity)
    req_cat = RiskCategoryEnum.UNASSESSED
    req_notes: Optional[str] = None
    if goals:
        g_types = {g.goal_type for g in goals}
        if "capital_preservation" in g_types or "emergency_fund" in g_types:
            req_cat = RiskCategoryEnum.VERY_CONSERVATIVE
            req_notes = "Capital preservation goal aligns with low-drawdown defensive posture."
        elif "income_generation" in g_types:
            req_cat = RiskCategoryEnum.CONSERVATIVE
            req_notes = "Income orientation favors cash-generative dividend leaders."
        elif "retirement" in g_types or "child_education" in g_types or "wealth_creation" in g_types:
            if horizon_months is not None and horizon_months >= 84:
                req_cat = RiskCategoryEnum.GROWTH
                req_notes = f"Long horizon ({round(horizon_months/12, 1)}y) allows equity growth compounding if risk capacity supports volatility."
            elif horizon_months is not None and horizon_months >= 36:
                req_cat = RiskCategoryEnum.MODERATE
                req_notes = "Medium-to-long horizon aligns with balanced risk-adjusted equity compounding."

    # 4. Contradictions
    has_long_goal = any(g.goal_type in ("wealth_creation", "retirement", "child_education") for g in goals)
    contradictions = detect_contradictions(
        text,
        horizon_months=horizon_months,
        stated_tolerance=tol_cat if tol_cat != RiskCategoryEnum.UNASSESSED else None,
        emergency_fund_status=emergency_fund_status,
        liquidity_needed_months=liquidity_needed_months,
        experience_level=experience_level,
        max_single_stock_pct=max_single_stock_pct,
        has_long_term_goal=has_long_goal,
    )

    # 5. Combine Deterministically (Never invent 'moderate' when tolerance is unknown!)
    assessed_cat = RiskCategoryEnum.UNASSESSED
    target_vol: Optional[float] = None
    assess_status = RiskAssessmentStatus.PENDING_INSUFFICIENT_DATA

    if contradictions:
        assess_status = RiskAssessmentStatus.CONFLICT_RESOLUTION_REQUIRED
        assessed_cat = RiskCategoryEnum.UNASSESSED
    elif tol_cat == RiskCategoryEnum.UNASSESSED:
        assessed_cat = RiskCategoryEnum.UNASSESSED
        assess_status = RiskAssessmentStatus.PENDING_INSUFFICIENT_DATA
    elif cap_cat != RiskCategoryEnum.UNASSESSED:
        final_rank = min(effective_tol_rank or CATEGORY_RANKS[tol_cat], CATEGORY_RANKS[cap_cat])
        assessed_cat = RANK_TO_CATEGORY[final_rank]
        target_vol = TARGET_VOL_BY_CATEGORY[assessed_cat]
        assess_status = RiskAssessmentStatus.ASSESSED_DETERMINISTICALLY
    else:
        # Tolerance is stated & horizon >= 24m known, but emergency reserve unconfirmed
        if horizon_months is not None and tol_cat in (
            RiskCategoryEnum.VERY_CONSERVATIVE,
            RiskCategoryEnum.CONSERVATIVE,
            RiskCategoryEnum.MODERATE,
        ):
            final_rank = min(effective_tol_rank or CATEGORY_RANKS[tol_cat], 3)
            assessed_cat = RANK_TO_CATEGORY[final_rank]
            target_vol = TARGET_VOL_BY_CATEGORY[assessed_cat]
            assess_status = RiskAssessmentStatus.PRELIMINARY_INCOMPLETE
            fiduciary_safeguards.append(
                "Emergency reserve not confirmed yet: Risk assessment remains preliminary until emergency savings are verified."
            )
        else:
            # Aggressive/Growth OR missing horizon CANNOT skip capacity verification!
            assessed_cat = RiskCategoryEnum.UNASSESSED
            assess_status = RiskAssessmentStatus.PENDING_INSUFFICIENT_DATA
            fiduciary_safeguards.append(
                "Risk capacity cannot be verified yet without investment horizon and emergency reserve confirmation."
            )

    details = ExtractedRiskDetails(
        stated_tolerance=stated_label,
        tolerance_category=tol_cat,
        tolerance_score=tol_score,
        risk_capacity_status=cap_status,
        capacity_category=cap_cat,
        capacity_score=cap_score,
        risk_requirement_category=req_cat,
        risk_requirement_notes=req_notes,
        loss_capacity_emergency_months=loss_capacity_emergency_months,
        emergency_fund_status=emergency_fund_status,
        assessed_risk_category=assessed_cat,
        risk_assessment_status=assess_status,
        target_volatility_pct=target_vol,
        is_conflict_detected=len(contradictions) > 0,
        conflict_description=contradictions[0].description if contradictions else None,
        fiduciary_safeguards_applied=fiduciary_safeguards,
    )
    return details, contradictions, safety_education_needed


# Checks which required profile details are still missing and creates targeted follow-up questions.
def evaluate_completeness_and_clarifications(
    profile: StructuredInvestorProfile,
) -> StructuredInvestorProfile:
    """
    Deterministically computes missing fields, ambiguities, prioritized clarification questions,
    completion_status, and strict portfolio-generation eligibility.
    """
    missing_mandatory: List[str] = []
    ambiguous_fields: List[str] = list(profile.ambiguous_fields)
    conflicting_fields: List[str] = []
    clarifications: List[ClarificationQuestionItem] = []

    cap_ev = profile.field_evidence.get("investment_amount")
    cap_status = cap_ev.status if cap_ev else FieldCompletenessStatus.NOT_PROVIDED
    has_concrete_cap = profile.effective_investable_capital() is not None and cap_status == FieldCompletenessStatus.PROVIDED

    # 1. Capital completeness
    if cap_status == FieldCompletenessStatus.INVALID:
        missing_mandatory.append("investment_amount")
        conflicting_fields.append("investment_amount")
        clarifications.append(
            ClarificationQuestionItem(
                field_name="investment_amount",
                question="Please specify a valid positive INR investment amount (between ₹1,000 and ₹100 Crore).",
                reason="Entered amount was negative or above supported scale.",
                priority=1,
                input_kind="number",
            )
        )
    elif cap_status == FieldCompletenessStatus.AMBIGUOUS or profile.capital.contribution_frequency == ContributionFrequency.RANGE:
        if "investment_amount" not in ambiguous_fields:
            ambiguous_fields.append("investment_amount")
        missing_mandatory.append("investment_amount")
        clarifications.append(
            ClarificationQuestionItem(
                field_name="investment_amount",
                question="You mentioned a range — what exact INR amount would you like to deploy initially?",
                reason="Whole-share allocation requires a concrete investable amount.",
                priority=3,
                input_kind="number",
            )
        )
    elif cap_status in (FieldCompletenessStatus.EXPLICITLY_UNDECIDED, FieldCompletenessStatus.EXPLICITLY_DECLINED):
        missing_mandatory.append("investment_amount")
        profile.preliminary_analysis_only = True
    elif not has_concrete_cap:
        missing_mandatory.append("investment_amount")
        clarifications.append(
            ClarificationQuestionItem(
                field_name="investment_amount",
                question="How much are you planning to invest (e.g., ₹2,00,000 one-time or ₹15,000/month)?",
                reason="Required to calculate share quantities and transaction feasibility.",
                priority=3,
                input_kind="number",
                options=["₹50,000 one-time", "₹2,00,000 one-time", "₹15,000/month SIP", "Not decided yet"],
            )
        )

    # Clarify savings vs investable capital if monthly_savings exists without invest_amt
    if profile.capital.monthly_savings and not has_concrete_cap:
        clarifications.append(
            ClarificationQuestionItem(
                field_name="investment_amount",
                question=f"You noted monthly savings of ₹{profile.capital.monthly_savings:,.0f}. Would you like to invest that amount every month?",
                reason="Distinguishes total savings from actual equity allocation budget.",
                priority=2,
                input_kind="choice",
                options=[f"Yes, ₹{profile.capital.monthly_savings:,.0f}/month", "Invest a different amount", "Undecided"],
            )
        )

    # 2. Horizon completeness & derived age-gap confirmation
    if profile.horizon_months is None:
        missing_mandatory.append("investment_horizon")
        if profile.personal_details.derived_goal_horizon_months is not None:
            der_yrs = round(profile.personal_details.derived_goal_horizon_months / 12.0, 1)
            if "investment_horizon" not in ambiguous_fields:
                ambiguous_fields.append("investment_horizon")
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="investment_horizon",
                    question=(
                        f"You mentioned needing this investment when you turn {profile.personal_details.goal_target_age} "
                        f"(~{der_yrs:g} years from age {profile.personal_details.age}). Should Lucid set your investment horizon to ~{der_yrs:g} years?"
                    ),
                    reason="Derived from current age and target age; requires your explicit confirmation.",
                    priority=1,
                    input_kind="choice",
                    options=[f"Confirm ~{der_yrs:g} years", "Specify a different horizon"],
                )
            )
        elif profile.personal_details.potential_retirement_horizon_years is not None:
            ret_yrs = int(round(profile.personal_details.potential_retirement_horizon_years))
            if "investment_horizon" not in ambiguous_fields:
                ambiguous_fields.append("investment_horizon")
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="investment_horizon",
                    question=(
                        f"You mentioned retiring at age {profile.personal_details.target_retirement_age} "
                        f"(~{ret_yrs} years away). Is this specific investment intended to stay invested for {ret_yrs} years?"
                    ),
                    reason="Target retirement age alone does not automatically confirm investment horizon.",
                    priority=1,
                    input_kind="choice",
                    options=[f"Use {ret_yrs} years until retirement", "Specify a shorter/different horizon"],
                )
            )
        elif profile.horizon_status == FieldCompletenessStatus.AMBIGUOUS:
            if "investment_horizon" not in ambiguous_fields:
                ambiguous_fields.append("investment_horizon")
            h_ev = profile.field_evidence.get("investment_horizon")
            reason = (h_ev.validation_warning if h_ev and h_ev.validation_warning else None) or "Timeframe is ambiguous and requires an exact year/month duration."
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="investment_horizon",
                    question="How many years or months do you specifically plan to keep this money invested?",
                    reason=reason,
                    priority=1,
                    input_kind="choice",
                    options=["1–2 years", "3–5 years", "5–10 years", "10+ years"],
                )
            )
        else:
            reason = (
                "Equity allocation depends on how long capital can remain invested without forced withdrawal."
                if profile.horizon_status != FieldCompletenessStatus.EXPLICITLY_UNDECIDED
                else "Horizon marked undecided; needed before equity risk recommendation."
            )
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="investment_horizon",
                    question="How long do you plan to stay invested before needing this money?",
                    reason=reason,
                    priority=1,
                    input_kind="choice",
                    options=["1–2 years", "3–5 years", "5–10 years", "10+ years"],
                )
            )

    # 3. Objective / Goals
    if not profile.goals:
        missing_mandatory.append("investment_objective")
        clarifications.append(
            ClarificationQuestionItem(
                field_name="investment_objective",
                question="What is your primary goal for this portfolio?",
                reason="Determines growth vs income vs capital-preservation weighting.",
                priority=1,
                input_kind="choice",
                options=["Long-Term Wealth Creation", "Capital Preservation", "Retirement Planning", "Regular Dividend Income"],
            )
        )

    # 4. Risk Tolerance (wording adapts to beginner / intermediate / experienced investors)
    exp_tier = profile.experience.experience_level
    if profile.risk.tolerance_category == RiskCategoryEnum.UNASSESSED:
        missing_mandatory.append("risk_tolerance")
        if exp_tier == "beginner":
            tol_q = "If you invested ₹1,00,000 and the market temporarily dropped to ₹80,000–₹85,000, how would you feel?"
            tol_reason = "Uses a simple rupee example so we pick a comfort level you can stick with without panic selling."
            tol_opts = ["Uncomfortable — keep it steady (Conservative)", "Okay with normal ups & downs (Moderate)", "Okay waiting patiently for recovery (Growth/Aggressive)"]
        elif exp_tier == "experienced":
            tol_q = "What peak-to-trough portfolio drawdown (e.g., 15–25% equity correction) are you prepared to hold through or rebalance into?"
            tol_reason = "Calibrates target volatility and SLSQP drawdown corridor independently from financial capacity."
            tol_opts = ["Low drawdown <=10–12% (Conservative)", "Moderate drawdown ~15% (Moderate)", "High drawdown tolerance 20%+ (Growth/Aggressive)"]
        else:
            tol_q = "How comfortable are you with temporary 15–20% market declines in pursuit of long-term returns?"
            tol_reason = "Required to determine psychological risk tolerance without guessing."
            tol_opts = ["Prefer stability / low volatility (Conservative)", "Balanced fluctuations (Moderate)", "Comfortable with swings for growth (Growth/Aggressive)"]
        clarifications.append(
            ClarificationQuestionItem(
                field_name="risk_tolerance",
                question=tol_q,
                reason=tol_reason,
                priority=1,
                input_kind="choice",
                options=tol_opts,
            )
        )

    # 5. Risk Capacity / Emergency Reserve (wording adapts to experience tier)
    if profile.risk.emergency_fund_status == "unspecified":
        missing_mandatory.append("emergency_reserve")
        if exp_tier == "beginner":
            ef_q = "Do you keep at least 6 months of rent, food, and bills safely set aside in a bank account or FD (separate from stocks)?"
            ef_reason = "Ensures you will not have to sell stocks during an unexpected expense or emergency."
        elif exp_tier == "experienced":
            ef_q = "Do you maintain an unencumbered 6+ month liquid reserve (outside equity exposure) for core obligations?"
            ef_reason = "Verifies Risk Capacity separately from drawdown tolerance before lifting Conservative caps."
        else:
            ef_q = "Do you already maintain at least 6 months of living expenses in an emergency reserve outside this investment?"
            ef_reason = "Required to verify financial loss capacity safely before equity allocation."
        clarifications.append(
            ClarificationQuestionItem(
                field_name="emergency_reserve",
                question=ef_q,
                reason=ef_reason,
                priority=2,
                input_kind="choice",
                options=["Yes (6+ months covered)", "Partial (1–5 months)", "No emergency reserve yet"],
            )
        )

    # 6. Investment Experience (helpful context)
    if profile.experience.experience_level == "unspecified":
        missing_mandatory.append("investment_experience")
        clarifications.append(
            ClarificationQuestionItem(
                field_name="investment_experience",
                question="How familiar are you with equity investments (Beginner, Mutual Funds/Intermediate, or Direct Stocks)?",
                reason="Tailors complexity and safeguards to your experience level.",
                priority=2,
                input_kind="choice",
                options=["Beginner (new to stocks)", "Intermediate (mutual funds/SIPs)", "Experienced (direct equities)"],
            )
        )
    elif exp_tier == "experienced" and profile.horizon_months is not None and profile.risk.emergency_fund_status != "unspecified":
        # Optional non-blocking prompt for experienced users to express custom factor/cap constraints
        if not profile.preferences.excluded_sectors and not profile.preferences.preferred_sectors and profile.preferences.max_single_stock_pct is None:
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="advanced_constraints",
                    question="Optional: Would you like to specify a tighter single-stock cap (e.g., 15%), debt-to-equity preference, or sector exclusions/tilts?",
                    reason="Tailored optional refinement for experienced direct-equity investors (does not block generation).",
                    priority=5,
                    input_kind="choice",
                    options=["Keep default <=25% stock / <=40% sector", "Prefer tighter 15% single-stock cap", "Avoid high-debt companies"],
                )
            )

    # 7. Sector Subsector & Ambiguous Security Group Clarifications
    for cc in profile.preferences.conditional_constraints:
        if cc.constraint_type == "subsector_exclusion":
            if "sector_preferences" not in ambiguous_fields:
                ambiguous_fields.append("sector_preferences")
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="sector_preferences",
                    question=f"You noted '{cc.condition_text}' under {cc.target}. Should Lucid keep {cc.target} unrestricted excluding specific companies, or exclude {cc.target} broadly?",
                    reason="Sub-industry filter requires explicit confirmation.",
                    priority=4,
                    input_kind="choice",
                    options=[f"Exclude {cc.target} broadly", f"Allow broad {cc.target}"],
                )
            )
        elif cc.constraint_type == "ambiguous_security_exclusion":
            if "security_preferences" not in ambiguous_fields:
                ambiguous_fields.append("security_preferences")
            opts = [s.strip() for s in (cc.target or "").split(",") if s.strip()][:5]
            if opts:
                opts.append(f"Exclude all matching companies ({cc.condition_text})")
            clarifications.append(
                ClarificationQuestionItem(
                    field_name="security_preferences",
                    question=f"You asked to avoid/exclude '{cc.condition_text}', which matches multiple listed companies ({cc.target}). Which specific stock(s) should Lucid exclude?",
                    reason="Ambiguous group/brand name must be clarified before applying stock exclusions.",
                    priority=2,
                    input_kind="choice",
                    options=opts,
                )
            )

    for c in profile.contradictions:
        conflicting_fields.append("risk_preference")
        clarifications.insert(
            0,
            ClarificationQuestionItem(
                field_name="risk_preference",
                question=c.suggested_tradeoff_resolution,
                reason=c.description,
                priority=1,
                input_kind="choice",
                options=["Prioritize Capital Protection (Conservative)", "Accept Moderate Volatility for Balanced Growth"],
            ),
        )

    # Sort clarifications by priority (1 = most urgent), limit initial overwhelm cleanly
    clarifications.sort(key=lambda x: x.priority)
    dedup_questions: List[str] = []
    for ci in clarifications:
        if ci.question not in dedup_questions:
            dedup_questions.append(ci.question)

    profile.missing_mandatory_fields = missing_mandatory
    profile.ambiguous_fields = sorted(set(ambiguous_fields))
    profile.conflicting_fields = sorted(set(conflicting_fields))
    profile.clarification_items = clarifications
    profile.clarification_questions = dedup_questions[:6]

    # Eligibility Gate Calculation
    blockers: List[str] = []
    if not has_concrete_cap:
        if cap_status == FieldCompletenessStatus.EXPLICITLY_UNDECIDED:
            blockers.append("Investment capital is marked undecided; concrete share calculation requires a stated amount.")
        elif cap_status == FieldCompletenessStatus.EXPLICITLY_DECLINED:
            blockers.append("Investment capital was declined; concrete share calculation requires a stated amount.")
        elif cap_status == FieldCompletenessStatus.INVALID:
            blockers.append("Invalid investment capital must be corrected before portfolio generation.")
        elif cap_status == FieldCompletenessStatus.AMBIGUOUS:
            blockers.append("Confirm a single investment amount from your stated range before portfolio generation.")
        else:
            blockers.append("Investable capital amount is required before calculating whole-share portfolio quantities.")

    if profile.horizon_months is None:
        blockers.append("Investment horizon is missing.")
    if not profile.goals:
        blockers.append("Primary investment objective is missing; state what you are investing for.")
    if profile.risk.assessed_risk_category == RiskCategoryEnum.UNASSESSED:
        blockers.append("Risk profile assessment is incomplete; clarify risk tolerance and financial capacity.")
    if profile.contradictions:
        blockers.append(f"Resolve conflicting requirement: {profile.contradictions[0].title}.")
    if profile.risk.emergency_fund_status == "unspecified" and profile.risk.risk_assessment_status in (
        RiskAssessmentStatus.PENDING_INSUFFICIENT_DATA,
        RiskAssessmentStatus.PRELIMINARY_INCOMPLETE,
    ):
        blockers.append("Emergency reserve status required to confirm financial loss capacity.")
    if profile.experience.experience_level == "unspecified":
        blockers.append("Investor experience level is required to confirm equity suitability.")
    if "sector_preferences" in ambiguous_fields:
        blockers.append("Clarify ambiguous subsector preference before allocation.")
    if "security_preferences" in ambiguous_fields:
        blockers.append("Clarify ambiguous company/group exclusion before allocation.")

    eligible = len(blockers) == 0
    profile.eligible_for_portfolio_generation = eligible
    profile.is_ready_for_recommendation = eligible and len(missing_mandatory) == 0
    profile.eligibility_blocking_reasons = blockers

    if profile.contradictions or clarifications:
        if eligible:
            profile.completion_status = ProfileCompletionStatus.AWAITING_USER_CONFIRMATION
        elif profile.risk.assessed_risk_category == RiskCategoryEnum.UNASSESSED:
            profile.completion_status = (
                ProfileCompletionStatus.CLARIFICATION_REQUIRED
                if (has_concrete_cap or profile.horizon_months or profile.goals or profile.risk.stated_tolerance)
                else ProfileCompletionStatus.INVESTOR_PROFILE_INCOMPLETE
            )
        else:
            profile.completion_status = ProfileCompletionStatus.CLARIFICATION_REQUIRED
    else:
        profile.completion_status = ProfileCompletionStatus.AWAITING_USER_CONFIRMATION

    if not has_concrete_cap and profile.horizon_months and profile.risk.assessed_risk_category != RiskCategoryEnum.UNASSESSED:
        profile.preliminary_analysis_only = True

    return profile


# Matches extracted answers to the matching database risk-questionnaire option IDs.
def map_profile_to_questionnaire_options(profile: StructuredInvestorProfile, db: Session) -> None:
    """
    Translates ONLY explicitly evidenced investor profile fields into RiskQuestion / RiskQuestionOption UUIDs.
    Unprovided fields are NEVER fabricated into default questionnaire options.
    """
    mapped_answers: List[MappedQuestionnaireAnswerItem] = []
    active_questions = db.query(RiskQuestion).filter(RiskQuestion.is_active == True).all()

    target_codes: Dict[str, Tuple[str, str]] = {}

    if profile.horizon_months is not None:
        h = profile.horizon_months
        if h < 12:
            target_codes["INVESTMENT_HORIZON"] = ("HORIZON_LESS_1YR", "investment_horizon")
        elif h <= 36:
            target_codes["INVESTMENT_HORIZON"] = ("HORIZON_1_3YR", "investment_horizon")
        elif h <= 60:
            target_codes["INVESTMENT_HORIZON"] = ("HORIZON_3_5YR", "investment_horizon")
        else:
            target_codes["INVESTMENT_HORIZON"] = ("HORIZON_5PLUS", "investment_horizon")

    risk_for_map = (
        profile.risk.assessed_risk_category
        if profile.risk.assessed_risk_category != RiskCategoryEnum.UNASSESSED
        else profile.risk.tolerance_category
    )
    if risk_for_map == RiskCategoryEnum.VERY_CONSERVATIVE:
        target_codes["PRIMARY_OBJECTIVE"] = ("OBJ_CAPITAL_PRESERVATION", "risk_tolerance")
        target_codes["MARKET_DOWNTURN_REACTION"] = ("REACT_SELL_ALL", "risk_tolerance")
    elif risk_for_map == RiskCategoryEnum.CONSERVATIVE:
        target_codes["PRIMARY_OBJECTIVE"] = ("OBJ_INCOME", "risk_tolerance")
        target_codes["MARKET_DOWNTURN_REACTION"] = ("REACT_SELL_SOME", "risk_tolerance")
    elif risk_for_map == RiskCategoryEnum.MODERATE:
        target_codes["PRIMARY_OBJECTIVE"] = ("OBJ_BALANCED_GROWTH", "risk_tolerance")
        target_codes["MARKET_DOWNTURN_REACTION"] = ("REACT_HOLD", "risk_tolerance")
    elif risk_for_map in (RiskCategoryEnum.GROWTH, RiskCategoryEnum.AGGRESSIVE):
        target_codes["PRIMARY_OBJECTIVE"] = ("OBJ_MAX_APPRECIATION", "risk_tolerance")
        target_codes["MARKET_DOWNTURN_REACTION"] = (
            "REACT_BUY_MORE" if risk_for_map == RiskCategoryEnum.AGGRESSIVE else "REACT_HOLD",
            "risk_tolerance",
        )

    exp = profile.experience.experience_level
    if exp == "experienced":
        target_codes["INVESTMENT_KNOWLEDGE"] = ("EXP_DIRECT_EQUITY", "investment_experience")
    elif exp == "intermediate":
        target_codes["INVESTMENT_KNOWLEDGE"] = ("EXP_MUTUAL_FUNDS", "investment_experience")
    elif exp == "beginner":
        target_codes["INVESTMENT_KNOWLEDGE"] = ("EXP_NONE", "investment_experience")

    emg = profile.risk.emergency_fund_status
    if emg == "none":
        target_codes["EMERGENCY_FUND_BUFFER"] = ("EMERGENCY_NO", "emergency_reserve")
    elif emg == "partial":
        target_codes["EMERGENCY_FUND_BUFFER"] = ("EMERGENCY_PARTIAL", "emergency_reserve")
    elif emg == "full":
        target_codes["EMERGENCY_FUND_BUFFER"] = ("EMERGENCY_FULL", "emergency_reserve")

    for q in active_questions:
        entry = target_codes.get(q.question_code)
        if not entry:
            continue
        tgt_code, src_field = entry
        selected_opt = next((o for o in q.options if o.option_code == tgt_code), None)
        if selected_opt:
            mapped_answers.append(
                MappedQuestionnaireAnswerItem(
                    question_id=str(q.question_id),
                    question_code=q.question_code,
                    question_text=q.question_text,
                    selected_option_id=str(selected_opt.option_id),
                    selected_option_code=selected_opt.option_code,
                    selected_option_label=selected_opt.option_label,
                    score=float(selected_opt.score) if selected_opt.score is not None else 50.0,
                    mapped_from_field=src_field,
                    extraction_status=ExtractionStatus.NORMALIZED_FROM_TEXT,
                )
            )

    profile.mapped_questionnaire_answers = mapped_answers


# Compares the new NLP draft against the saved profile so the user can review every change.
def compute_saved_profile_diff(
    db: Optional[Session],
    user: Optional[AppUser],
    draft: StructuredInvestorProfile,
) -> List[SavedProfileDiffItem]:
    """Computes explicit differences between the confirmed user profile and the current unconfirmed draft."""
    if not db or not user:
        return []

    diffs: List[SavedProfileDiffItem] = []
    saved_profile = db.query(UserProfile).filter(UserProfile.user_id == user.user_id).first()
    latest_assessment = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.user_id, RiskAssessment.assessment_status == "completed")
        .order_by(RiskAssessment.completed_at.desc())
        .first()
    )
    active_goals = (
        db.query(FinancialGoal)
        .filter(FinancialGoal.user_id == user.user_id, FinancialGoal.goal_status == "active")
        .order_by(FinancialGoal.updated_at.desc())
        .all()
    )

    if saved_profile:
        saved_exp = saved_profile.investment_experience
        draft_exp = draft.experience.experience_level if draft.experience.experience_level != "unspecified" else None
        if draft_exp and draft_exp != saved_exp:
            diffs.append(
                SavedProfileDiffItem(
                    field_name="investment_experience",
                    label="Investment Experience",
                    saved_value=saved_exp,
                    draft_value=draft_exp,
                    change_type="changed",
                )
            )
        elif not draft_exp and saved_exp:
            diffs.append(
                SavedProfileDiffItem(
                    field_name="investment_experience",
                    label="Investment Experience",
                    saved_value=saved_exp,
                    draft_value=None,
                    change_type="cleared_in_draft",
                )
            )

    if latest_assessment and latest_assessment.risk_category:
        draft_risk = (
            draft.risk.assessed_risk_category.value
            if draft.risk.assessed_risk_category != RiskCategoryEnum.UNASSESSED
            else None
        )
        if draft_risk and draft_risk != latest_assessment.risk_category:
            diffs.append(
                SavedProfileDiffItem(
                    field_name="risk_category",
                    label="Confirmed Risk Tier",
                    saved_value=latest_assessment.risk_category,
                    draft_value=draft_risk,
                    change_type="changed",
                )
            )
        elif not draft_risk:
            diffs.append(
                SavedProfileDiffItem(
                    field_name="risk_category",
                    label="Confirmed Risk Tier",
                    saved_value=latest_assessment.risk_category,
                    draft_value=None,
                    change_type="cleared_in_draft",
                )
            )

    if active_goals and draft.goals:
        saved_goal_names = [g.goal_name for g in active_goals[:2]]
        draft_goal_names = [g.goal_name for g in draft.goals]
        if set(draft_goal_names) != set(saved_goal_names):
            diffs.append(
                SavedProfileDiffItem(
                    field_name="financial_goals",
                    label="Primary Financial Goal",
                    saved_value=", ".join(saved_goal_names),
                    draft_value=", ".join(draft_goal_names),
                    change_type="changed",
                )
            )

    return diffs


# Merges new follow-up answers or manual edits onto an existing draft without wiping other fields.
def apply_continuation_update(
    base_profile: StructuredInvestorProfile,
    followup_profile: StructuredInvestorProfile,
    *,
    lifted_exclusions: Optional[Set[str]] = None,
    structured_overrides: Optional[Dict[str, Any]] = None,
    db: Optional[Session] = None,
) -> StructuredInvestorProfile:
    """
    Combines an existing draft profile with an explicit continuation follow-up.
    Explicit updates/clearances replace targeted fields cleanly; unmentioned fields from base stay intact.
    """
    merged = base_profile.model_copy(deep=True)
    merged.analysis_mode = "continue"
    merged.extraction_id = followup_profile.extraction_id
    merged.request_id = followup_profile.request_id
    merged.input_revision = followup_profile.input_revision
    merged.input_fingerprint = followup_profile.input_fingerprint

    if followup_profile is not base_profile and followup_profile.cleaned_user_prompt:
        merged.cleaned_user_prompt = (
            f"{base_profile.cleaned_user_prompt}\n[Clarification]: {followup_profile.cleaned_user_prompt}".strip()
        )

    # Respect manually corrected fields so subsequent follow-up LLM text never silently overwrites them
    locked = set(merged.manually_corrected_fields or [])

    # Capital replacement if newly specified or explicitly changed to undecided/refused
    new_cap_ev = followup_profile.field_evidence.get("investment_amount")
    if new_cap_ev and new_cap_ev.status in (
        FieldCompletenessStatus.PROVIDED,
        FieldCompletenessStatus.EXPLICITLY_UNDECIDED,
        FieldCompletenessStatus.EXPLICITLY_DECLINED,
        FieldCompletenessStatus.INVALID,
        FieldCompletenessStatus.AMBIGUOUS,
    ):
        if "investment_amount" in locked and not (structured_overrides and "investment_amount" in structured_overrides):
            merged.validation_warnings.append("Retained your manually edited investment capital instead of overwriting from follow-up text.")
        else:
            prev_cap = base_profile.capital
            merged.capital = followup_profile.capital.model_copy(deep=True)
            # Preserve previously captured liquidity/income/savings fields when the follow-up omits them
            if merged.capital.liquidity_needed_months is None:
                merged.capital.liquidity_needed_months = prev_cap.liquidity_needed_months
            if not merged.capital.liquidity_notes:
                merged.capital.liquidity_notes = prev_cap.liquidity_notes
            if merged.capital.monthly_income is None:
                merged.capital.monthly_income = prev_cap.monthly_income
            if merged.capital.annual_income is None:
                merged.capital.annual_income = prev_cap.annual_income
            if merged.capital.emergency_reserve_amount is None:
                merged.capital.emergency_reserve_amount = prev_cap.emergency_reserve_amount
            if merged.capital.existing_portfolio_value is None:
                merged.capital.existing_portfolio_value = prev_cap.existing_portfolio_value
            merged.field_evidence["investment_amount"] = new_cap_ev.model_copy(deep=True)

    # Horizon replacement if specified
    if followup_profile.horizon_months is not None or followup_profile.horizon_status == FieldCompletenessStatus.EXPLICITLY_UNDECIDED:
        if "investment_horizon" in locked and not (structured_overrides and "horizon_months" in structured_overrides):
            merged.validation_warnings.append("Retained your manually edited time horizon instead of overwriting from follow-up text.")
        else:
            merged.horizon_months = followup_profile.horizon_months
            merged.horizon_years = followup_profile.horizon_years
            merged.horizon_is_approximate = followup_profile.horizon_is_approximate
            merged.horizon_source_span = followup_profile.horizon_source_span
            merged.horizon_category = followup_profile.horizon_category
            merged.horizon_status = followup_profile.horizon_status
            if "investment_horizon" in followup_profile.field_evidence:
                merged.field_evidence["investment_horizon"] = followup_profile.field_evidence["investment_horizon"].model_copy(deep=True)

    # Personal details updates if newly stated in follow-up (unless locked by manual edit)
    if followup_profile.personal_details.age is not None and "age" not in locked:
        merged.personal_details.age = followup_profile.personal_details.age
        if "age" in followup_profile.field_evidence:
            merged.field_evidence["age"] = followup_profile.field_evidence["age"].model_copy(deep=True)
    if followup_profile.personal_details.occupation and "occupation" not in locked:
        merged.personal_details.occupation = followup_profile.personal_details.occupation
        if "occupation" in followup_profile.field_evidence:
            merged.field_evidence["occupation"] = followup_profile.field_evidence["occupation"].model_copy(deep=True)

    # Goals replacement if newly specified
    if followup_profile.goals:
        if "financial_goals" in locked and not (structured_overrides and ("goal_name" in structured_overrides or "goal_type" in structured_overrides)):
            merged.validation_warnings.append("Retained your manually edited financial goal instead of overwriting from follow-up text.")
        else:
            merged.goals = [g.model_copy(deep=True) for g in followup_profile.goals]
            merged.field_evidence["financial_goals"] = followup_profile.field_evidence.get(
                "financial_goals",
                ExtractedFieldMeta(field_name="financial_goals", value=[g.goal_name for g in merged.goals]),
            )

    # Risk tolerance & emergency reserve updates
    new_emg = followup_profile.risk.emergency_fund_status
    if new_emg != "unspecified":
        if "emergency_reserve" not in locked or (structured_overrides and "emergency_fund_status" in structured_overrides):
            merged.risk.emergency_fund_status = new_emg
            merged.risk.loss_capacity_emergency_months = followup_profile.risk.loss_capacity_emergency_months

    if followup_profile.capital.liquidity_needed_months is not None:
        merged.capital.liquidity_needed_months = followup_profile.capital.liquidity_needed_months
        merged.capital.liquidity_notes = followup_profile.capital.liquidity_notes

    if followup_profile.risk.stated_tolerance is not None:
        if "risk_tolerance" not in locked or (structured_overrides and "risk_tolerance" in structured_overrides):
            merged.risk.stated_tolerance = followup_profile.risk.stated_tolerance
            merged.risk.tolerance_category = followup_profile.risk.tolerance_category
            merged.risk.tolerance_score = followup_profile.risk.tolerance_score

    # Experience update
    if followup_profile.experience.experience_level != "unspecified":
        if "investment_experience" in locked and not (structured_overrides and "experience_level" in structured_overrides):
            merged.validation_warnings.append("Retained your manually edited experience level instead of overwriting from follow-up text.")
        else:
            merged.experience = followup_profile.experience.model_copy(deep=True)
            if "investment_experience" in followup_profile.field_evidence:
                merged.field_evidence["investment_experience"] = followup_profile.field_evidence["investment_experience"].model_copy(deep=True)

    # Sector preferences replacement / clearance / selective exclusion drop (Case 54 & Case 55!)
    if followup_profile.preferences.explicit_clearance_requested:
        merged.preferences.preferred_sectors = []
        merged.preferences.excluded_sectors = []
        merged.preferences.sector_preference_mode = followup_profile.preferences.sector_preference_mode
    else:
        excl_set = set(merged.preferences.excluded_sectors)
        pref_set = set(merged.preferences.preferred_sectors)
        if lifted_exclusions:
            excl_set -= lifted_exclusions
        for sec in followup_profile.preferences.preferred_sectors:
            excl_set.discard(sec)
            pref_set.add(sec)
        for sec in followup_profile.preferences.excluded_sectors:
            pref_set.discard(sec)
            excl_set.add(sec)
        merged.preferences.preferred_sectors = sorted(pref_set)
        merged.preferences.excluded_sectors = sorted(excl_set)
        if merged.preferences.preferred_sectors and merged.preferences.excluded_sectors:
            merged.preferences.sector_preference_mode = SectorPreferenceMode.MIXED_INCLUDE_AND_EXCLUDE
        elif merged.preferences.preferred_sectors:
            merged.preferences.sector_preference_mode = (
                SectorPreferenceMode.INCLUDE_ONLY
                if followup_profile.preferences.sector_preference_mode == SectorPreferenceMode.INCLUDE_ONLY
                or base_profile.preferences.sector_preference_mode == SectorPreferenceMode.INCLUDE_ONLY
                else SectorPreferenceMode.PREFER_SELECTED
            )
        elif merged.preferences.excluded_sectors:
            merged.preferences.sector_preference_mode = SectorPreferenceMode.EXCLUDE_SELECTED
        elif lifted_exclusions:
            merged.preferences.sector_preference_mode = SectorPreferenceMode.UNRESTRICTED

    # Structured UI clarification & manual field-edit overrides
    if structured_overrides:
        is_manual = bool(structured_overrides.get("mark_manual"))

        def _lock_field(f_key: str) -> None:
            """Marks a manually edited field as user-locked so later updates do not overwrite it."""
            if is_manual and f_key not in merged.manually_corrected_fields:
                merged.manually_corrected_fields.append(f_key)

        if structured_overrides.get("age") is not None:
            try:
                age_val = int(structured_overrides["age"])
                if 18 <= age_val <= 100:
                    merged.personal_details.age = age_val
                    merged.field_evidence["age"] = ExtractedFieldMeta(
                        field_name="age",
                        value=age_val,
                        normalized_value=age_val,
                        data_type="integer",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        source_span="User manual edit",
                        source_type="user_confirmed",
                        extraction_source="user_confirmed",
                        user_confirmed=True,
                        is_explicit=True,
                    )
                    _lock_field("age")
            except (ValueError, TypeError):
                pass
        if structured_overrides.get("occupation") is not None:
            occ_str = str(structured_overrides["occupation"]).strip()
            if occ_str:
                merged.personal_details.occupation = occ_str[:80]
                merged.field_evidence["occupation"] = ExtractedFieldMeta(
                    field_name="occupation",
                    value=occ_str[:80],
                    normalized_value=occ_str[:80],
                    data_type="string",
                    status=FieldCompletenessStatus.PROVIDED,
                    extraction_status=ExtractionStatus.EXPLICIT,
                    validation_status=ValidationStatus.VALID,
                    source_span="User manual edit",
                    source_type="user_confirmed",
                    extraction_source="user_confirmed",
                    user_confirmed=True,
                    is_explicit=True,
                )
                _lock_field("occupation")
        if structured_overrides.get("investment_amount") is not None:
            try:
                amt = float(structured_overrides["investment_amount"])
                if amt > 0:
                    merged.capital.initial_lump_sum = amt
                    merged.capital.capital_status = CapitalAvailabilityStatus.SPECIFIED
                    if merged.capital.contribution_type == ContributionType.NOT_SPECIFIED:
                        merged.capital.contribution_type = ContributionType.LUMP_SUM
                    merged.field_evidence["investment_amount"] = ExtractedFieldMeta(
                        field_name="investment_amount",
                        value=amt,
                        normalized_value=amt,
                        data_type="number",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        source_span="User clarification / manual edit",
                        source_type="user_confirmed",
                        extraction_source="user_confirmed",
                        user_confirmed=True,
                        is_explicit=True,
                    )
                    _lock_field("investment_amount")
            except (ValueError, TypeError):
                pass
        if structured_overrides.get("horizon_months") is not None:
            try:
                hm = int(structured_overrides["horizon_months"])
                if 1 <= hm <= 600:
                    merged.horizon_months = hm
                    merged.horizon_years = round(hm / 12.0, 1)
                    merged.horizon_is_approximate = False
                    merged.horizon_source_span = "User confirmed / manual edit"
                    merged.horizon_status = FieldCompletenessStatus.PROVIDED
                    merged.horizon_category = (
                        HorizonCategory.SHORT_TERM if hm < 12 else (HorizonCategory.MEDIUM_TERM if hm <= 36 else HorizonCategory.LONG_TERM)
                    )
                    merged.field_evidence["investment_horizon"] = ExtractedFieldMeta(
                        field_name="investment_horizon",
                        value=hm,
                        normalized_value=hm,
                        data_type="integer",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        source_span="User confirmed / manual edit",
                        source_type="user_confirmed",
                        extraction_source="user_confirmed",
                        user_confirmed=True,
                        is_explicit=True,
                    )
                    merged.ambiguous_fields = [f for f in merged.ambiguous_fields if f != "investment_horizon"]
                    _lock_field("investment_horizon")
            except (ValueError, TypeError):
                pass
        if structured_overrides.get("goal_name") or structured_overrides.get("goal_type"):
            g_type = structured_overrides.get("goal_type") or "wealth_creation"
            g_name = structured_overrides.get("goal_name") or g_type.replace("_", " ").title()
            merged.goals = [
                ExtractedGoalItem(
                    goal_name=g_name,
                    goal_type=g_type,
                    horizon_months=merged.horizon_months,
                    horizon_years=merged.horizon_years,
                    extraction_status=ExtractionStatus.EXPLICIT,
                    source_span="User clarification / manual edit",
                )
            ]
            merged.field_evidence["financial_goals"] = ExtractedFieldMeta(
                field_name="financial_goals",
                value=[g_name],
                normalized_value=[g_type],
                data_type="list",
                status=FieldCompletenessStatus.PROVIDED,
                extraction_status=ExtractionStatus.EXPLICIT,
                validation_status=ValidationStatus.VALID,
                source_span="User clarification / manual edit",
                source_type="user_confirmed",
                extraction_source="user_confirmed",
                user_confirmed=True,
                is_explicit=True,
            )
            _lock_field("financial_goals")
        if structured_overrides.get("emergency_fund_status") in ("full", "partial", "none"):
            emg_val = structured_overrides["emergency_fund_status"]
            merged.risk.emergency_fund_status = emg_val
            merged.risk.loss_capacity_emergency_months = 6.0 if emg_val == "full" else (3.0 if emg_val == "partial" else 0.0)
            merged.field_evidence["emergency_reserve"] = ExtractedFieldMeta(
                field_name="emergency_reserve",
                value=emg_val,
                normalized_value=merged.risk.loss_capacity_emergency_months,
                data_type="string",
                status=FieldCompletenessStatus.PROVIDED,
                extraction_status=ExtractionStatus.EXPLICIT,
                validation_status=ValidationStatus.VALID,
                source_span="User clarification / manual edit",
                source_type="user_confirmed",
                extraction_source="user_confirmed",
                user_confirmed=True,
                is_explicit=True,
            )
            _lock_field("emergency_reserve")
        if structured_overrides.get("experience_level") in ("beginner", "intermediate", "experienced"):
            exp_val = structured_overrides["experience_level"]
            know_map = {"beginner": "basic", "intermediate": "intermediate", "experienced": "advanced"}
            merged.experience = ExtractedInvestorExperience(
                experience_level=exp_val,
                knowledge_level=know_map[exp_val],
                experience_years=merged.experience.experience_years,
                source_span="User clarification / manual edit",
            )
            merged.field_evidence["investment_experience"] = ExtractedFieldMeta(
                field_name="investment_experience",
                value=exp_val,
                normalized_value=exp_val,
                data_type="string",
                status=FieldCompletenessStatus.PROVIDED,
                extraction_status=ExtractionStatus.EXPLICIT,
                validation_status=ValidationStatus.VALID,
                source_span="User clarification / manual edit",
                source_type="user_confirmed",
                extraction_source="user_confirmed",
                user_confirmed=True,
                is_explicit=True,
            )
            _lock_field("investment_experience")
        if structured_overrides.get("risk_tolerance"):
            rt = str(structured_overrides["risk_tolerance"]).lower().strip()
            for r_enum in RiskCategoryEnum:
                if r_enum.value == rt and r_enum != RiskCategoryEnum.UNASSESSED:
                    merged.risk.stated_tolerance = f"{rt.replace('_', ' ').title()} (User clarified)"
                    merged.risk.tolerance_category = r_enum
                    _lock_field("risk_tolerance")
                    break

    # Re-evaluate risk suitability strictly using separated tolerance & capacity on updated merged text
    re_risk, re_contradictions, _ = evaluate_separated_risk_assessment(
        text=merged.cleaned_user_prompt or "",
        horizon_months=merged.horizon_months,
        goals=merged.goals,
        emergency_fund_status=merged.risk.emergency_fund_status,
        loss_capacity_emergency_months=merged.risk.loss_capacity_emergency_months,
        liquidity_needed_months=merged.capital.liquidity_needed_months,
        liquidity_notes=merged.capital.liquidity_notes,
        experience_level=merged.experience.experience_level,
        max_single_stock_pct=merged.preferences.max_single_stock_pct,
    )
    # Preserve explicit structured risk tolerance if selected via button, while keeping safety caps & conflicts
    if structured_overrides and structured_overrides.get("risk_tolerance"):
        rt_str = str(structured_overrides["risk_tolerance"]).lower()
        for r_enum in RiskCategoryEnum:
            if r_enum.value == rt_str and r_enum != RiskCategoryEnum.UNASSESSED:
                merged.risk.tolerance_category = r_enum
                merged.risk.stated_tolerance = f"{rt_str.replace('_', ' ').title()} (Clarified)"
                break
        if re_risk.capacity_category != RiskCategoryEnum.UNASSESSED:
            merged.risk.capacity_category = re_risk.capacity_category
            merged.risk.risk_capacity_status = re_risk.risk_capacity_status
            rank = min(CATEGORY_RANKS[merged.risk.tolerance_category], CATEGORY_RANKS[re_risk.capacity_category])
            exp_lvl = (merged.experience.experience_level or "").lower()
            if exp_lvl == "beginner":
                rank = min(rank, CATEGORY_RANKS[RiskCategoryEnum.MODERATE])
            merged.risk.assessed_risk_category = RANK_TO_CATEGORY[rank]
            merged.risk.risk_assessment_status = RiskAssessmentStatus.ASSESSED_DETERMINISTICALLY
            merged.risk.target_volatility_pct = TARGET_VOL_BY_CATEGORY[merged.risk.assessed_risk_category]
            merged.contradictions = re_contradictions
            merged.risk.is_conflict_detected = bool(re_contradictions)
            merged.risk.conflict_description = (
                "; ".join(c.description for c in re_contradictions) if re_contradictions else None
            )
    else:
        merged.risk = re_risk
        merged.contradictions = re_contradictions

    # Synchronize risk_preference evidence metadata cleanly after continuation updates
    merged.field_evidence["risk_preference"] = ExtractedFieldMeta(
        field_name="risk_preference",
        value=merged.risk.assessed_risk_category.value,
        normalized_value=merged.risk.assessed_risk_category.value,
        data_type="string",
        status=(
            FieldCompletenessStatus.CONFLICTING
            if merged.contradictions
            else (
                FieldCompletenessStatus.PROVIDED
                if merged.risk.assessed_risk_category != RiskCategoryEnum.UNASSESSED
                else (
                    FieldCompletenessStatus.AMBIGUOUS
                    if merged.risk.tolerance_category != RiskCategoryEnum.UNASSESSED
                    else FieldCompletenessStatus.NOT_PROVIDED
                )
            )
        ),
        extraction_status=ExtractionStatus.EXPLICIT if merged.risk.stated_tolerance else ExtractionStatus.NOT_PROVIDED,
        validation_status=(
            ValidationStatus.CONFLICT
            if merged.contradictions
            else (
                ValidationStatus.VALID
                if merged.risk.risk_assessment_status == RiskAssessmentStatus.ASSESSED_DETERMINISTICALLY
                else ValidationStatus.REQUIRES_CONFIRMATION
            )
        ),
        source_span=merged.risk.stated_tolerance,
        source_type="user_confirmed" if (structured_overrides and structured_overrides.get("risk_tolerance")) else "derived",
        extraction_source="user_confirmed" if (structured_overrides and structured_overrides.get("risk_tolerance")) else "derived",
        user_confirmed=bool(structured_overrides and structured_overrides.get("risk_tolerance")),
        is_derived=(merged.risk.assessed_risk_category != RiskCategoryEnum.UNASSESSED),
    )

    evaluate_completeness_and_clarifications(merged)
    if db:
        map_profile_to_questionnaire_options(merged, db)
    return merged


# Fallback helper that combines an existing profile snapshot with newly extracted fields.
def merge_profile_with_extracted_data(
    existing_profile: Dict[str, Any],
    new_extracted: StructuredInvestorProfile,
    manual_overrides: bool = False,
) -> StructuredInvestorProfile:
    """
    Explicit merge helper used for manual questionnaire overrides or explicit continuation mode.
    NEVER called during default full-replacement analysis!
    Respects `replace_sectors` / `explicit_clearance_requested` so stale sectors can be cleared.
    """
    merged = new_extracted.model_copy(deep=True)

    if existing_profile.get("investment_amount"):
        if manual_overrides or not merged.capital.initial_lump_sum:
            merged.capital.initial_lump_sum = float(existing_profile["investment_amount"])
            merged.capital.contribution_type = ContributionType.LUMP_SUM
            merged.capital.capital_status = CapitalAvailabilityStatus.SPECIFIED
            merged.field_evidence["investment_amount"] = ExtractedFieldMeta(
                field_name="investment_amount",
                value=merged.capital.initial_lump_sum,
                normalized_value=merged.capital.initial_lump_sum,
                data_type="number",
                status=FieldCompletenessStatus.PROVIDED,
                extraction_status=ExtractionStatus.EXPLICIT,
                validation_status=ValidationStatus.VALID,
                user_confirmed=True,
                is_explicit=True,
            )

    if existing_profile.get("horizon_months"):
        if manual_overrides or not merged.horizon_months:
            merged.horizon_months = int(existing_profile["horizon_months"])
            merged.horizon_years = round(merged.horizon_months / 12, 1)
            merged.horizon_status = FieldCompletenessStatus.PROVIDED
            merged.field_evidence["investment_horizon"] = ExtractedFieldMeta(
                field_name="investment_horizon",
                value=merged.horizon_months,
                normalized_value=merged.horizon_months,
                data_type="integer",
                status=FieldCompletenessStatus.PROVIDED,
                extraction_status=ExtractionStatus.EXPLICIT,
                validation_status=ValidationStatus.VALID,
                user_confirmed=True,
                is_explicit=True,
            )

    if existing_profile.get("risk_category"):
        raw_risk = str(existing_profile["risk_category"]).lower()
        for r_enum in RiskCategoryEnum:
            if r_enum.value == raw_risk and r_enum != RiskCategoryEnum.UNASSESSED:
                if manual_overrides or merged.risk.assessed_risk_category in (RiskCategoryEnum.MODERATE, RiskCategoryEnum.UNASSESSED):
                    merged.risk.assessed_risk_category = r_enum
                    merged.risk.tolerance_category = r_enum
                    merged.risk.target_volatility_pct = TARGET_VOL_BY_CATEGORY.get(r_enum, 12.5)
                    merged.field_evidence["risk_preference"] = ExtractedFieldMeta(
                        field_name="risk_preference",
                        value=r_enum.value,
                        normalized_value=r_enum.value,
                        data_type="string",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        user_confirmed=True,
                        is_explicit=True,
                    )
                break

    # Sector preferences: honor explicit clearance or replacement rather than leaking stale unions!
    if merged.preferences.explicit_clearance_requested:
        merged.preferences.preferred_sectors = []
        merged.preferences.excluded_sectors = []
    else:
        if not manual_overrides:
            # In replacement-aware merge, new explicitly included sectors replace conflicting old exclusions & vice versa
            existing_excl = set(existing_profile.get("excluded_sectors") or [])
            existing_pref = set(existing_profile.get("preferred_sectors") or [])
            if merged.preferences.preferred_sectors:
                existing_excl -= set(merged.preferences.preferred_sectors)
                existing_pref |= set(merged.preferences.preferred_sectors)
            if merged.preferences.excluded_sectors:
                existing_pref -= set(merged.preferences.excluded_sectors)
                existing_excl |= set(merged.preferences.excluded_sectors)
            merged.preferences.excluded_sectors = sorted(existing_excl)
            merged.preferences.preferred_sectors = sorted(existing_pref)
        elif "excluded_sectors" in existing_profile:
            merged.preferences.excluded_sectors = sorted(set(existing_profile.get("excluded_sectors") or []))

    if existing_profile.get("experience_level") and existing_profile.get("experience_level") != "unspecified":
        if manual_overrides or merged.experience.experience_level == "unspecified":
            merged.experience.experience_level = str(existing_profile["experience_level"])
            merged.field_evidence["investment_experience"] = ExtractedFieldMeta(
                field_name="investment_experience",
                value=merged.experience.experience_level,
                normalized_value=merged.experience.experience_level,
                data_type="string",
                status=FieldCompletenessStatus.PROVIDED,
                extraction_status=ExtractionStatus.EXPLICIT,
                validation_status=ValidationStatus.VALID,
                user_confirmed=True,
                is_explicit=True,
            )

    evaluate_completeness_and_clarifications(merged)
    return merged
