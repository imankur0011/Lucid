/**
 * Helpers for exporting a Lucid portfolio basket to the standalone external Broker Backtest Host.
 * Builds normalized payloads, encodes URL-hash handoff links, opens the broker app, and downloads JSON.
 */
import { PortfolioVersion } from "./api";

export interface BrokerBasketPayload {
  source: "lucid";
  title: string;
  portfolio_name: string;
  version_number: number;
  risk_category: string;
  initial_capital: number;
  cash_reserve_pct: number;
  unallocated_cash: number;
  generated_at: string;
  holdings: Array<{
    symbol: string;
    security_name: string;
    sector_name: string;
    exchange: string;
    weight_pct: number;
    shares_quantity: number;
    limit_price: number;
    allocated_amount: number;
  }>;
}

/** Resolves the external broker host base URL from env config or flips localhost/127.0.0.1 for origin isolation. */
export function getBrokerAppBaseUrl(): string {
  if (process.env.NEXT_PUBLIC_BROKER_APP_URL) {
    return process.env.NEXT_PUBLIC_BROKER_APP_URL.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host === "localhost") return "http://127.0.0.1:4000";
    if (host === "127.0.0.1") return "http://localhost:4000";
    return `${window.location.protocol}//${host}:4000`;
  }
  return "http://127.0.0.1:4000";
}

/** Encodes a UTF-8 string into URL-safe Base64 without padding for URL fragment transport. */
function encodeBase64UrlUtf8(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** Converts a Lucid PortfolioVersion into the normalized basket payload consumed by the external broker host. */
export function buildBrokerBasketPayload(portfolio: PortfolioVersion): BrokerBasketPayload {
  const activeHoldings = (portfolio.holdings || []).filter((h) => h.shares_quantity > 0 || h.target_weight_pct > 0);
  const totalCapital = Number(portfolio.investment_amount || 0);
  const investedTotal = activeHoldings.reduce((acc, h) => acc + Number(h.target_amount || 0), 0);
  const unallocatedCash = Math.max(0, Math.round((totalCapital - investedTotal) * 100) / 100);
  const weightSum = activeHoldings.reduce((acc, h) => acc + Number(h.target_weight_pct || 0), 0);
  // Target weights from Lucid's optimizer sum to ~100%; only treat unallocated cash as an explicit
  // reserve % if target weights explicitly leave unallocated room below 99.5%.
  const cashPct = weightSum < 99.5 ? Math.max(0, Math.round((100 - weightSum) * 100) / 100) : 0;

  return {
    source: "lucid",
    title: `${portfolio.portfolio_name || "Lucid Portfolio"} v#${portfolio.version_number} (Broker Backtest)`,
    portfolio_name: portfolio.portfolio_name || "Lucid Portfolio",
    version_number: portfolio.version_number,
    risk_category: portfolio.risk_category,
    initial_capital: totalCapital >= 1000 ? totalCapital : 100000,
    cash_reserve_pct: cashPct,
    unallocated_cash: unallocatedCash,
    generated_at: portfolio.generated_at,
    holdings: activeHoldings.map((h) => ({
      symbol: h.symbol,
      security_name: h.security_name,
      sector_name: h.sector_name,
      exchange: "NSE",
      weight_pct: Number(h.target_weight_pct),
      shares_quantity: Number(h.shares_quantity),
      limit_price: Number(h.latest_price),
      allocated_amount: Number(h.target_amount),
    })),
  };
}

/** Constructs the cross-origin broker host URL embedding the Base64URL-encoded basket in the hash fragment. */
export function buildBrokerHandoffUrl(portfolio: PortfolioVersion, autoRun = true): string {
  const payload = buildBrokerBasketPayload(portfolio);
  const encoded = encodeBase64UrlUtf8(JSON.stringify(payload));
  const autoFlag = autoRun ? "&autorun=1" : "";
  return `${getBrokerAppBaseUrl()}/#lucid_import=${encoded}${autoFlag}`;
}

/** Opens the external broker host in a new browser tab, preloading the given portfolio basket when supplied. */
export function openInExternalBroker(portfolio?: PortfolioVersion | null): string {
  const url = portfolio ? buildBrokerHandoffUrl(portfolio, true) : `${getBrokerAppBaseUrl()}/`;
  if (typeof window !== "undefined") {
    window.open(url, "_blank", "noopener,noreferrer");
  }
  return url;
}

/** Triggers a browser download of the portfolio's normalized broker basket JSON file. */
export function downloadBrokerBasketJson(portfolio: PortfolioVersion): void {
  if (typeof window === "undefined") return;
  const payload = buildBrokerBasketPayload(portfolio);
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `lucid_broker_basket_v${portfolio.version_number}.json`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
