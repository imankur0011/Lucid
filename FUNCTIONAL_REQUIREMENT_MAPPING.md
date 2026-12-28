# Lucid — Functional Requirement to Implementation Traceability Mapping

**Document Version:** 2026.12-v2.11  
**Authoritative Date:** 2026-12-28  
**Scope:** Complete end-to-end trace from User Input to API, Backend Service, Agent/Engine, PostgreSQL Database, and Frontend Output for all Functional Requirements in Lucid.

---

## 1. Traceability Methodology

Every functional requirement in Lucid is mapped strictly through the 6-stage execution chain:
$$\text{User Input} \longrightarrow \text{FastAPI Endpoint} \longrightarrow \text{Backend Service} \longrightarrow \text{Agent / Engine} \longrightarrow \text{PostgreSQL Storage} \longrightarrow \text{UI Output}$$

### Implementation Status Classifications
- **IMPLEMENTED**: Active in runtime, verified by automated test suites.
- **PARTIALLY IMPLEMENTED**: Functional in core backend, but limited in automated frontend presentation.
- **SIMULATED / DECISION SUPPORT**: Data structures present, but non-custodial decision support provided in lieu of real-money custody.
- **PLANNED / OUT OF SCOPE**: Explicitly excluded from active runtime or deferred to future roadmap.

---

## 2. Core Functional Requirements (FR-C01 to FR-C10)

### FR-C01: User Onboarding & SEBI Risk Profiling
- **Status:** **IMPLEMENTED**
- **User Input:** Investor completes 5 psychometric risk questions (investment horizon, risk tolerance, financial knowledge, net worth fraction, reaction to 20% drawdown) via onboarding wizard.
- **API Endpoint:** `GET /api/v1/risk-questions`, `POST /api/v1/risk-assessments`
- **Backend Service:** `backend/api/v1/risk_assessments.py:calculate_risk_profile`
- **Agent / Engine:** `suitability_check_node` (`backend/agent/nodes.py`)
- **Database Tables:** `risk_questions`, `risk_question_options`, `risk_assessments`, `risk_assessment_answers`, `user_profiles`
- **Output:** Categorized risk profile (`conservative`, `moderate`, `aggressive`), quantitative risk score (0-100), and policy parameter ceilings.
- **Verification:** `backend/tests/test_investor_api.py`, `frontend/src/components/RiskQuestionnaireView.tsx`

---

### FR-C02: Conversational Strategy & Exclusion Parsing
- **Status:** **IMPLEMENTED**
- **User Input:** Freeform text input specifying sector exclusions (e.g., "no tobacco, no defense"), investment horizon, or capital adjustments in conversational chat.
- **API Endpoint:** `POST /api/v1/profile/nlp-extract`, `POST /api/v1/portfolios/{portfolio_id}/chat`
- **Backend Service:** `backend/portfolio_engine/nlp_profile_extractor.py`, `backend/portfolio_engine/conversational_assistant.py`
- **Agent / Engine:** `manager_node`, `nlp_profile_extractor`
- **Database Tables:** `user_sector_preferences`, `user_security_preferences`, `user_preferences`
- **Output:** Structured sector exclusion arrays, extracted investment horizon, and conversational clarification response.
- **Verification:** `backend/tests/test_nlp_profile_extraction.py`, `backend/tests/test_conversational_ai.py`

---

### FR-C03: Multi-Factor Candidate Universe & Liquidity Filtering
- **Status:** **IMPLEMENTED**
- **User Input:** Portfolio generation trigger (implicit: active user profile and investment capital).
- **API Endpoint:** `POST /api/v1/portfolio-generation-requests`
- **Backend Service:** `backend/portfolio_engine/candidate_selection.py:CandidateUniverseSelector`
- **Agent / Engine:** `CandidateUniverseSelector.select_eligible_candidates()`
- **Database Tables:** `securities`, `instrument_listings`, `companies`, `sectors`, `market_prices`
- **Output:** Filtered basket of eligible equities passing Tier 1 (Ultra Liquid) and Tier 2 (Broad Liquid) thresholds (ADTV $\ge 25,000$ shares, Daily Turnover $\ge$ ₹25 Lakhs, price freshness $\le 14$ days).
- **Verification:** `backend/tests/test_universe_lookback_news.py`, `backend/tests/test_market_regime_and_universe.py`

