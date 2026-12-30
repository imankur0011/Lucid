# Lucid Backtesting Implementation Audit

**Audit Date:** 2026-12-29 (IST)  
**Repository:** `/Users/ankur/Documents/MajorProject/app`  
**Engine / Methodology Version:** `2.0.0` / `LUCID_BT_2026_V2` (`IN_COST_MODEL_2026_03_01`)

This document records what existed in Lucid before this review, what was incomplete or incorrect, what was changed, and what remains blocked by unavailable historical datasets or commercial licensing.

## 1. Status Classification Key

- **Fully implemented and verified** — Implemented in code, backed by real DB data, and verified by automated tests and/or live runs.
- **Partially implemented** — Core capability exists, with documented scope or data-coverage limits.
- **Implemented but incorrect (FIXED)** — Bug discovered during audit and fixed in this cycle.
- **Missing** — Not present in the current application.
- **Blocked by unavailable historical data** — No free/authoritative multi-year historical archive exists in this environment.
- **Blocked by data licensing or provider limitations** — Public/research API is not licensed for commercial redistribution or lacks archival PIT rights.

## 2. Requirement-by-Requirement Audit Matrix

| Requirement | Pre-Audit Status | Current Status | Component / File / Table | Notes |
|---|---|---|---|---|
| **Mode A: Import current Lucid recommended portfolio** | Fully implemented | **Fully implemented and verified** | `backend/api/v1/backtests.py` (`GET /import-sources`), `BacktestConfigWizard.tsx` | Now also surfaces `PortfolioSecurityDecision.decision_reason` as per-stock rationale + **Restore Lucid Original** button. |
| **Mode A: Add/remove stocks, edit weights, CSV upload** | Fully implemented | **Fully implemented and verified** | `POST /validate-import`, `POST /import-csv`, `resolve_backtest_securities()` | Validates ISIN deduplication, active status, exchange, and 100% weight conservation. |
| **Mode A: Recurring contributions (SIP)** | Missing | **Missing (documented)** | `backtest_engine.py` | Only lump-sum initial capital + dividend reinvestment is implemented. |
| **Mode A: Rolling 5Y presets & late-listing handling** | Fully implemented | **Fully implemented and verified** | `historical_data_service.py` | `1M–5Y` & `CUSTOM`; offers `common_start` vs `strict_fail`, never fabricates pre-listing prices. |
| **Mode A: Rebalancing (B&H, Monthly, Quarterly, Half-Yearly, Yearly, Drift)** | Fully implemented | **Fully implemented and verified** | `backtest_engine.py:_should_trigger_rebalance` | Signals at `close(t)` execute on next trading day `t+1`. |
| **Mode B: Point-in-Time Universe (`NIFTY_50`)** | Fully implemented | **Fully implemented and verified** | `index_constituent_history`, `index_history_service.py` | Verified NSE semi-annual reconstitutions (`2021-01-01` → `2026-09-30`, 61 rows, `57/58` XBRL PIT overlap in 3Y window). |
| **Mode B: PIT Coverage Gating (`NIFTY_500`, `MIDCAP_150`, `SMALLCAP_250`)** | **Implemented but incorrect (FIXED)** | **Fully implemented and verified** | `backend/portfolio_engine/mode_b_strategy.py:check_mode_b_availability` | **Bug fixed:** previously counted `fundamental_metrics.reported_at` *globally*, falsely reporting `NIFTY_500` (`60/500`), `NIFTY_MIDCAP_150` (`4/150`), and `NIFTY_SMALLCAP_250` (`0/250`) as ready! Now strictly intersects `security_id` with the chosen universe and enforces `>= 25%` coverage. |
| **Mode B: `NIFTY_MIDCAP_150` & `NIFTY_SMALLCAP_250` multi-year XBRL filings** | Blocked by unavailable historical data | **Blocked by unavailable historical data** | `fundamental_metrics` (`nse_xbrl_pit_filings`) | DB currently holds `8,151` XBRL rows across `60` stocks (Nifty 50 universe). Midcap 150 (`4/150`), Smallcap 250 (`0/250`), and Nifty 500 (`60/500`) remain gated. |
| **Mode B: Historical Index Reconstitution (`NIFTY_500`, `MIDCAP_150`, `SMALLCAP_250`)** | Partially implemented | **Partially implemented** | `index_constituent_history` | Stored as `official_snapshot` (`2021-01-01` onwards); historical semi-annual reconstitution logs require licensed NSE Indices archives. |
| **Mode B: Point-in-Time Fundamentals (`reported_at <= signal_date 15:30 IST`)** | Fully implemented | **Fully implemented and verified** | `pit_fundamentals_service.py:get_pit_fundamentals_as_of` | Uses `reported_at` (broadcast/filing timestamp), NOT `period_end_date`. No restatement version ledger exists beyond latest ingested filing per quarter. |
| **Mode B: Historical Market Regime Replay (`^INDIAVIX` + `^NSEI`)** | Fully implemented | **Fully implemented and verified** | `historical_regime_service.py`, `economic_observations` | `1,742` VIX rows (`2020-01-02` → `2026-12-29`), `1,952` `^NSEI` rows (`2019-01-28` → `2026-12-29`), strict `bisect_right` `<= t`. |
| **Mode B: Provider-Independent Historical News Interface** | Missing | **Fully implemented (interface + honest block)** | `backend/market_data/historical_news_provider.py` | Created `HistoricalNewsProvider`, `NullLicensedNewsArchiveProvider`, and `PostgresHistoricalNewsProvider` (enforces `published_at <= cutoff` + optional `retrieved_at <= cutoff`). Multi-year Indian news archive itself remains **Blocked by unavailable historical data** (`102` recent RSS rows in DB). |
| **Mode B: Full LangGraph / Gemini Agent Replay** | Intentionally excluded | **Blocked by unavailable historical data + LLM bias** | `mode_b_strategy.py` | Free RSS lacks multi-year history, and Gemini pretraining leaks post-cutoff outcomes. Mode B explicitly runs as `CONTROLLED_RESEARCH_REPLAY` using deterministic PIT scoring + SLSQP optimizer (`optimizer.py`). |
| **Mode B: Fixed vs Historical Investor Profile** | Partially implemented | **Partially implemented** | `BacktestConfigWizard.tsx`, `backtests.py` | Fixed investor profile selector (`risk_category`) added to Mode B UI & persisted in `replay_metadata`. Historical user-profile time-travel snapshots are not stored. |
| **Mode B: Mislabeling Bugs in Engine & UI** | **Implemented but incorrect (FIXED)** | **Fully implemented and verified** | `backtest_engine.py`, `BacktestResultsDashboard.tsx` | **Fixed:** `rebalance_summary.note` previously said `"Mode A evaluates a fixed historical equity basket"` on Mode B runs; results top banner always showed amber Mode A warning on Mode B runs. |
| **Mode B: Historical Replay Timeline UI** | Missing | **Fully implemented and verified** | `BacktestResultsDashboard.tsx` | Added clickable per-cycle timeline showing stocks, weights, PIT ROE/P/E/D/E, alpha score, latest filing date `<= t`, regime/VIX, and news exclusion status. |
| **Mode B: Live 8-Row Data Readiness Check** | Partially implemented | **Fully implemented and verified** | `GET /api/v1/backtests/readiness`, `POST /preflight` (now passes `pit_universe_code`!) | Live DB-queried counts & statuses across all 8 required categories. |
| **Official Benchmarks: Nifty 50 / Midcap 150 / 500 / Smallcap 250 TRI** | **Partially implemented (FIXED)** | **Fully implemented and verified** | `benchmark_index_observations` | **Fixed:** `NIFTY_MIDCAP_150_TRI` and `NIFTY_SMALLCAP_250_TRI` previously had only `24` rows (`2026-11-25` → `2026-12-29`). Backfilled full 5Y official NSE TRI (`1,240` daily rows each from `2021-12-29` → `2026-12-29`). |
| **Simultaneous 3-Benchmark Comparison & Exports** | Partially implemented | **Fully implemented and verified** | `BacktestResultsDashboard.tsx`, `backtest_export.py` | 4-card hero comparison (`Lucid | N50 TRI | Midcap 150 TRI | N500 TRI`), style benchmark + regime/VIX added to PDF & `performance_csv`, plus new `recommendations_csv` export. |
| **Effective-Dated Indian Fees & Whole Shares** | Fully implemented | **Fully implemented and verified** | `transaction_costs.py`, `historical_fee_schedules` | STT, stamp duty, NSE/IPFT (`NSE/FA/73061`), BSE groups, SEBI fee, 18% GST, DP charges (standard / female primary / custom / none), slippage; capital gains tax excluded & disclosed. |
| **Historical Daily Risk-Free Rate (`10Y G-Sec`)** | Partially implemented | **Partially implemented** | `backtest_engine.py`, `economic_observations` | Uses constant `7.0%` p.a. (`settings.risk_free_rate_pct`); `INDIA_10Y_GSEC_YIELD` only has `17` recent rows (`2026-11-17` → `2026-12-29`). |
| **Circuit Limits / Partial Fills / Market Impact** | Missing | **Missing (documented)** | `backtest_engine.py` | Only configurable bps slippage and skipped missing/halted bars are modeled; upper/lower circuit queues and partial volume fills are not modeled. |
| **Commercial Historical Data Licensing** | Blocked by licensing | **Blocked by data licensing or provider limitations** | `yfinance_historical`, `niftyindices.com` | Unlicensed/non-commercial public endpoints only. Licensed NSE/BSE/CMIE/Refinitiv/news-archive feeds required for commercial deployment. |

