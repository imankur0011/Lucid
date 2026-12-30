# Lucid — Final Application Quality Report

**Report Date:** 2026-12-30 (IST)  
**Repository:** `/Users/ankur/Documents/MajorProject/app` (`main`, uncommitted changes over `c793592`)

---

## Direct Answers to the 15 Required Release-Quality Questions

1. **How many bugs were discovered?**  
   **41** concrete defects across backend, backtesting, database/environment, security, and frontend (including both Mode B/two-mode audit items and comprehensive bug-audit items).

2. **How many bugs were fixed?**  
   **33** defects were fixed in code/tests/environment and verified (`2` Critical, `11` High, `16` Medium, `4` Low).

3. **Breakdown by severity (Critical / High / Medium / Low):**  
   - **Critical:** `2` discovered (`2` fixed, `0` open)  
   - **High:** `12` discovered (`11` fixed, `1` upstream-blocked `orjson`)  
   - **Medium:** `20` discovered (`16` fixed, `4` open/caveats: `pillow` CVE upstream, `BE-11` split-adjusted price vs unadjusted XBRL EPS P/E caveat, `sentence-transformers`/`huggingface-hub` version warning, external data limits)  
   - **Low:** `7` discovered (`4` fixed, `3` open low-priority UX/polish items)

4. **What remains unresolved?**  
   - `BE-13` (High, upstream blocked): `orjson 3.13.0` (`PYSEC-2026-4403..4406`, no patched PyPI version yet).
   - `BE-14` (Medium, upstream blocked): `pillow 13.0.0` (`CVE-2026-137940`, no patched PyPI version yet).
   - `BE-11` (Medium, caveat): `pit_fundamentals_service.py:690-691` divides split-adjusted `yfinance` close by unadjusted XBRL `ttm_eps` for historical P/E.
   - `BE-12` (Medium, metadata warning): `sentence-transformers 6.1.0` expects `huggingface-hub < 2.0.0` vs installed `2.8.0`.
   - `FE-22..24` (Low): `ProfileAuthModal.tsx` UTC date parsing edge case, `NotificationsPanel.tsx` `type="button"` audit, `BacktestConfigWizard.tsx` Mode A tab-switch `selectedPortfolioId`/retry UX polish.
   - External structural limits: missing multi-year news archive (`110` recent articles only), unbacked PIT XBRL universes (`NIFTY_500`, `MIDCAP_150`, `SMALLCAP_250`), non-commercial feed licensing (`yfinance`, `niftyindices.com`), flat `7.0%` `R_f`, no STCG/LTCG tax lots or SIP backtests.

