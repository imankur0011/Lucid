"""
Automated National Stock Exchange (NSE) & Bombay Stock Exchange (BSE) Universe Sync Service.
Fetches official exchange master lists directly from NSE/BSE feeds (e.g. Nifty 500, full NSE equity master),
creates normalized Company, Sector, Industry, Security, and Listing records,
and populates market prices for deterministic algorithmic optimization.
"""

import re
import os
import io
import csv
import uuid
import zlib
import urllib.request
import urllib.parse
import requests
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional, Set
from sqlalchemy.orm import Session

try:
    from backend.database import SessionLocal
    from backend.models import (
        Exchange,
        Sector,
        Industry,
        Company,
        CompanyIndustry,
        Security,
        InstrumentListing,
        MarketPrice,
        DataSource,
        MetricDefinition,
        FundamentalMetric,
    )
    from backend.portfolio_engine.factors import get_equity_factors
except ImportError:
    from database import SessionLocal
    from models import (
        Exchange,
        Sector,
        Industry,
        Company,
        CompanyIndustry,
        Security,
        InstrumentListing,
        MarketPrice,
        DataSource,
        MetricDefinition,
        FundamentalMetric,
    )
    from portfolio_engine.factors import get_equity_factors

NSE_EXCHANGE_ID = uuid.UUID("30000000-0000-4000-8000-000000000002")
BSE_EXCHANGE_ID = uuid.UUID("30000000-0000-4000-8000-000000000003")

NIFTY_500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
NSE_FULL_EQUITIES_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"

# Map NSE Industry classifications to primary macro economic sectors
INDUSTRY_TO_SECTOR_MAP = {
    "Financial Services": ("FINANCIALS", "Banking & Financial Services"),
    "Banks": ("FINANCIALS", "Banking & Financial Services"),
    "Banking": ("FINANCIALS", "Banking & Financial Services"),
    "NBFC": ("FINANCIALS", "Banking & Financial Services"),
    "Insurance": ("FINANCIALS", "Banking & Financial Services"),
    "Capital Markets": ("FINANCIALS", "Banking & Financial Services"),
    "Capital Goods": ("INFRA", "Infrastructure & Capital Goods"),
    "Construction Materials": ("INFRA", "Infrastructure & Capital Goods"),
    "Construction": ("INFRA", "Infrastructure & Capital Goods"),
    "Cement & Cement Products": ("INFRA", "Infrastructure & Capital Goods"),
    "Engineering": ("INFRA", "Infrastructure & Capital Goods"),
    "Power": ("POWER", "Power & Utilities"),
    "Utilities": ("POWER", "Power & Utilities"),
    "Renewable Energy": ("POWER", "Power & Utilities"),
    "Information Technology": ("TECH", "Information Technology"),
    "IT - Software": ("TECH", "Information Technology"),
    "IT - Services": ("TECH", "Information Technology"),
    "Healthcare": ("HEALTH", "Healthcare & Pharmaceuticals"),
    "Pharmaceuticals": ("HEALTH", "Healthcare & Pharmaceuticals"),
    "Pharmaceuticals & Biotechnology": ("HEALTH", "Healthcare & Pharmaceuticals"),
    "Healthcare Services": ("HEALTH", "Healthcare & Pharmaceuticals"),
    "Fast Moving Consumer Goods": ("FMCG", "Fast Moving Consumer Goods"),
    "FMCG": ("FMCG", "Fast Moving Consumer Goods"),
    "Food & Beverages": ("FMCG", "Fast Moving Consumer Goods"),
    "Automobile and Auto Components": ("AUTO", "Automotive"),
    "Automobiles": ("AUTO", "Automotive"),
    "Auto Components": ("AUTO", "Automotive"),
    "Consumer Durables": ("CONSUMER", "Consumer Discretionary"),
    "Consumer Services": ("CONSUMER", "Consumer Discretionary"),
    "Retailing": ("CONSUMER", "Consumer Discretionary"),
    "Hospitality": ("CONSUMER", "Consumer Discretionary"),
    "Oil Gas & Consumable Fuels": ("ENERGY", "Energy & Petrochemicals"),
    "Oil, Gas & Consumable Fuels": ("ENERGY", "Energy & Petrochemicals"),
    "Petroleum Products": ("ENERGY", "Energy & Petrochemicals"),
    "Metals & Mining": ("METALS", "Metals & Mining"),
    "Ferrous Metals": ("METALS", "Metals & Mining"),
    "Non - Ferrous Metals": ("METALS", "Metals & Mining"),
    "Chemicals": ("CHEMICALS", "Specialty Chemicals"),
    "Fertilizers": ("CHEMICALS", "Specialty Chemicals"),
    "Agrochemicals": ("CHEMICALS", "Specialty Chemicals"),
    "Telecommunication": ("TELECOM", "Telecommunications"),
    "Telecom": ("TELECOM", "Telecommunications"),
    "Services": ("SERVICES", "Services & Logistics"),
    "Transport Services": ("SERVICES", "Services & Logistics"),
    "Logistics": ("SERVICES", "Services & Logistics"),
    "Realty": ("REALTY", "Real Estate & Infrastructure"),
    "Real Estate": ("REALTY", "Real Estate & Infrastructure"),
    "Textiles": ("CONSUMER", "Consumer Discretionary"),
    "Apparel": ("CONSUMER", "Consumer Discretionary"),
    "Forest Materials": ("CONSUMER", "Consumer Discretionary"),
    "Paper & Forest Products": ("CONSUMER", "Consumer Discretionary"),
    "Media Entertainment & Publication": ("CONSUMER", "Consumer Discretionary"),
    "Media": ("CONSUMER", "Consumer Discretionary"),
    "Diversified": ("GENERAL", "General"),
}


CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")
BSE_SCRIP_MASTER_URL = "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w?Group=&Scripcode=&industry=&segment=Equity&status=Active"


