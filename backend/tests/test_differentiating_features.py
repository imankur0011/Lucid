"""
Comprehensive End-to-End Integration Tests for Remaining Differentiating Features
and Quantitative Upgrades:
- FR-D02: Regime-Aware Context & Historical Crisis Replay
- FR-D03: Alternative Portfolio Scenarios (Defensive / Balanced / Aggressive) + 1-Click Adoption
- FR-D05: Data Freshness & Market Session Metadata
- FR-D07: Narrated Change Log across portfolio versions
- FR-D08: Dynamic News Risk & Corporate Scandal Radar (+ Agent & Notification hooks)
- Empirical Historical DB Backtesting Engine
"""

import uuid
from datetime import datetime, timezone
from fastapi.testclient import TestClient
import pytest

from backend.main import app
from backend.database import SessionLocal
from backend.auth.dependencies import get_current_user
from backend.models import (
    AppUser,
    DataSource,
    InstrumentListing,
    InvestorPortfolio,
    MarketNewsArticle,
    NewsArticleSecurity,
    Notification,
    PortfolioVersion,
)
from backend.agent.tools import news_filings_audit_tool
from backend.portfolio_engine.backtest import PortfolioBacktestEngine
from backend.services.news_risk_monitor import classify_article_risk, scan_corporate_news_risks


@pytest.fixture
def db_and_client():
    db = SessionLocal()
    user = db.query(AppUser).first()
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield db, user, TestClient(app)
    finally:
        app.dependency_overrides.clear()
        db.close()


def _get_or_create_test_portfolio(db, user_id):
    ports = (
        db.query(InvestorPortfolio)
        .filter(InvestorPortfolio.user_id == user_id, InvestorPortfolio.portfolio_status == "active")
        .all()
    )
    for port in ports:
        if port.versions:
            latest_ver = sorted(port.versions, key=lambda v: v.version_number)[-1]
            if any(d.decision_status == "selected" and d.listing is not None for d in latest_ver.decisions):
                return port

    # Generate via API if DB doesn't have an active portfolio for user yet
    client = TestClient(app)
    resp = client.post(
        "/api/v1/portfolio-generation-requests",
        json={
            "portfolio_name": "Differentiator Audit Portfolio",
            "investment_amount": 250000.0,
            "currency_code": "INR",
            "investment_horizon_months": 60,
            "preferences": {"max_single_stock_weight_pct": 25.0, "max_sector_weight_pct": 40.0},
            "user_prompt": "Build balanced equity core.",
        },
    )
    assert resp.status_code in (200, 201), resp.text
    db.expire_all()
    pid = uuid.UUID(resp.json()["portfolio_id"])
    return db.query(InvestorPortfolio).filter(InvestorPortfolio.portfolio_id == pid).first()


def test_fr_d05_data_freshness_metadata(db_and_client):
    """FR-D05: Market health, monitoring, and Stock-Why endpoints include authoritative freshness metadata."""
    db, user, client = db_and_client
    port = _get_or_create_test_portfolio(db, user.user_id)
    latest_ver = sorted(port.versions, key=lambda v: v.version_number)[-1]

    health_resp = client.get("/api/v1/market-data/health")
    assert health_resp.status_code == 200
    hdata = health_resp.json()
    assert "data_freshness" in hdata
    df = hdata["data_freshness"]
    assert df["badge_label"]
    assert df["market_regime"] in ("BULL", "NORMAL", "CALM", "MODERATE", "VOLATILE", "EXTREME")
    assert df["market_session_status"] in ("OPEN", "CLOSED")

    mon_resp = client.get(f"/api/v1/portfolios/{port.portfolio_id}/monitoring")
    assert mon_resp.status_code == 200
    assert "data_freshness" in mon_resp.json()

    # Check Stock-Why data_freshness
    if latest_ver.decisions:
        first_dec = next((d for d in latest_ver.decisions if d.decision_status == "selected" and d.listing), None)
        if first_dec:
            why_resp = client.get(
                f"/api/v1/portfolios/{port.portfolio_id}/versions/{latest_ver.portfolio_version_id}/stocks/{first_dec.listing.symbol}/why"
            )
            assert why_resp.status_code == 200
            assert "data_freshness" in why_resp.json()


