"""
Pydantic schemas for the Intelligent Portfolio Creation Application.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime, date
from uuid import UUID
from decimal import Decimal
from enum import Enum


# ============================================================
# Canonical Risk Classification (5-tier scale)
# ============================================================

class RiskCategory(str, Enum):
    """Canonical five-tier investor risk classification enum."""
    VERY_CONSERVATIVE = "very_conservative"
    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    GROWTH = "growth"
    AGGRESSIVE = "aggressive"


# ============================================================
# Investor Profile & Preferences Schemas
# ============================================================

class UserProfileBase(BaseModel):
    """Shared investor profile fields for display identity, locale, currency, and experience level."""
    display_name: Optional[str] = Field(None, max_length=120)
    country_code: str = Field("IN", min_length=2, max_length=2)
    preferred_currency: str = Field("INR", min_length=3, max_length=3)
    investment_experience: Optional[Literal["beginner", "intermediate", "experienced"]] = "beginner"
    investment_knowledge_level: Optional[Literal["basic", "intermediate", "advanced"]] = "basic"
    mobile_number: Optional[str] = None


class UserProfileUpdate(BaseModel):
    """Partial update payload for modifying a user's profile attributes and mobile number."""
    display_name: Optional[str] = Field(None, max_length=120)
    country_code: Optional[str] = Field(None, min_length=2, max_length=2)
    preferred_currency: Optional[str] = Field(None, min_length=3, max_length=3)
    investment_experience: Optional[Literal["beginner", "intermediate", "experienced"]] = None
    investment_knowledge_level: Optional[Literal["basic", "intermediate", "advanced"]] = None
    mobile_number: Optional[str] = Field(None, max_length=20)


class ChangePasswordRequest(BaseModel):
    """API request payload for updating an authenticated user's password."""
    current_password: Optional[str] = None
    new_password: str = Field(..., min_length=6, max_length=128)


class UserProfileRead(UserProfileBase):
    """API response representation of a user's current versioned profile."""
    user_id: UUID
    version_number: int = 1
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserProfileVersionRead(BaseModel):
    """API response representation of a historical user profile snapshot."""
    profile_version_id: UUID
    user_id: UUID
    version_number: int
    display_name: Optional[str] = None
    country_code: str = "IN"
    preferred_currency: str = "INR"
    investment_experience: Optional[str] = None
    investment_knowledge_level: Optional[str] = None
    change_summary: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AppUserRead(BaseModel):
    """API response schema for an application user account and optional nested profile."""
    user_id: UUID
    identity_provider: str
    identity_subject: str
    email: Optional[str] = None
    email_verified: bool = False
    mobile_number: Optional[str] = None
    mobile_verified: bool = False
    account_status: str
    profile: Optional[UserProfileRead] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Authentication & Verification Schemas
# ============================================================

class RequestVerificationRequest(BaseModel):
    """API request payload to issue an email or mobile verification OTP code."""
    recipient: str = Field(..., description="Email address or phone number")
    code_type: Literal["email_verification", "mobile_verification"] = "email_verification"


class VerifyCodeRequest(BaseModel):
    """API request payload to verify an email or mobile OTP code."""
    recipient: str = Field(..., description="Email address or phone number")
    code: str = Field(..., min_length=4, max_length=12, description="Verification OTP code")
    code_type: Literal["email_verification", "mobile_verification"] = "email_verification"


class ForgotPasswordRequest(BaseModel):
    """API request payload to initiate a password-reset OTP email."""
    email: str = Field(..., description="User account email address")


class ResetPasswordRequest(BaseModel):
    """API request payload to reset a password using a valid OTP code."""
    email: str = Field(..., description="User account email address")
    code: str = Field(..., min_length=4, max_length=12, description="Password reset OTP code")
    new_password: str = Field(..., min_length=6, description="New account password")


class LoginRequest(BaseModel):
    """API request payload for email/password or demo-user authentication."""
    email: str
    password: Optional[str] = None
    demo_user: bool = False



# ============================================================
# Financial Goal Schemas
# ============================================================

