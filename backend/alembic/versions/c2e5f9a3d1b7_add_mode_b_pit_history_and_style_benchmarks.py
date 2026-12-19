"""add mode b pit history and style benchmarks

Revision ID: c2e5f9a3d1b7
Revises: b1d4e8f2a9c3
Create Date: 2026-12-11 14:32:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c2e5f9a3d1b7"
down_revision: Union[str, Sequence[str], None] = "b1d4e8f2a9c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_BENCHMARK_CHECK = (
    "index_code IN ('NIFTY_50_TRI', 'NIFTY_500_TRI', 'NIFTY_50_PRI', 'NIFTY_500_PRI')"
)
_NEW_BENCHMARK_CHECK = (
    "index_code IN ('NIFTY_50_TRI', 'NIFTY_500_TRI', 'NIFTY_50_PRI', 'NIFTY_500_PRI', "
    "'NIFTY_MIDCAP_150_TRI', 'NIFTY_MIDCAP_150_PRI', 'NIFTY_SMALLCAP_250_TRI', 'NIFTY_SMALLCAP_250_PRI')"
)


def upgrade() -> None:
    """Add Mode B point-in-time index constituent history, style benchmarks, and historical regime persistence."""
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "index_constituent_history",
        sa.Column(
            "membership_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("index_code", sa.String(length=50), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("isin", sa.String(length=20), nullable=True),
        sa.Column("security_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_until", sa.Date(), nullable=True),
        sa.Column("source_document", sa.Text(), nullable=False),
        sa.Column("evidence_status", sa.String(length=30), server_default="verified", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["security_id"], ["securities.security_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("membership_id"),
        sa.CheckConstraint(
            "index_code IN ('NIFTY_50', 'NIFTY_500', 'NIFTY_MIDCAP_150', 'NIFTY_SMALLCAP_250')",
            name="ck_index_constituent_code",
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_index_constituent_valid_dates",
        ),
        sa.CheckConstraint(
            "evidence_status IN ('verified', 'official_snapshot', 'estimated')",
            name="ck_index_constituent_evidence",
        ),
        postgresql.ExcludeConstraint(
            (sa.column("index_code"), "="),
            (sa.column("symbol"), "="),
            (
                sa.text(
                    "daterange(effective_from, coalesce(effective_until, '9999-12-31'::date), '[]')"
                ),
                "&&",
            ),
            using="gist",
            name="excl_index_constituent_no_overlap",
        ),
    )
    op.create_index(
        "ix_index_constituent_lookup",
        "index_constituent_history",
        ["index_code", "effective_from", "effective_until"],
        unique=False,
    )
    op.create_index(
        "ix_index_constituent_symbol",
        "index_constituent_history",
        ["symbol", "index_code"],
        unique=False,
    )

    op.drop_constraint(
        "ck_benchmark_index_code",
        "benchmark_index_observations",
        type_="check",
    )
    op.create_check_constraint(
        "ck_benchmark_index_code",
        "benchmark_index_observations",
        _NEW_BENCHMARK_CHECK,
    )

    op.add_column(
        "backtest_runs",
        sa.Column("pit_universe_code", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("style_benchmark_code", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "backtest_runs",
        sa.Column(
            "regime_tilt_enabled",
            sa.Boolean(),
            server_default="true",
            nullable=False,
        ),
    )

    op.add_column(
        "backtest_equity_points",
        sa.Column("style_benchmark_code", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "backtest_equity_points",
        sa.Column("style_benchmark_value", sa.Numeric(precision=18, scale=2), nullable=True),
    )
    op.add_column(
        "backtest_equity_points",
        sa.Column("style_benchmark_drawdown_pct", sa.Numeric(precision=10, scale=4), nullable=True),
    )
    op.add_column(
        "backtest_equity_points",
        sa.Column("market_regime", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "backtest_equity_points",
        sa.Column("india_vix", sa.Numeric(precision=10, scale=4), nullable=True),
    )

    op.create_index(
        "ix_fundamental_metrics_pit_reported",
        "fundamental_metrics",
        ["security_id", "metric_definition_id", "reported_at"],
        unique=False,
    )


def downgrade() -> None:
    """Revert Mode B point-in-time index constituent history, style benchmarks, and historical regime columns."""
    op.drop_index("ix_fundamental_metrics_pit_reported", table_name="fundamental_metrics")

    op.drop_column("backtest_equity_points", "india_vix")
    op.drop_column("backtest_equity_points", "market_regime")
    op.drop_column("backtest_equity_points", "style_benchmark_drawdown_pct")
    op.drop_column("backtest_equity_points", "style_benchmark_value")
    op.drop_column("backtest_equity_points", "style_benchmark_code")

    op.drop_column("backtest_runs", "regime_tilt_enabled")
    op.drop_column("backtest_runs", "style_benchmark_code")
    op.drop_column("backtest_runs", "pit_universe_code")

    op.drop_constraint(
        "ck_benchmark_index_code",
        "benchmark_index_observations",
        type_="check",
    )
    op.create_check_constraint(
        "ck_benchmark_index_code",
        "benchmark_index_observations",
        _OLD_BENCHMARK_CHECK,
    )

    op.drop_index("ix_index_constituent_symbol", table_name="index_constituent_history")
    op.drop_index("ix_index_constituent_lookup", table_name="index_constituent_history")
    op.drop_table("index_constituent_history")