def test_fr_d02_regime_context_and_crisis_replay(db_and_client):
    """FR-D02: Regime context & portfolio crisis replay evaluate canonical Indian stress episodes."""
    db, user, client = db_and_client
    port = _get_or_create_test_portfolio(db, user.user_id)

    ctx_resp = client.get("/api/v1/market-data/regime-context")
    assert ctx_resp.status_code == 200
    ctx = ctx_resp.json()
    assert "current_regime" in ctx
    assert ctx["strategic_posture"]
    episodes = {ep["episode_id"] for ep in ctx["relevant_historical_analogues"]}
    assert {"2008_GFC", "2020_COVID_CRASH", "2022_RBI_RATE_CYCLE"}.issubset(episodes)

    replay_resp = client.get(f"/api/v1/portfolios/{port.portfolio_id}/crisis-replay")
    assert replay_resp.status_code == 200
    replay = replay_resp.json()
    assert replay["portfolio_weighted_beta"] > 0
    assert len(replay["episode_replays"]) >= 5
    for ep in replay["episode_replays"]:
        assert ep["portfolio_estimated_drawdown_pct"] < 0
        assert ep["estimated_stressed_value"] < replay["investment_amount"]


def test_fr_d03_and_d07_alternatives_adoption_and_narrated_changelog(db_and_client):
    """FR-D03 + FR-D07: Generates 3 alternatives, adopts one cleanly as vN+1, and verifies narrated change log."""
    db, user, client = db_and_client

    # Create a dedicated isolated portfolio for version adoption testing so demo data remains clean
    gen_resp = client.post(
        "/api/v1/portfolio-generation-requests",
        json={
            "portfolio_name": "Temp Alternatives Audit Portfolio",
            "investment_amount": 250000.0,
            "currency_code": "INR",
            "investment_horizon_months": 60,
            "preferences": {
                "excluded_sectors": [],
                "excluded_instruments": [],
                "max_single_stock_weight_pct": 25.0,
                "max_sector_weight_pct": 40.0,
                "target_stock_count": 6,
            },
            "user_prompt": "Construct a balanced wealth creation portfolio for version adoption testing.",
        },
    )
    assert gen_resp.status_code in (200, 201), gen_resp.text
    created = gen_resp.json()
    port_id = created["portfolio_id"]
    prev_ver_id = created["portfolio_version_id"]
    prev_ver_num = int(created["version_number"])

    try:
        # 1. Fetch Defensive / Balanced / Aggressive alternatives
        alt_resp = client.get(f"/api/v1/portfolios/{port_id}/alternatives")
        assert alt_resp.status_code == 200, alt_resp.text
        alt_data = alt_resp.json()
        keys = [a["strategy_key"] for a in alt_data["alternatives"]]
        assert keys == ["defensive", "balanced", "aggressive"]

        for variant in alt_data["alternatives"]:
            assert variant["holdings_count"] >= 3
            assert variant["unallocated_cash"] >= 0
            for h in variant["holdings"]:
                assert isinstance(h["shares_quantity"], int)
                assert h["target_weight_pct"] <= 25.01

        # 2. Adopt 'defensive' alternative -> creates immutable vN+1
        adopt_resp = client.post(
            f"/api/v1/portfolios/{port_id}/adopt-alternative",
            json={"strategy_key": "defensive"},
        )
        assert adopt_resp.status_code == 200, adopt_resp.text
        new_ver = adopt_resp.json()
        assert new_ver["version_number"] == prev_ver_num + 1
        assert new_ver["risk_category"] == "conservative"

        # 3. Verify /compare emits Narrated Change Log (FR-D07)
        cmp_resp = client.post(
            f"/api/v1/portfolios/{port_id}/compare",
            json={
                "version_a_id": str(prev_ver_id),
                "version_b_id": str(new_ver["portfolio_version_id"]),
            },
        )
        assert cmp_resp.status_code == 200, cmp_resp.text
        cmp_data = cmp_resp.json()
        assert "change_log" in cmp_data
        cl = cmp_data["change_log"]
        assert f"v{prev_ver_num} -> v{new_ver['version_number']}" in cl["headline"]
        assert len(cl["summary_text"]) > 20

        # 4. Verify GET /change-log endpoint
        cl_resp = client.get(f"/api/v1/portfolios/{port_id}/change-log")
        assert cl_resp.status_code == 200
        cl_hist = cl_resp.json()
        assert cl_hist["versions_count"] == 2
        assert len(cl_hist["entries"]) == 2
    finally:
        client.delete(f"/api/v1/portfolios/{port_id}")


