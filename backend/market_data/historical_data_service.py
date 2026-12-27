"""
Historical Equity Market-Data, Corporate Action, and Nifty TRI Benchmark Service.

Handles:
1. Dynamic rolling 5-year date validation anchored in Asia/Kolkata (IST).
2. Persistent PostgreSQL caching and live retrieval of official Nifty 50 TRI and
   Nifty 500 TRI index series (without ever silently substituting price-only indexes).
3. Dynamic security resolution across NSE/BSE via ISIN + exchange listing checks,
   explicitly separating invalid, inactive, duplicate, and unsupported entries.
4. Historical daily OHLCV, split-adjusted Close, Dividends, and Stock Splits caching
   with honest missing-date / late-listing / halt diagnostics (no forward-fill trading).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from sqlalchemy import desc
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

try:
    from backend.config import settings
    from backend.models import (
        BacktestRun,
        BenchmarkIndexObservation,
        Company,
        CompanyIndustry,
        DataSource,
        Exchange,
        Industry,
        InstrumentListing,
        MarketPrice,
        Sector,
        Security,
        SecurityCorporateAction,
    )
    from backend.services.company_resolution_service import company_resolution_service
    from backend.services.monitoring_scheduler import INDIAN_MARKET_HOLIDAYS_2026
except ImportError:
    from config import settings
    from models import (
        BacktestRun,
        BenchmarkIndexObservation,
        Company,
        CompanyIndustry,
        DataSource,
        Exchange,
        Industry,
        InstrumentListing,
        MarketPrice,
        Sector,
        Security,
        SecurityCorporateAction,
    )
    from services.company_resolution_service import company_resolution_service
    from services.monitoring_scheduler import INDIAN_MARKET_HOLIDAYS_2026

logger = logging.getLogger("lucid.historical_data")
IST_TZ = ZoneInfo("Asia/Kolkata")

NIFTY_INDICES_PAGE_URL = "https://www.niftyindices.com/reports/historical-data"
NIFTY_INDICES_TRI_API_URL = "https://www.niftyindices.com/BackPage/getTotalReturnIndexString"

BENCHMARK_INDEX_MAPPING = {
    "NIFTY_50_TRI": {
        "api_name": "NIFTY 50",
        "label": "Nifty 50 TRI",
        "index_type": "TOTAL_RETURNS_INDEX",
        "source_name": "NSE Indices Limited (niftyindices.com) — Total Returns Index",
    },
    "NIFTY_500_TRI": {
        "api_name": "NIFTY 500",
        "label": "Nifty 500 TRI",
        "index_type": "TOTAL_RETURNS_INDEX",
        "source_name": "NSE Indices Limited (niftyindices.com) — Total Returns Index",
    },
    "NIFTY_MIDCAP_150_TRI": {
        "api_name": "NIFTY MIDCAP 150",
        "label": "Nifty Midcap 150 TRI",
        "index_type": "TOTAL_RETURNS_INDEX",
        "source_name": "NSE Indices Limited (niftyindices.com) — Total Returns Index",
    },
    "NIFTY_SMALLCAP_250_TRI": {
        "api_name": "NIFTY SMALLCAP 250",
        "label": "Nifty Smallcap 250 TRI",
        "index_type": "TOTAL_RETURNS_INDEX",
        "source_name": "NSE Indices Limited (niftyindices.com) — Total Returns Index",
    },
}


def get_ist_today() -> date:
    """Returns current calendar date in Asia/Kolkata."""
    return datetime.now(IST_TZ).date()


def subtract_calendar_years(ref: date, years: int) -> date:
    """Safely subtracts calendar years, mapping Feb 29 to Feb 28 in non-leap years."""
    try:
        return ref.replace(year=ref.year - years)
    except ValueError:
        return ref.replace(year=ref.year - years, day=28)


def compute_rolling_five_year_bounds(ref_date: Optional[date] = None) -> Tuple[date, date]:
    """Computes dynamic rolling 5-year supported backtest date window ending in IST today."""
    max_dt = ref_date or get_ist_today()
    min_dt = subtract_calendar_years(max_dt, settings.backtest_max_years)
    return min_dt, max_dt


def resolve_date_preset(
    preset: str,
    ref_date: Optional[date] = None,
) -> Tuple[date, date]:
    """Maps 1M/3M/6M/1Y/2Y/3Y/5Y presets dynamically relative to Asia/Kolkata today."""
    end_dt = ref_date or get_ist_today()
    min_allowed, _ = compute_rolling_five_year_bounds(end_dt)
    norm = (preset or "1Y").strip().upper()
    mapping_days = {
        "1M": 30,
        "3M": 91,
        "6M": 182,
    }
    mapping_years = {
        "1Y": 1,
        "2Y": 2,
        "3Y": 3,
        "5Y": 5,
    }
    if norm in mapping_days:
        start_dt = end_dt - timedelta(days=mapping_days[norm])
    elif norm in mapping_years:
        start_dt = subtract_calendar_years(end_dt, mapping_years[norm])
    else:
        raise ValueError(f"Unsupported date preset '{preset}'. Expected 1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, or CUSTOM.")
    if start_dt < min_allowed:
        start_dt = min_allowed
    return start_dt, end_dt


def validate_backtest_date_range(
    start_date: date,
    end_date: date,
    ref_date: Optional[date] = None,
) -> Tuple[date, date]:
    """Strictly validates custom backtest date boundaries against Asia/Kolkata rolling 5-year limit."""
    min_allowed, max_allowed = compute_rolling_five_year_bounds(ref_date)
    if start_date > end_date:
        raise ValueError("Start date cannot be after end date.")
    if end_date > max_allowed:
        raise ValueError(f"End date ({end_date.isoformat()}) cannot exceed current IST date ({max_allowed.isoformat()}).")
    if start_date < min_allowed:
        raise ValueError(
            f"Start date ({start_date.isoformat()}) exceeds the rolling 5-year window "
            f"(earliest supported date: {min_allowed.isoformat()})."
        )
    if (end_date - start_date).days < 2:
        raise ValueError("Backtest date range must span at least 2 calendar days.")
    return start_date, end_date


def _ensure_yfinance_historical_source(db: Session) -> DataSource:
    """Idempotently retrieves or creates the yfinance_historical DataSource record."""
    existing = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
    if existing:
        return existing

    stmt = (
        pg_insert(DataSource)
        .values(
            source_code="yfinance_historical",
            display_name="Yahoo Finance Historical Research OHLCV (Non-Commercial Delayed/EOD)",
            source_type="market_data",
            base_url="https://finance.yahoo.com",
            license_notes="Non-commercial research/academic usage only. Delayed/EOD bars; commercial redistribution disabled.",
            is_active=True,
        )
        .on_conflict_do_nothing(index_elements=["source_code"])
    )
    db.execute(stmt)
    db.flush()
    src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
    if not src:
        raise RuntimeError("Unable to initialize yfinance_historical data source row.")
    return src


def _extract_listing_sector(listing: InstrumentListing) -> str:
    """Return the first mapped sector name for a listing's company, defaulting to `'Indian Equities'`."""
    sec = listing.security
    if sec and sec.company and sec.company.industries:
        for ci in sec.company.industries:
            if ci.industry and ci.industry.sector:
                return ci.industry.sector.sector_name
    return "Indian Equities"


