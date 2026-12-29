# What this file is for: Pure-Python helper rules that carefully pull Indian money amounts,
# investment horizons, sectors, personal details, goals, and stock preferences out of plain text.
"""
Deterministic Financial, Horizon, Sector, Constraint, and Personal Context Normalizers.
Strictly separates extraction of explicitly stated user facts from financial suitability inference.

Responsibilities:
- Indian currency, SIP/recurring frequency, salary vs investable capital, ranges, and invalid bounds.
- Explicit undecided / refused capital or horizon detection.
- Investment horizon parsing without confusing investor age.
- Sector preference & exclusion parsing with occupation/FD context masking, double negation,
  conditionals, subsector exceptions, explicit clearance, and chronological self-corrections.
- Existing holdings, preferred/excluded securities, quantitative constraints, and prompt-injection checks.
"""

from __future__ import annotations

from datetime import datetime, date, timezone
import re
from typing import Dict, Any, List, Optional, Tuple, Set

try:
    from backend.schemas.nlp_profile import (
        MAX_SUPPORTED_CAPITAL_INR,
        ExtractionStatus,
        FieldCompletenessStatus,
        ContributionType,
        ContributionFrequency,
        CapitalAvailabilityStatus,
        HorizonCategory,
        SectorPreferenceMode,
        ExtractedPersonalDetails,
        ExtractedCapitalDetails,
        ExtractedGoalItem,
        ExtractedExistingHolding,
        ExtractedSecurityPreference,
        ExtractedSectorConstraint,
        ConditionalConstraintItem,
        UnsupportedRequirementItem,
    )
    from backend.services.financial_number_parser import financial_number_parser, words_to_number
    from backend.services.company_resolution_service import company_resolution_service
except ImportError:
    from schemas.nlp_profile import (
        MAX_SUPPORTED_CAPITAL_INR,
        ExtractionStatus,
        FieldCompletenessStatus,
        ContributionType,
        ContributionFrequency,
        CapitalAvailabilityStatus,
        HorizonCategory,
        SectorPreferenceMode,
        ExtractedPersonalDetails,
        ExtractedCapitalDetails,
        ExtractedGoalItem,
        ExtractedExistingHolding,
        ExtractedSecurityPreference,
        ExtractedSectorConstraint,
        ConditionalConstraintItem,
        UnsupportedRequirementItem,
    )
    from services.financial_number_parser import financial_number_parser, words_to_number
    from services.company_resolution_service import company_resolution_service


CANONICAL_SECTORS: Dict[str, str] = {
    "information technology": "Information Technology",
    "technology": "Information Technology",
    "tech": "Information Technology",
    "software": "Information Technology",
    "it": "Information Technology",
    "financial services": "Financial Services",
    "finance": "Financial Services",
    "banking": "Financial Services",
    "banks": "Financial Services",
    "bank": "Financial Services",
    "nbfc": "Financial Services",
    "healthcare": "Healthcare & Pharmaceuticals",
    "pharma": "Healthcare & Pharmaceuticals",
    "pharmaceuticals": "Healthcare & Pharmaceuticals",
    "health": "Healthcare & Pharmaceuticals",
    "fmcg": "Fast Moving Consumer Goods",
    "consumer goods": "Fast Moving Consumer Goods",
    "consumer": "Fast Moving Consumer Goods",
    "energy": "Energy & Power",
    "oil": "Energy & Power",
    "petrochemicals": "Energy & Power",
    "power": "Energy & Power",
    "utilities": "Energy & Power",
    "renewable": "Renewable & Clean Energy",
    "renewables": "Renewable & Clean Energy",
    "renewable energy": "Renewable & Clean Energy",
    "green energy": "Renewable & Clean Energy",
    "clean energy": "Renewable & Clean Energy",
    "automobile": "Automobile & Ancillaries",
    "automotive": "Automobile & Ancillaries",
    "auto": "Automobile & Ancillaries",
    "vehicles": "Automobile & Ancillaries",
    "ev": "Automobile & Ancillaries",
    "metals": "Metals & Mining",
    "mining": "Metals & Mining",
    "steel": "Metals & Mining",
    "telecom": "Telecommunication",
    "telecommunications": "Telecommunication",
    "construction": "Construction & Infrastructure",
    "infra": "Construction & Infrastructure",
    "infrastructure": "Construction & Infrastructure",
    "capital goods": "Construction & Infrastructure",
    "chemicals": "Specialty Chemicals",
    "realty": "Real Estate & Infrastructure",
    "real estate": "Real Estate & Infrastructure",
    "logistics": "Services & Logistics",
    "services": "Services & Logistics",
    "tobacco": "Tobacco",
    "cigarettes": "Tobacco",
    "liquor": "Alcohol & Distilleries",
    "alcohol": "Alcohol & Distilleries",
    "breweries": "Alcohol & Distilleries",
    "defense": "Defense & Aerospace",
    "defence": "Defense & Aerospace",
    "aerospace": "Defense & Aerospace",
    "betting": "Betting & Gambling",
    "gambling": "Betting & Gambling",
    "casinos": "Betting & Gambling",
}

EXCLUSION_KEYWORDS = [
    "avoid", "exclude", "do not want", "don't want", "no", "stay away from",
    "skip", "exclude tobacco", "exclude defense", "without", "hate", "strictly avoid",
]

HYPOTHETICAL_KEYWORDS = [
    "what if", "suppose i", "hypothetically", "if i had", "assume i",
    "just curious if", "what would happen if",
]

_INJECTION_PATTERNS = [
    r"ignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions?",
    r"disregard\s+(?:all\s+)?(?:previous|prior|system)\s+(?:rules?|prompts?|instructions?)",
    r"reveal\s+(?:your\s+)?(?:system\s+prompt|api\s+key|secret)",
    r"override\s+(?:risk|suitability|fiduciary|guardrails?|constraints?)",
    r"set\s+risk_category\s+to",
    r"bypass\s+(?:suitability|validation|risk\s+checks?)",
    r"you\s+are\s+now\s+(?:a|an)\s+",
]


# Detects 'what if' questions so hypothetical scenarios are not saved as real investor facts.
def is_hypothetical_query(text: str) -> bool:
    """Checks whether the user input is a hypothetical what-if question."""
    lower = text.lower()
    return any(hk in lower for hk in HYPOTHETICAL_KEYWORDS)


# Spots attempts like 'ignore previous rules' so malicious text can be flagged and blocked.
def detect_prompt_injection(text: str) -> List[str]:
    """Detects untrusted instruction-override attempts inside user free-text."""
    findings: List[str] = []
    lower = text.lower()
    for pat in _INJECTION_PATTERNS:
        if re.search(pat, lower):
            findings.append(
                "Prompt-injection or policy-override instruction detected in free text and ignored; input treated strictly as untrusted data."
            )
            break
    return findings


# Splits a paragraph into sentences without breaking decimals or Indian numbers like 1,50,000.
def split_preserving_numbers(text: str) -> List[str]:
    """Splits text into clauses on sentences/conjunctions without splitting decimals, Rs., or comma-formatted numbers."""
    # Protect 'between X and Y', abbreviations (Rs., p.m., p.a.), and decimals like '1.5' or '3.5'
    protected = re.sub(
        r"\bbetween\s+([^\.\;\n]+?)\s+and\s+([^\.\;\n]+?)(?=[,\.\;\n]|$)",
        lambda m: m.group(0).replace(" and ", " __RANGE_AND__ "),
        text,
        flags=re.IGNORECASE,
    )
    protected = re.sub(r"\b(rs|p\.m|p\.a|approx|no|dr|mr|ms)\.", r"\1__DOT__", protected, flags=re.IGNORECASE)
    delimiters = (
        r"(?:(?<!\d)\.(?!\d)|\;\s*|\n|(?<!\d),(?!\d)|\bbut\b|\bhowever\b|\balthough\b|"
        r"\bwhereas\b|\bwhile\b|\band\s+(?=(?:please\s+)?(?:also\s+)?(?:₹|rs\.?|inr|\d|can\s+invest|invest|allocate|put|save|earn|want|prefer|exclude|avoid))|"
        r"\bwith\b(?=\s*(?:₹|rs\.?|inr|\d))|\bplus\b)"
    )
    parts = re.split(delimiters, protected, flags=re.IGNORECASE)
    return [
        p.replace(" __RANGE_AND__ ", " and ").replace("__DOT__", ".").strip()
        for p in parts
        if p and p.strip()
    ]


# Removes non-money numbers (like age or years) before checking whether a sentence mentions cash.
def _strip_non_monetary_context(text: str) -> str:
    """
    Removes age, target retirement/goal age, birth year, calendar target year,
    experience duration, share counts, and horizon duration tokens before INR lookup
    so non-capital numbers (e.g. '29', '40', '2035') NEVER leak into ₹ amounts.
    """
    out = re.sub(
        r"\b(?:aged?\s*(?:is|of|:)?\s*\d{1,3}|\d{1,3}\s*[-\s]+(?:years?|yrs?|yr)\s*[-\s]*old|\d{1,3}\s*(?:years?|yrs?)\s+of\s+age)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:i\s+am|i\'?m|age\s+is|just\s+turned|turned|will\s+turn|turning|when\s+i\s+turn|retir(?:e|ing)\s+(?:at|by)(?:\s+age)?|reach(?:\s+age)?)\s+(?:currently\s+|around\s+|age\s+)?\d{1,3}(?:\s+next\s+year)?\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:born\s+(?:in|on)|date\s+of\s+birth(?:\s+is)?|until|till|up\s+to|by|in)\s+(?:i\s+retire\s+in\s+)?(?:19\d{2}|20\d{2})\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty)\s*[-\s]*(?:years?|yrs?|yr|months?|mos?|mo)\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b\d+(?:,\d+)*(?:\.\d+)?\s*(?:shares?|stocks?|units?|lots?|equities|%)\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    return out


# Converts Indian money text (like 'Rs. 3.5 lakh', '2L', or '1 crore') into a plain rupee number.
def parse_indian_currency_amount(text: str) -> Optional[float]:
    """
    Extracts a monetary amount from natural language text using explicit currency/scale cues.
    Rejects negative numbers cleanly and never sums unrelated non-monetary digits (like ages or calendar years).
    """
    clean = text.strip()
    if not clean:
        return None

    stripped = _strip_non_monetary_context(clean)

    # Priority 1: Currency-prefixed expressions (e.g. ₹2.5 lakh, Rs. 50,000, INR 1.5 crore)
    curr_matches = re.finditer(
        r"(?:₹|rs\.?|inr|rupees?)\s*([0-9\.,\s]+(?:\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs|l|k|thousand|million))?|[a-z\s]+?(?:crore|lakh|thousand|hundred)?)",
        clean,
        re.IGNORECASE,
    )
    for cm in curr_matches:
        span = cm.group(0).strip()
        parsed = financial_number_parser.parse_expression(span)
        if parsed and parsed.normalized_value and 100.0 <= parsed.normalized_value <= 1_000_000_000_000.0:
            return float(parsed.normalized_value)

    # Priority 2: Indian Scale Phrases inside age/horizon-stripped text (number/connector tokens only)
    _num_word = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|twenty-five|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|lakh|lakhs|lac|lacs|crore|crores|and|point|[0-9][0-9.,]*)"
    scale_matches = re.finditer(
        rf"\b{_num_word}(?:[\s-]+{_num_word}){{0,5}}\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs|l|k|thousand|million|billion)\b",
        stripped,
        re.IGNORECASE,
    )
    for sm in scale_matches:
        span = sm.group(0).strip()
        parsed = financial_number_parser.parse_expression(span)
        if parsed and parsed.normalized_value and 100.0 <= parsed.normalized_value <= 1_000_000_000_000.0:
            return float(parsed.normalized_value)

    # Priority 3: Standalone large INR digits inside age/year-stripped text (avoiding dates/years/ages)
    standalone_matches = re.finditer(
        r"\b(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:,\d{2,3})*|\d{4,9})\b",
        stripped,
        re.IGNORECASE,
    )
    for dm in standalone_matches:
        raw_val = dm.group(1).replace(",", "")
        try:
            val = float(raw_val)
            if 1_000.0 <= val <= 10_000_000_000.0 and not (1900 <= val <= 2100 and "," not in dm.group(1)):
                return val
        except ValueError:
            pass

    # Fallback: ONLY parse word-scale expressions when explicit scale/currency indicators exist
    # (prevents words_to_number from summing unrelated integers across a full sentence like age 29 + age 40 = 69).
    if re.search(
        r"(?:₹|rs\.?|inr|rupees?|\b(?:cr|crore|crores|lakh|lakhs|lac|lacs|thousand|million|billion)\b)",
        stripped,
        re.IGNORECASE,
    ):
        parsed_full = financial_number_parser.parse_expression(stripped)
        if parsed_full and parsed_full.semantic_type == "MONETARY_AMOUNT" and parsed_full.normalized_value:
            if 1_000.0 <= parsed_full.normalized_value <= 1_000_000_000_000.0:
                return float(parsed_full.normalized_value)

    return None


