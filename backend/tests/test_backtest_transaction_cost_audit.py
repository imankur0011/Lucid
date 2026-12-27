"""
Comprehensive Audit Verification Suite for Historical Indian Equity Transaction Costs:
1. Standalone Decimal reference verification of NSE/FA/73061 (March 1, 2026) and 2021-2026 schedules.
2. BSE client-facing & security-group-specific tariff schedules + UNKNOWN classification disclosure.
3. All 14 Depository Participant (DP) historical, per-ISIN/settlement-day, profile & GST non-double-counting scenarios.
4. PostgreSQL HistoricalFeeSchedule persistence & ExclusionConstraint non-overlap enforcement.
5. End-to-end API, simulation engine, CSV export, and PDF export transaction-cost parity across multi-regime dates.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import io
import uuid

from fastapi.testclient import TestClient
import pandas as pd
import pdfplumber
import pytest
from sqlalchemy.exc import IntegrityError

from backend.database.session import SessionLocal
from backend.main import app
from backend.models import (
    BenchmarkIndexObservation,
    DataSource,
    Exchange,
    HistoricalFeeSchedule,
    InstrumentListing,
    MarketPrice,
)
from backend.portfolio_engine.backtest_engine import simulate_backtest
from backend.portfolio_engine.transaction_costs import (
    COST_MODEL_VERSION,
    DEFAULT_BROKER_PROFILES,
    ExchangeCode,
    TransactionCostEngine,
    get_active_statutory_schedule,
    resolve_bse_exchange_rate,
    resolve_dp_charge_schedule,
)

client = TestClient(app)


def _q2(val: Decimal) -> Decimal:
    """Rounds a Decimal value to two decimal places using half-up rounding."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _independent_decimal_cost_calculator(
    trades: list[dict],
    exchange: str,
    as_of: date,
    broker_id: str = "zerodha",
    dp_account_type: str = "standard",
    include_dp_charges: bool = True,
    custom_dp_charge: float | None = None,
    slippage_bps: float = 0.0,
) -> dict:
    """
    Independent Decimal implementation directly encoding regulatory circular texts
    for regression comparison against TransactionCostEngine.
    """
    if as_of >= date(2026, 3, 1):
        nse_tx_r, nse_ipft_r, bse_ab_r = Decimal("0.000030699"), Decimal("0.000000001"), Decimal("0.0000375")
    elif as_of >= date(2024, 10, 1):
        nse_tx_r, nse_ipft_r, bse_ab_r = Decimal("0.0000297"), Decimal("0.0000010"), Decimal("0.0000375")
    elif as_of >= date(2024, 4, 1):
        nse_tx_r, nse_ipft_r, bse_ab_r = Decimal("0.0000322"), Decimal("0.0000010"), Decimal("0.0000375")
    elif as_of >= date(2023, 4, 1):
        nse_tx_r, nse_ipft_r, bse_ab_r = Decimal("0.0000325"), Decimal("0.0000010"), Decimal("0.0000375")
    elif as_of >= date(2022, 12, 1):
        nse_tx_r, nse_ipft_r, bse_ab_r = Decimal("0.0000345"), Decimal("0.000000001"), Decimal("0.0000375")
    else:
        nse_tx_r, nse_ipft_r, bse_ab_r = Decimal("0.0000345"), Decimal("0.000000001"), Decimal("0.0000345")

    tot_stt = tot_stamp = tot_exch = tot_ipft = tot_sebi = tot_brok = tot_dp = tot_gst = tot_slip = Decimal("0.00")
    seen_dp: set[tuple[str, str]] = set()

    for tr in trades:
        qty = abs(int(tr["trade_quantity"]))
        px = Decimal(str(tr["latest_price"]))
        val = Decimal(qty) * px
        side = str(tr["action"]).upper()

        stt = _q2(val * Decimal("0.001"))
        stamp = _q2(val * Decimal("0.00015")) if side == "BUY" else Decimal("0.00")
        sebi = _q2(val * Decimal("0.000001"))

        if exchange.upper() == "NSE":
            comb = _q2(val * (nse_tx_r + nse_ipft_r))
            ipft = min(comb, _q2(val * nse_ipft_r))
            exch = comb - ipft
        else:
            ipft = Decimal("0.00")
            exch = _q2(val * bse_ab_r)

        if broker_id == "flat_20":
            brok = _q2(min(Decimal("20.00"), val * Decimal("0.025")))
        elif broker_id == "groww":
            brok = _q2(min(Decimal("20.00"), val * Decimal("0.0005")))
        else:
            brok = Decimal("0.00")

        dp = Decimal("0.00")
        if include_dp_charges and dp_account_type != "none" and side == "SELL":
            dp_key = (str(tr.get("isin") or tr["symbol"]).upper(), str(tr.get("settlement_id") or as_of.isoformat()))
            if dp_key not in seen_dp:
                seen_dp.add(dp_key)
                if dp_account_type == "custom_dp" and custom_dp_charge is not None:
                    dp = _q2(Decimal(str(custom_dp_charge)))
                elif broker_id == "zerodha":
                    if as_of < date(2024, 10, 1):
                        dp = Decimal("15.93")
                    elif dp_account_type == "female_primary":
                        dp = Decimal("15.05")
                    else:
                        dp = Decimal("15.34")
                elif broker_id == "groww" and as_of >= date(2024, 10, 1):
                    dp = Decimal("23.60")
                else:
                    dp = Decimal("15.93") if as_of < date(2024, 10, 1) else Decimal("15.34")

        gst = _q2((brok + exch + ipft + sebi) * Decimal("0.18"))
        slip = _q2(val * (Decimal(str(slippage_bps)) / Decimal("10000")))

        tot_stt += stt
        tot_stamp += stamp
        tot_exch += exch
        tot_ipft += ipft
        tot_sebi += sebi
        tot_brok += brok
        tot_dp += dp
        tot_gst += gst
        tot_slip += slip

    total = tot_stt + tot_stamp + tot_exch + tot_ipft + tot_sebi + tot_brok + tot_dp + tot_gst + tot_slip
    return {
        "stt": float(tot_stt),
        "stamp_duty": float(tot_stamp),
        "exchange_charges": float(tot_exch),
        "nse_ipft_charges": float(tot_ipft),
        "sebi_charges": float(tot_sebi),
        "brokerage": float(tot_brok),
        "dp_charges": float(tot_dp),
        "gst": float(tot_gst),
        "slippage_cost": float(tot_slip),
        "total": float(total),
    }