def _rank_listing_candidate(c: InstrumentListing) -> Tuple[int, int, int, str]:
    """Deterministic listing sort key preferring active NSE alphabetic tickers over numeric BSE scrips."""
    exch = c.exchange.exchange_code.upper() if c.exchange else "ZZZ"
    return (
        0 if c.trading_status == "active" else 1,
        0 if exch == "NSE" else 1,
        0 if not str(c.symbol).isdigit() else 1,
        str(c.symbol),
    )


def resolve_backtest_securities(
    db: Session,
    items: List[Dict[str, Any]],
    allow_historical_inactive: bool = False,
) -> Dict[str, Any]:
    """
    Validates imported or manually selected securities dynamically against PostgreSQL universe.
    Uses ISIN + exchange priority to eliminate duplicate NSE/BSE listings of the same company,
    and classifies invalid, inactive, duplicate, and unsupported entries without silent drops.
    """
    valid_items: List[Dict[str, Any]] = []
    invalid_items: List[Dict[str, Any]] = []
    inactive_items: List[Dict[str, Any]] = []
    duplicate_items: List[Dict[str, Any]] = []
    unsupported_items: List[Dict[str, Any]] = []

    seen_isins: Dict[str, str] = {}
    seen_symbols: Dict[str, str] = {}

    for idx, raw in enumerate(items, start=1):
        raw_sym = str(raw.get("symbol") or "").strip().upper()
        raw_isin = str(raw.get("isin") or "").strip().upper() or None
        raw_exch = str(raw.get("exchange") or "").strip().upper() or None
        raw_wt = raw.get("weight_pct")
        try:
            weight_pct = float(raw_wt) if raw_wt is not None and str(raw_wt).strip() != "" else None
        except (ValueError, TypeError):
            invalid_items.append({
                "row": idx,
                "symbol": raw_sym or raw_isin or "",
                "isin": raw_isin,
                "exchange": raw_exch,
                "reason": f"Invalid numeric allocation weight '{raw_wt}'.",
            })
            continue

        if weight_pct is not None and (weight_pct < 0 or weight_pct > 100):
            invalid_items.append({
                "row": idx,
                "symbol": raw_sym or raw_isin or "",
                "isin": raw_isin,
                "exchange": raw_exch,
                "reason": f"Weight {weight_pct}% must be between 0% and 100%.",
            })
            continue

        if not raw_sym and not raw_isin:
            invalid_items.append({
                "row": idx,
                "symbol": "",
                "isin": None,
                "exchange": raw_exch,
                "reason": "Missing stock symbol or ISIN.",
            })
            continue

        listing: Optional[InstrumentListing] = None
        clean_sym = re.sub(r"\.(NS|BO)$", "", raw_sym) if raw_sym else ""

        # Step 1: Prefer ISIN resolution when provided
        if raw_isin and re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", raw_isin):
            q = (
                db.query(InstrumentListing)
                .join(Security, InstrumentListing.security_id == Security.security_id)
                .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
                .options(
                    joinedload(InstrumentListing.exchange),
                    joinedload(InstrumentListing.security)
                    .joinedload(Security.company)
                    .selectinload(Company.industries)
                    .joinedload(CompanyIndustry.industry)
                    .joinedload(Industry.sector),
                )
                .filter(Security.isin == raw_isin)
            )
            candidates = q.all()
            if raw_exch:
                exch_matches = [c for c in candidates if c.exchange and c.exchange.exchange_code.upper() == raw_exch]
                if exch_matches:
                    candidates = exch_matches
            if candidates:
                candidates.sort(key=_rank_listing_candidate)
                listing = candidates[0]

        # Step 2: Symbol + exchange resolution
        if not listing and clean_sym:
            q = (
                db.query(InstrumentListing)
                .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
                .options(
                    joinedload(InstrumentListing.exchange),
                    joinedload(InstrumentListing.security)
                    .joinedload(Security.company)
                    .selectinload(Company.industries)
                    .joinedload(CompanyIndustry.industry)
                    .joinedload(Industry.sector),
                )
                .filter(InstrumentListing.symbol == clean_sym)
            )
            candidates = q.all()
            if raw_exch:
                exch_matches = [c for c in candidates if c.exchange and c.exchange.exchange_code.upper() == raw_exch]
                if exch_matches:
                    candidates = exch_matches
                elif candidates:
                    unsupported_items.append({
                        "row": idx,
                        "symbol": raw_sym,
                        "isin": raw_isin,
                        "exchange": raw_exch,
                        "reason": f"'{raw_sym}' is not listed on requested exchange '{raw_exch}'.",
                    })
                    continue
            if candidates:
                candidates.sort(key=_rank_listing_candidate)
                listing = candidates[0]

        # Step 3: Company resolution alias fallback (without changing exchange constraint)
        if not listing and clean_sym and not raw_isin:
            try:
                comp = company_resolution_service.resolve_company(clean_sym)
                if comp and comp.matched_symbol:
                    resolved_sym = comp.matched_symbol.upper()
                    listing = (
                        db.query(InstrumentListing)
                        .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
                        .options(
                            joinedload(InstrumentListing.exchange),
                            joinedload(InstrumentListing.security)
                            .joinedload(Security.company)
                            .selectinload(Company.industries)
                            .joinedload(CompanyIndustry.industry)
                            .joinedload(Industry.sector),
                        )
                        .filter(InstrumentListing.symbol == resolved_sym)
                        .order_by(Exchange.exchange_code.desc())
                        .first()
                    )
            except Exception:
                pass

        if not listing or not listing.security:
            invalid_items.append({
                "row": idx,
                "symbol": raw_sym or raw_isin or "",
                "isin": raw_isin,
                "exchange": raw_exch,
                "reason": f"Security '{raw_sym or raw_isin}' does not exist in Lucid's NSE/BSE security universe.",
            })
            continue

        sec = listing.security
        exch_code = listing.exchange.exchange_code.upper() if listing.exchange else "NSE"

        if (not allow_historical_inactive) and (
            sec.security_status != "active" or listing.trading_status != "active"
        ):
            inactive_items.append({
                "row": idx,
                "symbol": listing.symbol,
                "isin": sec.isin,
                "exchange": exch_code,
                "reason": f"Security '{listing.symbol}' ({exch_code}) is inactive ({sec.security_status}/{listing.trading_status}).",
            })
            continue

        if sec.security_type and str(sec.security_type).lower() not in ("stock", "equity", "etf", "reit", "invit", "common_stock"):
            unsupported_items.append({
                "row": idx,
                "symbol": listing.symbol,
                "isin": sec.isin,
                "exchange": exch_code,
                "reason": f"Unsupported security type '{sec.security_type}'.",
            })
            continue

        if exch_code not in ("NSE", "BSE"):
            unsupported_items.append({
                "row": idx,
                "symbol": listing.symbol,
                "isin": sec.isin,
                "exchange": exch_code,
                "reason": f"Unsupported exchange '{exch_code}'. Only NSE and BSE cash equities are supported.",
            })
            continue

        # Prevent duplicate company via ISIN (e.g. RELIANCE on NSE and 500325 on BSE)
        norm_isin = (sec.isin or "").strip().upper()
        if norm_isin and norm_isin in seen_isins:
            duplicate_items.append({
                "row": idx,
                "symbol": listing.symbol,
                "isin": norm_isin,
                "exchange": exch_code,
                "duplicate_of": seen_isins[norm_isin],
                "reason": f"Duplicate company by ISIN {norm_isin}; already included via '{seen_isins[norm_isin]}'.",
            })
            continue

        sym_key = f"{exch_code}:{listing.symbol.upper()}"
        if listing.symbol.upper() in seen_symbols or sym_key in seen_symbols:
            duplicate_items.append({
                "row": idx,
                "symbol": listing.symbol,
                "isin": norm_isin or None,
                "exchange": exch_code,
                "duplicate_of": seen_symbols.get(listing.symbol.upper()) or seen_symbols.get(sym_key),
                "reason": f"Duplicate listing '{listing.symbol}' ({exch_code}).",
            })
            continue

        if norm_isin:
            seen_isins[norm_isin] = f"{listing.symbol.upper()} ({exch_code})"
        seen_symbols[listing.symbol.upper()] = f"{listing.symbol.upper()} ({exch_code})"

        item_payload: Dict[str, Any] = {
            "security_id": str(sec.security_id),
            "listing_id": str(listing.listing_id),
            "symbol": listing.symbol.upper(),
            "company_name": (sec.company.legal_name if sec.company else sec.security_name) or listing.symbol.upper(),
            "security_name": sec.security_name,
            "isin": norm_isin or None,
            "exchange": exch_code,
            "sector_name": _extract_listing_sector(listing),
            "weight_pct": weight_pct,
            "trading_status": listing.trading_status,
            "listed_on": listing.listed_on.isoformat() if listing.listed_on else None,
            "delisted_on": listing.delisted_on.isoformat() if listing.delisted_on else None,
        }
        if raw.get("bse_group") is not None:
            item_payload["bse_group"] = raw.get("bse_group")
        if raw.get("bse_exclusive") is not None:
            item_payload["bse_exclusive"] = raw.get("bse_exclusive")
        if raw.get("bse_group_history") is not None:
            item_payload["bse_group_history"] = raw.get("bse_group_history")
        valid_items.append(item_payload)

    return {
        "valid_items": valid_items,
        "invalid_items": invalid_items,
        "inactive_items": inactive_items,
        "duplicate_items": duplicate_items,
        "unsupported_items": unsupported_items,
        "can_proceed": len(valid_items) > 0 and len(invalid_items) == 0 and len(inactive_items) == 0 and len(unsupported_items) == 0,
    }


