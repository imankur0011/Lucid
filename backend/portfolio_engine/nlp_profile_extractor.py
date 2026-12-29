# What this file is for: Main NLP extraction coordinator. It runs strict Python rules first,
# asks Gemini for help inside safe XML tags, cross-checks every number, and re-scores risk safely.
"""
Lucid Comprehensive NLP Investor Information Extraction & Evidence Engine.
Strictly separates natural-language extraction (explicitly stated facts + provenance)
from deterministic suitability assessment, risk capacity calculation, and completeness gating.

Version: 2026.12-v3.0
Authoritative Date: 2026-12-13
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
import logging
import re
import time as _time
from typing import Dict, Any, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

try:
    from backend.config import settings
    from backend.agent.nodes import get_llm
    from backend.schemas.nlp_profile import (
        MAX_NLP_INPUT_LENGTH,
        MAX_SUPPORTED_CAPITAL_INR,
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
        ExtractedGoalItem,
        ExtractedCapitalDetails,
        ExtractedRiskDetails,
        ExtractedInvestmentPreferences,
        ExtractedInvestorExperience,
        ExtractedPersonalDetails,
        StructuredInvestorProfile,
    )
    from backend.portfolio_engine.nlp_normalizers import (
        CANONICAL_SECTORS,
        EXCLUSION_KEYWORDS,
        HYPOTHETICAL_KEYWORDS,
        is_hypothetical_query,
        detect_prompt_injection,
        parse_indian_currency_amount,
        parse_contribution_type,
        parse_investment_horizon,
        extract_investment_horizon_detailed,
        extract_experience_years,
        _mask_non_horizon_numeric_spans,
        _strip_non_monetary_context,
        is_horizon_explicitly_undecided,
        extract_financial_money_breakdown,
        extract_sectors_detailed,
        extract_sectors_and_restrictions,
        extract_sectors_from_text,
        extract_personal_details,
        extract_multiple_goals,
        extract_existing_holdings,
        extract_preferred_securities,
        extract_excluded_securities,
        extract_ambiguous_security_mentions,
        extract_sector_constraints,
        extract_portfolio_constraints_and_style,
    )
    from backend.portfolio_engine.nlp_suitability_engine import (
        extract_experience_from_text,
        extract_emergency_and_liquidity,
        detect_contradictions,
        evaluate_separated_risk_assessment,
        evaluate_completeness_and_clarifications,
        map_profile_to_questionnaire_options,
        merge_profile_with_extracted_data,
        apply_continuation_update,
        compute_saved_profile_diff,
        TARGET_VOL_BY_CATEGORY,
    )
except ImportError:
    from config import settings
    from agent.nodes import get_llm
    from schemas.nlp_profile import (
        MAX_NLP_INPUT_LENGTH,
        MAX_SUPPORTED_CAPITAL_INR,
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
        ExtractedGoalItem,
        ExtractedCapitalDetails,
        ExtractedRiskDetails,
        ExtractedInvestmentPreferences,
        ExtractedInvestorExperience,
        ExtractedPersonalDetails,
        StructuredInvestorProfile,
    )
    from portfolio_engine.nlp_normalizers import (
        CANONICAL_SECTORS,
        EXCLUSION_KEYWORDS,
        HYPOTHETICAL_KEYWORDS,
        is_hypothetical_query,
        detect_prompt_injection,
        parse_indian_currency_amount,
        parse_contribution_type,
        parse_investment_horizon,
        extract_investment_horizon_detailed,
        extract_experience_years,
        _mask_non_horizon_numeric_spans,
        _strip_non_monetary_context,
        is_horizon_explicitly_undecided,
        extract_financial_money_breakdown,
        extract_sectors_detailed,
        extract_sectors_and_restrictions,
        extract_sectors_from_text,
        extract_personal_details,
        extract_multiple_goals,
        extract_existing_holdings,
        extract_preferred_securities,
        extract_excluded_securities,
        extract_ambiguous_security_mentions,
        extract_sector_constraints,
        extract_portfolio_constraints_and_style,
    )
    from portfolio_engine.nlp_suitability_engine import (
        extract_experience_from_text,
        extract_emergency_and_liquidity,
        detect_contradictions,
        evaluate_separated_risk_assessment,
        evaluate_completeness_and_clarifications,
        map_profile_to_questionnaire_options,
        merge_profile_with_extracted_data,
        apply_continuation_update,
        compute_saved_profile_diff,
        TARGET_VOL_BY_CATEGORY,
    )

logger = logging.getLogger(__name__)

_CHUNK_MAX_CHARS = 2400
_UNSUPPORTED_FINANCIAL_CLAIM_PATTERNS = [
    r"guaranteed\s+returns?",
    r"assured\s+\d+%",
    r"zero[- ]risk\s+equit",
    r"sebi\s+(?:ria\s+)?approved",
    r"risk[- ]free\s+high\s+returns?",
]


class LLMExtractionUnavailableError(RuntimeError):
    """Raised when strict LLM extraction is required and the provider fails or returns invalid output."""

    def __init__(self, reason: str, detail: str) -> None:
        """Store the structured failure `reason` code alongside the human-readable error `detail`."""
        self.reason = reason
        super().__init__(detail)


class _LLMGoalPayload(BaseModel):
    """Validated schema for a single financial goal object extracted by the LLM."""
    model_config = ConfigDict(extra="ignore")
    goal_name: str
    goal_type: Optional[str] = "wealth_creation"
    horizon_months: Optional[int] = None
    target_amount: Optional[float] = None


class _LLMExtractionPayload(BaseModel):
    """Strictly typed validation contract for raw Gemini JSON responses (rejects wrong types cleanly)."""
    model_config = ConfigDict(extra="ignore")
    age: Optional[int] = None
    age_range_label: Optional[str] = None
    birth_year: Optional[int] = None
    date_of_birth: Optional[str] = None
    target_retirement_age: Optional[int] = None
    occupation: Optional[str] = None
    initial_lump_sum: Optional[float] = None
    monthly_contribution: Optional[float] = None
    quarterly_contribution: Optional[float] = None
    annual_contribution: Optional[float] = None
    contribution_type: Optional[str] = None
    capital_status: Optional[str] = None
    monthly_income: Optional[float] = None
    annual_income: Optional[float] = None
    horizon_months: Optional[int] = None
    horizon_is_approximate: bool = False
    horizon_source_span: Optional[str] = None
    stated_risk_tolerance: Optional[str] = None
    risk_category: Optional[str] = None
    emergency_fund_status: Optional[str] = None
    experience_level: Optional[str] = None
    knowledge_level: Optional[str] = None
    experience_years: Optional[float] = None
    goals: List[_LLMGoalPayload] = Field(default_factory=list)
    preferred_sectors: List[str] = Field(default_factory=list)
    excluded_sectors: List[str] = Field(default_factory=list)
    explicit_sector_clearance: bool = False
    company_characteristics: List[str] = Field(default_factory=list)
    existing_holdings: List[Dict[str, Any]] = Field(default_factory=list)
    source_spans: Dict[str, str] = Field(default_factory=dict)
    has_contradiction: bool = False
    contradiction_notes: Optional[str] = None


# Creates a short SHA-256 fingerprint of the user's text and mode so identical retries skip Gemini.
def compute_input_fingerprint(
    text: str,
    analysis_mode: str = "replace",
    base_draft_id: Optional[str] = None,
    structured_overrides: Optional[Dict[str, Any]] = None,
) -> str:
    """Produces a deterministic SHA-256 fingerprint for exact input + mode deduplication."""
    payload = {
        "text": (text or "").strip(),
        "analysis_mode": analysis_mode,
        "base_draft_id": base_draft_id or "",
        "structured_overrides": structured_overrides or {},
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Splits very long user paragraphs into smaller pieces so each Gemini call stays within safe limits.
def _split_text_for_chunked_extraction(text: str, max_chars: int = _CHUNK_MAX_CHARS) -> List[str]:
    """Splits long investor inputs at sentence/paragraph boundaries without cutting numbers/constraints."""
    clean = text.strip()
    if len(clean) <= max_chars:
        return [clean]

    sentences = re.split(r"(?<=[.\n;])\s+", clean)
    chunks: List[str] = []
    current = ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(current) + len(sent) + 1 <= max_chars:
            current = f"{current} {sent}".strip() if current else sent
        else:
            if current:
                chunks.append(current)
            if len(sent) > max_chars:
                # Reset current before splitting single long sentence so prior chunk is NEVER duplicated
                current = ""
                for sub in re.split(r"\s+(?=\band\b|\bbut\b|\bexcept\b)", sent):
                    if len(current) + len(sub) + 1 <= max_chars:
                        current = f"{current} {sub}".strip() if current else sub
                    else:
                        if current:
                            chunks.append(current)
                        current = sub
            else:
                current = sent
    if current:
        chunks.append(current)
    return chunks or [clean]


# Converts everyday sector words (like 'IT' or 'banks') into Lucid's official database sector names.
def _normalize_canonical_sector(raw_sector: str, unknown_sink: Optional[List[str]] = None) -> Optional[str]:
    """Map an informal sector term to Lucid's canonical sector name, recording unrecognized values in `unknown_sink`."""
    s_low = (raw_sector or "").lower().strip()
    if not s_low:
        return None
    if s_low in CANONICAL_SECTORS:
        return CANONICAL_SECTORS[s_low]
    # Exact canonical value check
    for canon_val in set(CANONICAL_SECTORS.values()):
        if canon_val.lower() == s_low:
            return canon_val
    if unknown_sink is not None:
        unknown_sink.append(raw_sector.strip())
    return None


