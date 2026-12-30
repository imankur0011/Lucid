"""
Automated Hourly & Post-Close EOD Market-Data Sync Scheduler for Lucid.
Dynamically fetches delayed intraday and finalized End-of-Day OHLCV bars for all
active NSE and BSE equity listings into PostgreSQL `market_prices` (`yfinance_historical`),
updates Nifty 50 / Nifty 500 TRI benchmark caches, and persists `DataIngestionRun` audit telemetry.
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import sys
import time as pytime
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, literal_column
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

try:
    from backend.config import settings
    from backend.database import SessionLocal
    from backend.market_data.historical_data_service import (
        _ensure_yfinance_historical_source,
        fetch_and_cache_benchmark_tri,
    )
    from backend.market_data.quality import validate_price_record
    from backend.models import (
        DataIngestionError,
        DataIngestionRun,
        DataSource,
        Exchange,
        ExistingPortfolioHolding,
        InstrumentListing,
        InvestorPortfolio,
        MarketPrice,
        PortfolioSecurityDecision,
        PortfolioVersion,
    )
    from backend.services.monitoring_scheduler import (
        INDIAN_MARKET_HOLIDAYS_2026,
        is_indian_market_hours,
        release_scheduler_lock,
        try_acquire_scheduler_lock,
    )
except ImportError:
    from config import settings
    from database import SessionLocal
    from market_data.historical_data_service import (
        _ensure_yfinance_historical_source,
        fetch_and_cache_benchmark_tri,
    )
    from market_data.quality import validate_price_record
    from models import (
        DataIngestionError,
        DataIngestionRun,
        DataSource,
        Exchange,
        ExistingPortfolioHolding,
        InstrumentListing,
        InvestorPortfolio,
        MarketPrice,
        PortfolioSecurityDecision,
        PortfolioVersion,
    )
    from services.monitoring_scheduler import (
        INDIAN_MARKET_HOLIDAYS_2026,
        is_indian_market_hours,
        release_scheduler_lock,
        try_acquire_scheduler_lock,
    )

logger = logging.getLogger("lucid.market_data_scheduler")
logger.setLevel(logging.INFO)

IST = timezone(timedelta(hours=5, minutes=30))
PRICE_SYNC_PG_ADVISORY_LOCK_KEY = 847292

BatchFetcherFn = Callable[[List[str], date, date], Dict[str, List[Dict[str, Any]]]]

LAST_MARKET_SYNC_SUMMARY: Dict[str, Any] = {
    "last_run_timestamp": None,
    "last_run_duration_ms": 0.0,
    "status": "NOT_RUN",
    "reason": None,
    "sync_kind": None,
    "target_eod_date": None,
    "tickers_total": 0,
    "tickers_with_data": 0,
    "tickers_no_data": 0,
    "records_seen": 0,
    "records_inserted": 0,
    "records_updated": 0,
    "validation_errors": 0,
    "benchmarks_status": None,
    "ingestion_run_id": None,
    "worker_pid": os.getpid(),
}


def is_nse_trading_day(check_date: date) -> bool:
    """Returns True for Mon-Fri dates not listed in official NSE/BSE exchange holidays."""
    return check_date.weekday() < 5 and check_date.isoformat() not in INDIAN_MARKET_HOLIDAYS_2026


def get_last_completed_nse_trading_day(
    ist_now: Optional[datetime] = None,
    eod_hour: Optional[int] = None,
    eod_minute: Optional[int] = None,
) -> date:
    """
    Returns the most recent NSE/BSE trading day whose official EOD settlement has completed.
    After EOD cutoff (default 15:45 IST) on a trading day, returns today; otherwise walks
    backward past weekends and official exchange holidays.
    """
    now_dt = ist_now or datetime.now(IST)
    cutoff_h = settings.market_data_sync_eod_hour_ist if eod_hour is None else eod_hour
    cutoff_m = settings.market_data_sync_eod_minute_ist if eod_minute is None else eod_minute
    candidate = now_dt.date()

    if is_nse_trading_day(candidate) and now_dt.time() >= time(cutoff_h, cutoff_m):
        return candidate

    for _ in range(30):
        candidate -= timedelta(days=1)
        if is_nse_trading_day(candidate):
            return candidate
    return candidate


def evaluate_sync_need(
    db: Session,
    ist_now: Optional[datetime] = None,
    force_run: bool = False,
) -> Dict[str, Any]:
    """
    Determines whether a market-data sync should run right now and why.
    Combines hourly intraday freshness checks during IST trading hours with
    automatic post-close EOD settlement verification and catch-up coverage checks.
    """
    now_dt = ist_now or datetime.now(IST)
    today_ist = now_dt.date()
    target_eod = get_last_completed_nse_trading_day(now_dt)
    in_market_hours = is_nse_trading_day(today_ist) and is_indian_market_hours(now_dt)
    after_eod_cutoff = now_dt.time() >= time(
        settings.market_data_sync_eod_hour_ist,
        settings.market_data_sync_eod_minute_ist,
    )

    yf_source = _ensure_yfinance_historical_source(db)
    active_count = (
        db.query(func.count(InstrumentListing.listing_id))
        .filter(InstrumentListing.trading_status == "active")
        .scalar()
        or 0
    )
    coverage_threshold = max(1, int(active_count * 0.5))

    eod_covered_count = (
        db.query(func.count(func.distinct(MarketPrice.listing_id)))
        .filter(
            MarketPrice.data_source_id == yf_source.data_source_id,
            MarketPrice.price_date >= target_eod,
        )
        .scalar()
        or 0
    )
    today_covered_count = (
        db.query(func.count(func.distinct(MarketPrice.listing_id)))
        .filter(
            MarketPrice.data_source_id == yf_source.data_source_id,
            MarketPrice.price_date >= today_ist,
        )
        .scalar()
        or 0
    )

    latest_sync_run = (
        db.query(DataIngestionRun)
        .filter(
            DataIngestionRun.data_source_id == yf_source.data_source_id,
            DataIngestionRun.data_type == "market_prices",
            DataIngestionRun.run_status.in_(["succeeded", "partial"]),
        )
        .order_by(DataIngestionRun.finished_at.desc().nullslast(), DataIngestionRun.started_at.desc())
        .first()
    )

    last_finished_at = None
    last_meta: Dict[str, Any] = {}
    if latest_sync_run:
        last_finished_at = latest_sync_run.finished_at or latest_sync_run.started_at
        if isinstance(latest_sync_run.metadata_, dict):
            last_meta = latest_sync_run.metadata_

    eod_settled_in_log = (
        last_meta.get("sync_kind") == "POST_CLOSE_EOD"
        and last_meta.get("target_eod_date") == target_eod.isoformat()
        and not last_meta.get("priority_only", False)
    )
    eod_needs_sync = (eod_covered_count < coverage_threshold) or (not eod_settled_in_log)

    if force_run:
        sync_kind = "POST_CLOSE_EOD" if (not in_market_hours and (after_eod_cutoff or not is_nse_trading_day(today_ist))) else "HOURLY_INTRADAY"
        return {
            "should_run": True,
            "reason": "FORCED",
            "sync_kind": sync_kind,
            "target_eod_date": target_eod,
            "in_market_hours": in_market_hours,
            "active_listings": active_count,
            "eod_covered_listings": eod_covered_count,
            "today_covered_listings": today_covered_count,
        }

    if eod_needs_sync:
        reason = "POST_CLOSE_EOD_DUE" if (today_ist == target_eod and after_eod_cutoff) else "CATCHUP_EOD_DUE"
        return {
            "should_run": True,
            "reason": reason,
            "sync_kind": "POST_CLOSE_EOD",
            "target_eod_date": target_eod,
            "in_market_hours": in_market_hours,
            "active_listings": active_count,
            "eod_covered_listings": eod_covered_count,
            "today_covered_listings": today_covered_count,
        }

    if in_market_hours:
        min_gap = max(60, settings.market_data_sync_interval_seconds - 60)
        elapsed_since_last = None
        if last_finished_at is not None:
            ref_utc = datetime.now(timezone.utc)
            lf = last_finished_at if last_finished_at.tzinfo else last_finished_at.replace(tzinfo=timezone.utc)
            elapsed_since_last = (ref_utc - lf).total_seconds()
        if (
            today_covered_count < coverage_threshold
            or elapsed_since_last is None
            or elapsed_since_last >= min_gap
        ):
            return {
                "should_run": True,
                "reason": "HOURLY_INTRADAY_SYNC",
                "sync_kind": "HOURLY_INTRADAY",
                "target_eod_date": target_eod,
                "in_market_hours": True,
                "active_listings": active_count,
                "eod_covered_listings": eod_covered_count,
                "today_covered_listings": today_covered_count,
            }

    return {
        "should_run": False,
        "reason": "SKIPPED_UP_TO_DATE",
        "sync_kind": None,
        "target_eod_date": target_eod,
        "in_market_hours": in_market_hours,
        "active_listings": active_count,
        "eod_covered_listings": eod_covered_count,
        "today_covered_listings": today_covered_count,
    }


def collect_active_listings_for_sync(
    db: Session,
    priority_only: bool = False,
    include_inactive_historical: bool = False,
) -> List[Dict[str, Any]]:
    """
    Collects NSE and BSE listings (active by default, or also suspended/delisted
    when `include_inactive_historical=True` for survivorship-bias-free history)
    and maps each listing to its Yahoo Finance ticker.
    """
    query = (
        db.query(
            InstrumentListing.listing_id,
            InstrumentListing.symbol,
            InstrumentListing.security_id,
            Exchange.exchange_code,
        )
        .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
        .filter(Exchange.exchange_code.in_(["NSE", "BSE"]))
    )
    if not include_inactive_historical:
        query = query.filter(InstrumentListing.trading_status == "active")
    rows = query.all()

    nse_by_sec_id: Dict[uuid.UUID, str] = {}
    for _lid, sym, sec_id, exch in rows:
        if exch == "NSE" and sec_id is not None and not str(sym).isdigit():
            nse_by_sec_id[sec_id] = str(sym).strip().upper()

    priority_listing_ids: set[uuid.UUID] = set()
    try:
        dec_rows = (
            db.query(PortfolioSecurityDecision.listing_id)
            .join(PortfolioVersion, PortfolioSecurityDecision.portfolio_version_id == PortfolioVersion.portfolio_version_id)
            .join(InvestorPortfolio, PortfolioVersion.portfolio_id == InvestorPortfolio.portfolio_id)
            .filter(
                InvestorPortfolio.portfolio_status == "active",
                PortfolioSecurityDecision.decision_status == "selected",
                PortfolioSecurityDecision.listing_id.isnot(None),
            )
            .distinct()
            .all()
        )
        priority_listing_ids.update(r[0] for r in dec_rows if r[0] is not None)

        hold_rows = (
            db.query(ExistingPortfolioHolding.listing_id)
            .filter(ExistingPortfolioHolding.listing_id.isnot(None))
            .distinct()
            .all()
        )
        priority_listing_ids.update(r[0] for r in hold_rows if r[0] is not None)
    except Exception as exc:
        logger.debug(f"Non-fatal priority lookup skipped: {exc}")

    items: List[Dict[str, Any]] = []
    for lid, raw_sym, sec_id, exch in rows:
        sym = str(raw_sym).strip().upper()
        if not sym:
            continue
        if exch == "BSE":
            base_sym = nse_by_sec_id.get(sec_id, sym) if sym.isdigit() else sym
            yf_ticker = f"{base_sym}.BO"
        else:
            yf_ticker = f"{sym}.NS"

        is_priority = lid in priority_listing_ids
        if priority_only and not is_priority:
            continue

        items.append({
            "listing_id": lid,
            "symbol": sym,
            "exchange": exch,
            "yf_ticker": yf_ticker,
            "is_priority": is_priority,
        })

    items.sort(key=lambda x: (0 if x["is_priority"] else 1, 0 if x["exchange"] == "NSE" else 1, x["symbol"]))
    return items


def _to_clean_float(val: Any) -> Optional[float]:
    """Convert a scalar or pandas Series element to a finite float, returning None if missing or non-finite."""
    if val is None:
        return None
    if hasattr(val, "iloc"):
        if len(val) == 0:
            return None
        val = val.iloc[-1]
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return f


def _extract_bars_from_frame(yf_ticker: str, frame: Any) -> List[Dict[str, Any]]:
    """Extract normalized daily OHLCV dicts from a yfinance DataFrame, enforcing OHLC check invariants after rounding."""
    if frame is None or getattr(frame, "empty", True):
        return []
    if "Close" not in frame.columns:
        return []

    bars: List[Dict[str, Any]] = []
    has_open = "Open" in frame.columns
    has_high = "High" in frame.columns
    has_low = "Low" in frame.columns
    has_adj = "Adj Close" in frame.columns
    has_vol = "Volume" in frame.columns

    for ts_idx, row in frame.iterrows():
        close_v = _to_clean_float(row["Close"])
        if close_v is None or close_v <= 0:
            continue

        obs_dt = ts_idx.date() if hasattr(ts_idx, "date") else ts_idx
        if not isinstance(obs_dt, date):
            continue

        open_raw = _to_clean_float(row["Open"]) if has_open else None
        high_raw = _to_clean_float(row["High"]) if has_high else None
        low_raw = _to_clean_float(row["Low"]) if has_low else None
        adj_raw = _to_clean_float(row["Adj Close"]) if has_adj else None
        vol_raw = _to_clean_float(row["Volume"]) if has_vol else None

        open_v = round(open_raw if open_raw and open_raw > 0 else close_v, 6)
        close_v_r = round(close_v, 6)
        high_v = round(high_raw if high_raw and high_raw > 0 else max(open_v, close_v_r), 6)
        low_v = round(low_raw if low_raw and low_raw > 0 else min(open_v, close_v_r), 6)
        adj_v = round(adj_raw if adj_raw and adj_raw > 0 else close_v_r, 6)
        vol_v = max(0, int(vol_raw)) if vol_raw is not None and vol_raw >= 0 else 0

        # Strictly satisfy PostgreSQL market_prices OHLC check invariants after rounding
        low_v = min(low_v, open_v, close_v_r, high_v)
        high_v = max(high_v, open_v, close_v_r, low_v)

        bars.append({
            "symbol": yf_ticker,
            "price_date": obs_dt,
            "open": open_v,
            "high": high_v,
            "low": low_v,
            "close": close_v_r,
            "adj_close": adj_v,
            "volume": vol_v,
        })
    return bars


def _download_yahoo_batch(
    yf_tickers: List[str],
    start_date: date,
    end_date: date,
) -> Dict[str, List[Dict[str, Any]]]:
    """Downloads OHLCV daily bars for a batch of Yahoo Finance tickers."""
    if not yf_tickers:
        return {}

    import yfinance as yf

    df = yf.download(
        tickers=yf_tickers,
        start=start_date.isoformat(),
        end=(end_date + timedelta(days=1)).isoformat(),
        interval="1d",
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )
    if df is None or df.empty:
        return {}

    out: Dict[str, List[Dict[str, Any]]] = {}
    if getattr(df.columns, "nlevels", 1) == 1:
        ticker = yf_tickers[0]
        bars = _extract_bars_from_frame(ticker, df)
        if bars:
            out[ticker] = bars
        return out

    level0 = set(df.columns.get_level_values(0))
    for ticker in yf_tickers:
        if ticker not in level0:
            continue
        try:
            sub = df[ticker]
        except Exception:
            continue
        bars = _extract_bars_from_frame(ticker, sub)
        if bars:
            out[ticker] = bars
    return out


def _refresh_benchmark_tri_safe(db: Session, end_date: date) -> str:
    """Refresh trailing 14-day Nifty 50/500 TRI series without failing the main stock price sync on errors."""
    try:
        res = fetch_and_cache_benchmark_tri(
            db,
            start_date=end_date - timedelta(days=14),
            end_date=end_date,
            allow_live_fetch=True,
        )
        meta = res.get("metadata", {})
        n50 = meta.get("NIFTY_50_TRI", {}).get("last_date")
        n500 = meta.get("NIFTY_500_TRI", {}).get("last_date")
        return f"OK (N50={n50}, N500={n500})"
    except Exception as exc:
        logger.warning(f"Non-fatal Nifty TRI refresh error: {exc}")
        return f"WARN ({exc})"


def run_market_data_sync_cycle(
    db: Session,
    force_run: bool = False,
    priority_only: bool = False,
    batch_fetcher: Optional[BatchFetcherFn] = None,
    refresh_benchmarks: bool = True,
    chunk_size: Optional[int] = None,
    lookback_days: Optional[int] = None,
    ist_now: Optional[datetime] = None,
    include_inactive_historical: bool = False,
) -> Dict[str, Any]:
    """
    Synchronizes recent daily OHLCV prices for all active NSE & BSE listings into PostgreSQL
    `market_prices` (`yfinance_historical`), enforces data-quality checks, tracks insert/update
    counts via `DataIngestionRun`, and refreshes benchmark TRI series on EOD/forced runs.
    """
    start_t = pytime.perf_counter()
    now_ist = ist_now or datetime.now(IST)
    today_ist = now_ist.date()
    max_bar_date = min(today_ist, date.today())

    decision = evaluate_sync_need(db, ist_now=now_ist, force_run=force_run)
    if not decision["should_run"]:
        elapsed_ms = round((pytime.perf_counter() - start_t) * 1000, 2)
        skipped_summary = {
            "last_run_timestamp": now_ist.isoformat(),
            "last_run_duration_ms": elapsed_ms,
            "status": "SKIPPED_UP_TO_DATE",
            "reason": decision["reason"],
            "sync_kind": None,
            "target_eod_date": decision["target_eod_date"].isoformat(),
            "tickers_total": decision["active_listings"],
            "tickers_with_data": decision["eod_covered_listings"],
            "tickers_no_data": 0,
            "records_seen": 0,
            "records_inserted": 0,
            "records_updated": 0,
            "validation_errors": 0,
            "benchmarks_status": "SKIPPED",
            "ingestion_run_id": None,
            "worker_pid": os.getpid(),
        }
        LAST_MARKET_SYNC_SUMMARY.update(skipped_summary)
        return skipped_summary

    lock_acquired = try_acquire_scheduler_lock(db, lock_key=PRICE_SYNC_PG_ADVISORY_LOCK_KEY)
    if not lock_acquired:
        elapsed_ms = round((pytime.perf_counter() - start_t) * 1000, 2)
        lock_summary = {
            "last_run_timestamp": now_ist.isoformat(),
            "last_run_duration_ms": elapsed_ms,
            "status": "SKIPPED_LOCK_HELD",
            "reason": "LOCK_HELD",
            "sync_kind": decision["sync_kind"],
            "target_eod_date": decision["target_eod_date"].isoformat(),
            "tickers_total": 0,
            "tickers_with_data": 0,
            "tickers_no_data": 0,
            "records_seen": 0,
            "records_inserted": 0,
            "records_updated": 0,
            "validation_errors": 0,
            "benchmarks_status": "SKIPPED",
            "ingestion_run_id": None,
            "worker_pid": os.getpid(),
        }
        LAST_MARKET_SYNC_SUMMARY.update(lock_summary)
        return lock_summary

    yf_source = _ensure_yfinance_historical_source(db)
    start_dt = max_bar_date - timedelta(
        days=settings.market_data_sync_lookback_days if lookback_days is None else lookback_days
    )
    eff_chunk_size = max(1, settings.market_data_sync_chunk_size if chunk_size is None else chunk_size)
    fetcher: BatchFetcherFn = batch_fetcher or _download_yahoo_batch

    run = DataIngestionRun(
        ingestion_run_id=uuid.uuid4(),
        data_source_id=yf_source.data_source_id,
        data_type="market_prices",
        run_status="running",
        started_at=datetime.now(timezone.utc),
        records_seen=0,
        records_inserted=0,
        records_updated=0,
        metadata_={
            "sync_kind": decision["sync_kind"],
            "trigger_reason": decision["reason"],
            "target_eod_date": decision["target_eod_date"].isoformat(),
            "priority_only": priority_only,
            "start_date": start_dt.isoformat(),
            "end_date": max_bar_date.isoformat(),
        },
    )
    db.add(run)
    db.commit()

    listings = collect_active_listings_for_sync(
        db,
        priority_only=priority_only,
        include_inactive_historical=include_inactive_historical,
    )
    ticker_to_items: Dict[str, List[Dict[str, Any]]] = {}
    for item in listings:
        ticker_to_items.setdefault(item["yf_ticker"], []).append(item)

    ordered_tickers: List[str] = list(ticker_to_items.keys())
    total_seen = 0
    total_inserted = 0
    total_updated = 0
    total_errors = 0
    tickers_with_data = 0
    tickers_no_data = 0
    chunk_failures = 0

    try:
        for offset in range(0, len(ordered_tickers), eff_chunk_size):
            chunk = ordered_tickers[offset : offset + eff_chunk_size]
            try:
                batch_data = fetcher(chunk, start_dt, max_bar_date) or {}
            except Exception as chunk_exc:
                chunk_failures += 1
                logger.warning(f"Chunk {offset // eff_chunk_size + 1} download failed: {chunk_exc}")
                db.add(
                    DataIngestionError(
                        ingestion_error_id=uuid.uuid4(),
                        ingestion_run_id=run.ingestion_run_id,
                        error_code="BATCH_FETCH_FAILED",
                        error_message=str(chunk_exc),
                        record_reference=f"chunk:{offset}:{len(chunk)}",
                        is_retryable=True,
                        error_details={"tickers": chunk[:10]},
                    )
                )
                db.commit()
                continue

            dedup_upsert_rows: Dict[Tuple[uuid.UUID, date], Dict[str, Any]] = {}
            now_utc = datetime.now(timezone.utc)

            for yf_ticker in chunk:
                bars = batch_data.get(yf_ticker) or []
                if not bars:
                    tickers_no_data += 1
                    continue
                valid_bars_for_ticker = 0
                for raw in bars:
                    obs_dt = raw.get("price_date")
                    if not isinstance(obs_dt, date) or obs_dt < start_dt or obs_dt > max_bar_date:
                        continue
                    if not is_nse_trading_day(obs_dt):
                        continue

                    total_seen += 1
                    is_valid, err_msg = validate_price_record(raw)
                    if not is_valid:
                        total_errors += 1
                        db.add(
                            DataIngestionError(
                                ingestion_error_id=uuid.uuid4(),
                                ingestion_run_id=run.ingestion_run_id,
                                error_code="DATA_QUALITY_VIOLATION",
                                error_message=err_msg or "Validation failed",
                                record_reference=f"{yf_ticker}:{obs_dt.isoformat()}",
                                is_retryable=False,
                                error_details={
                                    "symbol": yf_ticker,
                                    "price_date": obs_dt.isoformat(),
                                    "close": raw.get("close"),
                                },
                            )
                        )
                        continue

                    valid_bars_for_ticker += 1
                    for listing_meta in ticker_to_items[yf_ticker]:
                        lid = listing_meta["listing_id"]
                        dedup_upsert_rows[(lid, obs_dt)] = {
                            "market_price_id": uuid.uuid4(),
                            "listing_id": lid,
                            "data_source_id": yf_source.data_source_id,
                            "ingestion_run_id": run.ingestion_run_id,
                            "price_date": obs_dt,
                            "open_price": raw["open"],
                            "high_price": raw["high"],
                            "low_price": raw["low"],
                            "close_price": raw["close"],
                            "adjusted_close_price": raw.get("adj_close", raw["close"]),
                            "volume": raw.get("volume", 0),
                            "currency_code": "INR",
                            "provider_timestamp": now_utc,
                            "retrieved_at": now_utc,
                        }
                if valid_bars_for_ticker > 0:
                    tickers_with_data += 1
                else:
                    tickers_no_data += 1

            if dedup_upsert_rows:
                stmt = pg_insert(MarketPrice).values(list(dedup_upsert_rows.values()))
                upsert_stmt = stmt.on_conflict_do_update(
                    constraint="uq_market_price_listing_date_source",
                    set_={
                        "open_price": stmt.excluded.open_price,
                        "high_price": stmt.excluded.high_price,
                        "low_price": stmt.excluded.low_price,
                        "close_price": stmt.excluded.close_price,
                        "adjusted_close_price": stmt.excluded.adjusted_close_price,
                        "volume": stmt.excluded.volume,
                        "ingestion_run_id": stmt.excluded.ingestion_run_id,
                        "provider_timestamp": stmt.excluded.provider_timestamp,
                        "retrieved_at": stmt.excluded.retrieved_at,
                    },
                ).returning(literal_column("(xmax = 0) AS inserted"))
                outcome_rows = db.execute(upsert_stmt).fetchall()
                chunk_ins = sum(1 for r in outcome_rows if bool(r[0]))
                chunk_upd = len(outcome_rows) - chunk_ins
                total_inserted += chunk_ins
                total_updated += chunk_upd

            run.records_seen = total_seen
            run.records_inserted = total_inserted
            run.records_updated = total_updated
            db.commit()

        bench_status = "SKIPPED"
        if refresh_benchmarks and (decision["sync_kind"] == "POST_CLOSE_EOD" or force_run):
            bench_status = _refresh_benchmark_tri_safe(db, max_bar_date)

        finished_utc = datetime.now(timezone.utc)
        if finished_utc < run.started_at:
            finished_utc = run.started_at

        if (total_inserted + total_updated) == 0 and ordered_tickers:
            final_status = "failed"
            run.error_code = "NO_PRICES_INGESTED"
            run.error_summary = "Zero valid price records were upserted across active listings."
        elif chunk_failures > 0 or total_errors > 0:
            final_status = "partial"
            run.error_summary = f"chunk_failures={chunk_failures}, validation_errors={total_errors}"
        else:
            final_status = "succeeded"

        run.run_status = final_status
        run.finished_at = finished_utc
        run.records_seen = total_seen
        run.records_inserted = total_inserted
        run.records_updated = total_updated
        run.metadata_ = {
            **run.metadata_,
            "tickers_total": len(ordered_tickers),
            "listings_total": len(listings),
            "tickers_with_data": tickers_with_data,
            "tickers_no_data": tickers_no_data,
            "validation_errors": total_errors,
            "chunk_failures": chunk_failures,
            "benchmarks_status": bench_status,
        }
        db.commit()

        elapsed_ms = round((pytime.perf_counter() - start_t) * 1000, 2)
        summary = {
            "last_run_timestamp": now_ist.isoformat(),
            "last_run_duration_ms": elapsed_ms,
            "status": "COMPLETED" if final_status in ("succeeded", "partial") else "FAILED",
            "run_status": final_status,
            "reason": decision["reason"],
            "sync_kind": decision["sync_kind"],
            "target_eod_date": decision["target_eod_date"].isoformat(),
            "tickers_total": len(ordered_tickers),
            "tickers_with_data": tickers_with_data,
            "tickers_no_data": tickers_no_data,
            "records_seen": total_seen,
            "records_inserted": total_inserted,
            "records_updated": total_updated,
            "validation_errors": total_errors,
            "benchmarks_status": bench_status,
            "ingestion_run_id": str(run.ingestion_run_id),
            "worker_pid": os.getpid(),
        }
        LAST_MARKET_SYNC_SUMMARY.update(summary)
        return summary

    except Exception as exc:
        db.rollback()
        try:
            finished_utc = max(datetime.now(timezone.utc), run.started_at)
            run.run_status = "failed"
            run.error_code = "SYNC_CYCLE_EXCEPTION"
            run.error_summary = str(exc)
            run.finished_at = finished_utc
            db.add(run)
            db.commit()
        except Exception:
            db.rollback()
        logger.error(f"Market-data sync cycle failed: {exc}", exc_info=True)
        elapsed_ms = round((pytime.perf_counter() - start_t) * 1000, 2)
        err_summary = {
            **LAST_MARKET_SYNC_SUMMARY,
            "last_run_timestamp": now_ist.isoformat(),
            "last_run_duration_ms": elapsed_ms,
            "status": "FAILED",
            "reason": str(exc),
            "ingestion_run_id": str(run.ingestion_run_id),
            "worker_pid": os.getpid(),
        }
        LAST_MARKET_SYNC_SUMMARY.update(err_summary)
        return err_summary
    finally:
        if lock_acquired:
            release_scheduler_lock(db, lock_key=PRICE_SYNC_PG_ADVISORY_LOCK_KEY)


def get_market_data_scheduler_status(db: Optional[Session] = None) -> Dict[str, Any]:
    """Returns real-time status, schedule configuration, and latest ingestion run metrics."""
    ist_now = datetime.now(IST)
    target_eod = get_last_completed_nse_trading_day(ist_now)
    latest_run_info: Optional[Dict[str, Any]] = None

    own_session = db is None
    session = db or SessionLocal()
    try:
        yf_source = session.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
        if yf_source:
            last_run = (
                session.query(DataIngestionRun)
                .filter(
                    DataIngestionRun.data_source_id == yf_source.data_source_id,
                    DataIngestionRun.data_type == "market_prices",
                )
                .order_by(DataIngestionRun.started_at.desc())
                .first()
            )
            if last_run:
                latest_run_info = {
                    "ingestion_run_id": str(last_run.ingestion_run_id),
                    "run_status": last_run.run_status,
                    "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
                    "finished_at": last_run.finished_at.isoformat() if last_run.finished_at else None,
                    "records_seen": last_run.records_seen,
                    "records_inserted": last_run.records_inserted,
                    "records_updated": last_run.records_updated,
                    "metadata": last_run.metadata_,
                }
        latest_price_date = session.query(func.max(MarketPrice.price_date)).scalar()
    except Exception:
        latest_price_date = None
    finally:
        if own_session:
            session.close()

    return {
        "scheduler_enabled": settings.market_data_sync_enabled,
        "cadence": "Hourly during NSE/BSE trading hours (09:15-15:30 IST) + automatic post-close EOD settlement (>=15:45 IST) & catch-up",
        "interval_seconds": settings.market_data_sync_interval_seconds,
        "eod_cutoff_ist": f"{settings.market_data_sync_eod_hour_ist:02d}:{settings.market_data_sync_eod_minute_ist:02d} IST",
        "current_ist_time": ist_now.isoformat(),
        "is_trading_day_today": is_nse_trading_day(ist_now.date()),
        "is_market_hours_now": is_indian_market_hours(ist_now),
        "target_completed_eod_date": target_eod.isoformat(),
        "latest_db_price_date": latest_price_date.isoformat() if latest_price_date else None,
        "distributed_lock_key": PRICE_SYNC_PG_ADVISORY_LOCK_KEY,
        "last_cycle": LAST_MARKET_SYNC_SUMMARY,
        "latest_persisted_run": latest_run_info,
    }


def _get_max_benchmark_date(db: Session, index_code: str, index_type: str) -> Optional[date]:
    """Return the latest stored `index_date` for a benchmark index series, or None if empty."""
    from backend.models import BenchmarkIndexObservation
    return (
        db.query(func.max(BenchmarkIndexObservation.index_date))
        .filter(
            BenchmarkIndexObservation.index_code == index_code,
            BenchmarkIndexObservation.index_type == index_type,
        )
        .scalar()
    )


def _sync_all_benchmarks_and_regime(
    db: Session,
    target_eod: date,
    max_bar_date: date,
    force: bool = False,
) -> Dict[str, Any]:
    """Refresh stale TRI/PRI benchmark indices and macro regime series (^INDIAVIX, ^NSEI)."""
    from backend.market_data.historical_data_service import (
        BENCHMARK_INDEX_MAPPING,
        STYLE_BENCHMARK_MAPPING,
        _fetch_niftyindices_tri_series,
        _upsert_benchmark_series_rows,
    )
    from backend.market_data.historical_regime_service import (
        NIFTY_REGIME_BENCHMARK_CODE,
        sync_historical_regime_series,
    )
    from backend.models import EconomicIndicator, EconomicObservation

    results: Dict[str, Any] = {"tri": {}, "style_pri": {}, "regime": None}
    win_start = max_bar_date - timedelta(days=14)

    # 1. Official Total Returns Indices (Nifty 50, Nifty 500, Midcap 150, Smallcap 250)
    for idx_code, meta in BENCHMARK_INDEX_MAPPING.items():
        latest = _get_max_benchmark_date(db, idx_code, "TOTAL_RETURNS_INDEX")
        if not force and latest is not None and latest >= target_eod:
            results["tri"][idx_code] = {"status": "up_to_date", "latest_date": latest.isoformat()}
            continue
        try:
            raw_rows = _fetch_niftyindices_tri_series(idx_code, win_start, max_bar_date) or []
            parsed = [
                (r["index_date"], float(r["tri_value"]))
                for r in raw_rows
                if r.get("index_date") is not None and r.get("tri_value") is not None
            ]
            written = _upsert_benchmark_series_rows(
                db,
                index_code=idx_code,
                index_type="TOTAL_RETURNS_INDEX",
                source_name=meta["source_name"],
                rows=parsed,
            )
            new_latest = _get_max_benchmark_date(db, idx_code, "TOTAL_RETURNS_INDEX")
            results["tri"][idx_code] = {
                "status": "synced" if written else "no_new_rows",
                "rows_upserted": written,
                "latest_date": new_latest.isoformat() if new_latest else None,
            }
        except Exception as exc:
            db.rollback()
            results["tri"][idx_code] = {"status": "error", "error": str(exc)[:160]}

    # 2. Style Price Indices (Yahoo fallback used by style-matched backtests)
    for style_key, meta in STYLE_BENCHMARK_MAPPING.items():
        pri_code = meta["pri_code"]
        latest = _get_max_benchmark_date(db, pri_code, "PRICE_INDEX")
        if not force and latest is not None and latest >= target_eod:
            results["style_pri"][pri_code] = {"status": "up_to_date", "latest_date": latest.isoformat()}
            continue
        try:
            batch = _download_yahoo_batch([meta["yf_symbol"]], win_start, max_bar_date)
            bars = batch.get(meta["yf_symbol"]) or []
            rows = [(b["price_date"], float(b["close"])) for b in bars if b.get("close")]
            written = _upsert_benchmark_series_rows(
                db,
                index_code=pri_code,
                index_type="PRICE_INDEX",
                source_name=f"Yahoo Finance ({meta['yf_symbol']}) — {meta['pri_label']}",
                rows=rows,
            )
            new_latest = _get_max_benchmark_date(db, pri_code, "PRICE_INDEX")
            results["style_pri"][pri_code] = {
                "status": "synced" if written else "no_new_rows",
                "rows_upserted": written,
                "latest_date": new_latest.isoformat() if new_latest else None,
            }
        except Exception as exc:
            db.rollback()
            results["style_pri"][pri_code] = {"status": "error", "error": str(exc)[:160]}

    # 3. Macro Regime Series (^INDIAVIX and ^NSEI NIFTY_50_PRI)
    vix_latest = (
        db.query(func.max(EconomicObservation.observation_date))
        .join(EconomicIndicator, EconomicIndicator.economic_indicator_id == EconomicObservation.economic_indicator_id)
        .filter(EconomicIndicator.indicator_code == "INDIA_VIX")
        .scalar()
    )
    nsei_latest = _get_max_benchmark_date(db, NIFTY_REGIME_BENCHMARK_CODE, "PRICE_INDEX")
    if force or vix_latest is None or vix_latest < target_eod or nsei_latest is None or nsei_latest < target_eod:
        try:
            regime_res = sync_historical_regime_series(
                db,
                start_date=max_bar_date - timedelta(days=40),
                end_date=max_bar_date,
            )
            results["regime"] = {"status": "synced", **regime_res}
        except Exception as exc:
            db.rollback()
            results["regime"] = {"status": "error", "error": str(exc)[:160]}
    else:
        results["regime"] = {
            "status": "up_to_date",
            "vix_latest": vix_latest.isoformat(),
            "nsei_latest": nsei_latest.isoformat(),
        }
    return results


def _sync_exchange_universe_if_due(
    db: Session,
    max_bar_date: date,
    force: bool = False,
) -> Dict[str, Any]:
    """Refresh NSE and BSE security masters once per day (without synthetic prices) to catch IPOs/delistings."""
    from backend.market_data.exchange_universe_sync import (
        sync_bse_equity_master,
        sync_nse_equity_master,
    )

    yf_source = _ensure_yfinance_historical_source(db)
    already_ran = (
        db.query(DataIngestionRun)
        .filter(
            DataIngestionRun.data_type == "universe_master",
            DataIngestionRun.run_status.in_(["succeeded", "partial"]),
            func.date(DataIngestionRun.started_at) >= max_bar_date,
        )
        .first()
    )
    if not force and already_ran is not None:
        return {"status": "skipped_up_to_date", "last_run_id": str(already_ran.ingestion_run_id)}

    run = DataIngestionRun(
        ingestion_run_id=uuid.uuid4(),
        data_source_id=yf_source.data_source_id,
        data_type="universe_master",
        run_status="running",
        started_at=datetime.now(timezone.utc),
        records_seen=0,
        records_inserted=0,
        records_updated=0,
        metadata_={"sync_kind": "UNIVERSE_DAILY", "target_date": max_bar_date.isoformat()},
    )
    db.add(run)
    db.commit()

    try:
        nse_res = sync_nse_equity_master(db, populate_prices=False)
        bse_res = sync_bse_equity_master(db)
        inserted = int(nse_res.get("listings_added", 0) or 0) + int(bse_res.get("listings_added", 0) or 0)
        run.run_status = "succeeded"
        run.records_inserted = inserted
        run.finished_at = max(datetime.now(timezone.utc), run.started_at)
        run.metadata_ = {
            **run.metadata_,
            "nse_status": nse_res.get("status"),
            "bse_source_mode": bse_res.get("source_mode"),
            "nse_listings_added": nse_res.get("listings_added", 0),
            "bse_listings_added": bse_res.get("listings_added", 0),
        }
        db.commit()
        return {"status": "synced", "nse": nse_res.get("status"), "bse_mode": bse_res.get("source_mode"), "listings_added": inserted}
    except Exception as exc:
        db.rollback()
        try:
            run.run_status = "failed"
            run.error_summary = str(exc)[:300]
            run.finished_at = max(datetime.now(timezone.utc), run.started_at)
            db.add(run)
            db.commit()
        except Exception:
            db.rollback()
        return {"status": "error", "error": str(exc)[:180]}


def _env_flag_enabled(env_name: str, default_when_not_pytest: bool = True) -> bool:
    """Read an optional `LUCID_AUTO_SYNC_*` env flag, defaulting to enabled outside pytest."""
    raw = os.getenv(env_name)
    if raw is not None:
        return raw.strip() == "1"
    return default_when_not_pytest and not bool(os.getenv("PYTEST_CURRENT_TEST"))


def run_full_startup_data_sync(
    db: Session,
    force_all: bool = False,
) -> Dict[str, Any]:
    """
    Run Lucid's complete live data refresh in safe, independent stages:
    prices -> TRI/PRI benchmarks & macro regime -> stale/missing fundamentals -> balanced RSS news -> daily universe master.
    """
    ist_now = datetime.now(IST)
    target_eod = get_last_completed_nse_trading_day(ist_now)
    max_bar_date = min(ist_now.date(), date.today())

    summary = run_market_data_sync_cycle(db, force_run=force_all)
    sub_syncs: Dict[str, Any] = {}

    if _env_flag_enabled("LUCID_AUTO_SYNC_BENCHMARKS"):
        try:
            sub_syncs["benchmarks_and_regime"] = _sync_all_benchmarks_and_regime(
                db, target_eod=target_eod, max_bar_date=max_bar_date, force=force_all
            )
        except Exception as b_exc:
            db.rollback()
            sub_syncs["benchmarks_and_regime"] = {"status": "error", "error": str(b_exc)[:160]}

    if _env_flag_enabled("LUCID_AUTO_SYNC_FUNDAMENTALS") and (
        summary.get("run_status") == "succeeded"
        or summary.get("status") in ("COMPLETED", "SKIPPED_UP_TO_DATE")
    ):
        try:
            try:
                from backend.market_data.exchange_universe_sync import sync_company_fundamentals
            except ImportError:
                from market_data.exchange_universe_sync import sync_company_fundamentals
            sub_syncs["fundamentals"] = sync_company_fundamentals(db, max_symbols=50)
            summary["fundamentals_sync"] = sub_syncs["fundamentals"]
        except Exception as f_exc:
            db.rollback()
            sub_syncs["fundamentals"] = {"status": "skipped_error", "error": str(f_exc)[:160]}
            summary["fundamentals_sync"] = sub_syncs["fundamentals"]

    if _env_flag_enabled("LUCID_AUTO_SYNC_NEWS"):
        try:
            try:
                from backend.services.news_risk_monitor import scan_corporate_news_risks
            except ImportError:
                from services.news_risk_monitor import scan_corporate_news_risks
            news_res = scan_corporate_news_risks(db, scan_live_rss=True)
            sub_syncs["news_rss"] = {
                "status": "synced",
                "feeds_online": f"{news_res.get('live_rss_online_feeds', 0)}/{news_res.get('live_rss_total_feeds', 0)}",
                "articles_scanned": news_res.get("live_articles_scanned", 0),
                "ingested": news_res.get("live_rss_ingested_count", 0),
                "alerts": news_res.get("alerts_count", 0),
            }
            if _env_flag_enabled("LUCID_PER_STOCK_GOOGLE_NEWS"):
                try:
                    try:
                        from backend.services.news_risk_monitor import fetch_and_ingest_stock_news_google_rss
                        from backend.models import InstrumentListing, PortfolioSecurityDecision, PortfolioVersion
                    except ImportError:
                        from services.news_risk_monitor import fetch_and_ingest_stock_news_google_rss
                        from models import InstrumentListing, PortfolioSecurityDecision, PortfolioVersion
                    # Refresh targeted Google News RSS for recently selected portfolio stocks (cached 6h per stock).
                    held_rows = (
                        db.query(InstrumentListing.symbol)
                        .join(PortfolioSecurityDecision, PortfolioSecurityDecision.listing_id == InstrumentListing.listing_id)
                        .join(PortfolioVersion, PortfolioVersion.portfolio_version_id == PortfolioSecurityDecision.portfolio_version_id)
                        .filter(PortfolioSecurityDecision.decision_status == "selected")
                        .order_by(PortfolioVersion.created_at.desc())
                        .limit(60)
                        .all()
                    )
                    held_syms = list(dict.fromkeys(str(r[0]).upper() for r in held_rows if r and r[0]))[:20]
                    if held_syms:
                        sub_syncs["news_per_stock_google_rss"] = fetch_and_ingest_stock_news_google_rss(
                            db,
                            symbols=held_syms,
                            max_per_stock=8,
                            cache_ttl_hours=6,
                        )
                except Exception as g_exc:
                    db.rollback()
                    sub_syncs["news_per_stock_google_rss"] = {"status": "error", "error": str(g_exc)[:160]}
        except Exception as n_exc:
            db.rollback()
            sub_syncs["news_rss"] = {"status": "error", "error": str(n_exc)[:160]}

    if _env_flag_enabled("LUCID_AUTO_SYNC_UNIVERSE"):
        try:
            sub_syncs["universe_master"] = _sync_exchange_universe_if_due(
                db, max_bar_date=max_bar_date, force=force_all
            )
        except Exception as u_exc:
            db.rollback()
            sub_syncs["universe_master"] = {"status": "error", "error": str(u_exc)[:160]}

    summary["sub_syncs"] = sub_syncs
    LAST_MARKET_SYNC_SUMMARY["sub_syncs"] = sub_syncs
    return summary


class BackgroundMarketDataScheduler:
    """Asynchronous background cron/scheduler refreshing NSE & BSE market prices."""

    def __init__(self, interval_seconds: Optional[int] = None, startup_delay_seconds: float = 2.0):
        """Configure the periodic price-sync interval and initial startup delay before the first run."""
        self.interval_seconds = interval_seconds or settings.market_data_sync_interval_seconds
        self.startup_delay_seconds = startup_delay_seconds
        self._task: Optional[asyncio.Task] = None
        self._running: bool = False

    @staticmethod
    def _run_cycle_sync() -> Dict[str, Any]:
        """Run the full startup/hourly live data sync inside a worker-owned DB session."""
        db = SessionLocal()
        try:
            return run_full_startup_data_sync(db, force_all=False)
        finally:
            try:
                db.close()
            except Exception as close_exc:
                logger.warning(f"Failed to close market-data scheduler DB session cleanly: {close_exc}")

    async def _run_loop(self):
        """Sleep for the startup delay, then execute sync cycles in a worker thread on each interval until stopped."""
        logger.info(
            f"Background market-data sync scheduler started (interval={self.interval_seconds}s, "
            f"EOD cutoff={settings.market_data_sync_eod_hour_ist:02d}:{settings.market_data_sync_eod_minute_ist:02d} IST)."
        )
        if self.startup_delay_seconds > 0:
            try:
                await asyncio.sleep(self.startup_delay_seconds)
            except asyncio.CancelledError:
                logger.info("Background market-data scheduler cancelled before initial sync.")
                return

        while self._running:
            try:
                summary = await asyncio.to_thread(self._run_cycle_sync)
                logger.info(
                    f"Market-data sync cycle finished: status={summary.get('status')} "
                    f"reason={summary.get('reason')} seen={summary.get('records_seen')} "
                    f"ins={summary.get('records_inserted')} upd={summary.get('records_updated')}"
                )
            except asyncio.CancelledError:
                logger.info("Background market-data scheduler task cancelled during sync.")
                break
            except Exception as exc:
                logger.error(f"Unhandled error in background market-data sync cycle: {exc}", exc_info=True)

            try:
                await asyncio.sleep(self.interval_seconds)
            except asyncio.CancelledError:
                logger.info("Background market-data scheduler task cancelled during sleep.")
                break

    def start(self):
        """Start the background asyncio task if an event loop is running and the scheduler is not already active."""
        if not self._running:
            self._running = True
            try:
                loop = asyncio.get_running_loop()
                self._task = loop.create_task(self._run_loop())
            except RuntimeError:
                self._task = None
            logger.info("Background market-data sync scheduler launched.")

    def stop(self):
        """Mark the scheduler stopped and cancel its running asyncio background task."""
        if self._running:
            self._running = False
            if self._task:
                self._task.cancel()
            logger.info("Background market-data sync scheduler stopped.")

    def is_running(self) -> bool:
        """Return True while the background market-data scheduler is marked active."""
        return self._running
