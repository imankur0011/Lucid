# Lucid Backtesting User Guide

## 1. Choosing the Right Mode

Open **Backtesting → Start New Backtest**. You will see two clearly separated options:

1. **Option A — Current Recommendations: Historical Simulation**
   - Tests how your **currently saved Lucid portfolio** (or a manually searched / CSV-uploaded basket) would have performed over past dates.
   - Displays each stock's original Lucid **recommendation rationale** and provides a **Restore Lucid Original** button if you tweak weights or remove stocks.
   - *Important:* Because today's stocks are already known to have succeeded up to today, Mode A contains selection/look-ahead bias and is **not** proof of past performance.

2. **Option B — Historical Strategy Replay (Zero Look-Ahead)**
   - Travels back to a historical start date (e.g., `2023-12-29`), reconstructs the index constituents, NSE XBRL filings (`reported_at <= signal_date 15:30 IST`), trailing prices, and India VIX / Nifty 50 regime known on that date, and re-selects + re-weights stocks at every rebalance date until the end date.
   - Runs as a **Controlled Research Replay** using frozen deterministic math (`SLSQP`). Historical news sentiment and Gemini LLM agents are excluded to avoid missing-archive gaps and LLM memorization bias.
   - **Currently unlocked universe:** `NIFTY_50` (`57/58` verified historical constituents with stamped XBRL filings) and `SURVIVORSHIP_NSE_ALL` (with subset caveat). `NIFTY_500`, `NIFTY_MIDCAP_150`, and `NIFTY_SMALLCAP_250` are automatically **gated** until XBRL filings cover at least `25%` of constituents.

## 2. Configuring a Backtest

1. **Select Mode A or Mode B.**
2. *(Mode B only)* Pick **Point-in-Time Universe** (`NIFTY_50` recommended), **Fixed Investor Profile** (`very_conservative` → `aggressive`), **Cap/Style Peer Benchmark** (`NIFTY_MIDCAP_150` default so Nifty 50 TRI + Nifty Midcap 150 TRI + Nifty 500 TRI are all compared together), **Max Rebalance Holdings** (default `12`), and **Historical Regime Replay** toggle.
3. Choose **Initial Capital** (`≥ ₹1,000`), **Date Preset** (`1M`–`5Y` or `CUSTOM` within rolling 5-year IST bounds), **Rebalancing Strategy** (`monthly`, `quarterly`, `half_yearly`, `yearly`, `drift_threshold`, or `buy_and_hold`), and **Dividend Handling** (`reinvest_pro_rata` or `accumulate_cash`).
4. Configure **Transaction Costs & Broker Tariff** (Zerodha, Groww, Flat ₹20, Full-Service, custom), **Slippage (bps)**, and **DP Account Profile** (`standard`, `female_primary`, `custom_dp`, or `none`).
5. Click **View Data Readiness Table** to inspect the live 8-row PostgreSQL coverage audit before clicking **Run Historical Backtest**.

## 3. Reading the Results Dashboard

- **Hero Comparison Cards:** Compares identical starting capital across **Lucid Portfolio**, **Nifty 50 TRI**, **Nifty Midcap 150 TRI** (when selected), and **Nifty 500 TRI**, showing final rupee value, total return %, and excess return %.
- **Growth & Drawdown Charts:** Rebaseable zoom windows (`Full Period`, `3Y`, `1Y`, `6M`, `3M`) with hover readouts and active market regime/VIX badge.
- **Mode B Historical Replay Timeline:** Click any historical decision date (e.g., `2023-12 · Init`, `Apr 2024`, `Jul 2024`...) to view exact stocks, target weights, PIT alpha score, PIT ROE/P/E/D/E, latest filing date `<= t`, regime/VIX, and additions/holds/exits.
- **Exports:** Download **PDF Report**, **Performance CSV** (includes style benchmark & regime/VIX), **Trades CSV** (itemized Indian statutory & DP charges), **Contributions CSV**, and **Recommendations CSV** (per-cycle PIT decisions & metadata).

## 4. Metric Meanings (Quick Reference)

- **Total Return:** Net % gain/loss over the full window after fees & dividends.
- **CAGR:** Smoothed yearly compound return (hidden under `60` trading days).
- **Max Drawdown:** Worst peak-to-trough drop (`%`).
- **Volatility:** Annualized standard deviation of daily returns.
- **Sharpe / Sortino:** Excess return above `7.0%` per unit of total / downside risk.
- **Beta / Jensen Alpha:** Sensitivity to benchmark and excess return beyond Beta exposure.
- **Reconciliation Diff:** Should always be `₹0.00` (sum of stock P&Ls matches portfolio P&L).

## 5. Key Limitations to Keep in Mind

- **Mode A** reflects hindsight stock selection.
- **Mode B** excludes historical news sentiment and Gemini LLM agents; `NIFTY_500`, `MIDCAP_150`, and `SMALLCAP_250` remain gated until XBRL filings are synced.
- **Flat `7.0%` risk-free rate** is used across the window rather than daily historical 10Y G-Sec yields.
- **Capital gains / dividend taxes** (STCG/LTCG) are excluded.
- **Market data license:** Public research feeds (`yfinance`, `niftyindices.com`) are non-commercial only.
