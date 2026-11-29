"""
Demat CAS (Consolidated Account Statement) & Broker Holdings PDF Parser.
Supports CDSL e-CAS, NSDL CAS, and standard Indian broker holding PDFs
using `pdfplumber`, including optional PAN/DOB password decryption.
"""

from __future__ import annotations

import io
import re
from typing import Any, Dict, List, Optional, Tuple


ISIN_PATTERN = re.compile(r"\b(IN[EF][A-Z0-9]{9}|IN[A-Z0-9]{10})\b")
NUM_TOKEN_PATTERN = re.compile(r"(?:₹|Rs\.?\s*)?-?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?")
SKIP_LINE_KEYWORDS = (
    "total",
    "grand total",
    "sub total",
    "isin",
    "folio",
    "statement",
    "consolidated account",
    "page ",
    "nsdl",
    "cdsl",
    "pan:",
    "email",
    "demat account",
    "client id",
    "dp id",
    "opening balance",
    "closing balance",
)


class CasPasswordRequiredError(Exception):
    """Raised when a CAS PDF is encrypted and requires a password (e.g., PAN/DOB)."""


def _clean_number(raw: Any) -> Optional[float]:
    """Parses an Indian/standard numeric cell or token into a positive float if valid."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in ("-", "--", "NA", "N/A", "nil", "NIL"):
        return None
    cleaned = text.replace("₹", "").replace("Rs.", "").replace("Rs", "").replace(",", "").strip()
    # Strip trailing parenthetical annotations like "(0.00)"
    cleaned = cleaned.strip("()")
    try:
        val = float(cleaned)
        return val if val >= 0 else None
    except ValueError:
        return None


def _detect_statement_source(full_text: str) -> str:
    """Identifies the issuer format from extracted CAS PDF text."""
    low = full_text.lower()
    if "cdsl" in low or "central depository" in low:
        return "CDSL e-CAS"
    if "nsdl" in low or "national securities depository" in low:
        return "NSDL CAS"
    if "zerodha" in low or "groww" in low or "upstox" in low or "angel" in low:
        return "Broker Holdings PDF"
    return "Demat CAS PDF"


def _map_table_headers(header_row: List[Optional[str]]) -> Dict[str, int]:
    """Maps normalized PDF table header cells to semantic column indices."""
    col_map: Dict[str, int] = {}
    for idx, cell in enumerate(header_row):
        h = re.sub(r"\s+", " ", (cell or "").strip().lower())
        if not h:
            continue
        if "isin" in h:
            col_map.setdefault("isin", idx)
        elif any(k in h for k in ("symbol", "ticker", "scrip", "trading symbol")):
            col_map.setdefault("symbol", idx)
        elif any(k in h for k in ("security", "company", "stock", "instrument", "name", "particular")):
            col_map.setdefault("name", idx)
        elif any(k in h for k in ("qty", "quantity", "shares", "units", "free bal", "current bal", "balance", "holding")):
            col_map.setdefault("quantity", idx)
        elif any(k in h for k in ("avg", "cost", "buy price", "purchase price", "rate")):
            col_map.setdefault("avg_price", idx)
        elif any(k in h for k in ("ltp", "market price", "cmp", "nav", "price")):
            col_map.setdefault("market_price", idx)
        elif any(k in h for k in ("value", "valuation", "amount")):
            col_map.setdefault("value", idx)
    return col_map


def _extract_from_tables(
    tables: List[List[List[Optional[str]]]],
    start_row_num: int,
) -> Tuple[List[Dict[str, Any]], int]:
    """Extracts equity holding records from structured pdfplumber tables."""
    extracted: List[Dict[str, Any]] = []
    row_num = start_row_num

    for table in tables or []:
        if not table or len(table) < 2:
            continue

        # Locate header row within top 3 rows of table
        col_map: Dict[str, int] = {}
        data_start_idx = 1
        for r_idx in range(min(3, len(table))):
            candidate_map = _map_table_headers(table[r_idx])
            if ("isin" in candidate_map or "symbol" in candidate_map or "name" in candidate_map) and "quantity" in candidate_map:
                col_map = candidate_map
                data_start_idx = r_idx + 1
                break

        if not col_map:
            continue

        for raw_row in table[data_start_idx:]:
            if not raw_row or not any((c or "").strip() for c in raw_row):
                continue

            row_joined = " ".join((c or "").strip() for c in raw_row).lower()
            if any(k in row_joined for k in ("total valuation", "grand total", "sub total", "total value")):
                continue

            isin_val: Optional[str] = None
            if "isin" in col_map and col_map["isin"] < len(raw_row):
                isin_match = ISIN_PATTERN.search((raw_row[col_map["isin"]] or "").upper())
                if isin_match:
                    isin_val = isin_match.group(1)

            raw_sym = ""
            if "symbol" in col_map and col_map["symbol"] < len(raw_row):
                raw_sym = re.sub(r"\s+", " ", (raw_row[col_map["symbol"]] or "").strip())

            comp_name = ""
            if "name" in col_map and col_map["name"] < len(raw_row):
                comp_name = re.sub(r"\s+", " ", (raw_row[col_map["name"]] or "").strip())
                # Also sniff embedded ISIN in name cell if ISIN column absent
                if not isin_val:
                    m = ISIN_PATTERN.search(comp_name.upper())
                    if m:
                        isin_val = m.group(1)
                        comp_name = comp_name.replace(isin_val, "").strip(" -|")

            qty = _clean_number(raw_row[col_map["quantity"]]) if "quantity" in col_map and col_map["quantity"] < len(raw_row) else None
            if qty is None or qty <= 0:
                continue

            avg_price: Optional[float] = None
            if "avg_price" in col_map and col_map["avg_price"] < len(raw_row):
                avg_price = _clean_number(raw_row[col_map["avg_price"]])

            mkt_price: Optional[float] = None
            if "market_price" in col_map and col_map["market_price"] < len(raw_row):
                mkt_price = _clean_number(raw_row[col_map["market_price"]])

            val_amt: Optional[float] = None
            if "value" in col_map and col_map["value"] < len(raw_row):
                val_amt = _clean_number(raw_row[col_map["value"]])

            if avg_price is None and mkt_price is not None and mkt_price > 0:
                avg_price = mkt_price
            elif avg_price is None and val_amt is not None and qty > 0:
                avg_price = round(val_amt / qty, 2)

            label = raw_sym or comp_name or isin_val or ""
            if not label:
                continue

            extracted.append({
                "row_number": row_num,
                "raw_symbol": raw_sym or comp_name or isin_val,
                "isin": isin_val,
                "company_name": comp_name or raw_sym,
                "quantity": float(qty),
                "average_purchase_price": avg_price,
                "market_value": val_amt,
            })
            row_num += 1

    return extracted, row_num


def _extract_from_text(text: str, start_row_num: int) -> Tuple[List[Dict[str, Any]], int]:
    """
    Line-based fallback parser for borderless CDSL/NSDL CAS PDF statements.
    Matches lines containing an Indian ISIN (INE.../INF...) alongside numeric balance/value.
    """
    extracted: List[Dict[str, Any]] = []
    row_num = start_row_num

    for raw_line in (text or "").splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue

        isin_match = ISIN_PATTERN.search(line.upper())
        if not isin_match:
            # Also support borderless symbol-qty lines if explicitly formatted cleanly
            sym_qty_match = re.match(r"^([A-Z0-9&-]{2,15})\s+(\d+(?:\.\d+)?)\s+(\d[\d,]*(?:\.\d+)?)(?:\s+\d[\d,]*(?:\.\d+)?)?$", line)
            if not sym_qty_match:
                continue
            sym = sym_qty_match.group(1)
            if sym.lower() in SKIP_LINE_KEYWORDS:
                continue
            qty = _clean_number(sym_qty_match.group(2))
            price = _clean_number(sym_qty_match.group(3))
            if qty and qty > 0:
                extracted.append({
                    "row_number": row_num,
                    "raw_symbol": sym,
                    "isin": None,
                    "company_name": sym,
                    "quantity": float(qty),
                    "average_purchase_price": price,
                    "market_value": round(qty * price, 2) if price else None,
                })
                row_num += 1
            continue

        isin = isin_match.group(1)
        # Split line before and after ISIN to isolate security name and trailing numbers
        after_isin = line[isin_match.end():].strip()
        before_isin = line[:isin_match.start()].strip()

        # Remove trailing numeric fragments in after_isin to isolate company name if placed after ISIN
        text_no_dates = re.sub(r"\b\d{1,2}[-/][A-Za-z0-9]{2,3}[-/]\d{2,4}\b", " ", after_isin)
        numeric_tokens = [
            _clean_number(m.group(0))
            for m in NUM_TOKEN_PATTERN.finditer(text_no_dates)
        ]
        nums = [n for n in numeric_tokens if n is not None and n > 0]

        if not nums:
            # Try scanning entire line excluding dates & ISIN for numbers
            cleaned_line = re.sub(r"\b\d{1,2}[-/][A-Za-z0-9]{2,3}[-/]\d{2,4}\b", " ", line.replace(isin, " "))
            nums = [
                n for m in NUM_TOKEN_PATTERN.finditer(cleaned_line)
                if (n := _clean_number(m.group(0))) is not None and n > 0
            ]

        if not nums:
            continue

        qty = nums[0]
        avg_price: Optional[float] = None
        mkt_val: Optional[float] = None
        if len(nums) >= 3:
            # Typical CAS pattern: Units/Qty, Market Price/NAV, Market Value
            avg_price = nums[1]
            mkt_val = nums[-1]
        elif len(nums) == 2:
            second = nums[1]
            # Heuristic: distinguish total value from unit price
            if qty > 1 and second > qty * 10:
                mkt_val = second
                avg_price = round(second / qty, 2)
            else:
                avg_price = second

        # Derive clean company name / ticker from surrounding non-numeric text
        name_part = re.sub(r"\d[\d,.₹]*", "", after_isin).strip(" -|#")
        if len(name_part) < 3 and len(before_isin) >= 3:
            name_part = re.sub(r"^\d+[.)\s]*", "", before_isin).strip(" -|#")
        if len(name_part) < 2:
            name_part = isin

        extracted.append({
            "row_number": row_num,
            "raw_symbol": name_part,
            "isin": isin,
            "company_name": name_part,
            "quantity": float(qty),
            "average_purchase_price": avg_price,
            "market_value": mkt_val,
        })
        row_num += 1

    return extracted, row_num


def parse_cas_pdf_holdings(
    pdf_bytes: bytes,
    password: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Parses a CDSL/NSDL Consolidated Account Statement (CAS) or broker PDF statement.

    Args:
        pdf_bytes: Raw uploaded PDF file bytes.
        password: Optional decryption password (e.g. PAN in uppercase or DOB).

    Returns:
        Structured dictionary with `statement_source`, `page_count`, and extracted `rows`.
    """
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError("pdfplumber is not installed in this Python environment.") from exc

    open_kwargs: Dict[str, Any] = {}
    if password:
        open_kwargs["password"] = password

    rows: List[Dict[str, Any]] = []
    full_text_chunks: List[str] = []
    page_count = 0

    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes), **open_kwargs) as pdf:
            page_count = len(pdf.pages)
            next_row_num = 1
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text:
                    full_text_chunks.append(page_text)

                tables = page.extract_tables() or []
                table_rows, next_row_num = _extract_from_tables(tables, next_row_num)
                if table_rows:
                    rows.extend(table_rows)
                else:
                    text_rows, next_row_num = _extract_from_text(page_text, next_row_num)
                    rows.extend(text_rows)
    except Exception as exc:
        err_name = type(exc).__name__.lower()
        err_msg = str(exc).lower()
        if "password" in err_name or "password" in err_msg or "encrypt" in err_msg:
            raise CasPasswordRequiredError(
                "This CAS PDF is password-protected (typically your PAN in UPPERCASE or DOB). "
                "Please enter the PDF password and upload again."
            ) from exc
        raise ValueError(f"Unable to read PDF document: {exc}") from exc

    statement_source = _detect_statement_source("\n".join(full_text_chunks))

    return {
        "statement_source": statement_source,
        "page_count": page_count,
        "rows": rows,
    }
