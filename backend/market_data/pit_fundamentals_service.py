"""
Point-in-Time (PIT) NSE Corporate & Banking Financial Filings Ingestion Service.

Downloads official NSE XBRL quarterly financial filings from:
1. Legacy NSE API (`corporates-financial-results`, covering 2021-2024/early 2025)
2. Integrated Filing NSE API (`integrated-filing-results`, covering 2025-2026+)

Every metric row is stamped with:
- `period_end_date`: Fiscal quarter end date (e.g. 2024-03-31)
- `reported_at`: Exact timezone-aware NSE broadcast / filing timestamp (Asia/Kolkata)

During Mode B historical backtesting, `get_pit_fundamentals_as_of()` filters strictly
`reported_at <= cutoff_dt` (at 15:30 IST on the signal date) so future earnings
never leak backwards into historical rebalance selections.
"""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
import defusedxml.ElementTree as ET
from datetime import date, datetime, time as dt_time, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests
from sqlalchemy.orm import Session

try:
    from backend.market_data.exchange_universe_sync import ensure_metric_definitions
    from backend.models import (
        DataSource,
        FundamentalMetric,
        InstrumentListing,
        MetricDefinition,
        Security,
        SecurityCorporateAction,
    )
except ImportError:
    from market_data.exchange_universe_sync import ensure_metric_definitions
    from models import (
        DataSource,
        FundamentalMetric,
        InstrumentListing,
        MetricDefinition,
        Security,
        SecurityCorporateAction,
    )

logger = logging.getLogger("lucid.pit_fundamentals")
IST_TZ = ZoneInfo("Asia/Kolkata")

NSE_HOME_URL = "https://www.nseindia.com"
NSE_LEGACY_RESULTS_URL = "https://www.nseindia.com/api/corporates-financial-results"
NSE_INTEGRATED_RESULTS_URL = "https://www.nseindia.com/api/integrated-filing-results"
NSE_XBRL_SOURCE_CODE = "nse_xbrl_pit_filings"

XBRL_CACHE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw", "xbrl"
)

ADDITIONAL_PIT_METRIC_DEFS = [
    ("EPS", "Basic Earnings Per Share", "inr", "Diluted/Basic EPS per filed quarterly XBRL statement"),
    ("NET_PROFIT", "Profit/Loss For Period", "inr", "Quarterly profit or loss after tax"),
    ("REVENUE", "Revenue From Operations", "inr", "Quarterly operating revenue or total bank income"),
    ("NET_WORTH", "Total Shareholders Equity", "inr", "Total equity attributable to owners / capital + reserves"),
    ("TOTAL_DEBT", "Total Borrowings", "inr", "Sum of non-current and current borrowings"),
]

_DURATION_SINGLE_QUARTER_CONTEXTS = {"OneD"}
_INSTANT_BALANCE_SHEET_CONTEXTS = {"OneI"}


def ensure_pit_metric_definitions(db: Session) -> Dict[str, MetricDefinition]:
    """Ensures standard + XBRL point-in-time metric definitions exist in PostgreSQL."""
    existing = ensure_metric_definitions(db)
    added = False
    for code, name, unit, desc in ADDITIONAL_PIT_METRIC_DEFS:
        if code.upper() not in existing:
            rec = MetricDefinition(
                metric_definition_id=uuid.uuid4(),
                metric_code=code,
                metric_name=name,
                unit_code=unit,
                value_kind="numeric",
                description=desc,
                is_active=True,
            )
            db.add(rec)
            db.flush()
            existing[code.upper()] = rec
            added = True
    if added:
        db.commit()
    return existing


def get_or_create_nse_xbrl_data_source(db: Session) -> DataSource:
    """Returns canonical DataSource record for official NSE XBRL point-in-time filings."""
    ds = db.query(DataSource).filter(DataSource.source_code == NSE_XBRL_SOURCE_CODE).first()
    if ds is None:
        ds = DataSource(
            data_source_id=uuid.uuid4(),
            source_code=NSE_XBRL_SOURCE_CODE,
            display_name="NSE Corporate & Integrated XBRL Filings (Point-in-Time)",
            source_type="fundamentals",
            base_url=NSE_HOME_URL,
            is_active=True,
        )
        db.add(ds)
        db.commit()
        db.refresh(ds)
    return ds


