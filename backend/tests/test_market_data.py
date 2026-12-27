"""
Tests for Market Data Ingestion Pipeline, Data Quality Rules, and Idempotency.
"""

import pytest
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from backend.database import SessionLocal
from backend.models import MarketPrice, InstrumentListing, DataIngestionRun, DataIngestionError
from backend.market_data.quality import validate_price_record, verify_listing_freshness
from backend.market_data.adapter import SimulatedMarketProvider
from backend.market_data.ingestion import MarketDataIngestionService
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_market_data_quality_rules():
    """Verify that quality rules reject negative prices, inverted high/low, and out-of-range bars."""
    today = date.today()

    # Valid bar
    valid_bar = {
        "symbol": "RELIANCE",
        "price_date": today,
        "open": 2800.0,
        "high": 2850.0,
        "low": 2790.0,
        "close": 2830.0,
        "volume": 50000,
    }
    is_valid, msg = validate_price_record(valid_bar)
    assert is_valid, msg

    # Invalid non-positive close
    bad_close = dict(valid_bar, close=-10.0)
    is_valid, msg = validate_price_record(bad_close)
    assert not is_valid
    assert "Invalid or non-positive close price" in msg

    # Inverted high and low
    inverted_hl = dict(valid_bar, high=2700.0, low=2800.0)
    is_valid, msg = validate_price_record(inverted_hl)
    assert not is_valid
    assert "cannot be lower than Low price" in msg

    # Close exceeds high
    close_exceeds = dict(valid_bar, close=2900.0, high=2850.0)
    is_valid, msg = validate_price_record(close_exceeds)
    assert not is_valid
    assert "outside high-low range" in msg

    # Negative volume
    neg_vol = dict(valid_bar, volume=-500)
    is_valid, msg = validate_price_record(neg_vol)
    assert not is_valid
    assert "Volume cannot be negative" in msg

    # Future date
    future_date = dict(valid_bar, price_date=today + timedelta(days=5))
    is_valid, msg = validate_price_record(future_date)
    assert not is_valid
    assert "in the future" in msg


def test_idempotent_ingestion_pipeline():
    """Verify that running ingestion multiple times for the same date range does not duplicate rows."""
    db = SessionLocal()
    try:
        service = MarketDataIngestionService(db, provider=SimulatedMarketProvider())
        start = date.today() - timedelta(days=7)
        end = date.today()

        listing = db.query(InstrumentListing).filter(InstrumentListing.symbol == "TCS").first()
        assert listing is not None, "TCS listing must exist in seeded DB"

        # Count prices before
        initial_count = db.query(MarketPrice).filter(MarketPrice.listing_id == listing.listing_id).count()

        # Run 1
        run1 = service.ingest_symbol_history("TCS", start, end)
        assert run1.run_status in ["succeeded", "partial"]
        count_after_run1 = db.query(MarketPrice).filter(MarketPrice.listing_id == listing.listing_id).count()

        # Run 2 (exact same range)
        run2 = service.ingest_symbol_history("TCS", start, end)
        assert run2.run_status in ["succeeded", "partial"]
        count_after_run2 = db.query(MarketPrice).filter(MarketPrice.listing_id == listing.listing_id).count()

        # Idempotency assertion: re-running does not create duplicate rows
        assert count_after_run1 == count_after_run2, "Idempotent upsert should not produce duplicate price records"

    finally:
        db.close()


def test_market_data_freshness_verification():
    """Verify that the engine detects stale market prices."""
    db = SessionLocal()
    try:
        listing = db.query(InstrumentListing).filter(InstrumentListing.symbol == "HDFCBANK").first()
        assert listing is not None

        # As of today, price is fresh (seeded within last few days)
        is_fresh, price_date, latest_p, reason = verify_listing_freshness(db, listing.listing_id, max_stale_days=14)
        assert is_fresh, f"Expected fresh data, got {reason}"

        # If simulated reference date is 30 days in the future, should report stale
        future_ref = date.today() + timedelta(days=30)
        is_fresh_future, _, _, reason_future = verify_listing_freshness(
            db, listing.listing_id, as_of_date=future_ref, max_stale_days=14
        )
        assert not is_fresh_future
        assert "stale" in reason_future.lower()
    finally:
        db.close()