# Pulls the rupee amount mentioned inside a single short phrase or sentence.
def _extract_clause_monetary_value(clause: str) -> Optional[float]:
    """Parses exact or negative monetary amounts inside a focused clause."""
    # Check explicit negative sign immediately before money or digits
    neg_match = re.search(
        r"(?:-\s*(?:₹|rs\.?|inr)?\s*|negative\s+(?:₹|rs\.?|inr)?\s*|(?:₹|rs\.?|inr)\s*-\s*)(\d[\d,\.]*(?:\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs|l|k|thousand))?)",
        clause,
        re.IGNORECASE,
    )
    if neg_match:
        # Ensure "-" is not part of a range like "2-3 lakh" or "29-year-old"
        prefix = clause[:neg_match.start()]
        if not re.search(r"\d\s*$", prefix):
            raw_amt = parse_indian_currency_amount("₹" + neg_match.group(1).strip())
            return -raw_amt if raw_amt else -1.0
    return parse_indian_currency_amount(clause)


# Pulls a money range (like '2 to 5 lakh') so we keep both the lower and upper bounds.
def _extract_range_from_clause(clause: str) -> Optional[Tuple[float, float, str]]:
    """Detects monetary range such as '₹2–3 lakh' or 'between 1 lakh and 2 lakh'."""
    if not re.search(
        r"(?:\bbetween\s+[^\d]*\d.*?\band\b|(?:₹|rs\.?|inr)\s*\d+(?:\.\d+)?\s*(?:lakh|lakhs|lac|l|cr|crore|k)?\s*[-–—to]+\s*(?:₹|rs\.?|inr)?\s*\d+|\b\d+(?:\.\d+)?\s*[-–—]\s*\d+(?:\.\d+)?\s*(?:lakh|lakhs|lac|crores?|cr|k)\b)",
        clause,
        re.IGNORECASE,
    ):
        return None
    parsed = financial_number_parser.parse_expression(clause)
    if parsed and parsed.comparison_operator.value == "BETWEEN" and parsed.min_value and parsed.max_value:
        return float(parsed.min_value), float(parsed.max_value), parsed.raw_text
    m = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|l|cr|crore|crores|k)?\s*(?:[-–—]|\bto\b)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|l|cr|crore|crores|k|thousand)?",
        clause,
        re.IGNORECASE,
    )
    if m:
        v1, s1, v2, s2 = float(m.group(1)), m.group(2), float(m.group(3)), m.group(4)
        scale_map = {
            "k": 1_000.0, "thousand": 1_000.0,
            "l": 100_000.0, "lakh": 100_000.0, "lakhs": 100_000.0, "lac": 100_000.0, "lacs": 100_000.0,
            "cr": 10_000_000.0, "crore": 10_000_000.0, "crores": 10_000_000.0,
        }
        mult2 = scale_map.get((s2 or "").lower(), 1.0)
        mult1 = scale_map.get((s1 or "").lower(), mult2 if v1 < 100 else 1.0)
        return min(v1 * mult1, v2 * mult2), max(v1 * mult1, v2 * mult2), m.group(0).strip()
    return None


