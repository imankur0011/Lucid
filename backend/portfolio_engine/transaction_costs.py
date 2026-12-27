"""
Indian Equity Capital Markets Transaction & Depository Cost Engine for Lucid Platform.
Authoritative source-verified calculation of statutory, exchange, IPFT, depository (DP),
and broker-related transaction costs under SEBI circulars, Exchange notices, Finance Acts,
Indian Stamp Act, GST Act, and broker/CDSL tariffs.

Authoritative Regulatory & Broker Sources (Verified November 30, 2026):
1. STT (Securities Transaction Tax):
   - Finance (No. 2) Act, 2004 read with Finance Act, 2024.
   - Equity Delivery BUY: 0.10% (0.001); Equity Delivery SELL: 0.10% (0.001).
2. NSE Cash Market Transaction Charges & IPFT Contribution:
   - NSE/FA/46730 (eff. Jan 1, 2021 - Mar 31, 2023): Rs. 345/Cr (0.00345%) tx + Rs. 0.01/Cr IPFT = Rs. 345.01/Cr.
   - NSE/FA/56129 (Mar 24, 2023, eff. Apr 1, 2023): Rs. 325/Cr (0.00325%) tx + Rs. 10/Cr (0.0001%) IPFT = Rs. 335/Cr.
   - NSE/FA/61137 (Mar 14, 2024 / Circ. 2/2024, eff. Apr 1, 2024): Rs. 322/Cr (0.00322%) tx + Rs. 10/Cr IPFT = Rs. 332/Cr.
   - SEBI/HO/MRD/TPD-1/P/CIR/2024/92 & NSE/FA/64323 (Sep 27, 2024, eff. Oct 1, 2024):
     Rs. 297/Cr (0.00297%) tx + Rs. 10/Cr (0.0001%) IPFT = Rs. 307/Cr (True-to-Label uniform tariff).
   - NSE/FA/73061 (Feb 27, 2026, eff. Mar 1, 2026):
     Rs. 306.99/Cr (0.0030699%) tx + Rs. 0.01/Cr (0.0000001%) IPFT = Rs. 307/Cr (zero net outflow change).
3. BSE Equity Segment Transaction Charges (BSE Master Circular 20250429-51 Sec 3.3):
   - Notice 20210210-42 (Feb 10, 2021, eff. Mar 1, 2021 - Nov 30, 2022): Group A, B & common non-exclusive slab
     Rs. 345/Cr up to Rs. 1,250 Cr monthly member turnover (client-facing Tier-1 pass-through: 0.00345%).
   - Notice 20221109-7 (Nov 9, 2022, eff. Dec 1, 2022) & Notice 20221124-22: Group A, B & non-exclusive
     E/F/FC/G/GC/I/W/T/NS/NT flat Rs. 375/Cr (0.00375%; billed monthly to members, per-trade client pass-through).
   - Exclusive E/F/FC/G/GC/I/W/T, Groups M/MT/TS/MS, and IF/IT/R (20170516-26, 20200305-21): Rs. 275/Cr (0.00275%).
   - Groups X/XT/Z (incl. merged XC/XD per 20171124-33): Rs. 10,000/Cr (0.10%).
   - Groups P/ZP Odd-Lot Demat T-day gross levy (20150105-34): Rs. 1,00,000/Cr (1.00%), offset on T+1 pay-in.
   - All BSE rates include Rs. 1/Cr BSE IPF contribution (never added separately).
4. SEBI Turnover Fees:
   - SEBI (Stock Brokers) Regulations, 1992: Rs. 10/Cr (0.0001% / 0.000001) on BUY & SELL.
5. Stamp Duty:
   - Indian Stamp Act, 1899 (Finance Act, 2019, eff. Jul 1, 2020): 0.015% (0.00015) BUY only; NIL on SELL.
6. GST (Goods & Services Tax):
   - Central/Integrated GST Act, 2017: 18% on Brokerage + Exchange Tx Charges + NSE IPFT + SEBI Fees.
   - Sovereign taxes (STT, Stamp Duty) are exempt. Depository debit GST applies on DP fees separately.
7. Broker & CDSL Depository Participant (DP) Charges:
   - Per-ISIN (or scrip) per chargeable SELL settlement-day (repeated sells same ISIN same day charged ONCE).
   - Zerodha (verified): Pre-Oct 1, 2024 Rs. 13.50 (5.50 CDSL + 8.00 Zerodha) + 18% GST = Rs. 15.93;
     Oct 1, 2024+ Rs. 13.00 (3.50 CDSL + 9.50 Zerodha) + 18% GST = Rs. 15.34 (male/standard) /
     Rs. 12.75 (3.25 CDSL + 9.50 Zerodha) + 18% GST = Rs. 15.05 (explicit female primary option).
   - Groww: Oct 1, 2024+ Rs. 20.00 (3.50 CDSL + 16.50 Groww) + 18% GST = Rs. 23.60 (verified);
     pre-Oct 2024 marked estimated pending dated changelog archive.
"""

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

COST_MODEL_VERSION = "IN_COST_MODEL_2026_03_01"


class ExchangeCode(str, Enum):
    """Indian stock exchange codes supported by the transaction cost model."""
    NSE = "NSE"
    BSE = "BSE"


class TransactionSide(str, Enum):
    """Order direction values used when evaluating trade costs and DP charges."""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class BrokerageModel(str, Enum):
    """Pricing structures used to calculate per-order equity delivery brokerage."""
    ZERO_DELIVERY = "ZERO_DELIVERY"
    FLAT_PER_ORDER = "FLAT_PER_ORDER"
    DISCOUNT_CAPPED = "DISCOUNT_CAPPED"
    PERCENTAGE_FULL_SERVICE = "PERCENTAGE_FULL_SERVICE"


class BrokerProfile(BaseModel):
    """Brokerage and default DP fee configuration for a named retail broker tariff profile."""
    broker_id: str
    broker_name: str
    model: BrokerageModel
    flat_rate_per_order: Decimal = Decimal("20.00")
    percentage_rate: Decimal = Decimal("0.0005")
    max_cap_per_order: Decimal = Decimal("20.00")
    dp_charge_per_sell_scrip: Decimal = Decimal("15.34")
    is_statutory: bool = False
    notes: str = ""


class StatutoryFeeSchedule(BaseModel):
    """Effective-dated centralized Indian equity delivery statutory & exchange tariff schedule."""

    schedule_id: str
    effective_from: date
    effective_until: Optional[date] = None
    stt_rate_delivery_buy: Decimal
    stt_rate_delivery_sell: Decimal
    nse_transaction_charge_rate: Decimal
    nse_ipft_rate: Decimal
    bse_transaction_charge_rate: Decimal
    sebi_turnover_fee_rate: Decimal
    stamp_duty_buy_rate: Decimal
    stamp_duty_sell_rate: Decimal
    gst_rate: Decimal
    sebi_max_brokerage_pct: Decimal = Decimal("0.025")
    citations: Dict[str, str] = Field(default_factory=dict)


class DPFeeSchedule(BaseModel):
    """Effective-dated Depository Participant (broker + depository + GST) charge record."""

    dp_schedule_id: str
    broker_id: str
    dp_account_type: str = "standard"  # standard | female_primary | custom_dp | none | unavailable
    effective_from: date
    effective_until: Optional[date] = None
    depository_component: Decimal
    broker_component: Decimal
    base_fee: Decimal
    gst_rate: Decimal = Decimal("0.18")
    gst_amount: Decimal
    total_charge: Decimal
    frequency: str = "PER_ISIN_PER_SETTLEMENT_DAY"
    evidence_status: str = "verified"  # verified | estimated | unavailable | user_configured | disabled_by_user
    source_document: str = ""
    source_publication_date: Optional[date] = None
    notes: str = ""


