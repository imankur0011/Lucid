# Lucid — Bug Fix Changelog

**Date:** 2026-12-30 (IST)  
**Scope:** All source, test, and environment fixes applied since commit `c793592` (`24` modified tracked files, `1,627` insertions, `395` deletions, plus `2` new Python files and `6+7` docs).

---

## 1. Backend & Engine Fixes

| File | Bug ID(s) | Change Summary |
|---|---|---|
| `backend/portfolio_engine/mode_b_strategy.py` | **BE-01** | Scoped NSE XBRL PIT coverage checks strictly to the selected universe's constituent intersection (`>= 25%`, `>= 5` securities, `>= 3` quarters), added `build_backtest_readiness_report()` (8 live PostgreSQL-backed rows), disclosed news/LLM memorization limits, and persisted `selection_details` inside `pit_metadata`. |
| `backend/market_data/historical_news_provider.py` *(new)* | **BE-01 / Audit** | Added provider-independent `HistoricalNewsProvider`, `NullLicensedNewsArchiveProvider`, and `PostgresHistoricalNewsProvider` enforcing `published_at <= cutoff_dt` (plus optional `retrieved_at <= cutoff_dt`) and returning honest `BLOCKED_NO_MULTIYEAR_ARCHIVE` status when sparse. |
| `backend/portfolio_engine/backtest_engine.py` | **BE-07** | Fixed `rebalance_summary["note"]` for Mode B, added structured `replay_metadata` (`CONTROLLED_RESEARCH_REPLAY`, `llm_mode`, `news_archive_mode`, `investor_profile_used`), and attached `style_benchmark` provenance inside `benchmark_sources`. |
| `backend/portfolio_engine/backtest_export.py` | **BE-02, BE-08** | Added `_xml_escape` (`xml.sax.saxutils.escape`) on every interpolated string inside ReportLab `Paragraph(...)` calls (eliminates XML crash/injection on `M&M`, `GVT&D`, `<2024>`), added `style_benchmark`, `market_regime`, and `india_vix` to performance CSV & PDF exports, and added `export_recommendations_csv()` with `sanitize_csv_cell`. |
| `backend/api/v1/backtests.py` | **BE-03, BE-04, BE-09** | Added `GET /api/v1/backtests/readiness`; fixed `POST /preflight` to accept `holdings=[]` for Mode B and pass `pit_universe_code`; added `rationale` to `GET /import-sources`; added `pit_universe_code`, `style_benchmark_code`, `regime_tilt_enabled`, `risk_category`, and `mode_b_max_holdings` to `get_backtest_status()`. |
| `backend/portfolio_engine/risk_metrics.py` | **BE-05** | Clamped negative `target_weight_pct` inputs with `max(0.0, ...)` inside `compute_portfolio_metrics()` to prevent negative-weight distortion of HHI/variance/diversification metrics. |
| `.venv` environment | **BE-06** | Removed 21 corrupted `.dist-info` directories missing `METADATA` files and cleanly upgraded `transformers` `5.20.1 → 5.27.1` (resolves `CVE-2026-145808`). Verified core imports (`transformers 5.27.1`, `numpy 2.6.0`, `pydantic 2.14.4`). |

---

## 2. Frontend Fixes