def parse_nse_date(raw: Optional[str]) -> Optional[date]:
    """Parses NSE date strings like '31-Dec-2024', '30-SEP-2026', or '2024-12-31'."""
    if not raw:
        return None
    s = str(raw).strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_nse_filing_datetime(raw: Optional[str]) -> Optional[datetime]:
    """Parses NSE filingDate / broadcast_Date into an IST timezone-aware datetime."""
    if not raw:
        return None
    s = re.sub(r"\s+", " ", str(raw).strip())
    for fmt in (
        "%d-%b-%Y %H:%M:%S",
        "%d-%b-%Y %H:%M",
        "%d-%b-%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=IST_TZ)
        except ValueError:
            continue
    return None


def _to_float(raw: Optional[str]) -> Optional[float]:
    """Parse a filing string as float, returning None for blanks, placeholders (`-`, `NA`, `null`), or invalid text."""
    if raw is None:
        return None
    cleaned = str(raw).strip()
    if not cleaned or cleaned in ("-", "NA", "N/A", "null", "None"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_nse_xbrl_bytes(xml_bytes: bytes) -> Dict[str, float]:
    """
    Extracts normalized INR/ratio metrics from a single NSE XBRL XML instance file.
    Strictly uses single-quarter (`OneD`) flow contexts and point-in-time (`OneI`)
    balance-sheet contexts so YTD (`FourD`) cumulative values are never confused
    with quarterly results.
    """
    if not xml_bytes or not xml_bytes.strip().startswith(b"<"):
        return {}

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return {}

    oned: Dict[str, float] = {}
    onei: Dict[str, float] = {}

    for elem in root:
        tag = elem.tag.split("}")[-1]
        ctx = elem.attrib.get("contextRef", "")
        if not ctx:
            continue
        val = _to_float(elem.text)
        if val is None:
            continue
        if ctx in _DURATION_SINGLE_QUARTER_CONTEXTS and tag not in oned:
            oned[tag] = val
        elif ctx in _INSTANT_BALANCE_SHEET_CONTEXTS and tag not in onei:
            onei[tag] = val

    # Revenue: Ind-AS corporate vs Banking schema
    revenue = (
        oned.get("RevenueFromOperations")
        if oned.get("RevenueFromOperations") is not None
        else oned.get("Income")
    )
    if revenue is None:
        revenue = oned.get("InterestEarned")

    # Net Profit: Ind-AS corporate vs Banking schema
    net_profit = (
        oned.get("ProfitLossForPeriod")
        if oned.get("ProfitLossForPeriod") is not None
        else oned.get("ProfitLossForThePeriod")
    )

    # Basic EPS
    eps = None
    for eps_tag in (
        "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
        "BasicEarningsLossPerShareFromContinuingOperations",
        "BasicEarningsPerShareAfterExtraordinaryItems",
        "BasicEarningsPerShareBeforeExtraordinaryItems",
    ):
        if oned.get(eps_tag) is not None:
            eps = oned[eps_tag]
            break

    # Net Worth (Shareholders' Equity) from instant context `OneI`
    net_worth = (
        onei.get("EquityAttributableToOwnersOfParent")
        if onei.get("EquityAttributableToOwnersOfParent") is not None
        else onei.get("Equity")
    )
    if net_worth is None and (
        onei.get("Capital") is not None or onei.get("ReservesAndSurplus") is not None
    ):
        net_worth = float(onei.get("Capital") or 0.0) + float(onei.get("ReservesAndSurplus") or 0.0)

    # Total Borrowings (Debt) from instant context `OneI`
    total_debt: Optional[float] = None
    if onei.get("BorrowingsNoncurrent") is not None or onei.get("BorrowingsCurrent") is not None:
        total_debt = float(onei.get("BorrowingsNoncurrent") or 0.0) + float(
            onei.get("BorrowingsCurrent") or 0.0
        )
    elif onei.get("Borrowings") is not None:
        total_debt = float(onei["Borrowings"])

    metrics: Dict[str, float] = {}
    if revenue is not None:
        metrics["REVENUE"] = float(revenue)
    if net_profit is not None:
        metrics["NET_PROFIT"] = float(net_profit)
    if eps is not None:
        metrics["EPS"] = float(eps)
    if net_worth is not None and net_worth > 0:
        metrics["NET_WORTH"] = float(net_worth)
    if total_debt is not None and total_debt >= 0:
        metrics["TOTAL_DEBT"] = float(total_debt)

    if revenue is not None and revenue > 0 and net_profit is not None:
        metrics["PROFIT_MARGINS"] = round(float(net_profit) / float(revenue), 6)

    # Prefer exact balance-sheet Debt/Equity when borrowings + equity exist; otherwise XBRL ratio tag
    if net_worth is not None and net_worth > 0 and total_debt is not None:
        metrics["DEBT_TO_EQUITY"] = round(float(total_debt) / float(net_worth), 6)
    elif oned.get("DebtEquityRatio") is not None and 0.0 <= float(oned["DebtEquityRatio"]) <= 25.0:
        metrics["DEBT_TO_EQUITY"] = round(float(oned["DebtEquityRatio"]), 6)

    if net_worth is not None and net_worth > 0 and net_profit is not None:
        metrics["ROE"] = round((4.0 * float(net_profit)) / float(net_worth), 6)

    return metrics


class NSEFilingSession:
    """Thin cookie-initialized HTTP session helper for official NSE JSON/XBRL downloads."""

    def __init__(self, timeout: int = 18) -> None:
        """Configure a requests session with browser-like headers for NSE filing downloads."""
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.nseindia.com/",
            }
        )
        self._warmed = False

    def _ensure_cookies(self, force: bool = False) -> None:
        """Warm NSE homepage cookies once (or refresh when `force=True`) before API or XBRL requests."""
        if self._warmed and not force:
            return
        try:
            self.session.get(NSE_HOME_URL, timeout=self.timeout)
            self._warmed = True
        except Exception as exc:
            logger.debug("NSE homepage cookie warmup warning: %s", exc)

    def get_json(self, url: str) -> Any:
        """Fetch JSON from an NSE endpoint, refreshing session cookies once on a 401/403 response."""
        self._ensure_cookies()
        for attempt in range(2):
            resp = self.session.get(url, timeout=self.timeout)
            if resp.status_code in (401, 403) and attempt == 0:
                self._ensure_cookies(force=True)
                time.sleep(0.4)
                continue
            resp.raise_for_status()
            return resp.json()
        return []

    def get_xbrl_bytes(self, xbrl_url: str, use_disk_cache: bool = True) -> Optional[bytes]:
        """Download an NSE XBRL XML filing (using `XBRL_CACHE_DIR` when enabled), returning None if invalid."""
        if not xbrl_url or not str(xbrl_url).startswith("http"):
            return None
        parsed = urlparse(xbrl_url)
        fname = os.path.basename(parsed.path) or f"xbrl_{abs(hash(xbrl_url))}.xml"
        os.makedirs(XBRL_CACHE_DIR, exist_ok=True)
        cache_path = os.path.join(XBRL_CACHE_DIR, fname)

        if use_disk_cache and os.path.exists(cache_path):
            with open(cache_path, "rb") as f:
                cached = f.read()
            if cached.strip().startswith(b"<"):
                return cached

        self._ensure_cookies()
        resp = self.session.get(xbrl_url, timeout=self.timeout)
        if resp.status_code in (401, 403):
            self._ensure_cookies(force=True)
            time.sleep(0.3)
            resp = self.session.get(xbrl_url, timeout=self.timeout)
        if resp.status_code != 200 or not resp.content.strip().startswith(b"<"):
            return None
        if use_disk_cache:
            with open(cache_path, "wb") as f:
                f.write(resp.content)
        return resp.content


