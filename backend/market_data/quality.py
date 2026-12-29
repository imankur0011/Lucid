"""
Market Data Quality Rules and Freshness Verification.
Enforces mathematical consistency (positive prices, high >= low, valid ranges) and data currency.
"""

from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional, Sequence, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

try:
    from backend.models import MarketPrice, InstrumentListing, DataSource
except ImportError:
    from models import MarketPrice, InstrumentListing, DataSource


def data_source_priority(source_code: Optional[str]) -> int:
    """
    Deterministic feed ranking used to avoid mixing synthetic fallback rows with live feeds:
    0 = authoritative live market / filing feed (yfinance, bhavcopy, XBRL, PIT)
    1 = neutral / legacy / custom / isolated test feed (incl. legacy nse_official_feed)
    2 = explicitly simulated / demo fallback feed
    """
    code = (source_code or "").strip().lower()
    if any(tok in code for tok in ("simulated", "demo_source", "fallback", "synthetic")):
        return 2
    if any(tok in code for tok in ("yfinance", "nse_xbrl", "nse_bhavcopy", "bse_bhavcopy", "nse_pit", "bse_api")):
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


def select_primary_listing(listings: Sequence[Any]) -> Optional[Any]:
    """Deterministically picks the primary active NSE non-numeric listing from a security's listings."""
    if not listings:
        return None
    return min(
        listings,
        key=lambda lst: (
            0 if getattr(lst, "trading_status", None) == "active" else 1,
            0 if (getattr(lst, "exchange", None) and str(getattr(lst.exchange, "exchange_code", "")).upper() == "NSE") else 1,
            0 if (getattr(lst, "symbol", None) and not str(lst.symbol).isdigit()) else 1,
            str(getattr(lst, "symbol", "") or "").upper(),
        ),
    )


def _extract_bar_price(adj_close: Any, close: Any, use_adjusted: bool) -> Optional[float]:
    """Selects adjusted close (when requested and positive) with safe fallback to close price."""
    if use_adjusted and adj_close is not None:
        try:
            adj_val = float(adj_close)
            if adj_val > 0:
                return adj_val
        except (TypeError, ValueError):
            pass
    if close is not None:
        try:
            cls_val = float(close)
            if cls_val > 0:
                return cls_val
        except (TypeError, ValueError):
            pass
    return None


def get_latest_price_for_listing(
    db: Session,
    listing_id: Any,
    *,
    as_of_date: Optional[date] = None,
    use_adjusted: bool = False,
) -> Optional[Tuple[date, float, str]]:
    """
    Returns `(price_date, price, source_code)` for a listing's latest valid DB price bar.
    Prefers lowest `data_source_priority` (live before simulated) and newest `retrieved_at` on ties.
    """
    if db is None or not listing_id:
        return None
    q = (
        db.query(
            MarketPrice.price_date,
            MarketPrice.adjusted_close_price,
            MarketPrice.close_price,
            MarketPrice.retrieved_at,
            DataSource.source_code,
        )
        .outerjoin(DataSource, MarketPrice.data_source_id == DataSource.data_source_id)
        .filter(MarketPrice.listing_id == listing_id)
    )
    if as_of_date is not None:
        q = q.filter(MarketPrice.price_date <= as_of_date)
    rows = q.order_by(desc(MarketPrice.price_date), desc(MarketPrice.retrieved_at)).limit(20).all()

    best_date: Optional[date] = None
    best_tuple: Optional[Tuple[int, float, date, float, str]] = None
    for p_date, adj_c, cls_c, ret_at, src_code in rows:
        px = _extract_bar_price(adj_c, cls_c, use_adjusted=use_adjusted)
        if px is None:
            continue
        if best_date is not None and p_date < best_date:
            break
        best_date = p_date
        prio = data_source_priority(src_code)
        ts = ret_at.timestamp() if isinstance(ret_at, datetime) else 0.0
        cand = (prio, -ts, p_date, px, src_code or "unknown")
        if best_tuple is None or cand[:2] < best_tuple[:2]:
            best_tuple = cand

    if best_tuple is None:
        return None
    return best_tuple[2], best_tuple[3], best_tuple[4]


