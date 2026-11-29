"""
Indian Equity Capital Markets Transaction Cost Engine for Lucid Platform.
Authoritative source-verified calculation of statutory, exchange, and broker-related transaction costs
under SEBI circulars, Finance Acts, Indian Stamp Act, and exchange tariff schedules.

Statutory and Regulatory References:
1. STT (Securities Transaction Tax):
   - Finance (No. 2) Act, 2004 read with Finance Act, 2024.
   - Delivery Equity BUY: 0.10% (0.001) on purchase value.
   - Delivery Equity SELL: 0.10% (0.001) on sale value.
2. Exchange Transaction Charges (Effective-Dated Schedule):
   - Mandated Uniform 'True-to-Label' Circular: SEBI/HO/MRD/TPD-1/P/CIR/2024/92 dated July 1, 2024
     (implemented via NSE Circular NSE/FA/64232, effective October 1, 2024).
   - NSE Cash Market (Equities, Oct 1, 2024+): ₹2.97 per lakh of traded value (0.00297%; base exchange tariff excluding separate ₹10/crore IPFT corpus fee).
   - BSE Cash Market (Group A & B Equities): ₹3.75 per lakh of traded value (0.00375%; ₹2.75/lakh prior to Dec 1, 2022).
3. SEBI Turnover Fees:
   - SEBI (Stock Brokers) Regulations, 1992 (as amended).
   - Flat ₹10 per crore of turnover (0.0001% or 0.000001; post-COVID relief effective April 1, 2021).
4. Stamp Duty (Uniform National Duty):
   - Indian Stamp Act, 1899 (Part I of Chapter IV, Finance Act, 2019).
   - Effective Date: July 1, 2020.
   - Delivery Equity BUY: 0.015% (0.00015) on purchase value.
   - Delivery Equity SELL: 0.000% (NIL on seller).
5. GST (Goods & Services Tax):
   - Integrated / Central & State GST Act, 2017: 18% on financial services.
   - Levied strictly on: Brokerage + Exchange Transaction Charges + SEBI Turnover Fees.
   - Sovereign taxes (STT and Stamp Duty) are exempt from GST.
6. Brokerage & Depository Participant (DP) Charges:
   - Brokerage is broker-specific and commercial, NEVER a statutory charge.
   - DP charges apply per scrip debited on delivery SELL (CDSL/NSDL charge ~₹13.50 + GST = ₹15.93).
"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class ExchangeCode(str, Enum):
    NSE = "NSE"
    BSE = "BSE"


class TransactionSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class BrokerageModel(str, Enum):
    ZERO_DELIVERY = "ZERO_DELIVERY"                # e.g., Zerodha, Angel One equity delivery
    FLAT_PER_ORDER = "FLAT_PER_ORDER"              # e.g., Flat ₹20 per executed trade
    DISCOUNT_CAPPED = "DISCOUNT_CAPPED"            # e.g., Groww: min(₹20, 0.05%)
    PERCENTAGE_FULL_SERVICE = "PERCENTAGE_FULL_SERVICE" # e.g., 0.15% or 0.25%


class BrokerProfile(BaseModel):
    broker_id: str
    broker_name: str
    model: BrokerageModel
    flat_rate_per_order: Decimal = Decimal("20.00")
    percentage_rate: Decimal = Decimal("0.0005") # 0.05%
    max_cap_per_order: Decimal = Decimal("20.00")
    dp_charge_per_sell_scrip: Decimal = Decimal("15.93") # Standard CDSL/NSDL + GST
    is_statutory: bool = False
    notes: str = ""


# Standard Pre-Configured Broker Tariff Profiles
DEFAULT_BROKER_PROFILES: Dict[str, BrokerProfile] = {
    "zerodha": BrokerProfile(
        broker_id="zerodha",
        broker_name="Zerodha (Discount Broker)",
        model=BrokerageModel.ZERO_DELIVERY,
        flat_rate_per_order=Decimal("0.00"),
        dp_charge_per_sell_scrip=Decimal("15.93"),
        notes="₹0 delivery brokerage on NSE/BSE. ₹15.93 DP charge per scrip debited on sell.",
    ),
    "groww": BrokerProfile(
        broker_id="groww",
        broker_name="Groww (Discount Broker)",
        model=BrokerageModel.DISCOUNT_CAPPED,
        percentage_rate=Decimal("0.0005"), # 0.05%
        max_cap_per_order=Decimal("20.00"), # max ₹20
        dp_charge_per_sell_scrip=Decimal("15.93"),
        notes="0.05% or ₹20 (whichever is lower) per executed delivery order.",
    ),
    "flat_20": BrokerProfile(
        broker_id="flat_20",
        broker_name="Standard Flat Rate Broker",
        model=BrokerageModel.FLAT_PER_ORDER,
        flat_rate_per_order=Decimal("20.00"),
        dp_charge_per_sell_scrip=Decimal("15.93"),
        notes="Standard estimate of flat ₹20 per executed trade.",
    ),
    "full_service": BrokerProfile(
        broker_id="full_service",
        broker_name="Traditional Full-Service Broker",
        model=BrokerageModel.PERCENTAGE_FULL_SERVICE,
        percentage_rate=Decimal("0.0015"), # 0.15%
        max_cap_per_order=Decimal("500.00"),
        dp_charge_per_sell_scrip=Decimal("25.00"),
        notes="0.15% delivery brokerage with higher DP transaction debit fee.",
    ),
}

class StatutoryFeeSchedule(BaseModel):
    """Effective-dated centralized Indian equity delivery statutory tariff schedule."""

    schedule_id: str
    effective_from: date
    stt_rate_delivery_buy: Decimal
    stt_rate_delivery_sell: Decimal
    nse_transaction_charge_rate: Decimal
    bse_transaction_charge_rate: Decimal
    sebi_turnover_fee_rate: Decimal
    stamp_duty_buy_rate: Decimal
    stamp_duty_sell_rate: Decimal
    gst_rate: Decimal
    sebi_max_brokerage_pct: Decimal = Decimal("0.025")
    citations: Dict[str, str] = Field(default_factory=dict)


# Historical Indian Cash-Market Exchange Transaction Fee Transitions (2021–Present)
# Source records verified against NSE/BSE fee circulars & SEBI True-to-Label mandate.
# Optional NSE IPFT (₹10/cr = 0.0001%) post-Oct 2024 is excluded from the core NSE exchange rate
# so NSE base rate reflects the official ₹2.97/lakh (0.00297%) exchange fee schedule cleanly.
_HISTORICAL_EXCHANGE_TARIFFS: List[tuple[str, date, str, str, str]] = [
    (
        "IN_EQUITY_DELIVERY_2021_04_01",
        date(2021, 4, 1),
        "0.0000345",
        "0.0000275",
        "Pre-Dec 2022 NSE Cash + IPFT surcharge (0.00345%) and BSE Group A/B Notice 20210210-42 (0.00275%)",
    ),
    (
        "IN_EQUITY_DELIVERY_2022_12_01",
        date(2022, 12, 1),
        "0.0000345",
        "0.0000375",
        "NSE Cash + IPFT (0.00345%) and BSE Notice 20221109-7 effective Dec 1, 2022 (0.00375%)",
    ),
    (
        "IN_EQUITY_DELIVERY_2023_04_01",
        date(2023, 4, 1),
        "0.0000325",
        "0.0000375",
        "NSE Circular NSE/FA/56129 effective Apr 1, 2023 (0.00325%) and BSE Group A/B (0.00375%)",
    ),
    (
        "IN_EQUITY_DELIVERY_2024_04_01",
        date(2024, 4, 1),
        "0.0000322",
        "0.0000375",
        "NSE Circular 2/2024 effective Apr 1, 2024 (~1% reduction to 0.00322%) and BSE Group A/B (0.00375%)",
    ),
    (
        "IN_EQUITY_DELIVERY_2024_10_01",
        date(2024, 10, 1),
        "0.0000297",
        "0.0000375",
        "SEBI Circular SEBI/HO/MRD/TPD-1/P/CIR/2024/92 & NSE/FA/64232 effective Oct 1, 2024 (NSE 0.00297%, BSE 0.00375%)",
    ),
]

STATUTORY_FEE_SCHEDULES: List[StatutoryFeeSchedule] = [
    StatutoryFeeSchedule(
        schedule_id=sid,
        effective_from=eff_dt,
        stt_rate_delivery_buy=Decimal("0.001"),
        stt_rate_delivery_sell=Decimal("0.001"),
        nse_transaction_charge_rate=Decimal(nse_rate),
        bse_transaction_charge_rate=Decimal(bse_rate),
        sebi_turnover_fee_rate=Decimal("0.000001"),
        stamp_duty_buy_rate=Decimal("0.00015"),
        stamp_duty_sell_rate=Decimal("0.00000"),
        gst_rate=Decimal("0.18"),
        citations={
            "stt": "Finance (No. 2) Act, 2004 read with Finance Act, 2024 (0.10% Buy & Sell equity delivery)",
            "exchange": exch_cite,
            "sebi_fee": "SEBI (Stock Brokers) Regulations, 1992 (₹10/crore = 0.0001%)",
            "stamp_duty": "Indian Stamp Act, 1899 amended by Finance Act, 2019 effective Jul 1, 2020 (0.015% Buy only)",
            "gst": "Central/Integrated GST Act, 2017 (18% on Brokerage + Exchange Charges + SEBI Fees)",
        },
    )
    for sid, eff_dt, nse_rate, bse_rate, exch_cite in _HISTORICAL_EXCHANGE_TARIFFS
]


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
    eligible = [s for s in STATUTORY_FEE_SCHEDULES if s.effective_from <= ref]
    if not eligible:
        return STATUTORY_FEE_SCHEDULES[0]
    return max(eligible, key=lambda s: s.effective_from)


ACTIVE_STATUTORY_SCHEDULE = get_active_statutory_schedule()

# Statutory Fee Schedule (Authoritative Constants mapped to effective-dated active schedule)
STT_RATE_DELIVERY_BUY = ACTIVE_STATUTORY_SCHEDULE.stt_rate_delivery_buy
STT_RATE_DELIVERY_SELL = ACTIVE_STATUTORY_SCHEDULE.stt_rate_delivery_sell

NSE_TRANSACTION_CHARGE_RATE = ACTIVE_STATUTORY_SCHEDULE.nse_transaction_charge_rate
BSE_TRANSACTION_CHARGE_RATE = ACTIVE_STATUTORY_SCHEDULE.bse_transaction_charge_rate

SEBI_TURNOVER_FEE_RATE = ACTIVE_STATUTORY_SCHEDULE.sebi_turnover_fee_rate
STAMP_DUTY_BUY_RATE = ACTIVE_STATUTORY_SCHEDULE.stamp_duty_buy_rate
STAMP_DUTY_SELL_RATE = ACTIVE_STATUTORY_SCHEDULE.stamp_duty_sell_rate

GST_RATE = ACTIVE_STATUTORY_SCHEDULE.gst_rate


def _round2(val: Decimal) -> Decimal:
    """Rounds a decimal value strictly to 2 decimal places using standard half-up rounding."""
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ItemizedTradeCost(BaseModel):
    symbol: str
    action: str
    quantity: int
    price: float
    trade_value: float
    exchange: str
    stt: float
    exchange_charges: float
    sebi_charges: float
    stamp_duty: float
    brokerage: float
    dp_charges: float
    gst: float
    slippage_cost: float = 0.0
    total_costs: float
    fee_schedule_id: str = "IN_EQUITY_DELIVERY_2024_10_01"


class TransactionCostBreakdown(BaseModel):
    # Turnovers
    buy_turnover: float
    sell_turnover: float
    total_turnover: float

    # Category A: Statutory Charges
    stt: float
    stamp_duty: float
    sebi_charges: float
    statutory_subtotal: float

    # Category B: Exchange Charges
    exchange_code: str
    exchange_charges: float
    exchange_rate_pct: float
    exchange_subtotal: float

    # Category C: Broker-Related Charges
    broker_id: str
    broker_name: str
    brokerage: float
    dp_charges: float
    broker_subtotal: float

    # GST on eligible components (Brokerage + Exchange Charges + SEBI Charges)
    gst_taxable_base: float
    gst: float

    # Execution Slippage
    slippage_cost: float = 0.0
    fee_schedule_id: str = "IN_EQUITY_DELIVERY_2024_10_01"

    # Totals
    total_estimated_costs: float
    effective_cost_bps: float

    # Net Cash Impact
    gross_trade_value: float
    net_cash_impact: float # Sell proceeds - Buy consideration - Total costs

    # Disclosures & Line Items
    is_estimate: bool = True
    disclosures: List[str] = Field(default_factory=list)
    trades: List[ItemizedTradeCost] = Field(default_factory=list)


class TransactionCostEngine:
    """Computes exact, broker-aware, exchange-aware equity transaction costs."""

    @classmethod
    def calculate_transaction_costs(
        cls,
        trades: List[Dict[str, Any]],
        exchange: ExchangeCode = ExchangeCode.NSE,
        broker_profile: Optional[BrokerProfile] = None,
        include_dp_charges: bool = True,
        as_of: Optional[date] = None,
        slippage_bps: float = 0.0,
    ) -> TransactionCostBreakdown:
        """
        Calculates itemized and aggregate Indian equity transaction costs across statutory,
        exchange, and broker charge categories using the schedule effective on `as_of`.
        """
        profile = broker_profile or DEFAULT_BROKER_PROFILES["flat_20"]
        schedule = get_active_statutory_schedule(as_of)
        slippage_rate = Decimal(str(max(0.0, float(slippage_bps)) / 10000.0))

        d_buy_turnover = Decimal("0.00")
        d_sell_turnover = Decimal("0.00")
        d_stt = Decimal("0.00")
        d_stamp_duty = Decimal("0.00")
        d_exchange_charges = Decimal("0.00")
        d_sebi_charges = Decimal("0.00")
        d_brokerage = Decimal("0.00")
        d_dp_charges = Decimal("0.00")
        d_slippage = Decimal("0.00")

        # Effective-dated exchange rate selection
        if exchange == ExchangeCode.BSE:
            exch_rate = schedule.bse_transaction_charge_rate
            exch_label = "BSE"
        else:
            exch_rate = schedule.nse_transaction_charge_rate
            exch_label = "NSE"
        exch_rate_pct = float(exch_rate * Decimal("100"))

        trade_line_items: List[ItemizedTradeCost] = []
        sell_symbols_seen = set()

        for t in trades:
            action = str(t.get("action", "")).upper()
            if action not in ("BUY", "SELL"):
                continue

            sym = str(t.get("symbol", "UNKNOWN")).upper()
            qty = abs(int(t.get("trade_quantity", t.get("quantity_change", 0))))
            if qty == 0:
                continue

            price = Decimal(str(t.get("latest_price", t.get("reference_price", 0.0))))
            if price <= 0:
                continue

            trade_val = Decimal(str(t.get("trade_value", 0.0)))
            if trade_val <= 0:
                trade_val = Decimal(qty) * price

            # Per-trade cost components using effective-dated statutory schedule
            t_stt = Decimal("0.00")
            t_stamp = Decimal("0.00")
            t_exch = trade_val * exch_rate
            t_sebi = trade_val * schedule.sebi_turnover_fee_rate
            t_brokerage = Decimal("0.00")
            t_dp = Decimal("0.00")
            t_slip = trade_val * slippage_rate

            if action == "BUY":
                d_buy_turnover += trade_val
                t_stt = trade_val * schedule.stt_rate_delivery_buy
                t_stamp = trade_val * schedule.stamp_duty_buy_rate

                if profile.model == BrokerageModel.ZERO_DELIVERY:
                    t_brokerage = Decimal("0.00")
                elif profile.model == BrokerageModel.FLAT_PER_ORDER:
                    t_brokerage = min(profile.flat_rate_per_order, trade_val * schedule.sebi_max_brokerage_pct)
                elif profile.model == BrokerageModel.DISCOUNT_CAPPED:
                    t_brokerage = min(trade_val * profile.percentage_rate, profile.max_cap_per_order, trade_val * schedule.sebi_max_brokerage_pct)
                elif profile.model == BrokerageModel.PERCENTAGE_FULL_SERVICE:
                    t_brokerage = min(trade_val * profile.percentage_rate, profile.max_cap_per_order, trade_val * schedule.sebi_max_brokerage_pct)

            elif action == "SELL":
                d_sell_turnover += trade_val
                t_stt = trade_val * schedule.stt_rate_delivery_sell
                t_stamp = trade_val * schedule.stamp_duty_sell_rate

                if profile.model == BrokerageModel.ZERO_DELIVERY:
                    t_brokerage = Decimal("0.00")
                elif profile.model == BrokerageModel.FLAT_PER_ORDER:
                    t_brokerage = min(profile.flat_rate_per_order, trade_val * schedule.sebi_max_brokerage_pct)
                elif profile.model == BrokerageModel.DISCOUNT_CAPPED:
                    t_brokerage = min(trade_val * profile.percentage_rate, profile.max_cap_per_order, trade_val * schedule.sebi_max_brokerage_pct)
                elif profile.model == BrokerageModel.PERCENTAGE_FULL_SERVICE:
                    t_brokerage = min(trade_val * profile.percentage_rate, profile.max_cap_per_order, trade_val * schedule.sebi_max_brokerage_pct)

                if include_dp_charges and sym not in sell_symbols_seen:
                    t_dp = profile.dp_charge_per_sell_scrip
                    sell_symbols_seen.add(sym)

            # Quantized per-item components so itemized costs equal TransactionCostBreakdown on 1-trade batches
            rt_stt = _round2(t_stt)
            rt_stamp = _round2(t_stamp)
            rt_exch = _round2(t_exch)
            rt_sebi = _round2(t_sebi)
            rt_brok = _round2(t_brokerage)
            rt_dp = _round2(t_dp)
            rt_slip = _round2(t_slip)
            rt_gst = _round2((rt_brok + rt_exch + rt_sebi) * schedule.gst_rate)
            rt_total = _round2(rt_stt + rt_stamp + rt_exch + rt_sebi + rt_brok + rt_dp + rt_gst + rt_slip)

            # Accumulate high-precision aggregates for multi-order contract-note rollups
            d_stt += t_stt
            d_stamp_duty += t_stamp
            d_exchange_charges += t_exch
            d_sebi_charges += t_sebi
            d_brokerage += t_brokerage
            d_dp_charges += t_dp
            d_slippage += t_slip

            trade_line_items.append(
                ItemizedTradeCost(
                    symbol=sym,
                    action=action,
                    quantity=qty,
                    price=float(_round2(price)),
                    trade_value=float(_round2(trade_val)),
                    exchange=exch_label,
                    stt=float(rt_stt),
                    exchange_charges=float(rt_exch),
                    sebi_charges=float(rt_sebi),
                    stamp_duty=float(rt_stamp),
                    brokerage=float(rt_brok),
                    dp_charges=float(rt_dp),
                    gst=float(rt_gst),
                    slippage_cost=float(rt_slip),
                    total_costs=float(rt_total),
                    fee_schedule_id=schedule.schedule_id,
                )
            )

        d_total_turnover = d_buy_turnover + d_sell_turnover

        # Round all aggregates with high financial precision
        r_buy_turnover = _round2(d_buy_turnover)
        r_sell_turnover = _round2(d_sell_turnover)
        r_total_turnover = _round2(d_total_turnover)

        r_stt = _round2(d_stt)
        r_stamp_duty = _round2(d_stamp_duty)
        r_exchange_charges = _round2(d_exchange_charges)
        r_sebi_charges = _round2(d_sebi_charges)
        r_brokerage = _round2(d_brokerage)
        r_dp_charges = _round2(d_dp_charges)
        r_slippage = _round2(d_slippage)

        # Taxable base for GST: Brokerage + Exchange Charges + SEBI Charges
        d_gst_base = r_brokerage + r_exchange_charges + r_sebi_charges
        r_gst = _round2(d_gst_base * schedule.gst_rate)

        # Category subtotals
        r_statutory_subtotal = _round2(r_stt + r_stamp_duty + r_sebi_charges)
        r_exchange_subtotal = r_exchange_charges
        r_broker_subtotal = _round2(r_brokerage + r_dp_charges)

        r_total_costs = _round2(
            r_statutory_subtotal + r_exchange_subtotal + r_broker_subtotal + r_gst + r_slippage
        )

        effective_bps = (
            _round2((r_total_costs / r_total_turnover) * Decimal("10000.0"))
            if r_total_turnover > 0
            else Decimal("0.00")
        )

        # Net cash impact: Sell consideration - Buy consideration - Total transaction costs
        d_net_cash_impact = r_sell_turnover - r_buy_turnover - r_total_costs

        disclosures = [
            f"Active statutory schedule: {schedule.schedule_id} (effective {schedule.effective_from.isoformat()}).",
            f"Statutory STT (0.10% delivery BUY & SELL) computed under Finance (No. 2) Act, 2004 / Finance Act, 2024.",
            f"Exchange transaction charges ({exch_rate_pct:.5f}%) reflect {exch_label} schedule effective {schedule.effective_from.isoformat()}.",
            f"Stamp Duty (0.015% on BUY) computed under Indian Stamp Act (amended July 1, 2020).",
            f"SEBI turnover fee (₹10/crore = 0.0001%) computed under SEBI (Stock Brokers) Regulations, 1992.",
            f"GST (18%) levied strictly on brokerage, exchange charges, and SEBI fee; sovereign taxes are exempt.",
            f"Brokerage based on selected profile: {profile.broker_name}. Actual broker tariffs may vary.",
        ]
        if r_slippage > 0:
            disclosures.append(f"Execution slippage assumption ({float(slippage_bps):.1f} bps) included separately from statutory charges.")
        if include_dp_charges and d_sell_turnover > 0:
            disclosures.append(f"Depository Participant (DP) charges (~₹{profile.dp_charge_per_sell_scrip} per scrip) included for sell transactions.")

        return TransactionCostBreakdown(
            buy_turnover=float(r_buy_turnover),
            sell_turnover=float(r_sell_turnover),
            total_turnover=float(r_total_turnover),
            stt=float(r_stt),
            stamp_duty=float(r_stamp_duty),
            sebi_charges=float(r_sebi_charges),
            statutory_subtotal=float(r_statutory_subtotal),
            exchange_code=exch_label,
            exchange_charges=float(r_exchange_charges),
            exchange_rate_pct=exch_rate_pct,
            exchange_subtotal=float(r_exchange_subtotal),
            broker_id=profile.broker_id,
            broker_name=profile.broker_name,
            brokerage=float(r_brokerage),
            dp_charges=float(r_dp_charges),
            broker_subtotal=float(r_broker_subtotal),
            gst_taxable_base=float(_round2(d_gst_base)),
            gst=float(r_gst),
            slippage_cost=float(r_slippage),
            fee_schedule_id=schedule.schedule_id,
            total_estimated_costs=float(r_total_costs),
            effective_cost_bps=float(effective_bps),
            gross_trade_value=float(r_total_turnover),
            net_cash_impact=float(_round2(d_net_cash_impact)),
            is_estimate=True,
            disclosures=disclosures,
            trades=trade_line_items,
        )


def estimate_indian_equity_transaction_costs(
    trades: List[Dict[str, Any]],
    exchange: str = "NSE",
    broker_profile_id: Optional[str] = None,
    as_of: Optional[date] = None,
    slippage_bps: float = 0.0,
) -> Dict[str, Any]:
    """
    Backwards-compatible helper function for existing services and test callers.
    Wraps TransactionCostEngine and returns dictionary compatible with legacy format
    while providing extended effective-dated statutory, exchange, and broker breakdowns.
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
        as_of=as_of,
        slippage_bps=slippage_bps,
    )
    res = breakdown.model_dump()
    return res