# Runs all pure-Python regex and normalizer rules to pull out only clearly stated facts with proof,
# leaving anything unmentioned blank instead of guessing.
def deterministic_extract_investor_profile(
    text: str,
    *,
    request_id: Optional[str] = None,
    input_revision: int = 1,
    analysis_mode: str = "replace",
) -> StructuredInvestorProfile:
    """
    High-fidelity deterministic extraction engine with strict non-fabrication rules.
    Unmentioned fields remain None / NOT_PROVIDED / UNASSESSED rather than guessing defaults.
    """
    clean_text = (text or "").strip()
    if len(clean_text) > MAX_NLP_INPUT_LENGTH:
        raise ValueError(f"Natural language input exceeds maximum allowed length of {MAX_NLP_INPUT_LENGTH} characters.")

    fingerprint = compute_input_fingerprint(clean_text, analysis_mode=analysis_mode)

    if not clean_text:
        empty_prof = StructuredInvestorProfile(
            request_id=request_id,
            input_revision=input_revision,
            input_fingerprint=fingerprint,
            analysis_mode=analysis_mode if analysis_mode in ("replace", "continue") else "replace",
            cleaned_user_prompt="",
            validation_warnings=["No investment description provided yet. Please enter your requirements."],
            field_evidence={
                "investment_amount": ExtractedFieldMeta(
                    field_name="investment_amount",
                    status=FieldCompletenessStatus.NOT_PROVIDED,
                    extraction_status=ExtractionStatus.NOT_PROVIDED,
                    validation_status=ValidationStatus.MISSING,
                    data_type="number",
                ),
                "investment_horizon": ExtractedFieldMeta(
                    field_name="investment_horizon",
                    status=FieldCompletenessStatus.NOT_PROVIDED,
                    extraction_status=ExtractionStatus.NOT_PROVIDED,
                    validation_status=ValidationStatus.MISSING,
                    data_type="integer",
                ),
                "risk_preference": ExtractedFieldMeta(
                    field_name="risk_preference",
                    status=FieldCompletenessStatus.NOT_PROVIDED,
                    extraction_status=ExtractionStatus.NOT_PROVIDED,
                    validation_status=ValidationStatus.MISSING,
                    data_type="string",
                ),
            },
            extraction_method="deterministic_structured_extractor",
        )
        return evaluate_completeness_and_clarifications(empty_prof)

    warnings: List[str] = []
    warnings.extend(detect_prompt_injection(clean_text))

    personal_details: ExtractedPersonalDetails = extract_personal_details(clean_text)
    field_evidence: Dict[str, ExtractedFieldMeta] = {}

    if personal_details.full_name:
        field_evidence["full_name"] = ExtractedFieldMeta(
            field_name="full_name",
            value=personal_details.full_name,
            normalized_value=personal_details.full_name,
            data_type="string",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=personal_details.source_spans.get("full_name"),
            source_type="explicit",
            extraction_source="deterministic",
            is_explicit=True,
        )
    if personal_details.age is not None:
        is_der_age = bool(personal_details.birth_year or "next year" in (personal_details.source_spans.get("age") or "").lower())
        field_evidence["age"] = ExtractedFieldMeta(
            field_name="age",
            value=personal_details.age,
            normalized_value=personal_details.age,
            data_type="integer",
            status=FieldCompletenessStatus.DERIVED if is_der_age else FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.DERIVED if is_der_age else ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=personal_details.source_spans.get("age"),
            source_type="derived" if is_der_age else "explicit",
            extraction_source="derived" if is_der_age else "deterministic",
            is_explicit=not is_der_age,
            is_derived=is_der_age,
        )
    elif personal_details.age_range_label:
        field_evidence["age"] = ExtractedFieldMeta(
            field_name="age",
            value=personal_details.age_range_label,
            normalized_value=None,
            data_type="string",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.NORMALIZED_FROM_TEXT,
            validation_status=ValidationStatus.VALID,
            source_span=personal_details.source_spans.get("age_range_label"),
            source_type="explicit",
            extraction_source="deterministic",
            is_explicit=True,
            is_approximate=True,
        )
    else:
        field_evidence["age"] = ExtractedFieldMeta(
            field_name="age",
            value=None,
            data_type="integer",
            status=FieldCompletenessStatus.NOT_PROVIDED,
            extraction_status=ExtractionStatus.NOT_PROVIDED,
            validation_status=ValidationStatus.NOT_APPLICABLE,
        )

    if personal_details.target_retirement_age is not None:
        field_evidence["target_retirement_age"] = ExtractedFieldMeta(
            field_name="target_retirement_age",
            value=personal_details.target_retirement_age,
            normalized_value=personal_details.potential_retirement_horizon_years,
            data_type="integer",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=personal_details.source_spans.get("target_retirement_age"),
            source_type="explicit",
            extraction_source="deterministic",
            is_explicit=True,
        )

    if personal_details.occupation:
        field_evidence["occupation"] = ExtractedFieldMeta(
            field_name="occupation",
            value=personal_details.occupation,
            normalized_value=personal_details.occupation,
            data_type="string",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=personal_details.source_spans.get("occupation"),
            source_type="explicit",
            extraction_source="deterministic",
            is_explicit=True,
        )
    else:
        field_evidence["occupation"] = ExtractedFieldMeta(
            field_name="occupation",
            value=None,
            data_type="string",
            status=FieldCompletenessStatus.NOT_PROVIDED,
            extraction_status=ExtractionStatus.NOT_PROVIDED,
            validation_status=ValidationStatus.NOT_APPLICABLE,
        )

    # 1. Capital, Recurring Frequency, Income vs Savings Separation
    capital_details, cap_field_status, cap_warning = extract_financial_money_breakdown(clean_text)
    if cap_warning:
        warnings.append(cap_warning)

    emg_status, loss_months, liq_months, liq_notes, emg_span = extract_emergency_and_liquidity(clean_text)
    capital_details.liquidity_needed_months = liq_months
    capital_details.liquidity_notes = liq_notes

    if capital_details.monthly_contribution is not None and capital_details.initial_lump_sum is None:
        cap_val: Any = capital_details.monthly_contribution
    elif capital_details.quarterly_contribution is not None and capital_details.initial_lump_sum is None:
        cap_val = capital_details.quarterly_contribution
    elif capital_details.annual_contribution is not None and capital_details.initial_lump_sum is None:
        cap_val = capital_details.annual_contribution
    else:
        cap_val = capital_details.initial_lump_sum

    if cap_field_status == FieldCompletenessStatus.PROVIDED:
        field_evidence["investment_amount"] = ExtractedFieldMeta(
            field_name="investment_amount",
            value=cap_val,
            normalized_value=cap_val,
            data_type="number",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=capital_details.source_span,
            extraction_source="deterministic",
            is_explicit=True,
        )
    elif cap_field_status in (FieldCompletenessStatus.EXPLICITLY_UNDECIDED, FieldCompletenessStatus.EXPLICITLY_DECLINED):
        ex_st = ExtractionStatus.UNDECIDED if cap_field_status == FieldCompletenessStatus.EXPLICITLY_UNDECIDED else ExtractionStatus.DECLINED
        field_evidence["investment_amount"] = ExtractedFieldMeta(
            field_name="investment_amount",
            value=None,
            data_type="number",
            status=cap_field_status,
            extraction_status=ex_st,
            validation_status=ValidationStatus.REQUIRES_CONFIRMATION,
            source_span=capital_details.source_span,
            extraction_source="deterministic",
            is_explicit=True,
        )
    elif cap_field_status in (FieldCompletenessStatus.INVALID, FieldCompletenessStatus.AMBIGUOUS):
        field_evidence["investment_amount"] = ExtractedFieldMeta(
            field_name="investment_amount",
            value=None,
            data_type="number",
            status=cap_field_status,
            extraction_status=ExtractionStatus.NORMALIZED_FROM_TEXT,
            validation_status=ValidationStatus.INVALID if cap_field_status == FieldCompletenessStatus.INVALID else ValidationStatus.AMBIGUOUS,
            source_span=capital_details.source_span,
            extraction_source="deterministic",
            requires_confirmation=True,
            validation_warning=cap_warning,
        )
    else:
        field_evidence["investment_amount"] = ExtractedFieldMeta(
            field_name="investment_amount",
            value=None,
            data_type="number",
            status=FieldCompletenessStatus.NOT_PROVIDED,
            extraction_status=ExtractionStatus.NOT_PROVIDED,
            validation_status=ValidationStatus.REQUIRES_CONFIRMATION,
            clarification_prompt="How much capital would you like to invest (one-time or recurring)?",
        )

    if capital_details.monthly_contribution is not None:
        field_evidence["monthly_contribution"] = ExtractedFieldMeta(
            field_name="monthly_contribution",
            value=capital_details.monthly_contribution,
            normalized_value=capital_details.monthly_contribution,
            data_type="number",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=capital_details.source_span,
            extraction_source="deterministic",
            is_explicit=True,
        )

    if capital_details.monthly_income is not None:
        field_evidence["monthly_income"] = ExtractedFieldMeta(
            field_name="monthly_income",
            value=capital_details.monthly_income,
            normalized_value=capital_details.monthly_income,
            data_type="number",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            extraction_source="deterministic",
            is_explicit=True,
        )

    # 2. Investment Horizon (Strictly context-anchored; NEVER confused with age/experience/retirement-age!)
    h_det = extract_investment_horizon_detailed(clean_text)
    horizon_undecided = h_det["status"] == FieldCompletenessStatus.EXPLICITLY_UNDECIDED
    horizon_months: Optional[int] = h_det["horizon_months"]
    horizon_is_approx = bool(h_det["is_approximate"])
    horizon_span = h_det["source_span"]
    horizon_source_type = h_det["source_type"]
    derived_horizon_months: Optional[int] = personal_details.derived_goal_horizon_months
    ambiguous_initial: List[str] = []

    if horizon_months is not None:
        horizon_years = round(horizon_months / 12.0, 1)
        if horizon_months < 12:
            h_cat = HorizonCategory.SHORT_TERM
        elif horizon_months <= 36:
            h_cat = HorizonCategory.MEDIUM_TERM
        else:
            h_cat = HorizonCategory.LONG_TERM
        h_status = FieldCompletenessStatus.PROVIDED
        field_evidence["investment_horizon"] = ExtractedFieldMeta(
            field_name="investment_horizon",
            value=horizon_months,
            normalized_value=horizon_months,
            data_type="integer",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=(
                ExtractionStatus.NORMALIZED_FROM_TEXT
                if horizon_source_type == "normalized"
                else ExtractionStatus.EXPLICIT
            ),
            validation_status=ValidationStatus.VALID,
            source_span=horizon_span,
            source_type=horizon_source_type or "explicit",
            extraction_source="deterministic",
            is_explicit=(horizon_source_type == "explicit"),
            is_approximate=horizon_is_approx,
        )
    elif derived_horizon_months is not None:
        horizon_years = None
        h_cat = HorizonCategory.NOT_SPECIFIED
        h_status = FieldCompletenessStatus.DERIVED
        ambiguous_initial.append("investment_horizon")
        field_evidence["investment_horizon"] = ExtractedFieldMeta(
            field_name="investment_horizon",
            value=derived_horizon_months,
            normalized_value=derived_horizon_months,
            data_type="integer",
            status=FieldCompletenessStatus.DERIVED,
            extraction_status=ExtractionStatus.DERIVED,
            validation_status=ValidationStatus.REQUIRES_CONFIRMATION,
            source_span=f"{personal_details.source_spans.get('goal_target_age', '')} (vs age {personal_details.age})".strip(),
            source_type="derived",
            extraction_source="derived",
            is_explicit=False,
            is_derived=True,
            is_approximate=True,
            requires_confirmation=True,
            clarification_prompt=(
                f"You noted needing this investment at age {personal_details.goal_target_age} (~{round(derived_horizon_months / 12, 1)} yrs). Please confirm."
            ),
        )
    elif h_det["status"] == FieldCompletenessStatus.AMBIGUOUS:
        horizon_years = None
        h_cat = HorizonCategory.NOT_SPECIFIED
        h_status = FieldCompletenessStatus.AMBIGUOUS
        ambiguous_initial.append("investment_horizon")
        field_evidence["investment_horizon"] = ExtractedFieldMeta(
            field_name="investment_horizon",
            value=None,
            data_type="integer",
            status=FieldCompletenessStatus.AMBIGUOUS,
            extraction_status=ExtractionStatus.NOT_PROVIDED,
            validation_status=ValidationStatus.AMBIGUOUS,
            requires_confirmation=True,
            validation_warning=h_det.get("ambiguity_reason"),
            clarification_prompt="How many specific years or months do you plan to keep this investment?",
        )
    else:
        horizon_years = None
        h_cat = HorizonCategory.NOT_SPECIFIED
        h_status = FieldCompletenessStatus.EXPLICITLY_UNDECIDED if horizon_undecided else FieldCompletenessStatus.NOT_PROVIDED
        field_evidence["investment_horizon"] = ExtractedFieldMeta(
            field_name="investment_horizon",
            value=None,
            data_type="integer",
            status=h_status,
            extraction_status=ExtractionStatus.UNDECIDED if horizon_undecided else ExtractionStatus.NOT_PROVIDED,
            validation_status=ValidationStatus.REQUIRES_CONFIRMATION,
            clarification_prompt="What is your planned investment timeframe (e.g., 3 years, 5 years)?",
        )

    # Detect ambiguous unitless numerical tokens ('target of 50', 'I am 29, five, and want to invest')
    if re.search(r"\btarget\s+of\s+\d+\b", clean_text, re.IGNORECASE):
        if "investment_horizon" not in ambiguous_initial:
            ambiguous_initial.append("investment_horizon")
        warnings.append("'target of ...' did not specify age, amount, or years; clarify what target refers to.")
        if horizon_months is None and "investment_horizon" in field_evidence:
            field_evidence["investment_horizon"].status = FieldCompletenessStatus.AMBIGUOUS
            field_evidence["investment_horizon"].validation_status = ValidationStatus.AMBIGUOUS
            field_evidence["investment_horizon"].validation_warning = "Unclear whether 'target of ...' is an age, horizon, or INR amount."
    if re.search(r",\s*(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)\s*,", clean_text, re.IGNORECASE):
        if cap_field_status == FieldCompletenessStatus.NOT_PROVIDED and horizon_months is None:
            ambiguous_initial.append("investment_amount")
            warnings.append("Found a bare number without units (INR, lakhs, or years); clarify amount and horizon.")
            if "investment_amount" in field_evidence:
                field_evidence["investment_amount"].status = FieldCompletenessStatus.AMBIGUOUS
                field_evidence["investment_amount"].validation_status = ValidationStatus.AMBIGUOUS
                field_evidence["investment_amount"].validation_warning = "Bare number lacks currency or duration unit."

    # 3. Goals (Strict non-fabrication: empty when none stated!)
    goals = extract_multiple_goals(clean_text)
    field_evidence["financial_goals"] = ExtractedFieldMeta(
        field_name="financial_goals",
        value=[g.goal_name for g in goals] if goals else None,
        normalized_value=[g.goal_type for g in goals] if goals else None,
        data_type="list",
        status=FieldCompletenessStatus.PROVIDED if goals else FieldCompletenessStatus.NOT_PROVIDED,
        extraction_status=ExtractionStatus.EXPLICIT if goals else ExtractionStatus.NOT_PROVIDED,
        validation_status=ValidationStatus.VALID if goals else ValidationStatus.REQUIRES_CONFIRMATION,
        source_span=", ".join(g.source_span or g.goal_name for g in goals) if goals else None,
        extraction_source="deterministic" if goals else "none",
        is_explicit=bool(goals),
    )

    # 4. Experience & Constraints
    experience, exp_field_status = extract_experience_from_text(clean_text)
    field_evidence["investment_experience"] = ExtractedFieldMeta(
        field_name="investment_experience",
        value=experience.experience_level if exp_field_status == FieldCompletenessStatus.PROVIDED else None,
        normalized_value=experience.experience_level if exp_field_status == FieldCompletenessStatus.PROVIDED else None,
        data_type="string",
        status=exp_field_status,
        extraction_status=ExtractionStatus.EXPLICIT if exp_field_status == FieldCompletenessStatus.PROVIDED else ExtractionStatus.NOT_PROVIDED,
        validation_status=ValidationStatus.VALID if exp_field_status == FieldCompletenessStatus.PROVIDED else ValidationStatus.REQUIRES_CONFIRMATION,
        source_span=experience.source_span,
        source_type="explicit" if exp_field_status == FieldCompletenessStatus.PROVIDED else None,
        extraction_source="deterministic" if exp_field_status == FieldCompletenessStatus.PROVIDED else "none",
        is_explicit=(exp_field_status == FieldCompletenessStatus.PROVIDED),
        clarification_prompt=(
            None
            if exp_field_status == FieldCompletenessStatus.PROVIDED
            else "What is your investment knowledge and market experience level (beginner, intermediate, or experienced)?"
        ),
    )
    if experience.experience_years is not None:
        field_evidence["experience_years"] = ExtractedFieldMeta(
            field_name="experience_years",
            value=experience.experience_years,
            normalized_value=experience.experience_years,
            data_type="number",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            source_span=experience.source_span,
            source_type="explicit",
            extraction_source="deterministic",
            is_explicit=True,
        )

    adv_constraints = extract_portfolio_constraints_and_style(clean_text)

    # 5. Separated Risk Assessment (Tolerance vs Capacity vs Requirement)
    risk_details, contradictions, _ = evaluate_separated_risk_assessment(
        text=clean_text,
        horizon_months=horizon_months,
        goals=goals,
        emergency_fund_status=emg_status,
        loss_capacity_emergency_months=loss_months,
        liquidity_needed_months=liq_months,
        liquidity_notes=liq_notes,
        experience_level=experience.experience_level,
        max_single_stock_pct=adv_constraints.get("max_single_stock_pct"),
    )

    field_evidence["emergency_reserve"] = ExtractedFieldMeta(
        field_name="emergency_reserve",
        value=emg_status if emg_status != "unspecified" else None,
        normalized_value=loss_months,
        data_type="string",
        status=FieldCompletenessStatus.PROVIDED if emg_status != "unspecified" else FieldCompletenessStatus.NOT_PROVIDED,
        extraction_status=ExtractionStatus.EXPLICIT if emg_status != "unspecified" else ExtractionStatus.NOT_PROVIDED,
        validation_status=ValidationStatus.VALID if emg_status != "unspecified" else ValidationStatus.REQUIRES_CONFIRMATION,
        source_span=emg_span,
        extraction_source="deterministic" if emg_status != "unspecified" else "none",
        is_explicit=(emg_status != "unspecified"),
    )

    risk_status = (
        FieldCompletenessStatus.CONFLICTING
        if contradictions
        else (
            FieldCompletenessStatus.PROVIDED
            if risk_details.assessed_risk_category != RiskCategoryEnum.UNASSESSED
            else (
                FieldCompletenessStatus.AMBIGUOUS
                if risk_details.tolerance_category != RiskCategoryEnum.UNASSESSED
                else FieldCompletenessStatus.NOT_PROVIDED
            )
        )
    )
    field_evidence["risk_preference"] = ExtractedFieldMeta(
        field_name="risk_preference",
        value=risk_details.assessed_risk_category.value,
        normalized_value=risk_details.assessed_risk_category.value,
        data_type="string",
        status=risk_status,
        extraction_status=ExtractionStatus.EXPLICIT if risk_details.stated_tolerance else ExtractionStatus.NOT_PROVIDED,
        validation_status=(
            ValidationStatus.CONFLICT
            if contradictions
            else (
                ValidationStatus.VALID
                if risk_details.risk_assessment_status == RiskAssessmentStatus.ASSESSED_DETERMINISTICALLY
                else ValidationStatus.REQUIRES_CONFIRMATION
            )
        ),
        source_span=risk_details.stated_tolerance,
        extraction_source="derived" if risk_details.assessed_risk_category != RiskCategoryEnum.UNASSESSED else "none",
        is_derived=(risk_details.assessed_risk_category != RiskCategoryEnum.UNASSESSED),
    )

    # 6. Sector Preferences, Exclusions, Holdings, Securities, Quantitative & Conditional Constraints
    (
        pref_sec,
        excl_sec,
        soft_limits,
        sec_mode,
        explicit_clearance,
        conditional_constraints,
        lifted_exclusions,
    ) = extract_sectors_detailed(clean_text)

    lower = clean_text.lower()
    company_chars: List[str] = []
    if any(w in lower for w in ["fundamental", "strong balance sheet", "fundamentally strong", "quality"]):
        company_chars.append("Fundamentally strong balance sheets")
    if any(w in lower for w in ["reasonable valuation", "fair value", "low pe", "reasonable valuations"]):
        company_chars.append("Reasonable valuation multiples")
    if any(w in lower for w in ["dividend", "high dividend", "yield"]):
        company_chars.append("Consistent dividend track record")

    existing_holdings = extract_existing_holdings(clean_text)
    existing_syms = {h.symbol for h in existing_holdings}
    excluded_securities = extract_excluded_securities(clean_text)
    ambiguous_exclusions = extract_ambiguous_security_mentions(clean_text)
    if ambiguous_exclusions:
        conditional_constraints.extend(ambiguous_exclusions)
        if "security_preferences" not in ambiguous_initial:
            ambiguous_initial.append("security_preferences")
    excl_sec_syms = {s.resolved_symbol for s in excluded_securities}
    preferred_securities = extract_preferred_securities(clean_text, excluded_symbols=existing_syms | excl_sec_syms)
    sector_constraints = extract_sector_constraints(clean_text)

    if sec_mode == SectorPreferenceMode.AMBIGUOUS and "sector_preferences" not in ambiguous_initial:
        ambiguous_initial.append("sector_preferences")

    preferences = ExtractedInvestmentPreferences(
        preferred_sectors=pref_sec,
        excluded_sectors=excl_sec,
        sector_preference_mode=sec_mode,
        preferred_securities=preferred_securities,
        excluded_securities=excluded_securities,
        sector_constraints=sector_constraints,
        conditional_constraints=conditional_constraints,
        company_characteristics=company_chars,
        market_cap_preference=adv_constraints.get("market_cap_preference"),
        rebalancing_preference=adv_constraints.get("rebalancing_preference"),
        max_single_stock_pct=adv_constraints.get("max_single_stock_pct"),
        max_sector_pct=adv_constraints.get("max_sector_pct"),
        target_return_pct=adv_constraints.get("target_return_pct"),
        max_drawdown_pct=adv_constraints.get("max_drawdown_pct"),
        min_liquidity_notes=adv_constraints.get("min_liquidity_notes"),
        soft_preferences_notes=f"Limit exposure to: {', '.join(soft_limits)}" if soft_limits else None,
        explicit_clearance_requested=explicit_clearance,
    )

    field_evidence["preferred_sectors"] = ExtractedFieldMeta(
        field_name="preferred_sectors",
        value=pref_sec,
        data_type="list",
        status=(
            FieldCompletenessStatus.PROVIDED
            if (pref_sec or sec_mode in (SectorPreferenceMode.UNRESTRICTED, SectorPreferenceMode.NO_PREFERENCE))
            else FieldCompletenessStatus.NOT_PROVIDED
        ),
        extraction_status=ExtractionStatus.EXPLICIT if pref_sec or explicit_clearance else ExtractionStatus.NOT_PROVIDED,
        validation_status=ValidationStatus.AMBIGUOUS if sec_mode == SectorPreferenceMode.AMBIGUOUS else ValidationStatus.VALID,
        extraction_source="deterministic" if pref_sec or explicit_clearance else "none",
        is_explicit=bool(pref_sec or explicit_clearance),
    )
    field_evidence["excluded_sectors"] = ExtractedFieldMeta(
        field_name="excluded_sectors",
        value=excl_sec,
        data_type="list",
        status=(
            FieldCompletenessStatus.PROVIDED
            if (excl_sec or explicit_clearance or lifted_exclusions)
            else FieldCompletenessStatus.NOT_PROVIDED
        ),
        extraction_status=ExtractionStatus.EXPLICIT if (excl_sec or explicit_clearance) else ExtractionStatus.NOT_PROVIDED,
        validation_status=ValidationStatus.VALID,
        extraction_source="deterministic" if (excl_sec or explicit_clearance) else "none",
        is_explicit=bool(excl_sec or explicit_clearance),
    )
    if preferred_securities:
        field_evidence["preferred_securities"] = ExtractedFieldMeta(
            field_name="preferred_securities",
            value=[f"{p.company_name} ({p.resolved_symbol})" for p in preferred_securities],
            data_type="list",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            extraction_source="deterministic",
            is_explicit=True,
        )
    if sector_constraints:
        field_evidence["sector_constraints"] = ExtractedFieldMeta(
            field_name="sector_constraints",
            value=[f"{sc.sector} {sc.operator} {sc.value}{sc.unit}" for sc in sector_constraints],
            data_type="list",
            status=FieldCompletenessStatus.PROVIDED,
            extraction_status=ExtractionStatus.EXPLICIT,
            validation_status=ValidationStatus.VALID,
            extraction_source="deterministic",
            is_explicit=True,
        )

    # Validate max stock/sector caps requested against Lucid ceilings
    if preferences.max_single_stock_pct and preferences.max_single_stock_pct > 25.0:
        warnings.append(
            f"Requested single-stock ceiling of {preferences.max_single_stock_pct:.0f}% exceeds Lucid's hard policy ceiling of 25.0%; 25.0% will apply."
        )
    if preferences.max_sector_pct and preferences.max_sector_pct > 40.0:
        warnings.append(
            f"Requested sector ceiling of {preferences.max_sector_pct:.0f}% exceeds Lucid's hard policy ceiling of 40.0%; 40.0% will apply."
        )

    # Audit Notes
    audit_notes: List[str] = []
    if capital_details.initial_lump_sum is not None:
        audit_notes.append(f"Identified investable capital: ₹{capital_details.initial_lump_sum:,.0f}.")
    if capital_details.monthly_contribution is not None:
        audit_notes.append(f"Identified monthly SIP commitment: ₹{capital_details.monthly_contribution:,.0f}/month.")
    if capital_details.quarterly_contribution is not None:
        audit_notes.append(f"Identified quarterly contribution: ₹{capital_details.quarterly_contribution:,.0f}/quarter.")
    if capital_details.annual_contribution is not None:
        audit_notes.append(f"Identified annual contribution: ₹{capital_details.annual_contribution:,.0f}/year.")
    if capital_details.capital_status == CapitalAvailabilityStatus.UNDECIDED:
        audit_notes.append("Capital marked undecided by investor; concrete share quantities cannot be generated yet.")
    if capital_details.capital_status == CapitalAvailabilityStatus.REFUSED_TO_DISCLOSE:
        audit_notes.append("Investor declined to disclose capital amount; share quantities remain pending.")
    if capital_details.monthly_income is not None and capital_details.initial_lump_sum is None and capital_details.monthly_contribution is None:
        audit_notes.append(f"Recorded monthly income ₹{capital_details.monthly_income:,.0f} separately from investable capital.")

    if horizon_months:
        audit_notes.append(f"Target horizon: {horizon_months} months ({round(horizon_months / 12, 1)} years).")
    else:
        audit_notes.append("Investment horizon not provided; required before final equity suitability.")

    if risk_details.assessed_risk_category != RiskCategoryEnum.UNASSESSED:
        audit_notes.append(
            f"Assessed Risk Tier: {risk_details.assessed_risk_category.value.upper()} "
            f"({risk_details.target_volatility_pct}% Target Volatility corridor; Tolerance={risk_details.tolerance_category.value}, Capacity={risk_details.risk_capacity_status})."
        )
    else:
        audit_notes.append(
            f"Risk Profile Pending ({risk_details.risk_assessment_status.value}): insufficient or conflicting inputs to classify safely."
        )
    audit_notes.extend(risk_details.fiduciary_safeguards_applied)

    if pref_sec:
        audit_notes.append(f"Recognized sector preferences: {', '.join(pref_sec)}.")
    if excl_sec:
        audit_notes.append(f"Active negative sector exclusions: {', '.join(excl_sec)}.")
    if explicit_clearance:
        audit_notes.append("Investor explicitly removed sector restrictions (all eligible sectors considered).")
    if soft_limits:
        audit_notes.append(f"Soft exposure limits noted: {', '.join(soft_limits)}.")
    if conditional_constraints:
        audit_notes.append(f"Conditional rules recorded: {'; '.join(c.condition_text for c in conditional_constraints)}.")
    if preferred_securities:
        audit_notes.append("Preferred equities identified: " + ", ".join(f"{p.company_name} ({p.resolved_symbol})" for p in preferred_securities) + ".")
    if excluded_securities:
        audit_notes.append("Excluded equities identified: " + ", ".join(f"{s.company_name} ({s.resolved_symbol})" for s in excluded_securities) + ".")
    if sector_constraints:
        audit_notes.append("Quantitative sector exposure constraints: " + ", ".join(f"{sc.sector} {sc.operator} {sc.value}{sc.unit}" for sc in sector_constraints) + ".")
    if existing_holdings:
        audit_notes.append("Existing holdings identified for separate portfolio diagnosis: " + ", ".join(h.symbol for h in existing_holdings) + ".")

    profile = StructuredInvestorProfile(
        request_id=request_id,
        input_revision=input_revision,
        input_fingerprint=fingerprint,
        analysis_mode=analysis_mode if analysis_mode in ("replace", "continue") else "replace",
        portfolio_name=(
            f"AI {risk_details.assessed_risk_category.value.capitalize()} Equity Basket"
            if risk_details.assessed_risk_category != RiskCategoryEnum.UNASSESSED
            else None
        ),
        personal_details=personal_details,
        capital=capital_details,
        horizon_months=horizon_months,
        horizon_years=horizon_years,
        horizon_is_approximate=horizon_is_approx,
        horizon_source_span=horizon_span,
        derived_horizon_months=derived_horizon_months,
        horizon_category=h_cat,
        horizon_status=h_status,
        goals=goals,
        risk=risk_details,
        preferences=preferences,
        experience=experience,
        existing_holdings=existing_holdings,
        cleaned_user_prompt=clean_text,
        ambiguous_fields=ambiguous_initial,
        contradictions=contradictions,
        validation_warnings=warnings,
        unsupported_requirements=adv_constraints.get("unsupported_requirements", []),
        fiduciary_audit_notes=audit_notes,
        field_evidence=field_evidence,
        extraction_method="deterministic_structured_extractor",
        extraction_metadata={
            "llm_used": False,
            "llm_status": "deterministic_only",
            "lifted_exclusions": sorted(lifted_exclusions),
        },
    )
    return evaluate_completeness_and_clarifications(profile)


