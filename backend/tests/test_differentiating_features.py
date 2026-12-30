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
    """Yields a database session, the first user, and an authenticated TestClient."""
    db = SessionLocal()
    user = db.query(AppUser).first()
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield db, user, TestClient(app)
    finally:
        app.dependency_overrides.clear()
        db.close()


def _get_or_create_test_portfolio(db, user_id):
    """Returns an active portfolio with selected holdings for the user, creating one via the API if missing."""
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
            "risk_category": "moderate",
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
            "risk_category": "moderate",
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
        api_data = api_res.json()
        assert api_data["alerts_count"] >= 1
        assert "market_wide_alerts" in api_data
        assert "feed_statuses" in api_data

        # Unrelated symbol filter must route test article to market_wide_alerts, leaving direct alerts clean
        other_res = client.get("/api/v1/market-data/risk-alerts?symbols=ZZZUNMATCHED99")
        assert other_res.status_code == 200
        other_data = other_res.json()
        assert other_data["alerts_count"] == 0
        assert other_data["market_wide_alerts_count"] >= 1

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


def test_balanced_news_sentiment_and_scandal_separation(db_and_client, monkeypatch):
    """Verify balanced RSS sentiment scoring stores positive/neutral/negative items and isolates unlinked scandals."""
    from types import SimpleNamespace
    from backend.services.news_risk_monitor import (
        _fetch_and_ingest_live_rss_risks,
        score_article_sentiment,
    )

    pos = score_article_sentiment("TCS profit jumps 18% on strong deal wins and record high margin expansion")
    assert pos["sentiment_label"] == "positive"
    assert pos["sentiment_score"] > 0.15
    assert pos["risk_info"] is None

    neu = score_article_sentiment("NSE announces quarterly index review schedule for March 2027")
    assert neu["sentiment_label"] == "neutral"
    assert neu["sentiment_score"] == 0.0
    assert neu["risk_info"] is None

    mild_neg = score_article_sentiment("Auto stocks slip as demand slowdown and margin pressure weigh on sector")
    assert mild_neg["sentiment_label"] == "negative"
    assert -0.50 <= mild_neg["sentiment_score"] < -0.15
    assert mild_neg["risk_info"] is None

    negated = score_article_sentiment("Management reports no loss and no penalty in quarterly update")
    assert negated["sentiment_label"] == "neutral"
    assert negated["sentiment_score"] == 0.0

    risk = score_article_sentiment("SEBI imposes ban over forensic audit fraud in promoter entity")
    assert risk["sentiment_label"] == "negative"
    assert risk["risk_info"] is not None
    assert risk["sentiment_score"] <= -0.85

    db, _, _ = db_and_client
    tag = uuid.uuid4().hex[:8]
    fake_entries = [
        SimpleNamespace(
            title=f"UNITTEST-{tag} Sensex surges to record high on strong profit growth",
            summary="Broad market rallies with resilient earnings.",
            link=f"https://example.test/rss/{tag}-pos",
            published="Mon, 29 Dec 2026 09:00:00 GMT",
        ),
        SimpleNamespace(
            title=f"UNITTEST-{tag} Exchange publishes holiday calendar update for 2027",
            summary="Routine circular issued to trading members.",
            link=f"https://example.test/rss/{tag}-neu",
            published="Mon, 29 Dec 2026 08:55:00 GMT",
        ),
        SimpleNamespace(
            title=f"UNITTEST-{tag} Unrelated Airline XYZ insolvency risk flagged by lessor",
            summary="Court hearing sought over unpaid dues.",
            link=f"https://example.test/rss/{tag}-risk",
            published="Mon, 29 Dec 2026 09:05:00 GMT",
        ),
    ]
    import requests
    import feedparser

    monkeypatch.setattr(
        "backend.services.news_risk_monitor.LIVE_RSS_FEEDS",
        [("UnitTest Feed", f"https://example.test/feed-{tag}.xml")],
    )
    monkeypatch.setattr(requests, "get", lambda *a, **kw: SimpleNamespace(status_code=200, text="<rss/>"))
    monkeypatch.setattr(feedparser, "parse", lambda *a, **kw: SimpleNamespace(entries=fake_entries))

    try:
        ingested, statuses, sample = _fetch_and_ingest_live_rss_risks(db, timeout_sec=1.0)
        assert ingested == 3
        assert statuses[0]["flagged_count"] == 1
        assert len(sample) == 3

        rows = (
            db.query(MarketNewsArticle)
            .filter(MarketNewsArticle.headline.like(f"UNITTEST-{tag}%"))
            .all()
        )
        assert len(rows) == 3
        by_label = {r.sentiment_label: r for r in rows}
        assert set(by_label.keys()) == {"positive", "neutral", "negative"}
        assert by_label["positive"].licensing_notes.startswith("Live RSS Feed (UnitTest Feed)")
        assert by_label["neutral"].licensing_notes.startswith("Live RSS Feed (UnitTest Feed)")
        assert by_label["negative"].licensing_notes.startswith("Live RSS Monitor (UnitTest Feed)")

        # General market tone for an unrelated candidate pool excludes the unlinked scandal row.
        tool_out = news_filings_audit_tool(["TCS", "INFY"], db=db, max_age_days=30, max_articles=2)
        assert not any("insolvency" in h.lower() for h in tool_out.headlines_analyzed)
    finally:
        ids = [
            r.news_article_id
            for r in db.query(MarketNewsArticle).filter(MarketNewsArticle.headline.like(f"UNITTEST-{tag}%")).all()
        ]
        if ids:
            db.query(NewsArticleSecurity).filter(NewsArticleSecurity.news_article_id.in_(ids)).delete(synchronize_session=False)
            db.query(MarketNewsArticle).filter(MarketNewsArticle.news_article_id.in_(ids)).delete(synchronize_session=False)
            db.commit()