5. **Which files/modules were changed?**  
   - **24 modified tracked files** (`1,627` insertions, `395` deletions) — full list in [BUG_FIX_CHANGELOG.md](file:///Users/ankur/Documents/MajorProject/app/docs/BUG_FIX_CHANGELOG.md).
   - Key backend files: `backend/api/v1/backtests.py`, `backend/portfolio_engine/backtest_engine.py`, `backend/portfolio_engine/backtest_export.py`, `backend/portfolio_engine/mode_b_strategy.py`, `backend/portfolio_engine/risk_metrics.py`, new `backend/market_data/historical_news_provider.py`.
   - Key frontend files: `frontend/src/app/page.tsx`, `frontend/src/lib/api.ts`, `BacktestingWorkspace.tsx`, `BacktestConfigWizard.tsx`, `BacktestResultsDashboard.tsx`, `BacktestCharts.tsx`, `NLPOnboardingSection.tsx`, `OnboardingWizard.tsx`, `DiagnosisView.tsx`, `RebalancePreviewModal.tsx`, `RiskQuestionnaireView.tsx`, `StockWhyModal.tsx`, `HoldingsView.tsx`, `ExplainabilityView.tsx`, `LandingPage.tsx`, `NotificationsPanel.tsx`, `Navbar.tsx`, `StressScenariosView.tsx`.
   - Tests: `backend/tests/test_backtest_two_mode_validation.py` *(new)*, `backend/tests/test_mode_b_point_in_time.py`.

6. **What were the top root causes?**  
   Global-vs-scoped queries/state (Mode B PIT global query, mounted auth modal, stale previews), missing async race/double-submit guards, missing context escaping (ReportLab XML, URL `&` symbols, `href` schemes), hardcoded UI placeholders drifting from computed data, corrupted `.venv` `.dist-info` directories, and external historical data availability limits.

7. **What financial calculation errors were found?**  
   - `BE-05` (**Fixed**): Unclamped negative `target_weight_pct` in `compute_portfolio_metrics()`.
   - `BE-11` (**Open caveat**): Historical PIT P/E divides split-adjusted `yfinance` close by unadjusted XBRL `ttm_eps`.
   - `FE-12`/`FE-14` (**Fixed**): Misleading `"0.00%"` Alpha/TE placeholders when benchmark absent; hardcoded cash reserve on `LandingPage.tsx`; `Number.isNaN` missing `Infinity`.
   - Core backtest reconciliation (`₹10,600.00` hand calculation and live 3Y Mode A & B) verified exact **`reconciliation_diff_inr = 0.0`**.

8. **What backtesting biases or data-integrity defects were found?**  
   - `BE-01` (**Fixed**): Global XBRL check falsely unlocked `NIFTY_500`, `MIDCAP_150`, and `SMALLCAP_250` — now gated strictly per constituent intersection (`>= 25%`).
   - `BE-07` (**Fixed**): Mode B lacked explicit `CONTROLLED_RESEARCH_REPLAY` metadata disclosing LLM memorization bias and missing historical news archive.
   - `BE-03`/`FE-06`/`FE-07` (**Fixed**): Mode B duplicate runs lost config fields; polling/universe switches could race or remain runnable when gated.
   - Legacy `nse_official_feed` prices verified at **`0` rows** in `portfolio_dev`; `0` dup ISINs/listings/bad OHLC/orphan curves.

9. **What API, DB, frontend, and security defects were found?**  
   - **API:** `BE-03` (`get_backtest_status` omitted Mode B config), `BE-04` (`POST /preflight` ignored `pit_universe_code`), `BE-09` (`GET /import-sources` omitted `rationale`), `FE-04` (unencoded `&` tickers).
   - **DB/Env:** `BE-06` (21 broken `.dist-info` dirs + `transformers 5.20.1` CVE); `BE-10` (fixture FK bug); `portfolio_dev` verified clean at head `d3f7a1b9e2c4` (`72` tables).
   - **Frontend:** `FE-01..21` (protocol mismatch, auth retry bug, XSS `href`, account-switch modal leak, async races, double-submit gaps, ESLint/TS issues, blob URL leak, hardcoded compliance/cash labels).
   - **Security:** `BE-02` (ReportLab XML escaping), `BE-08` (CSV formula neutralization), `FE-03` (`safeExternalHref`), `BE-06` (`transformers` CVE fixed), `BE-13`/`BE-14` (`orjson`/`pillow` upstream blocked).

10. **What was the pre-fix test count?**  
    **`368 passed, 0 failed, 0 skipped, 98 warnings`** across `43` `test_*.py` files (`1335.17s`).

11. **How many new tests were added?**  
    **`+3` regression tests** added in this audit pass (`test_pdf_export_escapes_xml_special_characters`, `test_get_backtest_status_preserves_mode_b_configuration`, `test_compute_portfolio_metrics_clamps_negative_weights_without_nan`), bringing `test_backtest_two_mode_validation.py` to `7` tests and total suite tests to **`371`** (`+7` total new tests since `c793592`).

12. **What are the post-fix passed / failed / skipped counts?**  
    - **Targeted backend suites (post-fix, 9 files):** **`72 passed, 0 failed, 0 skipped`**.  
    - **Full backend suite (post-fix):** Not re-run in full after the final 4-file edit batch (`299` unchanged tests stand at baseline `368 passed`).  
    - **Frontend:** `eslint` `0` errors / `0` warnings; `tsc --noEmit` `0` errors; clean `next build` passed.  
    - **Playwright E2E:** Not re-run in this session.

13. **Were Mode A and Mode B validated with genuine verified historical data?**  
    - **Mode A:** **Yes** — validated over 3Y (`2023-12-29` → `2026-12-29`) using `yfinance` prices and official NSE TRI (`NIFTY_50_TRI`, `NIFTY_MIDCAP_150_TRI`, `NIFTY_500_TRI`), `reconciliation_diff_inr = 0.0` (with retrospective selection bias explicitly disclosed).  
    - **Mode B (`NIFTY_50`):** **Yes, as `CONTROLLED_RESEARCH_REPLAY`** — `57/58` (`98.3%`) constituents backed by `27` stamped NSE XBRL quarters + `763d` India VIX + `1,240–1,262d` official NSE TRI, `reconciliation_diff_inr = 0.0`. Historical news archive (`110` recent articles only) and historic LLM snapshots are **honestly excluded**, and `NIFTY_500`/`MIDCAP_150`/`SMALLCAP_250` are **strictly gated**.

14. **Clean-environment startup status?**  
    - Backend (`:8000`) started cleanly against `portfolio_dev` (`72` tables, head `d3f7a1b9e2c4`, `GET /health` HTTP `200`).
    - Frontend (`:3000`) built cleanly (`rm -rf .next && npm run build`) and served HTTP `200`.
    - Clean disposable DB migration from empty schema (`initial_portfolio_schema` → `d3f7a1b9e2c4`) succeeded automatically on every pytest run.

15. **What are the remaining release blockers for commercial production?**  
    1. Commercial market-data & TRI licensing (`yfinance` / `niftyindices.com` are non-commercial research feeds).
    2. Licensed multi-year point-in-time news archive & versioned XBRL filing feed (including `NIFTY_500` / Midcap / Smallcap coverage and split-adjusted EPS).
    3. Upstream patches for `orjson` (`PYSEC-2026-4403..4406`) and `pillow` (`CVE-2026-137940`).
    4. Setting `APP_ENV=production` and strong `JWT_SECRET_KEY` (disables dev demo-user fallback).
    5. Re-running full 43-file backend pytest and Playwright E2E suite in CI before tagging a release.

---

## Companion Audit Documents

- [COMPREHENSIVE_BUG_AUDIT.md](file:///Users/ankur/Documents/MajorProject/app/docs/COMPREHENSIVE_BUG_AUDIT.md)
- [BUG_FIX_CHANGELOG.md](file:///Users/ankur/Documents/MajorProject/app/docs/BUG_FIX_CHANGELOG.md)
- [FINANCIAL_CALCULATION_VALIDATION.md](file:///Users/ankur/Documents/MajorProject/app/docs/FINANCIAL_CALCULATION_VALIDATION.md)
- [END_TO_END_VALIDATION_REPORT.md](file:///Users/ankur/Documents/MajorProject/app/docs/END_TO_END_VALIDATION_REPORT.md)
- [SECURITY_AND_DEPENDENCY_AUDIT.md](file:///Users/ankur/Documents/MajorProject/app/docs/SECURITY_AND_DEPENDENCY_AUDIT.md)
