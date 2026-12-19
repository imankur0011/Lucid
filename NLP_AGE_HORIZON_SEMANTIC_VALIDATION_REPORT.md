# Lucid — NLP Semantic Field Extraction Validation Report (Age, Investment Horizon & Numerical Disambiguation)

**Repository Branch:** `audit/e2e-production-readiness`  
**Database Revision:** Alembic `d3f7a1b9e2c4` (`71` domain tables / `72` total PostgreSQL tables)  
**Target Example Audited:** `"I am a 29-year-old software architect."` *(plus 35+ regression & 15-case evaluation suite)*  
**Status:** **Remediated & Verified Across Backend, Gemini Schema/Validators & Frontend E2E**

---

## 1. Original Defect

When a user entered `"I am a 29-year-old software architect."` into Lucid's natural-language investor profiling screen:

- `age` remained unextracted / unrepresented in primary structured review.
- `investment_horizon` / `horizon_months` was erroneously populated as **`348` months (`"348 Months (29 Yrs)"`)** with a synthetic quote **`Source: "29.0 years"`**.
- Broader sibling numerical fields could also leak or collide across clauses:
  - Target ages (`"retire at 50"`, `"when I turn 40"`) or experience durations (`"3 years of stock-market experience"`) risking horizon/capital leakage.
  - Calendar target years (`"until 2035"`) leaking into rupee capital (`₹2,035`).
  - Generic multi-token word sums turning age/goal ages across clauses into small fake rupee totals (`29 + 40 = ₹69`).
  - Goal target sums (`"I need ₹20 lakh for my child's education after 8 years"`) potentially colliding with `initial_lump_sum`.

---

## 2. Root Cause

Forensic tracing across [`nlp_normalizers.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_normalizers.py), [`nlp_profile_extractor.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_profile_extractor.py), [`nlp_suitability_engine.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_suitability_engine.py), [`schemas/nlp_profile.py`](file:///Users/ankur/Documents/MajorProject/app/backend/schemas/nlp_profile.py), and [`NLPOnboardingSection.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/NLPOnboardingSection.tsx) exposed five compounding root causes:

1. **Age Masking Regex Hyphen Bug:** The prior age-masking regex in [`nlp_normalizers.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_normalizers.py) (`\d{1,3}\s*[-\s]*(?:years?|yrs?)\s*old`) failed to allow a hyphen before `old`, leaving `"29-year-old"` unmasked so an unanchored `(\d+)\s*years?` matcher converted `"29-year"` into `29 * 12 = 348` months while age parsing returned `None`.
2. **Unanchored Horizon Matcher & Synthetic Quotes:** Bare `(\d+)\s*years?` lacked explicit investment/hold/horizon/goal context gating, and [`nlp_profile_extractor.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_profile_extractor.py) synthesized `f"{round(months / 12.0, 1)} years"` (`"29.0 years"`) whenever `source_span` was absent.
3. **Unconstrained Currency `words_to_number` Fallback:** `parse_indian_currency_amount` fell through to unconstrained multi-token summation inside `financial_number_parser.parse_expression`, which could sum plain integers (`29 + 40 = ₹69`) or years (`until 2035 -> ₹2,035`) lacking `₹`/`Rs`/`INR`/currency-unit anchors; `is_goal_target_clause` also lacked child-education/target-corpus guards for `"I need ₹20 lakh for my child's education..."`.
4. **Missing Post-LLM Cross-Field Semantic Guardrails:** Extracted LLM JSON lacked verbatim evidence cross-checks verifying that `horizon_months`, `initial_lump_sum`, `monthly_contribution`, `experience_years`, and `age` were backed by non-conflicting domain-appropriate source text rather than LLM guesses or reused digits.
5. **Frontend Review & Edit-Lock Gap:** `NLPOnboardingSection.tsx` lacked dedicated `Age & Personal Profile` and `Occupation` display cards with status/evidence attribution, derived-horizon confirmation prompts, and protected manual inline field edits against silent follow-up overwrites.

