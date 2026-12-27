"""
Tests for Quantitative Backtesting Benchmarks, Explanation Citations, and Version Comparison APIs.
"""

import pytest
from fastapi.testclient import TestClient
from uuid import UUID

from backend.main import app
from backend.database import SessionLocal
from backend.portfolio_engine.backtest import PortfolioBacktestEngine

client = TestClient(app)


def test_quantitative_backtest_benchmark_engine():
    """Verify that the quantitative backtest engine computes valid metrics across all 3 strategies."""
    db = SessionLocal()
    try:
        engine = PortfolioBacktestEngine(db)
        results = engine.run_benchmark_comparison(
            risk_category="moderate",
            investment_amount=100000.0,
            max_single_stock_pct=25.0,
            max_sector_pct=40.0,
        )

        assert "strategies" in results
        strats = results["strategies"]

        # 1. Optimized
        assert "optimized" in strats
        opt = strats["optimized"]
        assert opt["annualized_return_pct"] > 0
        assert opt["annualized_volatility_pct"] > 0
        assert opt["diversification_score"] > 70.0
        assert opt["max_drawdown_pct"] >= 0

        # 2. Equal Weight
        assert "equal_weight" in strats
        eq = strats["equal_weight"]
        assert eq["annualized_return_pct"] > 0
        assert eq["diversification_score"] > 80.0

        # 3. Market Proxy
        assert "market_index" in strats
        mkt = strats["market_index"]
        assert mkt["annualized_return_pct"] > 0
        # Market cap weighting is more concentrated than naive 1/N equal weight (never collapse to 1/N)
        assert mkt["diversification_score"] < eq["diversification_score"]
        assert (
            mkt["annualized_return_pct"],
            mkt["annualized_volatility_pct"],
            mkt["sharpe_ratio"],
        ) != (
            eq["annualized_return_pct"],
            eq["annualized_volatility_pct"],
            eq["sharpe_ratio"],
        )
        assert mkt.get("weighting_summary")
        assert eq.get("weighting_summary")

        assert len(results["key_findings"]) >= 3
    finally:
        db.close()


def test_benchmark_api_endpoint():
    """Verify GET /api/v1/portfolios/benchmark-evaluation endpoint."""
    res = client.get("/api/v1/portfolios/benchmark-evaluation?risk_category=growth&amount=250000")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["risk_category"] == "growth"
    assert "strategies" in data
    assert "optimized" in data["strategies"]


def test_portfolio_version_comparison_and_explanations_endpoints():
    """Verify comparing two generated versions side-by-side and retrieving dedicated explanations."""
    # 1. Generate Version 1 (Moderate)
    v1_res = client.post(
        "/api/v1/portfolio-generation-requests",
        json={
            "portfolio_name": "Comparative Test Portfolio",
            "investment_amount": 150000.0,
            "currency_code": "INR",
            "investment_horizon_months": 36,
            "risk_category": "moderate",
            "preferences": {"max_single_stock_weight_pct": 25.0, "max_sector_weight_pct": 40.0},
        },
    )
    assert v1_res.status_code == 201, v1_res.text
    v1_data = v1_res.json()
    portfolio_id = v1_data["portfolio_id"]
    v1_id = v1_data["portfolio_version_id"]

    # 2. Generate Version 2 (Growth)
    v2_res = client.post(
        "/api/v1/portfolio-generation-requests",
        json={
            "portfolio_name": "Comparative Test Portfolio",
            "investment_amount": 150000.0,
            "currency_code": "INR",
            "investment_horizon_months": 72,
            "risk_category": "growth",
            "preferences": {"max_single_stock_weight_pct": 30.0, "max_sector_weight_pct": 45.0},
        },
    )
    assert v2_res.status_code == 201, v2_res.text
    v2_data = v2_res.json()
    v2_id = v2_data["portfolio_version_id"]

    # 3. Dedicated Explanations Endpoint
    exp_res = client.get(f"/api/v1/portfolios/{portfolio_id}/versions/{v1_id}/explanations")
    assert exp_res.status_code == 200, exp_res.text
    exp_data = exp_res.json()
    assert exp_data["version_id"] == v1_id
    assert exp_data["count"] >= 1
    assert any(e["explanation_type"] == "portfolio" for e in exp_data["explanations"])

    # 4. Compare Versions Endpoint
    comp_res = client.post(
        f"/api/v1/portfolios/{portfolio_id}/compare",
        json={"version_a_id": v1_id, "version_b_id": v2_id},
    )
    assert comp_res.status_code == 200, comp_res.text
    comp_data = comp_res.json()
    assert comp_data["portfolio_id"] == portfolio_id
    assert "deltas" in comp_data
    assert "delta_return_pct" in comp_data["deltas"]
    assert "holdings_comparison" in comp_data
    assert len(comp_data["holdings_comparison"]) >= 3

    # 5. List Portfolio Versions Endpoint
    ver_list_res = client.get(f"/api/v1/portfolios/{portfolio_id}/versions")
    assert ver_list_res.status_code == 200, ver_list_res.text
    versions_list = ver_list_res.json()
    assert len(versions_list) >= 2
    assert any(v["portfolio_version_id"] == v1_id for v in versions_list)

    # 5b. List Portfolios Summary includes versions_count & version_history
    ports_res = client.get("/api/v1/portfolios")
    assert ports_res.status_code == 200, ports_res.text
    matched_port = next((p for p in ports_res.json() if p["portfolio_id"] == portfolio_id), None)
    assert matched_port is not None
    assert matched_port["versions_count"] >= 2
    assert len(matched_port["version_history"]) >= 2
    vh_ids = {vh["portfolio_version_id"] for vh in matched_port["version_history"]}
    assert v1_id in vh_ids and v2_id in vh_ids

    # 6. Universal Compare Endpoint (Cross-Portfolio or Same Portfolio)
    univ_res = client.post(
        "/api/v1/portfolios/compare",
        json={"version_a_id": v1_id, "version_b_id": v2_id},
    )
    assert univ_res.status_code == 200, univ_res.text
    univ_data = univ_res.json()
    assert "deltas" in univ_data
    assert "holdings_comparison" in univ_data


