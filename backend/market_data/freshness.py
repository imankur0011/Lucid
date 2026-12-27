"""
Data Freshness & Market Regime Status Metadata Service (FR-D05).
Computes authoritative observation dates, price feed provenance, IST NSE/BSE market open/closed
session status, and live India VIX / regime metadata for UI badges and audit records.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from backend.models import MarketPrice, DataIngestionRun, DataSource
    from backend.market_data.regime import detect_market_regime
except ImportError:
    from models import MarketPrice, DataIngestionRun, DataSource
    from market_data.regime import detect_market_regime

IST = timezone(timedelta(hours=5, minutes=30))


def _get_ist_market_session_info() -> Dict[str, Any]:
    """Computes current IST timestamp and NSE/BSE cash-market open/closed status."""
    now_ist = datetime.now(IST)
    weekday = now_ist.weekday()  # 0=Mon..4=Fri
    minutes = now_ist.hour * 60 + now_ist.minute

    if weekday >= 5:
        market_open = False
        session_label = "Weekend — End-of-Day Quotes"
    elif 9 * 60 + 15 <= minutes <= 15 * 60 + 30:
        market_open = True
        session_label = "Market Open (NSE/BSE Session — Delayed Research Quotes)"
    elif minutes < 9 * 60 + 15:
        market_open = False
        session_label = "Pre-Market Session (EOD Reference)"
    else:
        market_open = False
        session_label = "Market Closed (End-of-Day Settlement)"

    return {
        "market_open": market_open,
        "market_session_status": "OPEN" if market_open else "CLOSED",
        "market_session_label": session_label,
        "ist_timestamp": now_ist.strftime("%Y-%m-%d %H:%M IST"),
    }


def get_data_freshness_metadata(
    db: Optional[Session] = None,
    listing_id: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Returns unified data freshness metadata for dashboard chips and explainability modals.
    Combines PostgreSQL MarketPrice observation recency, DataIngestionRun status,
    IST session state, and live India VIX market regime.
    """
    session_info = _get_ist_market_session_info()
    today = date.today()
    latest_price_date: Optional[date] = None
    last_ingestion_at: Optional[str] = None
    source_label = "DB Verified NSE/BSE Feed"

    if db is not None:
        try:
            q = db.query(func.max(MarketPrice.price_date))
            if listing_id is not None:
                q = q.filter(MarketPrice.listing_id == listing_id)
            latest_price_date = q.scalar()

            latest_run = (
                db.query(DataIngestionRun)
                .filter(DataIngestionRun.run_status.in_(["succeeded", "partial"]))
                .order_by(DataIngestionRun.finished_at.desc().nullslast(), DataIngestionRun.started_at.desc())
                .first()
            )
            if latest_run:
                ts = latest_run.finished_at or latest_run.started_at
                if ts:
                    last_ingestion_at = ts.isoformat()
                ds = (
                    db.query(DataSource)
                    .filter(DataSource.data_source_id == latest_run.data_source_id)
                    .first()
                )
                if ds and ds.display_name:
                    source_label = ds.display_name
        except Exception:
            pass

    age_days = (today - latest_price_date).days if latest_price_date else None
    is_weekend = session_info["market_session_label"].startswith("Weekend")
    if latest_price_date is None:
        freshness_tier = "CACHED_REFERENCE"
        badge_label = "Reference Model Quotes"
    elif age_days is not None and age_days <= 3:
        freshness_tier = "DELAYED_RECENT" if session_info["market_open"] else "FRESH_EOD"
        if session_info["market_open"]:
            badge_label = f"Research Quote • Delayed/EOD ({latest_price_date.isoformat()})"
        elif is_weekend:
            badge_label = f"DB Verified EOD ({latest_price_date.isoformat()}) • Last Close (Weekend)"
        else:
            badge_label = f"DB Verified EOD ({latest_price_date.isoformat()}) • Market Closed"
    elif age_days is not None and age_days <= 14:
        freshness_tier = "DB_VERIFIED"
        badge_label = f"DB Cached ({latest_price_date.isoformat()})"
    else:
        freshness_tier = "STALE_WARNING"
        badge_label = f"Stale Quote ({latest_price_date.isoformat()})"

    regime_info = detect_market_regime(db=db) if db is not None else {
        "regime": "MODERATE",
        "india_vix": 14.5,
        "cash_buffer_pct": 2.0,
        "market_direction": "SIDEWAYS",
    }

    return {
        "freshness_tier": freshness_tier,
        "badge_label": badge_label,
        "latest_price_date": latest_price_date.isoformat() if latest_price_date else None,
        "price_age_days": age_days,
        "last_ingestion_at": last_ingestion_at,
        "source_label": source_label,
        "market_regime": regime_info.get("regime", "MODERATE"),
        "india_vix": float(regime_info.get("india_vix", 14.5)),
        "market_direction": regime_info.get("market_direction", "SIDEWAYS"),
        "recommended_cash_buffer_pct": float(regime_info.get("cash_buffer_pct", 2.0)),
        "provider_tier": "UNLICENSED_PUBLIC_DELAYED_OR_EOD",
        "vix_data_quality": regime_info.get("vix_metadata", {}).get("data_quality"),
        "direction_data_quality": regime_info.get("direction_metadata", {}).get("data_quality"),
        "is_realtime_licensed": False,
        "executable_quote": False,
        "commercial_redistribution_permitted": False,
        **session_info,
    }