def _gen_bdays(start_d: date, count: int) -> list[date]:
    """Generates a list of weekday business dates starting from the given date."""
    days = []
    cur = start_d
    while len(days) < count:
        if cur.weekday() < 5:
            days.append(cur)
        cur += timedelta(days=1)
    return days


# ==============================================================================
# 1. NSE March 1, 2026 (NSE/FA/73061) & Historical Timeline Verification
# ==============================================================================

def test_nse_fa_73061_march_2026_transition_and_large_small_orders():
    """Verifies exact component split & identical net outflow across Feb 28 / Mar 1 / Mar 2, 2026."""
    # Pre-revision boundary (Feb 28, 2026)
    s_pre = get_active_statutory_schedule(date(2026, 2, 28))
    assert s_pre.schedule_id == "IN_EQUITY_DELIVERY_2024_10_01"
    assert s_pre.nse_transaction_charge_rate == Decimal("0.0000297")
    assert s_pre.nse_ipft_rate == Decimal("0.0000010")

    # Effective date boundary (Mar 1, 2026)
    s_mar1 = get_active_statutory_schedule(date(2026, 3, 1))
    assert s_mar1.schedule_id == "IN_EQUITY_DELIVERY_2026_03_01"
    assert s_mar1.nse_transaction_charge_rate == Decimal("0.000030699")
    assert s_mar1.nse_ipft_rate == Decimal("0.000000001")
    assert (s_mar1.nse_transaction_charge_rate + s_mar1.nse_ipft_rate) == Decimal("0.000030700")

    # Large Rs 1 Crore (10,000,000) fixture: total combined NSE+IPFT is Rs 307.00 in BOTH periods!
    crore_buy = [{"symbol": "RELIANCE", "action": "BUY", "trade_quantity": 10000, "latest_price": 1000.0}]
    res_feb = TransactionCostEngine.calculate_transaction_costs(
        crore_buy, ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2026, 2, 28)
    )
    res_mar = TransactionCostEngine.calculate_transaction_costs(
        crore_buy, ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2026, 3, 2)
    )
    assert res_feb.exchange_charges == 297.00
    assert res_feb.nse_ipft_charges == 10.00
    assert res_mar.exchange_charges == 306.99
    assert res_mar.nse_ipft_charges == 0.01
    # Net combined exchange + IPFT + GST outflow must match to the paise
    assert round(res_feb.exchange_charges + res_feb.nse_ipft_charges, 2) == 307.00
    assert round(res_mar.exchange_charges + res_mar.nse_ipft_charges, 2) == 307.00
    assert res_feb.total_estimated_costs == res_mar.total_estimated_costs

    # Small order fixture (Rs 1,000) across both sides & dates vs standalone Decimal reference
    for check_dt in [
        date(2021, 11, 29),
        date(2023, 1, 15),
        date(2023, 6, 15),
        date(2024, 6, 20),
        date(2024, 10, 15),
        date(2026, 2, 28),
        date(2026, 3, 2),
    ]:
        for qty, px in [(1, 1000.0), (50, 2000.0)]:
            order = [{"symbol": "INFY", "isin": "INE009A01021", "action": "SELL", "trade_quantity": qty, "latest_price": px}]
            sut = TransactionCostEngine.calculate_transaction_costs(
                order, ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=check_dt, slippage_bps=5.0
            )
            ref = _independent_decimal_cost_calculator(order, "NSE", check_dt, "zerodha", slippage_bps=5.0)
            assert sut.stt == ref["stt"]
            assert sut.exchange_charges == ref["exchange_charges"]
            assert sut.nse_ipft_charges == ref["nse_ipft_charges"]
            assert sut.sebi_charges == ref["sebi_charges"]
            assert sut.dp_charges == ref["dp_charges"]
            assert sut.gst == ref["gst"]
            assert sut.total_estimated_costs == ref["total"]