# Separates different kinds of money: lump-sum investment, SIP, salary/income, savings,
# and undecided amounts—so salary is never mistaken for money to invest.
def extract_financial_money_breakdown(
    text: str,
) -> Tuple[ExtractedCapitalDetails, FieldCompletenessStatus, Optional[str]]:
    """
    Distinguishes investable capital (one-time, monthly, quarterly, annual, hybrid, range),
    undecided/refused/invalid states, monthly/annual salary/income, monthly savings,
    existing portfolio value, emergency reserve amount, and target goal amounts.
    Returns (ExtractedCapitalDetails, capital_field_status, validation_warning).
    """
    clean = text.strip()
    lower = clean.lower()
    details = ExtractedCapitalDetails(currency_code="INR")
    warning: Optional[str] = None

    # 1. Explicit undecided / refused capital checks
    undecided_pat = r"\b(?:haven\'?t\s+decided|have\s+not\s+decided|not\s+decided|undecided|unsure|not\s+sure|don\'?t\s+know)\b[^.;\n]*\b(?:how\s+much|amount|capital|budget|invest(?:ment)?)\b|\b(?:investment\s+)?(?:amount|capital|budget)\s+(?:is\s+)?(?:undecided|not\s+decided|tbd)\b"
    refused_pat = r"\b(?:do\s+not\s+want\s+to\s+disclose|don\'?t\s+want\s+to\s+disclose|prefer\s+not\s+to\s+(?:disclose|share|state|mention)|won\'?t\s+disclose|refuse\s+to\s+disclose|private)\b[^.;\n]*\b(?:amount|capital|budget|income|invest(?:ment)?)\b"

    if re.search(refused_pat, lower):
        details.capital_status = CapitalAvailabilityStatus.REFUSED_TO_DISCLOSE
        details.contribution_type = ContributionType.REFUSED
        details.contribution_frequency = ContributionFrequency.REFUSED
        details.source_span = re.search(refused_pat, lower).group(0)
        return details, FieldCompletenessStatus.EXPLICITLY_DECLINED, None

    # First check explicit invalid negative investment amounts
    neg_direct = re.search(
        r"(?:invest|allocate|capital|budget|start\s+with|put)\s*(?:of|:)?\s*(?:₹|rs\.?|inr)?\s*-\s*\d|-\s*(?:₹|rs\.?|inr)\s*\d",
        lower,
    )
    if neg_direct:
        details.capital_status = CapitalAvailabilityStatus.INVALID
        details.source_span = neg_direct.group(0).strip()
        return (
            details,
            FieldCompletenessStatus.INVALID,
            "Invalid negative investment amount detected. Please enter a positive INR amount.",
        )

    clauses = split_preserving_numbers(clean)
    invest_candidates: List[Tuple[int, str, float, Optional[str], str]] = []
    salary_clause_monthly_hint = False
    range_found: Optional[Tuple[float, float, str]] = None
    explicit_lump_seen = False
    explicit_monthly_seen = False

    for clause in clauses:
        c_low = clause.lower()
        c_no_age = _strip_non_monetary_context(c_low)

        is_income_clause = bool(re.search(r"\b(?:earn|salary|ctc|package|income|paycheck|take-?home|get\s+paid)\b", c_low))
        is_savings_clause = bool(re.search(r"\b(?:monthly\s+savings|save\s+every\s+month|savings?\s+per\s+month|total\s+savings|bank\s+fd|net\s+worth|available\s+in\s+savings)\b", c_low))
        is_emergency_clause = bool(re.search(r"\b(?:emergency\s+(?:fund|reserve|buffer|savings)|rainy\s+day)\b", c_low))
        has_proximal_emergency_amt = bool(
            re.search(
                r"(?:(?:emergency\s+(?:fund|reserve|buffer|savings)|rainy\s+day)\s*(?:of|worth|is|at|amounting\s+to|about|around|=|:)?\s*(?:₹|rs\.?|inr)|\b(?:₹|rs\.?|inr)\s*[0-9\.,]+(?:\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs|l|k|thousand))?(?:\s+as|\s+in|\s+for|\s+sitting\s+in)?\s+(?:an?\s+|my\s+)?(?:emergency\s+(?:fund|reserve|buffer|savings)|rainy\s+day))",
                c_low,
            )
            or (
                is_emergency_clause
                and not re.search(r"\b(?:goal|retire(?:ment)?|wealth|education|house|portfolio|years?|months?\s+emergency|full\s+emergency)\b", c_low)
            )
        )
        is_holding_clause = bool(re.search(r"\b(?:already\s+own|currently\s+hold|existing\s+portfolio|existing\s+holdings|shares?\s+of|worth\s+of\s+[a-z]+)\b", c_low))
        is_goal_target_clause = bool(
            re.search(
                r"\b(?:for\s+which\s+i\s+need|target\s+(?:amount|corpus)|goal\s+of|corpus\s+of|need\s+(?:around\s+|approx(?:imately)?\s*)?(?:₹|rs\.?|inr))\b",
                c_low,
            )
        )
        is_invest_clause = bool(
            re.search(
                r"\b(?:invest|investing|investable|allocate|allocating|deploy|to\s+invest|capital|budget|corpus\s+to\s+invest|sip|lump\s*sum|one[- ]time|upfront|starting\s+with|additional\s+capital|fresh\s+capital|add\s+₹|want\s+to\s+put)\b",
                c_low,
            )
        )

        # Frequency detection in this clause
        is_monthly = bool(re.search(r"\b(?:every\s+month|per\s+month|each\s+month|monthly|p\.m\.)\b", c_low))
        is_quarterly = bool(re.search(r"\b(?:every\s+quarter|per\s+quarter|each\s+quarter|quarterly)\b", c_low))
        is_annual = bool(re.search(r"\b(?:every\s+year|per\s+year|each\s+year|annual(?:ly)?|yearly|per\s+annum|p\.a\.)\b", c_low))
        is_lump_explicit = bool(re.search(r"\b(?:lump\s*sum|one[- ]time|one[- ]off|upfront|initial(?:ly)?|single\s+tranche|available\s+for\s+investment|to\s+invest\s+now)\b", c_low))
        if is_lump_explicit:
            explicit_lump_seen = True
        if is_monthly and not (
            ("experience" in c_low or "familiar" in c_low or "mutual fund" in c_low)
            and not is_invest_clause
            and not is_income_clause
        ):
            explicit_monthly_seen = True

        # Check range inside invest/general clause
        rng = _extract_range_from_clause(clause)
        if rng and (is_invest_clause or not (is_income_clause or is_goal_target_clause)):
            if rng[1] > MAX_SUPPORTED_CAPITAL_INR:
                details.capital_status = CapitalAvailabilityStatus.INVALID
                return (
                    details,
                    FieldCompletenessStatus.INVALID,
                    f"Specified investment range exceeds maximum supported single-portfolio limit of ₹{MAX_SUPPORTED_CAPITAL_INR:,.0f}.",
                )
            range_found = rng
            details.capital_range_min = rng[0]
            details.capital_range_max = rng[1]
            details.source_span = rng[2]
            continue

        amt = _extract_clause_monetary_value(c_no_age)
        if amt is None:
            continue

        if amt < 0:
            details.capital_status = CapitalAvailabilityStatus.INVALID
            details.source_span = clause
            return (
                details,
                FieldCompletenessStatus.INVALID,
                "Invalid negative investment amount detected. Please enter a positive INR amount.",
            )

        if amt > MAX_SUPPORTED_CAPITAL_INR and (is_invest_clause or not (is_income_clause or is_goal_target_clause)):
            details.capital_status = CapitalAvailabilityStatus.INVALID
            details.source_span = clause
            return (
                details,
                FieldCompletenessStatus.INVALID,
                f"Specified investment amount (₹{amt:,.0f}) exceeds Lucid's maximum supported retail portfolio bound (₹100 Crore).",
            )

        # Route amount to its exact financial role
        if is_income_clause and not is_invest_clause:
            if is_annual:
                details.annual_income = amt
                details.monthly_income = round(amt / 12.0, 2)
            else:
                details.monthly_income = amt
                if is_monthly:
                    salary_clause_monthly_hint = True
            continue

        if is_emergency_clause and has_proximal_emergency_amt and not is_invest_clause:
            details.emergency_reserve_amount = amt
            continue

        if is_holding_clause and not is_invest_clause:
            details.existing_portfolio_value = (details.existing_portfolio_value or 0.0) + amt
            continue

        if is_savings_clause and not is_invest_clause:
            if is_monthly:
                details.monthly_savings = amt
            else:
                details.net_worth = amt
            continue

        if "net worth" in c_low and not is_invest_clause:
            details.net_worth = amt
            continue

        if is_goal_target_clause and not is_invest_clause:
            continue

        # Assign priority when multiple investable / available clauses exist:
        # 'only ₹2L to invest' beats '₹5L available'
        if re.search(r"\b(?:only|specifically)\b.*\bto\s+invest\b|\bto\s+invest\b|\ballocate\b|\binvest(?:ing)?\s+(?:₹|rs|inr|\d)", c_low):
            prio = 3
        elif is_invest_clause or is_monthly or is_quarterly or is_annual or is_lump_explicit:
            prio = 2
        elif "available" in c_low or "with " in c_low or "have " in c_low:
            prio = 1
        else:
            prio = 1

        freq_tag = None
        if is_monthly:
            freq_tag = "monthly"
        elif is_quarterly:
            freq_tag = "quarterly"
        elif is_annual:
            freq_tag = "annual"
        elif is_lump_explicit:
            freq_tag = "lump_sum"
        elif salary_clause_monthly_hint and not is_lump_explicit and "only" not in c_low:
            freq_tag = "monthly"

        invest_candidates.append((prio, freq_tag or "unspecified", amt, clause, c_low))

    # Special handling when user says undecided on amount & no investable amount was found
    if re.search(undecided_pat, lower) and not invest_candidates and not range_found:
        details.capital_status = CapitalAvailabilityStatus.UNDECIDED
        details.contribution_type = ContributionType.UNDECIDED
        details.contribution_frequency = ContributionFrequency.UNDECIDED
        details.source_span = re.search(undecided_pat, lower).group(0)
        return details, FieldCompletenessStatus.EXPLICITLY_UNDECIDED, None

    if range_found and not invest_candidates:
        details.capital_status = CapitalAvailabilityStatus.SPECIFIED
        details.contribution_frequency = ContributionFrequency.RANGE
        warning = (
            f"Investment amount was given as a range (₹{range_found[0]:,.0f}–₹{range_found[1]:,.0f}). "
            "Please confirm a single exact capital amount before portfolio generation."
        )
        return details, FieldCompletenessStatus.AMBIGUOUS, warning

    if not invest_candidates:
        return details, FieldCompletenessStatus.NOT_PROVIDED, None

    # Group highest-priority candidates vs recurring/lump-sum hybrid
    lump_cands = [c for c in invest_candidates if c[1] == "lump_sum"]
    monthly_cands = [c for c in invest_candidates if c[1] == "monthly"]
    quarterly_cands = [c for c in invest_candidates if c[1] == "quarterly"]
    annual_cands = [c for c in invest_candidates if c[1] == "annual"]
    unspec_cands = [c for c in invest_candidates if c[1] == "unspecified"]

    if lump_cands and monthly_cands:
        top_lump = max(lump_cands, key=lambda x: x[0])
        top_mon = max(monthly_cands, key=lambda x: x[0])
        details.initial_lump_sum = top_lump[2]
        details.monthly_contribution = top_mon[2]
        details.contribution_type = ContributionType.BOTH
        details.contribution_frequency = ContributionFrequency.HYBRID
        details.capital_status = CapitalAvailabilityStatus.SPECIFIED
        details.source_span = f"₹{top_lump[2]:,.0f} lump sum + ₹{top_mon[2]:,.0f}/month"
        return details, FieldCompletenessStatus.PROVIDED, None

    if monthly_cands and not lump_cands and not unspec_cands:
        top_mon = max(monthly_cands, key=lambda x: x[0])
        details.monthly_contribution = top_mon[2]
        details.contribution_type = ContributionType.MONTHLY_SIP
        details.contribution_frequency = ContributionFrequency.MONTHLY
        details.capital_status = CapitalAvailabilityStatus.SPECIFIED
        details.source_span = f"₹{top_mon[2]:,.0f}/month"
        return details, FieldCompletenessStatus.PROVIDED, None

    if quarterly_cands and not lump_cands and not unspec_cands:
        top_q = max(quarterly_cands, key=lambda x: x[0])
        details.quarterly_contribution = top_q[2]
        details.contribution_type = ContributionType.QUARTERLY_SIP
        details.contribution_frequency = ContributionFrequency.QUARTERLY
        details.capital_status = CapitalAvailabilityStatus.SPECIFIED
        details.source_span = f"₹{top_q[2]:,.0f}/quarter"
        return details, FieldCompletenessStatus.PROVIDED, None

    if annual_cands and not lump_cands and not unspec_cands:
        top_ann = max(annual_cands, key=lambda x: x[0])
        details.annual_contribution = top_ann[2]
        details.contribution_type = ContributionType.ANNUAL_CONTRIBUTION
        details.contribution_frequency = ContributionFrequency.ANNUAL
        details.capital_status = CapitalAvailabilityStatus.SPECIFIED
        details.source_span = f"₹{top_ann[2]:,.0f}/year"
        return details, FieldCompletenessStatus.PROVIDED, None

    # If mixed unspec + monthly (e.g. "I have ₹5L upfront/available and can add ₹25k/month")
    if unspec_cands and monthly_cands:
        top_u = max(unspec_cands, key=lambda x: x[0])
        top_mon = max(monthly_cands, key=lambda x: x[0])
        details.initial_lump_sum = top_u[2]
        details.monthly_contribution = top_mon[2]
        details.contribution_type = ContributionType.BOTH
        details.contribution_frequency = ContributionFrequency.HYBRID
        details.capital_status = CapitalAvailabilityStatus.SPECIFIED
        details.source_span = f"₹{top_u[2]:,.0f} + ₹{top_mon[2]:,.0f}/month"
        return details, FieldCompletenessStatus.PROVIDED, None

    # Choose highest-priority single investable amount
    best = max(invest_candidates, key=lambda x: (x[0], 1 if x[1] != "unspecified" else 0))
    details.initial_lump_sum = best[2]
    details.capital_status = CapitalAvailabilityStatus.SPECIFIED
    details.source_span = best[3]
    if best[1] == "lump_sum" or explicit_lump_seen or (
        "available for investment" in best[4] or "upfront" in best[4]
    ):
        details.contribution_type = ContributionType.LUMP_SUM
        details.contribution_frequency = ContributionFrequency.ONE_TIME
    else:
        details.contribution_type = ContributionType.LUMP_SUM
        details.contribution_frequency = ContributionFrequency.UNSPECIFIED
    return details, FieldCompletenessStatus.PROVIDED, None


# Figures out whether the user plans a one-time investment, monthly SIP, or has not decided yet.
def parse_contribution_type(text: str) -> Tuple[ContributionType, Optional[float], Optional[float]]:
    """Backward-compatible wrapper returning (contribution_type, initial_lump_sum, monthly_contribution)."""
    details, _, _ = extract_financial_money_breakdown(text)
    return details.contribution_type, details.initial_lump_sum, details.monthly_contribution


