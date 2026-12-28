# Lucid — Project Guide Discussion Cheat Sheet (Quick Revision)

Keep this page open before meeting your guide. Each answer takes **30–60 seconds** to say out loud in plain English.

---

## Quick 30–60 Second Answers (Q1–Q11)

### Q1. Are the NLP interface and queries designed from a user's perspective?
- **Answer:** Yes. A beginner can type ordinary sentences like *"I have saved some money and want good Indian companies"* without knowing terms like beta or Sharpe ratio. Lucid extracts only what they said, keeps unknown fields blank, asks simple follow-up questions in plain English, and lets them edit or confirm values before anything is saved.
- **Example:** *"I am a 29-year-old software architect."* → Lucid records `Age: 29` and `Occupation: software architect`, and politely asks for budget, timeframe, goal, and comfort with ups and downs.
- **Why:** Forms alone feel rigid to beginners, while free text alone can be vague — combining both gives ease of use *and* financial precision.
- **Key term:** *Adaptive Clarification*.

### Q2. How is unspecified information handled? Is anything assumed?
- **Answer:** Nothing critical is assumed or fabricated. Every field has an explicit status (`Provided`, `Not Provided`, `Undecided`, `Declined`, `Ambiguous`, `Conflicting`, or `Derived`). Missing capital, horizon, goal, emergency reserve, experience, or risk stays empty and **blocks portfolio generation** until the user supplies it.
- **Example:** *"I have not decided how much to invest."* sets `capital_status = undecided` and `investment_amount = null` instead of guessing ₹2,50,000.
- **Why:** Guessing a risk level or budget can produce unsuitable stock advice.
- **Key term:** *Fail-Closed Suitability*.

### Q3. How is the query tokenized, and how are agents selected?
- **Answer:** Lucid does **not** run a custom tokenizer to pick agents word by word. Raw text is split only if very long (at sentence boundaries, max `2,400` chars per chunk; `8,000` chars total) and sent to Gemini, whose internal tokenizer processes it into structured JSON fields. Then, when generating a portfolio, Lucid runs a **fixed 13-node LangGraph workflow** where each specialist node gets its own responsibility (with conditional jumps for feasibility, Critic rework, and validation).
- **Example:** Saying *"retire in 10 years, avoid tobacco"* turns into `horizon_months=120` and `excluded_sectors=["Tobacco"]`; then the full LangGraph pipeline executes with those filters.
- **Why:** A predictable workflow guarantees no step (like risk checks or math validation) is accidentally skipped.
- **Key term:** *Subword Tokenization vs. Predefined StateGraph Routing*.

### Q4. What prompt engineering principles are used?
- **Answer:** All **8 live LLM calls** use a central versioned registry (`backend/agent/prompts.py`) with SHA-256 prompt hashes. Principles actually used: role definition, grounded data context, strict negative rules ("never invent ratios"), JSON schema output (for NLP), concise few-shot examples (age vs. horizon), XML delimiter escaping (`<UNTRUSTED_INVESTOR_TEXT>`, `<UNTRUSTED_NEWS_HEADLINES>`, `<UNTRUSTED_USER_QUERY>`), uncertainty disclosure, guarantee-phrase sanitization, and deterministic Pydantic/Python validation after every response.
- **Example:** Wrapping RSS headlines inside escaped `<UNTRUSTED_NEWS_HEADLINES>` prevents a malicious headline from hijacking the model.
- **Why:** Prompts guide the model, while deterministic Python validation guarantees safety even if the model slips.
- **Key term:** *Structured Grounded Prompting*.

### Q5. What is agent architecture, and how is Lucid's designed?
- **Answer:** An agent architecture splits a big job into focused workers that pass a shared workspace (`PortfolioAgentState`) between steps. Lucid uses **LangGraph** with 13 nodes: 6 nodes call Gemini only for qualitative summaries/critique (with instant deterministic fallback if Gemini fails), and 7 nodes — including suitability, rework, SciPy optimization, final validation, explanations, and PostgreSQL saving — are 100% deterministic Python.
- **Example:** Just like a research team: macro/market/fundamental/news analysts gather notes, a strategist drafts a plan, a critic reviews it, and a calculator (not the AI!) computes exact share counts.
- **Why:** LLMs are good at summarizing language; math engines are reliable at numbers.
- **Key term:** *Hybrid Neuro-Symbolic StateGraph*.