def test_hybrid_gemini_batch_news_sentiment_and_fallback():
    """Verify batched Gemini scoring clamps bounds, preserves risk_taxonomy priority, and falls back on errors."""
    import json
    from backend.services.news_risk_monitor import score_articles_hybrid_batch

    items = [
        {"headline": "NBFC stocks down 30% in 3 months; InCred sees 70% upside", "summary": "Analyst note."},
        {"headline": "SEBI imposes ban over forensic audit fraud", "summary": "Regulatory action."},
        {"headline": "Quarterly index review circular issued", "summary": "Routine notice."},
    ]

    def _mock_llm(chunk):
        """Return deterministic sentiment JSON for non-risk test items while asserting risk items are excluded."""
        # Risk item id=1 must never be sent to the LLM.
        assert all(idx != 1 for idx, _, _ in chunk)
        return json.dumps([
            {"id": 0, "score": 0.42},
            {"id": 2, "score": -0.99},  # must clamp to -0.50 floor
        ])

    out = score_articles_hybrid_batch(items, use_llm=True, llm_invoker=_mock_llm)
    assert out[0]["scoring_method"] == "gemini_hybrid"
    assert out[0]["sentiment_score"] == 0.42
    assert out[0]["sentiment_label"] == "positive"
    assert out[1]["scoring_method"] == "risk_taxonomy"
    assert out[1]["sentiment_score"] <= -0.85
    assert out[2]["scoring_method"] == "gemini_hybrid"
    assert out[2]["sentiment_score"] == -0.50
    assert out[2]["sentiment_label"] == "negative"

    # Malformed LLM output / outage falls back smoothly to deterministic Python lexicon.
    def _broken_llm(_chunk):
        """Simulate a Gemini quota error to verify automatic fallback to the Python lexicon."""
        raise RuntimeError("429 quota exceeded")

    fb = score_articles_hybrid_batch(
        [{"headline": "TCS profit jumps on strong order win", "summary": ""}],
        use_llm=True,
        llm_invoker=_broken_llm,
    )
    assert fb[0]["scoring_method"] == "python_lexicon_fallback"
    assert fb[0]["sentiment_label"] == "positive"
    assert fb[0]["sentiment_score"] > 0.15


