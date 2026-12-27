# Lucid — Codebase Navigation Guide

> A plain-English map of the Lucid repository so any developer or project evaluator can open the right file, understand why it exists, and trace any user-facing feature from the browser button to PostgreSQL.

## 1. Repository Structure (Actual Layout)

```text
app/
├── backend/                          FastAPI REST API, LangGraph AI pipeline & quant engine
│   ├── main.py                       Backend startup entry point, CORS & router wiring
│   ├── config.py                     Environment settings (DB URL, Gemini model, sync timings)
│   ├── api/v1/                       HTTP routes called by the frontend & Postman
│   ├── agent/                        13-node sequential LangGraph workflow & prompt registry
│   ├── auth/                         Argon2id password hashing, JWT tokens & user dependencies
│   ├── database/                     SQLAlchemy engine, SessionLocal & DB health helpers
│   ├── diagnosis/                    Existing Demat portfolio import (CAS PDF/CSV) & analysis
│   ├── market_data/                  NSE/BSE sync, yfinance prices, TRI benchmarks & freshness
│   ├── middleware/                   Security headers, request IDs & rate limiting
│   ├── models/                       SQLAlchemy ORM models mapping to 72 PostgreSQL tables
│   ├── portfolio_engine/             NLP extraction, screening, SLSQP math, backtesting & chat
│   ├── schemas/                      Pydantic request/response validation schemas
│   ├── seed/                         Reference seeders (risk quiz, macro baselines, demo user)
│   ├── services/                     Schedulers, LLM governance, news RSS & broker export
│   ├── alembic/                      Database migration environment & versioned scripts
│   └── tests/                        Pytest unit, integration, NLP, agent & security tests
│
├── frontend/                         Next.js 16 + React 19 + TypeScript web interface
│   ├── src/app/                      App Router layout, main page & global Tailwind styles
│   ├── src/components/               Reusable UI screens, modals, charts & icons
│   ├── src/lib/                      API client (`api.ts`), brand formatting & broker handoff
│   └── e2e/                          Playwright end-to-end browser tests & setup hooks
│
├── broker_app/                       Standalone FastAPI external broker simulator (:4000)
│   ├── main.py                       Broker simulator API & static host
│   ├── importer.py                   Parses exported Lucid CSV/JSON baskets
│   └── static/                       HTML, CSS & JS UI for the external simulator
│
├── database/                         PostgreSQL creation, backup/restore & reference seeding
├── portfolio_database_design_package/ SQL design blueprints & standalone schema validator
├── scripts/                          Bootstrap, data sync, PDF/diagram builders & validators
├── postman/ & docs/postman/          Postman v2.1 API collection (141 requests) & guide
├── docs/                             Technical guides, diagrams, catalogs & coverage reports
├── presentation/ & report/           LaTeX Beamer slide decks & academic report sources
├── .github/workflows/ci.yml          GitHub Actions CI checks
├── alembic.ini                       Alembic migration configuration
├── .env.example                      Safe environment variable template (no real secrets)
└── start_lucid.{sh,ps1}, stop_*, bootstrap_*, status_*, logs_*, uninstall_*
```

## 2. Key Application Entry Points

| Entry Point | Actual File |
|---|---|
| **One-command app startup** | `start_lucid.sh` (macOS/Linux) / `start_lucid.ps1` (Windows) |
| **Backend API startup** | `backend/main.py` (`app = FastAPI(...)`, port `8000`) |
| **Frontend app startup** | `frontend/src/app/layout.tsx` & `frontend/src/app/page.tsx` (port `3000`) |
| **External broker simulator** | `broker_app/main.py` (port `4000`) |
| **API router aggregation** | `backend/api/v1/__init__.py` |
| **Database session & engine** | `backend/database/__init__.py` & `backend/database/session.py` |
| **NLP extraction entry point** | `backend/api/v1/profile.py` → `backend/portfolio_engine/nlp_profile_extractor.py` |
| **LangGraph workflow entry point** | `backend/agent/graph.py` (`create_portfolio_graph(db)`) |
| **Stock universe sync entry point** | `backend/market_data/exchange_universe_sync.py` & `backend/services/market_data_scheduler.py` |
| **Stock filtering entry point** | `backend/portfolio_engine/candidate_selection.py` (`CandidateUniverseSelector`) |
| **Portfolio generation entry point** | `backend/api/v1/portfolios.py` → `backend/agent/graph.py` |
| **Optimization entry point** | `backend/portfolio_engine/optimizer.py` (SciPy SLSQP) |
| **Backtesting entry point** | `backend/api/v1/backtests.py` → `backend/portfolio_engine/backtest_engine.py` |
| **Test execution** | `pytest` (`backend/tests/`), `npx playwright test` (`frontend/e2e/`) |
| **Code doc coverage check** | `python3 scripts/validate_code_documentation.py` |

## 3. How to Trace a User Feature End to End

### A. "Analyze My Requirements" (NLP Onboarding)
1. Open `frontend/src/components/NLPOnboardingSection.tsx` and locate `handleAnalyzeReplacement`.
2. Follow the API call in `frontend/src/lib/api.ts` (`extractProfileFromText`).
3. Open `backend/api/v1/profile.py` (`POST /api/v1/profile/extract-from-text`).
4. Trace `extract_investor_profile_nlp()` in `backend/portfolio_engine/nlp_profile_extractor.py`.
5. Check regex/normalizer rules in `backend/portfolio_engine/nlp_normalizers.py`, risk/completeness checks in `backend/portfolio_engine/nlp_suitability_engine.py`, and the Gemini system prompt `nlp_profile_extractor` in `backend/agent/prompts.py`.

### B. Stock Filtering (`2,637` → `6–20` Stocks)
1. Open `suitability_check_node()` in `backend/agent/nodes.py`.
2. Follow `CandidateUniverseSelector.select_eligible_candidates()` and `rank_and_select_candidates()` in `backend/portfolio_engine/candidate_selection.py`.
3. Inspect DB tables in `backend/models/` (`companies`, `securities`, `instrument_listings`, `market_prices`, `fundamental_metrics`).

### C. Portfolio Optimization & Whole Shares
1. Open `deterministic_optimizer_node()` in `backend/agent/nodes.py`.
2. Follow `backend/portfolio_engine/optimizer.py` (SLSQP objective, stock/sector caps) and `backend/portfolio_engine/allocation_rounding.py` (integer share floor + residual cash).
3. Inspect post-optimizer verification in `critic_final_validation_node()` (`backend/agent/nodes.py`) and `backend/portfolio_engine/validators.py`.

### D. Historical Backtesting & Benchmarks
1. Open `frontend/src/components/BacktestConfigWizard.tsx` and `BacktestResultsDashboard.tsx`.
2. Follow API helpers in `frontend/src/lib/api.ts` → `backend/api/v1/backtests.py`.
3. Trace daily simulation, rebalancing, and TRI benchmark alignment in `backend/portfolio_engine/backtest_engine.py`, `backend/market_data/historical_data_service.py`, and `backend/portfolio_engine/transaction_costs.py`.

## 4. Related Documentation
- Non-commentable JSON, lockfiles & assets: [`docs/CODEBASE_FILE_CATALOG.md`](CODEBASE_FILE_CATALOG.md)
- Searchable file & function index: [`docs/FUNCTION_AND_FILE_INDEX.md`](FUNCTION_AND_FILE_INDEX.md)
- Automated documentation coverage report: [`docs/CODE_DOCUMENTATION_COVERAGE_REPORT.md`](CODE_DOCUMENTATION_COVERAGE_REPORT.md)
- Plain-English recommendation walkthrough: [`LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md`](../LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md)
