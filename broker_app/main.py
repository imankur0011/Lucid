"""
Standalone External Broker Basket & Backtesting Server.

Runs on an independent host/port (default 127.0.0.1:4000), separate from Lucid
(localhost:3000 / localhost:8000), acting as an external Indian broker terminal
where users can import Lucid-suggested stock baskets (via CSV, Order Slip text,
JSON, or 1-click cross-host handoff) and inspect full backtest results on the
broker web UI.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
import uuid

from fastapi import Depends, FastAPI, File, HTTPException, Query, Response, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend.config import settings
from backend.database import SessionLocal, engine, get_db
from backend.market_data.historical_data_service import (
    compute_rolling_five_year_bounds,
    fetch_and_cache_benchmark_tri,
    fetch_and_cache_security_history,
    get_ist_today,
    resolve_backtest_securities,
    resolve_date_preset,
    validate_backtest_date_range,
)
from backend.portfolio_engine.backtest_engine import (
    ENGINE_VERSION,
    METHODOLOGY_VERSION,
    simulate_backtest,
)
from backend.portfolio_engine.backtest_export import (
    export_backtest_pdf,
    export_contributions_csv,
    export_performance_csv,
    export_trades_csv,
)
from backend.portfolio_engine.transaction_costs import (
    COST_MODEL_VERSION,
    DEFAULT_BROKER_PROFILES,
    resolve_dp_charge_schedule,
)
from broker_app.importer import (
    parse_csv_basket,
    parse_json_basket,
    parse_text_basket,
    resolve_imported_basket,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_STORED_RUNS = 40
MAX_HANDOFF_ITEMS = 100
HANDOFF_TTL_SECONDS = 1800

_STORE_LOCK = threading.Lock()
_BROKER_RUNS: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_HANDOFF_BASKETS: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

app = FastAPI(
    title="ApexBroker Terminal — External Backtesting Host",
    description=(
        "Standalone external broker web UI and simulation host for importing Lucid-recommended "
        "equity baskets and running historical Nifty TRI & transaction-cost backtests."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:4000",
        "http://127.0.0.1:4000",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="broker_static")


@app.middleware("http")
async def _no_cache_broker_ui(request, call_next):
    """Prevents stale browser caching of HTML/JS/CSS on the external broker host."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


class BrokerHoldingInput(BaseModel):
    """Input holding specification with symbol, optional exchange, ISIN, weight, and BSE metadata."""
    symbol: str
    exchange: Optional[str] = None
    isin: Optional[str] = None
    weight_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    bse_group: Optional[str] = Field(None, max_length=20)
    bse_exclusive: Optional[bool] = None


class ParseImportRequest(BaseModel):
    """Request payload containing raw CSV, JSON, or text content to parse into broker holdings."""
    mode: str = Field("auto", pattern="^(auto|csv|json|text)$")
    content: str = Field(..., min_length=1, max_length=2_000_000)


class HandoffCreateRequest(BaseModel):
    """Request payload for storing a temporary portfolio handoff basket from Lucid or another source."""
    title: Optional[str] = Field(None, max_length=180)
    source: str = Field("lucid", max_length=40)
    portfolio_name: Optional[str] = None
    version_number: Optional[int] = None
    risk_category: Optional[str] = None
    initial_capital: Optional[float] = Field(None, ge=1000.0, le=1_000_000_000.0)
    investment_amount: Optional[float] = Field(None, ge=1000.0, le=1_000_000_000.0)
    cash_reserve_pct: Optional[float] = Field(0.0, ge=0.0, lt=100.0)
    unallocated_cash: Optional[float] = Field(None, ge=0.0)
    generated_at: Optional[str] = None
    holdings: List[Dict[str, Any]] = Field(..., min_length=1, max_length=100)


class BrokerBacktestRequest(BaseModel):
    """Request payload configuring a standalone broker backtest over an imported holdings basket."""
    title: Optional[str] = Field(None, max_length=180)
    source_format: str = Field("imported_basket", max_length=40)
    holdings: List[BrokerHoldingInput] = Field(..., min_length=1, max_length=100)
    initial_capital: float = Field(100000.0, ge=1000.0, le=1_000_000_000.0)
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
    allow_live_fetch: bool = True
    allow_price_index_fallback: bool = False