def test_market_regime_and_macro_endpoints():
    """Verify market regime detection, macro indicators, and news API endpoints."""
    # 1. Test Regime Detection
    regime_res = client.get("/api/v1/market-data/regime")
    assert regime_res.status_code == 200, regime_res.text
    regime_data = regime_res.json()
    assert regime_data["regime"] in ("BULL", "BEAR", "SIDEWAYS", "HIGH_VOLATILITY", "CALM", "MODERATE", "VOLATILE", "EXTREME", "NORMAL")
    assert "india_vix" in regime_data
    assert "risk_multiplier" in regime_data
    assert "volatility_dimension" in regime_data

    # Test override
    override_res = client.get("/api/v1/market-data/regime?vix=28.5")
    assert override_res.status_code == 200
    assert override_res.json()["volatility_dimension"] == "EXTREME_VOLATILITY"

    # 2. Test Macro Indicators
    macro_res = client.get("/api/v1/market-data/macro-indicators")
    assert macro_res.status_code == 200, macro_res.text
    macro_data = macro_res.json()
    assert macro_data["count"] >= 4
    codes = [i["indicator_code"] for i in macro_data["indicators"]]
    assert "RBI_REPO_RATE" in codes
    assert "INDIA_CPI_INFLATION" in codes

    # 3. Test Market News
    news_res = client.get("/api/v1/market-data/news")
    assert news_res.status_code == 200, news_res.text
    news_data = news_res.json()
    assert news_data["count"] >= 1
    assert "headline" in news_data["articles"][0]
    assert "sentiment_score" in news_data["articles"][0]


def test_market_data_scheduler_trading_calendar_and_eod_target():
    """Verify NSE/BSE last completed EOD trading day calculation across sessions, weekends, and holidays."""
    from datetime import datetime
    from backend.services.market_data_scheduler import (
        IST,
        get_last_completed_nse_trading_day,
        is_nse_trading_day,
    )

    # Regular Friday during market hours (13:30 IST < 15:45 IST) -> Thursday Dec 10 is last settled EOD
    dt_intraday = datetime(2026, 12, 11, 13, 30, tzinfo=IST)
    assert is_nse_trading_day(date(2026, 12, 11)) is True
    assert get_last_completed_nse_trading_day(dt_intraday) == date(2026, 12, 10)

    # Regular Friday after EOD cutoff (15:50 IST >= 15:45 IST) -> Friday Dec 11 is settled
    dt_post_close = datetime(2026, 12, 11, 15, 50, tzinfo=IST)
    assert get_last_completed_nse_trading_day(dt_post_close) == date(2026, 12, 11)

    # Saturday weekend -> falls back to Friday Dec 11
    dt_weekend = datetime(2026, 12, 12, 11, 0, tzinfo=IST)
    assert is_nse_trading_day(date(2026, 12, 12)) is False
    assert get_last_completed_nse_trading_day(dt_weekend) == date(2026, 12, 11)

    # Official NSE holiday (Republic Day 2026-01-26, Monday) -> falls back to Friday 2026-01-23
    dt_holiday = datetime(2026, 1, 26, 16, 30, tzinfo=IST)
    assert is_nse_trading_day(date(2026, 1, 26)) is False
    assert get_last_completed_nse_trading_day(dt_holiday) == date(2026, 1, 23)


