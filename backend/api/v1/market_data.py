"""
Market Data API endpoints (Fetch prices, trigger ingestion, view ingestion history).
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Security, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, timedelta
from pydantic import BaseModel

try:
    from backend.database import get_db
    from backend.models import (
        MarketPrice,
        InstrumentListing,
        DataIngestionRun,
        AppUser,
        EconomicIndicator,
        EconomicObservation,
        MarketNewsArticle,
        NewsArticleSecurity,
    )
    from backend.market_data.ingestion import MarketDataIngestionService
    from backend.market_data.adapter import SimulatedMarketProvider, YFinanceProvider
    from backend.market_data.regime import detect_market_regime, seed_macro_and_news_data
    from backend.schemas import IngestionRunRead
    from backend.auth.dependencies import get_current_user, security_bearer
    from backend.config import settings
except ImportError:
    from database import get_db
    from models import (
        MarketPrice,
        InstrumentListing,
        DataIngestionRun,
        AppUser,
        EconomicIndicator,
        EconomicObservation,
        MarketNewsArticle,
        NewsArticleSecurity,
    )
    from market_data.ingestion import MarketDataIngestionService
    from market_data.adapter import SimulatedMarketProvider, YFinanceProvider
    from market_data.regime import detect_market_regime, seed_macro_and_news_data
    from schemas import IngestionRunRead
    from auth.dependencies import get_current_user, security_bearer
    from config import settings

router = APIRouter(prefix="/market-data", tags=["Market Data"])


def require_admin_or_dev(user: AppUser = Depends(get_current_user)) -> AppUser:
    """Restricts access in non-development environments to explicitly authorized administrators."""
    if settings.app_env.lower() not in ("development", "dev", "local"):
        is_admin = settings.is_admin_user(
            email=user.email,
            identity_subject=user.identity_subject,
            is_admin_flag=bool(getattr(user, "is_admin", False)),
        )
        if not is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator authorization required for data ingestion operations.",
            )
    return user


@router.get("/health")
def market_data_health(db: Session = Depends(get_db)):
    """
    Evaluates market data provider connectivity, quote latency, freshness,
    and returns provider inventory status plus live IST regime metadata.
    """
    yf = YFinanceProvider()
    sim = SimulatedMarketProvider()

    yf_health = yf.check_health()
    sim_health = sim.check_health()

    try:
        from backend.market_data.freshness import get_data_freshness_metadata
        from backend.services.market_data_scheduler import get_market_data_scheduler_status
    except ImportError:
        from market_data.freshness import get_data_freshness_metadata
        from services.market_data_scheduler import get_market_data_scheduler_status

    return {
        "status": yf_health.get("status", "UNKNOWN"),
        "primary_provider": yf.provider_name,
        "environment": settings.app_env,
        "providers": {
            "yfinance": yf_health,
            "simulated": sim_health,
        },
        "data_freshness": get_data_freshness_metadata(db=db),
        "sync_scheduler": get_market_data_scheduler_status(db=db),
        "disclaimer": "Simulated data is restricted to offline testing and isolated CI environments.",
    }


def _run_background_universe_sync(force_run: bool, priority_only: bool) -> None:
    """Open an isolated DB session and execute a market-data sync cycle in a FastAPI background task."""
    try:
        from backend.database import SessionLocal
        from backend.services.market_data_scheduler import run_market_data_sync_cycle
    except ImportError:
        from database import SessionLocal
        from services.market_data_scheduler import run_market_data_sync_cycle

    bg_db = SessionLocal()
    try:
        run_market_data_sync_cycle(bg_db, force_run=force_run, priority_only=priority_only)
    finally:
        bg_db.close()


@router.get("/sync-status")
def market_data_sync_status(
    db: Session = Depends(get_db),
    current_user: AppUser = Depends(get_current_user),
):
    """Returns automated NSE/BSE market-data sync scheduler telemetry and latest run status."""
    try:
        from backend.services.market_data_scheduler import get_market_data_scheduler_status
    except ImportError:
        from services.market_data_scheduler import get_market_data_scheduler_status

    return get_market_data_scheduler_status(db=db)


@router.post("/sync-prices")
def trigger_price_sync(
    background_tasks: BackgroundTasks,
    force_run: bool = Query(True, description="Force refresh even if EOD cutoff already synced"),
    priority_only: bool = Query(False, description="Only sync active portfolio & diagnosed holdings"),
    background: bool = Query(False, description="Run asynchronously in background and return immediately"),
    db: Session = Depends(get_db),
    admin: AppUser = Depends(require_admin_or_dev),
):
    """
    Triggers an hourly/EOD NSE & BSE batch market-price sync into PostgreSQL `market_prices`.
    Uses idempotent UPSERT under `yfinance_historical` and logs a `DataIngestionRun` audit record.
    """
    if background:
        background_tasks.add_task(_run_background_universe_sync, force_run=force_run, priority_only=priority_only)
        return {
            "status": "QUEUED",
            "force_run": force_run,
            "priority_only": priority_only,
            "message": "Full NSE/BSE market-price sync queued in background.",
        }

    try:
        from backend.services.market_data_scheduler import run_market_data_sync_cycle
    except ImportError:
        from services.market_data_scheduler import run_market_data_sync_cycle

    return run_market_data_sync_cycle(db=db, force_run=force_run, priority_only=priority_only)


@router.post("/sync-pit-history")
def trigger_pit_archive_sync(
    include_xbrl: bool = Query(False, description="Also download official NSE quarterly XBRL filings (slower)"),
    max_xbrl_symbols: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: AppUser = Depends(require_admin_or_dev),
):
    """
    Synchronizes Mode B Point-in-Time historical archives into PostgreSQL:
    historical index reconstitutions, ^INDIAVIX + ^NSEI regime history,
    cap/style benchmarks (Nifty Midcap 150 & Smallcap 250), and optional XBRL filings.
    """
    try:
        from backend.market_data.historical_data_service import fetch_and_cache_style_benchmark
        from backend.market_data.historical_regime_service import sync_historical_regime_series
        from backend.market_data.index_history_service import sync_index_constituent_archives
        from backend.market_data.pit_fundamentals_service import sync_pit_fundamentals_for_symbols
        from backend.models import IndexConstituentHistory
    except ImportError:
        from market_data.historical_data_service import fetch_and_cache_style_benchmark
        from market_data.historical_regime_service import sync_historical_regime_series
        from market_data.index_history_service import sync_index_constituent_archives
        from market_data.pit_fundamentals_service import sync_pit_fundamentals_for_symbols
        from models import IndexConstituentHistory

    end_dt = date.today()
    idx_res = sync_index_constituent_archives(db)
    reg_res = sync_historical_regime_series(db, start_date=date(2020, 1, 1), end_date=end_dt)
    style_res = {}
    for sc in ("NIFTY_MIDCAP_150", "NIFTY_SMALLCAP_250"):
        sr = fetch_and_cache_style_benchmark(db, sc, max(date(2020, 1, 1), date(end_dt.year - 5, end_dt.month, end_dt.day)), end_dt)
        style_res[sc] = {"index_code": sr["index_code"], "index_type": sr["index_type"], "rows": len(sr["series"])}

    xbrl_res = None
    if include_xbrl:
        n50_syms = sorted(
            {r[0].upper() for r in db.query(IndexConstituentHistory.symbol).filter(IndexConstituentHistory.index_code == "NIFTY_50").all()}
        )[:max_xbrl_symbols]
        xbrl_res = sync_pit_fundamentals_for_symbols(db, n50_syms, start_date=date(2020, 1, 1), end_date=end_dt)

    return {
        "status": "completed",
        "index_archives": idx_res,
        "regime_series": reg_res,
        "style_benchmarks": style_res,
        "pit_xbrl": xbrl_res,
    }


class IngestRequest(BaseModel):
    """Request payload specifying a symbol, optional date window, and provider for market ingestion."""
    symbol: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    provider: Optional[str] = None


@router.post("/ingest", response_model=IngestionRunRead, status_code=status.HTTP_201_CREATED)
def trigger_ingestion(
    payload: IngestRequest,
    db: Session = Depends(get_db),
    admin: AppUser = Depends(require_admin_or_dev),
):
    """Trigger an idempotent ingestion job for a stock symbol."""
    start = payload.start_date or (date.today() - timedelta(days=30))
    end = payload.end_date or date.today()

    # In production, strictly enforce live provider
    is_prod = settings.app_env == "production"
    use_yfinance = payload.provider == "yfinance" or is_prod or (payload.provider is None and settings.app_env != "test")

    if use_yfinance:
        provider = YFinanceProvider()
        source_code = "yfinance_historical"
    else:
        provider = SimulatedMarketProvider()
        source_code = "demo_source"

    service = MarketDataIngestionService(db=db, provider=provider)
    try:
        run = service.ingest_symbol_history(
            symbol=payload.symbol,
            start_date=start,
            end_date=end,
            source_code=source_code,
        )
        return IngestionRunRead(
            ingestion_run_id=run.ingestion_run_id,
            source_code=source_code,
            data_type=run.data_type,
            run_status=run.run_status,
            records_seen=run.records_seen,
            records_inserted=run.records_inserted,
            records_updated=run.records_updated,
            started_at=run.started_at,
            finished_at=run.finished_at,
            error_summary=run.error_summary,
        )
    except ValueError as val_err:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(val_err))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/ingestion-runs", response_model=List[IngestionRunRead])
def list_ingestion_runs(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: AppUser = Depends(require_admin_or_dev),
):
    """List recent data ingestion pipeline runs."""
    runs = (
        db.query(DataIngestionRun)
        .order_by(DataIngestionRun.started_at.desc())
        .limit(limit)
        .all()
    )
    result = []
    for r in runs:
        result.append(
            IngestionRunRead(
                ingestion_run_id=r.ingestion_run_id,
                source_code=r.data_source.source_code if r.data_source else "unknown",
                data_type=r.data_type,
                run_status=r.run_status,
                records_seen=r.records_seen,
                records_inserted=r.records_inserted,
                records_updated=r.records_updated,
                started_at=r.started_at,
                finished_at=r.finished_at,
                error_summary=r.error_summary,
            )
        )
    return result


@router.get("/prices/{symbol}")
def get_symbol_prices(
    symbol: str,
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    """Retrieve historical market prices for an exchange symbol."""
    sym_clean = symbol.upper().strip()
    listing = (
        db.query(InstrumentListing)
        .filter(InstrumentListing.symbol == sym_clean, InstrumentListing.trading_status == "active")
        .first()
    )
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Symbol {sym_clean} not found")

    start_date = date.today() - timedelta(days=days)
    prices = (
        db.query(MarketPrice)
        .filter(MarketPrice.listing_id == listing.listing_id, MarketPrice.price_date >= start_date)
        .order_by(MarketPrice.price_date.desc())
        .all()
    )
    return {
        "symbol": symbol,
        "security_name": listing.security.security_name if listing.security else None,
        "count": len(prices),
        "prices": [
            {
                "date": p.price_date.isoformat(),
                "open": float(p.open_price) if p.open_price else None,
                "high": float(p.high_price) if p.high_price else None,
                "low": float(p.low_price) if p.low_price else None,
                "close": float(p.close_price),
                "adjusted_close": float(p.adjusted_close_price) if p.adjusted_close_price else None,
                "volume": p.volume,
            }
            for p in prices
        ],
    }


@router.get("/regime")
def get_market_regime(
    vix: Optional[float] = Query(None, ge=5.0, le=90.0, description="Optional override for India VIX level"),
    db: Session = Depends(get_db),
):
    """
    6.11 Evaluates live market regime (BULL, NORMAL, VOLATILE)
    using India VIX and Nifty 50 trend to guide portfolio risk parameters.
    """
    return detect_market_regime(db=db, current_vix=vix)


@router.get("/regime-context")
def get_regime_historical_context(
    vix: Optional[float] = Query(None, ge=5.0, le=90.0, description="Optional India VIX level"),
    db: Session = Depends(get_db),
):
    """
    FR-D02 Regime-Aware Context: Maps active India VIX & Nifty 50 trend to historical
    Indian crisis episodes (2008 GFC, 2013 Taper Tantrum, 2016 Demonetization,
    2020 COVID Shock, 2022 RBI Rate Cycle) and recommended defensive sector tilts.
    """
    try:
        from backend.portfolio_engine.regime_context_service import get_regime_aware_context
    except ImportError:
        from portfolio_engine.regime_context_service import get_regime_aware_context
    return get_regime_aware_context(db=db, current_vix=vix)


@router.get("/macro-indicators")
def get_macro_indicators(
    db: Session = Depends(get_db),
):
    """
    6.5 Retrieves key Indian macroeconomic indicators (RBI Repo Rate, CPI Inflation,
    GDP Growth, 10Y Sovereign Yield, India VIX) from the database.
    """
    # Ensure baseline data is seeded
    seed_macro_and_news_data(db)

    indicators = db.query(EconomicIndicator).all()
    results = []
    for ind in indicators:
        latest_obs = (
            db.query(EconomicObservation)
            .filter(EconomicObservation.economic_indicator_id == ind.economic_indicator_id)
            .order_by(EconomicObservation.observation_date.desc())
            .first()
        )
        results.append({
            "indicator_code": ind.indicator_code,
            "indicator_name": ind.indicator_name,
            "unit": ind.unit_code,
            "frequency": ind.frequency,
            "description": ind.description,
            "latest_value": float(latest_obs.observation_value) if latest_obs else None,
            "as_of_date": latest_obs.observation_date.isoformat() if latest_obs else None,
        })
    return {"count": len(results), "indicators": results}


@router.get("/news")
def get_market_news(
    symbol: Optional[str] = Query(None, description="Optional stock symbol filter"),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """
    6.4 Retrieves structured market news articles with sentiment scores and security links.
    """
    seed_macro_and_news_data(db)

    query = db.query(MarketNewsArticle)
    if symbol:
        sym_clean = symbol.upper().strip()
        query = (
            query.join(NewsArticleSecurity, MarketNewsArticle.news_article_id == NewsArticleSecurity.news_article_id)
            .join(InstrumentListing, NewsArticleSecurity.security_id == InstrumentListing.security_id)
            .filter(InstrumentListing.symbol == sym_clean)
        )

    try:
        from backend.market_data.quality import select_primary_listing
        from backend.services.news_risk_monitor import normalize_headline_dedup_key
    except ImportError:
        from market_data.quality import select_primary_listing
        from services.news_risk_monitor import normalize_headline_dedup_key

    fetch_cap = min(max(limit * 3, limit), 150)
    articles = query.order_by(MarketNewsArticle.published_at.desc()).limit(fetch_cap).all()
    results = []
    seen_keys: set[str] = set()
    for art in articles:
        dkey = normalize_headline_dedup_key(art.headline or "")
        if dkey and dkey in seen_keys:
            continue
        if dkey:
            seen_keys.add(dkey)
        related_symbols = [
            primary_lst.symbol
            for link in art.security_links
            if link.security and (primary_lst := select_primary_listing(link.security.listings)) is not None
        ]
        results.append({
            "news_article_id": str(art.news_article_id),
            "headline": art.headline,
            "summary": art.summary,
            "source": art.data_source.display_name if art.data_source else "Financial News",
            "article_url": art.article_url,
            "sentiment_score": float(art.sentiment_score) if art.sentiment_score is not None else 0.0,
            "sentiment_label": art.sentiment_label,
            "published_at": art.published_at.isoformat() if art.published_at else None,
            "related_symbols": related_symbols,
        })
        if len(results) >= limit:
            break
    return {"count": len(results), "articles": results}


@router.get("/risk-alerts")
def get_corporate_news_risk_alerts(
    symbols: Optional[str] = Query(None, description="Comma-separated NSE ticker filter"),
    scan_live: bool = Query(False, description="Fetch & classify live Indian market RSS feeds"),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    db: Session = Depends(get_db),
):
    """
    FR-D08 Corporate Scandal, SEBI Enforcement & Credit Risk Radar.
    Audits stored disclosures (public read) and optional live RSS feeds (authenticated write/scan).
    """
    if scan_live:
        # Live RSS scanning performs external HTTP fetches and writes DB rows, so require auth
        get_current_user(credentials=credentials, db=db)

    try:
        from backend.services.news_risk_monitor import scan_corporate_news_risks
    except ImportError:
        from services.news_risk_monitor import scan_corporate_news_risks

    seed_macro_and_news_data(db)
    sym_list = [s.strip().upper() for s in symbols.split(",")] if symbols else None
    return scan_corporate_news_risks(db=db, symbols=sym_list, scan_live_rss=scan_live)


@router.post("/scan-news-risks")
def scan_portfolio_news_risks(
    symbols: Optional[str] = Query(None, description="Optional comma-separated held symbols to prioritize portfolio impact"),
    scan_live: bool = Query(True, description="Scan live Indian financial RSS feeds in addition to DB articles"),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    FR-D08 Triggers an on-demand corporate risk & governance scan, dispatching in-app
    notifications if CRITICAL/HIGH risk flags affect the investor's held equities.
    """
    try:
        from backend.services.news_risk_monitor import scan_corporate_news_risks
    except ImportError:
        from services.news_risk_monitor import scan_corporate_news_risks

    seed_macro_and_news_data(db)
    sym_list = [s.strip().upper() for s in symbols.split(",")] if symbols else None
    return scan_corporate_news_risks(
        db=db,
        symbols=sym_list,
        scan_live_rss=scan_live,
        notify_user_id=current_user.user_id,
    )


