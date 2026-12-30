# Lucid — Financial Calculation & Backtesting Mathematical Validation

**Validation Date:** 2026-12-30 (IST)  
**Scope:** Portfolio optimization/risk metrics (`backend/portfolio_engine/risk_metrics.py`), transaction-cost engine (`backend/portfolio_engine/transaction_costs.py`), two-mode backtest engine (`backend/portfolio_engine/backtest_engine.py`), Mode B PIT fundamentals & valuation (`backend/market_data/pit_fundamentals_service.py`, `backend/portfolio_engine/mode_b_strategy.py`), and live 3-year Nifty TRI benchmarking.

---

## 1. Core Financial Formulas Verified

| Metric | Implemented Formula / Convention | Independent Verification |
|---|---|---|
| **Whole-share allocation** | `shares = floor(target_amount / exec_price)` with zero-deficit cash conservation | Verified in `test_independent_hand_calculated_reconciliation_and_t1_execution` (`₹10,000` → `50×₹100 + 25×₹200 = ₹10,000`, cash left `₹0`) |
| **Daily portfolio valuation** | `V_t = sum(shares_{i,t} * close_{i,t}) + cash_t` | Live 3Y Mode A & Mode B both achieved **`reconciliation_diff_inr = 0.0`** |
| **Dividends (no double-counting)** | Ex-dividend cash credited using `shares_{i,t} * dividend_{i,t}` on **raw unadjusted close** (or tracked separately from adjusted price return) | Hand check: `50 * ₹2 = ₹100` credited once; final value `₹6,000 + ₹4,500 + ₹100 = ₹10,600.00` (engine returned `10600.0`) |
| **Absolute Return (%)** | `((V_end - V_start) / V_start) * 100` | `+₹600 / ₹10,000 = +6.00%`; live 3Y Mode B `+28.25%` (`₹1,28,251.72 / ₹1,00,000`) |
| **CAGR (%)** | `((V_end / V_start)^(365.25 / calendar_days) - 1) * 100` (or exact elapsed years) | Mode B `3Y`: `1.2825172^(1/3) - 1 ≈ +8.65%` |
| **Sharpe Ratio** | `(R_ann - R_f) / sigma_ann` with `R_f = 7.0%` India 10Y G-Sec yield | Mode B: `(8.65 - 7.0) / 14.56 ≈ 0.11`; N50 TRI `(6.37 - 7.0) / 13.65 ≈ −0.05` |
| **Diversification Score (HHI)** | `HHI = sum(w_i^2)`, `score = (1 - (HHI - 1/n) / (1 - 1/n)) * 100`, clamped `[0, 100]`, weights clamped `>= 0` | Regression test `test_compute_portfolio_metrics_clamps_negative_weights_without_nan` verifies finite outputs in `[0, 100]` |
| **Negative Weight Safety Fix** | `max(0.0, float(a.get("target_weight_pct", 0.0)))` in `compute_portfolio_metrics()` | Prevents inverted weight distortion / invalid HHI or covariance weights |

---

## 2. Independent Hand-Calculated Reconciliation Check

Test: `backend/tests/test_backtest_two_mode_validation.py::test_independent_hand_calculated_reconciliation_and_t1_execution`

- **Inputs:** `₹10,000.00` initial capital, `50% AAA` (`₹100 → ₹110 [₹2 div] → ₹120`), `50% BBB` (`₹200 → ₹200 → ₹180`), `include_transaction_costs=False`, `dividend_handling="accumulate_cash"`.
- **Independent manual math:**
  - Buy Day 0: `50` shares `AAA` (`₹5,000`), `25` shares `BBB` (`₹5,000`), cash = `₹0`.
  - Day 1 ex-dividend: `50 × ₹2 = ₹100.00` cash.
  - Day 2 value: `(50 × ₹120) + (25 × ₹180) + ₹100 = ₹6,000 + ₹4,500 + ₹100 = ₹10,600.00`.
  - Total PnL: `+₹600.00` (`+6.00%`).
  - Benchmarks: `NIFTY_50_TRI` `+3.0%`, `NIFTY_500_TRI` `+4.0%`, `NIFTY_MIDCAP_150_TRI` `+5.0%`.
- **Engine result:** Exact match on every single field (`reconciliation_diff_inr = 0.0`).

---

## 3. Live 3-Year Backtest Results (`2023-12-29` → `2026-12-29`, `₹1,00,000`, Official NSE TRI)