# Cleans out notes that make unsupported guarantees or risky claims before returning them to the UI.
def _sanitize_unsupported_claims(notes: List[str], warnings: List[str]) -> List[str]:
    """Strips unverified financial guarantees or compliance overclaims injected by LLM."""
    cleaned: List[str] = []
    for n in notes:
        low = n.lower()
        if any(re.search(pat, low) for pat in _UNSUPPORTED_FINANCIAL_CLAIM_PATTERNS):
            warnings.append("Removed unsupported guarantee/compliance claim from model narrative output.")
            continue
        cleaned.append(n)
    return cleaned


# Double-checks that a sector suggested by Gemini actually appears in the user's own words.
def _verify_sector_span_present(sector_name: str, source_spans: Dict[str, str], text: str, det_allowed: List[str]) -> bool:
    """
    Prevents hallucinated sector preferences (e.g. 'software architect' -> IT or 'bank FDs' -> Financial Services)
    by verifying either the deterministic parser found that sector OR an explicit non-occupation span exists.
    """
    if sector_name in det_allowed:
        return True
    # Only accept extra canonical sector if explicit sector preference phrase actually mentions an alias
    lower = text.lower()
    if any(bad in lower for bad in ["software architect", "software engineer", "bank fd", "bank fds"]):
        # Check whether an explicit investment verb precedes the sector
        pref_phrase = bool(
            re.search(
                r"\b(?:prefer|include|exposure\s+to|invest\s+in|focus\s+on|tilt\s+towards|like|love)\b[^.;\n]*"
                + re.escape(sector_name.split()[0].lower()),
                lower,
            )
        )
        return pref_phrase
    return False