def _round2(val: Decimal) -> Decimal:
    """Rounds a decimal value strictly to 2 decimal places using standard half-up rounding."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# Active Pre-Configured Broker Tariff Profiles (Current 2026 Published Rates)
DEFAULT_BROKER_PROFILES: Dict[str, BrokerProfile] = {
    "zerodha": BrokerProfile(
        broker_id="zerodha",
        broker_name="Zerodha (Discount Broker)",
        model=BrokerageModel.ZERO_DELIVERY,
        flat_rate_per_order=Decimal("0.00"),
        dp_charge_per_sell_scrip=Decimal("15.34"),
        notes="₹0 delivery brokerage on NSE/BSE. Historical DP: ₹15.93 (pre-Oct 2024) -> ₹15.34 (Oct 2024+) per ISIN per sell day.",
    ),
    "groww": BrokerProfile(
        broker_id="groww",
        broker_name="Groww (Discount Broker)",
        model=BrokerageModel.DISCOUNT_CAPPED,
        percentage_rate=Decimal("0.0005"),
        max_cap_per_order=Decimal("20.00"),
        dp_charge_per_sell_scrip=Decimal("23.60"),
        notes="0.05% or ₹20 (whichever is lower) delivery brokerage. DP: ₹23.60 (Oct 2024+ verified); pre-Oct 2024 estimated ₹15.93.",
    ),
    "flat_20": BrokerProfile(
        broker_id="flat_20",
        broker_name="Standard Flat Rate Broker",
        model=BrokerageModel.FLAT_PER_ORDER,
        flat_rate_per_order=Decimal("20.00"),
        dp_charge_per_sell_scrip=Decimal("15.34"),
        notes="Flat ₹20 per executed order (SEBI 2.5% cap). Standard CDSL-aligned estimated DP fee.",
    ),
    "full_service": BrokerProfile(
        broker_id="full_service",
        broker_name="Traditional Full-Service Broker",
        model=BrokerageModel.PERCENTAGE_FULL_SERVICE,
        percentage_rate=Decimal("0.0015"),
        max_cap_per_order=Decimal("500.00"),
        dp_charge_per_sell_scrip=Decimal("25.00"),
        notes="0.15% delivery brokerage with estimated ₹25.00 (GST-inclusive) DP debit charge.",
    ),
}


# Effective-Dated Cash-Market Exchange & IPFT Regimes (2021-Present)
_HISTORICAL_EXCHANGE_REGIMES: List[Tuple[str, date, Optional[date], str, str, str, str, Optional[date], str]] = [
    (
        "IN_EQUITY_DELIVERY_2021_03_01",
        date(2021, 3, 1),
        date(2022, 11, 30),
        "0.0000345",     # NSE Tx Rs 345/Cr
        "0.000000001",   # NSE IPFT Rs 0.01/Cr (pre-Apr 1, 2023)
        "0.0000345",     # BSE Group A/B Tier-1 Rs 345/Cr (Notice 20210210-42)
        "NSE/FA/46730 (NSE 0.00345% + ₹0.01/Cr IPFT); BSE Notice 20210210-42 (Group A/B Tier-1 0.00345% incl. ₹1/Cr IPF)",
        date(2021, 2, 10),
        "verified",
    ),
    (
        "IN_EQUITY_DELIVERY_2022_12_01",
        date(2022, 12, 1),
        date(2023, 3, 31),
        "0.0000345",
        "0.000000001",
        "0.0000375",     # BSE Group A/B & non-exclusive flat Rs 375/Cr (Notice 20221109-7)
        "NSE/FA/46730 (NSE 0.00345% + ₹0.01/Cr IPFT); BSE Notice 20221109-7 & 20221124-22 (Group A/B flat 0.00375%)",
        date(2022, 11, 9),
        "verified",
    ),
    (
        "IN_EQUITY_DELIVERY_2023_04_01",
        date(2023, 4, 1),
        date(2024, 3, 31),
        "0.0000325",     # NSE Tx Rs 325/Cr (NSE/FA/56129)
        "0.000001",      # NSE IPFT Rs 10/Cr
        "0.0000375",
        "NSE Circular NSE/FA/56129 (0.00325% + ₹10/Cr IPFT = 0.00335%); BSE Notice 20221109-7 (0.00375%)",
        date(2023, 3, 24),
        "verified",
    ),
    (
        "IN_EQUITY_DELIVERY_2024_04_01",
        date(2024, 4, 1),
        date(2024, 9, 30),
        "0.0000322",     # NSE Tx Rs 322/Cr (NSE/FA/61137)
        "0.000001",      # NSE IPFT Rs 10/Cr
        "0.0000375",
        "NSE Circular NSE/FA/61137 (2/2024, 0.00322% + ₹10/Cr IPFT = 0.00332%); BSE Notice 20221109-7 (0.00375%)",
        date(2024, 3, 14),
        "verified",
    ),
    (
        "IN_EQUITY_DELIVERY_2024_10_01",
        date(2024, 10, 1),
        date(2026, 2, 28),
        "0.0000297",     # NSE Tx Rs 297/Cr (NSE/FA/64323 + SEBI/HO/MRD/TPD-1/P/CIR/2024/92)
        "0.000001",      # NSE IPFT Rs 10/Cr
        "0.0000375",
        "SEBI/HO/MRD/TPD-1/P/CIR/2024/92 & NSE/FA/64323 (0.00297% + ₹10/Cr IPFT = 0.00307%); BSE 0.00375%",
        date(2024, 9, 27),
        "verified",
    ),
    (
        "IN_EQUITY_DELIVERY_2026_03_01",
        date(2026, 3, 1),
        None,
        "0.000030699",   # NSE Tx Rs 306.99/Cr (NSE/FA/73061)
        "0.000000001",   # NSE IPFT Rs 0.01/Cr (rollback to pre-Apr 2023)
        "0.0000375",
        "NSE Circular NSE/FA/73061 dated Feb 27, 2026 (0.0030699% + ₹0.01/Cr IPFT = 0.00307% flat); BSE 0.00375%",
        date(2026, 2, 27),
        "verified",
    ),
]

STATUTORY_FEE_SCHEDULES: List[StatutoryFeeSchedule] = [
    StatutoryFeeSchedule(
        schedule_id=sid,
        effective_from=eff_from,
        effective_until=eff_until,
        stt_rate_delivery_buy=Decimal("0.001"),
        stt_rate_delivery_sell=Decimal("0.001"),
        nse_transaction_charge_rate=Decimal(nse_tx),
        nse_ipft_rate=Decimal(nse_ipft),
        bse_transaction_charge_rate=Decimal(bse_ab),
        sebi_turnover_fee_rate=Decimal("0.000001"),
        stamp_duty_buy_rate=Decimal("0.00015"),
        stamp_duty_sell_rate=Decimal("0.00000"),
        gst_rate=Decimal("0.18"),
        citations={
            "stt": "Finance (No. 2) Act, 2004 read with Finance Act, 2024 (0.10% Buy & Sell equity delivery)",
            "exchange": cite,
            "nse_ipft": f"NSE IPFT Contribution ({Decimal(nse_ipft) * Decimal('10000000'):.2f} Rs/Crore)",
            "sebi_fee": "SEBI (Stock Brokers) Regulations, 1992 (₹10/crore = 0.0001%)",
            "stamp_duty": "Indian Stamp Act, 1899 amended by Finance Act, 2019 eff. Jul 1, 2020 (0.015% Buy only)",
            "gst": "Central/Integrated GST Act, 2017 (18% on Brokerage + Exchange Tx + NSE IPFT + SEBI Fees)",
        },
    )
    for sid, eff_from, eff_until, nse_tx, nse_ipft, bse_ab, cite, _, _ in _HISTORICAL_EXCHANGE_REGIMES
]


# Effective-Dated Broker + Depository (CDSL) DP Charge Schedules
_HISTORICAL_DP_DEFINITIONS: List[
    Tuple[str, str, str, date, Optional[date], str, str, str, Optional[date], str, str]
] = [
    # Zerodha (verified historical pre-Oct 2024 & post-Oct 2024 male/standard & explicit female primary)
    (
        "DP_ZERODHA_STD_2021_01_01", "zerodha", "standard", date(2021, 1, 1), date(2024, 9, 30),
        "5.50", "8.00", "verified", date(2021, 1, 1),
        "https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/what-do-dp-charges-mean",
        "Pre-Oct 2024 Zerodha DP tariff: ₹5.50 CDSL + ₹8.00 Zerodha = ₹13.50 + 18% GST = ₹15.93/ISIN/day.",
    ),
    (
        "DP_ZERODHA_STD_2024_10_01", "zerodha", "standard", date(2024, 10, 1), None,
        "3.50", "9.50", "verified", date(2024, 10, 1),
        "https://zerodha.com/charges/",
        "Post-Oct 1, 2024 CDSL/Zerodha DP tariff: ₹3.50 CDSL + ₹9.50 Zerodha = ₹13.00 + 18% GST = ₹15.34/ISIN/day.",
    ),
    (
        "DP_ZERODHA_FEM_2021_01_01", "zerodha", "female_primary", date(2021, 1, 1), date(2024, 9, 30),
        "5.25", "8.00", "verified", date(2021, 1, 1),
        "https://www.cdslindia.com/",
        "Pre-Oct 2024 CDSL ₹0.25 female first-holder discount: ₹5.25 CDSL + ₹8.00 Zerodha = ₹13.25 + 18% GST = ₹15.64.",
    ),
    (
        "DP_ZERODHA_FEM_2024_10_01", "zerodha", "female_primary", date(2024, 10, 1), None,
        "3.25", "9.50", "verified", date(2024, 10, 1),
        "https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/what-do-dp-charges-mean",
        "Post-Oct 1, 2024 Female Primary Holder: ₹3.25 CDSL + ₹9.50 Zerodha = ₹12.75 + 18% GST = ₹15.05/ISIN/day.",
    ),
    # Groww (verified Oct 2024+, estimated pre-Oct 2024)
    (
        "DP_GROWW_STD_2021_01_01", "groww", "standard", date(2021, 1, 1), date(2024, 9, 30),
        "5.50", "8.00", "estimated", None,
        "https://groww.in/pricing",
        "Estimated historical pre-Oct 2024 Groww DP fee (₹13.50 + 18% GST = ₹15.93); dated historical tariff page unavailable.",
    ),
    (
        "DP_GROWW_STD_2024_10_01", "groww", "standard", date(2024, 10, 1), None,
        "3.50", "16.50", "verified", date(2024, 10, 1),
        "https://groww.in/pricing",
        "Current Groww DP tariff (debits >= ₹100): ₹3.50 CDSL + ₹16.50 Groww = ₹20.00 + 18% GST = ₹23.60/ISIN/day.",
    ),
    (
        "DP_GROWW_FEM_2021_01_01", "groww", "female_primary", date(2021, 1, 1), date(2024, 9, 30),
        "5.25", "8.00", "estimated", None,
        "https://groww.in/pricing",
        "Estimated pre-Oct 2024 Groww female primary DP tariff: ₹13.25 + 18% GST = ₹15.64.",
    ),
    (
        "DP_GROWW_FEM_2024_10_01", "groww", "female_primary", date(2024, 10, 1), None,
        "3.25", "16.50", "verified", date(2024, 10, 1),
        "https://groww.in/pricing",
        "Current Groww female primary DP tariff: ₹3.25 CDSL + ₹16.50 Groww = ₹19.75 + 18% GST = ₹23.31/ISIN/day.",
    ),
    # Generic archetypes (estimated CDSL-benchmarked tariffs)
    (
        "DP_FLAT20_STD_2021_01_01", "flat_20", "standard", date(2021, 1, 1), date(2024, 9, 30),
        "5.50", "8.00", "estimated", None,
        "Generic Discount Broker CDSL Benchmark",
        "Estimated pre-Oct 2024 flat-rate broker DP tariff (₹13.50 + 18% GST = ₹15.93).",
    ),
    (
        "DP_FLAT20_STD_2024_10_01", "flat_20", "standard", date(2024, 10, 1), None,
        "3.50", "9.50", "estimated", None,
        "Generic Discount Broker CDSL Benchmark",
        "Estimated Oct 2024+ flat-rate broker DP tariff (₹13.00 + 18% GST = ₹15.34).",
    ),
    (
        "DP_FULLSRV_STD_2021_01_01", "full_service", "standard", date(2021, 1, 1), None,
        "3.50", "17.69", "estimated", None,
        "Generic Full-Service Bank DP Benchmark",
        "Estimated full-service DP charge (~₹21.19 + ₹3.81 GST = ₹25.00).",
    ),
]


def _make_dp_schedule(row: Tuple[str, str, str, date, Optional[date], str, str, str, Optional[date], str, str]) -> DPFeeSchedule:
    """Construct a `DPFeeSchedule` model from a seed tuple, computing base fee, 18% GST, and total charge."""
    dp_id, brk, acct, f_dt, u_dt, dep_s, brk_s, ev, pub_dt, src, notes = row
    dep = Decimal(dep_s)
    brok = Decimal(brk_s)
    base = dep + brok
    gst = _round2(base * Decimal("0.18"))
    tot = _round2(base + gst)
    return DPFeeSchedule(
        dp_schedule_id=dp_id,
        broker_id=brk,
        dp_account_type=acct,
        effective_from=f_dt,
        effective_until=u_dt,
        depository_component=dep,
        broker_component=brok,
        base_fee=base,
        gst_rate=Decimal("0.18"),
        gst_amount=gst,
        total_charge=tot,
        evidence_status=ev,
        source_document=src,
        source_publication_date=pub_dt,
        notes=notes,
    )


DP_FEE_SCHEDULES: List[DPFeeSchedule] = [_make_dp_schedule(r) for r in _HISTORICAL_DP_DEFINITIONS]


def resolve_dp_charge_schedule(
    broker_id: str,
    as_of: Optional[date] = None,
    dp_account_type: str = "standard",
    custom_dp_charge: Optional[float] = None,
    include_dp_charges: bool = True,
) -> DPFeeSchedule:
    """
    Resolves the effective-dated DP fee schedule without inferring personal attributes from user profiles.
    Explicit custom DP override takes precedence when configured.
    """
    ref = as_of or date.today()
    acct = (dp_account_type or "standard").strip().lower()

    if not include_dp_charges or acct == "none":
        return DPFeeSchedule(
            dp_schedule_id="IN_DP_DISABLED",
            broker_id=broker_id,
            dp_account_type="none",
            effective_from=ref,
            depository_component=Decimal("0.00"),
            broker_component=Decimal("0.00"),
            base_fee=Decimal("0.00"),
            gst_amount=Decimal("0.00"),
            total_charge=Decimal("0.00"),
            evidence_status="disabled_by_user",
            source_document="User scenario configuration (DP charges disabled / BSDA waived)",
            notes="No DP debit fee applied.",
        )

    if custom_dp_charge is not None and custom_dp_charge >= 0:
        tot = _round2(Decimal(str(round(float(custom_dp_charge), 4))))
        base = _round2(tot / Decimal("1.18"))
        gst = _round2(tot - base)
        return DPFeeSchedule(
            dp_schedule_id="IN_DP_CUSTOM_USER",
            broker_id=broker_id,
            dp_account_type="custom_dp",
            effective_from=ref,
            depository_component=Decimal("0.00"),
            broker_component=base,
            base_fee=base,
            gst_amount=gst,
            total_charge=tot,
            evidence_status="user_configured",
            source_document="User explicit custom DP scenario assumption",
            notes=f"User-configured flat ₹{tot} (GST-inclusive) DP charge per ISIN per sell day.",
        )

    brk_norm = (broker_id or "zerodha").strip().lower()
    if brk_norm in ("custom_flat", "custom_pct"):
        brk_norm = "flat_20"

    candidates = [
        s
        for s in DP_FEE_SCHEDULES
        if s.broker_id == brk_norm
        and s.dp_account_type == acct
        and s.effective_from <= ref
        and (s.effective_until is None or ref <= s.effective_until)
    ]
    if not candidates and acct != "standard":
        # Fall back cleanly to standard schedule for same broker if female_primary row not separately defined (e.g. generic)
        candidates = [
            s
            for s in DP_FEE_SCHEDULES
            if s.broker_id == brk_norm
            and s.dp_account_type == "standard"
            and s.effective_from <= ref
            and (s.effective_until is None or ref <= s.effective_until)
        ]
    if candidates:
        return max(candidates, key=lambda s: s.effective_from)

    return DPFeeSchedule(
        dp_schedule_id="IN_DP_UNAVAILABLE",
        broker_id=broker_id,
        dp_account_type=acct,
        effective_from=ref,
        depository_component=Decimal("0.00"),
        broker_component=Decimal("0.00"),
        base_fee=Decimal("0.00"),
        gst_amount=Decimal("0.00"),
        total_charge=Decimal("0.00"),
        evidence_status="unavailable",
        source_document="No dated historical DP fee schedule registered for this broker",
        notes=f"DP schedule unavailable for broker '{broker_id}' on {ref.isoformat()}; set custom_dp_charge to apply a scenario assumption.",
    )


def resolve_bse_exchange_rate(
    as_of: date,
    schedule: StatutoryFeeSchedule,
    bse_group: Optional[str] = None,
    bse_exclusive: Optional[bool] = None,
    bse_group_history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Resolves BSE equity transaction charge rate according to security group, exclusivity flag,
    dated historical classification, and client-facing tariff rules (BSE Master Circular 20250429-51 Sec 3.3).
    Note: All BSE rates already include ₹1/Cr BSE Investor Protection Fund contribution.
    """
    eff_group = bse_group
    eff_excl = bse_exclusive
    if bse_group_history:
        matched = []
        for entry in bse_group_history:
            f_dt = entry.get("effective_from")
            u_dt = entry.get("effective_until")
            if isinstance(f_dt, str):
                f_dt = date.fromisoformat(f_dt)
            if isinstance(u_dt, str):
                u_dt = date.fromisoformat(u_dt)
            if f_dt and f_dt <= as_of and (u_dt is None or as_of <= u_dt):
                matched.append((f_dt, entry))
        if matched:
            _, latest = max(matched, key=lambda pair: pair[0])
            eff_group = latest.get("bse_group") if latest.get("bse_group") is not None else latest.get("group", eff_group)
            eff_excl = latest.get("bse_exclusive", eff_excl)

    grp = str(eff_group).strip().upper() if eff_group else ""
    ab_rate = schedule.bse_transaction_charge_rate
    ab_notice = "Notice 20210210-42 (Tier-1 pass-through 0.00345%)" if as_of < date(2022, 12, 1) else "Notice 20221109-7 (Flat 0.00375%)"

    if grp in ("X", "XT", "Z", "XC", "XD"):
        return {
            "rate": Decimal("0.001"),
            "bse_group_used": grp,
            "bse_rate_basis": f"VERIFIED_BSE_GROUP_{grp}",
            "evidence_status": "verified",
            "citation": "BSE MC 20250429-51 Sec 3.3 & Notice 20171124-33 (Group X/XT/Z: ₹10,000/Cr = 0.10% incl. ₹1/Cr IPF)",
            "warning": None,
        }
    if grp in ("P", "ZP"):
        return {
            "rate": Decimal("0.01"),
            "bse_group_used": grp,
            "bse_rate_basis": "ESTIMATED_BSE_ODD_LOT_GROSS_T_DAY_LEVY",
            "evidence_status": "estimated",
            "citation": "BSE MC 20250429-51 Sec 3.3 & Notice 20150105-34 (Group P/ZP: ₹1,00,000/Cr upfront subject to T+1 demat offset)",
            "warning": f"BSE Group {grp} upfront levy of ₹1,00,000/Cr (1.00%) modeled before monthly T+1 demat settlement offset.",
        }
    if grp in ("M", "MT", "TS", "MS"):
        return {
            "rate": Decimal("0.0000275"),
            "bse_group_used": grp,
            "bse_rate_basis": f"VERIFIED_BSE_GROUP_{grp}",
            "evidence_status": "verified",
            "citation": "BSE MC 20250429-51 Sec 3.3 (Groups M/MT/TS/MS: ₹275/Cr = 0.00275% incl. ₹1/Cr IPF)",
            "warning": None,
        }
    if grp in ("IF", "IT", "R"):
        return {
            "rate": Decimal("0.0000275"),
            "bse_group_used": grp,
            "bse_rate_basis": f"VERIFIED_BSE_GROUP_{grp}",
            "evidence_status": "verified",
            "citation": "BSE MC 20250429-51 Sec 3.3 & Notices 20170516-26/20200305-21 (IF/IT/R: ₹275/Cr = 0.00275%)",
            "warning": None,
        }
    if grp in ("E", "F", "FC", "G", "GC", "I", "W", "T"):
        if eff_excl is True:
            return {
                "rate": Decimal("0.0000275"),
                "bse_group_used": f"{grp}_EXCLUSIVE",
                "bse_rate_basis": "VERIFIED_BSE_EXCLUSIVE_RATE",
                "evidence_status": "verified",
                "citation": f"BSE MC 20250429-51 Sec 3.3 (BSE-exclusive {grp}: ₹275/Cr = 0.00275%)",
                "warning": None,
            }
        if eff_excl is False:
            return {
                "rate": ab_rate,
                "bse_group_used": f"{grp}_NON_EXCLUSIVE",
                "bse_rate_basis": "VERIFIED_BSE_NON_EXCLUSIVE_RATE",
                "evidence_status": "verified",
                "citation": f"BSE {ab_notice} (Non-exclusive {grp} incl. ₹1/Cr IPF)",
                "warning": None,
            }
        return {
            "rate": ab_rate,
            "bse_group_used": f"{grp}_EXCLUSIVITY_UNKNOWN",
            "bse_rate_basis": "ESTIMATED_CLIENT_FACING_AB_DEFAULT",
            "evidence_status": "estimated",
            "citation": f"BSE {ab_notice} applied (exclusive vs non-exclusive flag missing for group {grp})",
            "warning": f"BSE exclusive/non-exclusive status unknown for Group {grp}; applied client-facing {float(ab_rate * 100):.5f}% rate (exclusive rate is 0.00275%).",
        }
    if grp in ("A", "B", "NS", "NT"):
        return {
            "rate": ab_rate,
            "bse_group_used": grp,
            "bse_rate_basis": f"VERIFIED_BSE_GROUP_{grp}",
            "evidence_status": "verified",
            "citation": f"BSE {ab_notice} (Group {grp} incl. ₹1/Cr IPF)",
            "warning": None,
        }

    # Unclassified or invalid BSE security group -> transparent fallback to client-facing Group A/B default
    label = "UNKNOWN" if (not grp or grp == "UNKNOWN") else f"INVALID:{grp[:16]}"
    return {
        "rate": ab_rate,
        "bse_group_used": label,
        "bse_rate_basis": "ESTIMATED_CLIENT_FACING_AB_DEFAULT",
        "evidence_status": "estimated",
        "citation": f"Historical BSE group classification {label}; using client-facing Group A/B tariff ({ab_notice})",
        "warning": (
            f"Historical BSE scrip group unavailable ({label}) on {as_of.isoformat()}; applying client-facing Group A/B tariff "
            f"({float(ab_rate * 100):.5f}%). Groups X/XT/Z (0.10%) and M/MT/IF/IT/R (0.00275%) differ if applicable."
        ),
    }


