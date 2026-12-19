"""
SQLAlchemy ORM models for Portfolio Backtesting, Historical TRI Benchmarks, and Corporate Actions.
Supports persistent, reproducible Mode A historical basket simulations and Mode B architecture.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.base import Base


class BenchmarkIndexObservation(Base):
    """Persisted official historical Total Returns Index (TRI) observations (Nifty 50 TRI, Nifty 500 TRI)."""

    __tablename__ = "benchmark_index_observations"

    benchmark_index_obs_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    index_code: Mapped[str] = mapped_column(String(40), nullable=False)
    index_type: Mapped[str] = mapped_column(String(30), nullable=False, default="TOTAL_RETURNS_INDEX")
    index_date: Mapped[date] = mapped_column(Date, nullable=False)
    tri_value: Mapped[float] = mapped_column(Numeric(20, 6), nullable=False)
    ntr_value: Mapped[Optional[float]] = mapped_column(Numeric(20, 6), nullable=True)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    data_quality: Mapped[str] = mapped_column(String(60), nullable=False, default="OFFICIAL_INDEX_SERIES")
    commercial_redistribution_permitted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("index_code", "index_type", "index_date", name="uq_benchmark_index_type_date"),
        CheckConstraint(
            "index_code IN ('NIFTY_50_TRI', 'NIFTY_500_TRI', 'NIFTY_50_PRI', 'NIFTY_500_PRI', "
            "'NIFTY_MIDCAP_150_TRI', 'NIFTY_MIDCAP_150_PRI', 'NIFTY_SMALLCAP_250_TRI', 'NIFTY_SMALLCAP_250_PRI')",
            name="ck_benchmark_index_code",
        ),
        CheckConstraint(
            "index_type IN ('TOTAL_RETURNS_INDEX', 'PRICE_INDEX')",
            name="ck_benchmark_index_type",
        ),
        CheckConstraint("tri_value >= 0", name="ck_benchmark_tri_value"),
        Index("ix_benchmark_lookup", "index_code", "index_type", text("index_date DESC")),
    )


class SecurityCorporateAction(Base):
    """Persisted corporate action history (dividends, splits, bonus issues, delistings) per listing."""

    __tablename__ = "security_corporate_actions"

    corporate_action_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    listing_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("instrument_listings.listing_id", ondelete="CASCADE"), nullable=False
    )
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)
    ex_date: Mapped[date] = mapped_column(Date, nullable=False)
    cash_amount_inr: Mapped[Optional[float]] = mapped_column(Numeric(18, 6), nullable=True)
    split_ratio: Mapped[Optional[float]] = mapped_column(Numeric(18, 6), nullable=True)
    source_code: Mapped[str] = mapped_column(String(80), nullable=False, default="yfinance")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("listing_id", "action_type", "ex_date", name="uq_listing_action_exdate"),
        CheckConstraint(
            "action_type IN ('DIVIDEND', 'SPLIT', 'BONUS', 'RIGHTS', 'SUSPENSION', 'DELISTING')",
            name="ck_corporate_action_type",
        ),
        Index("ix_corporate_actions_listing_date", "listing_id", text("ex_date DESC")),
    )


class BacktestRun(Base):
    """Persisted backtest job configuration, status lifecycle, metrics, provenance, and disclosures."""

    __tablename__ = "backtest_runs"

    backtest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_users.user_id", ondelete="CASCADE"), nullable=False
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    backtest_mode: Mapped[str] = mapped_column(
        String(40), nullable=False, default="MODE_A_HISTORICAL_BASKET"
    )
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, default="lucid_portfolio")
    portfolio_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investor_portfolios.portfolio_id", ondelete="SET NULL"), nullable=True
    )
    portfolio_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("portfolio_versions.portfolio_version_id", ondelete="SET NULL"), nullable=True
    )
    portfolio_generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    requested_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    effective_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    initial_capital: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=100000.0)
    cash_reserve_pct: Mapped[float] = mapped_column(Numeric(7, 4), nullable=False, default=0.0)
    allocation_method: Mapped[str] = mapped_column(String(30), nullable=False, default="lucid_recommended")
    rebalance_frequency: Mapped[str] = mapped_column(String(30), nullable=False, default="buy_and_hold")
    drift_threshold_pct: Mapped[Optional[float]] = mapped_column(Numeric(6, 2), nullable=True)
    dividend_handling: Mapped[str] = mapped_column(String(30), nullable=False, default="reinvest_pro_rata")
    include_transaction_costs: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    include_dp_charges: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    dp_account_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="standard", server_default="standard"
    )
    custom_dp_charge: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    broker_profile_id: Mapped[str] = mapped_column(String(40), nullable=False, default="zerodha")
    custom_brokerage_pct: Mapped[Optional[float]] = mapped_column(Numeric(8, 5), nullable=True)
    custom_brokerage_flat: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    fee_schedule_version: Mapped[str] = mapped_column(
        String(60), nullable=False, default="IN_COST_MODEL_2026_03_01", server_default="IN_COST_MODEL_2026_03_01"
    )
    slippage_bps: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=5.0)
    risk_free_rate_pct: Mapped[float] = mapped_column(Numeric(6, 3), nullable=False, default=7.0)

    status: Mapped[str] = mapped_column(String(40), nullable=False, default="preparing")
    status_message: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    engine_version: Mapped[str] = mapped_column(String(40), nullable=False, default="2.0.0")
    methodology_version: Mapped[str] = mapped_column(String(60), nullable=False, default="LUCID_BT_2026_V2")

    pit_universe_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    style_benchmark_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    regime_tilt_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    input_composition_json: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    summary_metrics_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    benchmark_metrics_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    returns_breakdown_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    transaction_summary_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    allocation_snapshots_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    data_quality_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    disclosures_json: Mapped[List[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "backtest_mode IN ('MODE_A_HISTORICAL_BASKET', 'MODE_B_POINT_IN_TIME')",
            name="ck_backtest_runs_mode",
        ),
        CheckConstraint(
            "source_type IN ('lucid_portfolio', 'manual', 'csv')",
            name="ck_backtest_runs_source_type",
        ),
        CheckConstraint(
            "allocation_method IN ('lucid_recommended', 'equal_weight', 'custom')",
            name="ck_backtest_runs_alloc_method",
        ),
        CheckConstraint(
            "rebalance_frequency IN ('buy_and_hold', 'monthly', 'quarterly', 'half_yearly', 'yearly', 'drift_threshold')",
            name="ck_backtest_runs_rebalance_freq",
        ),
        CheckConstraint(
            "dividend_handling IN ('accumulate_cash', 'reinvest_pro_rata')",
            name="ck_backtest_runs_dividend_mode",
        ),
        CheckConstraint(
            "status IN ('preparing', 'fetching_data', 'validating_securities', 'calculating_portfolio', "
            "'calculating_benchmarks', 'generating_metrics', 'completed', 'completed_with_warnings', 'failed', 'cancelled')",
            name="ck_backtest_runs_status",
        ),
        CheckConstraint("initial_capital >= 1000", name="ck_backtest_runs_capital"),
        Index("ix_backtest_runs_user_created", "user_id", text("created_at DESC")),
        Index("ix_backtest_runs_user_idem", "user_id", "idempotency_key"),
    )

    equity_points: Mapped[List["BacktestEquityPoint"]] = relationship(
        "BacktestEquityPoint", back_populates="backtest_run", cascade="all, delete-orphan"
    )
    trades: Mapped[List["BacktestTrade"]] = relationship(
        "BacktestTrade", back_populates="backtest_run", cascade="all, delete-orphan"
    )
    contributions: Mapped[List["BacktestStockContribution"]] = relationship(
        "BacktestStockContribution", back_populates="backtest_run", cascade="all, delete-orphan"
    )


class BacktestEquityPoint(Base):
    """Normalized daily valuation curve aligning Lucid portfolio, Nifty 50 TRI, and Nifty 500 TRI."""

    __tablename__ = "backtest_equity_points"

    point_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    backtest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("backtest_runs.backtest_id", ondelete="CASCADE"), nullable=False
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    portfolio_value: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    cash_balance: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    invested_equity_value: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    cumulative_dividends: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0.0)
    cumulative_costs: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0.0)
    nifty50_tri_value: Mapped[Optional[float]] = mapped_column(Numeric(18, 2), nullable=True)
    nifty500_tri_value: Mapped[Optional[float]] = mapped_column(Numeric(18, 2), nullable=True)
    portfolio_drawdown_pct: Mapped[float] = mapped_column(Numeric(10, 4), nullable=False, default=0.0)
    nifty50_drawdown_pct: Mapped[Optional[float]] = mapped_column(Numeric(10, 4), nullable=True)
    nifty500_drawdown_pct: Mapped[Optional[float]] = mapped_column(Numeric(10, 4), nullable=True)
    style_benchmark_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    style_benchmark_value: Mapped[Optional[float]] = mapped_column(Numeric(18, 2), nullable=True)
    style_benchmark_drawdown_pct: Mapped[Optional[float]] = mapped_column(Numeric(10, 4), nullable=True)
    market_regime: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    india_vix: Mapped[Optional[float]] = mapped_column(Numeric(10, 4), nullable=True)

    __table_args__ = (
        UniqueConstraint("backtest_id", "trade_date", name="uq_backtest_equity_date"),
        Index("ix_backtest_equity_run_date", "backtest_id", "trade_date"),
    )

    backtest_run = relationship("BacktestRun", back_populates="equity_points")


class BacktestTrade(Base):
    """Persisted ledger of simulated purchases, rebalances, and ex-date dividend credits."""

    __tablename__ = "backtest_trades"

    trade_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    backtest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("backtest_runs.backtest_id", ondelete="CASCADE"), nullable=False
    )
    signal_date: Mapped[date] = mapped_column(Date, nullable=False)
    execution_date: Mapped[date] = mapped_column(Date, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    execution_price: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    gross_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    brokerage: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    stt: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    exchange_charges: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    nse_ipft_charges: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0, server_default="0.0")
    sebi_charges: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    stamp_duty: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    gst: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    dp_charges: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    dp_depository_component: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0, server_default="0.0")
    dp_broker_component: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0, server_default="0.0")
    dp_gst_component: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0, server_default="0.0")
    slippage_cost: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    total_cost: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0.0)
    net_cash_impact: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    fee_schedule_id: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    bse_group_used: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    cost_evidence_status: Mapped[str] = mapped_column(String(30), nullable=False, default="verified", server_default="verified")
    reason: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)

    __table_args__ = (
        CheckConstraint("action IN ('BUY', 'SELL', 'DIVIDEND')", name="ck_backtest_trades_action"),
        Index("ix_backtest_trades_run_date", "backtest_id", "execution_date"),
    )

    backtest_run = relationship("BacktestRun", back_populates="trades")


class BacktestStockContribution(Base):
    """Per-security return, P&L, dividend, cost, and data coverage attribution for a backtest run."""

    __tablename__ = "backtest_stock_contributions"

    contribution_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    backtest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("backtest_runs.backtest_id", ondelete="CASCADE"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    isin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False, default="NSE")
    sector_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Indian Equities")
    target_weight_pct: Mapped[float] = mapped_column(Numeric(9, 4), nullable=False)
    actual_initial_weight_pct: Mapped[float] = mapped_column(Numeric(9, 4), nullable=False, default=0.0)
    ending_weight_pct: Mapped[float] = mapped_column(Numeric(9, 4), nullable=False, default=0.0)
    start_price: Mapped[Optional[float]] = mapped_column(Numeric(18, 4), nullable=True)
    end_price: Mapped[Optional[float]] = mapped_column(Numeric(18, 4), nullable=True)
    stock_return_pct: Mapped[Optional[float]] = mapped_column(Numeric(12, 4), nullable=True)
    realized_unrealized_pnl: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0.0)
    dividend_income: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0.0)
    transaction_costs: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False, default=0.0)
    contribution_to_return_pct: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0.0)
    available_observations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_observations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_date_ranges_json: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    history_status: Mapped[str] = mapped_column(String(40), nullable=False, default="COMPLETE")

    __table_args__ = (
        UniqueConstraint("backtest_id", "symbol", "exchange", name="uq_backtest_contrib_symbol"),
        Index("ix_backtest_contrib_run", "backtest_id"),
    )

    backtest_run = relationship("BacktestRun", back_populates="contributions")


class HistoricalFeeSchedule(Base):
    """
    Effective-dated registry of verified and disclosed estimated Indian equity fee regimes
    (Exchange transaction charges, NSE IPFT, statutory levies, and broker/CDSL DP debits).
    Enforces non-overlapping date ranges per unambiguous fee category in PostgreSQL.
    """

    __tablename__ = "historical_fee_schedules"

    fee_entry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    schedule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    exchange: Mapped[str] = mapped_column(String(20), nullable=False)
    broker_id: Mapped[str] = mapped_column(String(40), nullable=False, default="ALL")
    cost_component: Mapped[str] = mapped_column(String(40), nullable=False)
    security_category: Mapped[str] = mapped_column(String(40), nullable=False, default="ALL")
    exclusive_status: Mapped[str] = mapped_column(String(20), nullable=False, default="ANY")
    dp_account_type: Mapped[str] = mapped_column(String(30), nullable=False, default="ANY")
    calculation_basis: Mapped[str] = mapped_column(String(30), nullable=False)
    side: Mapped[str] = mapped_column(String(15), nullable=False, default="BOTH")
    rate_value: Mapped[float] = mapped_column(Numeric(18, 10), nullable=False)
    gst_applicable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    source_document: Mapped[str] = mapped_column(Text, nullable=False)
    source_publication_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )
    evidence_status: Mapped[str] = mapped_column(String(30), nullable=False, default="verified")

    __table_args__ = (
        CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_hist_fee_valid_dates",
        ),
        CheckConstraint(
            "evidence_status IN ('verified', 'estimated', 'unavailable')",
            name="ck_hist_fee_evidence_status",
        ),
        ExcludeConstraint(
            ("exchange", "="),
            ("broker_id", "="),
            ("cost_component", "="),
            ("security_category", "="),
            ("exclusive_status", "="),
            ("dp_account_type", "="),
            ("side", "="),
            (func.daterange(effective_from, func.coalesce(effective_until, date(9999, 12, 31)), "[]"), "&&"),
            name="excl_hist_fee_no_overlap",
            using="gist",
        ),
        Index("ix_hist_fee_lookup", "exchange", "broker_id", "cost_component", "effective_from"),
    )


class IndexConstituentHistory(Base):
    """
    Effective-dated historical index constituent membership archive
    (e.g. Nifty 50, Nifty 500, Nifty Midcap 150, Nifty Smallcap 250) used for
    survivorship-bias-free Mode B point-in-time backtesting.
    """

    __tablename__ = "index_constituent_history"

    membership_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    index_code: Mapped[str] = mapped_column(String(50), nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), nullable=False)
    isin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    security_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("securities.security_id", ondelete="SET NULL"), nullable=True
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    source_document: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="verified", server_default="verified"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=func.now(), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "index_code IN ('NIFTY_50', 'NIFTY_500', 'NIFTY_MIDCAP_150', 'NIFTY_SMALLCAP_250')",
            name="ck_index_constituent_code",
        ),
        CheckConstraint(
            "effective_until IS NULL OR effective_until >= effective_from",
            name="ck_index_constituent_valid_dates",
        ),
        CheckConstraint(
            "evidence_status IN ('verified', 'official_snapshot', 'estimated')",
            name="ck_index_constituent_evidence",
        ),
        ExcludeConstraint(
            ("index_code", "="),
            ("symbol", "="),
            (func.daterange(effective_from, func.coalesce(effective_until, date(9999, 12, 31)), "[]"), "&&"),
            name="excl_index_constituent_no_overlap",
            using="gist",
        ),
        Index("ix_index_constituent_lookup", "index_code", "effective_from", "effective_until"),
        Index("ix_index_constituent_symbol", "symbol", "index_code"),
    )