# Sends one text chunk to Gemini inside <UNTRUSTED_INVESTOR_TEXT> tags and validates the JSON reply
# using native json_schema (or JSON + Pydantic fallback). Returns None on error so rules take over.
def _invoke_llm_for_chunk(
    chunk_text: str,
    *,
    user_id: Optional[str] = None,
) -> Tuple[Optional[_LLMExtractionPayload], Optional[str], str]:
    """Invokes the ordered Gemini model chain on a bounded untrusted chunk using the central prompt registry."""
    try:
        from backend.services.llm_governance import llm_governance, extract_llm_response_text, get_nlp_llm_model_chain
        from backend.agent.prompts import get_prompt_spec, escape_untrusted_text
    except ImportError:
        from services.llm_governance import llm_governance, extract_llm_response_text, get_nlp_llm_model_chain
        from agent.prompts import get_prompt_spec, escape_untrusted_text
    from langchain_core.messages import SystemMessage, HumanMessage

    llm_governance.sync_from_settings(settings)
    nlp_thinking = getattr(settings, "nlp_llm_thinking_level", "MEDIUM") or "MEDIUM"
    model_chain = get_nlp_llm_model_chain(settings)
    prompt_spec = get_prompt_spec("nlp_profile_extractor")
    safe_user_payload = escape_untrusted_text(chunk_text, "UNTRUSTED_INVESTOR_TEXT")
    messages = [
        SystemMessage(content=prompt_spec.system_prompt),
        HumanMessage(content=safe_user_payload),
    ]

    _t0_all = _time.perf_counter()
    last_exc: Optional[Exception] = None
    last_reason: Optional[str] = None
    last_model = "deterministic_structured_extractor"
    attempted_any = False

    for idx, candidate_model in enumerate(model_chain):
        supports_model_kw = True
        try:
            llm = get_llm(user_id=user_id, thinking_level_override=nlp_thinking, model_override=candidate_model)
        except TypeError:
            supports_model_kw = False
            try:
                llm = get_llm(user_id=user_id, thinking_level_override=nlp_thinking)
            except TypeError:
                llm = get_llm(user_id=user_id)
        if not llm:
            if not attempted_any:
                _, reason = llm_governance.is_available(user_id=user_id)
                return None, reason or "no_api_key_configured", "deterministic_structured_extractor"
            break

        used_model = str(getattr(llm, "model", None) or candidate_model)
        last_model = used_model
        attempted_any = True
        _t0 = _time.perf_counter()
        llm_governance.record_attempt(user_id=user_id)
        try:
            resp: Any = None
            validated: Optional[_LLMExtractionPayload] = None
            structured_mode = "prompt_json_pydantic"

            # Prefer native Gemini JSON-schema structured output when available on ChatGoogleGenerativeAI
            if type(llm).__name__ == "ChatGoogleGenerativeAI" and callable(getattr(llm, "with_structured_output", None)):
                try:
                    structured_runner = llm.with_structured_output(
                        _LLMExtractionPayload,
                        method="json_schema",
                        include_raw=True,
                    )
                    s_out = structured_runner.invoke(messages)
                    if isinstance(s_out, dict) and s_out.get("parsed") is not None and not s_out.get("parsing_error"):
                        resp = s_out.get("raw")
                        parsed_obj = s_out["parsed"]
                        validated = (
                            parsed_obj
                            if isinstance(parsed_obj, _LLMExtractionPayload)
                            else _LLMExtractionPayload.model_validate(parsed_obj)
                        )
                        structured_mode = "native_json_schema"
                except Exception as schema_exc:
                    err_name = type(schema_exc).__name__.lower()
                    err_msg = str(schema_exc).lower()
                    elapsed_s = _time.perf_counter() - _t0
                    timeout_s = float(getattr(settings, "llm_timeout_seconds", 60.0) or 60.0)
                    # Never retry quota/rate-limit/auth/timeout/503 errors on the SAME model — jump straight to fallback model
                    if elapsed_s >= max(5.0, timeout_s - 2.0) or any(
                        tok in err_name or tok in err_msg
                        for tok in ("ratelimit", "429", "quota", "resourceexhausted", "unauthenticated", "401", "403", "timeout", "deadline", "503", "504", "unavailable")
                    ):
                        raise
                    logger.info(
                        "Native json_schema structured output unavailable on %s (%s); falling back to prompt JSON + Pydantic.",
                        used_model,
                        type(schema_exc).__name__,
                    )

            if validated is None:
                resp = llm.invoke(messages)
                raw = extract_llm_response_text(resp)
                clean_json = raw.strip()
                if clean_json.startswith("```"):
                    clean_json = re.sub(r"^```(?:json)?\n?", "", clean_json)
                    clean_json = re.sub(r"\n?```$", "", clean_json)

                parsed_raw = json.loads(clean_json)
                validated = _LLMExtractionPayload.model_validate(parsed_raw)

            # Record success ONLY after JSON parsing and Pydantic validation pass
            llm_governance.record_success(
                resp,
                node_name=f"nlp_profile_extractor:{structured_mode}",
                model=used_model,
                latency_ms=(_time.perf_counter() - _t0) * 1000.0,
                user_id=user_id,
            )
            return validated, None, used_model
        except (json.JSONDecodeError, ValidationError, TypeError) as parse_exc:
            last_exc = parse_exc
            last_reason = "invalid_model_output"
            if not supports_model_kw:
                break
            if idx < len(model_chain) - 1:
                logger.info(
                    "NLP model %s returned invalid JSON/schema (%s); falling back to %s.",
                    used_model,
                    type(parse_exc).__name__,
                    model_chain[idx + 1],
                )
        except Exception as exc:
            last_exc = exc
            classified = llm_governance.classify_error(exc)
            last_reason = classified
            if classified == "invalid_api_key" or not supports_model_kw:
                break
            if idx < len(model_chain) - 1:
                logger.info(
                    "NLP model %s failed (%s); falling back to %s.",
                    used_model,
                    classified,
                    model_chain[idx + 1],
                )

    if last_exc is not None:
        if last_reason == "invalid_model_output":
            llm_governance.record_failure(
                last_exc,
                node_name="nlp_profile_extractor",
                latency_ms=(_time.perf_counter() - _t0_all) * 1000.0,
            )
            logger.warning("Rejected invalid LLM JSON/schema output: %s", type(last_exc).__name__)
            return None, last_reason, last_model
        reason = llm_governance.record_failure(
            last_exc,
            node_name="nlp_profile_extractor",
            latency_ms=(_time.perf_counter() - _t0_all) * 1000.0,
        )
        logger.warning("LLM extraction failed across model chain (%s); deterministic fallback ready.", reason)
        return None, reason, last_model
    return None, (last_reason or "llm_unavailable"), last_model