---

## 3. Files and Components Changed

| Component | File | Purpose |
|---|---|---|
| **Pydantic Schemas** | [`backend/schemas/nlp_profile.py`](file:///Users/ankur/Documents/MajorProject/app/backend/schemas/nlp_profile.py) | Added verbatim `source_type` (`explicit`, `normalized`, `derived`, `user_edited`) & `is_approximate` metadata on `ExtractedFieldMeta`; extended `ExtractedPersonalDetails` (`age_range_label`, `birth_year`, `date_of_birth`, `target_retirement_age`, `goal_target_age`, `potential_retirement_horizon_years`, `derived_goal_horizon_months`), `ExtractedInvestorExperience` (`experience_years`), and `StructuredInvestorProfile` (`horizon_is_approximate`, `horizon_source_span`, `derived_horizon_months`, `manually_corrected_fields`). |
| **Indian Financial & Semantic Normalizers** | [`backend/portfolio_engine/nlp_normalizers.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_normalizers.py) | Added `_strip_non_monetary_context`, gated currency `words_to_number` fallback, tightened `is_goal_target_clause`, added `_mask_non_horizon_numeric_spans`, replaced unanchored horizon matching with strict `extract_investment_horizon_detailed` + compatibility `parse_investment_horizon`, added `extract_experience_years`, and expanded `extract_personal_details` for explicit ages, DOB/birth years, age ranges, and target retirement/goal ages. |
| **Suitability & Continuation Engine** | [`backend/portfolio_engine/nlp_suitability_engine.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_suitability_engine.py) | Populated `experience_years`, added derived/ambiguous horizon clarifications, enforced `manually_corrected_fields` protection in `apply_continuation_update`, added manual override handlers (`age`, `occupation`, `investment_amount`, `horizon_months`, `goal_type`, `risk_tolerance`, `emergency_fund_status`, `experience_level`), and synced post-continuation `risk_preference` evidence. |
| **Extractor, Gemini Prompt & Post-LLM Guards** | [`backend/portfolio_engine/nlp_profile_extractor.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_profile_extractor.py) | Expanded `_LLMExtractionPayload` + strict Gemini field-semantics prompt, populated verbatim `source_span` / `source_type` / `is_approximate` evidence (never synthesizing fake `source_span`), flagged unitless ambiguous numeric tokens, and added post-LLM cross-field semantic validators rejecting hallucinated age-as-horizon, salary-as-capital, or goal-as-capital mappings. |
| **Frontend API Types** | [`frontend/src/lib/api.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/lib/api.ts) | Mirrored `source_type`, `is_approximate`, `horizon_is_approximate`, `horizon_source_span`, `derived_horizon_months`, `manually_corrected_fields`, `experience_years`, and `ExtractedPersonalDetails` age/DOB/range/target-age fields onto `ExtractedFieldMeta` & `ExtractedProfileData`. |
| **Frontend Onboarding UI** | [`frontend/src/components/NLPOnboardingSection.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/NLPOnboardingSection.tsx) | Added `"Information Understood"` summary chips, dedicated `Age & Personal Profile` and `Occupation` cards with status pills & verbatim `source_span`, `DERIVED` horizon confirmation action, `Edited` locks, and inline **Edit Extracted Details** panel. |
| **Backend Semantic Test Suite** | [`backend/tests/test_nlp_semantic_field_extraction.py`](file:///Users/ankur/Documents/MajorProject/app/backend/tests/test_nlp_semantic_field_extraction.py) | Created comprehensive regression suite covering Cases `1..35`, mocked-LLM adversarial guardrails, API concurrency/stale checks, manual edit locks, and Section 12 precision/recall evaluation. |
| **Playwright E2E Suite** | [`frontend/e2e/natural_language_onboarding.spec.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/e2e/natural_language_onboarding.spec.ts) | Added end-to-end browser verification for `"I am a 29-year-old software architect."`, verifying `Age = 29`, `Occupation = software architect`, `Time Horizon = Not provided`, clarifications, and inline manual edit protection. |

---

## 4. Updated Extraction Schema

Key Pydantic contracts in [`backend/schemas/nlp_profile.py`](file:///Users/ankur/Documents/MajorProject/app/backend/schemas/nlp_profile.py):

- **`ExtractedFieldMeta`:** Tracks `field_name`, `value`, `normalized_value`, `status` (`FieldCompletenessStatus`: `PROVIDED`, `NOT_PROVIDED`, `AMBIGUOUS`, `CONFLICTING`, `DERIVED`, `EXPLICITLY_UNDECIDED`, `EXPLICITLY_DECLINED`, `INVALID`), `extraction_status`, `validation_status`, `source_span` (strictly verbatim or `None`), `source_type` (`"explicit" | "normalized" | "derived" | "user_edited"`), `is_explicit`, `is_derived`, `is_approximate`, `user_confirmed`, and `requires_confirmation`.
- **`ExtractedPersonalDetails`:** Separates `age` (`Optional[int]`), `age_range_label` (`Optional[str]`, e.g., `"late twenties"` without inventing an exact age), `birth_year`, `date_of_birth`, `target_retirement_age`, `goal_target_age`, `potential_retirement_horizon_years`, `derived_goal_horizon_months`, and `occupation`.
- **`ExtractedInvestorExperience`:** Separates `experience_level`, `knowledge_level`, and explicit `experience_years`.
- **`StructuredInvestorProfile`:** Tracks `horizon_months`, `horizon_is_approximate`, `horizon_source_span`, `derived_horizon_months`, and `manually_corrected_fields`, exported transparently via `to_extracted_profile_dict()`.

---

## 5. Updated LLM Prompt Rules

In [`backend/portfolio_engine/nlp_profile_extractor.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/nlp_profile_extractor.py), the Gemini extraction prompt (`_LLMExtractionPayload` + system prompt) explicitly separates semantic concepts:

- **Strict Context Assignment:** `age` (`29-year-old`, `age is 35`), `investment_horizon_months` (`invest for 5 years`, `until 2035`), `target_retirement_age` (`retire at 50`), `experience_years` (`3 years of stock-market experience`), `initial_lump_sum` / `monthly_contribution`, `monthly_income` / `annual_income`, and goal `target_amount` are mutually distinct concepts.
- **Zero-Inference Rules:** Never infer `horizon_months` from `age`, `target_retirement_age`, or age brackets; never infer `investment_amount` from `monthly_income` or `annual_income`; never infer `risk_tolerance`, `risk_capacity`, `experience_level`, or `investment_objective` from age or occupation.
- **Concrete Few-Shot Anchors:** Explicitly contrasts `"I am a 29-year-old software architect."` (`age = 29`, `occupation = "software architect"`, `horizon = null`) with `"I am 29 years old and want to invest for 10 years."` (`age = 29`, `horizon = 120m`) and `"I am a 29-year-old software architect with ₹3.5 lakh to invest for five years."` (`age = 29`, `capital = 350000`, `horizon = 60m`).

---

## 6. Deterministic Semantic Validation

Both deterministic and Gemini-assisted extractions pass through deterministic semantic validation:

1. **Pre-Extraction Span Masking (`_mask_non_horizon_numeric_spans`, `_strip_non_monetary_context`):** Masks age clauses (`29-year-old`, `aged 62`, `born in 1997`, `retire at 50`, `turn 40`), experience spans (`5 years of stock-market experience`), emergency-fund months (`9-month emergency fund`), calendar years, and occupation/FD tokens before horizon or rupee normalizers execute.
2. **Post-LLM Cross-Field Semantic Rejector:** Inspects LLM-returned `age`, `horizon_months`, `initial_lump_sum`, `experience_years`, and `risk_tolerance`:
   - Rejects LLM `horizon_months` when deterministic extraction finds age-only / ambiguous / missing horizon evidence or when LLM reuses the user's age digits without an independent horizon clause (`"invest for N years"`, `"until 2035"`, etc.).
   - Rejects LLM `initial_lump_sum` when only salary, goal target corpus (`"need ₹20 lakh for child's education"`), or calendar years (`2035`) were mentioned without investable-capital context.
   - Never trusts LLM risk labels over deterministic suitability assessment (`evaluate_separated_risk_assessment`).
3. **Manual Override Locks (`manually_corrected_fields`):** Once a user manually edits a field in the review draft (`age`, `occupation`, `investment_amount`, `horizon_months`, `goal_type`, `risk_tolerance`, `emergency_fund_status`, `experience_level`), continuation follow-ups preserve that explicit manual value instead of silently overwriting it.

---

## 7. Age versus Horizon Distinction

Verified across all age and horizon patterns in [`test_nlp_semantic_field_extraction.py`](file:///Users/ankur/Documents/MajorProject/app/backend/tests/test_nlp_semantic_field_extraction.py):

| Phrase Pattern | Extracted `age` / `age_range_label` | Extracted `horizon_months` | Notes |
|---|---|---|---|
| `"I am a 29-year-old software architect."` | `age = 29` (`source_span = "29-year-old"`) | **`None`** (`NOT_PROVIDED`) | Occupation `"software architect"` preserved; zero IT sector leak |
| `"I am 29 years old."` / `"My age is 35."` / `"I am currently 42."` | `29` / `35` / `42` | **`None`** | Explicit age never sets horizon |
| `"I just turned 30."` / `"turning 30 next year"` | `30` / `29` | **`None`** | Computed deterministically |
| `"I was born in 1997."` / `"born on 12 May 1997"` | `age = current_year - 1997`, `birth_year = 1997` | **`None`** | Exact birthday calculation supported |
| `"I am in my late twenties."` | `age = None`, `age_range_label = "late twenties"` | **`None`** | Exact age never fabricated |
| `"I am 29 years old and want to invest for 29 years."` | `age = 29` (`source_span = "I am 29 years old"`) | **`348`** (`source_span = "for 29 years"`) | Identical digits allowed **only** with independent non-overlapping evidence |
| `"I am 29 and want to retire at 50."` | `age = 29`, `target_retirement_age = 50` | **`None`** (`potential_retirement_horizon_years = 21.0`) | Derived retirement horizon not forced into `horizon_months` |
| `"I am 29 and will need this investment when I turn 40."` | `age = 29`, `goal_target_age = 40` | **`None`** (`derived_horizon_months = 132`, status `DERIVED`) | Requires explicit confirmation CTA |

---

## 8. Other Numerical-Field Distinctions

- **Experience Duration vs. Horizon:** `"I am 40 with 5 years of investment experience and a 15-year investment horizon."` -> `age = 40`, `experience_years = 5.0` (`experienced`), `horizon_months = 180`.
- **Salary vs. Monthly Contribution vs. Lump Sum:** `"I earn ₹1.5 lakh monthly and invest ₹20,000 for the next 10 years."` -> `monthly_income = 150,000.0`, `monthly_contribution = 20,000.0`, `initial_lump_sum = None`, `horizon_months = 120`.
- **Goal Target Amount vs. Initial Capital:** `"I am 40 years old. I need ₹20 lakh for my child's education after 8 years. I can invest ₹15,000 monthly."` -> `age = 40`, `goals = [(child_education, horizon=96m, target=2,000,000)]`, `monthly_contribution = 15,000.0`, `initial_lump_sum = None`.
- **Approximate Horizon & Unit Normalization:** `"Investing for 18 months"` -> `18m`, `"for 1.5 years"` -> `18m`, `"for two point five years"` -> `30m`, `"for around 5 years"` -> `60m` with `horizon_is_approximate = True`.
- **Ambiguous / Unitless Inputs:** `"for a few years"`, `"five years available"`, `"planning long-term investments"`, `"I am 29 with a target of 50."`, `"I am 29, five, and want to invest."` -> `horizon_months = None`, status `AMBIGUOUS` or `NOT_PROVIDED`, triggers targeted clarification.

---

## 9. Frontend Corrections

Implemented in [`NLPOnboardingSection.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/NLPOnboardingSection.tsx):

- **Information Understood Summary Banner:** Immediately lists recognized facts (e.g., `Age: 29 yrs`, `Occupation: software architect`) alongside incomplete/needs-input counts.
- **Dedicated Personal Cards & Status Attribution:** Displays `Age & Personal Profile` (`29 Years` + `"Provided"` + `Source: "29-year-old"`), `Occupation` (`software architect` + `"Provided"`), while keeping `Time Horizon` at **`"Not provided"` (`"Needs Input"`)** with zero fabricated `348 Months (29 Yrs)` / `Source: "29.0 years"`.
- **Derived Horizon Confirmation:** When `derived_horizon_months` exists (`status === 'DERIVED'`), shows `"~11 Yrs (Derived — Confirm)"` with a one-click confirmation control rather than treating derived dates as user-confirmed fact.
- **Inline Edit & Lock Controls:** **Edit Extracted Details** lets the investor override extracted fields directly; edited fields display an **`Edited`** lock badge and record `manually_corrected_fields` on continuation updates. Existing `AbortController`, `inputRevisionRef`, and stale-banner locks remain active.

---

## 10. Clarification Behaviour

Verified output on `"I am a 29-year-old software architect."`:

- **`eligible_for_portfolio_generation`:** `false` (`completion_status = "investor_profile_incomplete"`)
- **`assessed_risk_category`:** `"unassessed"` (`risk_assessment_status = "pending_insufficient_data"`)
- **Generated Targeted Clarifications (does NOT re-ask age or occupation):**
  1. `"How long do you plan to stay invested before needing this money?"`
  2. `"What is your primary goal for this portfolio?"`
  3. `"How comfortable are you with temporary 15–20% market declines in pursuit of long-term returns?"`
  4. `"Do you already maintain at least 6 months of living expenses in an emergency reserve outside this investment?"`
  5. `"How familiar are you with equity investments (Beginner, Mutual Funds/Intermediate, or Direct Stocks)?"`
  6. `"How much are you planning to invest (e.g., ₹2,00,000 one-time or ₹15,000/month)?"`

---

## 11. Regression Test Results

- **NLP Semantic & Existing Onboarding Suites (`4` files, isolated DB):** `.venv/bin/pytest backend/tests/test_nlp_semantic_field_extraction.py backend/tests/test_nlp_comprehensive_suite.py backend/tests/test_nlp_profile_extraction.py backend/tests/test_natural_language_onboarding.py -v` -> **56 passed, 0 failed (`5.53s`)**.
- **Full Backend Pytest Suite (isolated `portfolio_test_isolated`):** `.venv/bin/pytest backend/tests/ -q` -> **327 passed, 0 failed (`88.38s`)**.
- **Frontend Static Build (`frontend/`):** `npx tsc --noEmit && npm run lint && npm run build` -> Exit **`0`** (**0 TS errors, 0 ESLint errors/warnings, Next.js `16.4.6` production build clean**).
- **Playwright E2E Suite (`frontend/`, isolated `portfolio_e2e_isolated`):** `npx playwright test` -> **44 passed, 0 failed, 0 skipped (`1.6m`)**, including `'Module: 29-year-old software architect shows Age=29, Occupation, Horizon=Not provided, and manual edit locks protect edits'`.

---

## 12. Field-Level Evaluation Metrics

Measured via `test_section_12_representative_dataset_precision_and_recall` across **15** diverse beginner, experienced, financial-professional, personal-only, capital-only, multi-number, ambiguous, target-age, and conflicting prompts (`0` false positives enforced):

| Field | True Positives (TP) | False Positives (FP) | False Negatives (FN) | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| **Age** | `8` | `0` | `0` | **`1.000`** | **`1.000`** |
| **Investment Horizon** | `6` | `0` | `0` | **`1.000`** | **`1.000`** |
| **Lump-Sum Capital** | `4` | `0` | `0` | **`1.000`** | **`1.000`** |
| **Monthly Contribution** | `2` | `0` | `0` | **`1.000`** | **`1.000`** |
| **Monthly / Annualized Income** | `2` | `0` | `0` | **`1.000`** | **`1.000`** |
| **Experience Duration (Years)** | `2` | `0` | `0` | **`1.000`** | **`1.000`** |

Additional observed checks across the 15 prompts:
- **Goal Duration & Target Corpus:** Case 07 (`child_education`, `96m`, `₹20,00,000`) and Case 12 (`retirement`, `horizon=None`, `target_retirement_age=50`) parsed without contaminating `initial_lump_sum`.
- **Conflict & Risk Assessment:** Case 15 (`"maximum returns with zero risk"`) flagged `conflicts = 1` and locked `assessed_risk_category = "unassessed"`, `eligible_for_portfolio_generation = False` across all incomplete/ambiguous inputs.

---

## 13. Any Remaining Limitations

1. **Narrow Deterministic Occupation Lexicon:** On Prompt 03 (`"I was born in 1997 and work as a doctor."`), deterministic extraction captured `age = 29` (`"born in 1997"`) accurately while `occupation` remained `None` without Gemini assistance because deterministic occupation phrase matching targets software/engineering/finance/consulting roles rather than general professions such as `"doctor"`.
2. **Gemini Dependency for Rich Unstructured Nuance:** Deterministic normalizers enforce strict precision and block false positives cleanly when Gemini is unavailable (`429`/`503`), while nuanced phrasing outside deterministic English patterns relies on live Gemini extraction + post-LLM deterministic guards.
3. **External Human UAT Pending:** Automated suites verify semantic separation and UI behavior end-to-end, whereas comprehension testing with inexperienced retail investors remains an external release gate.

---

## 14. Final Verification Commands and Results

| Check | Exact Command | Exit Code | Result |
|---|---|---:|---|
| **NLP Semantic & Onboarding Suites** | `.venv/bin/pytest backend/tests/test_nlp_semantic_field_extraction.py backend/tests/test_nlp_comprehensive_suite.py backend/tests/test_nlp_profile_extraction.py backend/tests/test_natural_language_onboarding.py -v` | `0` | **56 passed, 0 failed (`5.53s`)** |
| **Full Backend Suite** | `.venv/bin/pytest backend/tests/ -q` (`portfolio_test_isolated`) | `0` | **327 passed, 0 failed (`88.38s`)** |
| **Frontend Static & Build** | `cd frontend && npx tsc --noEmit && npm run lint && npm run build` | `0` | **0 TypeScript / ESLint / build errors (`Next.js 16.4.6`)** |
| **Playwright E2E Suite** | `cd frontend && npx playwright test` (`portfolio_e2e_isolated`) | `0` | **44 passed, 0 failed, 0 skipped (`1.6m`)** |
| **SAST (Bandit)** | `.venv/bin/bandit -r backend -ll -x backend/tests -q` | `0` | **0 High/Medium findings** |
| **Frontend Dep Audit** | `cd frontend && npm audit --omit=dev` | `0` | **`found 0 vulnerabilities`** |
| **Python Lockfile Audit** | `.venv/bin/python -m pip_audit -r backend/requirements-lock.txt` | `1` | **4 upstream advisories in transitive `orjson==3.13.0` (`PYSEC-2026-4403..4406`, no PyPI fix yet)** |
