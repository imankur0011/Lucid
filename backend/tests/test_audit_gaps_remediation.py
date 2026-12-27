"""
Regression tests covering ALL "What can go wrong?" and Known Limitations (#14-#20)
remediation items from LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.database import SessionLocal


@pytest.fixture()
def db_session():
    """Yields a database session and rolls back changes before closing."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
from backend.models import (
    AppUser,
    Company,
    CompanyIndustry,
    DataSource,
    Exchange,
    FundamentalMetric,
    Industry,
    InstrumentListing,
    InvestorPortfolio,
    MarketPrice,
    MetricDefinition,
    PortfolioSecurityDecision,
    PortfolioVersion,
    RiskQuestion,
    Sector,
    Security,
    UserSectorPreference,
    UserSecurityPreference,
    AgentExecutionRun,
    EvidenceItem as DBEvidenceItem,
)
from backend.market_data.quality import data_source_priority, verify_listing_freshness
from backend.market_data.exchange_universe_sync import reconcile_universe_against_exchanges
from backend.portfolio_engine.candidate_selection import CandidateUniverseSelector
from backend.portfolio_engine.factors import get_equity_factors
from backend.portfolio_engine.nlp_normalizers import CANONICAL_SECTORS
from backend.portfolio_engine.nlp_profile_extractor import deterministic_extract_investor_profile
from backend.portfolio_engine.nlp_suitability_engine import TARGET_VOL_BY_CATEGORY
from backend.portfolio_engine.optimizer import optimize_portfolio_allocations
from backend.portfolio_engine.policy import get_portfolio_policy_limits
from backend.portfolio_engine.constraints import PortfolioConstraints
from backend.portfolio_engine.stock_why_service import generate_stock_why_explanation
from backend.schemas import PortfolioPreferences
from backend.schemas.nlp_profile import RiskAssessmentStatus, RiskCategoryEnum
from backend.agent.nodes import strategist_rework_node
from backend.agent.tools import critic_fiduciary_audit_tool
from backend.services.llm_governance import _estimate_token_rates, llm_governance


def _make_listing(db_session, symbol: str, sec_name: str, sector_code: str, sector_name: str, close_px: float, source_code: str = "yfinance_historical", price_date: date | None = None, industry_name: str = "Diversified"):
    """Seeds or reuses an NSE listing with its sector, company, data source, and a daily market price row."""
    exch = db_session.query(Exchange).filter(Exchange.exchange_code == "NSE").first()
    if not exch:
        exch = Exchange(exchange_id=uuid.uuid4(), exchange_code="NSE", exchange_name="NSE", country_code="IN", currency_code="INR")
        db_session.add(exch)
        db_session.flush()
    existing_lst = db_session.query(InstrumentListing).filter(
        InstrumentListing.exchange_id == exch.exchange_id,
        InstrumentListing.symbol == symbol,
    ).first()
    if existing_lst:
        ds = db_session.query(DataSource).filter(DataSource.source_code == source_code).first()
        if not ds:
            ds = DataSource(data_source_id=uuid.uuid4(), source_code=source_code, display_name=source_code, source_type="market_data", is_active=True)
            db_session.add(ds)
            db_session.flush()
        pd = price_date or date.today()
        mp = db_session.query(MarketPrice).filter(
            MarketPrice.listing_id == existing_lst.listing_id,
            MarketPrice.price_date == pd,
            MarketPrice.data_source_id == ds.data_source_id,
        ).first()
        if not mp:
            db_session.add(MarketPrice(
                market_price_id=uuid.uuid4(),
                listing_id=existing_lst.listing_id,
                data_source_id=ds.data_source_id,
                price_date=pd,
                open_price=Decimal(str(close_px)),
                high_price=Decimal(str(close_px)),
                low_price=Decimal(str(close_px)),
                close_price=Decimal(str(close_px)),
                volume=200000,
                currency_code="INR",
            ))
            db_session.flush()
        return existing_lst.security, existing_lst
    sec_row = db_session.query(Sector).filter(Sector.sector_code == sector_code).first()
    if not sec_row:
        sec_row = Sector(sector_id=uuid.uuid4(), sector_code=sector_code, sector_name=sector_name, is_active=True)
        db_session.add(sec_row)
        db_session.flush()
    ind_code = f"{sector_code}_{industry_name.upper().replace(' ', '_')[:30]}"
    ind_row = db_session.query(Industry).filter(Industry.industry_code == ind_code).first()
    if not ind_row:
        ind_row = Industry(industry_id=uuid.uuid4(), sector_id=sec_row.sector_id, industry_code=ind_code, industry_name=industry_name, is_active=True)
        db_session.add(ind_row)
        db_session.flush()
    comp = Company(company_id=uuid.uuid4(), legal_name=sec_name, common_name=symbol, country_code="IN")
    db_session.add(comp)
    db_session.flush()
    db_session.add(CompanyIndustry(company_id=comp.company_id, industry_id=ind_row.industry_id, effective_from=date.today()))
    sec = Security(
        security_id=uuid.uuid4(),
        company_id=comp.company_id,
        security_name=sec_name,
        isin=f"IN{uuid.uuid4().hex[:10].upper()}",
        security_type="stock",
        currency_code="INR",
        security_status="active",
    )
    db_session.add(sec)
    db_session.flush()
    lst = InstrumentListing(
        listing_id=uuid.uuid4(),
        security_id=sec.security_id,
        exchange_id=exch.exchange_id,
        symbol=symbol,
        trading_status="active",
    )
    db_session.add(lst)
    db_session.flush()
    ds = db_session.query(DataSource).filter(DataSource.source_code == source_code).first()
    if not ds:
        ds = DataSource(data_source_id=uuid.uuid4(), source_code=source_code, display_name=source_code, source_type="market_data", is_active=True)
        db_session.add(ds)
        db_session.flush()
    pd = price_date or date.today()
    db_session.add(
        MarketPrice(
            market_price_id=uuid.uuid4(),
            listing_id=lst.listing_id,
            data_source_id=ds.data_source_id,
            price_date=pd,
            open_price=Decimal(str(close_px)),
            high_price=Decimal(str(close_px)),
            low_price=Decimal(str(close_px)),
            close_price=Decimal(str(close_px)),
            volume=200000,
            currency_code="INR",
        )
    )
    db_session.flush()
    return sec, lst