def collect_nse_xbrl_filings_list(
    nse_client: NSEFilingSession,
    symbol: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """
    Combines legacy (`corporates-financial-results`) and post-2025 (`integrated-filing-results`)
    filings for `symbol`, deduplicating by `period_end_date` and preferring Consolidated
    audited/unaudited statements over Non-Consolidated statements.
    """
    sym = symbol.strip().upper()
    raw_candidates: List[Dict[str, Any]] = []

    try:
        legacy_rows = nse_client.get_json(
            f"{NSE_LEGACY_RESULTS_URL}?index=equities&symbol={sym}&period=Quarterly"
        )
        if isinstance(legacy_rows, list):
            for row in legacy_rows:
                if not row.get("xbrl"):
                    continue
                ped = parse_nse_date(row.get("toDate"))
                rep_dt = parse_nse_filing_datetime(row.get("filingDate") or row.get("broadCastDate"))
                if not ped or not rep_dt:
                    continue
                is_cons = str(row.get("consolidated") or "").strip().lower() == "consolidated"
                raw_candidates.append(
                    {
                        "symbol": sym,
                        "period_end_date": ped,
                        "reported_at": rep_dt,
                        "is_consolidated": is_cons,
                        "xbrl_url": str(row["xbrl"]).strip(),
                        "origin": "legacy_corporates_api",
                    }
                )
    except Exception as exc:
        logger.debug("Legacy NSE filing fetch failed for %s: %s", sym, exc)

    try:
        integ_payload = nse_client.get_json(
            f"{NSE_INTEGRATED_RESULTS_URL}?index=equities&symbol={sym}"
        )
        integ_rows = (
            integ_payload.get("data", []) if isinstance(integ_payload, dict) else integ_payload
        )
        if isinstance(integ_rows, list):
            for row in integ_rows:
                if not row.get("xbrl"):
                    continue
                row_type = str(row.get("type") or "").lower()
                if row_type and "financial" not in row_type:
                    continue
                ped = parse_nse_date(row.get("qe_Date"))
                rep_dt = parse_nse_filing_datetime(row.get("broadcast_Date"))
                if not ped or not rep_dt:
                    continue
                is_cons = str(row.get("consolidated") or "").strip().lower() == "consolidated"
                raw_candidates.append(
                    {
                        "symbol": sym,
                        "period_end_date": ped,
                        "reported_at": rep_dt,
                        "is_consolidated": is_cons,
                        "xbrl_url": str(row["xbrl"]).strip(),
                        "origin": "integrated_filing_api",
                    }
                )
    except Exception as exc:
        logger.debug("Integrated NSE filing fetch failed for %s: %s", sym, exc)

    # Group by quarter end date; prefer Consolidated and earliest authentic broadcast (or integrated when tied)
    by_quarter: Dict[date, Dict[str, Any]] = {}
    for item in raw_candidates:
        ped = item["period_end_date"]
        if start_date and ped < start_date:
            continue
        if end_date and ped > end_date:
            continue
        existing = by_quarter.get(ped)
        if existing is None:
            by_quarter[ped] = item
            continue
        if item["is_consolidated"] and not existing["is_consolidated"]:
            by_quarter[ped] = item
        elif item["is_consolidated"] == existing["is_consolidated"]:
            if item["origin"] == "integrated_filing_api" and existing["origin"] != "integrated_filing_api":
                by_quarter[ped] = item

    ordered = sorted(by_quarter.values(), key=lambda x: x["period_end_date"])
    return ordered


def upsert_pit_quarterly_metrics(
    db: Session,
    security_id: uuid.UUID,
    period_end_date: date,
    reported_at: datetime,
    metrics: Dict[str, float],
    metric_defs: Dict[str, MetricDefinition],
    data_source_id: uuid.UUID,
    period_type: str = "quarterly",
) -> int:
    """Upserts extracted quarterly XBRL metrics into `fundamental_metrics` with exact `reported_at`."""
    upserted = 0
    now_ts = datetime.now(IST_TZ)
    for m_code, val in metrics.items():
        m_def = metric_defs.get(m_code.upper())
        if not m_def or val is None:
            continue
        existing = (
            db.query(FundamentalMetric)
            .filter(
                FundamentalMetric.security_id == security_id,
                FundamentalMetric.metric_definition_id == m_def.metric_definition_id,
                FundamentalMetric.period_type == period_type,
                FundamentalMetric.period_end_date == period_end_date,
                FundamentalMetric.data_source_id == data_source_id,
            )
            .first()
        )
        if existing:
            existing.metric_value = float(val)
            existing.reported_at = reported_at
            existing.retrieved_at = now_ts
        else:
            db.add(
                FundamentalMetric(
                    fundamental_metric_id=uuid.uuid4(),
                    security_id=security_id,
                    metric_definition_id=m_def.metric_definition_id,
                    data_source_id=data_source_id,
                    period_type=period_type,
                    period_end_date=period_end_date,
                    metric_value=float(val),
                    currency_code="INR",
                    reported_at=reported_at,
                    retrieved_at=now_ts,
                )
            )
        upserted += 1
    return upserted


def sync_pit_fundamentals_for_symbols(
    db: Session,
    symbols: Sequence[str],
    start_date: Optional[date] = date(2020, 1, 1),
    end_date: Optional[date] = None,
    sleep_seconds: float = 0.08,
    nse_client: Optional[NSEFilingSession] = None,
    xbrl_fetcher: Optional[Callable[[str], Optional[bytes]]] = None,
) -> Dict[str, Any]:
    """
    Ingests official NSE quarterly XBRL filings stamped by exact `reported_at`
    for all requested NSE symbols that map to a `Security` in the database.
    """
    metric_defs = ensure_pit_metric_definitions(db)
    data_source = get_or_create_nse_xbrl_data_source(db)
    client = nse_client or NSEFilingSession()

    norm_syms = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
    from backend.models import Exchange, InstrumentListing

    listings = (
        db.query(InstrumentListing)
        .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
        .filter(
            InstrumentListing.symbol.in_(norm_syms),
            Exchange.exchange_code == "NSE",
        )
        .all()
    )
    sec_by_sym = {row.symbol.upper(): row.security_id for row in listings}

    filings_parsed = 0
    metrics_upserted = 0
    symbols_with_filings = 0
    errors: List[Dict[str, str]] = []

    for sym in norm_syms:
        sec_id = sec_by_sym.get(sym)
        if not sec_id:
            continue
        try:
            filings = collect_nse_xbrl_filings_list(
                client, sym, start_date=start_date, end_date=end_date
            )
            if not filings:
                continue
            sym_parsed = 0
            for filing in filings:
                xml_bytes = (
                    xbrl_fetcher(filing["xbrl_url"])
                    if xbrl_fetcher is not None
                    else client.get_xbrl_bytes(filing["xbrl_url"])
                )
                if not xml_bytes:
                    continue
                parsed_metrics = parse_nse_xbrl_bytes(xml_bytes)
                if not parsed_metrics:
                    continue
                cnt = upsert_pit_quarterly_metrics(
                    db=db,
                    security_id=sec_id,
                    period_end_date=filing["period_end_date"],
                    reported_at=filing["reported_at"],
                    metrics=parsed_metrics,
                    metric_defs=metric_defs,
                    data_source_id=data_source.data_source_id,
                    period_type="quarterly",
                )
                metrics_upserted += cnt
                filings_parsed += 1
                sym_parsed += 1
                if sleep_seconds > 0:
                    time.sleep(sleep_seconds)
            if sym_parsed > 0:
                symbols_with_filings += 1
            db.commit()
        except Exception as exc:
            db.rollback()
            errors.append({"symbol": sym, "error": str(exc)})

    return {
        "status": "completed",
        "symbols_requested": len(norm_syms),
        "symbols_synced": symbols_with_filings,
        "filings_parsed": filings_parsed,
        "metrics_upserted": metrics_upserted,
        "errors": errors,
        "source_code": NSE_XBRL_SOURCE_CODE,
    }


def get_pit_fundamentals_as_of(
    db: Session,
    security_ids: Iterable[uuid.UUID],
    as_of_date: date,
    price_by_sec: Optional[Dict[uuid.UUID, float]] = None,
) -> Dict[uuid.UUID, Dict[str, Any]]:
    """
    Computes strictly Point-in-Time fundamental metrics for `security_ids` using ONLY
    quarterly filings with `reported_at <= as_of_date 15:30 IST`.

    Computes trailing 4-quarter (TTM) Net Profit, TTM Revenue, TTM EPS, latest filed
    Net Worth & Debt/Equity, PIT ROE, PIT Net Margin, YoY Revenue Growth, and PIT P/E
    using `price_by_sec` at `as_of_date`. Never falls back to un-stamped TTM rows.
    """
    sec_list = list({s for s in security_ids if s is not None})
    if not sec_list:
        return {}

    cutoff_dt = datetime.combine(as_of_date, dt_time(15, 30, 0), tzinfo=IST_TZ)

    rows = (
        db.query(
            FundamentalMetric.security_id,
            MetricDefinition.metric_code,
            FundamentalMetric.period_end_date,
            FundamentalMetric.reported_at,
            FundamentalMetric.metric_value,
        )
        .join(
            MetricDefinition,
            FundamentalMetric.metric_definition_id == MetricDefinition.metric_definition_id,
        )
        .filter(
            FundamentalMetric.security_id.in_(sec_list),
            FundamentalMetric.period_type == "quarterly",
            FundamentalMetric.reported_at.isnot(None),
            FundamentalMetric.reported_at <= cutoff_dt,
        )
        .order_by(
            FundamentalMetric.security_id.asc(),
            FundamentalMetric.period_end_date.asc(),
            FundamentalMetric.reported_at.asc(),
        )
        .all()
    )

    # Load corporate SPLIT/BONUS ratios per security (deduped by ex_date so dual-listed
    # NSE+BSE securities never double-count the same split) to align unadjusted XBRL EPS
    # with split-adjusted yfinance close prices when computing historical PIT P/E.
    splits_by_sec: Dict[uuid.UUID, List[Tuple[date, float]]] = {}
    try:
        split_rows = (
            db.query(
                InstrumentListing.security_id,
                SecurityCorporateAction.ex_date,
                SecurityCorporateAction.split_ratio,
                SecurityCorporateAction.action_type,
            )
            .join(InstrumentListing, InstrumentListing.listing_id == SecurityCorporateAction.listing_id)
            .filter(
                InstrumentListing.security_id.in_(sec_list),
                SecurityCorporateAction.action_type.in_(("SPLIT", "BONUS")),
                SecurityCorporateAction.split_ratio.isnot(None),
                SecurityCorporateAction.split_ratio > 0,
            )
            .order_by(SecurityCorporateAction.ex_date.asc())
            .all()
        )
        seen_sec_dates: set[Tuple[uuid.UUID, date]] = set()
        for s_id, ex_dt, s_ratio, _a_type in split_rows:
            if s_ratio is None:
                continue
            r_val = float(s_ratio)
            if r_val <= 0 or abs(r_val - 1.0) < 1e-6:
                continue
            dedup_k = (s_id, ex_dt)
            if dedup_k in seen_sec_dates:
                continue
            seen_sec_dates.add(dedup_k)
            splits_by_sec.setdefault(s_id, []).append((ex_dt, r_val))
    except Exception as split_exc:
        logger.debug("PIT split-ratio lookup skipped: %s", split_exc)
        splits_by_sec = {}

    def _split_adj_factor(sec_uuid: uuid.UUID, period_end: date) -> float:
        """Cumulative post-period split factor converting unadjusted XBRL EPS to split-adjusted price basis."""
        factor = 1.0
        for ex_dt, ratio in splits_by_sec.get(sec_uuid, []):
            if ex_dt > period_end:
                factor *= ratio
        return factor if factor > 0 else 1.0

    # Group -> {sec_id: {metric_code: {period_end_date: (reported_at, val)}}}
    grouped: Dict[uuid.UUID, Dict[str, Dict[date, Tuple[datetime, float]]]] = {}
    for sec_id, m_code, ped, rep_at, val in rows:
        if sec_id not in grouped:
            grouped[sec_id] = {}
        m_key = str(m_code).upper()
        if m_key not in grouped[sec_id]:
            grouped[sec_id][m_key] = {}
        prev = grouped[sec_id][m_key].get(ped)
        if prev is None or (rep_at and prev[0] and rep_at >= prev[0]):
            grouped[sec_id][m_key][ped] = (rep_at, float(val))

    out: Dict[uuid.UUID, Dict[str, Any]] = {}
    for sec_id, m_map in grouped.items():
        # Latest known filing timestamp strictly <= cutoff
        all_reps = [
            rep for qmap in m_map.values() for (rep, _) in qmap.values() if rep is not None
        ]
        if not all_reps:
            continue
        latest_reported_at = max(all_reps)

        def _ordered_series(code: str) -> List[Tuple[date, float]]:
            """Returns chronologically sorted quarterly values for one XBRL metric code."""
            qmap = m_map.get(code, {})
            return sorted(((ped, pair[1]) for ped, pair in qmap.items()), key=lambda x: x[0])

        np_series = _ordered_series("NET_PROFIT")
        rev_series = _ordered_series("REVENUE")
        eps_series = _ordered_series("EPS")
        nw_series = _ordered_series("NET_WORTH")
        debt_series = _ordered_series("TOTAL_DEBT")
        de_series = _ordered_series("DEBT_TO_EQUITY")
        roe_series = _ordered_series("ROE")
        pm_series = _ordered_series("PROFIT_MARGINS")

        ttm_net_profit: Optional[float] = None
        if np_series:
            last4 = np_series[-4:]
            ttm_net_profit = sum(v for _, v in last4) * (4.0 / len(last4))

        ttm_revenue: Optional[float] = None
        if rev_series:
            last4_rev = rev_series[-4:]
            ttm_revenue = sum(v for _, v in last4_rev) * (4.0 / len(last4_rev))

        ttm_eps: Optional[float] = None
        eps_split_adjusted = False
        if eps_series:
            last4_eps = eps_series[-4:]
            adj_vals: List[float] = []
            for ped, raw_eps in last4_eps:
                s_factor = _split_adj_factor(sec_id, ped)
                if abs(s_factor - 1.0) > 1e-6:
                    eps_split_adjusted = True
                adj_vals.append(raw_eps / s_factor)
            ttm_eps = sum(adj_vals) * (4.0 / len(adj_vals))

        latest_net_worth = nw_series[-1][1] if nw_series else None
        latest_total_debt = debt_series[-1][1] if debt_series else None

        roe: Optional[float] = None
        if ttm_net_profit is not None and latest_net_worth is not None and latest_net_worth > 0:
            roe = ttm_net_profit / latest_net_worth
        elif roe_series:
            roe = roe_series[-1][1]

        debt_to_equity: Optional[float] = None
        if latest_total_debt is not None and latest_net_worth is not None and latest_net_worth > 0:
            debt_to_equity = latest_total_debt / latest_net_worth
        elif de_series:
            debt_to_equity = de_series[-1][1]

        profit_margins: Optional[float] = None
        if ttm_net_profit is not None and ttm_revenue is not None and ttm_revenue > 0:
            profit_margins = ttm_net_profit / ttm_revenue
        elif pm_series:
            profit_margins = pm_series[-1][1]

        revenue_growth: Optional[float] = None
        if len(rev_series) >= 5 and rev_series[-5][1] > 0:
            revenue_growth = (rev_series[-1][1] - rev_series[-5][1]) / rev_series[-5][1]

        pe: Optional[float] = None
        if price_by_sec and sec_id in price_by_sec and ttm_eps is not None and ttm_eps > 0:
            pe = float(price_by_sec[sec_id]) / ttm_eps

        quarters_count = max(
            len(np_series),
            len(rev_series),
            len(eps_series),
            len(roe_series),
        )
        out[sec_id] = {
            "roe": round(roe, 6) if roe is not None else None,
            "pe": round(pe, 4) if pe is not None else None,
            "debt_to_equity": round(debt_to_equity, 6) if debt_to_equity is not None else None,
            "profit_margins": round(profit_margins, 6) if profit_margins is not None else None,
            "revenue_growth": round(revenue_growth, 6) if revenue_growth is not None else None,
            "ttm_eps": round(ttm_eps, 4) if ttm_eps is not None else None,
            "ttm_net_profit": round(ttm_net_profit, 2) if ttm_net_profit is not None else None,
            "ttm_revenue": round(ttm_revenue, 2) if ttm_revenue is not None else None,
            "latest_net_worth": round(latest_net_worth, 2) if latest_net_worth is not None else None,
            "latest_reported_at": latest_reported_at.isoformat(),
            "quarters_available": quarters_count,
            "eps_split_adjusted": eps_split_adjusted,
            "pe_basis": (
                "SPLIT_ADJUSTED_TTM_EPS"
                if eps_split_adjusted
                else ("UNADJUSTED_NO_SPLITS_IN_DB" if sec_id not in splits_by_sec else "NO_POST_PERIOD_SPLITS")
            ),
            "source_mode": "nse_xbrl_pit",
        }

    return out
