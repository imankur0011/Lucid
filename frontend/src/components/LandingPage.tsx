"use client";

/**
 * Public marketing landing page introducing Lucid's non-custodial whole-share portfolio engine,
 * sample allocation preview, regulatory positioning, and explicit auth/demo entry CTAs.
 */
import React from "react";
import { BRAND } from "../lib/brand";
import {
  IconShield,
  IconLightbulb,
  IconArrowUpRight,
  IconCheck,
  IconTrendingUp,
  IconDownload,
  IconBolt,
  IconChartBar,
} from "./icons";
import { PortfolioVersion } from "../lib/api";

interface LandingPageProps {
  onGetStarted: () => void;
  onDemoLogin: () => void;
  existingPortfolio: PortfolioVersion | null;
  onViewExistingPortfolio: () => void;
  isAuthenticated: boolean;
  isLoading?: boolean;
}

/** Renders the hero overview, realistic sample holding card, benefit pillars, and onboarding CTAs. */
export function LandingPage({
  onGetStarted,
  onDemoLogin,
  existingPortfolio,
  onViewExistingPortfolio,
  isAuthenticated,
  isLoading = false,
}: LandingPageProps) {
  const sampleHoldings = [
    {
      symbol: "RELIANCE",
      name: "Reliance Industries",
      sector: "Energy",
      weight: 18.2,
      shares: 16,
      price: 2840,
      amount: 45440,
      reason: "Cash-flow anchor with digital and retail compounding engines.",
    },
    {
      symbol: "HDFCBANK",
      name: "HDFC Bank",
      sector: "Banking",
      weight: 22.0,
      shares: 32,
      price: 1718,
      amount: 54976,
      reason: "Premier private lender with disciplined underwriting.",
    },
    {
      symbol: "TCS",
      name: "Tata Consultancy Services",
      sector: "IT Services",
      weight: 16.0,
      shares: 11,
      price: 3636,
      amount: 39996,
      reason: "High-ROE exporter with sustained cash generation.",
    },
    {
      symbol: "LT",
      name: "Larsen & Toubro",
      sector: "Infra",
      weight: 15.0,
      shares: 10,
      price: 3750,
      amount: 37500,
      reason: "Domestic infrastructure proxy with multi-year order book.",
    },
    {
      symbol: "SUNPHARMA",
      name: "Sun Pharmaceutical",
      sector: "Healthcare",
      weight: 16.0,
      shares: 24,
      price: 1666,
      amount: 39984,
      reason: "Defensive specialty pharma offsetting equity drawdowns.",
    },
  ];

  const platformMetrics = [
    { value: "2,637", label: "Active NSE / BSE Equities", sub: "Synced hourly & EOD" },
    { value: "13-Node", label: "LangGraph Research Pipeline", sub: "6 LLM + 7 deterministic nodes" },
    { value: "5-Year", label: "Official Nifty TRI Backtests", sub: "NSE/BSE statutory cost model" },
    { value: "100%", label: "Whole-Share Integer Math", sub: "Zero fractional share drift" },
  ];

  return (
    <div className="space-y-14 lg:space-y-20 py-2">
      {/* Active Portfolio Command Banner (authenticated users only) */}
      {isAuthenticated && existingPortfolio && (
        <div className="lucid-navy-hero rounded-2xl p-5 sm:p-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="relative z-10 flex items-center gap-3.5">
            <div className="w-11 h-11 rounded-xl bg-[#285C4D] text-[#D7F5EA] border border-[#5CC4A1]/30 flex items-center justify-center shrink-0">
              <IconCheck className="w-5 h-5" />
            </div>
            <div>
              <p className="text-[11px] font-bold text-[#7FD4B5] uppercase tracking-[0.12em]">
                Active Portfolio Ready
              </p>
              <p className="text-sm sm:text-base font-semibold text-white mt-0.5">
                ₹{Number(existingPortfolio.investment_amount).toLocaleString("en-IN")} allocation ({existingPortfolio.risk_category.replace(/_/g, " ")})
              </p>
            </div>
          </div>
          <div className="relative z-10 flex flex-wrap items-center gap-2.5 w-full sm:w-auto sm:shrink-0">
            <button
              onClick={onViewExistingPortfolio}
              type="button"
              className="flex-1 sm:flex-none h-10 px-4 rounded-xl bg-[#347864] hover:bg-[#285C4D] text-white text-xs font-bold transition-colors btn-fiduciary cursor-pointer inline-flex items-center justify-center gap-1.5 whitespace-nowrap border border-[#5CC4A1]/30"
            >
              <span>View My Portfolio</span>
              <IconArrowUpRight className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={onGetStarted}
              type="button"
              className="flex-1 sm:flex-none h-10 px-4 rounded-xl bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs font-bold transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
            >
              Create New
            </button>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* SECTION 1: ASYMMETRIC EDITORIAL HERO WITH DEEP NAVY COMMAND PREVIEW       */}
      {/* ========================================================================= */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-center pt-2 sm:pt-4">
        {/* Left: Editorial Copy & Action Controls */}
        <div className="lg:col-span-6 space-y-6 text-left">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[var(--bg-surface)] border border-[var(--border-light)] text-xs font-semibold text-[var(--text-secondary)] shadow-2xs">
            <span className="w-2 h-2 rounded-full bg-[var(--brand-primary)]" aria-hidden="true" />
            <span>Engineered for Indian Retail Investors</span>
            <span className="text-[var(--border-strong)]" aria-hidden="true">&bull;</span>
            <span className="text-[var(--brand-primary)] font-bold">NSE &amp; BSE</span>
          </div>

          <h1 className="text-4xl sm:text-5xl xl:text-[3.75rem] font-editorial tracking-[-0.025em] text-[var(--text-primary)] leading-[1.06]">
            Disciplined stock portfolios,{" "}
            <span className="italic font-normal text-[var(--brand-primary)] block sm:inline">
              built with institutional clarity.
            </span>
          </h1>

          <p className="text-base sm:text-lg text-[var(--text-secondary)] leading-relaxed max-w-xl">
            Tell us your goals and comfort with risk in plain English. Lucid combines psychometric suitability profiling, multi-agent equity research, and deterministic SLSQP optimization to deliver whole-share Indian portfolios you can verify rupee for rupee.
          </p>

          {/* Primary & Secondary CTAs (non-redundant, E2E exact labels preserved) */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-1">
            <button
              onClick={onGetStarted}
              type="button"
              className="h-12 px-7 rounded-xl bg-[var(--brand-navy)] hover:bg-[var(--brand-navy-hover)] text-white text-sm font-bold transition-all shadow-sm hover:shadow-md btn-fiduciary cursor-pointer inline-flex items-center justify-center gap-2 whitespace-nowrap"
            >
              <span>{isAuthenticated ? "Build a Portfolio" : "Create Account"}</span>
              <IconArrowUpRight className="w-4 h-4 text-[#7FD4B5]" />
            </button>

            {!isAuthenticated && (
              <button
                onClick={onDemoLogin}
                disabled={isLoading}
                type="button"
                className="h-12 px-6 rounded-xl bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-strong)] text-[var(--text-primary)] text-sm font-bold transition-all btn-fiduciary cursor-pointer inline-flex items-center justify-center gap-2 disabled:opacity-60 whitespace-nowrap"
              >
                {isLoading ? (
                  <>
                    <span className="w-4 h-4 border-2 border-[#142A3B]/30 border-t-[#142A3B] rounded-full animate-spin" />
                    <span>Loading Demo...</span>
                  </>
                ) : (
                  <>
                    <IconBolt className="w-4 h-4 text-[var(--brand-primary)]" />
                    <span>Try as Demo Investor</span>
                  </>
                )}
              </button>
            )}
          </div>

          {/* Sleek Hairline Inline Fiduciary Guarantees (exact E2E labels preserved) */}
          <div className="pt-4 border-t border-[var(--border-light)] grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 max-w-xl">
            <div className="flex items-start gap-2.5">
              <IconShield className="w-4 h-4 text-[var(--brand-primary)] shrink-0 mt-0.5" />
              <div>
                <div className="text-sm font-bold text-[var(--text-primary)]">Non-Custodial</div>
                <div className="text-xs text-[var(--text-muted)]">Your capital stays in your broker</div>
              </div>
            </div>

            <div className="flex items-start gap-2.5">
              <IconCheck className="w-4 h-4 text-[var(--accent-info)] shrink-0 mt-0.5" />
              <div>
                <div className="text-sm font-bold text-[var(--text-primary)]">100% Whole Shares</div>
                <div className="text-xs text-[var(--text-muted)]">Zero fractional share errors</div>
              </div>
            </div>

            <div className="flex items-start gap-2.5">
              <IconLightbulb className="w-4 h-4 text-[var(--accent-amber)] shrink-0 mt-0.5" />
              <div>
                <div className="text-sm font-bold text-[var(--text-primary)]">Transparent Investment Thesis</div>
                <div className="text-xs text-[var(--text-muted)]">Fundamental rationale per holding</div>
              </div>
            </div>

            <div className="flex items-start gap-2.5">
              <IconDownload className="w-4 h-4 text-[var(--accent-teal)] shrink-0 mt-0.5" />
              <div>
                <div className="text-sm font-bold text-[var(--text-primary)]">Zerodha / Groww Export</div>
                <div className="text-xs text-[var(--text-muted)]">1-click order basket export</div>
              </div>
            </div>
          </div>
        </div>

        {/* Right: Striking Deep Navy Architectural Portfolio Preview Console */}
        <div className="lg:col-span-6">
          <div className="lucid-navy-hero rounded-[1.5rem] overflow-hidden">
            {/* Dark Command Top Header */}
            <div className="relative z-10 px-5 sm:px-6 pt-5 sm:pt-6 pb-5 border-b border-white/10">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-[#5CC4A1]/20 text-[#86E0BE] border border-[#5CC4A1]/30 uppercase tracking-wider">
                    REALISTIC ALLOCATION PREVIEW
                  </span>
                  <span className="text-sm font-semibold text-white">Balanced Basket</span>
                </div>
                <span className="text-[11px] font-semibold text-white/70 uppercase tracking-wider">
                  Moderate Risk
                </span>
              </div>

              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-white/65">
                    Target Capital
                  </div>
                  <div className="text-3xl sm:text-4xl font-editorial font-medium text-white tabular-nums mt-0.5">
                    ₹2,50,000
                  </div>
                </div>
                <div className="flex items-center gap-5 sm:gap-6">
                  <div>
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-white/60">Exp. Return</div>
                    <div className="text-lg font-bold text-[#7FD4B5] tabular-nums">14.8%</div>
                  </div>
                  <div>
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-white/60">Volatility</div>
                    <div className="text-lg font-bold text-white tabular-nums">12.4%</div>
                  </div>
                  <div>
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-white/60">Diversity</div>
                    <div className="text-lg font-bold text-white tabular-nums">88<span className="text-xs font-normal text-white/60">/100</span></div>
                  </div>
                </div>
              </div>

              {/* Miniature Visual Allocation Stacked Bar */}
              <div className="mt-4 h-2 w-full rounded-full overflow-hidden flex gap-0.5 bg-white/10" aria-hidden="true">
                <div className="h-full bg-[#5CC4A1]" style={{ width: "22%" }} />
                <div className="h-full bg-[#7FA8D1]" style={{ width: "18.2%" }} />
                <div className="h-full bg-[#E5B869]" style={{ width: "16%" }} />
                <div className="h-full bg-[#56A8A8]" style={{ width: "16%" }} />
                <div className="h-full bg-[#A8B7C7]" style={{ width: "15%" }} />
                <div className="h-full bg-white/30" style={{ width: "12.8%" }} />
              </div>
            </div>

            {/* Crisp Dark Ledger Rows */}
            <div className="relative z-10 divide-y divide-white/8">
              {sampleHoldings.map((h) => (
                <div
                  key={h.symbol}
                  className="px-5 sm:px-6 py-3.5 flex items-center justify-between gap-4 hover:bg-white/[0.04] transition-colors"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-black tracking-wide font-mono text-white">
                        {h.symbol}
                      </span>
                      <span className="text-xs text-white/75 truncate">{h.name}</span>
                      <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-white/10 text-white/80">
                        {h.sector}
                      </span>
                    </div>
                    <p className="text-[11px] text-white/60 mt-0.5 truncate">{h.reason}</p>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-sm font-bold text-white tabular-nums">
                      ₹{h.amount.toLocaleString("en-IN")}
                    </div>
                    <div className="text-[11px] text-[#7FD4B5] font-semibold tabular-nums">
                      {h.shares} sh &bull; {h.weight}%
                    </div>
                  </div>
                </div>
              ))}

              {/* Cash Reserve Footer Band */}
              {(() => {
                const investedAmt = sampleHoldings.reduce((acc, h) => acc + h.amount, 0);
                const cashAmt = Math.max(0, 250000 - investedAmt);
                const cashPct = (cashAmt / 250000) * 100;
                return (
                  <div className="px-5 sm:px-6 py-3.5 bg-[#0D1E2B]/70 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs">
                      <span className="w-5 h-5 rounded bg-[#5CC4A1]/20 text-[#86E0BE] flex items-center justify-center font-bold text-[11px]">
                        ₹
                      </span>
                      <span className="font-semibold text-[#A7E6CE]">
                        Liquid Cash Reserve: ₹{cashAmt.toLocaleString("en-IN")} ({cashPct.toFixed(1)}%)
                      </span>
                    </div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-white/65">
                      NSE/BSE Whole Share Rule
                    </span>
                  </div>
                );
              })()}
            </div>
          </div>
        </div>
      </section>

      {/* ========================================================================= */}
      {/* SECTION 2: ARCHITECTURAL PLATFORM METRICS STRIP                           */}
      {/* ========================================================================= */}
      <section aria-label="Platform capabilities overview" className="lucid-kpi-strip">
        <div className="grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 divide-x divide-[var(--border-light)]">
          {platformMetrics.map((m) => (
            <div key={m.label} className="p-5 sm:p-6 flex flex-col justify-between bg-[var(--bg-surface)]">
              <div className="text-2xl sm:text-3xl font-editorial font-medium text-[var(--text-primary)] tabular-nums">
                {m.value}
              </div>
              <div className="mt-2">
                <div className="text-xs sm:text-sm font-bold text-[var(--text-primary)]">{m.label}</div>
                <div className="text-[11px] sm:text-xs text-[var(--text-muted)] mt-0.5">{m.sub}</div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ========================================================================= */}
      {/* SECTION 3: ASYMMETRIC BENTO-GRID CAPABILITY SHOWCASE                      */}
      {/* ========================================================================= */}
      <section className="space-y-6">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div className="max-w-2xl">
            <span className="text-xs font-bold text-[var(--brand-primary)] uppercase tracking-[0.12em]">
              Portfolio Architecture &amp; Guardrails
            </span>
            <h2 className="text-2xl sm:text-4xl font-editorial text-[var(--text-primary)] mt-1.5">
              Institutional discipline, engineered for everyday investors
            </h2>
          </div>
          <p className="text-sm text-[var(--text-secondary)] max-w-sm">
            Every recommendation passes deterministic risk caps, whole-share budgeting, and real historical stress tests.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-5">
          {/* Hero Wide Bento Tile (Dark Navy) */}
          <article className="md:col-span-7 lucid-navy-hero rounded-[1.25rem] p-6 sm:p-8 flex flex-col justify-between min-h-[260px]">
            <div className="relative z-10 space-y-3">
              <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-white/10 border border-white/15 text-[11px] font-bold text-[#86E0BE] uppercase tracking-wider">
                <IconChartBar className="w-3.5 h-3.5" />
                <span>Deterministic Core Engine</span>
              </div>
              <h3 className="text-2xl sm:text-3xl font-editorial text-white max-w-md leading-snug">
                Mathematically bounded weights via SciPy SLSQP
              </h3>
              <p className="text-sm text-white/75 max-w-lg leading-relaxed">
                AI agents research fundamentals, macro regimes, and governance risks — but final portfolio weights are solved deterministically under strict single-stock and sector caps.
              </p>
            </div>
            <div className="relative z-10 mt-6 grid grid-cols-3 gap-3 pt-5 border-t border-white/12">
              <div>
                <div className="text-xl font-bold text-[#7FD4B5] tabular-nums">&le; 25%</div>
                <div className="text-[11px] text-white/70 mt-0.5">Single Stock Cap</div>
              </div>
              <div>
                <div className="text-xl font-bold text-white tabular-nums">&le; 40%</div>
                <div className="text-[11px] text-white/70 mt-0.5">Sector Ceiling</div>
              </div>
              <div>
                <div className="text-xl font-bold text-white tabular-nums">Integer</div>
                <div className="text-[11px] text-white/70 mt-0.5">NSE/BSE Lot Rule</div>
              </div>
            </div>
          </article>

          {/* Right Vertical Bento Tile */}
          <article className="md:col-span-5 lucid-bento-card p-6 sm:p-7 flex flex-col justify-between">
            <div className="space-y-3">
              <div className="w-10 h-10 rounded-xl bg-[var(--accent-forest-bg)] border border-[var(--accent-forest-border)] text-[var(--accent-forest)] flex items-center justify-center">
                <IconTrendingUp className="w-5 h-5" />
              </div>
              <h3 className="text-xl font-bold text-[var(--text-primary)]">
                5-Year Rolling Backtesting &amp; Nifty TRI
              </h3>
              <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                Benchmark any basket against official Nifty 50 TRI and Nifty 500 TRI with effective-dated STT, NSE/IPFT, BSE group fees, GST, and broker DP charges.
              </p>
            </div>
            <div className="mt-6 flex items-center gap-2 text-xs font-bold text-[var(--accent-forest)]">
              <span className="px-2 py-1 rounded-md bg-[var(--accent-forest-bg)] border border-[var(--accent-forest-border)]">PDF Report</span>
              <span className="px-2 py-1 rounded-md bg-[var(--bg-canvas)] border border-[var(--border-light)] text-[var(--text-primary)]">CSV Ledgers</span>
              <span className="px-2 py-1 rounded-md bg-[var(--bg-canvas)] border border-[var(--border-light)] text-[var(--text-primary)]">Mode B PIT</span>
            </div>
          </article>

          {/* Bottom Row Asymmetric Tiles */}
          <article className="md:col-span-4 lucid-bento-card p-6 space-y-2.5">
            <div className="w-9 h-9 rounded-lg bg-[var(--accent-info-bg)] border border-[var(--accent-info-border)] text-[var(--accent-info)] flex items-center justify-center">
              <IconLightbulb className="w-4 h-4" />
            </div>
            <h3 className="text-base font-bold text-[var(--text-primary)]">Plain-English AI Explanations</h3>
            <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
              Every holding includes a cited multi-agent thesis covering P/E, ROE, Debt/Equity, macro fit, and governance risks.
            </p>
          </article>

          <article className="md:col-span-4 lucid-bento-card p-6 space-y-2.5">
            <div className="w-9 h-9 rounded-lg bg-[var(--accent-amber-bg)] border border-[var(--accent-amber-border)] text-[var(--accent-amber)] flex items-center justify-center">
              <IconShield className="w-4 h-4" />
            </div>
            <h3 className="text-base font-bold text-[var(--text-primary)]">Demat Diagnosis &amp; Rebalancing</h3>
            <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
              Import CDSL/NSDL CAS PDFs or CSVs to detect concentration drift and preview exact whole-share Buy / Sell / Hold actions.
            </p>
          </article>

          <article className="md:col-span-4 lucid-bento-card p-6 space-y-2.5">
            <div className="w-9 h-9 rounded-lg bg-[var(--accent-rose-bg)] border border-[var(--accent-rose-border)] text-[var(--accent-rose)] flex items-center justify-center">
              <IconBolt className="w-4 h-4" />
            </div>
            <h3 className="text-base font-bold text-[var(--text-primary)]">Historical Crisis Replay</h3>
            <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
              Stress-test your basket against 2008 GFC, 2020 COVID shock, 2022 tightening, and sector drawdowns before investing.
            </p>
          </article>
        </div>
      </section>

      {/* ========================================================================= */}
      {/* SECTION 4: REFINED 3-STEP HORIZONTAL WORKFLOW                             */}
      {/* ========================================================================= */}
      <section className="rounded-[1.5rem] bg-[var(--bg-surface)] border border-[var(--border-light)] p-6 sm:p-10 shadow-xs space-y-8">
        <div className="text-center space-y-2 max-w-2xl mx-auto">
          <span className="text-xs font-bold text-[var(--brand-primary)] uppercase tracking-[0.12em]">
            How {BRAND.name} Works
          </span>
          <h2 className="text-2xl sm:text-4xl font-editorial text-[var(--text-primary)]">
            From plain English to an executable basket
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 md:gap-8 relative">
          <div className="hidden md:block absolute top-5 left-[12%] right-[12%] h-px bg-[var(--border-strong)]/60" aria-hidden="true" />
          {[
            {
              step: "01",
              tag: "Profile & Suitability",
              title: "Share Goals & Risk Comfort",
              body: "Share capital, horizon, and comfort with volatility — Lucid extracts only explicit facts and asks clarifying questions before scoring risk.",
              tone: "bg-[var(--brand-navy)] text-white",
            },
            {
              step: "02",
              tag: "Research & Optimize",
              title: "Intelligent Optimization",
              body: "Specialized analysts screen 2,637 equities while our deterministic solver enforces stock caps, sector ceilings, and integer share counts.",
              tone: "bg-[var(--brand-primary)] text-white",
            },
            {
              step: "03",
              tag: "Review & Export",
              title: "Execute with Conviction",
              body: "Inspect cited stock theses, run 5-year Nifty TRI backtests, and export ready-to-import Zerodha or standard CSV order slips.",
              tone: "bg-[var(--accent-info)] text-white",
            },
          ].map((item) => (
            <div key={item.step} className="relative space-y-3 pt-1">
              <div className="flex items-center gap-3">
                <div className={`w-10 h-10 rounded-xl font-bold text-sm flex items-center justify-center shadow-xs relative z-10 ${item.tone}`}>
                  {item.step}
                </div>
                <span className="text-[11px] font-bold text-[var(--text-muted)] uppercase tracking-[0.1em] bg-[var(--bg-surface)] pr-2 relative z-10">
                  {item.tag}
                </span>
              </div>
              <h3 className="text-lg font-bold text-[var(--text-primary)]">{item.title}</h3>
              <p className="text-sm text-[var(--text-secondary)] leading-relaxed">{item.body}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