### Q6. In Critic–Strategist, what are the stopping criteria?
- **Answer:** Lucid runs a bounded pre-optimizer Critic review (`critic` ↔ `strategist_rework`) plus a post-optimizer final check (`critic_final_validation`). It stops when: (1) all hard checks pass (`APPROVED`), (2) `rework_count` hits `max_rework_count` (`2`), (3) rework makes **zero progress** (`REWORK_NO_PROGRESS`), (4) fewer than `3` valid stocks remain (`INSUFFICIENT_CANDIDATES_AFTER_REWORK`), (5) a `90s` per-graph LLM deadline or LangGraph `recursion_limit=25` triggers, or (6) the global daily budget / circuit breaker opens. Rejected portfolios never reach approval.
- **Example:** If a stock fails D/E > 2.50, Critic asks rework to remove it; if removal leaves only 2 stocks, execution stops immediately and reports failure.
- **Why:** Unbounded loops waste API budget and can hang the user's screen forever.
- **Key term:** *Bounded Loop Convergence & Circuit Breaker*.

### Q7. How are the number of stocks and their weightages determined?
- **Answer:** First, `determine_optimal_holding_count()` picks a target count (4–20) from capital tier, risk profile, goal, and horizon — floored so `ceil(100 / max_stock_pct)` is always satisfied. Next, SciPy **SLSQP** minimizes mean-variance quadratic utility ($0.5 \lambda w^\top \Sigma w - w^\top \mu$) subject to weights summing to 100%, single-stock caps (`15%–25%`), and sector caps (`35%–40%`) — all **internal Lucid policies**, not statutory SEBI limits. Finally, whole-share flooring converts percentages into integer NSE/BSE shares, keeping leftover rupees as cash.
- **Example:** On ₹1,00,000, if Stock A targets 30% (₹30,000) and trades at ₹3,500, you buy `floor(30000/3500) = 8` shares (₹28,000) and retain ₹2,000 cash.
- **Why:** Deterministic optimization prevents AI arithmetic mistakes and guarantees cash never goes negative.
- **Key term:** *SLSQP Mean-Variance Optimization + Integer Lot Flooring*.

### Q8. What is the database schema, and what updates are performed?
- **Answer:** PostgreSQL 16 holds **71 domain tables** (`72` with `alembic_version`) across 8 domains (users/auth, investor risk/goals, securities/listings, market prices/fundamentals/news, portfolios/versions/backtesting, broker models, diagnosis/rebalancing, telemetry/notifications). Historical records (`user_profile_versions`, `portfolio_versions`, `portfolio_security_decisions`) create new version rows rather than overwriting past decisions, while live market bars (`market_prices`) upsert daily and drafts track `draft_status`.
- **Example:** Rebalancing a portfolio creates Version #2 and marks Version #1 as `superseded` — nothing is silently erased.
- **Why:** Versioning gives an auditable trail of every recommendation and lets users compare old vs. new plans.
- **Key term:** *Relational Versioning & ACID Transactions*.

### Q9. Do LLMs have access to the database?
- **Answer:** **No.** Gemini never receives PostgreSQL passwords, connection strings, SQL sessions, or tool/function bindings to run queries. Authenticated FastAPI/Python services query only the user's authorized records, strip secrets/emails/IDs, and pass compact structured facts into the prompt.
- **Example:** Asking *"Why did you pick TCS?"* loads TCS metrics through Python (verifying portfolio ownership first) and never lets the LLM write SQL.
- **Why:** Prevents SQL injection, prompt-injected data leaks, and cross-user privacy breaches.
- **Key term:** *Backend-Mediated Data Boundary*.

### Q10. What data is extracted from stocks and given to LLMs?
- **Answer:** Lucid stores OHLCV prices, volumes, 10 standard ratios (`ROE`, `P/E`, `P/B`, `DEBT_TO_EQUITY`, `DIVIDEND_YIELD`, `BETA`, `MARKET_CAP`, `PROFIT_MARGINS`, `REVENUE_GROWTH`, `THREE_YEAR_CAGR`), PIT XBRL metrics (`EPS`, `NET_PROFIT`, `REVENUE`, `NET_WORTH`, `TOTAL_DEBT`), macro indicators, and RSS news sentiment. To LLMs, Lucid sends concise grounded summaries: macro values + live flag, breadth/realized 30d vol, top 12 candidates' actual ratios, filtered news headlines + governance flags, and candidate metrics/caps for Critic — **never** asking the LLM to invent missing numbers.
- **Example:** For HDFC Bank, `D/E` is treated as `N/A` because corporate leverage does not apply to banks.
- **Why:** Grounding stops hallucinated financial ratios and keeps prompts compact and low-cost.
- **Key term:** *Data Provenance & Grounding*.

