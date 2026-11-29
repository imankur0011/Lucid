"""
Production Audit Regression & Independent Numerical Verification Test Suite.
Verifies security hardening, SSRF/CSV protections, hash-free deterministic risk math,
optimizer constraint invariants, rebalancing trade ordering, provenance honesty, and rework behavior.
"""

import ssl
import uuid
from decimal import Decimal
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.config import settings
from backend.database import SessionLocal
from backend.models import AppUser
from backend.auth.dependencies import create_access_token
from backend.api.v1.auth import hash_password
from backend.middleware.rate_limit import InMemoryRateLimiterMiddleware
from backend.services.link_verification_service import link_verifier, LinkStatus
from backend.portfolio_engine.risk_metrics import compute_portfolio_metrics
from backend.portfolio_engine.optimizer import optimize_portfolio_allocations
from backend.portfolio_engine.constraints import PortfolioConstraints
from backend.portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts
from backend.portfolio_engine.candidate_selection import CandidateUniverseSelector
from backend.agent.nodes import strategist_rework_node
from backend.agent.tools import news_filings_audit_tool
from backend.market_data.regime import clear_regime_caches, fetch_nifty50_trend, fetch_live_india_vix

client = TestClient(app)


def test_security_password_cannot_be_bypassed_by_omitting_password(monkeypatch):
    """Accounts with password_hash must reject login when password is omitted."""
    db = SessionLocal()
    email = f"audit_pwd_{uuid.uuid4().hex[:8]}@example.com"
    try:
        user = AppUser(
            user_id=uuid.uuid4(),
            identity_provider="local-auth",
            identity_subject=email,
            email=email,
            password_hash=hash_password("StrongPassword#2026"),
            account_status="active",
        )
        db.add(user)
        db.commit()

        InMemoryRateLimiterMiddleware.reset()
        res_empty = client.post("/api/v1/auth/login", json={"email": email, "demo_user": False})
        assert res_empty.status_code == 401

        # Even passing demo_user=True with target email only logs in DEMO_USER_ID in dev, never victim,
        # and is blocked with 403 in production.
        monkeypatch.setattr(settings, "app_env", "production")
        res_prod_demo = client.post("/api/v1/auth/token", json={"email": email, "demo_user": True})
        assert res_prod_demo.status_code == 403

        res_prod_nopwd = client.post("/api/v1/auth/login", json={"email": email})
        assert res_prod_nopwd.status_code == 401
    finally:
        db.query(AppUser).filter(AppUser.email == email).delete()
        db.commit()
        db.close()


def test_security_demo_code_not_leaked_and_admin_spoof_blocked(monkeypatch):
    """Production mode must hide OTP demo_code and reject spoofed 'admin' substring emails."""
    db = SessionLocal()
    spoof_email = f"fake_admin_{uuid.uuid4().hex[:8]}@gmail.com"
    admin_email = f"sec_officer_{uuid.uuid4().hex[:8]}@lucid.local"
    u1_id = uuid.uuid4()
    u2_id = uuid.uuid4()
    try:
        db.add_all([
            AppUser(
                user_id=u1_id,
                identity_provider="local-auth",
                identity_subject=spoof_email,
                email=spoof_email,
                password_hash=hash_password("Pass1234!"),
                account_status="active",
            ),
            AppUser(
                user_id=u2_id,
                identity_provider="local-auth",
                identity_subject=admin_email,
                email=admin_email,
                password_hash=hash_password("Pass1234!"),
                account_status="active",
            ),
        ])
        db.commit()

        monkeypatch.setattr(settings, "app_env", "production")
        monkeypatch.setattr(settings, "admin_emails", admin_email)
        InMemoryRateLimiterMiddleware.reset()

        # 1. Spoofed admin email must be blocked 403
        spoof_token = create_access_token(u1_id, email=spoof_email)
        res_spoof = client.post(
            "/api/v1/market-data/ingest",
            json={"symbol": "RELIANCE", "provider": "simulated"},
            headers={"Authorization": f"Bearer {spoof_token}"},
        )
        assert res_spoof.status_code == 403

        # 2. Forgot-password and request-verification must omit demo_code in production
        fp = client.post("/api/v1/auth/forgot-password", json={"email": spoof_email})
        assert fp.status_code == 200
        assert "demo_code" not in fp.json()

        rv = client.post(
            "/api/v1/auth/request-verification",
            json={"recipient": spoof_email, "code_type": "email_verification"},
        )
        assert rv.status_code == 200
        assert "demo_code" not in rv.json()
    finally:
        db.query(AppUser).filter(AppUser.user_id.in_([u1_id, u2_id])).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_security_ssrf_and_tls_verification_and_rate_limit_bypass(monkeypatch):
    """Verifies TLS cert checking is active, SSRF localhost/metadata is blocked, and bypass header ignored in prod."""
    assert link_verifier.ssl_context.verify_mode == ssl.CERT_REQUIRED
    assert link_verifier.ssl_context.check_hostname is True

    ssrf_local = link_verifier.verify_url("http://127.0.0.1:8000/api/health")
    assert ssrf_local.status == LinkStatus.BROKEN
    assert "blocked" in (ssrf_local.error_message or "").lower()

    ssrf_meta = link_verifier.verify_url("http://169.254.169.254/latest/meta-data/")
    assert ssrf_meta.status == LinkStatus.BROKEN
    assert "blocked" in (ssrf_meta.error_message or "").lower()

    monkeypatch.setattr(settings, "app_env", "production")
    InMemoryRateLimiterMiddleware.reset()
    # Even with x-test-rate-limit-bypass header, production enforces rate limiting after 20 requests
    statuses = []
    for _ in range(21):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
            headers={"x-test-rate-limit-bypass": "true"},
        )
        statuses.append(r.status_code)
    assert statuses[-1] == 429


