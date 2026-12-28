# Lucid — Complete End-to-End Stock Recommendation Journey Explained

> **Who this document is for:** Anyone who wants to understand—in plain, everyday English—how Lucid turns a user's sentence (like _"I have ₹3.5 lakh to invest for 5 years"_) into a final recommended Indian stock portfolio. No prior knowledge of Lucid, stock screening, AI agents, LLMs, prompt engineering, SQL, or math optimization is assumed. Every detail below comes directly from Lucid's executable source code and live `portfolio_dev` PostgreSQL database (`main`, commit `8c7ef1f` + audit fixes documented in Section 14).

---

## Visual Overview

![Diagram 1 — Complete User-to-Portfolio Recommendation Journey](docs/diagrams/rec_01_user_to_portfolio_journey.png)

_(Editable Mermaid source: [`docs/diagrams/rec_01_user_to_portfolio_journey.mmd`](docs/diagrams/rec_01_user_to_portfolio_journey.mmd))_

---

## Step 1 — Opening Lucid and Sharing Your Requirements

### 1. What happens?

When you create an account or log into Lucid and click **+ New Portfolio**, you have two ways to tell the app what you need:

- **Natural-Language Mode** (_"Tell Lucid what you're looking to achieve"_): You write in ordinary English.
- **Guided 6-Step Wizard Mode** (the default tab): You click through structured screens—_About You_, _Financial Goal_, _Capital & Horizon_, _Risk Assessment_, _Preferences & Safety_, and _Review & Confirm_.

### 2. Why is it necessary?

First-time investors often do not know financial jargon like _"beta"_ or _"drawdown"_—plain English feels natural. At the same time, a math engine cannot safely guess missing facts from vague sentences, so structured forms and clarifying questions fill any gaps cleanly.

### 3. How does Lucid implement it?

- Frontend entry: `frontend/src/app/page.tsx` renders `<OnboardingWizard>` (`frontend/src/components/OnboardingWizard.tsx`, defaulting to `wizardMode = "guided"`).
- Switching to Natural-Language mode renders `<NLPOnboardingSection>` (`frontend/src/components/NLPOnboardingSection.tsx`).
- Clicking **Analyze My Requirements** always sends `analysis_mode: "replace"` to `POST /api/v1/profile/extract-from-text`—so old extracted answers are never accidentally blended into a brand-new prompt.
- Answering a follow-up question or editing a field inline sends `analysis_mode: "continue"` with `base_draft_id` to merge only the new or corrected facts.

### 4. Practical example

Suppose a user types:

> _"I am 29 years old and work as a software architect. I have ₹3.5 lakh to invest for five years. I want long-term wealth creation and would prefer to avoid companies with excessive debt. I do not want exposure to the IT sector."_

Notice what **is** said (age 29, occupation software architect, ₹3.5 lakh, 5 years, wealth creation, avoid high debt, exclude IT) and what is **not** said (risk tolerance, emergency fund size, investing experience).

### 5. Technical explanation

- `OnboardingWizard` collects: `experience`, `knowledge`, `mobileNumber`, `goalType`, `goalName`, `targetCorpus`, `capital`, `horizonMonths`, 5 questionnaire `answers`, and `excludedSectors` (hardcoded toggle pills: `Tobacco`, `Alcohol`, `Gambling`, `Defense`, `Fossil Fuels`).
- `handleGeneratePortfolio` (`frontend/src/app/page.tsx`) submits `POST /api/v1/portfolio-generation-requests` with `investment_amount`, `investment_horizon_months`, `risk_category`, `risk_assessment_id`, `nlp_draft_id`, `preferences`, and `user_prompt`.
- Note: `handleGeneratePortfolio` (`frontend/src/app/page.tsx`) now forwards `excluded_sectors`, `preferred_sectors`, `included_sectors_only`, `sector_preference_mode`, `excluded_instruments`, and weight caps (and backend `PortfolioPreferences` accepts `excluded_securities` as an alias for `excluded_instruments`).

### 6. What can go wrong?

- If you edit the text box after analyzing, the UI marks the preview stale (`isStale = true`) and locks the submit buttons until you click **Re-Analyze Now**.
- Editing or clicking "Quick Inspiration Prompts" only fills the text box—it never bypasses real extraction.
- The wizard's 5 thematic exclusion pills (`Tobacco`, `Alcohol`, `Gambling`, `Defense`, `Fossil Fuels`) are now backed by documented `THEMATIC_EXCLUSION_RULES` (`USER_EXCLUDED_THEME`, verified symbols + word-boundary keywords + sector codes with renewables exempt from Fossil Fuels), alongside real DB sector pills (`IT & Software`, `Banking & Financials`, `Metals & Mining`, `Power & Utilities`).

### 7. Evidence

- `frontend/src/app/page.tsx` (`handleGeneratePortfolio`)
- `frontend/src/components/OnboardingWizard.tsx` (`wizardMode`, Steps 1–6)
- `frontend/src/components/NLPOnboardingSection.tsx` (`handleAnalyzeReplacement`, `handleContinuationUpdate`)
- `backend/schemas/__init__.py` (`PortfolioPreferences`, `PortfolioGenerationRequestCreate`)

---

## Step 2 — Natural-Language (NLP) Extraction

### 1. What happens?

When you click **Analyze My Requirements**, Lucid reads your sentence twice:

1. First with **strict Python rules** (regular expressions and financial normalizers).
2. Then with **Google Gemini (`gemini-4-hydrogen`, thinking level `HIGH`; legacy `XHIGH` normalized automatically)** if an API key is configured and the governance breaker is healthy.

It compares both outputs carefully and throws away anything the LLM guessed without exact words backing it up in your sentence.

### 2. Why is it necessary?

Language models are great at understanding messy human phrasing—like _"₹3.5L"_ or _"around five years"_—but they sometimes confuse numbers (for example, turning _"29-year-old"_ into a _29-year investment horizon_) or guess preferences from a job title (_"software architect" → IT stocks_). Pairing the LLM with deterministic checks stops those mistakes.

### 3. How does Lucid implement it?

1. `POST /api/v1/profile/extract-from-text` (`backend/api/v1/profile.py`) enforces `MAX_NLP_INPUT_LENGTH = 8000` characters, deduplicates identical `replace` requests via SHA-256 `input_fingerprint`, and calls `extract_investor_profile_nlp(..., user_id=str(current_user.user_id))`.
2. `deterministic_extract_investor_profile()` (`backend/portfolio_engine/nlp_profile_extractor.py`) runs first as the factual backbone.
3. Text is split into chunks of up to `2,400` characters and wrapped in `<UNTRUSTED_INVESTOR_TEXT>...</UNTRUSTED_INVESTOR_TEXT>` via `escape_untrusted_text()` (`backend/agent/prompts.py`).
4. Gemini is called using prompt `PT-07` (`lucid.nlp.profile_extractor`, v`2.1.0`, `temperature=0.2`). _(Full verbatim prompt is in [`LUCID_COMPLETE_LLM_PROMPT_CATALOG.md`](LUCID_COMPLETE_LLM_PROMPT_CATALOG.md).)_
5. The model returns structured JSON via native `ChatGoogleGenerativeAI.with_structured_output(_LLMExtractionPayload, method="json_schema", include_raw=True)` (with clean fallback to prompt instructions + fence stripping + Pydantic validation if schema decoding is unavailable). Telemetry `record_success()` runs **only after** schema validation passes.
6. Cross-validators reject any LLM number that collides with age, birth year, retirement age, salary, calendar years, or missing money/horizon cues, and verify every sector phrase appears in the source text outside occupation/FD nouns.
7. Risk is **always re-scored deterministically**—the LLM's `risk_category` is ignored completely.
8. A draft row is saved into PostgreSQL `investor_profile_drafts` (JSONB `structured_payload`) with concurrency locking (`WITH FOR UPDATE` on `app_users`) so slower older requests can never overwrite newer edits.

