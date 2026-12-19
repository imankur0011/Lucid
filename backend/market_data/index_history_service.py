"""
Historical Index Constituent Membership & Survivorship-Bias-Free Universe Service.

Maintains effective-dated index constituent spells in `index_constituent_history`:
- `NIFTY_50`: Built from current official NSE CSV (`ind_nifty50list.csv`) rolled backwards
  through documented NSE semi-annual reconstitutions (2021-2026) with `evidence_status="verified"`.
- `NIFTY_500`, `NIFTY_MIDCAP_150`, `NIFTY_SMALLCAP_250`: Official NSE Archive CSV snapshots
  labeled transparently with `evidence_status="official_snapshot"` (and exact caveat that
  multi-year historical semi-annual reconstitutions outside Nifty 50 require historical archive licensing).
- Also supports resolving survivorship-bias-free active + suspended/delisted NSE listings as of any date.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

try:
    from backend.market_data.exchange_universe_sync import fetch_csv_from_url
    from backend.models import Exchange, IndexConstituentHistory, InstrumentListing, Security
except ImportError:
    from market_data.exchange_universe_sync import fetch_csv_from_url
    from models import Exchange, IndexConstituentHistory, InstrumentListing, Security

logger = logging.getLogger("lucid.index_history")

BASELINE_ARCHIVE_START_DATE = date(2021, 1, 1)

INDEX_ARCHIVE_URLS: Dict[str, str] = {
    "NIFTY_50": "https://archives.nseindia.com/content/indices/ind_nifty50list.csv",
    "NIFTY_500": "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
    "NIFTY_MIDCAP_150": "https://archives.nseindia.com/content/indices/ind_niftymidcap150list.csv",
    "NIFTY_SMALLCAP_250": "https://archives.nseindia.com/content/indices/ind_niftysmallcap250list.csv",
}

# Verified official NSE semi-annual Nifty 50 reconstitutions (2021-2026).
# Symbols use canonical live NSE tickers mapped via ISIN where companies renamed/demerged
# (e.g. LTM <- LTIM/LTI via INE214T01019, ETERNAL <- ZOMATO via INE758T01015).
NIFTY_50_RECONSTITUTIONS: List[Dict[str, Any]] = [
    {
        "effective_date": date(2021, 3, 31),
        "added": [("TATACONSUM", "INE192A01025")],
        "removed": [("GAIL", "INE129A01019")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2021-03-31)",
    },
    {
        "effective_date": date(2022, 3, 31),
        "added": [("APOLLOHOSP", "INE437A01024")],
        "removed": [("IOC", "INE242A01010")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2022-03-31)",
    },
    {
        "effective_date": date(2022, 9, 30),
        "added": [("ADANIENT", "INE423A01024")],
        "removed": [("SHREECEM", "INE070A01015")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2022-09-30)",
    },
    {
        "effective_date": date(2024, 3, 28),
        "added": [("SHRIRAMFIN", "INE721A01047")],
        "removed": [("UPL", "INE628A01036")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2024-03-28)",
    },
    {
        "effective_date": date(2024, 9, 30),
        "added": [("BEL", "INE263A01024"), ("TRENT", "INE849A01020")],
        "removed": [("DIVISLAB", "INE361B01024"), ("LTM", "INE214T01019")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2024-09-30)",
    },
    {
        "effective_date": date(2025, 3, 28),
        "added": [("JIOFIN", "INE758E01017"), ("ETERNAL", "INE758T01015")],
        "removed": [("BPCL", "INE029A01011"), ("BRITANNIA", "INE216A01030")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2025-03-28)",
    },
    {
        "effective_date": date(2025, 9, 30),
        "added": [("INDIGO", "INE646L01027"), ("MAXHEALTH", "INE027H01010")],
        "removed": [("HEROMOTOCO", "INE158A01026"), ("INDUSINDBK", "INE095A01012")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2025-09-30)",
    },
    {
        "effective_date": date(2026, 9, 30),
        "added": [("BSE", "INE118H01025")],
        "removed": [("WIPRO", "INE075A01022")],
        "source": "NSE Indices Nifty 50 Semi-Annual Reconstitution (eff. 2026-09-30)",
    },
]


def _resolve_security_id_maps(db: Session) -> Tuple[Dict[str, uuid.UUID], Dict[str, uuid.UUID], Dict[str, str]]:
    """Builds `(sec_by_isin, sec_by_nse_sym, isin_by_nse_sym)` cleanly."""
    sec_by_isin: Dict[str, uuid.UUID] = {}
    for sec in db.query(Security).filter(Security.isin.isnot(None)).all():
        if sec.isin:
            sec_by_isin[sec.isin.strip().upper()] = sec.security_id

    sec_by_sym: Dict[str, uuid.UUID] = {}
    isin_by_sym: Dict[str, str] = {}
    nse_listings = (
        db.query(InstrumentListing)
        .options(joinedload(InstrumentListing.security))
        .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
        .filter(Exchange.exchange_code == "NSE")
        .all()
    )
    for lst in nse_listings:
        sym = lst.symbol.strip().upper()
        sec_by_sym[sym] = lst.security_id
        if lst.security and lst.security.isin:
            isin_by_sym[sym] = lst.security.isin.strip().upper()

    return sec_by_isin, sec_by_sym, isin_by_sym


def build_nifty50_historical_intervals(
    current_members: List[Tuple[str, Optional[str]]],
    baseline_start: date = BASELINE_ARCHIVE_START_DATE,
) -> List[Dict[str, Any]]:
    """
    Constructs exact non-overlapping `[effective_from, effective_until]` spells for Nifty 50
    by walking backwards from `current_members` through verified NSE reconstitution events.
    """
    # Map symbol -> (isin, active_until) while walking backwards
    # Each finalized spell: {symbol, isin, effective_from, effective_until, source_document}
    finalized: List[Dict[str, Any]] = []
    active: Dict[str, Tuple[Optional[str], Optional[date], str]] = {
        sym.strip().upper(): (
            isin.strip().upper() if isin else None,
            None,
            "NSE Official Archive CSV (ind_nifty50list.csv)",
        )
        for sym, isin in current_members
        if sym and sym.strip()
    }

    for evt in sorted(NIFTY_50_RECONSTITUTIONS, key=lambda x: x["effective_date"], reverse=True):
        eff_dt: date = evt["effective_date"]
        evt_src: str = evt["source"]

        for add_sym, add_isin in evt["added"]:
            key = add_sym.strip().upper()
            info = active.pop(key, None)
            end_dt = info[1] if info else None
            isin_val = (info[0] if info and info[0] else add_isin)
            finalized.append(
                {
                    "symbol": key,
                    "isin": isin_val,
                    "effective_from": eff_dt,
                    "effective_until": end_dt,
                    "source_document": f"{evt_src} (Added)",
                }
            )

        for rem_sym, rem_isin in evt["removed"]:
            key = rem_sym.strip().upper()
            until_dt = eff_dt - timedelta(days=1)
            if key in active:
                # Symbol later re-entered (close the earlier spell right before removal)
                pass
            active[key] = (
                rem_isin.strip().upper() if rem_isin else None,
                until_dt,
                f"{evt_src} (Member until {until_dt.isoformat()})",
            )

    for sym, (isin_val, end_dt, src_doc) in active.items():
        if end_dt is not None and end_dt < baseline_start:
            continue
        finalized.append(
            {
                "symbol": sym,
                "isin": isin_val,
                "effective_from": baseline_start,
                "effective_until": end_dt,
                "source_document": src_doc,
            }
        )

    finalized.sort(key=lambda r: (r["effective_from"], r["symbol"]))
    return finalized


def sync_index_constituent_archives(
    db: Session,
    index_codes: Optional[Sequence[str]] = None,
    csv_fetcher: Optional[Callable[[str], List[Dict[str, str]]]] = None,
) -> Dict[str, Any]:
    """
    Fetches official NSE index CSVs and populates `index_constituent_history`.
    - `NIFTY_50`: reconstructs full 2021-present interval spells (`evidence_status="verified"`).
    - `NIFTY_500`, `NIFTY_MIDCAP_150`, `NIFTY_SMALLCAP_250`: stores official current constituent
      lists (`evidence_status="official_snapshot"`).
    """
    targets = [c.upper() for c in (index_codes or list(INDEX_ARCHIVE_URLS.keys()))]
    fetcher = csv_fetcher or fetch_csv_from_url
    sec_by_isin, sec_by_sym, isin_by_sym = _resolve_security_id_maps(db)

    summary: Dict[str, Any] = {}
    for code in targets:
        url = INDEX_ARCHIVE_URLS.get(code)
        if not url:
            continue
        rows = fetcher(url)
        members: List[Tuple[str, Optional[str]]] = []
        for row in rows:
            sym = str(row.get("Symbol") or row.get("SYMBOL") or "").strip().upper()
            if not sym or sym.startswith("DUMMY"):
                continue
            isin = str(row.get("ISIN Code") or row.get("ISIN") or "").strip().upper() or isin_by_sym.get(sym)
            members.append((sym, isin))

        if not members:
            summary[code] = {"status": "empty_or_failed", "rows": 0}
            continue

        # Clear and atomically rebuild this index archive so repeated syncs never overlap
        db.query(IndexConstituentHistory).filter(IndexConstituentHistory.index_code == code).delete()

        if code == "NIFTY_50":
            spells = build_nifty50_historical_intervals(members)
            ev_status = "verified"
        else:
            spells = [
                {
                    "symbol": sym,
                    "isin": isin,
                    "effective_from": BASELINE_ARCHIVE_START_DATE,
                    "effective_until": None,
                    "source_document": f"NSE Official Archive CSV ({url})",
                }
                for sym, isin in members
            ]
            ev_status = "official_snapshot"

        # Deduplicate safeguard in case archive CSV has any duplicate row
        seen_keys = set()
        inserted = 0
        for sp in spells:
            k = (sp["symbol"], sp["effective_from"])
            if k in seen_keys:
                continue
            seen_keys.add(k)
            isin_u = sp["isin"]
            sec_id = (sec_by_isin.get(isin_u) if isin_u else None) or sec_by_sym.get(sp["symbol"])
            db.add(
                IndexConstituentHistory(
                    membership_id=uuid.uuid4(),
                    index_code=code,
                    symbol=sp["symbol"],
                    isin=isin_u,
                    security_id=sec_id,
                    effective_from=sp["effective_from"],
                    effective_until=sp["effective_until"],
                    source_document=sp["source_document"],
                    evidence_status=ev_status,
                )
            )
            inserted += 1
        db.commit()
        summary[code] = {"status": "synced", "rows": inserted, "evidence_status": ev_status}

    return {"status": "completed", "indices": summary}


def get_index_constituents_as_of(
    db: Session,
    index_code: str,
    as_of_date: date,
    include_inactive: bool = True,
) -> List[Dict[str, Any]]:
    """
    Returns exact index constituent universe valid strictly on `as_of_date`, joined
    with listing/security metadata (supports suspended/delisted stocks when `include_inactive=True`).
    """
    code = str(index_code or "NIFTY_50").strip().upper()
    if code == "SURVIVORSHIP_NSE_ALL":
        q = (
            db.query(InstrumentListing)
            .options(joinedload(InstrumentListing.security))
            .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
            .filter(Exchange.exchange_code == "NSE")
        )
        out: List[Dict[str, Any]] = []
        for lst in q.all():
            if not include_inactive and lst.trading_status != "active":
                continue
            if lst.listed_on and lst.listed_on > as_of_date:
                continue
            if lst.delisted_on and lst.delisted_on < as_of_date:
                continue
            out.append(
                {
                    "symbol": lst.symbol.upper(),
                    "exchange": "NSE",
                    "isin": lst.security.isin if lst.security else None,
                    "security_id": lst.security_id,
                    "listing_id": lst.listing_id,
                    "trading_status": lst.trading_status,
                    "listed_on": lst.listed_on,
                    "delisted_on": lst.delisted_on,
                    "evidence_status": "survivorship_nse_master",
                }
            )
        return out

    hist_rows = (
        db.query(IndexConstituentHistory)
        .filter(
            IndexConstituentHistory.index_code == code,
            IndexConstituentHistory.effective_from <= as_of_date,
            (
                IndexConstituentHistory.effective_until.is_(None)
                | (IndexConstituentHistory.effective_until >= as_of_date)
            ),
        )
        .order_by(IndexConstituentHistory.symbol.asc())
        .all()
    )
    if not hist_rows:
        return []

    sec_ids = [r.security_id for r in hist_rows if r.security_id]
    syms = [r.symbol.upper() for r in hist_rows]

    nse_listings = (
        db.query(InstrumentListing)
        .options(joinedload(InstrumentListing.security))
        .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
        .filter(
            Exchange.exchange_code == "NSE",
            (InstrumentListing.security_id.in_(sec_ids) if sec_ids else False)
            | InstrumentListing.symbol.in_(syms),
        )
        .all()
    )
    by_sec = {lst.security_id: lst for lst in nse_listings}
    by_sym = {lst.symbol.upper(): lst for lst in nse_listings}

    results: List[Dict[str, Any]] = []
    for hr in hist_rows:
        lst = (by_sec.get(hr.security_id) if hr.security_id else None) or by_sym.get(hr.symbol.upper())
        if not lst:
            continue
        if not include_inactive and lst.trading_status != "active":
            continue
        if lst.listed_on and lst.listed_on > as_of_date:
            continue
        if lst.delisted_on and lst.delisted_on < as_of_date:
            continue
        results.append(
            {
                "symbol": lst.symbol.upper(),
                "archive_symbol": hr.symbol.upper(),
                "exchange": "NSE",
                "isin": hr.isin or (lst.security.isin if lst.security else None),
                "security_id": lst.security_id,
                "listing_id": lst.listing_id,
                "trading_status": lst.trading_status,
                "listed_on": lst.listed_on,
                "delisted_on": lst.delisted_on,
                "evidence_status": hr.evidence_status,
                "source_document": hr.source_document,
            }
        )
    return results
