# Historical Data Sources and Coverage

**Verified Live DB Snapshot Date:** 2026-12-29 (PostgreSQL `portfolio_dev`)

## 1. Provider Inventory & Licensing Matrix

| Source / Table | Data Provided | History Depth in DB | Publication Timestamps? | Delisted Support | Licensing / Usage |
|---|---|---|---|---|---|
| **Yahoo Finance** (`yfinance_historical` → `market_prices`, `security_corporate_actions`) | Daily OHLCV, split-adjusted close, cash dividends, stock splits | `194,513` bars across `2,749` listings (`2021-05-20` → `2026-12-29`); `122` listings >= 3Y, `92` >= 5Y (`61/61` Nifty 50 historical members have >= 3Y) | EOD trade date only | Partial (`49` inactive listings have historical bars; full historical NSE delisting archive not licensed) | **Non-commercial / research only.** Commercial redistribution **not permitted**. |
| **NSE Corporate & Integrated XBRL Filings** (`nse_xbrl_pit_filings` → `fundamental_metrics`) | Quarterly `REVENUE`, `NET_PROFIT`, `EPS`, `NET_WORTH`, `TOTAL_DEBT`, `ROE`, `PROFIT_MARGINS`, `DEBT_TO_EQUITY` | `8,151` rows across **`60` securities**, `27` quarters (`2020-03-31` → `2026-09-30`) | **Yes** (`reported_at` IST broadcast timestamp: `2020-04-17` → `2026-11-13`) | Not synced beyond Nifty 50 historical members | Public corporate disclosures; verify redistribution terms before commercial SaaS resale. |
| **Yahoo Finance Fundamentals** (`yfinance_fundamentals_feed` → `fundamental_metrics`) | Latest TTM snapshot metrics only (NOT point-in-time) | `26,964` rows across `2,638` securities (`2026-12-27` → `2026-12-29`) | No historical filing dates (**never used by Mode B**) | No | Non-commercial research only. |
| **NSE Indices Limited (`niftyindices.com`)** (`benchmark_index_observations`) | Official daily **Total Returns Index (TRI)** incl. reinvested dividends | **1,240 rows each** (`2021-12-29` → `2026-12-29`) for `NIFTY_50_TRI`, `NIFTY_MIDCAP_150_TRI`, `NIFTY_500_TRI`, `NIFTY_SMALLCAP_250_TRI` | Daily official index close | Inherent (official index composition) | Public portal; commercial redistribution **disabled** (`commercial_redistribution_permitted=false`). |
| **NSE Index Constituent Archives** (`index_constituent_history`) | Historical index membership spells | `NIFTY_50`: `61` spells (`2021-01-01` → `2026-09-30`, **`verified`**); `NIFTY_500` (`500`), `NIFTY_MIDCAP_150` (`150`), `NIFTY_SMALLCAP_250` (`250`) **`official_snapshot`** | Effective dates for Nifty 50 semi-annual reconstitutions | Yes for Nifty 50 reconstitutions; snapshot-only for other indices | Public NSE archive CSVs; historical semi-annual reconstitutions outside Nifty 50 require licensed archive. |
| **Yahoo Finance Macro/VIX** (`^INDIAVIX` → `economic_observations`; `^NSEI` → `benchmark_index_observations`) | Daily India VIX & Nifty 50 Price Index for 50/200-DMA regime replay | `INDIA_VIX`: `1,742` rows (`2020-01-02` → `2026-12-29`); `NIFTY_50_PRI`: `1,952` rows (`2019-01-28` → `2026-12-29`) | Daily close | N/A | Non-commercial research only. |
| **Indian Business RSS Feeds** (ET, Moneycontrol, LiveMint → `market_news_articles`) | Headlines, summaries, hybrid `RISK_TAXONOMY` + Gemini / lexicon sentiment | **`102` articles total** (`17` from `2024`, `85` from `2026`) | `published_at` & `retrieved_at` | No historical multi-year archive | **Blocked for Mode B:** free RSS feeds retain only recent weeks. |
| **Macro Yields** (`INDIA_10Y_GSEC_YIELD`, `RBI_REPO_RATE`, `INDIA_CPI_INFLATION`, `INDIA_GDP_GROWTH`) | Macro snapshots | `17` rows each (`2026-11-17` → `2026-12-29`) | `observation_date` | N/A | Too shallow for daily historical G-Sec `Rf`; backtest uses flat `7.0%` p.a. |

## 2. Live Mode B Universe Readiness (3-Year Window: `2023-12-29` → `2026-12-29`)

| Universe Code | Index Members | XBRL PIT Overlap | Coverage % | Evidence Status | Mode B Eligible? |
|---|---:|---:|---:|---|---|
| `NIFTY_50` | 58 | **57** | **98.3%** | `verified` | **YES (`available=True`)** |
| `SURVIVORSHIP_NSE_ALL` | NSE master (`2,705` active, `50` inactive) | 60 | Subset | `survivorship_nse_master` | **YES (with subset caveat)** |
| `NIFTY_500` | 500 | 60 | 12.0% | `official_snapshot` | **NO — GATED (`< 25%`)** |
| `NIFTY_MIDCAP_150` | 150 | 4 | 2.7% | `official_snapshot` | **NO — GATED** |
| `NIFTY_SMALLCAP_250` | 250 | 0 | 0.0% | `official_snapshot` | **NO — GATED** |

## 3. Known Data Gaps & Special Calendar Notes

- **5 Special NSE Sessions Excluded from Aligned Equity Calendar:** During `2023-12-29` → `2026-12-29`, official NSE TRI series contain `744` dates while Yahoo Finance daily equity feeds omit `5` special sessions (`2024-01-20`, `2024-03-02`, `2024-05-18`, `2026-02-01`, `2026-11-08` — Saturday DR/budget/Muhurat sessions). Start-to-end TRI returns are unaffected.
- **No Historical News Archive:** Free RSS feeds cannot supply 2021–2025 daily Indian corporate news. `PostgresHistoricalNewsProvider` reports `BLOCKED_NO_MULTIYEAR_ARCHIVE`, allowing a licensed archival provider (e.g., Factiva, Dow Jones, Refinitiv, Ace Equity, or BSE/NSE archival announcements API) to be plugged in via `HistoricalNewsProvider`.
- **No Historical BSE Scrip-Group Ledger:** Missing historical BSE groups default to Group A/B and mark trades as `estimated`.
- **No Full Restatement Version Ledger:** If NSE later amends an old filing, `upsert_pit_quarterly_metrics` updates that quarter's row in place rather than keeping bi-temporal revisions.
- **Capital Gains Taxes Excluded:** STCG/LTCG and dividend slab taxes vary per investor and are intentionally excluded from statutory transaction charges.