def _store_handoff_payload(payload_dict: Dict[str, Any]) -> str:
    """Store a timestamped broker handoff basket in memory, evicting expired or oldest entries, and return its UUID."""
    handoff_id = str(uuid.uuid4())
    now_ts = time.time()
    with _STORE_LOCK:
        stale_keys = [
            k for k, v in _HANDOFF_BASKETS.items()
            if (now_ts - float(v.get("_created_ts", 0))) > HANDOFF_TTL_SECONDS
        ]
        for k in stale_keys:
            _HANDOFF_BASKETS.pop(k, None)
        while len(_HANDOFF_BASKETS) >= MAX_HANDOFF_ITEMS:
            _HANDOFF_BASKETS.popitem(last=False)
        _HANDOFF_BASKETS[handoff_id] = {**payload_dict, "_created_ts": now_ts}
    return handoff_id


def _store_broker_run(run_record: Dict[str, Any]) -> None:
    """Cache a broker backtest run record in memory, evicting oldest runs once `MAX_STORED_RUNS` is reached."""
    run_id = run_record["backtest_id"]
    with _STORE_LOCK:
        while len(_BROKER_RUNS) >= MAX_STORED_RUNS:
            _BROKER_RUNS.popitem(last=False)
        _BROKER_RUNS[run_id] = run_record


def _resolve_dates(
    date_preset: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
) -> tuple[date, date]:
    """Resolve a preset or custom date bounds into a validated backtest range, raising HTTP 422 on invalid input."""
    if date_preset and date_preset.strip().upper() != "CUSTOM":
        s_dt, e_dt = resolve_date_preset(date_preset)
    else:
        if not start_date or not end_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Custom date range requires both start_date and end_date.",
            )
        s_dt, e_dt = start_date, end_date
    try:
        return validate_backtest_date_range(s_dt, e_dt)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