---

### FR-C04: Deterministic Portfolio Optimization (SLSQP)
- **Status:** **IMPLEMENTED**
- **User Input:** Approved candidate stock basket and risk category constraints from Agent Graph.
- **API Endpoint:** `POST /api/v1/portfolio-generation-requests`
- **Backend Service:** `backend/portfolio_engine/optimizer.py:optimize_portfolio_allocations`
- **Agent / Engine:** `deterministic_optimizer_node` (`backend/agent/nodes.py`) via `scipy.optimize.minimize(method='SLSQP')`
- **Database Tables:** `strategy_versions`, `portfolio_versions`, `portfolio_version_constraints`
- **Output:** Continuous optimal asset weights minimizing negative quadratic utility $0.5 \lambda \mathbf{w}^T \boldsymbol{\Sigma} \mathbf{w} - \mathbf{w}^T \boldsymbol{\mu}$ subject to single-stock and sector limits.
- **Verification:** `backend/tests/test_portfolio_engine.py`, `backend/tests/test_independent_math_and_llm_ops.py`

---

### FR-C05: Integer-Share Allocation & Residual Cash Accounting
- **Status:** **IMPLEMENTED**
- **User Input:** Total investment capital in INR (e.g., ₹200,000) and optimal continuous weights.
- **API Endpoint:** `POST /api/v1/portfolio-generation-requests`
- **Backend Service:** `backend/portfolio_engine/allocation_rounding.py:calculate_integer_shares_and_amounts`
- **Agent / Engine:** `deterministic_optimizer_node` (`backend/agent/nodes.py`)
- **Database Tables:** `portfolio_security_decisions` (`allocated_shares`, `allocated_amount`, `weight_pct`)
- **Output:** Whole-share purchase quantities ($N_i = \lfloor \frac{w_i \cdot C}{P_i} \rfloor$), exact allocated rupee amounts, and transparent unallocated residual cash balance.
- **Verification:** `backend/tests/test_portfolio_engine.py::test_integer_share_rounding`, `backend/tests/test_independent_math_and_llm_ops.py`

---

### FR-C06: Mathematical Safety Guardrails & Concentration Caps
- **Status:** **IMPLEMENTED**
- **User Input:** Risk profile policy rules and user-defined constraints.
- **API Endpoint:** `POST /api/v1/portfolio-generation-requests`
- **Backend Service:** `backend/portfolio_engine/constraints.py:check_allocation_constraints`
- **Agent / Engine:** `critic_node` & `critic_final_validation_node` (`backend/agent/nodes.py`)
- **Database Tables:** `portfolio_validation_runs`, `portfolio_validation_results`
- **Output:** Hard enforcement: Single stock cap ($\le 25\%$ moderate, $\le 15\%$ conservative), sector cap ($\le 40\%$), minimum 3-5 stocks depending on profile, zero unpriced/penny-stock violations.
- **Verification:** `backend/tests/test_portfolio_engine.py::test_constraint_validator`, `backend/tests/test_fiduciary_integrity.py`

---

### FR-C07: Fiduciary Reasoning & Grounded Evidence Citations
- **Status:** **IMPLEMENTED**
- **User Input:** Investor clicks "Why this stock?" or expands recommendation rationale in UI.
- **API Endpoint:** `GET /api/v1/portfolios/{portfolio_id}/versions/{version_id}/stocks/{symbol}/why`
- **Backend Service:** `backend/portfolio_engine/stock_why_service.py`
- **Agent / Engine:** `moderator_explanation_node` (`backend/agent/nodes.py`)
- **Database Tables:** `recommendation_explanations`, `explanation_evidence`, `evidence_items`
- **Output:** Multi-dimensional institutional investment thesis with explicit dates, source URLs, P/E vs industry comparisons, ROE, debt-to-equity ratios, and risk disclosures.
- **Verification:** `backend/tests/test_stock_why_experience.py`, `frontend/src/components/StockWhyModal.tsx`

---