_(Does Lucid use custom tokenization? **No.** Text goes directly to Gemini's built-in tokenizer via `langchain-google-genai`; Python uses regexes and `re.split` only for deterministic normalization.)_

### 4. Practical example

Input: _"I am 29 years old, have ₹3.5 lakh to invest and want to invest for five years."_

- Extracted explicitly:
  - `age`: `29` (`source_span: "29 years old"`)
  - `initial_lump_sum`: `350000.0` (normalized from `₹3.5 lakh`)
  - `horizon_months`: `60` (5 years)
- Kept **blank / pending** (never invented!):
  - `risk.tolerance_category`: `unassessed`
  - `risk.capacity_category`: `unassessed`
  - `emergency_fund_status`: `"unspecified"`
  - `experience_level`: `"unspecified"`
  - `preferred_sectors`: `[]`, `excluded_sectors`: `[]`

### 5. Technical explanation

- `backend/portfolio_engine/nlp_normalizers.py`: `_strip_non_monetary_context()`, `_mask_non_horizon_numeric_spans()`, `extract_investment_horizon_detailed()`, `extract_sectors_detailed()`, `_mask_non_investment_sector_nouns()`.
- `backend/portfolio_engine/nlp_profile_extractor.py`: `_invoke_llm_for_chunk()`, `extract_investor_profile_nlp()`.
- `backend/schemas/nlp_profile.py`: `ExtractedFieldMeta` tracks `status` (`PROVIDED`, `EXPLICITLY_UNDECIDED`, `EXPLICITLY_DECLINED`, `NOT_PROVIDED`, `AMBIGUOUS`, `CONFLICTING`, `INVALID`, `DERIVED`), `source_span`, `extraction_source`, `is_derived`, `is_approximate`, and `requires_confirmation`.
- Note on prompt metadata: after our audit fix, `extraction_metadata` stores `prompt_id`, `prompt_version`, and `prompt_hash`, and `NLPOnboardingSection.tsx` only shows the Gemini badge when `llm_used` is `true` (otherwise displaying `"DETERMINISTIC RULE ENGINE • NO LLM CALL USED"`).

### 6. What can go wrong?

- If no Gemini API key is configured, or the circuit breaker is open, or Gemini returns invalid JSON, extraction gracefully falls back to the deterministic engine (unless `require_llm=true`, which returns HTTP `503`).
- Contradictions (e.g., _"high returns with zero risk"_, _"short 6-month horizon + aggressive"_) set `risk_assessment_status = CONFLICT_RESOLUTION_REQUIRED` and block generation.
- All 15 extractable `_LLMExtractionPayload` fields (`monthly_income`, `annual_income`, `age_range_label`, `birth_year`, `date_of_birth`, `target_retirement_age`, `quarterly_contribution`, `annual_contribution`, `contribution_type`, `capital_status`, `experience_years`, `company_characteristics`, `existing_holdings`, `has_contradiction`, `contradiction_notes`) are now reconciled onto `det_profile` with deterministic cross-validation (only `risk_category` remains deliberately ignored so deterministic suitability always owns risk).
- Hardened in latest closure pass: native `json_schema` `with_structured_output` enabled on `ChatGoogleGenerativeAI`, legacy `XHIGH` normalized to SDK-valid `HIGH`, `HoldingsView.tsx`/`ExplainabilityView.tsx` wired exclusively to live DB ratios (`N/A` when absent), Wizard Step 5 pickers added for `preferred_sectors` / `included_sectors_only` / `excluded_securities`, raw API `POST /portfolio-generation-requests` fails closed with `HTTP 422` when no risk category/assessment exists, and `LUCID_AUTO_SYNC_FUNDAMENTALS` defaults ON in live runtime (off under `pytest`).

### 7. Evidence

- `backend/api/v1/profile.py` (`extract_profile_from_text`)
- `backend/portfolio_engine/nlp_profile_extractor.py`
- `backend/portfolio_engine/nlp_normalizers.py`
- `backend/agent/prompts.py` (`PROMPT_REGISTRY["nlp_profile_extractor"]`)
- Verified tests: `backend/tests/test_nlp_comprehensive_suite.py`, `backend/tests/test_nlp_semantic_field_extraction.py`, `backend/tests/test_end_to_end_recommendation_audit_fixes.py`.

---

## Step 3 — Investor Profile Formation

### 1. What happens?

Lucid combines everything confirmed from the NLP draft and/or guided form into a structured investor snapshot, labeling what came from the user, what was calculated from the user's words, what is still missing, and what comes from Lucid's built-in risk policies.

### 2. Why is it necessary?

Missing data should never quietly turn into `0`, `false`, or `"moderate"`. Tracking provenance explicitly prevents recommending an equity portfolio to someone who never stated an amount, goal, or comfort with loss.

### 3. How does Lucid implement it?

Core PostgreSQL tables:

- `app_users` — login identity and account status.
- `user_profiles` + `user_profile_versions` — `display_name`, `country_code`, `preferred_currency`, `investment_experience`, `investment_knowledge_level` _(note: age, occupation, income, and emergency reserve live inside the draft JSONB, not as columns on `user_profiles`)_.
- `investor_profile_drafts` — full versioned `StructuredInvestorProfile` JSONB draft (`status`: `draft`, `awaiting_clarification`, `awaiting_confirmation`, `confirmed`, `superseded`, `failed`).
- `financial_goals` — saved goals (`goal_name`, `goal_type`, `target_amount`, `target_date`).
- `risk_assessments` + `risk_assessment_answers` — completed questionnaire scores and tier.
- _(Relational preference tables `user_sector_preferences` and `user_security_preferences` are now written on `confirm_profile_draft` and read as fallback defaults in `POST /portfolio-generation-requests` when the client omits explicit preferences.)_

### 4. Practical example

Representative excerpt of a `StructuredInvestorProfile` draft:

```json
{
  "capital": { "initial_lump_sum": 350000.0, "capital_status": "specified" },
  "horizon_months": 60,
  "horizon_years": 5.0,
  "goals": [{ "goal_name": "Wealth Creation", "goal_type": "wealth_creation" }],
  "risk": {
    "tolerance_category": "unassessed",
    "capacity_category": "unassessed",
    "emergency_fund_status": "unspecified",
    "risk_assessment_status": "pending_insufficient_data"
  },
  "preferences": {
    "preferred_sectors": [],
    "excluded_sectors": ["Information Technology"],
    "sector_preference_mode": "exclude_selected"
  },
  "eligible_for_portfolio_generation": false,
  "missing_mandatory_fields": [
    "risk_tolerance",
    "emergency_reserve",
    "experience_level"
  ]
}
```

### 5. Technical explanation

What blocks what?

| Missing Field                                                                    | Blocks NLP Risk Tier?                                                                                            | Blocks NLP `eligible_for_portfolio_generation`?                     | Blocks `POST /portfolio-generation-requests`?                          |
| -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `investment_amount` (or undecided/refused/range)                                 | No                                                                                                               | **Yes**                                                             | **Yes** (`> ₹1,000` required)                                          |
| `horizon_months`                                                                 | Yes (if no emergency fund or growth/aggressive)                                                                  | **Yes**                                                             | No (schema defaults to `60`)                                           |
| `goals` / objective                                                              | No                                                                                                               | **Yes**                                                             | No                                                                     |
| `risk.tolerance_category`                                                        | **Yes**                                                                                                          | **Yes**                                                             | Only if `"unassessed"` sent (else defaults to `"moderate"` if omitted) |
| `emergency_fund_status`                                                          | Yes for growth/aggressive or missing horizon; no for conservative/moderate w/ horizon (`PRELIMINARY_INCOMPLETE`) | Only when `PENDING_INSUFFICIENT_DATA` (verified gap—see Section 14) | No                                                                     |
| `experience_level`                                                               | Caps aggressive→moderate if `"beginner"`                                                                         | **Yes**                                                             | No                                                                     |
| Contradictions / ambiguous bank subsector                                        | **Yes**                                                                                                          | **Yes**                                                             | Only via draft eligibility check                                       |
| `sector_preferences` (`UNSPECIFIED`), `age`, `occupation`, `full_name`, `income` | **No (optional)**                                                                                                | **No (optional)**                                                   | **No (optional)**                                                      |

### 6. What can go wrong?

- **Fixed in v2.9**: Clicking _Confirm & Generate Portfolio_ from NLP mode sets `draft_confirmed: true` (and returns `saved_goal_id` / `saved_risk_assessment_id`) so `OnboardingWizard` no longer duplicates `POST /goals`, `POST /risk-assessments`, or `PATCH /profile`.
- **Fixed in v2.9**: `confirm_profile_draft` now returns HTTP `422` for drafts with unresolved contradictions or incomplete eligibility (unless `allow_incomplete_confirmation=true` is passed explicitly; incomplete drafts use `/save`).

### 7. Evidence

- `backend/models/users.py`, `backend/models/investor.py`, `backend/schemas/nlp_profile.py`
- `backend/portfolio_engine/nlp_suitability_engine.py` (`evaluate_completeness_and_clarifications`)
- `backend/api/v1/profile.py` (`confirm_profile_draft`)

---

## Step 4 — Deterministic Risk Assessment

### 1. What happens?

Your final risk label (`very_conservative`, `conservative`, `moderate`, `growth`, or `aggressive`) is calculated by **pure Python rules**—never invented by the LLM. Lucid separates **risk tolerance** (how calmly you handle market swings emotionally) from **risk capacity** (how much loss your finances can safely absorb) and takes the **safer (lower)** of the two.

### 2. Why is it necessary?

A 25-year-old who _wants_ 25% returns but has zero emergency savings and needs the money in 8 months cannot safely take aggressive equity risk. Taking `min(tolerance, capacity)` protects the investor.

### 3. How does Lucid implement it?

**Path A — 5-Question Seeded Questionnaire** (`backend/seed/seed_questionnaire.py`, `backend/api/v1/risk_assessments.py:calculate_risk_scores`):

- `INVESTMENT_HORIZON` (weight `0.20`, `capacity`): 20 / 40 / 70 / 100
- `PRIMARY_OBJECTIVE` (weight `0.25`, `tolerance`): 20 / 40 / 65 / 95
- `MARKET_DOWNTURN_REACTION` (weight `0.25`, `tolerance`): 10 / 35 / 70 / 100
- `INVESTMENT_KNOWLEDGE` (weight `0.15`, `knowledge` — contributes to overall fallback only): 25 / 60 / 90
- `EMERGENCY_FUND_BUFFER` (weight `0.15`, `capacity`): 20 / 55 / 95

Score thresholds: `<35` → `very_conservative` (rank 1), `<50` → `conservative` (2), `<70` → `moderate` (3), `<85` → `growth` (4), `≥85` → `aggressive` (5).

Safety overrides:

- Zero emergency fund (`score ≤ 25`) caps `capacity` at `conservative` (rank 2).
- Horizon `< 1 year` (`score ≤ 25`) caps `capacity` at `conservative` (rank 2).
- No investment knowledge (`score ≤ 25`) caps `tolerance` at `moderate` (rank 3).
- Final tier: `min(tolerance_rank, capacity_rank)`.

_(Audit fix applied: `OnboardingWizard.tsx` live preview now matches this exact formula and includes `very_conservative`; `suitability_assessment_tool` in `backend/agent/tools.py` now preserves `VERY_CONSERVATIVE` instead of downgrading it to `MODERATE`!)_

**Path B — NLP Separated Assessment** (`backend/portfolio_engine/nlp_suitability_engine.py`):

- Extracts stated tolerance (audit fix: `"moderately aggressive"` now matches `GROWTH` before `"moderate"`, and negation guards block `"not aggressive"` / `"no high risk"`).
- Evaluates objective capacity from `emergency_fund_status` and `effective_horizon`.
- Computes `risk_requirement` purely for context (never upgrades your tier).
- Checks 4 deterministic contradiction rules.

### 4. Practical example

Two investors both invest **₹3,50,000** for 5 years:

- **Investor A (`very_conservative`):** max single stock **15%**, max sector **35%**, min holdings **7**, risk aversion `λ = 10.0`, target return prior `8.0%`.
- **Investor B (`aggressive`):** max single stock **25%**, max sector **40%**, min holdings **4**, risk aversion `λ = 1.0`, target return prior `18.0%`.

### 5. Technical explanation

Exact policy table from `backend/portfolio_engine/policy.py` (`RISK_PROFILE_POLICIES`):

| Risk Category       | Target Return Prior | Max Single Stock | Max Sector | Risk Aversion (`λ`) | Min Holdings | Max Portfolio Beta _(defined, not yet enforced in SLSQP)_ |
| ------------------- | ------------------: | ---------------: | ---------: | ------------------: | -----------: | --------------------------------------------------------: |
| `very_conservative` |              `8.0%` |          `15.0%` |    `35.0%` |              `10.0` |          `7` |                                                    `0.90` |
| `conservative`      |             `10.0%` |          `20.0%` |    `35.0%` |               `6.0` |          `5` |                                                    `1.05` |
| `moderate`          |             `12.5%` |          `25.0%` |    `40.0%` |               `3.5` |          `4` |                                                    `1.25` |
| `growth`            |             `15.0%` |          `25.0%` |    `40.0%` |               `2.0` |          `4` |                                                    `1.45` |
| `aggressive`        |             `18.0%` |          `25.0%` |    `40.0%` |               `1.0` |          `4` |                                                    `1.65` |

### 6. What can go wrong?

- **Fixed in v2.9**: `POST /api/v1/risk-assessments` now returns HTTP `422` listing missing required active question codes instead of saving a partial questionnaire as `"completed"`.
- **Fixed in v2.9**: `PRELIMINARY_INCOMPLETE` (missing emergency reserve) now blocks `eligible_for_portfolio_generation`, and `TARGET_VOL_BY_CATEGORY` uses distinct realistic volatility corridors (`7.5 / 10.5 / 14.0 / 18.5 / 24.0%`).
- **Fixed in v2.9**: `max_portfolio_beta` in `policy.py` is now enforced as an SLSQP inequality constraint when feasible on the candidate pool (explicitly tagging `beta_constraint_status="RELAXED_POOL_INFEASIBLE"` if infeasible).

### 7. Evidence

- `backend/api/v1/risk_assessments.py` (`calculate_risk_scores`)
- `backend/portfolio_engine/nlp_suitability_engine.py` (`_extract_stated_risk_tolerance`, `evaluate_separated_risk_assessment`)
- `backend/portfolio_engine/policy.py` (`RISK_PROFILE_POLICIES`)
- `frontend/src/components/OnboardingWizard.tsx` (`computeFiduciaryRiskCategory`)

---

## Step 5 — Retrieving the NSE / BSE Stock Universe

### 1. What happens?

Lucid does **not** pick stocks from a tiny handwritten list of favorites. It loads the full active NSE/BSE equity master stored in PostgreSQL—currently **2,637 companies / securities** and **2,709 exchange listings** (live `portfolio_dev` verified on `2026-12-28`).

### 2. Why is it necessary?

First, let's clarify 6 common stock-market words using **Reliance Industries**:

- **Company**: The legal business (_Reliance Industries Limited_).
- **Security**: The financial instrument issued by that company (ordinary equity shares).
- **Stock**: Everyday word for an equity security.
- **ISIN**: A globally unique 12-character barcode for that security (`INE002A01018`). Both NSE and BSE point to the **same** ISIN!
- **Exchange Listing**: One stock exchange's market entry for that security (NSE symbol `RELIANCE`, BSE scrip code `500325`).
- **Trading Symbol**: The short ticker you search (`RELIANCE` on NSE).

Deduplicating by `security_id` / ISIN stops Lucid from ever accidentally buying the same company twice (once on NSE and once on BSE)!

### 3. How does Lucid implement it?

- **NSE Universe Sync** (`backend/market_data/exchange_universe_sync.py`):
  - `sync_nifty500_universe()` downloads `https://archives.nseindia.com/content/indices/ind_nifty500list.csv` (cached locally in `backend/data/raw/`).
  - `sync_nse_equity_master()` downloads `https://archives.nseindia.com/content/equities/EQUITY_L.csv` (2,658 equity rows) and enriches sectors from Nifty Total Market, Nifty 500, and Nifty Microcap 250 CSVs. Unmapped symbols default to `("GENERAL", "General")`.
- **BSE Dual Listings** (`sync_bse_equity_master()` + `ensure_bse_exchange_and_listings()`):
  - Attempts live BSE scrip-master synchronization (`api.bseindia.com` `ListofScripData`), mapping active BSE scrip codes by ISIN onto NSE securities, and falls back honestly to the **72 verified stocks** in `backend/services/exchange_registry.py` (`VERIFIED_STOCKS`) when BSE blocks automated access or network is unavailable (`source_mode` reported dynamically in `reconcile_universe_against_exchanges`).
- **Daily Price Updates** (`backend/services/market_data_scheduler.py`):
  - Downloads OHLCV price history from `yfinance` (`.NS` and `.BO` tickers) into `market_prices`. Live count (`2026-12-28`): **236,575 rows** covering `2021-05-20` to latest NSE/BSE trading day **`2026-12-24`** (`2,669` bars; Dec 25 was Christmas holiday, Dec 26–27 weekend).
- **Is the universe hardcoded or dynamic?**
  - **Universe & Filtering: Dynamic** (reads live PostgreSQL `securities` + `instrument_listings` + `market_prices`; if 0 or `< 3` stocks pass filters, generation fails cleanly with HTTP `422`—there is **no** hidden fallback stock basket!).
  - **Factors Fallback: DB-Backed with Explicit Provenance** (`fundamental_metrics` now stores **2,601 / 2,637 securities** (`34,871` rows, covering **`2,598 / 2,598` = `100.0%`** fresh-price active NSE equities); only missing fields fall back to `EQUITY_FACTORS` / neutral baselines with `is_estimated=True` and `missing_metrics` flags).

### 4. Practical example (Live `portfolio_dev`, verified `2026-12-28`)
| Database Table | Live Observed Count | Breakdown / Note |
|---|---:|---|
| `companies` | **2,637** | **`2,594` (`98.4%`)** in 14 named sectors, `43` (`1.6%`) in `'General'` |
| `securities` | **2,637** | All `security_type='stock'`, `security_status='active'` |
| `instrument_listings` | **2,709** | `2,603` NSE active, `34` NSE suspended, `72` BSE active |
| Dual-listed (active NSE + BSE) | **72** | Deduplicated to 1 primary listing (NSE preferred) |
| `market_prices` | **236,575** | `2021-05-20` to **`2026-12-24`** (latest trading day; `2,669` bars) |
| Listings w/ ≥20 / ≥60 / ≥200 price rows | **2,709 / 99 / 96** | Backtesting depth concentrated in ~96 core equities |
| `fundamental_metrics` | **34,871** | **`2,601` distinct securities** (`2,598/2,598` fresh active NSE; synced `2026-12-28`) |
| `benchmark_index_observations` | **7 series** | All 7 (`NIFTY_50/500_TRI`, `NIFTY_50_PRI`, `MIDCAP_150/SMALLCAP_250 PRI/TRI`) to **`2026-12-24`** |
| `economic_observations` | **1,798** | All 5 indicators incl. `INDIA_VIX` updated **`2026-12-28`** |
| `market_news_articles` | **9** | All 5 live RSS feeds OK; latest retrieved **`2026-12-28`** |

| Database Table                          | Live Observed Count | Breakdown / Note                                                 |
| --------------------------------------- | ------------------: | ---------------------------------------------------------------- |
| `companies`                             |           **2,637** | `2,594` (`98.4%`) in named sectors, `43` (`1.6%`) in `'General'`      |
| `securities`                            |           **2,637** | All `security_type='stock'`, `security_status='active'`          |
| `instrument_listings`                   |           **2,709** | `2,603` NSE active, `34` NSE suspended, `72` BSE active          |
| Dual-listed (active NSE + BSE)          |              **72** | Deduplicated to 1 primary listing (NSE preferred)                |
| `market_prices`                         |         **236,333** | `2021-05-20` to `2026-12-24` across all `2,709` listings         |
| Listings w/ ≥20 / ≥60 / ≥200 price rows | **2,709 / 99 / 96** | Backtesting depth concentrated in ~96 core equities              |
| `fundamental_metrics`                   |           **8,171** | Only **61 distinct securities** (`PE`/`PB`/`BETA` stored for 2!) |

### 5. Technical explanation — Actual SQLAlchemy Query

From `CandidateUniverseSelector.select_eligible_candidates()` (`backend/portfolio_engine/candidate_selection.py`):

```python
# 1. Grouped 30-day average volume bounded by target_date (look-ahead fix applied)
vol_rows = (
    self.db.query(MarketPrice.listing_id, func.avg(MarketPrice.volume))
    .filter(MarketPrice.price_date >= vol_cutoff, MarketPrice.price_date <= target_date)
    .group_by(MarketPrice.listing_id)
    .all()
)

# 2. All active securities + eager-loaded listings/exchanges + company sector taxonomy
securities = (
    self.db.query(Security)
    .options(
        selectinload(Security.listings).joinedload(InstrumentListing.exchange),
        joinedload(Security.company)
        .selectinload(Company.industries)
        .joinedload(CompanyIndustry.industry)
        .joinedload(Industry.sector),
    )
    .filter(Security.security_status == "active")
    .all()
)

# 3. Batch latest close price per listing bounded by target_date
max_date_subq = (
    self.db.query(MarketPrice.listing_id, func.max(MarketPrice.price_date).label("max_date"))
    .filter(MarketPrice.price_date <= target_date)
    .group_by(MarketPrice.listing_id)
    .subquery()
)
latest_rows = (
    self.db.query(MarketPrice.listing_id, MarketPrice.price_date, MarketPrice.close_price)
    .join(
        max_date_subq,
        (MarketPrice.listing_id == max_date_subq.c.listing_id)
        & (MarketPrice.price_date == max_date_subq.c.max_date),
    )
    .all()
)
```

SQL applies only `security_status = 'active'` and date bounds; all remaining filters run in Python on the batch-loaded rows.

### 6. What can go wrong?

- **Fixed in v2.9**: `sync_nse_equity_master` now updates `trading_status` on `SERIES` changes, refreshes `General` companies when index CSVs map them, guards against ISIN collisions, and marks absent listings `delisted` + `delisted_on` **only** when a full live `EQUITY_L.csv` download succeeds (`>= 1,500` rows, never on cache fallback).
- **Fixed in v2.9**: `data_source_priority()` in `quality.py`, `candidate_selection.py`, and `factors.py` prioritizes live feeds (`yfinance_*`/`nse_*`/`bse_*`) over `simulated_*`/`demo_source`, flags stale `period_end_date` (`>540` days) and `is_estimated`, and exposes `scripts/sync_fundamentals.py` + `EPS_GROWTH` derivation (gated scheduler opt-in via `LUCID_AUTO_SYNC_FUNDAMENTALS=1`).
- **Live `portfolio_dev` backfill (`2026-12-28`, zero simulated data, COMPLETE)**: Three live `enrich_sectors_and_fundamentals_from_yfinance()` passes (`errors_count: 0`, `rate_limited: false` on final pass) + 3 additional `archives.nseindia.com` sectoral CSV hits (`PSB`, `DBCORP`, `MPSLTD`) reduced `'General'` companies from `1,892` → **`43`** (**`2,594 / 2,637` = `98.4%`** in named sectors; `2,637` 1-to-1 `company_industries` rows) and expanded `fundamental_metrics` from `61` → **`2,601 / 2,637` distinct securities (`98.6%`, `42.6×`, `34,871` rows)** — covering **`2,598 / 2,598` (`100.0%`)** fresh-price active NSE equities! Only `43` thinly-traded/distressed/dummy listings remain `'General'` (no Yahoo taxonomy available).

### 7. Evidence

- `backend/market_data/exchange_universe_sync.py` (`sync_full_exchange_universe`)
- `backend/services/exchange_registry.py` (`VERIFIED_STOCKS`)
- `backend/services/market_data_scheduler.py` (`run_market_data_sync_cycle`)
- `backend/portfolio_engine/candidate_selection.py` (`select_eligible_candidates`)

---

## Step 6 — Stock & Sector Restrictions (and What Happens When None Are Given)

![Diagram 2 — Stock Filtering & Screening Pipeline](docs/diagrams/rec_02_stock_filtering_pipeline.png)

_(Editable Mermaid source: [`docs/diagrams/rec_02_stock_filtering_pipeline.mmd`](docs/diagrams/rec_02_stock_filtering_pipeline.mmd))_

### 1. What happens?

Every investor restriction behaves differently depending on exact wording:

| User Statement                                | Extracted Mode (`SectorPreferenceMode`) | Actual Effect After Audit Fixes                                                                                                 |
| --------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| _"Exclude IT"_ / _"Avoid IT"_                 | `EXCLUDE_SELECTED`                      | Removes all stocks in `TECH` / `Information Technology` (`USER_EXCLUDED_SECTOR`)                                                |
| _"Include only Banking"_ / _"Only Banking"_   | `INCLUDE_ONLY`                          | Strict allowlist when passed via `included_sectors_only` or `sector_preference_mode="INCLUDE_ONLY"` (`OUTSIDE_ALLOWED_SECTORS`) |
| _"Prefer Banking and Pharma"_                 | `PREFER_SELECTED` _(fixed!)_            | **Soft tilt only** (`+0.15` alpha boost in ranking)—other sectors stay eligible                                                 |
| _"No sector restrictions"_ / _"Open to all"_  | `UNRESTRICTED`                          | Clears prior exclusions in follow-up mode; zero user sector restrictions                                                        |
| _"No sector preferences"_                     | `NO_PREFERENCE`                         | Clears prior preferences; zero user sector restrictions                                                                         |
| _(Nothing mentioned about sectors or stocks)_ | `UNSPECIFIED`                           | **Zero** user restrictions added. All eligible stocks passing standard liquidity/data rules remain candidates!                  |

### 2. Why is it necessary?

If an investor says _"I have ₹3 lakh to invest for five years"_, assuming they want _"only large-cap IT"_ or _"exclude all sectors"_ would completely break trust. Absence of a restriction **never** creates a restriction.

### 3. How does Lucid implement it?

- **Specific stock exclusions**: NLP `extract_excluded_securities()` resolves names/tickers via `company_resolution_service.py` (exact symbol → ISIN → 74 well-known aliases → 7 ambiguous umbrella groups → normalized name → fuzzy match). At screening time (audit fix applied!), `CandidateUniverseSelector` checks `excluded_instruments` against `sec.isin`, **every listing symbol (NSE and BSE scrip codes)**, `sec.security_name`, `company.legal_name`, and `company.common_name`.
- **Sector aliases** (audit fix applied!): `SECTOR_EXCLUSION_ALIASES` maps shorthand inputs like `"IT"`, `"TECH"`, `"PHARMA"`, `"BANKS"`, `"BANK"`, `"OIL"`, `"UTILITIES"`, `"POWER"`, `"REALTY"`, `"INFRA"`, `"METALS"`, `"FMCG"`, `"CHEMICALS"`, `"HEALTHCARE"`, `"TELECOM"` directly to authoritative DB codes/names.
- **Conflict precedence rules**:
  1. Same sentence: **exclusion beats preference** (`preferred = preferred - excluded - soft_limits - lifted_exclusions`).
  2. Follow-up (`continue` mode): latest explicit correction wins (e.g., _"no longer avoid IT"_ lifts the exclusion).
  3. Specific stock exclusion vs preferred sector: the excluded stock is removed even if its sector is preferred.
  4. Strict filter leaves too few stocks: `check_portfolio_feasibility()` fails loudly with HTTP `422` (`SUITABILITY_FEASIBILITY_FAILED`) instead of silently overriding your exclusion.

### 4. Practical example — Stocks Passing vs Failing (Illustrative)

_(Illustrative walkthrough—not live investment advice.)_

| Stock      | Hypothetical Condition                                          | Result & Reason                                                              |
| ---------- | --------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `RELIANCE` | Active NSE+BSE (`500325`), fresh close, high liquidity          | **Passes** — deduplicated to 1 NSE listing, enters ranking                   |
| `TCS`      | User requested `excluded_instruments=["TCS"]` (or `["532540"]`) | **Rejected** — `USER_EXCLUDED_SECURITY`                                      |
| `HDFCBANK` | Active, fresh, liquid, no user restriction                      | **Passes** — enters ranking (and may still be trimmed if outside top `6–20`) |
| `INFY`     | User excluded `"IT"`                                            | **Rejected** — `USER_EXCLUDED_SECTOR`                                        |
| Stock X    | Last DB price is 21 days old (`> 14`)                           | **Rejected** — `STALE_PRICE`                                                 |
| Stock Y    | 30-day average turnover ₹4 lakh (`< ₹25 lakh`)                  | **Rejected** — `LOW_TURNOVER` / `TIER_RESTRICTED`                            |

Passing the filters **does not guarantee** a stock enters the final portfolio—it can still be trimmed by ranking (top `6–20`), dropped by the Critic (`ROE < 0%` or non-financial `D/E > 2.50`), or receive `0%` weight / `0` shares from SLSQP + floor rounding!

### 5. Technical explanation — All Filtering Stages in Exact Execution Order

1. **API pre-gate** (`api/v1/portfolios.py`): rejects `risk_category="unassessed"` and ineligible/superseded `nlp_draft_id`.
2. **Active security SQL**: `Security.security_status == "active"` (`2,637` in live DB).
3. **Primary listing selection**: `(active, NSE, non-numeric, symbol ASC)` — removes `34` NSE-suspended-only listings (`INACTIVE_SECURITY`).
4. **User stock exclusions**: `USER_EXCLUDED_SECURITY`.
5. **User sector exclusions / strict allowlist**: `USER_EXCLUDED_SECTOR` / `OUTSIDE_ALLOWED_SECTORS`.
6. **Price existence & positivity**: `close_price > 0` (`MISSING_PRICE`).
7. **Price freshness**: `price_date <= as_of_date` and `age_days <= 14` (`STALE_PRICE`).
8. **Liquidity tier classification**: T1 (`≥100k sh & ≥₹1 Cr`), T2 (`≥25k & ≥₹25L`), T3 (`≥5k & ≥₹5L`), T4 (`TIER_RESTRICTED`). Default allowed: T1–T3.
9. **ADTV floor**: `avg_30d_volume >= 10,000` (`LOW_LIQUIDITY`, Lucid internal policy—not a statutory SEBI rule).
10. **Daily turnover floor**: `avg_30d_volume × latest_price >= ₹25,00,000` (`LOW_TURNOVER`, Lucid internal policy).
11. **Multi-factor ranking & shortlist trim**: selects top `6..20` stocks before AI research nodes run.
12. **Feasibility check** (`feasibility.py`): `capital >= ₹1,000` (`POL-MINCAP-01`), enough stocks (`≥ ceil(100 / max_stock_pct)`), enough sectors (`≥ max(2, ceil(100 / max_sector_pct))`).
13. **Critic financial audit** (`critic_fiduciary_audit_tool`): rejects `ROE < 0%` (`POL-ROE-01`) or non-financial `D/E > 2.50` (`POL-LEVERAGE-01`), requires `≥3` stocks and `≥2` sectors.

### 6. What can go wrong?

- **Fixed in v2.9**: Thematic exclusions (`Tobacco`, `Alcohol`, `Gambling`, `Defense`, `Fossil Fuels`) now match via `THEMATIC_EXCLUSION_RULES` (`USER_EXCLUDED_THEME`, exempting renewables from `Fossil Fuels`), and `"renewable energy"` is separated from `"oil"`/`"petrochemicals"` in `nlp_normalizers.py`.
- **Fixed in v2.9**: Ambiguous company exclusions (e.g., _"avoid Tata"_) now propagate into `ambiguous_fields=["security_preferences"]`, generate a clarification question, and block generation until resolved.
- **Fixed in v2.9**: User-requested exclusions are placed at the front of `universe_exclusion_audit.sample` (raised to `50` entries) and non-selected/excluded rows (up to `100`) are persisted into `portfolio_security_decisions` (`decision_status='excluded'`, `target_weight_pct=NULL`).
- **Live `portfolio_dev` progress (`2026-12-28`, COMPLETE)**: `'General'` dropped from `1,892` (`71.7%`) → **`43` (`1.6%`)** after three live `yfinance` + NSE sectoral CSV enrichment passes (**`2,594 / 2,637` = `98.4%`** in named sectors; **`2,598 / 2,598` = `100.0%`** fresh-price active NSE equities carry DB fundamentals).

### 7. Evidence

- `backend/portfolio_engine/candidate_selection.py` (`CandidateUniverseSelector`, `SECTOR_EXCLUSION_ALIASES`)
- `backend/portfolio_engine/nlp_normalizers.py` (`extract_sectors_detailed`)
- `backend/portfolio_engine/feasibility.py` (`check_portfolio_feasibility`)
- `backend/agent/tools.py` (`critic_fiduciary_audit_tool`)

---

## Step 7 — What Data Is Collected for Each Candidate Stock (and Sent to LLMs)?

![Diagram 7 — PostgreSQL Database & Agent Data Access Map](docs/diagrams/rec_07_database_and_data_access.png)

_(Editable Mermaid source: [`docs/diagrams/rec_07_database_and_data_access.mmd`](docs/diagrams/rec_07_database_and_data_access.mmd))_

### Verified Metric-to-Agent Data Mapping

| Metric | Actual Source | DB Table / Column | Python Calculation | Sent to LLM? (Exact Node) | Purpose |
|---|---|---|---|---|---|
| Company name, Ticker, Sector | NSE CSVs / seed | `companies`, `securities`, `sectors`, `industries` | `company.industries[0]` | **Yes** (`fundamental`, `strategist`, `critic`; ticker list to `news`) | Identity & diversification |
| Latest Close Price & Date | `yfinance` / demo seed | `market_prices.close_price`, `price_date` | Batch max `price_date <= as_of_date` | **No** | Screening & whole-share sizing |
| Daily Volume / ADTV / Turnover | `yfinance` / demo seed | `market_prices.volume` | 35-day `func.avg(volume) × close` | **No** | Liquidity filtering |
| 30d Realized Volatility | `market_prices.close_price` (`[:12]`) | `market_prices` | Annualized std of log returns × `√252` | **Yes — aggregate only** (`market_analyst`) | Volatility posture |
| P/E Ratio | DB `PE` → `EQUITY_FACTORS` → `22.0` | `fundamental_metrics` | Lookup (`scripts/sync_fundamentals.py`, `2,601` secs / `100%` fresh NSE in DB) | **Yes** (`fundamental`, top 12) | Valuation |
| P/B Ratio | DB `PB` → `3.0` | `fundamental_metrics` | Lookup | **No** | Stored/fallback only |
| ROE | DB `ROE` → `EQUITY_FACTORS` → `0.14` | `fundamental_metrics` | Lookup (XBRL `4*PAT/NW` in Mode B) | **Yes** (`fundamental` top 12, `strategist` top 12, `critic` top 12 — `N/A` if missing) | Profitability |
| Debt-to-Equity (`D/E`) | DB `DEBT_TO_EQUITY` → `EQUITY_FACTORS` → `0.40` | `fundamental_metrics` | Lookup (`% -> decimal` fixed in `adapter.py`) | **Yes** (`fundamental` top 12, `critic` top 12 — `N/A (bank/financial)` for banks!) | Solvency / leverage |
| Dividend Yield | DB `DIVIDEND_YIELD` → `EQUITY_FACTORS` → `0.010` | `fundamental_metrics` | Lookup (`% -> decimal` fixed in `adapter.py`) | **Yes** (`fundamental` top 12, after audit fix) | Income alignment |
| Beta | DB `BETA` → `EQUITY_FACTORS` → `1.00` | `fundamental_metrics` | Stored DB/yfinance beta | **Yes** (`fundamental` top 12, `strategist` top 12, `critic` top 12; `high_beta_ratio` to `market`) | Market sensitivity |
| 3Y CAGR | DB `THREE_YEAR_CAGR` → `EQUITY_FACTORS` → `0.120` | `fundamental_metrics` | Lookup (proxy removed from `adapter.py`) | **Yes** (`fundamental` top 12, after audit fix) | Growth alignment |
| Alpha Score | Computed in Python | In-memory only | `0.65*goal + 0.30*prompt + 0.05*sent + 0.15*pref` | **Yes** (`strategist` top 12) | Candidate ranking |
| Macro & India VIX | `yfinance ^INDIAVIX`/`^NSEI` + DB | `economic_indicators`, `economic_observations` | `detect_market_regime()` | **Yes** (`macro_analyst` + summary to `strategist`) | Regime context |
| News & Governance Flags | DB `market_news_articles` (9 rows, `2026-12-28`) | `market_news_articles`, `news_article_securities` | Keyword taxonomy (`scan_live_rss=False` on hot path; live RSS sync fixed) | **Yes** (`news` top 5 escaped, `critic` top 3 escaped) | Disclosure warnings |

*(Missing metrics: `EPS Growth` is not computed anywhere; `fundamental_metrics` now covers **2,601 / 2,637** securities (`100%` of fresh active NSE), and `data_source` / `imputed_defaults_used` provenance is passed to `fundamental_analyst` so the LLM discloses any fallback figures!)*

---

## Step 8 — The 13-Node Multi-Agent Workflow (Strictly Sequential & Batched)

![Diagram 4 — Actual 13-Node Sequential LangGraph Architecture](docs/diagrams/rec_04_agentic_architecture_13_nodes.png)

_(Editable Mermaid source: [`docs/diagrams/rec_04_agentic_architecture_13_nodes.mmd`](docs/diagrams/rec_04_agentic_architecture_13_nodes.mmd))_

### 1. What happens?

When you click generate, Lucid runs a **13-node sequential LangGraph pipeline** (`create_portfolio_graph(db)` in `backend/agent/graph.py`):

- **7 nodes are 100% deterministic Python** (zero AI calls).
- **6 nodes are hybrid** (run a deterministic Python tool first, then optionally make **1** Gemini call for concise commentary).
- **There are ZERO parallel branches** in `backend/agent/graph.py`.

### 2. Does each agent analyze every stock one by one?

**No!** Imagine 100 eligible stocks pass the database filters:

![Diagram 5 — Stock-by-Stock vs Batched Processing](docs/diagrams/rec_05_batch_vs_per_stock_processing.png)

_(Editable Mermaid source: [`docs/diagrams/rec_05_batch_vs_per_stock_processing.mmd`](docs/diagrams/rec_05_batch_vs_per_stock_processing.mmd))_

1. Python scores **all 100** stocks locally (`0` LLM calls) and trims immediately to `target_pool_size = 6..20` stocks.
2. The remaining 80–94 stocks are **discarded before any AI agent runs**.
3. The 6 hybrid nodes make **6 sequential batched/aggregate Gemini calls total** (up to 8 if optimizer rework loops twice; 0 on fallback)—**NOT** 100 per-stock calls!

### 3. Node Summary & Agent Communication

Nodes communicate exclusively through a shared LangGraph `TypedDict` state (`PortfolioAgentState` in `backend/agent/state.py`) plus `agent_messages` (structured handoff notes from Strategist → Critic → Strategist).

| #   | Node                      | Type          | LLM Batch Slice                        | What It Produces                                                                      |
| --- | ------------------------- | ------------- | -------------------------------------- | ------------------------------------------------------------------------------------- |
| 1   | `manager`                 | Deterministic | 0                                      | Initializes `rework_count=0`, `max_rework_count=2`, `90s` wall deadline               |
| 2   | `suitability`             | Deterministic | 0                                      | Universe filter, ranking trim (`6..20`), policy caps, feasibility gate                |
| 3   | `macro_analyst`           | Hybrid        | 1 call (0 stocks)                      | Regime + VIX + repo/CPI/GDP summary (`PT-01`)                                         |
| 4   | `market_analyst`          | Hybrid        | 1 call (agg, 30d vol `[:12]`)          | Breadth, top 4 sectors, volatility posture (`PT-02`)                                  |
| 5   | `fundamental_analyst`     | Hybrid        | 1 call (`[:12]` stocks)                | Qualitative audit INFO finding (`PT-03`)                                              |
| 6   | `news_analyst`            | Hybrid        | 1 call (`[:8]` syms, `[:5]` news)      | Disclosure & governance summary (`PT-04`)                                             |
| 7   | `analyst` (Strategist)    | Hybrid        | 1 call (`[:12]` stocks)                | Candidate roles (`CORE`/`DEFENSIVE`/`GROWTH`/`DIVERSIFICATION`) + rationale (`PT-05`) |
| 8   | `critic`                  | Hybrid        | 0–1 call (`[:12]` stocks, if approved) | Deterministic solvency checks + optional skeptical prose (`PT-06`)                    |
| 9   | `strategist_rework`       | Deterministic | 0                                      | Drops removable/crowded stock from trimmed slice (stops if `<3` or stalled)           |
| 10  | `optimizer`               | Deterministic | 0                                      | SciPy SLSQP weights + floor whole-share rounding + `PortfolioValidator`               |
| 11  | `critic_final_validation` | Deterministic | 0                                      | Target & realized caps (`+0.05%`), integer shares, cash `≥ -₹0.01`                    |
| 12  | `moderator`               | Deterministic | 0                                      | Template explanation assembly (zero LLM calls!)                                       |
| 13  | `persistence`             | Deterministic | 0                                      | ACID PostgreSQL commit (or rollback + `DB_PERSISTENCE_FAILED`)                        |

---

## Step 9 — Prompts: How Many Exist, Static vs Dynamic, and How They Are Built

![Diagram 3 — Prompt Construction, Governance & LLM Invocation](docs/diagrams/rec_03_prompt_construction_and_llm.png)

_(Editable Mermaid source: [`docs/diagrams/rec_03_prompt_construction_and_llm.mmd`](docs/diagrams/rec_03_prompt_construction_and_llm.mmd))_

- **Total unique prompt templates in Lucid**: **9** (**8** active in `PROMPT_REGISTRY` + **1** standalone CLI smoke-test script `scripts/test_gemini_live.py`).
- **Active production `llm.invoke(...)` SDK statements**: **3** (`nodes.py:275`, `nlp_profile_extractor.py:1020`, `conversational_assistant.py:4202`), serving **8** logical call sites.
- **Static vs Dynamic vs Conditional?**
  - **Static layer**: Role, grounding rules, security rules, and SHA-256 `prompt_hash` stored in `backend/agent/prompts.py`.
  - **Dynamic layer**: Runtime `<MACRO_DATA>`, `<MARKET_DATA>`, `<CANDIDATE_FUNDAMENTALS>`, `<NEWS_SUMMARY_DATA>`, `<CANDIDATE_POOL>`, `<PORTFOLIO_AUDIT_CONTEXT>`, escaped investor text, and candidate ratios (all interpolated fresh per run).
  - **Conditional layer**: `critic_agent` skips Gemini entirely if deterministic audit rejects; `conversational_assistant` appends `<ACTIVE_PORTFOLIO>` only when holdings exist; `nlp_profile_extractor` splits inputs >2,400 chars into multiple calls.
- **Can an LLM set stock weights or override risk limits?** **No.** Every graph prompt returns plain text prose only.
- **Full verbatim text & assembled examples for all 9 prompts:** See [`LUCID_COMPLETE_LLM_PROMPT_CATALOG.md`](LUCID_COMPLETE_LLM_PROMPT_CATALOG.md).

---

## Step 10 — Ranking, Stock Count, SLSQP Optimization, Whole Shares & Persistence

![Diagram 6 — Candidate Ranking, Stock Count, SLSQP Optimization & Whole-Share Sizing](docs/diagrams/rec_06_ranking_optimization_allocation.png)

_(Editable Mermaid source: [`docs/diagrams/rec_06_ranking_optimization_allocation.mmd`](docs/diagrams/rec_06_ranking_optimization_allocation.mmd))_

### 1. Ranking (`rank_and_select_candidates`, `candidate_selection.py`)

- `prompt_score`: word-boundary keyword match (audit fix: `"it"` never matches `"profit"`!) — `1.0` on exact ticker/name match, else `min(matches × 0.35, 0.85)`.
- `goal_score`: weighted formula chosen by goal/risk (`dividend`, `preservation`/`conservative`, `growth`/`aggressive`, or balanced `moderate`).
- `sentiment_adj`: clamped `news_sentiment` when `beta > 1.1` (audit fix: removed accidental double `× 0.05`!).
- `pref_sector_bonus`: `+0.15` when stock belongs to a softly preferred sector (`PREFER_SELECTED`).
- `composite_score = 0.65 × goal_score + 0.30 × prompt_score + 0.05 × sentiment_adj + pref_sector_bonus` (`+1.25` exact mention, `+2.0` rebalance holding).
- Deterministic tie-break (audit fix): `(-alpha_score, symbol)`.
- Greedy sector cap: `max(2, int(target_count × 0.35))` per sector during selection (fallback fills remaining slots if short).

### 2. How Many Stocks Are Selected? (`determine_optimal_holding_count`, `factors.py`)

- Base by capital: `<₹30k → 4`, `<₹80k → 5`, `<₹1.5L → 6`, `<₹3L → 8`, `<₹7L → 10`, `<₹15L → 12`, `<₹30L → 14`, `≥₹30L → 16`.
- Adjust: `-2/-1` for conservative/preservation, `+1/+2` for growth/aggressive, `-1` for `≤24m`, `+1` for `≥60m & ≥₹1.5L`.
- Clamp `[4, 20]`, then lift to `max(final, ceil(100 / max_single_stock_pct), policy.min_holdings_count)`.

### 3. Why SLSQP Optimization? (`optimize_portfolio_allocations`, `optimizer.py`)

Instead of guessing percentages or letting an LLM invent weights, Lucid solves Markowitz quadratic utility with **SciPy SLSQP**:
$$\min_{w} \; \frac{1}{2}\lambda \, w^T \Sigma w - \mu^T w$$
subject to $\sum w_i = 1$, $0 \le w_i \le w_{\max}$, and $\sum_{i \in s} w_i \le s_{\max}$.

- Expected return prior $\mu$: `target_return_pct + (alpha - 0.5)*6.0 + (beta - 1.0)*1.5` — with **`alpha` clamped to `[0.0, 1.0]`** (audit fix!) so mentioning a ticker cannot fabricate `+7.5%` expected return.
- Blended **50/50** with empirical PostgreSQL daily returns/covariance whenever ≥21 overlapping trading days exist across all shortlisted stocks.
- If SLSQP fails convergence, `_sector_constrained_fallback()` applies deterministic water-filling under the same stock and sector caps.
- Weights `< 0.5%` are pruned and remaining weights re-normalized to `100.0%`.

### 4. Whole-Share Rounding & Cash Reserve (Hypothetical Example)

On **₹3,50,000** (`moderate`), suppose `HDFCBANK` gets a **20.0% target weight** at **₹1,600/share**:

- Target rupees: `₹3,50,000 × 20% = ₹70,000`
- Whole shares: `floor(70,000 / 1,600) = floor(43.75) = 43 shares` (Indian exchanges do not sell `0.75` shares!)
- Actual invested: `43 × ₹1,600 = ₹68,800` (**19.66%** actual weight vs 20.00% target)
- Remainder kept safe in cash reserve: **`₹1,200`**
- _(Important disclosure: initial portfolio generation does **not** deduct STT/brokerage/stamp duty; the full effective-dated `TransactionCostEngine` runs in **Backtesting**, **Rebalancing**, and **Demat Diagnosis**.)_

### 5. Persistence & Frontend Display

- `persistence_node` writes: `portfolio_generation_requests`, `portfolio_versions` (with full `generation_context` JSONB), `portfolio_version_constraints` (3 rows), `portfolio_security_decisions` (`decision_status='selected'` only), `portfolio_validation_runs`, `portfolio_validation_results`, and `recommendation_explanations`.
- Frontend displays the result across `HoldingsView.tsx`, `ExplainabilityView.tsx`, and `StockWhyModal.tsx`.
- _(Audit fix applied: `stock_why_service.py` now reads persisted `optimizer_output.positions` so generated portfolios keep their exact saved share counts, and checks real `news_output.governance_flags` instead of unconditionally claiming zero governance flags!)_

---

## Section 14 — Verified Gap Matrix (Fixed vs Known Remaining Limitations)

| #   | Gap Identified in Code Audit                                                                                                                                                                                                                                                                                                                                                                    | Status                                     | Evidence / Notes                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | `critic_node` interpolated unescaped raw news headlines (`UNTRUSTED` injection risk) & defaulted missing `ROE=14%`, `D/E=0.4`, `beta=1.0` (incl. banks)                                                                                                                                                                                                                                         | **FIXED**                                  | `backend/agent/nodes.py` (`escape_untrusted_text`, `N/A`, bank D/E)                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 2   | `analyst_node` omitted `goal_type`, `fundamental` AI summary, `roe`/`beta`, and left `news_summary` unescaped                                                                                                                                                                                                                                                                                   | **FIXED**                                  | `backend/agent/nodes.py` + `backend/agent/prompts.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 3   | `macro_analyst` / `fundamental_analyst` omitted `data_as_of`, `dividend_yield`, `beta`, `3Y CAGR`, `data_source`                                                                                                                                                                                                                                                                                | **FIXED**                                  | `backend/agent/nodes.py` + `backend/agent/prompts.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 4   | `nlp_profile_extractor` bypassed per-user quota, double-counted malformed JSON telemetry, lacked `prompt_id`/`hash`                                                                                                                                                                                                                                                                             | **FIXED**                                  | `backend/portfolio_engine/nlp_profile_extractor.py` + `backend/api/v1/profile.py`                                                                                                                                                                                                                                                                                                                                                                                                                            |
| 5   | `conversational_assistant` skipped `detect_prompt_injection` and passed `history_override` assistant turns unescaped                                                                                                                                                                                                                                                                            | **FIXED**                                  | `backend/portfolio_engine/conversational_assistant.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| 6   | `/chat` rate limit missing from `InMemoryRateLimiterMiddleware.rules`; `user_prompt` unbounded                                                                                                                                                                                                                                                                                                  | **FIXED**                                  | `backend/middleware/rate_limit.py` + `backend/schemas/__init__.py` (`max_length=4000`)                                                                                                                                                                                                                                                                                                                                                                                                                       |
| 7   | `suitability_assessment_tool` downgraded `VERY_CONSERVATIVE` to `MODERATE` and hardcoded `25%/40%` caps                                                                                                                                                                                                                                                                                         | **FIXED**                                  | `backend/agent/tools.py` + `backend/agent/schemas.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 8   | `"moderately aggressive"` matched `MODERATE`; no negation guard on risk keywords                                                                                                                                                                                                                                                                                                                | **FIXED**                                  | `backend/portfolio_engine/nlp_suitability_engine.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 9   | `prefer Banking` conflated with strict `INCLUDE_ONLY`; `PortfolioPreferences` lacked optional `preferred_sectors` / `included_sectors_only`                                                                                                                                                                                                                                                     | **FIXED**                                  | `schemas/nlp_profile.py`, `nlp_normalizers.py`, `nlp_suitability_engine.py`, `schemas/__init__.py`, `candidate_selection.py`, `nodes.py`                                                                                                                                                                                                                                                                                                                                                                     |
| 10  | `candidate_selection.py` missing shorthand aliases (`IT`/`PHARMA`/`BANKS`), missed BSE/company-name exclusions, N+1 exchange loads, `as_of_date` look-ahead, substring keyword collisions, double `0.05` sentiment, non-deterministic ties                                                                                                                                                      | **FIXED**                                  | `backend/portfolio_engine/candidate_selection.py` + `backend/market_data/quality.py`                                                                                                                                                                                                                                                                                                                                                                                                                         |
| 11  | `optimizer.py` multiplied boosted `alpha_score` (`>1.0`) by `6.0`, fabricating `+7.5%`/`+12%` expected return                                                                                                                                                                                                                                                                                   | **FIXED**                                  | `backend/portfolio_engine/optimizer.py` (clamped `[0.0, 1.0]`)                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| 12  | `stock_why_service.py` missed `optimizer_output.positions` and unconditionally claimed zero governance flags                                                                                                                                                                                                                                                                                    | **FIXED**                                  | `backend/portfolio_engine/stock_why_service.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| 13  | `OnboardingWizard.tsx` risk preview diverged from backend; `NLPOnboardingSection.tsx` showed Gemini badge during deterministic fallback; `test_gemini_live.py` claimed `"SEBI-registered"`                                                                                                                                                                                                      | **FIXED**                                  | `OnboardingWizard.tsx`, `NLPOnboardingSection.tsx`, `scripts/test_gemini_live.py`, `exchange_universe_sync.py`                                                                                                                                                                                                                                                                                                                                                                                               |
| 14  | No live BSE master CSV feed (only 72 `VERIFIED_STOCKS` dual-listed); no delisting sync on `EQUITY_L.csv`                                                                                                                                                                                                                                                                                        | **FIXED** _(code + fallback)_              | `exchange_universe_sync.py`: `sync_bse_equity_master()` (honest fallback when BSE WAF/timeout blocks), live-only delisting, `SERIES` & `General` refresh, ISIN collision guard, dynamic `reconcile_universe_against_exchanges()`                                                                                                                                                                                                                                                                             |
| 15  | `fundamental_metrics` coverage (`61`→`2,601` secs); `'General'` companies (`1,892`→`43`); `Tobacco`/`Alcohol`/`Defense`/`Gambling` unmapped; `data_source_id` mixing                                                                                                                                                                                                                            | **FIXED** _(2,598/2,598 = 100% fresh NSE)_ | `THEMATIC_EXCLUSION_RULES`, renewable split, `data_source_priority()`, corrected `adapter.py` `%->decimal` units (`dividendYield`/`debtToEquity`), removed proxy `three_year_cagr`, added `enrich_sectors_and_fundamentals_from_yfinance()` & `scripts/sync_fundamentals.py` (default-on safe sync in live scheduler). Live `portfolio_dev`: **`2,594` named (`98.4%`) / `43` `'General'` (`1.6%`)**, **`2,601` secs (`34,871` rows)**, **`2,598/2,598` (`100.0%`)** fresh-price active NSE equities covered |
| 16  | `user_sector_preferences`, `user_security_preferences`, `agent_definitions`, `agent_versions`, `agent_execution_runs`, `evidence_items`, `explanation_evidence`, excluded `portfolio_security_decisions` had 0 live writes                                                                                                                                                                      | **FIXED**                                  | `api/v1/profile.py` (`confirm_profile_draft`), `api/v1/portfolios.py` (reads saved pref defaults), `backend/agent/nodes.py` (`persistence_node` writes all 8 tables/statuses)                                                                                                                                                                                                                                                                                                                                |
| 17  | `ExplainabilityView.tsx` / `HoldingsView.tsx` still render static `stockRationales.ts` ratios & hardcoded `"5-Agent Committee"` copy instead of `generation_context`; fake holding fallback in `stock_why_service.py`                                                                                                                                                                           | **FIXED**                                  | `PortfolioVersionDetail` exposes live `unallocated_cash`, `applied_constraints`, `agent_summary`, `macro_summary`, `news_summary`, `estimated_buy_costs`, provenance flags; UI updated; missing symbol returns HTTP `404`                                                                                                                                                                                                                                                                                    |
| 18  | `TransactionCostEngine` runs in Backtesting/Rebalancing/Diagnosis, not initial portfolio generation                                                                                                                                                                                                                                                                                             | **FIXED** _(disclosed estimate)_           | `deterministic_optimizer_node` computes indicative Day-0 NSE delivery buy costs via `estimate_indian_equity_transaction_costs()` (`estimated_buy_costs` persisted & shown without altering gross whole-share math)                                                                                                                                                                                                                                                                                           |
| 19  | `strategist_rework` drops from trimmed pool only; `critic` effective rework is 1 (`iter < 2`); `max_portfolio_beta` unenforced in SLSQP; `CRITICAL` `auto_exclude_recommended` governance flags INFO-only; `policy.py` clamp `35/50` vs `25/40`                                                                                                                                                 | **FIXED**                                  | `reserve_candidates` replacement pool (keeping exact `target_pool_size` sector diversity cap), `critic_node` passes `max_rework + 1`, SLSQP beta constraint w/ disclosed relaxation, `CRITICAL` `auto_exclude_recommended` objection (`REGULATORY`), `policy.py` clamped to `25/40`                                                                                                                                                                                                                          |
| 20  | `PRELIMINARY_INCOMPLETE` sets `eligible=True` without emergency reserve; `risk-assessments` accepts `min_length=1` answer; NLP double-writes on Confirm+Generate; `confirm_profile_draft` allows incomplete/conflicting drafts; 15 `_LLMExtractionPayload` fields ignored; ambiguous company exclusions dropped; `TARGET_VOL_BY_CATEGORY` copy-paste; BSE codes selected over NSE in CAS import | **FIXED**                                  | `nlp_suitability_engine.py`, `api/v1/risk_assessments.py` (`422`), `api/v1/profile.py` (`422` + `draft_confirmed`), `NLPOnboardingSection.tsx`, `OnboardingWizard.tsx`, `page.tsx`, `nlp_profile_extractor.py`, `nlp_normalizers.py`, `company_resolution_service.py`, `api/v1/diagnosis.py`                                                                                                                                                                                                                 |