| File | Bug ID(s) | Change Summary |
|---|---|---|
| `frontend/src/lib/api.ts` | **FE-01, FE-02, FE-03, FE-04** | Switched `getApiBase()` to `window.location.protocol`; stopped retrying `/auth/token` on HTTP `400/401/403/422/429`; added `safeExternalHref()` allowing strictly `http:`/`https:`; added `encodeURIComponent` in `getMarketNews`, `analyzeExistingPortfolio`, and `fetchBenchmarkEvaluation`; added `rationale` and `BacktestReadinessReport` / `pit_metadata` types. |
| `frontend/src/app/page.tsx` | **FE-05** | Passed `key={jwtToken || "anon"}` to `<ProfileAuthModal>` so all account-scoped modal state unmounts cleanly on logout/switch; extended `handleLogout` to clear `explainabilityInitialSymbol`, `assistantInitialQuery`, `errorMessage`, `isAuthModalOpen`, `isCompareModalOpen`, and `isStockWhyModalOpen`. |
| `frontend/src/components/BacktestingWorkspace.tsx` | **FE-06, FE-21** | Added `openResultsReqIdRef` race guard in `handleOpenResults`; initialized `loadingList` as `true` (fixed ESLint `react-hooks/set-state-in-effect`) with error handling; preserved full Mode B & portfolio fields in `handleDuplicateFromId`; added `key={activeResults.backtest_id}` on `<BacktestResultsDashboard>`; added Cancel button on delete confirm. |
| `frontend/src/components/BacktestConfigWizard.tsx` | **FE-07, FE-11** | Added `isMountedRef` guard preventing post-unmount polling navigation hijacks; added `universeReqIdRef` race guard and cleared stale `readiness`/`preflight` in `handlePitUniverseChange`; timezone-safe YMD subtraction for default start date; custom date & `Number.isFinite` validation in `handleExecuteBacktest`; reset CSV `<input>` `e.target.value = ""`; moved `duplicateConfig` hydration outside `sourcesRes.status === "fulfilled"`; disabled Run button when Mode B is gated. |
| `frontend/src/components/BacktestResultsDashboard.tsx` | **FE-12** | Switched `fmtInr`/`fmtPct` from `Number.isNaN` to `!Number.isFinite`; added `styleBench` column to Return & Risk comparison matrix; replaced hardcoded `"0.00%"` Alpha/TE with `"—"` / `"0.00% / N/A"` when unavailable; added null/finite guards on `max_drawdown_pct`; added `"Show All N Rows"` toggle and truncation notice for >150 trade ledger rows. |
| `frontend/src/components/BacktestCharts.tsx` | **FE-13** | Filtered non-finite points before `Math.min`/`Math.max`; guarded `rect.width <= 0` in `onMouseMove`; added `!= null` guards; labeled zoomed strip `"Window-rebased (win): "`. |
| `frontend/src/components/NLPOnboardingSection.tsx` | **FE-08** | Reset `isSubmittingClarification(false)` inside `invalidateForTextEdit`, `handleQuickPromptClick`, and `handleResetAnalysis`; guarded `handleContinuationUpdate`'s `catch`/`finally` with `activeRequestIdRef`/`inputRevisionRef`; added `isSubmittingActionRef` double-submit guard to `handleSaveIncompleteDraft`, `handleConfirmProfileOnly`, and `handleConfirmAndGenerate`. |
| `frontend/src/components/OnboardingWizard.tsx` | **FE-09** | Added `isSubmittingFinalRef` / `isSubmittingFinal` double-submit guard in `handleFinalSubmit` (disabled submit button while submitting); normalized `rawExclSecs` to accept plain strings as well as objects. |
| `frontend/src/components/DiagnosisView.tsx` | **FE-20** | Added deferred `URL.revokeObjectURL(url)` in both `handleDownloadTemplate` branches; rejected invalid/incomplete manual holding rows with explicit error messages instead of silently skipping them; cleared `e.target.value = ""` on upload and Clear button. |
| `frontend/src/components/RebalancePreviewModal.tsx` | **FE-10** | Replaced hardcoded `"All Sectors Compliant"` with `sectorSummary.every(s => s.within_limit)` check (using `IconAlertTriangle`, fixing undefined `IconAlertCircle` ESLint error) and guarded `policy_cap_pct > 0`. |
| `frontend/src/components/RiskQuestionnaireView.tsx` | **FE-17** | Added `requiredAnsweredCount` (fixing `TS2304`), updated remaining-count alert to count required questions only, and made the mandatory-questions header conditional on `requiredQuestions.length === totalCount`. |
| `frontend/src/components/StockWhyModal.tsx` | **FE-19** | Moved `activeStockKeyRef` above early return and synced it via `useEffect` (fixing ESLint `rules-of-hooks` & `react-hooks/refs`), guarding `handleSendChat` against stale stock responses; wrapped external links with `safeExternalHref`. |
| `frontend/src/components/HoldingsView.tsx` | **FE-03, FE-18** | Cleared stale `rebalancePreview` before opening modal; wrapped `filing_url` and `article_url` with `safeExternalHref`; added `.catch(() => {})` on `fetchPortfolioMonitoring`. |
| `frontend/src/components/ExplainabilityView.tsx` | **FE-03** | Wrapped `filing_url` with `safeExternalHref`. |
| `frontend/src/components/LandingPage.tsx` | **FE-14** | Computed displayed cash reserve dynamically from `sampleHoldings` (`₹32,104 (12.8%)`) instead of hardcoded `₹7,904 (3.2%)`. |
| `frontend/src/components/NotificationsPanel.tsx` | **FE-15** | Added `try/catch/finally` error/loading handling to `handleMarkRead`, `handleMarkAllRead`, and `handleDismiss`. |
| `frontend/src/components/Navbar.tsx` | **FE-16** | Added null/finite guard on `freshness.india_vix`. |
| `frontend/src/components/StressScenariosView.tsx` | **FE-16** | Added null/finite guards on `india_vix` and `nifty50_drawdown_pct`. |

---

## 3. Regression Test Additions

| File | Tests Added / Fixed |
|---|---|
| `backend/tests/test_backtest_two_mode_validation.py` *(new, 7 tests total)* | Added 4 two-mode/anti-bias/reconciliation/sanitization tests plus 3 bug-fix regression tests: `test_pdf_export_escapes_xml_special_characters`, `test_get_backtest_status_preserves_mode_b_configuration`, `test_compute_portfolio_metrics_clamps_negative_weights_without_nan`. |
| `backend/tests/test_mode_b_point_in_time.py` | Added unbacked `NIFTY_SMALLCAP_250` gating assertion, fixed nonexistent FK UUID (`security_id=None`), and added `test_be11_pit_pe_adjusts_unadjusted_xbrl_eps_for_post_period_splits`. |
| `backend/market_data/pit_fundamentals_service.py` | **BE-11:** Normalizes unadjusted XBRL quarterly `EPS` by cumulative post-period `SPLIT`/`BONUS` ratios from `security_corporate_actions` (deduped by `(security_id, ex_date)` across dual listings) and returns `eps_split_adjusted` / `pe_basis`. |
| `backend/main.py` | **BE-14 defense-in-depth:** Sets `PIL.Image.MAX_IMAGE_PIXELS = 25_000_000` at startup while awaiting upstream `pillow > 13.0.0`. |
| `frontend/src/components/BacktestConfigWizard.tsx` | **FE-24:** Added `preserveEdits` mode on `Retry` button so transient retries preserve user edits, and synced `selectedPortfolioId`/`selectedVersionId`/empty holdings when returning to the `"Import Lucid Portfolio"` tab. |
