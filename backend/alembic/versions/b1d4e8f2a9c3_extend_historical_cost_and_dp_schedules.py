"""extend historical cost and dp schedules

Revision ID: b1d4e8f2a9c3
Revises: 9c2d4e6f8a1b
Create Date: 2026-11-30 01:02:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from backend.portfolio_engine.transaction_costs import build_historical_fee_schedule_seed_rows

# revision identifiers, used by Alembic.
revision: str = "b1d4e8f2a9c3"
down_revision: Union[str, Sequence[str], None] = "9c2d4e6f8a1b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create historical fee schedule persistence and extend backtest run/trade cost fields."""
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    hist_table = op.create_table(
        "historical_fee_schedules",
        sa.Column(
            "fee_entry_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("schedule_id", sa.String(length=64), nullable=False),
        sa.Column("exchange", sa.String(length=20), nullable=False),
        sa.Column("broker_id", sa.String(length=40), nullable=False),
        sa.Column("cost_component", sa.String(length=40), nullable=False),
        sa.Column("security_category", sa.String(length=40), nullable=False),
        sa.Column("exclusive_status", sa.String(length=20), nullable=False),
        sa.Column("dp_account_type", sa.String(length=30), nullable=False),
        sa.Column("calculation_basis", sa.String(length=30), nullable=False),
        sa.Column("side", sa.String(length=15), nullable=False),
        sa.Column("rate_value", sa.Numeric(precision=18, scale=10), nullable=False),
        sa.Column("gst_applicable", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("source_document", sa.Text(), nullable=False),
        sa.Column("source_publication_date", sa.Date(), nullable=True),
        sa.Column(
            "verified_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("evidence_status", sa.String(length=30), nullable=False),
        sa.PrimaryKeyConstraint("fee_entry_id"),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_hist_fee_valid_dates",
        ),
        sa.CheckConstraint(
            "evidence_status IN ('verified', 'estimated', 'unavailable')",
            name="ck_hist_fee_evidence_status",
        ),
        postgresql.ExcludeConstraint(
            (sa.column("exchange"), "="),
            (sa.column("broker_id"), "="),
            (sa.column("cost_component"), "="),
            (sa.column("security_category"), "="),
            (sa.column("exclusive_status"), "="),
            (sa.column("dp_account_type"), "="),
            (sa.column("side"), "="),
            (
                sa.text(
                    "daterange(effective_from, coalesce(effective_until, '9999-12-31'::date), '[]')"
                ),
                "&&",
            ),
            using="gist",
            name="excl_hist_fee_no_overlap",
        ),
    )
    op.create_index(
        "ix_hist_fee_lookup",
        "historical_fee_schedules",
        ["exchange", "broker_id", "cost_component", "effective_from"],
        unique=False,
    )

    seed_rows = build_historical_fee_schedule_seed_rows()
    if seed_rows:
        op.bulk_insert(hist_table, seed_rows)

    op.add_column(
        "backtest_runs",
        sa.Column(
            "include_dp_charges",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
    )
    op.add_column(
        "backtest_runs",
        sa.Column(
            "dp_account_type",
            sa.String(length=40),
            server_default="standard",
            nullable=False,
        ),
    )
    op.add_column(
        "backtest_runs",
        sa.Column(
            "custom_dp_charge",
            sa.Numeric(precision=12, scale=2),
            nullable=True,
        ),
    )
    op.add_column(
        "backtest_runs",
        sa.Column(
            "fee_schedule_version",
            sa.String(length=60),
            server_default="IN_COST_MODEL_2026_03_01",
            nullable=False,
        ),
    )

    op.add_column(
        "backtest_trades",
        sa.Column(
            "nse_ipft_charges",
            sa.Numeric(precision=14, scale=2),
            server_default="0.0",
            nullable=False,
        ),
    )
    op.add_column(
        "backtest_trades",
        sa.Column(
            "dp_depository_component",
            sa.Numeric(precision=14, scale=2),
            server_default="0.0",
            nullable=False,
        ),
    )
    op.add_column(
        "backtest_trades",
        sa.Column(
            "dp_broker_component",
            sa.Numeric(precision=14, scale=2),
            server_default="0.0",
            nullable=False,
        ),
    )
    op.add_column(
        "backtest_trades",
        sa.Column(
            "dp_gst_component",
            sa.Numeric(precision=14, scale=2),
            server_default="0.0",
            nullable=False,
        ),
    )
    op.add_column(
        "backtest_trades",
        sa.Column(
            "bse_group_used",
            sa.String(length=40),
            nullable=True,
        ),
    )
    op.add_column(
        "backtest_trades",
        sa.Column(
            "cost_evidence_status",
            sa.String(length=30),
            server_default="verified",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Revert historical fee schedules and backtest cost columns."""
    op.drop_column("backtest_trades", "cost_evidence_status")
    op.drop_column("backtest_trades", "bse_group_used")
    op.drop_column("backtest_trades", "dp_gst_component")
    op.drop_column("backtest_trades", "dp_broker_component")
    op.drop_column("backtest_trades", "dp_depository_component")
    op.drop_column("backtest_trades", "nse_ipft_charges")

    op.drop_column("backtest_runs", "fee_schedule_version")
    op.drop_column("backtest_runs", "custom_dp_charge")
    op.drop_column("backtest_runs", "dp_account_type")
    op.drop_column("backtest_runs", "include_dp_charges")

    op.drop_index("ix_hist_fee_lookup", table_name="historical_fee_schedules")
    op.drop_table("historical_fee_schedules")
