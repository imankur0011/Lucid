"""add_portfolio_backtesting_tables

Revision ID: 9c2d4e6f8a1b
Revises: 9a4f8b2c1d0e
Create Date: 2026-11-29 22:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "9c2d4e6f8a1b"
down_revision: Union[str, Sequence[str], None] = "9a4f8b2c1d0e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create backtesting tables and indexes for benchmarks, corporate actions, runs, equity curves, trades, and contributions."""
    op.create_table(
        "benchmark_index_observations",
        sa.Column("benchmark_index_obs_id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("index_code", sa.String(length=40), nullable=False),
        sa.Column("index_type", sa.String(length=30), nullable=False),
        sa.Column("index_date", sa.Date(), nullable=False),
        sa.Column("tri_value", sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column("ntr_value", sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column("source_name", sa.String(length=160), nullable=False),
        sa.Column("data_quality", sa.String(length=60), nullable=False),
        sa.Column("commercial_redistribution_permitted", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("index_code IN ('NIFTY_50_TRI', 'NIFTY_500_TRI', 'NIFTY_50_PRI', 'NIFTY_500_PRI')", name="ck_benchmark_index_code"),
        sa.CheckConstraint("index_type IN ('TOTAL_RETURNS_INDEX', 'PRICE_INDEX')", name="ck_benchmark_index_type"),
        sa.CheckConstraint("tri_value >= 0", name="ck_benchmark_tri_value"),
        sa.PrimaryKeyConstraint("benchmark_index_obs_id"),
        sa.UniqueConstraint("index_code", "index_type", "index_date", name="uq_benchmark_index_type_date"),
    )
    op.create_index("ix_benchmark_lookup", "benchmark_index_observations", ["index_code", "index_type", sa.literal_column("index_date DESC")])

    op.create_table(
        "security_corporate_actions",
        sa.Column("corporate_action_id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("listing_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_type", sa.String(length=30), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("cash_amount_inr", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("split_ratio", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("source_code", sa.String(length=80), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("action_type IN ('DIVIDEND', 'SPLIT', 'BONUS', 'RIGHTS', 'SUSPENSION', 'DELISTING')", name="ck_corporate_action_type"),
        sa.ForeignKeyConstraint(["listing_id"], ["instrument_listings.listing_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("corporate_action_id"),
        sa.UniqueConstraint("listing_id", "action_type", "ex_date", name="uq_listing_action_exdate"),
    )
    op.create_index("ix_corporate_actions_listing_date", "security_corporate_actions", ["listing_id", sa.literal_column("ex_date DESC")])

    op.create_table(
        "backtest_runs",
        sa.Column("backtest_id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("backtest_mode", sa.String(length=40), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("portfolio_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("portfolio_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("portfolio_generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_start_date", sa.Date(), nullable=False),
        sa.Column("requested_end_date", sa.Date(), nullable=False),
        sa.Column("effective_start_date", sa.Date(), nullable=True),
        sa.Column("effective_end_date", sa.Date(), nullable=True),
        sa.Column("initial_capital", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("cash_reserve_pct", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column("allocation_method", sa.String(length=30), nullable=False),
        sa.Column("rebalance_frequency", sa.String(length=30), nullable=False),
        sa.Column("drift_threshold_pct", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("dividend_handling", sa.String(length=30), nullable=False),
        sa.Column("include_transaction_costs", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("broker_profile_id", sa.String(length=40), nullable=False),
        sa.Column("custom_brokerage_pct", sa.Numeric(precision=8, scale=5), nullable=True),
        sa.Column("custom_brokerage_flat", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("slippage_bps", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("risk_free_rate_pct", sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("status_message", sa.String(length=300), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("engine_version", sa.String(length=40), nullable=False),
        sa.Column("methodology_version", sa.String(length=60), nullable=False),
        sa.Column("input_composition_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("summary_metrics_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("benchmark_metrics_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("returns_breakdown_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("transaction_summary_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("allocation_snapshots_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("data_quality_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("disclosures_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("backtest_mode IN ('MODE_A_HISTORICAL_BASKET', 'MODE_B_POINT_IN_TIME')", name="ck_backtest_runs_mode"),
        sa.CheckConstraint("source_type IN ('lucid_portfolio', 'manual', 'csv')", name="ck_backtest_runs_source_type"),
        sa.CheckConstraint("allocation_method IN ('lucid_recommended', 'equal_weight', 'custom')", name="ck_backtest_runs_alloc_method"),
        sa.CheckConstraint("rebalance_frequency IN ('buy_and_hold', 'monthly', 'quarterly', 'half_yearly', 'yearly', 'drift_threshold')", name="ck_backtest_runs_rebalance_freq"),
        sa.CheckConstraint("dividend_handling IN ('accumulate_cash', 'reinvest_pro_rata')", name="ck_backtest_runs_dividend_mode"),
        sa.CheckConstraint(
            "status IN ('preparing', 'fetching_data', 'validating_securities', 'calculating_portfolio', "
            "'calculating_benchmarks', 'generating_metrics', 'completed', 'completed_with_warnings', 'failed', 'cancelled')",
            name="ck_backtest_runs_status",
        ),
        sa.CheckConstraint("initial_capital >= 1000", name="ck_backtest_runs_capital"),
        sa.ForeignKeyConstraint(["portfolio_id"], ["investor_portfolios.portfolio_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["portfolio_version_id"], ["portfolio_versions.portfolio_version_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["app_users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("backtest_id"),
    )
    op.create_index("ix_backtest_runs_user_created", "backtest_runs", ["user_id", sa.literal_column("created_at DESC")])
    op.create_index("ix_backtest_runs_user_idem", "backtest_runs", ["user_id", "idempotency_key"])

    op.create_table(
        "backtest_equity_points",
        sa.Column("point_id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("backtest_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("portfolio_value", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("cash_balance", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("invested_equity_value", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("cumulative_dividends", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("cumulative_costs", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("nifty50_tri_value", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("nifty500_tri_value", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("portfolio_drawdown_pct", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("nifty50_drawdown_pct", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("nifty500_drawdown_pct", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.ForeignKeyConstraint(["backtest_id"], ["backtest_runs.backtest_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("point_id"),
        sa.UniqueConstraint("backtest_id", "trade_date", name="uq_backtest_equity_date"),
    )
    op.create_index("ix_backtest_equity_run_date", "backtest_equity_points", ["backtest_id", "trade_date"])

    op.create_table(
        "backtest_trades",
        sa.Column("trade_id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("backtest_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("signal_date", sa.Date(), nullable=False),
        sa.Column("execution_date", sa.Date(), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("exchange", sa.String(length=20), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("execution_price", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("gross_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("brokerage", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("stt", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("exchange_charges", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("sebi_charges", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("stamp_duty", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("gst", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("dp_charges", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("slippage_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("net_cash_impact", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("fee_schedule_id", sa.String(length=60), nullable=True),
        sa.Column("reason", sa.String(length=240), nullable=True),
        sa.CheckConstraint("action IN ('BUY', 'SELL', 'DIVIDEND')", name="ck_backtest_trades_action"),
        sa.ForeignKeyConstraint(["backtest_id"], ["backtest_runs.backtest_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("trade_id"),
    )
    op.create_index("ix_backtest_trades_run_date", "backtest_trades", ["backtest_id", "execution_date"])

    op.create_table(
        "backtest_stock_contributions",
        sa.Column("contribution_id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("backtest_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("isin", sa.String(length=20), nullable=True),
        sa.Column("exchange", sa.String(length=20), nullable=False),
        sa.Column("sector_name", sa.String(length=120), nullable=False),
        sa.Column("target_weight_pct", sa.Numeric(precision=9, scale=4), nullable=False),
        sa.Column("actual_initial_weight_pct", sa.Numeric(precision=9, scale=4), nullable=False),
        sa.Column("ending_weight_pct", sa.Numeric(precision=9, scale=4), nullable=False),
        sa.Column("start_price", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("end_price", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("stock_return_pct", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("realized_unrealized_pnl", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("dividend_income", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("transaction_costs", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("contribution_to_return_pct", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column("available_observations", sa.Integer(), nullable=False),
        sa.Column("expected_observations", sa.Integer(), nullable=False),
        sa.Column("missing_date_ranges_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("history_status", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["backtest_id"], ["backtest_runs.backtest_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("contribution_id"),
        sa.UniqueConstraint("backtest_id", "symbol", "exchange", name="uq_backtest_contrib_symbol"),
    )
    op.create_index("ix_backtest_contrib_run", "backtest_stock_contributions", ["backtest_id"])


def downgrade() -> None:
    """Drop the six backtesting tables and their associated indexes in reverse dependency order."""
    op.drop_index("ix_backtest_contrib_run", table_name="backtest_stock_contributions")
    op.drop_table("backtest_stock_contributions")
    op.drop_index("ix_backtest_trades_run_date", table_name="backtest_trades")
    op.drop_table("backtest_trades")
    op.drop_index("ix_backtest_equity_run_date", table_name="backtest_equity_points")
    op.drop_table("backtest_equity_points")
    op.drop_index("ix_backtest_runs_user_idem", table_name="backtest_runs")
    op.drop_index("ix_backtest_runs_user_created", table_name="backtest_runs")
    op.drop_table("backtest_runs")
    op.drop_index("ix_corporate_actions_listing_date", table_name="security_corporate_actions")
    op.drop_table("security_corporate_actions")
    op.drop_index("ix_benchmark_lookup", table_name="benchmark_index_observations")
    op.drop_table("benchmark_index_observations")