def test_thematic_exclusions_and_renewable_separation(db_session):
    """Verifies thematic exclusions remove banned themes while keeping renewable energy stocks eligible."""
    assert CANONICAL_SECTORS["renewable energy"] == "Renewable & Clean Energy"
    assert CANONICAL_SECTORS["oil"] == "Energy & Power"

    _make_listing(db_session, "ITC", "ITC Limited", "FMCG", "Fast Moving Consumer Goods", 450.0)
    _make_listing(db_session, "HAL", "Hindustan Aeronautics Ltd", "INFRA", "Infrastructure & Capital Goods", 4100.0)
    _make_listing(db_session, "UNITDSPR", "United Spirits Ltd", "FMCG", "Fast Moving Consumer Goods", 1400.0)
    _make_listing(db_session, "DELTACORP", "Delta Corp Ltd", "CONSUMER", "Consumer Discretionary", 130.0)
    _make_listing(db_session, "ONGC", "Oil and Natural Gas Corp", "ENERGY", "Energy & Petrochemicals", 260.0)
    _make_listing(db_session, "ADANIGREEN", "Adani Green Energy Ltd", "POWER", "Power & Utilities", 1200.0)

    selector = CandidateUniverseSelector(db_session)
    eligible = selector.select_eligible_candidates(
        excluded_sectors=["Tobacco", "Alcohol", "Gambling", "Defense", "Fossil Fuels"]
    )
    syms = {c["symbol"] for c in eligible}
    assert "ADANIGREEN" in syms
    for banned in ("ITC", "HAL", "UNITDSPR", "DELTACORP", "ONGC"):
        assert banned not in syms
    assert selector.exclusion_summary.get("USER_EXCLUDED_THEME", 0) >= 5


def test_ambiguous_company_exclusion_blocks_and_prompts_clarification():
    """Verifies ambiguous group exclusions like 'Avoid Tata' block generation and trigger a clarification question."""
    prof = deterministic_extract_investor_profile(
        "I have ₹3,50,000 to invest for 5 years for wealth creation. "
        "Moderate risk, 9-month emergency fund, intermediate experience. Avoid Tata."
    )
    assert "security_preferences" in prof.ambiguous_fields
    assert prof.eligible_for_portfolio_generation is False
    assert any("tata" in q.lower() for q in prof.clarification_questions)