def fetch_csv_from_url_with_meta(url: str, timeout: int = 25) -> tuple[List[Dict[str, str]], bool, str]:
    """
    Fetches CSV content from official exchange archive using browser-like headers.
    Returns (rows, is_live_download, source_note) so callers never treat offline cache
    fallbacks as authoritative live snapshots for destructive transitions like delisting.
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported exchange feed URL scheme: {parsed.scheme}")
    parsed_path = parsed.path
    filename = os.path.basename(parsed_path) or f"cached_{zlib.crc32(url.encode('utf-8'))}.csv"
    cache_path = os.path.join(CACHE_DIR, filename)

    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        content = resp.content.decode("utf-8-sig", errors="replace")
        try:
            with open(cache_path, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception:
            pass
        reader = csv.DictReader(io.StringIO(content))
        return list(reader), True, "live_exchange_download"
    except Exception as exc:
        if os.path.exists(cache_path):
            with open(cache_path, "r", encoding="utf-8") as f:
                content = f.read()
            reader = csv.DictReader(io.StringIO(content))
            return list(reader), False, f"local_cache_fallback ({type(exc).__name__})"
        raise exc


def fetch_csv_from_url(url: str, timeout: int = 25) -> List[Dict[str, str]]:
    """Backwards-compatible CSV loader returning only parsed row dicts."""
    rows, _is_live, _note = fetch_csv_from_url_with_meta(url, timeout=timeout)
    return rows


def _populate_missing_listing_prices(
    db: Session,
    data_source: DataSource,
    lookback_days: int = 35,
    stale_days: int = 7,
) -> int:
    """
    Populates baseline OHLCV daily price series using deterministic geometric random walk
    for any active listing that lacks fresh quotes within `stale_days`.
    Uses bulk batch insertion for millisecond execution across 2,600+ listings.
    """
    # Always tag synthetic baseline walk prices under dedicated simulated source, never live NSE feed
    sim_ds = db.query(DataSource).filter(DataSource.source_code == "simulated_baseline_prices").first()
    if not sim_ds:
        sim_ds = DataSource(
            data_source_id=uuid.uuid4(),
            source_code="simulated_baseline_prices",
            display_name="Simulated Baseline OHLCV Seed (Dev/Offline Fallback)",
            source_type="internal",
            is_active=True,
        )
        db.add(sim_ds)
        db.flush()

    today = date.today()
    window_start = today - timedelta(days=lookback_days)
    fresh_cutoff = today - timedelta(days=stale_days)

    fresh_listing_ids = {
        row[0]
        for row in db.query(MarketPrice.listing_id)
        .filter(MarketPrice.price_date >= fresh_cutoff)
        .distinct()
        .all()
    }

    existing_keys = set(
        db.query(MarketPrice.listing_id, MarketPrice.price_date)
        .filter(
            MarketPrice.price_date >= window_start,
            MarketPrice.data_source_id == sim_ds.data_source_id,
        )
        .all()
    )

    all_active_listings = (
        db.query(InstrumentListing)
        .filter(InstrumentListing.trading_status == "active")
        .all()
    )

    missing_listing_ids = [
        lst.listing_id for lst in all_active_listings if lst.listing_id not in fresh_listing_ids
    ]
    latest_close_by_listing: Dict[Any, float] = {}
    if missing_listing_ids:
        from sqlalchemy import func as sa_func
        max_dt_subq = (
            db.query(
                MarketPrice.listing_id,
                sa_func.max(MarketPrice.price_date).label("max_dt"),
            )
            .filter(MarketPrice.listing_id.in_(missing_listing_ids))
            .group_by(MarketPrice.listing_id)
            .subquery()
        )
        for lid, p_close in (
            db.query(MarketPrice.listing_id, MarketPrice.close_price)
            .join(
                max_dt_subq,
                (MarketPrice.listing_id == max_dt_subq.c.listing_id)
                & (MarketPrice.price_date == max_dt_subq.c.max_dt),
            )
            .all()
        ):
            if lid not in latest_close_by_listing and p_close is not None:
                latest_close_by_listing[lid] = float(p_close)

    prices_created = 0
    batch: List[MarketPrice] = []

    for listing in all_active_listings:
        if listing.listing_id in fresh_listing_ids:
            continue

        sym = listing.symbol
        sym_crc = zlib.crc32(sym.encode("utf-8"))
        base_p = latest_close_by_listing.get(listing.listing_id) or (50.0 + (sym_crc % 4500))
        daily_p = float(base_p)
        vol = 100000 + (sym_crc % 500000)

        for d_offset in range(lookback_days, -1, -1):
            p_date = today - timedelta(days=d_offset)
            if p_date.weekday() >= 5:  # Skip weekends
                continue
            if (listing.listing_id, p_date) in existing_keys:
                continue
            step_crc = zlib.crc32(f"{sym}_{p_date}".encode("utf-8"))
            noise = ((step_crc % 100) - 48) / 1000.0
            daily_p = max(5.0, round(daily_p * (1.0 + noise), 2))

            batch.append(
                MarketPrice(
                    market_price_id=uuid.uuid4(),
                    listing_id=listing.listing_id,
                    data_source_id=sim_ds.data_source_id,
                    price_date=p_date,
                    open_price=round(daily_p * 0.995, 2),
                    high_price=round(daily_p * 1.015, 2),
                    low_price=round(daily_p * 0.990, 2),
                    close_price=daily_p,
                    adjusted_close_price=daily_p,
                    volume=vol,
                    currency_code="INR",
                )
            )
            prices_created += 1

        if len(batch) >= 3000:
            db.bulk_save_objects(batch)
            db.commit()
            batch.clear()

    if batch:
        db.bulk_save_objects(batch)
        db.commit()

    return prices_created


def sync_nifty500_universe(db: Session, populate_prices: bool = True) -> Dict[str, Any]:
    """
    Downloads the official Nifty 500 company master from NSE,
    maps 500+ listed enterprises into normalized DB entities,
    and ensures fresh prices exist for portfolio optimization.
    """
    rows = fetch_csv_from_url(NIFTY_500_URL)
    if not rows:
        raise ValueError("Failed to fetch Nifty 500 records from NSE archive")

    # 1. Ensure NSE Exchange exists
    exchange = db.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
    if not exchange:
        exchange = Exchange(
            exchange_id=NSE_EXCHANGE_ID,
            exchange_code="NSE",
            exchange_name="National Stock Exchange of India",
            country_code="IN",
            currency_code="INR",
        )
        db.add(exchange)
        db.flush()

    # 2. Cache existing Sectors, Industries, Companies, Securities, and Listings
    existing_sectors = {s.sector_name.upper(): s for s in db.query(Sector).all()}
    existing_industries = {i.industry_name.upper(): i for i in db.query(Industry).all()}
    existing_securities_isin = {s.isin: s for s in db.query(Security).filter(Security.isin.isnot(None)).all()}
    existing_listings = {l.symbol.upper(): l for l in db.query(InstrumentListing).filter(InstrumentListing.exchange_id == exchange.exchange_id).all()}

    # Ensure Data Source
    data_source = db.query(DataSource).filter(DataSource.source_code == "nse_official_feed").first()
    if not data_source:
        data_source = DataSource(
            data_source_id=uuid.uuid4(),
            source_code="nse_official_feed",
            display_name="Official National Stock Exchange (NSE) Daily Feed",
            source_type="market_data",
            is_active=True,
        )
        db.add(data_source)
        db.flush()

    companies_added = 0
    securities_added = 0
    listings_added = 0
    new_listings_for_pricing = []

    today = date.today()
    start_date = today - timedelta(days=35)

    for r in rows:
        symbol = (r.get("Symbol") or "").strip().upper()
        company_name = (r.get("Company Name") or "").strip()
        industry_raw = (r.get("Industry") or "Diversified").strip()
        isin = (r.get("ISIN Code") or "").strip()

        if not symbol or not company_name:
            continue

        # Map to macro sector
        sec_code, sec_name = INDUSTRY_TO_SECTOR_MAP.get(industry_raw, ("GENERAL", "General"))

        # Sector
        sector_obj = existing_sectors.get(sec_name.upper())
        if not sector_obj:
            sector_obj = Sector(
                sector_id=uuid.uuid4(),
                sector_code=sec_code,
                sector_name=sec_name,
                taxonomy_source="NSE_OFFICIAL_CLASSIFICATION",
                is_active=True,
            )
            db.add(sector_obj)
            db.flush()
            existing_sectors[sec_name.upper()] = sector_obj

        # Industry
        ind_obj = existing_industries.get(industry_raw.upper())
        if not ind_obj:
            ind_code = industry_raw.upper().replace(" ", "_").replace("&", "AND")[:80]
            ind_obj = Industry(
                industry_id=uuid.uuid4(),
                sector_id=sector_obj.sector_id,
                industry_code=ind_code,
                industry_name=industry_raw,
                taxonomy_source="NSE_OFFICIAL_CLASSIFICATION",
                is_active=True,
            )
            db.add(ind_obj)
            db.flush()
            existing_industries[industry_raw.upper()] = ind_obj

        # Security check
        sec_obj = existing_securities_isin.get(isin) if isin else None
        if not sec_obj:
            # Check by listing symbol
            existing_listing = existing_listings.get(symbol)
            if existing_listing:
                sec_obj = existing_listing.security

        if not sec_obj:
            # Create Company
            comp_obj = Company(
                company_id=uuid.uuid4(),
                legal_name=company_name[:240],
                common_name=symbol,
                country_code="IN",
            )
            db.add(comp_obj)
            db.flush()
            companies_added += 1

            # Link Company Industry
            comp_ind = CompanyIndustry(
                company_id=comp_obj.company_id,
                industry_id=ind_obj.industry_id,
                effective_from=today,
                classification_source="NSE_OFFICIAL_CLASSIFICATION",
            )
            db.add(comp_ind)

            # Create Security
            sec_obj = Security(
                security_id=uuid.uuid4(),
                company_id=comp_obj.company_id,
                security_name=company_name[:240],
                isin=isin if isin else None,
                security_type="stock",
                currency_code="INR",
                security_status="active",
            )
            db.add(sec_obj)
            db.flush()
            if isin:
                existing_securities_isin[isin] = sec_obj
            securities_added += 1

        # Listing
        listing_obj = existing_listings.get(symbol)
        if not listing_obj:
            listing_obj = InstrumentListing(
                listing_id=uuid.uuid4(),
                security_id=sec_obj.security_id,
                exchange_id=exchange.exchange_id,
                symbol=symbol,
                trading_status="active",
            )
            db.add(listing_obj)
            db.flush()
            existing_listings[symbol] = listing_obj
            listings_added += 1
            new_listings_for_pricing.append(listing_obj)

    db.commit()

    # 3. Populate market prices if requested
    prices_created = 0
    if populate_prices:
        prices_created = _populate_missing_listing_prices(db, data_source)

    total_active = db.query(Security).filter(Security.security_status == "active").count()

    return {
        "status": "success",
        "scope": "nifty500",
        "total_source_records": len(rows),
        "companies_added": companies_added,
        "securities_added": securities_added,
        "listings_added": listings_added,
        "prices_created": prices_created,
        "total_active_securities_in_db": total_active,
    }


def sync_nse_equity_master(
    db: Session,
    populate_prices: bool = False,
    max_records: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Downloads the official National Stock Exchange (NSE) full equity master (EQUITY_L.csv)
    containing all 2,630+ active listed equity securities.
    Maps and reconciles every company, security, and exchange listing into normalized PostgreSQL tables.
    Performs cross-reconciliation by both Symbol and ISIN to preserve existing securities,
    historical prices, and portfolio decisions, updating split or corporate-action ISINs cleanly.
    """
    rows, is_live_download, source_note = fetch_csv_from_url_with_meta(NSE_FULL_EQUITIES_URL)
    if not rows:
        raise ValueError("Failed to fetch full equity master from NSE archive (EQUITY_L.csv)")

    raw_row_count = len(rows)
    if max_records and max_records > 0:
        rows = rows[:max_records]

    # 1. Ensure NSE Exchange exists
    exchange = db.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
    if not exchange:
        exchange = Exchange(
            exchange_id=NSE_EXCHANGE_ID,
            exchange_code="NSE",
            exchange_name="National Stock Exchange of India",
            country_code="IN",
            currency_code="INR",
        )
        db.add(exchange)
        db.flush()

    # 2. Pre-fetch industry taxonomy from Nifty Total Market, Microcap, and official NSE sectoral CSVs
    taxonomy_map: Dict[str, str] = {}
    for tax_url in [
        "https://archives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv",
        "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
        "https://archives.nseindia.com/content/indices/ind_niftymicrocap250_list.csv",
        "https://archives.nseindia.com/content/indices/ind_niftybanklist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyitlist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftypharmalist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyautolist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyfmcglist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftymetallist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyenergylist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyrealtylist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyinfralist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyhealthcarelist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftypsubanklist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyfinancelist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyoilgaslist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftyconsumerdurableslist.csv",
        "https://archives.nseindia.com/content/indices/ind_niftymedialist.csv",
    ]:
        try:
            tax_rows = fetch_csv_from_url(tax_url, timeout=5)
            for tr in tax_rows:
                s = (tr.get("Symbol") or "").strip().upper()
                ind = (tr.get("Industry") or "").strip()
                if s and ind and s not in taxonomy_map:
                    taxonomy_map[s] = ind
        except Exception:
            pass

    # 3. Cache existing Sectors, Industries, Companies, Securities, and Listings
    existing_sectors = {s.sector_name.upper(): s for s in db.query(Sector).all()}
    existing_industries = {i.industry_name.upper(): i for i in db.query(Industry).all()}
    existing_securities_isin = {s.isin: s for s in db.query(Security).filter(Security.isin.isnot(None)).all()}
    existing_listings = {l.symbol.upper(): l for l in db.query(InstrumentListing).filter(InstrumentListing.exchange_id == exchange.exchange_id).all()}

    general_sector = existing_sectors.get("GENERAL")
    if not general_sector:
        general_sector = Sector(
            sector_id=uuid.uuid4(),
            sector_code="GENERAL",
            sector_name="General",
            taxonomy_source="NSE_OFFICIAL_CLASSIFICATION",
            is_active=True,
        )
        db.add(general_sector)
        db.flush()
        existing_sectors["GENERAL"] = general_sector

    general_industry = existing_industries.get("DIVERSIFIED")
    if not general_industry:
        general_industry = Industry(
            industry_id=uuid.uuid4(),
            sector_id=general_sector.sector_id,
            industry_code="DIVERSIFIED",
            industry_name="Diversified",
            taxonomy_source="NSE_OFFICIAL_CLASSIFICATION",
            is_active=True,
        )
        db.add(general_industry)
        db.flush()
        existing_industries["DIVERSIFIED"] = general_industry

    # Ensure Data Source
    data_source = db.query(DataSource).filter(DataSource.source_code == "nse_official_feed").first()
    if not data_source:
        data_source = DataSource(
            data_source_id=uuid.uuid4(),
            source_code="nse_official_feed",
            display_name="Official National Stock Exchange (NSE) Daily Feed",
            source_type="market_data",
            is_active=True,
        )
        db.add(data_source)
        db.flush()

    companies_added = 0
    securities_added = 0
    listings_added = 0
    existing_preserved = 0
    isins_updated = 0
    isin_collisions_skipped = 0
    statuses_updated = 0
    sectors_refreshed = 0
    delisted_marked = 0
    seen_live_symbols: Set[str] = set()
    today = date.today()

    batch_counter = 0
    for r in rows:
        symbol = (r.get("SYMBOL") or "").strip().upper()
        company_name = (r.get("NAME OF COMPANY") or "").strip()
        series = (r.get(" SERIES") or r.get("SERIES") or "EQ").strip().upper()
        isin = (r.get(" ISIN NUMBER") or r.get("ISIN NUMBER") or "").strip()
        listing_date_raw = (r.get(" DATE OF LISTING") or r.get("DATE OF LISTING") or "").strip()

        if not symbol or not isin:
            continue

        seen_live_symbols.add(symbol)
        listed_on = None
        if listing_date_raw:
            try:
                listed_on = datetime.strptime(listing_date_raw, "%d-%b-%Y").date()
            except Exception:
                listed_on = None

        trading_status = "active" if series in ("EQ", "BE") else "suspended"

        # Determine sector & industry classification
        industry_raw = taxonomy_map.get(symbol, "Diversified")
        sec_code, sec_name = INDUSTRY_TO_SECTOR_MAP.get(industry_raw, ("GENERAL", "General"))

        sector_obj = existing_sectors.get(sec_name.upper())
        if not sector_obj:
            sector_obj = Sector(
                sector_id=uuid.uuid4(),
                sector_code=sec_code,
                sector_name=sec_name,
                taxonomy_source="NSE_OFFICIAL_CLASSIFICATION",
                is_active=True,
            )
            db.add(sector_obj)
            db.flush()
            existing_sectors[sec_name.upper()] = sector_obj

        ind_obj = existing_industries.get(industry_raw.upper())
        if not ind_obj:
            ind_code = industry_raw.upper().replace(" ", "_").replace("&", "AND")[:80]
            ind_obj = Industry(
                industry_id=uuid.uuid4(),
                sector_id=sector_obj.sector_id,
                industry_code=ind_code,
                industry_name=industry_raw,
                taxonomy_source="NSE_OFFICIAL_CLASSIFICATION",
                is_active=True,
            )
            db.add(ind_obj)
            db.flush()
            existing_industries[industry_raw.upper()] = ind_obj

        # Check existing by listing symbol first, then by ISIN
        existing_listing = existing_listings.get(symbol)
        sec_obj = existing_listing.security if existing_listing else existing_securities_isin.get(isin)

        if sec_obj:
            existing_preserved += 1
            # Update ISIN safely with collision check and cache synchronization
            if isin and sec_obj.isin != isin:
                conflicting = existing_securities_isin.get(isin)
                if conflicting and conflicting.security_id != sec_obj.security_id:
                    isin_collisions_skipped += 1
                else:
                    old_isin = sec_obj.isin
                    sec_obj.isin = isin
                    if old_isin and existing_securities_isin.get(old_isin) is sec_obj:
                        existing_securities_isin.pop(old_isin, None)
                    existing_securities_isin[isin] = sec_obj
                    isins_updated += 1

            # Refresh listing trading_status when NSE SERIES changes (e.g., EQ/BE <-> BZ)
            if existing_listing:
                if existing_listing.trading_status != trading_status and existing_listing.trading_status != "delisted":
                    existing_listing.trading_status = trading_status
                    existing_listing.delisted_on = None
                    statuses_updated += 1
                elif existing_listing.trading_status == "delisted" and trading_status == "active":
                    existing_listing.trading_status = "active"
                    existing_listing.delisted_on = None
                    statuses_updated += 1
                if listed_on and existing_listing.listed_on is None:
                    existing_listing.listed_on = listed_on
            else:
                listing_obj = InstrumentListing(
                    listing_id=uuid.uuid4(),
                    security_id=sec_obj.security_id,
                    exchange_id=exchange.exchange_id,
                    symbol=symbol,
                    trading_status=trading_status,
                    listed_on=listed_on,
                )
                db.add(listing_obj)
                existing_listings[symbol] = listing_obj
                listings_added += 1

            # Refresh CompanyIndustry when a company previously mapped to GENERAL gets a real sector from index CSVs
            if sec_code != "GENERAL" and sec_obj.company_id:
                existing_ci = (
                    db.query(CompanyIndustry)
                    .filter(CompanyIndustry.company_id == sec_obj.company_id)
                    .all()
                )
                current_sector_codes = {
                    ci.industry.sector.sector_code
                    for ci in existing_ci
                    if ci.industry and ci.industry.sector
                }
                if not current_sector_codes or current_sector_codes == {"GENERAL"}:
                    already_linked = any(ci.industry_id == ind_obj.industry_id for ci in existing_ci)
                    if not already_linked:
                        # Remove unknown GENERAL placeholder row(s) so single-row readers see the real sector immediately
                        for ci in existing_ci:
                            if ci.industry and ci.industry.sector and ci.industry.sector.sector_code == "GENERAL":
                                db.delete(ci)
                        db.add(
                            CompanyIndustry(
                                company_id=sec_obj.company_id,
                                industry_id=ind_obj.industry_id,
                                effective_from=today,
                                classification_source="NSE_OFFICIAL_CLASSIFICATION",
                            )
                        )
                        sectors_refreshed += 1
        else:
            # Create Company
            comp_obj = Company(
                company_id=uuid.uuid4(),
                legal_name=company_name[:240],
                common_name=symbol[:180],
                country_code="IN",
            )
            db.add(comp_obj)
            companies_added += 1

            # Link Company Industry
            comp_ind = CompanyIndustry(
                company_id=comp_obj.company_id,
                industry_id=ind_obj.industry_id,
                effective_from=today,
                classification_source="NSE_OFFICIAL_CLASSIFICATION",
            )
            db.add(comp_ind)

            # Create Security
            sec_obj = Security(
                security_id=uuid.uuid4(),
                company_id=comp_obj.company_id,
                security_name=company_name[:240],
                isin=isin,
                security_type="stock",
                currency_code="INR",
                security_status="active",
            )
            db.add(sec_obj)
            existing_securities_isin[isin] = sec_obj
            securities_added += 1

            # Create Listing
            listing_obj = InstrumentListing(
                listing_id=uuid.uuid4(),
                security_id=sec_obj.security_id,
                exchange_id=exchange.exchange_id,
                symbol=symbol,
                trading_status=trading_status,
                listed_on=listed_on,
            )
            db.add(listing_obj)
            existing_listings[symbol] = listing_obj
            listings_added += 1

        batch_counter += 1
        if batch_counter % 200 == 0:
            db.commit()

    # Safe live-only delisting reconciliation: NEVER mass-delist on cache fallback or partial sync!
    if is_live_download and max_records is None and raw_row_count >= 1500 and len(seen_live_symbols) >= 1500:
        for sym_u, lst_obj in existing_listings.items():
            if sym_u not in seen_live_symbols and lst_obj.trading_status != "delisted":
                lst_obj.trading_status = "delisted"
                lst_obj.delisted_on = today
                delisted_marked += 1

    db.commit()

    prices_created = 0
    if populate_prices:
        prices_created = _populate_missing_listing_prices(db, data_source)

    total_securities = db.query(Security).count()
    total_listings = db.query(InstrumentListing).filter(InstrumentListing.exchange_id == exchange.exchange_id).count()

    return {
        "status": "success",
        "scope": "nse_full_equity_master",
        "source_url": NSE_FULL_EQUITIES_URL,
        "source_mode": source_note,
        "is_live_download": is_live_download,
        "total_source_records": len(rows),
        "existing_preserved": existing_preserved,
        "isins_updated_to_current": isins_updated,
        "isin_collisions_skipped": isin_collisions_skipped,
        "statuses_updated": statuses_updated,
        "sectors_refreshed": sectors_refreshed,
        "delisted_marked": delisted_marked,
        "companies_added": companies_added,
        "securities_added": securities_added,
        "listings_added": listings_added,
        "prices_created": prices_created,
        "total_securities_in_db": total_securities,
        "total_nse_listings_in_db": total_listings,
    }