def test_per_stock_google_news_rss_caching_cap_and_linking(db_and_client, monkeypatch):
    """Verify per-stock Google News RSS fetches with when:30d, enforces max_per_stock cap, caches 6h, and links securities."""
    from types import SimpleNamespace
    import requests
    import feedparser
    from backend.services.news_risk_monitor import (
        _build_stock_google_news_query,
        _is_relevant_stock_article,
        fetch_and_ingest_stock_news_google_rss,
        normalize_headline_dedup_key,
    )

    # Generic English tickers must NOT search bare ticker OR clauses or accept foreign-exchange hits.
    q_global = _build_stock_google_news_query("GLOBAL", "Global Education Ltd.", 30)
    assert 'OR "GLOBAL"' not in q_global
    assert "Global Education" in q_global
    assert _is_relevant_stock_article(
        "Power Corporation of Canada (TSX:POW) Stock Advances on Wealth Management",
        "",
        "WEALTH",
        "Wealth First Portfolio Managers Ltd.",
    ) is False
    assert _is_relevant_stock_article(
        "Global Market Today: Asian equities decline",
        "",
        "GLOBAL",
        "Global Education Ltd.",
    ) is False
    assert _is_relevant_stock_article(
        "HQ GLOBAL EDUCATION INC Market Cap – OTC:HQGE - TradingView",
        "",
        "GLOBAL",
        "Global Education Ltd.",
    ) is False
    assert _is_relevant_stock_article(
        "Virtual Global Education Ltd. Market Cap – NSE:VIRTUALG - TradingView",
        "",
        "GLOBAL",
        "Global Education Ltd.",
    ) is False
    assert _is_relevant_stock_article(
        "Global Education (NSE:GLOBAL): Why Did It Place a Rs 1.10 Crore Order for AI Panels?",
        "",
        "GLOBAL",
        "Global Education Ltd.",
    ) is True
    assert _is_relevant_stock_article(
        "HDFC Bank lawsuit: US court picks Dutch fund - Livemint",
        "",
        "HDFCBANK",
        "HDFC Bank Ltd.",
    ) is True
    assert normalize_headline_dedup_key(
        "HDFC Bank lawsuit: US court picks Dutch fund - Livemint"
    ) == normalize_headline_dedup_key(
        "HDFC Bank lawsuit: US court picks Dutch fund"
    )

    db, _, _ = db_and_client
    tag = uuid.uuid4().hex[:8]
    seen_urls: list[str] = []

    fake_entries = [
        SimpleNamespace(
            title=f"GOOGTEST-{tag} TCS wins record high multi-year cloud contract #{i}",
            summary="Strong deal pipeline and margin expansion.",
            link=f"https://example.test/gnews/{tag}-{i}",
            published="Tue, 29 Dec 2026 10:00:00 GMT",
        )
        for i in range(5)
    ]

    def _fake_get(url, *args, **kwargs):
        """Record requested Google News RSS URLs and return stub RSS XML."""
        seen_urls.append(url)
        return SimpleNamespace(status_code=200, text="<rss/>")

    monkeypatch.setattr(requests, "get", _fake_get)
    monkeypatch.setattr(feedparser, "parse", lambda *a, **kw: SimpleNamespace(entries=fake_entries))

    try:
        r1 = fetch_and_ingest_stock_news_google_rss(
            db,
            ["TCS"],
            lookback_days=30,
            max_per_stock=3,
            cache_ttl_hours=6,
            timeout_sec=1.0,
        )
        assert r1["status"] == "synced"
        assert r1["symbols_queried"] == 1
        assert r1["symbols_cached"] == 0
        assert r1["ingested"] == 3  # capped from 5 -> 3
        assert seen_urls and "when%3A30d" in seen_urls[0]
        assert "TCS" in seen_urls[0]

        # Second call within TTL must hit PostgreSQL cache without making another HTTP request.
        r2 = fetch_and_ingest_stock_news_google_rss(
            db,
            ["TCS"],
            lookback_days=30,
            max_per_stock=3,
            cache_ttl_hours=6,
            timeout_sec=1.0,
        )
        assert r2["symbols_queried"] == 0
        assert r2["symbols_cached"] == 1
        assert len(seen_urls) == 1

        rows = (
            db.query(MarketNewsArticle)
            .filter(MarketNewsArticle.headline.like(f"GOOGTEST-{tag}%"))
            .all()
        )
        assert len(rows) == 3
        assert all(r.licensing_notes.startswith("Google News RSS (Stock Feed) (TCS)") for r in rows)
        links = (
            db.query(NewsArticleSecurity)
            .filter(NewsArticleSecurity.news_article_id.in_([r.news_article_id for r in rows]))
            .all()
        )
        assert len(links) == 3
        assert all(lk.link_method == "entity_match" for lk in links)
    finally:
        ids = [
            r.news_article_id
            for r in db.query(MarketNewsArticle).filter(MarketNewsArticle.headline.like(f"GOOGTEST-{tag}%")).all()
        ]
        if ids:
            db.query(NewsArticleSecurity).filter(NewsArticleSecurity.news_article_id.in_(ids)).delete(synchronize_session=False)
            db.query(MarketNewsArticle).filter(MarketNewsArticle.news_article_id.in_(ids)).delete(synchronize_session=False)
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