## 3. Summary of Changes Made in This Audit Cycle

1. **Backfilled 5Y Official TRI** (`1,240` rows each, `2021-12-29` → `2026-12-29`) into `benchmark_index_observations` for `NIFTY_MIDCAP_150_TRI` and `NIFTY_SMALLCAP_250_TRI` (alongside `NIFTY_50_TRI` and `NIFTY_500_TRI`).
2. **Added `backend/market_data/historical_news_provider.py`** (`HistoricalNewsProvider`, `NullLicensedNewsArchiveProvider`, `PostgresHistoricalNewsProvider`).
3. **Updated `backend/portfolio_engine/mode_b_strategy.py`** to intersect PIT XBRL coverage per universe (`>= 25%`), exclude/disclose news & LLM memorization bias, add `build_backtest_readiness_report()`, and store `selection_details` in `pit_metadata`.
4. **Updated `backend/portfolio_engine/backtest_engine.py`** to fix Mode B `rebalance_summary.note`, add `replay_metadata`, persist `style_benchmark` provenance, and document flat `Rf` and news/LLM exclusion.
5. **Updated `backend/portfolio_engine/backtest_export.py` & `backend/api/v1/backtests.py`** to add `GET /readiness`, fix `POST /preflight` universe propagation, surface `rationale` in `GET /import-sources`, add style benchmark & regime/VIX columns to `performance_csv` and PDF, and add `recommendations_csv` export (CSV formula-injection neutralized).
6. **Updated Frontend (`api.ts`, `BacktestConfigWizard.tsx`, `BacktestResultsDashboard.tsx`)** with two-card Mode A/B selector, Mode B risk-profile selector, `NIFTY_MIDCAP_150` default style peer, live 8-row Data Readiness table, Mode A rationale + Restore Original button, Mode B zero-look-ahead banner, 4-card benchmark hero grid, clickable Historical Replay Timeline, and `Recommendations CSV` button.
7. **Added `backend/tests/test_backtest_two_mode_validation.py`** and unbacked-index gating assertion in `backend/tests/test_mode_b_point_in_time.py`.