class FinancialGoalBase(BaseModel):
    """Shared financial goal fields covering target amount, saved amount, target date, and priority."""
    goal_name: str = Field(..., min_length=1, max_length=120)
    goal_type: str = Field(..., max_length=40)
    target_amount: Decimal = Field(..., gt=0)
    amount_already_saved: Decimal = Field(Decimal("0.0"), ge=0)
    currency_code: str = Field("INR", min_length=3, max_length=3)
    target_date: Optional[date] = None
    priority: int = Field(3, ge=1, le=5)
    notes: Optional[str] = None


class FinancialGoalCreate(FinancialGoalBase):
    """API request payload for creating a new financial goal."""
    pass


class FinancialGoalUpdate(BaseModel):
    """Partial update payload for editing an existing financial goal or its status."""
    goal_name: Optional[str] = Field(None, min_length=1, max_length=120)
    goal_type: Optional[str] = Field(None, max_length=40)
    target_amount: Optional[Decimal] = Field(None, gt=0)
    amount_already_saved: Optional[Decimal] = Field(None, ge=0)
    currency_code: Optional[str] = Field(None, min_length=3, max_length=3)
    target_date: Optional[date] = None
    priority: Optional[int] = Field(None, ge=1, le=5)
    goal_status: Optional[Literal["active", "paused", "completed", "cancelled"]] = None
    notes: Optional[str] = None


class FinancialGoalRead(FinancialGoalBase):
    """API response representation of a persisted financial goal."""
    goal_id: UUID
    user_id: UUID
    goal_status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


from backend.schemas.nlp_profile import (
    ExtractionStatus,
    ValidationStatus,
    ContributionType,
    HorizonCategory,
    RiskCategoryEnum,
    ExtractedFieldMeta,
    ExtractedGoalItem,
    ExtractedExistingHolding,
    ExtractedCapitalDetails,
    ExtractedRiskDetails,
    ExtractedInvestmentPreferences,
    ExtractedInvestorExperience,
    MappedQuestionnaireAnswerItem,
    ContradictionItem,
    StructuredInvestorProfile,
    NaturalLanguageProfileRequest,
    NaturalLanguageProfileResponse,
    ProfileDraftConfirmRequest,
    ProfileDraftSaveRequest,
)


# ============================================================
# Risk Assessment Questionnaire Schemas
# ============================================================

class RiskQuestionOptionRead(BaseModel):
    """API response schema for a selectable option on a risk questionnaire item."""
    option_id: UUID
    option_code: str
    option_label: str
    score: Optional[float] = None
    display_order: int

    model_config = ConfigDict(from_attributes=True)


class RiskQuestionRead(BaseModel):
    """API response schema for a risk questionnaire question and its answer options."""
    question_id: UUID
    question_code: str
    question_version: int
    question_text: str
    answer_type: str
    is_required: bool
    display_order: int
    scoring_config: Optional[Dict[str, Any]] = None
    guidance: Optional[Dict[str, str]] = None
    guidance_by_tier: Optional[Dict[str, Dict[str, str]]] = None
    options: List[RiskQuestionOptionRead] = []

    model_config = ConfigDict(from_attributes=True)


class RiskAnswerSubmit(BaseModel):
    """Submitted answer payload for a single risk-assessment question."""
    question_id: UUID
    selected_option_id: Optional[UUID] = None
    answer_text: Optional[str] = None
    answer_numeric: Optional[float] = None
    answer_boolean: Optional[bool] = None


class RiskAssessmentSubmit(BaseModel):
    """API request payload containing a completed set of answers for a questionnaire version."""
    questionnaire_version: str = "demo-questionnaire-v1"
    answers: List[RiskAnswerSubmit] = Field(..., min_length=1)


class RiskAssessmentRead(BaseModel):
    """API response representation of a risk assessment with tolerance/capacity scores and risk tier."""
    risk_assessment_id: UUID
    user_id: UUID
    questionnaire_version: str
    assessment_status: str
    risk_tolerance_score: Optional[float] = None
    risk_capacity_score: Optional[float] = None
    risk_category: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Market Data Schemas