def build_custom_broker_profile(
    broker_profile_id: Optional[str] = None,
    custom_brokerage_pct: Optional[float] = None,
    custom_brokerage_flat: Optional[float] = None,
) -> BrokerProfile:
    """Resolves a named or custom broker tariff profile."""
    base = DEFAULT_BROKER_PROFILES.get((broker_profile_id or "zerodha").lower()) or DEFAULT_BROKER_PROFILES["zerodha"]
    if custom_brokerage_flat is not None and custom_brokerage_flat >= 0:
        flat_dec = Decimal(str(round(custom_brokerage_flat, 4)))
        return BrokerProfile(
            broker_id="custom_flat",
            broker_name=f"Custom Flat ₹{flat_dec}/order",
            model=BrokerageModel.FLAT_PER_ORDER if flat_dec > 0 else BrokerageModel.ZERO_DELIVERY,
            flat_rate_per_order=flat_dec,
            dp_charge_per_sell_scrip=base.dp_charge_per_sell_scrip,
            notes="Custom flat per-order delivery brokerage.",
        )
    if custom_brokerage_pct is not None and custom_brokerage_pct >= 0:
        pct_dec = Decimal(str(round(custom_brokerage_pct / 100.0, 6)))
        return BrokerProfile(
            broker_id="custom_pct",
            broker_name=f"Custom {custom_brokerage_pct:.3f}% Delivery",
            model=BrokerageModel.PERCENTAGE_FULL_SERVICE if pct_dec > 0 else BrokerageModel.ZERO_DELIVERY,
            percentage_rate=pct_dec,
            max_cap_per_order=Decimal("1000000.00"),
            dp_charge_per_sell_scrip=base.dp_charge_per_sell_scrip,
            notes="Custom percentage delivery brokerage capped at SEBI 2.5% ceiling.",
        )
    return base


