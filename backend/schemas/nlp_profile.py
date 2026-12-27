"""
Evidence-Based Structured Investor Information Schemas.
Defines typed Pydantic models for natural-language investor information extraction,
strict separation of extraction vs suitability/risk scoring, traceability,
conflict detection, stateless replacement vs continuation semantics, and clarification.

Version: 2026.12-v2.0
Authoritative Date: 2026-12-13
"""

from enum import Enum
from typing import Dict, Any, List, Optional, Literal
from pydantic import BaseModel, Field, field_validator
import uuid


MAX_NLP_INPUT_LENGTH = 8000
MAX_SUPPORTED_CAPITAL_INR = 1_000_000_000.0  # ₹100 Crore upper bound for individual portfolio sizing


class ExtractionStatus(str, Enum):
    """Enum classifying whether a field was explicitly stated, normalized, inferred, derived, undecided, declined, or omitted."""
    EXPLICIT = "EXPLICIT"
    NORMALIZED_FROM_TEXT = "NORMALIZED_FROM_TEXT"
    INFERRED = "INFERRED"
    DERIVED = "DERIVED"
    UNDECIDED = "UNDECIDED"
    DECLINED = "DECLINED"
    NOT_PROVIDED = "NOT_PROVIDED"


class ValidationStatus(str, Enum):
    """Enum representing validation outcome for an extracted investor profile field."""
    VALID = "VALID"
    REQUIRES_CONFIRMATION = "REQUIRES_CONFIRMATION"
    MISSING = "MISSING"
    AMBIGUOUS = "AMBIGUOUS"
    INVALID = "INVALID"
    CONFLICT = "CONFLICT"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class FieldCompletenessStatus(str, Enum):
    """Enum tracking whether an investor profile field is provided, undecided, declined, missing, ambiguous, conflicting, invalid, or derived."""
    PROVIDED = "PROVIDED"
    EXPLICITLY_UNDECIDED = "EXPLICITLY_UNDECIDED"
    EXPLICITLY_DECLINED = "EXPLICITLY_DECLINED"
    NOT_PROVIDED = "NOT_PROVIDED"
    AMBIGUOUS = "AMBIGUOUS"
    CONFLICTING = "CONFLICTING"
    INVALID = "INVALID"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    DERIVED = "DERIVED"


class ContributionType(str, Enum):
    """Enum classifying an investor's planned funding style (lump sum, recurring SIP, both, undecided, refused, or unspecified)."""
    LUMP_SUM = "LUMP_SUM"
    MONTHLY_SIP = "MONTHLY_SIP"
    QUARTERLY_SIP = "QUARTERLY_SIP"
    ANNUAL_CONTRIBUTION = "ANNUAL_CONTRIBUTION"
    BOTH = "BOTH"
    UNDECIDED = "UNDECIDED"
    REFUSED = "REFUSED"
    NOT_SPECIFIED = "NOT_SPECIFIED"


class ContributionFrequency(str, Enum):
    """Enum specifying the cadence of planned investment contributions."""
    ONE_TIME = "one_time"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"
    HYBRID = "hybrid"
    RANGE = "range"
    UNDECIDED = "undecided"
    REFUSED = "refused"
    UNSPECIFIED = "unspecified"


class CapitalAvailabilityStatus(str, Enum):
    """Enum indicating whether investable capital is specified, undecided, refused, invalid, or not specified."""
    SPECIFIED = "specified"
    UNDECIDED = "undecided"
    REFUSED_TO_DISCLOSE = "refused_to_disclose"
    INVALID = "invalid"
    NOT_SPECIFIED = "not_specified"


class HorizonCategory(str, Enum):
    """Enum bucketing investment horizons into short, medium, long term, or unspecified."""
    SHORT_TERM = "SHORT_TERM"       # < 12 months
    MEDIUM_TERM = "MEDIUM_TERM"     # 12 to 36 months
    LONG_TERM = "LONG_TERM"         # > 36 months
    NOT_SPECIFIED = "NOT_SPECIFIED"