def test_export_portfolio_orders_json_and_csv():
    """Verify exporting executable trade order baskets in JSON, standard CSV, and Zerodha formats."""
    # 1. Create a portfolio version
    gen_res = client.post(
        "/api/v1/portfolio-generation-requests",
        json={
            "portfolio_name": "Order Basket Export Portfolio",
            "investment_amount": 200000.0,
            "currency_code": "INR",
            "investment_horizon_months": 48,
            "risk_category": "moderate",
            "preferences": {"max_single_stock_weight_pct": 25.0, "max_sector_weight_pct": 40.0},
        },
    )
    assert gen_res.status_code == 201, gen_res.text
    data = gen_res.json()
    pid = data["portfolio_id"]
    vid = data["portfolio_version_id"]

    # 2. JSON export
    res_json = client.get(f"/api/v1/portfolios/{pid}/versions/{vid}/export-orders?export_format=json")
    assert res_json.status_code == 200, res_json.text
    json_data = res_json.json()
    assert json_data["total_orders"] >= 3
    assert json_data["investment_amount"] == 200000.0
    first_order = json_data["orders"][0]
    assert first_order["action"] == "BUY"
    assert first_order["shares_quantity"] > 0
    assert first_order["exchange"] == "NSE"

    # 3. Standard CSV export
    res_csv = client.get(f"/api/v1/portfolios/{pid}/versions/{vid}/export-orders?export_format=csv")
    assert res_csv.status_code == 200, res_csv.text
    assert "text/csv" in res_csv.headers["content-type"]
    assert "Symbol,Security Name,Sector" in res_csv.text
    assert "Cash Reserve (INR)" in res_csv.text

    # 4. Zerodha Kite basket CSV export
    res_zk = client.get(f"/api/v1/portfolios/{pid}/versions/{vid}/export-orders?export_format=zerodha_csv")
    assert res_zk.status_code == 200, res_zk.text
    assert "text/csv" in res_zk.headers["content-type"]
    assert "Instrument,Exchange,Action,Order Type,Quantity,Price,Product" in res_zk.text
    assert "BUY,LIMIT" in res_zk.text