def get_active_statutory_schedule(as_of: Optional[date] = None) -> StatutoryFeeSchedule:
    """Returns the statutory tariff schedule effective on `as_of` (defaults to today)."""
    ref = as_of or date.today()
    eligible = [
        s
        for s in STATUTORY_FEE_SCHEDULES
        if s.effective_from <= ref and (s.effective_until is None or ref <= s.effective_until)
    ]
    if not eligible:
        eligible = [s for s in STATUTORY_FEE_SCHEDULES if s.effective_from <= ref]
    if not eligible:
        return STATUTORY_FEE_SCHEDULES[0]
    return max(eligible, key=lambda s: s.effective_from)


def build_historical_fee_schedule_seed_rows() -> List[Dict[str, Any]]:
    """Builds canonical non-overlapping historical schedule rows for PostgreSQL persistence."""
    rows: List[Dict[str, Any]] = []
    now_ts = datetime.now(timezone.utc)
    for sid, f_dt, u_dt, nse_tx, nse_ipft, bse_ab, cite, pub_dt, ev in _HISTORICAL_EXCHANGE_REGIMES:
        rows.append({
            "schedule_id": sid,
            "exchange": "NSE",
            "broker_id": "ALL",
            "cost_component": "EXCHANGE_TX",
            "security_category": "ALL",
            "exclusive_status": "ANY",
            "dp_account_type": "ANY",
            "calculation_basis": "PERCENTAGE",
            "side": "BOTH",
            "rate_value": float(nse_tx),
            "gst_applicable": True,
            "effective_from": f_dt,
            "effective_until": u_dt,
            "source_document": cite,
            "source_publication_date": pub_dt,
            "verified_at": now_ts,
            "evidence_status": ev,
        })
        rows.append({
            "schedule_id": sid,
            "exchange": "NSE",
            "broker_id": "ALL",
            "cost_component": "IPFT",
            "security_category": "ALL",
            "exclusive_status": "ANY",
            "dp_account_type": "ANY",
            "calculation_basis": "PERCENTAGE",
            "side": "BOTH",
            "rate_value": float(nse_ipft),
            "gst_applicable": True,
            "effective_from": f_dt,
            "effective_until": u_dt,
            "source_document": cite,
            "source_publication_date": pub_dt,
            "verified_at": now_ts,
            "evidence_status": ev,
        })
        rows.append({
            "schedule_id": sid,
            "exchange": "BSE",
            "broker_id": "ALL",
            "cost_component": "EXCHANGE_TX",
            "security_category": "GROUP_A_B_NON_EXCLUSIVE",
            "exclusive_status": "NON_EXCLUSIVE",
            "dp_account_type": "ANY",
            "calculation_basis": "PERCENTAGE",
            "side": "BOTH",
            "rate_value": float(bse_ab),
            "gst_applicable": True,
            "effective_from": f_dt,
            "effective_until": u_dt,
            "source_document": cite,
            "source_publication_date": pub_dt,
            "verified_at": now_ts,
            "evidence_status": ev,
        })

    # Additional BSE group categories (constant from 2021-03-01 across BSE MC 20250429-51)
    for cat, excl, rate_s, ev, src in (
        ("GROUP_X_XT_Z", "ANY", "0.001", "verified", "BSE MC 20250429-51 & Notice 20171124-33"),
        ("GROUP_M_MT_TS_MS", "ANY", "0.0000275", "verified", "BSE MC 20250429-51 Sec 3.3"),
        ("GROUP_IF_IT_R", "ANY", "0.0000275", "verified", "BSE MC 20250429-51 & Notices 20170516-26/20200305-21"),
        ("BSE_EXCLUSIVE_E_F_G_I_W_T", "EXCLUSIVE", "0.0000275", "verified", "BSE MC 20250429-51 & Notice 20221109-7"),
        ("GROUP_P_ZP_ODD_LOT", "ANY", "0.01", "estimated", "BSE MC 20250429-51 & Notice 20150105-34 (T-day gross)"),
    ):
        rows.append({
            "schedule_id": f"BSE_{cat}",
            "exchange": "BSE",
            "broker_id": "ALL",
            "cost_component": "EXCHANGE_TX",
            "security_category": cat,
            "exclusive_status": excl,
            "dp_account_type": "ANY",
            "calculation_basis": "PERCENTAGE",
            "side": "BOTH",
            "rate_value": float(rate_s),
            "gst_applicable": True,
            "effective_from": date(2021, 3, 1),
            "effective_until": None,
            "source_document": src,
            "source_publication_date": date(2025, 4, 29),
            "verified_at": now_ts,
            "evidence_status": ev,
        })

    # Broker/CDSL DP schedules
    for dp in DP_FEE_SCHEDULES:
        rows.append({
            "schedule_id": dp.dp_schedule_id,
            "exchange": "CDSL",
            "broker_id": dp.broker_id,
            "cost_component": "DP_DEPOSITORY",
            "security_category": "ALL",
            "exclusive_status": "ANY",
            "dp_account_type": dp.dp_account_type,
            "calculation_basis": "PER_SCRIP_DAY",
            "side": "SELL",
            "rate_value": float(dp.depository_component),
            "gst_applicable": True,
            "effective_from": dp.effective_from,
            "effective_until": dp.effective_until,
            "source_document": dp.source_document,
            "source_publication_date": dp.source_publication_date,
            "verified_at": now_ts,
            "evidence_status": dp.evidence_status,
        })
        rows.append({
            "schedule_id": dp.dp_schedule_id,
            "exchange": "CDSL",
            "broker_id": dp.broker_id,
            "cost_component": "DP_BROKER",
            "security_category": "ALL",
            "exclusive_status": "ANY",
            "dp_account_type": dp.dp_account_type,
            "calculation_basis": "PER_SCRIP_DAY",
            "side": "SELL",
            "rate_value": float(dp.broker_component),
            "gst_applicable": True,
            "effective_from": dp.effective_from,
            "effective_until": dp.effective_until,
            "source_document": dp.source_document,
            "source_publication_date": dp.source_publication_date,
            "verified_at": now_ts,
            "evidence_status": dp.evidence_status,
        })

    return rows


