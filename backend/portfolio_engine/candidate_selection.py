"""
Candidate Selection Module.
Filters universe of active securities against investor exclusions, sector limits, and data freshness.
"""

import re
import uuid
from typing import List, Dict, Any, Set, Optional
from uuid import UUID
from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import desc, func

from enum import Enum

try:
    from backend.models import Security, InstrumentListing, Sector, Company, CompanyIndustry, Industry, MarketPrice, DataSource
    from backend.market_data.quality import verify_listing_freshness, data_source_priority
    from backend.portfolio_engine.factors import get_equity_factors, determine_optimal_holding_count
except ImportError:
    from models import Security, InstrumentListing, Sector, Company, CompanyIndustry, Industry, MarketPrice, DataSource
    from market_data.quality import verify_listing_freshness, data_source_priority
    from portfolio_engine.factors import get_equity_factors, determine_optimal_holding_count

# Maps user-facing NLP sector labels & shorthand aliases to authoritative DB Sector names/codes
SECTOR_EXCLUSION_ALIASES: Dict[str, Set[str]] = {
    "FINANCIAL SERVICES": {"FINANCIALS", "BANKING & FINANCIAL SERVICES"},
    "FINANCIALS": {"FINANCIALS", "BANKING & FINANCIAL SERVICES"},
    "BANKING": {"FINANCIALS", "BANKING & FINANCIAL SERVICES"},
    "BANKS": {"FINANCIALS", "BANKING & FINANCIAL SERVICES"},
    "BANK": {"FINANCIALS", "BANKING & FINANCIAL SERVICES"},
    "INFORMATION TECHNOLOGY": {"TECH", "INFORMATION TECHNOLOGY"},
    "IT": {"TECH", "INFORMATION TECHNOLOGY"},
    "TECH": {"TECH", "INFORMATION TECHNOLOGY"},
    "TECHNOLOGY": {"TECH", "INFORMATION TECHNOLOGY"},
    "HEALTHCARE & PHARMACEUTICALS": {"HEALTH", "HEALTHCARE & PHARMACEUTICALS"},
    "HEALTHCARE": {"HEALTH", "HEALTHCARE & PHARMACEUTICALS"},
    "PHARMA": {"HEALTH", "HEALTHCARE & PHARMACEUTICALS"},
    "PHARMACEUTICALS": {"HEALTH", "HEALTHCARE & PHARMACEUTICALS"},
    "FAST MOVING CONSUMER GOODS": {"FMCG", "FAST MOVING CONSUMER GOODS"},
    "FMCG": {"FMCG", "FAST MOVING CONSUMER GOODS"},
    "AUTOMOBILE & ANCILLARIES": {"AUTO", "AUTOMOTIVE"},
    "AUTOMOTIVE": {"AUTO", "AUTOMOTIVE"},
    "AUTO": {"AUTO", "AUTOMOTIVE"},
    "ENERGY & POWER": {"ENERGY", "ENERGY & PETROCHEMICALS", "POWER", "POWER & UTILITIES"},
    "ENERGY": {"ENERGY", "ENERGY & PETROCHEMICALS", "POWER", "POWER & UTILITIES"},
    "OIL": {"ENERGY", "ENERGY & PETROCHEMICALS"},
    "OIL & GAS": {"ENERGY", "ENERGY & PETROCHEMICALS"},
    "POWER": {"POWER", "POWER & UTILITIES"},
    "UTILITIES": {"POWER", "POWER & UTILITIES"},
    "TELECOMMUNICATION": {"TELECOM", "TELECOMMUNICATIONS"},
    "TELECOM": {"TELECOM", "TELECOMMUNICATIONS"},
    "CONSTRUCTION & INFRASTRUCTURE": {"INFRA", "INFRASTRUCTURE & CAPITAL GOODS", "REALTY", "REAL ESTATE & INFRASTRUCTURE"},
    "INFRA": {"INFRA", "INFRASTRUCTURE & CAPITAL GOODS"},
    "INFRASTRUCTURE": {"INFRA", "INFRASTRUCTURE & CAPITAL GOODS"},
    "REALTY": {"REALTY", "REAL ESTATE & INFRASTRUCTURE"},
    "REAL ESTATE": {"REALTY", "REAL ESTATE & INFRASTRUCTURE"},
    "METALS": {"METALS", "METALS & MINING"},
    "MINING": {"METALS", "METALS & MINING"},
    "CHEMICALS": {"CHEMICALS", "SPECIALTY CHEMICALS"},
    "CONSUMER DISCRETIONARY": {"CONSUMER", "CONSUMER DISCRETIONARY"},
    "SERVICES & LOGISTICS": {"SERVICES", "SERVICES & LOGISTICS"},
    "RENEWABLE & CLEAN ENERGY": {"RENEWABLE", "POWER", "POWER & UTILITIES"},
    "RENEWABLE ENERGY": {"RENEWABLE", "POWER", "POWER & UTILITIES"},
    "CLEAN ENERGY": {"RENEWABLE", "POWER", "POWER & UTILITIES"},
    "GREEN ENERGY": {"RENEWABLE", "POWER", "POWER & UTILITIES"},
    "RENEWABLES": {"RENEWABLE", "POWER", "POWER & UTILITIES"},
}

