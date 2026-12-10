"""
Multi-Format Lucid Portfolio Importer for the Standalone External Broker Backtest App.

Supports parsing and normalizing stocks suggested by Lucid across all export channels:
1. Lucid Standard Order CSV (Symbol, Security Name, Sector, Exchange, Action, Shares Quantity, Limit Price, Order Amount, Target Weight %, Cash Reserve)
2. Zerodha Kite Basket CSV (Instrument, Exchange, Action, Order Type, Quantity, Price, Product)
3. Lucid Backtest CSV Template (symbol, exchange, weight_pct, isin)
4. Lucid Broker Basket JSON / 1-click Handoff Payload
5. Copied Lucid Order Slip text or plain SYMBOL / SYMBOL: WEIGHT lines
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

try:
    from backend.market_data.historical_data_service import resolve_backtest_securities
except ImportError:
    from market_data.historical_data_service import resolve_backtest_securities


def _clean_number(val: Any) -> Optional[float]:
    """Parses numeric text that may include currency symbols, commas, or percent signs."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip().lstrip("'")
    if not text:
        return None
    cleaned = re.sub(r"[₹,\s%INRinr]", "", text)
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _clean_cell(val: Any) -> str:
    """Strips surrounding whitespace and leading formula-guard apostrophes from CSV cells."""
    if val is None:
        return ""
    return str(val).strip().lstrip("'").strip()