@router.get("/universe-stats")
def get_market_universe_stats(db: Session = Depends(get_db)):
    """
    Returns live statistics on the active listed securities universe,
    including sector distribution, active listings count, and price freshness.
    """
    from backend.models import Security, Sector, Company
    total_active_securities = db.query(Security).filter(Security.security_status == "active").count()
    total_companies = db.query(Company).count()
    total_listings = db.query(InstrumentListing).filter(InstrumentListing.trading_status == "active").count()

    sectors = db.query(Sector).filter(Sector.is_active == True).all()
    sector_summary = [{"code": s.sector_code, "name": s.sector_name} for s in sectors]

    return {
        "status": "healthy",
        "exchange": "National Stock Exchange of India (NSE)",
        "total_active_securities": total_active_securities,
        "total_companies": total_companies,
        "total_active_listings": total_listings,
        "sectors_count": len(sector_summary),
        "sectors": sector_summary,
    }


@router.post("/sync-universe")
def sync_exchange_universe(
    mode: str = Query("full", description="Sync scope: 'full' (all 2,630+ NSE/BSE equities) or 'benchmark' (Nifty 500)"),
    populate_prices: bool = Query(True, description="Whether to populate recent historical prices for benchmark equities"),
    db: Session = Depends(get_db),
    admin: AppUser = Depends(require_admin_or_dev),
):
    """
    Trigger live synchronization with official National Stock Exchange (NSE) archives:
    - 'full': Synchronizes all 2,630+ active listed equity securities from EQUITY_L.csv
    - 'benchmark': Synchronizes the 501 liquid Nifty 500 constituents
    """
    if mode == "benchmark":
        from backend.market_data.exchange_universe_sync import sync_nifty500_universe
        return sync_nifty500_universe(db, populate_prices=populate_prices)
    else:
        from backend.market_data.exchange_universe_sync import sync_full_exchange_universe
        return sync_full_exchange_universe(db, populate_benchmark_prices=populate_prices)


