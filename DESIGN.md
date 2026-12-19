# Lucid Design System (`DESIGN.md`)

> Authoritative visual design tokens and rules for **Lucid — Intelligent Investment Portfolio Platform for Indian Retail Equities**. Consumed by Google Stitch, developers, and reviewers to keep every screen cohesive, accessible, calm, and unmistakably private-wealth fintech.

## 1. Brand Personality & Direction
- **Archetype**: Refined Private-Wealth Indian Equity Advisory (calm, disciplined, transparent, non-custodial).
- **Avoid**: Neon crypto gradients, gaming dashboards, loud saturated purple/electric blue accents, heavy drop shadows, glassmorphism overload, misleading real-time tick animations on delayed/EOD data.
- **Core Signal**: Deep Navy anchors trust and structure; Forest Emerald signals disciplined positive growth and verified compliance; Warm Parchment canvas replaces sterile stark white; Tabular numerals keep every INR figure aligned to the rupee.

## 2. Color Tokens (WCAG 2.2 AA Verified)

### Surfaces & Backgrounds
| Token | Hex | Usage |
|---|---|---|
| `--bg-canvas` | `#F7F6F1` | Global warm parchment page canvas |
| `--bg-surface` | `#FFFFFF` | Primary cards, modals, tables, forms |
| `--bg-surface-subtle` | `#FAF9F5` | Inset data wells, nested rationales, table zebra |
| `--bg-surface-elevated` | `#EFECE4` | Pills, tab rails, secondary header strips |
| `--bg-subtle` | `#E6E2D8` | Dividers, disabled tracks, skeleton endpoints |

### Typography & Neutrals
| Token | Hex | Contrast on `#FFFFFF` / `#F7F6F1` / `#EFECE4` | Usage |
|---|---|---|---|
| `--text-primary` | `#142A3B` | `14.5:1` / `13.4:1` / `12.3:1` | Headings, INR values, primary actions |
| `--text-secondary` | `#3F4E5F` | `8.6:1` / `7.9:1` / `7.3:1` | Body prose, table cells, descriptions |
| `--text-muted` | `#526277` | `6.1:1` / `5.6:1` / `5.2:1` | Labels, captions, metadata, inactive tabs (upgraded from `#66758A`) |
| `--text-inverse` | `#FFFFFF` | `14.5:1` on Navy / `7.9:1` on Forest | Text on dark buttons & badges |

### Brand & Semantic Accents
| Token | Hex | Background / Border | Meaning |
|---|---|---|---|
| `--brand-navy` | `#142A3B` | hover `#0E1E2B` | Primary brand mark, primary CTA, active tab indicator |
| `--brand-primary` | `#285C4D` | hover `#1E463A` | Forest emerald: positive actions, active portfolio, verified checks |
| `--accent-forest` | `#1E5645` | bg `#EDF4F1` / border `#C2D6CE` | Positive return, verified, SEBI policy pass (paired with icon/text) |
| `--accent-teal` | `#1B6B6E` | bg `#EDF5F5` / border `#C1D9DA` | Secondary analytical series, benchmark comparison (`Nifty 50 TRI` / info) |
| `--accent-amber` | `#8F570E` | bg `#FDF7EA` / border `#F1DCAD` | Warnings, concentration near cap, delayed quotes, pending validation |
| `--accent-rose` | `#A91D1D` | bg `#FDF2F2` / border `#F3CACA` | Negative return, drawdown, destructive actions, validation errors |
| `--accent-info` | `#1E4B7A` | bg `#EEF4FA` / border `#C5D7EA` | Neutral informational badges (replaces bright `#1D4ED8` / `#7E22CE`) |

### Borders & Focus
| Token | Hex | Usage |
|---|---|---|
| `--border-light` | `#E3E0D6` | Default 1px card & container hairline |
| `--border-strong` | `#C7C2B4` | Input borders (`>=3:1` interactive contrast hint) & active hover |
| `--border-focus` | `#142A3B` | `2px solid` `:focus-visible` outline with `2px` offset |

### Financial Chart Series Palette (Color-Vision Safe)
1. `#142A3B` — Lucid Portfolio / Deep Navy (Primary series)
2. `#1E5645` — Forest Emerald (Secondary positive series)
3. `#1E4B7A` — Steel Blue (`Nifty 50 TRI` benchmark)
4. `#9A6014` — Burnished Amber (`Nifty 500 TRI` / Cap reference)
5. `#1B6B6E` — Slate Teal (Style peer benchmark / Sector)
6. `#6B5B7B` — Muted Plum (Diversification sector slice only)
7. `#A91D1D` — Muted Crimson (Drawdown / Negative bar only)
8. `#526277` — Warm Slate (Neutral / Cash reserve)