class RiskCategoryEnum(str, Enum):
    """Enum for five-tier investor risk classification including an unassessed state."""
    VERY_CONSERVATIVE = "very_conservative"
    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    GROWTH = "growth"
    AGGRESSIVE = "aggressive"
    UNASSESSED = "unassessed"


class SectorPreferenceMode(str, Enum):
    """Enum describing how sector preferences should be interpreted (unrestricted, include-only, prefer, exclude, mixed, unspecified, or ambiguous)."""
    UNRESTRICTED = "unrestricted"
    NO_PREFERENCE = "no_preference"
    PREFER_SELECTED = "prefer_selected"
    INCLUDE_ONLY = "include_only"
    EXCLUDE_SELECTED = "exclude_selected"
    MIXED_INCLUDE_AND_EXCLUDE = "mixed_include_and_exclude"
    UNSPECIFIED = "unspecified"
    AMBIGUOUS = "ambiguous"


class ProfileCompletionStatus(str, Enum):
    """Enum tracking onboarding progress from extraction completion through portfolio-generation eligibility."""
    EXTRACTION_COMPLETED = "extraction_completed"
    INVESTOR_PROFILE_INCOMPLETE = "investor_profile_incomplete"
    CLARIFICATION_REQUIRED = "clarification_required"
    RISK_ASSESSMENT_PENDING = "risk_assessment_pending"
    AWAITING_USER_CONFIRMATION = "awaiting_user_confirmation"
    PROFILE_COMPLETE = "profile_complete"
    ELIGIBLE_FOR_PORTFOLIO_GENERATION = "eligible_for_portfolio_generation"


class RiskAssessmentStatus(str, Enum):
    """Enum indicating whether risk profiling is pending, blocked by conflicts, preliminary, or deterministically assessed."""
    PENDING_INSUFFICIENT_DATA = "pending_insufficient_data"
    CONFLICT_RESOLUTION_REQUIRED = "conflict_resolution_required"
    PRELIMINARY_INCOMPLETE = "preliminary_incomplete"
    ASSESSED_DETERMINISTICALLY = "assessed_deterministically"


class ExtractedFieldMeta(BaseModel):
    """Evidence and provenance metadata for each extracted investor parameter."""
    field_name: str
    value: Any = None
    normalized_value: Any = None
    data_type: str = "string"
    status: FieldCompletenessStatus = FieldCompletenessStatus.NOT_PROVIDED
    extraction_status: ExtractionStatus = ExtractionStatus.NOT_PROVIDED
    validation_status: ValidationStatus = ValidationStatus.REQUIRES_CONFIRMATION
    source_span: Optional[str] = None
    source_type: Optional[Literal["explicit", "derived", "normalized", "user_confirmed"]] = None
    extraction_source: str = "none"  # llm | deterministic | user_confirmed | derived | none
    is_explicit: bool = False
    is_derived: bool = False
    is_approximate: bool = False
    user_confirmed: bool = False
    requires_confirmation: bool = False
    validation_warning: Optional[str] = None
    clarification_prompt: Optional[str] = None


class ExtractedPersonalDetails(BaseModel):
    """Voluntarily stated personal context (never used alone to infer risk, sectors, or investment horizon)."""
    full_name: Optional[str] = None
    age: Optional[int] = None
    age_range_label: Optional[str] = None
    birth_year: Optional[int] = None
    date_of_birth: Optional[str] = None
    target_retirement_age: Optional[int] = None
    goal_target_age: Optional[int] = None
    potential_retirement_horizon_years: Optional[float] = None
    derived_goal_horizon_months: Optional[int] = None
    occupation: Optional[str] = None
    income_stability: str = "unspecified"  # stable_salaried | variable_self_employed | retired_pension | irregular | unspecified
    financial_obligations: List[str] = Field(default_factory=list)
    source_spans: Dict[str, str] = Field(default_factory=dict)