ACTIVE_STATUTORY_SCHEDULE = get_active_statutory_schedule()

STT_RATE_DELIVERY_BUY = ACTIVE_STATUTORY_SCHEDULE.stt_rate_delivery_buy
STT_RATE_DELIVERY_SELL = ACTIVE_STATUTORY_SCHEDULE.stt_rate_delivery_sell
NSE_TRANSACTION_CHARGE_RATE = ACTIVE_STATUTORY_SCHEDULE.nse_transaction_charge_rate
NSE_IPFT_RATE = ACTIVE_STATUTORY_SCHEDULE.nse_ipft_rate
BSE_TRANSACTION_CHARGE_RATE = ACTIVE_STATUTORY_SCHEDULE.bse_transaction_charge_rate
SEBI_TURNOVER_FEE_RATE = ACTIVE_STATUTORY_SCHEDULE.sebi_turnover_fee_rate
STAMP_DUTY_BUY_RATE = ACTIVE_STATUTORY_SCHEDULE.stamp_duty_buy_rate
STAMP_DUTY_SELL_RATE = ACTIVE_STATUTORY_SCHEDULE.stamp_duty_sell_rate
GST_RATE = ACTIVE_STATUTORY_SCHEDULE.gst_rate


class ItemizedTradeCost(BaseModel):
    """Per-trade breakdown of statutory taxes, exchange fees, brokerage, DP charges, GST, and slippage."""
    symbol: str
    isin: Optional[str] = None
    settlement_id: Optional[str] = None
    action: str
    quantity: int
    price: float
    trade_value: float
    exchange: str
    stt: float
    exchange_charges: float
    nse_ipft_charges: float = 0.0
    sebi_charges: float
    stamp_duty: float
    brokerage: float
    dp_charges: float
    dp_depository_component: float = 0.0
    dp_broker_component: float = 0.0
    dp_base_fee: float = 0.0
    dp_gst_component: float = 0.0
    dp_schedule_id: Optional[str] = None
    bse_group_used: Optional[str] = None
    cost_evidence_status: str = "verified"
    gst: float
    slippage_cost: float = 0.0
    total_costs: float
    fee_schedule_id: str = "IN_EQUITY_DELIVERY_2026_03_01"


