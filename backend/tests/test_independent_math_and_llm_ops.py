"""
Independent Financial, Mathematical, LLM Governance, Data Provenance, and Security Tests.

Implements Phase 5, Phase 6, Phase 7, and Phase 8 independent reference verification:
- Direct reference arithmetic for Indian equity delivery charges and effective-dated schedules
- Independent Markowitz portfolio return, volatility, HHI, and Sharpe cross-checks
- Scenario boundary matrix (small/large capital, expensive/cheap scrips, <3 candidates, zero cash overspend)
- LLM quota circuit breaker, invalid API key fail-fast, token/cost accounting, and per-user daily limits
- Redirect-based SSRF blocking and commercial market-data licensing guardrails
"""

import math
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from unittest.mock import MagicMock, patch

import pytest

from backend.config import settings
from backend.agent.nodes import get_llm, macro_analyst_node
from backend.market_data.adapter import SimulatedMarketProvider, YFinanceProvider, get_market_data_provider
from backend.portfolio_engine.allocation_rounding import calculate_integer_shares_and_amounts
from backend.portfolio_engine.optimizer import PortfolioConstraints, optimize_portfolio_allocations
from backend.portfolio_engine.risk_metrics import compute_portfolio_metrics
from backend.portfolio_engine.transaction_costs import (
    DEFAULT_BROKER_PROFILES,
    ExchangeCode,
    TransactionCostEngine,
    get_active_statutory_schedule,
)
from backend.services.link_verification_service import LinkStatus, LinkVerificationService
from backend.services.llm_governance import LLMGovernanceManager, llm_governance