def _fetch_niftyindices_tri_series(
    index_code: str,
    start_date: date,
    end_date: date,
) -> List[Dict[str, Any]]:
    """
    Fetches official Total Returns Index (TRI) daily observations from NSE Indices Limited
    (niftyindices.com). Raises RuntimeError on network failure or unexpected payload.
    """
    meta = BENCHMARK_INDEX_MAPPING[index_code]
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Referer": NIFTY_INDICES_PAGE_URL,
        "Origin": "https://www.niftyindices.com",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Content-Type": "application/json; charset=utf-8",
        "X-Requested-With": "XMLHttpRequest",
    }
    session = requests.Session()
    session.headers.update(headers)
    # Warm cookie session on official reports page
    session.get(NIFTY_INDICES_PAGE_URL, timeout=12)

    payload = {
        "cinfo": json.dumps({
            "name": meta["api_name"],
            "startDate": start_date.strftime("%d-%b-%Y"),
            "endDate": end_date.strftime("%d-%b-%Y"),
            "indexName": meta["api_name"],
        })
    }
    resp = session.post(NIFTY_INDICES_TRI_API_URL, json=payload, timeout=20)
    if not resp.ok:
        raise RuntimeError(f"Nifty Indices TRI endpoint returned HTTP {resp.status_code} for {index_code}.")

    text_body = resp.text.strip()
    if text_body.startswith("<"):
        raise RuntimeError(f"Nifty Indices TRI endpoint returned HTML instead of JSON for {index_code}.")

    parsed = json.loads(text_body)
    if isinstance(parsed, str):
        parsed = json.loads(parsed)
    if isinstance(parsed, dict) and "d" in parsed:
        inner = parsed["d"]
        parsed = json.loads(inner) if isinstance(inner, str) else inner
    if not isinstance(parsed, list):
        raise RuntimeError(f"Unexpected payload format from Nifty Indices TRI endpoint for {index_code}.")

    results: List[Dict[str, Any]] = []
    for row in parsed:
        dt_str = str(row.get("Date") or "").strip()
        tri_str = row.get("TotalReturnsIndex")
        ntr_str = row.get("NTR_Value")
        if not dt_str or tri_str in (None, "", "-", "null"):
            continue
        obs_dt = datetime.strptime(dt_str, "%d %b %Y").date()
        tri_val = float(str(tri_str).replace(",", ""))
        ntr_val = float(str(ntr_str).replace(",", "")) if ntr_str not in (None, "", "-", "null") else None
        if tri_val > 0:
            results.append({
                "index_code": index_code,
                "index_type": "TOTAL_RETURNS_INDEX",
                "index_date": obs_dt,
                "tri_value": tri_val,
                "ntr_value": ntr_val,
                "source_name": meta["source_name"],
                "data_quality": "OFFICIAL_INDEX_TRI",
                "commercial_redistribution_permitted": False,
            })
    results.sort(key=lambda r: r["index_date"])
    return results


