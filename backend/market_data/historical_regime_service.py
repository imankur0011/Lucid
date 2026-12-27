"""
Historical Regime Replay Engine (India VIX + Nifty 50 50/200-DMA strictly As-Of Date t).

Synchronizes multi-year daily history for:
- India Volatility Index (`^INDIAVIX`) into `economic_observations` (`INDIA_VIX`)
- Nifty 50 Price Index (`^NSEI`) into `benchmark_index_observations` (`NIFTY_50_PRI`)

Evaluates canonical market regimes (`BULL`, `MODERATE`, `VOLATILE`, `EXTREME`) for any
historical sequence of dates using ONLY price & volatility observations strictly `<= t`
so defensive cash/equity tilts respond dynamically at authentic historical turning points
without look-ahead bias.
"""

from __future__ import annotations

import logging
import uuid
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

try:
    from backend.market_data.historical_data_service import _ensure_yfinance_historical_source
    from backend.models import BenchmarkIndexObservation, EconomicIndicator, EconomicObservation
except ImportError:
    from market_data.historical_data_service import _ensure_yfinance_historical_source
    from models import BenchmarkIndexObservation, EconomicIndicator, EconomicObservation

logger = logging.getLogger("lucid.historical_regime")

INDIA_VIX_INDICATOR_CODE = "INDIA_VIX"
NIFTY_REGIME_BENCHMARK_CODE = "NIFTY_50_PRI"


def _ensure_india_vix_indicator(db: Session) -> EconomicIndicator:
    """Fetch or create the `INDIA_VIX` row in `economic_indicators` and return it."""
    ind = (
        db.query(EconomicIndicator)
        .filter(EconomicIndicator.indicator_code == INDIA_VIX_INDICATOR_CODE)
        .first()
    )
    if ind is None:
        ind = EconomicIndicator(
            economic_indicator_id=uuid.uuid4(),
            indicator_code=INDIA_VIX_INDICATOR_CODE,
            indicator_name="India Volatility Index (NSE)",
            country_code="IN",
            unit_code="points",
            frequency="daily",
            description="Annualized implied volatility derived from Nifty 50 index options.",
        )
        db.add(ind)
        db.commit()
        db.refresh(ind)
    return ind


def _download_yf_close_series(ticker: str, start_dt: date, end_dt: date) -> List[Tuple[date, float]]:
    """Download valid positive daily close values from yfinance within `[start_dt, end_dt]`."""
    import yfinance as yf

    df = yf.download(
        ticker,
        start=start_dt.isoformat(),
        end=(end_dt + timedelta(days=2)).isoformat(),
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
        if np.isnan(fval) or fval <= 0:
            continue
        dt_val = idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10])
        if start_dt <= dt_val <= end_dt:
            out.append((dt_val, round(fval, 4)))
    return out