# Complete extraction pipeline: checks text length, runs Python rules, calls Gemini per chunk,
# rejects unbacked LLM numbers (like age mistaken for horizon), and recomputes risk in Python.
def extract_investor_profile_nlp(
    text: str,
    db: Optional[Session] = None,
    *,
    request_id: Optional[str] = None,
    input_revision: int = 1,
    analysis_mode: str = "replace",
    require_llm: bool = False,
    user_id: Optional[str] = None,
) -> StructuredInvestorProfile:
    """
    Main stateless extraction pipeline:
    1. Enforces max input length & untrusted framing.
    2. Runs deterministic extractor as rigorous factual validation backbone.
    3. Invokes configured Gemini LLM (with long-input chunking & strict Pydantic JSON validation).
    4. Reconciles without fabricating missing fields, leaking occupation/FD sector false positives,
       or allowing LLM to bypass deterministic risk capacity/completeness rules.
    """
    clean_text = (text or "").strip()
    if len(clean_text) > MAX_NLP_INPUT_LENGTH:
        raise ValueError(f"Natural language input exceeds maximum allowed length of {MAX_NLP_INPUT_LENGTH} characters.")

    det_profile = deterministic_extract_investor_profile(
        clean_text,
        request_id=request_id,
        input_revision=input_revision,
        analysis_mode=analysis_mode,
    )
    if not clean_text:
        if db:
            map_profile_to_questionnaire_options(det_profile, db)
        return det_profile

    chunks = _split_text_for_chunked_extraction(clean_text)
    chunk_payloads: List[_LLMExtractionPayload] = []
    chunk_errors: List[str] = []
    used_model = "deterministic_structured_extractor"
    llm_attempted = False

    for chunk in chunks:
        payload, err_reason, model_name = _invoke_llm_for_chunk(chunk, user_id=user_id)
        if model_name != "deterministic_structured_extractor":
            llm_attempted = True
            used_model = model_name
        if payload is not None:
            chunk_payloads.append(payload)
        elif err_reason and err_reason != "no_api_key_configured":
            chunk_errors.append(err_reason)

    if require_llm and chunk_errors and not chunk_payloads:
        raise LLMExtractionUnavailableError(
            chunk_errors[0],
            f"AI extraction unavailable ({chunk_errors[0]}). Your text has been preserved; please retry or complete manually.",
        )

    if chunk_payloads:
        # Reconcile multi-chunk validated LLM extractions into deterministic backbone
        det_warnings = list(det_profile.validation_warnings)
        unknown_llm_sectors: List[str] = []

        # Combine chunks carefully: never drop constraints, preserve last explicit clearance
        llm_pref_sectors: List[str] = []
        llm_excl_sectors: List[str] = []
        llm_goals: List[ExtractedGoalItem] = []
        llm_explicit_clearance = False
        llm_lump: Optional[float] = None
        llm_monthly: Optional[float] = None
        llm_quarterly: Optional[float] = None
        llm_annual: Optional[float] = None
        llm_contribution_type: Optional[str] = None
        llm_capital_status: Optional[str] = None
        llm_monthly_income: Optional[float] = None
        llm_annual_income: Optional[float] = None
        llm_horizon: Optional[int] = None
        llm_horizon_span: Optional[str] = None
        llm_horizon_approx: bool = False
        llm_age: Optional[int] = None
        llm_age_span: Optional[str] = None
        llm_age_range_label: Optional[str] = None
        llm_birth_year: Optional[int] = None
        llm_dob: Optional[str] = None
        llm_target_ret_age: Optional[int] = None
        llm_occ: Optional[str] = None
        llm_emg: Optional[str] = None
        llm_exp: Optional[str] = None
        llm_know: Optional[str] = None
        llm_exp_years: Optional[float] = None
        llm_stated_tol: Optional[str] = None
        llm_company_chars: List[str] = []
        llm_existing_holdings: List[Dict[str, Any]] = []
        llm_contradiction_notes: List[str] = []

        for cp in chunk_payloads:
            if cp.age is not None and 18 <= cp.age <= 100:
                llm_age = int(cp.age)
                llm_age_span = cp.source_spans.get("age")
            if cp.age_range_label and cp.age_range_label.strip():
                llm_age_range_label = cp.age_range_label.strip()
            if cp.birth_year is not None and 1920 <= cp.birth_year <= (datetime.now().year - 18):
                llm_birth_year = int(cp.birth_year)
            if cp.date_of_birth and cp.date_of_birth.strip():
                llm_dob = cp.date_of_birth.strip()
            if cp.target_retirement_age is not None and 30 <= cp.target_retirement_age <= 95:
                llm_target_ret_age = int(cp.target_retirement_age)
            if cp.occupation:
                llm_occ = cp.occupation.strip()
            if cp.initial_lump_sum is not None and 0 < cp.initial_lump_sum <= MAX_SUPPORTED_CAPITAL_INR:
                llm_lump = float(cp.initial_lump_sum)
            if cp.monthly_contribution is not None and 0 < cp.monthly_contribution <= MAX_SUPPORTED_CAPITAL_INR:
                llm_monthly = float(cp.monthly_contribution)
            if cp.quarterly_contribution is not None and 0 < cp.quarterly_contribution <= MAX_SUPPORTED_CAPITAL_INR:
                llm_quarterly = float(cp.quarterly_contribution)
            if cp.annual_contribution is not None and 0 < cp.annual_contribution <= MAX_SUPPORTED_CAPITAL_INR:
                llm_annual = float(cp.annual_contribution)
            if cp.contribution_type and cp.contribution_type.strip():
                llm_contribution_type = cp.contribution_type.strip().upper()
            if cp.capital_status and cp.capital_status.strip():
                llm_capital_status = cp.capital_status.strip().lower()
            if cp.monthly_income is not None and 0 < cp.monthly_income <= MAX_SUPPORTED_CAPITAL_INR:
                llm_monthly_income = float(cp.monthly_income)
            if cp.annual_income is not None and 0 < cp.annual_income <= MAX_SUPPORTED_CAPITAL_INR:
                llm_annual_income = float(cp.annual_income)
            if cp.horizon_months is not None and 1 <= cp.horizon_months <= 600:
                llm_horizon = int(cp.horizon_months)
                llm_horizon_approx = bool(cp.horizon_is_approximate)
                llm_horizon_span = (
                    cp.horizon_source_span
                    or cp.source_spans.get("investment_horizon")
                    or cp.source_spans.get("horizon_months")
                    or cp.source_spans.get("horizon")
                )
            if cp.emergency_fund_status in ("full", "partial", "none"):
                llm_emg = cp.emergency_fund_status
            if cp.experience_level in ("beginner", "intermediate", "experienced"):
                llm_exp = cp.experience_level
            if cp.knowledge_level in ("basic", "intermediate", "advanced"):
                llm_know = cp.knowledge_level
            if cp.experience_years is not None and 0.0 <= cp.experience_years <= 80.0:
                llm_exp_years = float(cp.experience_years)
            if cp.stated_risk_tolerance:
                llm_stated_tol = cp.stated_risk_tolerance
            if cp.explicit_sector_clearance:
                llm_explicit_clearance = True
            for ch in cp.company_characteristics:
                if isinstance(ch, str) and ch.strip():
                    llm_company_chars.append(ch.strip())
            for eh in cp.existing_holdings:
                if isinstance(eh, dict):
                    llm_existing_holdings.append(eh)
            if cp.has_contradiction and cp.contradiction_notes and len(cp.contradiction_notes.strip()) >= 15:
                llm_contradiction_notes.append(cp.contradiction_notes.strip())
            for g in cp.goals:
                if g.goal_name:
                    g_h = g.horizon_months or det_profile.horizon_months
                    # Reject goal horizon hallucinated from user age/retirement age
                    if det_profile.horizon_months is None and det_profile.personal_details.age and g_h == det_profile.personal_details.age * 12:
                        g_h = None
                    llm_goals.append(
                        ExtractedGoalItem(
                            goal_name=g.goal_name,
                            goal_type=g.goal_type or "wealth_creation",
                            target_amount=g.target_amount,
                            horizon_months=g_h,
                            horizon_years=round(g_h / 12, 1) if g_h else None,
                            time_horizon_category=(
                                HorizonCategory.SHORT_TERM
                                if (g_h and g_h < 12)
                                else (HorizonCategory.MEDIUM_TERM if (g_h and g_h <= 36) else (HorizonCategory.LONG_TERM if g_h else HorizonCategory.NOT_SPECIFIED))
                            ),
                            priority=len(llm_goals) + 1,
                            extraction_status=ExtractionStatus.EXPLICIT,
                        )
                    )
            for s in cp.preferred_sectors:
                canon = _normalize_canonical_sector(s, unknown_llm_sectors)
                if canon and _verify_sector_span_present(canon, cp.source_spans, clean_text, det_profile.preferences.preferred_sectors):
                    llm_pref_sectors.append(canon)
            for s in cp.excluded_sectors:
                canon = _normalize_canonical_sector(s, unknown_llm_sectors)
                if canon:
                    llm_excl_sectors.append(canon)

        # INDEPENDENT SEMANTIC VALIDATION OF LLM NUMBERS (Zero trust against age/income/year/qty leaks)
        if det_profile.personal_details.age is None and llm_age is not None and not det_profile.personal_details.age_range_label:
            # Verify the age integer actually appears in age context / text (never fabricated!)
            if str(llm_age) in clean_text or str(llm_age + 1) in clean_text:
                det_profile.personal_details.age = llm_age
                if "age" in det_profile.field_evidence:
                    det_profile.field_evidence["age"].value = llm_age
                    det_profile.field_evidence["age"].normalized_value = llm_age
                    det_profile.field_evidence["age"].status = FieldCompletenessStatus.PROVIDED
                    det_profile.field_evidence["age"].source_span = llm_age_span or str(llm_age)
                    det_profile.field_evidence["age"].source_type = "explicit"
                    det_profile.field_evidence["age"].extraction_source = "llm"

        if not det_profile.personal_details.occupation and llm_occ and llm_occ.lower() in clean_text.lower():
            det_profile.personal_details.occupation = llm_occ
            if "occupation" in det_profile.field_evidence:
                det_profile.field_evidence["occupation"].value = llm_occ
                det_profile.field_evidence["occupation"].normalized_value = llm_occ
                det_profile.field_evidence["occupation"].status = FieldCompletenessStatus.PROVIDED
                det_profile.field_evidence["occupation"].source_span = llm_occ
                det_profile.field_evidence["occupation"].source_type = "explicit"
                det_profile.field_evidence["occupation"].extraction_source = "llm"

        # Cross-validate LLM capital against non-monetary numbers (age, birth year, calendar year, salary, goal amount, holdings qty)
        stripped_money_text = _strip_non_monetary_context(clean_text)
        has_money_context = bool(re.search(r"(?:₹|rs\.?|inr|rupees?|\b(?:lakh|lakhs|lac|lacs|crore|crores|cr|thousand|k|invest|allocate|sip)\b)", stripped_money_text, re.IGNORECASE))
        disallowed_cap_vals = {
            float(v)
            for v in [
                det_profile.personal_details.age,
                det_profile.personal_details.birth_year,
                det_profile.personal_details.target_retirement_age,
                det_profile.personal_details.goal_target_age,
                det_profile.capital.monthly_income,
                det_profile.capital.annual_income,
                *[g.target_amount for g in det_profile.goals if g.target_amount],
                *[h.quantity for h in det_profile.existing_holdings if h.quantity],
            ]
            if v is not None
        }
        if llm_lump is not None and (llm_lump in disallowed_cap_vals or (1900 <= llm_lump <= 2100 and llm_lump == float(int(llm_lump)) and not re.search(rf"(?:₹|rs\.?|inr)\s*{int(llm_lump)}", clean_text, re.IGNORECASE)) or not has_money_context):
            det_warnings.append(f"Rejected ungrounded LLM capital suggestion (₹{llm_lump:,.0f}) lacking investable-capital context.")
            llm_lump = None
        if llm_monthly is not None and (llm_monthly in disallowed_cap_vals or not has_money_context):
            det_warnings.append(f"Rejected ungrounded LLM monthly contribution (₹{llm_monthly:,.0f}) lacking recurring investment context.")
            llm_monthly = None

        # Cross-validate LLM investment horizon rigorously against age, retirement age, experience years, and explicit text evidence!
        if llm_horizon is not None:
            masked_h_text = _mask_non_horizon_numeric_spans(clean_text)
            llm_yrs = round(llm_horizon / 12.0, 2)
            collides_with_age = (
                (det_profile.personal_details.age is not None and abs(llm_yrs - det_profile.personal_details.age) < 0.05)
                or (det_profile.personal_details.target_retirement_age is not None and abs(llm_yrs - det_profile.personal_details.target_retirement_age) < 0.05)
                or (det_profile.personal_details.potential_retirement_horizon_years is not None and abs(llm_yrs - det_profile.personal_details.potential_retirement_horizon_years) < 0.05)
                or (det_profile.experience.experience_years is not None and abs(llm_yrs - det_profile.experience.experience_years) < 0.05)
                or (det_profile.personal_details.derived_goal_horizon_months is not None and llm_horizon == det_profile.personal_details.derived_goal_horizon_months)
            )
            verified_span_det = (
                extract_investment_horizon_detailed(llm_horizon_span)
                if llm_horizon_span and llm_horizon_span.lower() in masked_h_text.lower()
                else None
            )
            span_confirms = bool(verified_span_det and verified_span_det["horizon_months"] == llm_horizon)
            det_already_ambig = det_profile.horizon_status in (
                FieldCompletenessStatus.AMBIGUOUS,
                FieldCompletenessStatus.EXPLICITLY_UNDECIDED,
                FieldCompletenessStatus.DERIVED,
            )
            if det_profile.horizon_months is None and (collides_with_age or det_already_ambig or not span_confirms):
                det_warnings.append(
                    f"Rejected ungrounded LLM horizon suggestion ({llm_horizon} months) that lacked unambiguous duration evidence separate from age/experience."
                )
                llm_horizon = None

        # Apply strictly validated updates without overwriting deterministic safety or undecided states
        low_text = clean_text.lower()
        if det_profile.personal_details.age_range_label is None and det_profile.personal_details.age is None and llm_age_range_label:
            if any(tok in low_text for tok in ("twenties", "thirties", "forties", "fifties", "sixties", "20s", "30s", "40s", "50s", "60s")):
                det_profile.personal_details.age_range_label = llm_age_range_label
        if det_profile.personal_details.birth_year is None and llm_birth_year is not None and str(llm_birth_year) in clean_text:
            det_profile.personal_details.birth_year = llm_birth_year
            if det_profile.personal_details.age is None:
                det_profile.personal_details.age = datetime.now().year - llm_birth_year
        if det_profile.personal_details.date_of_birth is None and llm_dob:
            if re.search(r"\b\d{4}-\d{2}-\d{2}\b", llm_dob) and any(part in clean_text for part in llm_dob.split("-")[:1]):
                det_profile.personal_details.date_of_birth = llm_dob
        if det_profile.personal_details.target_retirement_age is None and llm_target_ret_age is not None:
            if str(llm_target_ret_age) in clean_text and re.search(r"\bretir", low_text):
                det_profile.personal_details.target_retirement_age = llm_target_ret_age
                if det_profile.personal_details.age is not None and llm_target_ret_age > det_profile.personal_details.age:
                    det_profile.personal_details.potential_retirement_horizon_years = float(llm_target_ret_age - det_profile.personal_details.age)

        # Income fields (strictly distinct from investable capital; require income cue)
        has_income_cue = bool(re.search(r"\b(?:earn|salary|income|ctc|package|take[- ]?home|lpa|p\.a\.|per\s+month\s+salary)\b", low_text))
        if det_profile.capital.monthly_income is None and llm_monthly_income is not None and has_income_cue:
            if re.search(r"\b(?:month|monthly|p\.m\.|per\s+month)\b", low_text) and llm_monthly_income != det_profile.capital.initial_lump_sum:
                det_profile.capital.monthly_income = llm_monthly_income
        if det_profile.capital.annual_income is None and llm_annual_income is not None and has_income_cue:
            if re.search(r"\b(?:year|yearly|annual|annually|lpa|ctc|package|per\s+annum|p\.a\.)\b", low_text) and llm_annual_income != det_profile.capital.initial_lump_sum:
                det_profile.capital.annual_income = llm_annual_income

        cap_field_meta = det_profile.field_evidence.get("investment_amount")
        cap_is_special = bool(
            cap_field_meta
            and cap_field_meta.status in (
                FieldCompletenessStatus.EXPLICITLY_UNDECIDED,
                FieldCompletenessStatus.EXPLICITLY_DECLINED,
                FieldCompletenessStatus.INVALID,
                FieldCompletenessStatus.AMBIGUOUS,
            )
        )
        if not cap_is_special:
            if det_profile.capital.initial_lump_sum is None and llm_lump is not None and det_profile.capital.monthly_contribution is None:
                det_profile.capital.initial_lump_sum = llm_lump
                det_profile.capital.contribution_type = ContributionType.LUMP_SUM
                det_profile.capital.capital_status = CapitalAvailabilityStatus.SPECIFIED
                if cap_field_meta:
                    cap_field_meta.value = llm_lump
                    cap_field_meta.normalized_value = llm_lump
                    cap_field_meta.status = FieldCompletenessStatus.PROVIDED
                    cap_field_meta.extraction_status = ExtractionStatus.EXPLICIT
                    cap_field_meta.validation_status = ValidationStatus.VALID
                    cap_field_meta.extraction_source = "llm"
            if det_profile.capital.monthly_contribution is None and llm_monthly is not None and det_profile.capital.initial_lump_sum is None:
                det_profile.capital.monthly_contribution = llm_monthly
                det_profile.capital.contribution_type = ContributionType.MONTHLY_SIP
                det_profile.capital.contribution_frequency = ContributionFrequency.MONTHLY
                det_profile.capital.capital_status = CapitalAvailabilityStatus.SPECIFIED
                mc_meta = det_profile.field_evidence.get("monthly_contribution")
                if mc_meta:
                    mc_meta.value = llm_monthly
                    mc_meta.normalized_value = llm_monthly
                    mc_meta.status = FieldCompletenessStatus.PROVIDED
                    mc_meta.extraction_status = ExtractionStatus.EXPLICIT
                    mc_meta.validation_status = ValidationStatus.VALID
                    mc_meta.extraction_source = "llm"
                else:
                    det_profile.field_evidence["monthly_contribution"] = ExtractedFieldMeta(
                        field_name="monthly_contribution",
                        value=llm_monthly,
                        normalized_value=llm_monthly,
                        data_type="number",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        extraction_source="llm",
                        is_explicit=True,
                    )
                if cap_field_meta and cap_field_meta.value is None:
                    cap_field_meta.value = llm_monthly
                    cap_field_meta.normalized_value = llm_monthly
                    cap_field_meta.status = FieldCompletenessStatus.PROVIDED
                    cap_field_meta.extraction_status = ExtractionStatus.EXPLICIT
                    cap_field_meta.validation_status = ValidationStatus.VALID
                    cap_field_meta.extraction_source = "llm"
            if det_profile.capital.quarterly_contribution is None and llm_quarterly is not None and llm_quarterly not in disallowed_cap_vals:
                if has_money_context and re.search(r"\b(?:quarter|quarterly|every\s+3\s+months)\b", low_text):
                    det_profile.capital.quarterly_contribution = llm_quarterly
                    det_profile.field_evidence["quarterly_contribution"] = ExtractedFieldMeta(
                        field_name="quarterly_contribution",
                        value=llm_quarterly,
                        normalized_value=llm_quarterly,
                        data_type="number",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        extraction_source="llm",
                        is_explicit=True,
                    )
                    if det_profile.capital.initial_lump_sum is None and det_profile.capital.monthly_contribution is None:
                        det_profile.capital.contribution_type = ContributionType.QUARTERLY_SIP
                        det_profile.capital.contribution_frequency = ContributionFrequency.QUARTERLY
                        det_profile.capital.capital_status = CapitalAvailabilityStatus.SPECIFIED
            if det_profile.capital.annual_contribution is None and llm_annual is not None and llm_annual not in disallowed_cap_vals:
                if has_money_context and re.search(r"\b(?:annual|annually|yearly|every\s+year|per\s+year)\b", low_text):
                    det_profile.capital.annual_contribution = llm_annual
                    det_profile.field_evidence["annual_contribution"] = ExtractedFieldMeta(
                        field_name="annual_contribution",
                        value=llm_annual,
                        normalized_value=llm_annual,
                        data_type="number",
                        status=FieldCompletenessStatus.PROVIDED,
                        extraction_status=ExtractionStatus.EXPLICIT,
                        validation_status=ValidationStatus.VALID,
                        extraction_source="llm",
                        is_explicit=True,
                    )
                    if det_profile.capital.initial_lump_sum is None and det_profile.capital.monthly_contribution is None and det_profile.capital.quarterly_contribution is None:
                        det_profile.capital.contribution_type = ContributionType.ANNUAL_CONTRIBUTION
                        det_profile.capital.contribution_frequency = ContributionFrequency.ANNUAL
                        det_profile.capital.capital_status = CapitalAvailabilityStatus.SPECIFIED
            if det_profile.capital.contribution_type == ContributionType.NOT_SPECIFIED and llm_contribution_type in {c.value for c in ContributionType}:
                if det_profile.effective_investable_capital() is not None or llm_contribution_type in ("UNDECIDED", "REFUSED"):
                    det_profile.capital.contribution_type = ContributionType(llm_contribution_type)
            if det_profile.capital.capital_status == CapitalAvailabilityStatus.NOT_SPECIFIED and llm_capital_status in ("undecided", "refused_to_disclose"):
                if llm_capital_status == "undecided" and re.search(r"\b(?:undecided|not\s+decided|haven'?t\s+decided|not\s+sure\s+how\s+much)\b", low_text):
                    det_profile.capital.capital_status = CapitalAvailabilityStatus.UNDECIDED
                elif llm_capital_status == "refused_to_disclose" and re.search(r"\b(?:prefer\s+not\s+to\s+say|don'?t\s+want\s+to\s+disclose|rather\s+not\s+share)\b", low_text):
                    det_profile.capital.capital_status = CapitalAvailabilityStatus.REFUSED_TO_DISCLOSE

        if det_profile.horizon_months is None and llm_horizon is not None and not is_horizon_explicitly_undecided(clean_text):
            det_profile.horizon_months = llm_horizon
            det_profile.horizon_years = round(llm_horizon / 12, 1)
            det_profile.horizon_is_approximate = llm_horizon_approx
            det_profile.horizon_source_span = llm_horizon_span
            det_profile.horizon_status = FieldCompletenessStatus.PROVIDED
            det_profile.horizon_category = (
                HorizonCategory.SHORT_TERM if llm_horizon < 12 else (HorizonCategory.MEDIUM_TERM if llm_horizon <= 36 else HorizonCategory.LONG_TERM)
            )
            if "investment_horizon" in det_profile.field_evidence:
                hm = det_profile.field_evidence["investment_horizon"]
                hm.value = llm_horizon
                hm.normalized_value = llm_horizon
                hm.status = FieldCompletenessStatus.PROVIDED
                hm.validation_status = ValidationStatus.VALID
                hm.source_span = llm_horizon_span
                hm.source_type = "normalized" if llm_horizon_approx else "explicit"
                hm.is_approximate = llm_horizon_approx
                hm.extraction_source = "llm"

        if det_profile.risk.emergency_fund_status == "unspecified" and llm_emg:
            det_profile.risk.emergency_fund_status = llm_emg
            emg_meta = det_profile.field_evidence.get("emergency_reserve")
            if emg_meta:
                emg_meta.value = llm_emg
                emg_meta.status = FieldCompletenessStatus.PROVIDED
                emg_meta.extraction_status = ExtractionStatus.EXPLICIT
                emg_meta.validation_status = ValidationStatus.VALID
                emg_meta.extraction_source = "llm"
                emg_meta.is_explicit = True
            else:
                det_profile.field_evidence["emergency_reserve"] = ExtractedFieldMeta(
                    field_name="emergency_reserve",
                    value=llm_emg,
                    data_type="string",
                    status=FieldCompletenessStatus.PROVIDED,
                    extraction_status=ExtractionStatus.EXPLICIT,
                    validation_status=ValidationStatus.VALID,
                    extraction_source="llm",
                    is_explicit=True,
                )

        if det_profile.experience.experience_level == "unspecified" and llm_exp:
            # Never infer experience solely from occupation/age when no experience phrase exists
            if any(w in clean_text.lower() for w in ["experience", "beginner", "novice", "mutual fund", "stock", "trade", "investing for", "never invested", "fd"]):
                det_profile.experience.experience_level = llm_exp
                det_profile.experience.knowledge_level = llm_know or ("basic" if llm_exp == "beginner" else ("advanced" if llm_exp == "experienced" else "intermediate"))
                if "investment_experience" in det_profile.field_evidence:
                    det_profile.field_evidence["investment_experience"].value = llm_exp
                    det_profile.field_evidence["investment_experience"].status = FieldCompletenessStatus.PROVIDED
                    det_profile.field_evidence["investment_experience"].validation_status = ValidationStatus.VALID
                    det_profile.field_evidence["investment_experience"].extraction_source = "llm"

        if not det_profile.goals and llm_goals:
            det_profile.goals = llm_goals
            if "financial_goals" in det_profile.field_evidence:
                det_profile.field_evidence["financial_goals"].value = [g.goal_name for g in llm_goals]
                det_profile.field_evidence["financial_goals"].status = FieldCompletenessStatus.PROVIDED
                det_profile.field_evidence["financial_goals"].validation_status = ValidationStatus.VALID
                det_profile.field_evidence["financial_goals"].extraction_source = "llm"

        if llm_explicit_clearance or det_profile.preferences.explicit_clearance_requested:
            det_profile.preferences.preferred_sectors = []
            det_profile.preferences.excluded_sectors = []
            det_profile.preferences.explicit_clearance_requested = True
            det_profile.preferences.sector_preference_mode = SectorPreferenceMode.UNRESTRICTED
        else:
            # Merge deterministic verified exclusions/preferences cleanly
            combined_excl = sorted(set(det_profile.preferences.excluded_sectors) | set(llm_excl_sectors))
            combined_pref = sorted((set(det_profile.preferences.preferred_sectors) | set(llm_pref_sectors)) - set(combined_excl))
            det_profile.preferences.excluded_sectors = combined_excl
            det_profile.preferences.preferred_sectors = combined_pref

        if unknown_llm_sectors:
            det_warnings.append(f"Ignored unrecognized sector names from model response: {', '.join(sorted(set(unknown_llm_sectors)))}.")

        if det_profile.experience.experience_years is None and llm_exp_years is not None:
            if (det_profile.personal_details.age is None or abs(llm_exp_years - det_profile.personal_details.age) > 0.05) and re.search(r"\b(?:experience|investing\s+for|trading\s+for|market\s+for)\b", low_text):
                det_profile.experience.experience_years = llm_exp_years

        if llm_company_chars:
            existing_chars = {c.lower() for c in det_profile.preferences.company_characteristics}
            for ch in llm_company_chars:
                ch_tokens = [w for w in re.findall(r"[a-z]{4,}", ch.lower()) if w not in ("with", "from", "that", "have", "high", "good", "strong")]
                if ch.lower() not in existing_chars and (not ch_tokens or any(tok in low_text for tok in ch_tokens)):
                    det_profile.preferences.company_characteristics.append(ch)
                    existing_chars.add(ch.lower())

        if llm_existing_holdings:
            try:
                from backend.schemas.nlp_profile import ExtractedExistingHolding
                from backend.services.company_resolution_service import company_resolution_service as _crs
            except ImportError:
                from schemas.nlp_profile import ExtractedExistingHolding
                from services.company_resolution_service import company_resolution_service as _crs
            existing_syms = {h.symbol.upper() for h in det_profile.existing_holdings}
            has_hold_cue = bool(re.search(r"\b(?:hold|holding|own|already\s+have|existing\s+portfolio|shares?\s+of)\b", low_text))
            if has_hold_cue:
                for eh in llm_existing_holdings:
                    raw_sym = str(eh.get("symbol") or eh.get("company_name") or "").strip()
                    if not raw_sym or raw_sym.lower() not in low_text:
                        continue
                    res_c = _crs.resolve_company(raw_sym)
                    if res_c.matched_symbol and res_c.matched_symbol.upper() not in existing_syms:
                        qty_val = eh.get("quantity")
                        qty_int = int(qty_val) if isinstance(qty_val, (int, float)) and qty_val > 0 else None
                        det_profile.existing_holdings.append(
                            ExtractedExistingHolding(
                                symbol=res_c.matched_symbol.upper(),
                                company_name=res_c.company_name,
                                exchange=res_c.exchange,
                                quantity=qty_int,
                                source_span=raw_sym,
                            )
                        )
                        existing_syms.add(res_c.matched_symbol.upper())

        # Re-run deterministic separated risk & completeness so LLM NEVER bypasses suitability caps!
        combined_risk_text = f"{clean_text} {llm_stated_tol or ''}".strip() if llm_stated_tol and det_profile.risk.tolerance_category == RiskCategoryEnum.UNASSESSED else clean_text
        re_risk, re_contradictions, _ = evaluate_separated_risk_assessment(
            text=combined_risk_text,
            horizon_months=det_profile.horizon_months,
            goals=det_profile.goals,
            emergency_fund_status=det_profile.risk.emergency_fund_status,
            loss_capacity_emergency_months=det_profile.risk.loss_capacity_emergency_months,
            liquidity_needed_months=det_profile.capital.liquidity_needed_months,
            liquidity_notes=det_profile.capital.liquidity_notes,
            experience_level=det_profile.experience.experience_level,
            max_single_stock_pct=det_profile.preferences.max_single_stock_pct,
        )
        # Note: deliberately ignore cp.risk_category (LLM must never determine risk tier).
        # Surface grounded LLM contradiction notes as non-silent audit warnings if deterministic rules didn't already catch them.
        if llm_contradiction_notes and not re_contradictions:
            det_warnings.append(
                f"AI flagged potential requirement tension for review: {llm_contradiction_notes[0][:240]}"
            )
        det_profile.risk = re_risk
        det_profile.contradictions = re_contradictions
        det_profile.fiduciary_audit_notes = _sanitize_unsupported_claims(det_profile.fiduciary_audit_notes, det_warnings)
        det_profile.validation_warnings = det_warnings
        det_profile.extraction_method = used_model
        try:
            from backend.agent.prompts import get_prompt_spec as _gps
        except ImportError:
            from agent.prompts import get_prompt_spec as _gps
        _nlp_spec = _gps("nlp_profile_extractor")
        det_profile.extraction_metadata.update(
            {
                "llm_used": True,
                "llm_model": used_model,
                "llm_status": "partial_chunk_failure" if chunk_errors else "succeeded",
                "chunks_total": len(chunks),
                "chunks_succeeded": len(chunk_payloads),
                "chunk_errors": chunk_errors,
                **_nlp_spec.metadata(),
            }
        )
        evaluate_completeness_and_clarifications(det_profile)
    elif llm_attempted or chunk_errors:
        det_profile.extraction_metadata.update(
            {
                "llm_used": False,
                "llm_status": "fallback_deterministic",
                "llm_error_reason": chunk_errors[0] if chunk_errors else "unavailable",
                "chunks_total": len(chunks),
                "chunks_succeeded": 0,
            }
        )
        if chunk_errors:
            det_profile.validation_warnings.append(
                f"Gemini AI extraction fell back to deterministic rules ({chunk_errors[0]}). Please review extracted fields."
            )

    if db:
        map_profile_to_questionnaire_options(det_profile, db)

    return det_profile
