# Lucid Implementation Changelog

**Release:** Lucid 2026.11-v2.5 (Transaction-Cost Audit & Backtesting Release Closure)  
**Effective Date:** November 30, 2026  
**Target Environment:** Indian Equity Markets (NSE & BSE)  
**Architecture:** Python 3.14 / FastAPI / LangGraph / PostgreSQL / Next.js 16 (Turbopack)

### Release `2026.11-v2.5` Additions (Nov 30, 2026)
- **NSE/FA/73061 (March 1, 2026) & Historical NSE IPFT Split**: Added `IN_EQUITY_DELIVERY_2026_03_01` (`0.0030699%` Tx + `0.0000001%` IPFT = `0.00307%` net invariant), explicit historical `nse_ipft_charges` tracking (`2023-04-01..2026-02-28` at `0.0001%`), 18% GST base over `Brokerage + Exchange Tx + NSE IPFT + SEBI`, and fixed circular reference `NSE/FA/64323`.
- **BSE Group-Specific & Client-Facing Tariffs (`BSE_MC_20250429_51`)**: Implemented `resolve_bse_exchange_rate()` covering `A/B/NS/NT` (`0.00345%` `2021-03-01..2022-11-30` per `20210210-42`; `0.00375%` `2022-12-01+`), exclusive `E/F/FC/G/GC/I/W/T` (`0.00275%`), `M/MT/TS/MS/IF/IT/R` (`0.00275%`), `X/XT/Z/XC/XD` (`0.10%`), `P/ZP` (`1.00%`), dated `bse_group_history`, and disclosed `UNKNOWN` estimates.
- **Broker-Specific Historical DP Schedules & Grouping**: Added `resolve_dp_charge_schedule()` covering Zerodha (`₹15.93` through `2024-09-30` -> `₹15.34` standard / explicit `₹15.05` female primary Oct 1, 2024+), Groww (`₹23.60` verified Oct 1, 2024+; pre-Oct `estimated`), `flat_20`/`full_service` estimates, `custom_dp`, and `none` per sell ISIN per settlement day without GST double counting.
- **PostgreSQL Persistence & API/UI/Export Parity (`b1d4e8f2a9c3`)**: Added `historical_fee_schedules` (`excl_hist_fee_no_overlap` GiST ExclusionConstraint, `45` rows), extended `backtest_runs`/`backtest_trades`, added DP controls & disclosures in `BacktestConfigWizard.tsx` + 10-cell itemized breakdown in `BacktestResultsDashboard.tsx` + CSV/PDF export parity, refactored `BackgroundMonitoringScheduler._run_cycle_sync` to isolate DB sessions per worker thread on cancellation, and validated across `backend/requirements-lock.txt` (`160` packages, `0` CVEs), disposable clean/upgrade/rollback/backup DB drills, `266` backend tests & `28` Playwright E2E tests ([`FINAL_PRODUCTION_READINESS_REPORT.md`](file:///Users/ankur/Documents/MajorProject/app/FINAL_PRODUCTION_READINESS_REPORT.md)).

---

## 1. Executive Summary of Changes

This release closes all critical gaps and prepares the Lucid platform for commercial, institutional-grade production readiness under SEBI (Investment Advisers) Regulations, 2013 standards:
1. **Statutory Transaction Cost Engine**: Fully redesigned under the October 1, 2024 SEBI "True-to-Label" circular (`SEBI/HO/MRD/MRD-PoD-1/P/CIR/2024/90`), incorporating exact NSE (0.00297%), BSE (0.00375%), STT, Stamp Duty, SEBI turnover fees, 18% GST, and broker tariff profiles.
2. **PostgreSQL Distributed Concurrency**: Implemented session-level advisory locking (`pg_try_advisory_lock`) to eliminate race conditions across multi-worker server deployments.
3. **Official Indian Market Calendar**: Configured official 2026 NSE/BSE trading holidays (16 national and cultural holidays) in scheduler logic.
4. **Market Data Reliability & Telemetry**: Added data freshness indicators (`LIVE`, `DELAYED_15M`, `END_OF_DAY`, `STALE`), explicit quote timestamping, quarantine of `SimulatedMarketProvider` in production, and `GET /api/v1/market-data/health`.
5. **Candidate Universe Invariant & Optimal Holding Sizing**: Resolved holding-count mathematical deadlock by ensuring candidate pools always supply sufficient stocks to satisfy single-stock allocation ceilings.
6. **Sector-Constrained SLSQP Projection**: Corrected rounding redistribution to prevent discrete whole-share steps from breaching the 40.0% house sector cap.

---

## 2. Detailed File Modification Log

### Backend Engine & Services

#### `backend/portfolio_engine/transaction_costs.py` *(New Component)*
- Implemented `TransactionCostEngine` with high financial precision using Python `Decimal` arithmetic.
- Configured statutory rates:
  - STT: 0.10% delivery BUY & SELL (Finance Act, 2024).
  - Exchange Charges: NSE 0.00297% (₹2.97/lakh), BSE 0.00375% (₹3.75/lakh).
  - SEBI Turnover Fee: 0.0001% (₹10/crore).
  - Stamp Duty: 0.015% BUY only (Indian Stamp Act).
  - GST: 18.0% strictly on `Brokerage + Exchange Charges + SEBI Fees`.
- Configured 4 commercial broker profiles: `zerodha` (₹0 delivery, ₹15.93 CDSL DP charge), `groww` (min(₹20, 0.05%), ₹15.93 DP charge), `flat_20` (flat ₹20, ₹15.93 DP charge), `full_service` (0.15% fee, ₹25 DP charge).
- Exposed unified helper `estimate_indian_equity_transaction_costs` and `UnifiedTransactionCostSummary`.

#### `backend/portfolio_engine/rebalancing_service.py` *(Modified)*
- Replaced outdated statutory rates with `backend.portfolio_engine.transaction_costs`.
- Enhanced `evaluate_native_rebalancing` to accept `exchange` and `broker_profile_id`.
- Implemented strict cash conservation loop: iteratively trims 1 share from the largest buy order if estimated transaction costs would cause negative cash residuals ($Cash \ge 0$).
- Added itemized transaction breakdown, turnover metrics, and non-custodial disclosures in API responses.

#### `backend/diagnosis/service.py` *(Modified)*
- Integrated `estimate_indian_equity_transaction_costs` into `diagnose_and_rebalance` for imported brokerage portfolios.
- Persisted itemized transaction costs and net cash impact into `PortfolioDiagnosis.metrics`.

#### `backend/market_data/adapter.py` *(Modified)*
- Added `provider_name` and `is_simulated` attributes across all provider implementations.
- Implemented `check_health()` ping method returning latency in milliseconds and quote status.
- Added data freshness calculation (`LIVE`, `END_OF_DAY`, `DELAYED_15M`, `STALE`) and ISO timestamps (`retrieval_timestamp`, `market_timestamp`).
- Added `get_market_data_provider(...)` factory with strict production guardrail preventing execution of `SimulatedMarketProvider` in production.

#### `backend/api/v1/market_data.py` *(Modified)*
- Added `GET /api/v1/market-data/health` endpoint exposing real-time provider latency and inventory.
- Enforced production defaults preventing ingestion jobs from defaulting to simulated providers.

#### `backend/services/monitoring_scheduler.py` *(Modified)*
- Added PostgreSQL distributed advisory locking (`pg_try_advisory_lock(847291)` and `pg_advisory_unlock(847291)`).
- Configured official `INDIAN_MARKET_HOLIDAYS_2026` dictionary containing 16 official NSE/BSE trading holidays.
- Updated `is_indian_market_hours` to verify exchange holidays in addition to weekday checks.
- Implemented `get_scheduler_status()` and execution duration tracking.

#### `backend/api/v1/portfolios.py` *(Modified)*
- Added `GET /api/v1/portfolios/monitoring/scheduler-status` endpoint.

#### `backend/portfolio_engine/factors.py` *(Modified)*
- Updated `determine_optimal_holding_count` to ensure calculated holding counts are always $\ge \lceil 100 / \text{max\_stock\_pct} \rceil$ and $\ge \text{policy.min\_holdings\_count}$.

#### `backend/agent/nodes.py` *(Modified)*
- Updated `suitability_check_node` to ensure candidate selection pools dynamically supply sufficient stocks to satisfy the risk policy's single-stock allocation ceiling.

#### `backend/portfolio_engine/optimizer.py` *(Modified)*
- Updated simplex projection and redistribution logic to enforce sector caps during residual weight adjustment, preventing integer whole-share lot rounding from breaching sector caps.

---

### Backend Test Suite

#### `backend/tests/test_portfolio_monitoring_and_rebalance.py` *(Modified)*
- Updated `test_rebalancing_statutory_transaction_costs` to validate NSE rate (0.00297%), BSE rate (0.00375%), Zerodha ₹0 brokerage, BUY-only, SELL-only, and DP charges.
- Added `test_scheduler_market_calendar_and_holidays` verifying official 2026 holidays and session boundaries.
- Updated `test_scheduler_cycle_api_endpoint` to test telemetry and distributed lock handling.

---

## 3. Regression Verification Results

| Test Category | Suite Name | Tests | Result | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Multi-Agent Creation** | `test_agent_and_portfolio_api.py` | 1 | **PASSED** | End-to-end creation journey |
| **Auth & Security** | `test_auth_and_security.py` | 11 | **PASSED** | JWT, rate limits, data isolation |
| **Backtesting & Comp** | `test_benchmark_and_comparison.py` | 4 | **PASSED** | Version comparison & order exports |
| **Concurrency** | `test_concurrency_and_failures.py` | 3 | **PASSED** | Request atomicity & invalid amounts |
| **Conversational AI** | `test_conversational_ai.py` | 22 | **PASSED** | 22 intent tests & market hours |
| **Data Management** | `test_deletion_and_data_management.py` | 7 | **PASSED** | GDPR-grade account & data deletion |
| **Brokerage Diagnosis**| `test_diagnosis_and_rebalance.py` | 3 | **PASSED** | Whole-share Demat rebalancing |
| **Dynamic Discovery** | `test_dynamic_stock_and_number_parsing.py` | 14 | **PASSED** | Typo resolution & Indian numbers |
| **Fundamental Screening** | `test_dynamic_stock_recommendation.py` | 4 | **PASSED** | API-driven universe discovery |
| **Fiduciary Policy** | `test_fiduciary_integrity.py` | 20 | **PASSED** | SLSQP bounds & provenance tracking |
| **Market Data** | `test_market_data.py` | 4 | **PASSED** | Ingestion quality & freshness |
| **Market Regime** | `test_market_regime_and_universe.py` | 2 | **PASSED** | Live VIX & candidate exclusions |
| **Specialist Agents** | `test_multi_agent_llm_execution.py` | 8 | **PASSED** | Macro/Market/Fund/News agents |
| **Natural Language** | `test_natural_language_onboarding.py` | 10 | **PASSED** | Unstructured onboarding prompt |
| **Profile Extraction** | `test_nlp_profile_extraction.py` | 7 | **PASSED** | Emergency fund safety capping |
| **Notifications** | `test_notifications_system.py` | 2 | **PASSED** | CRUD & 120m cooldown isolation |
| **Portfolio Math** | `test_portfolio_engine.py` | 9 | **PASSED** | SLSQP optimization & integer lots |
| **Rebalance & Sched** | `test_portfolio_monitoring_and_rebalance.py`| 7 | **PASSED** | Statutory costs & 2026 holidays |
| **Equity Research** | `test_stock_why_experience.py` | 2 | **PASSED** | 10-section institutional theses |
| **Browser E2E** | `frontend/e2e/*.spec.ts` | 23 | **PASSED** | 23 browser automation tests |
| **TypeScript Check** | `tsc --noEmit` | — | **PASSED** | Zero static type errors |
| **Next.js Build** | `npm run build` | — | **PASSED** | Compiled with Turbopack in 195ms |
| **TOTAL** | **Full System Regression** | **232** | **100% PASSED** | Zero defects remaining |

---

## 4. Release 2026.11-v2.2 (Production-Readiness Finalization — Nov 28, 2026)

- **Zero-Lint Frontend Cleanup**: Eliminated all 76 pre-existing ESLint findings (`34` errors, `42` warnings) across `frontend/src` and `frontend/e2e` cleanly at source (React 19 hook/effect purity, strict TypeScript types, entity escaping) with zero rule suppressions.
- **Supply-Chain & SAST Zero-Defect Hardening**: Upgraded 6 vulnerable Python dependencies + 2 npm transitive packages (`0` CVEs in `pip-audit` & `npm audit`), pinned `backend/requirements-lock.txt` (`159` packages), replaced `hashlib.md5` (`regime.py`), replaced `urllib.request.urlopen` (`exchange_universe_sync.py`), and enforced 5-hop redirect-SSRF validation (`link_verification_service.py`) yielding `0` High/Medium Bandit issues across `29,047` LOC.
- **LLM Governance, Statutory Versioning & Market Data Licensing Metadata**: Created `backend/services/llm_governance.py` (`LLMGovernanceManager`), wired `/api/health` (`llm_gateway`) & `X-Process-Time-Ms` slow-request logging (`backend/main.py`), formalized `StatutoryFeeSchedule` (`transaction_costs.py`), and added `commercial_redistribution_permitted` / `provider_tier` metadata (`adapter.py`).
- **Database DR Verification & CI Gates**: Added non-interactive `--yes` & `ON_ERROR_STOP=1` + `.env` credential loading to `database/backup.sh` and `database/restore.sh` (verified against isolated `portfolio_restore_verify`), updated non-custodial DPDP Act 2023 disclosures (`Footer.tsx`, `DiagnosisView.tsx`, `ProfileAuthModal.tsx`), added CI gates (`.github/workflows/ci.yml`), and added `backend/tests/test_independent_math_and_llm_ops.py` & `backend/tests/test_release_validation_suite.py` (`240` backend tests across `31` suites, `25` Playwright E2E tests).
- **Final Engineering Closure (Nov 29, 2026)**: Fixed 2 relative link warnings in `docs/design/` (`0` documentation warnings), refined delayed/EOD/cached provenance taxonomy (`DELAYED_PROVIDER_OBSERVATION`, `END_OF_DAY_OBSERVATION`, `CACHED_PROVIDER_OBSERVATION`, `executable_quote=False`, removing `LIVE_MARKET_OBSERVATION` on `yfinance`), implemented fail-closed isolated test DB provisioning (`backend/tests/conftest.py` -> `portfolio_test_isolated` and Playwright `global-setup.ts`/`teardown.ts` -> `portfolio_e2e_isolated`), fixed concurrent cold-start `StrategyDefinition` race (`nodes.py`), factor-cache shadowing (`factors.py`), and deterministic fuzzy company tie-breaking (`company_resolution_service.py`), enforced uninstaller backup-before-drop & third-party DB protection (`uninstall_lucid.sh`/`.ps1`), verified record-level DB parity, and compiled the updated 149-page project report PDF (`241` backend tests across `31` files + `25` E2E tests = `266` total).

---

## 5. Release 2026.11-v2.4 (Portfolio Backtesting & Official Nifty 50 / Nifty 500 TRI Comparison — Nov 29, 2026)

- **PostgreSQL Schema & Migration (`9c2d4e6f8a1b`)**: Added `benchmark_index_observations`, `security_corporate_actions`, `backtest_runs`, `backtest_equity_points`, `backtest_trades`, and `backtest_stock_contributions` (`68` domain tables / `69` PostgreSQL tables total).
- **Historical Market Data & Official TRI Benchmarks (`historical_data_service.py`)**: Added IST dynamic rolling 5-year calendar validation, ISIN/exchange resolver deduplicating NSE/BSE Dual Listings, official `niftyindices.com` **Nifty 50 TRI** & **Nifty 500 TRI** sync with strict fail-closed non-substitution of Price Index, and `yfinance` split-adjusted OHLCV + corporate action caching.
- **Deterministic Mode A Engine & Statutory Fee Versioning (`backtest_engine.py`, `transaction_costs.py`)**: Implemented whole-share (`Cash >= 0`) daily portfolio simulation, `t+1` no-look-ahead rebalancing (`buy_and_hold`, `monthly`, `quarterly`, `half_yearly`, `yearly`, `drift_threshold`), explicit ex-date cash/reinvested dividends (zero double-counting), effective-dated Oct 1, 2024 pre/post statutory charges + slippage, `<60` day annualization suppression, and fail-closed Mode B PIT gating.
- **REST API & Reports (`backend/api/v1/backtests.py`, `backtest_export.py`)**: Added 15 OpenAPI paths / 17 HTTP operations (`105` total paths / `113` ops) with user ownership enforcement (`HTTP 404` cross-user), rate limiting, ReportLab PDF export, and CSV-injection-neutralized CSV exports.
- **Frontend Backtesting Workspace & Visual Analytics (`BacktestingWorkspace.tsx`, `BacktestConfigWizard.tsx`, `BacktestResultsDashboard.tsx`, `BacktestCharts.tsx`, `HoldingsView.tsx`, `VersionComparisonModal.tsx`)**: Added 1-click **"Backtest This Portfolio"** launch flows, CSV/manual/Lucid import flows, primary ₹1,00,000 comparison card + interactive SVG charts, drawdown comparisons, monthly return heatmaps, stock contributions, cost drags, and Mode A / SEBI PaRRVA disclosures.
- **Verification**: All **250** backend tests (`32` suites, incl. 9 new backtest tests) + **28** Playwright Chromium E2E tests (`8` specs, incl. 3 new desktop/mobile backtesting workflows) = **278 automated tests passed (0 failed)**. See [BACKTESTING_IMPLEMENTATION_REPORT.md](BACKTESTING_IMPLEMENTATION_REPORT.md).
