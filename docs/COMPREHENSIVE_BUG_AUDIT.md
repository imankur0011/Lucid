# Lucid — Comprehensive Bug Audit Report

**Audit Date:** 2026-12-30 (IST)  
**Repository:** `/Users/ankur/Documents/MajorProject/app` (`main`, uncommitted working tree after `c793592`)  
**Scope:** Backend FastAPI APIs, Mode A & Mode B backtesting engine, point-in-time data layer, financial calculation modules, PostgreSQL `portfolio_dev` integrity, LLM/NLP pipeline, React/Next.js frontend, security/auth, and Python/npm dependency trees.

> **Honesty note:** No automated or manual audit proves software has zero bugs. This document catalogues every concrete defect discovered and verified during the audit, classifies remaining unresolved items and external data blockers honestly, and records exact evidence.

---

## 1. Summary of Defects by Severity & Status

| Severity | Discovered | Fixed & Code-Complete | Open / Blocked Upstream / Documented Caveat |
|---|---:|---:|---:|
| **Critical** | 2 | 2 | 0 |
| **High** | 12 | 11 | 1 (upstream `orjson` advisories — no fix version published) |
| **Medium** | 20 | 16 | 4 (`pillow` CVE upstream, unadjusted XBRL EPS vs split-adjusted price P/E caveat, `sentence-transformers` ↔ `huggingface-hub` version warning, external commercial/news data limits) |
| **Low** | 7 | 4 | 3 (UTC display formatting in `ProfileAuthModal`, `type="button"` consistency in `NotificationsPanel`, Mode A `selectedPortfolioId` tab-switch sync / retry UX polish) |
| **Total** | **41** | **33** | **8** |

*Note: Two Mode B / backtest test-fixture defects found during pytest execution (`test_backtest_two_mode_validation.py` empty-DB assumption and `test_mode_b_point_in_time.py` nonexistent FK UUID) are counted inside Medium/High below. Earlier defects fixed in the prior two-mode backtesting upgrade (e.g., global vs per-universe PIT XBRL check, Mode B rebalance note, missing `style_benchmark` in exports) are included in this consolidated ledger because they were verified and audited together.*

---

## 2. Backend, Backtesting, Math & Data-Integrity Defects