# ============================================================

class MarketPriceRecord(BaseModel):
    """Validated OHLCV market price record for a single listing and trading date."""
    listing_id: UUID
    symbol: str
    price_date: date
    open_price: Optional[Decimal] = None
    high_price: Optional[Decimal] = None
    low_price: Optional[Decimal] = None
    close_price: Decimal
    adjusted_close_price: Optional[Decimal] = None
    volume: Optional[int] = None
    currency_code: str = "INR"

    @field_validator("close_price")
    @classmethod
    def validate_positive_close(cls, v: Decimal) -> Decimal:
        """Reject zero or negative closing prices before ingestion or optimization."""
        if v <= 0:
            raise ValueError("Close price must be strictly positive")
        return v


class IngestionRunRead(BaseModel):
    """API response summary of a data ingestion run's status and record counts."""
    ingestion_run_id: UUID
    source_code: str
    data_type: str
    run_status: str
    records_seen: int
    records_inserted: int
    records_updated: int
    started_at: datetime
    finished_at: Optional[datetime] = None
    error_summary: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Portfolio Engine & Generation Schemas
# ============================================================

class PortfolioPreferences(BaseModel):
    """User sector/security filters, weight caps, and target stock count preferences for portfolio construction."""
    excluded_sectors: List[str] = Field(default_factory=list)
    preferred_sectors: List[str] = Field(default_factory=list)
    included_sectors_only: List[str] = Field(default_factory=list)
    sector_preference_mode: Optional[str] = None
    excluded_instruments: List[str] = Field(default_factory=list)
    excluded_securities: List[str] = Field(default_factory=list)
    max_single_stock_weight_pct: float = Field(25.0, ge=5.0, le=50.0)
    max_sector_weight_pct: float = Field(40.0, ge=10.0, le=100.0)
    target_stock_count: int = Field(5, ge=2, le=25)
    min_stocks_count: Optional[int] = Field(3, ge=2, le=25)

    @model_validator(mode="after")
    def _merge_security_exclusion_aliases(self) -> "PortfolioPreferences":
        """Fold legacy `excluded_securities` entries into `excluded_instruments` without case-insensitive duplicates."""
        if self.excluded_securities:
            merged = list(self.excluded_instruments)
            seen = {s.strip().upper() for s in merged if s}
            for s in self.excluded_securities:
                if s and s.strip().upper() not in seen:
                    merged.append(s.strip())
                    seen.add(s.strip().upper())
            self.excluded_instruments = merged
        return self


class PortfolioGenerationRequestCreate(BaseModel):
    """API request payload for generating a new portfolio or revising an existing one."""
    portfolio_id: Optional[UUID] = None
    portfolio_name: Optional[str] = "Intelligent AI Portfolio"
    investment_amount: Decimal = Field(..., gt=1000)
    currency_code: str = Field("INR", min_length=3, max_length=3)
    investment_horizon_months: int = Field(60, gt=0, le=360)
    goal_id: Optional[UUID] = None
    risk_assessment_id: Optional[UUID] = None
    nlp_draft_id: Optional[UUID] = None
    risk_category: Optional[str] = None
    preferences: PortfolioPreferences = Field(default_factory=PortfolioPreferences)
    user_prompt: Optional[str] = Field(default=None, max_length=4000)


class PortfolioGenerationRequestRead(BaseModel):
    """API response representation of a portfolio generation request and its execution status."""
    generation_request_id: UUID
    portfolio_id: UUID
    user_id: UUID
    request_type: str
    request_status: str
    requested_amount: Decimal
    currency_code: str
    investment_horizon_months: Optional[int] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_code: Optional[str] = None
    error_summary: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PortfolioHoldingItem(BaseModel):
    """API response item for a single recommended stock holding with weight, shares, fundamentals, and filing links."""
    security_id: UUID
    symbol: str
    security_name: str
    sector_name: str
    target_weight_pct: float
    actual_weight_pct: Optional[float] = None
    target_amount: Decimal
    shares_quantity: int
    latest_price: Decimal
    decision_reason: str
    data_source_code: Optional[str] = None
    is_estimated_fundamentals: Optional[bool] = None
    pe_ratio: Optional[float] = None
    roe_pct: Optional[float] = None
    beta: Optional[float] = None
    dividend_yield_pct: Optional[float] = None
    debt_to_equity: Optional[float] = None
    fundamental_as_of: Optional[str] = None
    bse_scrip_code: Optional[str] = None
    filing_url: Optional[str] = None
    filing_source_label: Optional[str] = None


