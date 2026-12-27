#!/usr/bin/env python3
"""
Standalone CLI runner for Lucid NSE/BSE Market-Price Cron Sync.
Supports one-shot crontab / Windows Task Scheduler execution or manual full-universe refresh.

Usage:
    PYTHONPATH=. .venv/bin/python scripts/sync_market_prices.py [--force] [--priority-only]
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
from backend.services.market_data_scheduler import run_market_data_sync_cycle


def main() -> int:
    """Parse CLI flags, run one market-price sync cycle, print JSON telemetry, and exit 0 on success or skip."""
    parser = argparse.ArgumentParser(description="Lucid NSE/BSE Market-Data Sync Cron Runner")
    parser.add_argument("--force", action="store_true", help="Force sync even if already up to date")
    parser.add_argument("--priority-only", action="store_true", help="Sync only active portfolio/diagnosed holdings")
    parser.add_argument("--lookback-days", type=int, default=None, help="Rolling lookback calendar days")
    parser.add_argument("--chunk-size", type=int, default=None, help="Yahoo Finance batch chunk size")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        summary = run_market_data_sync_cycle(
            db=db,
            force_run=args.force,
            priority_only=args.priority_only,
            chunk_size=args.chunk_size,
            lookback_days=args.lookback_days,
        )
        print(json.dumps(summary, indent=2, default=str))
        return 0 if summary.get("status") in ("COMPLETED", "SKIPPED_UP_TO_DATE", "SKIPPED_LOCK_HELD") else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
