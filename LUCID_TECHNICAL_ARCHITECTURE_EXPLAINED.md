# Lucid — Technical Architecture Explained (End-to-End Companion)

**Branch:** `audit/e2e-production-readiness` | **Alembic Head:** `d3f7a1b9e2c4` (`71` domain tables / `72` total PostgreSQL tables) | **OpenAPI:** `112` paths / `120` operations

This companion document explains every layer of Lucid from first click to persisted database row, using **exact implemented module, node, function, and table names**, plus **7 required architecture diagrams**.

---

## 1. Application Overview
Lucid is a non-custodial Indian equity portfolio creation, diagnosis, monitoring, rebalancing, and historical backtesting platform built for retail investors (academic/internal staging release; commercial launch gated on external licenses and regulatory review). It combines natural-language onboarding, a 13-node LangGraph multi-agent pipeline, SciPy SLSQP optimization, and PostgreSQL 16 persistence.

## 2. Technology Stack & Why Each Technology Is Used
| Layer | Technology | Why Selected |
|---|---|---|
| **Frontend UI** | Next.js `16.4.6` (React 19, TypeScript, Turbopack, Tailwind) | Fast responsive SPA/static rendering, strict typing, modern charts & accessible modals |
| **Backend API** | FastAPI `0.143.3` + Pydantic v2 + Uvicorn (Python `3.14.7`) | High-speed typed REST API, automatic OpenAPI docs, strict schema validation |
| **Agent Orchestration** | LangGraph `1.2.16` (`StateGraph`) | Explicit state machine with typed conditional routing and bounded rework loops |
| **LLM Integration** | Google Gemini (`gemini-4-hydrogen`, `thinking_level=XHIGH`) via `langchain-google-genai` | Indian financial text extraction, grounded qualitative synthesis, open-ended Q&A |
| **Math & Optimization** | NumPy, Pandas, SciPy `SLSQP`, Python `Decimal` | Deterministic quadratic-utility optimization, exact whole-share rounding, tax/fee math |
| **Database** | PostgreSQL 16 + SQLAlchemy 2.0 + Alembic (`btree_gist`) | ACID versioning, composite ownership FKs, GiST non-overlap date constraints |
| **Market Data** | NSE CSV archives + `yfinance` + official Nifty TRI + `feedparser` RSS | Zero-cost dev/academic Indian market & benchmark coverage (non-commercial tier) |
| **External Broker Host** | Standalone Python HTTP app (`127.0.0.1:4000`) | Simulates importing exported Lucid order baskets on a separate host |

*(No Redis, Celery, Neo4j, FAISS, or Ollama are used in the active runtime.)*

## 3. Frontend Architecture
- Entry shell: [`frontend/src/app/page.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/app/page.tsx) (starts logged out; explicit login/register/optional demo button).
- Core modules under `frontend/src/components/`: `OnboardingWizard.tsx`, `NLPOnboardingSection.tsx`, `RiskQuestionnaireView.tsx`, `PortfolioGenerator.tsx`, `AllocationVisualizer.tsx`, `ExplainabilityView.tsx`, `StockWhyModal.tsx`, `StressScenariosView.tsx`, `DiagnosisView.tsx`, `DiagnosisCopilotModal.tsx`, `HoldingsView.tsx`, `RebalancePreviewModal.tsx`, `VersionComparisonModal.tsx`, `BacktestingWorkspace.tsx`, `BacktestConfigWizard.tsx`, `BacktestResultsDashboard.tsx`, `BacktestCharts.tsx`, `BenchmarksView.tsx`, `ConversationalAssistant.tsx`, `NotificationsPanel.tsx`, `ProfileAuthModal.tsx`.
- Typed API client: [`frontend/src/lib/api.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/lib/api.ts) attaches Bearer JWT (`lucid_jwt`), supports `AbortController`, and syncs NLP revision IDs.

