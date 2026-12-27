# Lucid — Stock Recommendation Quick Guide (For Project Guide Discussion)

> Use this crisp, honest, jargon-free revision sheet to walk your project guide through how Lucid recommends Indian equity portfolios—verified strictly against the actual source code and live `portfolio_dev` database (**`2026-12-27`**, prices to latest NSE/BSE trading day `2026-12-24`).

---

## 1. The 2-Minute Explanation

"A user opens Lucid and either fills a 6-step guided form or describes their goals in plain English. First, our **NLP extractor** runs strict Python rules alongside Google Gemini (`gemini-4-hydrogen`) to pull out only facts explicitly stated—for example, separating a person's age (`29`) from their investment horizon (`5 years`), and refusing to guess missing risk appetite or sectors. Second, a **deterministic suitability engine** calculates the risk tier (`very_conservative` to `aggressive`) by taking the safer of emotional tolerance and financial capacity. Third, Lucid queries **all 2,637 active NSE/BSE equities** stored in PostgreSQL, applies user exclusions (by ISIN, NSE/BSE ticker, company name, or sector), checks data freshness (`≤14 days`) and internal liquidity floors (ADTV `≥10,000`, turnover `≥₹25 lakh`), and leaves everything unrestricted if the user gave no sector rules. Fourth, Python ranks the eligible stocks and trims to **6–20 candidates** before calling our **13-node sequential LangGraph pipeline** (7 deterministic + 6 hybrid nodes that make **~6 batched Gemini calls**, never 1 call per stock). Finally, **SciPy SLSQP** computes exact mathematical portfolio weights under stock/sector caps, floors them to whole NSE/BSE shares, validates every rule twice, commits to PostgreSQL, and displays the portfolio with explanations."

---

## 2. The 5-Minute Walkthrough (All 17 Key Points)

1. **Input**: Plain English (`NLPOnboardingSection.tsx`) or 6-step wizard (`OnboardingWizard.tsx`).
2. **NLP → Structured Data**: `POST /api/v1/profile/extract-from-text` runs deterministic normalizers + Gemini `PT-07` (`temp=0.2`), validates JSON via Pydantic `_LLMExtractionPayload`, rejects unbacked numbers, and saves an `investor_profile_drafts` JSONB row.
3. **Universe Discovery**: `sync_full_exchange_universe()` loads NSE `EQUITY_L.csv` + Nifty index CSVs into PostgreSQL (**2,637 equities, 2,709 listings**; BSE currently covers **72 verified dual-listed stocks**).
4. **Database Query & Deduplication**: `CandidateUniverseSelector` loads active securities with eager-loaded listings & exchanges and picks 1 primary listing per `security_id` (active > NSE > non-numeric > alpha), preventing double-buying dual-listed companies like Reliance.
5. **Filtering**: Removes inactive listings (`34` NSE suspended), user stock/sector exclusions, stale/missing prices (`>14d`), `TIER_4_RESTRICTED`, ADTV `<10,000`, and turnover `<₹25L`.
6. **User Restrictions**: `exclude` removes stocks/sectors; `include only` acts as a strict allowlist; `prefer` gives a soft `+0.15` ranking boost without dropping other sectors.
7. **No Restrictions Given**: `UNSPECIFIED` mode adds **zero** user filters—every stock passing standard liquidity/data checks stays eligible.
8. **Data Reaching LLMs**: Aggregate macro/market stats, batched ratios for shortlisted stocks (`P/E`, `ROE`, `D/E` or `N/A` for banks, `div yield`, `beta`, `3Y CAGR`, `data_source`), escaped news headlines, and escaped user goals—**never** raw DB dumps or individual share prices.
9. **Agent Reasoning**: 6 hybrid nodes add concise grounded prose for macro, market, fundamentals, news, strategy, and risk critique; 7 nodes are purely deterministic Python.
10. **Batch vs Individual**: **Hybrid shortlist-then-batched-LLM**—Python filters & ranks all eligible stocks, slices `6..20`, and makes **6 batched calls total** (not 100 calls for 100 stocks).
11. **Prompt Construction**: 8 versioned system templates in `PROMPT_REGISTRY` (`backend/agent/prompts.py`) + 1 standalone CLI script = **9 unique templates** total, paired with runtime XML-tagged context blocks and `escape_untrusted_text()`.
12. **Static vs Dynamic**: Fixed instructions (role, rules, SHA-256 hash) + dynamic runtime data + conditional logic (e.g., Critic skips Gemini if already rejected).
13. **Candidate Ranking**: `0.65×goal + 0.30×prompt (word-boundary) + 0.05×sentiment + 0.15×preferred_sector` with deterministic tie-break `(-alpha_score, symbol)`.
14. **Number of Stocks**: `determine_optimal_holding_count()` uses capital (`4..16`), risk adjustment, horizon adjustment, clamped `[4, 20]`, lifted to `max(ceil(100/max_stock_pct), policy.min_holdings_count)`.
15. **Allocation Weights**: SciPy SLSQP minimizes `0.5·λ·wᵀΣw − μᵀw` subject to `sum=1`, stock caps (`15%–25%`), and sector caps (`35%–40%`), with water-filling fallback and `<0.5%` pruning. `alpha` is clamped `[0, 1]` before computing `μ`.
16. **Why SLSQP Instead of LLM Weights?**: LLMs can hallucinate percentages summing to 103% or violate a 25% cap. Mathematical optimization guarantees reproducible, bounded, risk-adjusted weights every time.
17. **Persistence & UI**: Saved to `portfolio_versions`, `portfolio_version_constraints`, `portfolio_security_decisions` (`selected` only), `portfolio_validation_runs/results`, and `recommendation_explanations`, served via REST to React 19 UI.

---

## 3. Simple Glossary