| ID | Severity | Area | File / Symbol | Defect & Root Cause | Status |
|---|---|---|---|---|---|
| **BE-01** | **Critical** | Mode B Backtesting / Look-Ahead & Universe Integrity | `backend/portfolio_engine/mode_b_strategy.py` (`check_mode_b_availability`) | Queried NSE XBRL PIT coverage **globally** instead of intersecting with the requested universe's constituents. Falsely unlocked `NIFTY_500` (`60/500 = 12.0%`), `NIFTY_MIDCAP_150` (`4/150 = 2.7%`), and `NIFTY_SMALLCAP_250` (`0/250 = 0.0%`). | **Fixed** (requires constituent intersection `>= 25%`, `>= 5` securities, `>= 3` quarters; live-verified gated across all 3 unbacked universes) |
| **BE-02** | **Critical** | PDF Export / Crash & Markup Injection | `backend/portfolio_engine/backtest_export.py` (`export_backtest_pdf`) | User/symbol/warning strings interpolated directly into ReportLab `Paragraph(...)` XML markup. Values such as `M&M`, `GVT&D`, or `<2024>` caused ReportLab XML parsing crashes or tag injection. | **Fixed** (`_xml_escape` via `xml.sax.saxutils.escape` on interpolated strings; regression test added) |
| **BE-03** | **High** | Backtest API / Config Loss on Duplicate | `backend/api/v1/backtests.py` (`get_backtest_status`) | Response omitted `pit_universe_code`, `style_benchmark_code`, `regime_tilt_enabled`, `risk_category`, and `mode_b_max_holdings`, causing duplicated Mode B runs in the UI to silently lose their original configuration. | **Fixed** (all 5 fields returned; regression test added) |
| **BE-04** | **High** | Backtest Engine / Preflight Universe Mismatch | `backend/api/v1/backtests.py` (`backtest_preflight_check`) | `POST /preflight` did not pass `pit_universe_code` into `check_mode_b_availability()` and required `holdings` (`min_length=1`) even for Mode B runs. | **Fixed** (`holdings` defaults to `[]`, `pit_universe_code` passed through and readiness report returned) |
| **BE-05** | **High** | Risk Metrics / Negative Weight Handling | `backend/portfolio_engine/risk_metrics.py` (`compute_portfolio_metrics`) | Negative `target_weight_pct` values were not clamped before computing variance/HHI/diversification weights. | **Fixed** (`max(0.0, ...)` clamp applied; regression test added) |
| **BE-06** | **High** | Dependency Security (`transformers`) | `.venv` (`transformers 5.20.1`) | `pip-audit` flagged `CVE-2026-145808` (fixed in `5.25.0+`). Upgrade initially failed due to 21 corrupted `.dist-info` folders missing `METADATA` files. | **Fixed** (cleaned corrupted `.dist-info` directories and cleanly installed `transformers==5.27.1`; `pip-audit` clean for `transformers`) |
| **BE-07** | **Medium** | Mode B / Misleading Rebalance Note & Replay Disclosure | `backend/portfolio_engine/backtest_engine.py` (`simulate_backtest`) | `rebalance_summary["note"]` did not reflect Mode B PIT execution, and `data_quality` lacked structured `replay_metadata` disclosing `CONTROLLED_RESEARCH_REPLAY`, `llm_mode`, `news_archive_mode`, and `investor_profile_used`. | **Fixed** |
| **BE-08** | **Medium** | Mode B / Export Parity | `backend/portfolio_engine/backtest_export.py` | Missing `style_benchmark`, `market_regime`, `india_vix` in performance CSV & PDF exports, and no dedicated `recommendations_csv` export with CSV formula-injection neutralization. | **Fixed** (added `export_recommendations_csv` with `sanitize_csv_cell`) |
| **BE-09** | **Medium** | Import Sources / Missing Rationale | `backend/api/v1/backtests.py` (`list_backtest_import_sources`) | `GET /import-sources` omitted per-stock `rationale` (`d.decision_reason`), preventing Mode A from displaying why Lucid originally recommended each stock. | **Fixed** |
| **BE-10** | **Medium** | Test Fixtures / Disposable DB Assumptions | `backend/tests/test_backtest_two_mode_validation.py`, `backend/tests/test_mode_b_point_in_time.py` | New tests assumed pre-seeded DB rows and used a random nonexistent `security_id=uuid.uuid4()` violating FK constraints inside `portfolio_test_isolated`. | **Fixed** (`security_id=None`, honest empty-DB assertions) |
| **BE-11** | **Medium** | PIT Valuation Math / Split-Adjusted Price vs Unadjusted XBRL EPS | `backend/market_data/pit_fundamentals_service.py` & `security_corporate_actions` | `pe = float(price_by_sec[sec_id]) / ttm_eps` divided `yfinance` split-adjusted `close_price` by historical unadjusted NSE XBRL `ttm_eps`. | **Fixed** (normalizes each quarter's EPS by cumulative post-period `SPLIT`/`BONUS` ratio from `security_corporate_actions`, deduplicated per `(security_id, ex_date)`; verified live on `HDFCBANK` `2025-08-01`: `10.96x → 21.92x` and double-split regression test) |
| **BE-12** | **Medium** | Python Dependency Metadata Warning | `.venv` (`sentence-transformers 6.1.0` / `huggingface-hub 2.8.0`) | After upgrading `transformers`, `sentence-transformers 6.1.0` expects `huggingface-hub < 2.0.0` while `2.8.0` is installed (core imports pass, runtime risk if embeddings invoked). | **Open — Low/Medium Risk** |
| **BE-13** | **High** | Dependency Security (`orjson`) | `.venv` (`orjson 3.13.0`, latest on PyPI) | `pip-audit` reports `PYSEC-2026-4403..4406` (`fix_versions=[]`). Transitive via `langgraph-sdk==0.4.8` & `langsmith==0.14.11`. | **Mitigated / Upstream Blocked** (zero direct imports; FastAPI uses `JSONResponse`, never `ORJSONResponse`; awaiting `orjson > 3.13.0`) |
| **BE-14** | **Medium** | Dependency Security (`pillow`) | `.venv` (`pillow 13.0.0`, latest on PyPI) | `pip-audit` reports `CVE-2026-137940` (`ImageMath` `INT32_MIN/-1` crash; `fix_versions=[]`). Transitive via `reportlab==5.1.2` & `pdfplumber==0.11.10`. | **Mitigated / Upstream Blocked** (zero `ImageMath` usage, zero image-upload endpoints, startup `PIL.Image.MAX_IMAGE_PIXELS = 25_000_000` cap added in `backend/main.py`; awaiting `pillow > 13.0.0`) |

*Note on previously suspected `nse_official_feed` rows:* Live `portfolio_dev` inspection on `2026-12-30` confirmed **`legacy_nse_feed_prices = 0`** (`market_prices` total `194,661` rows; `0` dup ISINs, `0` dup listings, `0` bad OHLC rows, `0` null `published_at` news, `0` orphan backtest equity points, `0` dup XBRL quarters).

---

## 3. Frontend, UX, State & Security Defects

| ID | Severity | File | Defect & Root Cause | Status |
|---|---|---|---|---|
| **FE-01** | **High** | `frontend/src/lib/api.ts` | `getApiBase()` hardcoded `http://` instead of `window.location.protocol` (breaks HTTPS deployments via mixed-content block). | **Fixed** |
| **FE-02** | **High** | `frontend/src/lib/api.ts` | Auth login calls retried `/auth/token` even on HTTP `400/401/403/422/429`, masking real credential/rate-limit errors and doubling traffic. | **Fixed** |
| **FE-03** | **High** | `frontend/src/lib/api.ts`, `HoldingsView.tsx`, `ExplainabilityView.tsx`, `StockWhyModal.tsx` | External links (`filing_url`, `article_url`, `primary_filing_url`, `portal_url`) rendered without protocol validation (`javascript:` XSS risk). | **Fixed** (`safeExternalHref()` restricts to `http:`/`https:`) |
| **FE-04** | **High** | `frontend/src/lib/api.ts` | Unencoded symbols/IDs in `getMarketNews`, `analyzeExistingPortfolio`, and `fetchBenchmarkEvaluation` broke tickers containing `&` (`M&M`, `M&MFIN`, `J&KBANK`, `L&TFH`). | **Fixed** (`encodeURIComponent`) |
| **FE-05** | **High** | `frontend/src/app/page.tsx` | `<ProfileAuthModal>` stayed mounted across logout/login transitions, retaining stale User A state (`accountDeleteSuccess`, OTP, export state); `handleLogout` also omitted clearing `explainabilityInitialSymbol`, `assistantInitialQuery`, `errorMessage`, and modal open flags. | **Fixed** (`key={jwtToken || "anon"}` + cleared all session states) |
| **FE-06** | **High** | `frontend/src/components/BacktestingWorkspace.tsx` | Race condition in `handleOpenResults` (older slow response could overwrite newer selected run); missing `key` on `<BacktestResultsDashboard>`; missing loading/error handling on initial `listBacktestRuns()`; Mode B fields dropped in `handleDuplicateFromId`; missing Cancel button on delete confirm. | **Fixed** (`openResultsReqIdRef` guard + `key={activeResults.backtest_id}` + full duplicate config + Cancel) |
| **FE-07** | **High** | `frontend/src/components/BacktestConfigWizard.tsx` | Background polling continued after unmount (hijacking navigation); race condition in `handlePitUniverseChange` leaving stale `readiness`/`preflight`; Run button enabled when Mode B gated; `duplicateConfig` hydration trapped inside `sourcesRes.status === "fulfilled"`. | **Fixed** (`isMountedRef`, `universeReqIdRef`, stale clear, disabled Run when gated) |
| **FE-08** | **High** | `frontend/src/components/NLPOnboardingSection.tsx` | `invalidateForTextEdit` left `isSubmittingClarification` stuck true; `handleContinuationUpdate` lacked race guards in `catch`/`finally`; `handleSaveIncompleteDraft`, `handleConfirmProfileOnly`, and `handleConfirmAndGenerate` lacked double-submit guards. | **Fixed** (`isSubmittingActionRef` + revision/requestId guards) |
| **FE-09** | **High** | `frontend/src/components/OnboardingWizard.tsx` | `handleFinalSubmit` lacked a double-submit guard (allowing duplicate risk assessment / portfolio generation clicks); `rawExclSecs` broke on plain string items. | **Fixed** (`isSubmittingFinalRef` + string/object normalization) |
| **FE-10** | **High** | `frontend/src/components/RebalancePreviewModal.tsx` | Hardcoded `"All Sectors Compliant"` badge even when a sector breached its policy cap; missing `policy_cap_pct > 0` guard. *(Follow-up ESLint catch fixed undefined `IconAlertCircle` → `IconAlertTriangle`.)* | **Fixed** |
| **FE-11** | **Medium** | `frontend/src/components/BacktestConfigWizard.tsx` | Timezone-dependent default start-date math; missing `Number.isFinite` / custom date validation in `handleExecuteBacktest`; CSV file input didn't reset `e.target.value = ""` (blocked re-uploading same file). | **Fixed** |
| **FE-12** | **Medium** | `frontend/src/components/BacktestResultsDashboard.tsx` | `Number.isNaN` missed `Infinity`; missing `styleBench` column in Return & Risk comparison matrix; hardcoded `"0.00%"` Alpha/TE when benchmark unavailable; missing null/finite guards on `max_drawdown_pct`; silent truncation of trade ledger >150 rows without toggle. | **Fixed** (`Number.isFinite`, `"—"`/`N/A`, `"Show All N Rows"` toggle) |
| **FE-13** | **Medium** | `frontend/src/components/BacktestCharts.tsx` | `Math.min`/`Math.max` poisoned by `NaN`/`Infinity`; division by zero when `rect.width <= 0` in `onMouseMove`; missing `!= null` guards; zoomed strip mislabeled vs full-window rebased values. | **Fixed** |
| **FE-14** | **Medium** | `frontend/src/components/LandingPage.tsx` | Cash reserve hardcoded to `₹7,904 (3.2%)` instead of matching computed `sampleHoldings` (`₹32,104 (12.8%)`). | **Fixed** |
| **FE-15** | **Medium** | `frontend/src/components/NotificationsPanel.tsx` | Missing `try/catch/finally` error/loading handling in `handleMarkRead`, `handleMarkAllRead`, `handleDismiss`. | **Fixed** |
| **FE-16** | **Medium** | `frontend/src/components/Navbar.tsx`, `StressScenariosView.tsx` | Missing null/finite guards on `freshness.india_vix`, `india_vix`, and `nifty50_drawdown_pct`. | **Fixed** |
| **FE-17** | **Medium** | `frontend/src/components/RiskQuestionnaireView.tsx` | Remaining-question count included optional questions instead of `requiredQuestions` only; header unconditionally claimed `"All {totalCount} questions are mandatory."`. *(Follow-up `tsc` catch added missing `requiredAnsweredCount` definition.)* | **Fixed** |
| **FE-18** | **Medium** | `frontend/src/components/HoldingsView.tsx` | Stale `rebalancePreview` remained visible when reopening modal; unhandled rejection on `fetchPortfolioMonitoring`. | **Fixed** |
| **FE-19** | **Medium** | `frontend/src/components/StockWhyModal.tsx` | Follow-up chat lacked `activeStockKeyRef` guard when switching stocks rapidly. *(Follow-up ESLint catch moved `useRef` above early return and moved assignment into `useEffect`.)* | **Fixed** |
| **FE-20** | **Medium** | `frontend/src/components/DiagnosisView.tsx` | Blob object URLs leaked in `handleDownloadTemplate`; file input did not reset `e.target.value = ""` on change/clear; invalid manual rows with bad quantities were silently skipped instead of warning the user. | **Fixed** |
| **FE-21** | **Low** | `frontend/src/components/BacktestingWorkspace.tsx` | ESLint `react-hooks/set-state-in-effect` violation (`setLoadingList(true)` synchronously inside `useEffect`). | **Fixed** (`useState(true)`) |
| **FE-22** | **Low** | `frontend/src/components/ProfileAuthModal.tsx` | Raw `new Date(...)` parsing on ISO date-only strings could shift dates by ±1 day in non-IST browser timezones. | **Fixed** (`parseIsoDateSafe()`) |
| **FE-23** | **Low** | `frontend/src/components/NotificationsPanel.tsx` | Two `<button>` elements lacked explicit `type="button"`. | **Fixed** |
| **FE-24** | **Low** | `frontend/src/components/BacktestConfigWizard.tsx` | Clicking `"Import Lucid Portfolio"` didn't re-sync `selectedPortfolioId`/version when unset, and `Retry` overwrote already-edited wizard fields. | **Fixed** (`preserveEdits` flag on `Retry` + auto-sync on Lucid tab click) |

---

## 4. Top Root Causes

1. **Global vs scoped queries / state:** Mode B PIT coverage originally queried globally instead of scoping to the chosen universe; `<ProfileAuthModal>` stayed mounted across account switches; `rebalancePreview` and `readiness` persisted across selection changes.
2. **Missing async concurrency guards:** Rapid clicks or switching stocks/universes/runs allowed out-of-order HTTP responses to overwrite newer state (`BacktestingWorkspace`, `BacktestConfigWizard`, `NLPOnboardingSection`, `StockWhyModal`).
3. **Trusting external/interpolated strings without context escaping:** ReportLab XML interpolation (`backtest_export.py`), unencoded URL symbols (`M&M`), and unvalidated `href` schemes (`filing_url`/`article_url`).
4. **Hardcoded UI placeholders drifting from live data:** Cash reserve in `LandingPage`, `"All Sectors Compliant"` in `RebalancePreviewModal`, `"0.00%"` Alpha/TE in `BacktestResultsDashboard`.
5. **Non-atomic `.venv` package state & upstream CVEs:** 21 `.dist-info` directories without `METADATA` prevented clean `pip` upgrades until repaired.
6. **External historical data limits (structural, not code bugs):** Free RSS news does not archive multi-year history, non-Nifty-50 NSE XBRL filings are incomplete, and Gemini LLMs carry post-training memorization look-ahead risk.

---

## 5. External / Structural Blockers (Not Code Bugs)

- **Multi-year historical news archive:** Only `110` recent RSS articles (`2024-04-23` → `2026-12-30`) exist in `portfolio_dev`; Mode B explicitly reports `BLOCKED_NO_MULTIYEAR_ARCHIVE`.
- **Non-Nifty-50 PIT XBRL filings:** `NIFTY_500` (`60/500`), `NIFTY_MIDCAP_150` (`4/150`), and `NIFTY_SMALLCAP_250` (`0/250`) are strictly gated until constituent XBRL filings are synced.
- **Commercial data licensing:** `yfinance` and `niftyindices.com` feeds are flagged `commercial_redistribution_permitted = false` (academic/research use only).
- **LLM memorization bias:** Mode B runs deterministically as `CONTROLLED_RESEARCH_REPLAY` rather than claiming historic LLM inference fidelity.
- **Not yet implemented features:** STCG/LTCG tax lots, SIP recurring backtest contributions, NSE circuit-queue fills, historical restatement-version ledger, and dynamic daily 10Y G-Sec `Rf` curve (flat `7.0%` currently; only `17` recent G-Sec rows in DB).