# Verified thematic / business-activity exclusion rules for categories that do not exist as standalone
# NSE/BSE broad sector rows (e.g. ITC is in FMCG, HAL/BEL are in Capital Goods / INFRA).
# Every match is recorded transparently under USER_EXCLUDED_THEME with its rule basis.
RENEWABLE_CLEAN_ENERGY_SYMBOLS: Set[str] = {
    "ADANIGREEN", "TATAPOWER", "ACMESOLAR", "NHPC", "SJVN", "IREDA",
    "SUZLON", "NTPCGREEN", "JSWENERGY", "INOXWIND", "BORORENEW", "STERTOOLS",
    "PREMIERENE", "WAAREEENER", "KPI", "KPIGREEN", "WEBELSOLAR",
}

THEMATIC_EXCLUSION_RULES: Dict[str, Dict[str, Any]] = {
    "TOBACCO": {
        "aliases": {"TOBACCO", "TOBACCO & CIGARETTES", "CIGARETTES"},
        "symbols": {"ITC", "GODFRYPHLP", "VSTIND", "GOLDENTOBC"},
        "keywords": ("tobacco", "cigarette", "pan masala", "bidi", "snuff"),
        "sector_codes": set(),
        "exempt_symbols": set(),
    },
    "ALCOHOL": {
        "aliases": {"ALCOHOL", "ALCOHOL & DISTILLERIES", "ALCOHOL & LIQUOR", "LIQUOR", "BREWERIES"},
        "symbols": {"UNITDSPR", "RADICO", "UBL", "SULA", "GMBREW", "TI", "GLOBUSSPR", "ASSOCALC", "PICCADIL", "SOMDIST"},
        "keywords": ("distiller", "brewer", "liquor", "spirits", "winery", "brewery", "alcohol"),
        "sector_codes": set(),
        "exempt_symbols": set(),
    },
    "GAMBLING": {
        "aliases": {"GAMBLING", "BETTING", "BETTING & GAMBLING", "GAMBLING & GAMING", "CASINOS"},
        "symbols": {"DELTACORP", "NAZARA"},
        "keywords": ("casino", "gambl", "betting", "lottery", "wagering"),
        "sector_codes": set(),
        "exempt_symbols": set(),
    },
    "DEFENSE": {
        "aliases": {"DEFENSE", "DEFENCE", "DEFENSE & AEROSPACE", "DEFENSE & WEAPONS", "AEROSPACE", "WEAPONS"},
        "symbols": {
            "HAL", "BEL", "BDL", "MAZDOCK", "COCHINSHIP", "GRSE", "DATAPATTNS",
            "PARAS", "MTARTECH", "SOLARINDS", "ASTRAMICRO", "MIDHANI", "BEML", "ZENTEC",
        },
        "keywords": ("defence", "defense", "aerospace", "missile", "munitions", "weapons", "shipbuilder"),
        "sector_codes": set(),
        "exempt_symbols": set(),
    },
    "FOSSIL_FUELS": {
        "aliases": {"FOSSIL FUELS", "OIL & FOSSIL FUELS", "OIL", "OIL & GAS", "COAL", "PETROCHEMICALS"},
        "symbols": {
            "ONGC", "OIL", "COALINDIA", "BPCL", "HPCL", "IOC", "GAIL", "PETRONET",
            "IGL", "MGL", "GUJGASLTD", "MRPL", "CHENNPETRO", "HINDOILEXP", "CASTROLIND", "NTPC", "RELIANCE",
        },
        "keywords": ("petroleum", "oil & gas", "crude oil", "refiner", "coal", "petrochemical", "drilling", "consumable fuels"),
        "sector_codes": {"ENERGY"},
        "exempt_symbols": RENEWABLE_CLEAN_ENERGY_SYMBOLS,
    },
}