class TransactionCostBreakdown(BaseModel):
    """Aggregated turnover, statutory, exchange, broker, DP, GST, slippage, and net cash impact summary."""
    buy_turnover: float
    sell_turnover: float
    total_turnover: float

    # Category A: Statutory Charges
    stt: float
    stamp_duty: float
    sebi_charges: float
    statutory_subtotal: float

    # Category B: Exchange & IPFT Charges
    exchange_code: str
    exchange_charges: float
    nse_transaction_charges: float = 0.0
    nse_ipft_charges: float = 0.0
    bse_transaction_charges: float = 0.0
    exchange_rate_pct: float
    nse_ipft_rate_pct: float = 0.0
    exchange_subtotal: float
    bse_group_used: Optional[str] = None
    bse_rate_basis: Optional[str] = None

    # Category C: Broker & Depository Participant (DP) Charges
    broker_id: str
    broker_name: str
    brokerage: float
    dp_charges: float
    dp_depository_component: float = 0.0
    dp_broker_component: float = 0.0
    dp_base_fee: float = 0.0
    dp_gst_component: float = 0.0
    dp_chargeable_scrip_days: int = 0
    dp_schedule_id: str = "IN_DP_DISABLED"
    dp_account_type: str = "standard"
    dp_evidence_status: str = "verified"
    broker_subtotal: float

    # GST on eligible trading components (Brokerage + Exchange Tx + NSE IPFT + SEBI)
    gst_taxable_base: float
    gst: float

    # Execution Slippage
    slippage_cost: float = 0.0
    fee_schedule_id: str = "IN_EQUITY_DELIVERY_2026_03_01"
    cost_evidence_status: str = "verified"

    # Totals & Net Cash Flow
    total_estimated_costs: float
    effective_cost_bps: float
    gross_trade_value: float
    net_cash_impact: float

    is_estimate: bool = True
    disclosures: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    trades: List[ItemizedTradeCost] = Field(default_factory=list)


