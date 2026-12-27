/**
 * Application footer presenting Lucid branding, non-custodial SEBI/DPDP risk disclosures,
 * and verified external regulatory redressal links.
 */
import React from "react";
import { BRAND } from "../lib/brand";
import { REGULATORY_LINKS } from "../lib/linkUtils";
import { IconArrowUpRight, IconShield } from "./icons";

/** Renders the global footer with statutory market-risk notices and regulatory link bar. */
export function Footer() {
  return (
    <footer className="mt-14 pt-8 pb-10 border-t border-[var(--border-light)] text-center text-xs text-[var(--text-muted)] space-y-5 w-full">
      <div className="flex items-center justify-center gap-2.5">
        <span className="w-7 h-7 rounded-lg bg-[var(--brand-navy)] text-white flex items-center justify-center font-bold text-sm select-none shadow-2xs">
          {BRAND.symbol}
        </span>
        <p className="font-bold text-[var(--text-primary)] text-base tracking-tight">
          {BRAND.name} &bull; Intelligent Portfolio Creation &amp; Rebalancing
        </p>
      </div>

      <p className="max-w-4xl mx-auto text-xs sm:text-sm text-[var(--text-secondary)] leading-relaxed px-4">
        Investments in the securities market are subject to market risks. Read all related documents carefully before investing. Lucid is a non-custodial, pre-commercial decision-support platform designed around SEBI (Investment Advisers) Regulations, 2013 and DPDP Act, 2023 fiduciary standards; formal SEBI RIA registration applies prior to commercial advisory operations. Lucid does not hold user funds, execute brokerage trades directly, or guarantee returns. Development/pilot market quotes via public feeds (Yahoo Finance and public exchange filings) may be delayed (~15 minutes or end-of-day) and are not licensed for high-frequency tick execution. AI explanations run under deterministic quantitative validation for self-directed planning only.
      </p>

      {/* Verified Regulatory & Redressal Links Bar */}
      <div className="max-w-4xl mx-auto px-4 pt-1">
        <div className="px-4 py-3 bg-[var(--bg-surface)]/80 border border-[var(--border-light)] rounded-xl flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-xs">
          <span className="font-semibold text-[var(--text-primary)] flex items-center gap-1.5 shrink-0">
            <IconShield className="w-3.5 h-3.5 text-[var(--brand-primary)]" />
            <span>SEBI &amp; Market Disclosures:</span>
          </span>
          {REGULATORY_LINKS.map((item) => (
            <a
              key={item.id}
              href={item.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-[var(--brand-primary)] hover:text-[var(--brand-primary-hover)] font-semibold inline-flex items-center gap-1 min-h-[28px] transition-colors hover:underline"
              title={`${item.title} — ${item.description}`}
            >
              <span>{item.shortLabel}</span>
              <IconArrowUpRight className="w-3 h-3 opacity-80" />
            </a>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-3 text-xs text-[var(--text-muted)] font-medium pt-1">
        <span>Non-Custodial Wealth Analytics</span>
        <span aria-hidden="true">&bull;</span>
        <span>Whole-Share Allocation Engine</span>
        <span aria-hidden="true">&bull;</span>
        <span>Audited Exchange Filings Grounding</span>
      </div>
    </footer>
  );
}
