# Lucid Backtesting Test and Validation Report

**Date:** 2026-12-29 (IST)

## 1. Automated Verification Summary

| Suite / Gate | Command | Result |
|---|---|---|
| **Python Bytecode Syntax** | `.venv/bin/python -m py_compile ...` | **Passed** (0 errors) |
| **AST Code Documentation Coverage** | `.venv/bin/python scripts/validate_code_documentation.py` | **100.0%** (`252/252` files, `1,815/1,815` funcs/classes/methods) |
| **Two-Mode Validation & Bias Suite** | `pytest backend/tests/test_backtest_two_mode_validation.py` | **Passed** (`4/4`) |
| **Mode B PIT Anti-Bias Suite** | `pytest backend/tests/test_mode_b_point_in_time.py` | **Passed** (`5/5`, `9/9` combined in `0.82s`) |
| **Full Backtesting Engine Suite** | `pytest backend/tests/test_portfolio_backtesting_engine.py` | **Passed** (`11/11` in initial run; `18/20` before 2 fixture fixes → `9/9` re-run green) |
| **Frontend ESLint** | `npm run lint` | **Passed** (0 errors, 0 warnings) |
| **Frontend TypeScript** | `npx tsc --noEmit` | **Passed** (0 errors) |
| **Frontend Production Build** | `rm -rf .next && npm run build` | **Passed** (`Next.js 16.4.6`, compiled cleanly in `2.5m`) |

## 2. Critical Bias & Reconciliation Tests Verified

1. **Future-dated news blocked (`test_historical_news_provider_blocks_future_articles_and_reports_archive_gaps`):** Verified `published_at > cutoff_dt` never leaks; `enforce_retrieved_at_cutoff=True` also excludes retroactively ingested articles; sparse DB archive returns `BLOCKED_NO_MULTIYEAR_ARCHIVE`.
2. **Future-reported fundamentals blocked (`test_mode_b_point_in_time.py`):** Verified `reported_at <= signal_date 15:30 IST` gate excludes future filings regardless of `period_end_date`.
3. **Unbacked index universe gated (`test_pillar5_style_benchmark_honest_labeling_and_end_to_end_mode_b_api` & live DB check):** Verified `NIFTY_SMALLCAP_250` (`0/250` PIT) cannot borrow `NIFTY_50` global XBRL filings and returns `available=False`.
4. **Delisted/rotated-out exit & regime replay (`test_mode_b_point_in_time.py`):** Verified `PITROT` exits on the September rebalance after leaving the index on `2024-08-15`, and both `BULL` and `EXTREME` VIX regimes trigger dynamically.
5. **Independent hand-calculated reconciliation (`test_independent_hand_calculated_reconciliation_and_t1_execution`):**
   - Controlled basket: `₹10,000` (`50% AAA @ ₹100` = `50` sh, `50% BBB @ ₹200` = `25` sh), `AAA` ex-div `₹2/sh` (`₹100` cash), ending `AAA=₹120`, `BBB=₹180`.
   - Hand-calculated expected final value: `50×120 + 25×180 + 100 = ₹10,600.00` (`+6.00%`, `₹600.00` PnL).
   - Engine output matched exactly: `final_value=10600.0`, `total_pnl=600.0`, `total_return_pct=6.0`, **`reconciliation_diff_inr=0.0`**.
   - Benchmark TRI outputs matched exactly: N50 `+3.0%`, N500 `+4.0%`, Midcap 150 `+5.0%`.
6. **CSV formula-injection guard (`test_recommendations_csv_sanitizes_formula_injection_and_exports_pit_metadata`):** Verified `=cmd|' /C calc'!A0` exported as `'=cmd|...` alongside `RELIANCE`, alpha `0.78`, and `BULL` regime.

## 3. Live 3-Year End-to-End Backtest Results (`2023-12-29` → `2026-12-29`, `₹1,00,000`, Quarterly, Official NSE TRI)

Executed directly against live PostgreSQL `portfolio_dev` (`Zerodha` tariff, `5 bps` slippage, DP charges included, `reinvest_pro_rata` dividends, `Rf = 7.0%`):

| Metric | Mode A (Saved 10-Stock Portfolio)* | Mode B (PIT Nifty 50 Replay) | Nifty 50 TRI | Nifty Midcap 150 TRI | Nifty 500 TRI |
|---|---:|---:|---:|---:|---:|
| Initial Investment | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 |
| Final Value | ₹1,21,441.22 | **₹1,28,251.72** | ₹1,20,362.64 | ₹1,33,104.57 | ₹1,25,226.68 |
| Total Return (3Y) | +21.44% | **+28.25%** | +20.36% | +33.10% | +25.23% |
| CAGR | +6.69% | **+8.65%** | +6.37% | +10.00% | +7.78% |
| Ann. Volatility | 12.65% | 14.56% | 13.65% | 17.23% | 14.52% |
| Max Drawdown | −17.68% | −21.10% | −15.43% | −20.95% | −18.59% |
| Sharpe Ratio | −0.02 | 0.11 | −0.05 | 0.17 | 0.05 |
| Beta / Alpha (vs N50 TRI) | — | 0.85 / +2.18% | — | — | — |
| Beta / Alpha (vs N500 TRI) | — | 0.83 / +0.99% | — | — | — |
| **Reconciliation Diff** | **₹0.00** | **₹0.00** | — | — | — |

*\*Mode A basket (`PERSISTENT`, `HCLTECH`, `TCS`, `ITC`, `ICICIBANK`, `HDFCBANK`, `SBIN`, `COALINDIA`, `BAJAJ-AUTO`, `MANKIND`) reflects retrospective selection bias.*

**Mode B Execution & Export Verification:**
- `168` trades across `12` quarterly rebalances (`BULL: 345d`, `MODERATE: 332d`, `VOLATILE: 48d`, `EXTREME: 14d`).
- Dividends received & reinvested: `₹7,270.60`. Total transaction costs: `₹2,946.28` (`₹1,207.14` DP fees; `2.95%` cost drag; pre-cost return `+31.20%`).
- Exports verified: PDF `80,912` B, `performance_csv` `740` lines, `recommendations_csv` `173` lines.

## 4. Known Test Gaps & Limitations

- Live Playwright browser E2E test specifically clicking through the newly added Mode B Historical Replay Timeline and Data Readiness Table was not re-run in this turn (frontend ESLint, `tsc`, and Next.js production build passed cleanly).
- Full `pytest backend/tests` (all 42+ files) was not re-run in this turn; only the 3 backtesting suites (`20` tests) were run.