class ExtractedGoalItem(BaseModel):
    """Structured financial goal extracted from conversation or text."""
    goal_id: Optional[str] = None
    goal_name: str
    goal_type: str = "wealth_creation"
    target_amount: Optional[float] = None
    horizon_months: Optional[int] = None
    horizon_years: Optional[float] = None
    time_horizon_category: HorizonCategory = HorizonCategory.NOT_SPECIFIED
    priority: int = 1
    source_span: Optional[str] = None
    extraction_status: ExtractionStatus = ExtractionStatus.EXPLICIT

    @property
    def target_horizon_months(self) -> Optional[int]:
        """Expose `horizon_months` under the legacy `target_horizon_months` alias."""
        return self.horizon_months


class ExtractedExistingHolding(BaseModel):
    """Existing stock or portfolio holding mentioned by the investor."""
    symbol: str
    company_name: Optional[str] = None
    exchange: str = "NSE"
    quantity: Optional[int] = None
    average_purchase_price: Optional[float] = None
    current_value: Optional[float] = None
    source_span: Optional[str] = None


class ExtractedCapitalDetails(BaseModel):
    """Investment capital, recurring contribution schedule, income, and liquidity constraints."""
    initial_lump_sum: Optional[float] = None
    monthly_contribution: Optional[float] = None
    quarterly_contribution: Optional[float] = None
    annual_contribution: Optional[float] = None
    capital_range_min: Optional[float] = None
    capital_range_max: Optional[float] = None
    contribution_type: ContributionType = ContributionType.NOT_SPECIFIED
    contribution_frequency: ContributionFrequency = ContributionFrequency.UNSPECIFIED
    capital_status: CapitalAvailabilityStatus = CapitalAvailabilityStatus.NOT_SPECIFIED
    currency_code: str = "INR"
    monthly_income: Optional[float] = None
    annual_income: Optional[float] = None
    monthly_savings: Optional[float] = None
    existing_portfolio_value: Optional[float] = None
    net_worth: Optional[float] = None
    emergency_reserve_amount: Optional[float] = None
    liquidity_needed_months: Optional[int] = None
    liquidity_notes: Optional[str] = None
    source_span: Optional[str] = None


class ExtractedRiskDetails(BaseModel):
    """
    Explicitly separates:
    1. Risk Tolerance (psychological comfort with volatility & losses)
    2. Risk Capacity (financial ability to withstand losses)
    3. Risk Requirement (return/risk implied by goal & horizon)
    """
    stated_tolerance: Optional[str] = None
    tolerance_category: RiskCategoryEnum = RiskCategoryEnum.UNASSESSED
    tolerance_score: Optional[float] = None
    risk_capacity_status: str = "unknown"  # high | medium | low | unknown | pending
    capacity_category: RiskCategoryEnum = RiskCategoryEnum.UNASSESSED
    capacity_score: Optional[float] = None
    risk_requirement_category: RiskCategoryEnum = RiskCategoryEnum.UNASSESSED
    risk_requirement_notes: Optional[str] = None
    loss_capacity_emergency_months: Optional[float] = None
    emergency_fund_status: str = "unspecified"  # full | partial | none | unspecified
    assessed_risk_category: RiskCategoryEnum = RiskCategoryEnum.UNASSESSED
    risk_assessment_status: RiskAssessmentStatus = RiskAssessmentStatus.PENDING_INSUFFICIENT_DATA
    target_volatility_pct: Optional[float] = None
    is_conflict_detected: bool = False
    conflict_description: Optional[str] = None
    fiduciary_safeguards_applied: List[str] = Field(default_factory=list)


class ExtractedSecurityPreference(BaseModel):
    """Specific stock/security preferred or excluded by the investor."""
    company_name: str
    resolved_symbol: str
    exchange: str = "NSE"
    bse_code: Optional[str] = None
    isin: Optional[str] = None
    confidence: float = 1.0
    source_span: Optional[str] = None


class ExtractedSectorConstraint(BaseModel):
    """Quantitative sector exposure constraint extracted from natural language."""
    sector: str
    operator: str = "LTE"  # LTE, GTE, EQ, LT, GT
    value: float = 20.0
    unit: str = "PERCENT"
    source_span: Optional[str] = None


class ConditionalConstraintItem(BaseModel):
    """Conditional or qualified requirement preserving nuance rather than forcing binary inclusion/exclusion."""
    target: str
    condition_text: str
    constraint_type: str = "other"  # sector_conditional | subsector_exclusion | volatility_cap | return_target | liquidity | market_cap | rebalancing | other
    source_span: Optional[str] = None