def fetch_and_cache_benchmark_tri(
    db: Session,
    start_date: date,
    end_date: date,
    allow_live_fetch: bool = True,
    allow_price_index_fallback: bool = False,
) -> Dict[str, Any]:
    """
    Loads Nifty 50 TRI and Nifty 500 TRI over [start_date, end_date].
    Never silently substitutes Price-Return Index (PRI) values for TRI.
    """
    series_out: Dict[str, Dict[date, float]] = {}
    metadata_out: Dict[str, Dict[str, Any]] = {}
    warnings: List[str] = []

    for index_code in ("NIFTY_50_TRI", "NIFTY_500_TRI"):
        meta = BENCHMARK_INDEX_MAPPING[index_code]
        rows = (
            db.query(BenchmarkIndexObservation)
            .filter(
                BenchmarkIndexObservation.index_code == index_code,
                BenchmarkIndexObservation.index_type == "TOTAL_RETURNS_INDEX",
                BenchmarkIndexObservation.index_date >= start_date,
                BenchmarkIndexObservation.index_date <= end_date,
            )
            .order_by(BenchmarkIndexObservation.index_date.asc())
            .all()
        )

        need_fetch = False
        if not rows:
            need_fetch = True
        else:
            earliest_cached = rows[0].index_date
            latest_cached = rows[-1].index_date
            # Trigger incremental sync if requested boundaries fall outside cached edges (>2d lag captures Fri->Tue/Mon->Thu)
            if earliest_cached > (start_date + timedelta(days=7)) or latest_cached < (end_date - timedelta(days=2)):
                need_fetch = True

        fetch_error: Optional[str] = None
        if need_fetch and allow_live_fetch:
            try:
                fetched = _fetch_niftyindices_tri_series(index_code, start_date, end_date)
                if fetched:
                    stmt = (
                        pg_insert(BenchmarkIndexObservation)
                        .values(fetched)
                        .on_conflict_do_nothing(constraint="uq_benchmark_index_type_date")
                    )
                    db.execute(stmt)
                    db.commit()
                    rows = (
                        db.query(BenchmarkIndexObservation)
                        .filter(
                            BenchmarkIndexObservation.index_code == index_code,
                            BenchmarkIndexObservation.index_type == "TOTAL_RETURNS_INDEX",
                            BenchmarkIndexObservation.index_date >= start_date,
                            BenchmarkIndexObservation.index_date <= end_date,
                        )
                        .order_by(BenchmarkIndexObservation.index_date.asc())
                        .all()
                    )
            except Exception as exc:
                db.rollback()
                fetch_error = str(exc)
                logger.warning(f"Failed live fetch for {index_code}: {exc}")

        if rows:
            series_out[index_code] = {r.index_date: float(r.tri_value) for r in rows}
            metadata_out[index_code] = {
                "label": meta["label"],
                "index_code": index_code,
                "index_type": "TOTAL_RETURNS_INDEX",
                "source_name": rows[0].source_name,
                "data_quality": rows[0].data_quality,
                "commercial_redistribution_permitted": False,
                "observations": len(rows),
                "first_date": rows[0].index_date.isoformat(),
                "last_date": rows[-1].index_date.isoformat(),
                "is_available": True,
                "is_explicit_pri_fallback": False,
            }
        else:
            pri_available = False
            if allow_price_index_fallback and allow_live_fetch:
                yf_sym = "^NSEI" if index_code == "NIFTY_50_TRI" else "^CRSLDX"
                try:
                    import yfinance as yf
                    df = yf.Ticker(yf_sym).history(
                        start=start_date.isoformat(),
                        end=(end_date + timedelta(days=1)).isoformat(),
                        auto_adjust=False,
                    )
                    if not df.empty:
                        pts = {
                            (idx.date() if hasattr(idx, "date") else idx): float(r["Close"])
                            for idx, r in df.iterrows()
                            if pd.notna(r["Close"]) and float(r["Close"]) > 0
                        }
                        if pts:
                            pri_code = index_code.replace("_TRI", "_PRI")
                            series_out[index_code] = pts
                            pri_available = True
                            metadata_out[index_code] = {
                                "label": f"{meta['label'].replace(' TRI', '')} Price Index (Explicit Alt)",
                                "index_code": pri_code,
                                "index_type": "PRICE_INDEX",
                                "source_name": f"Yahoo Finance ({yf_sym}) Price Index — NO Dividends",
                                "data_quality": "EXPLICIT_PRICE_INDEX_ALTERNATIVE",
                                "commercial_redistribution_permitted": False,
                                "observations": len(pts),
                                "first_date": min(pts).isoformat(),
                                "last_date": max(pts).isoformat(),
                                "is_available": True,
                                "is_explicit_pri_fallback": True,
                            }
                            warnings.append(
                                f"{meta['label']} Total Returns Index was unavailable ({fetch_error or 'no cached TRI rows'}); "
                                f"explicitly opted-in Price Index ({yf_sym}, excluding dividends) used."
                            )
                except Exception as exc:
                    fetch_error = f"{fetch_error}; PRI fallback error: {exc}"

            if not pri_available:
                series_out[index_code] = {}
                metadata_out[index_code] = {
                    "label": meta["label"],
                    "index_code": index_code,
                    "index_type": "TOTAL_RETURNS_INDEX",
                    "source_name": meta["source_name"],
                    "data_quality": "UNAVAILABLE",
                    "commercial_redistribution_permitted": False,
                    "observations": 0,
                    "first_date": None,
                    "last_date": None,
                    "is_available": False,
                    "is_explicit_pri_fallback": False,
                    "error": fetch_error or "No cached Total Returns Index data available for requested date range.",
                }
                warnings.append(
                    f"{meta['label']} Total Returns Index is unavailable for {start_date.isoformat()} to "
                    f"{end_date.isoformat()}. Price-only index was NOT silently substituted."
                )

    return {
        "series": series_out,
        "metadata": metadata_out,
        "warnings": warnings,
    }


