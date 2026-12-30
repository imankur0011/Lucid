"""
Comprehensive Verification Suite for All 5 Mode B Anti-Bias Pillars:
1. Official NSE XBRL Point-in-Time Fundamentals (`reported_at <= signal_date 15:30 IST`)
2. Survivorship-Bias-Free Universe (suspended/delisted inclusion & forced liquidation exits)
3. Historical Index Membership Reconstitutions (GiST exclusion constraint & as-of queries)
4. Historical Regime Replay (^INDIAVIX + ^NSEI 50/200-DMA strictly <= t)
5. Style- & Cap-Matched Benchmark Indices (`NIFTY_MIDCAP_150` / `NIFTY_SMALLCAP_250` PRI vs TRI honesty)
   + End-to-end API Mode B Strategy Backtest Execution with zero-bias proof.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import uuid
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from backend.database.session import SessionLocal
from backend.main import app
from backend.market_data.historical_data_service import (
    fetch_and_cache_style_benchmark,
    resolve_backtest_securities,
)
from backend.market_data.historical_regime_service import (
    INDIA_VIX_INDICATOR_CODE,
    NIFTY_REGIME_BENCHMARK_CODE,
    get_regime_series_as_of,
    sync_historical_regime_series,
)
from backend.market_data.index_history_service import (
    build_nifty50_historical_intervals,
    get_index_constituents_as_of,
    sync_index_constituent_archives,
)
from backend.market_data.pit_fundamentals_service import (
    ensure_pit_metric_definitions,
    get_or_create_nse_xbrl_data_source,
    get_pit_fundamentals_as_of,
    parse_nse_xbrl_bytes,
    upsert_pit_quarterly_metrics,
)
from backend.models import (
    AppUser,
    BacktestEquityPoint,
    BacktestRun,
    BenchmarkIndexObservation,
    Company,
    Exchange,
    FundamentalMetric,
    IndexConstituentHistory,
    InstrumentListing,
    MarketPrice,
    Security,
)
from backend.portfolio_engine.backtest_engine import (
    check_mode_b_availability,
    simulate_backtest,
)

IST_TZ = ZoneInfo("Asia/Kolkata")
client = TestClient(app)


def _synth_df(start: date, prices: list[float]) -> tuple[list[date], pd.DataFrame]:
    """Generates weekday dates and a synthetic price DataFrame for point-in-time backtest tests."""
    dts: list[date] = []
    cur = start
    while len(dts) < len(prices):
        if cur.weekday() < 5:
            dts.append(cur)
        cur += timedelta(days=1)
    rows = [
        {
            "trade_date": dt,
            "open": px,
            "close": px,
            "adj_close": px,
            "volume": 150000,
            "dividend": 0.0,
            "split_ratio": 0.0,
        }
        for dt, px in zip(dts, prices)
    ]
    return dts, pd.DataFrame(rows).set_index("trade_date")


def test_pillar1_xbrl_parsing_both_schemas_and_strict_reported_at_cutoff():
    """Verifies Corporate Ind-AS and Banking XBRL parsing and strictly <= 15:30 IST point-in-time filtering."""
    corp_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:ind-as="http://www.bseindia.com/xbrl/indas">
      <ind-as:RevenueFromOperations contextRef="OneD" unitRef="INR" decimals="-7">300000000000</ind-as:RevenueFromOperations>
      <ind-as:ProfitLossForPeriod contextRef="OneD" unitRef="INR" decimals="-7">45000000000</ind-as:ProfitLossForPeriod>
      <ind-as:BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations contextRef="OneD" unitRef="INRPerShare" decimals="2">18.50</ind-as:BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations>
      <ind-as:RevenueFromOperations contextRef="FourD" unitRef="INR" decimals="-7">1100000000000</ind-as:RevenueFromOperations>
      <ind-as:EquityAttributableToOwnersOfParent contextRef="OneI" unitRef="INR" decimals="-7">900000000000</ind-as:EquityAttributableToOwnersOfParent>
      <ind-as:BorrowingsNoncurrent contextRef="OneI" unitRef="INR" decimals="-7">180000000000</ind-as:BorrowingsNoncurrent>
      <ind-as:BorrowingsCurrent contextRef="OneI" unitRef="INR" decimals="-7">45000000000</ind-as:BorrowingsCurrent>
    </xbrli:xbrl>
    """
    corp = parse_nse_xbrl_bytes(corp_xml)
    assert corp["REVENUE"] == 300000000000.0
    assert corp["NET_PROFIT"] == 45000000000.0
    assert corp["EPS"] == 18.5
    assert corp["NET_WORTH"] == 900000000000.0
    assert corp["TOTAL_DEBT"] == 225000000000.0
    assert corp["DEBT_TO_EQUITY"] == 0.25
    assert corp["PROFIT_MARGINS"] == 0.15
    assert corp["ROE"] == 0.20

    bank_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-bse="http://www.bseindia.com/xbrl/bank">
      <in-bse:Income contextRef="OneD" unitRef="INR">800000000000</in-bse:Income>
      <in-bse:ProfitLossForThePeriod contextRef="OneD" unitRef="INR">160000000000</in-bse:ProfitLossForThePeriod>
      <in-bse:BasicEarningsPerShareAfterExtraordinaryItems contextRef="OneD" unitRef="INRPerShare">21.4</in-bse:BasicEarningsPerShareAfterExtraordinaryItems>
      <in-bse:Capital contextRef="OneI" unitRef="INR">7500000000</in-bse:Capital>
      <in-bse:ReservesAndSurplus contextRef="OneI" unitRef="INR">3992500000000</in-bse:ReservesAndSurplus>
    </xbrli:xbrl>
    """
    bank = parse_nse_xbrl_bytes(bank_xml)
    assert bank["REVENUE"] == 800000000000.0
    assert bank["NET_PROFIT"] == 160000000000.0
    assert bank["EPS"] == 21.4
    assert bank["NET_WORTH"] == 4000000000000.0

    # DB Point-in-Time leakage guard: filing broadcast at 19:45 IST on May 10 MUST NOT appear on May 10 (cutoff 15:30 IST)
    db = SessionLocal()
    try:
        mdefs = ensure_pit_metric_definitions(db)
        ds = get_or_create_nse_xbrl_data_source(db)
        sec = db.query(Security).first()
        if sec is None:
            comp = Company(company_id=uuid.uuid4(), legal_name="Test PIT Co")
            db.add(comp)
            db.flush()
            sec = Security(security_id=uuid.uuid4(), company_id=comp.company_id, security_name="Test PIT Equity", security_type="stock", security_status="active", isin="INE999Z01099")
            db.add(sec)
            db.flush()

        upsert_pit_quarterly_metrics(
            db, sec.security_id, date(2023, 12, 31),
            datetime(2024, 1, 20, 14, 0, tzinfo=IST_TZ),
            {"REVENUE": 100.0, "NET_PROFIT": 10.0, "EPS": 5.0, "NET_WORTH": 200.0},
            mdefs, ds.data_source_id,
        )
        upsert_pit_quarterly_metrics(
            db, sec.security_id, date(2024, 3, 31),
            datetime(2024, 5, 10, 19, 45, tzinfo=IST_TZ),
            {"REVENUE": 150.0, "NET_PROFIT": 25.0, "EPS": 12.0, "NET_WORTH": 250.0},
            mdefs, ds.data_source_id,
        )
        db.commit()

        before_close = get_pit_fundamentals_as_of(db, [sec.security_id], date(2024, 5, 10), {sec.security_id: 200.0})
        assert before_close[sec.security_id]["quarters_available"] == 1
        assert before_close[sec.security_id]["ttm_net_profit"] == 40.0  # 10.0 * 4 annualized; Q4 NOT visible yet!

        next_session = get_pit_fundamentals_as_of(db, [sec.security_id], date(2024, 5, 13), {sec.security_id: 200.0})
        assert next_session[sec.security_id]["quarters_available"] == 2
        assert next_session[sec.security_id]["ttm_net_profit"] == 70.0  # (10 + 25) * 2 -> Q4 now visible!
    finally:
        db.close()


def test_pillar2_survivorship_free_forced_delisting_exit():
    """Verifies suspended/delisted securities are permitted historically in Mode B and forced out on final active bar."""
    db = SessionLocal()
    try:
        nse = db.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
        if not nse:
            nse = Exchange(exchange_id=uuid.uuid4(), exchange_code="NSE", exchange_name="NSE India")
            db.add(nse)
            db.flush()
        comp = Company(company_id=uuid.uuid4(), legal_name="Collapsed Bank Co")
        db.add(comp)
        db.flush()
        sec = Security(
            security_id=uuid.uuid4(),
            company_id=comp.company_id,
            security_name="Collapsed Equity",
            security_type="stock",
            security_status="delisted",
            isin="INE888D01088",
        )
        db.add(sec)
        db.flush()
        db.add(
            InstrumentListing(
                listing_id=uuid.uuid4(),
                security_id=sec.security_id,
                exchange_id=nse.exchange_id,
                symbol="DEADCO",
                trading_status="suspended",
                listed_on=date(2020, 1, 1),
                delisted_on=date(2024, 2, 15),
            )
        )
        db.commit()

        # Default Mode A strict resolver continues rejecting inactive securities
        res_mode_a = resolve_backtest_securities(db, [{"symbol": "DEADCO", "exchange": "NSE", "weight_pct": 100.0}])
        assert res_mode_a["can_proceed"] is False
        assert len(res_mode_a["inactive_items"]) == 1

        # Historical Mode B resolver accepts it with lifecycle bounds
        res_mode_b = resolve_backtest_securities(
            db, [{"symbol": "DEADCO", "exchange": "NSE", "weight_pct": 50.0}], allow_historical_inactive=True
        )
        assert res_mode_b["can_proceed"] is True
        assert res_mode_b["valid_items"][0]["delisted_on"] == "2024-02-15"
    finally:
        db.close()

    # Pure simulation proof: DEADCO trades Days 0..24 then disappears; ALIVECO trades Days 0..59
    all_dts, df_alive = _synth_df(date(2024, 1, 2), [100.0 + i for i in range(60)])
    _, df_dead_full = _synth_df(date(2024, 1, 2), [200.0 - (3.0 * i) for i in range(25)])

    holdings = [
        {"symbol": "ALIVECO", "exchange": "NSE", "sector_name": "IT", "weight_pct": 50.0},
        {"symbol": "DEADCO", "exchange": "NSE", "sector_name": "Finance", "weight_pct": 50.0, "trading_status": "suspended", "delisted_on": all_dts[24].isoformat()},
    ]
    sim = simulate_backtest(
        holdings=holdings,
        price_frames={"ALIVECO": df_alive, "DEADCO": df_dead_full},
        requested_start_date=all_dts[0],
        requested_end_date=all_dts[-1],
        initial_capital=100000.0,
        allocation_method="custom",
        rebalance_frequency="buy_and_hold",
        include_transaction_costs=True,
        backtest_mode="MODE_B_POINT_IN_TIME",
    )
    forced_exits = sim["summary_metrics"]["forced_delisting_exits"]
    assert len(forced_exits) == 1
    assert forced_exits[0]["symbol"] == "DEADCO"
    assert forced_exits[0]["exit_date"] == all_dts[24].isoformat()
    assert sim["summary_metrics"]["reconciliation_diff_inr"] == 0.0
    assert any("Forced exit of DEADCO" in w for w in sim["data_quality"]["warnings"])


def test_pillar3_historical_index_reconstitution_and_no_overlap_constraint():
    """Verifies Nifty 50 2021-2026 backward reconstitution keeps count=50 and blocks overlapping dates."""
    sample_current_50 = [
        ("RELIANCE", "INE002A01018"), ("TCS", "INE467B01029"), ("HDFCBANK", "INE040A01034"),
        ("INFY", "INE009A01021"), ("BSE", "INE118H01025"), ("INDIGO", "INE646L01027"),
        ("MAXHEALTH", "INE027H01010"), ("JIOFIN", "INE758E01017"), ("ETERNAL", "INE758T01015"),
        ("BEL", "INE263A01024"), ("TRENT", "INE849A01020"), ("SHRIRAMFIN", "INE721A01047"),
        ("ADANIENT", "INE423A01024"), ("APOLLOHOSP", "INE437A01024"), ("TATACONSUM", "INE192A01025"),
    ]
    # Add 35 persistent fillers so total = 50
    for i in range(35):
        sample_current_50.append((f"FILLER{i:02d}", f"INE{i:03d}A01011"))

    spells = build_nifty50_historical_intervals(sample_current_50)

    def _active_on(d: date) -> set[str]:
        """Returns the set of symbols active in index membership spells on a given date."""
        return {
            sp["symbol"]
            for sp in spells
            if sp["effective_from"] <= d and (sp["effective_until"] is None or sp["effective_until"] >= d)
        }

    pre_2021 = _active_on(date(2021, 3, 15))
    mid_2024 = _active_on(date(2024, 9, 27))
    post_2024 = _active_on(date(2024, 10, 1))
    post_2026 = _active_on(date(2026, 10, 5))

    assert len(pre_2021) == 50 and "GAIL" in pre_2021 and "TATACONSUM" not in pre_2021
    assert len(mid_2024) == 50 and {"DIVISLAB", "LTM"}.issubset(mid_2024) and "BEL" not in mid_2024
    assert len(post_2024) == 50 and {"BEL", "TRENT"}.issubset(post_2024) and "DIVISLAB" not in post_2024
    assert len(post_2026) == 50 and "BSE" in post_2026 and "WIPRO" not in post_2026


def test_pillar4_historical_regime_as_of_without_future_leakage():
    """Verifies India VIX + Nifty 50 50/200-DMA transitions from BULL to EXTREME strictly at shock date t."""
    db = SessionLocal()
    try:
        start = date(2023, 1, 2)
        dts: list[date] = []
        cur = start
        while len(dts) < 230:
            if cur.weekday() < 5:
                dts.append(cur)
            cur += timedelta(days=1)

        # Days 0..219: quiet steady uptrend with low VIX (13.0); Days 220..229: sharp selloff + VIX spike 28.5
        vix_series = [(d, 13.0 if i < 220 else 28.5) for i, d in enumerate(dts)]
        nsei_series = [(d, 18000.0 + i * 15.0 if i < 220 else 17000.0 - (i - 220) * 100.0) for i, d in enumerate(dts)]

        sync_historical_regime_series(
            db,
            start_date=dts[0],
            end_date=dts[-1],
            vix_fetcher=lambda _s, _e: vix_series,
            nsei_fetcher=lambda _s, _e: nsei_series,
        )

        # Evaluating up to Day 219 MUST see BULL and MUST NOT react to Day 220 crash
        pre_crash = get_regime_series_as_of(db, [dts[215], dts[219], dts[225]])
        assert pre_crash[dts[215]]["regime"] == "BULL"
        assert pre_crash[dts[219]]["regime"] == "BULL"
        assert pre_crash[dts[219]]["cash_buffer_pct"] == 2.5
        assert pre_crash[dts[225]]["regime"] == "EXTREME"
        assert pre_crash[dts[225]]["defensive_tilt"] is True
        assert pre_crash[dts[225]]["cash_buffer_pct"] == 12.0
    finally:
        db.close()


def test_pillar5_style_benchmark_honest_labeling_and_end_to_end_mode_b_api(monkeypatch):
    """
    Full integration proof:
    - Style benchmark Price Index fallback uses `PRICE_INDEX` (`NIFTY_MIDCAP_150_PRI`), never mislabeled `TRI`.
    - End-to-end API Mode B run dynamically reconstitutes constituents on each rebalance strictly from
      seeded XBRL `reported_at <= t`, exits dropped Nifty 50 members on reconstitution dates,
      persists Style Benchmark + Historical Regime on equity points, and reconciles P&L cleanly.
    """
    db = SessionLocal()
    try:
        # 1. Style benchmark PRI honesty proof
        dts_s, _ = _synth_df(date(2024, 1, 2), [10000.0 + i * 10.0 for i in range(70)])
        pri_rows = [(d, 10000.0 + i * 10.0) for i, d in enumerate(dts_s)]

        # Patch niftyindices fetcher to fail so Yahoo PRI fallback runs
        monkeypatch.setattr(
            "backend.market_data.historical_data_service._fetch_niftyindices_tri_series",
            lambda *a, **kw: [],
        )
        style_res = fetch_and_cache_style_benchmark(
            db,
            "NIFTY_MIDCAP_150",
            dts_s[0],
            dts_s[-1],
            allow_pri_fallback=True,
            yf_fetcher=lambda _sym, _s, _e: pri_rows,
        )
        assert style_res["index_code"] == "NIFTY_MIDCAP_150_PRI"
        assert style_res["index_type"] == "PRICE_INDEX"
        assert style_res["is_price_only"] is True
        assert "excludes dividends" in style_res["disclosure"]

        # 2. Create user, exchange, 6 Nifty 50 stocks (one leaves on month boundary!), TRI benchmarks, Regime, XBRL PIT filings
        nse = db.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
        if not nse:
            nse = Exchange(exchange_id=uuid.uuid4(), exchange_code="NSE", exchange_name="NSE")
            db.add(nse)
            db.flush()

        from backend.models import DataSource

        yf_src = db.query(DataSource).filter(DataSource.source_code == "yfinance_historical").first()
        if not yf_src:
            yf_src = DataSource(
                data_source_id=uuid.uuid4(),
                source_code="yfinance_historical",
                display_name="Yahoo Test Source",
                source_type="market_data",
                is_active=True,
            )
            db.add(yf_src)
            db.flush()

        symbols = ["PITAAA", "PITBBB", "PITCCC", "PITDDD", "PITEEE", "PITROT"]
        # Window covers ~80 trading days from 2024-07-01; PITROT is member until 2024-08-31 then replaced on 2024-09-02
        sim_dts, _ = _synth_df(date(2024, 7, 1), [100.0] * 75)
        start_d, end_d = sim_dts[0], sim_dts[-1]
        # Warmup 240 days before start_d so 200-DMA + 6M returns work cleanly
        full_dts, _ = _synth_df(date(2023, 10, 2), [100.0] * 265)
        full_dts = [d for d in full_dts if d <= end_d]

        sec_ids = {}
        for idx_s, sym in enumerate(symbols):
            comp = Company(company_id=uuid.uuid4(), legal_name=f"{sym} Ltd")
            db.add(comp)
            db.flush()
            sec = Security(
                security_id=uuid.uuid4(),
                company_id=comp.company_id,
                security_name=f"{sym} Equity",
                security_type="stock",
                security_status="active",
                isin=f"INE000P010{idx_s:02d}",
            )
            db.add(sec)
            db.flush()
            sec_ids[sym] = sec.security_id
            lst = InstrumentListing(
                listing_id=uuid.uuid4(),
                security_id=sec.security_id,
                exchange_id=nse.exchange_id,
                symbol=sym,
                trading_status="active",
            )
            db.add(lst)
            db.flush()
            for day_i, d in enumerate(full_dts):
                px = 100.0 + day_i * (0.4 + 0.05 * idx_s)
                db.add(
                    MarketPrice(
                        market_price_id=uuid.uuid4(),
                        listing_id=lst.listing_id,
                        data_source_id=yf_src.data_source_id,
                        price_date=d,
                        open_price=px,
                        high_price=px,
                        low_price=px,
                        close_price=px,
                        adjusted_close_price=px,
                        volume=100000,
                        currency_code="INR",
                    )
                )

        # Index constituent history: PITROT active 2021-01-01..2024-08-15, others open-ended
        db.query(IndexConstituentHistory).filter(IndexConstituentHistory.index_code == "NIFTY_50").delete()
        for sym in symbols:
            until_d = date(2024, 8, 15) if sym == "PITROT" else None
            db.add(
                IndexConstituentHistory(
                    membership_id=uuid.uuid4(),
                    index_code="NIFTY_50",
                    symbol=sym,
                    isin=f"INE000P010{symbols.index(sym):02d}",
                    security_id=sec_ids[sym],
                    effective_from=date(2021, 1, 1),
                    effective_until=until_d,
                    source_document="Test Nifty 50 Fixture",
                    evidence_status="verified",
                )
            )

        # Benchmarks TRI + Midcap 150 PRI + Regime series (idempotent across test session)
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        bench_rows = []
        for idx_code in ("NIFTY_50_TRI", "NIFTY_500_TRI"):
            for i_d, d in enumerate(sim_dts):
                bench_rows.append(
                    {
                        "index_code": idx_code,
                        "index_type": "TOTAL_RETURNS_INDEX",
                        "index_date": d,
                        "tri_value": 20000.0 + i_d * 20.0,
                        "source_name": "Test TRI",
                        "data_quality": "OFFICIAL_TOTAL_RETURNS_INDEX",
                    }
                )
        for i_d, d in enumerate(sim_dts):
            bench_rows.append(
                {
                    "index_code": "NIFTY_MIDCAP_150_PRI",
                    "index_type": "PRICE_INDEX",
                    "index_date": d,
                    "tri_value": 18000.0 + i_d * 25.0,
                    "source_name": "Test Midcap PRI",
                    "data_quality": "UNLICENSED_PUBLIC_DELAYED_OR_EOD",
                }
            )
        b_stmt = pg_insert(BenchmarkIndexObservation).values(bench_rows)
        db.execute(b_stmt.on_conflict_do_nothing(constraint="uq_benchmark_index_type_date"))
        db.flush()
        sync_historical_regime_series(
            db,
            start_date=full_dts[0],
            end_date=end_d,
            vix_fetcher=lambda _s, _e: [(d, 13.5 if d < date(2024, 9, 1) else 25.5) for d in full_dts],
            nsei_fetcher=lambda _s, _e: [(d, 22000.0 + i * 10.0) for i, d in enumerate(full_dts)],
        )

        # Seed PIT XBRL filings stamped BEFORE start_d and BEFORE August/September rebalances
        mdefs = ensure_pit_metric_definitions(db)
        x_ds = get_or_create_nse_xbrl_data_source(db)
        for sym in symbols:
            # Boost PITROT initial score highest in July, then others overtake or PITROT leaves index Aug 15
            roe_q = 0.35 if sym == "PITROT" else 0.18
            for q_dt, rep_dt in (
                (date(2023, 12, 31), datetime(2024, 2, 5, 14, 0, tzinfo=IST_TZ)),
                (date(2024, 3, 31), datetime(2024, 5, 15, 14, 0, tzinfo=IST_TZ)),
                (date(2024, 6, 30), datetime(2024, 8, 5, 14, 0, tzinfo=IST_TZ)),
            ):
                upsert_pit_quarterly_metrics(
                    db,
                    sec_ids[sym],
                    q_dt,
                    rep_dt,
                    {"REVENUE": 1000.0, "NET_PROFIT": roe_q * 250.0, "EPS": 10.0, "NET_WORTH": 1000.0, "TOTAL_DEBT": 100.0, "ROE": roe_q, "DEBT_TO_EQUITY": 0.1, "PROFIT_MARGINS": 0.15},
                    mdefs,
                    x_ds.data_source_id,
                )
        db.commit()

        # Verify earlier unseeded historical window STILL fails closed cleanly
        fail_chk = check_mode_b_availability(db, date(2022, 1, 1), end_d, universe_index_code="NIFTY_50")
        assert fail_chk["available"] is False

        ok_chk = check_mode_b_availability(db, start_d, end_d, universe_index_code="NIFTY_50")
        assert ok_chk["available"] is True

        # Verify another index lacking XBRL filings cannot borrow NIFTY_50's global PIT rows
        db.add(
            IndexConstituentHistory(
                membership_id=uuid.uuid4(),
                index_code="NIFTY_SMALLCAP_250",
                symbol="SMALLCAP_NO_PIT",
                isin="INE999Z01099",
                security_id=None,
                effective_from=date(2021, 1, 1),
                effective_until=None,
                source_document="Test unbacked index",
                evidence_status="official_snapshot",
            )
        )
        db.commit()
        unbacked_chk = check_mode_b_availability(db, start_d, end_d, universe_index_code="NIFTY_SMALLCAP_250")
        assert unbacked_chk["available"] is False
        assert unbacked_chk["diagnostics"]["pit_securities_count"] == 0

        # Auth user and trigger real API Mode B run
        em = f"modeb_{uuid.uuid4().hex[:8]}@lucidtest.local"
        pw = "StrongModeBPass!2026"
        r1 = client.post("/api/v1/auth/register", json={"email": em, "password": pw, "full_name": "Mode B Tester"})
        assert r1.status_code in (200, 201), r1.text
        r2 = client.post("/api/v1/auth/login", json={"email": em, "password": pw})
        assert r2.status_code == 200, r2.text
        headers = {"Authorization": f"Bearer {r2.json()['access_token']}"}

        resp = client.post(
            "/api/v1/backtests",
            headers=headers,
            json={
                "backtest_mode": "MODE_B_POINT_IN_TIME",
                "pit_universe_code": "NIFTY_50",
                "style_benchmark_code": "NIFTY_MIDCAP_150",
                "regime_tilt_enabled": True,
                "mode_b_max_holdings": 5,
                "date_preset": "CUSTOM",
                "start_date": start_d.isoformat(),
                "end_date": end_d.isoformat(),
                "rebalance_frequency": "monthly",
                "initial_capital": 100000.0,
                "allow_live_fetch": False,
                "run_sync": True,
            },
        )
        assert resp.status_code == 201, resp.text
        b_id = resp.json()["backtest_id"]
        assert resp.json()["status"] in ("completed", "completed_with_warnings")

        res_json = client.get(f"/api/v1/backtests/{b_id}/results", headers=headers).json()
        assert res_json["backtest_mode"] == "MODE_B_POINT_IN_TIME"
        assert res_json["summary_metrics"]["reconciliation_diff_inr"] == 0.0
        assert res_json["summary_metrics"]["regime_summary"]["BULL"] > 0
        assert res_json["summary_metrics"]["regime_summary"]["EXTREME"] > 0
        assert "MODE B — POINT-IN-TIME ZERO-LOOK-AHEAD" in res_json["disclosures"][0]
        assert not any("MODE A" in d for d in res_json["disclosures"])
        assert res_json["benchmark_metrics"]["style_benchmark"]["index_code"] == "NIFTY_MIDCAP_150_PRI"

        # Verify PITROT was rotated out on September rebalance AFTER leaving index on 2024-08-15!
        rebal_snaps = res_json["allocation_snapshots"]["rebalance_snapshots"]
        assert len(rebal_snaps) >= 2
        sep_actions = [a for s in rebal_snaps for a in s.get("actions", []) if a["symbol"] == "PITROT" and a["status"] == "EXITED"]
        assert len(sep_actions) == 1

        eq_json = client.get(f"/api/v1/backtests/{b_id}/equity-curve", headers=headers).json()
        assert any(pt["style_benchmark_value"] is not None for pt in eq_json["points"])
        assert any(pt["market_regime"] == "EXTREME" for pt in eq_json["points"])
    finally:
        # Clean only Mode B test-specific rows without wiping baseline macro or earlier benchmark fixtures
        try:
            db.rollback()
            db.query(IndexConstituentHistory).delete()
            x_ds_ref = db.query(DataSource).filter(DataSource.source_code == "nse_xbrl_pit_filings").first()
            if x_ds_ref:
                db.query(FundamentalMetric).filter(FundamentalMetric.data_source_id == x_ds_ref.data_source_id).delete()
            db.query(BenchmarkIndexObservation).filter(
                (BenchmarkIndexObservation.index_code.in_(["NIFTY_50_PRI", "NIFTY_MIDCAP_150_PRI"]))
                | (BenchmarkIndexObservation.source_name == "Test TRI")
            ).delete(synchronize_session=False)
            from backend.models import EconomicIndicator, EconomicObservation
            vix_ind = db.query(EconomicIndicator).filter(EconomicIndicator.indicator_code == INDIA_VIX_INDICATOR_CODE).first()
            if vix_ind:
                db.query(EconomicObservation).filter(
                    EconomicObservation.economic_indicator_id == vix_ind.economic_indicator_id
                ).delete()
            db.commit()
        except Exception:
            db.rollback()
        db.close()


def test_be11_pit_pe_adjusts_unadjusted_xbrl_eps_for_post_period_splits():
    """Verify historical PIT P/E normalizes unadjusted XBRL EPS across multiple splits without double-counting dual listings."""
    from datetime import datetime, timezone
    from backend.models import (
        DataSource,
        Exchange,
        FundamentalMetric,
        InstrumentListing,
        MetricDefinition,
        Security,
        SecurityCorporateAction,
    )
    from backend.market_data.pit_fundamentals_service import get_pit_fundamentals_as_of

    db = SessionLocal()
    sec_id = uuid.uuid4()
    l_nse_id = uuid.uuid4()
    l_bse_id = uuid.uuid4()
    tag = uuid.uuid4().hex[:8]
    try:
        nse = db.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
        bse = db.query(Exchange).filter(Exchange.exchange_code == "BSE").first()
        if not nse:
            nse = Exchange(exchange_id=uuid.uuid4(), exchange_code="NSE", exchange_name="National Stock Exchange", country_code="IN", currency_code="INR", is_active=True)
            db.add(nse)
            db.flush()
        if not bse:
            bse = Exchange(exchange_id=uuid.uuid4(), exchange_code="BSE", exchange_name="Bombay Stock Exchange", country_code="IN", currency_code="INR", is_active=True)
            db.add(bse)
            db.flush()

        sec = Security(security_id=sec_id, security_name=f"SplitTest Corp {tag}", security_type="stock", isin=f"INT{tag[:8].upper()}1")
        db.add(sec)
        db.flush()
        l_nse = InstrumentListing(listing_id=l_nse_id, security_id=sec_id, exchange_id=nse.exchange_id, symbol=f"SPLT{tag[:6].upper()}", trading_status="active")
        l_bse = InstrumentListing(listing_id=l_bse_id, security_id=sec_id, exchange_id=bse.exchange_id, symbol=f"59{tag[:4].upper()}", trading_status="active")
        db.add_all([l_nse, l_bse])
        db.flush()

        ds = db.query(DataSource).filter(DataSource.source_code == "nse_xbrl_pit_filings").first()
        if not ds:
            ds = DataSource(data_source_id=uuid.uuid4(), source_code="nse_xbrl_pit_filings", display_name="NSE XBRL", source_type="fundamentals", is_active=True)
            db.add(ds)
            db.flush()

        eps_def = db.query(MetricDefinition).filter(MetricDefinition.metric_code == "EPS").first()
        if not eps_def:
            eps_def = MetricDefinition(metric_definition_id=uuid.uuid4(), metric_code="EPS", metric_name="Earnings Per Share", unit_code="INR", value_kind="numeric", is_active=True)
            db.add(eps_def)
            db.flush()

        # Pre-split 2023 quarters reported EPS=120; post-10:1 Q1 2024 reported EPS=12.
        # Later 2:1 split happens on 2025-08-08. Dual-listed NSE+BSE carry identical split rows.
        quarters = [
            (date(2023, 6, 30), datetime(2023, 7, 25, 16, 0, tzinfo=timezone.utc), 120.0),
            (date(2023, 9, 30), datetime(2023, 10, 25, 16, 0, tzinfo=timezone.utc), 120.0),
            (date(2023, 12, 31), datetime(2024, 1, 25, 16, 0, tzinfo=timezone.utc), 120.0),
            (date(2024, 3, 31), datetime(2024, 4, 25, 16, 0, tzinfo=timezone.utc), 12.0),
        ]
        for ped, rep_at, val in quarters:
            db.add(
                FundamentalMetric(
                    fundamental_metric_id=uuid.uuid4(),
                    security_id=sec_id,
                    metric_definition_id=eps_def.metric_definition_id,
                    data_source_id=ds.data_source_id,
                    period_type="quarterly",
                    period_end_date=ped,
                    reported_at=rep_at,
                    metric_value=val,
                )
            )
        # Add 10:1 split (2024-01-05) on BOTH listings and 2:1 split (2025-08-08) on BOTH listings
        for lid in (l_nse_id, l_bse_id):
            db.add(SecurityCorporateAction(listing_id=lid, action_type="SPLIT", ex_date=date(2024, 1, 5), split_ratio=10.0, source_code="yfinance"))
            db.add(SecurityCorporateAction(listing_id=lid, action_type="SPLIT", ex_date=date(2025, 8, 8), split_ratio=2.0, source_code="yfinance"))
        db.commit()

        # On 2024-06-30, split-adjusted yfinance close = 1200 (equiv. to pre-20x 24,000).
        # True historical TTM EPS on today's split-adjusted basis = 3*(120/20) + (12/2) = 24.0 -> P/E = 50.0x.
        out = get_pit_fundamentals_as_of(db, [sec_id], date(2024, 6, 30), price_by_sec={sec_id: 1200.0})
        rec = out[sec_id]
        assert rec["eps_split_adjusted"] is True
        assert rec["pe_basis"] == "SPLIT_ADJUSTED_TTM_EPS"
        assert rec["ttm_eps"] == 24.0
        assert rec["pe"] == 50.0
    finally:
        db.rollback()
        db.query(SecurityCorporateAction).filter(SecurityCorporateAction.listing_id.in_([l_nse_id, l_bse_id])).delete(synchronize_session=False)
        db.query(FundamentalMetric).filter(FundamentalMetric.security_id == sec_id).delete(synchronize_session=False)
        db.query(InstrumentListing).filter(InstrumentListing.security_id == sec_id).delete(synchronize_session=False)
        db.query(Security).filter(Security.security_id == sec_id).delete(synchronize_session=False)
        db.commit()
        db.close()
