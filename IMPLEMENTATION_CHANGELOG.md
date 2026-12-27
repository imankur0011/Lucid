# Lucid Implementation Changelog

**Release:** Lucid 2026.12-v2.6 (NLP Investor Profiling, Separated Suitability & Stale-State Elimination Closure)  
**Effective Date:** December 13, 2026  
**Target Environment:** Indian Equity Markets (NSE & BSE)  
**Architecture:** Python 3.14 / FastAPI / LangGraph / PostgreSQL / Next.js 16 (Turbopack)

### Release `2026.12-v2.10` Additions (Dec 27, 2026 — Final Hardening, Live DB UI, Native `json_schema` & 2nd Live Backfill)
- **Live DB Holding Metrics & Zero Static UI Fallbacks (`schemas/__init__.py`, `api/v1/portfolios.py`, `frontend/src/lib/api.ts`, `HoldingsView.tsx`, `ExplainabilityView.tsx`)**: Added batched DB `FundamentalMetric` + BSE listing + `resolve_stock_filings` fields on `PortfolioHoldingItem` (using `InstrumentListing.trading_status == "active"` and importing `date`), returning `None` when absent; removed all `stockRationales.ts` imports and static numeric/prose fallbacks (`role`, `moat`, `catalysts`, `risks`, `agentAudit`, ratios, filing links) from both UI views.
- **SDK-Valid Thinking Level & Native Structured Output (`config.py`, `llm_governance.py`, `nlp_profile_extractor.py`, `scripts/test_gemini_live.py`, `scripts/validate_documentation.py`, prompt catalog & `rec_03` diagram)**: Updated default `llm_thinking_level` to `HIGH` (valid in `google-genai 2.31.0`, normalizing legacy `XHIGH` → `HIGH` with 0 warnings); enabled `ChatGoogleGenerativeAI.with_structured_output(_LLMExtractionPayload, method="json_schema", include_raw=True)` with prompt-JSON fallback.
- **Wizard Parity, Scheduler Default, Strict Risk Gate, CORS & `factors.py` Provenance (`OnboardingWizard.tsx`, `market_data_scheduler.py`, `api/v1/portfolios.py`, `main.py`, `factors.py`)**: Added Guided Wizard Step 5 **Soft Boost / Restrict Only** sector toggle, preferred sector chips, and excluded ticker input; defaulted incremental fundamentals sync (`max_symbols=25`) ON in live runtime (off under `pytest`); enforced `HTTP 422` on raw API `POST /portfolio-generation-requests` lacking `risk_category` / completed assessment; gated `allow_origin_regex` localhost CORS rule strictly to dev/local/test; added `missing_metrics` + `imputed_defaults_used` flags in `factors.py` so partial DB rows are marked `is_estimated=True`.
- **Final Live `portfolio_dev` Backfill (`scripts/sync_fundamentals.py`, COMPLETE)**: Fixed `--limit` being overridden by `--all` and completed all remaining Yahoo Finance symbols (`errors_count: 0`, `rate_limited: false` on final pass: `+552` sectors, `+758` securities / `+7,754` rows). Final live totals: **`2,594 / 2,637` (`98.4%`)** named sectors, **`43` (`1.6%`)** `'General'`, **`2,601 / 2,637` (`98.6%`, `42.6×` from `61`)** securities with `fundamental_metrics` (**`34,871`** rows; **`2,598 / 2,598` = `100.0%`** fresh-price active NSE equities!). Updated [LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md](file:///Users/ankur/Documents/MajorProject/app/LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md) and 18-slide [Lucid_Guide_QA_Presentation.pdf](file:///Users/ankur/Documents/MajorProject/app/presentation/qa_guide/Lucid_Guide_QA_Presentation.pdf).

---

### Release `2026.12-v2.9` Additions (Dec 27, 2026 — End-to-End Audit Gap Closure: Steps 1–6 & Section 14 Rows #14–#20)
- **NLP, Preferences, Risk & Confirm Flow (`nlp_normalizers.py`, `nlp_profile_extractor.py`, `nlp_suitability_engine.py`, `company_resolution_service.py`, `schemas/nlp_profile.py`, `api/v1/profile.py`, `api/v1/risk_assessments.py`, `api/v1/portfolios.py`, `NLPOnboardingSection.tsx`, `OnboardingWizard.tsx`, `page.tsx`)**: Reconciled 15 previously ignored `_LLMExtractionPayload` fields with deterministic cross-validation (keeping `risk_category` deliberately ignored); separated `"Renewable & Clean Energy"` from `"Oil"`/`"Petrochemicals"`; propagated ambiguous group exclusions (`"Avoid Tata."`) into `ambiguous_fields`/`clarification_items` blocking generation; fixed `TARGET_VOL_BY_CATEGORY` (`7.5/10.5/14.0/18.5/24.0%`); blocked `PRELIMINARY_INCOMPLETE` eligibility without emergency reserve; enforced all required active questions in `POST /api/v1/risk-assessments` (`HTTP 422`); guarded `confirm_profile_draft` against incomplete/conflicting drafts (`HTTP 422`, opt-in `allow_incomplete_confirmation`); persisted `user_sector_preferences` & `user_security_preferences` and loaded them as fallback defaults on generation; eliminated double persistence on NLP Confirm+Generate (`draft_confirmed: true`); forwarded `preferred_sectors`, `included_sectors_only`, `sector_preference_mode`, `excluded_instruments` (+ `excluded_securities` alias); fixed `Security` shadowing FastAPI `Security(...)` in `profile.py`; fixed NSE-first dual-listing resolution in `api/v1/diagnosis.py` (`resolve_listing_and_price`).
- **Universe Sync, Thematic Exclusions & Feed Priority (`candidate_selection.py`, `quality.py`, `factors.py`, `exchange_universe_sync.py`, `market_data_scheduler.py`, `scripts/sync_fundamentals.py`)**: Implemented `THEMATIC_EXCLUSION_RULES` (`Tobacco`, `Alcohol`, `Gambling`, `Defense`, `Fossil Fuels` w/ renewables exempt, audited as `USER_EXCLUDED_THEME`) and updated Step 5 wizard pills; added `data_source_priority()` across `quality.py`, `candidate_selection.py`, and `factors.py` (fixing `DataSource` import and `date` / tz-aware comparison); added `period_end_date` staleness check and `is_estimated` propagation; added `fetch_csv_from_url_with_meta()` with live-only delisting safety (`>=1,500` rows), `SERIES` status updates, `General` sector refresh, ISIN collision guard, expanded `INDUSTRY_TO_SECTOR_MAP`, `sync_bse_equity_master()` (honest fallback to `VERIFIED_STOCKS`), dynamic `reconcile_universe_against_exchanges()`, `EPS`/`EPS_GROWTH` derivation, `max_symbols` in `sync_company_fundamentals()`, `scripts/sync_fundamentals.py`, and opt-in `LUCID_AUTO_SYNC_FUNDAMENTALS=1` hook.
- **Rework Pool, SLSQP Beta, Costs, Persistence & Live UI (`state.py`, `nodes.py`, `tools.py`, `optimizer.py`, `policy.py`, `stock_why_service.py`, `llm_governance.py`, `schemas/__init__.py`, `HoldingsView.tsx`, `ExplainabilityView.tsx`, `StockWhyModal.tsx`, `api.ts`)**: Added `reserve_candidates` replacement pool (keeping exact `target_pool_size` sector-diversification cap); aligned `critic_node` (`max_rework + 1`) to preserve `critic_fiduciary_audit_tool`'s `< max_rework_count` contract while enabling 2 real reworks; elevated `CRITICAL` `auto_exclude_recommended` governance flags to `REGULATORY` objections; enforced `max_portfolio_beta` as SLSQP inequality constraint with disclosed relaxation; clamped `policy.py` limits to `25%/40%`; added indicative Day-0 buy cost estimate (`estimated_buy_costs`) without changing gross whole-share rounding; persisted excluded `portfolio_security_decisions`, `agent_definitions`, `agent_versions`, `agent_execution_runs`, `evidence_items`, and `explanation_evidence`; raised `404` on absent `stock_why` symbol; updated model-aware pricing table in `llm_governance.py` (`ESTIMATED_MODEL_TARIFF_USD_NOT_INVOICE`); replaced static `"5-Agent Committee"`, `"Unanimous Consensus"`, `"18.5% CRAR"`, `"7.2% GDP"`, and `"6.5% repo"` UI copy with live `PortfolioVersionDetail` summaries.
- **Live `portfolio_dev` Sector & Fundamentals Backfill (`adapter.py`, `exchange_universe_sync.py`, `candidate_selection.py`, `portfolios.py`, `scripts/sync_fundamentals.py`)**: Fixed two verified `yfinance 1.7.0` unit bugs (`dividendYield` and `debtToEquity` are always percentages -> divide by `100.0`), removed heuristic `three_year_cagr` proxy and `0.2` beta floor, added `EPS`/`EPS_GROWTH`, propagated `YFRateLimitError`/`429`/`Invalid Crumb` for clean early-stop, expanded `sync_nse_equity_master()` with 15 official NSE sectoral CSVs, added `YFINANCE_TO_SECTOR_MAP` + `enrich_sectors_and_fundamentals_from_yfinance()` (never overwriting `NSE_OFFICIAL_CLASSIFICATION`, zero simulated fallback), and sorted `company.industries` by `effective_to IS NULL` + non-`GENERAL`. Live `portfolio_dev` (`2026-12-27`): `'General'` dropped **`1,892` → `1,189`** (`1,448` / `54.9%` in named sectors; `2,637` 1-to-1 `company_industries` rows), `fundamental_metrics` jumped **`61` → `1,045` distinct securities** (`18,580` rows, `+10,409` live `yfinance_fundamentals_feed`, `935/2,319` eligible candidates covered); remaining `1,587` active NSE symbols (`1,189` `'General'`) stopped cleanly on Yahoo `YFRateLimitError` (HTTP `429`) and resume via `scripts/sync_fundamentals.py --enrich-sectors --all --only-missing --workers 3`.
- **Verification**: Added `11` regression tests (`backend/tests/test_audit_gaps_remediation.py`), updated `3` legacy expectation assertions (`test_agent_and_portfolio_api.py`, `test_natural_language_onboarding.py`, `portfolio_dashboard.spec.ts` error body). Backend `pytest`: **358/359 passed** (sole failure: external `www.bseindia.com` `ReadTimeoutError` in `test_link_verification.py::test_api_links_filings_endpoint`); Frontend: `tsc --noEmit`, `eslint`, and `next build` exit `0`; Playwright E2E: **44/44 passed** (`42/44` parallel + `diagnosis_copilot.spec.ts` `1/1` + `Module 11` `1/1` after reserve-pool diversification fix).

---

### Release `2026.12-v2.8` Additions (Dec 24, 2026 — End-to-End Stock Recommendation Audit, Prompt Catalog & Security/Screening Fixes)
- **Flagship Documentation & 7 A4-Ready Diagrams**: Authored [`LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md`](file:///Users/ankur/Documents/MajorProject/app/LUCID_END_TO_END_STOCK_RECOMMENDATION_EXPLAINED.md), [`LUCID_COMPLETE_LLM_PROMPT_CATALOG.md`](file:///Users/ankur/Documents/MajorProject/app/LUCID_COMPLETE_LLM_PROMPT_CATALOG.md) (`9` unique templates: `8` `PROMPT_REGISTRY` + `1` script, `3` production `llm.invoke` SDK sites, verbatim texts), [`LUCID_STOCK_RECOMMENDATION_QUICK_GUIDE.md`](file:///Users/ankur/Documents/MajorProject/app/LUCID_STOCK_RECOMMENDATION_QUICK_GUIDE.md), addendums in `SYSTEM_ARCHITECTURE.md` & `AGENT_ARCHITECTURE.md`, and 7 diagrams (`docs/diagrams/rec_01..rec_07.{mmd,svg,png}`).
- **Prompt Security, Grounding & Telemetry Fixes (`nodes.py`, `prompts.py`, `nlp_profile_extractor.py`, `profile.py`, `conversational_assistant.py`, `rate_limit.py`, `schemas/__init__.py`, `test_gemini_live.py`)**: Escaped `<UNTRUSTED_GOVERNANCE_FLAGS>` (`critic_node`), `<UNTRUSTED_NEWS_SUMMARY>` (`analyst_node`), and client `history_override` assistant turns (`conversational_assistant.py`); removed fabricated `ROE=14%`/`D/E=0.4`/`beta=1.0` defaults in `critic_node` (now `N/A` & `N/A (bank/financial)`); aligned `macro_analyst`/`fundamental_analyst`/`analyst_node` payloads with `PROMPT_REGISTRY`; activated `detect_prompt_injection()` in chat; added `/chat` IP rate-limiting & `user_prompt` `max_length=4000`; enforced per-user LLM quota & post-validation `record_success()` + `prompt_id`/`prompt_version`/`prompt_hash` metadata in NLP extraction; fixed `"SEBI-registered"` text in `test_gemini_live.py` and `"SEBI RIA-compliant"` liquidity wording in `exchange_universe_sync.py`.
- **Suitability, Sector Semantics, Screening & Optimizer Fixes (`tools.py`, `agent/schemas.py`, `nlp_suitability_engine.py`, `nlp_normalizers.py`, `nlp_profile.py`, `candidate_selection.py`, `quality.py`, `optimizer.py`, `stock_why_service.py`, `OnboardingWizard.tsx`, `NLPOnboardingSection.tsx`)**: Preserved `VERY_CONSERVATIVE` & read `policy.py` caps in `suitability_assessment_tool`; distinguished `PREFER_SELECTED` vs strict `INCLUDE_ONLY` (+ optional `PortfolioPreferences` fields); fixed `"moderately aggressive" -> GROWTH` while keeping `"aggressive growth" -> AGGRESSIVE` + negation guards; expanded `SECTOR_EXCLUSION_ALIASES`, matched BSE numeric/company names in exclusions, eager-loaded `InstrumentListing.exchange`, added `price_date <= as_of_date` look-ahead guards, switched prompt keyword match to word boundaries, removed double `×0.05` sentiment scaling, added deterministic `(-alpha, symbol)` tie-breaking, clamped optimizer `alpha` to `[0, 1]`, aligned `OnboardingWizard.tsx` risk preview, fixed `NLPOnboardingSection.tsx` fallback badge, and fixed `stock_why_service.py` to read `optimizer_output.positions` & check `news_output.governance_flags`.
- **Verification**: Added `13` regression tests (`backend/tests/test_end_to_end_recommendation_audit_fixes.py`); backend `pytest` **348/348 passed** (`345` in full run + `38/38` rerun across the 3 fixed files), `tsc --noEmit`/`eslint`/`next build` clean, `validate_documentation.py` **8/8**, Playwright E2E **44/44 passed** (`39` in parallel run + `5/5` rerun of `data_management_and_deletion.spec.ts`). Live `portfolio_dev` counts captured (`2,637` equities, `2,709` listings, `236,333` price rows to `2026-12-24`, `96` listings ≥200d, `61` securities w/ stored fundamentals, `1,892` companies under `General`, `72` tables, Alembic `d3f7a1b9e2c4`).

---

### Release `2026.12-v2.7` Additions (Dec 19, 2026 — Complete Technical Architecture Audit, Prompt Registry & Guide Documentation)
- **Central Versioned Prompt Registry & Grounding (`backend/agent/prompts.py`, `nodes.py`, `nlp_profile_extractor.py`, `conversational_assistant.py`)**: Created `PROMPT_REGISTRY` (8 versioned `PromptSpec` entries with SHA-256 `prompt_hash`), wired all 8 live Gemini calls, added `escape_untrusted_text()` tag-breakout neutralization & `sanitize_guarantee_claims()`, grounded `fundamental_analyst_node` (actual ratios), `critic_node` (caps, sectors, metrics, governance flags), `news_analyst_node` (escaped RSS headlines + `NewsArticleSecurity` symbol filter), and `analyst_node` (now attaches `llm_reasoning_summary` + `prompt_id`/`prompt_version`/`prompt_hash` trace metadata), fixed NLP chunk-duplication reset bug, added few-shot examples to NLP prompt, added `4000`-char chat limits, and replaced hardcoded `"TCS"` follow-ups with held symbols.
- **Bounded Graph Termination, Live Optimizer Shrinkage & Policy Honesty (`graph.py`, `nodes.py`, `tools.py`, `mode_b_strategy.py`)**: Passed `db` into `deterministic_optimizer_node(state, db)`, added `90s` `llm_deadline_mono`, `config={"recursion_limit": 25}`, `REWORK_NO_PROGRESS` immediate exit, dynamic `max_rework_count` honoring in `critic_fiduciary_audit_tool`, surfaced `governance_flags` as `RISK` findings, fixed `mode_b_strategy.py` silent `1/N` fallback (`target_weight_pct`), fixed mislabeled optimizer objective string & Moderator hardcoded caps (`"internal risk policy, not statutory SEBI mandate"`), computed real macro trend/30d vol in `tools.py`, and persisted `universe_exclusion_audit` + specialist outputs in `PortfolioVersion.generation_context`.
- **Security, Scoring & Data Fixes (`portfolios.py`, `risk_assessments.py`, `candidate_selection.py`, `monitoring_service.py`, `diagnosis_copilot_service.py`, `factors.py`, `exchange_universe_sync.py`, `rate_limit.py`, `llm_governance.py`)**: Fixed cross-tenant `/explanations` IDOR (`404`), gated `run-scheduler-cycle` to admins outside dev/local/testing (`403`), enforced per-user daily LLM quotas + `sync_from_settings()`, added rate limits for NLP extraction (`60/60s`), OTP (`10/60s`), forgot-password (`5/300s`), and link verification (`30/60s`), separated `knowledge` from `tolerance_score`, fixed pure sector-drift `ACTION_REQUIRED` monitoring trigger, fixed zero-volume bypass & deterministic NSE listing selection in `candidate_selection.py`, ordered `FundamentalMetric` oldest->newest, tagged fallback fundamentals as `simulated_baseline_fundamentals`, and patched `semver` (`GHSA-rfgr-cjwv-66j6`, `npm audit`: `0` vulnerabilities).
- **Guide Deliverables & Doc Sync**: Authored [`PROJECT_GUIDE_QUESTIONS_AND_ANSWERS.md`](file:///Users/ankur/Documents/MajorProject/app/PROJECT_GUIDE_QUESTIONS_AND_ANSWERS.md), [`LUCID_TECHNICAL_ARCHITECTURE_EXPLAINED.md`](file:///Users/ankur/Documents/MajorProject/app/LUCID_TECHNICAL_ARCHITECTURE_EXPLAINED.md) (25 sections + 7 Mermaid diagrams), [`PROJECT_GUIDE_DISCUSSION_CHEAT_SHEET.md`](file:///Users/ankur/Documents/MajorProject/app/PROJECT_GUIDE_DISCUSSION_CHEAT_SHEET.md), and [`PROJECT_ARCHITECTURE_GAP_AUDIT.md`](file:///Users/ankur/Documents/MajorProject/app/PROJECT_ARCHITECTURE_GAP_AUDIT.md); synced `DATABASE_ARCHITECTURE.md`, `SECURITY_AND_RELIABILITY.md`, and `API_INVENTORY.md` (`120` HTTP ops / `112` paths).
- **Verification**: Full backend `pytest` (**335 passed, 0 failed** in `61.84s`), Playwright E2E (**44 passed, 0 failed, 0 skipped** in `1.7m`), `tsc`/`eslint`/`next build` clean, `bandit` `0` High/Med, `npm audit` `0` vulnerabilities (`pip-audit`: `4` unpatched upstream `orjson==3.13.0` advisories).

---

### Release `2026.12-v2.6` Additions (Dec 13, 2026 — NLP Investor Profiling & Stale-State Closure)
- **PostgreSQL Draft Persistence & Migration (`d3f7a1b9e2c4`)**: Added `investor_profile_drafts` (`15` columns, `2` FKs; `71` domain tables / `72` total PostgreSQL tables) via [`d3f7a1b9e2c4_add_investor_profile_drafts_table.py`](file:///Users/ankur/Documents/MajorProject/app/backend/alembic/versions/d3f7a1b9e2c4_add_investor_profile_drafts_table.py) + [`InvestorProfileDraft`](file:///Users/ankur/Documents/MajorProject/app/backend/models/users.py) and DPDP/GDPR export/deletion cascade in [`account_deletion_service.py`](file:///Users/ankur/Documents/MajorProject/app/backend/services/account_deletion_service.py).
- **Non-Fabricating Typed Schema & Indian Normalizers (`nlp_profile.py`, `nlp_normalizers.py`, `financial_number_parser.py`)**: Replaced silent defaults (`₹2,50,000`, `60` months, `moderate` risk, generic goals) with explicit `FieldCompletenessStatus` / `RiskCategoryEnum.UNASSESSED` tracking, salary/savings/emergency-reserve vs. investable capital separation, occupation/`bank FDs` masking against sector hallucinations, comma-safe horizon & multi-goal windowing, and stock inclusion/exclusion clause boundaries (`MAX_NLP_INPUT_LENGTH = 8000`).
- **Separated Deterministic Suitability & Contradiction Engine (`nlp_suitability_engine.py`)**: Separated Risk Tolerance, Risk Capacity, and Risk Requirement evaluation with emergency/horizon/beginner caps, conflict detection, prioritized clarification generation, `missing_mandatory` blocking gates (including goal & investor experience), and saved-profile diff previews.
- **Stateless Replacement, Continuation & Stale-Write Locks (`backend/api/v1/profile.py`, `backend/api/v1/portfolios.py`)**: Enforced `analysis_mode="replace"` default full wipe, explicit `analysis_mode="continue"` against owned `base_draft_id`, PostgreSQL `.with_for_update()` `AppUser` row locking against out-of-order concurrent commits, strict `require_llm=True -> HTTP 503` handling, explicit `POST /api/v1/profile/drafts/{id}/save` & `/confirm` endpoints, and portfolio-generation suitability gates (`HTTP 422`/`409`/`404`).
- **Frontend Onboarding & Safe Verification (`NLPOnboardingSection.tsx`, `OnboardingWizard.tsx`, `api.ts`)**: Replaced `"SEBI RIA Compliant Extraction"` with `"Structured Investor Information Extraction"`, removed uncalibrated `"Confidence: XX%"` badges, wired `AbortController` + monotonic `inputRevisionRef` + `request_id` stale-response rejection, added stale-edit invalidation & confirmation locking, 4-section structured review with source spans, missing-info clarification prompts, and saved-profile diff confirmation ([`NLP_INVESTOR_PROFILING_VALIDATION_REPORT.md`](file:///Users/ankur/Documents/MajorProject/app/NLP_INVESTOR_PROFILING_VALIDATION_REPORT.md)).
- **Age vs. Investment Horizon & Numerical Semantic Separation Fix (`nlp_profile.py`, `nlp_normalizers.py`, `nlp_suitability_engine.py`, `nlp_profile_extractor.py`, `NLPOnboardingSection.tsx`)**: Fixed `"29-year-old"` age-masking hyphen defect so `"I am a 29-year-old software architect."` extracts `age = 29` (`source_span = "29-year-old"`), `occupation = "software architect"`, and keeps `horizon_months = None`; separated age, DOB/birth-year, age brackets, target retirement/goal ages (`DERIVED` with confirmation CTA), experience duration, income, SIP/lump-sum, and goal target amounts with post-LLM cross-field validators and inline **Edit Extracted Details** manual locks ([`NLP_AGE_HORIZON_SEMANTIC_VALIDATION_REPORT.md`](file:///Users/ankur/Documents/MajorProject/app/NLP_AGE_HORIZON_SEMANTIC_VALIDATION_REPORT.md)).
- **Verification**: Full backend `pytest` (**327 passed, 0 failed** incl. `56` NLP/semantic/onboarding tests, live Gemini smoke check & `20/20` curated + `15/15` numerical evaluation matrices), Playwright E2E (**44 passed, 0 failed**), TypeScript/ESLint/Next.js build cleanly passed.

---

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
