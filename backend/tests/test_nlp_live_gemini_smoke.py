"""
Separate Live Gemini Integration Smoke & Curated Benchmark Accuracy Suite.
Verifies live configured Gemini 4 Hydrogen extraction (when GEMINI_API_KEY is available)
with strict schema validation, non-inference, and sector false-positive defense.
"""

from __future__ import annotations

import os
import pytest

from backend.config import settings
from backend.schemas.nlp_profile import RiskCategoryEnum
from backend.portfolio_engine.nlp_profile_extractor import extract_investor_profile_nlp
from backend.services.llm_governance import llm_governance


def _has_live_gemini_key() -> bool:
    """Returns True when a real non-placeholder Gemini API key is configured in settings or the environment."""
    key = getattr(settings, "gemini_api_key", None) or os.environ.get("GEMINI_API_KEY")
    return bool(key and key != "your_gemini_api_key_here" and len(key) > 15)


@pytest.mark.skipif(not _has_live_gemini_key(), reason="GEMINI_API_KEY not configured for live integration smoke test.")
def test_live_gemini_screenshot_4_no_hallucinated_sectors_or_goals():
    """
    Live integration check reproducing the exact user screenshot 4 prompt against Gemini:
    'I am a 29-year-old software architect with ₹3,50,000 to invest for 5 years.
     I have a moderate risk appetite and a full 9-month emergency fund in bank FDs..'
    Verifies neither Gemini nor backend fabricates IT/Financial Services sectors or invented goals.
    """
    llm_governance.reset()
    prompt = (
        "I am a 29-year-old software architect with ₹3,50,000 to invest for 5 years. "
        "I have a moderate risk appetite and a full 9-month emergency fund in bank FDs.."
    )
    prof = extract_investor_profile_nlp(prompt)
    assert prof.capital.initial_lump_sum == 350_000.0
    assert prof.horizon_months == 60
    assert prof.risk.assessed_risk_category == RiskCategoryEnum.MODERATE
    assert prof.risk.emergency_fund_status == "full"
    assert prof.preferences.preferred_sectors == []
    assert prof.preferences.excluded_sectors == []
    assert prof.goals == []
    assert prof.experience.experience_level == "unspecified"
    llm_governance.reset()