def _execute_broker_backtest_sync(
    req: BrokerBacktestRequest,
    s_dt: date,
    e_dt: date,
    valid_items: List[Dict[str, Any]],
    duplicate_items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Executes full benchmark fetch, price fetch, and deterministic backtest simulation."""
    db: Session = SessionLocal()
    try:
        bench_data = fetch_and_cache_benchmark_tri(
            db,
            start_date=s_dt,
            end_date=e_dt,
            allow_live_fetch=bool(req.allow_live_fetch),
            allow_price_index_fallback=bool(req.allow_price_index_fallback),
        )
        n50_dates = sorted(bench_data["series"].get("NIFTY_50_TRI", {}).keys())
        n500_dates = sorted(bench_data["series"].get("NIFTY_500_TRI", {}).keys())
        expected_dates = n50_dates or n500_dates

        if not n50_dates and not n500_dates:
            raise ValueError(
                "; ".join(bench_data["warnings"])
                or "Nifty 50 TRI & Nifty 500 TRI historical data is unavailable for this window."
            )

        hist_data = fetch_and_cache_security_history(
            db,
            resolved_items=valid_items,
            start_date=s_dt,
            end_date=e_dt,
            expected_trading_dates=expected_dates,
            allow_live_fetch=bool(req.allow_live_fetch),
        )

        effective_dp_type = req.dp_account_type or "standard"
        effective_dp = False if effective_dp_type == "none" else bool(req.include_dp_charges)

        sim = simulate_backtest(
            holdings=valid_items,
            price_frames=hist_data["price_frames"],
            requested_start_date=s_dt,
            requested_end_date=e_dt,
            initial_capital=float(req.initial_capital),
            cash_reserve_pct=float(req.cash_reserve_pct),
            allocation_method=req.allocation_method,
            rebalance_frequency=req.rebalance_frequency,
            drift_threshold_pct=float(req.drift_threshold_pct) if req.drift_threshold_pct is not None else None,
            dividend_handling=req.dividend_handling,
            include_transaction_costs=bool(req.include_transaction_costs),
            broker_profile_id=req.broker_profile_id,
            custom_brokerage_pct=float(req.custom_brokerage_pct) if req.custom_brokerage_pct is not None else None,
            custom_brokerage_flat=float(req.custom_brokerage_flat) if req.custom_brokerage_flat is not None else None,
            slippage_bps=float(req.slippage_bps),
            include_dp_charges=effective_dp,
            dp_account_type=effective_dp_type,
            custom_dp_charge=float(req.custom_dp_charge) if req.custom_dp_charge is not None else None,
            risk_free_rate_pct=float(settings.risk_free_rate_pct),
            benchmark_series=bench_data["series"],
            benchmark_metadata=bench_data["metadata"],
            missing_data_policy="common_start",
            portfolio_generated_at=None,
            coverage_report=hist_data["coverage"],
            data_provenance=hist_data["data_provenance"],
        )

        merged_warnings = list(dict.fromkeys(bench_data["warnings"] + hist_data["warnings"] + sim["data_quality"]["warnings"]))
        if duplicate_items:
            merged_warnings.append(
                f"Removed {len(duplicate_items)} duplicate NSE/BSE listing(s) via ISIN deduplication: "
                + ", ".join(d["symbol"] for d in duplicate_items)
            )
        sim["data_quality"]["warnings"] = merged_warnings
        sim["data_quality"]["has_warnings"] = len(merged_warnings) > 0
        sim["data_quality"]["coverage_by_security"] = hist_data["coverage"]

        backtest_id = str(uuid.uuid4())
        now_utc = datetime.now(timezone.utc)
        run_record = {
            "backtest_id": backtest_id,
            "title": req.title or f"Broker Backtest ({len(valid_items)} stocks | {s_dt} to {e_dt})",
            "status": "completed_with_warnings" if merged_warnings else "completed",
            "backtest_mode": "MODE_A_HISTORICAL_BASKET",
            "source_type": req.source_format or "external_broker_import",
            "requested_start_date": s_dt,
            "requested_end_date": e_dt,
            "effective_start_date": sim["effective_start_date"],
            "effective_end_date": sim["effective_end_date"],
            "initial_capital": float(req.initial_capital),
            "config": {
                "cash_reserve_pct": float(req.cash_reserve_pct),
                "allocation_method": req.allocation_method,
                "rebalance_frequency": req.rebalance_frequency,
                "drift_threshold_pct": float(req.drift_threshold_pct) if req.drift_threshold_pct is not None else None,
                "dividend_handling": req.dividend_handling,
                "include_transaction_costs": bool(req.include_transaction_costs),
                "broker_profile_id": req.broker_profile_id,
                "slippage_bps": float(req.slippage_bps),
                "include_dp_charges": bool(effective_dp and req.include_transaction_costs),
                "dp_account_type": effective_dp_type if effective_dp else "none",
                "custom_dp_charge": float(req.custom_dp_charge) if req.custom_dp_charge is not None else None,
                "fee_schedule_version": COST_MODEL_VERSION,
                "risk_free_rate_pct": float(settings.risk_free_rate_pct),
            },
            "input_composition": valid_items,
            "summary_metrics": sim["summary_metrics"],
            "benchmark_metrics": sim["benchmark_metrics"],
            "returns_breakdown": sim["returns_breakdown"],
            "transaction_summary": sim["transaction_summary"],
            "allocation_snapshots": sim["allocation_snapshots"],
            "data_quality": sim["data_quality"],
            "disclosures": sim["disclosures"],
            "equity_curve": sim["equity_curve"],
            "trades": sim["trades"],
            "contributions": sim["contributions"],
            "created_at": now_utc,
            "completed_at": now_utc,
        }
        return run_record
    finally:
        db.close()


def _build_export_adapters(rec: Dict[str, Any]):
    """Converts an in-memory broker backtest record into attribute objects for backtest_export."""
    cfg = rec["config"]
    run_ns = SimpleNamespace(
        backtest_id=rec["backtest_id"],
        title=rec["title"],
        backtest_mode=rec["backtest_mode"],
        source_type=rec["source_type"],
        requested_start_date=rec["requested_start_date"],
        requested_end_date=rec["requested_end_date"],
        effective_start_date=rec["effective_start_date"],
        effective_end_date=rec["effective_end_date"],
        initial_capital=rec["initial_capital"],
        allocation_method=cfg["allocation_method"],
        rebalance_frequency=cfg["rebalance_frequency"],
        drift_threshold_pct=cfg.get("drift_threshold_pct"),
        dividend_handling=cfg["dividend_handling"],
        include_transaction_costs=cfg["include_transaction_costs"],
        broker_profile_id=cfg["broker_profile_id"],
        slippage_bps=cfg["slippage_bps"],
        fee_schedule_version=cfg.get("fee_schedule_version", COST_MODEL_VERSION),
        engine_version=ENGINE_VERSION,
        summary_metrics_json=rec["summary_metrics"],
        benchmark_metrics_json=rec["benchmark_metrics"],
        transaction_summary_json=rec["transaction_summary"],
        allocation_snapshots_json=rec.get("allocation_snapshots", {}),
        data_quality_json=rec["data_quality"],
        disclosures_json=rec["disclosures"],
    )
    points_ns = [SimpleNamespace(**pt) for pt in rec["equity_curve"]]
    trades_ns = [SimpleNamespace(**tr) for tr in rec["trades"]]
    contribs_ns = [SimpleNamespace(**ct) for ct in rec["contributions"]]
    return run_ns, points_ns, trades_ns, contribs_ns


@app.get("/", include_in_schema=False)
def serve_broker_ui():
    """Serves the standalone External Broker Backtesting Web UI."""
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Broker Web UI assets not found.")
    return FileResponse(str(index_file))


@app.get("/api/broker/health")
def broker_health():
    """Health check endpoint confirming independent host operation."""
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False

    return {
        "service": "apex-broker-backtest-terminal",
        "status": "up" if db_ok else "degraded",
        "database_connected": db_ok,
        "engine_version": ENGINE_VERSION,
        "cost_model_version": COST_MODEL_VERSION,
        "default_host": os.environ.get("BROKER_HOST", "127.0.0.1"),
        "default_port": int(os.environ.get("BROKER_PORT", "4000")),
    }


@app.get("/api/broker/metadata")
def broker_metadata():
    """Returns rolling 5-year date bounds, broker tariff presets, and rebalance/DP options."""
    ist_today = get_ist_today()
    min_dt, max_dt = compute_rolling_five_year_bounds(ist_today)
    broker_items = []
    for p in DEFAULT_BROKER_PROFILES.values():
        cur_dp = resolve_dp_charge_schedule(p.broker_id, as_of=max_dt, dp_account_type="standard")
        broker_items.append({
            "broker_id": p.broker_id,
            "broker_name": p.broker_name,
            "notes": p.notes,
            "dp_charge_per_sell_scrip": float(cur_dp.total_charge),
        })

    return {
        "timezone": "Asia/Kolkata",
        "ist_today": ist_today.isoformat(),
        "min_date": min_dt.isoformat(),
        "max_date": max_dt.isoformat(),
        "presets": ["1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "CUSTOM"],
        "broker_profiles": broker_items,
        "dp_account_options": [
            {"id": "standard", "label": "Standard Demat Holder (Default)"},
            {"id": "female_primary", "label": "Female Primary Holder (CDSL Waiver)"},
            {"id": "custom_dp", "label": "Custom DP Charge (INR/Sell Scrip-Day)"},
            {"id": "none", "label": "Exclude DP Charges (Rs. 0)"},
        ],
        "rebalance_options": [
            {"id": "monthly", "label": "Monthly Rebalancing (Default)"},
            {"id": "buy_and_hold", "label": "Buy and Hold"},
            {"id": "quarterly", "label": "Quarterly Rebalancing"},
            {"id": "half_yearly", "label": "Half-Yearly Rebalancing"},
            {"id": "yearly", "label": "Yearly Rebalancing"},
            {"id": "drift_threshold", "label": "Drift Threshold (5%)"},
        ],
        "cost_model_version": COST_MODEL_VERSION,
        "engine_version": ENGINE_VERSION,
        "methodology_version": METHODOLOGY_VERSION,
    }


@app.get("/api/broker/securities/search")
def broker_search_securities(
    q: str = Query(..., min_length=1, max_length=80),
    limit: int = Query(10, ge=1, le=25),
):
    """Searches NSE/BSE listed securities so users can add or adjust stocks inside the broker UI."""
    try:
        from backend.services.company_resolution_service import company_resolution_service
    except ImportError:
        from services.company_resolution_service import company_resolution_service

    candidates = company_resolution_service.repo.search_candidates(q, limit=limit)
    return {
        "query": q,
        "results": [c.model_dump() for c in candidates],
    }


@app.post("/api/broker/import/parse")
def broker_parse_import(
    payload: ParseImportRequest,
    db: Session = Depends(get_db),
):
    """Parses and validates Lucid CSV, Zerodha CSV, Order Slip text, or JSON baskets."""
    mode = payload.mode
    content = payload.content.strip()
    try:
        if mode == "json":
            parsed = parse_json_basket(content)
        elif mode == "csv":
            parsed = parse_csv_basket(content)
        elif mode == "text":
            parsed = parse_text_basket(content)
        else:
            if content.startswith("{") or content.startswith("["):
                parsed = parse_json_basket(content)
            else:
                parsed = parse_text_basket(content)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return resolve_imported_basket(db, parsed)


@app.post("/api/broker/import/file")
def broker_import_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Accepts uploaded .csv, .json, or .txt basket files exported by Lucid."""
    fname = (file.filename or "").lower()
    if not fname.endswith((".csv", ".json", ".txt")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv, .json, or .txt files are supported.")

    raw_bytes = file.file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File exceeds 2 MB limit.")

    try:
        text_body = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text_body = raw_bytes.decode("latin1", errors="replace")

    try:
        if fname.endswith(".json") or text_body.lstrip().startswith(("{", "[")):
            parsed = parse_json_basket(text_body)
        elif fname.endswith(".csv"):
            parsed = parse_csv_basket(text_body)
        else:
            parsed = parse_text_basket(text_body)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    result = resolve_imported_basket(db, parsed)
    result["filename"] = file.filename
    return result


@app.post("/api/broker/handoff")
def create_broker_handoff(
    payload: HandoffCreateRequest,
    db: Session = Depends(get_db),
):
    """Receives a cross-origin basket handoff from Lucid and returns a short-lived handoff ID."""
    parsed = parse_json_basket(payload.model_dump())
    resolved = resolve_imported_basket(db, parsed)
    if not resolved["holdings"]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="No valid NSE/BSE stocks in handoff basket.")
    handoff_id = _store_handoff_payload(resolved)
    return {"handoff_id": handoff_id, "holdings_count": len(resolved["holdings"])}


@app.get("/api/broker/handoff/{handoff_id}")
def get_broker_handoff(handoff_id: str):
    """Retrieves an imported basket handoff payload by ID."""
    with _STORE_LOCK:
        item = _HANDOFF_BASKETS.get(handoff_id)
    if not item or (time.time() - float(item.get("_created_ts", 0))) > HANDOFF_TTL_SECONDS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff basket not found or expired.")
    return {k: v for k, v in item.items() if k != "_created_ts"}


@app.post("/api/broker/backtest/run")
async def run_broker_backtest(
    payload: BrokerBacktestRequest,
    db: Session = Depends(get_db),
):
    """Validates imported holdings and executes full Nifty TRI + cost-adjusted backtest."""
    s_dt, e_dt = _resolve_dates(payload.date_preset, payload.start_date, payload.end_date)

    if payload.rebalance_frequency not in ("buy_and_hold", "monthly", "quarterly", "half_yearly", "yearly", "drift_threshold"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid rebalance_frequency.")
    if payload.allocation_method not in ("lucid_recommended", "equal_weight", "custom"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid allocation_method.")
    if payload.dividend_handling not in ("accumulate_cash", "reinvest_pro_rata"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid dividend_handling.")
    if payload.include_dp_charges and payload.dp_account_type == "custom_dp" and payload.custom_dp_charge is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Custom DP account type requires custom_dp_charge (INR per sell ISIN per day).",
        )

    raw_holdings = [h.model_dump() for h in payload.holdings]
    sec_check = resolve_backtest_securities(db, raw_holdings)
    if not sec_check["can_proceed"]:
        errs = [
            it["reason"]
            for bucket in ("invalid_items", "inactive_items", "unsupported_items")
            for it in sec_check[bucket]
        ]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "Imported basket contains invalid, inactive, or unsupported securities.",
                "errors": errs,
                "validation": sec_check,
            },
        )

    valid_items = sec_check["valid_items"]
    if payload.allocation_method != "equal_weight":
        w_sum = sum(float(it.get("weight_pct") or 0.0) for it in valid_items)
        if w_sum <= 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Total allocation weight must exceed 0%.")

    try:
        run_record = await asyncio.to_thread(
            _execute_broker_backtest_sync,
            payload,
            s_dt,
            e_dt,
            valid_items,
            sec_check["duplicate_items"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    _store_broker_run(run_record)
    return jsonable_encoder(run_record)


@app.get("/api/broker/backtest/{backtest_id}/export")
def export_broker_backtest(
    backtest_id: str,
    format: str = Query("pdf", pattern="^(pdf|performance_csv|trades_csv|contributions_csv)$"),
):
    """Exports an institutional PDF or CSV report for a broker-host backtest run."""
    with _STORE_LOCK:
        rec = _BROKER_RUNS.get(backtest_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Broker backtest session not found.")

    run_ns, points_ns, trades_ns, contribs_ns = _build_export_adapters(rec)
    short_id = backtest_id[:8]
    if format == "performance_csv":
        return Response(
            content=export_performance_csv(run_ns, points_ns),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="broker_backtest_{short_id}_performance.csv"'},
        )
    if format == "trades_csv":
        return Response(
            content=export_trades_csv(run_ns, trades_ns),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="broker_backtest_{short_id}_trades.csv"'},
        )
    if format == "contributions_csv":
        return Response(
            content=export_contributions_csv(run_ns, contribs_ns),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="broker_backtest_{short_id}_contributions.csv"'},
        )

    pdf_bytes = export_backtest_pdf(run_ns, points_ns, trades_ns, contribs_ns)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="broker_backtest_{short_id}_report.pdf"'},
    )


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("BROKER_HOST", "127.0.0.1")
    port = int(os.environ.get("BROKER_PORT", "4000"))
    uvicorn.run("broker_app.main:app", host=host, port=port, reload=False)