### Q11. What is the procedure for filtering stocks?
- **Answer:** Starting from the synced NSE universe (`EQUITY_L.csv`, ~2,637 securities) plus 72 verified BSE dual listings, `CandidateUniverseSelector` applies strict ordered gates: (1) active security & deterministic active NSE-preferred listing, (2) user stock/ISIN exclusions, (3) user sector exclusions, (4) valid price & freshness (`<= 14` days), (5) liquidity tier (`TIER_1`–`TIER_3`, rejecting `TIER_4_RESTRICTED`), and (6) minimum ADTV (`10,000`) & daily turnover (`₹25L`), recording exclusion reasons into `PortfolioVersion.generation_context`. Survivors are scored and sector-capped before Critic and SLSQP.
- **Example:** An inactive stock or a user-excluded `"Tobacco"` stock is dropped before any agent ever sees it, with the reason recorded (`USER_EXCLUDED_SECTOR`).
- **Why:** Prevents illiquid, stale, duplicate, or unwanted stocks from entering recommendations.
- **Key term:** *Multi-Stage Deterministic Screening*.

---

## Plain-English Glossary (21 Key Terms)

1. **NLP (Natural Language Processing):** Teaching software to turn ordinary typed sentences into structured fields like budget, timeframe, and preferences.
2. **LLM (Large Language Model):** An AI model (here Google Gemini) trained on vast text to understand, summarize, and generate language.
3. **Tokenization:** Splitting text inside an LLM into small numeric chunks (subwords/symbols, not always whole words) so the model can read it.
4. **Prompt Engineering:** Writing clear, structured, constrained instructions (plus context and examples) so an LLM behaves reliably and avoids guessing.
5. **Few-Shot Prompting:** Including 2–3 short input/output examples inside a prompt to show the model exact expected behavior (like keeping age separate from investment horizon).
6. **Structured Output:** Requiring the AI to reply in a fixed JSON shape validated by Python (`Pydantic`) instead of loose paragraphs.
7. **LangGraph:** A Python framework for connecting software steps and AI nodes into a controlled workflow diagram with loops and conditional branches.
8. **Agent:** A single focused software component that receives input, performs a specific job (like checking news or auditing risk), and passes a structured result onward.
9. **Graph State:** A shared Python dictionary (`PortfolioAgentState`) carried through every LangGraph step so downstream nodes can read earlier results.
10. **Conditional Edge:** An `if/else` arrow in LangGraph that picks the next node based on current state (e.g., send Critic rejections to rework, approvals to optimizer).
11. **Critic:** The independent audit node that checks candidate quality, leverage, breadth, and governance warnings before optimization is allowed.
12. **Strategist:** The lead planning node (`analyst_node`) that combines specialist research and user intent into portfolio roles and theme rationale.
13. **Portfolio Optimization:** Using math to pick stock weights that balance expected return against portfolio risk under strict caps.
14. **SLSQP:** *Sequential Least Squares Programming* — a SciPy mathematical solver that finds optimal stock weights while respecting equality (`sum = 100%`) and inequality (cap) rules.
15. **Covariance:** A math measure of how two stocks tend to move up and down together — low covariance improves diversification.
16. **Risk Tolerance:** How much temporary market drop an investor is *emotionally comfortable* sitting through.
17. **Risk Capacity:** How much loss an investor can *financially afford* without hurting essential bills, based on horizon and emergency savings.
18. **Data Provenance:** Metadata recording *where* a number came from (Yahoo Finance, NSE, RBI, or offline fallback), *when* it was fetched, and whether it is live or estimated.
19. **Liquidity:** How easily and quickly a stock can be bought or sold on the exchange without big price swings (measured via volume and daily rupee turnover).
20. **Total Returns Index (TRI):** A benchmark index (like Nifty 50 TRI) that includes both stock price growth *and* reinvested dividends for fair comparison.
21. **Database Migration:** A versioned Alembic script that safely evolves PostgreSQL tables and constraints step by step without wiping existing user data.