def test_preliminary_incomplete_blocks_generation_and_target_vol_distinct():
    """Verifies missing emergency-fund details mark risk preliminary_incomplete and block portfolio generation."""
    assert TARGET_VOL_BY_CATEGORY[RiskCategoryEnum.MODERATE] != 12.5
    prof = deterministic_extract_investor_profile(
        "I have ₹3,50,000 to invest for 5 years for wealth creation. "
        "Moderate risk tolerance and intermediate experience."
    )
    assert prof.risk.risk_assessment_status == RiskAssessmentStatus.PRELIMINARY_INCOMPLETE
    assert prof.eligible_for_portfolio_generation is False
    assert any("emergency" in b.lower() for b in prof.eligibility_blocking_reasons)


def test_risk_assessment_rejects_partial_submission(db_session):
    """Verifies submitting only a subset of active risk questions returns HTTP 422."""
    qs = db_session.query(RiskQuestion).filter(RiskQuestion.is_active == True).all()
    if len(qs) < 2:
        pytest.skip("Need >=2 active seeded risk questions")
    q0 = qs[0]
    opt0 = q0.options[0]
    client = TestClient(app)
    res_auth = client.post("/api/v1/auth/login", json={"email": "demo@lucid.ai", "demo_user": True})
    if res_auth.status_code != 200:
        pytest.skip("Demo login disabled in test configuration")
    token = res_auth.json().get("access_token")
    res = client.post(
        "/api/v1/risk-assessments",
        headers={"Authorization": f"Bearer {token}"},
        json={"answers": [{"question_id": str(q0.question_id), "selected_option_id": str(opt0.option_id)}]},
    )
    assert res.status_code == 422
    assert "missing" in res.json()["detail"].lower()


def test_data_source_priority_prefers_live_over_simulated(db_session):
    """Verifies freshness checks and candidate selection prefer live Yahoo Finance prices over simulated baselines."""
    assert data_source_priority("yfinance_historical") < data_source_priority("simulated_baseline_prices")
    assert data_source_priority("yfinance_fundamentals_feed") < data_source_priority("demo_source")

    sec, lst = _make_listing(db_session, "DSPRIO", "Data Priority Co", "TECH", "Information Technology", 111.0, source_code="simulated_baseline_prices")
    live_ds = DataSource(data_source_id=uuid.uuid4(), source_code="yfinance_historical", display_name="YF", source_type="market_data", is_active=True)
    db_session.add(live_ds)
    db_session.flush()
    db_session.add(
        MarketPrice(
            market_price_id=uuid.uuid4(),
            listing_id=lst.listing_id,
            data_source_id=live_ds.data_source_id,
            price_date=date.today(),
            open_price=Decimal("222.0"),
            high_price=Decimal("222.0"),
            low_price=Decimal("222.0"),
            close_price=Decimal("222.0"),
            volume=200000,
            currency_code="INR",
        )
    )
    db_session.flush()

    fresh, _dt, close_px, _rsn = verify_listing_freshness(db_session, lst.listing_id)
    assert fresh is True
    assert close_px == pytest.approx(222.0)

    selector = CandidateUniverseSelector(db_session)
    eligible = selector.select_eligible_candidates()
    match = [c for c in eligible if c["symbol"] == "DSPRIO"]
    assert len(match) == 1
    assert match[0]["latest_price"] == pytest.approx(222.0)
    assert match[0]["price_data_source"] == "yfinance_historical"