@router.get("/reconcile-universe")
def reconcile_exchange_universe(
    db: Session = Depends(get_db),
):
    """
    Performs live architectural reconciliation between PostgreSQL security master
    and official NSE & BSE exchange archives, reporting coverage and eligibility stats.
    """
    from backend.market_data.exchange_universe_sync import reconcile_universe_against_exchanges
    return reconcile_universe_against_exchanges(db)


class TextExpressionRequest(BaseModel):
    """Request payload carrying raw text for company entity resolution or numeric expression parsing."""
    text: str


@router.get("/securities/search")
def search_securities(
    q: str = Query(..., min_length=1, description="Company name, ticker, alias, or ISIN to resolve"),
    limit: int = Query(10, ge=1, le=50),
):
    """
    Dynamically searches and resolves companies, NSE/BSE tickers, and ISINs.
    Identifies exact symbols, normalized names, aliases, typos, and conglomerate ambiguities.
    """
    try:
        from backend.services.company_resolution_service import company_resolution_service
    except ImportError:
        from services.company_resolution_service import company_resolution_service

    resolution = company_resolution_service.resolve_company(q)
    candidates = company_resolution_service.repo.search_candidates(q, limit=limit)
    return {
        "query": q,
        "is_ambiguous": resolution.is_ambiguous,
        "matched_symbol": resolution.matched_symbol,
        "company_name": resolution.company_name,
        "exchange": resolution.exchange,
        "isin": resolution.isin,
        "bse_code": resolution.bse_code,
        "sector": resolution.sector,
        "match_type": resolution.match_type.value,
        "confidence": resolution.confidence,
        "clarification_prompt": resolution.clarification_prompt,
        "candidate_matches": [c.model_dump() for c in resolution.candidate_matches] if resolution.candidate_matches else [c.model_dump() for c in candidates],
    }


@router.post("/securities/resolve-text")
def resolve_text_entities(payload: TextExpressionRequest):
    """
    Extracts all company and security mentions from freeform natural language text.
    Resolves each entity against the dynamic NSE/BSE security master repository.
    """
    try:
        from backend.services.company_resolution_service import company_resolution_service
    except ImportError:
        from services.company_resolution_service import company_resolution_service

    entities = company_resolution_service.extract_and_resolve_companies_from_text(payload.text)
    return {
        "text": payload.text,
        "count": len(entities),
        "entities": [e.model_dump() for e in entities],
    }


@router.post("/parse-financial-expression")
def parse_financial_expression(payload: TextExpressionRequest):
    """
    Parses complex natural language financial expressions into structured values.
    Supports Indian & international scales, comparison operators (LTE, GTE, BETWEEN),
    currency amounts, percentages, horizons, and share quantities.
    """
    try:
        from backend.services.financial_number_parser import financial_number_parser
    except ImportError:
        from services.financial_number_parser import financial_number_parser

    parsed = financial_number_parser.parse_expression(payload.text)
    if not parsed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Could not parse a numeric or financial value from: '{payload.text}'",
        )
    return parsed.model_dump()