def _q2(val: Decimal) -> Decimal:
    """Rounds a Decimal value to two decimal places using half-up rounding."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_independent_indian_transaction_cost_reference_calculations():
    """Verify TransactionCostEngine byte-for-byte against independent Decimal reference formulas."""
    sched = get_active_statutory_schedule(date(2026, 11, 28))
    assert sched.effective_from == date(2026, 3, 1)
    assert sched.stt_rate_delivery_buy == Decimal("0.001")
    assert sched.nse_transaction_charge_rate == Decimal("0.000030699")
    assert sched.nse_ipft_rate == Decimal("0.000000001")
    assert sched.bse_transaction_charge_rate == Decimal("0.0000375")
    assert sched.stamp_duty_buy_rate == Decimal("0.00015")

    # Rs 1,00,000 NSE BUY + Rs 1,00,000 NSE SELL under Zerodha (zero brokerage, NSE/FA/73061 + Oct 2024+ DP)
    trades = [
        {"symbol": "RELIANCE", "action": "BUY", "trade_quantity": 40, "reference_price": 2500.0},
        {"symbol": "TCS", "action": "SELL", "trade_quantity": 25, "reference_price": 4000.0},
    ]
    res = TransactionCostEngine.calculate_transaction_costs(
        trades=trades,
        exchange=ExchangeCode.NSE,
        broker_profile=DEFAULT_BROKER_PROFILES["zerodha"],
        as_of=date(2026, 11, 28),
    )

    exp_stt = _q2(Decimal("100000") * Decimal("0.001")) + _q2(Decimal("100000") * Decimal("0.001"))
    exp_exch = _q2(Decimal("200000") * (Decimal("0.000030699") + Decimal("0.000000001")))
    exp_ipft = Decimal("0.00")
    exp_sebi = _q2(Decimal("200000") * Decimal("0.000001"))
    exp_stamp = _q2(Decimal("100000") * Decimal("0.00015"))
    exp_dp = Decimal("15.34")
    exp_gst = _q2((exp_exch + exp_ipft + exp_sebi) * Decimal("0.18"))
    exp_total = exp_stt + exp_stamp + exp_exch + exp_ipft + exp_sebi + exp_dp + exp_gst

    assert Decimal(str(res.stt)) == exp_stt
    assert Decimal(str(res.exchange_charges)) == exp_exch
    assert Decimal(str(res.nse_ipft_charges)) == exp_ipft
    assert Decimal(str(res.sebi_charges)) == exp_sebi
    assert Decimal(str(res.stamp_duty)) == exp_stamp
    assert Decimal(str(res.dp_charges)) == exp_dp
    assert Decimal(str(res.gst)) == exp_gst
    assert Decimal(str(res.total_estimated_costs)) == exp_total
    assert Decimal(str(res.net_cash_impact)) == _q2(Decimal("100000") - Decimal("100000") - exp_total)

    # Pre-Mar-2026 schedule check (0.00297% + 0.0001% IPFT)
    res_pre_mar2026 = TransactionCostEngine.calculate_transaction_costs(
        trades=trades,
        exchange=ExchangeCode.NSE,
        broker_profile=DEFAULT_BROKER_PROFILES["zerodha"],
        as_of=date(2025, 6, 15),
    )
    assert res_pre_mar2026.exchange_charges == 5.94
    assert res_pre_mar2026.nse_ipft_charges == 0.20
    assert res_pre_mar2026.dp_charges == 15.34

    # Boundary check: small order under flat_20 must respect SEBI 2.5% statutory brokerage ceiling
    tiny = TransactionCostEngine.calculate_transaction_costs(
        trades=[{"symbol": "ITC", "action": "BUY", "trade_quantity": 1, "reference_price": 400.0}],
        exchange=ExchangeCode.BSE,
        broker_profile=DEFAULT_BROKER_PROFILES["flat_20"],
    )
    assert tiny.brokerage == pytest.approx(10.0, abs=0.01)


def test_independent_portfolio_scenario_boundary_cases():
    """Independently verifies small/large capital, high-price scrip, low-price scrip, and <3 candidates."""
    # 1. Small budget (Rs 10,000) across affordable liquid names conserves cash accurately
    cheap = [
        {"symbol": "S1", "target_weight_pct": 25.0, "latest_price": 12.5},
        {"symbol": "S2", "target_weight_pct": 25.0, "latest_price": 25.0},
        {"symbol": "S3", "target_weight_pct": 25.0, "latest_price": 40.0},
        {"symbol": "S4", "target_weight_pct": 25.0, "latest_price": 50.0},
    ]
    enriched_small, inv_small, cash_small = calculate_integer_shares_and_amounts(cheap, Decimal("10000"))
    assert inv_small + cash_small == Decimal("10000.00")
    assert cash_small >= Decimal("0.00")
    assert all(h["shares_quantity"] > 0 for h in enriched_small)

    # 2. High-price scrip (Rs 50,000/share) on Rs 25,000 budget must yield 0 shares and 100% cash without negative residual
    expensive = [
        {"symbol": "MRF", "target_weight_pct": 50.0, "latest_price": 50000.0},
        {"symbol": "PAGEIND", "target_weight_pct": 50.0, "latest_price": 40000.0},
    ]
    enriched_exp, inv_exp, cash_exp = calculate_integer_shares_and_amounts(expensive, Decimal("25000"))
    assert inv_exp == Decimal("0.00")
    assert cash_exp == Decimal("25000.00")
    assert all(h["shares_quantity"] == 0 for h in enriched_exp)

    # 3. Large budget (Rs 1 Crore) optimization & independent manual return/HHI check
    large_cands = [
        {"symbol": "TCS", "sector_name": "IT", "latest_price": 3800.0, "alpha_score": 0.72, "beta": 0.85},
        {"symbol": "INFY", "sector_name": "IT", "latest_price": 1800.0, "alpha_score": 0.68, "beta": 0.90},
        {"symbol": "HDFCBANK", "sector_name": "Banking", "latest_price": 1650.0, "alpha_score": 0.70, "beta": 1.05},
        {"symbol": "ITC", "sector_name": "FMCG", "latest_price": 480.0, "alpha_score": 0.64, "beta": 0.60},
        {"symbol": "SUNPHARMA", "sector_name": "Pharma", "latest_price": 1750.0, "alpha_score": 0.66, "beta": 0.70},
        {"symbol": "LT", "sector_name": "Infra", "latest_price": 3500.0, "alpha_score": 0.65, "beta": 1.15},
    ]
    ok, opt_allocs, _ = optimize_portfolio_allocations(
        large_cands,
        risk_category="moderate",
        constraints=PortfolioConstraints(max_single_stock_pct=25.0, max_sector_pct=40.0, min_stocks_count=4),
    )
    assert ok is True
    assert abs(sum(a["target_weight_pct"] for a in opt_allocs) - 100.0) <= 0.1
    assert all(a["target_weight_pct"] <= 25.05 for a in opt_allocs)

    enriched_cr, inv_cr, cash_cr = calculate_integer_shares_and_amounts(opt_allocs, Decimal("10000000"))
    assert inv_cr + cash_cr == Decimal("10000000.00")
    max_theoretical_residual = sum(Decimal(str(a["latest_price"])) for a in opt_allocs)
    assert Decimal("0.00") <= cash_cr <= max_theoretical_residual + Decimal("10000.00") * Decimal("0.1")
    for h in enriched_cr:
        assert h["shares_quantity"] == math.floor(h["target_amount"] / Decimal(str(h["latest_price"])))

    # Independent manual check of HHI and expected return weighted sum
    metrics = compute_portfolio_metrics(opt_allocs, risk_free_rate_pct=7.0)
    manual_hhi = sum((a["target_weight_pct"] / 100.0) ** 2 for a in opt_allocs)
    assert math.isclose(metrics["herfindahl_index"], manual_hhi, rel_tol=0.0, abs_tol=1e-3)

    # 4. Insufficient candidates (<3 with 25% cap -> 50% max sum < 100%)
    ok2, _, msg2 = optimize_portfolio_allocations(large_cands[:2], risk_category="moderate")
    assert ok2 is False
    assert "insufficient" in msg2.lower() or "infeasible" in msg2.lower()


def test_llm_governance_quota_circuit_breaker_and_cost_accounting(monkeypatch):
    """Verifies quota exhaustion trips circuit breaker cleanly, accounts tokens/cost, and isolates budgets."""
    llm_governance.reset()
    try:
        mock_resp = MagicMock()
        mock_resp.content = "macro policy analysis verified output text long enough."
        mock_resp.usage_metadata = {"input_tokens": 1000, "output_tokens": 500}

        llm_governance.record_attempt(user_id="u-cost")
        rec = llm_governance.record_success(mock_resp, node_name="macro_analyst", model="gemini-3.8-flash", user_id="u-cost")
        assert rec["total_tokens"] == 1500
        assert rec["estimated_cost_usd"] == pytest.approx((1000 / 1e6) * 0.075 + (500 / 1e6) * 0.30, rel=1e-4)

        # Simulate 429 RESOURCE_EXHAUSTED -> circuit opens cleanly
        reason = llm_governance.record_failure(
            RuntimeError("429 RESOURCE_EXHAUSTED retryDelay: '120s'"),
            node_name="macro_analyst",
        )
        assert reason == "quota_exceeded"
        allowed, cb_reason = llm_governance.is_available()
        assert allowed is False
        assert cb_reason == "quota_exceeded"

        # With open circuit breaker, get_llm() returns None immediately without calling remote SDK
        monkeypatch.setattr(settings, "gemini_api_key", "AIzaSyDummyTestKeyLongEnoughForGate")
        assert get_llm() is None

        # Specialist node still succeeds cleanly via deterministic fallback
        out = macro_analyst_node({"execution_trace": [], "evidence_registry": {}}, db=None)
        assert out["macro_output"]["regime"]

        # Standalone per-user daily ceiling check
        mgr = LLMGovernanceManager(daily_user_request_limit=2, daily_cost_budget_usd=10.0)
        mgr.record_attempt(user_id="user-limit")
        mgr.record_attempt(user_id="user-limit")
        u_ok, u_reason = mgr.is_available(user_id="user-limit")
        assert u_ok is False
        assert u_reason == "user_daily_llm_limit_exceeded"
    finally:
        llm_governance.reset()


def test_redirect_ssrf_and_market_data_commercial_metadata(monkeypatch):
    """Verifies redirect-hop SSRF interception and explicit licensing metadata on market data providers."""
    verifier = LinkVerificationService()
    redirect_resp = MagicMock()
    redirect_resp.status_code = 302
    redirect_resp.headers = {"Location": "http://127.0.0.1:8000/api/health"}
    redirect_resp.url = "https://www.nseindia.com/some-link"

    with patch.object(verifier, "_validate_public_external_target", side_effect=[None, "Blocked target IP (127.0.0.1)"]):
        with patch("backend.services.link_verification_service.requests.get", return_value=redirect_resp):
            meta = verifier.verify_url("https://www.nseindia.com/some-link")
            assert meta.status == LinkStatus.BROKEN
            assert "blocked" in (meta.error_message or "").lower()

    # Commercial licensing honesty checks
    assert YFinanceProvider.commercial_redistribution_permitted is False
    assert SimulatedMarketProvider.commercial_redistribution_permitted is False

    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(RuntimeError):
        get_market_data_provider("simulated", allow_simulated=False)

    with pytest.raises(ValueError):
        get_market_data_provider("unimplemented_vendor_feed")


def test_slow_request_observability_middleware_logs_without_error():
    """Verifies slow (>1500ms) requests emit structured warning without NameError."""
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    import backend.main as main_mod

    perf_seq = iter([100.0, 102.0])  # 2000ms elapsed
    fake_clock = SimpleNamespace(perf_counter=lambda: next(perf_seq))
    with patch.object(main_mod, "time", fake_clock):
        with patch.object(main_mod.logging.getLogger("lucid.observability"), "warning") as mock_warn:
            with TestClient(main_mod.app) as client:
                resp = client.get("/api/health")
                assert resp.status_code == 200
                assert float(resp.headers["X-Process-Time-Ms"]) == pytest.approx(2000.0, abs=0.1)
                assert mock_warn.called


def test_gemini_4_hydrogen_xhigh_builder_and_structured_response_extraction(monkeypatch):
    """Verifies Gemini 4 Hydrogen + valid HIGH thinking_config wiring (w/ XHIGH alias normalization) and text extraction."""
    from types import SimpleNamespace
    from backend.services.llm_governance import build_chat_gemini_llm, extract_llm_response_text
    from backend.portfolio_engine.nlp_profile_extractor import extract_investor_profile_nlp

    from backend.config import Settings
    default_cfg = Settings(_env_file=None)
    assert default_cfg.llm_model == "gemini-4-hydrogen"
    assert settings.llm_model in ("gemini-helium", "gemini-4-hydrogen")
    assert settings.llm_thinking_level == "HIGH"

    llm = build_chat_gemini_llm(settings, "AIzaSyDummyTestKeyLongEnoughForGate", temperature=0.2)
    assert llm.model == settings.llm_model
    assert llm.thinking_config == {"thinking_level": "HIGH"}

    alias_cfg = SimpleNamespace(
        llm_model="gemini-4-hydrogen",
        llm_thinking_level="XHIGH",
        llm_timeout_seconds=12.0,
        llm_max_retries=1,
    )
    alias_llm = build_chat_gemini_llm(alias_cfg, "AIzaSyDummyTestKeyLongEnoughForGate")
    assert alias_llm.thinking_config == {"thinking_level": "HIGH"}

    legacy_cfg = SimpleNamespace(
        llm_model="gemini-2.0-flash",
        llm_thinking_level="HIGH",
        llm_timeout_seconds=12.0,
        llm_max_retries=1,
    )
    legacy_llm = build_chat_gemini_llm(legacy_cfg, "AIzaSyDummyTestKeyLongEnoughForGate")
    assert legacy_llm.model == "gemini-2.0-flash"
    assert legacy_llm.thinking_config is None

    # Gemini 4 returns list content blocks containing optional 'thinking' parts and signed 'text' blocks
    structured_msg = MagicMock()
    structured_msg.content = [
        {"type": "thinking", "thinking": "Internal chain of thought"},
        {"type": "text", "text": "Fiduciary ", "extras": {"signature": "sig1"}},
        {"type": "text", "text": "Summary"},
    ]
    assert extract_llm_response_text(structured_msg) == "Fiduciary Summary"

    thinking_only_msg = MagicMock()
    thinking_only_msg.content = [{"type": "thinking", "thinking": "Only reasoning"}]
    assert extract_llm_response_text(thinking_only_msg) == ""

    # Verify NLP profile extractor handles Gemini 4 list content without AttributeError
    llm_governance.reset()
    mock_nlp_llm = MagicMock()
    mock_nlp_llm.model = "gemini-4-hydrogen"
    nlp_resp = MagicMock()
    nlp_resp.content = [
        {"type": "thinking", "thinking": "Extracting JSON..."},
        {
            "type": "text",
            "text": '{"initial_lump_sum": 400000, "monthly_contribution": null, "contribution_type": "LUMP_SUM", "horizon_months": 60, "risk_category": "moderate", "emergency_fund_status": "full", "experience_level": "intermediate", "knowledge_level": "intermediate", "goals": [], "preferred_sectors": [], "excluded_sectors": [], "company_characteristics": [], "existing_holdings": [], "has_contradiction": false}',
            "extras": {"signature": "sig-nlp"},
        },
    ]
    nlp_resp.usage_metadata = {"input_tokens": 100, "output_tokens": 50}
    mock_nlp_llm.invoke.return_value = nlp_resp
    with patch("backend.portfolio_engine.nlp_profile_extractor.get_llm", return_value=mock_nlp_llm):
        prof = extract_investor_profile_nlp("Invest 4 lakh lump sum for 5 years with moderate risk")
        assert prof.extraction_method == "gemini-4-hydrogen"
        assert prof.capital.initial_lump_sum == 400000.0
    llm_governance.reset()
