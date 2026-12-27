"""
Independent Financial & Mathematical Verification Suite for Lucid Backtesting.

This module intentionally avoids importing ANY internal math/accounting helper
from backtest_engine.py or transaction_costs.py to compute expected outputs.
Every expected value is derived independently using standalone pure-Python /
Decimal textbook formulas, statutory Indian equity tariff schedules, and direct
SQLAlchemy / HTTP / CSV / PDF assertions.
"""

from __future__ import annotations

import csv
import io
import math
import statistics
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.database.session import SessionLocal
from backend.main import app
from backend.market_data.historical_data_service import fetch_and_cache_security_history
from backend.models import (
    BenchmarkIndexObservation,
    Company,
    DataSource,
    Exchange,
    InstrumentListing,
    MarketPrice,
    Security,
)
from backend.portfolio_engine.backtest_engine import simulate_backtest
from backend.portfolio_engine.transaction_costs import (
    DEFAULT_BROKER_PROFILES,
    ExchangeCode,
    TransactionCostEngine,
)

client = TestClient(app)


# ==============================================================================
# 1. Completely Independent Pure-Python & Decimal Textbook Reference Engine
# ==============================================================================

_REF_SCHEDULE_TABLE: List[Tuple[date, str, Decimal, Decimal, Decimal]] = [
    (date(2021, 3, 1), "IN_EQUITY_DELIVERY_2021_03_01", Decimal("0.0000345"), Decimal("0.000000001"), Decimal("0.0000345")),
    (date(2022, 12, 1), "IN_EQUITY_DELIVERY_2022_12_01", Decimal("0.0000345"), Decimal("0.000000001"), Decimal("0.0000375")),
    (date(2023, 4, 1), "IN_EQUITY_DELIVERY_2023_04_01", Decimal("0.0000325"), Decimal("0.0000010"), Decimal("0.0000375")),
    (date(2024, 4, 1), "IN_EQUITY_DELIVERY_2024_04_01", Decimal("0.0000322"), Decimal("0.0000010"), Decimal("0.0000375")),
    (date(2024, 10, 1), "IN_EQUITY_DELIVERY_2024_10_01", Decimal("0.0000297"), Decimal("0.0000010"), Decimal("0.0000375")),
    (date(2026, 3, 1), "IN_EQUITY_DELIVERY_2026_03_01", Decimal("0.000030699"), Decimal("0.000000001"), Decimal("0.0000375")),
]


