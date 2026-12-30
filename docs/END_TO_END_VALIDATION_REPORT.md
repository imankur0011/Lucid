# Lucid — End-to-End Validation Report

**Validation Date:** 2026-12-30 (IST)  
**Environment:** macOS, Python `.venv` (`3.14`), PostgreSQL `127.0.0.1:5432` (`portfolio_dev` live + `portfolio_test_isolated` disposable test DB), Node.js / Next.js `16.4.6` (Turbopack).

---

## 1. Automated Backend & Static Gates

| Check / Suite | Command | Result |
|---|---|---|
| **Baseline Full Backend Suite (pre-final-edits)** | `.venv/bin/pytest backend/tests/ --tb=short -q` | **`368 passed, 0 failed, 0 skipped, 98 warnings`** in `1335.17s` (`43` `test_*.py` files) |
| **Targeted Backend Regression Suites (post-fix)** | `pytest` on 9 suites (`test_backtest_two_mode_validation.py`, `test_mode_b_point_in_time.py`, `test_backtest_independent_reference.py`, `test_backtest_transaction_cost_audit.py`, `test_portfolio_backtesting_engine.py`, `test_independent_math_and_llm_ops.py`, `test_auth_and_security.py`, `test_portfolio_engine.py`, `test_production_audit_regressions.py`) | **`72 passed, 0 failed, 0 skipped`** *(initial run caught 1 fixture attribute mismatch in newly added `test_pdf_export_escapes_xml_special_characters`; fixed and re-run `7 passed in 0.14s`)* |
| **Python Bytecode Compilation** | `.venv/bin/python -m py_compile ...` (8 edited/new `.py` files) | **Passed** (`exit 0`) |
| **AST Documentation Coverage** | `.venv/bin/python scripts/validate_code_documentation.py` | **`100.0%`** (`252/252` files, `1,816/1,816` funcs/classes/methods) |
| **Frontend ESLint** | `npm run lint` | **Passed** (`0` errors, `0` warnings) |
| **Frontend TypeScript** | `npx tsc --noEmit` | **Passed** (`0` errors) |
| **Frontend Clean Production Build** | `rm -rf .next && npm run build` | **Passed** (`Next.js 16.4.6`, static prerender `/` & `/_not-found` in `13s`) |
| **Frontend Security Audit** | `npm audit` | **`0` vulnerabilities** (`441` packages) |
| **Python Security Audit** | `.venv/bin/pip-audit --progress-spinner off` | **`9` entries / `2` packages** (`orjson 3.13.0`, `pillow 13.0.0`, no upstream fixes yet); `transformers` `CVE-2026-145808` **resolved** (`5.27.1`) |

> **Honest test disclosure:** Full 43-file backend pytest (`371` total tests including the `3` new regression tests) was **not** re-run in full after the final batch of edits — `72` targeted tests were executed post-fix, and `299` unchanged backend tests remain validated at the pre-fix baseline (`368 passed`). Playwright browser E2E specs were **not** re-run in this session.

---

## 2. Live Runtime & API Smoke Verification (`2026-12-30`)

Both daemons were restarted cleanly after all code edits (`:8000` FastAPI/uvicorn, `:3000` Next.js production server):

| Endpoint / Check | HTTP / Output | Verified Result |
|---|---|---|
| `GET http://127.0.0.1:8000/health` | `200 OK` | `api: "up"`, `database: "healthy"` (`portfolio_dev`, `72` tables), `llm_provider: "gemini"`, `llm_model: "gemini-helium"`, `llm_thinking_level: "HIGH"`, `circuit_state: "CLOSED"` |
| `GET http://127.0.0.1:3000/` | `200 OK` | Fresh production build served |
| OpenAPI backtest inventory | `16` routes | All 16 `/api/v1/backtests*` routes registered incl. `/readiness`, `/preflight`, `/export` |
| `GET /api/v1/backtests/readiness?pit_universe_code=NIFTY_50` | `200 OK` | `mode_b_available: True` (`57/58`, `98.3%`, `27` XBRL quarters, `743d` official TRI per benchmark) |
| `GET /api/v1/backtests/readiness?pit_universe_code=NIFTY_500` | `200 OK` | `mode_b_available: False` (`60/500 = 12.0% < 25%` gated honestly) |
| `GET /api/v1/backtests/readiness?pit_universe_code=NIFTY_MIDCAP_150` | `200 OK` | `mode_b_available: False` (`4/150` securities gated honestly) |
| `GET /api/v1/backtests/readiness?pit_universe_code=NIFTY_SMALLCAP_250` | `200 OK` | `mode_b_available: False` (`0/250` securities gated honestly) |
| `GET /api/v1/backtests/308f77c7-84b3-4eb0-af17-8b713871dcd2` | `200 OK` | Returns `pit_universe_code: "NIFTY_50"`, `style_benchmark_code: "NIFTY_MIDCAP_150"`, `regime_tilt_enabled: True`, `risk_category: "moderate"`, `mode_b_max_holdings: 9` |
| `GET /api/v1/backtests/{id}/export?format=pdf` | `200 OK` | Valid `%PDF-`, `80,913` bytes |
| `GET /api/v1/backtests/{id}/export?format=recommendations_csv` | `200 OK` | `42,578` bytes, `173` lines |

---

## 3. Live PostgreSQL `portfolio_dev` Integrity Snapshot (`2026-12-30`)

- **Alembic revision:** `d3f7a1b9e2c4` (head; clean migration verified from scratch in `portfolio_test_isolated` during pytest).
- **Schema tables:** `72` tables in `public`.
- **Core row counts:** `securities = 2,676`, `market_prices = 194,661`, `fundamentals = 35,142`, `benchmark_index_observations = 9,453`, `market_news_articles = 110`, `backtest_runs = 4`.
- **Legacy cleanup:** `legacy_nse_feed_prices = 0`.
- **Integrity anomalies:** `0` duplicate ISINs, `0` duplicate listings, `0` bad OHLC rows, `0` null `published_at` news, `0` orphan backtest equity points, `0` duplicate XBRL quarters.

---

## 4. Mode A & Mode B Live 3-Year Historical Data Validation

Both modes were executed end-to-end against `portfolio_dev` (`2023-12-29` → `2026-12-29`, `₹1,00,000`, quarterly rebalance, Zerodha + `5 bps` slippage + DP fees, official NSE TRI):
- **Mode A (Saved 10-stock portfolio):** Final `₹1,21,441.22` (`+21.44%`, CAGR `+6.69%`, Sharpe `−0.02`, `reconciliation_diff_inr = 0.0`).
- **Mode B (PIT `NIFTY_50` replay):** Final `₹1,28,251.72` (`+28.25%`, CAGR `+8.65%`, Sharpe `0.11`, `168` trades, `12` rebalances, `₹7,270.60` div, `₹2,946.28` fees, `reconciliation_diff_inr = 0.0`).
- **Official NSE TRI benchmarks:** `NIFTY_50_TRI` `+20.36%`, `NIFTY_MIDCAP_150_TRI` `+33.10%`, `NIFTY_500_TRI` `+25.23%`.

See [BACKTESTING_TEST_AND_VALIDATION_REPORT.md](file:///Users/ankur/Documents/MajorProject/app/docs/BACKTESTING_TEST_AND_VALIDATION_REPORT.md) and [FINANCIAL_CALCULATION_VALIDATION.md](file:///Users/ankur/Documents/MajorProject/app/docs/FINANCIAL_CALCULATION_VALIDATION.md) for full details.
