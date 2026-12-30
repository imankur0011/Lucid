# Lucid Backtesting Architecture

**Version:** `2.0.0` (`LUCID_BT_2026_V2`)  
**Updated:** 2026-12-29

## 1. Two-Mode System Overview

Lucid exposes two strictly separated backtesting modes sharing one deterministic execution, corporate-action, fee, reconciliation, and reporting engine (`backend/portfolio_engine/backtest_engine.py`). Mode A is **never** substituted under a Mode B label.

```mermaid
flowchart TD
    UI["BacktestConfigWizard.tsx & BacktestingWorkspace.tsx"] --> API["FastAPI Router: backend/api/v1/backtests.py"]
    API --> READ["GET /readiness & POST /preflight\n(build_backtest_readiness_report)"]
    API --> EXEC["ThreadPoolExecutor (max_workers=4)\nrun_persisted_backtest_job"]

    EXEC --> MODEA["MODE_A_HISTORICAL_BASKET\nFixed Lucid / Manual / CSV weights"]
    EXEC --> MODEB["MODE_B_POINT_IN_TIME\n(Controlled Research Replay)"]

    MODEB --> UNV["index_history_service.py\nindex_constituent_history <= t"]
    MODEB --> PITF["pit_fundamentals_service.py\nreported_at <= t 15:30 IST"]
    MODEB --> REG["historical_regime_service.py\n^INDIAVIX & ^NSEI 50/200-DMA <= t"]
    MODEB --> NEWS["historical_news_provider.py\n(Optional plug-in; currently BLOCKED_NO_ARCHIVE)"]
    MODEB --> OPT["optimizer.py\nSLSQP constrained weights"]

    MODEA --> SIM["simulate_backtest() — T+1 Execution\nWhole Shares · Cash >= 0 · Dividends · Fees"]
    OPT --> SIM
    SIM --> BM["Benchmark Alignment\nNifty 50 TRI · Midcap 150 TRI · Nifty 500 TRI"]
    BM --> DB["PostgreSQL\nbacktest_runs / equity_points / trades / contributions"]
    DB --> DASH["BacktestResultsDashboard.tsx\n& PDF / CSV Exports"]
```

## 2. Database Schema (Existing Migrations Reused)

No new Alembic migration was required for this upgrade; existing migrations `9c2d4e6f8a1b`, `b1d4e8f2a9c3`, and `c2e5f9a3d1b7` already provide:

| Table | Purpose | Temporal Key / Guard |
|---|---|---|
| `benchmark_index_observations` | Official NSE TRI (`NIFTY_50_TRI`, `NIFTY_MIDCAP_150_TRI`, `NIFTY_500_TRI`, `NIFTY_SMALLCAP_250_TRI`) & Yahoo PRI series | `UNIQUE (index_code, index_type, index_date)` |
| `security_corporate_actions` | Dividends and split/bonus ratios | `UNIQUE (listing_id, action_type, ex_date)` |
| `historical_fee_schedules` | Effective-dated statutory, NSE/BSE, IPFT, SEBI, stamp, GST, and DP fee tariffs | `effective_from` .. `effective_until` |
| `index_constituent_history` | Historical index membership spells (`NIFTY_50` verified 2021–2026; others `official_snapshot`) | `effective_from` .. `effective_until` |
| `fundamental_metrics` | Quarterly NSE XBRL filings (`nse_xbrl_pit_filings`) and Yahoo snapshot metrics | `period_end_date` + **`reported_at`** (IST filing timestamp) |
| `economic_observations` | Daily `INDIA_VIX` (`^INDIAVIX`) & macro indicators | `observation_date` |
| `market_news_articles` & `news_article_securities` | Timestamped RSS news items linked to securities | `published_at`, `retrieved_at` |
| `backtest_runs` | Job config, status lifecycle, `replay_metadata`, disclosures, JSONB summaries | `backtest_id`, `user_id`, `idempotency_key` |
| `backtest_equity_points` | Daily portfolio, cash, Nifty 50/500 TRI, style peer, drawdown, regime & VIX | `trade_date` |
| `backtest_trades` | Signal/execution dates, gross INR, itemized Indian fees, dividend events | `signal_date`, `execution_date` |
| `backtest_stock_contributions` | Per-stock & sector P&L attribution, observation coverage | `symbol`, `history_status` |

## 3. REST API Contracts (`/api/v1/backtests`)

| Endpoint | Method | Purpose |
|---|---|---|
| `/metadata` | GET | Rolling 5Y IST bounds, broker profiles, DP options, Mode A/B readiness, PIT universes |
| `/readiness` | GET | Live 8-row DB readiness report (`backtest_mode`, `pit_universe_code`, date preset/range) |
| `/import-sources` | GET | User-owned Lucid portfolios/versions with holdings, weights, and `rationale` |
| `/csv-template` | GET | Sample import CSV download |
| `/validate-import` | POST | Server-side NSE/BSE/ISIN validation & deduplication |
| `/import-csv` | POST | CSV upload (<= 2 MB, <= 100 holdings) + dynamic validation |
| `/preflight` | POST | Date validation, Mode B universe-specific gating, security coverage, TRI check & `readiness_report` |
| `` | POST | Creates persisted `BacktestRun` (idempotency-deduplicated), executes async (`run_sync=false`) or sync |
| `` | GET | Lists authenticated user's saved runs |
| `/{backtest_id}` | GET | Job status & configuration snapshot |
| `/{backtest_id}/results` | GET | Metrics, benchmarks, `replay_metadata`, `allocation_snapshots`, `disclosures` |
| `/{backtest_id}/equity-curve` | GET | Daily equity, drawdown, style peer, regime & VIX points |
| `/{backtest_id}/trades` | GET | Chronological buy/sell/dividend ledger with itemized fees |
| `/{backtest_id}/contributions` | GET | Stock & sector P&L attribution and observation counts |
| `/{backtest_id}/data-quality` | GET | Provenance, warnings, assumptions, and limitations |
| `/{backtest_id}/export?format=...` | GET | `pdf`, `performance_csv`, `trades_csv`, `contributions_csv`, `recommendations_csv` |
| `/{backtest_id}/cancel` | POST | Cancels active job cleanly |
| `/{backtest_id}` | DELETE | Removes run without affecting portfolios or market data |

## 4. Async Execution, Safety & Multi-Tenant Isolation

- Jobs run on a bounded `ThreadPoolExecutor(max_workers=4, thread_name_prefix="lucid-backtest")` — no Redis/Celery required.
- Rapid duplicate requests share a SHA-256 `idempotency_key` covering user, mode, universe, dates, capital, costs, and holdings.
- Ownership is enforced on every read/export/cancel/delete endpoint via `_get_owned_backtest(db, backtest_id, current_user)`.
- On exception, partial rows in `backtest_equity_points`, `backtest_trades`, and `backtest_stock_contributions` are deleted before marking `status="failed"`.
- All CSV string cells pass through `sanitize_csv_cell()` to neutralize spreadsheet formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`).
