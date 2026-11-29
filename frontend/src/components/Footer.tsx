import React from "react";
import { BRAND } from "../lib/brand";
import { REGULATORY_LINKS } from "../lib/linkUtils";
import { IconArrowUpRight, IconShield } from "./icons";

export function Footer() {
  return (
    <footer className="mt-20 pt-8 pb-12 border-t border-[#E5E3DA] text-center text-xs text-[#66758A] space-y-5 w-full">
      <div className="flex items-center justify-center gap-2">
        <span className="w-7 h-7 rounded-lg bg-[#142A3B] text-white flex items-center justify-center font-bold text-sm select-none">
          {BRAND.symbol}
        </span>
        <p className="font-bold text-[#142A3B] text-base">
          {BRAND.name} &bull; Intelligent Portfolio Creation &amp; Rebalancing
        </p>
      </div>

      <p className="max-w-4xl mx-auto text-xs sm:text-sm text-[#4A5568] leading-relaxed px-4">
        Investments in the securities market are subject to market risks. Read all related documents carefully before investing. Lucid is a non-custodial, pre-commercial decision-support platform designed around SEBI (Investment Advisers) Regulations, 2013 and DPDP Act, 2023 fiduciary standards; formal SEBI RIA registration applies prior to commercial advisory operations. Lucid does not hold user funds, execute brokerage trades directly, or guarantee returns. Development/pilot market quotes via public feeds (Yahoo Finance and public exchange filings) may be delayed (~15 minutes or end-of-day) and are not licensed for high-frequency tick execution. AI explanations run under deterministic quantitative validation for self-directed planning only.
      </p>

      {/* Verified Regulatory & Redressal Links Bar */}
      <div className="max-w-4xl mx-auto px-4 pt-2">
        <div className="p-3.5 bg-white/70 border border-[#E5E3DA] rounded-xl flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-xs">
          <span className="font-semibold text-[#142A3B] flex items-center gap-1.5 shrink-0">
            <IconShield className="w-3.5 h-3.5 text-[#285C4D]" />
            <span>SEBI &amp; Market Disclosures:</span>
          </span>
          {REGULATORY_LINKS.map((item) => (
            <a
              key={item.id}
              href={item.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-[#285C4D] hover:text-[#1E463A] font-medium flex items-center gap-1 transition-colors hover:underline"
              title={`${item.title} — ${item.description}`}
            >
              <span>{item.shortLabel}</span>
              <IconArrowUpRight className="w-3 h-3 opacity-70" />
            </a>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-4 text-xs text-[#66758A] pt-1">
        <span>Non-Custodial Wealth Analytics</span>
        <span>&bull;</span>
        <span>Whole-Share Allocation Engine</span>
        <span>&bull;</span>
        <span>Audited Exchange Filings Grounding</span>
      </div>
    </footer>
  );
}