class ExtractedInvestmentPreferences(BaseModel):
    """Preferences vs strict negative exclusions with explicit preference mode."""
    preferred_sectors: List[str] = Field(default_factory=list)
    excluded_sectors: List[str] = Field(default_factory=list)
    sector_preference_mode: SectorPreferenceMode = SectorPreferenceMode.UNSPECIFIED
    excluded_instruments: List[str] = Field(default_factory=list)
    preferred_securities: List[ExtractedSecurityPreference] = Field(default_factory=list)
    excluded_securities: List[ExtractedSecurityPreference] = Field(default_factory=list)
    sector_constraints: List[ExtractedSectorConstraint] = Field(default_factory=list)
    conditional_constraints: List[ConditionalConstraintItem] = Field(default_factory=list)
    investment_style: Optional[str] = None
    market_cap_preference: Optional[str] = None
    rebalancing_preference: Optional[str] = None
    max_single_stock_pct: Optional[float] = None
    max_sector_pct: Optional[float] = None
    target_return_pct: Optional[float] = None
    max_drawdown_pct: Optional[float] = None
    min_liquidity_notes: Optional[str] = None
    company_characteristics: List[str] = Field(default_factory=list)
    soft_preferences_notes: Optional[str] = None
    explicit_clearance_requested: bool = False


class ExtractedInvestorExperience(BaseModel):
    """Investment knowledge and market experience level (never fabricated or equated to investment horizon)."""
    experience_level: str = "unspecified"  # beginner | intermediate | experienced | unspecified
    knowledge_level: str = "unspecified"   # basic | intermediate | advanced | unspecified
    experience_years: Optional[float] = None
    source_span: Optional[str] = None


class MappedQuestionnaireAnswerItem(BaseModel):
    """Direct mapping to existing RiskQuestion & RiskQuestionOption in PostgreSQL."""
    question_id: str
    question_code: str
    question_text: str
    selected_option_id: str
    selected_option_code: str
    selected_option_label: str
    score: float
    mapped_from_field: str
    extraction_status: ExtractionStatus = ExtractionStatus.NORMALIZED_FROM_TEXT


class ContradictionItem(BaseModel):
    """Identified conflict in investor requirements."""
    conflict_code: str
    title: str
    description: str
    conflicting_elements: List[str]
    suggested_tradeoff_resolution: str

    @property
    def code(self) -> str:
        """Expose `conflict_code` under the shorter `code` alias."""
        return self.conflict_code


class ClarificationQuestionItem(BaseModel):
    """Targeted contextual follow-up prompt for missing, ambiguous, or conflicting fields."""
    field_name: str
    question: str
    reason: str
    priority: int = 1  # 1=mandatory profile, 2=risk suitability, 3=monetary portfolio generation, 4=optional
    input_kind: Literal["number", "choice", "text", "boolean"] = "choice"
    options: List[str] = Field(default_factory=list)


class UnsupportedRequirementItem(BaseModel):
    """Requirements explicitly mentioned by user that fall outside Lucid's equity delivery engine scope."""
    requirement_text: str
    reason: str


class SavedProfileDiffItem(BaseModel):
    """Explicit difference between existing user-confirmed profile data and current draft."""
    field_name: str
    label: str
    saved_value: Any = None
    draft_value: Any = None
    change_type: Literal["added", "changed", "cleared_in_draft", "unchanged"] = "changed"


