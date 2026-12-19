# Lucid UI/UX Audit & Transformation Report

> Updated **December 20, 2026** following the **Phase 1** token/accessibility/responsive overhaul and **Phase 2** architectural Deep-Navy layout redesign powered by Google Antigravity's official **Stitch Design**, **Chrome DevTools**, and **Modern Web Guidance** plugins. Design tokens are specified in [DESIGN.md](../../DESIGN.md) and [LUCID_DESIGN_SYSTEM.md](LUCID_DESIGN_SYSTEM.md).

## 1. Antigravity Marketplace Plugin Audit & Actual Usage

| Plugin | Publisher | Installed | Role in This Transformation |
|---|---|---|---|
| **Stitch Design** (`antigravity-plugins-official/plugin/stitch`) | Official Google | Yes (API key connected) | Created Stitch project `projects/6400083200817343712` (*"Lucid Wealth Platform — Design System & UI Transformation"*), saved [DESIGN.md](../../DESIGN.md) (`node_3815943397814394991`), and generated 3 elevated `1440×900` desktop screens: `Landing Page` (`node_5785196933424216255`), `Split-Screen Authentication` (`node_5506764255584377973`), and `Portfolio Command Center` (`node_2138358516491694809`). |
| **Chrome DevTools** (`antigravity-plugins-official/plugin/chrome-devtools-plugin`) | Official Google | Yes | Reviewed `chrome-devtools`, `a11y-debugging`, and `debug-optimize-lcp` skills; paired with Chromium Playwright scripts to verify live computed styles, contrast ratios, heading trees, orphaned form controls, overflow across 6 viewports, dropdown z-layering, console errors, and web-font loading. |
| **Modern Web Guidance** (`antigravity-plugins-official/plugin/modern-web-guidance-plugin`) | Official Google | Yes | Retrieved and applied `accessibility`, `color`, `motion`, `responsive-table`, `css-layout`, and `card` guides (opt-in `@media (prefers-reduced-motion: no-preference)`, `color-scheme: light`, `@media (forced-colors: active)`, skip link, `role="tablist"`/`tab`, explicit `<label htmlFor>`, semantic `<button>`, layered CSS utilities). |
| **Figma** (`antigravity-plugins-partners/plugin/figma`) | Partner | Not installed | Skipped (no external Figma file maintained for Lucid). |
| **Subframe** (`antigravity-plugins-partners/plugin/subframe`) | Partner | Not installed | Skipped to avoid overlapping Stitch Design. |

**New runtime npm dependencies added:** **None.** `frontend/package.json` remains strictly `next@16.4.6`, `react@19.3.0`, and `react-dom@19.3.0`.

## 2. Phase 2 — Architectural Layout Redesign (Eliminating Generic Boxed UI)