def test_fr_d08_news_risk_monitor_and_agent_exclusion_flags(db_and_client):
    """FR-D08: Corporate scandal / SEBI risk monitor flags toxic news, triggers alert, and informs agent tool."""
    db, user, client = db_and_client

    # 1. Unit classification verification
    crit = classify_article_risk(
        "SEBI imposes ban and penalty over forensic audit fraud in promoter entity",
        "Whistleblower uncovered misstatement.",
    )
    assert crit is not None
    assert crit["severity"] == "CRITICAL"
    assert crit["risk_category"] in ("SEBI_ENFORCEMENT", "FINANCIAL_FRAUD")
    assert crit["auto_exclude_recommended"] is True

    # 2. Insert synthetic governance alert tied to a real held listing, verify detection + cleanup
    port = _get_or_create_test_portfolio(db, user.user_id)
    latest_ver = sorted(port.versions, key=lambda v: v.version_number)[-1]
    held_dec = next((d for d in latest_ver.decisions if d.decision_status == "selected" and d.listing), None)
    assert held_dec is not None
    held_sym = held_dec.listing.symbol
    ds = db.query(DataSource).first()

    test_article_id = uuid.uuid4()
    art = MarketNewsArticle(
        news_article_id=test_article_id,
        data_source_id=ds.data_source_id,
        provider_article_id=f"test-scandal-{test_article_id}",
        headline=f"URGENT AUDIT TEST: Forensic audit and SEBI show cause notice hits {held_sym}",
        summary="Test governance anomaly detection for corporate risk scanner.",
        published_at=datetime.now(timezone.utc),
        sentiment_score=-0.85,
        sentiment_label="negative",
    )
    db.add(art)
    db.flush()
    db.add(NewsArticleSecurity(news_article_id=test_article_id, security_id=held_dec.security_id, relevance_score=0.99))
    db.commit()

    try:
        scan_res = scan_corporate_news_risks(db, symbols=[held_sym], scan_live_rss=False, notify_user_id=user.user_id)
        assert scan_res["alerts_count"] >= 1
        assert held_sym in scan_res["flagged_symbols"]

        # API route check
        api_res = client.get(f"/api/v1/market-data/risk-alerts?symbols={held_sym}")
        assert api_res.status_code == 200
        assert api_res.json()["alerts_count"] >= 1

        # Verify news_filings_audit_tool surfaces governance_flags
        tool_out = news_filings_audit_tool([held_sym], db=db)
        assert len(tool_out.governance_flags) >= 1
        assert tool_out.governance_flags[0]["auto_exclude_recommended"] is True
    finally:
        # Clean up test scandal article and generated test alert
        db.query(Notification).filter(
            Notification.user_id == user.user_id,
            Notification.notification_type == "corporate_risk_alert",
        ).delete()
        db.query(NewsArticleSecurity).filter(NewsArticleSecurity.news_article_id == test_article_id).delete()
        db.query(MarketNewsArticle).filter(MarketNewsArticle.news_article_id == test_article_id).delete()
        db.commit()


def test_empirical_historical_backtesting_engine(db_and_client):
    """Empirical Backtest Upgrade: Verifies real PostgreSQL MarketPrice daily return backtest & equity curve."""
    db, _, client = db_and_client
    engine = PortfolioBacktestEngine(db)
    res = engine.run_benchmark_comparison(risk_category="moderate", investment_amount=250000.0)

    opt = res["strategies"]["optimized"]
    assert opt["backtest_mode"] == "EMPIRICAL_DB_HISTORY"
    assert opt["trading_days_evaluated"] >= 10
    assert len(opt["equity_curve"]) >= 5
    assert res["strategies"]["equal_weight"]["backtest_mode"] == "EMPIRICAL_DB_HISTORY"

    api_resp = client.get("/api/v1/portfolios/benchmark-evaluation?risk_category=growth&amount=250000")
    assert api_resp.status_code == 200
    assert api_resp.json()["strategies"]["optimized"]["backtest_mode"] == "EMPIRICAL_DB_HISTORY"