class PortfolioValidationItem(BaseModel):
    """API response item representing one portfolio validation rule outcome."""
    rule_code: str
    result_status: str
    severity: str
    result_message: str
    actual_value: Optional[float] = None
    threshold_value: Optional[float] = None


class RecommendationExplanationItem(BaseModel):
    """API response item for a portfolio or holding explanation and optional evidence link."""
    explanation_id: UUID
    explanation_type: str
    title: str
    explanation_text: str
    display_order: int
    decision_id: Optional[UUID] = None
    source_url: Optional[str] = None
    evidence_title: Optional[str] = None


class PortfolioVersionDetail(BaseModel):
    """Detailed API response for a portfolio version including holdings, validations, explanations, and agent summaries."""
    portfolio_version_id: UUID
    portfolio_id: UUID
    version_number: int
    version_status: str
    investment_amount: Decimal
    currency_code: str
    investment_horizon_months: Optional[int] = None
    risk_category: Optional[str] = None
    expected_return_pct: Optional[float] = None
    expected_volatility_pct: Optional[float] = None
    diversification_score: Optional[float] = None
    generated_at: datetime
    holdings: List[PortfolioHoldingItem] = []
    validation_status: str = "passed"
    validation_results: List[PortfolioValidationItem] = []
    explanations: List[RecommendationExplanationItem] = []
    unallocated_cash: Optional[float] = None
    total_invested: Optional[float] = None
    estimated_buy_costs: Optional[Dict[str, Any]] = None
    applied_constraints: Dict[str, Any] = Field(default_factory=dict)
    agent_summary: List[Dict[str, Any]] = Field(default_factory=list)
    macro_summary: Optional[Dict[str, Any]] = None
    news_summary: Optional[Dict[str, Any]] = None
    universe_exclusion_audit: Optional[Dict[str, Any]] = None
    rejected_candidates: List[Dict[str, Any]] = Field(default_factory=list)
    optimization_provenance: Optional[str] = None
    beta_constraint_status: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PortfolioVersionSummaryItem(BaseModel):
    """Compact API summary item for listing entries in a portfolio's version history."""
    portfolio_version_id: UUID
    version_number: int
    version_status: str
    risk_category: Optional[str] = None
    investment_amount: Decimal
    validation_status: str = "passed"
    generated_at: datetime


class PortfolioSummary(BaseModel):
    """Top-level API response combining portfolio metadata, version history, and the latest version details."""
    portfolio_id: UUID
    portfolio_name: str
    portfolio_status: str
    latest_version: Optional[PortfolioVersionDetail] = None
    versions_count: int = 1
    version_history: List[PortfolioVersionSummaryItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Scenario Analysis Schemas
# ============================================================

class ScenarioRunRequest(BaseModel):
    """API request payload defining a market, sector, or interest-rate shock scenario to evaluate."""
    scenario_type: Literal["market_shock", "sector_shock", "interest_rate_hike"]
    scenario_name: str
    drop_pct: float = Field(..., ge=1.0, le=75.0)
    affected_sector: Optional[str] = None


class ScenarioRunResult(BaseModel):
    """API response containing baseline vs. stressed portfolio values and estimated loss metrics for a scenario."""
    scenario_code: str
    scenario_name: str
    scenario_type: str
    baseline_value: Decimal
    stressed_value: Decimal
    loss_amount: Decimal
    loss_pct: float
    impact_summary: str
