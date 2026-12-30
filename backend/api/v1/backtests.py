"""
API v1 Router for Portfolio Backtesting, Benchmark Comparison (Nifty 50 TRI & Nifty 500 TRI),
Portfolio Imports (Lucid versions, Manual & CSV), Analytics Retrieval, and PDF/CSV Exports.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

try:
    from backend.auth.dependencies import get_current_user
    from backend.config import settings
    from backend.database import SessionLocal, get_db
    from backend.market_data.historical_data_service import (
        compute_rolling_five_year_bounds,
        fetch_and_cache_benchmark_tri,
        fetch_and_cache_security_history,
        get_ist_today,
        resolve_backtest_securities,
        resolve_date_preset,
        validate_backtest_date_range,
    )
    from backend.models import (
        AppUser,
        BacktestEquityPoint,
        BacktestRun,
        BacktestStockContribution,
        BacktestTrade,
        Company,
        CompanyIndustry,
        HistoricalFeeSchedule,
        Industry,
        InstrumentListing,
        InvestorPortfolio,
        PortfolioSecurityDecision,
        PortfolioVersion,
        Security,
    )
    from backend.portfolio_engine.backtest_engine import (
        ENGINE_VERSION,
        METHODOLOGY_VERSION,
        check_mode_b_availability,
        run_persisted_backtest_job,
    )
    from backend.portfolio_engine.backtest_export import (
        export_backtest_pdf,
        export_contributions_csv,
        export_performance_csv,
        export_recommendations_csv,
        export_trades_csv,
    )
    from backend.portfolio_engine.mode_b_strategy import build_backtest_readiness_report
    from backend.portfolio_engine.transaction_costs import (
        COST_MODEL_VERSION,
        DEFAULT_BROKER_PROFILES,
        build_historical_fee_schedule_seed_rows,
        resolve_dp_charge_schedule,
    )
except ImportError:
    from auth.dependencies import get_current_user
    from config import settings
    from database import SessionLocal, get_db
    from market_data.historical_data_service import (
        compute_rolling_five_year_bounds,
        fetch_and_cache_benchmark_tri,
        fetch_and_cache_security_history,
        get_ist_today,
        resolve_backtest_securities,
        resolve_date_preset,
        validate_backtest_date_range,
    )
    from models import (
        AppUser,
        BacktestEquityPoint,
        BacktestRun,
        BacktestStockContribution,
        BacktestTrade,
        Company,
        CompanyIndustry,
        HistoricalFeeSchedule,
        Industry,
        InstrumentListing,
        InvestorPortfolio,
        PortfolioSecurityDecision,
        PortfolioVersion,
        Security,
    )
    from portfolio_engine.backtest_engine import (
        ENGINE_VERSION,
        METHODOLOGY_VERSION,
        check_mode_b_availability,
        run_persisted_backtest_job,
    )
    from portfolio_engine.backtest_export import (
        export_backtest_pdf,
        export_contributions_csv,
        export_performance_csv,
        export_recommendations_csv,
        export_trades_csv,
    )
    from portfolio_engine.mode_b_strategy import build_backtest_readiness_report
    from portfolio_engine.transaction_costs import (
        COST_MODEL_VERSION,
        DEFAULT_BROKER_PROFILES,
        build_historical_fee_schedule_seed_rows,
        resolve_dp_charge_schedule,
    )

router = APIRouter(prefix="/backtests", tags=["Backtesting"])

# Bounded executor ensures background backtest jobs never exhaust threads or block FastAPI's event loop
_BACKTEST_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="lucid-backtest")

_ACTIVE_STATUSES = {
    "preparing",
    "fetching_data",
    "validating_securities",
    "calculating_portfolio",
    "calculating_benchmarks",
    "generating_metrics",
}
_COMPLETED_STATUSES = {"completed", "completed_with_warnings"}


def _ensure_backtesting_enabled() -> None:
    """Raise HTTP 503 when the backtesting module is turned off in server configuration."""
    if not getattr(settings, "enable_backtesting_module", True):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Portfolio Backtesting module is disabled by server configuration.",
        )


def _get_owned_backtest(
    db: Session,
    backtest_id: uuid.UUID,
    current_user: AppUser,
) -> BacktestRun:
    """Fetch a backtest run owned by `current_user`, raising HTTP 404 if missing or unauthorized."""
    run = (
        db.query(BacktestRun)
        .filter(
            BacktestRun.backtest_id == backtest_id,
            BacktestRun.user_id == current_user.user_id,
        )
        .first()
    )
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backtest run not found or unauthorized.",
        )
    return run


def _ensure_completed(run: BacktestRun) -> None:
    """Raise HTTP 409 if the backtest is still running or HTTP 422 if it ended without completing."""
    if run.status in _ACTIVE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Backtest is still running ({run.status}: {run.status_message or 'in progress'}).",
        )
    if run.status not in _COMPLETED_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=run.error_message or f"Backtest finished with non-completed status '{run.status}'.",
        )


class BacktestHoldingInput(BaseModel):
    """Input holding specification with symbol, optional exchange, ISIN, weight, and BSE metadata."""
    symbol: str
    exchange: Optional[str] = None
    isin: Optional[str] = None
    weight_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    bse_group: Optional[str] = Field(None, max_length=20)
    bse_exclusive: Optional[bool] = None


class ValidateImportRequest(BaseModel):
    """Request payload for validating a list of imported holdings before backtesting."""
    holdings: List[BacktestHoldingInput] = Field(..., min_length=1, max_length=100)


class BacktestPreflightRequest(BaseModel):
    """Request payload for preflight checks on holdings, date window, and data-fetch policies."""
    holdings: List[BacktestHoldingInput] = Field(default_factory=list, max_length=100)
    date_preset: Optional[str] = Field(None, description="1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, or CUSTOM")
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    backtest_mode: str = "MODE_A_HISTORICAL_BASKET"
    pit_universe_code: Optional[str] = "NIFTY_50"
    allow_live_fetch: bool = True
    allow_price_index_fallback: bool = False


class CreateBacktestRequest(BaseModel):
    """Request payload configuring a historical basket or point-in-time portfolio backtest run."""
    title: Optional[str] = Field(None, max_length=180)
    backtest_mode: str = "MODE_A_HISTORICAL_BASKET"
    source_type: str = "lucid_portfolio"
    portfolio_id: Optional[uuid.UUID] = None
    portfolio_version_id: Optional[uuid.UUID] = None
    holdings: Optional[List[BacktestHoldingInput]] = None

    initial_capital: float = Field(100000.0, ge=1000.0, le=1000000000.0)
    cash_reserve_pct: float = Field(0.0, ge=0.0, lt=100.0)
    date_preset: Optional[str] = Field("1Y", description="1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, or CUSTOM")
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    allocation_method: str = "lucid_recommended"
    rebalance_frequency: str = "buy_and_hold"
    drift_threshold_pct: Optional[float] = Field(5.0, ge=0.5, le=50.0)
    dividend_handling: str = "reinvest_pro_rata"

    include_transaction_costs: bool = True
    broker_profile_id: str = "zerodha"
    custom_brokerage_pct: Optional[float] = Field(None, ge=0.0, le=2.5)
    custom_brokerage_flat: Optional[float] = Field(None, ge=0.0, le=5000.0)
    slippage_bps: float = Field(5.0, ge=0.0, le=500.0)
    include_dp_charges: bool = True
    dp_account_type: str = Field("standard", pattern="^(standard|female_primary|custom_dp|none)$")
    custom_dp_charge: Optional[float] = Field(None, ge=0.0, le=500.0)

    missing_data_policy: str = "common_start"
    allow_live_fetch: bool = True
    allow_price_index_fallback: bool = False
    allow_missing_benchmarks: bool = False
    run_sync: bool = False

    pit_universe_code: Optional[str] = Field(
        default="NIFTY_50",
        description="NIFTY_50, NIFTY_500, NIFTY_MIDCAP_150, NIFTY_SMALLCAP_250, SURVIVORSHIP_NSE_ALL, or CUSTOM_BASKET",
    )
    style_benchmark_code: Optional[str] = Field(
        default="AUTO",
        description="AUTO, NIFTY_MIDCAP_150, NIFTY_SMALLCAP_250, or NONE",
    )
    regime_tilt_enabled: bool = True
    mode_b_max_holdings: int = Field(default=12, ge=3, le=50)
    risk_category: str = "moderate"


def _resolve_dates_from_inputs(
    date_preset: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
) -> tuple[date, date]:
    """Resolve a preset or custom start/end dates into a validated date window, raising HTTP 422 on invalid input."""
    try:
        if date_preset and date_preset.strip().upper() != "CUSTOM":
            s_dt, e_dt = resolve_date_preset(date_preset)
        else:
            if not start_date or not end_date:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Custom date range requires both start_date and end_date.",
                )
            s_dt, e_dt = start_date, end_date
        return validate_backtest_date_range(s_dt, e_dt)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


def _load_owned_portfolio_holdings(
    db: Session,
    current_user: AppUser,
    portfolio_id: Optional[uuid.UUID],
    portfolio_version_id: Optional[uuid.UUID],
) -> tuple[InvestorPortfolio, PortfolioVersion, List[Dict[str, Any]]]:
    """Load an owned portfolio and target (or latest) version with its holdings for backtesting."""
    if not portfolio_id and not portfolio_version_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="portfolio_id or portfolio_version_id is required when source_type='lucid_portfolio'.",
        )

    if portfolio_version_id:
        version = (
            db.query(PortfolioVersion)
            .join(InvestorPortfolio, PortfolioVersion.portfolio_id == InvestorPortfolio.portfolio_id)
            .filter(
                PortfolioVersion.portfolio_version_id == portfolio_version_id,
                InvestorPortfolio.user_id == current_user.user_id,
            )
            .first()
        )
        if not version:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio version not found or unauthorized.")
        portfolio = db.query(InvestorPortfolio).filter(InvestorPortfolio.portfolio_id == version.portfolio_id).first()
    else:
        portfolio = (
            db.query(InvestorPortfolio)
            .filter(
                InvestorPortfolio.portfolio_id == portfolio_id,
                InvestorPortfolio.user_id == current_user.user_id,
            )
            .first()
        )
        if not portfolio:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Portfolio not found or unauthorized.")
        version = (
            db.query(PortfolioVersion)
            .filter(PortfolioVersion.portfolio_id == portfolio.portfolio_id)
            .order_by(desc(PortfolioVersion.version_number))
            .first()
        )
        if not version:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No generated version found for portfolio.")

    decisions = (
        db.query(PortfolioSecurityDecision)
        .options(
            joinedload(PortfolioSecurityDecision.listing).joinedload(InstrumentListing.exchange),
            joinedload(PortfolioSecurityDecision.security),
        )
        .filter(
            PortfolioSecurityDecision.portfolio_version_id == version.portfolio_version_id,
            PortfolioSecurityDecision.decision_status == "selected",
        )
        .order_by(desc(PortfolioSecurityDecision.target_weight_pct))
        .all()
    )

    items = []
    for d in decisions:
        sym = d.listing.symbol if d.listing else None
        exch = (d.listing.exchange.exchange_code if (d.listing and d.listing.exchange) else "NSE")
        isin = d.security.isin if d.security else None
        if not sym and d.security:
            sym = d.security.security_name
        if sym:
            items.append({
                "symbol": sym.upper(),
                "exchange": exch.upper(),
                "isin": isin,
                "weight_pct": float(d.target_weight_pct or 0.0),
            })

    if not items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Selected portfolio version contains no active stock holdings to backtest.",
        )
    return portfolio, version, items


@router.get("/metadata")
def get_backtest_metadata(
    pit_universe_code: str = Query("NIFTY_50", description="PIT index universe to validate for Mode B readiness"),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns dynamic rolling 5-year IST bounds, broker plans, Mode A/B flags, and disclosures."""
    _ensure_backtesting_enabled()
    ist_today = get_ist_today()
    min_dt, max_dt = compute_rolling_five_year_bounds(ist_today)
    mode_b = check_mode_b_availability(db, min_dt, max_dt, universe_index_code=pit_universe_code)

    broker_items = []
    for p in DEFAULT_BROKER_PROFILES.values():
        cur_dp = resolve_dp_charge_schedule(p.broker_id, as_of=max_dt, dp_account_type="standard")
        broker_items.append({
            "broker_id": p.broker_id,
            "broker_name": p.broker_name,
            "notes": p.notes,
            "dp_charge_per_sell_scrip": float(cur_dp.total_charge),
            "dp_depository_component": float(cur_dp.depository_component),
            "dp_broker_component": float(cur_dp.broker_component),
            "dp_gst_component": float(cur_dp.gst_amount),
            "dp_evidence_status": cur_dp.evidence_status,
            "dp_frequency": cur_dp.frequency,
        })

    fee_rows = (
        db.query(HistoricalFeeSchedule)
        .order_by(HistoricalFeeSchedule.effective_from.asc(), HistoricalFeeSchedule.exchange.asc())
        .all()
    )
    if fee_rows:
        fee_schedule_history = [
            {
                "schedule_id": fr.schedule_id,
                "exchange": fr.exchange,
                "broker_id": fr.broker_id,
                "cost_component": fr.cost_component,
                "security_category": fr.security_category,
                "exclusive_status": fr.exclusive_status,
                "dp_account_type": fr.dp_account_type,
                "calculation_basis": fr.calculation_basis,
                "side": fr.side,
                "rate_value": float(fr.rate_value),
                "gst_applicable": bool(fr.gst_applicable),
                "effective_from": fr.effective_from.isoformat(),
                "effective_until": fr.effective_until.isoformat() if fr.effective_until else None,
                "source_document": fr.source_document,
                "evidence_status": fr.evidence_status,
            }
            for fr in fee_rows
        ]
    else:
        fee_schedule_history = [
            {
                "schedule_id": sr["schedule_id"],
                "exchange": sr["exchange"],
                "broker_id": sr["broker_id"],
                "cost_component": sr["cost_component"],
                "security_category": sr["security_category"],
                "exclusive_status": sr["exclusive_status"],
                "dp_account_type": sr["dp_account_type"],
                "calculation_basis": sr["calculation_basis"],
                "side": sr["side"],
                "rate_value": float(sr["rate_value"]),
                "gst_applicable": bool(sr["gst_applicable"]),
                "effective_from": sr["effective_from"].isoformat(),
                "effective_until": sr["effective_until"].isoformat() if sr["effective_until"] else None,
                "source_document": sr["source_document"],
                "evidence_status": sr["evidence_status"],
            }
            for sr in build_historical_fee_schedule_seed_rows()
        ]

    return {
        "enabled": True,
        "public_sharing_enabled": bool(getattr(settings, "enable_public_backtest_sharing", False)),
        "timezone": "Asia/Kolkata",
        "ist_today": ist_today.isoformat(),
        "min_date": min_dt.isoformat(),
        "max_date": max_dt.isoformat(),
        "max_years": settings.backtest_max_years,
        "default_initial_capital": 100000.0,
        "risk_free_rate_pct": settings.risk_free_rate_pct,
        "presets": ["1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "CUSTOM"],
        "rebalance_options": [
            {"id": "monthly", "label": "Monthly Rebalancing (Default)", "description": "Resets weights at month start via T+1 next-day execution."},
            {"id": "buy_and_hold", "label": "Buy and Hold", "description": "Invests at start and holds without periodic rebalancing."},
            {"id": "quarterly", "label": "Quarterly Rebalancing", "description": "Resets weights every calendar quarter via T+1 execution."},
            {"id": "half_yearly", "label": "Half-Yearly Rebalancing", "description": "Resets weights every 6 months via T+1 execution."},
            {"id": "yearly", "label": "Yearly Rebalancing", "description": "Resets weights annually via T+1 execution."},
            {"id": "drift_threshold", "label": "Drift-Threshold Rebalancing", "description": "Triggers T+1 rebalance whenever any holding deviates beyond threshold."},
        ],
        "broker_profiles": broker_items,
        "dp_account_options": [
            {"id": "standard", "label": "Standard Demat Holder (Default)", "description": "Applies CDSL/NSDL + broker DP schedule (Zerodha ₹15.34 from Oct 2024; ₹15.93 prior)."},
            {"id": "female_primary", "label": "Female Primary Holder (₹0.25 CDSL Waiver)", "description": "Applies CDSL Oct 2024+ ₹0.25 + GST waiver when supported (Zerodha ₹15.05 Oct 2024+)."},
            {"id": "custom_dp", "label": "Custom DP Charge (₹/Sell Scrip-Day)", "description": "Applies explicit user-specified DP charge inclusive of 18% GST per sell ISIN per settlement day."},
            {"id": "none", "label": "Exclude DP Charges (₹0)", "description": "Simulates exchange/statutory & brokerage costs with ₹0 DP fee override."},
        ],
        "fee_schedule_history": fee_schedule_history,
        "cost_model_version": COST_MODEL_VERSION,
        "modes": {
            "MODE_A_HISTORICAL_BASKET": {
                "available": True,
                "label": "Mode A: Historical Basket Simulation",
                "description": "Simulates today's/saved portfolio stock basket over past prices (includes retrospective selection-bias disclosure).",
            },
            "MODE_B_POINT_IN_TIME": {
                "available": mode_b["available"],
                "label": "Mode B: Point-in-Time Lucid Strategy Backtest",
                "description": mode_b["reason"],
                "gaps": mode_b.get("gaps", []),
                "warnings": mode_b.get("warnings", []),
                "diagnostics": mode_b.get("diagnostics", {}),
            },
        },
        "pit_universes": [
            {"id": "NIFTY_50", "label": "Nifty 50 Historical Constituent Ledger (2021–2026 Verified)", "evidence": "verified"},
            {"id": "NIFTY_500", "label": "Nifty 500 Universe (Official Archive Snapshot)", "evidence": "official_snapshot"},
            {"id": "NIFTY_MIDCAP_150", "label": "Nifty Midcap 150 Universe (Official Archive Snapshot)", "evidence": "official_snapshot"},
            {"id": "NIFTY_SMALLCAP_250", "label": "Nifty Smallcap 250 Universe (Official Archive Snapshot)", "evidence": "official_snapshot"},
            {"id": "SURVIVORSHIP_NSE_ALL", "label": "Survivorship-Free NSE Pool (Incl. Delisted/Suspended)", "evidence": "survivorship_nse_master"},
        ],
        "style_benchmark_options": [
            {"id": "AUTO", "label": "Auto-Match Portfolio Style / Market Cap"},
            {"id": "NIFTY_MIDCAP_150", "label": "Nifty Midcap 150 (Mid-Cap Peer Benchmark)"},
            {"id": "NIFTY_SMALLCAP_250", "label": "Nifty Smallcap 250 (Small-Cap Peer Benchmark)"},
            {"id": "NONE", "label": "Large/Broad TRI Only (Nifty 50 + Nifty 500 TRI)"},
        ],
        "engine_version": ENGINE_VERSION,
        "methodology_version": METHODOLOGY_VERSION,
    }


@router.get("/import-sources")
def list_backtest_import_sources(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns all portfolios and historical versions owned by the user for one-click backtest import."""
    _ensure_backtesting_enabled()
    portfolios = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.user_id == current_user.user_id)
        .order_by(desc(InvestorPortfolio.updated_at))
        .all()
    )
    if not portfolios:
        return {"portfolios": []}

    portfolio_ids = [p.portfolio_id for p in portfolios]
    all_versions = (
        db.query(PortfolioVersion)
        .filter(PortfolioVersion.portfolio_id.in_(portfolio_ids))
        .order_by(desc(PortfolioVersion.version_number))
        .all()
    )
    versions_by_pid: Dict[uuid.UUID, List[PortfolioVersion]] = {}
    version_ids: List[uuid.UUID] = []
    for v in all_versions:
        versions_by_pid.setdefault(v.portfolio_id, []).append(v)
        version_ids.append(v.portfolio_version_id)

    decisions_by_vid: Dict[uuid.UUID, List[PortfolioSecurityDecision]] = {}
    if version_ids:
        all_decisions = (
            db.query(PortfolioSecurityDecision)
            .options(
                joinedload(PortfolioSecurityDecision.listing).joinedload(InstrumentListing.exchange),
                joinedload(PortfolioSecurityDecision.security)
                .joinedload(Security.company)
                .selectinload(Company.industries)
                .joinedload(CompanyIndustry.industry)
                .joinedload(Industry.sector),
            )
            .filter(
                PortfolioSecurityDecision.portfolio_version_id.in_(version_ids),
                PortfolioSecurityDecision.decision_status == "selected",
            )
            .order_by(desc(PortfolioSecurityDecision.target_weight_pct))
            .all()
        )
        for d in all_decisions:
            decisions_by_vid.setdefault(d.portfolio_version_id, []).append(d)

    out = []
    for p in portfolios:
        ver_list = []
        for v in versions_by_pid.get(p.portfolio_id, []):
            holdings = []
            for d in decisions_by_vid.get(v.portfolio_version_id, []):
                sym = d.listing.symbol if d.listing else None
                if not sym:
                    continue
                sec_name = "Indian Equities"
                if d.security and d.security.company and d.security.company.industries:
                    ind = d.security.company.industries[0].industry
                    if ind and ind.sector:
                        sec_name = ind.sector.sector_name
                holdings.append({
                    "symbol": sym.upper(),
                    "company_name": (d.security.company.legal_name if (d.security and d.security.company) else d.security.security_name) if d.security else sym,
                    "isin": d.security.isin if d.security else None,
                    "exchange": (d.listing.exchange.exchange_code if (d.listing and d.listing.exchange) else "NSE").upper(),
                    "sector_name": sec_name,
                    "weight_pct": float(d.target_weight_pct or 0.0),
                    "rationale": d.decision_reason,
                })
            ver_list.append({
                "portfolio_version_id": str(v.portfolio_version_id),
                "version_number": v.version_number,
                "version_status": v.version_status,
                "risk_category": v.risk_category,
                "investment_amount": float(v.investment_amount),
                "generated_at": v.generated_at.isoformat(),
                "holdings_count": len(holdings),
                "holdings": holdings,
            })
        out.append({
            "portfolio_id": str(p.portfolio_id),
            "portfolio_name": p.portfolio_name,
            "portfolio_status": p.portfolio_status,
            "updated_at": p.updated_at.isoformat(),
            "versions": ver_list,
        })
    return {"portfolios": out}


@router.get("/csv-template")
def download_backtest_csv_template():
    """Returns downloadable CSV template for portfolio backtest import."""
    template = (
        "symbol,exchange,weight_pct,isin\n"
        "RELIANCE,NSE,25.0,INE002A01018\n"
        "TCS,NSE,25.0,INE467B01029\n"
        "HDFCBANK,NSE,25.0,INE040A01034\n"
        "INFY,NSE,25.0,INE009A01021\n"
    )
    return Response(
        content=template,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="lucid_backtest_template.csv"'},
    )


@router.post("/validate-import")
def validate_backtest_import(
    payload: ValidateImportRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Validates manually entered securities and weights dynamically against NSE/BSE universe."""
    _ensure_backtesting_enabled()
    items = [h.model_dump() for h in payload.holdings]
    return resolve_backtest_securities(db, items)


@router.post("/import-csv")
def import_backtest_csv(
    file: UploadFile = File(...),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Parses and strictly validates CSV file containing symbols, exchanges, ISINs, and optional weights."""
    _ensure_backtesting_enabled()
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv files are accepted.")

    raw_bytes = file.file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty.")
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file exceeds maximum 2 MB size limit.")

    try:
        text_body = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text_body = raw_bytes.decode("latin1", errors="replace")

    rows = list(csv.reader(io.StringIO(text_body)))
    if len(rows) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV must contain a header row and at least one security row.")
    if len(rows) > 105:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 100 holdings supported per backtest CSV upload.")

    headers = [h.strip().lower() for h in rows[0]]
    col_map: Dict[str, int] = {}
    for idx, h in enumerate(headers):
        if h in ("symbol", "ticker", "stock", "scrip", "instrument"):
            col_map["symbol"] = idx
        elif h in ("exchange", "mkt", "market"):
            col_map["exchange"] = idx
        elif h in ("weight", "weight_pct", "allocation", "allocation_pct", "pct"):
            col_map["weight_pct"] = idx
        elif h in ("isin", "isin_code"):
            col_map["isin"] = idx
        elif h in ("bse_group", "group"):
            col_map["bse_group"] = idx

    if "symbol" not in col_map and "isin" not in col_map:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV header must include 'symbol' (or 'ticker'/'isin').",
        )

    parsed_items: List[Dict[str, Any]] = []
    for row in rows[1:]:
        if not row or not any(cell.strip() for cell in row):
            continue
        sym_v = row[col_map["symbol"]].strip() if "symbol" in col_map and col_map["symbol"] < len(row) else ""
        exch_v = row[col_map["exchange"]].strip() if "exchange" in col_map and col_map["exchange"] < len(row) else None
        isin_v = row[col_map["isin"]].strip() if "isin" in col_map and col_map["isin"] < len(row) else None
        grp_v = row[col_map["bse_group"]].strip() if "bse_group" in col_map and col_map["bse_group"] < len(row) else None
        wt_v = row[col_map["weight_pct"]].strip().replace("%", "") if "weight_pct" in col_map and col_map["weight_pct"] < len(row) else None
        item_dict: Dict[str, Any] = {
            "symbol": sym_v,
            "exchange": exch_v,
            "isin": isin_v,
            "weight_pct": wt_v if wt_v != "" else None,
        }
        if grp_v:
            item_dict["bse_group"] = grp_v
        parsed_items.append(item_dict)

    if not parsed_items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No non-empty holding rows found in CSV.")

    res = resolve_backtest_securities(db, parsed_items)
    res["filename"] = file.filename
    res["rows_parsed"] = len(parsed_items)
    return res


@router.get("/readiness")
def get_backtest_readiness(
    backtest_mode: str = Query("MODE_B_POINT_IN_TIME", pattern="^(MODE_A_HISTORICAL_BASKET|MODE_B_POINT_IN_TIME)$"),
    pit_universe_code: str = Query("NIFTY_50"),
    date_preset: Optional[str] = Query("3Y"),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns a live PostgreSQL-backed 8-row historical data readiness table for the selected mode and window."""
    _ensure_backtesting_enabled()
    s_dt, e_dt = _resolve_dates_from_inputs(date_preset, start_date, end_date)
    return build_backtest_readiness_report(
        db=db,
        start_date=s_dt,
        end_date=e_dt,
        backtest_mode=backtest_mode,
        universe_index_code=pit_universe_code,
    )


@router.post("/preflight")
def backtest_preflight_check(
    payload: BacktestPreflightRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Checks date validation, Mode A/B eligibility, security history completeness, and TRI availability before execution."""
    _ensure_backtesting_enabled()
    s_dt, e_dt = _resolve_dates_from_inputs(payload.date_preset, payload.start_date, payload.end_date)
    univ_code = (payload.pit_universe_code or "NIFTY_50").strip().upper()
    readiness = build_backtest_readiness_report(
        db=db,
        start_date=s_dt,
        end_date=e_dt,
        backtest_mode=payload.backtest_mode,
        universe_index_code=univ_code,
    )

    if payload.backtest_mode == "MODE_B_POINT_IN_TIME":
        mb = check_mode_b_availability(db, s_dt, e_dt, universe_index_code=univ_code)
        if not mb["available"]:
            return {
                "ready": False,
                "mode_b_error": mb["reason"],
                "readiness_report": readiness,
                "requested_start_date": s_dt.isoformat(),
                "requested_end_date": e_dt.isoformat(),
            }
        if not payload.holdings:
            return {
                "ready": True,
                "readiness_report": readiness,
                "warnings": list(dict.fromkeys(mb.get("warnings", []))),
                "requested_start_date": s_dt.isoformat(),
                "requested_end_date": e_dt.isoformat(),
            }

    if not payload.holdings:
        return {
            "ready": False,
            "readiness_report": readiness,
            "requested_start_date": s_dt.isoformat(),
            "requested_end_date": e_dt.isoformat(),
        }

    res_sec = resolve_backtest_securities(db, [h.model_dump() for h in payload.holdings])
    if not res_sec["valid_items"]:
        return {
            "ready": False,
            "security_validation": res_sec,
            "readiness_report": readiness,
            "requested_start_date": s_dt.isoformat(),
            "requested_end_date": e_dt.isoformat(),
        }

    bench = fetch_and_cache_benchmark_tri(
        db,
        start_date=s_dt,
        end_date=e_dt,
        allow_live_fetch=payload.allow_live_fetch,
        allow_price_index_fallback=payload.allow_price_index_fallback,
    )
    n50_dates = sorted(bench["series"].get("NIFTY_50_TRI", {}).keys())
    n500_dates = sorted(bench["series"].get("NIFTY_500_TRI", {}).keys())
    expected_dates = n50_dates or n500_dates

    hist = fetch_and_cache_security_history(
        db,
        resolved_items=res_sec["valid_items"],
        start_date=s_dt,
        end_date=e_dt,
        expected_trading_dates=expected_dates,
        allow_live_fetch=payload.allow_live_fetch,
    )

    incomplete = [c for c in hist["coverage"] if c["history_status"] != "COMPLETE"]
    return {
        "ready": res_sec["can_proceed"],
        "requested_start_date": s_dt.isoformat(),
        "requested_end_date": e_dt.isoformat(),
        "security_validation": res_sec,
        "benchmark_metadata": bench["metadata"],
        "coverage": hist["coverage"],
        "incomplete_securities": incomplete,
        "readiness_report": readiness,
        "warnings": list(dict.fromkeys(bench["warnings"] + hist["warnings"])),
        "data_provenance": hist["data_provenance"],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_and_run_backtest(
    payload: CreateBacktestRequest,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates a persisted BacktestRun and executes simulation cleanly without blocking FastAPI's event loop."""
    _ensure_backtesting_enabled()
    s_dt, e_dt = _resolve_dates_from_inputs(payload.date_preset, payload.start_date, payload.end_date)

    pit_universe_code = (payload.pit_universe_code or "NIFTY_50").strip().upper()
    style_benchmark_code = (payload.style_benchmark_code or "AUTO").strip().upper()
    regime_tilt_enabled = bool(payload.regime_tilt_enabled)

    if payload.backtest_mode not in ("MODE_A_HISTORICAL_BASKET", "MODE_B_POINT_IN_TIME"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid backtest_mode.")
    if payload.backtest_mode == "MODE_B_POINT_IN_TIME":
        mb = check_mode_b_availability(db, s_dt, e_dt, universe_index_code=pit_universe_code)
        if not mb["available"]:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=mb["reason"])

    if payload.rebalance_frequency not in ("buy_and_hold", "monthly", "quarterly", "half_yearly", "yearly", "drift_threshold"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid rebalance_frequency.")
    if payload.allocation_method not in ("lucid_recommended", "equal_weight", "custom"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid allocation_method.")
    if payload.dividend_handling not in ("accumulate_cash", "reinvest_pro_rata"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid dividend_handling.")

    portfolio_id_ref = payload.portfolio_id
    version_id_ref = payload.portfolio_version_id
    portfolio_gen_at: Optional[datetime] = None
    auto_title = payload.title

    valid_items: List[Dict[str, Any]] = []
    if payload.backtest_mode == "MODE_B_POINT_IN_TIME" and pit_universe_code != "CUSTOM_BASKET":
        if not auto_title:
            auto_title = f"Mode B PIT Strategy ({pit_universe_code} | {s_dt} to {e_dt})"
        if payload.holdings:
            sec_check = resolve_backtest_securities(
                db, [h.model_dump() for h in payload.holdings], allow_historical_inactive=True
            )
            valid_items = sec_check["valid_items"]
    else:
        if payload.source_type == "lucid_portfolio" and not payload.holdings:
            port_obj, ver_obj, imported_items = _load_owned_portfolio_holdings(db, current_user, portfolio_id_ref, version_id_ref)
            portfolio_id_ref = port_obj.portfolio_id
            version_id_ref = ver_obj.portfolio_version_id
            portfolio_gen_at = ver_obj.generated_at
            raw_holdings = imported_items
            if not auto_title:
                auto_title = f"{port_obj.portfolio_name or 'Lucid Portfolio'} v#{ver_obj.version_number} ({s_dt} to {e_dt})"
        else:
            if not payload.holdings:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="holdings list is required.")
            if payload.portfolio_version_id or payload.portfolio_id:
                port_obj, ver_obj, _ = _load_owned_portfolio_holdings(db, current_user, payload.portfolio_id, payload.portfolio_version_id)
                portfolio_id_ref = port_obj.portfolio_id
                version_id_ref = ver_obj.portfolio_version_id
                portfolio_gen_at = ver_obj.generated_at
            raw_holdings = [h.model_dump() for h in payload.holdings]
            if not auto_title:
                auto_title = f"Custom Portfolio Backtest ({len(raw_holdings)} stocks | {s_dt} to {e_dt})"

        # Server-side security & weight validation (never trust frontend alone)
        sec_check = resolve_backtest_securities(
            db,
            raw_holdings,
            allow_historical_inactive=(payload.backtest_mode == "MODE_B_POINT_IN_TIME"),
        )
        if not sec_check["can_proceed"]:
            errs = [
                it["reason"]
                for bucket in ("invalid_items", "inactive_items", "unsupported_items")
                for it in sec_check[bucket]
            ]
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "message": "Portfolio contains invalid, inactive, or unsupported securities.",
                    "errors": errs,
                    "validation": sec_check,
                },
            )

        valid_items = sec_check["valid_items"]
        if payload.backtest_mode != "MODE_B_POINT_IN_TIME" and payload.allocation_method != "equal_weight":
            w_sum = sum(float(it.get("weight_pct") or 0.0) for it in valid_items)
            if w_sum <= 0:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Total stock allocation weight must exceed 0%.")
            if payload.allocation_method == "custom" and abs((w_sum + float(payload.cash_reserve_pct)) - 100.0) > 0.5:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Custom weights ({w_sum:.2f}%) + cash ({payload.cash_reserve_pct:.2f}%) must equal 100%.",
                )

    effective_dp_account_type = payload.dp_account_type or "standard"
    effective_include_dp = False if effective_dp_account_type == "none" else bool(payload.include_dp_charges)
    if effective_include_dp and effective_dp_account_type == "custom_dp" and payload.custom_dp_charge is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Custom DP account type requires custom_dp_charge (₹ per sell ISIN per settlement day).",
        )

    # Deduplicate rapid duplicate backtest submissions cleanly
    idem_payload = {
        "u": str(current_user.user_id),
        "p": str(portfolio_id_ref) if portfolio_id_ref else None,
        "pv": str(version_id_ref) if version_id_ref else None,
        "m": payload.backtest_mode,
        "pit": pit_universe_code if payload.backtest_mode == "MODE_B_POINT_IN_TIME" else None,
        "sty": style_benchmark_code,
        "reg": regime_tilt_enabled,
        "mh": payload.mode_b_max_holdings if payload.backtest_mode == "MODE_B_POINT_IN_TIME" else None,
        "rc": payload.risk_category,
        "mdp": payload.missing_data_policy,
        "alf": bool(payload.allow_live_fetch),
        "apif": bool(payload.allow_price_index_fallback),
        "amb": bool(payload.allow_missing_benchmarks),
        "s": s_dt.isoformat(),
        "e": e_dt.isoformat(),
        "cap": round(float(payload.initial_capital), 2),
        "cash": round(float(payload.cash_reserve_pct), 4),
        "alloc": payload.allocation_method,
        "reb": payload.rebalance_frequency,
        "drift": payload.drift_threshold_pct,
        "div": payload.dividend_handling,
        "costs": payload.include_transaction_costs,
        "brk": payload.broker_profile_id,
        "cb_p": payload.custom_brokerage_pct,
        "cb_f": payload.custom_brokerage_flat,
        "slip": payload.slippage_bps,
        "dp_inc": effective_include_dp,
        "dp_acc": effective_dp_account_type,
        "dp_cust": payload.custom_dp_charge,
        "h": [
            (it["symbol"], it["exchange"], it.get("weight_pct"), it.get("bse_group"), it.get("bse_exclusive"))
            for it in valid_items
        ],
    }
    idem_key = hashlib.sha256(json.dumps(idem_payload, sort_keys=True).encode("utf-8")).hexdigest()[:40]

    # Reuse active running job with same key for current user to prevent duplicate expensive runs
    existing_active = (
        db.query(BacktestRun)
        .filter(
            BacktestRun.user_id == current_user.user_id,
            BacktestRun.idempotency_key == idem_key,
            BacktestRun.status.in_(list(_ACTIVE_STATUSES)),
        )
        .first()
    )
    if existing_active:
        return {
            "backtest_id": str(existing_active.backtest_id),
            "status": existing_active.status,
            "status_message": existing_active.status_message,
            "deduplicated": True,
        }

    run = BacktestRun(
        user_id=current_user.user_id,
        idempotency_key=idem_key,
        title=auto_title[:200],
        backtest_mode=payload.backtest_mode,
        source_type=payload.source_type,
        portfolio_id=portfolio_id_ref,
        portfolio_version_id=version_id_ref,
        portfolio_generated_at=portfolio_gen_at,
        requested_start_date=s_dt,
        requested_end_date=e_dt,
        initial_capital=payload.initial_capital,
        cash_reserve_pct=payload.cash_reserve_pct,
        allocation_method=payload.allocation_method,
        rebalance_frequency=payload.rebalance_frequency,
        drift_threshold_pct=payload.drift_threshold_pct,
        dividend_handling=payload.dividend_handling,
        include_transaction_costs=payload.include_transaction_costs,
        broker_profile_id=payload.broker_profile_id,
        custom_brokerage_pct=payload.custom_brokerage_pct,
        custom_brokerage_flat=payload.custom_brokerage_flat,
        slippage_bps=payload.slippage_bps,
        include_dp_charges=effective_include_dp,
        dp_account_type=effective_dp_account_type,
        custom_dp_charge=payload.custom_dp_charge,
        fee_schedule_version=COST_MODEL_VERSION,
        pit_universe_code=pit_universe_code if payload.backtest_mode == "MODE_B_POINT_IN_TIME" else None,
        style_benchmark_code=style_benchmark_code,
        regime_tilt_enabled=regime_tilt_enabled,
        risk_free_rate_pct=settings.risk_free_rate_pct,
        status="preparing",
        status_message="Preparing backtest execution...",
        engine_version=ENGINE_VERSION,
        methodology_version=METHODOLOGY_VERSION,
        input_composition_json=valid_items,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    job_payload = {
        "holdings": valid_items,
        "requested_start_date": s_dt,
        "requested_end_date": e_dt,
        "backtest_mode": payload.backtest_mode,
        "pit_universe_code": pit_universe_code,
        "style_benchmark_code": style_benchmark_code,
        "regime_tilt_enabled": regime_tilt_enabled,
        "mode_b_max_holdings": payload.mode_b_max_holdings,
        "risk_category": payload.risk_category,
        "missing_data_policy": payload.missing_data_policy,
        "allow_live_fetch": payload.allow_live_fetch,
        "allow_price_index_fallback": payload.allow_price_index_fallback,
        "allow_missing_benchmarks": payload.allow_missing_benchmarks,
    }

    if payload.run_sync:
        await asyncio.to_thread(run_persisted_backtest_job, SessionLocal, run.backtest_id, job_payload)
        db.expire_all()
        db.refresh(run)
    else:
        _BACKTEST_EXECUTOR.submit(run_persisted_backtest_job, SessionLocal, run.backtest_id, job_payload)

    return {
        "backtest_id": str(run.backtest_id),
        "title": run.title,
        "status": run.status,
        "status_message": run.status_message,
        "error_message": run.error_message,
        "requested_start_date": run.requested_start_date.isoformat(),
        "requested_end_date": run.requested_end_date.isoformat(),
        "effective_start_date": run.effective_start_date.isoformat() if run.effective_start_date else None,
        "effective_end_date": run.effective_end_date.isoformat() if run.effective_end_date else None,
        "deduplicated": False,
    }


@router.get("")
def list_backtests(
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists all persisted backtest runs owned by the authenticated user."""
    _ensure_backtesting_enabled()
    runs = (
        db.query(BacktestRun)
        .filter(BacktestRun.user_id == current_user.user_id)
        .order_by(desc(BacktestRun.created_at))
        .all()
    )
    out = []
    for r in runs:
        sm = r.summary_metrics_json or {}
        bm = r.benchmark_metrics_json or {}
        n50 = bm.get("nifty50_tri") or {}
        n500 = bm.get("nifty500_tri") or {}
        out.append({
            "backtest_id": str(r.backtest_id),
            "title": r.title,
            "backtest_mode": r.backtest_mode,
            "source_type": r.source_type,
            "portfolio_id": str(r.portfolio_id) if r.portfolio_id else None,
            "portfolio_version_id": str(r.portfolio_version_id) if r.portfolio_version_id else None,
            "requested_start_date": r.requested_start_date.isoformat(),
            "requested_end_date": r.requested_end_date.isoformat(),
            "effective_start_date": r.effective_start_date.isoformat() if r.effective_start_date else None,
            "effective_end_date": r.effective_end_date.isoformat() if r.effective_end_date else None,
            "initial_capital": float(r.initial_capital),
            "rebalance_frequency": r.rebalance_frequency,
            "allocation_method": r.allocation_method,
            "include_transaction_costs": r.include_transaction_costs,
            "status": r.status,
            "status_message": r.status_message,
            "error_message": r.error_message,
            "portfolio_return_pct": sm.get("total_return_pct"),
            "portfolio_cagr_pct": sm.get("cagr_pct"),
            "nifty50_tri_return_pct": n50.get("total_return_pct"),
            "nifty500_tri_return_pct": n500.get("total_return_pct"),
            "created_at": r.created_at.isoformat(),
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            "holdings_count": len(r.input_composition_json or []),
        })
    return {"backtests": out}


@router.get("/{backtest_id}")
def get_backtest_status(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns backtest configuration, live lifecycle status, and high-level metadata."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    replay_prof = (((r.data_quality_json or {}).get("replay_metadata") or {}).get("investor_profile_used") or {})
    init_meta = (((r.allocation_snapshots_json or {}).get("initial_executed") or {}).get("pit_metadata") or {})
    return {
        "backtest_id": str(r.backtest_id),
        "title": r.title,
        "backtest_mode": r.backtest_mode,
        "source_type": r.source_type,
        "portfolio_id": str(r.portfolio_id) if r.portfolio_id else None,
        "portfolio_version_id": str(r.portfolio_version_id) if r.portfolio_version_id else None,
        "portfolio_generated_at": r.portfolio_generated_at.isoformat() if r.portfolio_generated_at else None,
        "requested_start_date": r.requested_start_date.isoformat(),
        "requested_end_date": r.requested_end_date.isoformat(),
        "effective_start_date": r.effective_start_date.isoformat() if r.effective_start_date else None,
        "effective_end_date": r.effective_end_date.isoformat() if r.effective_end_date else None,
        "initial_capital": float(r.initial_capital),
        "cash_reserve_pct": float(r.cash_reserve_pct),
        "allocation_method": r.allocation_method,
        "rebalance_frequency": r.rebalance_frequency,
        "drift_threshold_pct": float(r.drift_threshold_pct) if r.drift_threshold_pct is not None else None,
        "dividend_handling": r.dividend_handling,
        "include_transaction_costs": r.include_transaction_costs,
        "broker_profile_id": r.broker_profile_id,
        "custom_brokerage_pct": float(r.custom_brokerage_pct) if r.custom_brokerage_pct is not None else None,
        "custom_brokerage_flat": float(r.custom_brokerage_flat) if r.custom_brokerage_flat is not None else None,
        "slippage_bps": float(r.slippage_bps),
        "include_dp_charges": bool(getattr(r, "include_dp_charges", True)),
        "dp_account_type": getattr(r, "dp_account_type", "standard"),
        "custom_dp_charge": float(r.custom_dp_charge) if getattr(r, "custom_dp_charge", None) is not None else None,
        "fee_schedule_version": getattr(r, "fee_schedule_version", COST_MODEL_VERSION),
        "pit_universe_code": getattr(r, "pit_universe_code", None),
        "style_benchmark_code": getattr(r, "style_benchmark_code", None),
        "regime_tilt_enabled": bool(getattr(r, "regime_tilt_enabled", True)),
        "risk_category": replay_prof.get("risk_category") or init_meta.get("risk_category") or "moderate",
        "mode_b_max_holdings": init_meta.get("selected_count") or None,
        "status": r.status,
        "status_message": r.status_message,
        "error_message": r.error_message,
        "input_composition": r.input_composition_json,
        "engine_version": r.engine_version,
        "methodology_version": r.methodology_version,
        "created_at": r.created_at.isoformat(),
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
    }


def _enrich_legacy_allocation_snapshots(db: Session, r: BacktestRun) -> Dict[str, Any]:
    """Backfills Day-0 share/cost metrics and actions from persisted trades on legacy runs."""
    snaps = dict(r.allocation_snapshots_json or {})
    init_exec = dict(snaps.get("initial_executed") or {})
    reb_snaps = list(snaps.get("rebalance_snapshots") or [])
    reb_sum = snaps.get("rebalance_summary")

    needs_init_backfill = (
        init_exec.get("total_bought_shares") is None
        or init_exec.get("actions") is None
        or reb_sum is None
    )
    if not needs_init_backfill:
        return snaps

    init_date_str = str(init_exec.get("date") or (r.effective_start_date.isoformat() if r.effective_start_date else ""))
    day0_buys = []
    if init_date_str:
        try:
            init_dt = date.fromisoformat(init_date_str[:10])
            day0_buys = (
                db.query(BacktestTrade)
                .filter(
                    BacktestTrade.backtest_id == r.backtest_id,
                    BacktestTrade.execution_date == init_dt,
                    BacktestTrade.action == "BUY",
                )
                .order_by(BacktestTrade.symbol.asc())
                .all()
            )
        except Exception:
            day0_buys = []

    if day0_buys and init_exec.get("total_bought_shares") is None:
        tot_sh = sum(int(t.quantity or 0) for t in day0_buys)
        tot_inr = round(sum(float(t.gross_amount or 0.0) for t in day0_buys), 2)
        tot_cost = round(sum(float(t.total_cost or 0.0) for t in day0_buys), 2)
        weights_map = init_exec.get("weights") or {}
        actions = [
            {
                "symbol": t.symbol,
                "exchange": t.exchange,
                "status": "NEW_ADD",
                "before_shares": 0,
                "after_shares": int(t.quantity or 0),
                "delta_shares": int(t.quantity or 0),
                "execution_price": float(t.execution_price or 0.0),
                "buy_value_inr": float(t.gross_amount or 0.0),
                "sell_value_inr": 0.0,
                "transaction_cost_inr": float(t.total_cost or 0.0),
                "before_weight_pct": 0.0,
                "after_weight_pct": float(weights_map.get(t.symbol, 0.0)),
                "target_weight_pct": float((snaps.get("recommended") or {}).get(t.symbol, weights_map.get(t.symbol, 0.0))),
            }
            for t in day0_buys
        ]
        init_exec.update({
            "date": init_date_str,
            "signal_date": init_date_str,
            "execution_date": init_date_str,
            "new_stocks_added_count": len(day0_buys),
            "stocks_bought_count": len(day0_buys),
            "total_bought_shares": tot_sh,
            "total_buy_value_inr": tot_inr,
            "total_cost_inr": tot_cost,
            "actions": actions,
        })
        snaps["initial_executed"] = init_exec

    if reb_sum is None:
        init_cnt = int(init_exec.get("new_stocks_added_count") or len([w for w in (init_exec.get("weights") or {}).values() if float(w or 0) > 0]))
        snaps["rebalance_summary"] = {
            "rebalance_frequency": r.rebalance_frequency,
            "total_rebalance_events": len(reb_snaps),
            "initial_stocks_added": init_cnt,
            "initial_shares_bought": int(init_exec.get("total_bought_shares") or 0),
            "initial_buy_value_inr": float(init_exec.get("total_buy_value_inr") or 0.0),
            "total_new_stocks_added": sum(int(e.get("new_stocks_added_count", 0)) for e in reb_snaps),
            "total_stock_buys": sum(int(e.get("stocks_bought_count", 0)) for e in reb_snaps),
            "total_stock_sells": sum(int(e.get("stocks_sold_count", 0)) for e in reb_snaps),
            "total_stock_exits": sum(int(e.get("stocks_exited_count", 0)) for e in reb_snaps),
            "total_stock_holds": sum(int(e.get("stocks_held_count", 0)) for e in reb_snaps),
            "total_shares_bought": sum(int(e.get("total_bought_shares", 0)) for e in reb_snaps),
            "total_shares_sold": sum(int(e.get("total_sold_shares", 0)) for e in reb_snaps),
            "total_buy_value_inr": round(sum(float(e.get("total_buy_value_inr", 0.0)) for e in reb_snaps), 2),
            "total_sell_value_inr": round(sum(float(e.get("total_sell_value_inr", 0.0)) for e in reb_snaps), 2),
            "total_rebalance_costs_inr": round(sum(float(e.get("total_cost_inr", 0.0)) for e in reb_snaps), 2),
        }
    return snaps


@router.get("/{backtest_id}/results")
def get_backtest_results(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns full persisted performance metrics, benchmark comparisons, periodic returns, and disclosures."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    _ensure_completed(r)
    enriched_snapshots = _enrich_legacy_allocation_snapshots(db, r)
    return {
        "backtest_id": str(r.backtest_id),
        "title": r.title,
        "status": r.status,
        "backtest_mode": r.backtest_mode,
        "source_type": r.source_type,
        "portfolio_id": str(r.portfolio_id) if r.portfolio_id else None,
        "portfolio_version_id": str(r.portfolio_version_id) if r.portfolio_version_id else None,
        "portfolio_generated_at": r.portfolio_generated_at.isoformat() if r.portfolio_generated_at else None,
        "requested_start_date": r.requested_start_date.isoformat(),
        "requested_end_date": r.requested_end_date.isoformat(),
        "effective_start_date": r.effective_start_date.isoformat() if r.effective_start_date else None,
        "effective_end_date": r.effective_end_date.isoformat() if r.effective_end_date else None,
        "initial_capital": float(r.initial_capital),
        "config": {
            "cash_reserve_pct": float(r.cash_reserve_pct),
            "allocation_method": r.allocation_method,
            "rebalance_frequency": r.rebalance_frequency,
            "drift_threshold_pct": float(r.drift_threshold_pct) if r.drift_threshold_pct is not None else None,
            "dividend_handling": r.dividend_handling,
            "include_transaction_costs": r.include_transaction_costs,
            "broker_profile_id": r.broker_profile_id,
            "slippage_bps": float(r.slippage_bps),
            "include_dp_charges": bool(getattr(r, "include_dp_charges", True)),
            "dp_account_type": getattr(r, "dp_account_type", "standard"),
            "custom_dp_charge": float(r.custom_dp_charge) if getattr(r, "custom_dp_charge", None) is not None else None,
            "fee_schedule_version": getattr(r, "fee_schedule_version", COST_MODEL_VERSION),
            "pit_universe_code": getattr(r, "pit_universe_code", None),
            "style_benchmark_code": getattr(r, "style_benchmark_code", None),
            "regime_tilt_enabled": bool(getattr(r, "regime_tilt_enabled", True)),
            "risk_free_rate_pct": float(r.risk_free_rate_pct),
        },
        "input_composition": r.input_composition_json,
        "summary_metrics": r.summary_metrics_json,
        "benchmark_metrics": r.benchmark_metrics_json,
        "returns_breakdown": r.returns_breakdown_json,
        "transaction_summary": r.transaction_summary_json,
        "allocation_snapshots": enriched_snapshots,
        "data_quality": r.data_quality_json,
        "disclosures": r.disclosures_json,
        "created_at": r.created_at.isoformat(),
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
    }


@router.get("/{backtest_id}/equity-curve")
def get_backtest_equity_curve(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns normalized daily equity and drawdown curves across Lucid, Nifty 50 TRI, and Nifty 500 TRI."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    _ensure_completed(r)
    pts = (
        db.query(BacktestEquityPoint)
        .filter(BacktestEquityPoint.backtest_id == r.backtest_id)
        .order_by(BacktestEquityPoint.trade_date.asc())
        .all()
    )
    return {
        "backtest_id": str(r.backtest_id),
        "initial_capital": float(r.initial_capital),
        "points": [
            {
                "trade_date": p.trade_date.isoformat(),
                "portfolio_value": float(p.portfolio_value),
                "cash_balance": float(p.cash_balance),
                "invested_equity_value": float(p.invested_equity_value),
                "cumulative_dividends": float(p.cumulative_dividends),
                "cumulative_costs": float(p.cumulative_costs),
                "nifty50_tri_value": float(p.nifty50_tri_value) if p.nifty50_tri_value is not None else None,
                "nifty500_tri_value": float(p.nifty500_tri_value) if p.nifty500_tri_value is not None else None,
                "portfolio_drawdown_pct": float(p.portfolio_drawdown_pct),
                "nifty50_drawdown_pct": float(p.nifty50_drawdown_pct) if p.nifty50_drawdown_pct is not None else None,
                "nifty500_drawdown_pct": float(p.nifty500_drawdown_pct) if p.nifty500_drawdown_pct is not None else None,
                "style_benchmark_code": getattr(p, "style_benchmark_code", None),
                "style_benchmark_value": float(p.style_benchmark_value) if getattr(p, "style_benchmark_value", None) is not None else None,
                "style_benchmark_drawdown_pct": float(p.style_benchmark_drawdown_pct) if getattr(p, "style_benchmark_drawdown_pct", None) is not None else None,
                "market_regime": getattr(p, "market_regime", None),
                "india_vix": float(p.india_vix) if getattr(p, "india_vix", None) is not None else None,
            }
            for p in pts
        ],
    }


@router.get("/{backtest_id}/trades")
def get_backtest_trades(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns simulated initial, rebalancing, and dividend trade ledger for an owned completed backtest."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    _ensure_completed(r)
    trades = (
        db.query(BacktestTrade)
        .filter(BacktestTrade.backtest_id == r.backtest_id)
        .order_by(BacktestTrade.execution_date.asc(), BacktestTrade.action.asc(), BacktestTrade.symbol.asc())
        .all()
    )
    return {
        "backtest_id": str(r.backtest_id),
        "trades": [
            {
                "trade_id": str(t.trade_id),
                "signal_date": t.signal_date.isoformat(),
                "execution_date": t.execution_date.isoformat(),
                "symbol": t.symbol,
                "exchange": t.exchange,
                "action": t.action,
                "quantity": int(t.quantity),
                "execution_price": float(t.execution_price),
                "gross_amount": float(t.gross_amount),
                "brokerage": float(t.brokerage),
                "stt": float(t.stt),
                "exchange_charges": float(t.exchange_charges),
                "nse_ipft_charges": float(getattr(t, "nse_ipft_charges", 0.0) or 0.0),
                "sebi_charges": float(t.sebi_charges),
                "stamp_duty": float(t.stamp_duty),
                "gst": float(t.gst),
                "dp_charges": float(t.dp_charges),
                "dp_depository_component": float(getattr(t, "dp_depository_component", 0.0) or 0.0),
                "dp_broker_component": float(getattr(t, "dp_broker_component", 0.0) or 0.0),
                "dp_gst_component": float(getattr(t, "dp_gst_component", 0.0) or 0.0),
                "bse_group_used": getattr(t, "bse_group_used", None),
                "cost_evidence_status": getattr(t, "cost_evidence_status", "verified"),
                "slippage_cost": float(t.slippage_cost),
                "total_cost": float(t.total_cost),
                "net_cash_impact": float(t.net_cash_impact),
                "fee_schedule_id": t.fee_schedule_id,
                "reason": t.reason,
            }
            for t in trades
        ],
    }


@router.get("/{backtest_id}/contributions")
def get_backtest_contributions(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns stock-level and sector-level return attribution."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    _ensure_completed(r)
    contribs = (
        db.query(BacktestStockContribution)
        .filter(BacktestStockContribution.backtest_id == r.backtest_id)
        .order_by(desc(BacktestStockContribution.realized_unrealized_pnl))
        .all()
    )
    return {
        "backtest_id": str(r.backtest_id),
        "contributions": [
            {
                "symbol": c.symbol,
                "isin": c.isin,
                "exchange": c.exchange,
                "sector_name": c.sector_name,
                "target_weight_pct": float(c.target_weight_pct),
                "actual_initial_weight_pct": float(c.actual_initial_weight_pct),
                "ending_weight_pct": float(c.ending_weight_pct),
                "start_price": float(c.start_price) if c.start_price is not None else None,
                "end_price": float(c.end_price) if c.end_price is not None else None,
                "stock_return_pct": float(c.stock_return_pct) if c.stock_return_pct is not None else None,
                "realized_unrealized_pnl": float(c.realized_unrealized_pnl),
                "dividend_income": float(c.dividend_income),
                "transaction_costs": float(c.transaction_costs),
                "contribution_to_return_pct": float(c.contribution_to_return_pct),
                "available_observations": int(c.available_observations),
                "expected_observations": int(c.expected_observations),
                "missing_date_ranges": c.missing_date_ranges_json,
                "history_status": c.history_status,
            }
            for c in contribs
        ],
        "sector_contributions": (r.returns_breakdown_json or {}).get("sector_contributions", []),
    }


@router.get("/{backtest_id}/data-quality")
def get_backtest_data_quality(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns data provenance, methodology assumptions, warnings, and disclosures."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    return {
        "backtest_id": str(r.backtest_id),
        "status": r.status,
        "engine_version": r.engine_version,
        "methodology_version": r.methodology_version,
        "data_quality": r.data_quality_json,
        "disclosures": r.disclosures_json,
    }


@router.get("/{backtest_id}/export")
def export_backtest_report(
    backtest_id: uuid.UUID,
    format: str = Query("pdf", pattern="^(pdf|performance_csv|trades_csv|contributions_csv|recommendations_csv)$"),
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Exports consistent PDF report or sanitized CSV files strictly from stored DB results."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    _ensure_completed(r)

    points = (
        db.query(BacktestEquityPoint)
        .filter(BacktestEquityPoint.backtest_id == r.backtest_id)
        .order_by(BacktestEquityPoint.trade_date.asc())
        .all()
    )
    trades = (
        db.query(BacktestTrade)
        .filter(BacktestTrade.backtest_id == r.backtest_id)
        .order_by(BacktestTrade.execution_date.asc())
        .all()
    )
    contribs = (
        db.query(BacktestStockContribution)
        .filter(BacktestStockContribution.backtest_id == r.backtest_id)
        .order_by(desc(BacktestStockContribution.realized_unrealized_pnl))
        .all()
    )

    short_id = str(r.backtest_id)[:8]
    if format == "performance_csv":
        return Response(
            content=export_performance_csv(r, points),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="lucid_backtest_{short_id}_performance.csv"'},
        )
    if format == "trades_csv":
        return Response(
            content=export_trades_csv(r, trades),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="lucid_backtest_{short_id}_trades.csv"'},
        )
    if format == "contributions_csv":
        return Response(
            content=export_contributions_csv(r, contribs),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="lucid_backtest_{short_id}_contributions.csv"'},
        )
    if format == "recommendations_csv":
        return Response(
            content=export_recommendations_csv(r),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="lucid_backtest_{short_id}_recommendations.csv"'},
        )

    pdf_bytes = export_backtest_pdf(r, points, trades, contribs)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="lucid_backtest_{short_id}_report.pdf"'},
    )


@router.post("/{backtest_id}/cancel")
def cancel_backtest_run(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancels an active queued/running backtest job safely."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    if r.status in _ACTIVE_STATUSES:
        r.status = "cancelled"
        r.status_message = "Backtest cancelled by user."
        r.completed_at = datetime.now(timezone.utc)
        db.commit()
    return {"backtest_id": str(r.backtest_id), "status": r.status}


@router.delete("/{backtest_id}")
def delete_backtest_run(
    backtest_id: uuid.UUID,
    current_user: AppUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a saved backtest run without affecting underlying portfolios or market data."""
    _ensure_backtesting_enabled()
    r = _get_owned_backtest(db, backtest_id, current_user)
    db.delete(r)
    db.commit()
    return {"deleted": True, "backtest_id": str(backtest_id)}