## 3. Typography
- **Editorial Display (`--font-serif`)**: `Newsreader` (loaded via `next/font/google`), fallback `"Charter", "Iowan Old Style", Georgia, serif` — weight `500` (`400` italic for emphasis), tight tracking `-0.02em`. Used for hero headline, dashboard page title, modal headings, and portfolio valuation highlights.
- **UI & Data Sans (`--font-sans`)**: `Geist` (`next/font/google`), fallback system sans. Used for navigation, labels, controls, body text, and table rows.
- **Technical Mono (`--font-mono`)**: `Geist Mono` (`next/font/google`). Used for ISINs, scrip codes, migration/version IDs.
- **Financial Figures**: Always `font-variant-numeric: tabular-nums;`, Indian numbering system (`₹3,50,000`), signed delta with explicit `+`/`-` and arrow/label (never color alone).

| Role | Size / Line-Height | Weight | Class Pattern |
|---|---|---|---|
| Hero Display (`h1`) | `clamp(2.25rem, 4vw, 3.5rem)` / `1.08` | `500` | `font-editorial tracking-tight` |
| Page Title (`h1`) | `1.75rem–2rem` / `1.2` | `500` | `font-editorial text-[#142A3B]` |
| Section Heading (`h2`) | `1.25rem–1.5rem` / `1.3` | `600` | `text-[#142A3B] tracking-tight` |
| Card Title (`h3`) | `1rem` / `1.4` | `700` | `text-[#142A3B]` |
| KPI Value | `1.75rem–2rem` / `1.15` | `600` | `font-editorial tabular-nums` |
| Body Copy | `0.875rem–0.9375rem` / `1.6` | `400` | `text-[#3F4E5F]` |
| Micro Label / Eyebrow | `0.6875rem–0.75rem` / `1.3` | `700` | `uppercase tracking-[0.08em] text-[#526277]` |

## 4. Layout, Spacing & Elevation
- **Content Max Width**: `1440px` (`max-w-[1440px] 2xl:max-w-[1536px] mx-auto px-4 sm:px-6 lg:px-10`).
- **Spacing Rhythm**: 4px base grid; `gap-4` / `gap-6` between cards; `p-5 sm:p-6 lg:p-7` card padding; `space-y-6` within workspaces; `space-y-16 lg:space-y-24` on Landing.
- **Border Radius**: `1rem` (`rounded-2xl`) cards/modals, `0.75rem` (`rounded-xl`) buttons/inputs/inset panels, `9999px` (`rounded-full`) status pills only.
- **Elevation**: Hairline `1px solid var(--border-light)` plus whisper shadow `0 1px 2px rgba(20,42,59,0.04)`; hover elevation `0 6px 18px -4px rgba(20,42,59,0.08)`.
- **Responsive Breakpoints**: Mobile `360–639px` (single column, collapsible menu, compact icon actions, `min-h-[44px]` touch targets), Tablet `640–1023px` (2-col grids, horizontal scroll regions for dense tables), Laptop `1024–1279px` (inline tabs, 2–4 col KPIs), Desktop `1280–1440px+`.

## 5. Components & Interaction Rules
- **Buttons**: Always `whitespace-nowrap`, consistent height (`h-10` standard, `h-11` hero CTA, `h-8` compact table action), active press `scale(0.985)`, disabled clearly muted with `cursor-not-allowed`.
- **Forms**: Explicit `<label htmlFor>` linked to every `<input>`/`<select>`/`<textarea>`, `aria-describedby` for inline errors/hints, aligned horizontal baselines in multi-column grids (`items-end`).
- **Tabs**: `role="tablist"` / `role="tab"` / `aria-selected`, clear underline indicator on `#142A3B`.
- **Dialogs & Popovers**: Escape-key dismissal, backdrop click dismissal, focus return, scrollable body, sticky header & footer.
- **Tables**: `overflow-x-auto` wrapper with `tabindex="0"` + `role="region"` + accessible name, sticky header row, `tabular-nums` right-aligned numeric columns, `whitespace-nowrap` action columns.
- **Motion**: Compositor-only (`opacity`, `transform`) at `160ms` (fast), `220ms` (normal), `260ms` (view entrance), easing `cubic-bezier(0.16, 1, 0.3, 1)`. Opt in to spatial/shimmer animations inside `@media (prefers-reduced-motion: no-preference)`. Never animate delayed/EOD financial numbers to imply live market ticks.
- **Accessibility**: WCAG 2.2 AA contrast (`>=4.5:1` text, `>=3:1` UI borders/large text), skip-to-main link, single `<h1>` per active view, zero skipped heading levels, semantic `<button>` (never clickable `<div>`), icon+text status indicators (never color alone), `@media (forced-colors: active)` focus/border support.
