# Lucid — Portfolio Backtesting & Nifty 50 / Nifty 500 TRI Benchmark Comparison Implementation Report

**Document Version:** 2026.11-v2.5  
**Date:** November 30, 2026  
**Module Scope:** Rolling 5-Year Historical Portfolio Backtesting, Whole-Share Execution Simulation, Official Nifty 50 TRI & Nifty 500 TRI Comparison, Effective-Dated SEBI/Exchange/DP Transaction Costs, PDF/CSV Reporting  
**Migration Head:** `b1d4e8f2a9c3` (`extend historical cost and dp schedules`, extending `9c2d4e6f8a1b`)

---

## 1. Feature Architecture Overview

The **Portfolio Backtesting & Benchmark Comparison** module enables investors using **Lucid** to import generated portfolios (directly from the dashboard or version comparison view), build custom NSE/BSE baskets via Security Master search, or upload CSV portfolios, and simulate historical performance over any window inside the dynamic **rolling 5-year calendar boundary** ending on the current `Asia/Kolkata` date.

Every backtest simultaneously simulates an identical starting INR allocation (default `₹1,00,000`) into both:
1. **Nifty 50 Total Returns Index (TRI)** (`NIFTY_50_TRI`, `TOTAL_RETURNS_INDEX`)
2. **Nifty 500 Total Returns Index (TRI)** (`NIFTY_500_TRI`, `TOTAL_RETURNS_INDEX`)

### Honest Simulation Methodology: Mode A vs. Mode B

| Mode | Identifier | Status | Methodological & Regulatory Behavior |
|---|---|---|---|
| **Mode A — Historical Basket Simulation** | `MODE_A_HISTORICAL_BASKET` | **Implemented & Active** | Evaluates today's Lucid portfolio (or custom/CSV stock weights) backward over historical market data (`t+1` rebalance execution, zero look-ahead). Explicitly displays mandatory survivorship/selection-bias & SEBI PaRRVA disclosures across UI, API, and PDF reports. |
| **Mode B — Point-in-Time Quantitative Strategy Simulation** | `MODE_B_POINT_IN_TIME` | **Gated / Fail-Closed** | Checks `FundamentalMetric` point-in-time historical snapshot depth via `check_mode_b_availability()`. Multi-year historical PIT fundamental panel depth (`>= 252` distinct observation dates) is currently unavailable in PostgreSQL; Mode B fails closed cleanly (`HTTP 422`) and **never** silently substitutes Mode A results under a Mode B label. |

---

## 2. Reused Services & Zero Duplicate Infrastructure

In strict compliance with Lucid's architecture principles (no Redis, Celery, Neo4j, or FAISS):
- **Persistence & Auth**: Reuses SQLAlchemy 2.0 + PostgreSQL 16 (`backend/database`), Alembic migrations, Argon2id/JWT user isolation (`get_current_user` in `backend/api/v1/auth.py`), and SlowAPI-style middleware rate limiting (`backend/middleware/rate_limit.py`).
- **Security Universe**: Dynamically validates tickers/ISINs against existing `Security`, `InstrumentListing`, `Company`, `Exchange`, `Sector`, and `Industry` tables (`backend/models/security.py`).
- **OHLCV Price Cache**: Extends existing `MarketPrice` & `DataSource` (`backend/models/market_data.py`) cleanly alongside new corporate action and official benchmark TRI tables.
- **Transaction Cost Engine**: Extends [`TransactionCostEngine`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/transaction_costs.py) (`IN_COST_MODEL_2026_03_01`) across 6 historical effective-dated NSE/IPFT schedules (`2021-03-01` through `NSE/FA/73061` `2026-03-01`), BSE security-group & client-facing rates (`BSE_MC_20250429_51`), historical broker DP schedules (`standard`, explicit `female_primary`, `custom_dp`, `none`, per-ISIN/settlement-day grouping), slippage modeling (`slippage_bps`), and custom brokerage profiles.
- **Existing Optimizer Compatibility**: Preserves legacy `backend/portfolio_engine/backtest.py` (`PortfolioBacktestEngine`) and `GET /api/v1/portfolios/benchmark-evaluation` untouched under `"SLSQP Optimizer Baseline"`.

---

## 3. File Modification & Creation Inventory

