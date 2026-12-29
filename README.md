<div align="center">

# 🌟 Lucid
### Intelligent Investment Portfolio Platform for Indian Retail Equities
**Bridging Institutional Wealth Management & Indian Retail Investors via Multi-Agent AI & Deterministic Financial Mathematics**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.143.3-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-16.4.6-black.svg?logo=next.js&logoColor=white)](https://nextjs.org)
[![React](https://img.shields.io/badge/React-19.3.0-61DAFB.svg?logo=react&logoColor=black)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6.svg?logo=typescript&logoColor=white)](https://www.typescriptlang.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%2B-4169E1.svg?logo=postgresql&logoColor=white)](https://www.postgresql.org)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org)
[![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-4.1-38B2AC.svg?logo=tailwind-css&logoColor=white)](https://tailwindcss.com)
[![SciPy](https://img.shields.io/badge/SciPy-1.18.1-8CAAE6.svg?logo=scipy&logoColor=white)](https://scipy.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

[Quick Start](#one-command-automated-setup) • [Features](#key-features) • [Screenshots](#application-screenshots) • [Tech Stack](#technology-stack) • [Manual Setup](SETUP_AND_INSTALLATION.md) • [Codebase Guide](docs/CODEBASE_GUIDE.md) • [File Catalog](docs/CODEBASE_FILE_CATALOG.md) • [Function Index](docs/FUNCTION_AND_FILE_INDEX.md) • [Guide Q&A Deck](presentation/qa_guide/Lucid_Guide_QA_Presentation.pdf) • [Lifecycle Commands](#lifecycle-management) • [Postman](#postman-api-testing)

</div>

---

> [!IMPORTANT]
> **Academic & Educational Disclaimer**: Lucid is an academic research platform and institutional-grade decision-support prototype. It does not provide SEBI-registered investment advice, portfolio management services (PMS), or guarantee investment returns. All analyses, allocations, and simulations are for educational evaluation purposes.

---

## What is Lucid?

**Lucid** is an open-source, full-stack intelligent investment portfolio platform designed specifically for the **Indian equity market** (NSE and BSE). It captures the disciplined methodologies of institutional Indian mutual fund managers and brings them directly to everyday retail investors.

Retail equity investors in India often face speculative social media advice, expensive mutual fund expense ratios, or institutional platforms costing upwards of \$25,000/year. Lucid bridges this divide by combining **SEBI-aligned psychometric & NLP investor profiling**, a **13-node LangGraph multi-agent research pipeline** (6 hybrid LLM + 7 deterministic nodes) for qualitative stock analysis, and **deterministic mathematical optimization (SciPy SLSQP)** for final asset weights. To ensure every recommendation is actionable in a standard Indian demat account, Lucid translates continuous weights into **whole-share integer quantities ($Q_i \in \mathbb{Z}^+$)** with an explicit unallocated cash cushion ($C_{\text{res}}$).

---

## Key Features

| Feature | Description |
|---|---|
| **SEBI Psychometric Questionnaire** | 5-question risk assessment assigning investors to SEBI-aligned risk score tiers. |
| **Active Security Master** | Synchronizes ~2,637 active NSE/BSE equities (`2,594` / `98.4%` named sectors; `2,601` securities / `100%` of `2,598` fresh active NSE with DB fundamentals) plus automated hourly/EOD price sync. |
| **Multi-Agent Research Pipeline** | 13-node sequential LangGraph workflow (6 hybrid LLM + 7 deterministic nodes) with versioned prompt registry (`backend/agent/prompts.py`), aligned to the same top-12 candidates across `fundamental_analyst`, `analyst` (Strategist), and `critic`. |
| **Deterministic SciPy SLSQP Solver** | Minimizes variance or maximizes Sharpe ratio with strict stock ($\le 25\%$) and sector ($\le 40\%$) caps. |
| **Whole-Share Integer Allocator** | Converts continuous percentage weights into whole-share lot sizes with zero cash overspend. |
| **Transparent Fiduciary Explainability** | Dual-level qualitative rationales grounded in live DB metrics (macro fit, P/E, ROE, D/E or CAR/NPA for banks, beta, dividend yield, 3Y CAGR, and regulatory/RSS filings). |
| **Demat Portfolio Diagnosis** | Uploads or enters existing stock holdings to diagnose sector drift and concentration risk. |
| **Real-Time Portfolio Monitoring** | Continuous tracking against target weights with rebalancing alerts when drift exceeds $\pm 5\%$. |
| **Tax-Aware Rebalancing Preview** | Previews rebalancing trades accounting for Indian STT and short/long-term capital gains rules. |
| **Multi-Portfolio Versioning** | Maintains complete immutable historical versions ($v_1, v_2, \dots$) with visual comparisons. |
| **Portfolio Backtesting & Nifty TRI** | Rolling 5-year daily whole-share backtesting (split-adjusted + explicit ex-date dividends, Oct 2024 statutory fees) benchmarked simultaneously against official **Nifty 50 TRI** & **Nifty 500 TRI** with PDF/CSV exports. |

---

## Application Screenshots

### Landing Page & Interactive Sample Allocation
Introduces Lucid's non-custodial whole-share investing workflow with a realistic allocation preview and live scale highlights (`2,637` active NSE/BSE equities, `13`-node LangGraph pipeline, `5`-year Nifty TRI backtests).

<div align="center">
  <img src="docs/screenshots/ui_landing_dashboard.png" alt="Lucid Landing Page & Sample Allocation Preview" width="850" />
</div>

### Natural-Language Investor Profiling (AI-Assisted + Deterministic)
Lets investors describe goals, capital, horizon, and restrictions in plain English (`<= 8,000` chars) with strict evidence validation, zero silent assumptions, and targeted follow-up questions.

<div align="center">
  <img src="docs/screenshots/ui_nlp_onboarding.png" alt="Lucid Natural-Language Investor Profiling UI" width="850" />
</div>

### Portfolio Command Center & Sector Exposure
Displays the active portfolio version, live market regime (`BULL • VIX`), EOD freshness badge (`DB Verified EOD • Last Close (Weekend)` when markets are closed), expected return/volatility, Sharpe ratio, diversification score, and sector caps.

<div align="center">
  <img src="docs/screenshots/ui_portfolio_allocation.png" alt="Portfolio Command Center & Sector Exposure" width="850" />
</div>

### Historical Portfolio Backtesting & Nifty 50 / Nifty 500 TRI Comparison
Simulates historical whole-share portfolio performance across up to 5 rolling years against **Nifty 50 TRI** & **Nifty 500 TRI** (plus style benchmarks) with SEBI effective-dated statutory fees and exportable PDF/CSV reports.

<div align="center">
  <img src="docs/screenshots/ui_backtest_results.png" alt="Portfolio Backtesting & Official Nifty 50/500 TRI Comparison" width="850" />
</div>

---

## Technology Stack

| Layer | Component | Technology | Version | Purpose |
|---|---|---|---|---|
| **Frontend** | Framework & UI | Next.js, React, Tailwind CSS | `16.4.6` / `19.3.0` / `4.1` | Responsive investor web application |
| **Frontend** | Language | TypeScript | `5.8.0` | End-to-end type safety |
| **Backend** | API Engine | FastAPI, Uvicorn | `0.143.3` / `0.54.0` | 112 REST endpoints / 120 ops (ASGI) |
| **Backend** | Language | Python | `3.12+` (`3.14.7` verified) | Business logic, optimizer, agents & backtesting |
| **Database** | Core Store | PostgreSQL | `16+` | 72 database tables (71 domain tables + 1 alembic table) |
| **Database** | ORM & Migrations | SQLAlchemy, Alembic | `2.1` / `1.20` | Relational mapping & schema revisions (`d3f7a1b9e2c4`) |
| **Optimization**| Mathematical Solver | SciPy (SLSQP), NumPy | `1.18.1` / `2.5.4` | Convex portfolio weight optimization |
| **AI Agents** | Agent Pipeline | LangGraph, Google Gemini | `gemini-4-hydrogen` (`HIGH`) | Qualitative stock research & investor profiling (has deterministic rule fallback) |
| **Market Data**| Market Ingestion | Yahoo Finance (`yfinance`) | Free public API | Historical OHLCV prices & ratios (no key) |

---

## System Requirements

| Tool | Minimum Version | Required For | Verification Command |
|---|---|---|---|
| **Python** | `3.12+` (`3.14.7` verified) | Backend API, optimizer, agents (`backend/requirements-lock.txt`) | `python3 --version` |
| **Node.js** | `18+` | Next.js frontend web app | `node --version` |
| **npm** | `9+` (11.6+ tested) | Frontend package management | `npm --version` |
| **PostgreSQL**| `16+` | Operational relational store | `psql --version` |
| **Git** | `2.30+` | Cloning and version control | `git --version` |

> [!NOTE]
> Lucid does **NOT** require Redis, Celery, Docker, Neo4j, or FAISS. All services run directly via Python, Node.js, and PostgreSQL.

---

## One-Command Automated Setup

The fastest way to get Lucid running. Choose the command matching your situation:

### Option 1: Fresh Computer Setup (Zero Prerequisites — No Git Needed!)
Run this single command in your terminal. It automatically downloads the repository (even without Git), installs any missing prerequisites (Git, Python 3.12+, Node.js 18+, PostgreSQL 16, VS Code), provisions the database, and launches Lucid + the External Broker Host in your browser.

**Windows 10 / 11 (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/imankur0011/Lucid/main/bootstrap_lucid.ps1 | Out-String | iex
```
*(If PowerShell execution policy is restricted, run: `powershell -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/imankur0011/Lucid/main/bootstrap_lucid.ps1 | Out-String | iex"`)*

**macOS & Linux (Terminal):**
```bash
curl -fsSL https://raw.githubusercontent.com/imankur0011/Lucid/main/bootstrap_lucid.sh | bash
```

> [!NOTE]
> By default, `bootstrap_lucid.*` pulls from the `main` branch. To bootstrap a pre-merge branch (for example `audit/e2e-production-readiness`), set `LUCID_BRANCH=audit/e2e-production-readiness` (macOS/Linux) or `$env:LUCID_BRANCH = "audit/e2e-production-readiness"` (PowerShell) and fetch the script from that branch URL.

---

### Safe Uninstall & Clean-Slate Reset (One Command)
The uninstall utility stops running Lucid processes safely and removes recreatable build/venv caches (`.venv`, `node_modules`, `.next`) while **preserving your `portfolio_dev` PostgreSQL database, `.env`, backups, and logs by default**. Pass `--purge-data` (macOS/Linux) or `-PurgeData` (Windows) and confirm `DELETE LUCID DATA` if you intentionally want a full destructive reset (a pre-drop backup is saved to `$HOME/lucid_pre_uninstall_backup_*.sql[.gz]`):

#### 🪟 Windows 10 / 11 (PowerShell)
**Remote One-Liner (Safe uninstall — preserves DB & `.env`):**
```powershell
powershell -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/imankur0011/Lucid/main/uninstall_lucid.ps1 | Out-String | iex"
```
*Or locally from inside the project directory:*
```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall_lucid.ps1             # Safe cleanup (DB preserved)
powershell -ExecutionPolicy Bypass -File .\uninstall_lucid.ps1 -PurgeData  # Interactive DB & .env purge
```

#### 🍎 macOS (Mac) & 🐧 Linux (Terminal)
**Remote One-Liner (Safe uninstall — preserves DB & `.env`):**
```bash
curl -fsSL https://raw.githubusercontent.com/imankur0011/Lucid/main/uninstall_lucid.sh | bash
```
*Or locally from inside the project directory:*
```bash
chmod +x uninstall_lucid.sh && ./uninstall_lucid.sh             # Safe cleanup (DB preserved)
./uninstall_lucid.sh --purge-data                               # Interactive DB & .env purge
```

---

### Option 2: Standard Setup (If Repository Is Already Cloned)
If you have already cloned the repository on your machine:

**Windows 10 / 11 (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File .\start_lucid.ps1
```

**macOS & Linux:**
```bash
chmod +x start_lucid.sh
./start_lucid.sh
```

### What the Automated Script Does (10 Stages)
1. **Detects OS & Architecture**: Identifies Darwin (`arm64`/`x86_64`), Linux, or Windows.
2. **Validates Toolchain & VS Code**: Checks Git, Python 3.12+, Node.js, npm, PostgreSQL; configures VS Code extensions.
3. **Creates Python Virtual Environment**: Sets up `.venv/` and installs locked dependencies from `backend/requirements-lock.txt` (falling back to `backend/requirements.txt` if needed).
4. **Prepares Frontend**: Runs `npm ci` inside `frontend/` for Next.js 16 and React 19 (falls back to `npm install`).
5. **Configures `.env`**: Generates secure random keys for `APP_SECRET_KEY` and `JWT_SECRET_KEY`; prompts for optional Gemini API key (30-second timeout, can skip).
6. **Verifies PostgreSQL**: Tests connection; auto-starts service via Homebrew on macOS or systemd on Linux if stopped.
7. **Provisions Database & Seeds Data**: Runs `scripts/init_database.py`, creates `portfolio_dev`, adds `pgcrypto`/`uuid-ossp`/`btree_gist`, applies Alembic migrations through `d3f7a1b9e2c4` (72 tables, 45 historical fee schedules), and seeds ~2,637 equities.
8. **Resolves Port Conflicts**: Reclaims ports `8000`, `3000`, and `4000` from lingering Lucid processes.
9. **Starts FastAPI Backend**: Launches Uvicorn on port `8000` and polls `http://localhost:8000/api/health`.
10. **Starts Next.js Frontend, External Broker Host & Verification**: Launches Next.js on port `3000`, starts the standalone External Broker Backtest Terminal on `http://127.0.0.1:4000`, executes `scripts/verify_e2e.py` (12 checks), and opens `http://localhost:3000` and VS Code.

> [!TIP]
> **Prefer automated setup?** You can launch everything in one command with `./start_lucid.sh` (macOS/Linux) or `powershell -ExecutionPolicy Bypass -File .\start_lucid.ps1` (Windows).

---

## Option B: Manual Setup from Scratch (For Developers)

If you prefer building and configuring the entire environment manually step by step without the automated launcher scripts:

### Step 1: Install System Prerequisites
Ensure the following tools are installed on your machine:
- **Python 3.12+** (`3.14.7` verified; required by locked `numpy==2.5.4` & `scipy==1.18.1`) ([python.org](https://www.python.org/downloads/)) — Verify: `python3 --version`
- **Node.js 18+ & npm** ([nodejs.org](https://nodejs.org/)) — Verify: `node --version` and `npm --version`
- **PostgreSQL 16+** ([postgresql.org](https://www.postgresql.org/download/)) — Verify: `psql --version`
- **Git** ([git-scm.com](https://git-scm.com/)) — Verify: `git --version`

### Step 2: Clone Repository & Create Virtual Environment
```bash
# 1. Clone repository and enter directory
git clone https://github.com/imankur0011/Lucid.git
cd Lucid

# 2. Create isolated Python virtual environment
python3 -m venv .venv             # On Windows: python -m venv .venv

# 3. Activate the virtual environment
source .venv/bin/activate          # macOS / Linux
# On Windows PowerShell: .\.venv\Scripts\Activate.ps1
# On Windows CMD:        .venv\Scripts\activate.bat

# 4. Install locked backend dependencies (reproducible)
pip install --upgrade pip
pip install -r backend/requirements-lock.txt
```

### Step 3: Configure Environment Variables (`.env`)
```bash
# 1. Copy the configuration template
cp .env.example .env               # On Windows: Copy-Item .env.example .env

# 2. Generate secure 32-character cryptographic keys (run twice)
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Open `.env` in any text editor and update:
- `APP_SECRET_KEY`: Paste first generated 32-char key.
- `JWT_SECRET_KEY`: Paste second generated 32-char key.
- `POSTGRES_USER`: Your local PostgreSQL username (e.g. `postgres` or macOS username).
- `POSTGRES_PASSWORD`: Your local PostgreSQL password (leave empty if none).
- `GEMINI_API_KEY`: *(Optional)* Your free key from [Google AI Studio](https://aistudio.google.com/).

### Step 4: Provision PostgreSQL Database & Seed Equities
Ensure PostgreSQL service is running (`brew services start postgresql@16` on macOS, or Windows Service):
```bash
# Run database initializer (creates portfolio_dev, extensions, 72 tables & seeds universe)
PYTHONPATH=. python scripts/init_database.py
```
*Expected: Creates `portfolio_dev`, enables `pgcrypto`/`uuid-ossp`/`btree_gist`, applies Alembic migrations through `d3f7a1b9e2c4` (71 domain tables + `alembic_version`, 45 seeded historical fee schedules), seeds 5 SEBI questions, and syncs ~2,637 NSE/BSE equities.*

*(Optional manual data syncs after initial setup: `PYTHONPATH=. python scripts/sync_market_prices.py` for EOD OHLCV price refresh and `PYTHONPATH=. python scripts/sync_pit_history.py` for Mode B point-in-time index/fundamental history.)*

### Step 5: Install Frontend Dependencies
```bash
cd frontend
npm ci
cd ..
```

### Step 6: Start Applications (Two Terminals)
- **Terminal 1 — Backend API (FastAPI)**:
  ```bash
  # Inside Lucid root directory with (.venv) active:
  # macOS / Linux:
  python3 -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

  # Windows PowerShell:
  $env:PYTHONUTF8 = "1"
  python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
  ```
  *Verify backend health: `curl http://localhost:8000/api/health` or `curl http://127.0.0.1:8000/api/health` (PowerShell: `Invoke-RestMethod http://127.0.0.1:8000/api/health`), or open [http://localhost:8000/docs](http://localhost:8000/docs)*

- **Terminal 2 — Frontend UI (Next.js)**:
  ```bash
  cd frontend
  npm run dev
  ```
  *Open [http://localhost:3000](http://localhost:3000) in your browser.*

- **Terminal 3 — External Broker Backtest Terminal (Optional Standalone Host)**:
  ```bash
  # macOS / Linux:
  ./start_broker_app.sh
  # Or directly with (.venv) active (cross-platform):
  PYTHONPATH=. uvicorn broker_app.main:app --host 127.0.0.1 --port 4000
  ```
  *Open [http://127.0.0.1:4000](http://127.0.0.1:4000) to import exported Lucid CSVs and run standalone broker backtests.*

### Step 7: Run End-to-End System Verification (Optional)
```bash
# In your root terminal with (.venv) active:
python scripts/verify_e2e.py
```
*Expected: All 12 system verification checks pass (`[SUCCESS] 100% END-TO-END VERIFICATION PASSED: Lucid is fully operational`).*

> 📖 **Comprehensive Manual Guide**: For full database architectural diagrams, SQL commands, table schemas, Alembic rollbacks, VS Code debugging, and test suites, see **[SETUP_AND_INSTALLATION.md](SETUP_AND_INSTALLATION.md)**.

---

## Application URLs & Credentials

Once services are running, access Lucid via:

| Service | URL | Purpose |
|---|---|---|
| **Investor Web UI** | [http://localhost:3000](http://localhost:3000) | Main interface for risk assessment, portfolios, diagnosis, and backtesting |
| **External Broker Terminal** | [http://127.0.0.1:4000](http://127.0.0.1:4000) | Standalone CSV-import broker backtesting host |
| **Backend REST API** | [http://localhost:8000](http://localhost:8000) | Core FastAPI server (112 unique paths / 120 HTTP ops) |
| **API Health Check** | [http://localhost:8000/api/health](http://localhost:8000/api/health) | Real-time JSON status of API and database |
| **Swagger UI Docs** | [http://localhost:8000/docs](http://localhost:8000/docs) | Interactive API exploration and testing |
| **OpenAPI Schema** | [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json) | Complete OpenAPI JSON specification |

**Pre-seeded Developer Account:**
- **Email**: `developer@lucid.local`
- **Password**: `LucidDevPass123!`

---

## Lifecycle Management

Lucid includes root-level lifecycle scripts for controlling services:

| Action | macOS / Linux | Windows PowerShell | Purpose |
|---|---|---|---|
| **Start Application** | `./start_lucid.sh` | `powershell -File .\start_lucid.ps1` | Full automated launch |
| **Check System Status**| `./status_lucid.sh` | `powershell -File .\status_lucid.ps1` | Inspect service health and DB counts |
| **Stream Live Logs** | `./logs_lucid.sh all` | `powershell -File .\logs_lucid.ps1` | Tail backend and frontend logs |
| **Stop Services** | `./stop_lucid.sh` | `powershell -File .\stop_lucid.ps1` | Graceful shutdown (DB preserved) |
| **Safe Uninstall / Purge** | `./uninstall_lucid.sh [--purge-data]` | `powershell -File .\uninstall_lucid.ps1 [-PurgeData]` | Removes venv/node caches cleanly; preserves DB & `.env` unless purge flag confirmed |

---

## Environment Variables Reference

A `.env` file in the root directory manages runtime settings (template in `.env.example`):

| Variable | Required? | Default | Purpose |
|---|---|---|---|
| `POSTGRES_HOST` | **Yes** | `localhost` | PostgreSQL server hostname |
| `POSTGRES_PORT` | **Yes** | `5432` | PostgreSQL listening port (`5432` standard) |
| `POSTGRES_DB` | **Yes** | `portfolio_dev` | Application database name |
| `POSTGRES_USER` | **Yes** | `postgres` | Database username |
| `POSTGRES_PASSWORD` | Optional | `""` / your password | Database password (empty for Homebrew peer auth) |
| `APP_ENV` | **Yes** | `development` | Runtime mode (`development`, `staging`, `production`) |
| `APP_PORT` | **Yes** | `8000` | FastAPI server listening port |
| `APP_SECRET_KEY` | **Yes** | *Auto-generated* | Cryptographic application secret key |
| `JWT_SECRET_KEY` | **Yes** | *Auto-generated* | HMAC-SHA256 key for signing auth tokens (min 32 chars) |
| `CORS_ORIGINS` | **Yes** | `http://localhost:3000` | Whitelisted frontend origin |
| `LLM_PROVIDER` | Optional | `gemini` | AI provider (`gemini`) |
| `LLM_MODEL` | Optional | `gemini-4-hydrogen` | Model identifier (`LLM_THINKING_LEVEL=HIGH`) |
| `GEMINI_API_KEY` | Optional | *Empty* | Google AI Studio key (Lucid falls back to rule-based engine if omitted) |
| `FRED_API_KEY` | Optional | *Empty* | Federal Reserve Economic Data API key (macro cross-ref) |
| `NEWS_API_KEY` | Optional | *Empty* | Reserved/unused by live code (live news uses 5 Indian financial RSS feeds) |

*For complete variable details and setup instructions, see [SETUP_AND_INSTALLATION.md](SETUP_AND_INSTALLATION.md).*

---

## Project Structure

```text
Lucid/
├── backend/                  # FastAPI REST API & Financial Python Engines
│   ├── agent/                # LangGraph Multi-Agent Researcher Nodes & State
│   ├── alembic/              # Database Migrations (script_location = backend/alembic)
│   ├── api/v1/               # 112 Unique REST API Paths / 120 Ops
│   ├── database/             # SQLAlchemy Engine, Session, & Base Models
│   ├── market_data/          # NSE/BSE Universe Sync, Ingestion, PIT & Regime Services
│   ├── models/               # 71 Relational Domain Table Definitions
│   ├── portfolio_engine/     # SciPy SLSQP Solver, Backtester, NLP & Allocator
│   ├── requirements.txt      # Direct Backend Dependencies
│   ├── requirements-lock.txt # Pinned Reproducible Production Lockfile
│   └── tests/                # Pytest Suites (362 tests across isolated PostgreSQL DB)
├── broker_app/               # Standalone External Broker Backtest Terminal (:4000)
├── docs/                     # Codebase Guide, Catalog, Function Index, Diagrams & Screenshots
├── frontend/                 # Next.js 16 Web Application (React 19, TypeScript)
│   ├── e2e/                  # Playwright End-to-End Suites (44 tests)
│   ├── src/app/              # Next.js App Router Pages & Global Styles
│   ├── src/components/       # UI Components (Dashboard, NLP Wizard, Backtesting, Modals)
│   └── src/lib/              # TypeScript API Client, Formatting & Broker Handoff
├── postman/                  # Postman v2.1 API Collection (18 Folders, 141 Requests)
├── presentation/             # LaTeX Beamer Slide Decks (incl. 18-Slide Guide Q&A Deck)
├── scripts/                  # Management & Validation Utilities
│   ├── init_database.py      # Automated Database Provisioning & Seeding
│   ├── validate_code_documentation.py # AST/Syntax Code Doc Coverage Validator (100%)
│   ├── validate_documentation.py      # Architecture & OpenAPI Consistency Validator (8/8)
│   ├── validate_env.py       # Developer Environment Validator (5/5 checks)
│   └── verify_setup.py       # End-to-End System Health Audit
├── alembic.ini               # Alembic Migration Configuration (project root)
├── start_lucid.sh            # Automated Setup & Launcher (macOS/Linux)
├── start_lucid.ps1           # Automated Setup & Launcher (Windows)
├── stop_lucid.sh             # Graceful Service Stop Script (macOS/Linux)
├── stop_lucid.ps1            # Graceful Service Stop Script (Windows)
├── status_lucid.sh           # System Health Inspector (macOS/Linux)
├── status_lucid.ps1          # System Health Inspector (Windows)
├── logs_lucid.sh             # Log Inspection & Streaming Utility (macOS/Linux)
└── logs_lucid.ps1            # Log Inspection & Streaming Utility (Windows)
```

---

## Postman API Testing

Lucid includes an updated Postman v2.1 collection covering all `120` backend OpenAPI operations and `9` External Broker Simulator (`:4000`) endpoints:
- **Collection**: `postman/Portfolio_Creation_Application_API_Collection.postman_collection.json` (`141` requests across `18` folders, all with valid saved example responses; mirrored in `docs/postman/`)
- **Environment**: `postman/Portfolio_Creation_Application.postman_environment.json`
- **Automated Auth**: Login saves the Bearer JWT token into `{{accessToken}}` for subsequent authenticated requests (`{{baseUrl}}/api/v1/...`, `{{brokerBaseUrl}}`).

---

## Codebase Documentation & Guide Materials

- **[Codebase Navigation Guide](docs/CODEBASE_GUIDE.md)** — Repository map, entry points, and end-to-end UI → API → DB feature traces.
- **[Non-Commentable & Asset File Catalog](docs/CODEBASE_FILE_CATALOG.md)** — Documents all JSON files, lockfiles, templates, diagrams, and assets.
- **[Function & File Index](docs/FUNCTION_AND_FILE_INDEX.md)** — Searchable index of `889` Python + `335` TS/JS symbols and callers.
- **[Code Documentation Coverage Report](docs/CODE_DOCUMENTATION_COVERAGE_REPORT.md)** — Verified `100.0%` coverage (`248/248` file headers, `1,761/1,761` functions/classes/methods).
- **[18-Slide Guide Q&A Deck (PDF)](presentation/qa_guide/Lucid_Guide_QA_Presentation.pdf)** — Plain-English answers to all 11 architecture/NLP/agent/DB/filtering questions using exact code names.

---

## Troubleshooting

| Symptom | Cause | Solution |
|---|---|---|
| `ModuleNotFoundError: No module named 'backend'` | `PYTHONPATH` not set | Always run commands from project root: `PYTHONPATH=. python ...` |
| `psycopg2.OperationalError: could not connect` | PostgreSQL is stopped | Run `brew services start postgresql@16` (macOS) or `sudo systemctl start postgresql` (Linux). |
| `Connection refused on port 5432` | Mismatched DB port | Verify PostgreSQL port (`pg_isready -p 5432`). Update `POSTGRES_PORT` in `.env`. |
| `relation "alembic_version" does not exist` | Migrations unapplied | Run `PYTHONPATH=. alembic upgrade head` from project root with venv active. |
| `no such table: securities` | Reference data unseeded | Run `PYTHONPATH=. python scripts/init_database.py` from project root. |
| Port `8000` or `3000` already in use | Lingering process | Run `./stop_lucid.sh` (or `powershell .\stop_lucid.ps1`) to terminate stale instances. |
| Frontend shows "Failed to fetch" | Backend not running | Start backend service on port 8000; verify `http://localhost:8000/api/health`. |
| Gemini API 429 Quota Exceeded | Free-tier limit reached | Lucid automatically switches to its deterministic rule engine. No action needed. |

*For complete troubleshooting details, see [SETUP_AND_INSTALLATION.md](SETUP_AND_INSTALLATION.md#12-troubleshooting).*

---

## Security & Limitations

### Security Architecture
- **Stateless Bearer JWT**: Authenticates requests using HMAC-SHA256 signed tokens (RFC 7518).
- **Argon2id Hashing**: Passwords stored salted and memory-hard hashed via `argon2-cffi` (64 MiB, 3 iterations); never stored plaintext.
- **Fail-Closed Secrets**: Startup rejects default secret keys in staging/production modes.
- **Supply Chain & Static Verification**: Enforces 0 production `npm audit` vulnerabilities, 0 High/Medium Bandit SAST issues, strict 0-error/0-warning ESLint, `pip-audit` auditing against reproducible `backend/requirements-lock.txt` (currently noting 4 upstream-unpatched transitive `orjson==3.13.0` advisories with no PyPI fix yet).
- **Backup & Recovery**: Sanitized PostgreSQL dumps (`./database/backup.sh` and `./database/restore.sh --yes <file.sql.gz>`) exclude ephemeral tokens and verify cleanly under `ON_ERROR_STOP=1`.
- **Local Data Privacy**: Investor data, holdings, and risk profiles reside in your local PostgreSQL database with self-service JSON export and permanent cascade account deletion aligned with DPDP Act, 2023.

### Current Limitations
- **Academic Research Scope**: Prototype for decision support; does not execute live trades with brokers.
- **Single Currency**: Exclusively supports Indian Rupee ($\text{INR } ₹$) denominated equities on the NSE and BSE.
- **External Data Rates**: Yahoo Finance may throttle during peak market hours; Lucid uses caching and deterministic fallbacks to maintain availability.

---

<div align="center">

**Built with ❤️ for Indian Retail Investors**  
*Disciplined Financial Mathematics Meets Agentic AI*

</div>