def get_latest_prices_by_listing(
    db: Session,
    listing_ids: Optional[Sequence[Any]] = None,
    *,
    as_of_date: Optional[date] = None,
    use_adjusted: bool = False,
) -> Dict[Any, Tuple[date, float, str, int]]:
    """
    Batch-loads latest valid `(price_date, price, source_code, priority)` per listing_id.
    When `listing_ids` is None, evaluates all listings in `market_prices` up to `as_of_date`.
    """
    if db is None:
        return {}
    if listing_ids is not None:
        unique_lids = list({lid for lid in listing_ids if lid is not None})
        if not unique_lids:
            return {}
    else:
        unique_lids = None

    max_q = db.query(
        MarketPrice.listing_id,
        func.max(MarketPrice.price_date).label("max_date"),
    )
    if unique_lids is not None:
        max_q = max_q.filter(MarketPrice.listing_id.in_(unique_lids))
    if as_of_date is not None:
        max_q = max_q.filter(MarketPrice.price_date <= as_of_date)
    max_date_subq = max_q.group_by(MarketPrice.listing_id).subquery()

    rows = (
        db.query(
            MarketPrice.listing_id,
            MarketPrice.price_date,
            MarketPrice.adjusted_close_price,
            MarketPrice.close_price,
            MarketPrice.retrieved_at,
            DataSource.source_code,
        )
        .join(
            max_date_subq,
            (MarketPrice.listing_id == max_date_subq.c.listing_id)
            & (MarketPrice.price_date == max_date_subq.c.max_date),
        )
        .outerjoin(DataSource, MarketPrice.data_source_id == DataSource.data_source_id)
        .all()
    )

    best_meta: Dict[Any, Tuple[int, float, date, float, str]] = {}
    for lid, p_date, adj_c, cls_c, ret_at, src_code in rows:
        px = _extract_bar_price(adj_c, cls_c, use_adjusted=use_adjusted)
        if px is None:
            continue
        prio = data_source_priority(src_code)
        ts = ret_at.timestamp() if isinstance(ret_at, datetime) else 0.0
        prev = best_meta.get(lid)
        if prev is None or (prio, -ts) < (prev[0], prev[1]):
            best_meta[lid] = (prio, -ts, p_date, px, src_code or "unknown")

    return {
        lid: (vals[2], vals[3], vals[4], vals[0])
        for lid, vals in best_meta.items()
    }


