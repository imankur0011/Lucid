"""
Comprehensive two-mode backtesting bias, readiness, news-archive, export, and
independent financial reconciliation regression tests.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
import uuid
from zoneinfo import ZoneInfo

import pandas as pd

from backend.database import SessionLocal
from backend.market_data.historical_news_provider import (
    NullLicensedNewsArchiveProvider,
    PostgresHistoricalNewsProvider,
)
from backend.models import DataIngestionRun, DataSource, MarketNewsArticle
from backend.portfolio_engine.backtest_engine import simulate_backtest
from backend.portfolio_engine.backtest_export import export_recommendations_csv
from backend.portfolio_engine.mode_b_strategy import (
    build_backtest_readiness_report,
    check_mode_b_availability,
)

IST_TZ = ZoneInfo("Asia/Kolkata")


def test_historical_news_provider_blocks_future_articles_and_reports_archive_gaps():
    """Verify future-dated news articles never leak into earlier point-in-time queries."""
    db = SessionLocal()
    created_source_id = None
    created_run_id = None
    created_article_ids = []
    try:
        ds = DataSource(
            data_source_id=uuid.uuid4(),
            source_code=f"test_hist_news_{uuid.uuid4().hex[:8]}",
            display_name="Test Historical News Provider",
            source_type="news",
            is_active=True,
        )
        db.add(ds)
        db.flush()
        created_source_id = ds.data_source_id

        ing_run = DataIngestionRun(
            ingestion_run_id=uuid.uuid4(),
            data_source_id=ds.data_source_id,
            data_type="news",
            run_status="succeeded",
        )
        db.add(ing_run)
        db.flush()
        created_run_id = ing_run.ingestion_run_id

        past_art = MarketNewsArticle(
            news_article_id=uuid.uuid4(),
            data_source_id=ds.data_source_id,
            ingestion_run_id=ing_run.ingestion_run_id,
            provider_article_id=f"past-{uuid.uuid4().hex[:8]}",
            headline="Company reports steady Q3 margin expansion",
            published_at=datetime(2024, 2, 10, 10, 0, tzinfo=IST_TZ),
            retrieved_at=datetime(2024, 2, 10, 10, 5, tzinfo=IST_TZ),
            sentiment_score=0.42,
            sentiment_label="positive",
        )
        future_art = MarketNewsArticle(
            news_article_id=uuid.uuid4(),
            data_source_id=ds.data_source_id,
            ingestion_run_id=ing_run.ingestion_run_id,
            provider_article_id=f"future-{uuid.uuid4().hex[:8]}",
            headline="Company hit by major accounting fraud probe",
            published_at=datetime(2024, 2, 12, 16, 0, tzinfo=IST_TZ),
            retrieved_at=datetime(2024, 2, 12, 16, 5, tzinfo=IST_TZ),
            sentiment_score=-0.90,
            sentiment_label="negative",
        )
        late_ingested = MarketNewsArticle(
            news_article_id=uuid.uuid4(),
            data_source_id=ds.data_source_id,
            ingestion_run_id=ing_run.ingestion_run_id,
            provider_article_id=f"late-{uuid.uuid4().hex[:8]}",
            headline="Retroactively backfilled bulletin",
            published_at=datetime(2024, 2, 9, 10, 0, tzinfo=IST_TZ),
            retrieved_at=datetime(2025, 1, 1, 10, 0, tzinfo=IST_TZ),
            sentiment_score=0.10,
            sentiment_label="neutral",
        )
        db.add_all([past_art, future_art, late_ingested])
        db.commit()
        created_article_ids = [past_art.news_article_id, future_art.news_article_id, late_ingested.news_article_id]

        provider = PostgresHistoricalNewsProvider(db, min_articles_per_quarter=20)
        snap = provider.get_news_as_of(date(2024, 2, 11), lookback_days=10, enforce_retrieved_at_cutoff=False)
        headlines = [a.headline for a in snap.articles]
        assert "Company reports steady Q3 margin expansion" in headlines
        assert "Company hit by major accounting fraud probe" not in headlines

        strict_snap = provider.get_news_as_of(date(2024, 2, 11), lookback_days=10, enforce_retrieved_at_cutoff=True)
        strict_headlines = [a.headline for a in strict_snap.articles]
        assert "Retroactively backfilled bulletin" not in strict_headlines

        cov = provider.check_coverage(date(2022, 1, 1), date(2024, 2, 15))
        assert cov["covered"] is False
        assert cov["status"] == "BLOCKED_NO_MULTIYEAR_ARCHIVE"

        null_cov = NullLicensedNewsArchiveProvider().check_coverage(date(2022, 1, 1), date(2024, 2, 15))
        assert null_cov["covered"] is False
        assert null_cov["status"] == "EXCLUDED_NO_ARCHIVE"
    finally:
        db.rollback()
        if created_article_ids:
            db.query(MarketNewsArticle).filter(MarketNewsArticle.news_article_id.in_(created_article_ids)).delete(synchronize_session=False)
        if created_run_id:
            db.query(DataIngestionRun).filter(DataIngestionRun.ingestion_run_id == created_run_id).delete(synchronize_session=False)
        if created_source_id:
            db.query(DataSource).filter(DataSource.data_source_id == created_source_id).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_independent_hand_calculated_reconciliation_and_t1_execution():
    """Verify exact rupee reconciliation, whole-share cash conservation, and zero dividend double-counting."""
    d0 = date(2024, 1, 2)
    d1 = date(2024, 1, 3)
    d2 = date(2024, 1, 4)
    df_a = pd.DataFrame(
        [
            {"open": 100.0, "close": 100.0, "adj_close": 100.0, "volume": 10000, "dividend": 0.0, "split_ratio": 0.0},
            {"open": 110.0, "close": 110.0, "adj_close": 110.0, "volume": 10000, "dividend": 2.0, "split_ratio": 0.0},
            {"open": 120.0, "close": 120.0, "adj_close": 120.0, "volume": 10000, "dividend": 0.0, "split_ratio": 0.0},
        ],
        index=[d0, d1, d2],
    )
    df_b = pd.DataFrame(
        [
            {"open": 200.0, "close": 200.0, "adj_close": 200.0, "volume": 10000, "dividend": 0.0, "split_ratio": 0.0},
            {"open": 200.0, "close": 200.0, "adj_close": 200.0, "volume": 10000, "dividend": 0.0, "split_ratio": 0.0},
            {"open": 180.0, "close": 180.0, "adj_close": 180.0, "volume": 10000, "dividend": 0.0, "split_ratio": 0.0},
        ],
        index=[d0, d1, d2],
    )

    # Hand calculation (no transaction costs, buy & hold, accumulate cash dividends):
    # Initial capital = 10,000; 50% Stock A (5000/100 = 50 shares) + 50% Stock B (5000/200 = 25 shares).
    # Day 0 cash left = 0.
    # Day 1 ex-dividend on A = 50 * 2 = 100 cash.
    # Day 2 final value = 50*120 (6000) + 25*180 (4500) + 100 cash = 10,600.00 -> PnL = +600.00 (+6.00%).
    sim = simulate_backtest(
        holdings=[
            {"symbol": "AAA", "exchange": "NSE", "sector_name": "IT", "weight_pct": 50.0},
            {"symbol": "BBB", "exchange": "NSE", "sector_name": "Banks", "weight_pct": 50.0},
        ],
        price_frames={"AAA": df_a, "BBB": df_b},
        requested_start_date=d0,
        requested_end_date=d2,
        initial_capital=10000.0,
        allocation_method="custom",
        rebalance_frequency="buy_and_hold",
        dividend_handling="accumulate_cash",
        include_transaction_costs=False,
        benchmark_series={
            "NIFTY_50_TRI": {d0: 1000.0, d1: 1010.0, d2: 1030.0},
            "NIFTY_500_TRI": {d0: 2000.0, d1: 2040.0, d2: 2080.0},
        },
        style_benchmark_series={d0: 500.0, d1: 510.0, d2: 525.0},
        style_benchmark_meta={"index_code": "NIFTY_MIDCAP_150_TRI", "label": "Nifty Midcap 150 TRI", "is_price_only": False},
    )

    sm = sim["summary_metrics"]
    assert sm["final_value"] == 10600.0
    assert sm["total_pnl"] == 600.0
    assert sm["total_return_pct"] == 6.0
    assert sm["reconciliation_diff_inr"] == 0.0
    assert sim["transaction_summary"]["dividend_receipts"] == 100.0
    assert sim["benchmark_metrics"]["nifty50_tri"]["total_return_pct"] == 3.0
    assert sim["benchmark_metrics"]["nifty500_tri"]["total_return_pct"] == 4.0
    assert sim["benchmark_metrics"]["style_benchmark"]["total_return_pct"] == 5.0
    assert sim["data_quality"]["replay_metadata"]["replay_type"] == "RETROSPECTIVE_BASKET_SIMULATION"


def test_recommendations_csv_sanitizes_formula_injection_and_exports_pit_metadata():
    """Verify recommendations CSV neutralizes Excel formulas and retains PIT decision metadata."""
    fake_run = SimpleNamespace(
        backtest_id=uuid.uuid4(),
        backtest_mode="MODE_B_POINT_IN_TIME",
        allocation_snapshots_json={
            "initial_executed": {
                "date": "2024-01-02",
                "signal_date": "2024-01-02",
                "execution_date": "2024-01-02",
                "reason": "=cmd|' /C calc'!A0",
                "pit_metadata": {
                    "regime": "BULL",
                    "india_vix": 13.4,
                    "pit_covered_count": 50,
                    "eligible_count": 50,
                    "selection_details": [
                        {
                            "symbol": "RELIANCE",
                            "alpha_score": 0.78,
                            "pit_roe_pct": 18.5,
                            "pit_pe": 24.2,
                            "pit_de": 0.35,
                        }
                    ],
                },
                "actions": [
                    {
                        "symbol": "RELIANCE",
                        "exchange": "NSE",
                        "status": "NEW_ADD",
                        "before_shares": 0,
                        "after_shares": 10,
                        "delta_shares": 10,
                        "before_weight_pct": 0.0,
                        "after_weight_pct": 25.0,
                        "target_weight_pct": 25.0,
                    }
                ],
            },
            "rebalance_snapshots": [],
        },
    )
    csv_out = export_recommendations_csv(fake_run)
    assert "'=cmd|" in csv_out
    assert "RELIANCE" in csv_out
    assert "0.78" in csv_out
    assert "BULL" in csv_out


def test_readiness_report_returns_eight_honest_categories_and_gates_unbacked_universe():
    """Verify readiness report returns all 8 live DB-backed categories and fails closed without PIT data."""
    db = SessionLocal()
    try:
        rep_n50 = build_backtest_readiness_report(
            db,
            start_date=date(2023, 12, 29),
            end_date=date(2026, 12, 29),
            backtest_mode="MODE_B_POINT_IN_TIME",
            universe_index_code="NIFTY_50",
        )
        assert len(rep_n50["rows"]) == 8
        assert set(rep_n50["benchmark_tri_counts"].keys()) == {
            "NIFTY_50_TRI",
            "NIFTY_MIDCAP_150_TRI",
            "NIFTY_500_TRI",
            "NIFTY_SMALLCAP_250_TRI",
        }
        news_row = next(r for r in rep_n50["rows"] if "news" in r["category"].lower())
        assert news_row["status"] == "BLOCKED_NO_ARCHIVE"
        model_row = next(r for r in rep_n50["rows"] if "version" in r["category"].lower())
        assert model_row["status"] == "RESEARCH_REPLAY_ONLY"

        chk_small = check_mode_b_availability(
            db,
            start_date=date(2023, 12, 29),
            end_date=date(2026, 12, 29),
            universe_index_code="NIFTY_SMALLCAP_250",
        )
        assert chk_small["available"] is False
    finally:
        db.close()


def test_pdf_export_escapes_xml_special_characters():
    """Verify ReportLab PDF export handles &, <, > in titles, symbols, warnings, and disclosures."""
    from backend.portfolio_engine.backtest_export import export_backtest_pdf

    fake_run = SimpleNamespace(
        backtest_id=uuid.uuid4(),
        title="M&M vs GVT&D <2024> Stress & Audit",
        backtest_mode="MODE_B_POINT_IN_TIME",
        source_type="pit_strategy_replay",
        requested_start_date=date(2024, 1, 2),
        requested_end_date=date(2024, 1, 10),
        effective_start_date=date(2024, 1, 2),
        effective_end_date=date(2024, 1, 10),
        initial_capital=100000.0,
        cash_reserve_pct=0.0,
        allocation_method="lucid_recommended",
        rebalance_frequency="quarterly",
        dividend_handling="reinvest_pro_rata",
        include_transaction_costs=True,
        broker_profile_id="zerodha",
        slippage_bps=5.0,
        status="completed",
        summary_metrics_json={
            "final_value": 102500.0,
            "total_pnl": 2500.0,
            "total_return_pct": 2.5,
            "cagr_pct": 12.0,
            "max_drawdown_pct": -1.5,
            "volatility_pct": 10.0,
            "sharpe_ratio": 0.5,
        },
        benchmark_metrics_json={},
        transaction_summary_json={"total_trades": 1, "total_costs": 25.0, "dividend_receipts": 0.0},
        data_quality_json={
            "warnings": ["Ticker M&M <split check> & GVT&D weight <= 25%"],
            "assumptions": {"risk_free_rate_pct": 7.0},
        },
        disclosures_json=["Simulated output with <b>literal tags</b> & ampersands."],
        allocation_snapshots_json={},
        input_composition_json={"holdings": [{"symbol": "M&M", "exchange": "NSE", "weight_pct": 100.0}]},
        engine_version="test",
        methodology_version="test",
        created_at=datetime(2024, 1, 10, tzinfo=IST_TZ),
        completed_at=datetime(2024, 1, 10, tzinfo=IST_TZ),
    )
    fake_point = SimpleNamespace(
        trade_date=date(2024, 1, 2),
        portfolio_value=100000.0,
        cash_balance=0.0,
        invested_equity_value=100000.0,
        nifty50_tri_value=100000.0,
        nifty500_tri_value=100000.0,
        portfolio_drawdown_pct=0.0,
        nifty50_drawdown_pct=0.0,
        nifty500_drawdown_pct=0.0,
        style_benchmark_code=None,
        style_benchmark_value=None,
        style_benchmark_drawdown_pct=None,
        market_regime="BULL",
        india_vix=13.5,
        cumulative_dividends=0.0,
        cumulative_costs=0.0,
    )
    fake_trade = SimpleNamespace(
        trade_date=date(2024, 1, 2),
        symbol="M&M",
        exchange="NSE",
        side="BUY",
        shares=50,
        price=2000.0,
        gross_value=100000.0,
        total_cost=25.0,
        reason="Initial <T+0> & rebalance",
    )
    fake_contrib = SimpleNamespace(
        symbol="M&M",
        exchange="NSE",
        sector_name="Auto & Mobility",
        target_weight_pct=100.0,
        actual_initial_weight_pct=100.0,
        ending_weight_pct=100.0,
        stock_return_pct=2.5,
        dividend_income=0.0,
        transaction_costs=25.0,
        realized_unrealized_pnl=2500.0,
        contribution_to_return_pct=2.5,
    )

    pdf_bytes = export_backtest_pdf(fake_run, [fake_point], [fake_trade], [fake_contrib])
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000


def test_get_backtest_status_preserves_mode_b_configuration(monkeypatch):
    """Verify get_backtest_status returns Mode B config fields required for duplicate/resume flows."""
    from backend.api.v1 import backtests as backtests_api

    fake_run = SimpleNamespace(
        backtest_id=uuid.uuid4(),
        title="PIT Replay N50",
        backtest_mode="MODE_B_POINT_IN_TIME",
        source_type="pit_strategy_replay",
        portfolio_id=None,
        portfolio_version_id=None,
        portfolio_generated_at=None,
        requested_start_date=date(2023, 12, 29),
        requested_end_date=date(2026, 12, 29),
        effective_start_date=date(2023, 12, 29),
        effective_end_date=date(2026, 12, 29),
        initial_capital=100000.0,
        cash_reserve_pct=0.0,
        allocation_method="lucid_recommended",
        rebalance_frequency="quarterly",
        drift_threshold_pct=5.0,
        dividend_handling="reinvest_pro_rata",
        include_transaction_costs=True,
        broker_profile_id="zerodha",
        custom_brokerage_pct=None,
        custom_brokerage_flat=None,
        slippage_bps=5.0,
        include_dp_charges=True,
        dp_account_type="standard",
        custom_dp_charge=None,
        fee_schedule_version="in_equity_delivery_2024_10",
        pit_universe_code="NIFTY_50",
        style_benchmark_code="NIFTY_MIDCAP_150",
        regime_tilt_enabled=True,
        status="completed",
        status_message="OK",
        error_message=None,
        input_composition_json={},
        data_quality_json={"replay_metadata": {"investor_profile_used": {"risk_category": "growth"}}},
        allocation_snapshots_json={"initial_executed": {"pit_metadata": {"selected_count": 10}}},
        engine_version="1.0",
        methodology_version="1.0",
        created_at=datetime(2026, 12, 29, tzinfo=IST_TZ),
        started_at=datetime(2026, 12, 29, tzinfo=IST_TZ),
        completed_at=datetime(2026, 12, 29, tzinfo=IST_TZ),
    )

    monkeypatch.setattr(backtests_api, "_ensure_backtesting_enabled", lambda: None)
    monkeypatch.setattr(backtests_api, "_get_owned_backtest", lambda db, bid, user: fake_run)

    payload = backtests_api.get_backtest_status(fake_run.backtest_id, current_user=SimpleNamespace(), db=None)
    assert payload["pit_universe_code"] == "NIFTY_50"
    assert payload["style_benchmark_code"] == "NIFTY_MIDCAP_150"
    assert payload["regime_tilt_enabled"] is True
    assert payload["risk_category"] == "growth"
    assert payload["mode_b_max_holdings"] == 10


def test_compute_portfolio_metrics_clamps_negative_weights_without_nan():
    """Verify negative target weights are clamped cleanly and produce finite portfolio metrics."""
    import math
    from backend.portfolio_engine.risk_metrics import compute_portfolio_metrics

    res = compute_portfolio_metrics(
        allocations=[
            {"symbol": "AAA", "target_weight_pct": -15.0, "sector_name": "IT", "fundamental_factors": {"beta": 1.0, "three_year_cagr": 0.14}},
            {"symbol": "BBB", "target_weight_pct": 60.0, "sector_name": "Banks", "fundamental_factors": {"beta": 1.1, "three_year_cagr": 0.12}},
            {"symbol": "CCC", "target_weight_pct": 40.0, "sector_name": "Pharma", "fundamental_factors": {"beta": 0.8, "three_year_cagr": 0.10}},
        ],
        risk_free_rate_pct=7.0,
    )
    for k, v in res.items():
        assert math.isfinite(float(v)), f"Non-finite metric {k}={v}"
    assert 0.0 <= res["diversification_score"] <= 100.0
    assert res["herfindahl_index"] >= 0.0