# ==============================================================================
# 2. BSE Security-Group-Specific & Unknown Classification Matrix
# ==============================================================================

def test_bse_security_group_rates_transitions_and_unknown_warnings():
    """Tests BSE Groups A/B/NS/NT, M/MT/IF/IT/R, exclusive E/F/T, X/XT/Z/XC/XD, P/ZP, history & UNKNOWN."""
    # Group A/B before Dec 1, 2022 = 0.00345% (Notice 20210210-42), after = 0.00375%
    s_pre = get_active_statutory_schedule(date(2022, 6, 15))
    s_post = get_active_statutory_schedule(date(2023, 1, 15))

    for grp in ("A", "B", "NS", "NT"):
        r1 = resolve_bse_exchange_rate(date(2022, 6, 15), s_pre, bse_group=grp, bse_exclusive=False)
        r2 = resolve_bse_exchange_rate(date(2023, 1, 15), s_post, bse_group=grp, bse_exclusive=False)
        assert r1["rate"] == Decimal("0.0000345")
        assert r1["evidence_status"] == "verified"
        assert r2["rate"] == Decimal("0.0000375")
        assert r2["evidence_status"] == "verified"

    for grp in ("M", "MT", "TS", "MS", "IF", "IT", "R"):
        r_m = resolve_bse_exchange_rate(date(2024, 5, 10), get_active_statutory_schedule(date(2024, 5, 10)), bse_group=grp)
        assert r_m["rate"] == Decimal("0.0000275")
        assert r_m["evidence_status"] == "verified"

    for grp in ("E", "F", "FC", "G", "GC", "I", "W", "T"):
        r_ex = resolve_bse_exchange_rate(date(2024, 5, 10), get_active_statutory_schedule(date(2024, 5, 10)), bse_group=grp, bse_exclusive=True)
        r_nx = resolve_bse_exchange_rate(date(2024, 5, 10), get_active_statutory_schedule(date(2024, 5, 10)), bse_group=grp, bse_exclusive=False)
        assert r_ex["rate"] == Decimal("0.0000275")
        assert r_nx["rate"] == Decimal("0.0000375")

    for grp in ("X", "XT", "Z", "XC", "XD"):
        r_x = resolve_bse_exchange_rate(date(2025, 4, 29), get_active_statutory_schedule(date(2025, 4, 29)), bse_group=grp)
        assert r_x["rate"] == Decimal("0.0010")
        assert r_x["evidence_status"] == "verified"

    for grp in ("P", "ZP"):
        r_p = resolve_bse_exchange_rate(date(2025, 4, 29), get_active_statutory_schedule(date(2025, 4, 29)), bse_group=grp)
        assert r_p["rate"] == Decimal("0.0100")
        assert r_p["evidence_status"] == "estimated"
        assert "demat" in str(r_p["warning"]).lower()

    # Historical group transitions per scrip
    hist = [
        {"bse_group": "X", "effective_from": "2023-01-01", "effective_until": "2023-12-31"},
        {"bse_group": "B", "effective_from": "2024-01-01", "effective_until": None},
    ]
    r_2023 = resolve_bse_exchange_rate(date(2023, 6, 15), s_post, bse_group_history=hist)
    r_2024 = resolve_bse_exchange_rate(date(2024, 6, 15), get_active_statutory_schedule(date(2024, 6, 15)), bse_group_history=hist)
    assert r_2023["bse_group_used"] == "X" and r_2023["rate"] == Decimal("0.0010")
    assert r_2024["bse_group_used"] == "B" and r_2024["rate"] == Decimal("0.0000375")

    # Missing / UNKNOWN / INVALID group flags estimated + emits clear disclosure warning
    for bad_grp, exp_lbl in ((None, "UNKNOWN"), ("UNKNOWN", "UNKNOWN"), ("INVALID_XYZ", "INVALID:INVALID_XYZ")):
        r_unk = resolve_bse_exchange_rate(date(2025, 5, 1), get_active_statutory_schedule(date(2025, 5, 1)), bse_group=bad_grp)
        assert r_unk["bse_group_used"] == exp_lbl
        assert r_unk["evidence_status"] == "estimated"
        assert r_unk["warning"] is not None

    # Same company on NSE vs BSE must produce distinct costs and BSE warning when group unknown
    nse_res = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "RELIANCE", "isin": "INE002A01018", "action": "BUY", "trade_quantity": 100, "latest_price": 1000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2022, 6, 15),
    )
    bse_res = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "500325", "isin": "INE002A01018", "action": "BUY", "trade_quantity": 100, "latest_price": 1000.0}],
        ExchangeCode.BSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2022, 6, 15),
    )
    bse_x_res = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "500325", "isin": "INE002A01018", "action": "BUY", "trade_quantity": 100, "latest_price": 1000.0, "bse_group": "X"}],
        ExchangeCode.BSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2022, 6, 15),
    )
    assert nse_res.cost_evidence_status == "verified"
    assert bse_res.cost_evidence_status == "estimated"
    assert bse_res.bse_group_used == "UNKNOWN"
    assert bse_x_res.exchange_charges == 100.00
    assert bse_x_res.cost_evidence_status == "verified"