def test_factors_prioritizes_live_and_flags_stale_estimated(db_session):
    """Verifies factor lookup prefers live fundamental metrics over newer simulated baseline records."""
    sec, _lst = _make_listing(db_session, "FPRIO1", "Factor Priority Ltd", "TECH", "Information Technology", 500.0)
    sim_ds = DataSource(data_source_id=uuid.uuid4(), source_code="simulated_baseline_fundamentals", display_name="SimF", source_type="internal", is_active=True)
    live_ds = DataSource(data_source_id=uuid.uuid4(), source_code="yfinance_fundamentals_feed", display_name="LiveF", source_type="fundamentals", is_active=True)
    db_session.add_all([sim_ds, live_ds])
    db_session.flush()
    mdefs = {}
    for code in ("ROE", "PE", "BETA", "DEBT_TO_EQUITY"):
        md = db_session.query(MetricDefinition).filter(MetricDefinition.metric_code == code).first()
        if not md:
            md = MetricDefinition(metric_definition_id=uuid.uuid4(), metric_code=code, metric_name=code, unit_code="ratio", value_kind="numeric", is_active=True)
            db_session.add(md)
            db_session.flush()
        mdefs[code] = md
    today = date.today()
    for code, sim_val, live_val in [("ROE", 0.05, 0.24), ("PE", 99.0, 21.0), ("BETA", 1.9, 0.85), ("DEBT_TO_EQUITY", 2.0, 0.1)]:
        db_session.add(FundamentalMetric(fundamental_metric_id=uuid.uuid4(), security_id=sec.security_id, metric_definition_id=mdefs[code].metric_definition_id, data_source_id=sim_ds.data_source_id, period_type="ttm", period_end_date=today, metric_value=sim_val, currency_code="INR"))
        db_session.add(FundamentalMetric(fundamental_metric_id=uuid.uuid4(), security_id=sec.security_id, metric_definition_id=mdefs[code].metric_definition_id, data_source_id=live_ds.data_source_id, period_type="ttm", period_end_date=today - timedelta(days=10), metric_value=live_val, currency_code="INR"))
    db_session.flush()
    f = get_equity_factors("FPRIO1", db=db_session, allow_api_fetch=False)
    assert f["roe"] == pytest.approx(0.24)
    assert f["pe"] == pytest.approx(21.0)
    assert f["provenance"] == "DB_FUNDAMENTAL_METRICS"


def test_policy_clamp_and_optimizer_beta_constraint():
    """Verifies policy caps clamp excessive limits and the optimizer enforces portfolio beta bounds."""
    limits = get_portfolio_policy_limits({"max_single_stock_weight_pct": 50.0, "max_sector_weight_pct": 80.0}, "aggressive")
    assert limits["max_single_stock_pct"] == 25.0
    assert limits["max_sector_pct"] == 40.0

    cands = [
        {"symbol": "LOW1", "sector_name": "FMCG", "alpha_score": 0.6, "fundamental_factors": {"beta": 0.6, "roe": 0.18, "debt_to_equity": 0.1}},
        {"symbol": "LOW2", "sector_name": "Healthcare", "alpha_score": 0.6, "fundamental_factors": {"beta": 0.65, "roe": 0.18, "debt_to_equity": 0.1}},
        {"symbol": "LOW3", "sector_name": "Utilities", "alpha_score": 0.6, "fundamental_factors": {"beta": 0.7, "roe": 0.15, "debt_to_equity": 0.4}},
        {"symbol": "LOW4", "sector_name": "IT", "alpha_score": 0.6, "fundamental_factors": {"beta": 0.75, "roe": 0.22, "debt_to_equity": 0.05}},
        {"symbol": "HIGH1", "sector_name": "Metals", "alpha_score": 0.95, "fundamental_factors": {"beta": 1.65, "roe": 0.20, "debt_to_equity": 0.6}},
        {"symbol": "HIGH2", "sector_name": "Realty", "alpha_score": 0.95, "fundamental_factors": {"beta": 1.70, "roe": 0.20, "debt_to_equity": 0.7}},
    ]
    ok, allocs, _msg = optimize_portfolio_allocations(
        candidates=cands,
        risk_category="conservative",
        constraints=PortfolioConstraints(max_single_stock_pct=25.0, max_sector_pct=40.0, min_stocks_count=4),
    )
    assert ok is True
    beta_map = {c["symbol"]: c["fundamental_factors"]["beta"] for c in cands}
    realized_beta = sum((a["target_weight_pct"] / 100.0) * beta_map[a["symbol"]] for a in allocs)
    assert realized_beta <= 1.05 + 0.03
    assert allocs[0]["beta_constraint_status"] == "ENFORCED"