def get_deduped_price_series_by_listing(
    db: Session,
    listing_ids: Sequence[Any],
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit_per_listing: Optional[int] = None,
    use_adjusted: bool = True,
    single_source: bool = False,
    min_bars: int = 1,
) -> Dict[Any, List[Tuple[date, float, str]]]:
    """
    Loads chronologically ascending DB MarketPrice bars deduplicated per `(listing_id, price_date)`.
    Uses `COALESCE(adjusted_close_price, close_price)` semantics when `use_adjusted=True`.
    When `single_source=True`, selects a single consistent `source_code` per listing with at least
    `min_bars` valid dates (preferring lowest `data_source_priority`) so incompatible feeds are
    never stitched together into fake return/volatility spikes.
    """
    unique_lids = list({lid for lid in listing_ids if lid is not None})
    if db is None or not unique_lids:
        return {}

    def _dedupe_rows(raw_rows: Sequence[Any]) -> Dict[Any, List[Tuple[date, float, str]]]:
        """Deduplicates raw price rows per listing/date (or single consistent source when requested)."""
        if single_source:
            by_lid_src_date: Dict[Any, Dict[str, Dict[date, Tuple[float, float]]]] = {}
            for lid, p_date, adj_c, cls_c, ret_at, src_code in raw_rows:
                px = _extract_bar_price(adj_c, cls_c, use_adjusted=use_adjusted)
                if px is None:
                    continue
                sk = str(src_code or "unknown")
                ts = ret_at.timestamp() if isinstance(ret_at, datetime) else 0.0
                dmap = by_lid_src_date.setdefault(lid, {}).setdefault(sk, {})
                prev = dmap.get(p_date)
                if prev is None or -ts < prev[0]:
                    dmap[p_date] = (-ts, px)

            result: Dict[Any, List[Tuple[date, float, str]]] = {}
            for lid, src_map in by_lid_src_date.items():
                eligible_srcs = [
                    (sk, dmap) for sk, dmap in src_map.items() if len(dmap) >= max(1, min_bars)
                ]
                if not eligible_srcs:
                    continue
                best_src, best_dmap = min(
                    eligible_srcs,
                    key=lambda kv: (data_source_priority(kv[0]), -len(kv[1])),
                )
                ordered = [(d, best_dmap[d][1], best_src) for d in sorted(best_dmap.keys())]
                if limit_per_listing is not None and limit_per_listing > 0 and len(ordered) > limit_per_listing:
                    ordered = ordered[-limit_per_listing:]
                result[lid] = ordered
            return result

        by_lid_date: Dict[Any, Dict[date, Tuple[int, float, float, str]]] = {}
        for lid, p_date, adj_c, cls_c, ret_at, src_code in raw_rows:
            px = _extract_bar_price(adj_c, cls_c, use_adjusted=use_adjusted)
            if px is None:
                continue
            prio = data_source_priority(src_code)
            ts = ret_at.timestamp() if isinstance(ret_at, datetime) else 0.0
            dmap = by_lid_date.setdefault(lid, {})
            prev = dmap.get(p_date)
            if prev is None or (prio, -ts) < (prev[0], prev[1]):
                dmap[p_date] = (prio, -ts, px, src_code or "unknown")

        result = {}
        for lid, dmap in by_lid_date.items():
            ordered = [(d, dmap[d][2], dmap[d][3]) for d in sorted(dmap.keys())]
            if limit_per_listing is not None and limit_per_listing > 0 and len(ordered) > limit_per_listing:
                ordered = ordered[-limit_per_listing:]
            result[lid] = ordered
        return result

    if limit_per_listing is not None and limit_per_listing > 0 and start_date is None and len(unique_lids) <= 25:
        collected: List[Any] = []
        for lid in unique_lids:
            q = (
                db.query(
                    MarketPrice.listing_id,
                    MarketPrice.price_date,
                    MarketPrice.adjusted_close_price,
                    MarketPrice.close_price,
                    MarketPrice.retrieved_at,
                    DataSource.source_code,
                )
                .outerjoin(DataSource, MarketPrice.data_source_id == DataSource.data_source_id)
                .filter(MarketPrice.listing_id == lid)
            )
            if end_date is not None:
                q = q.filter(MarketPrice.price_date <= end_date)
            collected.extend(
                q.order_by(desc(MarketPrice.price_date), desc(MarketPrice.retrieved_at))
                .limit(limit_per_listing * 3)
                .all()
            )
        return _dedupe_rows(collected)

    q = (
        db.query(
            MarketPrice.listing_id,
            MarketPrice.price_date,
            MarketPrice.adjusted_close_price,
            MarketPrice.close_price,
            MarketPrice.retrieved_at,
            DataSource.source_code,
        )
        .outerjoin(DataSource, MarketPrice.data_source_id == DataSource.data_source_id)
        .filter(MarketPrice.listing_id.in_(unique_lids))
    )
    if start_date is not None:
        q = q.filter(MarketPrice.price_date >= start_date)
    if end_date is not None:
        q = q.filter(MarketPrice.price_date <= end_date)
    return _dedupe_rows(q.all())