# ==============================================================================
# 3. All 14 DP Scenarios + End-to-End Repeated Same-Day Sell Grouping + GST
# ==============================================================================

def test_dp_all_14_scenarios_grouping_and_gst_non_double_counting():
    """Validates all DP tariff regimes, per-ISIN/settlement-day grouping, and GST exclusions."""
    # 1. BUY-only trade -> 0 DP
    b1 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "BUY", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
    )
    assert b1.dp_charges == 0.0 and b1.dp_chargeable_scrip_days == 0

    # 2. Zerodha pre-Oct 1, 2024 -> Rs 15.93 (5.50 dep + 8.00 brk + 2.43 GST)
    b2 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2024, 9, 30),
    )
    assert b2.dp_charges == 15.93
    assert (b2.dp_depository_component, b2.dp_broker_component, b2.dp_gst_component) == (5.50, 8.00, 2.43)
    assert b2.dp_evidence_status == "verified"

    # 3. Zerodha Oct 1, 2024+ standard -> Rs 15.34 (3.50 dep + 9.50 brk + 2.34 GST)
    b3 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2024, 10, 1),
    )
    assert b3.dp_charges == 15.34
    assert (b3.dp_depository_component, b3.dp_broker_component, b3.dp_gst_component) == (3.50, 9.50, 2.34)
    assert b3.dp_account_type == "standard"

    # 4. Zerodha female primary explicit selection -> Rs 15.05 (3.25 dep + 9.50 brk + 2.30 GST)
    b4 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2024, 10, 1), dp_account_type="female_primary",
    )
    assert b4.dp_charges == 15.05
    assert (b4.dp_depository_component, b4.dp_broker_component, b4.dp_gst_component) == (3.25, 9.50, 2.30)

    # 5. Multiple SELL fills for SAME ISIN on SAME settlement date -> DP charged ONCE!
    same_day_sells = [
        {"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 5, "latest_price": 4000.0, "settlement_id": "SETT_A"},
        {"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 3, "latest_price": 4000.0, "settlement_id": "SETT_A"},
        {"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 2, "latest_price": 4000.0, "settlement_id": "SETT_A"},
    ]
    b5 = TransactionCostEngine.calculate_transaction_costs(
        same_day_sells, ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
    )
    assert b5.dp_charges == 15.34
    assert b5.dp_chargeable_scrip_days == 1
    assert sum(it.dp_charges for it in b5.trades) == 15.34

    # 6. SAME ISIN across TWO distinct settlement IDs -> charged twice
    two_setts = [
        {"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 5, "latest_price": 4000.0, "settlement_id": "SETT_A"},
        {"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 5, "latest_price": 4000.0, "settlement_id": "SETT_B"},
    ]
    b6 = TransactionCostEngine.calculate_transaction_costs(
        two_setts, ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
    )
    assert b6.dp_charges == 30.68 and b6.dp_chargeable_scrip_days == 2

    # 7. THREE distinct ISINs sold on same settlement day -> charged 3x
    multi_isin = [
        {"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 5, "latest_price": 4000.0, "settlement_id": "S1"},
        {"symbol": "INFY", "isin": "INE009A01021", "action": "SELL", "trade_quantity": 10, "latest_price": 1800.0, "settlement_id": "S1"},
        {"symbol": "HDFCBANK", "isin": "INE040A01034", "action": "SELL", "trade_quantity": 10, "latest_price": 1700.0, "settlement_id": "S1"},
    ]
    b7 = TransactionCostEngine.calculate_transaction_costs(
        multi_isin, ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
    )
    assert b7.dp_charges == 46.02 and b7.dp_chargeable_scrip_days == 3

    # 8. Partial sell & full sell both incur identical Rs 15.34 DP charge
    b8 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 1, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
    )
    assert b8.dp_charges == 15.34

    # 9. Groww DP: verified Rs 23.60 Oct 1, 2024+ vs estimated prior
    b9_post = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["groww"], as_of=date(2025, 1, 15),
    )
    b9_pre = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["groww"], as_of=date(2024, 6, 15),
    )
    assert b9_post.dp_charges == 23.60 and b9_post.dp_evidence_status == "verified"
    assert b9_pre.dp_evidence_status == "estimated" and len(b9_pre.warnings) >= 1

    # 10. Generic flat_20 / full_service flagged as estimated DP schedule
    b10 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["flat_20"], as_of=date(2025, 1, 15),
    )
    assert b10.dp_evidence_status == "estimated"

    # 11 & 12. Custom DP override & disabled DP override
    b11 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
        dp_account_type="custom_dp", custom_dp_charge=25.00,
    )
    assert b11.dp_charges == 25.00
    b12 = TransactionCostEngine.calculate_transaction_costs(
        [{"symbol": "TCS", "isin": "INE467B01029", "action": "SELL", "trade_quantity": 10, "latest_price": 4000.0}],
        ExchangeCode.NSE, DEFAULT_BROKER_PROFILES["zerodha"], as_of=date(2025, 1, 15),
        include_dp_charges=False,
    )
    assert b12.dp_charges == 0.00

    # 13. Pre-2021 unsupported date or unknown broker flagged as unavailable without silent fabrication
    dp_unk = resolve_dp_charge_schedule("unknown_broker_xyz", as_of=date(2018, 5, 1))
    assert dp_unk.evidence_status == "unavailable"
    assert "unavailable" in dp_unk.notes.lower()

    # 14. GST non-double-counting check: trading GST excludes DP charges (already inclusive of 18% GST)
    exp_trading_gst = float(_q2(Decimal(str(b3.gst_taxable_base)) * Decimal("0.18")))
    assert b3.gst == exp_trading_gst
    assert round(b3.dp_depository_component + b3.dp_broker_component + b3.dp_gst_component, 2) == b3.dp_charges


# ==============================================================================
# 4. PostgreSQL HistoricalFeeSchedule Persistence & Overlap Constraint Test
# ==============================================================================

def test_postgresql_historical_fee_schedule_seed_and_no_overlap_constraint():
    """Verifies seeded historical fee schedule rows & GiST ExclusionConstraint blocking overlaps."""
    db = SessionLocal()
    try:
        rows = db.query(HistoricalFeeSchedule).all()
        assert len(rows) >= 45
        nse_2026 = (
            db.query(HistoricalFeeSchedule)
            .filter(
                HistoricalFeeSchedule.schedule_id == "IN_EQUITY_DELIVERY_2026_03_01",
                HistoricalFeeSchedule.cost_component == "IPFT",
            )
            .first()
        )
        assert nse_2026 is not None
        assert Decimal(str(nse_2026.rate_value)) == Decimal("0.0000000010")
        assert nse_2026.evidence_status == "verified"

        # Overlapping insert on identical dimensions must be rejected by excl_hist_fee_no_overlap
        overlap = HistoricalFeeSchedule(
            schedule_id="BAD_OVERLAP",
            exchange="NSE",
            broker_id="ALL",
            cost_component="EXCHANGE_TX",
            security_category="ALL",
            exclusive_status="ANY",
            dp_account_type="ANY",
            calculation_basis="PERCENTAGE",
            side="BOTH",
            rate_value=Decimal("0.00003"),
            gst_applicable=True,
            effective_from=date(2026, 3, 15),
            effective_until=None,
            source_document="Overlap verification test",
            evidence_status="verified",
        )
        db.add(overlap)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


# ==============================================================================
# 5. End-to-End Multi-Regime API + Engine + CSV + PDF Parity Verification
# ==============================================================================

def test_api_engine_csv_pdf_cost_parity_across_2024_2026_regimes():
    """Runs an end-to-end API backtest spanning pre-Oct-2024, pre-Mar-2026, and Mar-2026+ regimes."""
    em = f"cost_audit_{uuid.uuid4().hex[:8]}@lucidtest.local"
    pw = "StrongCostAudit!2026"
    r_reg = client.post("/api/v1/auth/register", json={"email": em, "password": pw, "full_name": "Cost Auditor"})
    assert r_reg.status_code in (200, 201), r_reg.text
    r_login = client.post("/api/v1/auth/login", json={"email": em, "password": pw})
    assert r_login.status_code == 200, r_login.text
    headers = {"Authorization": f"Bearer {r_login.json()['access_token']}"}

    # Check metadata exposes DP account options & persisted fee schedule history
    meta_res = client.get("/api/v1/backtests/metadata", headers=headers)
    assert meta_res.status_code == 200, meta_res.text
    meta = meta_res.json()
    assert meta["cost_model_version"] == COST_MODEL_VERSION
    assert len(meta["fee_schedule_history"]) >= 45
    assert any(opt["id"] == "female_primary" for opt in meta["dp_account_options"])

    # Seed isolated price & benchmark series from 2024-07-01 through 2026-04-15 (450 trading days)
    b_dates = _gen_bdays(date(2024, 7, 1), 460)
    db = SessionLocal()
    try:
        src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
        if not src:
            src = DataSource(source_code="yfinance_historical", display_name="Test Seed", source_type="market_data", is_active=True)
            db.add(src)
            db.flush()
        for sym, base_px, amp in (("TCS", 3600.0, 0.08), ("INFY", 1500.0, -0.06)):
            listing = (
                db.query(InstrumentListing)
                .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
                .filter(InstrumentListing.symbol == sym, Exchange.exchange_code == "NSE")
                .first()
            )
            assert listing is not None
            for idx, dt in enumerate(b_dates):
                # Alternating divergence forces both BUY & SELL rebalance orders across regimes
                factor = 1.0 + 0.0005 * idx + (amp if (idx // 30) % 2 == 1 else 0.0)
                px = round(base_px * factor, 2)
                exists = db.query(MarketPrice).filter(
                    MarketPrice.listing_id == listing.listing_id,
                    MarketPrice.price_date == dt,
                    MarketPrice.data_source_id == src.data_source_id,
                ).first()
                if not exists:
                    db.add(MarketPrice(
                        listing_id=listing.listing_id,
                        data_source_id=src.data_source_id,
                        price_date=dt,
                        open_price=px,
                        high_price=px * 1.01,
                        low_price=px * 0.99,
                        close_price=px,
                        adjusted_close_price=px,
                        volume=250000,
                        currency_code="INR",
                    ))
        for idx, dt in enumerate(b_dates):
            for code, bval in (("NIFTY_50_TRI", 32000.0), ("NIFTY_500_TRI", 30000.0)):
                exists = db.query(BenchmarkIndexObservation).filter(
                    BenchmarkIndexObservation.index_code == code,
                    BenchmarkIndexObservation.index_type == "TOTAL_RETURNS_INDEX",
                    BenchmarkIndexObservation.index_date == dt,
                ).first()
                if not exists:
                    db.add(BenchmarkIndexObservation(
                        index_code=code,
                        index_type="TOTAL_RETURNS_INDEX",
                        index_date=dt,
                        tri_value=round(bval * (1.0 + 0.0004 * idx), 2),
                        source_name="NSE Indices Limited (Audit Seed)",
                        data_quality="OFFICIAL_INDEX_TRI",
                        commercial_redistribution_permitted=False,
                    ))
        db.commit()
    finally:
        db.close()

    # Validate 422 guard for custom_dp without custom_dp_charge
    bad_custom = client.post(
        "/api/v1/backtests",
        headers=headers,
        json={
            "source_type": "manual",
            "holdings": [{"symbol": "TCS", "exchange": "NSE", "weight_pct": 50.0}, {"symbol": "INFY", "exchange": "NSE", "weight_pct": 50.0}],
            "date_preset": "CUSTOM",
            "start_date": b_dates[0].isoformat(),
            "end_date": b_dates[-1].isoformat(),
            "dp_account_type": "custom_dp",
            "run_sync": True,
        },
    )
    assert bad_custom.status_code == 422

    # Run synchronous monthly rebalance spanning 2024-07 .. 2026-04 (covers Rs 15.93 DP, Rs 15.34 DP, IPFT, NSE/FA/73061)
    create_res = client.post(
        "/api/v1/backtests",
        headers=headers,
        json={
            "title": "Multi-Regime Cost Parity Audit",
            "source_type": "manual",
            "holdings": [
                {"symbol": "TCS", "exchange": "NSE", "weight_pct": 50.0},
                {"symbol": "INFY", "exchange": "NSE", "weight_pct": 50.0},
            ],
            "initial_capital": 100000.0,
            "date_preset": "CUSTOM",
            "start_date": b_dates[0].isoformat(),
            "end_date": b_dates[-1].isoformat(),
            "allocation_method": "custom",
            "rebalance_frequency": "monthly",
            "include_transaction_costs": True,
            "broker_profile_id": "zerodha",
            "dp_account_type": "standard",
            "include_dp_charges": True,
            "slippage_bps": 5.0,
            "allow_live_fetch": False,
            "run_sync": True,
        },
    )
    assert create_res.status_code in (200, 201), create_res.text
    bid = create_res.json()["backtest_id"]

    res_json = client.get(f"/api/v1/backtests/{bid}/results", headers=headers).json()
    trades_json = client.get(f"/api/v1/backtests/{bid}/trades", headers=headers).json()["trades"]
    ts = res_json["transaction_summary"]

    assert res_json["config"]["dp_account_type"] == "standard"
    assert res_json["config"]["fee_schedule_version"] == COST_MODEL_VERSION
    assert abs(res_json["summary_metrics"]["reconciliation_diff_inr"]) <= 0.05

    # Verify transitions in executed SELL/BUY trades & exact sum parity across API
    scheds = {t["fee_schedule_id"] for t in trades_json if t["action"] in ("BUY", "SELL")}
    assert "IN_EQUITY_DELIVERY_2024_04_01" in scheds
    assert "IN_EQUITY_DELIVERY_2024_10_01" in scheds
    assert "IN_EQUITY_DELIVERY_2026_03_01" in scheds

    dp_values = {round(t["dp_charges"], 2) for t in trades_json if t["action"] == "SELL"}
    assert 15.93 in dp_values or 15.34 in dp_values
    if any(t["execution_date"] < "2024-10-01" for t in trades_json if t["action"] == "SELL"):
        assert 15.93 in dp_values
    if any(t["execution_date"] >= "2024-10-01" for t in trades_json if t["action"] == "SELL"):
        assert 15.34 in dp_values

    # Check CSV & PDF Parity strictly
    csv_res = client.get(f"/api/v1/backtests/{bid}/export?format=trades_csv", headers=headers)
    assert csv_res.status_code == 200
    csv_rows = list(csv.DictReader(io.StringIO(csv_res.text)))
    assert len(csv_rows) == len(trades_json)
    assert round(sum(float(r["dp_charges_inr"]) for r in csv_rows), 2) == round(float(ts["dp_charges"]), 2)
    assert round(sum(float(r["nse_ipft_charges_inr"]) for r in csv_rows), 2) == round(float(ts["nse_ipft_charges"]), 2)
    assert round(sum(float(r["total_cost_inr"]) for r in csv_rows), 2) == round(float(ts["total_transaction_costs"]), 2)

    pdf_res = client.get(f"/api/v1/backtests/{bid}/export?format=pdf", headers=headers)
    assert pdf_res.status_code == 200
    with pdfplumber.open(io.BytesIO(pdf_res.content)) as pdf:
        pdf_text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert "NSE IPFT" in pdf_text
    assert COST_MODEL_VERSION in pdf_text
    assert f"Rs. {float(ts['total_transaction_costs']):,.2f}" in pdf_text


def test_simulate_backtest_bse_groups_dp_profiles_and_reconciliation():
    """Tests simulate_backtest across BSE group X/UNKNOWN warnings, female_primary DP, and none DP."""
    b_dates = _gen_bdays(date(2024, 10, 15), 75)
    df_a = pd.DataFrame(
        {"close": [1000.0 + (20.0 * i if i < 30 else -10.0 * (i - 30)) for i in range(75)], "dividend": [0.0] * 75},
        index=b_dates,
    )
    df_b = pd.DataFrame(
        {"close": [1000.0 + (-5.0 * i if i < 30 else 18.0 * (i - 30)) for i in range(75)], "dividend": [0.0] * 75},
        index=b_dates,
    )
    holdings_bse_unk = [
        {"symbol": "500325", "isin": "INE002A01018", "exchange": "BSE", "weight_pct": 50.0},
        {"symbol": "INFY", "isin": "INE009A01021", "exchange": "NSE", "weight_pct": 50.0},
    ]

    res_std = simulate_backtest(
        holdings=holdings_bse_unk,
        price_frames={"500325": df_a, "INFY": df_b},
        requested_start_date=b_dates[0],
        requested_end_date=b_dates[-1],
        initial_capital=100000.0,
        rebalance_frequency="monthly",
        include_transaction_costs=True,
        broker_profile_id="zerodha",
        include_dp_charges=True,
        dp_account_type="standard",
    )
    res_fem = simulate_backtest(
        holdings=holdings_bse_unk,
        price_frames={"500325": df_a, "INFY": df_b},
        requested_start_date=b_dates[0],
        requested_end_date=b_dates[-1],
        initial_capital=100000.0,
        rebalance_frequency="monthly",
        include_transaction_costs=True,
        broker_profile_id="zerodha",
        include_dp_charges=True,
        dp_account_type="female_primary",
    )
    res_nodp = simulate_backtest(
        holdings=holdings_bse_unk,
        price_frames={"500325": df_a, "INFY": df_b},
        requested_start_date=b_dates[0],
        requested_end_date=b_dates[-1],
        initial_capital=100000.0,
        rebalance_frequency="monthly",
        include_transaction_costs=True,
        broker_profile_id="zerodha",
        include_dp_charges=False,
        dp_account_type="none",
    )

    assert res_std["transaction_summary"]["cost_evidence_status"] == "estimated"
    assert res_std["transaction_summary"]["bse_transaction_charges"] > 0
    assert res_std["transaction_summary"]["dp_chargeable_scrip_days"] >= 2
    assert res_std["transaction_summary"]["dp_charges"] > res_fem["transaction_summary"]["dp_charges"] > 0
    assert res_nodp["transaction_summary"]["dp_charges"] == 0.0
    assert res_std["summary_metrics"]["unrounded_reconciliation_diff_inr"] == pytest.approx(0.0, abs=1e-6)
    assert any("UNKNOWN" in w for w in res_std["data_quality"]["warnings"])


def test_saved_backtest_immutability_if_fee_schedule_changes_later():
    """Verifies Section 6: saved backtests remain immutable when fee schedules change and delete is non-destructive."""
    from backend.models import InvestorPortfolio

    em1 = f"immut_u1_{uuid.uuid4().hex[:8]}@lucidtest.local"
    em2 = f"immut_u2_{uuid.uuid4().hex[:8]}@lucidtest.local"
    pw = "StrongImmutPass!2026"
    r1 = client.post("/api/v1/auth/register", json={"email": em1, "password": pw, "full_name": "Immut Owner"})
    assert r1.status_code in (200, 201), r1.text
    r2 = client.post("/api/v1/auth/register", json={"email": em2, "password": pw, "full_name": "Immut Other"})
    assert r2.status_code in (200, 201), r2.text
    h1 = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    client.post("/api/v1/risk-assessments", headers=h1, json={"answers": [{"question_id": "q1", "selected_option": "opt_c"}]})
    gen = client.post("/api/v1/portfolio-generation-requests", headers=h1, json={"investment_amount": 100000, "risk_category": "moderate", "investment_horizon_months": 36})
    assert gen.status_code == 201, gen.text
    pf_id = gen.json()["portfolio_id"]
    pv_id = gen.json()["portfolio_version_id"]

    b_dates = _gen_bdays(date(2025, 1, 2), 80)
    db = SessionLocal()
    try:
        src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
        if not src:
            src = DataSource(source_code="yfinance_historical", display_name="Test Seed", source_type="market_data", is_active=True)
            db.add(src)
            db.flush()
        for sym, px0 in (("RELIANCE", 1250.0), ("TCS", 3900.0)):
            listing = (
                db.query(InstrumentListing)
                .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
                .filter(InstrumentListing.symbol == sym, Exchange.exchange_code == "NSE")
                .first()
            )
            assert listing is not None
            for idx, dt in enumerate(b_dates):
                if not db.query(MarketPrice).filter(
                    MarketPrice.listing_id == listing.listing_id,
                    MarketPrice.price_date == dt,
                    MarketPrice.data_source_id == src.data_source_id,
                ).first():
                    px = round(px0 * (1.0 + 0.001 * idx), 2)
                    db.add(MarketPrice(
                        listing_id=listing.listing_id, data_source_id=src.data_source_id,
                        price_date=dt, open_price=px, high_price=px, low_price=px,
                        close_price=px, adjusted_close_price=px, volume=100000, currency_code="INR",
                    ))
        for idx, dt in enumerate(b_dates):
            for code, bval in (("NIFTY_50_TRI", 32000.0), ("NIFTY_500_TRI", 30000.0)):
                if not db.query(BenchmarkIndexObservation).filter(
                    BenchmarkIndexObservation.index_code == code,
                    BenchmarkIndexObservation.index_type == "TOTAL_RETURNS_INDEX",
                    BenchmarkIndexObservation.index_date == dt,
                ).first():
                    db.add(BenchmarkIndexObservation(
                        index_code=code, index_type="TOTAL_RETURNS_INDEX", index_date=dt,
                        tri_value=round(bval * (1.0 + 0.0005 * idx), 2),
                        source_name="Audit Test TRI", data_quality="OFFICIAL_INDEX_TRI",
                        commercial_redistribution_permitted=False,
                    ))
        db.commit()
    finally:
        db.close()

    c_res = client.post(
        "/api/v1/backtests",
        headers=h1,
        json={
            "title": "Persisted Fee Immutability Check",
            "source_type": "lucid_portfolio",
            "portfolio_id": pf_id,
            "portfolio_version_id": pv_id,
            "holdings": [{"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 50.0}, {"symbol": "TCS", "exchange": "NSE", "weight_pct": 50.0}],
            "date_preset": "CUSTOM",
            "start_date": b_dates[0].isoformat(),
            "end_date": b_dates[-1].isoformat(),
            "rebalance_frequency": "monthly",
            "broker_profile_id": "zerodha",
            "dp_account_type": "standard",
            "allow_live_fetch": False,
            "run_sync": True,
        },
    )
    assert c_res.status_code == 201, c_res.text
    bid = c_res.json()["backtest_id"]

    orig_res = client.get(f"/api/v1/backtests/{bid}/results", headers=h1).json()
    orig_csv = client.get(f"/api/v1/backtests/{bid}/export?format=trades_csv", headers=h1).text

    # Add a future fee schedule in DB & verify reopened backtest still returns identical stored costs
    db = SessionLocal()
    try:
        future_fee = HistoricalFeeSchedule(
            schedule_id="FUTURE_FEE_CHANGE_2028",
            exchange="NSE",
            broker_id="ALL",
            cost_component="TEST_FUTURE_LEVY",
            security_category="ALL",
            exclusive_status="ANY",
            dp_account_type="ANY",
            calculation_basis="PERCENTAGE",
            side="BOTH",
            rate_value=Decimal("0.01"),
            gst_applicable=True,
            effective_from=date(2028, 1, 1),
            effective_until=None,
            source_document="Future immutability test",
            evidence_status="verified",
        )
        db.add(future_fee)
        db.commit()
    finally:
        db.close()

    reopened_res = client.get(f"/api/v1/backtests/{bid}/results", headers=h1).json()
    reopened_csv = client.get(f"/api/v1/backtests/{bid}/export?format=trades_csv", headers=h1).text
    orig_rows = [{k: v for k, v in row.items() if k != "exported_at_utc"} for row in csv.DictReader(io.StringIO(orig_csv))]
    reopened_rows = [{k: v for k, v in row.items() if k != "exported_at_utc"} for row in csv.DictReader(io.StringIO(reopened_csv))]
    assert reopened_res["transaction_summary"] == orig_res["transaction_summary"]
    assert reopened_res["summary_metrics"] == orig_res["summary_metrics"]
    assert len(reopened_rows) > 0 and reopened_rows == orig_rows

    # Clean up test schedule & verify unauthorized user 404 + non-destructive delete
    db = SessionLocal()
    try:
        db.query(HistoricalFeeSchedule).filter(HistoricalFeeSchedule.schedule_id == "FUTURE_FEE_CHANGE_2028").delete()
        db.commit()
    finally:
        db.close()

    assert client.get(f"/api/v1/backtests/{bid}/results", headers=h2).status_code == 404
    assert client.delete(f"/api/v1/backtests/{bid}", headers=h1).status_code == 200
    assert client.get(f"/api/v1/backtests/{bid}/results", headers=h1).status_code == 404

    db = SessionLocal()
    try:
        assert db.query(InvestorPortfolio).filter(InvestorPortfolio.portfolio_id == pf_id).first() is not None
    finally:
        db.close()