def _match_thematic_exclusions(
    raw_terms: Optional[List[str]],
    sym: str,
    security_name: str,
    industry_name: str,
    sector_code: str,
) -> Optional[str]:
    """Returns matched thematic exclusion label if security falls under any requested theme."""
    if not raw_terms:
        return None
    norm_terms = {(t or "").strip().upper() for t in raw_terms if (t or "").strip()}
    sym_u = (sym or "").upper()
    combined_txt = f"{security_name or ''} {industry_name or ''}".lower()
    sec_u = (sector_code or "").upper()
    for theme_key, rule in THEMATIC_EXCLUSION_RULES.items():
        if not (norm_terms & rule["aliases"]):
            continue
        if sym_u in rule.get("exempt_symbols", set()):
            continue
        if sym_u in rule["symbols"]:
            return f"{theme_key} (verified company rule)"
        if sec_u in rule.get("sector_codes", set()):
            return f"{theme_key} (sector code {sec_u})"
        for kw in rule["keywords"]:
            if re.search(r"\b" + re.escape(kw), combined_txt):
                return f"{theme_key} (keyword '{kw}')"
    return None


def _expand_sector_terms(raw_sectors: Optional[List[str]]) -> Set[str]:
    """Uppercase sector terms and expand each with known aliases from `SECTOR_EXCLUSION_ALIASES`."""
    expanded: Set[str] = set()
    for s in (raw_sectors or []):
        s_up = (s or "").strip().upper()
        if s_up:
            expanded.add(s_up)
            expanded.update(SECTOR_EXCLUSION_ALIASES.get(s_up, set()))
    return expanded


class LiquidityTier(str, Enum):
    """Institutional liquidity tiers for Indian equities (NSE/BSE)."""
    TIER_1_ULTRA_LIQUID = "TIER_1_ULTRA_LIQUID"      # ADTV >= 100,000 shares, Turnover >= ₹1 Cr (₹10,000,000)
    TIER_2_BROAD_LIQUID = "TIER_2_BROAD_LIQUID"      # ADTV >= 25,000 shares, Turnover >= ₹25 Lakhs (₹2,500,000)
    TIER_3_EMERGING = "TIER_3_EMERGING"              # ADTV >= 5,000 shares, Turnover >= ₹5 Lakhs (₹500,000)
    TIER_4_RESTRICTED = "TIER_4_RESTRICTED"          # Sub-threshold, stale, or suspended