| Surface | Architectural Upgrade |
|---|---|
| **Design Primitives (`globals.css`)** | Added `@layer components` `.lucid-navy-hero` (`#142A3B` deep navy gradient + explicit `background-color: #142A3B` fallback + 36px geometric hairline grid + ambient emerald/steel radial glows), `.lucid-bento-card` (`container-type: inline-size`), and `.lucid-kpi-strip`. Layering ensures Tailwind utilities like `absolute inset-0` override cleanly. |
| **Landing Page (`LandingPage.tsx`)** | Asymmetric hero featuring a **Deep Navy command preview console** (`₹2,50,000`, miniature stacked allocation bar, dark ledger rows, mint `#7FD4B5` highlights), dark active-portfolio banner, **4-column platform metrics strip** (`2,637` / `13-Node` / `5-Year` / `100%`), **asymmetric Bento-Grid capability showcase** (7-col dark navy SLSQP hero tile + 5-col backtesting tile + 3-col bottom row), and a **horizontal 3-step connected timeline**. |
| **Authentication (`AuthView.tsx`)** | Full **12-column split-screen layout**: `lg:col-span-5` Deep Navy editorial manifesto panel with subtle grid texture and 3 fiduciary pillars paired with a crisp white `lg:col-span-7` auth card, `"Continue as Demo"`, centered dual `flex-1` divider, `role="tablist"`/`tab`, `htmlFor`-linked inputs, and `role="alert"`. |
| **Portfolio Dashboard (`HoldingsView.tsx`)** | **Executive Deep Navy Portfolio Command Band** with white `Newsreader` `<h1>` (*"Your Money, in Perspective"*), glass `TARGET CAPITAL` card, styled portfolio/version switchers, mint status pills, and hairline toolbar (`Export Basket`, white `Drift & Rebalance`, `Compare`, `Backtest This Portfolio`, `Broker Host ↗`, `Delete`). Uses an `absolute inset-0` inner background layer inside a `bg-[#142A3B]` outer wrapper so the `Export Basket` dropdown never clips above the unified 4-column hairline KPI strip. |
| **Analytical Tabs** | Matching `.lucid-navy-hero` Deep Navy command bands across `BacktestingWorkspace.tsx`, `BacktestResultsDashboard.tsx` (promoted title to `<h1>` and `"Portfolio growth comparison"` to `<h3>`), `ExplainabilityView.tsx`, `StressScenariosView.tsx`, and `DiagnosisView.tsx`. |

## 3. Phase 1 — Accessibility, Contrast, Typography & Responsive Fixes

| Area / Screen | Baseline Defect | Fix Implemented |
|---|---|---|
| **Global Palette & Typography** | `--text-muted: #66758A` (`4.34:1` on `#F7F6F1`, `3.97:1` on `#EFECE4`); `#94A3B8` micro-labels (`2.56:1`); unbundled `Newsreader`; mixed indigo/purple accents | Upgraded `--text-muted` to `#526277` (`5.2:1–6.1:1`), bundled `Newsreader` via `next/font/google` in `layout.tsx`, harmonized accents to steel blue `#1E4B7A` across 23 components, unified `#E3E0D6` warm borders |
| **Motion & System Accessibility** | Global `0.01ms` reduced-motion override; no skip link; no `forced-colors` rules; `animate-pulse` skeletons | Opt-in `@media (prefers-reduced-motion: no-preference)`, `color-scheme: light`, `.skip-link`, `main#main-content`, `.skeleton-shimmer`, `.chart-bar-grow`, `@media (forced-colors: active)` |
| **Navbar (Mobile & Tablet)** | `390px` overlap & clipped `Exit`; `768px` overflow (`802px`); `<div onClick>` logo | Converted logo to `<button>`, compact `+ New` / icon-only `Profile` on `<640px`, `Log Out` inside mobile drawer, `lg:` gating for descriptor/version pill, `role="tablist"`/`tab` |
| **Backtesting & Config Wizard** | Literal `&nearr;` HTML entity; crooked Card 3 grid baseline; `9` orphaned form controls; `H2 -> H4` skip on results | Replaced with Unicode `↗`, `lg:grid-cols-3 items-end` `h-10` row, linked `htmlFor`/`id` on all 9 inputs, fixed `H1 -> H2 -> H3` hierarchy, darkened amber/neutral contrast (`#8F570E` / `#475569`) |
| **CSS Cascade Defect Caught Visually** | Unlayered `.lucid-navy-hero { position: relative }` overrode Tailwind's `absolute inset-0` on `HoldingsView.tsx`, collapsing the navy band behind white text | Wrapped `.lucid-navy-hero` and `::before` in `@layer components` with explicit `background-color: #142A3B` fallback and added `bg-[#142A3B]` on the outer dropdown-safe wrapper |

## 4. Final Verified Audit Matrix (17/17 Perfect)

Captured against live `http://localhost:3000` (`developer@lucid.local`, real PostgreSQL `portfolio_dev` data, zero mock replacement):