def sync_historical_regime_series(
    db: Session,
    start_date: date = date(2020, 1, 1),
    end_date: Optional[date] = None,
    vix_fetcher: Optional[Callable[[date, date], List[Tuple[date, float]]]] = None,
    nsei_fetcher: Optional[Callable[[date, date], List[Tuple[date, float]]]] = None,
) -> Dict[str, Any]:
    """
    Synchronizes historical ^INDIAVIX and ^NSEI bars into PostgreSQL for strictly
    point-in-time historical regime replay. Automatically pre-fetches 320 days prior
    to `start_date` for `^NSEI` so the 200-DMA is warmed up from Day 1.
    """
    eff_end = end_date or date.today()
    nsei_fetch_start = start_date - timedelta(days=340)

    vix_ind = _ensure_india_vix_indicator(db)
    ds = _ensure_yfinance_historical_source(db)
    now_ts = datetime.now(timezone.utc)

    vix_rows = (
        vix_fetcher(start_date, eff_end)
        if vix_fetcher is not None
        else _download_yf_close_series("^INDIAVIX", start_date, eff_end)
    )
    nsei_rows = (
        nsei_fetcher(nsei_fetch_start, eff_end)
        if nsei_fetcher is not None
        else _download_yf_close_series("^NSEI", nsei_fetch_start, eff_end)
    )

    if vix_rows:
        payload_vix = [
            {
                "economic_observation_id": uuid.uuid4(),
                "economic_indicator_id": vix_ind.economic_indicator_id,
                "data_source_id": ds.data_source_id,
                "observation_date": dt,
                "observation_value": float(val),
                "release_date": dt,
                "retrieved_at": now_ts,
            }
            for dt, val in vix_rows
        ]
        for i in range(0, len(payload_vix), 500):
            chunk = payload_vix[i : i + 500]
            stmt = pg_insert(EconomicObservation).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_economic_fact",
                set_={
                    "observation_value": stmt.excluded.observation_value,
                    "retrieved_at": stmt.excluded.retrieved_at,
                },
            )
            db.execute(stmt)

    if nsei_rows:
        payload_nsei = [
            {
                "index_code": NIFTY_REGIME_BENCHMARK_CODE,
                "index_type": "PRICE_INDEX",
                "index_date": dt,
                "tri_value": float(val),
                "source_name": "Yahoo Finance (^NSEI) — Nifty 50 Price Index (Historical Regime Signal)",
                "data_quality": "UNLICENSED_PUBLIC_DELAYED_OR_EOD",
                "retrieved_at": now_ts,
            }
            for dt, val in nsei_rows
        ]
        for i in range(0, len(payload_nsei), 500):
            chunk = payload_nsei[i : i + 500]
            stmt = pg_insert(BenchmarkIndexObservation).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_benchmark_index_type_date",
                set_={
                    "tri_value": stmt.excluded.tri_value,
                    "retrieved_at": stmt.excluded.retrieved_at,
                },
            )
            db.execute(stmt)

    db.commit()
    return {
        "status": "completed",
        "vix_rows_synced": len(vix_rows),
        "nsei_rows_synced": len(nsei_rows),
        "start_date": start_date.isoformat(),
        "end_date": eff_end.isoformat(),
    }


def classify_historical_regime_state(
    vix_level: Optional[float],
    close_val: Optional[float],
    dma_50: Optional[float],
    dma_200: Optional[float],
) -> Dict[str, Any]:
    """
    Canonical regime classifier for historical replay:
    Produces BULL, MODERATE, VOLATILE, or EXTREME along with cash buffer & risk multiplier.
    """
    trend = "SIDEWAYS"
    if close_val is not None and dma_50 is not None and dma_200 is not None:
        if close_val >= dma_200 and close_val >= dma_50:
            trend = "UPTREND"
        elif close_val < dma_200 and close_val < dma_50:
            trend = "DOWNTREND"
    elif close_val is not None and dma_50 is not None:
        trend = "UPTREND" if close_val >= dma_50 else "DOWNTREND"

    vix = float(vix_level) if vix_level is not None else 15.0

    if vix >= 24.0:
        regime = "EXTREME"
        cash_buffer_pct = 12.0
        risk_multiplier = 1.50
        defensive_tilt = True
    elif (vix >= 18.0 and trend == "DOWNTREND") or vix >= 20.5:
        regime = "VOLATILE"
        cash_buffer_pct = 8.0
        risk_multiplier = 1.35
        defensive_tilt = True
    elif trend == "UPTREND" and vix < 18.0:
        regime = "BULL"
        cash_buffer_pct = 2.5
        risk_multiplier = 0.90
        defensive_tilt = False
    else:
        regime = "MODERATE"
        cash_buffer_pct = 4.0
        risk_multiplier = 1.00
        defensive_tilt = False

    return {
        "regime": regime,
        "trend": trend,
        "vix": round(vix, 4) if vix_level is not None else None,
        "nsei_close": round(close_val, 2) if close_val is not None else None,
        "dma_50": round(dma_50, 2) if dma_50 is not None else None,
        "dma_200": round(dma_200, 2) if dma_200 is not None else None,
        "cash_buffer_pct": cash_buffer_pct,
        "risk_multiplier": risk_multiplier,
        "defensive_tilt": defensive_tilt,
    }