def _normalize_weights_from_amounts_or_equal(
    parsed_rows: List[Dict[str, Any]],
    total_capital_hint: Optional[float] = None,
    cash_reserve_inr: Optional[float] = None,
    explicit_cash_pct: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Normalizes holding weights cleanly:
    - Uses explicit weight_pct when supplied across rows.
    - Otherwise derives proportional weights from allocated_amount or (shares_quantity * price).
    - Falls back to equal weights when neither weight nor valuation is available.
    """
    if not parsed_rows:
        return [], 0.0

    has_explicit = any(r.get("weight_pct") is not None and float(r["weight_pct"]) > 0 for r in parsed_rows)
    if has_explicit:
        cash_pct = float(explicit_cash_pct or 0.0)
        if cash_pct == 0.0 and total_capital_hint and total_capital_hint > 0 and cash_reserve_inr is not None and cash_reserve_inr > 0:
            cash_pct = round(max(0.0, min(95.0, (cash_reserve_inr / total_capital_hint) * 100.0)), 4)
        missing_count = sum(1 for r in parsed_rows if r.get("weight_pct") is None)
        explicit_sum = sum(float(r["weight_pct"]) for r in parsed_rows if r.get("weight_pct") is not None)
        remaining_pct = max(0.0, 100.0 - cash_pct - explicit_sum)
        fallback_wt = round(remaining_pct / missing_count, 4) if missing_count > 0 and remaining_pct > 0 else 0.0
        for r in parsed_rows:
            if r.get("weight_pct") is None:
                r["weight_pct"] = fallback_wt
        final_sum = sum(float(r.get("weight_pct") or 0.0) for r in parsed_rows)
        if final_sum + cash_pct > 100.2:
            if abs(final_sum - 100.0) <= 1.0:
                # Target weights already describe 100% of equity; whole-share residual cash is implicit
                cash_pct = max(0.0, round(100.0 - final_sum, 4))
            else:
                target_equity = max(1.0, 100.0 - cash_pct)
                for r in parsed_rows:
                    r["weight_pct"] = round((float(r["weight_pct"]) / final_sum) * target_equity, 4)
        return parsed_rows, round(cash_pct, 4)

    # Derive weights from order/position rupee amounts
    amounts: List[float] = []
    for r in parsed_rows:
        amt = r.get("allocated_amount")
        if amt is None and r.get("shares_quantity") is not None and r.get("limit_price") is not None:
            amt = float(r["shares_quantity"]) * float(r["limit_price"])
        amounts.append(max(0.0, float(amt or 0.0)))

    total_amt = sum(amounts)
    if total_amt > 0:
        cap_denom = total_capital_hint if (total_capital_hint and total_capital_hint >= total_amt) else total_amt
        cash_pct = float(explicit_cash_pct or 0.0)
        if cash_pct == 0.0 and total_capital_hint and total_capital_hint > total_amt:
            cash_pct = round(((total_capital_hint - total_amt) / cap_denom) * 100.0, 4)
        for r, amt in zip(parsed_rows, amounts):
            r["weight_pct"] = round((amt / cap_denom) * 100.0, 4)
        return parsed_rows, round(max(0.0, min(95.0, cash_pct)), 4)

    # Pure equal-weight fallback when only ticker symbols are supplied
    n = len(parsed_rows)
    cash_pct = float(explicit_cash_pct or 0.0)
    investable = max(1.0, 100.0 - cash_pct)
    eq = round(investable / n, 4)
    for idx, r in enumerate(parsed_rows):
        r["weight_pct"] = eq if idx > 0 else round(investable - eq * (n - 1), 4)
    return parsed_rows, round(cash_pct, 4)


def parse_csv_basket(csv_text: str) -> Dict[str, Any]:
    """Parses Lucid Standard CSV, Zerodha Kite Basket CSV, or Backtest CSV Template."""
    rows = list(csv.reader(io.StringIO(csv_text.strip())))
    if len(rows) < 2:
        raise ValueError("CSV must contain a header row and at least one stock row.")

    headers = [_clean_cell(h).lower() for h in rows[0]]
    col_map: Dict[str, int] = {}
    for idx, h in enumerate(headers):
        if h in ("symbol", "ticker", "stock", "scrip", "instrument"):
            col_map.setdefault("symbol", idx)
        elif h in ("exchange", "mkt", "market"):
            col_map.setdefault("exchange", idx)
        elif h in ("isin", "isin_code"):
            col_map.setdefault("isin", idx)
        elif h in ("weight", "weight_pct", "allocation", "allocation_pct", "pct", "target weight (%)", "target_weight_pct"):
            col_map.setdefault("weight_pct", idx)
        elif h in ("quantity", "qty", "shares quantity", "shares_quantity", "shares"):
            col_map.setdefault("shares", idx)
        elif h in ("price", "limit price", "limit price (inr)", "limit_price", "ltp", "latest_price"):
            col_map.setdefault("price", idx)
        elif h in ("order amount (inr)", "allocated_amount", "target_amount", "amount", "value"):
            col_map.setdefault("amount", idx)
        elif h in ("sector", "sector_name"):
            col_map.setdefault("sector", idx)
        elif h in ("action", "side", "transaction type"):
            col_map.setdefault("action", idx)
        elif h in ("bse_group", "group"):
            col_map.setdefault("bse_group", idx)

    if "symbol" not in col_map and "isin" not in col_map:
        raise ValueError("CSV header must include a 'Symbol', 'Instrument', 'Ticker', or 'ISIN' column.")

    raw_items: List[Dict[str, Any]] = []
    cash_reserve_inr: Optional[float] = None
    total_capital_hint: Optional[float] = None
    saw_footer = False

    for row in rows[1:]:
        if not row or not any(_clean_cell(c) for c in row):
            continue
        first_cell = _clean_cell(row[0]).lower()
        if first_cell.startswith("cash reserve"):
            cash_reserve_inr = _clean_number(row[1]) if len(row) > 1 else None
            saw_footer = True
            continue
        if first_cell.startswith("total investment capital") or first_cell.startswith("total capital"):
            total_capital_hint = _clean_number(row[1]) if len(row) > 1 else None
            saw_footer = True
            continue

        # Stop cleanly if user pasted a second export table below a completed footer (e.g., Standard + Zerodha CSVs together)
        second_hdr_cells = [_clean_cell(c).lower() for c in row if _clean_cell(c)]
        if first_cell in ("symbol", "instrument", "ticker", "scrip", "isin") and (
            "exchange" in second_hdr_cells or "action" in second_hdr_cells or "quantity" in second_hdr_cells
        ):
            if saw_footer or raw_items:
                break
            continue

        # Skip explicit SELL rows when importing a buy/target basket if action column exists
        action_val = _clean_cell(row[col_map["action"]]).upper() if "action" in col_map and col_map["action"] < len(row) else ""
        if action_val == "SELL":
            continue

        sym_v = _clean_cell(row[col_map["symbol"]]).upper() if "symbol" in col_map and col_map["symbol"] < len(row) else ""
        isin_v = _clean_cell(row[col_map["isin"]]).upper() if "isin" in col_map and col_map["isin"] < len(row) else None
        exch_v = _clean_cell(row[col_map["exchange"]]).upper() if "exchange" in col_map and col_map["exchange"] < len(row) else None
        wt_v = _clean_number(row[col_map["weight_pct"]]) if "weight_pct" in col_map and col_map["weight_pct"] < len(row) else None
        shares_v = _clean_number(row[col_map["shares"]]) if "shares" in col_map and col_map["shares"] < len(row) else None
        price_v = _clean_number(row[col_map["price"]]) if "price" in col_map and col_map["price"] < len(row) else None
        amt_v = _clean_number(row[col_map["amount"]]) if "amount" in col_map and col_map["amount"] < len(row) else None
        grp_v = _clean_cell(row[col_map["bse_group"]]) if "bse_group" in col_map and col_map["bse_group"] < len(row) else None

        if not sym_v and not isin_v:
            continue

        qty_int = int(round(shares_v)) if shares_v is not None and shares_v > 0 else None
        if amt_v is None and qty_int is not None and price_v is not None and price_v > 0:
            amt_v = round(qty_int * price_v, 2)

        raw_items.append({
            "symbol": sym_v,
            "isin": isin_v or None,
            "exchange": exch_v or None,
            "action": action_val or None,
            "weight_pct": wt_v,
            "target_weight_raw_pct": wt_v,
            "shares_quantity": qty_int,
            "limit_price": round(price_v, 2) if price_v is not None and price_v > 0 else None,
            "allocated_amount": round(amt_v, 2) if amt_v is not None and amt_v > 0 else None,
            **({"bse_group": grp_v} if grp_v else {}),
        })

    if not raw_items:
        raise ValueError("No equity holdings found in uploaded CSV.")

    order_value_total = round(sum(float(r.get("allocated_amount") or 0.0) for r in raw_items), 2)
    total_shares = sum(int(r.get("shares_quantity") or 0) for r in raw_items)
    had_explicit_weights = any(r.get("weight_pct") is not None and float(r["weight_pct"]) > 0 for r in raw_items)
    effective_capital = (
        round(total_capital_hint, 2)
        if total_capital_hint and total_capital_hint >= 1000
        else (order_value_total if order_value_total >= 1000 else None)
    )

    cap_denom = effective_capital if (effective_capital and effective_capital >= order_value_total and order_value_total > 0) else order_value_total
    for r in raw_items:
        amt = float(r.get("allocated_amount") or 0.0)
        r["executed_weight_pct"] = round((amt / cap_denom) * 100.0, 4) if cap_denom and cap_denom > 0 and amt > 0 else None

    norm_items, cash_pct = _normalize_weights_from_amounts_or_equal(
        raw_items,
        total_capital_hint=total_capital_hint,
        cash_reserve_inr=cash_reserve_inr,
    )
    exported_cash_pct = (
        round(max(0.0, min(95.0, (cash_reserve_inr / cap_denom) * 100.0)), 4)
        if (cash_reserve_inr and cash_reserve_inr > 0 and cap_denom and cap_denom > 0)
        else 0.0
    )
    detected_format = "zerodha_csv" if "instrument" in headers and "product" in headers else "lucid_csv"
    return {
        "source_format": detected_format,
        "title": "Lucid Exported Order Basket" if detected_format == "lucid_csv" else "Zerodha Kite Basket Import",
        "initial_capital": effective_capital,
        "cash_reserve_pct": cash_pct,
        "exported_order_value_inr": order_value_total if order_value_total > 0 else None,
        "exported_total_shares": total_shares if total_shares > 0 else None,
        "exported_cash_reserve_inr": round(cash_reserve_inr, 2) if cash_reserve_inr is not None and cash_reserve_inr >= 0 else None,
        "exported_cash_reserve_pct": exported_cash_pct,
        "weight_basis": "target_weight_pct" if had_explicit_weights else ("executed_order_value" if order_value_total > 0 else "equal_weight"),
        "raw_items": norm_items,
    }


def parse_json_basket(raw_data: Any) -> Dict[str, Any]:
    """Parses Lucid Order Basket JSON or cross-host handoff JSON payload."""
    if isinstance(raw_data, str):
        raw_data = json.loads(raw_data)
    if not isinstance(raw_data, dict):
        raise ValueError("JSON basket must be an object containing 'holdings' or 'orders'.")

    entries = raw_data.get("holdings") or raw_data.get("orders") or raw_data.get("items") or []
    if not isinstance(entries, list) or not entries:
        raise ValueError("JSON basket must include a non-empty 'holdings' or 'orders' array.")

    total_cap = _clean_number(
        raw_data.get("initial_capital")
        or raw_data.get("investment_amount")
        or raw_data.get("total_capital")
    )
    cash_inr = _clean_number(raw_data.get("unallocated_cash") or raw_data.get("cash_reserve_inr"))
    explicit_cash_pct = _clean_number(raw_data.get("cash_reserve_pct"))

    raw_items: List[Dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        sym = _clean_cell(entry.get("symbol") or entry.get("instrument") or entry.get("ticker")).upper()
        isin = _clean_cell(entry.get("isin")).upper() or None
        exch = _clean_cell(entry.get("exchange")).upper() or None
        wt = _clean_number(
            entry.get("weight_pct")
            if entry.get("weight_pct") is not None
            else (entry.get("target_weight_pct") if entry.get("target_weight_pct") is not None else entry.get("weight"))
        )
        qty = _clean_number(entry.get("shares_quantity") or entry.get("quantity") or entry.get("shares"))
        price = _clean_number(entry.get("limit_price") or entry.get("latest_price") or entry.get("price"))
        amt = _clean_number(entry.get("allocated_amount") or entry.get("target_amount") or entry.get("amount"))
        if not sym and not isin:
            continue
        raw_items.append({
            "symbol": sym,
            "isin": isin,
            "exchange": exch,
            "weight_pct": wt,
            "shares_quantity": int(round(qty)) if qty is not None and qty > 0 else None,
            "limit_price": price,
            "allocated_amount": amt,
            **({"bse_group": entry.get("bse_group")} if entry.get("bse_group") else {}),
            **({"bse_exclusive": entry.get("bse_exclusive")} if entry.get("bse_exclusive") is not None else {}),
        })

    if not raw_items:
        raise ValueError("No valid stock entries found in JSON payload.")

    norm_items, cash_pct = _normalize_weights_from_amounts_or_equal(
        raw_items,
        total_capital_hint=total_cap,
        cash_reserve_inr=cash_inr,
        explicit_cash_pct=explicit_cash_pct,
    )
    title = (
        str(raw_data.get("title") or raw_data.get("portfolio_name") or "").strip()
        or "Imported Lucid Basket"
    )
    return {
        "source_format": "lucid_json",
        "title": title,
        "initial_capital": round(total_cap, 2) if total_cap and total_cap >= 1000 else None,
        "cash_reserve_pct": cash_pct,
        "raw_items": norm_items,
        "portfolio_generated_at": raw_data.get("generated_at") or raw_data.get("portfolio_generated_at"),
    }


def parse_text_basket(text: str) -> Dict[str, Any]:
    """
    Parses pasted Lucid Order Slip text, CSV text, JSON text, or plain SYMBOL[:WEIGHT] lines.
    """
    stripped = (text or "").strip()
    if not stripped:
        raise ValueError("Please paste an Order Slip, CSV rows, JSON basket, or stock symbols.")

    if stripped.startswith("{") or stripped.startswith("["):
        parsed_obj = json.loads(stripped)
        if isinstance(parsed_obj, list):
            parsed_obj = {"holdings": parsed_obj}
        return parse_json_basket(parsed_obj)

    first_line = stripped.splitlines()[0].lower()
    if "," in first_line and any(col in first_line for col in ("symbol", "instrument", "ticker", "isin")):
        return parse_csv_basket(stripped)

    total_cap: Optional[float] = None
    cash_inr: Optional[float] = None
    slip_title: Optional[str] = None
    raw_items: List[Dict[str, Any]] = []

    slip_line_re = re.compile(
        r"^\s*([A-Z0-9&._-]{1,20})\s*\|\s*BUY\s+(\d+)\s*sh\s*@\s*[₹Rs.\s]*([\d,]+\.?\d*)\s*=\s*[₹Rs.\s]*([\d,]+\.?\d*)\s*\(([\d.]+)%\)",
        re.IGNORECASE,
    )
    kv_line_re = re.compile(
        r"^\s*([A-Z0-9&._-]{1,20})(?:\s*[:=,\-\s]\s*([\d.]+)%?)?\s*$",
        re.IGNORECASE,
    )

    for line in stripped.splitlines():
        clean = line.strip()
        if not clean or clean.startswith("---") or clean.startswith("==="):
            continue

        cap_match = re.search(r"Capital:\s*[₹Rs.\s]*([\d,]+\.?\d*)", clean, re.IGNORECASE)
        if cap_match:
            total_cap = _clean_number(cap_match.group(1))
            continue

        if clean.upper().startswith("LUCID EXECUTION ORDER BASKET"):
            slip_title = clean
            continue

        cash_match = re.search(r"Cash\s*Reserve:\s*[₹Rs.\s]*([\d,]+\.?\d*)", clean, re.IGNORECASE)
        if cash_match:
            cash_inr = _clean_number(cash_match.group(1))
            continue

        slip_m = slip_line_re.match(clean)
        if slip_m:
            sym = slip_m.group(1).upper()
            qty = int(slip_m.group(2))
            price = _clean_number(slip_m.group(3))
            amt = _clean_number(slip_m.group(4))
            wt = _clean_number(slip_m.group(5))
            raw_items.append({
                "symbol": sym,
                "exchange": "NSE",
                "weight_pct": wt,
                "shares_quantity": qty,
                "limit_price": price,
                "allocated_amount": amt,
            })
            continue

        # Comma-separated simple symbols on one line e.g. "RELIANCE, TCS, INFY"
        if "," in clean and ":" not in clean and "|" not in clean:
            parts = [p.strip() for p in clean.split(",") if p.strip()]
            if parts and all(re.match(r"^[A-Za-z0-9&._-]{1,20}$", p) for p in parts):
                for p in parts:
                    raw_items.append({"symbol": p.upper(), "weight_pct": None})
                continue

        kv_m = kv_line_re.match(clean)
        if kv_m:
            sym = kv_m.group(1).upper()
            if sym in ("SYMBOL", "TICKER", "HOLDINGS", "CAPITAL"):
                continue
            wt = _clean_number(kv_m.group(2)) if kv_m.group(2) else None
            raw_items.append({
                "symbol": sym,
                "weight_pct": wt,
            })

    if not raw_items:
        raise ValueError("Could not recognize stock symbols from pasted text. Use Lucid Order Slip, CSV, or lines like 'RELIANCE: 25'.")

    norm_items, cash_pct = _normalize_weights_from_amounts_or_equal(
        raw_items,
        total_capital_hint=total_cap,
        cash_reserve_inr=cash_inr,
    )
    return {
        "source_format": "lucid_order_slip" if slip_title else "text_list",
        "title": slip_title or "Imported Broker Basket",
        "initial_capital": round(total_cap, 2) if total_cap and total_cap >= 1000 else None,
        "cash_reserve_pct": cash_pct,
        "raw_items": norm_items,
    }


def resolve_imported_basket(db: Session, parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Validates parsed broker basket rows against NSE/BSE securities and attaches weights."""
    validation = resolve_backtest_securities(db, parsed["raw_items"])
    extra_by_key: Dict[str, Dict[str, Any]] = {}
    for row in parsed["raw_items"]:
        sym = re.sub(r"\.(NS|BO)$", "", str(row.get("symbol") or "").strip().upper())
        isin = str(row.get("isin") or "").strip().upper()
        if sym:
            extra_by_key.setdefault(sym, row)
        if isin:
            extra_by_key.setdefault(isin, row)

    enriched_valid: List[Dict[str, Any]] = []
    for item in validation["valid_items"]:
        sym_key = item["symbol"].upper()
        isin_key = (item.get("isin") or "").upper()
        meta = extra_by_key.get(sym_key) or (extra_by_key.get(isin_key) if isin_key else {}) or {}
        enriched_valid.append({
            **item,
            "action": meta.get("action"),
            "shares_quantity": meta.get("shares_quantity"),
            "limit_price": meta.get("limit_price"),
            "allocated_amount": meta.get("allocated_amount"),
            "target_weight_raw_pct": meta.get("target_weight_raw_pct"),
            "executed_weight_pct": meta.get("executed_weight_pct"),
        })

    order_total = parsed.get("exported_order_value_inr")
    if order_total is None:
        order_total = round(sum(float(x.get("allocated_amount") or 0.0) for x in enriched_valid), 2) or None
    total_shares = parsed.get("exported_total_shares")
    if total_shares is None:
        total_shares = sum(int(x.get("shares_quantity") or 0) for x in enriched_valid) or None

    return {
        "source_format": parsed.get("source_format", "manual"),
        "title": parsed.get("title") or "External Broker Backtest",
        "initial_capital": parsed.get("initial_capital") or 100000.0,
        "cash_reserve_pct": float(parsed.get("cash_reserve_pct") or 0.0),
        "exported_order_value_inr": order_total,
        "exported_total_shares": total_shares,
        "exported_cash_reserve_inr": parsed.get("exported_cash_reserve_inr"),
        "exported_cash_reserve_pct": float(parsed.get("exported_cash_reserve_pct") or 0.0),
        "weight_basis": parsed.get("weight_basis") or "target_weight_pct",
        "portfolio_generated_at": parsed.get("portfolio_generated_at"),
        "holdings": enriched_valid,
        "validation": validation,
        "can_proceed": validation["can_proceed"],
    }
