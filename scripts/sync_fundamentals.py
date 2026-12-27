"""
CLI script to sync real company fundamental ratios & Yahoo Finance sector/industry taxonomy
into PostgreSQL (`fundamental_metrics` + `company_industries`). Zero simulated fallback.

Usage:
    .venv/bin/python scripts/sync_fundamentals.py --limit 100
    .venv/bin/python scripts/sync_fundamentals.py --enrich-sectors --all --workers 6
    .venv/bin/python scripts/sync_fundamentals.py --symbols RELIANCE,TCS,HDFCBANK
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.database import SessionLocal
from backend.market_data.exchange_universe_sync import (
    enrich_sectors_and_fundamentals_from_yfinance,
    sync_company_fundamentals,
)


def main() -> int:
    """Parse CLI flags and sync company fundamentals (and optional yfinance sector taxonomy) into PostgreSQL."""
    parser = argparse.ArgumentParser(description="Sync fundamental metrics & sector taxonomy into PostgreSQL")
    parser.add_argument("--symbols", type=str, default="", help="Comma-separated NSE symbols")
    parser.add_argument("--limit", type=int, default=100, help="Max symbols to process when --all and --symbols omitted")
    parser.add_argument("--all", action="store_true", help="Process all active NSE equities")
    parser.add_argument("--enrich-sectors", action="store_true", help="Enrich GENERAL companies & TTM fundamentals via yfinance (zero simulated fallback)")
    parser.add_argument("--only-missing", action="store_true", help="Skip non-GENERAL companies that already have fresh yfinance metrics")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent fetch workers (max 10)")
    args = parser.parse_args()

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or None
    max_syms = (args.limit if "--limit" in sys.argv else None) if args.all else (None if symbols else args.limit)
    db = SessionLocal()
    try:
        if args.enrich_sectors:
            res = enrich_sectors_and_fundamentals_from_yfinance(
                db,
                symbols=symbols,
                max_workers=args.workers,
                max_symbols=max_syms,
                only_missing_or_general=args.only_missing,
            )
        else:
            res = sync_company_fundamentals(db, symbols=symbols, max_symbols=max_syms)
        print(json.dumps(res, indent=2))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