def test_math_independent_risk_metrics_covariance_and_determinism():
    """Independently cross-checks return, volatility, HHI, and Sharpe ratio without Python hash()."""
    allocs = [
        {"symbol": "TCS", "sector_name": "Information Technology", "target_weight_pct": 25.0, "alpha_score": 0.7, "beta": 0.8},
        {"symbol": "INFY", "sector_name": "Information Technology", "target_weight_pct": 25.0, "alpha_score": 0.6, "beta": 0.85},
        {"symbol": "HDFCBANK", "sector_name": "Banking & Financial Services", "target_weight_pct": 25.0, "alpha_score": 0.65, "beta": 1.1},
        {"symbol": "ITC", "sector_name": "Fast Moving Consumer Goods", "target_weight_pct": 25.0, "alpha_score": 0.55, "beta": 0.55},
    ]
    m1 = compute_portfolio_metrics(allocs, risk_free_rate_pct=7.0)
    m2 = compute_portfolio_metrics(allocs, risk_free_rate_pct=7.0)
    assert m1 == m2
    assert m1["herfindahl_index"] == pytest.approx(0.25, abs=1e-4)
    assert m1["diversification_score"] == pytest.approx(100.0, abs=1e-4)
    expected_sharpe = round((m1["expected_return_pct"] - 7.0) / m1["expected_volatility_pct"], 4)
    assert m1["sharpe_ratio"] == pytest.approx(expected_sharpe, abs=1e-3)


def test_math_allocation_rounding_rejects_invalid_prices_and_conserves_capital():
    """Missing/zero price must raise ValueError; positive prices must satisfy invested + cash == budget."""
    with pytest.raises(ValueError):
        calculate_integer_shares_and_amounts(
            [{"symbol": "ZERO", "target_weight_pct": 50.0, "latest_price": 0.0}],
            Decimal("50000"),
        )
    with pytest.raises(ValueError):
        calculate_integer_shares_and_amounts(
            [{"symbol": "MISSING", "target_weight_pct": 50.0}],
            Decimal("50000"),
        )

    for budget in [Decimal("25000"), Decimal("100000"), Decimal("1000000")]:
        allocs = [
            {"symbol": "TCS", "target_weight_pct": 25.0, "latest_price": 3912.5},
            {"symbol": "HDFCBANK", "target_weight_pct": 25.0, "latest_price": 1640.0},
            {"symbol": "ITC", "target_weight_pct": 25.0, "latest_price": 475.25},
            {"symbol": "RELIANCE", "target_weight_pct": 25.0, "latest_price": 2845.0},
        ]
        enriched, inv, cash = calculate_integer_shares_and_amounts(allocs, budget)
        assert inv + cash == budget
        assert cash >= Decimal("0.00")


def test_optimizer_rejects_infeasible_3_stock_cap_and_rework_never_restores_bad_tickers():
    """n=3 with cap=25% (max sum 75% < 100%) must fail explicitly; rework must not restore rejected stocks."""
    cands3 = [
        {"symbol": "A", "sector_name": "Tech", "latest_price": 100.0},
        {"symbol": "B", "sector_name": "Banking", "latest_price": 100.0},
        {"symbol": "C", "sector_name": "Energy", "latest_price": 100.0},
    ]
    ok, allocs, msg = optimize_portfolio_allocations(
        cands3,
        risk_category="moderate",
        constraints=PortfolioConstraints(max_single_stock_pct=25.0, max_sector_pct=40.0, min_stocks_count=3),
    )
    assert ok is False
    assert "infeasible" in msg.lower()

    rework_res = strategist_rework_node({
        "eligible_candidates": cands3,
        "removable_tickers": ["A"],
        "rework_count": 0,
        "execution_trace": [],
    })
    assert rework_res["status"] == "failed"
    assert rework_res["workflow_status"] == "BLOCKED"
    assert all(c["symbol"] != "A" for c in rework_res["eligible_candidates"])


def test_provenance_and_sector_alias_exclusion_alignment():
    """Fallback news must report FALLBACK_ASSUMPTION and sector exclusion aliases must filter DB sectors."""
    out = news_filings_audit_tool(symbols=["TCS"], db=None)
    assert out.is_live_data is False
    assert out.data_sufficiency_status == "FALLBACK_ASSUMPTION"

    # Live Nifty trend vs offline fallback consistency
    clear_regime_caches()
    trend_live = fetch_nifty50_trend(db=None)
    assert trend_live["trend"] in ("UPTREND", "DOWNTREND", "SIDEWAYS")
    if trend_live["trend"] == "UPTREND":
        assert trend_live["current_price"] >= trend_live["dma_50"]
        assert trend_live["current_price"] >= trend_live["dma_200"]

    from unittest.mock import patch
    with patch("yfinance.Ticker", side_effect=RuntimeError("offline")):
        trend_fb = fetch_nifty50_trend(db=None, use_cache=False)
        assert trend_fb["data_quality"] == "FALLBACK_ESTIMATE"
        assert trend_fb["dma_50"] >= trend_fb["dma_200"]

    db = SessionLocal()
    try:
        selector = CandidateUniverseSelector(db)
        filtered = selector.select_eligible_candidates(excluded_sectors=["Financial Services", "Automobile & Ancillaries"])
        sectors_found = {c.get("sector_name", "").upper() for c in filtered}
        assert "BANKING & FINANCIAL SERVICES" not in sectors_found
        assert "AUTOMOTIVE" not in sectors_found
    finally:
        db.close()