def test_fr_d03_dynamic_alternatives_rotation_and_parameter_transparency(db_and_client):
    """FR-D03 Dynamic Rotation: Refreshing rotates strategies & stock cohorts and exposes transparent parameters."""
    db, user, client = db_and_client
    port = _get_or_create_test_portfolio(db, user.user_id)
    port_id = str(port.portfolio_id)

    try:
        # 1. Baseline round 0 preserves canonical core keys while adding transparency fields
        r0 = client.get(f"/api/v1/portfolios/{port_id}/alternatives")
        assert r0.status_code == 200
        d0 = r0.json()
        assert d0["available_strategies_count"] == 9
        keys0 = [a["strategy_key"] for a in d0["alternatives"]]
        assert keys0 == ["defensive", "balanced", "aggressive"]
        assert "portfolio_context" in d0
        for alt in d0["alternatives"]:
            assert alt["what_it_means"]
            assert alt["focus_tag"]
            params = alt["parameters_used"]
            assert "risk_aversion_lambda" in params
            assert "scoring_weights" in params
            assert "selection_rules" in params
            assert "metrics_methodology" in params
            chars = alt["realized_characteristics"]
            assert "weighted_beta" in chars
            assert "weighted_roe_pct" in chars
            assert "weighted_dividend_yield_pct" in chars
            assert "weighted_pe_ratio" in chars
            assert len(alt["holdings"]) >= 1
            h0 = alt["holdings"][0]
            for metric_key in ("beta", "roe_pct", "dividend_yield_pct", "pe_ratio"):
                assert metric_key in h0

        # Collect symbols seen in round 0 top picks to pass cleanly into refresh round 1
        seen_syms = sorted(
            {h["symbol"] for alt in d0["alternatives"] for h in alt["holdings"]}
        )

        # 2. Refresh round 1 with dynamic=true returns non-core strategies
        r1 = client.get(
            f"/api/v1/portfolios/{port_id}/alternatives",
            params={
                "refresh_round": 1,
                "dynamic": "true",
                "exclude_strategies": ",".join(keys0),
                "exclude_symbols": ",".join(seen_syms),
            },
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["refresh_round"] == 1
        keys1 = [a["strategy_key"] for a in d1["alternatives"]]
        assert len(keys1) == 3
        assert len(set(keys1)) == 3
        assert set(keys1).isdisjoint(set(keys0)), f"Expected non-repeating strategies, got {keys1}"

        # 3. Refresh round 2 excluding both round 0 and round 1 returns a third distinct batch
        seen_syms_2 = sorted(
            set(seen_syms) | {h["symbol"] for alt in d1["alternatives"] for h in alt["holdings"]}
        )
        r2 = client.get(
            f"/api/v1/portfolios/{port_id}/alternatives",
            params={
                "refresh_round": 2,
                "dynamic": "true",
                "exclude_strategies": ",".join(keys0 + keys1),
                "exclude_symbols": ",".join(seen_syms_2),
            },
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["refresh_round"] == 2
        keys2 = [a["strategy_key"] for a in d2["alternatives"]]
        assert len(keys2) == 3
        assert len(set(keys2)) == 3
        assert set(keys2).isdisjoint(set(keys0 + keys1)), f"Expected 3rd unique batch, got {keys2}"

        # 4. Adopting a dynamic non-core strategy reproduces the exact holdings in immutable vN+1
        chosen = d1["alternatives"][0]
        base_ver = d1["base_version_number"]
        adopt_resp = client.post(
            f"/api/v1/portfolios/{port_id}/adopt-alternative",
            json={
                "strategy_key": chosen["strategy_key"],
                "refresh_round": chosen["parameters_used"]["refresh_round"],
                "exclude_symbols": chosen["parameters_used"]["effective_exclude_symbols"],
            },
        )
        assert adopt_resp.status_code == 200
        adopted = adopt_resp.json()
        assert adopted["version_number"] == base_ver + 1
        assert adopted["risk_category"] == chosen["risk_category"]

        # Verify persisted version matches expected symbols from the dynamic card
        ver_resp = client.get(f"/api/v1/portfolios/{port_id}/versions/{adopted['portfolio_version_id']}")
        assert ver_resp.status_code == 200
        persisted_syms = {h["symbol"] for h in ver_resp.json()["holdings"]}
        expected_syms = {h["symbol"] for h in chosen["holdings"]}
        assert persisted_syms == expected_syms
    finally:
        client.delete(f"/api/v1/portfolios/{port_id}")
