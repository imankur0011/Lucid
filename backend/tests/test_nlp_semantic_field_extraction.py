"""
Comprehensive Regression & Evaluation Suite for Semantic Numerical & Field Extraction (NLP).
Tests all 35 required scenarios across:
- Basic age & date-of-birth expressions (Cases 1-7)
- Explicit investment horizon & target calendar year expressions (Cases 8-12)
- Combined multi-number semantic separation (Cases 13-17)
- Ambiguous & conflicting durations/tokens (Cases 18-23)
- Stale-state replacement, retry, concurrency & confirmed-profile isolation (Cases 24-28)
- Cross-field semantic guardrails against hallucinated/malicious LLM outputs (Cases 29-35)
- Section 12 Representative Multi-Tier Precision & Recall Evaluation Matrix
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import time
from unittest.mock import MagicMock, patch
import uuid

from fastapi.testclient import TestClient
import pytest

from backend.auth.dependencies import create_access_token
from backend.database import SessionLocal
from backend.main import app
from backend.models import AppUser, UserProfile
from backend.portfolio_engine.nlp_normalizers import (
    extract_investment_horizon_detailed,
    extract_personal_details,
    parse_indian_currency_amount,
    parse_investment_horizon,
)
from backend.portfolio_engine.nlp_profile_extractor import (
    deterministic_extract_investor_profile,
    extract_investor_profile_nlp,
)
from backend.schemas.nlp_profile import (
    FieldCompletenessStatus,
    RiskCategoryEnum,
)


client = TestClient(app)


def _create_isolated_user(prefix: str = "sem_nlp") -> tuple[uuid.UUID, dict]:
    """Creates an isolated test user with a beginner profile and returns its ID and Bearer auth headers."""
    uid = uuid.uuid4()
    db = SessionLocal()
    try:
        email = f"{prefix}_{uid.hex[:8]}@lucid.test"
        user = AppUser(
            user_id=uid,
            identity_provider="test-nlp-semantic",
            identity_subject=f"{prefix}-{uid}",
            email=email,
            account_status="active",
        )
        db.add(user)
        db.flush()
        db.add(
            UserProfile(
                user_id=uid,
                version_number=1,
                display_name="Semantic Test Investor",
                country_code="IN",
                preferred_currency="INR",
                investment_experience="beginner",
                investment_knowledge_level="basic",
            )
        )
        db.commit()
    finally:
        db.close()
    token = create_access_token(user_id=uid, email=email)
    return uid, {"Authorization": f"Bearer {token}"}


# ==============================================================================
# CASES 1-7: Basic Age Expressions (Horizon MUST remain None)
# ==============================================================================


@pytest.mark.parametrize(
    "case_id,prompt,exp_age,exp_range,exp_occ",
    [
        (1, "I am 29 years old.", 29, None, None),
        (2, "I am a 29-year-old software architect.", 29, None, "software architect"),
        (3, "My age is 35.", 35, None, None),
        (4, "I am currently 42.", 42, None, None),
        (5, "I just turned 30.", 30, None, None),
        (6, "I was born in 1997.", datetime.now(timezone.utc).year - 1997, None, None),
        (7, "I am in my late twenties.", None, "late twenties", None),
    ],
)
def test_cases_01_to_07_age_never_becomes_horizon(case_id, prompt, exp_age, exp_range, exp_occ):
    """Verifies age, birth-year, and age-range statements never leak into investment horizon or capital."""
    prof = deterministic_extract_investor_profile(prompt)
    assert prof.personal_details.age == exp_age, f"Case {case_id} age mismatch"
    assert prof.personal_details.age_range_label == exp_range, f"Case {case_id} range mismatch"
    if exp_occ:
        assert prof.personal_details.occupation == exp_occ
    assert prof.horizon_months is None, f"Case {case_id} leaked age into horizon_months={prof.horizon_months}"
    assert prof.effective_investable_capital() is None
    assert prof.risk.assessed_risk_category == RiskCategoryEnum.UNASSESSED
    assert prof.eligible_for_portfolio_generation is False
    if exp_age is not None:
        assert prof.field_evidence["age"].source_span is not None


def test_additional_age_phrases_from_spec():
    """Verifies varied age and date-of-birth phrasings populate age without leaking into horizon or sector preferences."""
    # Exact phrases enumerated in Sections 4.1 & 4.3
    for text, exp_age in [
        ("I am 29.", 29),
        ("I am currently aged 29.", 29),
        ("I will turn 30 next year.", 29),
        ("I am 29 years of age.", 29),
        ("My date of birth is 12 May 1997.", datetime.now(timezone.utc).year - 1997 - (1 if (datetime.now(timezone.utc).month, datetime.now(timezone.utc).day) < (5, 12) else 0)),
        ("I am 35 and work in IT.", 35),
        ("I am 42 years old and married.", 42),
        ("I am a 25-year-old beginner investor.", 25),
    ]:
        prof = deterministic_extract_investor_profile(text)
        assert prof.personal_details.age == exp_age
        assert prof.horizon_months is None, f"Horizon leaked on {text!r}"
        # "I am 35 and work in IT." must never infer Information Technology sector preference
        assert prof.preferences.preferred_sectors == []


# ==============================================================================
# CASES 8-12: Explicit Investment Horizon & Calendar Target Year
# ==============================================================================


def test_cases_08_to_12_explicit_investment_horizon():
    """Verifies explicit horizon durations and target calendar years map to horizon_months with source evidence."""
    curr_yr = datetime.now(timezone.utc).year
    expected_2035_months = (2035 - curr_yr) * 12

    cases = [
        ("I want to invest for 5 years.", 60, "for 5 years"),
        ("I plan to remain invested for 10 years.", 120, "remain invested for 10 years"),
        ("My investment horizon is 7 years.", 84, "horizon is 7 years"),
        ("I need this money after 3 years.", 36, "need this money after 3 years"),
        ("I plan to invest until 2035.", expected_2035_months, "until 2035"),
    ]
    for prompt, exp_months, span_sub in cases:
        prof = deterministic_extract_investor_profile(prompt)
        assert prof.horizon_months == exp_months, f"Failed for {prompt!r}"
        assert prof.effective_investable_capital() is None, f"Calendar year or duration leaked into capital for {prompt!r}"
        h_ev = prof.field_evidence["investment_horizon"]
        assert h_ev.source_span and span_sub in h_ev.source_span.lower()


# ==============================================================================
# CASES 13-17: Combined Multi-Number Semantic Separation
# ==============================================================================


def test_cases_13_to_17_and_section_8_multi_number_inputs():
    """Verifies multi-number inputs separate age, experience years, income, contributions, goals, and horizon cleanly."""
    # Case 13
    p13 = deterministic_extract_investor_profile("I am 29 and want to invest for 10 years.")
    assert p13.personal_details.age == 29
    assert p13.horizon_months == 120

    # Case 14
    p14 = deterministic_extract_investor_profile("I am 35 and have ₹3 lakh to invest for 5 years.")
    assert p14.personal_details.age == 35
    assert p14.capital.initial_lump_sum == 300_000.0
    assert p14.horizon_months == 60

    # Case 15: experience duration vs horizon
    p15 = deterministic_extract_investor_profile("I am 40 with 5 years of investment experience and a 15-year investment horizon.")
    assert p15.personal_details.age == 40
    assert p15.experience.experience_years == 5.0
    assert p15.experience.experience_level == "experienced"
    assert p15.horizon_months == 180

    p_exp_only = deterministic_extract_investor_profile("I have 3 years of stock-market experience and want to invest for 12 years.")
    assert p_exp_only.experience.experience_years == 3.0
    assert p_exp_only.horizon_months == 144

    # Case 16: income vs monthly investment vs horizon
    p16 = deterministic_extract_investor_profile("I earn ₹1.5 lakh monthly and invest ₹20,000 for the next 10 years.")
    assert p16.capital.monthly_income == 150_000.0
    assert p16.capital.monthly_contribution == 20_000.0
    assert p16.horizon_months == 120

    # Case 17: age + target retirement age + retirement goal (horizon NOT auto-confirmed)
    p17 = deterministic_extract_investor_profile("I am 28, want to retire at 50, and need the money for retirement.")
    assert p17.personal_details.age == 28
    assert p17.personal_details.target_retirement_age == 50
    assert p17.personal_details.potential_retirement_horizon_years == 22.0
    assert any(g.goal_type == "retirement" for g in p17.goals)
    assert p17.horizon_months is None

    # Section 8 Example 4 & Example 5
    ex4 = deterministic_extract_investor_profile("I am 29, want to retire at 50, and want to invest ₹5 lakh.")
    assert ex4.personal_details.age == 29
    assert ex4.personal_details.target_retirement_age == 50
    assert ex4.capital.initial_lump_sum == 500_000.0
    assert ex4.horizon_months is None

    ex5 = deterministic_extract_investor_profile(
        "I am 40 years old. I need ₹20 lakh for my child's education after 8 years. I can invest ₹15,000 monthly."
    )
    assert ex5.personal_details.age == 40
    assert ex5.capital.initial_lump_sum is None
    assert ex5.capital.monthly_contribution == 15_000.0
    assert ex5.horizon_months == 96
    assert any(g.goal_type == "child_education" and g.target_amount == 2_000_000.0 and g.horizon_months == 96 for g in ex5.goals)

    # Section 4.4 derived goal age ("when I turn 40")
    ex_turn = deterministic_extract_investor_profile("I am 29 and will need this investment when I turn 40.")
    assert ex_turn.personal_details.age == 29
    assert ex_turn.personal_details.goal_target_age == 40
    assert ex_turn.derived_horizon_months == 132
    assert ex_turn.horizon_months is None
    assert ex_turn.capital.initial_lump_sum is None
    assert ex_turn.field_evidence["investment_horizon"].status == FieldCompletenessStatus.DERIVED
    assert ex_turn.field_evidence["investment_horizon"].requires_confirmation is True

    # Cross-field consistency: identical digits with genuinely independent evidence ("I am 29 years old ... invest for 29 years")
    same_num = deterministic_extract_investor_profile("I am 29 years old and want to invest for 29 years.")
    assert same_num.personal_details.age == 29
    assert same_num.horizon_months == 348
    assert same_num.field_evidence["age"].source_span == "I am 29 years old"
    assert "29 years" in (same_num.field_evidence["investment_horizon"].source_span or "")
    assert same_num.field_evidence["age"].source_span != same_num.field_evidence["investment_horizon"].source_span


# ==============================================================================
# CASES 18-23: Ambiguity & Clarification Tests
# ==============================================================================


@pytest.mark.parametrize(
    "case_id,prompt,expect_horizon_none,expect_cap_none",
    [
        (18, "I am 29 and planning long-term investments.", True, True),
        (19, "I am 29 with a target of 50.", True, True),
        (20, "I want to invest for a few years.", True, True),
        (21, "I am investing for my retirement.", True, True),
        (22, "I have five years available.", True, True),
        (23, "I am 29, five, and want to invest.", True, True),
    ],
)
def test_cases_18_to_23_ambiguous_fields_remain_unresolved(case_id, prompt, expect_horizon_none, expect_cap_none):
    """Verifies vague or ambiguous time and number phrases leave horizon and capital unresolved and request clarification."""
    prof = deterministic_extract_investor_profile(prompt)
    assert (prof.horizon_months is None) is expect_horizon_none, f"Case {case_id} leaked horizon"
    assert (prof.effective_investable_capital() is None) is expect_cap_none, f"Case {case_id} leaked capital"
    assert prof.eligible_for_portfolio_generation is False
    assert len(prof.clarification_items) >= 1


# ==============================================================================
# CASES 24-28: Stale-State Regressions for Age/Horizon + Manual Edit Lock
# ==============================================================================


def test_cases_24_to_28_stale_age_horizon_api_and_manual_locks():
    """Verifies API draft replacement, failed-call cleanup, revision concurrency, and manual edit locks protect age and horizon."""
    _, headers = _create_isolated_user("sem_stale")

    # Test 24 & 25: Mocked old/wrong 29-year horizon is never kept after input removes horizon (and even if mocked LLM tries to emit it!)
    with patch("backend.portfolio_engine.nlp_profile_extractor.get_llm", return_value=None):
        r1 = client.post(
            "/api/v1/profile/extract-from-text",
            headers=headers,
            json={"text": "I am a 29-year-old software architect with ₹3,50,000 to invest for 5 years.", "input_revision": 1},
        ).json()
        assert r1["extracted_profile"]["horizon_months"] == 60
        assert r1["extracted_profile"]["personal_details"]["age"] == 29

        r2 = client.post(
            "/api/v1/profile/extract-from-text",
            headers=headers,
            json={"text": "I am a 29-year-old software architect.", "input_revision": 2},
        ).json()
        assert r2["extracted_profile"]["personal_details"]["age"] == 29
        assert r2["extracted_profile"]["personal_details"]["occupation"] == "software architect"
        assert r2["extracted_profile"]["horizon_months"] is None
        assert r2["extracted_profile"]["investment_amount"] is None
        assert r2["eligible_for_portfolio_generation"] is False

    # Test 26: Failed second analysis supersedes active draft cleanly (cannot display first result as latest)
    fail_llm = MagicMock()
    fail_llm.model = "gemini-4-hydrogen"
    fail_llm.invoke.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
    with patch("backend.portfolio_engine.nlp_profile_extractor.get_llm", return_value=fail_llm):
        r_fail = client.post(
            "/api/v1/profile/extract-from-text",
            headers=headers,
            json={"text": "I am 35 and want to invest ₹2 lakh for 5 years.", "input_revision": 3, "require_llm": True},
        )
    assert r_fail.status_code == 503
    assert client.get("/api/v1/profile/drafts/latest", headers=headers).status_code == 404

    # Test 27: Concurrent older response (rev 4 slower) cannot overwrite newer extraction (rev 5)
    def _conc_dispatch(text_val: str, *args, **kwargs):
        """Delays the first extraction call to verify stale concurrent responses are rejected."""
        time.sleep(0.18 if "29-year-old" in text_val else 0.01)
        return deterministic_extract_investor_profile(text_val)

    with patch("backend.api.v1.profile.extract_investor_profile_nlp", side_effect=_conc_dispatch):
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_old = pool.submit(
                lambda: client.post(
                    "/api/v1/profile/extract-from-text",
                    headers=headers,
                    json={"text": "I am a 29-year-old software architect", "request_id": "sem-old", "input_revision": 4},
                )
            )
            f_new = pool.submit(
                lambda: (
                    time.sleep(0.02),
                    client.post(
                        "/api/v1/profile/extract-from-text",
                        headers=headers,
                        json={"text": "I am 35 years old and want to invest ₹5 lakh for 7 years.", "request_id": "sem-new", "input_revision": 5},
                    ),
                )[1]
            )
            assert f_old.result().status_code == 200
            assert f_new.result().status_code == 200

    latest = client.get("/api/v1/profile/drafts/latest", headers=headers).json()
    assert latest["input_revision"] == 5
    assert latest["extracted_profile"]["horizon_months"] == 84

    # Test 28 & Section 10 Manual Edit Lock: manually corrected field stays protected on follow-up
    edited = client.post(
        "/api/v1/profile/extract-from-text",
        headers=headers,
        json={
            "text": "Apply manual horizon",
            "analysis_mode": "continue",
            "base_draft_id": latest["draft_id"],
            "structured_overrides": {"horizon_months": 120, "mark_manual": True},
            "input_revision": 6,
        },
    ).json()
    assert edited["extracted_profile"]["horizon_months"] == 120
    assert "investment_horizon" in edited["extracted_profile"]["manually_corrected_fields"]

    # Follow-up text trying to suggest a different horizon retains manually locked 120m + emits warning
    with patch("backend.portfolio_engine.nlp_profile_extractor.get_llm", return_value=None):
        follow_conflict = client.post(
            "/api/v1/profile/extract-from-text",
            headers=headers,
            json={
                "text": "Actually for 3 years, with full 6-month emergency reserve and moderate risk, beginner, wealth creation.",
                "followup_text": "Actually for 3 years, with full 6-month emergency reserve and moderate risk, beginner, wealth creation.",
                "analysis_mode": "continue",
                "base_draft_id": edited["draft_id"],
                "input_revision": 7,
            },
        ).json()
    assert follow_conflict["extracted_profile"]["horizon_months"] == 120
    assert any("manually edited time horizon" in w.lower() for w in follow_conflict["validation_warnings"])

    # Confirmed saved profile remains 'beginner' until confirm
    saved_before = client.get("/api/v1/profile", headers=headers).json()
    assert saved_before["investment_experience"] == "beginner"


# ==============================================================================
# CASES 29-35: Semantic Rules + Guarding Malicious / Misclassifying LLM Outputs
# ==============================================================================


def test_cases_29_to_35_and_mocked_llm_semantic_guards():
    """Verifies cross-field guards block misclassified LLM age, salary, retirement age, and goal numbers while preserving approximate horizons."""
    # Mocked LLM returning catastrophic misclassification: age=29 -> horizon_months=348, initial_lump_sum=29
    bad_llm = MagicMock()
    bad_llm.model = "gemini-4-hydrogen"
    bad_resp = MagicMock()
    bad_resp.content = (
        '{"age": 29, "occupation": "software architect", "horizon_months": 348, '
        '"initial_lump_sum": 29.0, "experience_level": "experienced", '
        '"source_spans": {"horizon_months": "29-year-old", "age": "29-year-old"}}'
    )
    bad_llm.invoke.return_value = bad_resp

    with patch("backend.portfolio_engine.nlp_profile_extractor.get_llm", return_value=bad_llm):
        guarded = extract_investor_profile_nlp("I am a 29-year-old software architect.")

    # Cases 29 & Cross-field LLM guards: Age never becomes horizon, capital, or experience!
    assert guarded.personal_details.age == 29
    assert guarded.personal_details.occupation == "software architect"
    assert guarded.horizon_months is None
    assert guarded.effective_investable_capital() is None
    assert guarded.experience.experience_level == "unspecified"
    assert any("rejected ungrounded llm horizon" in w.lower() for w in guarded.validation_warnings)

    # Case 30: Salary never becomes investment amount
    p30 = deterministic_extract_investor_profile("My monthly salary is ₹1.5 lakh and I work as a manager.")
    assert p30.capital.monthly_income == 150_000.0
    assert p30.effective_investable_capital() is None

    # Case 31: Retirement age never auto-confirms horizon_months even when mocked LLM emits 264
    ret_llm = MagicMock()
    ret_llm.model = "gemini-4-hydrogen"
    ret_resp = MagicMock()
    ret_resp.content = '{"age": 28, "target_retirement_age": 50, "horizon_months": 264, "source_spans": {"horizon_months": "retire at 50"}}'
    ret_llm.invoke.return_value = ret_resp
    with patch("backend.portfolio_engine.nlp_profile_extractor.get_llm", return_value=ret_llm):
        p31 = extract_investor_profile_nlp("I am 28 and want to retire at 50.")
    assert p31.personal_details.target_retirement_age == 50
    assert p31.horizon_months is None

    # Case 32: Investment amount never becomes income
    p32 = deterministic_extract_investor_profile("I have ₹3.5 lakh to invest for 5 years.")
    assert p32.capital.initial_lump_sum == 350_000.0
    assert p32.capital.monthly_income is None
    assert p32.capital.annual_income is None

    # Case 33: Goal target amount cannot become initial lump sum
    p33 = deterministic_extract_investor_profile("I need ₹20 lakh for my child's education after 8 years.")
    assert p33.capital.initial_lump_sum is None
    assert any(g.target_amount == 2_000_000.0 for g in p33.goals)

    # Case 34: Month and year units normalize properly
    assert parse_investment_horizon("Investing for 18 months") == 18
    assert parse_investment_horizon("I want to invest for 1.5 years") == 18
    assert parse_investment_horizon("Invest for two point five years") == 30
    assert parse_investment_horizon("I have a 15-year investment horizon") == 180

    # Case 35: Approximate periods retain approximate metadata
    p35 = deterministic_extract_investor_profile("I want to invest ₹2 lakh for around 5 years.")
    assert p35.horizon_months == 60
    assert p35.horizon_is_approximate is True
    assert p35.field_evidence["investment_horizon"].is_approximate is True
    assert "around 5 years" in (p35.field_evidence["investment_horizon"].source_span or "").lower()


# ==============================================================================
# SECTION 12: Multi-Tier Evaluation Dataset & Field-Level Precision / Recall
# ==============================================================================


def test_section_12_representative_dataset_precision_and_recall():
    """
    Evaluates diverse investor prompts across beginners, experienced investors,
    financial professionals, personal-only, amount-only, multi-number, incomplete,
    and conflicting statements. Asserts strict 100% precision (0 false positives)
    and high recall across critical numerical fields.
    """
    dataset = [
        # (prompt, exp_dict)
        ("I am a 29-year-old software architect.", {"age": 29, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("My name is Anita and I am in my late twenties.", {"age": None, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I was born in 1997 and work as a doctor.", {"age": datetime.now(timezone.utc).year - 1997, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I have ₹5 lakh to invest.", {"age": None, "horizon": None, "cap": 500_000.0, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I am 35, earn ₹1.5 lakh per month, and can invest ₹25,000 monthly for 10 years.", {"age": 35, "horizon": 120, "cap": None, "mon_cap": 25_000.0, "income": 150_000.0, "exp_yrs": None}),
        ("I have 5 years of stock-market experience and want to invest for 12 years.", {"age": None, "horizon": 144, "cap": None, "mon_cap": None, "income": None, "exp_yrs": 5.0}),
        ("I am 40 years old. I need ₹20 lakh for my child's education after 8 years. I can invest ₹15,000 monthly.", {"age": 40, "horizon": 96, "cap": None, "mon_cap": 15_000.0, "income": None, "exp_yrs": None}),
        ("I am a fund manager aged 45 with 12 years of equity experience investing ₹25 lakh for 7 years.", {"age": 45, "horizon": 84, "cap": 2_500_000.0, "mon_cap": None, "income": None, "exp_yrs": 12.0}),
        ("I want to invest for a few years.", {"age": None, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I have five years available.", {"age": None, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I am 29 and planning long-term investments.", {"age": 29, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I am 29 and want to retire at 50.", {"age": 29, "horizon": None, "cap": None, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I plan to invest ₹4 lakh until 2035.", {"age": None, "horizon": (2035 - datetime.now(timezone.utc).year) * 12, "cap": 400_000.0, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I just turned 30 with ₹1,50,000 for 3 years and beginner experience.", {"age": 30, "horizon": 36, "cap": 150_000.0, "mon_cap": None, "income": None, "exp_yrs": None}),
        ("I earn ₹18 lakh annually and want maximum returns with zero risk.", {"age": None, "horizon": None, "cap": None, "mon_cap": None, "income": 150_000.0, "exp_yrs": None}),
    ]

    counts = {k: {"tp": 0, "fp": 0, "fn": 0} for k in ["age", "horizon", "cap", "mon_cap", "income", "exp_yrs"]}

    for prompt, exp in dataset:
        prof = deterministic_extract_investor_profile(prompt)
        actual = {
            "age": prof.personal_details.age,
            "horizon": prof.horizon_months,
            "cap": prof.capital.initial_lump_sum,
            "mon_cap": prof.capital.monthly_contribution,
            "income": prof.capital.monthly_income,
            "exp_yrs": prof.experience.experience_years,
        }
        for k, exp_v in exp.items():
            act_v = actual[k]
            if exp_v is None and act_v is not None:
                counts[k]["fp"] += 1
            elif exp_v is not None and act_v is None:
                counts[k]["fn"] += 1
            elif exp_v is not None and act_v is not None:
                if act_v == exp_v:
                    counts[k]["tp"] += 1
                else:
                    counts[k]["fp"] += 1

    # Strict Zero False-Positive Precision across every numerical field!
    for field, c in counts.items():
        precision = c["tp"] / max(1, c["tp"] + c["fp"])
        recall = c["tp"] / max(1, c["tp"] + c["fn"])
        assert c["fp"] == 0, f"False positive leaked on field '{field}': {c}"
        assert precision == 1.0, f"Field '{field}' precision < 1.0: {precision}"
        assert recall == 1.0, f"Field '{field}' recall < 1.0: {recall}"