def test_rework_replacement_pool_critic_bound_and_critical_governance():
    """Verifies rework swaps in reserve candidates, critic honors max_rework_count, and critical governance flags force removal."""
    state = {
        "eligible_candidates": [
            {"security_id": str(uuid.uuid4()), "symbol": "BADCO", "sector_name": "Metals", "alpha_score": 0.7},
            {"security_id": str(uuid.uuid4()), "symbol": "GOOD1", "sector_name": "IT", "alpha_score": 0.8},
            {"security_id": str(uuid.uuid4()), "symbol": "GOOD2", "sector_name": "FMCG", "alpha_score": 0.75},
        ],
        "reserve_candidates": [
            {"security_id": str(uuid.uuid4()), "symbol": "RESVCO", "sector_name": "Metals", "alpha_score": 0.72},
        ],
        "removable_tickers": ["BADCO"],
        "rework_count": 0,
        "execution_trace": [],
    }
    out = strategist_rework_node(state)
    syms = [c["symbol"] for c in out["eligible_candidates"]]
    assert "BADCO" not in syms
    assert "RESVCO" in syms
    assert len(syms) == 3

    bad_cands = [
        {"symbol": "LVRG", "sector_name": "Metals", "fundamental_factors": {"roe": 0.12, "debt_to_equity": 3.5}},
        {"symbol": "OK1", "sector_name": "IT", "fundamental_factors": {"roe": 0.22, "debt_to_equity": 0.1}},
        {"symbol": "OK2", "sector_name": "FMCG", "fundamental_factors": {"roe": 0.25, "debt_to_equity": 0.2}},
    ]
    c1 = critic_fiduciary_audit_tool(bad_cands, capital=100000, risk_category="moderate", iteration=1, max_rework_count=3)
    c2 = critic_fiduciary_audit_tool(bad_cands, capital=100000, risk_category="moderate", iteration=2, max_rework_count=3)
    c3 = critic_fiduciary_audit_tool(bad_cands, capital=100000, risk_category="moderate", iteration=3, max_rework_count=3)
    assert c1.decision == "REWORK_REQUIRED"
    assert c2.decision == "REWORK_REQUIRED"
    assert c3.decision == "BLOCKED_VIOLATION"

    clean_cands = [
        {"symbol": "GOVBAD", "sector_name": "IT", "fundamental_factors": {"roe": 0.20, "debt_to_equity": 0.1}},
        {"symbol": "OK1", "sector_name": "Banking", "fundamental_factors": {"roe": 0.16, "debt_to_equity": 1.0}},
        {"symbol": "OK2", "sector_name": "FMCG", "fundamental_factors": {"roe": 0.25, "debt_to_equity": 0.2}},
    ]
    cg = critic_fiduciary_audit_tool(
        clean_cands,
        capital=100000,
        risk_category="moderate",
        iteration=1,
        max_rework_count=2,
        governance_flags=[{
            "symbols": ["GOVBAD"],
            "severity": "CRITICAL",
            "risk_category": "REGULATORY_FRAUD",
            "headline": "Exchange investigation opened",
            "auto_exclude_recommended": True,
        }],
    )
    assert cg.decision == "REWORK_REQUIRED"
    assert "GOVBAD" in cg.removable_tickers


def test_stock_why_raises_for_missing_symbol(db_session):
    """Verifies requesting a Stock-Why explanation for a symbol absent from the portfolio raises ValueError."""
    user = AppUser(user_id=uuid.uuid4(), identity_provider="local", identity_subject=f"sub-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:8]}@example.com", account_status="active")
    db_session.add(user)
    db_session.flush()
    port = InvestorPortfolio(portfolio_id=uuid.uuid4(), user_id=user.user_id, portfolio_name="Test P", portfolio_status="active")
    db_session.add(port)
    db_session.flush()
    from backend.models import StrategyDefinition, StrategyVersion, PortfolioGenerationRequest
    sd = StrategyDefinition(strategy_id=uuid.uuid4(), strategy_code=f"ST-{uuid.uuid4().hex[:6]}", strategy_name="S")
    db_session.add(sd)
    db_session.flush()
    sv = StrategyVersion(strategy_version_id=uuid.uuid4(), strategy_id=sd.strategy_id, version_label="v1", optimizer_name="slsqp")
    db_session.add(sv)
    db_session.flush()
    req = PortfolioGenerationRequest(generation_request_id=uuid.uuid4(), portfolio_id=port.portfolio_id, user_id=user.user_id, request_type="create", request_status="succeeded", requested_amount=Decimal("100000"))
    db_session.add(req)
    db_session.flush()
    pv = PortfolioVersion(portfolio_version_id=uuid.uuid4(), portfolio_id=port.portfolio_id, generation_request_id=req.generation_request_id, strategy_version_id=sv.strategy_version_id, version_number=1, investment_amount=Decimal("100000"))
    db_session.add(pv)
    db_session.flush()

    with pytest.raises(ValueError, match="not present"):
        generate_stock_why_explanation(port.portfolio_id, pv.portfolio_version_id, "MISSINGXYZ", user_id=user.user_id, db=db_session)