## 4. Backend Architecture
- App entry: [`backend/main.py`](file:///Users/ankur/Documents/MajorProject/app/backend/main.py) mounts security headers, strict CORS, `InMemoryRateLimiterMiddleware`, `X-Process-Time-Ms` telemetry, `/health`, `/api/health`, and 10 versioned routers under `backend/api/v1/` (`auth`, `profile`, `goals`, `risk_assessments`, `portfolios`, `diagnosis`, `backtests`, `market_data`, `notifications`, `links`).
- Lifespan hooks start `BackgroundMonitoringScheduler` (5-min cycle in market hours, advisory lock `847291`) and `BackgroundMarketDataScheduler` (hourly/15:45 IST EOD sync, advisory lock `847292`).

## 5. NLP Architecture
- Flow: `NLPOnboardingSection.tsx` → `POST /api/v1/profile/extract-from-text` (`analysis_mode="replace"` default or `"continue"` with `base_draft_id`) → `extract_investor_profile_nlp()` → chunked Gemini extraction (`<= 2,400` chars/chunk, max `8,000`) → `nlp_normalizers.py` (age/horizon/currency/sector/experience separation with verbatim `source_span`) → `nlp_suitability_engine.py` (separated tolerance/capacity/requirement, conflicts, clarifications, manual edit locks) → `investor_profile_drafts` (`SELECT ... FOR UPDATE` on `app_users`).
- Confirmed `UserProfile` / `UserProfileVersion` changes occur **only** on explicit `POST /api/v1/profile/drafts/{draft_id}/confirm`.

## 6. Prompt Engineering
- Centralized in [`backend/agent/prompts.py`](file:///Users/ankur/Documents/MajorProject/app/backend/agent/prompts.py) (`PROMPT_REGISTRY`, 8 versioned `PromptSpec` entries with SHA-256 `prompt_hash`).
- Enforces role definition, grounded XML data blocks, negative zero-fabrication rules, compact few-shot examples (NLP extractor), `escape_untrusted_text()` tag-breakout neutralization, `sanitize_guarantee_claims()`, Pydantic/length checks, and deterministic fallback.

## 7. Gemini Integration
- Single builder: `build_chat_gemini_llm()` in [`backend/services/llm_governance.py`](file:///Users/ankur/Documents/MajorProject/app/backend/services/llm_governance.py), wrapped by `LLMGovernanceManager` (circuit breaker, error classification, cooldown `180s`, daily USD budget `$5.0`, per-user daily limit `200`, UTC rollover, token extraction from `usage_metadata`).
- `extract_llm_response_text()` strips internal `{"type": "thinking"}` blocks before returning clean text.

## 8. LangGraph Agent Architecture
- Implemented in [`backend/agent/graph.py`](file:///Users/ankur/Documents/MajorProject/app/backend/agent/graph.py), [`state.py`](file:///Users/ankur/Documents/MajorProject/app/backend/agent/state.py), [`schemas.py`](file:///Users/ankur/Documents/MajorProject/app/backend/agent/schemas.py), [`nodes.py`](file:///Users/ankur/Documents/MajorProject/app/backend/agent/nodes.py), [`tools.py`](file:///Users/ankur/Documents/MajorProject/app/backend/agent/tools.py).
- **13 nodes:** `manager` (det.), `suitability` (det.+DB), `macro_analyst` (hybrid+DB), `market_analyst` (hybrid+DB), `fundamental_analyst` (hybrid+DB), `news_analyst` (hybrid+DB), `analyst` (Strategist, hybrid), `critic` (hybrid), `strategist_rework` (det.), `optimizer` (det.+DB), `critic_final_validation` (det.), `moderator` (det.), `persistence` (det.+DB).
- No checkpointer, no parallel `Send` branches, explicit `recursion_limit=25`, `max_rework_count=2`, `REWORK_NO_PROGRESS` exit, and `90s` `llm_deadline_mono`.

## 9. Agent State and Workflow
- `PortfolioAgentState` (`TypedDict(total=False)`) holds investor context, `eligible_candidates`, `universe_exclusion_audit`, typed specialist outputs, `evidence_registry`, `agent_messages`, Critic verdict/rework counters, `allocations`/`risk_metrics`/`validation_passed`, `llm_deadline_mono`, and `execution_trace` (carrying `prompt_id`, `prompt_version`, `prompt_hash`, `ai_provider`, `model_name`, `fallback_reason`).

## 10. Market-Data Ingestion
- `BackgroundMarketDataScheduler` (`market_data_scheduler.py`) downloads batched OHLCV bars via `yfinance` hourly during market hours and settles post-close at `15:45 IST`, upserting into `market_prices` (`xmax = 0` insert/update tracking) and updating Nifty 50/500 TRI observations.
- Manual/admin API routes trigger universe sync (`POST /sync-universe`), single-symbol ingest (`POST /ingest`), PIT XBRL & index history (`POST /sync-pit-history`), and live RSS risk scan (`POST /scan-news-risks`).

## 11. Dynamic NSE/BSE Universe
- [`exchange_universe_sync.py`](file:///Users/ankur/Documents/MajorProject/app/backend/market_data/exchange_universe_sync.py) ingests NSE `EQUITY_L.csv` (`~2,637` active/suspended equities) enriched with Nifty index taxonomy CSVs + `72` verified BSE dual listings (`exchange_registry.py`), deduplicated by ISIN/symbol into `companies` → `securities` → `instrument_listings`.

## 12. Stock Filtering
- [`candidate_selection.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/candidate_selection.py) executes ordered deterministic gates: active security → deterministic active NSE-preferred listing → investor stock/ISIN exclusions → investor sector exclusions → positive/fresh price (`<= 14d`) → liquidity tier (`TIER_1`–`TIER_3`, dropping `TIER_4_RESTRICTED`) → ADTV `≥ 10,000` & daily turnover `≥ ₹25L`. Records `universe_exclusion_audit` inside `PortfolioVersion.generation_context`.

## 13. Financial Feature Extraction
- `fundamental_metrics` stores `ROE`, `PE`, `PB`, `DEBT_TO_EQUITY`, `DIVIDEND_YIELD`, `BETA`, `MARKET_CAP`, `PROFIT_MARGINS`, `REVENUE_GROWTH`, `THREE_YEAR_CAGR`, plus PIT XBRL quarterly metrics (`EPS`, `NET_PROFIT`, `REVENUE`, `NET_WORTH`, `TOTAL_DEBT`). `factors.py` orders observations oldest → newest so the latest value wins deterministically; simulated fallback metrics use separate source `simulated_baseline_fundamentals`.

## 14. Database Architecture
- PostgreSQL 16 (`d3f7a1b9e2c4`): `71` domain tables (`72` total) across 8 domains (users/auth `8`, goals/risk `5`, securities/listings `9`, market data/news `11`, portfolios/versions/explanations `13`, diagnosis/rebalancing `4`, agent/alerts/audit `7`, broker/backtesting/PIT `14`).
- Key safeguards: composite owner FKs (`(portfolio_id, user_id)`), GiST `ExcludeConstraint`s (`excl_hist_fee_no_overlap`, `excl_index_constituent_no_overlap`), and app-level version appending (`portfolio_versions`, `user_profile_versions`).

## 15. LLM and Database Boundaries
- LLMs have **zero** PostgreSQL credentials, DB sessions, SQL capabilities, or tool-calling bindings. FastAPI verifies JWT + user ownership, Python reads compact domain rows, strips emails/IDs/secrets, escapes untrusted strings, and sends structured context blocks to Gemini.

## 16. Risk Assessment
- **Questionnaire** (`risk_assessments.py`): 5 weighted questions separating `capacity` (horizon, emergency fund), `tolerance` (objective, downturn reaction), and `knowledge` (enforces beginner cap `<= Moderate` without skewing `tolerance_score`). Final tier = `min(tol_rank, cap_rank)`.
- **NLP Suitability Engine** (`nlp_suitability_engine.py`): Separates tolerance, capacity, and requirement; flags contradictions (`CONFLICT_RESOLUTION_REQUIRED`) and keeps insufficient profiles `UNASSESSED`.

## 17. Portfolio Optimization
- `determine_optimal_holding_count()` selects 4–20 target stocks floored by `ceil(100 / max_stock_pct)`.
- `optimize_portfolio_allocations()` (`optimizer.py`) solves mean-variance quadratic utility minimization ($0.5 \lambda w^\top \Sigma w - w^\top \mu$) via SciPy **SLSQP** with 50/50 empirical DB covariance/return shrinkage (when `db` is supplied — now enabled in live LangGraph!) plus box and sector caps (`15%–25%` stock, `35%–40%` sector internal policies).

## 18. Deterministic Mathematical Validation
- `calculate_integer_shares_and_amounts()` applies pure `floor()` sizing guaranteeing `unallocated_cash >= 0`.
- `PortfolioValidator` (`validators.py`) and `critic_final_validation_node` re-verify `sum == 100%` (within tolerance), non-negative integer shares, single-stock/sector caps pre- and post-rounding, and non-negative cash.

## 19. Portfolio Monitoring
- `monitoring_service.py` computes live valuation, drift %, and concentration status (`HEALTHY`, `MILD_DRIFT`, `ACTION_REQUIRED` on stock drift `≥ 5%`, sector drift `≥ 10%`, or cap breach), upserts `portfolio_performance_snapshots`, and creates cooldown-deduped `notifications` (`120` min).

## 20. Portfolio Diagnosis
- `backend/diagnosis/` imports external Demat holdings via CSV, pasted text, or CDSL/NSDL CAS PDF (`cas_parser.py`), stores `existing_portfolios` / `existing_portfolio_holdings`, audits HHI concentration/overlap/caps, and suggests transition trades. `diagnosis_copilot_service.py` uses resolved portfolio IDs and `ORDER BY price_date DESC`.

## 21. Rebalancing
- `rebalancing_service.py` proposes `SELL -> BUY -> HOLD` whole-share trades, deducts statutory/DP/brokerage transaction costs via `transaction_costs.py`, iteratively trims largest `BUY`s to conserve cash, and `POST /portfolios/{id}/apply-rebalance` appends a new `PortfolioVersion` while marking the prior version `superseded`.

## 22. Backtesting
- Full Mode A / Mode B engine (`backtest_engine.py`, `mode_b_strategy.py`): whole-share cash-conserving simulation against official Nifty 50/500 TRI + Midcap 150 / Smallcap 250 peer benchmarks, corporate actions, effective-dated historical NSE/IPFT (`NSE/FA/73061`), BSE group tariffs, and Zerodha/Groww/custom DP charges (`IN_COST_MODEL_2026_03_01`), plus PDF/CSV export parity. Mode B enforces PIT XBRL `reported_at` cutoffs, historical index reconstitutions, survivorship-free delistings, and `target_weight_pct` optimizer weights (fixed in this audit).

## 23. API Communication
- 112 unique REST paths / 120 HTTP operations documented in [`API_INVENTORY.md`](file:///Users/ankur/Documents/MajorProject/app/API_INVENTORY.md). Responses carry JSON Pydantic models (plus ReportLab PDF / sanitized CSV exports preventing formula injection `CWE-1236`).

## 24. Security and User-Data Isolation
- Argon2id password hashing, 7-day HS256 JWTs with SHA-256 `revoked_tokens` blacklist, strict `user_id` ownership enforcement (incl. fixed `/explanations` version-to-portfolio check), admin allowlist gating on ingestion and cross-user scheduler trigger, SSRF-safe link verifier (5-hop DNS/IP check + `certifi`), rate limiting on auth/NLP/backtests/links, and DPDP export/delete cascade.

## 25. Error Handling and Fallbacks
- External API/LLM failures never crash portfolio creation: `LLMGovernanceManager` opens a circuit breaker on quota/auth/outage faults and degrades cleanly to deterministic rule engines; cached DB prices/macro baselines supply fallback continuity with explicit provenance flags (`is_live_data`, `volatility_is_estimated`, `simulated_baseline_fundamentals`).

---

## Mandatory Architecture Diagrams (7 Diagrams — Actual Implementation Names)

### Diagram 1 — Complete User-to-Portfolio Flow
```mermaid
flowchart LR
    U["Investor (Browser)"] --> UI["NLPOnboardingSection.tsx / OnboardingWizard.tsx"]
    UI --> NLP["POST /api/v1/profile/extract-from-text\nnlp_profile_extractor.py + nlp_normalizers.py"]
    NLP --> DRAFT["investor_profile_drafts\n(Pending Clarification / Confirm)"]
    DRAFT -->|Explicit Confirm| PROF["user_profiles + user_profile_versions\nfinancial_goals + risk_assessments"]
    PROF --> REQ["POST /api/v1/portfolio-generation-requests"]
    REQ --> UNIV["PostgreSQL securities & instrument_listings\n(~2,637 NSE + 72 BSE)"]
    UNIV --> FILT["CandidateUniverseSelector\n(Active, Exclusions, Fresh<=14d, Liquidity)"]
    FILT --> LG["LangGraph 13-Node Workflow\n(create_portfolio_graph)"]
    LG --> OPT["SciPy SLSQP Optimizer\n+ floor() Whole-Share Rounding"]
    OPT --> DB["ACID Commit: portfolio_versions\n+ decisions + explanations + generation_context"]
```

### Diagram 2 — Actual Agentic Architecture (`backend/agent/graph.py`)
```mermaid
flowchart TD
    classDef det fill:#ECF3F0,stroke:#285C4D,color:#142A3B
    classDef llm fill:#EFF6FF,stroke:#1D4ED8,color:#142A3B
    classDef db fill:#FEF3C7,stroke:#B45309,color:#142A3B

    START((START)) --> MGR["manager\n(Init state + 90s deadline)"]:::det
    MGR --> SUIT["suitability\n(CandidateUniverseSelector + feasibility)"]:::det
    SUIT -->|passed| MACRO["macro_analyst\n(DB macro + LLM summary)"]:::llm
    SUIT -->|failed| PERS["persistence\n(ACID PostgreSQL Commit)"]:::db

    MACRO --> MKT["market_analyst\n(DB 30d vol/breadth + LLM summary)"]:::llm
    MKT --> FUND["fundamental_analyst\n(DB ratios + LLM audit)"]:::llm
    FUND --> NEWS["news_analyst\n(Filtered DB news + LLM summary)"]:::llm
    NEWS --> STRAT["analyst (Strategist)\n(Theme/roles + LLM rationale)"]:::llm
    STRAT --> CRIT["critic\n(Deterministic audit + LLM challenge)"]:::llm

    CRIT -->|APPROVED| OPT["optimizer\n(SLSQP w/ DB shrinkage + floor shares)"]:::det
    CRIT -->|"REWORK_REQUIRED\n& rework < max"| RW["strategist_rework\n(Prune tickers / no-progress check)"]:::det
    CRIT -->|BLOCKED / exhausted| PERS

    RW -->|">=3 & progressed"| CRIT
    RW -->|"<3 or NO_PROGRESS"| PERS

    OPT -->|validation_passed| CFIN["critic_final_validation\n(Realized caps & cash>=0)"]:::det
    OPT -->|"failed & rework < max"| RW
    OPT -->|failed & exhausted| PERS

    CFIN -->|APPROVED| MOD["moderator\n(Template Two-Level Explanations)"]:::det
    CFIN -->|BLOCKED| PERS
    MOD --> PERS
    PERS --> ENDN((END))
```

### Diagram 3 — Prompt Engineering and LLM Interaction
```mermaid
flowchart LR
    REG["backend/agent/prompts.py\nPROMPT_REGISTRY (v2.0/v2.1 + SHA-256)"] --> SYS["System Prompt\n(Role + Grounding + Negative Rules)"]
    DATA["Validated DB / Tool Facts\n(<MACRO_DATA>, <CANDIDATE_FUNDAMENTALS>, ...)"] --> CTX["Context Assembly"]
    RAW["Untrusted User / RSS Input"] --> ESC["escape_untrusted_text()\n(Neutralize breakout tags)"]
    ESC --> CTX
    SYS --> GOV["LLMGovernanceManager\n(Circuit Breaker + User Quota + 90s Deadline)"]
    CTX --> GOV
    GOV --> LLM["ChatGoogleGenerativeAI\n(gemini-4-hydrogen / XHIGH)"]
    LLM --> PARSE["extract_llm_response_text()\n(Strip thinking blocks)"]
    PARSE --> VAL["Pydantic Schema (NLP) /\nsanitize_guarantee_claims() + min_len"]
    VAL -->|Valid| OUT["Grounded Output + prompt_hash Trace"]
    VAL -->|Invalid / Error / Open CB| FB["Deterministic Rule-Engine Fallback"]
```

### Diagram 4 — Stock Filtering Pipeline (`candidate_selection.py`)
```mermaid
flowchart TD
    S0["NSE EQUITY_L.csv (~2,637) + 72 Verified BSE Listings\n(exchange_universe_sync.py)"] --> S1["1. security_status == 'active'"]
    S1 --> S2["2. Deterministic Active Listing\n(NSE > BSE, non-numeric symbol)"]
    S2 --> S3["3. User Stock / ISIN Exclusions\n(USER_EXCLUDED_SECURITY)"]
    S3 --> S4["4. User Sector Exclusions\n(SECTOR_EXCLUSION_ALIASES)"]
    S4 --> S5["5. Positive Price & Freshness <= 14 Days\n(MISSING_PRICE / STALE_PRICE)"]
    S5 --> S6["6. Liquidity Tier Classification (35d)\nDrop TIER_4_RESTRICTED"]
    S6 --> S7["7. ADTV >= 10,000 & Turnover >= ₹25L\n(Zero-volume fails!)"]
    S7 --> S8["8. Multi-Factor Ranking + Sector Cap Pool\n(0.65 Goal + 0.30 Prompt + 0.05 Sentiment)"]
    S8 --> AUD["universe_exclusion_audit\nSaved in PortfolioVersion.generation_context"]
    S8 --> CRIT["Critic Audit (ROE>=0, D/E<=2.50 non-fin)"]
    CRIT --> OPT["SLSQP Optimizer Final Selection"]
```

### Diagram 5 — LLM and Database Interaction Boundary
```mermaid
flowchart LR
    U["Authenticated User\n(Bearer JWT)"] --> API["FastAPI Router\n(Ownership & Rate Limit Checks)"]
    API --> SVC["Python Service / Graph Node\n(SQLAlchemy Session)"]
    SVC <-->|"SQL Reads/Writes\n(Credentials stay in backend only)"| PG[("PostgreSQL 16\n71 Domain Tables")]
    SVC -->|"Compact Sanitized Data\n(No email, password, JWT, SQL, DB URL)"| LLM["Google Gemini API\n(Zero tools / Zero DB access)"]
    LLM -->|"JSON / Text Only"| SVC
    SVC -->|"Validated Output"| U
```

### Diagram 6 — Core Database ER Diagram (`backend/models/`)
```mermaid
erDiagram
    APP_USERS ||--|| USER_PROFILES : "has"
    APP_USERS ||--o{ USER_PROFILE_VERSIONS : "snapshots"
    APP_USERS ||--o{ INVESTOR_PROFILE_DRAFTS : "drafts"
    APP_USERS ||--o{ FINANCIAL_GOALS : "sets"
    APP_USERS ||--o{ RISK_ASSESSMENTS : "completes"
    RISK_ASSESSMENTS ||--o{ RISK_ASSESSMENT_ANSWERS : "contains"
    RISK_QUESTIONS ||--o{ RISK_QUESTION_OPTIONS : "offers"

    APP_USERS ||--o{ INVESTOR_PORTFOLIOS : "owns"
    INVESTOR_PORTFOLIOS ||--o{ PORTFOLIO_VERSIONS : "versions"
    PORTFOLIO_GENERATION_REQUESTS ||--o{ PORTFOLIO_VERSIONS : "produces"
    STRATEGY_VERSIONS ||--o{ PORTFOLIO_VERSIONS : "configures"
    PORTFOLIO_VERSIONS ||--o{ PORTFOLIO_SECURITY_DECISIONS : "holds"
    PORTFOLIO_VERSIONS ||--o{ PORTFOLIO_VERSION_CONSTRAINTS : "enforces"
    PORTFOLIO_VERSIONS ||--o{ RECOMMENDATION_EXPLANATIONS : "explains"
    PORTFOLIO_VERSIONS ||--o{ PORTFOLIO_PERFORMANCE_SNAPSHOTS : "tracks"

    COMPANIES ||--o{ SECURITIES : "issues"
    SECURITIES ||--o{ INSTRUMENT_LISTINGS : "lists"
    EXCHANGES ||--o{ INSTRUMENT_LISTINGS : "hosts"
    INSTRUMENT_LISTINGS ||--o{ MARKET_PRICES : "prices"
    SECURITIES ||--o{ FUNDAMENTAL_METRICS : "reports"
    SECURITIES ||--o{ PORTFOLIO_SECURITY_DECISIONS : "selected_in"

    APP_USERS ||--o{ EXISTING_PORTFOLIOS : "imports"
    EXISTING_PORTFOLIOS ||--o{ EXISTING_PORTFOLIO_HOLDINGS : "contains"
    EXISTING_PORTFOLIOS ||--o{ PORTFOLIO_DIAGNOSES : "audits"

    APP_USERS ||--o{ BACKTEST_RUNS : "executes"
    BACKTEST_RUNS ||--o{ BACKTEST_EQUITY_POINTS : "plots"
    BACKTEST_RUNS ||--o{ BACKTEST_TRADES : "records"
    BACKTEST_RUNS ||--o{ BACKTEST_STOCK_CONTRIBUTIONS : "attributes"
```

### Diagram 7 — Portfolio Weight & Whole-Share Calculation
```mermaid
flowchart LR
    P["Risk Tier & Capital\n(e.g., Moderate, ₹1,00,000)"] --> CNT["determine_optimal_holding_count()\n(4–20 floored by ceil(100/cap))"]
    CNT --> MOM["Expected Returns μ & Covariance Σ\n(50% Prior + 50% Empirical 252d DB)"]
    MOM --> SOL["SciPy SLSQP\nmin 0.5·λ·wᵀΣw − wᵀμ\n(Sum=1, Stock/Sector Caps)"]
    SOL -->|"Fallback if needed"| WF["_sector_constrained_fallback()\n(Iterative Water-Fill)"]
    SOL --> POST["Prune <0.5% + Project Caps\n+ Round 4 Decimals"]
    WF --> POST
    POST --> INT["calculate_integer_shares_and_amounts()\nshares = floor(target_amt / price)"]
    INT --> VAL["PortfolioValidator + critic_final_validation\n(Caps OK, Integer Shares, Cash >= 0)"]
    VAL --> OUT["Final Portfolio Holdings\n+ Exact Residual Cash"]
```
