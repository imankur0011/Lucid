# Lucid Design System — Engineering Specification

> Companion implementation spec to [DESIGN.md](../../DESIGN.md). Maps every design token directly into [globals.css](../../frontend/src/app/globals.css), [layout.tsx](../../frontend/src/app/layout.tsx), and Lucid's reusable frontend components under `frontend/src/components/`.

## 1. Design Principles
1. **Trust before decoration**: Warm parchment (`#F7F6F1`), deep navy (`#142A3B`), and forest emerald (`#285C4D`) communicate fiduciary restraint over flashy marketing aesthetics.
2. **Every number earns its alignment**: All INR amounts, percentages, weights, ratios, and dates use `tabular-nums` and Indian `en-IN` grouping (`₹3,50,000`).
3. **Status never relies on color alone**: Positive/negative returns, warnings, verified badges, and policy gates always pair color with an explicit sign (`+`/`-`), arrow, icon, or label.
4. **Honest market-data communication**: Delayed/EOD quotes (`executable_quote: false`) are never animated to imply live streaming ticks.
5. **Accessible by default**: WCAG 2.2 AA contrast, semantic landmarks, single `<h1>` per view, linked `<label htmlFor>`, keyboard navigation, skip link, and `prefers-reduced-motion: no-preference` motion gating.

## 2. CSS Custom Properties & Tailwind v4 `@theme`
All tokens live in `frontend/src/app/globals.css` under `:root` and `@theme inline` so both raw CSS rules and Tailwind v4 utilities share one source of truth:

- **Surfaces**: `--bg-canvas` (`#F7F6F1`), `--bg-surface` (`#FFFFFF`), `--bg-surface-subtle` (`#FAF9F5`), `--bg-surface-elevated` (`#EFECE4`), `--bg-subtle` (`#E6E2D8`)
- **Typography**: `--text-primary` (`#142A3B`), `--text-secondary` (`#3F4E5F`), `--text-muted` (`#526277` — lifted from `#66758A` to exceed `4.5:1` on all light surfaces), `--text-inverse` (`#FFFFFF`)
- **Borders**: `--border-light` (`#E3E0D6`), `--border-subtle` (`#EFECE4`), `--border-strong` (`#C7C2B4`), `--border-focus` (`#142A3B`)
- **Brand**: `--brand-navy` (`#142A3B`), `--brand-navy-hover` (`#0E1E2B`), `--brand-primary` (`#285C4D`), `--brand-primary-hover` (`#1E463A`)
- **Semantic Accents**:
  - Positive / Forest: `#1E5645` (bg `#EDF4F1`, border `#C2D6CE`)
  - Analytical / Teal: `#1B6B6E` (bg `#EDF5F5`, border `#C1D9DA`)
  - Info / Steel Blue: `#1E4B7A` (bg `#EEF4FA`, border `#C5D7EA`)
  - Warning / Amber: `#8F570E` (bg `#FDF7EA`, border `#F1DCAD`)
  - Negative / Crimson: `#A91D1D` (bg `#FDF2F2`, border `#F3CACA`)
- **Motion**: `--motion-fast: 160ms`, `--motion-normal: 220ms`, `--motion-page: 260ms`, `--motion-ease: cubic-bezier(0.16, 1, 0.3, 1)`
- **System Integration**: `color-scheme: light`, `@media (forced-colors: active)` fallback outlines for interactive controls and badges, and print rules.

## 3. Typography Stack
Loaded via `next/font/google` in `frontend/src/app/layout.tsx` (zero layout shift, self-hosted by Next.js):
- `--font-geist-sans`: `Geist` (UI, body, labels, controls)
- `--font-newsreader`: `Newsreader` (editorial private-wealth headings, hero, valuation KPIs — replaces unbundled Charter-only fallback on Windows/Linux)
- `--font-geist-mono`: `Geist_Mono` (ISINs, scrip codes, migration/run IDs)

## 4. Standardized Component Classes & Primitives
Implemented in `globals.css` and `frontend/src/components/`:
- `.font-editorial`: `font-family: var(--font-serif); font-weight: 500; letter-spacing: -0.02em;`
- `.font-tabular` / `.tabular-nums`: `font-variant-numeric: tabular-nums; letter-spacing: -0.01em;`
- `.quiet-surface`: white `#FFFFFF` card, `1px solid var(--border-light)`, `rounded-2xl`, subtle whisper shadow
- `.btn-fiduciary`: shared transition + `active:scale-[0.985]` press feedback
- `.card-interactive`: hover border darkening + `-2px` lift (`prefers-reduced-motion: no-preference` only)
- `.view-transition`: gentle `opacity + translateY(4px)` fade on tab/view switches (`prefers-reduced-motion: no-preference` only)
- `.skeleton-shimmer`: warm parchment gradient sweep (`prefers-reduced-motion: no-preference` only)
- `.skip-link`: visually hidden until focused via `Tab`, jumping straight to `<main id="main-content" tabIndex={-1}>`
- `.table-scroll-region`: keyboard-scrollable responsive wrapper (`overflow-x: auto`, sticky `thead`, subtle scrollbar)

## 5. Chart Visualization Standards
- Color-vision-safe series palette: Navy (`#142A3B`), Forest (`#1E5645`), Steel Blue (`#1E4B7A` for `Nifty 50 TRI`), Amber (`#9A6014` for `Nifty 500 TRI`), Teal (`#1B6B6E` for style peer), Muted Plum (`#6B5B7B`), Crimson (`#A91D1D` for drawdowns/losses), Slate (`#526277`).
- Axes always start honestly (never truncated to exaggerate alpha); negative values clearly labeled with `-` and plotted below the zero baseline.
- Delayed/EOD source badge and date range always visible alongside chart legends.

## 6. Responsive Layout Rules
- `360px–639px` (Mobile): Single-column KPIs/cards (or balanced 2-col compact KPIs with padding), compact navbar keeping brand + menu + key actions inside `390px` with zero clipping/overlap, wrapped action buttons (`whitespace-nowrap`), touch targets `>=44px` on coarse pointers where appropriate, floating assistant trigger tucked compactly so it never obscures data cards.
- `640px–1023px` (Tablet): 2-column balanced grids, horizontal table scroll regions, hamburger navigation drawer below `1024px`.
- `1024px–1440px+` (Laptop & Desktop): Full secondary tab bar, 4-column KPI strips, 2–3 column analytics grids, `max-w-[1440px]` centered container.

## 7. Accessibility Checklist (WCAG 2.2 AA)
- Single `<h1>` per active view; no skipped heading levels (`h1 → h2 → h3`).
- Skip link targets `<main id="main-content" tabIndex={-1}>`.
- Every form control linked via `<label htmlFor>` or explicit `aria-label`.
- Interactive brand logo, toggles, and clickable rows use native `<button>` elements.
- Error banners use `role="alert"`; auth/config tab switchers expose `role="tablist"` / `role="tab"` / `aria-selected`.
- Text contrast `>= 4.5:1` (`--text-muted: #526277` across all light surfaces) and large text/UI borders `>= 3:1`.
- Animations gated behind `@media (prefers-reduced-motion: no-preference)`.

## 8. Key Component Audit Reference
See [UI_UX_AUDIT_REPORT.md](UI_UX_AUDIT_REPORT.md) for the complete screen-by-screen baseline audit, Stitch Design integration log, automated Chrome DevTools / Playwright metrics, and before/after visual evidence (`docs/screenshots/ui_before/` vs `docs/screenshots/ui_after/`).