class StructuredInvestorProfile(BaseModel):
    """
    Authoritative, validated investor profile draft generated from natural language.
    Missing fields remain None / unknown / unassessed rather than fabricated defaults.
    """
    extraction_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    request_id: Optional[str] = None
    input_revision: int = 1
    input_fingerprint: str = ""
    analysis_mode: Literal["replace", "continue"] = "replace"

    portfolio_name: Optional[str] = None
    personal_details: ExtractedPersonalDetails = Field(default_factory=ExtractedPersonalDetails)
    capital: ExtractedCapitalDetails = Field(default_factory=ExtractedCapitalDetails)
    horizon_months: Optional[int] = None
    horizon_years: Optional[float] = None
    horizon_is_approximate: bool = False
    horizon_source_span: Optional[str] = None
    derived_horizon_months: Optional[int] = None
    horizon_category: HorizonCategory = HorizonCategory.NOT_SPECIFIED
    horizon_status: FieldCompletenessStatus = FieldCompletenessStatus.NOT_PROVIDED
    manually_corrected_fields: List[str] = Field(default_factory=list)
    goals: List[ExtractedGoalItem] = Field(default_factory=list)
    risk: ExtractedRiskDetails = Field(default_factory=ExtractedRiskDetails)
    preferences: ExtractedInvestmentPreferences = Field(default_factory=ExtractedInvestmentPreferences)
    experience: ExtractedInvestorExperience = Field(default_factory=ExtractedInvestorExperience)
    existing_holdings: List[ExtractedExistingHolding] = Field(default_factory=list)
    additional_context: Optional[str] = None
    cleaned_user_prompt: str = ""

    # Completeness, Eligibility & Evidence
    is_ready_for_recommendation: bool = False
    eligible_for_portfolio_generation: bool = False
    eligibility_blocking_reasons: List[str] = Field(default_factory=list)
    preliminary_analysis_only: bool = False
    completion_status: ProfileCompletionStatus = ProfileCompletionStatus.INVESTOR_PROFILE_INCOMPLETE
    missing_mandatory_fields: List[str] = Field(default_factory=list)
    ambiguous_fields: List[str] = Field(default_factory=list)
    conflicting_fields: List[str] = Field(default_factory=list)
    contradictions: List[ContradictionItem] = Field(default_factory=list)
    clarification_questions: List[str] = Field(default_factory=list)
    clarification_items: List[ClarificationQuestionItem] = Field(default_factory=list)
    validation_warnings: List[str] = Field(default_factory=list)
    unsupported_requirements: List[UnsupportedRequirementItem] = Field(default_factory=list)
    fiduciary_audit_notes: List[str] = Field(default_factory=list)
    field_evidence: Dict[str, ExtractedFieldMeta] = Field(default_factory=dict)
    mapped_questionnaire_answers: List[MappedQuestionnaireAnswerItem] = Field(default_factory=list)
    extraction_method: str = "deterministic_structured_extractor"
    extraction_metadata: Dict[str, Any] = Field(default_factory=dict)
    confidence_score: Optional[float] = None

    @property
    def missing_fields(self) -> List[ExtractedFieldMeta]:
        """Return field metadata entries that are unprovided, undecided, declined, ambiguous, invalid, or need confirmation."""
        return [
            meta for meta in self.field_evidence.values()
            if meta.status in {
                FieldCompletenessStatus.NOT_PROVIDED,
                FieldCompletenessStatus.EXPLICITLY_UNDECIDED,
                FieldCompletenessStatus.EXPLICITLY_DECLINED,
                FieldCompletenessStatus.AMBIGUOUS,
                FieldCompletenessStatus.INVALID,
            }
            or meta.extraction_status == ExtractionStatus.NOT_PROVIDED
            or meta.validation_status == ValidationStatus.REQUIRES_CONFIRMATION
        ]

    def effective_investable_capital(self) -> Optional[float]:
        """Returns explicitly specified investable capital without inventing a synthetic fallback."""
        if self.capital.initial_lump_sum is not None:
            return float(self.capital.initial_lump_sum)
        if self.capital.monthly_contribution is not None:
            return float(self.capital.monthly_contribution) * 12.0
        if self.capital.quarterly_contribution is not None:
            return float(self.capital.quarterly_contribution) * 4.0
        if self.capital.annual_contribution is not None:
            return float(self.capital.annual_contribution)
        return None

    def to_extracted_profile_dict(self) -> Dict[str, Any]:
        """Flatten this structured profile into the legacy dictionary format consumed by API responses and onboarding UI."""
        amt = self.effective_investable_capital()
        risk_val = self.risk.assessed_risk_category.value
        name_fallback = (
            self.portfolio_name
            or (f"{self.goals[0].goal_name} Basket" if self.goals else None)
            or (f"AI {risk_val.capitalize()} Equity Basket" if risk_val != RiskCategoryEnum.UNASSESSED.value else None)
        )
        return {
            "portfolio_name": name_fallback,
            "investment_amount": amt,
            "initial_lump_sum": self.capital.initial_lump_sum,
            "monthly_contribution": self.capital.monthly_contribution,
            "quarterly_contribution": self.capital.quarterly_contribution,
            "annual_contribution": self.capital.annual_contribution,
            "contribution_type": self.capital.contribution_type.value,
            "contribution_frequency": self.capital.contribution_frequency.value,
            "capital_status": self.capital.capital_status.value,
            "capital_range_min": self.capital.capital_range_min,
            "capital_range_max": self.capital.capital_range_max,
            "monthly_income": self.capital.monthly_income,
            "annual_income": self.capital.annual_income,
            "horizon_months": self.horizon_months,
            "horizon_years": self.horizon_years,
            "horizon_is_approximate": self.horizon_is_approximate,
            "horizon_source_span": self.horizon_source_span,
            "derived_horizon_months": self.derived_horizon_months,
            "risk_category": risk_val,
            "tolerance_category": self.risk.tolerance_category.value,
            "risk_capacity_status": self.risk.risk_capacity_status,
            "capacity_category": self.risk.capacity_category.value,
            "risk_requirement_category": self.risk.risk_requirement_category.value,
            "risk_assessment_status": self.risk.risk_assessment_status.value,
            "experience_level": self.experience.experience_level,
            "knowledge_level": self.experience.knowledge_level,
            "experience_years": self.experience.experience_years,
            "manually_corrected_fields": self.manually_corrected_fields,
            "emergency_fund_status": self.risk.emergency_fund_status,
            "loss_capacity_emergency_months": self.risk.loss_capacity_emergency_months,
            "goal_type": self.goals[0].goal_type if self.goals else None,
            "goal_name": self.goals[0].goal_name if self.goals else None,
            "goals": [g.model_dump() for g in self.goals],
            "target_corpus": (
                self.goals[0].target_amount
                if (self.goals and self.goals[0].target_amount is not None)
                else (round(amt * 2.0, 2) if amt is not None else None)
            ),
            "preferred_sectors": self.preferences.preferred_sectors,
            "excluded_sectors": self.preferences.excluded_sectors,
            "sector_preference_mode": self.preferences.sector_preference_mode.value,
            "preferred_securities": [p.model_dump() for p in self.preferences.preferred_securities],
            "excluded_securities": [p.model_dump() for p in self.preferences.excluded_securities],
            "sector_constraints": [sc.model_dump() for sc in self.preferences.sector_constraints],
            "conditional_constraints": [cc.model_dump() for cc in self.preferences.conditional_constraints],
            "existing_holdings": [h.model_dump() for h in self.existing_holdings],
            "personal_details": self.personal_details.model_dump(),
            "eligible_for_portfolio_generation": self.eligible_for_portfolio_generation,
            "completion_status": self.completion_status.value,
            "user_prompt": self.cleaned_user_prompt,
        }

    def __getitem__(self, item: str) -> Any:
        """Support dict-style access to legacy keys (`extracted_profile`, `fiduciary_notes`, `resolved_questionnaire_answers`) and model attributes."""
        if item == "extracted_profile":
            return self.to_extracted_profile_dict()
        elif item == "fiduciary_notes":
            return self.fiduciary_audit_notes
        elif item == "resolved_questionnaire_answers":
            return [
                {
                    "question_id": a.question_id,
                    "question_code": a.question_code,
                    "question_text": a.question_text,
                    "selected_option_id": a.selected_option_id,
                    "selected_option_code": a.selected_option_code,
                    "selected_option_label": a.selected_option_label,
                    "score": a.score,
                }
                for a in self.mapped_questionnaire_answers
            ]
        elif hasattr(self, item):
            return getattr(self, item)
        raise KeyError(item)

    def get(self, item: str, default: Any = None) -> Any:
        """Return `__getitem__(item)` or `default` if the key or attribute is missing."""
        try:
            return self[item]
        except KeyError:
            return default