def test_llm_governance_model_pricing_and_excluded_securities_alias():
    """Verifies model token rates differ by model, cost basis is disclosed, and excluded_securities maps to excluded_instruments."""
    r_h = _estimate_token_rates("gemini-4-hydrogen")
    r_f = _estimate_token_rates("gemini-1.5-flash")
    assert r_h != r_f
    assert llm_governance.get_status()["cost_estimation_basis"] == "ESTIMATED_MODEL_TARIFF_USD_NOT_INVOICE"

    prefs = PortfolioPreferences(excluded_securities=["TCS", "INFY"])
    assert set(prefs.excluded_instruments) == {"TCS", "INFY"}


def test_reconcile_universe_reports_dynamic_status(db_session):
    """Verifies universe reconciliation returns a dynamic status without a hardcoded exchange reference field."""
    res = reconcile_universe_against_exchanges(db_session)
    assert res["reconciliation_status"] in ("LIVE_SYNC_ALIGNED", "PARTIAL_FALLBACK_REFERENCE", "REQUIRES_SYNC")
    assert "authoritative_exchange_reference" not in res


def test_thinking_level_no_warning_and_holding_schema_defaults_none():
    """Verifies XHIGH thinking level maps cleanly to HIGH without warnings and optional holding metrics default to None."""
    import warnings
    from decimal import Decimal
    from types import SimpleNamespace
    from backend.schemas import PortfolioHoldingItem
    from backend.services.llm_governance import build_chat_gemini_llm

    cfg = SimpleNamespace(
        llm_model="gemini-4-hydrogen",
        llm_thinking_level="XHIGH",
        llm_timeout_seconds=10.0,
        llm_max_retries=1,
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        llm = build_chat_gemini_llm(cfg, "AIzaSyDummyTestKeyLongEnoughForGate")
    assert llm.thinking_config == {"thinking_level": "HIGH"}
    assert not any("XHIGH" in str(w.message) for w in caught)

    item = PortfolioHoldingItem(
        security_id=uuid.uuid4(),
        symbol="DEMO",
        security_name="Demo Corp",
        sector_name="General",
        target_weight_pct=10.0,
        target_amount=Decimal("10000"),
        shares_quantity=10,
        latest_price=Decimal("1000"),
        decision_reason="Unit check",
    )
    assert item.pe_ratio is None and item.roe_pct is None and item.beta is None and item.debt_to_equity is None


def test_nlp_extractor_uses_native_json_schema_when_available():
    """Verifies chunk extraction uses LangChain structured output with the native json_schema method when supported."""
    from unittest.mock import MagicMock, patch
    from langchain_google_genai import ChatGoogleGenerativeAI
    from backend.portfolio_engine import nlp_profile_extractor as npe

    llm_governance.reset()
    fake_raw = MagicMock()
    fake_raw.usage_metadata = {"input_tokens": 50, "output_tokens": 25}
    fake_parsed = npe._LLMExtractionPayload(initial_lump_sum=300000.0, horizon_months=60)
    fake_runner = MagicMock()
    fake_runner.invoke.return_value = {"raw": fake_raw, "parsed": fake_parsed, "parsing_error": None}

    real_shape_llm = ChatGoogleGenerativeAI(
        model="gemini-4-hydrogen",
        google_api_key="AIzaSyDummyTestKeyLongEnoughForGate",
        thinking_config={"thinking_level": "HIGH"},
    )
    with (
        patch.object(npe, "get_llm", return_value=real_shape_llm),
        patch.object(ChatGoogleGenerativeAI, "with_structured_output", return_value=fake_runner) as mock_wso,
    ):
        validated, err, model = npe._invoke_llm_for_chunk("Invest 3 lakh for 5 years")
    assert err is None
    assert model == "gemini-4-hydrogen"
    assert validated is not None and validated.initial_lump_sum == 300000.0
    mock_wso.assert_called_once()
    assert mock_wso.call_args.kwargs.get("method") == "json_schema"
    llm_governance.reset()
