# Lucid Backtesting Methodology

**Version:** `LUCID_BT_2026_V2` (`IN_COST_MODEL_2026_03_01`)  
**Timezone:** `Asia/Kolkata` (IST) · **Annualization Basis:** `252` trading days/year · **Risk-Free Rate:** `7.0%` p.a. (flat)

## 1. Mode A — Current Recommendations: Historical Simulation

- **Question answered:** *"If I had invested in today's recommended portfolio at a historical start date, how would it have performed?"*
- **Input:** Actual latest (or selected historical version) `PortfolioSecurityDecision` rows (`decision_status='selected'`), manual search basket, or uploaded CSV. Original weights and rationales are preserved unless explicitly edited.
- **Bias warning:** **High selection / look-ahead bias.** Today's winners already survived and grew to be selected today; Mode A MUST NOT be presented as an unbiased historical track record.

## 2. Mode B — Historical Strategy Replay (Controlled Research Replay)

- **Question answered:** *"If I had run Lucid's deterministic quantitative rules at a historical start date using only data available then, what would it have bought and returned?"*
- **Replay classification:** `CONTROLLED_RESEARCH_REPLAY` (frozen current deterministic recommendation & SLSQP code applied to historical PIT data). It is **not** a historical production replay because prior Git releases, LLM prompts, and historical model snapshots were not archived.
- **Five anti-bias pillars:**
  1. **Point-in-Time Fundamentals:** Only quarterly NSE XBRL rows with `reported_at <= signal_date 15:30 IST` enter TTM Net Profit, Revenue, EPS, Net Worth, Debt/Equity, ROE, Profit Margin, YoY Revenue Growth, and `P/E = price(t) / TTM_EPS`.
  2. **Historical Index Membership:** `index_constituent_history` active strictly on `signal_date` (`NIFTY_50` verified semi-annual reconstitutions 2021–2026).
  3. **Survivorship Handling:** Inactive/delisted listings remain eligible while active and are **forced-liquidated on their final valid trading bar** before suspension/delisting.
  4. **Historical Regime Replay:** `^INDIAVIX` and `^NSEI` 50/200-DMA evaluated strictly with observations `<= signal_date` (`BULL`, `MODERATE`, `VOLATILE`, `EXTREME`), adjusting defensive tilt & cash buffer.
  5. **News & LLM Exclusion:** Historical news sentiment and Gemini LLM agents are excluded (`EXCLUDED_NO_ARCHIVE_AND_LLM_MEMORIZATION_GUARD`) to avoid missing-archive substitution and LLM post-training memorization leakage.

### Mode B Deterministic PIT Scoring (`_score_pit_candidate`)

- **Quality:** `0.50 * norm(ROE) + 0.25 * norm(ProfitMargin) + 0.25 * (1 - norm(D/E))`
- **Value:** normalized earnings yield `1 / max(P/E, 4.0)`
- **Momentum:** normalized trailing 6-month (126-bar) return strictly `<= signal_date`
- **Growth:** normalized YoY quarterly revenue growth
- **Low-Vol:** `1 - norm(trailing 6M annualized volatility)`
- **Normal regime:** `0.35 Quality + 0.25 Momentum + 0.20 Value + 0.12 Growth + 0.08 LowVol`
- **Defensive tilt (`VOLATILE` / `EXTREME`):** `0.42 Quality + 0.28 LowVol + 0.18 Value + 0.12 Growth`
- Top `mode_b_max_holdings` (default `12`) stocks are sized via the existing `optimize_portfolio_allocations()` SLSQP optimizer (`backend/portfolio_engine/optimizer.py`), applying `conservative` risk constraints during defensive regimes.

## 3. Execution, Corporate Actions & Indian Transaction Costs

- **T+1 Convention:** Signals are computed at `close(t)` and queued for execution at the **next valid trading day `t+1`** (Day 0 invests initial capital on `effective_start_date`).
- **Whole-Share & Cash Conservation:** Only integer share counts are purchased; sells settle before buys; if buy cost + fees exceed cash, shares are trimmed 1 at a time from the largest order so `cash_balance >= 0`.
- **Corporate Actions (no double counting):** Split-adjusted daily closes prevent false split/bonus losses; ex-date cash dividends credit `cash_balance` on the ex-date using `t-1` settled shares and optionally reinvest into whole shares on `t+1`.
- **Effective-Dated Fees (`transaction_costs.py`):** Applies brokerage (Zerodha, Groww, Flat ₹20, Full-Service, custom), delivery STT, stamp duty (buy side), NSE/BSE exchange transaction charges (incl. `NSE/FA/73061` IPFT split), SEBI turnover fee, 18% GST, per-sell ISIN settlement-day DP charges (`standard`, `female_primary`, `custom_dp`, or `none`), and configurable slippage (`bps`). Income/capital-gains tax is excluded.

## 4. Performance, Risk & Benchmark Formulas

- **Total Return (%):** `((Final Value / Initial Value) - 1) × 100`
- **CAGR (%):** `((Final Value / Initial Value) ^ (365.25 / Calendar Days) - 1) × 100` (suppressed when `< 60` trading days)
- **Annualized Volatility (%):** `std(daily_returns, ddof=1) × sqrt(252) × 100`
- **Max Drawdown (%):** `min_t ((V_t - running_peak_t) / running_peak_t) × 100`
- **Sharpe Ratio:** `(CAGR% - Rf%) / AnnVol%`
- **Sortino Ratio:** `(CAGR% - Rf%) / (sqrt(mean(min(0, r_t - rf_daily)^2)) × sqrt(252) × 100)`
- **Calmar Ratio:** `CAGR% / |MaxDD%|`
- **Beta / Jensen Alpha:** `Cov(r_p, r_b) / Var(r_b)` and `CAGR_p - (Rf + Beta × (CAGR_b - Rf))`
- **Tracking Error & Info Ratio:** `std(r_p - r_b, ddof=1) × sqrt(252) × 100` and `(CAGR_p - CAGR_b) / TE`
- **Benchmarks:** Official NSE Total Returns Index series (**Nifty 50 TRI**, **Nifty Midcap 150 TRI**, **Nifty 500 TRI**, and optional **Nifty Smallcap 250 TRI**) anchored to the exact same start/end dates and rupee capital. Price-only indices are never silently substituted for TRI.
- **Reconciliation Check:** `sum(end_mkt_val + sells - buys + dividends - costs) == Final Value - Initial Capital` (enforced to `₹0.00`).