def _find_missing_date_ranges(
    expected_dates: List[date],
    present_dates: set[date],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Separates pre-listing / trailing edge absence from interior trading gaps.
    Returns (interior_gaps, missing_leading_or_trailing_info).
    """
    if not expected_dates:
        return [], []
    if not present_dates:
        return [], [{
            "type": "NO_HISTORY",
            "from": expected_dates[0].isoformat(),
            "to": expected_dates[-1].isoformat(),
            "trading_days_missing": len(expected_dates),
        }]

    first_p = min(present_dates)
    last_p = max(present_dates)
    edge_gaps: List[Dict[str, Any]] = []

    leading_missing = [d for d in expected_dates if d < first_p]
    if leading_missing:
        edge_gaps.append({
            "type": "LATE_LISTING_OR_TRUNCATED_START",
            "from": leading_missing[0].isoformat(),
            "to": leading_missing[-1].isoformat(),
            "trading_days_missing": len(leading_missing),
        })

    trailing_missing = [d for d in expected_dates if d > last_p]
    if trailing_missing:
        edge_gaps.append({
            "type": "DELISTED_OR_STALE_END",
            "from": trailing_missing[0].isoformat(),
            "to": trailing_missing[-1].isoformat(),
            "trading_days_missing": len(trailing_missing),
        })

    interior_dates = [d for d in expected_dates if first_p <= d <= last_p and d not in present_dates]
    interior_gaps: List[Dict[str, Any]] = []
    if interior_dates:
        run_start = interior_dates[0]
        prev = interior_dates[0]
        count = 1
        for d in interior_dates[1:]:
            if (d - prev).days <= 5:
                prev = d
                count += 1
            else:
                interior_gaps.append({
                    "type": "INTERIOR_GAP",
                    "from": run_start.isoformat(),
                    "to": prev.isoformat(),
                    "trading_days_missing": count,
                })
                run_start = d
                prev = d
                count = 1
        interior_gaps.append({
            "type": "INTERIOR_GAP",
            "from": run_start.isoformat(),
            "to": prev.isoformat(),
            "trading_days_missing": count,
        })

    return interior_gaps, edge_gaps


def _find_large_close_jumps(
    by_date: Dict[date, Dict[str, Any]],
    threshold: float = 0.40,
) -> List[Tuple[date, float]]:
    """Detect interior single-session close jumps above threshold (possible unadjusted split/bonus)."""
    ordered = sorted(by_date.keys())
    jumps: List[Tuple[date, float]] = []
    for idx in range(1, len(ordered)):
        prev_close = by_date[ordered[idx - 1]]["close"]
        cur_close = by_date[ordered[idx]]["close"]
        if prev_close > 0:
            pct_chg = (cur_close / prev_close) - 1.0
            if abs(pct_chg) > threshold:
                jumps.append((ordered[idx], pct_chg))
    return jumps


def fetch_and_cache_security_history(
    db: Session,
    resolved_items: List[Dict[str, Any]],
    start_date: date,
    end_date: date,
    expected_trading_dates: Optional[List[date]] = None,
    allow_live_fetch: bool = True,
) -> Dict[str, Any]:
    """
    Retrieves historical split-adjusted daily close prices + corporate actions (Dividends, Stock Splits)
    from PostgreSQL MarketPrice cache and, where needed, Yahoo Finance.
    Never invents missing prices or forward-fills gaps as traded days.
    """
    yf_source = _ensure_yfinance_historical_source(db)
    price_frames: Dict[str, pd.DataFrame] = {}
    coverage_report: List[Dict[str, Any]] = []
    warnings: List[str] = []

    ref_dates = sorted(expected_trading_dates) if expected_trading_dates else []
    fetch_buf_start = start_date - timedelta(days=7)

    for item in resolved_items:
        sym = item["symbol"]
        exch = item["exchange"]
        lid_str = item["listing_id"]
        import uuid
        lid_uuid = uuid.UUID(lid_str) if not isinstance(lid_str, uuid.UUID) else lid_str

        # Query existing PostgreSQL prices STRICTLY from yfinance_historical so seeded/mock/unsplit feeds cannot contaminate backtests
        existing_prices = (
            db.query(MarketPrice)
            .filter(
                MarketPrice.listing_id == lid_uuid,
                MarketPrice.data_source_id == yf_source.data_source_id,
                MarketPrice.price_date >= start_date,
                MarketPrice.price_date <= end_date,
            )
            .order_by(MarketPrice.price_date.asc())
            .all()
        )
        existing_actions = (
            db.query(SecurityCorporateAction)
            .filter(
                SecurityCorporateAction.listing_id == lid_uuid,
                SecurityCorporateAction.ex_date >= start_date,
                SecurityCorporateAction.ex_date <= end_date,
            )
            .all()
        )

        by_date: Dict[date, Dict[str, Any]] = {}
        for mp in existing_prices:
            by_date[mp.price_date] = {
                "close": float(mp.close_price),
                "adj_close": float(mp.adjusted_close_price) if mp.adjusted_close_price is not None else float(mp.close_price),
                "open": float(mp.open_price) if mp.open_price is not None else float(mp.close_price),
                "volume": int(mp.volume or 0),
            }

        need_live = False
        if not by_date:
            need_live = True
        elif ref_dates and len(by_date) < max(1, int(len(ref_dates) * 0.9)):
            need_live = True
        elif min(by_date) > (start_date + timedelta(days=7)) or max(by_date) < (end_date - timedelta(days=7)):
            need_live = True
        elif _find_large_close_jumps(by_date, threshold=0.40) and allow_live_fetch:
            # Guard against cached pre-split bars stitched before a subsequent split/bonus ex-date
            need_live = True

        provider_used = "postgresql_cache"
        if need_live and allow_live_fetch:
            suffix = ".BO" if exch == "BSE" else ".NS"
            yf_sym = f"{sym}{suffix}"
            try:
                import yfinance as yf
                ticker = yf.Ticker(yf_sym)
                hist = ticker.history(
                    start=fetch_buf_start.isoformat(),
                    end=(end_date + timedelta(days=1)).isoformat(),
                    interval="1d",
                    auto_adjust=False,
                    actions=True,
                )
                if not hist.empty:
                    provider_used = "yfinance"
                    mp_rows: List[Dict[str, Any]] = []
                    ca_rows: List[Dict[str, Any]] = []
                    refreshed_by_date: Dict[date, Dict[str, Any]] = {}
                    for ts_idx, r in hist.iterrows():
                        dt = ts_idx.date() if hasattr(ts_idx, "date") else ts_idx
                        close_v = float(r["Close"]) if pd.notna(r["Close"]) else 0.0
                        if close_v <= 0:
                            continue
                        open_v = float(r["Open"]) if pd.notna(r.get("Open")) and float(r["Open"]) > 0 else close_v
                        high_v = float(r["High"]) if pd.notna(r.get("High")) and float(r["High"]) > 0 else close_v
                        low_v = float(r["Low"]) if pd.notna(r.get("Low")) and float(r["Low"]) > 0 else close_v
                        adj_v = float(r["Adj Close"]) if pd.notna(r.get("Adj Close")) and float(r["Adj Close"]) > 0 else close_v
                        vol_v = int(r["Volume"]) if pd.notna(r.get("Volume")) and int(r["Volume"]) >= 0 else 0

                        # Enforce DB OHLC check invariants strictly
                        low_v = min(low_v, open_v, close_v, high_v)
                        high_v = max(high_v, open_v, close_v, low_v)

                        mp_rows.append({
                            "listing_id": lid_uuid,
                            "data_source_id": yf_source.data_source_id,
                            "price_date": dt,
                            "open_price": round(open_v, 6),
                            "high_price": round(high_v, 6),
                            "low_price": round(low_v, 6),
                            "close_price": round(close_v, 6),
                            "adjusted_close_price": round(adj_v, 6),
                            "volume": vol_v,
                            "currency_code": "INR",
                        })

                        div_v = float(r["Dividends"]) if "Dividends" in r and pd.notna(r["Dividends"]) else 0.0
                        split_v = float(r["Stock Splits"]) if "Stock Splits" in r and pd.notna(r["Stock Splits"]) else 0.0
                        if div_v > 0:
                            ca_rows.append({
                                "listing_id": lid_uuid,
                                "action_type": "DIVIDEND",
                                "ex_date": dt,
                                "cash_amount_inr": round(div_v, 6),
                                "split_ratio": None,
                                "source_code": "yfinance",
                                "notes": f"Cash dividend ₹{div_v:.4f}/share",
                            })
                        if split_v > 0:
                            ca_rows.append({
                                "listing_id": lid_uuid,
                                "action_type": "SPLIT",
                                "ex_date": dt,
                                "cash_amount_inr": None,
                                "split_ratio": round(split_v, 6),
                                "source_code": "yfinance",
                                "notes": f"Split/Bonus adjustment factor {split_v:.4f}:1 incorporated into split-adjusted Close",
                            })

                        if start_date <= dt <= end_date:
                            refreshed_by_date[dt] = {
                                "close": close_v,
                                "adj_close": adj_v,
                                "open": open_v,
                                "volume": vol_v,
                            }

                    if refreshed_by_date:
                        by_date = refreshed_by_date
                    if mp_rows:
                        mp_stmt = pg_insert(MarketPrice).values(mp_rows)
                        db.execute(
                            mp_stmt.on_conflict_do_update(
                                constraint="uq_market_price_listing_date_source",
                                set_={
                                    "open_price": mp_stmt.excluded.open_price,
                                    "high_price": mp_stmt.excluded.high_price,
                                    "low_price": mp_stmt.excluded.low_price,
                                    "close_price": mp_stmt.excluded.close_price,
                                    "adjusted_close_price": mp_stmt.excluded.adjusted_close_price,
                                    "volume": mp_stmt.excluded.volume,
                                    "currency_code": mp_stmt.excluded.currency_code,
                                },
                            )
                        )
                    if ca_rows:
                        ca_stmt = pg_insert(SecurityCorporateAction).values(ca_rows)
                        db.execute(
                            ca_stmt.on_conflict_do_update(
                                constraint="uq_listing_action_exdate",
                                set_={
                                    "cash_amount_inr": ca_stmt.excluded.cash_amount_inr,
                                    "split_ratio": ca_stmt.excluded.split_ratio,
                                    "source_code": ca_stmt.excluded.source_code,
                                    "notes": ca_stmt.excluded.notes,
                                },
                            )
                        )
                    db.commit()
                    existing_actions = (
                        db.query(SecurityCorporateAction)
                        .filter(
                            SecurityCorporateAction.listing_id == lid_uuid,
                            SecurityCorporateAction.ex_date >= start_date,
                            SecurityCorporateAction.ex_date <= end_date,
                        )
                        .all()
                    )
            except Exception as exc:
                db.rollback()
                warnings.append(f"Historical provider fetch failed for {sym} ({exch}): {exc}")
                logger.warning(f"yfinance fetch error for {yf_sym}: {exc}")

        div_by_date: Dict[date, float] = {}
        split_by_date: Dict[date, float] = {}
        for ca in existing_actions:
            if ca.action_type == "DIVIDEND" and ca.cash_amount_inr:
                div_by_date[ca.ex_date] = div_by_date.get(ca.ex_date, 0.0) + float(ca.cash_amount_inr)
            elif ca.action_type in ("SPLIT", "BONUS") and ca.split_ratio:
                split_by_date[ca.ex_date] = float(ca.split_ratio)

        # Exclude zero-volume synthetic holiday bars when the NSE benchmark calendar confirms the market was closed
        ref_set = set(ref_dates) if ref_dates else set()
        holiday_zero_vol_dates = sorted(
            dt for dt, row in by_date.items() if row["volume"] == 0 and ref_set and dt not in ref_set
        )
        for h_dt in holiday_zero_vol_dates:
            by_date.pop(h_dt, None)

        # Warn on any remaining interior single-session price jump > 40% (possible demerger/unadjusted corporate action)
        remaining_jumps = _find_large_close_jumps(by_date, threshold=0.40)
        for jump_dt, pct_chg in remaining_jumps[:3]:
            warnings.append(
                f"{sym} ({exch}) recorded a {pct_chg * 100.0:+.1f}% single-session close jump on "
                f"{jump_dt.isoformat()}; verify against NSE corporate actions (splits, bonuses, or demergers)."
            )

        # Build chronological DataFrame indexed by date
        if by_date:
            sorted_dates = sorted(by_date.keys())
            df = pd.DataFrame([
                {
                    "trade_date": dt,
                    "open": by_date[dt]["open"],
                    "close": by_date[dt]["close"],
                    "adj_close": by_date[dt]["adj_close"],
                    "volume": by_date[dt]["volume"],
                    "dividend": div_by_date.get(dt, 0.0),
                    "split_ratio": split_by_date.get(dt, 0.0),
                }
                for dt in sorted_dates
            ]).set_index("trade_date")
        else:
            df = pd.DataFrame(columns=["open", "close", "adj_close", "volume", "dividend", "split_ratio"])

        price_frames[sym] = df

        # Assess completeness honestly
        expected_list = ref_dates or sorted(by_date.keys())
        interior_gaps, edge_gaps = _find_missing_date_ranges(expected_list, set(by_date.keys()))
        all_missing = edge_gaps + interior_gaps

        if not by_date:
            hist_status = "NO_DATA"
            warnings.append(f"{sym} ({exch}) has zero historical price observations between {start_date} and {end_date}.")
        elif any(g["type"] == "LATE_LISTING_OR_TRUNCATED_START" for g in edge_gaps) and len(by_date) < len(expected_list) * 0.98:
            hist_status = "INCOMPLETE_LATE_LISTING"
            warnings.append(
                f"{sym} ({exch}) begins on {min(by_date).isoformat()}, missing {edge_gaps[0]['trading_days_missing']} "
                f"early trading day(s) of the selected range (newly listed or truncated history)."
            )
        elif any(g["type"] == "DELISTED_OR_STALE_END" for g in edge_gaps) and (end_date - max(by_date)).days > 7:
            hist_status = "DELISTED_OR_HALTED_END"
            warnings.append(
                f"{sym} ({exch}) ends on {max(by_date).isoformat()} before requested end {end_date.isoformat()} "
                f"(possible delisting, suspension, or stale feed)."
            )
        elif sum(g["trading_days_missing"] for g in interior_gaps) > 2:
            hist_status = "PARTIAL_GAPS"
            warnings.append(
                f"{sym} ({exch}) has {sum(g['trading_days_missing'] for g in interior_gaps)} missing trading session(s) across interior gaps."
            )
        else:
            hist_status = "COMPLETE"

        coverage_report.append({
            "symbol": sym,
            "exchange": exch,
            "isin": item.get("isin"),
            "sector_name": item.get("sector_name", "Indian Equities"),
            "provider": provider_used,
            "first_available_date": min(by_date).isoformat() if by_date else None,
            "last_available_date": max(by_date).isoformat() if by_date else None,
            "available_observations": len(by_date),
            "expected_observations": len(expected_list),
            "dividend_events": len(div_by_date),
            "split_bonus_events": len(split_by_date),
            "holiday_zero_volume_excluded": [d.isoformat() for d in holiday_zero_vol_dates],
            "unexplained_price_jumps_count": len(remaining_jumps),
            "missing_date_ranges": all_missing,
            "history_status": hist_status,
        })

    return {
        "price_frames": price_frames,
        "coverage": coverage_report,
        "warnings": warnings,
        "data_provenance": {
            "provider": "yfinance / PostgreSQL cache",
            "provider_tier": "UNLICENSED_PUBLIC_DELAYED_OR_EOD",
            "price_adjustment_methodology": "Split-adjusted daily Close with explicit ex-date cash Dividends (zero dividend double-counting).",
            "is_realtime_licensed": False,
            "commercial_redistribution_permitted": False,
            "nse_holidays_reference_year": 2026,
            "known_holidays_count": len(INDIAN_MARKET_HOLIDAYS_2026),
        },
    }


STYLE_BENCHMARK_MAPPING = {
    "NIFTY_MIDCAP_150": {
        "tri_code": "NIFTY_MIDCAP_150_TRI",
        "pri_code": "NIFTY_MIDCAP_150_PRI",
        "yf_symbol": "NIFTYMIDCAP150.NS",
        "tri_label": "Nifty Midcap 150 TRI",
        "pri_label": "Nifty Midcap 150 Price Index",
    },
    "NIFTY_SMALLCAP_250": {
        "tri_code": "NIFTY_SMALLCAP_250_TRI",
        "pri_code": "NIFTY_SMALLCAP_250_PRI",
        "yf_symbol": "NIFTYSMLCAP250.NS",
        "tri_label": "Nifty Smallcap 250 TRI",
        "pri_label": "Nifty Smallcap 250 Price Index",
    },
}


def normalize_style_benchmark_code(raw_code: Optional[str]) -> Optional[str]:
    """Normalizes user/config style benchmark specifier to base canonical key."""
    if not raw_code:
        return None
    val = str(raw_code).strip().upper()
    if val in ("NONE", "OFF", "DISABLED"):
        return None
    if val in ("NIFTY_MIDCAP_150", "NIFTY_MIDCAP_150_TRI", "NIFTY_MIDCAP_150_PRI", "MIDCAP_150"):
        return "NIFTY_MIDCAP_150"
    if val in ("NIFTY_SMALLCAP_250", "NIFTY_SMALLCAP_250_TRI", "NIFTY_SMALLCAP_250_PRI", "SMALLCAP_250"):
        return "NIFTY_SMALLCAP_250"
    if val == "AUTO":
        return "AUTO"
    return None


def _upsert_benchmark_series_rows(
    db: Session,
    index_code: str,
    index_type: str,
    source_name: str,
    rows: List[Tuple[date, float]],
) -> int:
    """Batch-upsert `(date, value)` benchmark observations into PostgreSQL and return the row count written."""
    if not rows:
        return 0
    from datetime import timezone as _tz

    now_ts = datetime.now(_tz.utc)
    payload = [
        {
            "index_code": index_code,
            "index_type": index_type,
            "index_date": dt,
            "tri_value": float(val),
            "source_name": source_name,
            "data_quality": "OFFICIAL_TOTAL_RETURNS_INDEX" if index_type == "TOTAL_RETURNS_INDEX" else "UNLICENSED_PUBLIC_DELAYED_OR_EOD",
            "retrieved_at": now_ts,
        }
        for dt, val in rows
    ]
    for i in range(0, len(payload), 500):
        chunk = payload[i : i + 500]
        stmt = pg_insert(BenchmarkIndexObservation).values(chunk)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_benchmark_index_type_date",
            set_={
                "tri_value": stmt.excluded.tri_value,
                "source_name": stmt.excluded.source_name,
                "retrieved_at": stmt.excluded.retrieved_at,
            },
        )
        db.execute(stmt)
    db.commit()
    return len(payload)


def _fetch_yf_index_close_series(yf_symbol: str, start_date: date, end_date: date) -> List[Tuple[date, float]]:
    """Download positive closing prices for a Yahoo Finance index ticker with a 5-day leading buffer."""
    import math
    import yfinance as yf

    df = yf.download(
        yf_symbol,
        start=(start_date - timedelta(days=5)).isoformat(),
        end=(end_date + timedelta(days=2)).isoformat(),
        auto_adjust=False,
        progress=False,
    )
    if df is None or df.empty:
        return []
    if hasattr(df.columns, "levels") and getattr(df.columns, "nlevels", 1) > 1:
        df.columns = [c[0] for c in df.columns]
    col = "Close" if "Close" in df.columns else ("Adj Close" if "Adj Close" in df.columns else None)
    if not col:
        return []
    out: List[Tuple[date, float]] = []
    for idx, val in df[col].items():
        try:
            fval = float(val)
        except Exception:
            continue
        if math.isnan(fval) or fval <= 0:
            continue
        dt = idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10])
        if (start_date - timedelta(days=5)) <= dt <= end_date:
            out.append((dt, round(fval, 4)))
    return out


def fetch_and_cache_style_benchmark(
    db: Session,
    style_code: str,
    start_date: date,
    end_date: date,
    allow_pri_fallback: bool = True,
    allow_live_fetch: bool = True,
    yf_fetcher: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Loads and caches a cap/style-matched benchmark (Nifty Midcap 150 or Nifty Smallcap 250).
    Uses official Total Returns Index (`TRI`) when available in DB or via niftyindices.com;
    otherwise cleanly falls back to verified `PRICE_INDEX` (`NIFTY_..._PRI` via Yahoo Finance)
    with explicit price-only disclosure (never mislabeled as TRI).
    """
    base_key = normalize_style_benchmark_code(style_code)
    if not base_key or base_key not in STYLE_BENCHMARK_MAPPING:
        raise ValueError(f"Unsupported style benchmark code: {style_code}")

    meta = STYLE_BENCHMARK_MAPPING[base_key]
    tri_code = meta["tri_code"]
    pri_code = meta["pri_code"]

    def _query_db_series(idx_code: str, idx_type: str) -> Dict[date, float]:
        """Loads cached benchmark index observations from PostgreSQL as a date-to-value map."""
        obs = (
            db.query(BenchmarkIndexObservation)
            .filter(
                BenchmarkIndexObservation.index_code == idx_code,
                BenchmarkIndexObservation.index_type == idx_type,
                BenchmarkIndexObservation.index_date >= (start_date - timedelta(days=7)),
                BenchmarkIndexObservation.index_date <= end_date,
            )
            .order_by(BenchmarkIndexObservation.index_date.asc())
            .all()
        )
        return {o.index_date: float(o.tri_value) for o in obs}

    # 1. Check cached TRI first, then live official TRI if missing/incomplete
    tri_series = _query_db_series(tri_code, "TOTAL_RETURNS_INDEX")
    has_sufficient_tri = (
        bool(tri_series)
        and min(tri_series) <= (start_date + timedelta(days=10))
        and max(tri_series) >= (end_date - timedelta(days=10))
    )
    if not has_sufficient_tri and allow_live_fetch:
        try:
            fetched_tri_raw = _fetch_niftyindices_tri_series(tri_code, start_date - timedelta(days=7), end_date)
            fetched_tri = [
                (r["index_date"], float(r["tri_value"]))
                for r in (fetched_tri_raw or [])
                if r.get("tri_value") is not None
            ]
            if fetched_tri:
                _upsert_benchmark_series_rows(
                    db,
                    index_code=tri_code,
                    index_type="TOTAL_RETURNS_INDEX",
                    source_name=BENCHMARK_INDEX_MAPPING[tri_code]["source_name"],
                    rows=fetched_tri,
                )
                tri_series = _query_db_series(tri_code, "TOTAL_RETURNS_INDEX")
                has_sufficient_tri = bool(tri_series)
        except Exception as exc:
            logger.debug("Style TRI endpoint unavailable for %s (%s); checking PRICE_INDEX fallback.", tri_code, exc)

    if has_sufficient_tri and tri_series:
        return {
            "base_code": base_key,
            "index_code": tri_code,
            "index_type": "TOTAL_RETURNS_INDEX",
            "label": meta["tri_label"],
            "is_price_only": False,
            "disclosure": None,
            "series": tri_series,
        }

    if not allow_pri_fallback:
        raise ValueError(f"Official TRI unavailable for {tri_code} and price-index fallback disabled.")

    # 2. Honest PRICE_INDEX fallback (`NIFTY_..._PRI` via Yahoo Finance)
    pri_series = _query_db_series(pri_code, "PRICE_INDEX")
    has_sufficient_pri = (
        bool(pri_series)
        and min(pri_series) <= (start_date + timedelta(days=10))
        and max(pri_series) >= (end_date - timedelta(days=10))
    )
    if not has_sufficient_pri and (allow_live_fetch or yf_fetcher is not None):
        fetched_pri = (
            yf_fetcher(meta["yf_symbol"], start_date - timedelta(days=7), end_date)
            if yf_fetcher is not None
            else _fetch_yf_index_close_series(meta["yf_symbol"], start_date, end_date)
        )
        if fetched_pri:
            _upsert_benchmark_series_rows(
                db,
                index_code=pri_code,
                index_type="PRICE_INDEX",
                source_name=f"Yahoo Finance ({meta['yf_symbol']}) — {meta['pri_label']} (Excludes Dividends)",
                rows=fetched_pri,
            )
            pri_series = _query_db_series(pri_code, "PRICE_INDEX")

    return {
        "base_code": base_key,
        "index_code": pri_code,
        "index_type": "PRICE_INDEX",
        "label": meta["pri_label"],
        "is_price_only": True,
        "disclosure": (
            f"Style benchmark {meta['pri_label']} ({pri_code}) is stored as a Price Index (excludes dividends) "
            "because NSE niftyindices TRI endpoint did not return machine-readable TRI JSON."
        ),
        "series": pri_series,
    }