class TransactionCostEngine:
    """Computes effective-dated, exchange-aware, group-aware, and DP-grouped Indian equity delivery costs."""

    @classmethod
    def _compute_brokerage(
        cls,
        profile: BrokerProfile,
        trade_val: Decimal,
        sebi_max_pct: Decimal,
    ) -> Decimal:
        """Compute order brokerage from the broker's pricing model, capped by any per-order limit and SEBI ceiling."""
        if profile.model == BrokerageModel.ZERO_DELIVERY:
            return Decimal("0.00")
        if profile.model == BrokerageModel.FLAT_PER_ORDER:
            return min(profile.flat_rate_per_order, trade_val * sebi_max_pct)
        if profile.model in (BrokerageModel.DISCOUNT_CAPPED, BrokerageModel.PERCENTAGE_FULL_SERVICE):
            return min(trade_val * profile.percentage_rate, profile.max_cap_per_order, trade_val * sebi_max_pct)
        return Decimal("0.00")

    @classmethod
    def calculate_transaction_costs(
        cls,
        trades: List[Dict[str, Any]],
        exchange: ExchangeCode = ExchangeCode.NSE,
        broker_profile: Optional[BrokerProfile] = None,
        include_dp_charges: bool = True,
        as_of: Optional[date] = None,
        slippage_bps: float = 0.0,
        dp_account_type: str = "standard",
        custom_dp_charge: Optional[float] = None,
    ) -> TransactionCostBreakdown:
        """
        Calculates itemized and aggregate Indian equity delivery transaction costs using schedules
        effective on `as_of`, separate NSE tx/IPFT components, BSE group rates, and per-ISIN
        per-settlement-day DP charge deduplication.
        """
        ref_date = as_of or date.today()
        profile = broker_profile or DEFAULT_BROKER_PROFILES["flat_20"]
        schedule = get_active_statutory_schedule(ref_date)
        slippage_rate = Decimal(str(max(0.0, float(slippage_bps)) / 10000.0))

        # Resolve effective-dated DP fee schedule (or custom override)
        dp_sched = resolve_dp_charge_schedule(
            broker_id=profile.broker_id,
            as_of=ref_date,
            dp_account_type=dp_account_type,
            custom_dp_charge=custom_dp_charge,
            include_dp_charges=include_dp_charges,
        )
        # Preserve backward compatibility if caller mutated broker_profile.dp_charge_per_sell_scrip directly on a custom profile
        active_dp_total = dp_sched.total_charge
        active_dp_dep = dp_sched.depository_component
        active_dp_brok = dp_sched.broker_component
        active_dp_base = dp_sched.base_fee
        active_dp_gst = dp_sched.gst_amount
        if (
            include_dp_charges
            and custom_dp_charge is None
            and (dp_account_type or "standard") == "standard"
            and profile.broker_id in ("custom_flat", "custom_pct")
            and profile.dp_charge_per_sell_scrip != DEFAULT_BROKER_PROFILES["zerodha"].dp_charge_per_sell_scrip
        ):
            active_dp_total = _round2(profile.dp_charge_per_sell_scrip)
            active_dp_base = _round2(active_dp_total / Decimal("1.18"))
            active_dp_gst = _round2(active_dp_total - active_dp_base)
            active_dp_dep = Decimal("0.00")
            active_dp_brok = active_dp_base

        d_buy_turnover = Decimal("0.00")
        d_sell_turnover = Decimal("0.00")
        d_stt = Decimal("0.00")
        d_stamp_duty = Decimal("0.00")
        d_nse_tx = Decimal("0.00")
        d_nse_ipft = Decimal("0.00")
        d_bse_tx = Decimal("0.00")
        d_sebi_charges = Decimal("0.00")
        d_brokerage = Decimal("0.00")
        d_dp_charges = Decimal("0.00")
        d_dp_dep_tot = Decimal("0.00")
        d_dp_brok_tot = Decimal("0.00")
        d_dp_base_tot = Decimal("0.00")
        d_dp_gst_tot = Decimal("0.00")
        d_slippage = Decimal("0.00")

        trade_line_items: List[ItemizedTradeCost] = []
        dp_keys_seen: set[Tuple[str, str]] = set()
        dp_scrip_days = 0
        evidence_ranks: List[str] = [dp_sched.evidence_status] if include_dp_charges else []
        warnings_list: List[str] = []
        if dp_sched.evidence_status in ("estimated", "unavailable"):
            warnings_list.append(dp_sched.notes)

        bse_groups_seen: List[str] = []
        bse_bases_seen: List[str] = []
        default_exch_label = "BSE" if exchange == ExchangeCode.BSE else "NSE"
        default_exch_rate = (
            schedule.bse_transaction_charge_rate if exchange == ExchangeCode.BSE else schedule.nse_transaction_charge_rate
        )
        default_ipft_rate = Decimal("0.00") if exchange == ExchangeCode.BSE else schedule.nse_ipft_rate

        for t in trades:
            action = str(t.get("action", "")).upper()
            if action not in ("BUY", "SELL"):
                continue

            sym = str(t.get("symbol", "UNKNOWN")).upper()
            isin_val = str(t.get("isin")).upper() if t.get("isin") else None
            sett_key = str(t.get("settlement_id") or t.get("settlement_date") or t.get("execution_date") or ref_date.isoformat())

            qty = abs(int(t.get("trade_quantity", t.get("quantity_change", 0))))
            if qty == 0:
                continue

            price = Decimal(str(t.get("latest_price", t.get("reference_price", 0.0))))
            if price <= 0:
                continue

            trade_val = Decimal(str(t.get("trade_value", 0.0)))
            if trade_val <= 0:
                trade_val = Decimal(qty) * price

            t_exch_code = str(t.get("exchange") or default_exch_label).upper()
            if t_exch_code == "BSE":
                bse_info = resolve_bse_exchange_rate(
                    as_of=ref_date,
                    schedule=schedule,
                    bse_group=t.get("bse_group"),
                    bse_exclusive=t.get("bse_exclusive"),
                    bse_group_history=t.get("bse_group_history"),
                )
                exch_rate = bse_info["rate"]
                ipft_rate = Decimal("0.00")
                bse_grp_used = bse_info["bse_group_used"]
                bse_basis = bse_info["bse_rate_basis"]
                trade_evidence = bse_info["evidence_status"]
                bse_groups_seen.append(bse_grp_used)
                bse_bases_seen.append(bse_basis)
                evidence_ranks.append(trade_evidence)
                if bse_info.get("warning"):
                    warnings_list.append(bse_info["warning"])
            else:
                t_exch_code = "NSE"
                exch_rate = schedule.nse_transaction_charge_rate
                ipft_rate = schedule.nse_ipft_rate
                bse_grp_used = None
                trade_evidence = "verified"
                evidence_ranks.append("verified")

            if dp_sched.evidence_status == "unavailable":
                trade_evidence = "unavailable"
            elif dp_sched.evidence_status == "estimated" and trade_evidence == "verified":
                trade_evidence = "estimated"

            t_exch_raw = trade_val * exch_rate
            t_ipft_raw = trade_val * ipft_rate
            t_sebi = trade_val * schedule.sebi_turnover_fee_rate
            t_slip = trade_val * slippage_rate
            t_brokerage = cls._compute_brokerage(profile, trade_val, schedule.sebi_max_brokerage_pct)

            t_stt = Decimal("0.00")
            t_stamp = Decimal("0.00")
            t_dp = Decimal("0.00")
            it_dp_dep = Decimal("0.00")
            it_dp_brok = Decimal("0.00")
            it_dp_base = Decimal("0.00")
            it_dp_gst = Decimal("0.00")

            if action == "BUY":
                d_buy_turnover += trade_val
                t_stt = trade_val * schedule.stt_rate_delivery_buy
                t_stamp = trade_val * schedule.stamp_duty_buy_rate
            else:
                d_sell_turnover += trade_val
                t_stt = trade_val * schedule.stt_rate_delivery_sell
                t_stamp = trade_val * schedule.stamp_duty_sell_rate
                dp_entity = isin_val or sym
                dp_group_key = (dp_entity, sett_key)
                if include_dp_charges and dp_group_key not in dp_keys_seen and active_dp_total > 0:
                    dp_keys_seen.add(dp_group_key)
                    dp_scrip_days += 1
                    t_dp = active_dp_total
                    it_dp_dep = active_dp_dep
                    it_dp_brok = active_dp_brok
                    it_dp_base = active_dp_base
                    it_dp_gst = active_dp_gst

            # Quantize NSE Tx + NSE IPFT so combined outflow stays exact across Mar 1, 2026 component shift
            if t_exch_code == "NSE":
                rt_nse_comb = _round2(t_exch_raw + t_ipft_raw)
                rt_ipft = min(rt_nse_comb, _round2(t_ipft_raw))
                rt_exch = rt_nse_comb - rt_ipft
                d_nse_tx += t_exch_raw
                d_nse_ipft += t_ipft_raw
            else:
                rt_exch = _round2(t_exch_raw)
                rt_ipft = Decimal("0.00")
                d_bse_tx += t_exch_raw

            rt_stt = _round2(t_stt)
            rt_stamp = _round2(t_stamp)
            rt_sebi = _round2(t_sebi)
            rt_brok = _round2(t_brokerage)
            rt_dp = _round2(t_dp)
            rt_slip = _round2(t_slip)
            rt_gst = _round2((rt_brok + rt_exch + rt_ipft + rt_sebi) * schedule.gst_rate)
            rt_total = _round2(rt_stt + rt_stamp + rt_exch + rt_ipft + rt_sebi + rt_brok + rt_dp + rt_gst + rt_slip)

            d_stt += t_stt
            d_stamp_duty += t_stamp
            d_sebi_charges += t_sebi
            d_brokerage += t_brokerage
            d_dp_charges += t_dp
            d_dp_dep_tot += it_dp_dep
            d_dp_brok_tot += it_dp_brok
            d_dp_base_tot += it_dp_base
            d_dp_gst_tot += it_dp_gst
            d_slippage += t_slip

            trade_line_items.append(
                ItemizedTradeCost(
                    symbol=sym,
                    isin=isin_val,
                    settlement_id=sett_key,
                    action=action,
                    quantity=qty,
                    price=float(_round2(price)),
                    trade_value=float(_round2(trade_val)),
                    exchange=t_exch_code,
                    stt=float(rt_stt),
                    exchange_charges=float(rt_exch),
                    nse_ipft_charges=float(rt_ipft),
                    sebi_charges=float(rt_sebi),
                    stamp_duty=float(rt_stamp),
                    brokerage=float(rt_brok),
                    dp_charges=float(rt_dp),
                    dp_depository_component=float(_round2(it_dp_dep)),
                    dp_broker_component=float(_round2(it_dp_brok)),
                    dp_base_fee=float(_round2(it_dp_base)),
                    dp_gst_component=float(_round2(it_dp_gst)),
                    dp_schedule_id=dp_sched.dp_schedule_id if rt_dp > 0 else None,
                    bse_group_used=bse_grp_used,
                    cost_evidence_status=trade_evidence,
                    gst=float(rt_gst),
                    slippage_cost=float(rt_slip),
                    total_costs=float(rt_total),
                    fee_schedule_id=schedule.schedule_id,
                )
            )

        d_total_turnover = d_buy_turnover + d_sell_turnover
        r_buy_turnover = _round2(d_buy_turnover)
        r_sell_turnover = _round2(d_sell_turnover)
        r_total_turnover = _round2(d_total_turnover)

        r_stt = _round2(d_stt)
        r_stamp_duty = _round2(d_stamp_duty)
        r_sebi_charges = _round2(d_sebi_charges)
        r_brokerage = _round2(d_brokerage)
        r_dp_charges = _round2(d_dp_charges)
        r_slippage = _round2(d_slippage)

        r_nse_combined = _round2(d_nse_tx + d_nse_ipft)
        r_nse_ipft = min(r_nse_combined, _round2(d_nse_ipft))
        r_nse_tx = r_nse_combined - r_nse_ipft
        r_bse_tx = _round2(d_bse_tx)
        r_exchange_charges = r_nse_tx + r_bse_tx

        # 18% GST on Trading Services (Brokerage + Exchange Tx + NSE IPFT + SEBI; DP GST is inside dp_charges)
        d_gst_base = r_brokerage + r_exchange_charges + r_nse_ipft + r_sebi_charges
        r_gst = _round2(d_gst_base * schedule.gst_rate)

        r_statutory_subtotal = _round2(r_stt + r_stamp_duty + r_sebi_charges)
        r_exchange_subtotal = _round2(r_exchange_charges + r_nse_ipft)
        r_broker_subtotal = _round2(r_brokerage + r_dp_charges)
        r_total_costs = _round2(
            r_statutory_subtotal + r_exchange_subtotal + r_broker_subtotal + r_gst + r_slippage
        )

        effective_bps = (
            _round2((r_total_costs / r_total_turnover) * Decimal("10000.0"))
            if r_total_turnover > 0
            else Decimal("0.00")
        )
        d_net_cash_impact = r_sell_turnover - r_buy_turnover - r_total_costs

        if "unavailable" in evidence_ranks:
            overall_evidence = "unavailable"
        elif "estimated" in evidence_ranks:
            overall_evidence = "estimated"
        elif "user_configured" in evidence_ranks and "verified" not in evidence_ranks:
            overall_evidence = "user_configured"
        else:
            overall_evidence = "verified"

        unique_warnings = list(dict.fromkeys(w for w in warnings_list if w))
        disclosures = [
            f"Active statutory schedule: {schedule.schedule_id} (effective {schedule.effective_from.isoformat()}).",
            "Statutory STT (0.10% delivery BUY & SELL) computed under Finance (No. 2) Act, 2004 / Finance Act, 2024.",
            f"NSE charges ({float(schedule.nse_transaction_charge_rate * Decimal('100')):.5f}% tx + {float(schedule.nse_ipft_rate * Decimal('100')):.7f}% IPFT) per NSE circulars.",
            f"BSE standard Group A/B tariff ({float(schedule.bse_transaction_charge_rate * Decimal('100')):.5f}%, incl. ₹1/Cr IPF); group-specific rates (M/MT/IF/IT/R/X/XT/Z) applied where supplied.",
            "Stamp Duty (0.015% on BUY) computed under Indian Stamp Act (amended July 1, 2020); SELL nil.",
            "SEBI turnover fee (₹10/crore = 0.0001%) computed under SEBI (Stock Brokers) Regulations, 1992.",
            "GST (18%) levied on brokerage, exchange tx, NSE IPFT, and SEBI fees; depository GST is itemized separately in DP charges.",
            f"Broker profile: {profile.broker_name}. Active DP schedule: {dp_sched.dp_schedule_id} ({dp_sched.evidence_status}).",
        ]
        if r_slippage > 0:
            disclosures.append(f"Execution slippage assumption ({float(slippage_bps):.1f} bps) included separately.")
        if include_dp_charges and d_sell_turnover > 0:
            disclosures.append(
                f"DP charges grouped per ISIN per settlement-day ({dp_scrip_days} chargeable scrip-day(s) @ ₹{active_dp_total}/debit = ₹{active_dp_base} + ₹{active_dp_gst} GST)."
            )

        return TransactionCostBreakdown(
            buy_turnover=float(r_buy_turnover),
            sell_turnover=float(r_sell_turnover),
            total_turnover=float(r_total_turnover),
            stt=float(r_stt),
            stamp_duty=float(r_stamp_duty),
            sebi_charges=float(r_sebi_charges),
            statutory_subtotal=float(r_statutory_subtotal),
            exchange_code=default_exch_label,
            exchange_charges=float(r_exchange_charges),
            nse_transaction_charges=float(r_nse_tx),
            nse_ipft_charges=float(r_nse_ipft),
            bse_transaction_charges=float(r_bse_tx),
            exchange_rate_pct=float(default_exch_rate * Decimal("100")),
            nse_ipft_rate_pct=float(default_ipft_rate * Decimal("100")),
            exchange_subtotal=float(r_exchange_subtotal),
            bse_group_used=", ".join(dict.fromkeys(bse_groups_seen)) if bse_groups_seen else None,
            bse_rate_basis=", ".join(dict.fromkeys(bse_bases_seen)) if bse_bases_seen else None,
            broker_id=profile.broker_id,
            broker_name=profile.broker_name,
            brokerage=float(r_brokerage),
            dp_charges=float(r_dp_charges),
            dp_depository_component=float(_round2(d_dp_dep_tot)),
            dp_broker_component=float(_round2(d_dp_brok_tot)),
            dp_base_fee=float(_round2(d_dp_base_tot)),
            dp_gst_component=float(_round2(d_dp_gst_tot)),
            dp_chargeable_scrip_days=dp_scrip_days,
            dp_schedule_id=dp_sched.dp_schedule_id,
            dp_account_type=dp_sched.dp_account_type,
            dp_evidence_status=dp_sched.evidence_status,
            broker_subtotal=float(r_broker_subtotal),
            gst_taxable_base=float(_round2(d_gst_base)),
            gst=float(r_gst),
            slippage_cost=float(r_slippage),
            fee_schedule_id=schedule.schedule_id,
            cost_evidence_status=overall_evidence,
            total_estimated_costs=float(r_total_costs),
            effective_cost_bps=float(effective_bps),
            gross_trade_value=float(r_total_turnover),
            net_cash_impact=float(_round2(d_net_cash_impact)),
            is_estimate=True,
            disclosures=disclosures,
            warnings=unique_warnings,
            trades=trade_line_items,
        )


def estimate_indian_equity_transaction_costs(
    trades: List[Dict[str, Any]],
    exchange: str = "NSE",
    broker_profile_id: Optional[str] = None,
    as_of: Optional[date] = None,
    slippage_bps: float = 0.0,
    include_dp_charges: bool = True,
    dp_account_type: str = "standard",
    custom_dp_charge: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Backwards-compatible helper function for existing services and test callers.
    """
    exch_code = ExchangeCode.BSE if str(exchange).upper() == "BSE" else ExchangeCode.NSE
    profile = (
        DEFAULT_BROKER_PROFILES.get(broker_profile_id or "flat_20")
        or DEFAULT_BROKER_PROFILES["flat_20"]
    )
    breakdown = TransactionCostEngine.calculate_transaction_costs(
        trades=trades,
        exchange=exch_code,
        broker_profile=profile,
        include_dp_charges=include_dp_charges,
        as_of=as_of,
        slippage_bps=slippage_bps,
        dp_account_type=dp_account_type,
        custom_dp_charge=custom_dp_charge,
    )
    return breakdown.model_dump()