### FR-C08: Portfolio Diagnosis & Simulated Whole-Share Rebalancing
- **Status:** **IMPLEMENTED**
- **User Input:** User inputs existing equity portfolio holdings manually or submits structured CAS statement.
- **API Endpoint:** `POST /api/v1/diagnosis/analyze/{existing_portfolio_id}`, `POST /api/v1/diagnosis/{existing_portfolio_id}/chat`
- **Backend Service:** `backend/diagnosis/service.py:PortfolioDiagnosisService`
- **Agent / Engine:** `PortfolioDiagnosisService.diagnose_and_rebalance()`
- **Database Tables:** `existing_portfolios`, `existing_portfolio_holdings`, `portfolio_diagnoses`, `rebalance_suggestions`
- **Output:** Herfindahl-Hirschman Index (HHI) concentration score, sector overlap alerts, and integer BUY/SELL/HOLD order preview with estimated Indian delivery taxes (STT, GST, Stamp Duty).
- **Verification:** `backend/tests/test_diagnosis_and_rebalance.py`, `frontend/src/components/DiagnosisView.tsx`

---

### FR-C09: Macroeconomic Stress Testing & Scenario Simulation
- **Status:** **IMPLEMENTED**
- **User Input:** Investor selects historical crisis scenario (e.g., 2008 Global Financial Crisis, 2020 COVID Market Crash, 2022 Interest Rate Shock).
- **API Endpoint:** `POST /api/v1/portfolios/{portfolio_id}/scenarios`, `GET /api/v1/portfolios/{portfolio_id}/crisis-replay`
- **Backend Service:** `backend/portfolio_engine/regime_context_service.py:compute_portfolio_crisis_replay`, `backend/api/v1/portfolios.py`
- **Agent / Engine:** `compute_portfolio_crisis_replay` & scenario impact engine
- **Database Tables:** `portfolio_scenarios`
- **Output:** Projected drawdown percentage, estimated rupee portfolio loss, and sector vulnerability breakdown.
- **Verification:** `backend/tests/test_benchmark_and_comparison.py`, `backend/tests/test_differentiating_features.py`, `frontend/src/components/StressScenariosView.tsx`

---

### FR-C10: Standardized Benchmark Comparative Backtesting
- **Status:** **IMPLEMENTED**
- **User Input:** Target portfolio backtest request.
- **API Endpoint:** `GET /api/v1/portfolios/benchmark-evaluation`, `POST /api/v1/portfolios/compare`
- **Backend Service:** `backend/portfolio_engine/backtest.py:PortfolioBacktestEngine.run_benchmark_comparison`
- **Agent / Engine:** `PortfolioBacktestEngine` (`backtest.py`)
- **Database Tables:** `portfolio_performance_snapshots`
- **Output:** Historical comparative metrics against Equal-Weight and NIFTY 50 baselines: Annualized Return (CAGR), Annualized Volatility, Sharpe Ratio (7.0% risk-free rate), Maximum Drawdown, and Turnover.
- **Verification:** `backend/tests/test_benchmark_and_comparison.py`, `frontend/src/components/BenchmarksView.tsx`

---

## 3. Differentiating Requirements (FR-D01 to FR-D08)

| Req ID | Differentiating Feature | Primary Endpoints & Modules | Verification |
| :--- | :--- | :--- | :--- |
| **FR-D01** | Conversational Fiduciary Assistant & Agent Trace | `POST /api/v1/portfolios/{portfolio_id}/chat`, `POST /api/v1/chat`, `conversational_assistant.py`, `nodes.py` | `test_conversational_ai.py` |
| **FR-D02** | Regime-Aware Historical Crisis Context & Replay | `GET /api/v1/market-data/regime-context`, `GET /api/v1/portfolios/{id}/crisis-replay`, `regime_context_service.py` | `test_differentiating_features.py` |
| **FR-D03** | Alternative Portfolio Scenarios + 1-Click Adoption | `GET /api/v1/portfolios/{id}/alternatives`, `POST /api/v1/portfolios/{id}/adopt-alternative`, `alternatives_service.py` | `test_differentiating_features.py` |
| **FR-D04** | Multi-Factor Universe Selection & Explainable Ranking | `CandidateUniverseSelector` (`candidate_selection.py`), `factors.py` | `test_market_regime_and_universe.py` |
| **FR-D05** | Authoritative Data Freshness & Commercial Licensing Telemetry | `GET /api/v1/market-data/health`, `freshness.py`, `adapter.py` | `test_differentiating_features.py` |
| **FR-D06** | Pre-Trade Rebalance Impact Preview & Statutory Cost Engine | `rebalancing_service.py`, `transaction_costs.py`, `RebalancePreviewModal.tsx` | `test_portfolio_monitoring_and_rebalance.py` |
| **FR-D07** | Immutable Version History & Narrated Change Log | `GET /api/v1/portfolios/{id}/change-log`, `changelog_service.py`, `VersionComparisonModal.tsx` | `test_differentiating_features.py` |
| **FR-D08** | Corporate Scandal / SEBI Enforcement Risk Radar | `GET /api/v1/market-data/risk-alerts`, `news_risk_monitor.py`, `agent/tools.py` | `test_differentiating_features.py` |
| **FR-D09** | Rolling 5-Year Portfolio Backtesting & Official Nifty 50/500 TRI Comparison | `/api/v1/backtests/*`, `backtest_engine.py`, `historical_data_service.py`, `backtest_export.py`, `BacktestingWorkspace.tsx` | `test_portfolio_backtesting_engine.py`, `portfolio_backtesting.spec.ts` |

