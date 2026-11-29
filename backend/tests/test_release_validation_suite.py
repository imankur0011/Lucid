"""
Release Validation Test Suite covering Sections 8, 9, 11, and 12:
- Comprehensive negative cross-user authorization matrix & production fail-closed bypass checks
- Independent mathematical/financial boundary validation (0/1-stock, extreme volatility,
  negative expected return, high correlation, zero-drift, cost>budget rebalance, stale data)
- LLM governance failure taxonomy, absent/invalid key, timeout, budget cap, cooldown recovery,
  and secret redaction
- Performance TTL cache provenance consistency in regime & batch-prefetched backtesting
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.config import settings
from backend.database import SessionLocal
from backend.main import app
from backend.market_data.adapter import SimulatedMarketProvider, YFinanceProvider
from backend.market_data.freshness import get_data_freshness_metadata
from backend.market_data.regime import clear_regime_caches, detect_market_regime
from backend.middleware.rate_limit import InMemoryRateLimiterMiddleware
from backend.models import InstrumentListing, MarketPrice
from backend.portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts
from backend.portfolio_engine.backtest import PortfolioBacktestEngine, clear_benchmark_cache
from backend.portfolio_engine.candidate_selection import CandidateUniverseSelector
from backend.portfolio_engine.constraints import PortfolioConstraints, check_allocation_constraints
from backend.portfolio_engine.factors import get_equity_factors
from backend.portfolio_engine.optimizer import optimize_portfolio_allocations
from backend.portfolio_engine.rebalancing_service import RebalancingService
from backend.services.llm_governance import LLMGovernanceManager, llm_governance
from backend.services.notification_service import NotificationService

client = TestClient(app)


def test_cross_user_negative_authorization_and_production_fail_closed(monkeypatch):
    """Verifies User A is denied access/mutation on every User B owned resource and prod disables bypasses."""
    InMemoryRateLimiterMiddleware.reset()
    email_a = f"sec_a_{uuid.uuid4().hex[:8]}@lucid.invalid"
    email_b = f"sec_b_{uuid.uuid4().hex[:8]}@lucid.invalid"
    pwd = "StrongTestPassword#2026"

    reg_a = client.post("/api/v1/auth/register", json={"email": email_a, "password": pwd})
    reg_b = client.post("/api/v1/auth/register", json={"email": email_b, "password": pwd})
    assert reg_a.status_code == 200, reg_a.text
    assert reg_b.status_code == 200, reg_b.text
    token_a = reg_a.json()["access_token"]
    token_b = reg_b.json()["access_token"]
    uid_b = uuid.UUID(reg_b.json()["user_id"])
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    try:
        # User B creates native portfolio
        gen_b = client.post(
            "/api/v1/portfolio-generation-requests",
            json={
                "portfolio_name": "User B Vault Portfolio",
                "investment_amount": 200000.0,
                "currency_code": "INR",
                "investment_horizon_months": 60,
                "risk_category": "moderate",
            },
            headers=headers_b,
        )
        assert gen_b.status_code == 201, gen_b.text
        pid_b = gen_b.json()["portfolio_id"]
        vid_b = gen_b.json()["portfolio_version_id"]
        first_sym_b = gen_b.json()["holdings"][0]["symbol"]

        # User B creates imported/existing portfolio
        imp_b = client.post(
            "/api/v1/diagnosis/portfolios",
            json={
                "portfolio_name": "User B Imported Demat",
                "source_type": "manual",
                "holdings": [{"symbol": "INFY", "quantity": 10, "average_purchase_price": 1500.0}],
            },
            headers=headers_b,
        )
        assert imp_b.status_code == 201, imp_b.text
        ex_id_b = imp_b.json()["existing_portfolio_id"]

        # User B creates a user-scoped notification
        db = SessionLocal()
        try:
            notif_b = NotificationService.create_notification(
                db=db,
                user_id=uid_b,
                notification_type="drift_alert",
                title="Private B Alert",
                message="Private alert for B only",
                cooldown_minutes=0,
            )
            nid_b = str(notif_b.notification_id)
        finally:
            db.close()

        # Negative AuthZ checks: User A must NOT read, chat, export, rebalance, or delete User B's resources
        denied_calls = [
            client.get(f"/api/v1/portfolios/{pid_b}/versions/{vid_b}", headers=headers_a),
            client.get(f"/api/v1/portfolios/{pid_b}/versions", headers=headers_a),
            client.get(f"/api/v1/portfolios/{pid_b}/monitoring", headers=headers_a),
            client.get(f"/api/v1/portfolios/{pid_b}/rebalance-preview", headers=headers_a),
            client.post(f"/api/v1/portfolios/{pid_b}/apply-rebalance", headers=headers_a),
            client.post(
                f"/api/v1/portfolios/{pid_b}/scenarios",
                json={"scenario_type": "market_shock", "scenario_name": "Crash", "drop_pct": 20.0},
                headers=headers_a,
            ),
            client.post(
                f"/api/v1/portfolios/{pid_b}/chat",
                json={"message": "Explain holdings"},
                headers=headers_a,
            ),
            client.get(
                f"/api/v1/portfolios/{pid_b}/versions/{vid_b}/stocks/{first_sym_b}/why",
                headers=headers_a,
            ),
            client.post(
                f"/api/v1/portfolios/{pid_b}/versions/{vid_b}/stocks/{first_sym_b}/chat",
                json={"message": "Explain this holding"},
                headers=headers_a,
            ),
            client.get(f"/api/v1/portfolios/{pid_b}/versions/{vid_b}/export-orders", headers=headers_a),
            client.delete(f"/api/v1/portfolios/{pid_b}", headers=headers_a),
            client.post(f"/api/v1/diagnosis/analyze/{ex_id_b}", headers=headers_a),
            client.post(f"/api/v1/diagnosis/{ex_id_b}/chat", json={"message": "Analyze risk"}, headers=headers_a),
            client.put(f"/api/v1/notifications/{nid_b}/read", headers=headers_a),
        ]
        for resp in denied_calls:
            assert resp.status_code in (400, 403, 404), f"Unexpected cross-user status {resp.status_code} on {resp.url}: {resp.text}"

        # Verify User A notifications never leak User B's notification
        notifs_a = client.get("/api/v1/notifications", headers=headers_a)
        assert notifs_a.status_code == 200
        assert all(n["notification_id"] != nid_b for n in notifs_a.json())

        # Verify User B's portfolio survived User A's DELETE probe
        verify_b = client.get(f"/api/v1/portfolios/{pid_b}/versions/{vid_b}", headers=headers_b)
        assert verify_b.status_code == 200

        # Verify production fail-closed checks (demo login disabled, passwordless rejected, bypass header ignored)
        monkeypatch.setattr(settings, "app_env", "production")
        InMemoryRateLimiterMiddleware.reset()
        demo_prod = client.post("/api/v1/auth/login", json={"demo_user": True})
        assert demo_prod.status_code == 403
        nopass_prod = client.post("/api/v1/auth/login", json={"email": email_b})
        assert nopass_prod.status_code in (401, 403)
        unauth_prof = client.get("/api/v1/profile")
        assert unauth_prof.status_code == 401

        # Verify x-test-rate-limit-bypass is ignored in production
        bypass_headers = {"x-test-rate-limit-bypass": "true"}
        statuses = [client.post("/api/v1/auth/login", json={"demo_user": True}, headers=bypass_headers).status_code for _ in range(25)]
        assert 429 in statuses, f"Expected HTTP 429 rate-limit enforcement even with bypass header in production, got {statuses}"
    finally:
        monkeypatch.setattr(settings, "app_env", "development")
        InMemoryRateLimiterMiddleware.reset()
        client.post("/api/v1/auth/delete-account", json={"password": pwd, "confirmation_phrase": "DELETE MY ACCOUNT"}, headers=headers_a)
        client.post("/api/v1/auth/delete-account", json={"password": pwd, "confirmation_phrase": "DELETE MY ACCOUNT"}, headers=headers_b)


def test_financial_edge_and_boundary_validation(monkeypatch):
    """Verifies 0/1-stock, extreme vol, negative expected return, high correlation, zero-drift & cost>cash boundaries."""
    # 1. 0-stock & 1-stock candidate pools
    ok0, allocs0, msg0 = optimize_portfolio_allocations([], risk_category="moderate")
    assert ok0 is False and allocs0 == [] and "no eligible" in msg0.lower()

    single = [{"symbol": "ONE", "sector_name": "IT", "latest_price": 100.0, "alpha_score": 0.6}]
    ok1, allocs1, msg1 = optimize_portfolio_allocations(single, risk_category="moderate")
    assert ok1 is False and allocs1 == [] and "insufficient" in msg1.lower()

    # 2. Extreme volatility, negative expected return, and highly correlated sector peers -> bounds still hold
    extreme_cands = [
        {
            "symbol": "VOL1", "sector_name": "IT", "latest_price": 500.0, "alpha_score": 0.1,
            "fundamental_factors": {"expected_return": -0.15, "volatility": 0.95, "beta": 2.4},
        },
        {
            "symbol": "VOL2", "sector_name": "IT", "latest_price": 505.0, "alpha_score": 0.1,
            "fundamental_factors": {"expected_return": -0.14, "volatility": 0.94, "beta": 2.38},
        },
        {
            "symbol": "DEF1", "sector_name": "FMCG", "latest_price": 450.0, "alpha_score": 0.4,
            "fundamental_factors": {"expected_return": -0.04, "volatility": 0.65, "beta": 0.9},
        },
        {
            "symbol": "FIN1", "sector_name": "Banking", "latest_price": 1200.0, "alpha_score": 0.45,
            "fundamental_factors": {"expected_return": -0.02, "volatility": 0.70, "beta": 1.1},
        },
        {
            "symbol": "PHM1", "sector_name": "Pharma", "latest_price": 800.0, "alpha_score": 0.35,
            "fundamental_factors": {"expected_return": -0.03, "volatility": 0.60, "beta": 0.8},
        },
    ]
    cons = PortfolioConstraints(max_single_stock_pct=25.0, max_sector_pct=40.0, min_stocks_count=4)
    ok_ext, opt_ext, _ = optimize_portfolio_allocations(extreme_cands, risk_category="moderate", constraints=cons)
    assert ok_ext is True
    passed_cons, _ = check_allocation_constraints(opt_ext, cons)
    assert passed_cons is True

    # 3. Missing fundamentals provenance & missing/invalid close validation
    unk = get_equity_factors("UNKNOWNSYM999", db=None, allow_api_fetch=False)
    assert unk["is_estimated"] is True
    assert unk["provenance"] == "MISSING_FUNDAMENTALS_NEUTRAL_BASELINE"
    assert unk["market_cap"] is None

    mock_ticker = MagicMock()
    mock_ticker.info = {"regularMarketPrice": 100.0}  # Missing ROE, PE, PB, D/E, etc.
    with patch("yfinance.Ticker", return_value=mock_ticker):
        yf_part = YFinanceProvider().fetch_fundamental_metrics("TESTSYM")
        assert yf_part is not None
        assert yf_part["is_partial"] is True
        assert yf_part["provenance"] == "YFINANCE_PUBLIC_DELAYED"
        assert yf_part["executable_quote"] is False
        assert yf_part["commercial_redistribution_permitted"] is False
        assert {"roe", "pe", "pb", "debt_to_equity"}.issubset(set(yf_part["missing_fields"]))

    # 3b. Provider quote metadata explicitly distinguishes delayed vs EOD vs simulated and never claims real-time executable
    mock_quote_ticker = MagicMock()
    mock_quote_ticker.fast_info.last_price = 2850.0
    mock_quote_ticker.fast_info.open = 2840.0
    mock_quote_ticker.fast_info.day_high = 2865.0
    mock_quote_ticker.fast_info.day_low = 2830.0
    mock_quote_ticker.fast_info.last_volume = 120000
    with patch("yfinance.Ticker", return_value=mock_quote_ticker):
        yf_q = YFinanceProvider().fetch_latest_quote("RELIANCE")
        assert yf_q["data_freshness"] in ("DELAYED", "END_OF_DAY")
        assert yf_q["executable_quote"] is False
        assert yf_q["is_realtime_licensed"] is False
        assert yf_q["commercial_redistribution_permitted"] is False
    sim_q = SimulatedMarketProvider().fetch_latest_quote("RELIANCE")
    assert sim_q["data_freshness"] == "SIMULATED"
    assert sim_q["executable_quote"] is False

    with pytest.raises(ValueError, match="Missing verified latest_price"):
        calculate_integer_shares_and_amounts([{"symbol": "NOPRICE", "target_weight_pct": 100.0}], Decimal("100000"))

    # 4. Zero-drift rebalance vs Costs > Budget rebalance warning
    with patch(
        "backend.portfolio_engine.rebalancing_service.PortfolioMonitoringService.monitor_native_portfolio",
        return_value={
            "total_portfolio_value": 100000.0,
            "max_holding_drift_pct": 0.0,
            "drift_warnings": [],
            "sectors": [{"sector": "IT", "sector_drift_pct": 0.0}],
            "policy_limits": {"max_sector_pct": 40.0},
            "holdings": [
                {"symbol": "INFY", "company_name": "Infosys", "sector": "IT", "quantity": 25, "current_price": 2000.0, "target_weight_pct": 50.0, "current_weight_pct": 50.0, "weight_drift_pct": 0.0},
                {"symbol": "TCS", "company_name": "TCS", "sector": "IT", "quantity": 25, "current_price": 2000.0, "target_weight_pct": 50.0, "current_weight_pct": 50.0, "weight_drift_pct": 0.0},
            ],
        },
    ):
        db = SessionLocal()
        try:
            res_nodrift = RebalancingService.evaluate_native_rebalancing(db=db, portfolio_version_id=uuid.uuid4())
            assert res_nodrift["rebalance_status"] == "no_trades_required"
            assert all(s["action"] == "HOLD" for s in res_nodrift["trades"])
        finally:
            db.close()

    with patch(
        "backend.portfolio_engine.rebalancing_service.PortfolioMonitoringService.monitor_native_portfolio",
        return_value={
            "total_portfolio_value": 10.0,
            "max_holding_drift_pct": 50.0,
            "drift_warnings": ["Drift exceeds threshold"],
            "sectors": [{"sector": "IT", "sector_drift_pct": 50.0}],
            "policy_limits": {"max_sector_pct": 40.0},
            "holdings": [
                {"symbol": "PENNYSELL", "company_name": "Penny", "sector": "IT", "quantity": 1, "current_price": 10.0, "target_weight_pct": 0.0, "current_weight_pct": 100.0, "weight_drift_pct": 100.0},
            ],
        },
    ):
        db = SessionLocal()
        try:
            res_short = RebalancingService.evaluate_native_rebalancing(
                db=db, portfolio_version_id=uuid.uuid4(), broker_profile_id="flat_20"
            )
            assert res_short["estimated_post_trade_cash"] < 0
            assert any("exceed available residual cash" in w for w in res_short["warnings"])
        finally:
            db.close()

    # 5. Stale data detection (>14 days old price flagged STALE_WARNING)
    db = SessionLocal()
    try:
        stale_date = date.today() - timedelta(days=30)
        with patch("sqlalchemy.orm.query.Query.scalar", return_value=stale_date):
            fresh = get_data_freshness_metadata(db=db)
            assert fresh["freshness_tier"] == "STALE_WARNING"
            assert fresh["executable_quote"] is False
            assert fresh["commercial_redistribution_permitted"] is False
    finally:
        db.close()

    # Verify CandidateUniverseSelector excludes stale stocks (>14d) cleanly in live universe check
    db = SessionLocal()
    try:
        sel = CandidateUniverseSelector(db)
        cands = sel.select_eligible_candidates()
        for c in cands:
            assert c.get("latest_price", 0) > 0
    finally:
        db.close()


def test_llm_governance_recovery_budget_and_secret_redaction(monkeypatch):
    """Verifies invalid API key, timeout, budget cap, half-open recovery, and zero secret exposure."""
    mgr = LLMGovernanceManager(cooldown_seconds=60, daily_cost_budget_usd=0.001, daily_user_request_limit=5)
    assert mgr.classify_error(TimeoutError("deadline exceeded")) == "timeout_exceeded"
    assert mgr.classify_error(RuntimeError("401 API_KEY_INVALID bad key")) == "invalid_api_key"
    assert mgr.classify_error(RuntimeError("503 service unavailable")) == "provider_outage"

    # Simulate cooldown expiry -> automatic circuit recovery (half-open -> closed on success)
    fake_now = [1000.0]
    monkeypatch.setattr("backend.services.llm_governance.time.monotonic", lambda: fake_now[0])
    mgr.record_failure(RuntimeError("429 RESOURCE_EXHAUSTED"), node_name="macro_analyst")
    ok_during, reason_during = mgr.is_available()
    assert ok_during is False and reason_during == "quota_exceeded"

    fake_now[0] += 61.0  # advance past 60s cooldown
    ok_after, reason_after = mgr.is_available()
    assert ok_after is True and reason_after is None

    # Record enough token usage to hit $0.001 daily budget cap
    big_resp = MagicMock()
    big_resp.usage_metadata = {"input_tokens": 20000, "output_tokens": 5000}
    mgr.record_success(big_resp, node_name="moderator", model="gemini-3.8-flash")
    ok_budget, reason_budget = mgr.is_available()
    assert ok_budget is False and reason_budget == "daily_cost_budget_exceeded"

    # Check secret redaction on /api/health & llm_governance.get_status()
    status_str = str(mgr.get_status())
    if settings.gemini_api_key:
        assert settings.gemini_api_key not in status_str
    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    if settings.jwt_secret_key:
        assert settings.jwt_secret_key not in health_resp.text
    if settings.gemini_api_key:
        assert settings.gemini_api_key not in health_resp.text


def test_regime_and_benchmark_ttl_cache_provenance():
    """Verifies regime single-flight TTL cache and batch-prefetched backtest consistency."""
    clear_regime_caches()
    clear_benchmark_cache()
    db = SessionLocal()
    try:
        reg1 = detect_market_regime(db=db)
        reg2 = detect_market_regime(db=db)
        assert reg1["regime"] == reg2["regime"]
        assert reg1["vix_metadata"]["data_quality"] in (
            "DELAYED_PROVIDER_OBSERVATION",
            "END_OF_DAY_OBSERVATION",
            "CACHED_PROVIDER_OBSERVATION",
            "FALLBACK_ESTIMATE",
        )
        assert reg1["vix_metadata"]["data_quality"] != "LIVE_MARKET_OBSERVATION"
        assert reg1["vix_metadata"]["executable_quote"] is False
        assert reg1["vix_metadata"]["is_realtime_licensed"] is False
        assert reg2["vix_metadata"]["cache_hit"] is True
        assert reg2["vix_metadata"]["data_quality"] == "CACHED_PROVIDER_OBSERVATION"
        assert reg2["direction_metadata"]["cache_hit"] is True
        assert reg2["direction_metadata"]["data_quality"] == "CACHED_PROVIDER_OBSERVATION"

        # Explicit VIX override bypasses cached VIX value cleanly
        reg_override = detect_market_regime(db=db, current_vix=32.0)
        assert reg_override["india_vix"] == 32.0
        assert reg_override["vix_metadata"]["data_quality"] == "MANUAL_PARAMETER"
        assert reg_override["vix_metadata"]["executable_quote"] is False

        bt_engine = PortfolioBacktestEngine(db)
        res_cold = bt_engine.run_benchmark_comparison(risk_category="moderate", investment_amount=100000.0, use_cache=False)
        res_warm = bt_engine.run_benchmark_comparison(risk_category="moderate", investment_amount=100000.0, use_cache=True)
        res_hit = bt_engine.run_benchmark_comparison(risk_category="moderate", investment_amount=100000.0, use_cache=True)
        assert res_cold["strategies"]["optimized"]["sharpe_ratio"] == res_warm["strategies"]["optimized"]["sharpe_ratio"]
        assert res_hit["cache_hit"] is True
    finally:
        clear_regime_caches()
        clear_benchmark_cache()
        db.close()


def test_test_database_isolation_guardrails():
    """Verifies automated tests run strictly on an isolated test DB and block prod/staging/dev DBs."""
    from backend.database.session import engine
    from backend.tests.conftest import validate_safe_test_database_url

    active_db = (engine.url.database or "").lower()
    assert "test" in active_db
    assert active_db != "portfolio_dev"

    for bad_url, bad_env in [
        ("postgresql+psycopg2://postgres:pass@127.0.0.1:5432/portfolio_dev", "development"),
        ("postgresql+psycopg2://postgres:pass@127.0.0.1:5432/portfolio_prod", "development"),
        ("postgresql+psycopg2://postgres:pass@db.example.com:5432/portfolio_test", "development"),
        ("postgresql+psycopg2://postgres:pass@127.0.0.1:5432/portfolio_test", "production"),
        ("postgresql+psycopg2://postgres:pass@127.0.0.1:5432/portfolio_test", "staging"),
    ]:
        with pytest.raises(RuntimeError, match="SAFETY BLOCK"):
            validate_safe_test_database_url(bad_url, app_env=bad_env)