class NaturalLanguageProfileRequest(BaseModel):
    """Request payload for stateless-by-default or explicit-continuation NLP profile extraction."""
    text: str = Field(..., max_length=MAX_NLP_INPUT_LENGTH, description="Natural language input from investor")
    request_id: Optional[str] = Field(None, max_length=80)
    input_revision: int = Field(1, ge=1)
    input_fingerprint: Optional[str] = Field(None, max_length=64)
    analysis_mode: Literal["replace", "continue"] = "replace"
    base_draft_id: Optional[str] = None
    followup_text: Optional[str] = Field(None, max_length=2000)
    structured_overrides: Optional[Dict[str, Any]] = None
    existing_profile: Optional[Dict[str, Any]] = None
    is_conversational_turn: bool = False
    force_refresh: bool = False
    require_llm: bool = False

    @field_validator("text")
    @classmethod
    def check_length_only(cls, v: str) -> str:
        """Enforce `MAX_NLP_INPUT_LENGTH` without altering or rejecting unusual user wording."""
        if len(v) > MAX_NLP_INPUT_LENGTH:
            raise ValueError(f"Input exceeds maximum allowed length of {MAX_NLP_INPUT_LENGTH} characters.")
        return v


class NaturalLanguageProfileResponse(BaseModel):
    """Structured extraction response with full traceability, completeness, and diff visibility."""
    extraction_id: str
    draft_id: Optional[str] = None
    request_id: str
    input_revision: int = 1
    input_fingerprint: str
    analysis_mode: Literal["replace", "continue"] = "replace"
    extraction_status: Literal["completed", "partial", "failed"] = "completed"
    completion_status: ProfileCompletionStatus = ProfileCompletionStatus.INVESTOR_PROFILE_INCOMPLETE
    risk_assessment_status: RiskAssessmentStatus = RiskAssessmentStatus.PENDING_INSUFFICIENT_DATA
    eligible_for_portfolio_generation: bool = False
    eligibility_blocking_reasons: List[str] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    ambiguous_fields: List[str] = Field(default_factory=list)
    conflicting_fields: List[str] = Field(default_factory=list)
    clarification_questions: List[str] = Field(default_factory=list)
    clarification_items: List[ClarificationQuestionItem] = Field(default_factory=list)
    validation_warnings: List[str] = Field(default_factory=list)
    unsupported_requirements: List[UnsupportedRequirementItem] = Field(default_factory=list)
    sector_preferences: Dict[str, Any] = Field(default_factory=dict)
    investor_profile_draft: StructuredInvestorProfile
    profile: StructuredInvestorProfile
    saved_profile_diff: List[SavedProfileDiffItem] = Field(default_factory=list)
    extraction_metadata: Dict[str, Any] = Field(default_factory=dict)

    summary_text: str
    prefilled_questionnaire: Dict[str, Any] = Field(default_factory=dict)
    extracted_profile: Optional[Dict[str, Any]] = None
    mapped_option_codes: Dict[str, str] = Field(default_factory=dict)
    fiduciary_notes: List[str] = Field(default_factory=list)
    confidence_score: Optional[float] = None
    extraction_method: str = "deterministic_structured_extractor"
    resolved_questionnaire_answers: Optional[List[Dict[str, Any]]] = None
    saved_goal_id: Optional[str] = None
    saved_risk_assessment_id: Optional[str] = None
    draft_confirmed: bool = False


class ProfileDraftConfirmRequest(BaseModel):
    """Explicit confirmation payload to apply reviewed draft (plus optional manual edits) to confirmed user profile."""
    input_revision: int = Field(1, ge=1)
    manual_edits: Optional[Dict[str, Any]] = None
    confirm_overwrite_existing: bool = True
    allow_incomplete_confirmation: bool = False
    save_goal: bool = True
    save_risk_assessment: bool = False


class ProfileDraftSaveRequest(BaseModel):
    """Saves an incomplete or undecided-capital draft for later completion without generating a portfolio."""
    notes: Optional[str] = Field(None, max_length=500)