def test_market_data_scheduler_listings_bse_mapping_and_idempotent_sync():
    """Verify NSE+BSE listing discovery, numeric BSE->.BO mapping, validation, idempotent upserts, and skip behavior."""
    from datetime import datetime
    from sqlalchemy import desc as sa_desc
    from backend.market_data.freshness import get_data_freshness_metadata
    from backend.services.market_data_scheduler import (
        IST,
        BackgroundMarketDataScheduler,
        collect_active_listings_for_sync,
        get_last_completed_nse_trading_day,
        run_market_data_sync_cycle,
    )

    db = SessionLocal()
    try:
        listings = collect_active_listings_for_sync(db, priority_only=False)
        assert len(listings) > 50, "Expected seeded active NSE/BSE listings"
        exchanges = {item["exchange"] for item in listings}
        assert "NSE" in exchanges
        assert "BSE" in exchanges

        # Verify numeric BSE scrip mappings resolve to <alphabetic>.BO instead of <digits>.BO
        bse_items = [item for item in listings if item["exchange"] == "BSE"]
        assert any(
            item["symbol"].isdigit() and item["yf_ticker"].endswith(".BO") and not item["yf_ticker"].split(".")[0].isdigit()
            for item in bse_items
        ), "Numeric BSE scrip codes should map to alphabetic Yahoo Finance .BO tickers via shared security_id"

        # Verify priority items sort ahead of non-priority listings
        if any(item["is_priority"] for item in listings) and any(not item["is_priority"] for item in listings):
            first_non_priority = next(i for i, item in enumerate(listings) if not item["is_priority"])
            assert all(item["is_priority"] for item in listings[:first_non_priority])

        # Build continuity-safe synthetic bars from each priority listing's existing close price
        priority_items = collect_active_listings_for_sync(db, priority_only=True)
        priority_lids = [item["listing_id"] for item in priority_items]
        base_price_by_lid = {}
        if priority_lids:
            for item in priority_items:
                row = (
                    db.query(MarketPrice.close_price)
                    .filter(MarketPrice.listing_id == item["listing_id"])
                    .order_by(sa_desc(MarketPrice.price_date))
                    .first()
                )
                base_price_by_lid[item["yf_ticker"]] = float(row[0]) if row and float(row[0]) > 0 else 1500.0

        eod_day = get_last_completed_nse_trading_day(
            datetime.combine(date.today(), datetime.min.time(), tzinfo=IST).replace(hour=16, minute=0)
        )
        post_close_dt = datetime.combine(eod_day, datetime.min.time(), tzinfo=IST).replace(hour=16, minute=0)

        inject_bad_bar = True

        def mock_batch_fetcher(tickers, start_dt, end_dt):
            """Generates deterministic OHLCV bars (and optional bad bar) for scheduler sync tests."""
            nonlocal inject_bad_bar
            out = {}
            for idx, yf_t in enumerate(tickers):
                base_p = base_price_by_lid.get(yf_t, 1200.0)
                bars = [
                    {
                        "symbol": yf_t,
                        "price_date": eod_day,
                        "open": round(base_p * 0.998, 2),
                        "high": round(base_p * 1.006, 2),
                        "low": round(base_p * 0.994, 2),
                        "close": round(base_p * 1.002, 2),
                        "adj_close": round(base_p * 1.002, 2),
                        "volume": 125000,
                    }
                ]
                if inject_bad_bar and idx == 0:
                    bad_dt = eod_day - timedelta(days=1)
                    if bad_dt.weekday() >= 5:
                        bad_dt = eod_day - timedelta(days=3)
                    bars.append({
                        "symbol": yf_t,
                        "price_date": bad_dt,
                        "open": 100.0,
                        "high": 105.0,
                        "low": 95.0,
                        "close": -10.0,
                        "adj_close": -10.0,
                        "volume": 100,
                    })
                    inject_bad_bar = False
                out[yf_t] = bars
            return out

        # Run 1: Full-universe sync with 1 injected corrupt bar -> partial success, errors logged, valid rows saved
        res1 = run_market_data_sync_cycle(
            db,
            force_run=True,
            priority_only=False,
            batch_fetcher=mock_batch_fetcher,
            refresh_benchmarks=False,
            chunk_size=5000,
            ist_now=post_close_dt,
        )
        assert res1["status"] == "COMPLETED"
        assert res1["run_status"] == "partial"
        assert res1["validation_errors"] == 1
        assert res1["records_inserted"] + res1["records_updated"] >= len(listings) - 5

        # Verify DataIngestionRun persisted & DataIngestionError captured invalid bar
        from uuid import UUID
        run_obj = db.query(DataIngestionRun).filter(DataIngestionRun.ingestion_run_id == UUID(res1["ingestion_run_id"])).first()
        assert run_obj is not None
        assert run_obj.run_status == "partial"
        assert db.query(DataIngestionError).filter(DataIngestionError.ingestion_run_id == run_obj.ingestion_run_id).count() == 1

        # Verify freshness metadata reflects updated ingestion run & latest price date
        from backend.models import DataSource
        yf_src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
        freshness = get_data_freshness_metadata(db=db)
        assert freshness["latest_price_date"] >= eod_day.isoformat()
        assert freshness["last_ingestion_at"] is not None
        assert yf_src is not None
        assert freshness["source_label"] == yf_src.display_name
        assert "yahoo" in freshness["source_label"].lower()

        # Run 2: Clean re-run on exact same date -> idempotent updates only, zero new inserts
        res2 = run_market_data_sync_cycle(
            db,
            force_run=True,
            priority_only=False,
            batch_fetcher=mock_batch_fetcher,
            refresh_benchmarks=False,
            chunk_size=5000,
            ist_now=post_close_dt,
        )
        assert res2["status"] == "COMPLETED"
        assert res2["run_status"] == "succeeded"
        assert res2["records_inserted"] == 0
        assert res2["records_updated"] >= len(listings) - 5

        # Run 3: Unforced check right after EOD completion -> skipped cleanly
        res3 = run_market_data_sync_cycle(
            db,
            force_run=False,
            priority_only=False,
            batch_fetcher=mock_batch_fetcher,
            refresh_benchmarks=False,
            ist_now=post_close_dt,
        )
        assert res3["status"] == "SKIPPED_UP_TO_DATE"

        # Lifecycle start/stop check
        bg = BackgroundMarketDataScheduler(interval_seconds=3600)
        assert not bg.is_running()
        bg.start()
        assert bg.is_running()
        bg.stop()
        assert not bg.is_running()
    finally:
        db.close()