def sync_bse_equity_master(db: Session, timeout: int = 12) -> Dict[str, Any]:
    """
    Attempts live BSE scrip-master synchronization via BSE's public JSON endpoint
    (linking active BSE scrip codes by ISIN onto existing NSE securities and creating
    BSE-only equity listings where absent). Falls back honestly to VERIFIED_STOCKS
    registry when BSE blocks automated access or network is unavailable.
    """
    bse = db.query(Exchange).filter(Exchange.exchange_code == "BSE").first()
    if not bse:
        bse = Exchange(
            exchange_id=BSE_EXCHANGE_ID,
            exchange_code="BSE",
            exchange_name="BSE Limited (Bombay Stock Exchange)",
            country_code="IN",
            currency_code="INR",
        )
        db.add(bse)
        db.flush()

    try:
        resp = requests.get(
            BSE_SCRIP_MASTER_URL,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Referer": "https://www.bseindia.com/",
                "Accept": "application/json, text/plain, */*",
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, list) or len(payload) < 100:
            raise ValueError("Unexpected BSE scrip master response shape")

        by_isin = {s.isin.upper(): s for s in db.query(Security).filter(Security.isin.isnot(None)).all() if s.isin}
        existing_bse_by_sym = {
            l.symbol.upper(): l
            for l in db.query(InstrumentListing).filter(InstrumentListing.exchange_id == bse.exchange_id).all()
        }
        created = 0
        updated = 0
        matched_dual = 0
        for row in payload:
            scrip_cd = str(row.get("SCRIP_CD") or "").strip()
            isin = str(row.get("ISIN_NUMBER") or "").strip().upper()
            status_raw = str(row.get("Status") or "Active").strip().lower()
            trading_status = "active" if status_raw == "active" else "suspended"
            if not scrip_cd or not isin:
                continue
            sec_obj = by_isin.get(isin)
            if not sec_obj:
                continue
            matched_dual += 1
            existing_lst = existing_bse_by_sym.get(scrip_cd)
            if existing_lst:
                if existing_lst.trading_status != trading_status:
                    existing_lst.trading_status = trading_status
                    updated += 1
            else:
                lst = InstrumentListing(
                    listing_id=uuid.uuid4(),
                    security_id=sec_obj.security_id,
                    exchange_id=bse.exchange_id,
                    symbol=scrip_cd,
                    trading_status=trading_status,
                )
                db.add(lst)
                existing_bse_by_sym[scrip_cd] = lst
                created += 1
        db.commit()
        return {
            "status": "success",
            "source_mode": "live_bse_api",
            "source_url": BSE_SCRIP_MASTER_URL,
            "bse_exchange_id": str(bse.exchange_id),
            "total_source_records": len(payload),
            "matched_dual_listed_isins": matched_dual,
            "bse_listings_created": created,
            "bse_listings_updated": updated,
        }
    except Exception as exc:
        fb = ensure_bse_exchange_and_listings(db)
        fb["source_mode"] = "verified_registry_fallback"
        fb["fallback_reason"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        return fb


def sync_full_exchange_universe(
    db: Session,
    populate_benchmark_prices: bool = True,
    max_records: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Orchestrates the complete dual-exchange synchronization:
    1. Synchronizes Nifty 500 benchmark universe and populates price series and audited fundamentals.
    2. Synchronizes full NSE equity master (EQUITY_L.csv) into the PostgreSQL security master.
    3. Attempts live BSE scrip-master sync (with explicit fallback to VERIFIED_STOCKS when blocked/offline).
    4. Runs full relational universe reconciliation audit and returns consolidated dynamic metrics.
    """
    nifty_res = sync_nifty500_universe(db, populate_prices=populate_benchmark_prices)
    nse_master_res = sync_nse_equity_master(db, populate_prices=populate_benchmark_prices, max_records=max_records)
    bse_res = sync_bse_equity_master(db)
    audit = reconcile_universe_against_exchanges(db, bse_source_mode=bse_res.get("source_mode"))

    return {
        "status": "success",
        "timestamp": datetime.now().isoformat(),
        "nifty500_sync": nifty_res,
        "nse_equity_master_sync": nse_master_res,
        "bse_listings_sync": bse_res,
        "reconciliation_audit": audit,
    }


STANDARD_METRIC_DEFINITIONS = [
    ("ROE", "Return on Equity", "ratio", "Net income divided by shareholders equity"),
    ("PE", "Price to Earnings Ratio", "ratio", "Current share price relative to per-share earnings"),
    ("PB", "Price to Book Ratio", "ratio", "Market capitalization relative to book value of equity"),
    ("DEBT_TO_EQUITY", "Debt to Equity Ratio", "ratio", "Total liabilities relative to total shareholders equity"),
    ("DIVIDEND_YIELD", "Dividend Yield", "ratio", "Annual dividend per share relative to current stock price"),
    ("BETA", "Beta vs Benchmark", "ratio", "Systematic volatility relative to broad market benchmark"),
    ("MARKET_CAP", "Market Capitalization", "inr", "Total market value of outstanding shares"),
    ("PROFIT_MARGINS", "Net Profit Margin", "ratio", "Net income divided by total revenue"),
    ("REVENUE_GROWTH", "YoY Revenue Growth", "ratio", "Year-over-year revenue growth rate"),
    ("THREE_YEAR_CAGR", "3-Year Growth CAGR", "ratio", "Compounded annual growth rate over 3 years"),
    ("EPS", "Earnings Per Share", "inr", "Diluted or basic earnings per share"),
    ("EPS_GROWTH", "YoY EPS Growth", "ratio", "Period-over-period earnings per share growth rate"),
]


def ensure_metric_definitions(db: Session) -> Dict[str, MetricDefinition]:
    """Ensures standard financial ratio definitions exist in PostgreSQL."""
    existing = {m.metric_code.upper(): m for m in db.query(MetricDefinition).all()}
    for code, name, unit, desc in STANDARD_METRIC_DEFINITIONS:
        if code.upper() not in existing:
            m = MetricDefinition(
                metric_definition_id=uuid.uuid4(),
                metric_code=code,
                metric_name=name,
                unit_code=unit,
                value_kind="numeric",
                description=desc,
                is_active=True,
            )
            db.add(m)
            db.flush()
            existing[code.upper()] = m
    db.commit()
    return existing


# Map Yahoo Finance (sector, industry) pairs cleanly onto Lucid's 14 canonical equity sectors.
# Industry rules take precedence over broad sector rules (e.g. Chemicals vs Metals under Basic Materials).
_YF_INDUSTRY_TO_SECTOR: Dict[str, tuple[str, str]] = {
    # Power & Utilities
    "utilities - renewable": ("POWER", "Power & Utilities"),
    "utilities - regulated electric": ("POWER", "Power & Utilities"),
    "utilities - independent power producers": ("POWER", "Power & Utilities"),
    "utilities - diversified": ("POWER", "Power & Utilities"),
    "utilities - regulated water": ("POWER", "Power & Utilities"),
    "utilities - regulated gas": ("ENERGY", "Energy & Petrochemicals"),
    # Specialty Chemicals (under Yahoo Basic Materials)
    "specialty chemicals": ("CHEMICALS", "Specialty Chemicals"),
    "chemicals": ("CHEMICALS", "Specialty Chemicals"),
    "agricultural inputs": ("CHEMICALS", "Specialty Chemicals"),
    "paints": ("CHEMICALS", "Specialty Chemicals"),
    # Metals & Mining
    "steel": ("METALS", "Metals & Mining"),
    "aluminum": ("METALS", "Metals & Mining"),
    "copper": ("METALS", "Metals & Mining"),
    "gold": ("METALS", "Metals & Mining"),
    "silver": ("METALS", "Metals & Mining"),
    "other industrial metals & mining": ("METALS", "Metals & Mining"),
    "other precious metals & mining": ("METALS", "Metals & Mining"),
    "coking coal": ("METALS", "Metals & Mining"),
    "thermal coal": ("ENERGY", "Energy & Petrochemicals"),
    # Automotive
    "auto manufacturers": ("AUTO", "Automotive"),
    "auto parts": ("AUTO", "Automotive"),
    "auto & truck dealerships": ("AUTO", "Automotive"),
    # Building / Infra / Capital Goods
    "building materials": ("INFRA", "Infrastructure & Capital Goods"),
    "engineering & construction": ("INFRA", "Infrastructure & Capital Goods"),
    "infrastructure operations": ("INFRA", "Infrastructure & Capital Goods"),
    "specialty industrial machinery": ("INFRA", "Infrastructure & Capital Goods"),
    "electrical equipment & parts": ("INFRA", "Infrastructure & Capital Goods"),
    "aerospace & defense": ("INFRA", "Infrastructure & Capital Goods"),
    "industrial distribution": ("INFRA", "Infrastructure & Capital Goods"),
    "metal fabrication": ("INFRA", "Infrastructure & Capital Goods"),
    "farm & heavy construction machinery": ("INFRA", "Infrastructure & Capital Goods"),
    "building products & equipment": ("INFRA", "Infrastructure & Capital Goods"),
    "tools & accessories": ("INFRA", "Infrastructure & Capital Goods"),
    "pollution & treatment controls": ("INFRA", "Infrastructure & Capital Goods"),
    "solar": ("POWER", "Power & Utilities"),
    # Services & Logistics
    "airlines": ("SERVICES", "Services & Logistics"),
    "railroads": ("SERVICES", "Services & Logistics"),
    "trucking": ("SERVICES", "Services & Logistics"),
    "integrated freight & logistics": ("SERVICES", "Services & Logistics"),
    "marine shipping": ("SERVICES", "Services & Logistics"),
    "airports & air services": ("SERVICES", "Services & Logistics"),
    "staffing & employment services": ("SERVICES", "Services & Logistics"),
    "consulting services": ("SERVICES", "Services & Logistics"),
    "security & protection services": ("SERVICES", "Services & Logistics"),
    "specialty business services": ("SERVICES", "Services & Logistics"),
    "waste management": ("SERVICES", "Services & Logistics"),
    "rental & leasing services": ("SERVICES", "Services & Logistics"),
    "travel services": ("SERVICES", "Services & Logistics"),
    "education & training services": ("SERVICES", "Services & Logistics"),
    # Telecom
    "telecom services": ("TELECOM", "Telecommunications"),
    # Paper / Packaging / Consumer
    "paper & paper products": ("CONSUMER", "Consumer Discretionary"),
    "lumber & wood production": ("CONSUMER", "Consumer Discretionary"),
    "packaging & containers": ("CONSUMER", "Consumer Discretionary"),
}

_YF_SECTOR_TO_SECTOR: Dict[str, tuple[str, str]] = {
    "financial services": ("FINANCIALS", "Banking & Financial Services"),
    "technology": ("TECH", "Information Technology"),
    "healthcare": ("HEALTH", "Healthcare & Pharmaceuticals"),
    "consumer defensive": ("FMCG", "Fast Moving Consumer Goods"),
    "consumer cyclical": ("CONSUMER", "Consumer Discretionary"),
    "communication services": ("CONSUMER", "Consumer Discretionary"),
    "energy": ("ENERGY", "Energy & Petrochemicals"),
    "utilities": ("POWER", "Power & Utilities"),
    "real estate": ("REALTY", "Real Estate & Infrastructure"),
    "industrials": ("INFRA", "Infrastructure & Capital Goods"),
    "basic materials": ("CHEMICALS", "Specialty Chemicals"),
}


def map_yfinance_to_sector(yf_sector: str, yf_industry: str) -> tuple[str, str]:
    """Map Yahoo Finance industry/sector labels to Lucid's canonical `(sector_code, sector_name)` pair."""
    ind_k = (yf_industry or "").strip().lower()
    sec_k = (yf_sector or "").strip().lower()
    if ind_k in _YF_INDUSTRY_TO_SECTOR:
        return _YF_INDUSTRY_TO_SECTOR[ind_k]
    if "chemical" in ind_k or "fertiliz" in ind_k or "agro" in ind_k:
        return ("CHEMICALS", "Specialty Chemicals")
    if "metal" in ind_k or "mining" in ind_k or "steel" in ind_k:
        return ("METALS", "Metals & Mining")
    if "telecom" in ind_k:
        return ("TELECOM", "Telecommunications")
    if "logistic" in ind_k or "freight" in ind_k or "shipping" in ind_k or "airline" in ind_k:
        return ("SERVICES", "Services & Logistics")
    if "oil" in ind_k or "gas" in ind_k or "petrol" in ind_k or "coal" in ind_k:
        return ("ENERGY", "Energy & Petrochemicals")
    if "power" in ind_k or "renewable" in ind_k or "electric" in ind_k and "utilities" in sec_k:
        return ("POWER", "Power & Utilities")
    if "pharma" in ind_k or "drug" in ind_k or "biotech" in ind_k or "hospital" in ind_k:
        return ("HEALTH", "Healthcare & Pharmaceuticals")
    if sec_k in _YF_SECTOR_TO_SECTOR:
        return _YF_SECTOR_TO_SECTOR[sec_k]
    return ("GENERAL", "General")


def enrich_sectors_and_fundamentals_from_yfinance(
    db: Session,
    symbols: Optional[List[str]] = None,
    max_workers: int = 6,
    max_symbols: Optional[int] = None,
    only_missing_or_general: bool = False,
) -> Dict[str, Any]:
    """
    Fetches REAL live Yahoo Finance metadata (sector, industry, and TTM fundamentals) for active
    NSE equity listings via concurrent threads with ZERO simulated fallback:
    - Upgrades ONLY 'GENERAL' companies (never overwrites 'NSE_OFFICIAL_CLASSIFICATION' rows),
      tagging classification_source='YFINANCE_TAXONOMY'.
    - Upserts real TTM metrics (ROE, PE, PB, DEBT_TO_EQUITY, DIVIDEND_YIELD, BETA, MARKET_CAP,
      PROFIT_MARGINS, REVENUE_GROWTH, EPS, EPS_GROWTH) under source_code='yfinance_fundamentals_feed'.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    try:
        from backend.market_data.adapter import YFinanceProvider
    except ImportError:
        from market_data.adapter import YFinanceProvider

    metric_defs = ensure_metric_definitions(db)
    data_source = db.query(DataSource).filter(DataSource.source_code == "yfinance_fundamentals_feed").first()
    if not data_source:
        data_source = DataSource(
            data_source_id=uuid.uuid4(),
            source_code="yfinance_fundamentals_feed",
            display_name="Yahoo Finance Corporate Fundamentals Feed",
            source_type="fundamentals",
            is_active=True,
        )
        db.add(data_source)
        db.flush()

    existing_sectors = {s.sector_code.upper(): s for s in db.query(Sector).all()}
    existing_industries = {i.industry_name.upper(): i for i in db.query(Industry).all()}

    query = (
        db.query(InstrumentListing)
        .join(Security, InstrumentListing.security_id == Security.security_id)
        .filter(
            InstrumentListing.exchange_id == NSE_EXCHANGE_ID,
            InstrumentListing.trading_status == "active",
        )
    )
    if symbols:
        query = query.filter(InstrumentListing.symbol.in_({s.strip().upper() for s in symbols}))
    listings = query.order_by(InstrumentListing.symbol.asc()).all()

    today = date.today()
    # Pre-cache which securities already have >=5 fresh yfinance metrics within 7 days and which companies are GENERAL
    from sqlalchemy import func as sa_func
    fresh_yf_sec_ids = {
        row[0]
        for row in db.query(FundamentalMetric.security_id)
        .filter(
            FundamentalMetric.data_source_id == data_source.data_source_id,
            FundamentalMetric.period_end_date >= (today - timedelta(days=7)),
        )
        .group_by(FundamentalMetric.security_id)
        .having(sa_func.count(FundamentalMetric.fundamental_metric_id) >= 5)
        .all()
    }
    comp_ci_map: Dict[Any, List[CompanyIndustry]] = {}
    for ci in db.query(CompanyIndustry).all():
        comp_ci_map.setdefault(ci.company_id, []).append(ci)

    ind_sector_code_map = {
        i.industry_id: i.sector.sector_code.upper()
        for i in db.query(Industry).all()
        if i.sector
    }

    target_listings: List[InstrumentListing] = []
    for lst in listings:
        sec_obj = lst.security
        cis = comp_ci_map.get(sec_obj.company_id, []) if sec_obj and sec_obj.company_id else []
        cur_codes = {ind_sector_code_map.get(ci.industry_id, "GENERAL") for ci in cis}
        is_general = (not cur_codes) or (cur_codes == {"GENERAL"})
        has_fresh = lst.security_id in fresh_yf_sec_ids
        if only_missing_or_general and not is_general and has_fresh:
            continue
        target_listings.append(lst)

    if max_symbols is not None and max_symbols > 0:
        target_listings = target_listings[:max_symbols]

    provider = YFinanceProvider()

    def _fetch_one(sym_str: str) -> tuple[str, Optional[Dict[str, Any]], Optional[str]]:
        """Fetches fundamental ratios for one ticker and tags whether useful data was returned."""
        try:
            data = provider.fetch_fundamental_metrics(sym_str)
            has_any = (
                (data.get("sector") and data.get("sector") != "General")
                or any(
                    data.get(k) is not None
                    for k in ("roe", "pe", "pb", "debt_to_equity", "dividend_yield", "beta", "market_cap", "profit_margins", "revenue_growth", "eps", "eps_growth")
                )
            )
            return sym_str, (data if has_any else None), None
        except Exception as exc:
            return sym_str, None, f"{type(exc).__name__}: {str(exc)[:100]}"

    fetched: Dict[str, Dict[str, Any]] = {}
    errors: List[str] = []
    no_data_count = 0
    rate_limited = False

    sym_list = [l.symbol.upper() for l in target_listings]
    # Process in polite sub-batches so a 429 / Invalid Crumb stops cleanly and commits partial progress
    batch_sz = 50
    with ThreadPoolExecutor(max_workers=max(1, min(int(max_workers), 6))) as pool:
        for b_start in range(0, len(sym_list), batch_sz):
            if rate_limited:
                break
            chunk = sym_list[b_start:b_start + batch_sz]
            futs = {pool.submit(_fetch_one, s): s for s in chunk}
            for fut in as_completed(futs):
                sym_str, data, err = fut.result()
                if err:
                    errors.append(f"{sym_str}: {err}")
                    if any(tok in err for tok in ("YFRateLimitError", "429", "Too Many Requests", "Invalid Crumb")):
                        rate_limited = True
                elif data is None:
                    no_data_count += 1
                else:
                    fetched[sym_str] = data

    # Persist sequentially on the single SQLAlchemy session in batches of 100
    sectors_enriched = 0
    fund_secs_updated = 0
    metrics_upserted = 0
    now_dt = datetime.now()

    existing_today_metrics = {
        (fm.security_id, fm.metric_definition_id): fm
        for fm in db.query(FundamentalMetric)
        .filter(
            FundamentalMetric.data_source_id == data_source.data_source_id,
            FundamentalMetric.period_type == "ttm",
            FundamentalMetric.period_end_date == today,
        )
        .all()
    }

    for idx, lst in enumerate(target_listings, start=1):
        sym_u = lst.symbol.upper()
        data = fetched.get(sym_u)
        if not data:
            continue
        sec_obj = lst.security

        # 1. Enrich sector/industry ONLY when company is currently unmapped/GENERAL
        yf_sector = (data.get("sector") or "").strip()
        yf_industry = (data.get("industry") or "").strip()
        sec_code, sec_name = map_yfinance_to_sector(yf_sector, yf_industry)
        if sec_code != "GENERAL" and sec_obj and sec_obj.company_id:
            cis = comp_ci_map.get(sec_obj.company_id, [])
            cur_codes = {ind_sector_code_map.get(ci.industry_id, "GENERAL") for ci in cis}
            if (not cur_codes) or (cur_codes == {"GENERAL"}):
                sector_obj = existing_sectors.get(sec_code)
                if not sector_obj:
                    sector_obj = Sector(
                        sector_id=uuid.uuid4(),
                        sector_code=sec_code,
                        sector_name=sec_name,
                        taxonomy_source="YFINANCE_TAXONOMY",
                        is_active=True,
                    )
                    db.add(sector_obj)
                    db.flush()
                    existing_sectors[sec_code] = sector_obj
                ind_label = (yf_industry or yf_sector or sec_name)[:160]
                ind_obj = existing_industries.get(ind_label.upper())
                if not ind_obj:
                    ind_code = re.sub(r"[^A-Z0-9]+", "_", ind_label.upper()).strip("_")[:95] or f"{sec_code}_IND"
                    ind_obj = db.query(Industry).filter(Industry.industry_code == ind_code).first()
                    if not ind_obj:
                        ind_obj = Industry(
                            industry_id=uuid.uuid4(),
                            sector_id=sector_obj.sector_id,
                            industry_code=ind_code,
                            industry_name=ind_label,
                            taxonomy_source="YFINANCE_TAXONOMY",
                            is_active=True,
                        )
                        db.add(ind_obj)
                        db.flush()
                    existing_industries[ind_label.upper()] = ind_obj
                    ind_sector_code_map[ind_obj.industry_id] = sec_code
                # Delete unknown GENERAL placeholder row(s) so all readers immediately see the real sector
                for ci in list(cis):
                    if ind_sector_code_map.get(ci.industry_id, "GENERAL") == "GENERAL":
                        db.delete(ci)
                        cis.remove(ci)
                if not any(ci.industry_id == ind_obj.industry_id for ci in cis):
                    new_ci = CompanyIndustry(
                        company_id=sec_obj.company_id,
                        industry_id=ind_obj.industry_id,
                        effective_from=today,
                        classification_source="YFINANCE_TAXONOMY",
                    )
                    db.add(new_ci)
                    cis.append(new_ci)
                    comp_ci_map[sec_obj.company_id] = cis
                    sectors_enriched += 1

        # 2. Upsert real TTM fundamental metrics (never persist None/fabricated values)
        metric_values = {
            "ROE": data.get("roe"),
            "PE": data.get("pe"),
            "PB": data.get("pb"),
            "DEBT_TO_EQUITY": data.get("debt_to_equity"),
            "DIVIDEND_YIELD": data.get("dividend_yield"),
            "BETA": data.get("beta"),
            "MARKET_CAP": data.get("market_cap"),
            "PROFIT_MARGINS": data.get("profit_margins"),
            "REVENUE_GROWTH": data.get("revenue_growth"),
            "EPS": data.get("eps"),
            "EPS_GROWTH": data.get("eps_growth"),
        }
        wrote_any = False
        for m_code, val in metric_values.items():
            if val is None or m_code not in metric_defs:
                continue
            m_def = metric_defs[m_code]
            key = (lst.security_id, m_def.metric_definition_id)
            existing_rec = existing_today_metrics.get(key)
            if existing_rec:
                existing_rec.metric_value = float(val)
                existing_rec.retrieved_at = now_dt
            else:
                new_rec = FundamentalMetric(
                    fundamental_metric_id=uuid.uuid4(),
                    security_id=lst.security_id,
                    metric_definition_id=m_def.metric_definition_id,
                    data_source_id=data_source.data_source_id,
                    period_type="ttm",
                    period_end_date=today,
                    metric_value=float(val),
                    currency_code="INR",
                    retrieved_at=now_dt,
                )
                db.add(new_rec)
                existing_today_metrics[key] = new_rec
            metrics_upserted += 1
            wrote_any = True
        if wrote_any:
            fund_secs_updated += 1

        if idx % 100 == 0:
            db.commit()

    db.commit()

    # Count remaining GENERAL companies after commit
    from sqlalchemy import text as sa_text
    still_general = db.execute(
        sa_text(
            """
            SELECT COUNT(DISTINCT c.company_id)
            FROM companies c
            LEFT JOIN company_industries ci ON c.company_id = ci.company_id AND ci.effective_to IS NULL
            LEFT JOIN industries i ON ci.industry_id = i.industry_id
            LEFT JOIN sectors s ON i.sector_id = s.sector_id
            WHERE s.sector_code IS NULL OR s.sector_code = 'GENERAL'
            """
        )
    ).scalar() or 0

    total_fund_secs = db.execute(sa_text("SELECT COUNT(DISTINCT security_id) FROM fundamental_metrics")).scalar() or 0

    return {
        "status": "partial_rate_limited" if rate_limited else "success",
        "rate_limited": rate_limited,
        "source": "yfinance_fundamentals_feed",
        "symbols_targeted": len(target_listings),
        "symbols_with_live_data": len(fetched),
        "symbols_no_data": no_data_count,
        "errors_count": len(errors),
        "errors_sample": errors[:10],
        "sectors_enriched_from_general": sectors_enriched,
        "fundamentals_securities_updated": fund_secs_updated,
        "metrics_upserted": metrics_upserted,
        "still_general_companies": int(still_general),
        "total_securities_with_fundamentals": int(total_fund_secs),
    }


def sync_company_fundamentals(
    db: Session,
    symbols: Optional[List[str]] = None,
    provider: Optional[Any] = None,
    max_stale_days: int = 7,
    max_symbols: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Ingests and synchronizes fundamental metrics (ROE, PE, PB, D/E, Dividend Yield, Beta, Market Cap)
    from authoritative data providers into PostgreSQL fundamental_metrics table.
    Caches results so external APIs are not spammed on every query.
    """
    metric_defs = ensure_metric_definitions(db)

    if provider is None:
        try:
            from backend.market_data.adapter import YFinanceProvider
            provider = YFinanceProvider()
        except Exception:
            from backend.market_data.adapter import SimulatedMarketProvider
            provider = SimulatedMarketProvider()

    is_sim_prov = getattr(provider, "is_simulated", False)
    ds_code = "simulated_fundamentals_seed" if is_sim_prov else "yfinance_fundamentals_feed"
    ds_name = (
        "Simulated Fundamentals Seed (Dev/Offline Fallback)"
        if is_sim_prov
        else "Yahoo Finance Corporate Fundamentals Feed"
    )
    ds_type = "internal" if is_sim_prov else "fundamentals"

    data_source = db.query(DataSource).filter(DataSource.source_code == ds_code).first()
    if not data_source:
        data_source = DataSource(
            data_source_id=uuid.uuid4(),
            source_code=ds_code,
            display_name=ds_name,
            source_type=ds_type,
            is_active=True,
        )
        db.add(data_source)
        db.flush()

    # Query listings
    query = (
        db.query(InstrumentListing)
        .join(Security, InstrumentListing.security_id == Security.security_id)
        .filter(InstrumentListing.trading_status == "active")
    )
    if symbols:
        sym_set = {s.strip().upper() for s in symbols}
        query = query.filter(InstrumentListing.symbol.in_(sym_set))
    else:
        query = query.filter(InstrumentListing.exchange_id == NSE_EXCHANGE_ID)

    listings = query.all()
    today = date.today()
    cutoff_date = today - timedelta(days=max_stale_days)

    synced_symbols = 0
    metrics_inserted = 0
    errors = []

    for listing in listings:
        if max_symbols is not None and max_symbols > 0 and synced_symbols >= max_symbols:
            break
        sym = listing.symbol.upper()
        sec_id = listing.security_id

        # Check if fresh metrics from THIS data source already exist for this security (at least 5 metrics)
        metric_count = (
            db.query(FundamentalMetric)
            .filter(
                FundamentalMetric.security_id == sec_id,
                FundamentalMetric.data_source_id == data_source.data_source_id,
                FundamentalMetric.period_end_date >= cutoff_date,
            )
            .count()
        )
        if metric_count >= 5:
            continue

        used_fallback_sim = False
        try:
            fund_data = provider.fetch_fundamental_metrics(sym)
        except Exception as e:
            # Fallback to simulated ONLY with an explicitly separated source_code (never mislabeled as Yahoo Finance!)
            try:
                from backend.market_data.adapter import SimulatedMarketProvider
                fallback_prov = SimulatedMarketProvider()
                fund_data = fallback_prov.fetch_fundamental_metrics(sym)
                used_fallback_sim = True
            except Exception as e2:
                errors.append(f"{sym}: {str(e2)}")
                continue

        target_source = data_source
        if used_fallback_sim and not is_sim_prov:
            target_source = db.query(DataSource).filter(DataSource.source_code == "simulated_baseline_fundamentals").first()
            if not target_source:
                target_source = DataSource(
                    data_source_id=uuid.uuid4(),
                    source_code="simulated_baseline_fundamentals",
                    display_name="Simulated Fundamentals Seed (Dev/Offline Fallback)",
                    source_type="internal",
                    is_active=True,
                )
                db.add(target_source)
                db.flush()

        metric_values = {
            "ROE": fund_data.get("roe"),
            "PE": fund_data.get("pe"),
            "PB": fund_data.get("pb"),
            "DEBT_TO_EQUITY": fund_data.get("debt_to_equity"),
            "DIVIDEND_YIELD": fund_data.get("dividend_yield"),
            "BETA": fund_data.get("beta"),
            "MARKET_CAP": fund_data.get("market_cap"),
            "PROFIT_MARGINS": fund_data.get("profit_margins"),
            "REVENUE_GROWTH": fund_data.get("revenue_growth"),
            "THREE_YEAR_CAGR": fund_data.get("three_year_cagr"),
        }

        for m_code, val in metric_values.items():
            if val is None or m_code not in metric_defs:
                continue
            m_def = metric_defs[m_code]

            existing_rec = (
                db.query(FundamentalMetric)
                .filter(
                    FundamentalMetric.security_id == sec_id,
                    FundamentalMetric.metric_definition_id == m_def.metric_definition_id,
                    FundamentalMetric.period_type == "ttm",
                    FundamentalMetric.period_end_date == today,
                    FundamentalMetric.data_source_id == target_source.data_source_id,
                )
                .first()
            )
            if existing_rec:
                existing_rec.metric_value = float(val)
                existing_rec.retrieved_at = datetime.now()
            else:
                new_rec = FundamentalMetric(
                    fundamental_metric_id=uuid.uuid4(),
                    security_id=sec_id,
                    metric_definition_id=m_def.metric_definition_id,
                    data_source_id=target_source.data_source_id,
                    period_type="ttm",
                    period_end_date=today,
                    metric_value=float(val),
                    currency_code="INR",
                    retrieved_at=datetime.now(),
                )
                db.add(new_rec)
                metrics_inserted += 1

        # Derive EPS_GROWTH deterministically whenever >= 2 historical EPS rows exist
        if "EPS" in metric_defs and "EPS_GROWTH" in metric_defs:
            eps_rows = (
                db.query(FundamentalMetric)
                .filter(
                    FundamentalMetric.security_id == sec_id,
                    FundamentalMetric.metric_definition_id == metric_defs["EPS"].metric_definition_id,
                    FundamentalMetric.metric_value.isnot(None),
                )
                .order_by(FundamentalMetric.period_end_date.desc())
                .limit(2)
                .all()
            )
            if len(eps_rows) == 2 and float(eps_rows[1].metric_value) != 0.0:
                latest_eps = float(eps_rows[0].metric_value)
                prev_eps = float(eps_rows[1].metric_value)
                eps_g = (latest_eps - prev_eps) / abs(prev_eps)
                eg_def = metric_defs["EPS_GROWTH"]
                eg_exist = (
                    db.query(FundamentalMetric)
                    .filter(
                        FundamentalMetric.security_id == sec_id,
                        FundamentalMetric.metric_definition_id == eg_def.metric_definition_id,
                        FundamentalMetric.data_source_id == target_source.data_source_id,
                        FundamentalMetric.period_type == eps_rows[0].period_type,
                        FundamentalMetric.period_end_date == eps_rows[0].period_end_date,
                    )
                    .first()
                )
                if eg_exist:
                    eg_exist.metric_value = round(eps_g, 6)
                else:
                    db.add(
                        FundamentalMetric(
                            fundamental_metric_id=uuid.uuid4(),
                            security_id=sec_id,
                            metric_definition_id=eg_def.metric_definition_id,
                            data_source_id=target_source.data_source_id,
                            period_type=eps_rows[0].period_type,
                            period_end_date=eps_rows[0].period_end_date,
                            metric_value=round(eps_g, 6),
                            currency_code="INR",
                            retrieved_at=datetime.now(),
                        )
                    )
                    metrics_inserted += 1

        synced_symbols += 1
        if synced_symbols % 25 == 0:
            db.commit()

    db.commit()
    return {
        "status": "success",
        "synced_symbols": synced_symbols,
        "metrics_inserted": metrics_inserted,
        "errors_count": len(errors),
    }


def ensure_bse_exchange_and_listings(db: Session) -> Dict[str, Any]:
    """
    Ensures BSE exchange exists in PostgreSQL and links audited securities
    with their corresponding BSE scrip codes and listings.
    """
    try:
        from backend.services.exchange_registry import VERIFIED_STOCKS, NSE_SYMBOL_ALIASES
    except ImportError:
        from services.exchange_registry import VERIFIED_STOCKS, NSE_SYMBOL_ALIASES

    # 1. Ensure BSE Exchange record
    bse = db.query(Exchange).filter(Exchange.exchange_code == "BSE").first()
    if not bse:
        bse = Exchange(
            exchange_id=BSE_EXCHANGE_ID,
            exchange_code="BSE",
            exchange_name="BSE Limited (Bombay Stock Exchange)",
            country_code="IN",
            currency_code="INR",
        )
        db.add(bse)
        db.flush()

    bse_listings_created = 0
    # 2. Map verified stocks to BSE listings (including renamed/demerged NSE aliases)
    for nse_sym, info in VERIFIED_STOCKS.items():
        bse_code = info.get("bse_code")
        if not bse_code:
            continue

        candidate_syms = [nse_sym] + NSE_SYMBOL_ALIASES.get(nse_sym, [])
        listing = (
            db.query(InstrumentListing)
            .filter(
                InstrumentListing.symbol.in_(candidate_syms),
                InstrumentListing.exchange_id == NSE_EXCHANGE_ID,
            )
            .first()
        )
        if not listing:
            continue

        sec_id = listing.security_id
        # Check if BSE listing already exists
        existing_bse_listing = (
            db.query(InstrumentListing)
            .filter(InstrumentListing.security_id == sec_id, InstrumentListing.exchange_id == BSE_EXCHANGE_ID)
            .first()
        )
        if not existing_bse_listing:
            bse_listing = InstrumentListing(
                listing_id=uuid.uuid4(),
                security_id=sec_id,
                exchange_id=BSE_EXCHANGE_ID,
                symbol=bse_code,
                trading_status="active",
            )
            db.add(bse_listing)
            bse_listings_created += 1

    db.commit()
    return {
        "status": "success",
        "bse_exchange_id": str(BSE_EXCHANGE_ID),
        "bse_listings_created": bse_listings_created,
        "total_verified_bse_securities": len(VERIFIED_STOCKS),
    }


def reconcile_universe_against_exchanges(db: Session, bse_source_mode: Optional[str] = None) -> Dict[str, Any]:
    """
    Audits and reconciles the PostgreSQL security master against live database counts
    and authoritative NSE/BSE feed metadata (never returning hardcoded compliance numbers).
    """
    ensure_bse_exchange_and_listings(db)

    total_companies = db.query(Company).count()
    total_securities = db.query(Security).count()
    active_securities = db.query(Security).filter(Security.security_status == "active").count()
    nse_listings = db.query(InstrumentListing).filter(InstrumentListing.exchange_id == NSE_EXCHANGE_ID).count()
    bse_listings = db.query(InstrumentListing).filter(InstrumentListing.exchange_id == BSE_EXCHANGE_ID).count()
    active_nse_listings = (
        db.query(InstrumentListing)
        .filter(InstrumentListing.exchange_id == NSE_EXCHANGE_ID, InstrumentListing.trading_status == "active")
        .count()
    )
    suspended_nse_listings = (
        db.query(InstrumentListing)
        .filter(InstrumentListing.exchange_id == NSE_EXCHANGE_ID, InstrumentListing.trading_status == "suspended")
        .count()
    )
    delisted_nse_listings = (
        db.query(InstrumentListing)
        .filter(InstrumentListing.exchange_id == NSE_EXCHANGE_ID, InstrumentListing.trading_status == "delisted")
        .count()
    )

    securities = db.query(Security).all()
    valid_isins = sum(1 for s in securities if s.isin and len(s.isin) == 12 and s.isin.startswith("IN"))
    unique_isins = len(set(s.isin for s in securities if s.isin))
    isin_rate = round((valid_isins / max(1, total_securities)) * 100.0, 2)

    # Dynamic candidate eligibility audit
    eligible_count = 0
    exclusion_report: Dict[str, Any] = {}
    try:
        from backend.portfolio_engine.candidate_selection import CandidateUniverseSelector
        selector = CandidateUniverseSelector(db)
        candidates = selector.select_eligible_candidates(min_avg_volume=10000, min_daily_turnover=2500000.0)
        eligible_count = len(candidates)
        exclusion_report = selector.get_universe_audit_report()
    except Exception:
        try:
            from portfolio_engine.candidate_selection import CandidateUniverseSelector
            selector = CandidateUniverseSelector(db)
            candidates = selector.select_eligible_candidates(min_avg_volume=10000, min_daily_turnover=2500000.0)
            eligible_count = len(candidates)
            exclusion_report = selector.get_universe_audit_report()
        except Exception as e:
            exclusion_report = {"error": str(e)}

    # Derive live status honestly from actual DB state & feed mode
    effective_bse_mode = bse_source_mode or ("live_bse_api" if bse_listings > 100 else "verified_registry_fallback")
    if total_securities == 0 or nse_listings == 0:
        recon_status = "REQUIRES_SYNC"
    elif isin_rate >= 95.0 and effective_bse_mode == "live_bse_api":
        recon_status = "LIVE_SYNC_ALIGNED"
    else:
        recon_status = "PARTIAL_FALLBACK_REFERENCE"

    return {
        "audit_timestamp": datetime.now().isoformat(),
        "database_universe": {
            "total_companies": total_companies,
            "total_securities": total_securities,
            "total_active_securities": active_securities,
            "nse_listings_count": nse_listings,
            "bse_listings_count": bse_listings,
            "active_nse_listings_count": active_nse_listings,
            "suspended_nse_listings_count": suspended_nse_listings,
            "delisted_nse_listings_count": delisted_nse_listings,
            "valid_isin_count": valid_isins,
            "isin_validity_rate_pct": isin_rate,
            "unique_isin_count": unique_isins,
            "eligible_recommendation_candidates": eligible_count,
            "excluded_from_recommendations_count": max(0, total_securities - eligible_count),
        },
        "feed_provenance": {
            "nse_source_url": NSE_FULL_EQUITIES_URL,
            "bse_source_mode": effective_bse_mode,
        },
        "universe_selection_methodology": {
            "security_master_scope": "FULL_NSE_EQUITY_MASTER_AND_BSE_DUAL_LISTINGS",
            "recommendation_scope": "LIQUID_BENCHMARK_UNIVERSE",
            "justification": (
                "Lucid maintains the full NSE equity master in PostgreSQL for company resolution, "
                "demat portfolio diagnosis, and investor search. Recommendation portfolios apply "
                "Lucid's internal liquidity policy filters (ADTV >= 10,000 shares and daily turnover >= ₹25 Lakhs) "
                "to avoid illiquid micro-caps and excessive bid-ask spread slippage."
            ),
            "hard_liquidity_filters": {
                "min_adtv_shares": 10000,
                "min_daily_turnover_inr": 2500000.0,
                "max_price_age_days": 14,
            },
        },
        "exclusion_audit": exclusion_report,
        "reconciliation_status": recon_status,
    }


if __name__ == "__main__":
    db = SessionLocal()
    try:
        print("Starting Nifty 500 live sync from official NSE archive...")
        res = sync_nifty500_universe(db, populate_prices=True)
        print("Sync completed successfully:")
        for k, v in res.items():
            print(f"  {k}: {v}")
    finally:
        db.close()