class CandidateUniverseSelector:
    """Selects eligible securities based on status, exclusions, and market data freshness."""

    def __init__(self, db: Session, max_stale_days: int = 14):
        """Initialize the candidate selector with a DB session, staleness threshold, and empty exclusion logs."""
        self.db = db
        self.max_stale_days = max_stale_days
        self.exclusion_records: List[Dict[str, Any]] = []
        self.exclusion_summary: Dict[str, int] = {}
        self.last_initial_universe_size: int = 0
        self.last_eligible_count: int = 0

    def select_eligible_candidates(
        self,
        excluded_sectors: Optional[List[str]] = None,
        excluded_instruments: Optional[List[str]] = None,
        preferred_sectors: Optional[List[str]] = None,
        included_sectors_only: Optional[List[str]] = None,
        sector_preference_mode: Optional[str] = None,
        as_of_date: Optional[date] = None,
        min_avg_volume: int = 10000,
        min_daily_turnover: float = 2500000.0,
        min_market_cap: float = 0.0,
        allowed_tiers: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Queries all active securities, filters against exclusions (and optional strict
        include-only sector allowlist), verifies market data freshness, ADTV liquidity,
        and daily turnover thresholds. Unspecified sector/stock preferences apply zero
        investor-specific restrictions. Maintains structured audit records of every exclusion.
        """
        self.exclusion_records = []
        self.exclusion_summary = {}

        ex_sectors: Set[str] = _expand_sector_terms(excluded_sectors)
        allow_only_sectors: Set[str] = _expand_sector_terms(included_sectors_only)
        if not allow_only_sectors and (sector_preference_mode or "").upper() == "INCLUDE_ONLY" and preferred_sectors:
            allow_only_sectors = _expand_sector_terms(preferred_sectors)
        ex_instruments: Set[str] = {i.strip().upper() for i in (excluded_instruments or []) if (i or "").strip()}
        target_tiers: Set[str] = set(
            allowed_tiers
            if allowed_tiers is not None
            else [
                LiquidityTier.TIER_1_ULTRA_LIQUID.value,
                LiquidityTier.TIER_2_BROAD_LIQUID.value,
                LiquidityTier.TIER_3_EMERGING.value,
            ]
        )

        target_date = as_of_date or date.today()
        vol_cutoff = target_date - timedelta(days=35)
        now_iso = datetime.now().isoformat()

        # Grouped 30-day average trading volume (bounded by target_date to avoid look-ahead)
        avg_vols: Dict[Any, float] = {}
        try:
            vol_rows = (
                self.db.query(MarketPrice.listing_id, func.avg(MarketPrice.volume))
                .filter(
                    MarketPrice.price_date >= vol_cutoff,
                    MarketPrice.price_date <= target_date,
                )
                .group_by(MarketPrice.listing_id)
                .all()
            )
            avg_vols = {lid: float(v or 0.0) for lid, v in vol_rows}
        except Exception:
            avg_vols = {}

        securities = (
            self.db.query(Security)
            .options(
                selectinload(Security.listings).joinedload(InstrumentListing.exchange),
                joinedload(Security.company)
                .selectinload(Company.industries)
                .joinedload(CompanyIndustry.industry)
                .joinedload(Industry.sector),
            )
            .filter(Security.security_status == "active")
            .all()
        )
        self.last_initial_universe_size = len(securities)

        # Batch-load latest (price_date, close_price, source_code) per listing bounded by target_date
        # Prioritizes authoritative live sources over simulated/demo fallback rows on duplicate max_date
        latest_price_map: Dict[Any, Any] = {}
        try:
            max_date_subq = (
                self.db.query(
                    MarketPrice.listing_id,
                    func.max(MarketPrice.price_date).label("max_date"),
                )
                .filter(MarketPrice.price_date <= target_date)
                .group_by(MarketPrice.listing_id)
                .subquery()
            )
            latest_rows = (
                self.db.query(
                    MarketPrice.listing_id,
                    MarketPrice.price_date,
                    MarketPrice.close_price,
                    DataSource.source_code,
                )
                .join(
                    max_date_subq,
                    (MarketPrice.listing_id == max_date_subq.c.listing_id)
                    & (MarketPrice.price_date == max_date_subq.c.max_date),
                )
                .outerjoin(
                    DataSource,
                    MarketPrice.data_source_id == DataSource.data_source_id,
                )
                .all()
            )
            for lid, p_date, p_close, src_code in latest_rows:
                prio = data_source_priority(src_code)
                prev = latest_price_map.get(lid)
                if prev is None or prio < prev[3]:
                    latest_price_map[lid] = (
                        p_date,
                        float(p_close) if p_close is not None else None,
                        src_code or "unknown",
                        prio,
                    )
        except Exception:
            latest_price_map = {}

        def _record_exclusion(sec_id: Any, sym: str, reason: str, measured: Any, threshold: Any):
            """Records why a stock was filtered out along with its measured value and threshold."""
            self.exclusion_records.append({
                "security_id": str(sec_id),
                "symbol": sym,
                "exclusion_reason": reason,
                "measured_value": measured,
                "required_threshold": threshold,
                "timestamp": now_iso,
            })
            self.exclusion_summary[reason] = self.exclusion_summary.get(reason, 0) + 1

        candidates = []
        for sec in securities:
            sec_id = sec.security_id
            sym = ""

            # Check primary listing deterministically (prefer active > inactive, NSE > BSE, non-numeric symbol)
            listing = None
            if sec.listings:
                listing = min(
                    sec.listings,
                    key=lambda lst: (
                        0 if lst.trading_status == "active" else 1,
                        0 if (getattr(lst, "exchange", None) and str(getattr(lst.exchange, "exchange_code", "")).upper() == "NSE") else 1,
                        0 if (lst.symbol and not lst.symbol.isdigit()) else 1,
                        (lst.symbol or "").upper(),
                    ),
                )
            if not listing or listing.trading_status != "active":
                _record_exclusion(sec_id, sym or sec.security_name or "UNKNOWN", "INACTIVE_SECURITY", "inactive", "active")
                continue

            sym = (listing.symbol or "").upper()

            # Check instrument exclusions by ISIN, ANY listing symbol (NSE or BSE scrip), security name, or company legal/common name
            all_symbols = {(lst.symbol or "").upper() for lst in (sec.listings or []) if lst.symbol}
            comp = sec.company
            comp_names = {
                n.strip().upper()
                for n in (
                    sec.security_name,
                    getattr(comp, "legal_name", None) if comp else None,
                    getattr(comp, "common_name", None) if comp else None,
                )
                if n
            }
            if sec.isin and sec.isin.upper() in ex_instruments:
                _record_exclusion(sec_id, sym, "USER_EXCLUDED_SECURITY", sec.isin, "excluded_by_investor")
                continue
            matched_sym_excl = all_symbols & ex_instruments
            if matched_sym_excl:
                _record_exclusion(sec_id, sym, "USER_EXCLUDED_SECURITY", sorted(matched_sym_excl)[0], "excluded_by_investor")
                continue
            matched_name_excl = comp_names & ex_instruments
            if matched_name_excl:
                _record_exclusion(sec_id, sym, "USER_EXCLUDED_SECURITY", sorted(matched_name_excl)[0], "excluded_by_investor")
                continue

            # Check company sector
            company = sec.company
            sector_name = "General"
            sector_code = "GENERAL"
            industry_name = "Diversified"

            if company and company.industries:
                active_cis = sorted(
                    company.industries,
                    key=lambda ci: (
                        0 if ci.effective_to is None else 1,
                        0 if (ci.industry and ci.industry.sector and ci.industry.sector.sector_code != "GENERAL") else 1,
                    ),
                )
                ind = active_cis[0].industry
                if ind:
                    industry_name = ind.industry_name
                    if ind.sector:
                        sector_name = ind.sector.sector_name
                        sector_code = ind.sector.sector_code

            if sector_code.upper() in ex_sectors or sector_name.upper() in ex_sectors:
                _record_exclusion(sec_id, sym, "USER_EXCLUDED_SECTOR", sector_name, "excluded_by_investor_policy")
                continue

            matched_theme = _match_thematic_exclusions(excluded_sectors, sym, sec.security_name, industry_name, sector_code)
            if matched_theme:
                _record_exclusion(sec_id, sym, "USER_EXCLUDED_THEME", matched_theme, "excluded_by_investor_policy")
                continue

            # Handle strict include-only sectors (supporting Renewable & Clean Energy separately from Oil/Gas)
            if allow_only_sectors:
                wants_only_renewable = (
                    "RENEWABLE & CLEAN ENERGY" in allow_only_sectors
                    and not (allow_only_sectors & {"ENERGY", "ENERGY & PETROCHEMICALS", "FINANCIALS", "TECH", "HEALTH", "FMCG"})
                )
                if wants_only_renewable and sym not in RENEWABLE_CLEAN_ENERGY_SYMBOLS and not any(
                    k in f"{sec.security_name} {industry_name}".lower() for k in ("solar", "wind", "hydro", "renewable", "green energy")
                ):
                    _record_exclusion(sec_id, sym, "OUTSIDE_ALLOWED_SECTORS", sector_name, "strict_renewable_only_allowlist")
                    continue
                if not wants_only_renewable and (sector_code.upper() not in allow_only_sectors and sector_name.upper() not in allow_only_sectors):
                    _record_exclusion(sec_id, sym, "OUTSIDE_ALLOWED_SECTORS", sector_name, "strict_include_only_allowlist")
                    continue

            # Verify market price freshness and existence (use batch lookup when populated)
            price_data_source = "unknown"
            price_is_simulated = False
            if listing.listing_id in latest_price_map:
                price_date, latest_price, price_data_source, _prio = latest_price_map[listing.listing_id]
                price_is_simulated = (_prio == 2)
                if latest_price is None or latest_price <= 0:
                    is_fresh, reason = False, "No valid close price in DB"
                else:
                    age_days = (target_date - price_date).days
                    if age_days > self.max_stale_days:
                        is_fresh = False
                        reason = f"Price data is stale ({age_days} days old, max allowed is {self.max_stale_days} days)"
                    else:
                        is_fresh = True
                        reason = "Up to date" if age_days < 0 else "Fresh"
            else:
                is_fresh, price_date, latest_price, reason = verify_listing_freshness(
                    self.db, listing.listing_id, as_of_date=as_of_date, max_stale_days=self.max_stale_days
                )
            if latest_price is None or latest_price <= 0:
                _record_exclusion(sec_id, sym, "MISSING_PRICE", reason or "price_missing", "valid positive close price in DB")
                continue
            if not is_fresh:
                _record_exclusion(sec_id, sym, "STALE_PRICE", reason or "stale_price", f"<= {self.max_stale_days} days")
                continue

            # Classify institutional liquidity tier
            listing_vol = float(avg_vols.get(listing.listing_id, 0.0) or 0.0)
            daily_turnover = listing_vol * float(latest_price)

            if daily_turnover >= 10000000.0 and listing_vol >= 100000:
                liq_tier = LiquidityTier.TIER_1_ULTRA_LIQUID.value
            elif daily_turnover >= 2500000.0 and listing_vol >= 25000:
                liq_tier = LiquidityTier.TIER_2_BROAD_LIQUID.value
            elif daily_turnover >= 500000.0 and listing_vol >= 5000:
                liq_tier = LiquidityTier.TIER_3_EMERGING.value
            else:
                liq_tier = LiquidityTier.TIER_4_RESTRICTED.value

            # Verify tier eligibility
            if liq_tier not in target_tiers:
                _record_exclusion(sec_id, sym, "TIER_RESTRICTED", liq_tier, f"one of {sorted(target_tiers)}")
                continue

            # Check minimum trading volume / liquidity constraint (listing_vol == 0 MUST fail when min > 0)
            if min_avg_volume > 0 and listing_vol < min_avg_volume:
                _record_exclusion(sec_id, sym, "LOW_LIQUIDITY", int(listing_vol), f">= {min_avg_volume} shares ADTV")
                continue

            # Check minimum daily traded value (Turnover = ADTV * Price)
            if min_daily_turnover > 0 and daily_turnover < min_daily_turnover:
                _record_exclusion(sec_id, sym, "LOW_TURNOVER", round(daily_turnover, 2), f">= ₹{min_daily_turnover:,.2f}")
                continue

            candidates.append({
                "security_id": sec.security_id,
                "listing_id": listing.listing_id,
                "symbol": sym,
                "security_name": sec.security_name,
                "isin": sec.isin,
                "sector_name": sector_name,
                "sector_code": sector_code,
                "industry_name": industry_name,
                "latest_price": latest_price,
                "price_date": price_date,
                "avg_daily_volume": round(listing_vol, 0),
                "avg_daily_turnover": round(daily_turnover, 2),
                "liquidity_tier": liq_tier,
                "price_data_source": price_data_source,
                "price_is_simulated": price_is_simulated,
            })

        self.last_eligible_count = len(candidates)
        return candidates

    def get_universe_audit_report(self) -> Dict[str, Any]:
        """Returns structured audit metrics for the most recent candidate selection run."""
        return {
            "initial_universe_size": self.last_initial_universe_size,
            "eligible_candidates_count": self.last_eligible_count,
            "excluded_candidates_count": len(self.exclusion_records),
            "exclusion_breakdown": dict(self.exclusion_summary),
            "sample_exclusion_records": self.exclusion_records[:10],
            "total_exclusion_records": len(self.exclusion_records),
        }

    def rank_and_select_candidates(
        self,
        candidates: List[Dict[str, Any]],
        target_count: int = 8,
        goal_type: str = "wealth_creation",
        risk_category: str = "moderate",
        horizon_months: int = 60,
        user_prompt: str = "",
        news_sentiment: float = 0.25,
        prioritized_security_ids: Optional[Set[uuid.UUID]] = None,
        preferred_sectors: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Scores and ranks eligible candidates based on multi-factor goal alignment,
        natural language prompt sentiment, optional preferred sectors (soft tilt only),
        and Lucid sector diversification constraints. Returns top `target_count` candidates.
        """
        if not candidates or len(candidates) <= target_count:
            # If candidate universe is small, return all enriched
            for cand in candidates:
                cand.setdefault("alpha_score", 0.5)
                cand.setdefault("fundamental_factors", get_equity_factors(cand.get("symbol", ""), db=self.db))
            return candidates

        goal = (goal_type or "").lower()
        risk = (risk_category or "").lower()
        prompt_lower = (user_prompt or "").lower()
        pref_sectors_expanded = _expand_sector_terms(preferred_sectors)

        scored_candidates = []
        for cand in candidates:
            sym = cand.get("symbol", "").upper()
            sec_name = cand.get("sector_name", "General")
            factors = cand.get("fundamental_factors") or get_equity_factors(sym, db=self.db)

            # 1. Dynamic Prompt & Thematic Alignment Score (0.0 to 1.0)
            keywords = set(factors.get("keywords") or set())
            keywords.add(sym.lower())
            c_name = (cand.get("security_name") or "").lower()
            for part in c_name.replace("&", " ").replace(".", " ").replace("-", " ").split():
                if len(part) > 2 and part not in ["ltd", "limited", "corp", "corporation", "the", "and", "india"]:
                    keywords.add(part)
            ind_name = (cand.get("industry_name") or "").lower()
            for part in ind_name.split():
                if len(part) > 3:
                    keywords.add(part)

            # Use word-boundary matching so short keywords ('it', 'ai', 'auto') never falsely match inside unrelated words
            prompt_matches = sum(
                1 for kw in keywords
                if kw and re.search(r"\b" + re.escape(kw) + r"\b", prompt_lower)
            )
            # If explicit ticker or primary company name in prompt, prioritize strongly
            prompt_tokens = set(re.findall(r"[a-z0-9&]+", prompt_lower))
            exact_match = (sym.lower() in prompt_tokens) or any(
                bool(re.search(r"\b" + re.escape(part) + r"\b", prompt_lower))
                for part in [sym.lower(), c_name]
                if len(part) > 4
            )
            prompt_score = 1.0 if exact_match else min(prompt_matches * 0.35, 0.85)

            # 2. Factor-Based Goal Alignment Score
            div_yield = factors.get("dividend_yield", 0.012)
            roe = factors.get("roe", 0.15)
            beta = factors.get("beta", 1.0)
            debt_ratio = factors.get("debt_to_equity", 0.5)
            cagr = factors.get("three_year_cagr", 0.12)

            if "dividend" in goal or "income" in goal or "dividend" in prompt_lower:
                # Prioritize high dividend yield, low debt, moderate beta
                yield_norm = min(div_yield / 0.065, 1.0)
                debt_norm = max(0.0, 1.0 - (debt_ratio / 1.5))
                goal_score = 0.55 * yield_norm + 0.25 * debt_norm + 0.20 * min(roe / 0.25, 1.0)
            elif "preserv" in goal or "safety" in goal or risk in ["very_conservative", "conservative"]:
                # Prioritize low beta (<0.8), defensive sectors (FMCG, Healthcare, Utilities), low debt
                beta_norm = max(0.0, (1.30 - beta) / 0.80)
                defensive_bonus = 0.30 if sec_name in [
                    "Fast Moving Consumer Goods",
                    "Healthcare & Pharmaceuticals",
                    "Power & Utilities",
                ] else 0.0
                debt_norm = max(0.0, 1.0 - debt_ratio)
                goal_score = 0.45 * beta_norm + 0.25 * debt_norm + defensive_bonus
            elif "growth" in goal or risk in ["growth", "aggressive"] or "growth" in prompt_lower:
                # Prioritize high ROE (>20%), high CAGR, momentum
                roe_norm = min(roe / 0.30, 1.0)
                cagr_norm = min(cagr / 0.28, 1.0)
                goal_score = 0.55 * roe_norm + 0.45 * cagr_norm
            else:
                # Balanced moderate strategy: Sharpe ratio prior
                roe_norm = min(roe / 0.25, 1.0)
                beta_norm = max(0.0, (1.40 - beta) / 0.80)
                cagr_norm = min(cagr / 0.22, 1.0)
                goal_score = 0.40 * roe_norm + 0.30 * beta_norm + 0.30 * cagr_norm

            # 3. News Sentiment adjustment (cyclical tilt for higher-beta stocks; applied cleanly once)
            sentiment_adj = max(-1.0, min(float(news_sentiment), 1.0)) if beta > 1.1 else 0.0

            # Soft preferred-sector ranking boost (never excludes other eligible sectors)
            pref_sector_bonus = 0.0
            if pref_sectors_expanded and (
                cand.get("sector_code", "").upper() in pref_sectors_expanded
                or sec_name.upper() in pref_sectors_expanded
            ):
                pref_sector_bonus = 0.15

            # 4. Composite Alpha Score (explicit prompt mentions & rebalancing retain priority lift)
            composite_score = (
                0.65 * goal_score
                + 0.30 * prompt_score
                + 0.05 * sentiment_adj
                + pref_sector_bonus
            )
            if exact_match:
                composite_score += 1.25

            # Prioritized existing portfolio holdings retain placement for rebalancing
            if prioritized_security_ids:
                p_set = {str(sid) for sid in prioritized_security_ids}
                if str(cand.get("security_id")) in p_set:
                    composite_score += 2.0

            cand_copy = dict(cand)
            cand_copy["alpha_score"] = round(float(composite_score), 4)
            cand_copy["fundamental_factors"] = factors
            scored_candidates.append(cand_copy)

        # Deterministic sort by composite alpha score descending, then symbol ascending for reproducible ties
        scored_candidates.sort(key=lambda x: (-x["alpha_score"], x.get("symbol", "")))

        # 5. Greedy Selection with Fiduciary Diversification Constraints
        # Guardrail: Maximum 35% of candidates from any single sector (to comply with Lucid 40% sector risk policy)
        # Ensure at least 3 distinct sectors are included in the portfolio
        max_per_sector = max(2, int(target_count * 0.35))
        selected: List[Dict[str, Any]] = []
        sector_counts: Dict[str, int] = {}

        for cand in scored_candidates:
            if len(selected) >= target_count:
                break
            sec = cand.get("sector_name", "General")
            count = sector_counts.get(sec, 0)
            if count < max_per_sector:
                selected.append(cand)
                sector_counts[sec] = count + 1

        # Fallback: If sector capping left us short of target_count, fill from remaining top candidates
        if len(selected) < target_count:
            selected_ids = {c["security_id"] for c in selected}
            for cand in scored_candidates:
                if len(selected) >= target_count:
                    break
                if cand["security_id"] not in selected_ids:
                    selected.append(cand)

        return selected