def test_benchmark_bellwether_selection_and_single_source_deduplication(monkeypatch):
    """
    Regression test for Equal-Weight (1/N) vs NIFTY 50 Proxy collision:
    1. When bellwethers appear after index 25 in unsorted DB order, run_benchmark_comparison
       must still include them and produce distinct concentrated cap-weights vs 1/N.
    2. When a listing has duplicate price_date rows across incompatible DataSources,
       _prefetch_daily_returns_map must select one consistent source with unique date labels.
    """
    from datetime import date, timedelta
    import uuid
    from backend.models import DataSource, InstrumentListing, MarketPrice
    from backend.portfolio_engine.backtest import clear_benchmark_cache
    import backend.portfolio_engine.backtest as bt_mod

    clear_benchmark_cache()
    db = SessionLocal()
    created_price_ids = []
    try:
        # Part A: Verify unsorted candidate ordering (AAA00..AAA24 first, bellwethers after index 25)
        sectors = ["Financials", "Information Technology", "Energy", "Consumer Goods", "Healthcare"]
        synth_cands = [
            {
                "security_id": uuid.uuid4(),
                "listing_id": uuid.uuid4(),
                "symbol": f"AAA{i:02d}",
                "security_name": f"Synthetic Co {i}",
                "isin": f"INE000A{i:05d}",
                "sector_name": sectors[i % len(sectors)],
                "sector_code": f"SEC{i % len(sectors)}",
                "industry_name": "General",
                "latest_price": 100.0 + i,
                "price_date": date.today(),
                "avg_daily_volume": 50000.0,
                "avg_daily_turnover": 5000000.0 + i * 1000.0,
                "liquidity_tier": "TIER_2_BROAD_LIQUID",
            }
            for i in range(25)
        ]
        for idx, sym in enumerate(("RELIANCE", "HDFCBANK", "TCS", "INFY")):
            synth_cands.append(
                {
                    "security_id": uuid.uuid4(),
                    "listing_id": uuid.uuid4(),
                    "symbol": sym,
                    "security_name": sym,
                    "isin": f"INE999B000{idx}0",
                    "sector_name": sectors[idx % len(sectors)],
                    "sector_code": f"BSEC{idx}",
                    "industry_name": "Large Cap",
                    "latest_price": 1000.0 + idx * 250.0,
                    "price_date": date.today(),
                    "avg_daily_volume": 2000000.0,
                    "avg_daily_turnover": 2000000000.0,
                    "liquidity_tier": "TIER_1_ULTRA_LIQUID",
                }
            )

        monkeypatch.setattr(bt_mod.CandidateUniverseSelector, "select_eligible_candidates", lambda self: synth_cands)
        eng = PortfolioBacktestEngine(db)
        res = eng.run_benchmark_comparison(risk_category="moderate", investment_amount=100000.0, use_cache=False)
        eq = res["strategies"]["equal_weight"]
        mkt = res["strategies"]["market_index"]
        assert "RELIANCE 30.0%" in mkt["weighting_summary"]
        assert "HDFCBANK 25.0%" in mkt["weighting_summary"]
        assert "TCS 20.0%" in mkt["weighting_summary"]
        assert "INFY 15.0%" in mkt["weighting_summary"]
        assert mkt["diversification_score"] < eq["diversification_score"]

        # Part B: Verify duplicate date & cross-source isolation in _prefetch_daily_returns_map
        listing = db.query(InstrumentListing).first()
        assert listing is not None
        used_dsids = {
            r[0]
            for r in db.query(MarketPrice.data_source_id)
            .filter(MarketPrice.listing_id == listing.listing_id)
            .distinct()
            .all()
        }
        free_sources = db.query(DataSource).filter(~DataSource.data_source_id.in_(used_dsids)).limit(2).all() if used_dsids else db.query(DataSource).limit(2).all()
        if len(free_sources) >= 2:
            ds_a, ds_b = free_sources[0], free_sources[1]
            start_dt = date.today() - timedelta(days=30)
            for offset in range(15):
                p_dt = start_dt + timedelta(days=offset)
                p1 = MarketPrice(
                    listing_id=listing.listing_id,
                    data_source_id=ds_a.data_source_id,
                    price_date=p_dt,
                    close_price=100.0 + offset,
                    adjusted_close_price=100.0 + offset,
                )
                db.add(p1)
                db.flush()
                created_price_ids.append(p1.market_price_id)
                if offset % 2 == 0:
                    p2 = MarketPrice(
                        listing_id=listing.listing_id,
                        data_source_id=ds_b.data_source_id,
                        price_date=p_dt,
                        close_price=500.0 + offset,
                        adjusted_close_price=500.0 + offset,
                    )
                    db.add(p2)
                    db.flush()
                    created_price_ids.append(p2.market_price_id)

            pref = eng._prefetch_daily_returns_map([listing.listing_id], lookback_days=120)
            s = pref.get(listing.listing_id)
            assert s is not None
            assert s.index.is_unique
            assert s.abs().max() < 0.50  # Zero cross-source 400% jump
    finally:
        clear_benchmark_cache()
        if created_price_ids:
            db.query(MarketPrice).filter(MarketPrice.market_price_id.in_(created_price_ids)).delete(synchronize_session=False)
            db.commit()
        else:
            db.rollback()
        db.close()

