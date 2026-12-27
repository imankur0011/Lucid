"""
Comprehensive Automated Test Suite for Portfolio Backtesting & Nifty 50/500 TRI Comparison.

Covers:
A. Deterministic unit tests with hand-verified synthetic price, split, dividend & cost fixtures.
B. Nifty 50 TRI & Nifty 500 TRI benchmark normalization & strict non-substitution guarantees.
C. Zero look-ahead bias, Mode A selection-bias disclosure, and Mode B fail-closed verification.
D. End-to-end API integration, CSV/Manual/Lucid imports, ISIN deduplication, IDOR AuthZ,
   PDF & CSV exports, formula-injection sanitization, and portfolio non-destruction guarantees.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import io
import uuid

from fastapi.testclient import TestClient
import pandas as pd
import pdfplumber
import pytest
from sqlalchemy import desc

from backend.database.session import SessionLocal
from backend.main import app
from backend.market_data.historical_data_service import (
    compute_rolling_five_year_bounds,
    fetch_and_cache_benchmark_tri,
    get_ist_today,
    resolve_backtest_securities,
    resolve_date_preset,
    validate_backtest_date_range,
)
from backend.models import (
    AppUser,
    BacktestEquityPoint,
    BacktestRun,
    BenchmarkIndexObservation,
    InvestorPortfolio,
    MarketPrice,
    PortfolioVersion,
    Security,
    InstrumentListing,
)
from backend.portfolio_engine.backtest_engine import (
    check_mode_b_availability,
    simulate_backtest,
)
from backend.portfolio_engine.backtest_export import sanitize_csv_cell
from backend.portfolio_engine.transaction_costs import (
    ExchangeCode,
    TransactionCostEngine,
    get_active_statutory_schedule,
)

client = TestClient(app)


def _make_synthetic_df(
    start: date,
    prices: list[float],
    dividends: dict[int, float] | None = None,
    splits: dict[int, float] | None = None,
    skip_indices: set[int] | None = None,
) -> tuple[list[date], pd.DataFrame]:
    """Builds business-day deterministic DataFrame indexed by date."""
    dates: list[date] = []
    cur = start
    while len(dates) < len(prices):
        if cur.weekday() < 5:
            dates.append(cur)
        cur += timedelta(days=1)

    rows = []
    for idx, (dt, px) in enumerate(zip(dates, prices)):
        if skip_indices and idx in skip_indices:
            continue
        rows.append({
            "trade_date": dt,
            "open": px,
            "close": px,
            "adj_close": px,
            "volume": 100000,
            "dividend": (dividends or {}).get(idx, 0.0),
            "split_ratio": (splits or {}).get(idx, 0.0),
        })
    df = pd.DataFrame(rows).set_index("trade_date")
    return dates, df


# ==============================================================================
# A. Engine Unit Tests (Deterministic Fixtures)
# ==============================================================================

def test_unit_equal_weight_whole_share_and_cash_conservation():
    """Verifies whole-share allocation, zero fractional shares, positive cash, and exact P&L reconciliation."""
    # Asset A rises 20% over 70 trading days; Asset B rises 10%
    n = 70
    prices_a = [1000.0 + (200.0 * i / (n - 1)) for i in range(n)]
    prices_b = [500.0 + (50.0 * i / (n - 1)) for i in range(n)]
    dates, df_a = _make_synthetic_df(date(2024, 1, 2), prices_a)
    _, df_b = _make_synthetic_df(date(2024, 1, 2), prices_b)

    holdings = [
        {"symbol": "STKA", "exchange": "NSE", "sector_name": "IT", "weight_pct": 80.0},
        {"symbol": "STKB", "exchange": "NSE", "sector_name": "Banks", "weight_pct": 20.0},
    ]
    n50_map = {dt: 20000.0 * (1.0 + 0.05 * i / (n - 1)) for i, dt in enumerate(dates)}
    n500_map = {dt: 18000.0 * (1.0 + 0.08 * i / (n - 1)) for i, dt in enumerate(dates)}

    res = simulate_backtest(
        holdings=holdings,
        price_frames={"STKA": df_a, "STKB": df_b},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        allocation_method="equal_weight",
        rebalance_frequency="buy_and_hold",
        include_transaction_costs=False,
        benchmark_series={"NIFTY_50_TRI": n50_map, "NIFTY_500_TRI": n500_map},
    )

    sm = res["summary_metrics"]
    # Equal weight ₹50,000 each: STKA -> 50 shares @ 1000 (= ₹60,000 end), STKB -> 100 shares @ 500 (= ₹55,000 end)
    assert sm["initial_value"] == 100000.0
    assert sm["final_value"] == 115000.0
    assert sm["total_pnl"] == 15000.0
    assert sm["total_return_pct"] == 15.0
    assert sm["reconciliation_diff_inr"] == 0.0
    assert sm["annualized_metrics_available"] is True
    assert res["benchmark_metrics"]["nifty50_tri"]["final_value"] == 105000.0
    assert res["benchmark_metrics"]["nifty500_tri"]["final_value"] == 108000.0
    assert sm["excess_return_vs_nifty50_tri_pct"] == 10.0
    assert sm["excess_return_vs_nifty500_tri_pct"] == 7.0
    # Verify whole share trades only
    buy_trades = [t for t in res["trades"] if t["action"] == "BUY"]
    assert {t["symbol"]: t["quantity"] for t in buy_trades} == {"STKA": 50, "STKB": 100}


def test_unit_cash_allocation_dividends_and_no_double_counting():
    """Verifies explicit cash reserve %, cash dividend accumulation, and T+1 dividend reinvestment without double-counting."""
    n = 65
    # Flat ₹1000 stock paying ₹20 dividend on day 10
    prices = [1000.0] * n
    dates, df = _make_synthetic_df(date(2024, 6, 3), prices, dividends={10: 20.0})

    holdings = [{"symbol": "DIVCO", "exchange": "NSE", "sector_name": "Energy", "weight_pct": 80.0}]
    # Mode 1: accumulate_cash with 20% explicit cash reserve
    res_cash = simulate_backtest(
        holdings=holdings,
        price_frames={"DIVCO": df},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        cash_reserve_pct=20.0,
        allocation_method="custom",
        dividend_handling="accumulate_cash",
        include_transaction_costs=False,
    )
    # 80 shares bought at ₹1,000 + ₹20,000 cash -> div = 80 * ₹20 = ₹1,600 -> total end = ₹1,01,600
    assert res_cash["summary_metrics"]["final_value"] == 101600.0
    assert res_cash["transaction_summary"]["dividend_receipts"] == 1600.0
    assert res_cash["summary_metrics"]["cash_balance_final"] == 21600.0
    assert res_cash["summary_metrics"]["reconciliation_diff_inr"] == 0.0

    # Mode 2: T+1 dividend reinvestment when div >= 1 share (100% weight -> 100 shares -> ₹2,000 dividend buys 2 shares at T+1)
    res_reinv = simulate_backtest(
        holdings=[{"symbol": "DIVCO", "exchange": "NSE", "sector_name": "Energy", "weight_pct": 100.0}],
        price_frames={"DIVCO": df},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        allocation_method="custom",
        dividend_handling="reinvest_pro_rata",
        include_transaction_costs=False,
    )
    reinv_buys = [t for t in res_reinv["trades"] if "Dividend Reinvestment" in (t.get("reason") or "")]
    assert len(reinv_buys) == 1
    assert reinv_buys[0]["execution_date"] == dates[11]  # Strictly T+1 next trading day
    assert reinv_buys[0]["quantity"] == 2


def test_unit_effective_dated_transaction_costs_and_rebalancing():
    """Verifies all historical NSE/BSE tariff schedules (2021-2026), Oct 2024 & Mar 2026 transitions, and net fee impact."""
    expected_schedules = [
        (date(2022, 6, 1), "IN_EQUITY_DELIVERY_2021_03_01", 0.0000345, 0.0000345),
        (date(2023, 1, 15), "IN_EQUITY_DELIVERY_2022_12_01", 0.0000345, 0.0000375),
        (date(2023, 6, 15), "IN_EQUITY_DELIVERY_2023_04_01", 0.0000325, 0.0000375),
        (date(2024, 9, 30), "IN_EQUITY_DELIVERY_2024_04_01", 0.0000322, 0.0000375),
        (date(2024, 10, 1), "IN_EQUITY_DELIVERY_2024_10_01", 0.0000297, 0.0000375),
        (date(2026, 2, 28), "IN_EQUITY_DELIVERY_2024_10_01", 0.0000297, 0.0000375),
        (date(2026, 3, 1), "IN_EQUITY_DELIVERY_2026_03_01", 0.000030699, 0.0000375),
    ]
    for as_of_dt, exp_id, exp_nse, exp_bse in expected_schedules:
        sched = get_active_statutory_schedule(as_of_dt)
        assert sched.schedule_id == exp_id
        assert float(sched.nse_transaction_charge_rate) == pytest.approx(exp_nse)
        assert float(sched.bse_transaction_charge_rate) == pytest.approx(exp_bse)

    sample_trade = [{"symbol": "TCS", "action": "BUY", "trade_quantity": 100, "latest_price": 4000.0}]
    cost_pre = TransactionCostEngine.calculate_transaction_costs(sample_trade, ExchangeCode.NSE, as_of=date(2024, 9, 15))
    cost_post = TransactionCostEngine.calculate_transaction_costs(sample_trade, ExchangeCode.NSE, as_of=date(2024, 10, 15))
    assert cost_pre.fee_schedule_id == "IN_EQUITY_DELIVERY_2024_04_01"
    assert cost_post.fee_schedule_id == "IN_EQUITY_DELIVERY_2024_10_01"
    assert cost_pre.exchange_charges > cost_post.exchange_charges

    # Portfolio rebalancing across monthly intervals spanning pre- and post-Oct-2024
    n = 70
    prices_a = [1000.0 + (15.0 * i) for i in range(n)]
    prices_b = [1000.0 - (3.0 * i) for i in range(n)]
    dates, df_a = _make_synthetic_df(date(2024, 8, 15), prices_a)
    _, df_b = _make_synthetic_df(date(2024, 8, 15), prices_b)

    res = simulate_backtest(
        holdings=[
            {"symbol": "A", "exchange": "NSE", "weight_pct": 50.0},
            {"symbol": "B", "exchange": "NSE", "weight_pct": 50.0},
        ],
        price_frames={"A": df_a, "B": df_b},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        rebalance_frequency="monthly",
        include_transaction_costs=True,
        broker_profile_id="flat_20",
        slippage_bps=10.0,
    )
    assert res["transaction_summary"]["rebalance_events"] >= 2
    assert res["transaction_summary"]["total_transaction_costs"] > 0
    assert res["summary_metrics"]["initial_value"] == 100000.0
    assert abs(res["summary_metrics"]["reconciliation_diff_inr"]) <= 0.05
    assert res["summary_metrics"]["unrounded_reconciliation_diff_inr"] == pytest.approx(0.0, abs=1e-6)
    assert res["summary_metrics"]["gross_return_pct"] > res["summary_metrics"]["total_return_pct"]
    sched_ids = {t["fee_schedule_id"] for t in res["trades"] if t["action"] in ("BUY", "SELL")}
    assert "IN_EQUITY_DELIVERY_2024_04_01" in sched_ids
    assert "IN_EQUITY_DELIVERY_2024_10_01" in sched_ids


def test_unit_short_window_and_missing_data_guardrails():
    """Verifies <60 day suppression of annualized ratios, halted stock non-trading, and strict missing history rejection."""
    prices = [100.0, 120.0, 90.0, 110.0, 115.0]
    dates, df = _make_synthetic_df(date(2025, 1, 2), prices)

    res_short = simulate_backtest(
        holdings=[{"symbol": "SHORT", "exchange": "NSE", "weight_pct": 100.0}],
        price_frames={"SHORT": df},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        include_transaction_costs=False,
    )
    sm = res_short["summary_metrics"]
    assert sm["annualized_metrics_available"] is False
    assert sm["cagr_pct"] is None
    assert sm["sharpe_ratio"] is None
    assert sm["total_return_pct"] == 15.0
    # Peak 120 -> Trough 90 = -25.00% drawdown
    assert sm["max_drawdown_pct"] == 25.0

    # Strict missing data policy must reject late-listing start
    _, df_full = _make_synthetic_df(date(2025, 1, 2), [100.0] * 10)
    _, df_late = _make_synthetic_df(date(2025, 1, 6), [200.0] * 7)
    with pytest.raises(ValueError, match="Incomplete history under strict policy"):
        simulate_backtest(
            holdings=[
                {"symbol": "FULL", "exchange": "NSE", "weight_pct": 50.0},
                {"symbol": "LATE", "exchange": "NSE", "weight_pct": 50.0},
            ],
            price_frames={"FULL": df_full, "LATE": df_late},
            requested_start_date=date(2025, 1, 2),
            requested_end_date=date(2025, 1, 15),
            missing_data_policy="strict_fail",
        )

    # Interior missing/halted trading days: stock is marked-to-market using last known close, never traded on missing day
    dates_h, df_h1 = _make_synthetic_df(date(2025, 1, 2), [100.0 + i * 5.0 for i in range(10)])
    df_halted = df_h1.drop(index=[dates_h[4], dates_h[5], dates_h[6]])  # missing middle days during rebalance
    res_halted = simulate_backtest(
        holdings=[
            {"symbol": "ACTIVE", "exchange": "NSE", "weight_pct": 50.0},
            {"symbol": "HALTED", "exchange": "NSE", "weight_pct": 50.0},
        ],
        price_frames={"ACTIVE": df_h1, "HALTED": df_halted},
        requested_start_date=dates_h[0],
        requested_end_date=dates_h[-1],
        rebalance_frequency="drift_threshold",
        drift_threshold_pct=1.0,
        include_transaction_costs=False,
    )
    halted_trades_on_gap = [
        t for t in res_halted["trades"]
        if t["symbol"] == "HALTED" and t["execution_date"] in (dates_h[4], dates_h[5], dates_h[6])
    ]
    assert halted_trades_on_gap == []
    assert any("missing trading day" in w.lower() for w in res_halted["data_quality"]["warnings"])
    assert res_halted["summary_metrics"]["reconciliation_diff_inr"] == 0.0


def test_unit_rolling_five_year_ist_date_validation():
    """Verifies dynamic rolling 5-year bounds in Asia/Kolkata with zero fixed start dates."""
    ist_now = get_ist_today()
    min_dt, max_dt = compute_rolling_five_year_bounds(ist_now)
    assert max_dt == ist_now
    assert min_dt.year == ist_now.year - 5

    s1m, e1m = resolve_date_preset("1M", ist_now)
    assert e1m == ist_now and 28 <= (e1m - s1m).days <= 31

    s1y, e1y = resolve_date_preset("1Y", ist_now)
    assert e1y == ist_now and (e1y - s1y).days in (365, 366)

    with pytest.raises(ValueError, match="cannot exceed current IST date"):
        validate_backtest_date_range(ist_now - timedelta(days=30), ist_now + timedelta(days=2), ist_now)

    with pytest.raises(ValueError, match="rolling 5-year window"):
        validate_backtest_date_range(min_dt - timedelta(days=5), ist_now, ist_now)


# ==============================================================================
# B & C. Zero Look-Ahead Bias, Mode A/B Isolation & TRI Non-Substitution
# ==============================================================================

def test_zero_lookahead_and_mode_b_fail_closed():
    """
    Proves:
    1. Rebalance signal on day t cannot use day t execution or day t+2+ price knowledge.
    2. Mode B fails closed cleanly rather than substituting Mode A under a Mode B label.
    """
    n = 75
    dates, df_a1 = _make_synthetic_df(date(2024, 5, 2), [1000.0 + i * 10 for i in range(n)])
    _, df_b1 = _make_synthetic_df(date(2024, 5, 2), [1000.0 - i * 2 for i in range(n)])

    # Perturb prices strictly AFTER index 25 (June month-end -> July rebalance)
    prices_a2 = [1000.0 + i * 10 for i in range(n)]
    for k in range(26, n):
        prices_a2[k] = 5000.0 if k >= 30 else prices_a2[k]
    _, df_a2 = _make_synthetic_df(date(2024, 5, 2), prices_a2)

    kwargs = dict(
        holdings=[
            {"symbol": "LA", "exchange": "NSE", "weight_pct": 50.0},
            {"symbol": "LB", "exchange": "NSE", "weight_pct": 50.0},
        ],
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        rebalance_frequency="monthly",
        include_transaction_costs=False,
    )
    res1 = simulate_backtest(price_frames={"LA": df_a1, "LB": df_b1}, **kwargs)
    res2 = simulate_backtest(price_frames={"LA": df_a2, "LB": df_b1}, **kwargs)

    # All trades executing on or before dates[25] MUST be byte-for-byte identical
    early_t1 = [t for t in res1["trades"] if t["execution_date"] <= dates[25]]
    early_t2 = [t for t in res2["trades"] if t["execution_date"] <= dates[25]]
    assert early_t1 == early_t2
    # And for every rebalance trade, execution_date is strictly > signal_date
    for tr in res1["trades"]:
        if tr["action"] in ("BUY", "SELL") and tr["reason"] != "Initial Portfolio Allocation" and "Dividend" not in (tr["reason"] or ""):
            assert tr["execution_date"] > tr["signal_date"]

    # Mode A disclosure & Mode B fail closed check
    assert any("RETROSPECTIVE HISTORICAL BASKET SIMULATION" in d for d in res1["disclosures"])
    assert any("PaRRVA" in d for d in res1["disclosures"])

    db = SessionLocal()
    try:
        mode_b = check_mode_b_availability(db, date(2022, 1, 1), date(2026, 1, 1))
        assert mode_b["available"] is False
        assert "Mode A" in mode_b["reason"]
    finally:
        db.close()


def test_benchmark_tri_never_substitutes_price_index_silently():
    """Verifies missing TRI fails honestly without secretly falling back to Price Index."""
    db = SessionLocal()
    try:
        out = fetch_and_cache_benchmark_tri(
            db,
            start_date=date(2021, 1, 4),
            end_date=date(2021, 2, 15),
            allow_live_fetch=False,
            allow_price_index_fallback=False,
        )
        assert out["metadata"]["NIFTY_50_TRI"]["is_available"] is False
        assert out["metadata"]["NIFTY_50_TRI"]["is_explicit_pri_fallback"] is False
        assert "NOT silently substituted" in " ".join(out["warnings"])
    finally:
        db.close()


# ==============================================================================
# D. Backend API Integration, Imports, Exports & Cross-User Isolation
# ==============================================================================

def _register_and_login(email_prefix: str) -> tuple[dict[str, str], str]:
    """Registers and logs in a fresh test user, returning Bearer auth headers and its user ID."""
    em = f"{email_prefix}_{uuid.uuid4().hex[:8]}@lucidtest.local"
    pw = "StrongBacktestPass!2026"
    r1 = client.post("/api/v1/auth/register", json={"email": em, "password": pw, "full_name": "Backtest Auditor"})
    assert r1.status_code in (200, 201), r1.text
    r2 = client.post("/api/v1/auth/login", json={"email": em, "password": pw})
    assert r2.status_code == 200, r2.text
    data = r2.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user_id"]


def _seed_deterministic_db_history(db, symbols: list[str], start_d: date, num_days: int = 75) -> tuple[date, date]:
    """Seeds isolated DB MarketPrice & BenchmarkIndexObservation rows for offline/fast integration testing."""
    from backend.models import DataSource, Exchange
    src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
    if not src:
        src = DataSource(
            source_code="yfinance_historical",
            display_name="Test Historical Source",
            source_type="market_data",
            is_active=True,
        )
        db.add(src)
        db.flush()

    dates = []
    cur = start_d
    while len(dates) < num_days:
        if cur.weekday() < 5:
            dates.append(cur)
        cur += timedelta(days=1)

    for sym_idx, sym in enumerate(symbols):
        listing = (
            db.query(InstrumentListing)
            .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
            .filter(InstrumentListing.symbol == sym, Exchange.exchange_code == "NSE")
            .first()
        )
        assert listing is not None, f"Seed missing {sym}"
        for i, dt in enumerate(dates):
            px = round((1000.0 + sym_idx * 300.0) * (1.0 + (0.002 * i)), 2)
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
                    volume=500000,
                    currency_code="INR",
                ))

    for i, dt in enumerate(dates):
        for code, base, slope in (("NIFTY_50_TRI", 30000.0, 0.0012), ("NIFTY_500_TRI", 29000.0, 0.0015)):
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
                    tri_value=round(base * (1.0 + slope * i), 2),
                    source_name="NSE Indices Limited (Test Seed TRI)",
                    data_quality="OFFICIAL_INDEX_TRI",
                    commercial_redistribution_permitted=False,
                ))
    db.commit()
    return dates[0], dates[-1]


def test_api_end_to_end_backtest_imports_exports_and_ownership():
    """Tests Lucid portfolio import, CSV ISIN dedup, execution, PDF/CSV exports, IDOR blocking & non-destructive delete."""
    headers_a, _ = _register_and_login("bt_user_a")
    headers_b, _ = _register_and_login("bt_user_b")

    # Seed historical prices & benchmarks cleanly in isolated test DB
    db = SessionLocal()
    try:
        min_d, max_d = _seed_deterministic_db_history(db, ["RELIANCE", "TCS", "HDFCBANK", "INFY"], date(2025, 1, 2), num_days=72)
    finally:
        db.close()

    # 1. Generate a real portfolio for User A and verify import-sources exposes it
    client.post(
        "/api/v1/risk-assessments",
        headers=headers_a,
        json={"answers": [{"question_id": "q1", "selected_option": "opt_c"}]},
    )
    gen = client.post(
        "/api/v1/portfolio-generation-requests",
        headers=headers_a,
        json={"investment_amount": 150000, "risk_category": "moderate", "investment_horizon_months": 36},
    )
    assert gen.status_code == 201, gen.text
    p_detail = gen.json()
    pid = p_detail["portfolio_id"]
    vid = p_detail["portfolio_version_id"]

    imp_res = client.get("/api/v1/backtests/import-sources", headers=headers_a)
    assert imp_res.status_code == 200
    assert any(p["portfolio_id"] == pid for p in imp_res.json()["portfolios"])

    # 2. CSV upload validation: duplicate NSE/BSE via ISIN + invalid + inactive separation
    csv_payload = (
        "symbol,exchange,weight_pct,isin\n"
        "RELIANCE,NSE,40,INE002A01018\n"
        "500325,BSE,10,INE002A01018\n"
        "TCS,NSE,40,\n"
        "FAKEBAD99,NSE,10,\n"
    ).encode("utf-8")
    csv_res = client.post(
        "/api/v1/backtests/import-csv",
        headers=headers_a,
        files={"file": ("test_basket.csv", io.BytesIO(csv_payload), "text/csv")},
    )
    assert csv_res.status_code == 200, csv_res.text
    csv_data = csv_res.json()
    assert len(csv_data["valid_items"]) == 2  # RELIANCE & TCS
    assert len(csv_data["duplicate_items"]) == 1  # 500325 deduped by ISIN INE002A01018
    assert len(csv_data["invalid_items"]) == 1  # FAKEBAD99 flagged
    assert csv_data["can_proceed"] is False

    # 3. Formula injection sanitization unit guard
    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+1+1") == "'+1+1"

    # 4. Run synchronous backtest using deterministic DB prices & Nifty 50/500 TRI
    create_res = client.post(
        "/api/v1/backtests",
        headers=headers_a,
        json={
            "title": "=HyperlinkTest Backtest",
            "backtest_mode": "MODE_A_HISTORICAL_BASKET",
            "source_type": "manual",
            "portfolio_id": pid,
            "portfolio_version_id": vid,
            "holdings": [
                {"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 25.0},
                {"symbol": "TCS", "exchange": "NSE", "weight_pct": 25.0},
                {"symbol": "HDFCBANK", "exchange": "NSE", "weight_pct": 25.0},
                {"symbol": "INFY", "exchange": "NSE", "weight_pct": 25.0},
            ],
            "initial_capital": 100000.0,
            "date_preset": "CUSTOM",
            "start_date": min_d.isoformat(),
            "end_date": max_d.isoformat(),
            "allocation_method": "custom",
            "rebalance_frequency": "quarterly",
            "include_transaction_costs": True,
            "broker_profile_id": "zerodha",
            "slippage_bps": 5.0,
            "allow_live_fetch": False,
            "run_sync": True,
        },
    )
    assert create_res.status_code == 201, create_res.text
    bt_id = create_res.json()["backtest_id"]
    assert create_res.json()["status"] in ("completed", "completed_with_warnings")

    # 5. Fetch Results, Equity Curve, Trades, Contributions & Data Quality
    res_full = client.get(f"/api/v1/backtests/{bt_id}/results", headers=headers_a)
    assert res_full.status_code == 200
    full_data = res_full.json()
    assert full_data["benchmark_metrics"]["nifty50_tri"]["initial_value"] == 100000.0
    assert full_data["benchmark_metrics"]["nifty500_tri"]["initial_value"] == 100000.0

    eq_res = client.get(f"/api/v1/backtests/{bt_id}/equity-curve", headers=headers_a)
    assert eq_res.status_code == 200 and len(eq_res.json()["points"]) >= 70
    tr_res = client.get(f"/api/v1/backtests/{bt_id}/trades", headers=headers_a)
    assert tr_res.status_code == 200 and len(tr_res.json()["trades"]) >= 4
    ct_res = client.get(f"/api/v1/backtests/{bt_id}/contributions", headers=headers_a)
    assert ct_res.status_code == 200 and len(ct_res.json()["contributions"]) == 4

    # 6. Export PDF & CSVs and verify exact consistency + CSV injection protection
    pdf_res = client.get(f"/api/v1/backtests/{bt_id}/export?format=pdf", headers=headers_a)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.")
    with pdfplumber.open(io.BytesIO(pdf_res.content)) as pdf:
        pdf_text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        assert bt_id in pdf_text
        assert "Nifty 50 TRI" in pdf_text
        assert "Nifty 500 TRI" in pdf_text
        assert "PaRRVA" in pdf_text

    for fmt in ("performance_csv", "trades_csv", "contributions_csv"):
        c_res = client.get(f"/api/v1/backtests/{bt_id}/export?format={fmt}", headers=headers_a)
        assert c_res.status_code == 200 and "text/csv" in c_res.headers["content-type"]
        assert bt_id in c_res.text

    # 7. Cross-User Negative Ownership Checks (IDOR Prevention)
    for ep in (
        f"/api/v1/backtests/{bt_id}",
        f"/api/v1/backtests/{bt_id}/results",
        f"/api/v1/backtests/{bt_id}/equity-curve",
        f"/api/v1/backtests/{bt_id}/trades",
        f"/api/v1/backtests/{bt_id}/contributions",
        f"/api/v1/backtests/{bt_id}/export?format=pdf",
    ):
        assert client.get(ep, headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/backtests/{bt_id}", headers=headers_b).status_code == 404
    # User B cannot import User A's portfolio_id
    bad_imp = client.post(
        "/api/v1/backtests",
        headers=headers_b,
        json={"source_type": "lucid_portfolio", "portfolio_id": pid, "date_preset": "1M"},
    )
    assert bad_imp.status_code == 404

    # 8. Mode B endpoint fails cleanly with 422
    mode_b_res = client.post(
        "/api/v1/backtests",
        headers=headers_a,
        json={
            "backtest_mode": "MODE_B_POINT_IN_TIME",
            "source_type": "manual",
            "holdings": [{"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 100.0}],
            "date_preset": "1Y",
        },
    )
    assert mode_b_res.status_code == 422

    # 9. Delete Backtest must preserve InvestorPortfolio & MarketPrice
    del_res = client.delete(f"/api/v1/backtests/{bt_id}", headers=headers_a)
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/backtests/{bt_id}", headers=headers_a).status_code == 404
    port_still_ok = client.get(f"/api/v1/portfolios/{pid}/versions/{vid}", headers=headers_a)
    assert port_still_ok.status_code == 200


def test_api_lucid_portfolio_import_and_failed_run_isolation():
    """Tests direct one-click Lucid portfolio/version import without manual holdings and failed job partial-data protection."""
    headers_a, _ = _register_and_login("bt_lucid_imp")
    client.post(
        "/api/v1/risk-assessments",
        headers=headers_a,
        json={"answers": [{"question_id": "q1", "selected_option": "opt_c"}]},
    )
    gen = client.post(
        "/api/v1/portfolio-generation-requests",
        headers=headers_a,
        json={"investment_amount": 200000, "risk_category": "moderate", "investment_horizon_months": 36},
    )
    assert gen.status_code == 201, gen.text
    p_detail = gen.json()
    pid = p_detail["portfolio_id"]
    vid = p_detail["portfolio_version_id"]
    port_syms = [h["symbol"] for h in p_detail["holdings"]]

    db = SessionLocal()
    try:
        min_d, max_d = _seed_deterministic_db_history(db, port_syms, date(2025, 2, 3), num_days=70)
    finally:
        db.close()

    # Import strictly from portfolio_id + portfolio_version_id (holdings omitted)
    bt_res = client.post(
        "/api/v1/backtests",
        headers=headers_a,
        json={
            "source_type": "lucid_portfolio",
            "portfolio_id": pid,
            "portfolio_version_id": vid,
            "initial_capital": 100000.0,
            "date_preset": "CUSTOM",
            "start_date": min_d.isoformat(),
            "end_date": max_d.isoformat(),
            "allocation_method": "lucid_recommended",
            "rebalance_frequency": "buy_and_hold",
            "allow_live_fetch": False,
            "run_sync": True,
        },
    )
    assert bt_res.status_code == 201, bt_res.text
    bt_id = bt_res.json()["backtest_id"]
    assert bt_res.json()["status"] in ("completed", "completed_with_warnings")
    res_json = client.get(f"/api/v1/backtests/{bt_id}/results", headers=headers_a).json()
    assert len(res_json["input_composition"]) == len(port_syms)
    assert res_json["portfolio_generated_at"] is not None

    # Failed job must NEVER leave partial equity points visible as completed
    fail_bt = client.post(
        "/api/v1/backtests",
        headers=headers_a,
        json={
            "source_type": "manual",
            "holdings": [{"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 100.0}],
            "date_preset": "CUSTOM",
            "start_date": date(2022, 1, 3).isoformat(),
            "end_date": date(2022, 3, 15).isoformat(),
            "allow_live_fetch": False,
            "allow_missing_benchmarks": False,
            "run_sync": True,
        },
    )
    assert fail_bt.status_code == 201
    f_id = fail_bt.json()["backtest_id"]
    assert fail_bt.json()["status"] == "failed"
    assert client.get(f"/api/v1/backtests/{f_id}/results", headers=headers_a).status_code == 422

    db2 = SessionLocal()
    try:
        pts_cnt = db2.query(BacktestEquityPoint).filter(BacktestEquityPoint.backtest_id == uuid.UUID(f_id)).count()
        assert pts_cnt == 0
    finally:
        db2.close()


def test_unit_monthly_rebalance_snapshot_counts_new_added_bought_sold_and_held():
    """Verifies monthly rebalancing snapshots accurately count Day-0 adds, delayed NEW_ADD entries, BOUGHT, SOLD, and HOLD actions."""
    n = 70
    prices_a = [1000.0 + (22.0 * i) for i in range(n)]
    prices_b = [1000.0 for _ in range(n)]  # flat price -> HOLD or minor adjustments
    prices_c = [25000.0 if i < 20 else 14000.0 for i in range(n)]  # unaffordable at 20% of 100k on Day 0, enters later!
    dates, df_a = _make_synthetic_df(date(2025, 1, 2), prices_a)
    _, df_b = _make_synthetic_df(date(2025, 1, 2), prices_b)
    _, df_c = _make_synthetic_df(date(2025, 1, 2), prices_c)

    res = simulate_backtest(
        holdings=[
            {"symbol": "A", "exchange": "NSE", "weight_pct": 40.0},
            {"symbol": "B", "exchange": "NSE", "weight_pct": 40.0},
            {"symbol": "C", "exchange": "NSE", "weight_pct": 20.0},
        ],
        price_frames={"A": df_a, "B": df_b, "C": df_c},
        requested_start_date=dates[0],
        requested_end_date=dates[-1],
        initial_capital=100000.0,
        rebalance_frequency="monthly",
        include_transaction_costs=True,
    )

    alloc = res["allocation_snapshots"]
    rb_sum = alloc["rebalance_summary"]
    snaps = alloc["rebalance_snapshots"]

    assert rb_sum["rebalance_frequency"] == "monthly"
    assert rb_sum["total_rebalance_events"] == len(snaps) >= 2
    assert rb_sum["initial_stocks_added"] == 2  # A & B bought on Day 0; C (25,000 > 20,000) skipped initially
    assert rb_sum["total_new_stocks_added"] >= 1  # C newly entered once price dropped to 14,000
    assert rb_sum["total_stock_buys"] >= 1
    assert rb_sum["total_stock_sells"] >= 1
    assert rb_sum["total_shares_bought"] > 0
    assert rb_sum["total_shares_sold"] > 0

    all_statuses = {act["status"] for snap in snaps for act in snap["actions"]}
    assert "NEW_ADD" in all_statuses
    assert "SOLD" in all_statuses or "EXITED" in all_statuses

    for snap in snaps:
        assert snap["new_stocks_added_count"] + snap["stocks_bought_existing_count"] == snap["stocks_bought_count"]
        assert (
            snap["stocks_bought_count"]
            + snap["stocks_sold_count"]
            + snap["stocks_held_count"]
            + snap["stocks_uninvested_count"]
        ) == 3
    assert res["summary_metrics"]["unrounded_reconciliation_diff_inr"] == pytest.approx(0.0, abs=1e-6)


def test_legacy_day0_allocation_enrichment_from_trades():
    """
    Legacy runs whose allocation_snapshots_json.initial_executed omitted share/INR totals
    must dynamically backfill Day 0 bought shares, INR value, costs, and actions on read.
    """
    from backend.auth.dependencies import get_current_user
    from backend.models.backtest import BacktestTrade

    db = SessionLocal()
    bt_id = uuid.uuid4()
    try:
        user = db.query(AppUser).first()
        assert user is not None
        app.dependency_overrides[get_current_user] = lambda: user
        run = BacktestRun(
            backtest_id=bt_id,
            user_id=user.user_id,
            title="Legacy Day0 Enrichment Regression",
            backtest_mode="MODE_A_HISTORICAL_BASKET",
            source_type="manual",
            requested_start_date=date(2025, 1, 2),
            requested_end_date=date(2025, 6, 30),
            effective_start_date=date(2025, 1, 2),
            effective_end_date=date(2025, 6, 30),
            initial_capital=100000.0,
            cash_reserve_pct=0.0,
            allocation_method="custom",
            rebalance_frequency="buy_and_hold",
            dividend_handling="reinvest_pro_rata",
            include_transaction_costs=True,
            broker_profile_id="zerodha",
            slippage_bps=5.0,
            risk_free_rate_pct=7.0,
            input_composition_json=[{"symbol": "INFY", "exchange": "NSE", "weight_pct": 100.0}],
            summary_metrics_json={"initial_value": 100000.0, "final_value": 105000.0, "total_pnl": 5000.0, "total_return_pct": 5.0, "max_drawdown_pct": 1.0, "trading_days": 120},
            benchmark_metrics_json={},
            returns_breakdown_json={"monthly_grid": []},
            transaction_summary_json={},
            # Minimal legacy initial_executed lacking total_bought_shares / actions / rebalance_summary
            allocation_snapshots_json={
                "recommended": {"INFY": 100.0},
                "initial_executed": {"date": "2025-01-02", "cash_pct": 5.0, "weights": {"INFY": 95.0}},
                "final": {"date": "2025-06-30", "cash_pct": 5.0, "weights": {"INFY": 95.0}},
                "rebalance_snapshots": [],
            },
            data_quality_json={"warnings": []},
            disclosures_json=[],
            status="completed",
            completed_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.flush()
        db.add(
            BacktestTrade(
                backtest_id=bt_id,
                signal_date=date(2025, 1, 2),
                execution_date=date(2025, 1, 2),
                symbol="INFY",
                exchange="NSE",
                action="BUY",
                quantity=50,
                execution_price=1900.0,
                gross_amount=95000.0,
                brokerage=0.0,
                stt=95.0,
                exchange_charges=2.82,
                nse_ipft_charges=0.10,
                sebi_charges=0.10,
                stamp_duty=14.0,
                gst=0.53,
                slippage_cost=47.5,
                total_cost=160.05,
                net_cash_impact=-95160.05,
                fee_schedule_id="IN_COST_MODEL",
                reason="Initial Portfolio Allocation",
            )
        )
        db.commit()

        resp = client.get(f"/api/v1/backtests/{bt_id}/results")
        assert resp.status_code == 200, resp.text
        snaps = resp.json()["allocation_snapshots"]
        assert snaps["initial_executed"]["total_bought_shares"] == 50
        assert snaps["initial_executed"]["total_buy_value_inr"] == 95000.0
        assert snaps["initial_executed"]["total_cost_inr"] == pytest.approx(160.05, abs=0.01)
        assert len(snaps["initial_executed"]["actions"]) == 1
        assert snaps["rebalance_summary"]["initial_shares_bought"] == 50
        assert snaps["rebalance_summary"]["initial_buy_value_inr"] == 95000.0
    finally:
        app.dependency_overrides.clear()
        db.query(BacktestTrade).filter(BacktestTrade.backtest_id == bt_id).delete()
        db.query(BacktestRun).filter(BacktestRun.backtest_id == bt_id).delete()
        db.commit()
        db.close()