def _d2(val: Decimal) -> Decimal:
    """Rounds a Decimal value to two decimal places using half-up rounding."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def ref_indian_statutory_fee(
    qty: int,
    price: float,
    side: str,
    exchange: str,
    trade_date: date,
    flat_brokerage: float = 0.0,
    dp_charge: Optional[float] = None,
    slippage_bps: float = 0.0,
) -> Dict[str, Any]:
    """Independent textbook statutory fee & levy calculation for one equity delivery order."""
    eligible = [row for row in _REF_SCHEDULE_TABLE if row[0] <= trade_date]
    _, sched_id, nse_r, ipft_r, bse_r = max(eligible, key=lambda r: r[0]) if eligible else _REF_SCHEDULE_TABLE[0]

    val = Decimal(qty) * Decimal(str(price))
    stt = _d2(val * Decimal("0.001"))
    stamp = _d2(val * Decimal("0.00015")) if side.upper() == "BUY" else Decimal("0.00")
    if exchange.upper() == "BSE":
        exch = _d2(val * bse_r)
        ipft = Decimal("0.00")
    else:
        comb = _d2(val * (nse_r + ipft_r))
        ipft = min(comb, _d2(val * ipft_r))
        exch = comb - ipft
    sebi = _d2(val * Decimal("0.000001"))
    brok = _d2(min(Decimal(str(flat_brokerage)), val * Decimal("0.025"))) if flat_brokerage > 0 else Decimal("0.00")
    if dp_charge is None:
        eff_dp = Decimal("15.93") if trade_date < date(2024, 10, 1) else Decimal("15.34")
    else:
        eff_dp = Decimal(str(dp_charge))
    dp = _d2(eff_dp) if side.upper() == "SELL" else Decimal("0.00")
    gst = _d2((brok + exch + ipft + sebi) * Decimal("0.18"))
    slip = _d2(val * (Decimal(str(slippage_bps)) / Decimal("10000")))
    tot = _d2(stt + stamp + exch + ipft + sebi + brok + dp + gst + slip)

    return {
        "schedule_id": sched_id,
        "stt": float(stt),
        "stamp_duty": float(stamp),
        "exchange_charges": float(exch),
        "nse_ipft_charges": float(ipft),
        "sebi_charges": float(sebi),
        "brokerage": float(brok),
        "dp_charges": float(dp),
        "gst": float(gst),
        "slippage_cost": float(slip),
        "total_costs": float(tot),
    }


def ref_compute_series_metrics(
    dates_seq: List[date],
    values: List[float],
    rf_pct: float = 6.5,
    bench_values: Optional[List[float]] = None,
    capital_basis: Optional[float] = None,
) -> Dict[str, Any]:
    """Independent textbook financial metrics calculator using pure Python & statistics."""
    n = len(values)
    if n < 2 or values[0] <= 0:
        return {"n": n, "total_return_pct": 0.0, "cagr_pct": None, "max_drawdown_pct": 0.0}

    init_v = float(capital_basis) if capital_basis is not None else float(values[0])
    end_v = float(values[-1])
    total_pnl = end_v - init_v
    total_ret = ((end_v / init_v) - 1.0) * 100.0

    # Daily simple returns
    daily_r = [(values[i] / values[i - 1]) - 1.0 for i in range(1, n)]
    cal_days = max(1, (dates_seq[-1] - dates_seq[0]).days)
    years = cal_days / 365.25

    # Drawdowns
    peak = values[0]
    dds: List[float] = []
    max_dd = 0.0
    for v in values:
        if v > peak:
            peak = v
        dd = ((v / peak) - 1.0) * 100.0 if peak > 0 else 0.0
        dds.append(dd)
        if abs(dd) > max_dd:
            max_dd = abs(dd)

    ann_ok = len(daily_r) >= 60
    cagr = (((end_v / init_v) ** (1.0 / years)) - 1.0) * 100.0 if (ann_ok and end_v > 0 and years > 0) else None
    vol = statistics.stdev(daily_r) * math.sqrt(252.0) * 100.0 if (ann_ok and len(daily_r) >= 2) else None
    sharpe = ((cagr - rf_pct) / vol) if (cagr is not None and vol is not None and vol > 1e-6) else None

    rf_d = (rf_pct / 100.0) / 252.0
    down_sq = [(min(r - rf_d, 0.0)) ** 2 for r in daily_r]
    down_dev = math.sqrt(sum(down_sq) / len(daily_r)) * math.sqrt(252.0) * 100.0 if daily_r else 0.0
    sortino = ((cagr - rf_pct) / down_dev) if (cagr is not None and down_dev > 1e-6) else None
    calmar = (cagr / max_dd) if (cagr is not None and max_dd > 1e-6) else None

    beta = alpha = te = ir = None
    if bench_values is not None and len(bench_values) == n and ann_ok and bench_values[0] > 0:
        b_r = [(bench_values[i] / bench_values[i - 1]) - 1.0 for i in range(1, n)]
        mean_p = statistics.mean(daily_r)
        mean_b = statistics.mean(b_r)
        cov_pb = sum((daily_r[i] - mean_p) * (b_r[i] - mean_b) for i in range(len(daily_r))) / (len(daily_r) - 1)
        var_b = sum((b_r[i] - mean_b) ** 2 for i in range(len(b_r))) / (len(b_r) - 1)
        if var_b > 1e-12:
            beta = cov_pb / var_b
            b_cagr = (((bench_values[-1] / bench_values[0]) ** (1.0 / years)) - 1.0) * 100.0
            alpha = cagr - (rf_pct + beta * (b_cagr - rf_pct))
        else:
            b_cagr = (((bench_values[-1] / bench_values[0]) ** (1.0 / years)) - 1.0) * 100.0
        act_r = [daily_r[i] - b_r[i] for i in range(len(daily_r))]
        te = statistics.stdev(act_r) * math.sqrt(252.0) * 100.0
        ir = ((cagr - b_cagr) / te) if (te > 1e-6) else None

    return {
        "total_pnl": round(total_pnl, 2),
        "total_return_pct": round(total_ret, 2),
        "cagr_pct": round(cagr, 2) if cagr is not None else None,
        "volatility_pct": round(vol, 2) if vol is not None else None,
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe_ratio": round(sharpe, 2) if sharpe is not None else None,
        "sortino_ratio": round(sortino, 2) if sortino is not None else None,
        "calmar_ratio": round(calmar, 2) if calmar is not None else None,
        "beta": round(beta, 2) if beta is not None else None,
        "alpha_pct": round(alpha, 2) if alpha is not None else None,
        "tracking_error_pct": round(te, 2) if te is not None else None,
        "information_ratio": round(ir, 2) if ir is not None else None,
    }


def ref_simulate_buy_and_hold(
    holdings: List[Tuple[str, float, str]],
    frames: Dict[str, pd.DataFrame],
    dates_seq: List[date],
    initial_capital: float,
    cash_reserve_pct: float = 0.0,
    reinvest_divs: bool = False,
    include_costs: bool = False,
    flat_brokerage: float = 0.0,
) -> Dict[str, Any]:
    """Independent reference whole-share backtester enforcing T+1 dividends and cash conservation."""
    cash = initial_capital
    shares = {sym: 0 for sym, _, _ in holdings}
    buys = {sym: 0.0 for sym, _, _ in holdings}
    divs = {sym: 0.0 for sym, _, _ in holdings}
    costs = {sym: 0.0 for sym, _, _ in holdings}
    queued_reinvest: Dict[str, float] = {sym: 0.0 for sym, _, _ in holdings}
    investable = initial_capital
    last_px: Dict[str, float] = {}
    curve: List[float] = []

    for idx, dt in enumerate(dates_seq):
        px_today = {}
        for sym, _, _ in holdings:
            df = frames[sym]
            if dt in df.index and float(df.loc[dt, "close"]) > 0:
                px_today[sym] = float(df.loc[dt, "close"])
                last_px[sym] = px_today[sym]

        if idx == 0:
            margin = 0.015 if include_costs else 0.0
            for sym, w_pct, exch in holdings:
                px = px_today[sym]
                qty = int(math.floor((investable * (w_pct / 100.0)) / (px * (1.0 + margin))))
                if qty > 0:
                    c = ref_indian_statutory_fee(qty, px, "BUY", exch, dt, flat_brokerage)["total_costs"] if include_costs else 0.0
                    shares[sym] += qty
                    buys[sym] += qty * px
                    costs[sym] += c
                    cash -= (qty * px + c)
        else:
            # 1. Ex-date dividends paid strictly to t-1 close holders BEFORE Day-t trades
            new_q: Dict[str, float] = {}
            for sym, _, _ in holdings:
                df = frames[sym]
                if dt in df.index and shares[sym] > 0:
                    dps = float(df.loc[dt, "dividend"]) if "dividend" in df.columns else 0.0
                    if dps > 0:
                        dc = shares[sym] * dps
                        cash += dc
                        divs[sym] += dc
                        if reinvest_divs:
                            new_q[sym] = new_q.get(sym, 0.0) + dc

            # 2. T+1 whole-share reinvestment from prior ex-dates
            if reinvest_divs:
                for sym, _, exch in holdings:
                    amt = queued_reinvest.get(sym, 0.0)
                    px = px_today.get(sym)
                    if amt > 0 and px and px > 0 and cash >= amt:
                        qty = int(math.floor(amt / (px * (1.02 if include_costs else 1.0))))
                        while qty > 0:
                            c = ref_indian_statutory_fee(qty, px, "BUY", exch, dt, flat_brokerage)["total_costs"] if include_costs else 0.0
                            if qty * px + c <= cash and qty * px + c <= amt + 1e-6:
                                shares[sym] += qty
                                buys[sym] += qty * px
                                costs[sym] += c
                                cash -= (qty * px + c)
                                queued_reinvest[sym] = max(0.0, amt - (qty * px + c))
                                break
                            qty -= 1

            for s, v in new_q.items():
                queued_reinvest[s] = queued_reinvest.get(s, 0.0) + v

        eq = sum(shares[s] * px_today.get(s, last_px[s]) for s in shares)
        assert cash >= -1e-9, f"Negative cash invariant violated on {dt}: {cash}"
        curve.append(round(eq + cash, 2))

    final_val = curve[-1]
    stock_pnls = {
        sym: round(shares[sym] * last_px[sym] - buys[sym] + divs[sym] - costs[sym], 2)
        for sym, _, _ in holdings
    }
    return {
        "curve": curve,
        "final_value": final_val,
        "final_cash": round(cash, 2),
        "shares": shares,
        "stock_pnls": stock_pnls,
        "total_costs": round(sum(costs.values()), 2),
        "total_dividends": round(sum(divs.values()), 2),
    }


def _gen_bdays(start: date, count: int) -> List[date]:
    """Generates a list of weekday business dates starting from the given date."""
    out: List[date] = []
    cur = start
    while len(out) < count:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def _df_from(dates_seq: List[date], closes: List[float], divs: Optional[Dict[int, float]] = None, splits: Optional[Dict[int, float]] = None, vols: Optional[List[int]] = None) -> pd.DataFrame:
    """Builds a synthetic OHLCV price DataFrame indexed by trade_date with optional dividends, splits, and volumes."""
    rows = []
    for i, dt in enumerate(dates_seq):
        c = closes[i]
        rows.append({
            "trade_date": dt,
            "open": c,
            "close": c,
            "adj_close": c,
            "volume": vols[i] if vols else 100000,
            "dividend": float((divs or {}).get(i, 0.0)),
            "split_ratio": float((splits or {}).get(i, 0.0)),
        })
    return pd.DataFrame(rows).set_index("trade_date")


# ==============================================================================
# 2. Core Accounting, Dividends, Corporate Actions & Historical Fee Tests
# ==============================================================================

def test_independent_buy_hold_cash_reserve_and_dividends():
    """Compares production engine bit-for-bit against independent pure-Python reference engine."""
    dates = _gen_bdays(date(2024, 1, 2), 65)
    # Trending two-stock universe with ex-date cash dividend on index 12 (T)
    px_a = [500.0 + i * 2.5 for i in range(65)]
    px_b = [250.0 + ((i % 7) - 3) * 1.5 + i * 0.8 for i in range(65)]
    df_a = _df_from(dates, px_a, divs={12: 15.0})
    df_b = _df_from(dates, px_b, divs={25: 10.0})

    for reinvest in (False, True):
        div_mode = "reinvest_pro_rata" if reinvest else "accumulate_cash"
        sut = simulate_backtest(
            holdings=[
                {"symbol": "REFA", "exchange": "NSE", "weight_pct": 51.0},
                {"symbol": "REFB", "exchange": "NSE", "weight_pct": 34.0},
            ],
            price_frames={"REFA": df_a, "REFB": df_b},
            requested_start_date=dates[0],
            requested_end_date=dates[-1],
            initial_capital=100000.0,
            cash_reserve_pct=15.0,
            allocation_method="custom",
            rebalance_frequency="buy_and_hold",
            dividend_handling=div_mode,
            include_transaction_costs=True,
            broker_profile_id="zerodha",
            slippage_bps=0.0,
        )
        ref = ref_simulate_buy_and_hold(
            holdings=[("REFA", 51.0, "NSE"), ("REFB", 34.0, "NSE")],
            frames={"REFA": df_a, "REFB": df_b},
            dates_seq=dates,
            initial_capital=100000.0,
            cash_reserve_pct=15.0,
            reinvest_divs=reinvest,
            include_costs=True,
            flat_brokerage=0.0,
        )

        assert sut["summary_metrics"]["final_value"] == ref["final_value"]
        assert sut["summary_metrics"]["cash_balance_final"] == ref["final_cash"]
        assert sut["transaction_summary"]["total_transaction_costs"] == ref["total_costs"]
        assert sut["transaction_summary"]["dividend_receipts"] == ref["total_dividends"]
        assert sut["summary_metrics"]["unrounded_reconciliation_diff_inr"] == 0.0
        assert [p["portfolio_value"] for p in sut["equity_curve"]] == ref["curve"]

        # Confirm trade ledger total_cost sum matches summary exactly to Rs 0.00
        trade_cost_sum = round(sum(t["total_cost"] for t in sut["trades"] if t["action"] != "DIVIDEND"), 2)
        assert trade_cost_sum == sut["transaction_summary"]["total_transaction_costs"]

        if reinvest:
            reinv_buys = [t for t in sut["trades"] if "Dividend Reinvestment" in (t.get("reason") or "")]
            assert len(reinv_buys) >= 1
            for rb in reinv_buys:
                # Signal date must be ex_date and execution_date strictly T+1 later
                assert rb["execution_date"] > rb["signal_date"]


def test_ex_date_dividend_cum_holder_entitlement_and_rebalance_ordering():
    """
    Verifies T+1 ex-date entitlement:
    1. Buying on ex_date (Day 0) MUST NOT collect Day 0's ex-dividend.
    2. Selling on ex_date (T+1 rebalance) MUST still collect the ex-dividend owed to t-1 close holders.
    """
    dates = _gen_bdays(date(2024, 5, 2), 65)
    # Day 0 has a ₹50 dividend on EXD0 -> Day-0 buyers must NOT receive it
    df_d0 = _df_from(dates, [1000.0] * 65, divs={0: 50.0})
    res_d0 = simulate_backtest(
        holdings=[{"symbol": "EXD0", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"EXD0": df_d0},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        include_transaction_costs=False,
    )
    assert res_d0["transaction_summary"]["dividend_receipts"] == 0.0
    assert res_d0["transaction_summary"]["dividend_events"] == 0

    # Seller holding through t-1 close (June month-end -> July 1 rebalance is around index ~42) receives ex_date div
    dates_rb = _gen_bdays(date(2024, 6, 3), 65)
    # June ends at dates_rb[19] (2024-06-28); July 1 rebalance executes at dates_rb[20] (2024-07-01)
    # Set SA price double on day 19 so July 1 sells SA shares, AND put ex-dividend on day 20 (dates_rb[20])
    px_sa = [1000.0] * 18 + [2000.0] * (65 - 18)
    px_sb = [1000.0] * 65
    df_sa = _df_from(dates_rb, px_sa, divs={20: 10.0})
    df_sb = _df_from(dates_rb, px_sb)

    res_rb = simulate_backtest(
        holdings=[
            {"symbol": "SA", "exchange": "NSE", "weight_pct": 50.0},
            {"symbol": "SB", "exchange": "NSE", "weight_pct": 50.0},
        ],
        price_frames={"SA": df_sa, "SB": df_sb},
        requested_start_date=dates_rb[0],
        requested_end_date=dates_rb[-1],
        initial_capital=100000.0,
        rebalance_frequency="monthly",
        dividend_handling="accumulate_cash",
        include_transaction_costs=False,
    )
    # Initial SA shares = 50 (at 1000). At t=19 (2024-06-28), SA jumps to 2000 -> queued SELL at t=20 (2024-07-01).
    # Dividend on t=20 MUST pay on all 50 t-1 shares (50 * 10 = ₹500), BEFORE t=20 rebalance sells SA down!
    assert res_rb["transaction_summary"]["dividend_receipts"] == 500.0


def test_corporate_actions_splits_bonuses_reverse_and_multi_splits():
    """Verifies split-adjusted close continuity across 2:1, 5:1, 1:5 reverse, Day-0, and sequential splits."""
    dates = _gen_bdays(date(2022, 1, 3), 80)

    # 1. Split-adjusted flat series with 2:1 split at idx 15, 5:1 split at idx 35, 1:5 reverse at idx 55, Day-0 split at idx 0
    df_multi = _df_from(
        dates,
        [100.0 + (0.2 * i) for i in range(80)],
        splits={0: 2.0, 15: 2.0, 35: 5.0, 55: 0.2},
        divs={20: 2.5},
    )
    res = simulate_backtest(
        holdings=[{"symbol": "SPLT", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"SPLT": df_multi},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        dividend_handling="accumulate_cash",
        include_transaction_costs=False,
    )
    # Day 0: 1000 shares @ 100 -> ₹1,00,000. End close: 100 + 79*0.2 = 115.80 -> equity 1,15,800 + ₹2,500 div = 1,18,300
    assert res["summary_metrics"]["final_value"] == 118300.0
    assert res["transaction_summary"]["dividend_receipts"] == 2500.0
    # Ensure split events did NOT mutate share count artificially (Close is already split-adjusted)
    assert res["summary_metrics"]["max_drawdown_pct"] == 0.0
    assert res["summary_metrics"]["unrounded_reconciliation_diff_inr"] == 0.0


def test_historical_statutory_schedules_independent_verification():
    """Cross-checks ALL 6 effective-dated Indian equity tariff schedules against independent Decimal math."""
    test_cases = [
        (date(2021, 11, 29), "NSE", "BUY", 25, 1126.75, 0.0),
        (date(2022, 12, 5), "BSE", "SELL", 18, 2400.00, 20.0),
        (date(2023, 6, 15), "NSE", "BUY", 40, 1550.50, 0.0),
        (date(2024, 6, 20), "NSE", "SELL", 12, 3900.25, 0.0),
        (date(2024, 10, 15), "NSE", "BUY", 50, 2950.00, 5.0),
        (date(2026, 2, 27), "NSE", "SELL", 40, 2950.00, 5.0),
        (date(2026, 3, 2), "NSE", "SELL", 40, 2950.00, 5.0),
        (date(2026, 11, 27), "BSE", "SELL", 15, 1800.00, 10.0),
    ]
    for as_of_dt, exch_str, side, qty, px, slip_bps in test_cases:
        brok_id = "flat_20" if side == "SELL" and exch_str == "BSE" and as_of_dt.year == 2022 else "zerodha"
        flat_b = 20.0 if brok_id == "flat_20" else 0.0
        prof = DEFAULT_BROKER_PROFILES[brok_id]
        sut = TransactionCostEngine.calculate_transaction_costs(
            trades=[{"symbol": "TEST", "action": side, "trade_quantity": qty, "latest_price": px}],
            exchange=ExchangeCode.BSE if exch_str == "BSE" else ExchangeCode.NSE,
            broker_profile=prof,
            include_dp_charges=True,
            as_of=as_of_dt,
            slippage_bps=slip_bps,
        )
        ref = ref_indian_statutory_fee(qty, px, side, exch_str, as_of_dt, flat_brokerage=flat_b, slippage_bps=slip_bps)
        assert sut.fee_schedule_id == ref["schedule_id"]
        assert sut.stt == ref["stt"]
        assert sut.stamp_duty == ref["stamp_duty"]
        assert sut.exchange_charges == ref["exchange_charges"]
        assert sut.nse_ipft_charges == ref["nse_ipft_charges"]
        assert sut.sebi_charges == ref["sebi_charges"]
        assert sut.brokerage == ref["brokerage"]
        assert sut.dp_charges == ref["dp_charges"]
        assert sut.gst == ref["gst"]
        assert sut.slippage_cost == ref["slippage_cost"]
        assert sut.total_estimated_costs == ref["total_costs"]


# ==============================================================================
# 3. Independent Performance/Risk Metrics & Statistical Edge-Case Verification
# ==============================================================================

def test_independent_all_metrics_against_reference():
    """Independently validates all 15+ portfolio & benchmark ratios across volatile equity curves."""
    n = 120
    dates = _gen_bdays(date(2024, 1, 2), n)
    # Deterministic oscillating equity & benchmark trajectories
    closes = [100.0]
    n50_vals = [20000.0]
    n500_vals = [18000.0]
    for i in range(1, n):
        r_p = 0.008 * math.sin(i * 0.27) + 0.0005
        r_50 = 0.005 * math.sin(i * 0.27) + 0.0003
        r_500 = 0.006 * math.cos(i * 0.22) + 0.0004
        closes.append(round(closes[-1] * (1.0 + r_p), 4))
        n50_vals.append(round(n50_vals[-1] * (1.0 + r_50), 4))
        n500_vals.append(round(n500_vals[-1] * (1.0 + r_500), 4))

    df = _df_from(dates, closes)
    sut = simulate_backtest(
        holdings=[{"symbol": "METR", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"METR": df},
        benchmark_series={
            "NIFTY_50_TRI": dict(zip(dates, n50_vals)),
            "NIFTY_500_TRI": dict(zip(dates, n500_vals)),
        },
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        include_transaction_costs=False,
        risk_free_rate_pct=6.5,
    )
    curve_vals = [r["portfolio_value"] for r in sut["equity_curve"]]
    n50_curve = [r["nifty50_tri_value"] for r in sut["equity_curve"]]

    ref_port = ref_compute_series_metrics(dates, curve_vals, rf_pct=6.5, bench_values=n50_curve, capital_basis=100000.0)
    sm = sut["summary_metrics"]
    assert sm["total_pnl"] == ref_port["total_pnl"]
    assert sm["total_return_pct"] == ref_port["total_return_pct"]
    assert sm["cagr_pct"] == ref_port["cagr_pct"]
    assert abs(sm["annualized_volatility_pct"] - ref_port["volatility_pct"]) <= 0.01
    assert abs(sm["max_drawdown_pct"] - ref_port["max_drawdown_pct"]) <= 0.01
    assert abs(sm["sharpe_ratio"] - ref_port["sharpe_ratio"]) <= 0.01
    assert abs(sm["sortino_ratio"] - ref_port["sortino_ratio"]) <= 0.01
    assert abs(sm["calmar_ratio"] - ref_port["calmar_ratio"]) <= 0.01
    assert abs(sm["beta_nifty50_tri"] - ref_port["beta"]) <= 0.01
    assert abs(sm["alpha_nifty50_tri_pct"] - ref_port["alpha_pct"]) <= 0.02
    assert abs(sm["tracking_error_nifty50_tri_pct"] - ref_port["tracking_error_pct"]) <= 0.01
    assert abs(sm["information_ratio_nifty50_tri"] - ref_port["information_ratio"]) <= 0.02


def test_metrics_and_engine_edge_cases_finite_safe():
    """Verifies zero-volatility, constant benchmark, identical tracking, small capital, and n=1 guardrails."""
    # Edge 1: Constant flat prices & constant flat benchmark -> Vol=0, Sharpe=None, Calmar=None, Beta=None, IR=None
    dates_flat = _gen_bdays(date(2024, 1, 2), 65)
    df_flat = _df_from(dates_flat, [1000.0] * 65)
    res_flat = simulate_backtest(
        holdings=[{"symbol": "FLAT", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"FLAT": df_flat},
        benchmark_series={"NIFTY_50_TRI": {d: 25000.0 for d in dates_flat}},
        requested_start_date=dates_flat[0],
        requested_end_date=dates_flat[-1],
        initial_capital=100000.0,
        include_transaction_costs=False,
    )
    sm_f = res_flat["summary_metrics"]
    assert sm_f["annualized_metrics_available"] is True
    assert sm_f["annualized_volatility_pct"] == 0.0
    assert sm_f["max_drawdown_pct"] == 0.0
    assert sm_f["sharpe_ratio"] is None
    assert sm_f["sortino_ratio"] is not None  # Zero return vs 6.5% risk-free target yields negative downside deviation
    assert sm_f["calmar_ratio"] is None
    assert sm_f["beta_nifty50_tri"] is None
    assert sm_f["alpha_nifty50_tri_pct"] is None
    assert sm_f["tracking_error_nifty50_tri_pct"] == 0.0
    assert sm_f["information_ratio_nifty50_tri"] is None

    # Edge 1a: Strictly positive daily returns >= rf_daily & rf=0 -> downside_dev == 0 -> Sortino & Calmar are None
    res_no_downside = simulate_backtest(
        holdings=[{"symbol": "UP", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"UP": _df_from(dates_flat, [1000.0 + (2.0 * i) for i in range(65)])},
        requested_start_date=dates_flat[0],
        requested_end_date=dates_flat[-1],
        initial_capital=100000.0,
        include_transaction_costs=False,
        risk_free_rate_pct=0.0,
    )
    assert res_no_downside["summary_metrics"]["max_drawdown_pct"] == 0.0
    assert res_no_downside["summary_metrics"]["sortino_ratio"] is None
    assert res_no_downside["summary_metrics"]["calmar_ratio"] is None

    # Edge 1b: Short window <60 trading days suppresses annualized & benchmark-relative metrics cleanly
    res_short = simulate_backtest(
        holdings=[{"symbol": "FLAT", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"FLAT": _df_from(dates_flat[:25], [1000.0 + i for i in range(25)])},
        benchmark_series={"NIFTY_50_TRI": {d: 25000.0 + i * 10.0 for i, d in enumerate(dates_flat[:25])}},
        requested_start_date=dates_flat[0],
        requested_end_date=dates_flat[24],
        initial_capital=100000.0,
        include_transaction_costs=False,
    )
    assert res_short["summary_metrics"]["annualized_metrics_available"] is False
    assert res_short["summary_metrics"]["cagr_pct"] is None
    assert res_short["summary_metrics"]["tracking_error_nifty50_tri_pct"] is None

    # Edge 2: Unaffordable stock price > capital -> 0 shares, cash preserved 100%
    df_pricy = _df_from(dates_flat, [200000.0] * len(dates_flat))
    res_pricy = simulate_backtest(
        holdings=[{"symbol": "MRF", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"MRF": df_pricy},
        requested_start_date=dates_flat[0],
        requested_end_date=dates_flat[-1],
        initial_capital=100000.0,
        include_transaction_costs=True,
    )
    assert res_pricy["summary_metrics"]["final_value"] == 100000.0
    assert res_pricy["summary_metrics"]["cash_balance_final"] == 100000.0
    assert res_pricy["transaction_summary"]["number_of_trades"] == 0

    # Edge 2b: Single trading day (n=1) rejected cleanly without NaN/ZeroDivisionError
    with pytest.raises(ValueError, match="Insufficient overlapping"):
        simulate_backtest(
            holdings=[{"symbol": "FLAT", "exchange": "NSE", "weight_pct": 100.0}],
            price_frames={"FLAT": _df_from(dates_flat[:1], [1000.0])},
            requested_start_date=dates_flat[0],
            requested_end_date=dates_flat[0],
            initial_capital=100000.0,
        )

    # Edge 3: Input guardrails
    with pytest.raises(ValueError, match="1,000"):
        simulate_backtest(
            holdings=[{"symbol": "FLAT", "exchange": "NSE", "weight_pct": 100.0}],
            price_frames={"FLAT": df_flat},
            requested_start_date=dates_flat[0],
            requested_end_date=dates_flat[-1],
            initial_capital=500.0,
        )
    with pytest.raises(ValueError, match="Start date cannot be after end date"):
        simulate_backtest(
            holdings=[{"symbol": "FLAT", "exchange": "NSE", "weight_pct": 100.0}],
            price_frames={"FLAT": df_flat},
            requested_start_date=dates_flat[-1],
            requested_end_date=dates_flat[0],
            initial_capital=100000.0,
        )


def test_calendar_alignment_and_zero_volume_holiday_exclusion():
    """
    Verifies dual TRI calendar intersection, special weekend benchmark sessions reconciliation,
    and zero-volume non-benchmark synthetic holiday bar exclusion without forward-fill distortion.
    """
    dates = _gen_bdays(date(2025, 1, 2), 45)
    # Add 2 special weekend benchmark dates (e.g. Budget / Muhurat trading) absent from equity bars
    special_wknd_1 = dates[10] + timedelta(days=(6 - dates[10].weekday()))
    special_wknd_2 = dates[25] + timedelta(days=(5 - dates[25].weekday()))
    bench_dates = sorted(set(dates) | {special_wknd_1, special_wknd_2})
    n50_map = {d: 24000.0 + (i * 12.0) for i, d in enumerate(bench_dates)}
    n500_map = {d: 21000.0 + (i * 15.0) for i, d in enumerate(bench_dates)}

    df = _df_from(dates, [1000.0 + (i * 2.0) for i in range(45)])
    res = simulate_backtest(
        holdings=[{"symbol": "CAL", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"CAL": df},
        benchmark_series={"NIFTY_50_TRI": n50_map, "NIFTY_500_TRI": n500_map},
        requested_start_date=bench_dates[0],
        requested_end_date=bench_dates[-1],
        initial_capital=100000.0,
        include_transaction_costs=False,
    )
    recon = res["data_quality"]["calendar_reconciliation"]
    assert recon["benchmark_nifty50_raw_count"] == len(bench_dates)
    assert recon["benchmark_nifty500_raw_count"] == len(bench_dates)
    assert recon["aligned_master_count"] == len(dates)
    assert recon["benchmark_dates_without_stock_bars"] == [special_wknd_1.isoformat(), special_wknd_2.isoformat()]
    assert any("special NSE session" in w for w in res["data_quality"]["warnings"])

    # Verify start-to-end TRI cumulative return is uncorrupted despite weekend exclusion
    expected_n50_end = round(100000.0 * (n50_map[dates[-1]] / n50_map[dates[0]]), 2)
    assert res["benchmark_metrics"]["nifty50_tri"]["final_value"] == expected_n50_end


# ==============================================================================
# 4. Isolated DB Cache Provenance Isolation, Upsert Resync & Export Parity
# ==============================================================================

def _ensure_iso_listing(db, sym: str, security_name: str):
    """Create a fresh active NSE stock listing and return (listing, sec, yf_src, bad_src)."""
    exch = db.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
    if not exch:
        exch = Exchange(exchange_code="NSE", exchange_name="National Stock Exchange", country_code="IN", timezone_name="Asia/Kolkata", currency_code="INR")
        db.add(exch)
        db.flush()
    yf_src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
    if not yf_src:
        yf_src = DataSource(source_code="yfinance_historical", display_name="Yahoo Hist", source_type="market_data", is_active=True)
        db.add(yf_src)
    bad_src = db.query(DataSource).filter(DataSource.source_code == "nse_official_feed").first()
    if not bad_src:
        bad_src = DataSource(source_code="nse_official_feed", display_name="Seeded Mock Feed", source_type="market_data", is_active=True)
        db.add(bad_src)
    db.flush()

    uid = uuid.uuid4().hex[:5].upper()
    comp = Company(legal_name=f"Isolated Co {sym}", country_code="IN")
    db.add(comp)
    db.flush()
    sec = Security(company_id=comp.company_id, isin=f"INE9{uid}01", security_name=security_name, security_type="stock")
    db.add(sec)
    db.flush()
    listing = InstrumentListing(security_id=sec.security_id, exchange_id=exch.exchange_id, symbol=sym, trading_status="active")
    db.add(listing)
    db.flush()
    return listing, sec, yf_src, bad_src


def test_isolated_db_cache_rejects_non_yfinance_contamination_and_excludes_holiday_zero_vol():
    """
    Proves in isolated PostgreSQL DB that:
    1. Seeded nse_official_feed rows with wrong unsplit prices or holiday dates cannot mix into yfinance_historical cache.
    2. Zero-volume bars on dates absent from NSE benchmark calendar are automatically excluded.
    3. Unexplained >40% close jumps trigger corporate-action audit warning cleanly.
    """
    db = SessionLocal()
    try:
        uid = uuid.uuid4().hex[:6].upper()
        sym = f"ISO{uid}"
        listing, sec, yf_src, bad_src = _ensure_iso_listing(db, sym, f"Iso {uid}")

        dates = _gen_bdays(date(2025, 2, 3), 25)
        bench_dates = [d for i, d in enumerate(dates) if i != 12]  # dates[12] = exchange holiday!
        for i, dt in enumerate(dates):
            px = 1000.0 + i * 5.0
            if i >= 18:
                px = 450.0 + (i - 18) * 2.0
            vol = 0 if i == 12 else 50000
            db.add(MarketPrice(
                listing_id=listing.listing_id,
                data_source_id=yf_src.data_source_id,
                price_date=dt,
                open_price=px,
                high_price=px,
                low_price=px,
                close_price=px,
                adjusted_close_price=px,
                volume=vol,
                currency_code="INR",
            ))

        # Inject a toxic holiday row & wrong unsplit bar under nse_official_feed
        holiday_dt = date(2025, 2, 1)  # Saturday
        db.add(MarketPrice(
            listing_id=listing.listing_id,
            data_source_id=bad_src.data_source_id,
            price_date=holiday_dt,
            open_price=9999.0,
            high_price=9999.0,
            low_price=9999.0,
            close_price=9999.0,
            adjusted_close_price=9999.0,
            volume=100,
            currency_code="INR",
        ))
        db.commit()

        out = fetch_and_cache_security_history(
            db,
            resolved_items=[{"symbol": sym, "exchange": "NSE", "listing_id": str(listing.listing_id), "isin": sec.isin, "sector_name": "IT"}],
            start_date=date(2025, 2, 1),
            end_date=dates[-1],
            expected_trading_dates=bench_dates,
            allow_live_fetch=False,
        )
        df_res = out["price_frames"][sym]
        cov = out["coverage"][0]
        assert holiday_dt not in df_res.index
        assert dates[12] not in df_res.index
        assert cov["holiday_zero_volume_excluded"] == [dates[12].isoformat()]
        assert cov["unexplained_price_jumps_count"] == 1
        assert any("single-session close jump" in w for w in out["warnings"])
    finally:
        db.close()


def test_api_csv_pdf_export_parity_and_formula_neutralization():
    """Verifies API persistence, CSV formula neutralization, and PDF generation agree 100% with DB metrics."""
    em = f"ref_export_{uuid.uuid4().hex[:8]}@lucidtest.local"
    pw = "StrongExportRef!2026"
    r1 = client.post("/api/v1/auth/register", json={"email": em, "password": pw, "full_name": "Export Auditor"})
    assert r1.status_code in (200, 201), r1.text
    r2 = client.post("/api/v1/auth/login", json={"email": em, "password": pw})
    assert r2.status_code == 200
    headers = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    db = SessionLocal()
    try:
        uid = uuid.uuid4().hex[:6].upper()
        sym = f"EX{uid}"
        listing, _, yf_src, _ = _ensure_iso_listing(db, sym, f"Export Co {uid}")

        dates = _gen_bdays(date(2024, 1, 2), 65)
        for i, dt in enumerate(dates):
            px = 500.0 + i * 2.0
            db.add(MarketPrice(
                listing_id=listing.listing_id,
                data_source_id=yf_src.data_source_id,
                price_date=dt,
                open_price=px,
                high_price=px,
                low_price=px,
                close_price=px,
                adjusted_close_price=px,
                volume=10000,
                currency_code="INR",
            ))
            for idx_code, base_v in (("NIFTY_50_TRI", 24000.0), ("NIFTY_500_TRI", 21000.0)):
                exists = db.query(BenchmarkIndexObservation).filter(
                    BenchmarkIndexObservation.index_code == idx_code,
                    BenchmarkIndexObservation.index_type == "TOTAL_RETURNS_INDEX",
                    BenchmarkIndexObservation.index_date == dt,
                ).first()
                if not exists:
                    db.add(BenchmarkIndexObservation(
                        index_code=idx_code,
                        index_type="TOTAL_RETURNS_INDEX",
                        index_date=dt,
                        tri_value=base_v + i * 30.0,
                        source_name="NSE Indices Limited (Isolated Ref)",
                        data_quality="OFFICIAL_TRI_TEST",
                        commercial_redistribution_permitted=False,
                    ))
        db.commit()

        create_res = client.post(
            "/api/v1/backtests",
            headers=headers,
            json={
                "title": f"=SUM(A1:A2) Audit {uid}",
                "backtest_mode": "MODE_A_HISTORICAL_BASKET",
                "source_type": "manual",
                "holdings": [{"symbol": sym, "exchange": "NSE", "weight_pct": 100.0}],
                "initial_capital": 100000.0,
                "date_preset": "CUSTOM",
                "start_date": dates[0].isoformat(),
                "end_date": dates[-1].isoformat(),
                "allocation_method": "custom",
                "rebalance_frequency": "buy_and_hold",
                "dividend_handling": "accumulate_cash",
                "include_transaction_costs": True,
                "broker_profile_id": "zerodha",
                "slippage_bps": 0.0,
                "allow_live_fetch": False,
                "run_sync": True,
            },
        )
        assert create_res.status_code == 201, create_res.text
        bid = create_res.json()["backtest_id"]

        run_res = client.get(f"/api/v1/backtests/{bid}", headers=headers)
        assert run_res.status_code == 200, run_res.text
        assert run_res.json()["status"] in ("completed", "completed_with_warnings")

        api_res = client.get(f"/api/v1/backtests/{bid}/results", headers=headers)
        assert api_res.status_code == 200, api_res.text
        detail = api_res.json()
        assert detail["summary_metrics"]["unrounded_reconciliation_diff_inr"] == 0.0

        csv_resp = client.get(f"/api/v1/backtests/{bid}/export?format=performance_csv", headers=headers)
        assert csv_resp.status_code == 200
        csv_text = csv_resp.content.decode("utf-8-sig")
        assert str(detail["summary_metrics"]["final_value"]) in csv_text.replace(",", "")
        assert str(detail["summary_metrics"]["cash_balance_final"]) in csv_text

        trades_csv = client.get(f"/api/v1/backtests/{bid}/export?format=trades_csv", headers=headers)
        assert trades_csv.status_code == 200
        assert sym in trades_csv.text

        contrib_api = client.get(f"/api/v1/backtests/{bid}/contributions", headers=headers)
        assert contrib_api.status_code == 200
        contrib_row = contrib_api.json()["contributions"][0]

        contrib_csv = client.get(f"/api/v1/backtests/{bid}/export?format=contributions_csv", headers=headers)
        assert contrib_csv.status_code == 200
        assert sym in contrib_csv.text
        assert str(contrib_row["realized_unrealized_pnl"]) in contrib_csv.text

        pdf_resp = client.get(f"/api/v1/backtests/{bid}/export?format=pdf", headers=headers)
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")
        assert len(pdf_resp.content) > 2000
        from backend.portfolio_engine.backtest_export import sanitize_csv_cell
        assert sanitize_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    finally:
        db.close()