---

## 4. Supporting Requirements (FR-S01 to FR-S04)

### FR-S01: Cryptographic Authentication & Multi-Tenant User Isolation
- **Status:** **IMPLEMENTED**
- **Implementation:** Salted Argon2id password hashing (`argon2-cffi`), JWT HS256 signed bearer tokens, `revoked_tokens` table for server-side token blacklisting on logout, and row-level `user_id` filtering on all database queries. In staging/production, unauthenticated requests strictly fail-closed with HTTP 401.
- **Verification:** `backend/tests/test_auth_and_security.py`

### FR-S02: Immutable Recommendation Versioning & Audit Trail
- **Status:** **IMPLEMENTED**
- **Implementation:** Every portfolio rebalance or generation creates a monotonically incremented `portfolio_versions` record with its own frozen constraints and allocation decisions. Previous versions cannot be modified in place.
- **Verification:** `frontend/src/components/VersionComparisonModal.tsx`, `backend/tests/test_database.py`

### FR-S03: Stale Market Data Detection & User Warning
- **Status:** **IMPLEMENTED**
- **Implementation:** `verify_listing_freshness()` flags any security whose latest close price is older than 14 calendar days. Securities with stale prices are marked `STALE_PRICE` and automatically excluded from candidate selection.
- **Verification:** `backend/tests/test_market_data.py`, `backend/tests/test_universe_lookback_news.py`

### FR-S04: Responsive Viewports & Accessibility
- **Status:** **IMPLEMENTED**
- **Implementation:** Built with Tailwind CSS v4 using responsive grid and flexbox layouts (`sm:`, `md:`, `lg:`, `xl:`), accessible contrast ratios, and touch-friendly button targets.
- **Verification:** `frontend/e2e/responsive.spec.ts`

---

## 5. Advanced & Out-of-Scope Requirements

| Req ID | Requirement Description | Implementation Status | Technical Rationale & Current Behavior |
|---|---|---|---|
| **FR-A01** | Multi-Version Decision Counterfactuals ("What-If") | **IMPLEMENTED** | Users can adjust capital or risk tolerance in UI and trigger simulated comparisons between candidate portfolios. |
| **FR-A02** | Independent AI Explanation Consistency Validator | **IMPLEMENTED** | Quantitative numbers (weights, shares, rupee amounts) in moderator explanations are verified against optimizer outputs. |
| **FR-A03** | Out-of-Sample Walk-Forward Backtesting Engine | **PLANNED** | Current implementation uses 3-year historical lookback; multi-period rolling walk-forward optimization is planned for Phase 3. |
| **FR-X01** | Live Broker API Order Execution (Zerodha/Groww) | **OUT OF SCOPE / DECISION SUPPORT** | Lucid operates strictly under a non-custodial decision-support model. Order instructions are generated for manual investor execution to comply with retail fiduciary boundaries. Real-money broker order placement is deliberately excluded. |
| **FR-X02** | Account Aggregator Automated Sync | **PLANNED** | Automated API sync via RBI Account Aggregator framework is planned for Phase 3; current system ingests structured demat holdings and CAS statements directly. |
| **FR-X03** | Graph Database & Vector DB (Neo4j / FAISS) | **EXCLUDED** | Lucid's multi-agent system operates efficiently using PostgreSQL 16 relational queries and direct LLM synthesis without graph or vector infrastructure overhead. |