| Screenshot | Viewport | Overflow (B → A) | Low Contrast (B → A) | Orphaned Inputs (B → A) | `h1` Count (B → A) | Skipped Headings (B → A) | Skip Link | `Newsreader` |
|---|---|---|---|---|---|---|---|---|
| `01_landing_desktop.png` | `1440×900` | `false → false` | `1 → 0` | `0 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `02_landing_mobile.png` | `390×844` | `false → false` | `1 → 0` | `0 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `03_auth_register.png` | `1440×900` | `false → false` | `2 → 0` | `4 → 0` | `0 → 1` | `0 → 0` | `true` | `true` |
| `04_auth_login.png` | `1440×900` | `false → false` | `2 → 0` | `2 → 0` | `0 → 1` | `0 → 0` | `true` | `true` |
| `05_dashboard_portfolio.png` | `1440×900` | `false → false` | `2 → 0` | `0 → 0` | `0 → 1` | `1 → 0` | `true` | `true` |
| `06_dashboard_portfolio_mobile.png` | `390×844` | `false → false` | `2 → 0` | `0 → 0` | `0 → 1` | `1 → 0` | `true` | `true` |
| `08_dashboard_why.png` | `1440×900` | `false → false` | `5 → 0` | `0 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `09_dashboard_scenarios.png` | `1440×900` | `false → false` | `4 → 0` | `1 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `10_dashboard_diagnosis.png` | `1440×900` | `false → false` | `2 → 0` | `0 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `11_dashboard_backtesting.png` | `1440×900` | `false → false` | `2 → 0` | `0 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `12_dashboard_backtest_config.png` | `1440×900` | `false → false` | `2 → 0` | `9 → 0` | `0 → 1` | `0 → 0` | `true` | `true` |
| `13_dashboard_backtest_results.png` | `1440×900` | `false → false` | `3 → 0` | `0 → 0` | `1 → 1` | `1 → 0` | `true` | `true` |
| `14_onboarding_nlp.png` | `1440×900` | `false → false` | `3 → 0` | `1 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `15_landing_tablet.png` | `768×1024` | `false → false` | `1 → 0` | `0 → 0` | `1 → 1` | `0 → 0` | `true` | `true` |
| `16_dashboard_mobile_360.png` | `360×800` | `— → false` | `— → 0` | `— → 0` | `— → 1` | `— → 0` | `true` | `true` |
| `17_dashboard_tablet_1024.png` | `1024×768` | `— → false` | `— → 0` | `— → 0` | `— → 1` | `— → 0` | `true` | `true` |
| `18_dashboard_laptop_1280.png` | `1280×800` | `— → false` | `— → 0` | `— → 0` | `— → 1` | `— → 0` | `true` | `true` |

- **Playwright E2E suite:** **44 passed, 0 failed, 0 skipped** (isolated disposable test database, production Next.js build via `npm run start`).
- **TypeScript / ESLint / Production build:** `tsc --noEmit` 0 errors, `eslint` 0 errors/warnings, `next build` succeeded cleanly.
- **Runtime hygiene:** `consoleErrors: 0`, `pageErrors: 0`, `CLS: 0`, `Export Basket` dropdown verified visible and unclipped above the KPI strip.

## 5. Before-and-After Screenshot Directories
- **Baseline**: `docs/screenshots/ui_before/` (15 screenshots)
- **Transformed**: `docs/screenshots/ui_after/` (17 screenshots covering `1440px`, `1280px`, `1024px`, `768px`, `390px`, `360px`)

## 6. Remaining Honest Limitations
- **Automated `lcpMs` timing**: Dev-server Playwright capture reported `lcpMs: 0` because Next.js dev hydration completed before the read-only entry observer fired; use Chrome DevTools `performance_start_trace` on a production build (`npm run start`) if optimizing production load latency further.
- **Standalone External Broker Host (`:4000`)**: Not redesigned in this pass (lives separately under `broker_app/`).