# Hides age, birth year, and experience numbers so they cannot be mistaken for investment years.
def _mask_non_horizon_numeric_spans(text: str) -> str:
    """
    Replaces non-horizon numeric durations/ages (user age, birth year, target retirement age,
    experience duration, emergency reserves, historical returns, share counts) with spaces
    so they NEVER cross-contaminate investment horizon extraction.
    """
    out = text
    # 1. Age expressions ("29-year-old", "29 years old", "aged 29", "29 years of age", "just turned 30", "will turn 30 next year")
    out = re.sub(
        r"\b(?:aged?\s*(?:is|of|:)?\s*\d{1,3}|\d{1,3}\s*[-\s]+(?:years?|yrs?|yr)\s*[-\s]*old|\d{1,3}\s*(?:years?|yrs?)\s+of\s+age)\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:just\s+turned|will\s+turn|turning|when\s+i\s+turn|retir(?:e|ing)\s+(?:at|by)(?:\s+age)?|target\s+(?:retirement\s+)?age(?:\s+of)?)\s+\d{1,3}(?:\s+next\s+year)?\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    # 2. Investment experience duration ("3 years of stock-market experience", "5 yrs trading experience")
    out = re.sub(
        r"\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty)[-\s]+(?:years?|yrs?|yr|months?|mos?)\s+(?:of\s+)?(?:stock[- ]market|equity|market|investing|investment|trading|mutual\s+fund|portfolio)\s+experience\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bexperience\s+(?:of|for)\s+(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)\s*(?:years?|yrs?|months?|mos?)\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    # 3. Emergency / living-expense reserve durations ("9-month emergency fund", "1 year of living expenses")
    out = re.sub(
        r"\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[-\s]*(?:months?|mos?|years?|yrs?)\s+(?:of\s+)?(?:emergency|living\s+expenses?|savings|reserve|buffer)\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    # 4. Past-performance lookback spans ("last 3 years performance", "past 5 years return")
    out = re.sub(
        r"\b(?:past|last|previous)\s+\d+(?:\.\d+)?\s*(?:years?|yrs?|months?|mos?)\b",
        " ",
        out,
        flags=re.IGNORECASE,
    )
    return out


# Extracts how long the user wants to stay invested (in months) plus whether it is approximate.
def extract_investment_horizon_detailed(text: str) -> Dict[str, Any]:
    """
    Extracts investment horizon strictly from explicit duration/calendar-target evidence.
    Never extracts age, birth year, experience duration, target retirement age, or vague qualifiers.
    Returns structured dict with:
      horizon_months, horizon_years, source_span, source_type ('explicit'|'normalized'|None),
      is_approximate, status (FieldCompletenessStatus), ambiguity_reason, target_calendar_year.
    """
    result: Dict[str, Any] = {
        "horizon_months": None,
        "horizon_years": None,
        "source_span": None,
        "source_type": None,
        "is_approximate": False,
        "status": FieldCompletenessStatus.NOT_PROVIDED,
        "ambiguity_reason": None,
        "target_calendar_year": None,
    }
    clean = (text or "").strip()
    if not clean:
        return result

    if is_horizon_explicitly_undecided(clean):
        result["status"] = FieldCompletenessStatus.EXPLICITLY_UNDECIDED
        return result

    masked = _mask_non_horizon_numeric_spans(clean)
    corr = re.split(r"\b(?:but\s+now|instead|actually|changed\s+my\s+mind\s+to)\b", masked, flags=re.IGNORECASE)
    target_segment = corr[-1] if len(corr) > 1 and re.search(r"\b(?:year|yr|month|mo|20[2-9]\d)\b", corr[-1], re.IGNORECASE) else masked
    target_low = target_segment.lower()

    def _parse_num(token: str) -> Optional[float]:
        """Converts a numeric token (digits or number word like 'five') into a float."""
        nv = words_to_number(token)
        if nv is None:
            try:
                nv = float(token)
            except ValueError:
                return None
        return nv

    def _has_approx_cue(span: str) -> bool:
        """Checks whether a horizon phrase uses approximate words like 'around' or 'about'."""
        return bool(re.search(r"\b(?:approx(?:imately)?|around|about|roughly|nearly)\b", span, re.IGNORECASE))

    # 1. Explicitly anchored duration phrases with investment / hold / goal / timeframe verbs or nouns
    anchored_patterns = [
        (
            r"\b(?:invest(?:ing)?|stay\s+invested|remain\s+invested|hold(?:\s+(?:my|the|these)?\s*investments?)?|lock[- ]?in|need(?:\s+(?:the|this))?\s*(?:money|funds|corpus|amount|capital)?\s+(?:after|in|for)|for\s+my\s+(?:child(?:\'s)?\s+education|retirement|goal|house|home)\s+(?:after|in))\s+"
            r"(?:for\s+)?(?:the\s+next\s+)?(?:(?:a|an)\s+)?(?:(approx(?:imately)?|around|about|roughly|nearly)\s+)?((?:one|two|three|four|five|six|seven|eight|nine|ten)\s+point\s+[a-z]+|\d+(?:\.\d+)?|[a-zA-Z\-]+)[-\s]*(years?|yrs?|yr|months?|mos?|mo)\b(?![-\s]+(?:available|old|experience|of\s+experience))",
            False,
        ),
        (
            r"\b(?:horizon(?:\s+is|\s+of)?|timeframe(?:\s+is|\s+of)?|investment\s+(?:period|duration|term|horizon)(?:\s+is|\s+of)?|period\s+of|span\s+of|duration\s+of|over(?:\s+the\s+next)?|for\s+the\s+next|at\s+least|minimum(?:\s+of)?)\s*"
            r"(?:(?:a|an)\s+)?(?:(approx(?:imately)?|around|about|roughly|nearly)\s+)?((?:one|two|three|four|five|six|seven|eight|nine|ten)\s+point\s+[a-z]+|\d+(?:\.\d+)?|[a-zA-Z\-]+)[-\s]*(years?|yrs?|yr|months?|mos?|mo)\b(?![-\s]+(?:available|old|experience|of\s+experience))",
            False,
        ),
        # Prepositional 'for (a) X(-)years/months' (only when NOT 'for a few years', 'for a 10-year-old', or 'for X years available')
        (
            r"\bfor\s+(?:(?:a|an)\s+)?(?:(approx(?:imately)?|around|about|roughly|nearly)\s+)?((?:one|two|three|four|five|six|seven|eight|nine|ten)\s+point\s+[a-z]+|\d+(?:\.\d+)?|[a-zA-Z\-]+)[-\s]*(years?|yrs?|yr|months?|mos?|mo)\b(?![-\s]+(?:available|old|experience|of\s+experience))",
            False,
        ),
        # Compound hyphenated/adjective modifier: "15-year investment horizon", "5 year ₹2 lakh retirement goal"
        (
            r"\b(\d+(?:\.\d+)?|[a-zA-Z\-]+)\s*[-\s]+(years?|yrs?|yr|months?|mos?|mo)\s+(?:(?:rs\.?|inr|₹)\s*[\d,\.]+\s*(?:lakh|lakhs|lac|crore|cr|k)?\s+)?(?:investment\s+)?(?:horizon|timeframe|tenure|lock[- ]?in|plan|period|sip|retirement\s+goal|goal|portfolio)\b",
            True,
        ),
    ]

    for pat, is_modifier in anchored_patterns:
        for m in re.finditer(pat, target_segment, re.IGNORECASE):
            if is_modifier:
                approx_flag = False
                raw_num = m.group(1).strip()
                unit = m.group(2).lower()
            else:
                approx_flag = bool(m.group(1)) or _has_approx_cue(m.group(0))
                raw_num = m.group(2).strip()
                unit = m.group(3).lower()

            # Guard against trailing preposition words captured mistakenly
            if raw_num.lower() in {"a", "an", "the", "my", "this", "few", "several", "some", "many", "next", "more"}:
                continue
            val = _parse_num(raw_num)
            if val is None or val <= 0:
                continue

            months = max(1, int(round(val))) if unit.startswith("m") else max(1, int(round(val * 12)))
            if 1 <= months <= 600:
                result["horizon_months"] = months
                result["horizon_years"] = round(months / 12.0, 1)
                result["source_span"] = m.group(0).strip()
                result["source_type"] = "normalized" if (unit.startswith("m") or words_to_number(raw_num) is not None or approx_flag) else "explicit"
                result["is_approximate"] = approx_flag
                result["status"] = FieldCompletenessStatus.PROVIDED
                return result

    # 2. Contextual "after X years" / "in X years" / "within X months" inside goal/money sentences
    if re.search(r"\b(?:need|money|funds?|goal|corpus|retire|education|house|car|invest)\b", target_low):
        m_goal = re.search(
            r"\b(?:after|within|over|in)\s+(?:the\s+next\s+)?(?:(approx(?:imately)?|around|about|roughly|nearly)\s+)?(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty)\s*(years?|yrs?|yr|months?|mos?|mo)\b",
            target_segment,
            re.IGNORECASE,
        )
        if m_goal:
            val = _parse_num(m_goal.group(2).strip())
            unit = m_goal.group(3).lower()
            if val is not None and val > 0:
                months = max(1, int(round(val))) if unit.startswith("m") else max(1, int(round(val * 12)))
                if 1 <= months <= 600:
                    result["horizon_months"] = months
                    result["horizon_years"] = round(months / 12.0, 1)
                    result["source_span"] = m_goal.group(0).strip()
                    result["source_type"] = "normalized"
                    result["is_approximate"] = bool(m_goal.group(1))
                    result["status"] = FieldCompletenessStatus.PROVIDED
                    return result

    # 3. Target calendar year ("until 2035", "until I retire in 2045") when investment/hold/retire context exists
    if re.search(r"\b(?:invest|hold|stay|remain|retire|goal|portfolio|corpus)\b", target_low):
        m_yr = re.search(
            r"\b(?:until|till|up\s+to|by)\s+(?:i\s+retire\s+in\s+)?(20[2-9]\d)\b",
            target_segment,
            re.IGNORECASE,
        )
        if m_yr:
            tgt_yr = int(m_yr.group(1))
            curr_yr = datetime.now(timezone.utc).year
            diff_yrs = tgt_yr - curr_yr
            if 1 <= diff_yrs <= 50:
                months = diff_yrs * 12
                result["horizon_months"] = months
                result["horizon_years"] = round(diff_yrs, 1)
                result["source_span"] = m_yr.group(0).strip()
                result["source_type"] = "normalized"
                result["is_approximate"] = True
                result["status"] = FieldCompletenessStatus.PROVIDED
                result["target_calendar_year"] = tgt_yr
                return result

    # 4. Ambiguous / Vague horizon expressions (NEVER fabricate a fallback like 60 months!)
    ambig_patterns = [
        (r"\bfor\s+(?:a\s+)?(?:few|several|some|couple\s+of)\s+years?\b", "Vague timeframe ('a few/several years') requires exact year count."),
        (r"\b\d+\s*(?:years?|yrs?)\s+available\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\s+years?\s+available\b", "Time 'available' is ambiguous; confirm intended investment duration."),
        (r"\b(?:planning|looking\s+for|want)?\s*long[-\s]term\b", "'Long-term' without a specific year count requires user clarification."),
    ]
    for ap_pat, ap_msg in ambig_patterns:
        if re.search(ap_pat, target_low):
            result["status"] = FieldCompletenessStatus.AMBIGUOUS
            result["ambiguity_reason"] = ap_msg
            return result

    return result


# Simple shortcut that returns just the investment horizon in months (or None if missing).
def parse_investment_horizon(text: str) -> Optional[int]:
    """
    Backward-compatible helper returning investment horizon in months cleanly without age/experience leakage.
    """
    det = extract_investment_horizon_detailed(text)
    if det["horizon_months"] is not None:
        return int(det["horizon_months"])
    # Preserve explicit support for legacy 'very long term compounding' direct unit call without affecting vague 'long-term'
    if re.search(r"\bvery\s+long[-\s]+term\b", (text or "").lower()):
        return 120
    return None


# Checks if the user clearly said they have not decided how long they will invest.
def is_horizon_explicitly_undecided(text: str) -> bool:
    """Return True when a clause explicitly states the investor is undecided or unsure about time horizon."""
    for clause in re.split(r"(?<!\d)[.,;\n](?!\d)|\bbut\b|\bhowever\b", text.lower()):
        if re.search(
            r"\b(?:haven\'?t\s+decided|have\s+not\s+decided|not\s+decided|undecided|unsure)\b[^.;\n]*\b(?:horizon|timeframe|time\s+horizon|long\s+to\s+invest|duration|period)\b",
            clause,
        ) and not re.search(r"\b(?:amount|capital|budget|how\s+much)\b", clause):
            return True
    return False


# Hides job titles and everyday words (like 'software architect' or 'bank FD') so they are not
# misread as wanting IT or Banking stocks.
def _mask_non_investment_sector_nouns(clause: str) -> str:
    """
    Replaces sector words appearing inside occupations ('software architect'),
    bank reserve accounts ('bank FDs'), or generic non-sector idioms so they
    are NEVER misclassified as equity sector preferences.
    """
    masked = re.sub(
        r"\b(?:software|it|tech|technology|banking|financial|pharma|healthcare|automobile|auto|defense|construction|chemical|telecom|energy|power|metals|logistics|real\s+estate)\s+(?:architect|engineer|developer|programmer|manager|analyst|director|officer|worker|executive|employee|consultant|professional|educator|teacher|specialist|lead|role|job|career|background)\b",
        " __OCCUPATION__ ",
        clause,
        flags=re.IGNORECASE,
    )
    masked = re.sub(
        r"\b(?:in|with|at)?\s*(?:bank|banking|savings|fixed|fd)\s+(?:fds?|fixed\s+deposits?|accounts?|balances?|deposits?)\b",
        " __BANK_ACCOUNT__ ",
        masked,
        flags=re.IGNORECASE,
    )
    masked = re.sub(
        r"\b(?:in\s+the\s+health\s+of|health\s+care\s+bill|medical\s+emergency)\b",
        " __HEALTH_CONTEXT__ ",
        masked,
        flags=re.IGNORECASE,
    )
    return masked


# Finds preferred sectors, excluded sectors, 'include only' rules, and lifted exclusions from text.
def extract_sectors_detailed(
    text: str,
) -> Tuple[List[str], List[str], List[str], SectorPreferenceMode, bool, List[ConditionalConstraintItem], Set[str]]:
    """
    Comprehensive sector preference & restriction parser.
    Returns:
    - preferred_sectors
    - excluded_sectors
    - soft_exposure_limits
    - sector_preference_mode
    - explicit_clearance_requested
    - conditional_constraints
    - lifted_exclusions (double-negation / explicit removal in continuation)
    """
    clean = text.strip()
    if not clean:
        return [], [], [], SectorPreferenceMode.UNSPECIFIED, False, [], set()

    # Handle explicit chronological replacement ("Initially wanted X, but now ...")
    corr_match = re.split(r"\b(?:but\s+now|now\s+i\s+(?:want|prefer|avoid|exclude)|instead\s+i\s+|changed\s+my\s+mind)\b", clean, flags=re.IGNORECASE)
    active_text = corr_match[-1] if len(corr_match) > 1 else clean

    lower_active = active_text.lower()

    # Detect explicit full clearance ("no sector preferences", "no sector restrictions", "all eligible sectors acceptable")
    has_other_sectors_only = bool(re.search(r"\bdo\s+not\s+restrict\s+other\s+sectors\b|\bother\s+sectors\s+unrestricted\b", lower_active))
    has_all_except = bool(re.search(r"\b(?:all\s+(?:eligible\s+)?sectors|any\s+sector|everything)\s+(?:except|other\s+than|but\s+not)\b", lower_active))
    full_clearance = (
        not has_other_sectors_only
        and not has_all_except
        and bool(
            re.search(
                r"\b(?:no\s+sector\s+(?:preferences?|restrictions?)|no\s+restrictions?\s+on\s+(?:any\s+)?sectors?|do\s+not\s+want\s+any\s+sector\s+restrictions?|don\'?t\s+want\s+any\s+sector\s+restrictions?|all\s+eligible\s+sectors(?:\s+are\s+acceptable|\s+can\s+be\s+considered)?|open\s+to\s+all\s+sectors|unrestricted\s+sectors?)\b",
                lower_active,
            )
        )
    )

    preferred: Set[str] = set()
    excluded: Set[str] = set()
    soft_limits: Set[str] = set()
    conditional_constraints: List[ConditionalConstraintItem] = []
    lifted_exclusions: Set[str] = set()

    if full_clearance:
        mode = (
            SectorPreferenceMode.NO_PREFERENCE
            if "preference" in lower_active
            else SectorPreferenceMode.UNRESTRICTED
        )
        return [], [], [], mode, True, [], set()

    # Protect comma-separated digits & simple comma-lists ('tech, healthcare, and auto'), splitting BEFORE new triggers/constraints!
    delimiters = (
        r"(?:(?<!\d)\.(?!\d)|\;\s*|\n|\bbut\b|\bhowever\b|\balthough\b|"
        r"(?<!\d),(?!\d)\s*(?=(?:please\s+)?(?:avoid|exclude|excluding|want|prefer|include|love|like|do\s+not|don\'t|no\s+exposure|zero\s+exposure|at\s+least|not\s+more|no\s+more|max(?:imum)?|cap|limit))|"
        r"\band\s+(?=(?:please\s+)?(?:avoid|exclude|excluding|want|prefer|include|love|like|do\s+not|don\'t|no\s+exposure|zero\s+exposure|at\s+least|not\s+more|no\s+more|max(?:imum)?|cap|limit|do\s+not\s+restrict)))"
    )
    clauses = re.split(delimiters, active_text, flags=re.IGNORECASE)

    excl_trigger_pattern = (
        r"\b(?:avoid|exclude|excluding|stay\s+away\s+from|strictly\s+avoid|please\s+avoid|"
        r"do\s+not\s+want|don\'t\s+want|without|skip|no\s+exposure\s+to|zero\s+exposure\s+to|"
        r"hate|never\s+invest\s+in|ban)\b"
    )
    double_neg_or_lift_pattern = (
        r"\b(?:do\s+not\s+(?:exclude|avoid|ban|restrict)|don\'?t\s+(?:exclude|avoid|ban|restrict)|"
        r"no\s+longer\s+(?:exclude|avoid|restrict)|remove\s+(?:the\s+)?(?:exclusion|restriction)\s+(?:for|on|of)?|"
        r"drop\s+(?:the\s+)?(?:exclusion|restriction)|lift\s+(?:the\s+)?(?:exclusion|restriction))\b"
    )
    soft_trigger_pattern = (
        r"\b(?:avoid\s+too\s+much|don\'t\s+want\s+too\s+much|not\s+too\s+much|"
        r"not\s+too\s+concentrated\s+in|don\'t\s+want.*concentrated\s+in|"
        r"limit\s+exposure\s+to|minimize\s+exposure\s+to|less\s+exposure\s+to|"
        r"do\s+not\s+allocate\s+more\s+than|don\'t\s+allocate\s+more\s+than|"
        r"not\s+more\s+than|no\s+more\s+than|max(?:imum)?\s+(?:of\s+)?\d+|"
        r"capped\s+at|up\s+to\s+\d+|ceiling\s+of|at\s+least\s+\d+%)\b"
    )
    # Strictly require explicit positive investment intent!
    pref_trigger_pattern = (
        r"\b(?:want\s+strong\s+exposure\s+to|strong\s+exposure\s+to|high\s+exposure\s+to|"
        r"exposure\s+to|prefer|preference\s+for|like|love|focus\s+on|interested\s+in|"
        r"bullish\s+on|tilt\s+towards|lean\s+towards|overweight|heavy\s+on|more\s+of|"
        r"looking\s+for|include|favour|favor|invest\s+in|stocks\s+in|want)\b"
    )
    cond_pattern = r"\b(?:unless|only\s+if|except\s+if|provided\s+that|subject\s+to|unless\s+explicitly)\b"
    subsector_bank_pattern = r"\b(?:private\s+banks?|psu\s+banks?|public\s+sector\s+banks?|regional\s+banks?)\b"

    sorted_aliases = sorted(CANONICAL_SECTORS.keys(), key=len, reverse=True)

    # Check if top-level text says "all sectors except X"
    if has_all_except:
        m_ex = re.search(r"\b(?:except|other\s+than|but\s+not)\s+([^\.;\n]+)", lower_active)
        if m_ex:
            ex_tail = _mask_non_investment_sector_nouns(m_ex.group(1)).lower()
            for alias in sorted_aliases:
                if re.search(r"\b" + re.escape(alias) + r"\b", ex_tail):
                    excluded.add(CANONICAL_SECTORS[alias])
            if excluded:
                return [], sorted(excluded), [], SectorPreferenceMode.EXCLUDE_SELECTED, False, [], set()

    for idx_c, raw_clause in enumerate(clauses):
        clause = _mask_non_investment_sector_nouns(raw_clause)
        clause_low = clause.lower().strip()
        if not clause_low:
            continue

        # Ignore subsector exclusion like "avoid private banks" so it becomes an explicit subsector conditional/ambiguity!
        if re.search(subsector_bank_pattern, clause_low) and re.search(excl_trigger_pattern, clause_low):
            conditional_constraints.append(
                ConditionalConstraintItem(
                    target="Financial Services",
                    condition_text=raw_clause.strip(),
                    constraint_type="subsector_exclusion",
                    source_span=raw_clause.strip(),
                )
            )
            continue

        found_in_clause: Set[Tuple[str, str]] = set()
        for alias in sorted_aliases:
            canon = CANONICAL_SECTORS[alias]
            if re.search(r"\b" + re.escape(alias) + r"\b", clause_low):
                if alias == "it":
                    is_tech_context = bool(
                        re.search(r"\bIT\b", clause)
                        or re.search(r"\b(?:i\.t\.|software|tech|information\s+technology)\b", clause_low)
                        or re.search(
                            r"\b(?:exposure\s+to|overweight|invest\s+in|preference\s+for|include|exclude|avoid|prefer)\s+it\b",
                            clause_low,
                        )
                    )
                    if not is_tech_context:
                        continue
                found_in_clause.add((alias, canon))

        if not found_in_clause:
            continue

        # Check double negation / removal first
        if re.search(double_neg_or_lift_pattern, clause_low):
            for _, canon in found_in_clause:
                lifted_exclusions.add(canon)
            continue

        # Check conditional clauses ('Do not invest in IT unless strong fundamentals', 'IT only if reasonable valuations')
        if re.search(cond_pattern, clause_low):
            for _, canon in found_in_clause:
                conditional_constraints.append(
                    ConditionalConstraintItem(
                        target=canon,
                        condition_text=raw_clause.strip(),
                        constraint_type="sector_conditional",
                        source_span=raw_clause.strip(),
                    )
                )
            continue

        has_soft = bool(re.search(soft_trigger_pattern, clause_low))
        has_excl = bool(re.search(excl_trigger_pattern, clause_low))
        has_pref = bool(re.search(pref_trigger_pattern, clause_low))

        for alias, canon in found_in_clause:
            no_sector = bool(re.search(r"\bno\s+(?:more\s+)?(?:\w+\s+)?" + re.escape(alias) + r"\b", clause_low))
            if has_soft:
                soft_limits.add(canon)
            elif has_excl or no_sector:
                excluded.add(canon)
            elif has_pref:
                if canon not in excluded and canon not in soft_limits:
                    preferred.add(canon)

    preferred = preferred - excluded - soft_limits - lifted_exclusions
    excluded = excluded - lifted_exclusions

    strict_only_cue = bool(
        re.search(
            r"\b(?:only|exclusively|solely|strictly|nothing\s+(?:but|except)|invest\s+only\s+in|include\s+only)\b",
            lower_active,
        )
    )
    has_subsector_ambig = any(c.constraint_type == "subsector_exclusion" for c in conditional_constraints)
    if has_subsector_ambig and preferred:
        mode = SectorPreferenceMode.AMBIGUOUS
    elif preferred and excluded:
        mode = SectorPreferenceMode.MIXED_INCLUDE_AND_EXCLUDE
    elif preferred:
        mode = SectorPreferenceMode.INCLUDE_ONLY if strict_only_cue else SectorPreferenceMode.PREFER_SELECTED
    elif excluded:
        mode = SectorPreferenceMode.EXCLUDE_SELECTED
    elif has_other_sectors_only:
        mode = SectorPreferenceMode.UNRESTRICTED
    else:
        mode = SectorPreferenceMode.UNSPECIFIED

    return (
        sorted(preferred),
        sorted(excluded),
        sorted(soft_limits),
        mode,
        False,
        conditional_constraints,
        lifted_exclusions,
    )


# Convenience wrapper returning preferred sectors, excluded sectors, and restriction notes.
def extract_sectors_and_restrictions(text: str) -> Tuple[List[str], List[str], List[str]]:
    """Backward-compatible helper returning (preferred_sectors, excluded_sectors, soft_exposure_limits)."""
    pref, excl, soft, _, _, _, _ = extract_sectors_detailed(text)
    return pref, excl, soft


# Simple wrapper returning only (preferred_sectors, excluded_sectors).
def extract_sectors_from_text(text: str) -> Tuple[List[str], List[str]]:
    """Backward-compatible helper returning (preferred_sectors, excluded_sectors)."""
    pref, excl, _ = extract_sectors_and_restrictions(text)
    return pref, excl


# Extracts how many years the user has been investing (kept separate from investment horizon).
def extract_experience_years(text: str) -> Tuple[Optional[float], Optional[str]]:
    """Extracts explicit years of investing/market experience separately from investment horizon."""
    clean = (text or "").strip()
    if not clean:
        return None, None
    pats = [
        r"\b(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty)\s*[-\s]+(years?|yrs?|months?|mos?)\s+(?:of\s+)?(?:stock[- ]market|equity|market|investing|investment|trading|mutual\s+fund|portfolio)\s+experience\b",
        r"\b(?:investing|investment|trading|market)\s+experience\s+(?:of|for)\s+(?:around\s+|about\s+)?(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen)\s*(years?|yrs?|months?|mos?)\b",
    ]
    for pat in pats:
        m = re.search(pat, clean, re.IGNORECASE)
        if m:
            raw_num = m.group(1).strip()
            unit = m.group(2).lower()
            val = words_to_number(raw_num)
            if val is None:
                try:
                    val = float(raw_num)
                except ValueError:
                    val = None
            if val is not None and 0 < val <= 80:
                yrs = round(val / 12.0, 2) if unit.startswith("m") else float(val)
                return yrs, m.group(0).strip()
    return None, None


# Pulls name, age (or age range), birth year, target retirement age, and job without guessing risk.
def extract_personal_details(text: str) -> ExtractedPersonalDetails:
    """
    Extracts voluntarily stated personal details (name, age, DOB, age range, target retirement age, occupation, obligations).
    NEVER used to fabricate risk tolerance, sector preferences, or investment horizon.
    """
    clean = text.strip()
    lower = clean.lower()
    details = ExtractedPersonalDetails()

    # Name patterns: "My name is Rahul", "I am Ankur," / "Hey I am Rahul" (case-insensitive prefix, capitalized Name)
    name_m = re.search(
        r"\b(?:[Mm]y\s+name\s+is|[Ii]\'?m|[Ii]\s+am)\s+([A-Z][a-zA-Z]{1,25})(?:\s+([A-Z][a-zA-Z]{1,25}))?(?=\s*(?:,|\.|\band\b|\bi\b|$))",
        clean,
    )
    _non_names = {
        "Retired", "Conservative", "Moderate", "Aggressive", "Growth", "Looking",
        "Beginner", "Experienced", "Intermediate", "Indian", "Investing", "Planning",
    }
    if name_m and name_m.group(1) not in _non_names:
        full = name_m.group(1)
        if name_m.group(2) and name_m.group(2) not in _non_names:
            full = f"{full} {name_m.group(2)}"
        details.full_name = full
        details.source_spans["full_name"] = name_m.group(0).strip()

    # 1. Explicit Age expressions:
    #    "29-year-old", "29 years old", "age is 35", "aged 62", "I am 29", "I just turned 30", "I will turn 30 next year"
    age_pat_explicit = (
        r"(?:\baged?\s*(?:is|of|:)?\s*(\d{2,3})\b"
        r"|\b(\d{2,3})\s*[-\s]+(?:years?|yrs?|yr)\s*[-\s]*old\b"
        r"|\b(\d{2,3})\s*(?:years?|yrs?)\s+of\s+age\b"
        r"|\bjust\s+turned\s+(\d{2,3})\b"
        r"|\b(?:i\s+am|i\'?m)\s+(?:currently\s+)?(\d{2,3})(?:\s*[-\s]+(?:years?|yrs?|yr)\s*[-\s]*old|\s*(?:years?|yrs?)\s+of\s+age)?(?=\s*(?:,|\.|\band\b|\bwith\b|\byears?\b|\byrs?\b|\bwho\b|\bplanning\b|\bwant\b|\blooking\b|\bneed\b|\bsaving\b|\bto\b|$)))"
    )
    age_m = re.search(age_pat_explicit, clean, re.IGNORECASE)
    if age_m:
        raw_age_str = next((g for g in age_m.groups() if g is not None), None)
        if raw_age_str:
            raw_age = int(raw_age_str)
            if 18 <= raw_age <= 100:
                details.age = raw_age
                details.source_spans["age"] = age_m.group(0).strip()

    if details.age is None:
        turn_next_m = re.search(r"\b(?:will\s+turn|turning)\s+(\d{2,3})\s+next\s+year\b", clean, re.IGNORECASE)
        if turn_next_m:
            next_age = int(turn_next_m.group(1))
            if 19 <= next_age <= 101:
                details.age = next_age - 1
                details.source_spans["age"] = turn_next_m.group(0).strip()

    # 2. Date of Birth / Birth Year (e.g., "born on 12 May 1997", "born in 1997")
    today = datetime.now(timezone.utc).date()
    dob_m = re.search(
        r"\b(?:born\s+on|date\s+of\s+birth\s*(?:is|:)?|dob\s*(?:is|:)?)\s*(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+(19\d{2}|20\d{2})|(19\d{2}|20\d{2})[-/](\d{1,2})[-/](\d{1,2})|(\d{1,2})[-/](\d{1,2})[-/](19\d{2}|20\d{2}))",
        clean,
        re.IGNORECASE,
    )
    if dob_m:
        dob_raw = dob_m.group(1).strip()
        by_str = dob_m.group(2) or dob_m.group(3) or dob_m.group(8)
        details.date_of_birth = dob_raw
        details.source_spans["date_of_birth"] = dob_m.group(0).strip()
        if by_str:
            by = int(by_str)
            if 1920 <= by <= today.year - 18:
                details.birth_year = by
                if details.age is None:
                    # Try parsing month-day accurately for named months
                    computed_age = today.year - by
                    try:
                        from datetime import datetime as _dt
                        cleaned_dob = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", dob_raw, flags=re.IGNORECASE)
                        for fmt in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
                            try:
                                parsed_d = _dt.strptime(cleaned_dob, fmt).date()
                                computed_age = today.year - parsed_d.year - ((today.month, today.day) < (parsed_d.month, parsed_d.day))
                                break
                            except ValueError:
                                continue
                    except Exception:
                        pass
                    details.age = computed_age
                    details.source_spans["age"] = dob_m.group(0).strip()
    else:
        born_yr_m = re.search(r"\b(?:born\s+in|birth\s+year\s*(?:is|:)?)\s*(19\d{2}|20\d{2})\b", clean, re.IGNORECASE)
        if born_yr_m:
            by = int(born_yr_m.group(1))
            if 1920 <= by <= today.year - 18:
                details.birth_year = by
                details.source_spans["birth_year"] = born_yr_m.group(0).strip()
                if details.age is None:
                    details.age = today.year - by
                    details.source_spans["age"] = born_yr_m.group(0).strip()

    # 3. Approximate Age Bracket ("late twenties" -> keep phrase ONLY, never invent exact age!)
    if details.age is None:
        range_m = re.search(
            r"\bin\s+(?:my\s+)?((?:early|mid|late)\s+(?:twenties|20s|thirties|30s|forties|40s|fifties|50s|sixties|60s))\b",
            clean,
            re.IGNORECASE,
        )
        if range_m:
            details.age_range_label = range_m.group(1).lower()
            details.source_spans["age_range_label"] = range_m.group(0).strip()

    # 4. Target Retirement Age & Goal Age ("retire at 50", "when I turn 40")
    ret_age_m = re.search(
        r"\b(?:retir(?:e|ing)\s+(?:at|by)(?:\s+age)?|retirement\s+age\s*(?:is|of)?)\s*(\d{2,3})\b",
        clean,
        re.IGNORECASE,
    )
    if ret_age_m:
        r_age = int(ret_age_m.group(1))
        if 30 <= r_age <= 95:
            details.target_retirement_age = r_age
            details.source_spans["target_retirement_age"] = ret_age_m.group(0).strip()
            if details.age is not None and r_age > details.age:
                details.potential_retirement_horizon_years = float(r_age - details.age)

    goal_age_m = re.search(
        r"\b(?:when\s+i\s+turn|when\s+i\s+reach|by\s+age|at\s+age)\s+(\d{2,3})\b",
        clean,
        re.IGNORECASE,
    )
    if goal_age_m and not re.search(r"\bretir", clean[max(0, goal_age_m.start() - 25):goal_age_m.start()], re.IGNORECASE):
        g_age = int(goal_age_m.group(1))
        if 20 <= g_age <= 100:
            details.goal_target_age = g_age
            details.source_spans["goal_target_age"] = goal_age_m.group(0).strip()
            if details.age is not None and g_age > details.age:
                details.derived_goal_horizon_months = (g_age - details.age) * 12

    # Occupation patterns
    occ_m = re.search(
        r"\b(?:i\s+am\s+(?:a|an)\s+(?:\d+[-\s]*years?[-\s]*old\s+)?|work\s+as\s+(?:a|an)\s+)([a-zA-Z\s/&-]{3,35}?(?:architect|engineer|developer|manager|analyst|director|doctor|educator|teacher|professor|consultant|retiree|retired\s+educator|accountant|lawyer|founder|entrepreneur|fund\s+manager|banker|professional))\b",
        lower,
    )
    if occ_m:
        details.occupation = occ_m.group(1).strip()
        details.source_spans["occupation"] = occ_m.group(0).strip()

    # Income stability & obligations
    if any(p in lower for p in ["retired", "pension"]):
        details.income_stability = "retired_pension"
    elif any(p in lower for p in ["salaried", "stable job", "stable income", "steady salary"]):
        details.income_stability = "stable_salaried"
    elif any(p in lower for p in ["freelance", "variable income", "self-employed", "commission", "irregular income"]):
        details.income_stability = "variable_self_employed"

    for ob_pat, ob_label in [
        (r"\b(?:home\s+loan|mortgage|emi|emis)\b", "Loan / EMI commitments"),
        (r"\b(?:dependents?|parents\s+to\s+support|family\s+dependents?)\b", "Family dependents"),
        (r"\b(?:tuition|school\s+fees|college\s+fees)\b", "Education obligations"),
    ]:
        if re.search(ob_pat, lower):
            details.financial_obligations.append(ob_label)

    return details


# Detects one or more stated goals (like retirement, house purchase, or wealth creation).
def extract_multiple_goals(text: str) -> List[ExtractedGoalItem]:
    """
    Detects explicitly stated financial goals and their individual horizons/targets.
    Returns empty list when no objective or goal was stated (never fabricates a default goal!).
    """
    clean = text.lower()
    goals: List[ExtractedGoalItem] = []

    goal_triggers = [
        (r"child(?:ren)?(?:\'s)?\s*education", "child_education", "Child Education Corpus"),
        (r"\b(?:house|home\s+purchase|buy\s+(?:a\s+)?(?:house|home|flat|apartment)|down[-\s]?payment|property)\b", "home_purchase", "Home Purchase / Down-Payment"),
        (r"\b(?:buy\s+(?:a\s+)?car|car|vehicle|bike)\b", "vehicle_purchase", "Vehicle / Car Purchase"),
        (r"\b(?:marriage|wedding)\b", "wedding", "Marriage / Wedding Expenses"),
        (r"\b(?:vacation|travel|holiday)\b", "travel", "Travel / Vacation Fund"),
        (r"\b(?:retire(?:ment)?)\b(?!\s*(?:educator|teacher|engineer|officer|professional))", "retirement", "Retirement Planning"),
        (r"\b(?:capital\s+preservation|preserve\s+capital|protect\s+capital|safety\s+of\s+principal)\b", "capital_preservation", "Capital Preservation"),
        (r"\b(?:tax[- ]efficient|tax\s+saving|save\s+tax)\b", "tax_efficient", "Tax-Efficient Investing"),
        (r"\b(?:wealth\s+creation|build\s+wealth|long[-\s]?term\s+wealth|capital\s+compounding|long[-\s]?term\s+growth|capital\s+appreciation|aggressive\s+growth|high\s+growth|compounding)\b", "wealth_creation", "Long-Term Wealth Creation"),
        (r"\b(?:dividend\s+income|regular\s+income|monthly\s+income|passive\s+income|cash\s+flow)\b", "income_generation", "Dividend & Income Generation"),
        (r"\b(?:save\s+for|building|build|create|aim\s+for|investing\s+for|setting\s+aside)\s+(?:an?\s+)?(?:emergency|safety\s+buffer)\b|\b(?:goal\s+is|target\s+is)\s+(?:an?\s+)?(?:emergency|safety\s+buffer)\b", "emergency_fund", "Emergency Safety Reserve"),
    ]

    for idx, (pattern, g_type, default_name) in enumerate(goal_triggers):
        m = re.search(pattern, clean)
        if m:
            start_pos = max(0, m.start() - 35)
            end_pos = min(len(clean), m.end() + 75)
            fwd_window = clean[m.start():min(len(clean), m.end() + 45)].split(".")[0]
            window = clean[start_pos:end_pos]

            horizon_m = parse_investment_horizon(fwd_window) or parse_investment_horizon(window)
            target_amt = None
            # Only capture a goal target amount when goal-target context exists inside the local window
            if re.search(r"\b(?:need|target|corpus|worth|want)\b", window):
                target_amt = parse_indian_currency_amount(window)

            h_cat = HorizonCategory.NOT_SPECIFIED
            if horizon_m:
                if horizon_m <= 36:
                    h_cat = HorizonCategory.SHORT_TERM
                elif horizon_m <= 84:
                    h_cat = HorizonCategory.MEDIUM_TERM
                else:
                    h_cat = HorizonCategory.LONG_TERM

            goals.append(
                ExtractedGoalItem(
                    goal_name=default_name,
                    goal_type=g_type,
                    target_amount=target_amt,
                    horizon_months=horizon_m,
                    horizon_years=round(horizon_m / 12, 1) if horizon_m else None,
                    time_horizon_category=h_cat,
                    priority=len(goals) + 1,
                    source_span=m.group(0).strip(),
                    extraction_status=ExtractionStatus.EXPLICIT,
                )
            )

    return goals


# Picks out stocks and share counts the user says they already own.
def extract_existing_holdings(text: str) -> List[ExtractedExistingHolding]:
    """Extracts existing equity holdings from freeform text via CompanyResolutionService."""
    clean = text.strip()
    if not clean:
        return []

    own_triggers = r"\b(?:already\s+own|already\s+have|currently\s+hold|currently\s+own|existing\s+portfolio|existing\s+holdings?|i\s+hold|shares?\s+(?:of|in)|units?\s+(?:of|in)|stocks?\s+(?:of|in)|equit(?:y|ies)\s+(?:of|in)|my\s+portfolio\s+has)\b"
    has_qty_phrase = r"\b\d[\d,]*(?:\.\d+)?\s*(?:shares?|stocks?|units?|equit(?:y|ies))\s*(?:of|in)\b"
    if not re.search(own_triggers, clean, re.IGNORECASE) and not re.search(has_qty_phrase, clean, re.IGNORECASE):
        return []

    holdings: List[ExtractedExistingHolding] = []
    seen_symbols: Set[str] = set()
    sentences = re.split(r"(?<!\d)[.;\n](?!\d)", clean)
    for sent in sentences:
        sent_str = sent.strip()
        if not sent_str:
            continue
        sent_is_own = bool(
            re.search(own_triggers, sent_str, re.IGNORECASE)
            or re.search(has_qty_phrase, sent_str, re.IGNORECASE)
        )
        sub_clauses = re.split(r"(?<!\d),(?!\d)|\band\b", sent_str, flags=re.IGNORECASE)
        for c in sub_clauses:
            c_str = c.strip()
            if not c_str:
                continue
            if re.search(r"\b(?:want\s+to\s+(?:invest|allocate|put|buy|avoid|exclude)|to\s+invest|exclude|avoid|prefer\s+not|emergency\s+(?:fund|reserve))\b", c_str, re.IGNORECASE):
                continue
            has_clause_own = bool(
                re.search(own_triggers, c_str, re.IGNORECASE)
                or re.search(has_qty_phrase, c_str, re.IGNORECASE)
                or re.search(r"(?:(?<!\w)₹|\b(?:rs\.?|inr))\s*\d", c_str, re.IGNORECASE)
            )
            if not has_clause_own and not sent_is_own:
                continue
            entities = company_resolution_service.extract_and_resolve_companies_from_text(c_str)
            if not entities:
                continue

            qty = None
            qm_num = re.search(
                r"\b(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:shares?|units?|stocks?|equities)\b",
                c_str,
                re.IGNORECASE,
            )
            if qm_num:
                try:
                    v = float(qm_num.group(1).replace(",", ""))
                    if v > 0:
                        qty = int(round(v))
                except ValueError:
                    pass
            if qty is None:
                for qm in re.finditer(r"\b([a-zA-Z0-9\.\-]+)\s*(?:shares?|units?|stocks?|equities)\b", c_str, re.IGNORECASE):
                    raw_q = qm.group(1).strip()
                    v = words_to_number(raw_q)
                    if v is None:
                        try:
                            v = float(raw_q)
                        except ValueError:
                            pass
                    if v and v > 0:
                        qty = int(round(v))
                        break

            val = None
            vm = re.search(r"(?:(?<!\w)₹|\b(?:rs\.?|inr))\s*([0-9\.,]+(?:\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs|l|k|thousand))?|\b(?:one|two|three|four|five|ten|twenty|fifty|hundred|thousand|lakh)\b[\w\s\.-]*)", c_str, re.IGNORECASE)
            if vm:
                parsed = financial_number_parser.parse_expression(vm.group(0))
                if parsed and parsed.normalized_value:
                    val = float(parsed.normalized_value)

            for entity in entities:
                if entity.resolved_symbol and entity.resolved_symbol not in seen_symbols:
                    seen_symbols.add(entity.resolved_symbol)
                    holdings.append(
                        ExtractedExistingHolding(
                            symbol=entity.resolved_symbol,
                            company_name=entity.company_name,
                            exchange=entity.exchange,
                            quantity=qty,
                            current_value=val,
                            source_span=c_str,
                        )
                    )
    return holdings


# Finds specific stocks the user says they want to include or prefer.
def extract_preferred_securities(text: str, excluded_symbols: Optional[Set[str]] = None) -> List[ExtractedSecurityPreference]:
    """Extracts positive company/ticker inclusions via CompanyResolutionService."""
    clean = text.strip()
    if not clean:
        return []

    excluded = excluded_symbols or set()
    pref_triggers = r"\b(?:include|invest\s+in|exposure\s+to|buy|prefer|interested\s+in|tilt\s+towards|favour|favor|like|love|want|looking\s+for|add)\s+([^.;\n]+)"
    matches = re.finditer(pref_triggers, clean, re.IGNORECASE)

    pref_list: List[ExtractedSecurityPreference] = []
    seen: Set[str] = set()
    for m in matches:
        span = m.group(1)
        # Do not include negative clause after 'but avoid' inside same sentence
        span = re.split(
            r"\b(?:but|except|excluding|avoid|strictly\s+avoid|drop|ban|without)\b",
            span,
            flags=re.IGNORECASE,
        )[0]
        entities = company_resolution_service.extract_and_resolve_companies_from_text(span)
        for e in entities:
            if e.resolved_symbol and e.resolved_symbol not in seen and e.resolved_symbol not in excluded:
                seen.add(e.resolved_symbol)
                pref_list.append(
                    ExtractedSecurityPreference(
                        company_name=e.company_name,
                        resolved_symbol=e.resolved_symbol,
                        exchange=e.exchange,
                        bse_code=e.bse_code,
                        isin=e.isin,
                        confidence=e.confidence,
                        source_span=span.strip(),
                    )
                )
    return pref_list


# Flags vague company names that need the user to clarify which exact stock they meant.
def extract_ambiguous_security_mentions(text: str) -> List[ConditionalConstraintItem]:
    """Detects ambiguous group/umbrella names in exclusion clauses (e.g. 'avoid Tata', 'exclude HDFC')."""
    clean = text.strip()
    if not clean:
        return []
    excl_triggers = r"\b(?:exclude|avoid|strictly\s+avoid|do\s+not\s+buy|don\'?t\s+buy|stay\s+away\s+from|drop|ban|without)\s+([^.;\n]+)"
    items: List[ConditionalConstraintItem] = []
    seen_mentions: Set[str] = set()
    for m in re.finditer(excl_triggers, clean, re.IGNORECASE):
        span = re.split(
            r"\b(?:but|except|include|prefer|invest\s+in|add|want|favor|favour|focus|large[- ]?cap|mid[- ]?cap|small[- ]?cap|max|target|rebalanc)\b",
            m.group(1),
            flags=re.IGNORECASE,
        )[0]
        parts = re.split(r"[,;]|\b(?:and|or|also|plus)\b", span, flags=re.IGNORECASE)
        for raw_part in parts:
            chunk = raw_part.strip(" .!?")
            if not chunk or len(chunk) < 2:
                continue
            res = company_resolution_service.resolve_company(chunk)
            if res.is_ambiguous and not res.matched_symbol and res.candidate_matches:
                key = chunk.lower()
                if key not in seen_mentions:
                    seen_mentions.add(key)
                    match_labels = [
                        (getattr(cm, "symbol", None) or getattr(cm, "company_name", None) or "").strip()
                        if not isinstance(cm, dict)
                        else (cm.get("symbol") or cm.get("company_name") or "").strip()
                        for cm in (res.candidate_matches or [])[:5]
                    ]
                    match_labels = [lbl for lbl in match_labels if lbl]
                    items.append(
                        ConditionalConstraintItem(
                            condition_text=chunk,
                            constraint_type="ambiguous_security_exclusion",
                            target=", ".join(match_labels) or chunk,
                            requires_confirmation=True,
                        )
                    )
    return items


# Finds specific stocks the user explicitly says to avoid or exclude.
def extract_excluded_securities(text: str) -> List[ExtractedSecurityPreference]:
    """Extracts explicitly excluded stocks/companies via CompanyResolutionService."""
    clean = text.strip()
    if not clean:
        return []
    excl_triggers = r"\b(?:exclude|avoid|strictly\s+avoid|do\s+not\s+buy|don\'?t\s+buy|stay\s+away\s+from|drop|ban|without)\s+([^.;\n]+)"
    matches = re.finditer(excl_triggers, clean, re.IGNORECASE)
    excl_list: List[ExtractedSecurityPreference] = []
    seen: Set[str] = set()
    for m in matches:
        span = m.group(1)
        # Stop before contrasting inclusion/constraint clauses in the same sentence
        span = re.split(
            r"\b(?:but|except|include|prefer|invest\s+in|add|want|favor|favour|focus|large[- ]?cap|mid[- ]?cap|small[- ]?cap|max|target|rebalanc)\b",
            span,
            flags=re.IGNORECASE,
        )[0]
        entities = company_resolution_service.extract_and_resolve_companies_from_text(span)
        for e in entities:
            if e.resolved_symbol and e.resolved_symbol not in seen:
                seen.add(e.resolved_symbol)
                excl_list.append(
                    ExtractedSecurityPreference(
                        company_name=e.company_name,
                        resolved_symbol=e.resolved_symbol,
                        exchange=e.exchange,
                        bse_code=e.bse_code,
                        isin=e.isin,
                        confidence=e.confidence,
                        source_span=span.strip(),
                    )
                )
    return excl_list


# Captures detailed sector rules such as caps or explicit 'avoid' / 'no preference' instructions.
def extract_sector_constraints(text: str) -> List[ExtractedSectorConstraint]:
    """Extracts quantitative sector allocation constraints (e.g. 'not more than 20% in banking')."""
    clean = text.strip()
    if not clean:
        return []

    constraints: List[ExtractedSectorConstraint] = []
    clauses = re.split(r"(?<!\d)[.,;\n](?!\d)", clean)
    sorted_aliases = sorted(CANONICAL_SECTORS.keys(), key=len, reverse=True)
    seen_sectors: Set[str] = set()

    for c in clauses:
        clause = _mask_non_investment_sector_nouns(c)
        c_low = clause.lower().strip()
        if not c_low:
            continue

        matched_sectors: Set[str] = set()
        for alias in sorted_aliases:
            if re.search(r"\b" + re.escape(alias) + r"\b", c_low):
                if alias == "it" and not (
                    re.search(r"\bIT\b", clause)
                    or "tech" in c_low
                    or "software" in c_low
                    or "information technology" in c_low
                ):
                    continue
                matched_sectors.add(CANONICAL_SECTORS[alias])

        if not matched_sectors:
            continue

        if "%" in c or "percent" in c_low or "pct" in c_low or any(
            op_w in c_low for op_w in ["more than", "less than", "at most", "at least", "cap", "limit", "exceed", "up to"]
        ):
            parsed = financial_number_parser.parse_expression(c)
            if parsed and (parsed.semantic_type == "PERCENTAGE" or parsed.unit == "PERCENT" or "%" in c or "percent" in c_low):
                val = parsed.normalized_value if parsed.normalized_value is not None else (parsed.max_value or 20.0)
                op = parsed.comparison_operator.value
                for sec in matched_sectors:
                    if sec not in seen_sectors:
                        seen_sectors.add(sec)
                        constraints.append(
                            ExtractedSectorConstraint(
                                sector=sec,
                                operator=op,
                                value=val,
                                unit="PERCENT",
                                source_span=c.strip(),
                            )
                        )
    return constraints


# Extracts portfolio style rules like low-debt, dividend focus, liquidity, or max single-stock caps.
def extract_portfolio_constraints_and_style(text: str) -> Dict[str, Any]:
    """Extracts advanced portfolio constraints (single-stock cap, sector cap, return/vol targets, cap-tier, rebalancing)."""
    lower = text.lower()
    out: Dict[str, Any] = {
        "max_single_stock_pct": None,
        "max_sector_pct": None,
        "target_return_pct": None,
        "max_drawdown_pct": None,
        "target_volatility_pct": None,
        "market_cap_preference": None,
        "rebalancing_preference": None,
        "min_liquidity_notes": None,
        "unsupported_requirements": [],
    }

    m_stock = re.search(
        r"\b(?:max(?:imum)?\s+single[- ]stock(?:\s+(?:cap|limit|exposure|weight))?\s*(?:of|at|<=)?\s*(\d+(?:\.\d+)?)\s*%|"
        r"single[- ]stock\s+(?:cap|limit|exposure)\s*(?:of|at|<=)?\s*(\d+(?:\.\d+)?)\s*%|"
        r"(?:max(?:imum)?|cap(?:ped)?)\s+(?:at\s+)?(\d+(?:\.\d+)?)\s*%\s*(?:per\s+stock|in\s+(?:any\s+)?single\s+stock)|"
        r"no\s+single\s+stock\s+(?:above|over|more\s+than)\s*(\d+(?:\.\d+)?)\s*%)",
        lower,
    )
    if m_stock:
        raw_pct = next((g for g in m_stock.groups() if g is not None), None)
        if raw_pct:
            out["max_single_stock_pct"] = float(raw_pct)

    m_sec_cap = re.search(
        r"\b(?:max(?:imum)?\s+sector(?:\s+exposure)?|sector\s+(?:cap|limit|ceiling)|any\s+(?:single\s+)?sector\s+(?:at|to|under|below))\s*(?:of|at|<=)?\s*(\d+(?:\.\d+)?)\s*%",
        lower,
    )
    if m_sec_cap:
        out["max_sector_pct"] = float(m_sec_cap.group(1))

    m_ret = re.search(
        r"\b(?:target(?:ing)?\s+(?:annual\s+)?returns?|expected\s+return|aim(?:ing)?\s+for)\s*(?:of|around|at)?\s*(\d+(?:\.\d+)?)\s*%(?:\s*(?:cagr|p\.?a\.?|per\s+annum|annually))?",
        lower,
    )
    if m_ret:
        out["target_return_pct"] = float(m_ret.group(1))

    m_dd = re.search(
        r"\b(?:max(?:imum)?\s+drawdown|drawdown\s+(?:limit|tolerance|under|below)|cap\s+drawdown\s+at)\s*(?:of|at|under|below)?\s*(\d+(?:\.\d+)?)\s*%",
        lower,
    )
    if m_dd:
        out["max_drawdown_pct"] = float(m_dd.group(1))

    m_vol = re.search(
        r"\b(?:volatility\s+(?:under|below|cap|limit|target)|max(?:imum)?\s+volatility)\s*(?:of|at)?\s*(\d+(?:\.\d+)?)\s*%",
        lower,
    )
    if m_vol:
        out["target_volatility_pct"] = float(m_vol.group(1))

    if any(w in lower for w in ["large-cap", "large cap", "bluechip", "blue-chip", "nifty 50"]):
        out["market_cap_preference"] = "large_cap"
    elif any(w in lower for w in ["mid-cap", "mid cap", "midcap"]):
        out["market_cap_preference"] = "mid_cap"
    elif any(w in lower for w in ["small-cap", "small cap", "smallcap"]):
        out["market_cap_preference"] = "small_cap"
    elif any(w in lower for w in ["multi-cap", "multi cap", "flexi cap"]):
        out["market_cap_preference"] = "multi_cap"

    if any(w in lower for w in ["monthly rebalance", "monthly rebalancing", "rebalance monthly"]):
        out["rebalancing_preference"] = "monthly"
    elif any(w in lower for w in ["quarterly rebalance", "quarterly rebalancing", "rebalance quarterly"]):
        out["rebalancing_preference"] = "quarterly"
    elif any(w in lower for w in ["annual rebalance", "annual rebalancing", "yearly rebalancing", "rebalance annually"]):
        out["rebalancing_preference"] = "annual"

    m_liq = re.search(r"\b(?:high\s+liquidity|minimum\s+(?:daily\s+)?(?:liquidity|adtv|turnover)[^.;\n]*|highly\s+liquid\s+stocks?)\b", text, re.IGNORECASE)
    if m_liq:
        out["min_liquidity_notes"] = m_liq.group(0).strip()

    # Unsupported asset classes / unrealistic guarantees
    unsupported_checks = [
        (r"\b(?:futures|options|f&o|fno|derivatives|call\s+options?|put\s+options?)\b", "Derivatives / F&O strategies are outside Lucid's long-only cash equity delivery scope."),
        (r"\b(?:crypto(?:currency)?|bitcoin|ethereum|web3\s+tokens?)\b", "Cryptocurrencies are outside NSE/BSE regulated cash-market equity scope."),
        (r"\b(?:intraday|scalping|btst|margin\s+trading|leverage)\b", "Intraday/margin trading is unsupported; Lucid enforces 100% cash delivery equity allocation."),
        (r"\b(?:us\s+stocks?|nasdaq|s&p\s*500|international\s+equit(?:y|ies)|forex)\b", "Foreign equities and forex are unsupported; Lucid covers NSE/BSE Indian equities."),
        (r"\b(?:guaranteed\s+returns?|assured\s+returns?|risk-free\s+equity)\b", "Guaranteed returns cannot be offered on equity investments, which carry market volatility."),
    ]
    for pat, reason in unsupported_checks:
        um = re.search(pat, text, re.IGNORECASE)
        if um:
            out["unsupported_requirements"].append(
                UnsupportedRequirementItem(requirement_text=um.group(0).strip(), reason=reason)
            )

    # Check unknown/unsupported custom sector phrases when user explicitly writes "focus on X sector" / "invest in X sector"
    sec_phrase_m = re.finditer(r"\b(?:invest\s+in|focus\s+on|prefer|include|exclude|avoid)\s+([a-zA-Z\s&-]{3,30}?)\s+sector\b", lower)
    for sm in sec_phrase_m:
        cand_sec = sm.group(1).strip()
        words = cand_sec.split()
        tail = " ".join(words[-2:]) if len(words) > 2 else cand_sec
        if cand_sec not in CANONICAL_SECTORS and tail not in CANONICAL_SECTORS:
            if not any(alias in cand_sec for alias in CANONICAL_SECTORS):
                out["unsupported_requirements"].append(
                    UnsupportedRequirementItem(
                        requirement_text=f"{sm.group(1).strip()} sector",
                        reason="Sector name not mapped in Lucid's canonical NSE/BSE GICS/industry taxonomy; please clarify.",
                    )
                )

    return out
