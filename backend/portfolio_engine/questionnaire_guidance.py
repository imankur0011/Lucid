"""
This file supplies experience-level guidance for Lucid's five canonical risk questions.
It keeps scoring rules identical across all users while tailoring examples and wording
for beginner, intermediate, and experienced Indian retail investors.
"""

from typing import Dict, Optional

VALID_EXPERIENCE_TIERS = ("beginner", "intermediate", "experienced")

TIER_LABELS: Dict[str, str] = {
    "beginner": "Beginner (Plain-English Examples)",
    "intermediate": "Intermediate (Mutual Fund & SIP Context)",
    "experienced": "Experienced (Valuation & Drawdown Context)",
}

# Canonical scoring pillars stay identical across all tiers; only explanation,
# concrete Indian rupee examples, and framing adapt to investor familiarity.
QUESTION_GUIDANCE_BY_CODE: Dict[str, Dict[str, Dict[str, str]]] = {
    "INVESTMENT_HORIZON": {
        "beginner": {
            "audience_label": TIER_LABELS["beginner"],
            "helper_text": "Think about when you will actually need to withdraw this money for a goal like a wedding, home, or fee.",
            "example_text": "Example: If you may need the money within 1 year, a short-term stock dip can force you to sell at a loss. Over 5+ years, companies have time to recover.",
            "why_we_ask": "Short horizons (<1 year) cap your portfolio at Conservative to protect near-term cash needs.",
        },
        "intermediate": {
            "audience_label": TIER_LABELS["intermediate"],
            "helper_text": "Matches your holding period to equity market cycles—similar to choosing between short-duration debt funds and flexi-cap SIPs.",
            "example_text": "Example: 3–5 years spans a typical earnings cycle; 5+ years lets compounding and LTCG tax efficiency work in your favor.",
            "why_we_ask": "Horizon is a primary Risk Capacity input (20% weight) with a hard cap below 1 year.",
        },
        "experienced": {
            "audience_label": TIER_LABELS["experienced"],
            "helper_text": "Calibrates acceptable equity drawdown recovery window relative to expected holding duration.",
            "example_text": "Example: Horizons <12m introduce high sequence-of-returns risk; 5+ year windows better absorb 15–25% index drawdowns and regime rotations.",
            "why_we_ask": "Risk Capacity input (20% weight); horizons <=1y enforce a Conservative ceiling.",
        },
    },
    "PRIMARY_OBJECTIVE": {
        "beginner": {
            "audience_label": TIER_LABELS["beginner"],
            "helper_text": "Decides whether safety matters more than fast growth—like choosing between a calm FD-style goal and long-term wealth building.",
            "example_text": "Example: 'Capital preservation' favors steadier companies with smaller swings; 'Balanced growth' aims higher with manageable ups and downs.",
            "why_we_ask": "Captures what you want this money to do so we do not push high-risk stocks for a safety-first goal.",
        },
        "intermediate": {
            "audience_label": TIER_LABELS["intermediate"],
            "helper_text": "Aligns direct-equity style with your goal—similar to picking dividend/value vs balanced vs pure-growth mutual fund categories.",
            "example_text": "Example: Regular income favors stable cash-flow dividend payers; balanced growth mixes compounders with defensive sectors.",
            "why_we_ask": "Measures Risk Tolerance (25% weight) and guides objective alignment across sectors.",
        },
        "experienced": {
            "audience_label": TIER_LABELS["experienced"],
            "helper_text": "Sets the utility trade-off between expected excess return over the India 10Y G-Sec yield (Rf) and portfolio variance.",
            "example_text": "Example: Aggressive growth widens the SLSQP target volatility corridor; capital preservation tilts toward lower-beta, low-leverage compounders.",
            "why_we_ask": "Primary Risk Tolerance input (25% weight); still bounded by verified Risk Capacity.",
        },
    },
    "MARKET_DOWNTURN_REACTION": {
        "beginner": {
            "audience_label": TIER_LABELS["beginner"],
            "helper_text": "Stock prices move down before recovering—this checks how you would feel watching temporary losses on screen.",
            "example_text": "Example: If you invest ₹1,00,000 and the market drops 20%, your portfolio temporarily shows ₹80,000 even if the companies are still healthy.",
            "why_we_ask": "Selling in panic locks in permanent losses; your honest comfort level prevents taking more swings than you can handle.",
        },
        "intermediate": {
            "audience_label": TIER_LABELS["intermediate"],
            "helper_text": "Gauges behavioral resilience during a broad correction—just like continuing vs pausing SIPs during a Nifty pullback.",
            "example_text": "Example: A 20% 3-month drop tests whether you can hold through earnings recovery or prefer lower-volatility stocks.",
            "why_we_ask": "Core behavioral Risk Tolerance input (25% weight) used to align drawdown exposure.",
        },
        "experienced": {
            "audience_label": TIER_LABELS["experienced"],
            "helper_text": "Assesses realized peak-to-trough drawdown discipline and willingness to deploy capital on valuation compression.",
            "example_text": "Example: A -20% quarterly index drawdown often expands forward earnings yield; answer based on actual past behavior, not theory.",
            "why_we_ask": "Behavioral Risk Tolerance input (25% weight); cannot override Risk Capacity caps.",
        },
    },
    "INVESTMENT_KNOWLEDGE": {
        "beginner": {
            "audience_label": TIER_LABELS["beginner"],
            "helper_text": "Being new to stocks is completely fine—it tells Lucid to explain things simply and add an extra safety cushion.",
            "example_text": "Example: If you have mostly used FDs, savings accounts, or PPF, choose Beginner. Lucid will automatically keep risk capped at Moderate or lower.",
            "why_we_ask": "Protects new investors from being placed in aggressive, volatile stock baskets too early.",
        },
        "intermediate": {
            "audience_label": TIER_LABELS["intermediate"],
            "helper_text": "Distinguishes mutual-fund/SIP familiarity from analyzing individual NSE/BSE company stocks directly.",
            "example_text": "Example: If you understand index benchmarks, diversification, and SIPs—but rarely read company balance sheets—choose Intermediate.",
            "why_we_ask": "Contributes to knowledge assessment (15% weight) without distorting emotional risk tolerance.",
        },
        "experienced": {
            "audience_label": TIER_LABELS["experienced"],
            "helper_text": "Confirms comfort with single-stock idiosyncratic risk, financial ratios (ROE, D/E, P/E), and volatility metrics.",
            "example_text": "Example: Choose Experienced only if you actively evaluate direct equities, earnings quality, beta, and sector concentration.",
            "why_we_ask": "Knowledge pillar (15% weight); lifts the beginner Moderate ceiling only when capacity also supports higher risk.",
        },
    },
    "EMERGENCY_FUND_BUFFER": {
        "beginner": {
            "audience_label": TIER_LABELS["beginner"],
            "helper_text": "Before buying stocks, keep everyday emergency cash safely in a bank account or FD for unexpected bills or job gaps.",
            "example_text": "Example: If your monthly rent, food, and bills total ₹30,000, a 6-month reserve is ₹1,80,000 kept outside the stock market.",
            "why_we_ask": "Without an emergency cushion, Lucid caps your risk at Conservative so you are less likely to sell stocks in an emergency.",
        },
        "intermediate": {
            "audience_label": TIER_LABELS["intermediate"],
            "helper_text": "Checks liquid safety reserves held outside equities (savings, sweep-in FDs, or liquid/overnight funds).",
            "example_text": "Example: At least 6 months of core household expenses kept liquid ensures SIPs or direct holdings remain untouched during shocks.",
            "why_we_ask": "Hard Risk Capacity guardrail (15% weight); zero reserve strictly caps portfolio at Conservative.",
        },
        "experienced": {
            "audience_label": TIER_LABELS["experienced"],
            "helper_text": "Verifies unencumbered liquidity buffer separating essential liabilities from mark-to-market equity capital.",
            "example_text": "Example: Full reserve (6+ months in liquid instruments) prevents forced liquidation during correlated equity drawdowns.",
            "why_we_ask": "Risk Capacity guardrail (15% weight); missing liquidity reserve enforces Rank <= 2 (Conservative).",
        },
    },
}


def normalize_experience_tier(experience_level: Optional[str]) -> Optional[str]:
    """Normalizes an incoming experience or knowledge label to beginner, intermediate, or experienced."""
    if not experience_level:
        return None
    val = experience_level.strip().lower()
    if val in ("beginner", "basic", "novice"):
        return "beginner"
    if val == "intermediate":
        return "intermediate"
    if val in ("experienced", "advanced"):
        return "experienced"
    return None


def get_guidance_by_tier(question_code: Optional[str]) -> Dict[str, Dict[str, str]]:
    """Returns all three experience-tier guidance entries for a canonical risk question code."""
    if not question_code:
        return {}
    return QUESTION_GUIDANCE_BY_CODE.get(question_code.upper(), {})


def get_experience_guidance(
    question_code: Optional[str], experience_level: Optional[str]
) -> Optional[Dict[str, str]]:
    """Returns tailored guidance for a single question code and normalized investor experience tier."""
    tier = normalize_experience_tier(experience_level)
    if not tier:
        return None
    return get_guidance_by_tier(question_code).get(tier)
