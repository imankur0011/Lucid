"""
Market Data Quality Rules and Freshness Verification.
Enforces mathematical consistency (positive prices, high >= low, valid ranges) and data currency.
"""

from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import desc

try:
    from backend.models import MarketPrice, InstrumentListing, DataSource
except ImportError:
    from models import MarketPrice, InstrumentListing, DataSource


def data_source_priority(source_code: Optional[str]) -> int:
    """
    Deterministic feed ranking used to avoid mixing synthetic fallback rows with live feeds:
    0 = authoritative live market / filing feed
    1 = neutral / custom / isolated test feed
    2 = explicitly simulated / demo fallback feed
    """
    code = (source_code or "").strip().lower()
    if any(tok in code for tok in ("simulated", "demo_source", "fallback", "synthetic")):
        return 2
    if any(tok in code for tok in ("yfinance", "nse_xbrl", "nse_bhavcopy", "bse_bhavcopy", "nse_official", "bse_official", "nse_pit", "bse_api")):
        return 0
    return 1


def validate_price_record(record: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """
    Validates a single market price bar against mandatory quality rules.
    Returns: (is_valid, error_message)
    """
    close = record.get("close")
    if close is None or close <= 0:
        return False, f"Invalid or non-positive close price: {close}"

    high = record.get("high")
    low = record.get("low")
    open_price = record.get("open")

    if high is not None and low is not None:
        if high < low:
            return False, f"High price ({high}) cannot be lower than Low price ({low})"

        if open_price is not None:
            if open_price > high or open_price < low:
                return False, f"Open price ({open_price}) is outside high-low range [{low}, {high}]"

        if close > high or close < low:
            return False, f"Close price ({close}) is outside high-low range [{low}, {high}]"

    vol = record.get("volume")
    if vol is not None and vol < 0:
        return False, f"Volume cannot be negative: {vol}"

    price_date = record.get("price_date")
    if not price_date:
        return False, "Missing price_date"

    if isinstance(price_date, date) and price_date > date.today():
        return False, f"Price date {price_date} is in the future"

    return True, None


def verify_listing_freshness(
    db: Session,
    listing_id: Any,
    as_of_date: Optional[date] = None,
    max_stale_days: int = 7,
) -> Tuple[bool, Optional[date], Optional[float], str]:
    """
    Verifies that market prices for a given listing are sufficiently fresh for portfolio generation.
    Returns: (is_fresh, latest_date, latest_close, reason)
    """
    reference_date = as_of_date or date.today()

    q = (
        db.query(MarketPrice, DataSource.source_code)
        .outerjoin(DataSource, MarketPrice.data_source_id == DataSource.data_source_id)
        .filter(MarketPrice.listing_id == listing_id)
    )
    if as_of_date is not None:
        q = q.filter(MarketPrice.price_date <= as_of_date)
    top_rows = q.order_by(desc(MarketPrice.price_date)).limit(10).all()

    if not top_rows:
        return False, None, None, "No price records exist for this security listing"

    # Prefer authoritative live source over simulated/demo rows on duplicate latest dates
    latest_date = top_rows[0][0].price_date
    same_date_rows = [r for r in top_rows if r[0].price_date == latest_date]
    latest_price, _src_code = min(same_date_rows, key=lambda r: data_source_priority(r[1]))

    age_days = (reference_date - latest_price.price_date).days
    if age_days < 0:
        # Price is dated after reference date (or current)
        return True, latest_price.price_date, float(latest_price.close_price), "Up to date"

    if age_days > max_stale_days:
        return (
            False,
            latest_price.price_date,
            float(latest_price.close_price),
            f"Price data is stale ({age_days} days old, max allowed is {max_stale_days} days)",
        )

    return True, latest_price.price_date, float(latest_price.close_price), "Fresh"
