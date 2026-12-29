/**
 * Client-side experience-tier guidance and plain-English option labels for Lucid's risk questions.
 * Mirrors backend/portfolio_engine/questionnaire_guidance.py so guidance renders even before a backend reload
 * while preserving the exact canonical option IDs and deterministic scoring rules.
 */
import type { RiskQuestionGuidance } from "./api";
import { formatINR } from "./brand";

export type ExperienceTier = "beginner" | "intermediate" | "experienced";

const GUIDANCE_FALLBACK: Record<string, Record<ExperienceTier, RiskQuestionGuidance>> = {
  INVESTMENT_HORIZON: {
    beginner: {
      audience_label: "Beginner (Plain-English Examples)",
      helper_text: "Think about when you will actually need to withdraw this money for a goal like a wedding, home, or fee.",
      example_text: "If you need the money within 1 year, a short-term dip can force you to sell at a loss. Over 5+ years, companies have time to recover.",
      why_we_ask: "Short horizons (<1 year) cap your portfolio at Conservative to protect near-term cash needs.",
    },
    intermediate: {
      audience_label: "Intermediate (Mutual Fund & SIP Context)",
      helper_text: "Matches your holding period to equity market cycles—similar to choosing between short-duration debt funds and flexi-cap SIPs.",
      example_text: "3–5 years spans a typical earnings cycle; 5+ years lets compounding and LTCG tax efficiency work in your favor.",
      why_we_ask: "Horizon is a primary Risk Capacity input (20% weight) with a hard cap below 1 year.",
    },
    experienced: {
      audience_label: "Experienced (Valuation & Drawdown Context)",
      helper_text: "Calibrates acceptable equity drawdown recovery window relative to expected holding duration.",
      example_text: "Horizons <12m introduce high sequence-of-returns risk; 5+ year windows better absorb 15–25% index drawdowns and regime rotations.",
      why_we_ask: "Risk Capacity input (20% weight); horizons <=1y enforce a Conservative ceiling.",
    },
  },
  PRIMARY_OBJECTIVE: {
    beginner: {
      audience_label: "Beginner (Plain-English Examples)",
      helper_text: "Decides whether keeping your money steady matters more than growing it faster over time.",
      example_text: "Think of it like choosing between a calmer savings style (smaller swings) versus a growth style (bigger ups and downs over years).",
      why_we_ask: "Stops Lucid from suggesting risky stocks when your real goal is protecting money.",
    },
    intermediate: {
      audience_label: "Intermediate (Mutual Fund & SIP Context)",
      helper_text: "Aligns direct-equity style with your goal—similar to picking dividend/value vs balanced vs pure-growth mutual fund categories.",
      example_text: "Regular income favors cash-generative dividend payers; balanced growth mixes compounders with defensive sectors.",
      why_we_ask: "Measures Risk Tolerance (25% weight) and guides objective alignment across sectors.",
    },
    experienced: {
      audience_label: "Experienced (Valuation & Drawdown Context)",
      helper_text: "Sets the utility trade-off between expected excess return over India 10Y G-Sec yield (Rf) and portfolio variance.",
      example_text: "Aggressive growth widens the SLSQP target volatility corridor; capital preservation tilts toward lower-beta, low-leverage compounders.",
      why_we_ask: "Primary Risk Tolerance input (25% weight); still bounded by verified Risk Capacity.",
    },
  },
  MARKET_DOWNTURN_REACTION: {
    beginner: {
      audience_label: "Beginner (Plain-English Examples)",
      helper_text: "Stock prices regularly dip before recovering. Be honest about how you would feel seeing temporary losses on your phone.",
      example_text: "If you invest ₹1,00,000 and prices fall 20%, your screen temporarily shows ₹80,000 even if the companies are healthy.",
      why_we_ask: "Selling in panic turns a temporary dip into a real loss; your honest answer keeps ups and downs comfortable.",
    },
    intermediate: {
      audience_label: "Intermediate (Mutual Fund & SIP Context)",
      helper_text: "Gauges behavioral resilience during a broad correction—just like continuing vs pausing SIPs during a Nifty pullback.",
      example_text: "A 20% 3-month drop tests whether you can hold through earnings recovery or prefer lower-volatility stocks.",
      why_we_ask: "Core behavioral Risk Tolerance input (25% weight) used to align drawdown exposure.",
    },
    experienced: {
      audience_label: "Experienced (Valuation & Drawdown Context)",
      helper_text: "Assesses realized peak-to-trough drawdown discipline and willingness to deploy capital on valuation compression.",
      example_text: "A -20% quarterly index drawdown often expands forward earnings yield; answer based on actual past behavior, not theory.",
      why_we_ask: "Behavioral Risk Tolerance input (25% weight); cannot override Risk Capacity caps.",
    },
  },
  INVESTMENT_KNOWLEDGE: {
    beginner: {
      audience_label: "Beginner (Plain-English Examples)",
      helper_text: "Being new to stocks is completely fine—it tells Lucid to explain things simply and add an extra safety cushion.",
      example_text: "If you mostly know FDs, savings accounts, or PPF, Lucid automatically keeps risk capped at Moderate or lower.",
      why_we_ask: "Protects new investors from being placed in aggressive, volatile stock baskets too early.",
    },
    intermediate: {
      audience_label: "Intermediate (Mutual Fund & SIP Context)",
      helper_text: "Distinguishes mutual-fund/SIP familiarity from analyzing individual NSE/BSE company stocks directly.",
      example_text: "If you understand index benchmarks, diversification, and SIPs—but rarely read balance sheets—choose Intermediate.",
      why_we_ask: "Contributes to knowledge assessment (15% weight) without distorting emotional risk tolerance.",
    },
    experienced: {
      audience_label: "Experienced (Valuation & Drawdown Context)",
      helper_text: "Confirms comfort with single-stock idiosyncratic risk, financial ratios (ROE, D/E, P/E), and volatility metrics.",
      example_text: "Choose Experienced only if you actively evaluate direct equities, earnings quality, beta, and sector concentration.",
      why_we_ask: "Knowledge pillar (15% weight); lifts the beginner Moderate ceiling only when capacity allows.",
    },
  },
  EMERGENCY_FUND_BUFFER: {
    beginner: {
      audience_label: "Beginner (Plain-English Examples)",
      helper_text: "Before buying stocks, keep everyday emergency cash safely in a bank account or FD for unexpected bills or job gaps.",
      example_text: "If your monthly rent, food, and bills total ₹30,000, a 6-month reserve is ₹1,80,000 kept outside the stock market.",
      why_we_ask: "Without an emergency cushion, Lucid caps your risk at Conservative so you do not have to sell stocks in an emergency.",
    },
    intermediate: {
      audience_label: "Intermediate (Mutual Fund & SIP Context)",
      helper_text: "Checks liquid safety reserves held outside equities (savings, sweep-in FDs, or liquid/overnight funds).",
      example_text: "At least 6 months of core household expenses kept liquid ensures direct holdings remain untouched during shocks.",
      why_we_ask: "Hard Risk Capacity guardrail (15% weight); zero reserve strictly caps portfolio at Conservative.",
    },
    experienced: {
      audience_label: "Experienced (Valuation & Drawdown Context)",
      helper_text: "Verifies unencumbered liquidity buffer separating essential liabilities from mark-to-market equity capital.",
      example_text: "Full reserve (6+ months in liquid instruments) prevents forced liquidation during correlated equity drawdowns.",
      why_we_ask: "Risk Capacity guardrail (15% weight); missing liquidity reserve enforces Rank <= 2 (Conservative).",
    },
  },
};

