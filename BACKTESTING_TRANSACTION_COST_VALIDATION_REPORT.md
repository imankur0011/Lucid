# Lucid — Historical Indian Equity Transaction-Cost Audit & Validation Report

**Release Model Version:** `IN_COST_MODEL_2026_03_01`  
**Audit Completion Date:** November 30, 2026  
**Repository Branch:** `audit/e2e-production-readiness` (Baseline Commit: `c252b17`)  
**Alembic Schema Revision:** `b1d4e8f2a9c3` (`extend historical cost and dp schedules`)  
**Database Footprint:** `69` relational domain tables (`70` total PostgreSQL tables including `alembic_version`), `45` verified/disclosed rows in `historical_fee_schedules`  
**Cost Model Release Decision:** **Decision B — Cost Model Verified with Disclosed Estimates**

---

## 1. Executive Summary & Audit Scope

Following the initial financial validation in [`BACKTESTING_FINANCIAL_VALIDATION_REPORT.md`](file:///Users/ankur/Documents/MajorProject/app/BACKTESTING_FINANCIAL_VALIDATION_REPORT.md), this focused engineering and regulatory audit inspected every component of Lucid's Indian equity delivery transaction-cost pipeline (`TransactionCostEngine`, `backtest_engine.py`, `historical_data_service.py`, `backtests.py`, `backtest_export.py`, PostgreSQL models, Alembic migrations, frontend wizard/dashboard components, and automated tests) across three mandatory areas:

1. **NSE Transaction Charges & IPFT Revision (Effective March 1, 2026 — `NSE/FA/73061`)** and complete `2021–2026` NSE component history (`NSE/FA/46730`, `NSE/FA/56129`, `NSE/FA/61137`, `NSE/FA/64323`, `NSE/FA/73061`).
2. **BSE Security-Group-Specific & Client-Facing Transaction Charges (`BSE_MC_20250429_51` Section 3.3, `20210210-42`, `20221109-7`, `20221124-22`)**, `₹1/Cr` BSE IPF inclusion, and explicit handling of unclassified historical BSE groups.
3. **Broker-Specific Historical Depository Participant (DP) Charges & Per-ISIN / Settlement-Day Grouping**, incorporating the October 1, 2024 CDSL tariff revision, Zerodha's pre/post-October 2024 schedules (standard vs. explicit female primary holder waiver), Groww/generic estimates, GST non-double-counting, and PostgreSQL overlap prevention.

---

## 2. NSE Transaction Charges & IPFT (`2021–2026`, incl. `NSE/FA/73061`)

Primary circular inspection (`NSE/FA/73061` dated February 27, 2026, referencing `NSE/FA/64323` dated September 27, 2024) established two prior gaps in Lucid's 5-year model:
1. Prior code cited `NSE/FA/64232` instead of the authoritative **`NSE/FA/64323`**.
2. NSE Cash Market IPFT (`Investor Protection Fund Trust`) was previously omitted, whereas **effective March 1, 2026 (`NSE/FA/73061`)**, NSE increased Capital Market Transaction Charges from `₹297/Cr` to **`₹306.99/Cr`** (`0.0030699%`) while reducing NSE IPFT from `₹10/Cr` to **`₹0.01/Cr`** (`0.0000001%`), leaving total combined NSE outflow **unchanged at `₹307.00/Cr` (`0.00307%`)**.
3. Between `2023-04-01` and `2026-02-28`, NSE IPFT was `₹10/Cr` (`0.0001%`) separately subject to **18% GST**, alongside exchange transaction charges (`₹325/Cr` -> `₹322/Cr` -> `₹297/Cr`).

### Verified NSE Equity Delivery Schedule History

| Schedule ID | Effective Period | NSE Exchange Tx | NSE IPFT | Combined NSE + IPFT | Delivery STT (Buy/Sell) | Stamp Duty (Buy) | SEBI Fee | Trading GST (18% Base) | Primary Regulatory Reference |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| `IN_EQUITY_DELIVERY_2021_03_01` | `2021-03-01` .. `2022-11-30` | `0.0034500%` (`₹345/Cr`) | `0.0000001%` (`₹0.01/Cr`) | `0.0034501%` | `0.10%` | `0.015%` | `0.0001%` | `Brk + Exch + IPFT + SEBI` | `NSE/FA/46730` |
| `IN_EQUITY_DELIVERY_2022_12_01` | `2022-12-01` .. `2023-03-31` | `0.0034500%` (`₹345/Cr`) | `0.0000001%` (`₹0.01/Cr`) | `0.0034501%` | `0.10%` | `0.015%` | `0.0001%` | `Brk + Exch + IPFT + SEBI` | `NSE/FA/46730` (paired with Dec 2022 BSE split) |
| `IN_EQUITY_DELIVERY_2023_04_01` | `2023-04-01` .. `2024-03-31` | `0.0032500%` (`₹325/Cr`) | `0.0001000%` (`₹10/Cr`) | `0.0033500%` | `0.10%` | `0.015%` | `0.0001%` | `Brk + Exch + IPFT + SEBI` | `NSE/FA/56129` |
| `IN_EQUITY_DELIVERY_2024_04_01` | `2024-04-01` .. `2024-09-30` | `0.0032200%` (`₹322/Cr`) | `0.0001000%` (`₹10/Cr`) | `0.0033200%` | `0.10%` | `0.015%` | `0.0001%` | `Brk + Exch + IPFT + SEBI` | `NSE/FA/61137` (`2/2024`) |
| `IN_EQUITY_DELIVERY_2024_10_01` | `2024-10-01` .. `2026-02-28` | `0.0029700%` (`₹297/Cr`) | `0.0001000%` (`₹10/Cr`) | `0.0030700%` | `0.10%` | `0.015%` | `0.0001%` | `Brk + Exch + IPFT + SEBI` | `SEBI/HO/MRD/TPD-1/P/CIR/2024/92`, `NSE/FA/64323` |
| `IN_EQUITY_DELIVERY_2026_03_01` | `2026-03-01` .. Present | `0.0030699%` (`₹306.99/Cr`) | `0.0000001%` (`₹0.01/Cr`) | `0.0030700%` | `0.10%` | `0.015%` | `0.0001%` | `Brk + Exch + IPFT + SEBI` | **`NSE/FA/73061` (Feb 27, 2026)** |

### Accounting Precision & Combined Outflow Invariant
On `₹1,00,00,000` (`₹1 Crore`) turnover under Zerodha:
- **Feb 28, 2026:** NSE Tx = `₹297.00`, NSE IPFT = `₹10.00`, combined = `₹307.00`.
- **Mar 2, 2026:** NSE Tx = `₹306.99`, NSE IPFT = `₹0.01`, combined = `₹307.00`.
- **Quantization (`_round2`):** `TransactionCostEngine` computes `comb = round2(val * (nse_tx_rate + nse_ipft_rate))`, `ipft = min(comb, round2(val * nse_ipft_rate))`, and `exch = comb - ipft` so small-order sub-paise fractions never create `₹0.01` phantom discrepancies across Feb 28 / Mar 1, 2026 transitions (`test_nse_fa_73061_march_2026_transition_and_large_small_orders`).

---

## 3. BSE Security-Group-Specific & Client-Facing Charges (`BSE_MC_20250429_51`)

Inspection of BSE Master Circular `20250429-51` (Section 3.3) and Notices `20210210-42`, `20221109-7`, `20221124-22`, `20171124-33`, and `20150105-34` corrected two critical behaviors:

1. **Client-Facing Historical Group A/B Rate (`2021-03-01`..`2022-11-30`):** Prior code applied `0.00275%` across all BSE scrips in 2021–Nov 2022. Per BSE Notice `20210210-42`, `0.00275%` applied only to BSE-exclusive scrips (`E/F/FC/G/GC/I/W/T` when exclusive) and `M/MT/TS/MS/IF/IT/R`, whereas common non-exclusive Group **A/B** tier-1 retail pass-through billing (`<= ₹1,250 Cr/mo`) was **`₹345/Cr` (`0.00345%`)** before moving to a flat **`₹375/Cr` (`0.00375%`)** effective **December 1, 2022** (`Notice 20221109-7`).
2. **BSE IPF Included Inside Exchange Charge:** Unlike NSE, all BSE Equity Cash transaction charges already include `₹1/Cr` BSE Investor Protection Fund (IPF) contribution (`BSE_MC_20250429_51`, p. 48); `nse_ipft_charges` is strictly `0.00` for BSE trades.

### BSE Security-Group Tariff Resolution Matrix (`resolve_bse_exchange_rate`)

| BSE Security Group / Flag | Rate Applied | Evidence Status | Notes & Primary Citation |
|---|---|---|---:|
| `A`, `B`, `NS`, `NT` (`2021-03-01`..`2022-11-30`) | `0.00345%` (`₹345/Cr`) | `verified` | BSE Notice `20210210-42` Tier-1 client-facing pass-through incl. ₹1/Cr IPF |
| `A`, `B`, `NS`, `NT` (`2022-12-01`+) | `0.00375%` (`₹375/Cr`) | `verified` | BSE Notice `20221109-7` & `MC 20250429-51` Sec 3.3 |
| `M`, `MT`, `TS`, `MS`, `IF`, `IT`, `R` | `0.00275%` (`₹275/Cr`) | `verified` | SME / ITP / REIT / InvIT group flat schedule (`MC 20250429-51` Sec 3.3) |
| `E`, `F`, `FC`, `G`, `GC`, `I`, `W`, `T` (`bse_exclusive=True`) | `0.00275%` (`₹275/Cr`) | `verified` | BSE-exclusive scrip schedule |
| `E`, `F`, `FC`, `G`, `GC`, `I`, `W`, `T` (`bse_exclusive=False`) | Group A/B schedule (`0.00345%` -> `0.00375%`) | `verified` | Non-exclusive scrip client-facing schedule |
| `X`, `XT`, `Z`, `XC`, `XD` | **`0.10000%` (`₹10,000/Cr`)** | `verified` | Notice `20171124-33` & `MC 20250429-51` Sec 3.3 |
| `P`, `ZP` | **`1.00000%` (`₹1,00,000/Cr`)** | `estimated` | Notice `20150105-34` upfront T-day gross levy modeled prior to monthly T+1 demat offset (emits explicit warning) |
| **Missing / `UNKNOWN` / `INVALID:*`** | Group A/B schedule (`0.00345%` -> `0.00375%`) | **`estimated`** | Lucid Security Master has `72` BSE listings without stored historical BSE group column; emits explicit user warning |

Same-company ISIN differentiation (`RELIANCE` on NSE vs `500325` on BSE) is preserved both in `TransactionCostEngine` and `resolve_backtest_securities` (when explicitly requesting BSE via `exchange="BSE"`, `bse_group`, `bse_exclusive`, and optional dated `bse_group_history`).

---

## 4. Historical Depository Participant (DP) Charges & Per-ISIN Settlement-Day Grouping

### Verified & Disclosed DP Tariff Schedules

| Broker Profile | DP Account Option | Effective Window | Depository Comp. | Broker Comp. | Base Fee | 18% GST | Total DP Charge | Evidence Status | Source |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| `zerodha` | `standard` | `2021-01-01` .. `2024-09-30` | `₹5.50` | `₹8.00` | `₹13.50` | `₹2.43` | **`₹15.93`** | `verified` | `zerodha.com/charges` / CDSL pre-Oct 2024 |
| `zerodha` | `standard` | `2024-10-01` .. Present | `₹3.50` | `₹9.50` | `₹13.00` | `₹2.34` | **`₹15.34`** | `verified` | `zerodha.com/charges` (Oct 1, 2024 CDSL revision) |
| `zerodha` | `female_primary` *(explicit only)* | `2021-01-01` .. `2024-09-30` | `₹5.25` | `₹8.00` | `₹13.25` | `₹2.39` | **`₹15.64`** | `verified` | CDSL `₹0.25` female concession + Zerodha base |
| `zerodha` | `female_primary` *(explicit only)* | `2024-10-01` .. Present | `₹3.25` | `₹9.50` | `₹12.75` | `₹2.30` | **`₹15.05`** | `verified` | `zerodha.com/charges` (`₹3.25 + ₹9.50 + GST`) |
| `groww` | `standard` | `2021-01-01` .. `2024-09-30` | `₹5.50` | `₹8.00` | `₹13.50` | `₹2.43` | `₹15.93` | **`estimated`** | Generic pre-Oct 2024 discount fallback; Groww-specific prior revision unconfirmed |
| `groww` | `standard` | `2024-10-01` .. Present | `₹3.50` | `₹16.50` | `₹20.00` | `₹3.60` | **`₹23.60`** | `verified` | Groww DP Schedule (`₹16.50 + ₹3.50 + GST`) |
| `flat_20` | `standard` | `2021-01-01` .. `2024-09-30` / `2024-10-01`+ | `₹5.50` / `₹3.50` | `₹8.00` / `₹9.50` | `₹13.50` / `₹13.00` | `₹2.43` / `₹2.34` | `₹15.93` / `₹15.34` | **`estimated`** | Generic CDSL discount benchmark |
| `full_service` | `standard` | All periods | `₹3.50` | `₹17.69` | `₹21.19` | `₹3.81` | `₹25.00` | **`estimated`** | Full-service illustrative tariff |
| Any | `custom_dp` | Any date | `₹0.00` | User-set / 1.18 | User-set / 1.18 | Incl. | User ₹ | `estimated` | User-configured inclusive DP rate |
| Any | `none` / `include_dp_charges=False` | Any date | `₹0.00` | `₹0.00` | `₹0.00` | `₹0.00` | `₹0.00` | `verified` | Explicit zero-DP exclusion mode |

**Strict Integrity Rules Enforced:**
- **Zero Profile Auto-Inference:** Lucid NEVER inspects or infers user profile gender/account tier; `dp_account_type` defaults to `"standard"` and `"female_primary"` only applies when explicitly chosen by the user.
- **Per-ISIN per-Settlement-Day Grouping:** Both `TransactionCostEngine` (`(isin or symbol, sett_id)`) and `simulate_backtest` (`dp_charged_keys: set[Tuple[str, date, str]]`) charge DP at most **once** per ISIN/scrip per delivery SELL settlement day—even across repeated partial fills on the same day—while distinct ISINs or distinct settlement dates charge independently (`14` test scenarios verified).
- **Zero GST Double Counting:** Trading `gst` equals exact `18%` of `(brokerage + exchange_charges + nse_ipft_charges + sebi_charges)`. DP fees store `dp_depository_component`, `dp_broker_component`, and `dp_gst_component` separately (`dp_base_fee + dp_gst_component == dp_charges`) and are never taxed a second time inside trading `gst`.
- **Pre-2021 / Unknown Broker Guard:** Dates earlier than `2021-01-01` or unknown broker IDs return `evidence_status = "unavailable"` with explicit warning disclosures rather than fabricating verified rates.

---

## 5. Database Persistence, Schema Extension & Overlap Constraint

Migration [`b1d4e8f2a9c3_extend_historical_cost_and_dp_schedules.py`](file:///Users/ankur/Documents/MajorProject/app/backend/alembic/versions/b1d4e8f2a9c3_extend_historical_cost_and_dp_schedules.py) (`down_revision = "9c2d4e6f8a1b"`) upgraded `portfolio_dev` safely (and passed full `upgrade -> downgrade -> upgrade` testing on disposable `portfolio_mig_test`):

1. Enabled PostgreSQL `btree_gist` extension (`CREATE EXTENSION IF NOT EXISTS btree_gist`).
2. Created `historical_fee_schedules` (`18` columns, `45` initial seed rows from `build_historical_fee_schedule_seed_rows()`) with CheckConstraints on valid dates/evidence statuses AND PostgreSQL GiST `ExcludeConstraint` **`excl_hist_fee_no_overlap`** preventing overlapping `[effective_from, coalesce(effective_until, '9999-12-31')]` ranges for identical `(exchange, broker_id, cost_component, security_category, exclusive_status, dp_account_type, side)`.
3. Extended `backtest_runs` with `include_dp_charges`, `dp_account_type`, `custom_dp_charge`, and `fee_schedule_version` (`IN_COST_MODEL_2026_03_01`).
4. Extended `backtest_trades` with `nse_ipft_charges`, `dp_depository_component`, `dp_broker_component`, `dp_gst_component`, `bse_group_used`, and `cost_evidence_status`.

Schema totals after migration: **`69` domain tables** (`70` total PostgreSQL tables including `alembic_version`), **`708` domain columns** (`257` in Domain 5), **`96` foreign-key constraints**.

---

## 6. Revalidation of Live 5-Year Baseline (`2021-11-29` .. `2026-11-27`)

Re-executed read-only against `portfolio_dev` (`RELIANCE, TCS, HDFCBANK, INFY`, `25%` equal weights, `₹1,00,000` initial capital, quarterly rebalancing, `Zerodha`, `5 bps` slippage, `reinvest_pro_rata` dividends across `1,235` aligned trading days):

| Metric | Prior Baseline (`c252b17`) | Audited Model (`standard` DP) | Audited Model (`female_primary` DP) | Audited Model (`none` DP) |
|---|---:|---:|---:|---:|
| **Ending Portfolio Value** | `₹1,05,417.51` | **`₹1,05,426.68`** | `₹1,05,435.67` | `₹1,05,530.97` |
| **Total Return %** | `+5.42%` | **`+5.43%`** | `+5.44%` | `+5.53%` |
| **Nifty 50 TRI / Nifty 500 TRI** | `+59.14%` / `+71.69%` | `+59.14%` / `+71.69%` | `+59.14%` / `+71.69%` | `+59.14%` / `+71.69%` |
| **Executed Trades / Rebalances** | `68` trades / `20` rebalances | `68` trades / `20` rebalances | `68` trades / `20` rebalances | `67` trades / `20` rebalances |
| **DP Chargeable Sell Scrip-Days** | `31` (`31 × ₹15.93`) | **`31` (`15 × ₹15.93` + `16 × ₹15.34`)** | `31` (`15 × ₹15.64` + `16 × ₹15.05`) | `0` |
| **Total DP Charges (Dep / Brk / GST)** | `₹493.83` (unsplit) | **`₹484.39` (`₹138.50` / `₹272.00` / `₹73.89`)** | `₹475.40` (`₹130.75` / `₹272.00` / `₹72.65`) | `₹0.00` |
| **Total Transaction Costs** | `₹867.73` | **`₹858.56`** | `₹849.57` | `₹365.52` |
| **NSE Exchange Tx / NSE IPFT** | `₹7.51` / `₹0.00` | `₹7.51` / `₹0.00` *(₹3k avg lot rounds sub-paise IPFT)* | `₹7.51` / `₹0.00` | `₹7.35` / `₹0.00` |
| **Unrounded Reconciliation Diff** | `₹0.000000` | **`₹0.000000`** (`₹0.01` rounded) | `₹0.000000` (`₹0.01` rounded) | `₹0.000000` (`₹0.01` rounded) |
| **Cost Evidence Status** | N/A | **`verified`** | **`verified`** | **`verified`** |

- **Schedules Exercised Across Live 5Y Trades:** `IN_EQUITY_DELIVERY_2021_03_01` (17 trades), `IN_EQUITY_DELIVERY_2022_12_01` (2), `IN_EQUITY_DELIVERY_2023_04_01` (9), `IN_EQUITY_DELIVERY_2024_04_01` (8), `IN_EQUITY_DELIVERY_2024_10_01` (20), and **`IN_EQUITY_DELIVERY_2026_03_01` (`12` trades under `NSE/FA/73061`)** plus `41` `EX_DIVIDEND_CASH` events (`₹9,579.00` dividends).
- **Large-Scale ₹1 Crore IPFT Verification (`initial_capital = ₹1,00,00,000`):** Across 137 trades (`₹2.25 Cr` total turnover), NSE IPFT totaled **`₹8.46`** (`₹1.94` under `2023_04_01`, `₹1.60` under `2024_04_01`, `₹4.92` under `2024_10_01`, and **`₹0.00`** under `2026_03_01` while `nse_transaction_charges` stepped seamlessly from `0.00297%` to `0.0030699%`; unrounded reconciliation diff **`₹0.000000`**).

---

## 7. API, Export & Frontend Cost Parity

- **REST API ([`backend/api/v1/backtests.py`](file:///Users/ankur/Documents/MajorProject/app/backend/api/v1/backtests.py)):** Added `include_dp_charges`, `dp_account_type`, and `custom_dp_charge` request inputs (`HTTP 422` validation if `custom_dp` omits amount), `bse_group`/`bse_exclusive` per holding and CSV import, persisted `fee_schedule_history` + `dp_account_options` on `GET /metadata`, and full trade breakdown fields on `/{id}/trades` & `/{id}/results`.
- **CSV & PDF Exports ([`backend/portfolio_engine/backtest_export.py`](file:///Users/ankur/Documents/MajorProject/app/backend/portfolio_engine/backtest_export.py)):** `trades_csv` and `export_backtest_pdf` Section 4/5 now read and display identical `NSE Tx`, `NSE IPFT`, `BSE Tx`, `SEBI`, `Stamp Duty`, trading `GST`, itemized `DP` components (`Depository + Broker + GST` & sell scrip-days), `bse_group_used`, `fee_schedule_version`, and `cost_evidence_status`.
- **Frontend UI ([`BacktestConfigWizard.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/BacktestConfigWizard.tsx), [`BacktestResultsDashboard.tsx`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/components/BacktestResultsDashboard.tsx), [`api.ts`](file:///Users/ankur/Documents/MajorProject/app/frontend/src/lib/api.ts)):** Added explicit DP Account Profile selector (`standard`, `female_primary`, `custom_dp`, `none`), updated Zerodha/Groww descriptions, added effective-dated NSE/BSE/DP tariff disclosures banner, and added the 10-cell **Itemized Indian Equity Transaction & DP Fee Schedule Breakdown** panel + `VERIFIED` / `ESTIMATED` / `UNAVAILABLE` evidence badge and contract-note estimate tooltip.

---

## 8. Post-Edit Verification Results Ledger

| Verification Command | Scope & Database Isolation | Verified Result |
|---|---|---|
| `.venv/bin/python -m pytest backend/tests/test_backtest_transaction_cost_audit.py ... -q` | Dedicated NSE/FA/73061, BSE group matrix, 14 DP scenarios, GiST overlap rejection, and API/CSV/PDF parity (`portfolio_test_isolated`) | **29 passed, 0 failed** (`8.63s`) |
| `.venv/bin/python -m pytest backend/tests/ -q --durations=10` | Full **34-file backend suite** in disposable `portfolio_test_isolated` (post-all code edits, incl. saved-run fee immutability) | **266 passed, 0 failed** (`56.80s`) |
| `npx playwright test --reporter=list` (`frontend/`) | Full Chromium E2E suite across Desktop, Tablet & Mobile (`portfolio_e2e_isolated`), incl. DP tariff wizard & itemized cost dashboard assertions | **28 passed, 0 failed, 0 skipped** (`1.3m`) |
| `npm run lint && npx tsc --noEmit && NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1 npm run build && npm audit` | Frontend ESLint, TypeScript compiler, Next.js `16.4.6` production build & CVE scan | **0 errors/warnings, clean build, `found 0 vulnerabilities`** |
| `.venv/bin/python -m compileall -q backend scripts && .venv/bin/bandit -r backend -ll -q && .venv/bin/python -m pip_audit -r backend/requirements-lock.txt` | Python bytecode compilation, Bandit High/Med SAST & locked dependency scan (`160` packages in `backend/requirements-lock.txt`) | **Exited 0, 0 High/Med findings, `No known vulnerabilities found`** |
| `.venv/bin/python scripts/validate_env.py` & `scripts/verify_e2e.py` & `scripts/validate_documentation.py` | Environment (`5/5`), E2E System Check (`12/12`, `b1d4e8f2a9c3`, `70` tables), Doc & Link Consistency (`8/8`, `69` domain tables, `105` OpenAPI paths) | **All Checks Passed (`0` broken links)** |
| PostgreSQL migration cycle check (`portfolio_mig_test`) | `upgrade head -> downgrade 9c2d4e6f8a1b -> upgrade head` + `excl_hist_fee_no_overlap` test + cleanup | **Passed; `0` leftover test/mig DBs** |

---

## 9. Cost Model Release Decision

**DECISION B — COST MODEL VERIFIED WITH DISCLOSED ESTIMATES.**

Lucid's transaction-cost engine is mathematically reconciled (`₹0.000000` unrounded drift), database-backed with non-overlapping PostgreSQL exclusion constraints (`historical_fee_schedules`), parity-tested across UI/API/CSV/PDF exports, and primary-source verified for all `2021–2026` NSE/IPFT circulars (including `NSE/FA/73061`), Zerodha historical/current DP tariffs (standard & explicit female primary), Groww post-Oct 2024 DP tariffs, and explicitly classified BSE security groups (`A/B/NS/NT`, `M/MT/TS/MS`, `IF/IT/R`, exclusive `E/F/FC/G/GC/I/W/T`, `X/XT/Z/XC/XD`). Decision **B** (rather than A) reflects explicit engineering honesty regarding four disclosed fallback/estimate categories that are clearly flagged in UI, API, and PDF exports:
1. Unclassified BSE listings when historical per-date BSE scrip group membership is absent from Lucid's local Security Master (`72` BSE listings default to client-facing Group A/B tariff with `cost_evidence_status = "estimated"` and an explicit warning).
2. BSE Group `P/ZP` trades modeled at upfront T-day gross levy (`1.00%`) prior to monthly T+1 demat settlement offsets.
3. Pre-October 2024 Groww DP tariffs and generic `flat_20` / `full_service` DP schedules flagged as `estimated` / illustrative benchmarks.
4. Per-order `₹0.01` (`ROUND_HALF_UP`) statutory quantization compared to end-of-day contract-note aggregate `₹1` rounding on STT and Stamp Duty.