def get_regime_series_as_of(
    db: Session,
    dates: Sequence[date],
) -> Dict[date, Dict[str, Any]]:
    """
    Computes historical regime states for every date in `dates` using strictly
    `observation_date <= d` and `index_date <= d` (zero look-ahead leakage into 50/200-DMA or VIX).
    """
    unique_dates = sorted({d for d in dates if d is not None})
    if not unique_dates:
        return {}

    max_dt = unique_dates[-1]

    vix_ind = (
        db.query(EconomicIndicator)
        .filter(EconomicIndicator.indicator_code == INDIA_VIX_INDICATOR_CODE)
        .first()
    )
    vix_dates: List[date] = []
    vix_vals: List[float] = []
    if vix_ind is not None:
        rows = (
            db.query(EconomicObservation.observation_date, EconomicObservation.observation_value)
            .filter(
                EconomicObservation.economic_indicator_id == vix_ind.economic_indicator_id,
                EconomicObservation.observation_date <= max_dt,
            )
            .order_by(EconomicObservation.observation_date.asc())
            .all()
        )
        seen_vix: Dict[date, float] = {}
        for d, v in rows:
            seen_vix[d] = float(v)
        for d in sorted(seen_vix):
            vix_dates.append(d)
            vix_vals.append(seen_vix[d])

    nsei_rows = (
        db.query(BenchmarkIndexObservation.index_date, BenchmarkIndexObservation.tri_value)
        .filter(
            BenchmarkIndexObservation.index_code == NIFTY_REGIME_BENCHMARK_CODE,
            BenchmarkIndexObservation.index_date <= max_dt,
        )
        .order_by(BenchmarkIndexObservation.index_date.asc())
        .all()
    )
    nsei_dates = [r[0] for r in nsei_rows]
    nsei_closes = [float(r[1]) for r in nsei_rows]

    out: Dict[date, Dict[str, Any]] = {}
    for d in unique_dates:
        v_idx = bisect_right(vix_dates, d) - 1
        vix_val = vix_vals[v_idx] if v_idx >= 0 else None

        n_idx = bisect_right(nsei_dates, d) - 1
        close_val: Optional[float] = None
        dma_50: Optional[float] = None
        dma_200: Optional[float] = None
        if n_idx >= 0:
            close_val = nsei_closes[n_idx]
            window_50 = nsei_closes[max(0, n_idx - 49) : n_idx + 1]
            window_200 = nsei_closes[max(0, n_idx - 199) : n_idx + 1]
            if window_50:
                dma_50 = sum(window_50) / len(window_50)
            if window_200:
                dma_200 = sum(window_200) / len(window_200)

        out[d] = classify_historical_regime_state(vix_val, close_val, dma_50, dma_200)
        out[d]["source"] = "historical_vix_and_nsei_as_of"
        out[d]["has_vix_observation"] = v_idx >= 0
        out[d]["has_nsei_observation"] = n_idx >= 0

    return out


def check_historical_regime_coverage(
    db: Session,
    start_date: date,
    end_date: date,
) -> Dict[str, Any]:
    """Audits database coverage of India VIX and Nifty 50 Price Index over `[start_date, end_date]`."""
    vix_ind = (
        db.query(EconomicIndicator)
        .filter(EconomicIndicator.indicator_code == INDIA_VIX_INDICATOR_CODE)
        .first()
    )
    vix_dates: List[date] = []
    if vix_ind is not None:
        vix_dates = [
            r[0]
            for r in db.query(EconomicObservation.observation_date)
            .filter(
                EconomicObservation.economic_indicator_id == vix_ind.economic_indicator_id,
                EconomicObservation.observation_date >= start_date,
                EconomicObservation.observation_date <= end_date,
            )
            .order_by(EconomicObservation.observation_date.asc())
            .all()
        ]
    nsei_dates = [
        r[0]
        for r in db.query(BenchmarkIndexObservation.index_date)
        .filter(
            BenchmarkIndexObservation.index_code == NIFTY_REGIME_BENCHMARK_CODE,
            BenchmarkIndexObservation.index_date >= start_date - timedelta(days=300),
            BenchmarkIndexObservation.index_date <= end_date,
        )
        .order_by(BenchmarkIndexObservation.index_date.asc())
        .all()
    ]
    span_days = max(1, (end_date - start_date).days)
    expected_min = max(10, int(span_days * 0.45))
    covered = len(vix_dates) >= expected_min and len(nsei_dates) >= expected_min
    return {
        "covered": covered,
        "vix_observations": len(vix_dates),
        "nsei_observations": len(nsei_dates),
        "earliest_vix": vix_dates[0].isoformat() if vix_dates else None,
        "latest_vix": vix_dates[-1].isoformat() if vix_dates else None,
        "earliest_nsei": nsei_dates[0].isoformat() if nsei_dates else None,
        "latest_nsei": nsei_dates[-1].isoformat() if nsei_dates else None,
    }