// Plain-English wording for complete beginners — same option_id, option_code, and score underneath.
const BEGINNER_OPTION_LABELS: Record<string, string> = {
  OBJ_CAPITAL_PRESERVATION: "Keep my money safe — smaller ups & downs, slower growth",
  OBJ_INCOME: "Earn steady yearly payouts (dividends) with smaller swings",
  OBJ_BALANCED_GROWTH: "Balanced mix — grow money steadily with normal ups & downs",
  OBJ_MAX_APPRECIATION: "Aim for highest long-term growth — okay with big swings",
  REACT_SELL_ALL: "Very stressful — I would want to pull my money out to feel safe",
  REACT_SELL_SOME: "Uncomfortable — I would prefer smaller ups and downs",
  REACT_HOLD: "A bit uneasy, but okay — I could stay patient and wait",
  REACT_BUY_MORE: "Completely calm — temporary drops don't bother me (long-term focus)",
  EMERGENCY_NO: "No emergency savings set aside yet",
  EMERGENCY_PARTIAL: "Some savings (about 2 to 4 months of rent, food & bills)",
  EMERGENCY_FULL: "Yes — 6+ months of expenses kept safe in bank / FD / liquid savings",
};

/** Returns normalized guidance for a question code and tier, adding a live ₹ drop example when capital is known. */
export function getQuestionGuidance(
  questionCode: string,
  tier: ExperienceTier,
  capitalINR?: number,
  backendGuidance?: Record<string, RiskQuestionGuidance> | null
): RiskQuestionGuidance | null {
  const base = backendGuidance?.[tier] || GUIDANCE_FALLBACK[questionCode.toUpperCase()]?.[tier] || null;
  if (!base) return null;

  if (questionCode.toUpperCase() === "MARKET_DOWNTURN_REACTION" && capitalINR && capitalINR >= 10000) {
    const afterDrop = Math.round(capitalINR * 0.8);
    const loss = Math.round(capitalINR - afterDrop);
    return {
      ...base,
      example_text: `With your ${formatINR(capitalINR)}: a 20% drop temporarily shows ${formatINR(afterDrop)} (a ${formatINR(loss)} dip on paper).`,
    };
  }
  return base;
}

/** Returns a peace-of-mind question phrasing for beginners on MARKET_DOWNTURN_REACTION (personalized by capital). */
export function getDisplayQuestionText(
  questionCode: string,
  defaultText: string,
  tier: ExperienceTier,
  capitalINR?: number
): string {
  if (tier === "beginner" && questionCode.toUpperCase() === "MARKET_DOWNTURN_REACTION") {
    const baseAmt = capitalINR && capitalINR >= 10000 ? capitalINR : 100000;
    const afterDrop = Math.round(baseAmt * 0.8);
    return `If your ${formatINR(baseAmt)} temporarily showed ${formatINR(afterDrop)} on your phone while waiting for it to grow back, how would that feel?`;
  }
  return defaultText;
}

/** Returns jargon-free option wording for beginners while leaving intermediate/experienced wording intact. */
export function getDisplayOptionLabel(
  optionCode: string,
  defaultLabel: string,
  tier: ExperienceTier
): string {
  if (tier === "beginner" && BEGINNER_OPTION_LABELS[optionCode]) {
    return BEGINNER_OPTION_LABELS[optionCode];
  }
  return defaultLabel;
}