| Layer | File Path | Role |
|---|---|---|
| **DB Models** | [`backend/models/backtest.py`](file:///Users/ankur/Documents/MajorProject/app/backend/models/backtest.py) | 7 PostgreSQL models (`BenchmarkIndexObservation`, `SecurityCorporateAction`, `BacktestRun`, `BacktestEquityPoint`, `BacktestTrade`, `BacktestStockContribution`, `HistoricalFeeSchedule`) |
| **Migrations** | [`9c2d4e6f8a1b`](file:///Users/ankur/Documents/MajorProject/app/backend/alembic/versions/9c2d4e6f8a1b_add_portfolio_backtesting_tables.py), [`b1d4e8f2a9c3`](file:///Users/ankur/Documents/MajorProject/app/backend/alembic/versions/b1d4e8f2a9c3_extend_historical_cost_and_dp_schedules.py) | Backtesting tables + `historical_fee_schedules` GiST non-overlap constraint (`45` seeded schedules) & extended DP/IPFT/BSE columns |
| **Config & Rate Limit** | [`backend/config.py`](file:///Users/ankur/Documents/MajorProject/app/backend/config.py), [`backend/middleware/rate_limit.py`](file:///Users/ankur/Documents/MajorProject/app/backend/middleware/rate_limit.py) | Module flags (`enable_backtesting_module`, `enable_public_backtest_sharing=False`, `backtest_max_years=5`) and `POST /api/v1/backtests` rate limit (`15/60s`) |
| **Cost Engine** | [`backend/portfolio_engine/transaction_costs.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/transaction_costs.py) | Effective-dated SEBI pre/post Oct 1, 2024 statutory lookup (`as_of`), `slippage_bps`, `build_custom_broker_profile` |
| **Historical Data** | [`backend/market_data/historical_data_service.py`](file:///Users/ankur/Documents/MajorProject/app/backend/market_data/historical_data_service.py) | IST rolling 5Y validation, ISIN/exchange resolver, official `niftyindices.com` TRI fetcher, `yfinance` OHLCV + corporate actions sync |
| **Simulation Engine** | [`backend/portfolio_engine/backtest_engine.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/backtest_engine.py) | Whole-share `Cash >= 0` loop, T+1 rebalancing, split-adjusted + explicit dividend accounting, metrics & INR reconciliation |
| **PDF & CSV Exports** | [`backend/portfolio_engine/backtest_export.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/backtest_export.py) | Multi-section ReportLab PDF generator (`export_backtest_pdf`) & formula-safe CSV exporters (`sanitize_csv_cell`) |
| **REST Router** | [`backend/api/v1/backtests.py`](file:///Users/ankur/Documents/MajorProject/app/backend/api/v1/backtests.py), [`backend/api/v1/__init__.py`](file:///Users/ankur/Documents/MajorProject/app/backend/api/v1/__init__.py) | 15 API routes / 17 HTTP operations with user-level ownership checks |
| **Frontend API & Nav** | [`frontend/src/lib/api.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/lib/api.ts), [`frontend/src/lib/brand.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/lib/brand.ts), [`frontend/src/components/Navbar.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/Navbar.tsx), [`frontend/src/app/page.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/app/page.tsx) | Typed API client, `"Backtesting"` top navigation tab, landing shortcut & dashboard preload wiring |
| **Frontend CTAs & UI** | [`frontend/src/components/HoldingsView.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/HoldingsView.tsx), [`frontend/src/components/VersionComparisonModal.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/VersionComparisonModal.tsx), [`frontend/src/components/BacktestingWorkspace.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/BacktestingWorkspace.tsx), [`frontend/src/components/BacktestConfigWizard.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/BacktestConfigWizard.tsx), [`frontend/src/components/BacktestResultsDashboard.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/BacktestResultsDashboard.tsx), [`frontend/src/components/BacktestCharts.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/BacktestCharts.tsx) | 1-click **"Backtest This Portfolio"**, CSV/Manual/Lucid import wizard, interactive SVG growth/drawdown/contribution charts, heatmaps, ledger & export controls |
| **Automated Tests** | [`backend/tests/test_portfolio_backtesting_engine.py`](file:///Users/ankur/Documents/MajorProject/app/backend/tests/test_portfolio_backtesting_engine.py), [`backend/tests/test_backtest_independent_reference.py`](file:///Users/ankur/Documents/MajorProject/app/backend/tests/test_backtest_independent_reference.py), [`frontend/e2e/portfolio_backtesting.spec.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/e2e/portfolio_backtesting.spec.ts) | Backend math/API isolation suite + independent pure-Python/Decimal reference verification + full Playwright Chromium desktop & mobile E2E workflows |

---

## 4. Database Schema Extensions (PostgreSQL 16)

1. **`benchmark_index_observations`** (`10` columns): Caches official daily TRI levels for `NIFTY_50_TRI` and `NIFTY_500_TRI`, enforcing `index_type = 'TOTAL_RETURNS_INDEX'`, `is_official_tri`, `commercial_redistribution_permitted`, and unique `(index_code, trade_date)`.
2. **`security_corporate_actions`** (`9` columns): Stores ex-date cash dividend (`DIVIDEND`) and split/bonus (`SPLIT`) events indexed by `(listing_id, ex_date, action_type)`.
3. **`backtest_runs`** (`41` columns): Stores owner `user_id`, optional linked `portfolio_id`/`portfolio_version_id`, simulation parameters, execution status, `portfolio_generated_at`, JSONB metric/benchmark/cost/quality payloads, and disclosures.
4. **`backtest_equity_points`** (`13` columns): Daily time-series of `portfolio_value`, `invested_equity_value`, `cash_balance`, `portfolio_return_pct`, `portfolio_drawdown_pct`, `nifty50_tri_value`/`drawdown_pct`, and `nifty500_tri_value`/`drawdown_pct`.
5. **`backtest_trades`** (`22` columns): Full chronological ledger (`BUY`, `SELL`, `DIVIDEND`) recording `signal_date`, `execution_date`, `fee_schedule_id`, itemized statutory taxes, slippage, and `net_cash_impact`.
6. **`backtest_stock_contributions`** (`20` columns): Per-stock initial/target/ending weights, start/end prices, dividend income, transaction costs, INR P&L, and missing-date coverage.

PostgreSQL Schema Totals: **69 domain tables** (**70 tables total** including `alembic_version`), **708 domain columns**, **96 foreign keys** (including `historical_fee_schedules` with GiST `excl_hist_fee_no_overlap`).

---

## 5. Backtesting API Inventory (15 Paths / 17 Operations)

All run-specific endpoints enforce strict authenticated user ownership (`BacktestRun.user_id == current_user.user_id`, returning `HTTP 404` for unauthorized access) and prevent incomplete runs from serving partial/export payloads (`HTTP 422`).

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/backtests/metadata` | Dynamic rolling 5Y IST date bounds, presets, broker profiles, Mode A/B availability |
| `GET` | `/api/v1/backtests/import-sources` | Lists user's Lucid portfolios and immutable historical versions |
| `GET` | `/api/v1/backtests/csv-template` | Downloads sanitized `symbol,exchange,weight_pct,isin` CSV template |
| `POST` | `/api/v1/backtests/validate-import` | Validates holdings via Security Master + ISIN NSE/BSE deduplication |
| `POST` | `/api/v1/backtests/import-csv` | Parses CSV upload and returns separated `valid`, `invalid`, `inactive`, `duplicate`, `unsupported` lists |
| `POST` | `/api/v1/backtests/preflight` | Verifies historical OHLCV coverage & official Nifty 50/500 TRI availability |
| `GET` | `/api/v1/backtests` | Lists persisted backtest runs belonging to current user |
| `POST` | `/api/v1/backtests` | Creates and executes backtest run (`run_sync` or background thread) — `HTTP 201` |
| `GET` | `/api/v1/backtests/{backtest_id}` | Polls status (`preparing`, `fetching_data`, `simulating`, `completed`, `completed_with_warnings`, `failed`) |
| `DELETE` | `/api/v1/backtests/{backtest_id}` | Deletes persisted run and cascade child rows |
| `POST` | `/api/v1/backtests/{backtest_id}/cancel` | Requests cooperative cancellation during execution |
| `GET` | `/api/v1/backtests/{backtest_id}/results` | Returns normalized summary, benchmark metrics, periodic returns, costs, disclosures |
| `GET` | `/api/v1/backtests/{backtest_id}/equity-curve` | Returns daily equity, drawdown & Nifty 50/500 TRI series |
| `GET` | `/api/v1/backtests/{backtest_id}/trades` | Returns filterable trade & dividend execution ledger |
| `GET` | `/api/v1/backtests/{backtest_id}/contributions` | Returns stock & sector contribution breakdown |
| `GET` | `/api/v1/backtests/{backtest_id}/data-quality` | Returns missing-date intervals, TRI provenance & assumptions |
| `GET` | `/api/v1/backtests/{backtest_id}/export` | Exports `format=pdf\|performance_csv\|trades_csv\|contributions_csv` from persisted DB state |

### Example Request (`POST /api/v1/backtests`)
```json
{
  "title": "Lucid Core Q-Rebalance (5Y)",
  "backtest_mode": "MODE_A_HISTORICAL_BASKET",
  "source_type": "lucid_portfolio",
  "holdings": [
    {"symbol": "RELIANCE", "exchange": "NSE", "weight_pct": 25.0},
    {"symbol": "TCS", "exchange": "NSE", "weight_pct": 25.0},
    {"symbol": "HDFCBANK", "exchange": "NSE", "weight_pct": 25.0},
    {"symbol": "INFY", "exchange": "NSE", "weight_pct": 25.0}
  ],
  "initial_capital": 100000.0,
  "date_preset": "5Y",
  "rebalance_frequency": "quarterly",
  "dividend_handling": "reinvest_pro_rata",
  "include_transaction_costs": true,
  "broker_profile_id": "zerodha",
  "slippage_bps": 5.0
}
```

---

## 6. Market Data Sources, Corporate Actions & Formula Rigor

### Benchmark & Stock Data Provenance
- **Official Benchmark Benchmarks**: Synced directly from NSE Indices (`https://www.niftyindices.com/BackPage/getTotalReturnIndexString`) with session warmup against `/reports/historical-data` for `"NIFTY 50"` (`NIFTY_50_TRI`) and `"NIFTY 500"` (`NIFTY_500_TRI`), verified empirically for `1,241` trading sessions (`2021-11-29` to `2026-11-27`, `0` nulls). Price-only indexes (`^NSEI` / `^CRSLDX` via Yahoo Finance) are **never** silently substituted when TRI is unavailable.
- **Historical Stock OHLCV & Corporate Actions**: Retrieved via `yfinance` (`auto_adjust=False, actions=True`) and cached in `market_prices` and `security_corporate_actions`. In this feed, daily `Close` is already **split/bonus adjusted** (verified empirically on `RELIANCE.NS` 2:1 on `2024-10-28` and `HDFCBANK.NS` 2:1 on `2025-08-26`), while `Dividends` provides split-adjusted per-share cash distributions. Accordingly, backtesting values shares using `Close` and books dividends explicitly on ex-date without double-counting total return.
- **Licensing Disclosure**: Both public `yfinance` feeds and public `niftyindices.com` historical TRI queries carry `commercial_redistribution_permitted = False`, `is_realtime_licensed = False`, and `provider_tier = UNLICENSED_PUBLIC_DELAYED_OR_EOD`.

### Financial Mathematics & Statutory Transaction Costs
- **Execution Discipline**: Rebalance triggers computed strictly at close of trading day $t$ generate integer orders executed on next valid trading day $t+1$ (`execution_date > signal_date`, zero look-ahead). Ex-date cash dividends settle strictly against $t-1$ close shareholdings before Day-$t$ trades (zero same-day ex-date buyer capture). Cash conservation strictly enforces $\text{Cash}_t \ge 0$ by trimming buy lots prior to fee settlement. Halted/missing interior dates are valued at last known close and skipped for order execution.
- **Metrics & Annualization Guardrail**: Total Return uses `capital_basis = initial_capital` (`100,000.00`). Annualized metrics (`CAGR`, `Volatility = std(r) * sqrt(252)`, `Sharpe`, `Sortino`, `Calmar`, `Jensen Alpha`, `Tracking Error`, `Information Ratio`, `Rf = 7.0%`) return `None` with explicit notice when evaluated over `< 60` trading sessions. Per-order fee settlement enforces **`0.000000` unrounded INR reconciliation difference** (`unrounded_reconciliation_diff_inr = 0.0`, `reconciliation_diff_inr = 0.01` 2dp display rounding across 1,235 live 5Y trading days).
- **Effective-Dated Indian Statutory, Exchange & DP Schedules (`IN_COST_MODEL_2026_03_01`):**
  - `IN_EQUITY_DELIVERY_2021_03_01` (`2021-03-01`..`2022-11-30`): NSE `0.00345%` + `0.0000001%` IPFT, BSE Group A/B client-facing `0.00345%` (`Notice 20210210-42`, `0.00275%` exclusive/M/IF), Zerodha DP `₹15.93`.
  - `IN_EQUITY_DELIVERY_2022_12_01` (`2022-12-01`..`2023-03-31`): NSE `0.00345%` + `0.0000001%` IPFT, BSE Group A/B `0.00375%` (`Notice 20221109-7`), Zerodha DP `₹15.93`.
  - `IN_EQUITY_DELIVERY_2023_04_01` (`2023-04-01`..`2024-03-31`): NSE `0.00325%` (`NSE/FA/56129`) + `0.0001%` IPFT, BSE `0.00375%`, Zerodha DP `₹15.93`.
  - `IN_EQUITY_DELIVERY_2024_04_01` (`2024-04-01`..`2024-09-30`): NSE `0.00322%` (`NSE/FA/61137`) + `0.0001%` IPFT, BSE `0.00375%`, Zerodha DP `₹15.93`.
  - `IN_EQUITY_DELIVERY_2024_10_01` (`2024-10-01`..`2026-02-28`, `SEBI/HO/MRD/TPD-1/P/CIR/2024/92` & `NSE/FA/64323`): NSE `0.00297%` + `0.0001%` IPFT, BSE `0.00375%`, Zerodha DP `₹15.34` standard / `₹15.05` female primary (explicit selection only).
  - `IN_EQUITY_DELIVERY_2026_03_01` (`2026-03-01`+, `NSE/FA/73061`): NSE `0.0030699%` + `0.0000001%` IPFT (`0.00307%` combined net unchanged), BSE group-specific rates (`A/B`, exclusive, `M/MT`, `X/XT/Z`, `P/ZP` & disclosed `UNKNOWN` estimate). Full audit details in [`BACKTESTING_TRANSACTION_COST_VALIDATION_REPORT.md`](file:///Users/ankur/Documents/MajorProject/app/BACKTESTING_TRANSACTION_COST_VALIDATION_REPORT.md).

---

## 7. Application UI Captures

### Configuration Wizard & Benchmark TRI Preflight
![Backtesting Configuration Wizard](docs/screenshots/ui_backtest_config.png)

### Primary Benchmark Comparison Card & Multi-Line Growth Curve
![Backtest Results Primary Comparison & Growth Curve](docs/screenshots/ui_backtest_results.png)

### Risk Comparison Matrix & Performance Analytics
![Backtest Risk Comparison Matrix & Analytics](docs/screenshots/ui_backtest_analytics.png)

---

## 8. Test Evidence, Independent Audit & External Commercial Prerequisites

- **Live 5-Year Quantitative Verification** (`RELIANCE`, `TCS`, `HDFCBANK`, `INFY` quarterly rebalance `2021-11-29` to `2026-11-27`, `1,235` aligned sessions vs `1,241` TRI w/ 6 weekend NSE sessions reconciled): `initial_value = 100000.0`, `final_value = 105417.36`, `portfolio_ret_pct = +5.42%`, `Nifty 50 TRI = +59.14%`, `Nifty 500 TRI = +71.69%`, `total_costs_inr = 867.88` (matching ledger `trades` sum to `₹0.00`), `unrounded_reconciliation_diff_inr = 0.0`, `reconciliation_diff_inr = 0.01`. See [BACKTESTING_FINANCIAL_VALIDATION_REPORT.md](BACKTESTING_FINANCIAL_VALIDATION_REPORT.md) for the complete post-audit reconciliation and before/after comparison.
- **Automated Regression & Isolated DB Verification**:
  - **Backend Test Suite**: **259 passed, 0 failed** across **33 test files** (`59.65s`) on disposable `portfolio_test_isolated` (including all **9** tests in `backend/tests/test_portfolio_backtesting_engine.py` and **9** independent pure-Python/Decimal reference verification tests in `backend/tests/test_backtest_independent_reference.py`).
  - **Playwright Browser E2E Suite**: **28 passed, 0 failed, 0 skipped** across **8 spec files** (`1.4m`) on disposable `portfolio_e2e_isolated` (5 parallel Chromium workers; including 3 complete desktop + mobile backtesting workflows in `frontend/e2e/portfolio_backtesting.spec.ts` and updated `complete_differentiators.spec.ts`).
  - **Code Quality & Security**: ESLint `0` errors/`0` warnings, `tsc --noEmit` `0` errors, Next.js `16.4.6` production build compiled (`443ms`), `npm audit` `0` CVEs, `pip-audit` `0` known vulnerabilities, Bandit `0` High/Medium findings, `validate_documentation.py` `8/8` (`0` warnings), `validate_env.py` `5/5`, `verify_e2e.py` `12/12`.
- **External Non-Code Prerequisites for Commercial Launch**:
  1. **Licensed Commercial Market Data & NSE Indices Agreement**: Public Yahoo Finance OHLCV and `niftyindices.com` historical endpoints are unsuitable for redistributable commercial advisory SaaS without commercial NSE Data & Analytics / vendor redistribution agreements.
  2. **SEBI PaRRVA & Registered Entity Compliance**: Historical performance reporting for public Indian retail marketing must comply with SEBI's **Past Risk and Return Verification Agency (PaRRVA)** and **SEBI (Investment Advisers) Regulations, 2013** verification rules prior to commercial launch.
  3. **Mode B Multi-Year PIT Fundamentals**: Enabling historical quantitative strategy backtesting (`Mode B`) requires licensing multi-year point-in-time constituent & financial statement feeds without survivorship bias.