Executed against live PostgreSQL `portfolio_dev` (`Zerodha`, `5 bps` slippage, DP charges enabled, quarterly rebalance, `reinvest_pro_rata`, `R_f = 7.0%`):

| Metric | Mode A (Saved 10-Stock Basket)* | Mode B (PIT Nifty 50 Replay) | Nifty 50 TRI | Nifty Midcap 150 TRI | Nifty 500 TRI |
|---|---:|---:|---:|---:|---:|
| Initial Capital | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 | ₹1,00,000.00 |
| Final Value | ₹1,21,441.22 | **₹1,28,251.72** | ₹1,20,362.64 | ₹1,33,104.57 | ₹1,25,226.68 |
| Total Return | +21.44% | **+28.25%** | +20.36% | +33.10% | +25.23% |
| CAGR | +6.69% | **+8.65%** | +6.37% | +10.00% | +7.78% |
| Annualized Volatility | 12.65% | 14.56% | 13.65% | 17.23% | 14.52% |
| Max Drawdown | −17.68% | −21.10% | −15.43% | −20.95% | −18.59% |
| Sharpe Ratio (`R_f=7.0%`) | −0.02 | 0.11 | −0.05 | 0.17 | 0.05 |
| Beta / Alpha (vs N50 TRI) | — | 0.85 / +2.18% | — | — | — |
| Beta / Alpha (vs N500 TRI) | — | 0.83 / +0.99% | — | — | — |
| **Reconciliation Diff** | **₹0.00** | **₹0.00** | — | — | — |

- Mode B executed `168` trades across `12` quarterly rebalances (`BULL: 345d`, `MODERATE: 332d`, `VOLATILE: 48d`, `EXTREME: 14d`).
- Dividends reinvested: `₹7,270.60`. Total statutory/broker/DP costs: `₹2,946.28` (incl. `₹1,207.14` DP fees; `2.95%` cost drag; pre-cost return `+31.20%`).
- *Mode A carries retrospective selection bias because today's portfolio was evaluated over past dates.*

---

## 4. Official NSE TRI Coverage Verified in `portfolio_dev` (`2026-12-30`)

| Index Code | Row Count | Date Range | Type |
|---|---:|---|---|
| `NIFTY_50_TRI` | 1,262 | `2021-11-29` → `2026-12-29` | Total Returns Index |
| `NIFTY_500_TRI` | 1,262 | `2021-11-29` → `2026-12-29` | Total Returns Index |
| `NIFTY_MIDCAP_150_TRI` | 1,240 | `2021-12-29` → `2026-12-29` | Total Returns Index |
| `NIFTY_SMALLCAP_250_TRI` | 1,240 | `2021-12-29` → `2026-12-29` | Total Returns Index |
| `NIFTY_50_PRI` | 1,952 | `2019-01-28` → `2026-12-29` | Price Return Index |
| `NIFTY_MIDCAP_150_PRI` | 1,248 | `2021-12-07` → `2026-12-29` | Price Return Index |
| `NIFTY_SMALLCAP_250_PRI` | 1,249 | `2021-12-07` → `2026-12-29` | Price Return Index |

---

## 5. Known Mathematical & Data Caveats

1. **Split-adjusted price vs unadjusted XBRL EPS (`BE-11`):** In `backend/market_data/pit_fundamentals_service.py:690-691`, `pe = float(price_by_sec[sec_id]) / ttm_eps` divides `yfinance` split-adjusted `close_price` (`mode_b_strategy.py:526,548`) by historical unadjusted NSE XBRL `ttm_eps`. Stocks that split/issued bonuses after a past filing date can display artificially lower historical P/E in Mode B ranking until split-factor scaling is applied to XBRL EPS.
2. **Flat risk-free rate:** Sharpe/Alpha currently use a flat `R_f = 7.0%` rather than a daily historical 10Y G-Sec yield curve (only `17` recent G-Sec rows stored in `portfolio_dev`).
3. **Unmodeled tax/microstructure effects:** STCG/LTCG taxes, SIP recurring cash-flow XIRR, NSE circuit-limit execution queues, and restated XBRL filing version chains are not yet modeled.
4. **Frontend numeric safety:** Charting and dashboard formatters (`BacktestCharts.tsx`, `BacktestResultsDashboard.tsx`, `Navbar.tsx`, `StressScenariosView.tsx`) now use `Number.isFinite` and `!= null` checks to avoid rendering `NaN`, `Infinity`, or misleading `0.00%` placeholders when benchmarks are absent.