def test_market_data_sync_extract_bars_dataframe_parsing():
    """Verify MultiIndex and single-ticker yfinance DataFrame bar extraction enforces OHLC invariants after rounding."""
    import pandas as pd
    from backend.services.market_data_scheduler import _extract_bars_from_frame

    idx = pd.to_datetime(["2026-12-10", "2026-12-11"])
    # Include a subtle rounding/OHLC inversion case and NaN close row
    df = pd.DataFrame(
        {
            "Open": [100.1234567, 102.0],
            "High": [100.1234560, 103.0],
            "Low": [100.1234570, 99.0],
            "Close": [100.1234568, float("nan")],
            "Adj Close": [100.1234568, float("nan")],
            "Volume": [50000, 0],
        },
        index=idx,
    )
    bars = _extract_bars_from_frame("TCS.NS", df)
    assert len(bars) == 1
    b = bars[0]
    assert b["low"] <= b["open"] <= b["high"]
    assert b["low"] <= b["close"] <= b["high"]
    assert validate_price_record(b)[0] is True


def test_market_data_sync_api_endpoints_and_staging_auth(monkeypatch):
    """Verify /market-data/sync-status and /market-data/sync-universe RBAC and response shape."""
    from backend.auth.dependencies import DEMO_USER_ID, create_access_token
    from backend.config import settings
    from backend.middleware.rate_limit import InMemoryRateLimiterMiddleware
    from backend.services import market_data_scheduler as mds

    InMemoryRateLimiterMiddleware.reset()
    token = create_access_token(DEMO_USER_ID)
    headers = {"Authorization": f"Bearer {token}"}

    # Health includes sync_scheduler status
    h_res = client.get("/api/v1/market-data/health")
    assert h_res.status_code == 200
    assert "sync_scheduler" in h_res.json()

    # Sync telemetry endpoint
    s_res = client.get("/api/v1/market-data/sync-status", headers=headers)
    assert s_res.status_code == 200, s_res.text
    s_data = s_res.json()
    assert s_data["interval_seconds"] == settings.market_data_sync_interval_seconds
    assert "target_completed_eod_date" in s_data

    # Mock sync execution so queued background endpoint test stays offline and fast
    called = []
    monkeypatch.setattr(
        mds,
        "run_market_data_sync_cycle",
        lambda *args, **kwargs: called.append(kwargs) or {"status": "COMPLETED", "records_seen": 5},
    )

    # Queued sync endpoint returns immediately when background=true
    q_res = client.post("/api/v1/market-data/sync-prices?force_run=true&priority_only=true&background=true", headers=headers)
    assert q_res.status_code == 200, q_res.text
    assert q_res.json()["status"] == "QUEUED"
    assert len(called) == 1

    # Synchronous sync endpoint returns cycle summary
    sync_res = client.post("/api/v1/market-data/sync-prices?force_run=true&priority_only=true&background=false", headers=headers)
    assert sync_res.status_code == 200, sync_res.text
    assert sync_res.json()["status"] == "COMPLETED"

    # Staging blocks non-admin users on sync-prices
    monkeypatch.setattr(settings, "app_env", "staging")
    f_res = client.post("/api/v1/market-data/sync-prices?force_run=true", headers=headers)
    assert f_res.status_code == 403


