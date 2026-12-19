"""add investor profile drafts table

Revision ID: d3f7a1b9e2c4
Revises: c2e5f9a3d1b7
Create Date: 2026-12-13 18:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d3f7a1b9e2c4"
down_revision: Union[str, Sequence[str], None] = "c2e5f9a3d1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create investor_profile_drafts for stateless replacement/continuation extraction tracking."""
    op.create_table(
        "investor_profile_drafts",
        sa.Column(
            "draft_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.String(length=80), nullable=False),
        sa.Column("input_revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("input_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("analysis_mode", sa.String(length=20), server_default="replace", nullable=False),
        sa.Column("parent_draft_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("raw_prompt_text", sa.Text(), nullable=True),
        sa.Column("draft_status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column(
            "completion_status",
            sa.String(length=48),
            server_default="investor_profile_incomplete",
            nullable=False,
        ),
        sa.Column(
            "risk_assessment_status",
            sa.String(length=48),
            server_default="pending_insufficient_data",
            nullable=False,
        ),
        sa.Column(
            "eligible_for_portfolio_generation",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column(
            "structured_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("analysis_mode IN ('replace', 'continue')", name="ck_profile_draft_mode"),
        sa.CheckConstraint("input_revision >= 1", name="ck_profile_draft_revision"),
        sa.CheckConstraint(
            "draft_status IN ('draft', 'awaiting_clarification', 'awaiting_confirmation', 'confirmed', 'superseded', 'failed')",
            name="ck_profile_draft_status",
        ),
        sa.ForeignKeyConstraint(["parent_draft_id"], ["investor_profile_drafts.draft_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["app_users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("draft_id"),
        sa.UniqueConstraint("user_id", "request_id", name="uq_profile_draft_user_request"),
    )
    op.create_index("ix_profile_drafts_user_fp", "investor_profile_drafts", ["user_id", "input_fingerprint", "analysis_mode"], unique=False)
    op.create_index("ix_profile_drafts_user_time", "investor_profile_drafts", ["user_id", sa.text("created_at DESC")], unique=False)


def downgrade() -> None:
    """Drop investor_profile_drafts table."""
    op.drop_index("ix_profile_drafts_user_time", table_name="investor_profile_drafts")
    op.drop_index("ix_profile_drafts_user_fp", table_name="investor_profile_drafts")
    op.drop_table("investor_profile_drafts")
