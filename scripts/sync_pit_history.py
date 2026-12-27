#!/usr/bin/env python3
"""
CLI Runner for Synchronizing Lucid Mode B Zero-Bias Historical Archives:
1. Historical Index Constituent Archives (Nifty 50 verified 2021-2026 + Nifty 500 / Midcap 150 / Smallcap 250)
2. Historical Regime Replay Series (^INDIAVIX + ^NSEI 2020-present)
3. Style- & Cap-Matched Benchmark Series (Nifty Midcap 150 & Nifty Smallcap 250)
4. Survivorship-Bias-Free Historical OHLCV for suspended/delisted + Nifty 50 historical stocks
5. Official NSE Point-in-Time XBRL Quarterly Financial Filings stamped by `reported_at`
"""

import argparse
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.database import SessionLocal
from backend.market_data.historical_data_service import (
    fetch_and_cache_security_history,
    fetch_and_cache_style_benchmark,
    resolve_backtest_securities,
)
from backend.market_data.historical_regime_service import sync_historical_regime_series
from backend.market_data.index_history_service import sync_index_constituent_archives
from backend.market_data.pit_fundamentals_service import sync_pit_fundamentals_for_symbols
from backend.models import Exchange, IndexConstituentHistory, InstrumentListing


def main() -> int:
    """Parse CLI flags and sync Mode B index archives, regime series, style benchmarks, prices, and optional XBRL filings."""
    parser = argparse.ArgumentParser(description="Synchronize Mode B PIT archives into PostgreSQL.")
    parser.add_argument("--start-date", default="2020-01-01", help="Earliest archive date YYYY-MM-DD")
    parser.add_argument("--max-pit-symbols", type=int, default=65, help="Max symbols for NSE XBRL download")
    parser.add_argument("--skip-xbrl", action="store_true", help="Skip XBRL download step")
    parser.add_argument("--skip-inactive-prices", action="store_true", help="Skip suspended/delisted OHLCV sync")
    args = parser.parse_args()

    start_dt = date.fromisoformat(args.start_date)
    end_dt = date.today()
    db = SessionLocal()
    report = {}

    try:
        print("[1/5] Syncing NSE Index Constituent Archives (Nifty 50 Verified + Snapshot Indices)...")
        report["index_archives"] = sync_index_constituent_archives(db)
        print(" ->", json.dumps(report["index_archives"], default=str))

        print("[2/5] Syncing Historical Regime Series (^INDIAVIX & ^NSEI 200-DMA warmup)...")
        report["regime"] = sync_historical_regime_series(db, start_date=start_dt, end_date=end_dt)
        print(" ->", json.dumps(report["regime"], default=str))

        print("[3/5] Syncing Cap/Style-Matched Benchmarks (Nifty Midcap 150 & Smallcap 250)...")
        style_start = max(start_dt, end_dt - timedelta(days=365 * 5))
        style_out = {}
        for s_code in ("NIFTY_MIDCAP_150", "NIFTY_SMALLCAP_250"):
            res = fetch_and_cache_style_benchmark(db, s_code, style_start, end_dt, allow_pri_fallback=True)
            style_out[s_code] = {
                "index_code": res["index_code"],
                "index_type": res["index_type"],
                "rows": len(res["series"]),
                "is_price_only": res["is_price_only"],
            }
        report["style_benchmarks"] = style_out
        print(" ->", json.dumps(report["style_benchmarks"], default=str))

        n50_hist_syms = sorted(
            {
                r[0].upper()
                for r in db.query(IndexConstituentHistory.symbol)
                .filter(IndexConstituentHistory.index_code == "NIFTY_50")
                .all()
            }
        )

        if not args.skip_inactive_prices:
            print("[4/5] Syncing 5Y+ OHLCV for Historical Nifty 50 + Suspended/Delisted Universe...")
            inactive_rows = (
                db.query(InstrumentListing.symbol)
                .join(Exchange, InstrumentListing.exchange_id == Exchange.exchange_id)
                .filter(Exchange.exchange_code == "NSE", InstrumentListing.trading_status != "active")
                .all()
            )
            inactive_syms = sorted({r[0].upper() for r in inactive_rows})
            all_target_syms = sorted(set(n50_hist_syms) | set(inactive_syms))
            res_sec = resolve_backtest_securities(
                db,
                [{"symbol": s, "exchange": "NSE", "weight_pct": 1.0} for s in all_target_syms],
                allow_historical_inactive=True,
            )
            hist_res = fetch_and_cache_security_history(
                db,
                resolved_items=res_sec["valid_items"],
                start_date=style_start,
                end_date=end_dt,
                allow_live_fetch=True,
            )
            report["survivorship_prices"] = {
                "target_symbols": len(all_target_syms),
                "inactive_included": len(inactive_syms),
                "synced_frames": len(hist_res["price_frames"]),
            }
            print(" ->", json.dumps(report["survivorship_prices"], default=str))

        if not args.skip_xbrl:
            target_pit_syms = n50_hist_syms[: args.max_pit_symbols]
            print(f"[5/5] Syncing Official NSE XBRL PIT Quarterly Filings for {len(target_pit_syms)} Nifty 50 historical symbols...")
            report["pit_xbrl"] = sync_pit_fundamentals_for_symbols(
                db,
                symbols=target_pit_syms,
                start_date=start_dt,
                end_date=end_dt,
                sleep_seconds=0.05,
            )
            print(
                " ->",
                json.dumps(
                    {k: v for k, v in report["pit_xbrl"].items() if k != "errors"},
                    default=str,
                ),
            )
            if report["pit_xbrl"].get("errors"):
                print(" -> errors:", len(report["pit_xbrl"]["errors"]), report["pit_xbrl"]["errors"][:5])

        print("SYNC COMPLETE.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
