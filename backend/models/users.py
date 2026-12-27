"""
SQLAlchemy ORM models for Users, Profiles, Preferences, and Consents.
"""

from sqlalchemy import (
    Column,
    String,
    CHAR,
    Boolean,
    Integer,
    Text,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Index,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, Mapped, mapped_column
from typing import Optional, Dict, Any, List
from datetime import datetime
import uuid

from backend.database.base import Base


class AppUser(Base):
    """Stores registered user identities, verification flags, credentials, and account status in the `app_users` table."""

    __tablename__ = "app_users"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    identity_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="cognito", server_default="cognito")
    identity_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(320), nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    mobile_number: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    mobile_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    account_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("identity_provider", "identity_subject", name="uq_app_users_identity"),
        CheckConstraint(
            "account_status IN ('pending', 'active', 'suspended', 'closed')",
            name="ck_app_users_status",
        ),
        Index("ix_app_users_status", "account_status"),
        Index("uq_app_users_email_lower", func.lower(email), unique=True, postgresql_where=text("email IS NOT NULL")),
    )

    # Relationships
    profile = relationship("UserProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    preferences = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    consents = relationship("UserConsent", back_populates="user", cascade="all, delete-orphan")
    goals = relationship("FinancialGoal", back_populates="user", cascade="all, delete-orphan")
    risk_assessments = relationship("RiskAssessment", back_populates="user", cascade="all, delete-orphan")
    portfolios = relationship("InvestorPortfolio", back_populates="user", cascade="all, delete-orphan")
    existing_portfolios = relationship("ExistingPortfolio", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    feedback = relationship("UserFeedback", back_populates="user", cascade="all, delete-orphan")
    verification_codes = relationship("UserVerificationCode", back_populates="user", cascade="all, delete-orphan")
    profile_versions = relationship("UserProfileVersion", back_populates="user", cascade="all, delete-orphan")
    profile_drafts = relationship("InvestorProfileDraft", back_populates="user", cascade="all, delete-orphan")


class UserProfile(Base):
    """Stores a user's display name, region, currency, investment experience, and profile version in the `user_profiles` table."""

    __tablename__ = "user_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), primary_key=True
    )
    version_number: Mapped[int] = mapped_column(
        default=1, server_default="1", nullable=False
    )
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    country_code: Mapped[str] = mapped_column(CHAR(2), nullable=False, default="IN", server_default="IN")
    preferred_currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="INR", server_default="INR")
    investment_experience: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    investment_knowledge_level: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "investment_experience IN ('beginner', 'intermediate', 'experienced')",
            name="ck_user_profiles_experience",
        ),
        CheckConstraint(
            "investment_knowledge_level IN ('basic', 'intermediate', 'advanced')",
            name="ck_user_profiles_knowledge",
        ),
    )

    user = relationship("AppUser", back_populates="profile")

    @property
    def mobile_number(self) -> Optional[str]:
        """Expose the parent `AppUser.mobile_number` directly on the profile ORM object."""
        return self.user.mobile_number if self.user else None


class UserPreference(Base):
    """Stores user language, timezone, and notification channel preferences in the `user_preferences` table."""

    __tablename__ = "user_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), primary_key=True
    )
    preferred_language: Mapped[str] = mapped_column(String(12), nullable=False, default="en-IN", server_default="en-IN")
    timezone_name: Mapped[str] = mapped_column(String(80), nullable=False, default="Asia/Kolkata", server_default="Asia/Kolkata")
    email_notifications_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    in_app_notifications_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    user = relationship("AppUser", back_populates="preferences")


class UserConsent(Base):
    """Stores timestamped user consent grants and withdrawals with policy versions in the `user_consents` table."""

    __tablename__ = "user_consents"

    consent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), nullable=False
    )
    consent_type: Mapped[str] = mapped_column(String(60), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(80), nullable=False)
    consent_status: Mapped[str] = mapped_column(String(12), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    capture_source: Mapped[str] = mapped_column(String(40), nullable=False, default="application", server_default="application")
    evidence_reference: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    metadata_: Mapped[Dict[str, Any]] = mapped_column("metadata", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        CheckConstraint("consent_status IN ('granted', 'withdrawn')", name="ck_user_consents_status"),
        Index("ix_user_consents_user_time", "user_id", text("recorded_at DESC")),
    )

    user = relationship("AppUser", back_populates="consents")


class UserVerificationCode(Base):
    """Stores expiring one-time codes for email verification, mobile verification, or password resets in the `user_verification_codes` table."""

    __tablename__ = "user_verification_codes"

    verification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), nullable=False
    )
    code_type: Mapped[str] = mapped_column(String(40), nullable=False)  # 'email_verification', 'mobile_verification', 'password_reset'
    code_value: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient: Mapped[str] = mapped_column(String(320), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "code_type IN ('email_verification', 'mobile_verification', 'password_reset')",
            name="ck_verification_code_type",
        ),
        Index("ix_verification_codes_lookup", "recipient", "code_type", "is_used"),
        Index("ix_verification_codes_user", "user_id", text("created_at DESC")),
    )

    user = relationship("AppUser", back_populates="verification_codes")


class RevokedToken(Base):
    """Stores hashed revoked authentication tokens and their expiry timestamps in the `revoked_tokens` table."""

    __tablename__ = "revoked_tokens"

    revocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), nullable=True
    )
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_revoked_tokens_hash", "token_hash"),
        Index("ix_revoked_tokens_expires", "expires_at"),
    )

    user = relationship("AppUser")


class UserProfileVersion(Base):
    """Stores historical snapshots of user profile edits keyed by version number in the `user_profile_versions` table."""

    __tablename__ = "user_profile_versions"

    profile_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    country_code: Mapped[str] = mapped_column(CHAR(2), nullable=False, default="IN")
    preferred_currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, default="INR")
    investment_experience: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    investment_knowledge_level: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    change_summary: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("user_id", "version_number", name="uq_user_profile_version"),
        Index("ix_user_profile_versions_user", "user_id", text("version_number DESC")),
    )

    user = relationship("AppUser", back_populates="profile_versions")


class InvestorProfileDraft(Base):
    """User-isolated NLP extraction draft snapshots with revision and replacement/continuation lineage."""

    __tablename__ = "investor_profile_drafts"

    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[str] = mapped_column(String(80), nullable=False)
    input_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    analysis_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="replace", server_default="replace")
    parent_draft_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investor_profile_drafts.draft_id", ondelete="SET NULL"), nullable=True
    )
    raw_prompt_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    draft_status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", server_default="draft")
    completion_status: Mapped[str] = mapped_column(
        String(48), nullable=False, default="investor_profile_incomplete", server_default="investor_profile_incomplete"
    )
    risk_assessment_status: Mapped[str] = mapped_column(
        String(48), nullable=False, default="pending_insufficient_data", server_default="pending_insufficient_data"
    )
    eligible_for_portfolio_generation: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    structured_payload: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("analysis_mode IN ('replace', 'continue')", name="ck_profile_draft_mode"),
        CheckConstraint("input_revision >= 1", name="ck_profile_draft_revision"),
        CheckConstraint(
            "draft_status IN ('draft', 'awaiting_clarification', 'awaiting_confirmation', 'confirmed', 'superseded', 'failed')",
            name="ck_profile_draft_status",
        ),
        UniqueConstraint("user_id", "request_id", name="uq_profile_draft_user_request"),
        Index("ix_profile_drafts_user_time", "user_id", text("created_at DESC")),
        Index("ix_profile_drafts_user_fp", "user_id", "input_fingerprint", "analysis_mode"),
    )

    user = relationship("AppUser", back_populates="profile_drafts")