| Term | Plain-English Meaning |
|---|---|
| **ISIN** | Global 12-character barcode identifying a stock regardless of whether it trades on NSE or BSE. |
| **ADTV / Daily Turnover** | Average shares traded per day / average rupees traded per day—measures how easily you can buy or sell. |
| **Tokenization** | How Gemini breaks text into numeric sub-word pieces internally (Lucid does **not** build a custom tokenizer). |
| **Prompt Injection** | Malicious text inside user input or news headlines trying to trick the AI into ignoring its rules. |
| **SLSQP** | *Sequential Least Squares Programming*—a classical math solver that picks optimal weights while obeying strict caps. |
| **Whole-Share Floor** | Rounding down fractional shares (`43.75 → 43`) because Indian exchanges only allow integer quantities. |
| **Deterministic** | Same input always produces the exact same output (regular Python math/rules, zero randomness). |
| **Risk Tolerance vs Capacity** | *Tolerance* = emotional comfort with drops; *Capacity* = financial ability to absorb drops without hurting life goals. |

---

## 4. 15 Likely Follow-Up Questions From Your Project Guide

1. **Q: Are your stock recommendations hardcoded?**
   *A:* No—universe selection reads all 2,637 active DB equities dynamically and fails cleanly (`HTTP 422`) if too few pass. `fundamental_metrics` now covers **2,601 / 2,637** securities (**`2,598/2,598` = `100%`** fresh-price active NSE equities); any missing individual metric is flagged explicitly with `is_estimated=True` and `missing_metrics`.
2. **Q: Does Gemini analyze every single stock individually?**
   *A:* No. Python screens and ranks the whole universe first, trims to `6–20` candidates, and runs **6 sequential batched Gemini calls** total (up to 8 if optimizer triggers rework twice).
3. **Q: Can Gemini pick stock weights or override risk limits?**
   *A:* Never. All 6 graph prompts produce non-binding plain-text commentary. Weights come strictly from SciPy SLSQP, and risk caps are checked deterministically by both `PortfolioValidator` and `critic_final_validation_tool`.
4. **Q: How do you stop *"I am a 29-year-old"* from becoming a 29-year horizon?**
   *A:* Both prompt rules (`PT-07`) and deterministic regex masks (`_mask_non_horizon_numeric_spans`) strip age expressions before horizon parsing, and cross-validators reject any LLM horizon colliding with `age`.
5. **Q: What happens if a user doesn't mention any sectors?**
   *A:* `sector_preference_mode` stays `UNSPECIFIED`, adding zero user exclusions or allowlists. Standard liquidity, freshness, and solvency rules still apply.
6. **Q: What's the difference between *"prefer Banking"* and *"include only Banking"*?**
   *A:* *"Prefer"* sets `PREFER_SELECTED` (gives Banking stocks a `+0.15` ranking boost while keeping other sectors eligible). *"Include only"* sets `INCLUDE_ONLY` (strict allowlist excluding other sectors).
7. **Q: How many unique prompts does Lucid have?**
   *A:* **9 unique templates**: 8 active in `PROMPT_REGISTRY` (`backend/agent/prompts.py`) plus 1 standalone CLI smoke-test script (`scripts/test_gemini_live.py`).
8. **Q: Are prompts static or dynamic?**
   *A:* Both—the system role/rules are static (versioned with SHA-256 hash), the XML data blocks change dynamically every request, and some blocks/calls are conditional (e.g., Critic skips Gemini if blocked).
9. **Q: How do you protect against prompt injection from news headlines or user prompts?**
   *A:* `escape_untrusted_text()` strips fake closing XML tags and wraps untrusted text inside `<UNTRUSTED_*>` blocks; `detect_prompt_injection()` runs in both NLP extraction and chat; `sanitize_guarantee_claims()` scrubs prohibited return promises.
10. **Q: What happens if Gemini is down or quota runs out?**
    *A:* `LLMGovernanceManager` trips a circuit breaker (180s cooldown) and Lucid seamlessly falls back to deterministic templates/rules while recording `fallback_reason` in `execution_trace`.
11. **Q: Do you use custom tokenization or vector search (FAISS/Neo4j/Redis)?**
    *A:* No. Gemini handles its own tokenization. Lucid uses PostgreSQL, FastAPI, LangGraph, SciPy, and Next.js—no Redis, Celery, Neo4j, FAISS, or Ollama in the active runtime.
12. **Q: Why are 25% single-stock and 40% sector caps labeled "internal policy" instead of "SEBI law"?**
    *A:* Those are Lucid's house risk guardrails aligned with fiduciary diversification principles—not statutory SEBI retail-equity limits. (Conservative tiers use tighter caps: `20%/35%` and `15%/35%`.)
13. **Q: Does initial portfolio generation deduct brokerage and STT?**
    *A:* Not yet—initial sizing uses pure floor rounding on share prices. Our full effective-dated `TransactionCostEngine` (STT, NSE/IPFT, BSE fees, GST, DP charges) runs in **Backtesting**, **Rebalancing**, and **Demat Diagnosis**.
14. **Q: What happens with stocks listed on both NSE and BSE?**
    *A:* They share one `security_id` / ISIN. `CandidateUniverseSelector` picks the primary listing (preferring active NSE alphabetic symbols), while exclusions match **both** NSE tickers and BSE numeric scrip codes.
15. **Q: What are the biggest honest engineering limitations left?**
    *A:* No live BSE master CSV feed (72 verified dual-listed stocks), 43 distressed/inactive `'General'` listings without Yahoo sector taxonomy, `agent_execution_runs`/`user_sector_preferences` tables defined but unwritten, live Gemini key quota (`429` cooldown during dev testing), and non-engineering SEBI/commercial licensing gates. (`stockRationales.ts` has been removed—holdings use live DB metrics.)
