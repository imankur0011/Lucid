"use client";

/**
 * Comprehensive backtest results dashboard displaying KPIs, charts, risk ratios, transaction costs,
 * rebalancing snapshots, trade ledger filters, and downloadable PDF/CSV exports.
 */
import React, { useState } from "react";
import {
  BacktestEquityPointItem,
  BacktestResultsResponse,
  BacktestStockContributionItem,
  BacktestTradeItem,
  RebalanceSnapshotItem,
  exportBacktestFile,
} from "../lib/api";
import {
  BacktestDrawdownChart,
  BacktestGrowthChart,
  StockContributionBarChart,
} from "./BacktestCharts";
import {
  IconAlertCircle,
  IconDownload,
  IconShield,
  IconTrendingUp,
} from "./icons";

interface BacktestResultsDashboardProps {
  results: BacktestResultsResponse;
  equityPoints: BacktestEquityPointItem[];
  trades: BacktestTradeItem[];
  contributions: BacktestStockContributionItem[];
  sectorContributions: Array<{
    sector_name: string;
    pnl_inr: number;
    contribution_to_return_pct: number;
    ending_weight_pct: number;
    stocks_count: number;
  }>;
  onBackToOverview: () => void;
  onDuplicateConfig: () => void;
  onDuplicateWithRebalance?: (rebalanceFreq: string) => void;
}

interface MetricDefinition {
  meaning: string;
  formula: string;
  comparison: string;
}

const METRIC_DEFINITIONS: Record<string, MetricDefinition> = {
  "Initial Investment": {
    meaning:
      "Starting hypothetical capital deployed at the beginning of the backtest before Day-0 execution.",
    formula:
      "Configured initial capital (₹), floored into whole NSE/BSE shares at Day-0 close with any remainder kept in cash.",
    comparison:
      "Both Nifty 50 TRI and Nifty 500 TRI start from this exact same initial rupee base for an apples-to-apples comparison.",
  },
  "Final Value": {
    meaning:
      "Ending portfolio value at the final trading date, combining market value of all held shares plus residual cash (including dividends minus costs).",
    formula: "Ending Value = Sum(Shares_i × Close_i,end) + Ending Cash Balance",
    comparison:
      "Directly compares the final corpus created by your portfolio against passively holding Nifty 50 TRI or Nifty 500 TRI.",
  },
  "Total Return": {
    meaning:
      "Cumulative net percentage profit or loss over the entire evaluated trading period after brokerage, STT, exchange fees, DP charges, and slippage.",
    formula:
      "Total Return (%) = ((Final Value - Initial Value) / Initial Value) × 100",
    comparison:
      "Higher is better, though it should be read alongside Drawdown and Volatility to ensure gains were not purely high-beta risk.",
  },
  "Excess Return (Lucid - Index)": {
    meaning:
      "How many percentage points your Lucid portfolio outperformed (+) or trailed (-) the benchmark Total Returns Index over the same window.",
    formula:
      "Excess Return (%) = Portfolio Total Return (%) - Benchmark TRI Total Return (%)",
    comparison:
      "Positive values indicate outperformance vs passive index investing on an unadjusted cumulative basis.",
  },
  CAGR: {
    meaning:
      "Compound Annual Growth Rate — the smoothed annual compounded growth rate earned each year over the backtest duration.",
    formula:
      "CAGR (%) = ((Final Value / Initial Value) ^ (365.25 / Calendar Days) - 1) × 100 (suppressed below 60 trading days)",
    comparison:
      "Lets you compare runs of different lengths (e.g., 1Y vs 5Y) and compare annualized compounding against Nifty 50/500 TRI.",
  },
  "Annualized Volatility": {
    meaning:
      "Measures how wildly daily portfolio returns swing up and down around their average over a year.",
    formula:
      "Ann. Volatility (%) = StdDev(Daily Returns, ddof=1) × sqrt(252) × 100",
    comparison:
      "Lower volatility means a smoother ride. Compare against Nifty 50 TRI (~13-15% typically) to gauge bumpiness.",
  },
  "Maximum Drawdown": {
    meaning:
      "Worst peak-to-trough percentage drop suffered from any historical high before recovering — captures maximum investor pain.",
    formula:
      "Max DD (%) = min_t ((Value_t - RunningPeak_t) / RunningPeak_t) × 100",
    comparison:
      "Smaller magnitude (closer to 0%) indicates stronger capital preservation during market crashes than the benchmark.",
  },
  "Sharpe Ratio": {
    meaning:
      "Total return earned per unit of total volatility above India's 7% risk-free G-Sec rate.",
    formula:
      "Sharpe = (CAGR% - Rf%) / Annualized Volatility%  (where Rf = configured risk-free rate, default 7.0% p.a.)",
    comparison:
      "Higher is better (>1.0 is generally strong). Shows whether higher returns justified extra price volatility vs Nifty TRI.",
  },
  "Sortino Ratio": {
    meaning:
      "Like Sharpe Ratio, but penalizes only harmful downside volatility below the risk-free rate instead of upside rallies.",
    formula:
      "Sortino = (CAGR% - Rf%) / Downside Deviation%  (using sqrt(mean(min(0, r_d - rf_d)^2)) × sqrt(252))",
    comparison:
      "Sortino > Sharpe indicates positive skewness (volatility came more from upside breakouts than downside crashes).",
  },
  "Calmar Ratio": {
    meaning:
      "Measures annualized compound growth relative to the worst historical crash (Maximum Drawdown).",
    formula: "Calmar = CAGR% / |Maximum Drawdown%|",
    comparison:
      "Higher is better: shows how much annual return was earned for each 1% of peak-to-trough crash risk endured.",
  },
  "Beta vs Benchmark": {
    meaning:
      "Measures how sensitive daily portfolio moves are relative to daily movements of Nifty 50 TRI and Nifty 500 TRI.",
    formula: "Beta = Cov(r_portfolio, r_benchmark) / Var(r_benchmark)",
    comparison:
      "Beta = 1.0 moves in lockstep with the index; < 1.0 is defensive; > 1.0 amplifies market rallies and sell-offs.",
  },
  "Alpha (Jensen)": {
    meaning:
      "Annualized excess return above what CAPM would predict solely from taking Benchmark Beta exposure.",
    formula: "Alpha (%) = CAGR_p% - [Rf% + Beta × (CAGR_benchmark% - Rf%)]",
    comparison:
      "Positive Alpha indicates skill or factor selection beyond simply riding broad market Beta.",
  },
  "Tracking Error / Info Ratio": {
    meaning:
      "Tracking Error measures how tightly the portfolio hugs the benchmark; Information Ratio measures excess return per unit of active deviation.",
    formula:
      "TE% = StdDev(r_p - r_b) × sqrt(252) × 100;  Info Ratio = (CAGR_p% - CAGR_b%) / TE%",
    comparison:
      "Higher Information Ratio (> 0.5) shows active divergence from Nifty 50 TRI consistently paid off.",
  },
};

/** Converts a metric display label into a lowercase hyphenated slug for DOM ids and test selectors. */
function slugMetricName(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "");
}

/** Formats a nullable numeric amount as rounded Indian Rupees (or em-dash when unavailable). */
function fmtInr(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "—";
  return `₹${Math.round(val).toLocaleString("en-IN")}`;
}

/** Formats a nullable percentage with explicit +/- sign and two decimals (or "Unavailable"). */
function fmtPct(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val))
    return "Unavailable";
  return `${val >= 0 ? "+" : ""}${val.toFixed(2)}%`;
}

/** Renders full empirical backtest outputs, benchmark comparisons, interactive charts, and export actions. */
export function BacktestResultsDashboard({
  results,
  equityPoints,
  trades,
  contributions,
  sectorContributions,
  onBackToOverview,
  onDuplicateConfig,
  onDuplicateWithRebalance,
}: BacktestResultsDashboardProps) {
  const [exportingFmt, setExportingFmt] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [showMethodology, setShowMethodology] = useState(false);
  const [activeMetricHelp, setActiveMetricHelp] = useState<string | null>(null);
  const [showAllMetricHelp, setShowAllMetricHelp] = useState(false);
  const [activeLedgerFilter, setActiveLedgerFilter] = useState<
    "ALL" | "BUY" | "SELL" | "DIVIDEND"
  >("ALL");
  const [showAllTrades, setShowAllTrades] = useState(false);
  const [expandedRebalanceKey, setExpandedRebalanceKey] = useState<
    string | null
  >(null);
  const [selectedTimelineIdx, setSelectedTimelineIdx] = useState<number>(0);
  const [showInitialAllocationRow, setShowInitialAllocationRow] =
    useState<boolean>(false);

  const sm = results.summary_metrics;
  const n50 = results.benchmark_metrics?.nifty50_tri;
  const n500 = results.benchmark_metrics?.nifty500_tri;
  const styleBench = results.benchmark_metrics?.style_benchmark || null;
  const hasN50 = Boolean(n50 && n50.final_value > 0);
  const hasN500 = Boolean(n500 && n500.final_value > 0);
  const hasStyle = Boolean(styleBench && styleBench.final_value > 0);
  const styleLabel =
    styleBench?.label || sm.style_benchmark_label || "Style Benchmark";
  const ts = results.transaction_summary || {};
  const dq = results.data_quality || {};
  const warnings = dq.warnings || [];

  const handleExport = async (
    fmt: "pdf" | "performance_csv" | "trades_csv" | "contributions_csv" | "recommendations_csv",
  ) => {
    setExportingFmt(fmt);
    setExportError(null);
    try {
      await exportBacktestFile(results.backtest_id, fmt);
    } catch (err: unknown) {
      setExportError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExportingFmt(null);
    }
  };

  const monthNames = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];
  const filteredTrades =
    activeLedgerFilter === "ALL"
      ? trades
      : trades.filter((t) => t.action === activeLedgerFilter);

  const positiveContribs = contributions.filter(
    (c) => c.realized_unrealized_pnl >= 0,
  );
  const negativeContribs = contributions.filter(
    (c) => c.realized_unrealized_pnl < 0,
  );

  const allocSnapshots = results.allocation_snapshots;
  const rebalanceEvents: RebalanceSnapshotItem[] =
    allocSnapshots?.rebalance_snapshots || [];
  const initialAlloc = allocSnapshots?.initial_executed;

  // Fallback for legacy persisted runs whose initial_executed lacks share/value totals
  const initDateStr = initialAlloc?.date || results.effective_start_date;
  const day0BuyTrades = trades.filter(
    (t) =>
      t.action === "BUY" && (!initDateStr || t.execution_date === initDateStr),
  );
  const derivedInitShares =
    initialAlloc?.total_bought_shares ??
    day0BuyTrades.reduce((acc, t) => acc + Number(t.quantity || 0), 0);
  const derivedInitBuyInr =
    initialAlloc?.total_buy_value_inr ??
    day0BuyTrades.reduce((acc, t) => acc + Number(t.gross_amount || 0), 0);
  const derivedInitCostInr =
    initialAlloc?.total_cost_inr ??
    day0BuyTrades.reduce((acc, t) => acc + Number(t.total_cost || 0), 0);
  const derivedInitActions =
    initialAlloc?.actions && initialAlloc.actions.length > 0
      ? initialAlloc.actions
      : day0BuyTrades.map((t) => ({
          symbol: t.symbol,
          exchange: t.exchange,
          status: "NEW_ADD" as const,
          before_shares: 0,
          after_shares: Number(t.quantity || 0),
          delta_shares: Number(t.quantity || 0),
          execution_price: Number(t.execution_price || 0),
          buy_value_inr: Number(t.gross_amount || 0),
          sell_value_inr: 0,
          transaction_cost_inr: Number(t.total_cost || 0),
          before_weight_pct: 0,
          after_weight_pct: Number(initialAlloc?.weights?.[t.symbol] ?? 0),
          target_weight_pct: Number(
            allocSnapshots?.recommended?.[t.symbol] ??
              initialAlloc?.weights?.[t.symbol] ??
              0,
          ),
        }));

  const rbSummary = allocSnapshots?.rebalance_summary || {
    rebalance_frequency: results.config.rebalance_frequency,
    total_rebalance_events: rebalanceEvents.length,
    initial_stocks_added:
      initialAlloc?.new_stocks_added_count ??
      (day0BuyTrades.length > 0
        ? day0BuyTrades.length
        : Object.values(initialAlloc?.weights || {}).filter((w) => w > 0)
            .length),
    initial_shares_bought: derivedInitShares,
    initial_buy_value_inr: derivedInitBuyInr,
    total_new_stocks_added: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.new_stocks_added_count || 0),
      0,
    ),
    total_stock_buys: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.stocks_bought_count || 0),
      0,
    ),
    total_stock_sells: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.stocks_sold_count || 0),
      0,
    ),
    total_stock_exits: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.stocks_exited_count || 0),
      0,
    ),
    total_stock_holds: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.stocks_held_count || 0),
      0,
    ),
    total_shares_bought: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.total_bought_shares || 0),
      0,
    ),
    total_shares_sold: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.total_sold_shares || 0),
      0,
    ),
    total_buy_value_inr: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.total_buy_value_inr || 0),
      0,
    ),
    total_sell_value_inr: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.total_sell_value_inr || 0),
      0,
    ),
    total_rebalance_costs_inr: rebalanceEvents.reduce(
      (acc, ev) => acc + (ev.total_cost_inr || 0),
      0,
    ),
  };

  const displayedRebalanceRows: Array<
    RebalanceSnapshotItem & { rowKey: string; isInitial?: boolean }
  > = [
    ...(showInitialAllocationRow && initialAlloc
      ? [
          {
            rowKey: "initial-day-0",
            isInitial: true,
            event_number: 0,
            signal_date: initialAlloc.date,
            execution_date: initialAlloc.date,
            month_label: "Day 0",
            reason: "Initial Portfolio Allocation",
            cash_pct: initialAlloc.cash_pct,
            new_stocks_added_count: rbSummary.initial_stocks_added,
            stocks_bought_count: rbSummary.initial_stocks_added,
            stocks_sold_count: 0,
            stocks_exited_count: 0,
            stocks_held_count: 0,
            total_bought_shares: derivedInitShares,
            total_sold_shares: 0,
            held_unchanged_shares: 0,
            total_buy_value_inr: derivedInitBuyInr,
            total_sell_value_inr: 0,
            total_cost_inr: derivedInitCostInr,
            weights: initialAlloc.weights || {},
            actions: derivedInitActions,
          },
        ]
      : []),
    ...rebalanceEvents.map((ev, idx) => ({
      ...ev,
      rowKey: `${ev.execution_date}-${ev.event_number ?? idx + 1}`,
    })),
  ];

  return (
    <div className="space-y-6" data-testid="backtest-results-dashboard">
      {/* Top Action & Context Header (Deep Navy Executive Band) */}
      <div className="space-y-4">
        <div className="lucid-navy-hero p-6 sm:p-7 rounded-[1.5rem] space-y-4">
          <div className="relative z-10 flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <button
                  type="button"
                  onClick={onBackToOverview}
                  className="font-bold text-[#7FD4B5] hover:underline cursor-pointer"
                >
                  ← All Backtests
                </button>
                <span className="text-white/30" aria-hidden="true">
                  &bull;
                </span>
                <span className="px-2 py-0.5 rounded-md bg-white/10 border border-white/20 font-bold text-white">
                  {results.backtest_mode === "MODE_A_HISTORICAL_BASKET"
                    ? "Mode A: Historical Basket Simulation"
                    : `Mode B: Point-in-Time Strategy (${results.config.pit_universe_code || sm.universe_index_code || "NIFTY_50"})`}
                </span>
                {warnings.length > 0 && (
                  <span className="px-2 py-0.5 rounded-md bg-[#F59E0B]/20 border border-[#F59E0B]/40 font-bold text-[#FDE68A]">
                    {warnings.length} Data-Quality Notice(s)
                  </span>
                )}
              </div>
              <h1 className="text-2xl sm:text-3xl font-editorial font-medium text-white">
                {results.title}
              </h1>
              <p className="text-xs text-white/70">
                Effective Trading Period:{" "}
                <strong className="text-white">
                  {results.effective_start_date} to {results.effective_end_date}
                </strong>{" "}
                ({sm.trading_days} trading days) &bull; Rebalancing:{" "}
                <strong className="text-white">
                  {results.config.rebalance_frequency.replace(/_/g, " ")}
                </strong>
                {results.portfolio_generated_at && (
                  <>
                    {" "}
                    &bull; Portfolio Created:{" "}
                    <strong className="text-white">
                      {new Date(
                        results.portfolio_generated_at,
                      ).toLocaleDateString("en-IN")}
                    </strong>
                  </>
                )}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={onDuplicateConfig}
                className="h-9 px-3.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs font-bold cursor-pointer btn-fiduciary"
              >
                Duplicate &amp; Edit
              </button>
              <button
                type="button"
                disabled={exportingFmt !== null}
                onClick={() => handleExport("pdf")}
                className="h-9 px-3.5 rounded-xl bg-[#347864] hover:bg-[#285C4D] border border-[#5CC4A1]/30 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60 btn-fiduciary"
              >
                <IconDownload className="w-3.5 h-3.5" />
                <span>
                  {exportingFmt === "pdf"
                    ? "Generating PDF..."
                    : "Export PDF Report"}
                </span>
              </button>
              <button
                type="button"
                disabled={exportingFmt !== null}
                onClick={() => handleExport("performance_csv")}
                className="h-9 px-3 rounded-xl bg-white/8 hover:bg-white/15 border border-white/15 text-white text-xs font-bold cursor-pointer"
              >
                Performance CSV
              </button>
              <button
                type="button"
                disabled={exportingFmt !== null}
                onClick={() => handleExport("trades_csv")}
                className="h-9 px-3 rounded-xl bg-white/8 hover:bg-white/15 border border-white/15 text-white text-xs font-bold cursor-pointer"
              >
                Trades CSV
              </button>
              <button
                type="button"
                disabled={exportingFmt !== null}
                onClick={() => handleExport("contributions_csv")}
                className="h-9 px-3 rounded-xl bg-white/8 hover:bg-white/15 border border-white/15 text-white text-xs font-bold cursor-pointer"
              >
                Contributions CSV
              </button>
              <button
                type="button"
                disabled={exportingFmt !== null}
                onClick={() => handleExport("recommendations_csv")}
                className="h-9 px-3 rounded-xl bg-white/8 hover:bg-white/15 border border-white/15 text-white text-xs font-bold cursor-pointer"
              >
                Recommendations CSV
              </button>
            </div>
          </div>

          {exportError && (
            <div className="relative z-10 p-3 rounded-xl bg-[#EF4444]/20 border border-[#EF4444]/40 text-xs text-[#FECACA]">
              {exportError}
            </div>
          )}
        </div>

        {/* Mode-accurate Selection-Bias / Point-in-Time Disclosure Banner */}
        {results.backtest_mode === "MODE_B_POINT_IN_TIME" ? (
          <div className="p-3.5 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-xs text-[#065F46] flex items-start gap-2.5">
            <IconShield className="w-4 h-4 text-[#047857] shrink-0 mt-0.5" />
            <div className="space-y-1">
              <strong className="block">
                Zero-Look-Ahead Point-in-Time Strategy Simulation (Not Real-Money Advice)
              </strong>
              <p className="leading-relaxed">
                {results.disclosures?.[0] ||
                  "Rebalanced historically using only filings, prices, and regime states available on each signal date. Historical news sentiment and Gemini LLM agents are excluded to prevent archive gaps and memorization bias."}
              </p>
            </div>
          </div>
        ) : (
          <div className="p-3.5 rounded-xl bg-[#FDF7EA] border border-[#F1DCAD] text-xs text-[#78350F] flex items-start gap-2.5">
            <IconAlertCircle className="w-4 h-4 text-[#8F570E] shrink-0 mt-0.5" />
            <div className="space-y-1">
              <strong className="block">
                Hypothetical Historical Basket Simulation (Not a Track Record)
              </strong>
              <p className="leading-relaxed">
                {results.disclosures?.[0] ||
                  "Evaluates the selected stock basket retrospectively over historical market data. Selection and look-ahead bias apply; past results do not guarantee future performance."}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Primary Hypothetical Investment Comparison Card (Lucid vs Nifty 50 TRI vs Nifty 500 TRI) */}
      <div className="p-6 sm:p-7 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-6">
        <div>
          <h2 className="text-lg font-bold text-[#142A3B]">
            {fmtInr(results.initial_capital)} hypothetical investment
          </h2>
          <p className="text-xs text-[#526277] mt-0.5">
            Simulated from identical initial capital across{" "}
            {results.effective_start_date} to {results.effective_end_date}
          </p>
        </div>

        <div className={`grid grid-cols-1 ${hasStyle ? "md:grid-cols-2 lg:grid-cols-4" : "md:grid-cols-3"} gap-4 pb-4 border-b border-[#EFECE4]`}>
          <div className="p-4 rounded-xl bg-[#F0FDF4]/60 border border-[#BBF7D0]">
            <div className="text-xs font-bold text-[#166534]">
              Lucid portfolio
            </div>
            <div className="text-2xl font-black text-[#166534] tabular-nums mt-1">
              {fmtInr(sm.final_value)}
            </div>
            <div className="text-xs text-[#4A5568] mt-1">
              Final value &bull;{" "}
              <strong
                className={
                  sm.total_return_pct >= 0 ? "text-[#166534]" : "text-[#B91C1C]"
                }
              >
                {fmtPct(sm.total_return_pct)}
              </strong>{" "}
              ({fmtInr(sm.total_pnl)} P&amp;L)
            </div>
          </div>

          <div className="p-4 rounded-xl bg-[#EEF4FA]/60 border border-[#C5D7EA]">
            <div className="text-xs font-bold text-[#1E4B7A]">Nifty 50 TRI</div>
            <div className="text-2xl font-black text-[#142A3B] tabular-nums mt-1">
              {hasN50 ? fmtInr(n50?.final_value) : "Unavailable"}
            </div>
            <div className="text-xs text-[#4A5568] mt-1">
              {hasN50 ? (
                <>
                  Final value &bull;{" "}
                  <strong>{fmtPct(n50?.total_return_pct)}</strong>{" "}
                  {sm.excess_return_vs_nifty50_tri_pct !== undefined &&
                    sm.excess_return_vs_nifty50_tri_pct !== null && (
                      <span
                        className={`ml-1 font-bold ${
                          sm.excess_return_vs_nifty50_tri_pct >= 0
                            ? "text-[#166534]"
                            : "text-[#B91C1C]"
                        }`}
                      >
                        (Lucid{" "}
                        {sm.excess_return_vs_nifty50_tri_pct >= 0
                          ? "outperformed"
                          : "underperformed"}{" "}
                        by{" "}
                        {Math.abs(sm.excess_return_vs_nifty50_tri_pct).toFixed(
                          2,
                        )}
                        %)
                      </span>
                    )}
                </>
              ) : (
                "Official TRI data unavailable"
              )}
            </div>
          </div>

          {hasStyle && styleBench && (
            <div className="p-4 rounded-xl bg-[#F5F3FF]/70 border border-[#DDD6FE]">
              <div className="text-xs font-bold text-[#6D28D9] truncate" title={styleLabel}>
                {styleLabel}
              </div>
              <div className="text-2xl font-black text-[#142A3B] tabular-nums mt-1">
                {fmtInr(styleBench.final_value)}
              </div>
              <div className="text-xs text-[#4A5568] mt-1">
                Final value &bull;{" "}
                <strong>{fmtPct(styleBench.total_return_pct)}</strong>{" "}
                {styleBench.excess_return_pct !== undefined &&
                  styleBench.excess_return_pct !== null && (
                    <span
                      className={`ml-1 font-bold ${
                        styleBench.excess_return_pct >= 0
                          ? "text-[#166534]"
                          : "text-[#B91C1C]"
                      }`}
                    >
                      (Lucid{" "}
                      {styleBench.excess_return_pct >= 0 ? "+" : "−"}
                      {Math.abs(styleBench.excess_return_pct).toFixed(2)}%)
                    </span>
                  )}
              </div>
            </div>
          )}

          <div className="p-4 rounded-xl bg-[#FFFBEB]/70 border border-[#FDE68A]">
            <div className="text-xs font-bold text-[#B45309]">
              Nifty 500 TRI
            </div>
            <div className="text-2xl font-black text-[#142A3B] tabular-nums mt-1">
              {hasN500 ? fmtInr(n500?.final_value) : "Unavailable"}
            </div>
            <div className="text-xs text-[#4A5568] mt-1">
              {hasN500 ? (
                <>
                  Final value &bull;{" "}
                  <strong>{fmtPct(n500?.total_return_pct)}</strong>{" "}
                  {sm.excess_return_vs_nifty500_tri_pct !== undefined &&
                    sm.excess_return_vs_nifty500_tri_pct !== null && (
                      <span
                        className={`ml-1 font-bold ${
                          sm.excess_return_vs_nifty500_tri_pct >= 0
                            ? "text-[#166534]"
                            : "text-[#B91C1C]"
                        }`}
                      >
                        (Lucid{" "}
                        {sm.excess_return_vs_nifty500_tri_pct >= 0
                          ? "outperformed"
                          : "underperformed"}{" "}
                        by{" "}
                        {Math.abs(sm.excess_return_vs_nifty500_tri_pct).toFixed(
                          2,
                        )}
                        %)
                      </span>
                    )}
                </>
              ) : (
                "Official TRI data unavailable"
              )}
            </div>
          </div>
        </div>

        {/* Interactive Main Growth Comparison Chart */}
        <div>
          <h3 className="text-sm font-bold text-[#142A3B] mb-2">
            Portfolio growth comparison
          </h3>
          <BacktestGrowthChart
            points={equityPoints}
            initialCapital={results.initial_capital}
            hasNifty50={hasN50}
            hasNifty500={hasN500}
            hasStyleBenchmark={hasStyle}
            styleBenchmarkLabel={styleLabel}
          />
        </div>

        {(hasStyle || sm.regime_summary) && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-[#E3E0D6]">
            {hasStyle && styleBench && (
              <div className="p-4 rounded-xl bg-[#F5F3FF]/70 border border-[#DDD6FE] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-[#6D28D9]">
                    Cap/Style Benchmark: {styleLabel}
                  </span>
                  {styleBench.is_price_only && (
                    <span className="px-2 py-0.5 rounded bg-[#FEF3C7] text-[#92400E] text-[10px] font-bold">
                      Price Index (Excl. Dividends)
                    </span>
                  )}
                </div>
                <div className="text-xl font-black text-[#142A3B] tabular-nums">
                  {fmtInr(styleBench.final_value)} &bull;{" "}
                  {fmtPct(styleBench.total_return_pct)}
                </div>
                <div className="text-xs text-[#4A5568]">
                  Excess vs Style Peer:{" "}
                  <strong
                    className={
                      Number(styleBench.excess_return_pct || 0) >= 0
                        ? "text-[#166534]"
                        : "text-[#B91C1C]"
                    }
                  >
                    {fmtPct(styleBench.excess_return_pct)}
                  </strong>{" "}
                  &bull; Beta:{" "}
                  <strong>
                    {styleBench.beta_style != null
                      ? styleBench.beta_style.toFixed(2)
                      : "—"}
                  </strong>{" "}
                  &bull; Alpha:{" "}
                  <strong>{fmtPct(styleBench.alpha_style_pct)}</strong>
                </div>
              </div>
            )}
            {sm.regime_summary && (
              <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#CBD5E1] space-y-1.5">
                <div className="text-xs font-bold text-[#142A3B]">
                  Historical Regime Replay Breakdown (VIX + 50/200-DMA &le; t)
                </div>
                <div className="flex flex-wrap gap-2 text-xs">
                  {Object.entries(sm.regime_summary).map(([k, cnt]) => (
                    <span
                      key={k}
                      className="px-2.5 py-1 rounded-lg bg-white border border-[#E2E8F0] font-bold text-[#334155] tabular-nums"
                    >
                      {k}: {cnt}d
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Section A: Summary Cards */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2 px-1">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#526277]">
            Full Backtest Period Summary ({results.effective_start_date} to{" "}
            {results.effective_end_date})
          </h3>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3">
          {[
            {
              label: "Initial Investment",
              value: fmtInr(sm.initial_value),
              sub: "Hypothetical Start",
            },
            {
              label: "Final Value",
              value: fmtInr(sm.final_value),
              sub: `Cash: ${fmtInr(sm.cash_balance_final)}`,
            },
            {
              label: "Total Profit / Loss",
              value: fmtInr(sm.total_pnl),
              sub: `Gross: ${fmtPct(sm.gross_return_pct)}`,
              tone: sm.total_pnl >= 0 ? "green" : "red",
            },
            {
              label: "Total Return",
              value: fmtPct(sm.total_return_pct),
              sub: `vs N50: ${fmtPct(sm.excess_return_vs_nifty50_tri_pct)}`,
              tone: sm.total_return_pct >= 0 ? "green" : "red",
            },
            {
              label: "CAGR",
              value: fmtPct(sm.cagr_pct),
              sub: `vs N500: ${fmtPct(sm.excess_cagr_vs_nifty500_tri_pct)}`,
            },
            {
              label: "Max Drawdown",
              value: `-${sm.max_drawdown_pct.toFixed(2)}%`,
              sub: sm.max_drawdown_trough_date
                ? `Low ${sm.max_drawdown_trough_date}`
                : "Peak-to-trough",
              tone: "red",
            },
            {
              label: "Ann. Volatility",
              value:
                sm.annualized_volatility_pct !== null
                  ? `${sm.annualized_volatility_pct.toFixed(2)}%`
                  : "Unavailable",
              sub:
                sm.sharpe_ratio !== null
                  ? `Sharpe: ${sm.sharpe_ratio.toFixed(2)}`
                  : "< 60 trading days",
            },
          ].map((card, i) => (
            <div
              key={i}
              className="p-4 rounded-2xl bg-white border border-[#E3E0D6] shadow-xs"
            >
              <div className="text-[11px] font-bold text-[#526277] uppercase">
                {card.label}
              </div>
              <div
                className={`text-lg font-black tabular-nums mt-1 ${
                  card.tone === "green"
                    ? "text-[#166534]"
                    : card.tone === "red"
                      ? "text-[#B91C1C]"
                      : "text-[#142A3B]"
                }`}
              >
                {card.value}
              </div>
              <div className="text-[11px] text-[#526277] mt-0.5 truncate">
                {card.sub}
              </div>
            </div>
          ))}
        </div>
      </div>

      {sm.unavailable_reason && (
        <div className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#CBD5E1] text-xs text-[#334155]">
          <strong>Metric Reliability Notice:</strong> {sm.unavailable_reason}
        </div>
      )}

      {/* Section C: Return & Risk Comparison Matrix */}
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-base font-bold text-[#142A3B] flex items-center gap-2">
            <IconTrendingUp className="w-4 h-4 text-[#285C4D]" />
            <span>Return &amp; Risk Benchmark Comparison</span>
          </h3>
          <div className="flex items-center gap-3">
            <span className="text-xs text-[#526277]">
              Click any <strong>?</strong> button for meaning &amp; formula
            </span>
            <button
              type="button"
              onClick={() => {
                setShowAllMetricHelp(!showAllMetricHelp);
                setActiveMetricHelp(null);
              }}
              className="text-xs font-bold text-[#285C4D] hover:underline cursor-pointer"
            >
              {showAllMetricHelp
                ? "Collapse All Definitions"
                : "Show All Definitions"}
            </button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[11px] font-bold border-b border-[#E3E0D6]">
              <tr>
                <th className="px-4 py-3">Performance / Risk Metric</th>
                <th className="px-4 py-3 text-right">Lucid Portfolio</th>
                <th className="px-4 py-3 text-right">Nifty 50 TRI</th>
                {hasStyle && styleBench && (
                  <th className="px-4 py-3 text-right">{styleLabel}</th>
                )}
                <th className="px-4 py-3 text-right">Nifty 500 TRI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EFECE4]">
              {[
                {
                  name: "Initial Investment",
                  l: fmtInr(sm.initial_value),
                  a: fmtInr(n50?.initial_value),
                  s: fmtInr(styleBench?.initial_value),
                  b: fmtInr(n500?.initial_value),
                },
                {
                  name: "Final Value",
                  l: fmtInr(sm.final_value),
                  a: fmtInr(n50?.final_value),
                  s: fmtInr(styleBench?.final_value),
                  b: fmtInr(n500?.final_value),
                },
                {
                  name: "Total Return",
                  l: fmtPct(sm.total_return_pct),
                  a: fmtPct(n50?.total_return_pct),
                  s: fmtPct(styleBench?.total_return_pct),
                  b: fmtPct(n500?.total_return_pct),
                },
                {
                  name: "Excess Return (Lucid - Index)",
                  l: "—",
                  a: fmtPct(sm.excess_return_vs_nifty50_tri_pct),
                  s: fmtPct(styleBench?.excess_return_pct),
                  b: fmtPct(sm.excess_return_vs_nifty500_tri_pct),
                },
                {
                  name: "CAGR",
                  l: fmtPct(sm.cagr_pct),
                  a: fmtPct(n50?.cagr_pct),
                  s: fmtPct(styleBench?.cagr_pct),
                  b: fmtPct(n500?.cagr_pct),
                },
                {
                  name: "Annualized Volatility",
                  l:
                    sm.annualized_volatility_pct != null
                      ? `${sm.annualized_volatility_pct.toFixed(2)}%`
                      : "Unavailable",
                  a:
                    n50?.annualized_volatility_pct != null
                      ? `${n50.annualized_volatility_pct.toFixed(2)}%`
                      : "Unavailable",
                  s:
                    styleBench?.annualized_volatility_pct != null
                      ? `${styleBench.annualized_volatility_pct.toFixed(2)}%`
                      : "Unavailable",
                  b:
                    n500?.annualized_volatility_pct != null
                      ? `${n500.annualized_volatility_pct.toFixed(2)}%`
                      : "Unavailable",
                },
                {
                  name: "Maximum Drawdown",
                  l: Number.isFinite(sm.max_drawdown_pct) ? `-${sm.max_drawdown_pct.toFixed(2)}%` : "Unavailable",
                  a: n50 && Number.isFinite(n50.max_drawdown_pct) ? `-${n50.max_drawdown_pct.toFixed(2)}%` : "—",
                  s: styleBench && Number.isFinite(styleBench.max_drawdown_pct) ? `-${styleBench.max_drawdown_pct.toFixed(2)}%` : "—",
                  b: n500 && Number.isFinite(n500.max_drawdown_pct) ? `-${n500.max_drawdown_pct.toFixed(2)}%` : "—",
                },
                {
                  name: "Sharpe Ratio",
                  l:
                    sm.sharpe_ratio != null
                      ? sm.sharpe_ratio.toFixed(2)
                      : "Unavailable",
                  a:
                    n50?.sharpe_ratio != null
                      ? n50.sharpe_ratio.toFixed(2)
                      : "Unavailable",
                  s:
                    styleBench?.sharpe_ratio != null
                      ? styleBench.sharpe_ratio.toFixed(2)
                      : "Unavailable",
                  b:
                    n500?.sharpe_ratio != null
                      ? n500.sharpe_ratio.toFixed(2)
                      : "Unavailable",
                },
                {
                  name: "Sortino Ratio",
                  l:
                    sm.sortino_ratio != null
                      ? sm.sortino_ratio.toFixed(2)
                      : "Unavailable",
                  a:
                    n50?.sortino_ratio != null
                      ? n50.sortino_ratio.toFixed(2)
                      : "Unavailable",
                  s:
                    styleBench?.sortino_ratio != null
                      ? styleBench.sortino_ratio.toFixed(2)
                      : "Unavailable",
                  b:
                    n500?.sortino_ratio != null
                      ? n500.sortino_ratio.toFixed(2)
                      : "Unavailable",
                },
                {
                  name: "Calmar Ratio",
                  l:
                    sm.calmar_ratio != null
                      ? sm.calmar_ratio.toFixed(2)
                      : "Unavailable",
                  a:
                    n50?.calmar_ratio != null
                      ? n50.calmar_ratio.toFixed(2)
                      : "Unavailable",
                  s:
                    styleBench?.calmar_ratio != null
                      ? styleBench.calmar_ratio.toFixed(2)
                      : "Unavailable",
                  b:
                    n500?.calmar_ratio != null
                      ? n500.calmar_ratio.toFixed(2)
                      : "Unavailable",
                },
                {
                  name: "Beta vs Benchmark",
                  l:
                    sm.beta_nifty50_tri != null || sm.beta_nifty500_tri != null
                      ? `N50: ${sm.beta_nifty50_tri != null ? sm.beta_nifty50_tri.toFixed(2) : "—"} | N500: ${sm.beta_nifty500_tri != null ? sm.beta_nifty500_tri.toFixed(2) : "—"}`
                      : "Unavailable",
                  a: n50 ? "1.00" : "—",
                  s: styleBench ? "1.00" : "—",
                  b: n500 ? "1.00" : "—",
                },
                {
                  name: "Alpha (Jensen)",
                  l:
                    sm.alpha_nifty50_tri_pct != null ||
                    sm.alpha_nifty500_tri_pct != null
                      ? `N50: ${fmtPct(sm.alpha_nifty50_tri_pct)} | N500: ${fmtPct(sm.alpha_nifty500_tri_pct)}`
                      : "Unavailable",
                  a: n50 ? "0.00%" : "—",
                  s: styleBench ? "0.00%" : "—",
                  b: n500 ? "0.00%" : "—",
                },
                {
                  name: "Tracking Error / Info Ratio",
                  l:
                    sm.tracking_error_nifty50_tri_pct != null ||
                    sm.information_ratio_nifty50_tri != null
                      ? `N50: ${sm.tracking_error_nifty50_tri_pct != null ? `${sm.tracking_error_nifty50_tri_pct.toFixed(2)}%` : "—"} / ${sm.information_ratio_nifty50_tri != null ? sm.information_ratio_nifty50_tri.toFixed(2) : "—"}`
                      : "Unavailable",
                  a: n50 ? "0.00% / N/A" : "—",
                  s: styleBench ? "0.00% / N/A" : "—",
                  b: n500 ? "0.00% / N/A" : "—",
                },
              ].map((row) => {
                const def = METRIC_DEFINITIONS[row.name];
                const slug = slugMetricName(row.name);
                const isOpen =
                  showAllMetricHelp || activeMetricHelp === row.name;
                return (
                  <React.Fragment key={row.name}>
                    <tr className="hover:bg-[#FAF9F5]">
                      <td className="px-4 py-2.5 font-semibold text-[#142A3B]">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              setActiveMetricHelp((prev) =>
                                prev === row.name ? null : row.name,
                              )
                            }
                            className="text-left hover:text-[#285C4D] cursor-pointer"
                            title={def?.meaning || ""}
                          >
                            {row.name}
                          </button>
                          {def && (
                            <button
                              type="button"
                              onClick={() =>
                                setActiveMetricHelp((prev) =>
                                  prev === row.name ? null : row.name,
                                )
                              }
                              aria-label={`Explain ${row.name}`}
                              aria-expanded={isOpen}
                              data-testid={`metric-help-${slug}`}
                              className={`inline-flex items-center justify-center w-4 h-4 rounded-full text-[10px] font-bold transition-colors cursor-pointer ${
                                isOpen
                                  ? "bg-[#142A3B] text-white"
                                  : "bg-[#EFECE4] text-[#4A5568] hover:bg-[#D3E4DE] hover:text-[#142A3B]"
                              }`}
                            >
                              ?
                            </button>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-right font-bold tabular-nums text-[#142A3B]">
                        {row.l}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-[#4A5568]">
                        {row.a}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-[#4A5568]">
                        {row.b}
                      </td>
                    </tr>
                    {isOpen && def && (
                      <tr
                        className="bg-[#FAF9F5]"
                        data-testid={`metric-help-panel-${slug}`}
                      >
                        <td
                          colSpan={4}
                          className="px-4 py-3 text-[11.5px] text-[#334155]"
                        >
                          <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1.5">
                            <div className="flex items-start justify-between gap-2">
                              <div>
                                <span className="font-bold text-[#142A3B]">
                                  What It Means:{" "}
                                </span>
                                <span>{def.meaning}</span>
                              </div>
                              {!showAllMetricHelp && (
                                <button
                                  type="button"
                                  onClick={() => setActiveMetricHelp(null)}
                                  className="text-[10.5px] font-bold text-[#526277] hover:text-[#142A3B] shrink-0 cursor-pointer"
                                >
                                  Close
                                </button>
                              )}
                            </div>
                            <div className="text-[11px] bg-[#FAF9F5] border border-[#EFECE4] rounded-lg px-2.5 py-1.5 font-mono text-[#142A3B]">
                              <strong className="font-sans text-[#285C4D]">
                                Calculation:{" "}
                              </strong>
                              {def.formula}
                            </div>
                            <div className="text-[11px] text-[#4A5568]">
                              <strong className="text-[#142A3B]">
                                How to Compare Benchmarks:{" "}
                              </strong>
                              {def.comparison}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Section D: Drawdown Chart */}
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-[#142A3B]">
              Historical Drawdown Comparison
            </h3>
            <p className="text-xs text-[#526277]">
              Maximum drawdown shows the worst percentage fall from any previous
              high before recovery — helping you gauge emotional downside risk.
            </p>
          </div>
          <div className="text-xs font-semibold text-[#B91C1C]">
            Peak {sm.max_drawdown_peak_date || "—"} &rarr; Trough{" "}
            {sm.max_drawdown_trough_date || "—"} (-
            {sm.max_drawdown_pct.toFixed(2)}%)
          </div>
        </div>
        <BacktestDrawdownChart
          points={equityPoints}
          hasNifty50={hasN50}
          hasNifty500={hasN500}
        />
      </div>

      {/* Section E: Monthly Heatmap & Calendar-Year Returns */}
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-base font-bold text-[#142A3B]">
            Monthly &amp; Annual Performance Breakdown
          </h3>
          <div className="flex flex-wrap gap-3 text-xs">
            {results.returns_breakdown?.best_month && (
              <span className="px-2.5 py-1 rounded-lg bg-[#DCFCE7] text-[#166534] font-bold">
                Best Month: {results.returns_breakdown.best_month.label} (
                {fmtPct(results.returns_breakdown.best_month.return_pct)})
              </span>
            )}
            {results.returns_breakdown?.worst_month && (
              <span className="px-2.5 py-1 rounded-lg bg-[#FEE2E2] text-[#991B1B] font-bold">
                Worst Month: {results.returns_breakdown.worst_month.label} (
                {fmtPct(results.returns_breakdown.worst_month.return_pct)})
              </span>
            )}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-[11px] text-center border-collapse">
            <thead>
              <tr className="bg-[#F7F6F1] text-[#4A5568] font-bold border-b border-[#E3E0D6]">
                <th className="px-2 py-2 text-left">Year</th>
                {monthNames.map((m) => (
                  <th key={m} className="px-1.5 py-2">
                    {m}
                  </th>
                ))}
                <th className="px-2 py-2 text-right">Annual</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EFECE4]">
              {(results.returns_breakdown?.monthly_grid || []).map((yrRow) => (
                <tr key={yrRow.year}>
                  <td className="px-2 py-2 text-left font-bold text-[#142A3B]">
                    {yrRow.year}
                  </td>
                  {monthNames.map((_, idx) => {
                    const mVal = yrRow.months[idx + 1];
                    const hasV = mVal !== undefined && mVal !== null;
                    const bg = !hasV
                      ? "bg-[#F8FAFC] text-[#526277]"
                      : mVal >= 3
                        ? "bg-[#DCFCE7] text-[#166534]"
                        : mVal > 0
                          ? "bg-[#F0FDF4] text-[#15803D]"
                          : mVal <= -3
                            ? "bg-[#FEE2E2] text-[#991B1B]"
                            : "bg-[#FEF2F2] text-[#B91C1C]";
                    return (
                      <td
                        key={idx}
                        className={`px-1 py-1.5 rounded-sm font-semibold tabular-nums ${bg}`}
                      >
                        {hasV
                          ? `${mVal >= 0 ? "+" : ""}${mVal.toFixed(1)}%`
                          : "—"}
                      </td>
                    );
                  })}
                  <td
                    className={`px-2 py-2 text-right font-extrabold tabular-nums ${
                      yrRow.annual_return_pct >= 0
                        ? "text-[#166534]"
                        : "text-[#B91C1C]"
                    }`}
                  >
                    {fmtPct(yrRow.annual_return_pct)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Section F: Stock & Sector Attribution */}
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-[#142A3B]">
              Stock &amp; Sector Return Contribution
            </h3>
            <p className="text-xs text-[#526277]">
              {positiveContribs.length} positive contributor(s) &bull;{" "}
              {negativeContribs.length} negative contributor(s) &bull;
              Reconciliation diff:{" "}
              <strong>{fmtInr(sm.reconciliation_diff_inr)}</strong>
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="p-4 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6]">
            <h4 className="text-xs font-bold uppercase text-[#526277] mb-3">
              Stock P&amp;L Attribution
            </h4>
            <StockContributionBarChart contributions={contributions} />
          </div>
          <div className="p-4 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] space-y-3">
            <h4 className="text-xs font-bold uppercase text-[#526277]">
              Sector Attribution Rollup
            </h4>
            <div className="space-y-2">
              {sectorContributions.map((sec) => (
                <div
                  key={sec.sector_name}
                  className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-white border border-[#E3E0D6]"
                >
                  <div>
                    <span className="font-bold text-[#142A3B]">
                      {sec.sector_name}
                    </span>
                    <span className="ml-2 text-[11px] text-[#526277]">
                      ({sec.stocks_count} stocks &bull; End Wt{" "}
                      {sec.ending_weight_pct.toFixed(1)}%)
                    </span>
                  </div>
                  <div className="tabular-nums font-bold">
                    <span
                      className={
                        sec.pnl_inr >= 0 ? "text-[#166534]" : "text-[#B91C1C]"
                      }
                    >
                      {fmtInr(sec.pnl_inr)} (
                      {fmtPct(sec.contribution_to_return_pct)})
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[11px] font-bold border-b border-[#E3E0D6]">
              <tr>
                <th className="px-3 py-2.5">Symbol</th>
                <th className="px-3 py-2.5">Target / Init / End Wt</th>
                <th className="px-3 py-2.5 text-right">
                  Start &rarr; End Price
                </th>
                <th className="px-3 py-2.5 text-right">Stock Return</th>
                <th className="px-3 py-2.5 text-right">Dividends</th>
                <th className="px-3 py-2.5 text-right">Costs</th>
                <th className="px-3 py-2.5 text-right">Total P&amp;L</th>
                <th className="px-3 py-2.5 text-right">Port. Contrib</th>
                <th className="px-3 py-2.5 text-center">History</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EFECE4]">
              {contributions.map((c) => (
                <tr key={c.symbol} className="hover:bg-[#FAF9F5]">
                  <td className="px-3 py-2.5">
                    <div className="font-bold text-[#142A3B]">{c.symbol}</div>
                    <div className="text-[10px] text-[#526277]">
                      {c.exchange} &bull; {c.sector_name}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 tabular-nums text-[#4A5568]">
                    {c.target_weight_pct.toFixed(1)}% /{" "}
                    {c.actual_initial_weight_pct.toFixed(1)}% /{" "}
                    {c.ending_weight_pct.toFixed(1)}%
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-[#4A5568]">
                    ₹{c.start_price?.toFixed(2) ?? "—"} &rarr; ₹
                    {c.end_price?.toFixed(2) ?? "—"}
                  </td>
                  <td
                    className={`px-3 py-2.5 text-right font-bold tabular-nums ${(c.stock_return_pct ?? 0) >= 0 ? "text-[#166534]" : "text-[#B91C1C]"}`}
                  >
                    {fmtPct(c.stock_return_pct)}
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums">
                    {fmtInr(c.dividend_income)}
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-[#526277]">
                    {fmtInr(c.transaction_costs)}
                  </td>
                  <td
                    className={`px-3 py-2.5 text-right font-bold tabular-nums ${c.realized_unrealized_pnl >= 0 ? "text-[#166534]" : "text-[#B91C1C]"}`}
                  >
                    {fmtInr(c.realized_unrealized_pnl)}
                  </td>
                  <td className="px-3 py-2.5 text-right font-bold tabular-nums">
                    {fmtPct(c.contribution_to_return_pct)}
                  </td>
                  <td className="px-3 py-2.5 text-center">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        c.history_status === "COMPLETE"
                          ? "bg-[#DCFCE7] text-[#166534]"
                          : "bg-[#FEF3C7] text-[#92400E]"
                      }`}
                    >
                      {c.available_observations}/{c.expected_observations}d
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Section F1b: Mode B Historical Replay Timeline & Point-in-Time Recommendations */}
      {results.backtest_mode === "MODE_B_POINT_IN_TIME" && (() => {
        const timelineEvents: Array<{
          label: string;
          signalDate: string;
          execDate: string;
          cashPct: number;
          pitMeta?: RebalanceSnapshotItem["pit_metadata"];
          weights: Record<string, number>;
          newCount: number;
          exitCount: number;
          holdCount: number;
        }> = [];
        if (initialAlloc) {
          timelineEvents.push({
            label: `${initialAlloc.date.slice(0, 7)} · Init`,
            signalDate: initialAlloc.date,
            execDate: initialAlloc.date,
            cashPct: Number(initialAlloc.cash_pct || 0),
            pitMeta: initialAlloc.pit_metadata,
            weights: initialAlloc.weights || {},
            newCount: rbSummary.initial_stocks_added,
            exitCount: 0,
            holdCount: 0,
          });
        }
        for (const ev of rebalanceEvents) {
          timelineEvents.push({
            label: ev.month_label || ev.execution_date.slice(0, 7),
            signalDate: ev.signal_date,
            execDate: ev.execution_date,
            cashPct: Number(ev.cash_pct || 0),
            pitMeta: ev.pit_metadata,
            weights: ev.weights || {},
            newCount: ev.new_stocks_added_count ?? 0,
            exitCount: ev.stocks_exited_count ?? 0,
            holdCount: ev.stocks_held_count ?? 0,
          });
        }
        if (timelineEvents.length === 0) return null;
        const activeEvt = timelineEvents[Math.min(selectedTimelineIdx, timelineEvents.length - 1)];
        const details = activeEvt.pitMeta?.selection_details || [];
        return (
          <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4" data-testid="mode-b-replay-timeline">
            <div>
              <h3 className="text-base font-bold text-[#142A3B]">
                Historical Replay Timeline — Point-in-Time Recommendations
              </h3>
              <p className="text-xs text-[#526277]">
                Click any historical decision date to inspect the exact stocks, weights, XBRL filing coverage, and market regime available on that date.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {timelineEvents.map((ev, i) => (
                <button
                  key={`${ev.execDate}-${i}`}
                  type="button"
                  onClick={() => setSelectedTimelineIdx(i)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold border cursor-pointer ${
                    selectedTimelineIdx === i
                      ? "bg-[#142A3B] text-white border-[#142A3B]"
                      : "bg-[#F7F6F1] text-[#334155] border-[#E3E0D6] hover:bg-[#EFECE4]"
                  }`}
                >
                  {ev.label}
                </button>
              ))}
            </div>
            <div className="p-4 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-[#142A3B]">
                  Signal {activeEvt.signalDate} &rarr; Executed {activeEvt.execDate}
                </div>
                <div className="flex flex-wrap gap-2">
                  {activeEvt.pitMeta?.regime && (
                    <span className="px-2 py-0.5 rounded bg-[#ECFDF5] text-[#065F46] font-bold">
                      Regime: {activeEvt.pitMeta.regime}
                      {activeEvt.pitMeta.india_vix != null ? ` (VIX ${Number(activeEvt.pitMeta.india_vix).toFixed(1)})` : ""}
                    </span>
                  )}
                  {activeEvt.pitMeta?.pit_covered_count != null && (
                    <span className="px-2 py-0.5 rounded bg-[#EEF4FA] text-[#1E4B7A] font-bold">
                      XBRL PIT: {activeEvt.pitMeta.pit_covered_count}/{activeEvt.pitMeta.eligible_count ?? "?"}
                    </span>
                  )}
                  <span className="px-2 py-0.5 rounded bg-white border border-[#CBD5E1] font-bold text-[#334155]">
                    +{activeEvt.newCount} added &bull; {activeEvt.holdCount} held &bull; {activeEvt.exitCount} exited &bull; Cash {activeEvt.cashPct.toFixed(1)}%
                  </span>
                </div>
              </div>
              {details.length > 0 ? (
                <div className="overflow-x-auto rounded-lg border border-[#E3E0D6] bg-white">
                  <table className="w-full text-left text-[11px]">
                    <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[10px] font-bold border-b border-[#E3E0D6]">
                      <tr>
                        <th className="px-3 py-2">Symbol</th>
                        <th className="px-3 py-2 text-right">Target Wt</th>
                        <th className="px-3 py-2 text-right">PIT Alpha</th>
                        <th className="px-3 py-2 text-right">PIT ROE</th>
                        <th className="px-3 py-2 text-right">PIT P/E</th>
                        <th className="px-3 py-2 text-right">PIT D/E</th>
                        <th className="px-3 py-2">Latest Filing &le; t</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#EFECE4]">
                      {details.map((d) => (
                        <tr key={d.symbol}>
                          <td className="px-3 py-1.5 font-bold text-[#142A3B]">{d.symbol}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">{d.target_weight_pct.toFixed(1)}%</td>
                          <td className="px-3 py-1.5 text-right tabular-nums font-bold text-[#166534]">{d.alpha_score.toFixed(3)}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">{d.pit_roe_pct != null ? `${d.pit_roe_pct.toFixed(1)}%` : "—"}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">{d.pit_pe != null ? d.pit_pe.toFixed(1) : "—"}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums">{d.pit_de != null ? d.pit_de.toFixed(2) : "—"}</td>
                          <td className="px-3 py-1.5 text-[#526277] tabular-nums">{d.pit_reported_at ? d.pit_reported_at.slice(0, 10) : "Price/Mom only"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="text-[11px] text-[#4A5568]">
                  Executed weights: {Object.entries(activeEvt.weights).map(([s, w]) => `${s} ${Number(w).toFixed(1)}%`).join(" · ")}
                </div>
              )}
              <div className="text-[10.5px] text-[#526277]">
                News sentiment &amp; Gemini LLM agents: excluded (no free multi-year archive; prevents post-training memorization look-ahead bias).
              </div>
            </div>
          </div>
        );
      })()}

      {/* Section F2: Periodic & Monthly Rebalancing Breakdown */}
      <div
        className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-5"
        data-testid="backtest-rebalancing-section"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-[#142A3B]">
              Periodic Rebalancing Activity (
              {results.config.rebalance_frequency
                .replace(/_/g, " ")
                .toUpperCase()}
              )
            </h3>
            <p className="text-xs text-[#526277]">
              Per-cycle stock turnover tracking newly added positions, share
              buys, sells/exits, and positions held unchanged.
            </p>
          </div>
          {initialAlloc && (
            <button
              type="button"
              onClick={() =>
                setShowInitialAllocationRow(!showInitialAllocationRow)
              }
              className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-colors cursor-pointer ${
                showInitialAllocationRow
                  ? "bg-[#142A3B] text-white border-[#142A3B]"
                  : "bg-[#F7F6F1] text-[#142A3B] border-[#E3E0D6] hover:bg-[#EFECE4]"
              }`}
            >
              {showInitialAllocationRow
                ? "Hide Day 0 Initial Allocation"
                : "Include Day 0 Initial Allocation"}
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6]">
            <div className="text-[10px] font-bold uppercase text-[#526277]">
              Rebalance Cycles
            </div>
            <div
              className="text-base font-black text-[#142A3B] tabular-nums mt-0.5"
              data-testid="rebalance-cycles-count"
            >
              {rbSummary.total_rebalance_events}
            </div>
            <div className="text-[10px] text-[#526277] mt-0.5 capitalize">
              {results.config.rebalance_frequency.replace(/_/g, " ")}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6]">
            <div className="text-[10px] font-bold uppercase text-[#526277]">
              Initial Stocks Added
            </div>
            <div
              className="text-base font-black text-[#142A3B] tabular-nums mt-0.5"
              data-testid="rebalance-initial-added"
            >
              {rbSummary.initial_stocks_added} stocks
            </div>
            <div className="text-[10px] text-[#526277] mt-0.5 tabular-nums">
              +{rbSummary.initial_shares_bought} sh &bull;{" "}
              {fmtInr(rbSummary.initial_buy_value_inr)}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#ECFDF5] border border-[#BBF7D0]">
            <div className="text-[10px] font-bold uppercase text-[#166534]">
              New Stocks Added
            </div>
            <div
              className="text-base font-black text-[#166534] tabular-nums mt-0.5"
              data-testid="rebalance-new-added-count"
            >
              {rbSummary.total_new_stocks_added}
            </div>
            <div className="text-[10px] text-[#166534]/80 mt-0.5">
              Entered 0 &rarr; &gt;0 sh in cycles
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0]">
            <div className="text-[10px] font-bold uppercase text-[#166534]">
              Bought (Rebalances)
            </div>
            <div
              className="text-base font-black text-[#166534] tabular-nums mt-0.5"
              data-testid="rebalance-bought-summary"
            >
              {rbSummary.total_stock_buys} buys (+
              {rbSummary.total_shares_bought} sh)
            </div>
            <div className="text-[10px] text-[#166534]/80 mt-0.5 tabular-nums">
              {fmtInr(rbSummary.total_buy_value_inr)}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FECACA]">
            <div className="text-[10px] font-bold uppercase text-[#991B1B]">
              Sold (Rebalances)
            </div>
            <div
              className="text-base font-black text-[#991B1B] tabular-nums mt-0.5"
              data-testid="rebalance-sold-summary"
            >
              {rbSummary.total_stock_sells} sells (-
              {rbSummary.total_shares_sold} sh)
            </div>
            <div className="text-[10px] text-[#991B1B]/80 mt-0.5 tabular-nums">
              {fmtInr(rbSummary.total_sell_value_inr)}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-[#EEF4FA] border border-[#C5D7EA]">
            <div className="text-[10px] font-bold uppercase text-[#1E4B7A]">
              Held Unchanged
            </div>
            <div
              className="text-base font-black text-[#1E4B7A] tabular-nums mt-0.5"
              data-testid="rebalance-held-summary"
            >
              {rbSummary.total_stock_holds} holds
            </div>
            <div className="text-[10px] text-[#1E4B7A]/80 mt-0.5 tabular-nums">
              Fees: {fmtInr(rbSummary.total_rebalance_costs_inr)}
            </div>
          </div>
        </div>

        {displayedRebalanceRows.length === 0 ? (
          <div className="p-4 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] text-xs text-[#4A5568] flex flex-wrap items-center justify-between gap-3">
            <span>
              No periodic rebalancing cycles occurred because this run used{" "}
              <strong>
                {results.config.rebalance_frequency.replace(/_/g, " ")}
              </strong>{" "}
              (Day 0 purchases only).
              {results.config.rebalance_frequency === "buy_and_hold" &&
                " To see monthly buys, sells, holds, and turnover across the selected period, run a Monthly Rebalancing copy."}
            </span>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {onDuplicateWithRebalance &&
                results.config.rebalance_frequency === "buy_and_hold" && (
                  <button
                    type="button"
                    onClick={() => onDuplicateWithRebalance("monthly")}
                    data-testid="switch-to-monthly-rebalance-btn"
                    className="px-3.5 py-1.5 rounded-xl bg-[#285C4D] hover:bg-[#1E463A] text-white text-xs font-bold cursor-pointer"
                  >
                    Run with Monthly Rebalancing
                  </button>
                )}
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto max-h-[28rem] border border-[#E3E0D6] rounded-xl">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[10px] font-bold sticky top-0 z-10 border-b border-[#E3E0D6]">
                <tr>
                  <th className="px-3 py-2.5">Cycle / Month</th>
                  <th className="px-3 py-2.5">Signal &rarr; Exec Date</th>
                  <th className="px-3 py-2.5 text-center">New Added</th>
                  <th className="px-3 py-2.5">Bought (Stocks / Sh / INR)</th>
                  <th className="px-3 py-2.5">Sold (Stocks / Sh / INR)</th>
                  <th className="px-3 py-2.5">Held</th>
                  <th className="px-3 py-2.5 text-right">Rebal Cost / Cash</th>
                  <th className="px-3 py-2.5 text-center">Stocks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EFECE4]">
                {displayedRebalanceRows.map((ev, idx) => {
                  const isExpanded = expandedRebalanceKey === ev.rowKey;
                  const actionsList = ev.actions || [];
                  return (
                    <React.Fragment key={ev.rowKey}>
                      <tr className="hover:bg-[#FAF9F5]">
                        <td className="px-3 py-2.5">
                          <div className="font-bold text-[#142A3B]">
                            {ev.isInitial
                              ? "Day 0 Init"
                              : `#${ev.event_number ?? idx + 1} • ${ev.month_label || ev.execution_date.slice(0, 7)}`}
                          </div>
                          <div
                            className="text-[10px] text-[#526277] truncate max-w-[180px]"
                            title={ev.reason}
                          >
                            {ev.reason}
                          </div>
                          {ev.pit_metadata?.regime && (
                            <div className="text-[10px] text-[#065F46] font-semibold mt-0.5">
                              {ev.pit_metadata.regime}
                              {ev.pit_metadata.india_vix != null
                                ? ` · VIX ${Number(ev.pit_metadata.india_vix).toFixed(1)}`
                                : ""}
                              {ev.pit_metadata.pit_covered_count != null
                                ? ` · ${ev.pit_metadata.pit_covered_count}/${ev.pit_metadata.eligible_count ?? "?"} PIT`
                                : ""}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-[#4A5568]">
                          {ev.signal_date} &rarr;{" "}
                          <strong className="text-[#142A3B]">
                            {ev.execution_date}
                          </strong>
                        </td>
                        <td className="px-3 py-2.5 text-center">
                          <span
                            className={`px-2 py-0.5 rounded font-bold text-[10px] ${
                              (ev.new_stocks_added_count || 0) > 0
                                ? "bg-[#DCFCE7] text-[#166534]"
                                : "bg-[#F1F5F9] text-[#475569]"
                            }`}
                          >
                            +{ev.new_stocks_added_count ?? 0} new
                          </span>
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-[#166534] font-semibold">
                          {ev.stocks_bought_count ?? 0} stk &bull; +
                          {ev.total_bought_shares ?? 0} sh
                          <span className="block text-[10px] text-[#526277] font-normal">
                            {fmtInr(ev.total_buy_value_inr ?? 0)}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-[#991B1B] font-semibold">
                          {ev.stocks_sold_count ?? 0} stk &bull; -
                          {ev.total_sold_shares ?? 0} sh
                          <span className="block text-[10px] text-[#526277] font-normal">
                            {fmtInr(ev.total_sell_value_inr ?? 0)}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 tabular-nums text-[#1E4B7A] font-semibold">
                          {ev.stocks_held_count ?? 0} stk
                          <span className="block text-[10px] text-[#526277] font-normal">
                            {ev.held_unchanged_shares ?? 0} sh retained
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-right tabular-nums">
                          <div className="font-semibold text-[#142A3B]">
                            {fmtInr(ev.total_cost_inr ?? 0)}
                          </div>
                          <div className="text-[10px] text-[#526277]">
                            Cash {Number(ev.cash_pct || 0).toFixed(1)}%
                          </div>
                        </td>
                        <td className="px-3 py-2.5 text-center">
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedRebalanceKey(
                                isExpanded ? null : ev.rowKey,
                              )
                            }
                            className="px-2.5 py-1 rounded-lg border border-[#E3E0D6] bg-white hover:bg-[#F7F6F1] text-[11px] font-bold text-[#142A3B] cursor-pointer"
                          >
                            {isExpanded ? "Hide" : "Details"}
                          </button>
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className="bg-[#FAF9F5]">
                          <td colSpan={8} className="px-4 py-3">
                            {actionsList.length === 0 ? (
                              <div className="text-[11px] text-[#526277]">
                                Post-rebalance weights:{" "}
                                {Object.entries(ev.weights || {})
                                  .map(
                                    ([s, w]) =>
                                      `${s}: ${Number(w).toFixed(1)}%`,
                                  )
                                  .join(" • ")}
                              </div>
                            ) : (
                              <div className="overflow-x-auto rounded-lg border border-[#E3E0D6] bg-white">
                                <table className="w-full text-[11px] text-left">
                                  <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[9.5px] font-bold border-b border-[#E3E0D6]">
                                    <tr>
                                      <th className="px-2.5 py-2">Symbol</th>
                                      <th className="px-2.5 py-2">Action</th>
                                      <th className="px-2.5 py-2 text-right">
                                        Shares (Before &rarr; After)
                                      </th>
                                      <th className="px-2.5 py-2 text-right">
                                        Delta Qty
                                      </th>
                                      <th className="px-2.5 py-2 text-right">
                                        Price
                                      </th>
                                      <th className="px-2.5 py-2 text-right">
                                        Buy / Sell (INR)
                                      </th>
                                      <th className="px-2.5 py-2 text-right">
                                        Tx Cost
                                      </th>
                                      <th className="px-2.5 py-2 text-right">
                                        Wt (Pre &rarr; Post / Target)
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-[#EFECE4]">
                                    {actionsList.map((act) => {
                                      const badgeClass =
                                        act.status === "NEW_ADD"
                                          ? "bg-[#DCFCE7] text-[#166534] border-[#86EFAC]"
                                          : act.status === "BOUGHT"
                                            ? "bg-[#ECFDF5] text-[#15803D] border-[#BBF7D0]"
                                            : act.status === "SOLD" ||
                                                act.status === "EXITED"
                                              ? "bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]"
                                              : act.status === "HOLD"
                                                ? "bg-[#EEF4FA] text-[#1E4B7A] border-[#C5D7EA]"
                                                : "bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]";
                                      const statusLabel =
                                        act.status === "NEW_ADD"
                                          ? "NEW ADDED"
                                          : act.status === "UNINVESTED"
                                            ? "UNALLOCATED"
                                            : act.status;
                                      const tradeInr =
                                        act.buy_value_inr > 0
                                          ? act.buy_value_inr
                                          : act.sell_value_inr;
                                      return (
                                        <tr key={act.symbol}>
                                          <td className="px-2.5 py-1.5 font-bold text-[#142A3B]">
                                            {act.symbol}{" "}
                                            <span className="text-[9.5px] font-normal text-[#526277]">
                                              {act.exchange}
                                            </span>
                                          </td>
                                          <td className="px-2.5 py-1.5">
                                            <span
                                              className={`px-1.5 py-0.5 rounded border text-[9.5px] font-bold ${badgeClass}`}
                                            >
                                              {statusLabel}
                                            </span>
                                          </td>
                                          <td className="px-2.5 py-1.5 text-right tabular-nums">
                                            {act.before_shares} &rarr;{" "}
                                            <strong>{act.after_shares}</strong>
                                          </td>
                                          <td
                                            className={`px-2.5 py-1.5 text-right tabular-nums font-bold ${
                                              act.delta_shares > 0
                                                ? "text-[#166534]"
                                                : act.delta_shares < 0
                                                  ? "text-[#991B1B]"
                                                  : "text-[#526277]"
                                            }`}
                                          >
                                            {act.delta_shares > 0
                                              ? `+${act.delta_shares}`
                                              : act.delta_shares}
                                          </td>
                                          <td className="px-2.5 py-1.5 text-right tabular-nums">
                                            ₹{act.execution_price.toFixed(2)}
                                          </td>
                                          <td className="px-2.5 py-1.5 text-right tabular-nums">
                                            {tradeInr > 0
                                              ? fmtInr(tradeInr)
                                              : "—"}
                                          </td>
                                          <td className="px-2.5 py-1.5 text-right tabular-nums text-[#526277]">
                                            {act.transaction_cost_inr > 0
                                              ? fmtInr(act.transaction_cost_inr)
                                              : "—"}
                                          </td>
                                          <td className="px-2.5 py-1.5 text-right tabular-nums text-[#4A5568]">
                                            {act.before_weight_pct.toFixed(1)}%
                                            &rarr;{" "}
                                            {act.after_weight_pct.toFixed(1)}% (
                                            {act.target_weight_pct.toFixed(1)}%)
                                          </td>
                                        </tr>
                                      );
                                    })}
                                  </tbody>
                                </table>
                              </div>
                            )}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Section G & H: Transaction Cost Analysis, Cash Drag & Simulated Trade Ledger */}
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-[#142A3B]">
              Transaction Costs, Cash Drag &amp; Execution Ledger
            </h3>
            <p className="text-xs text-[#526277]">
              Effective-dated SEBI/exchange/DP tariff schedules applied
              separately from gross return (
              {String(
                ts.broker_profile_name || results.config.broker_profile_id,
              )}{" "}
              &bull;{" "}
              {String(
                ts.dp_account_type ||
                  results.config.dp_account_type ||
                  "standard",
              ).replace("_", " ")}{" "}
              DP).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span
              className={`px-2.5 py-1 rounded-lg border font-bold text-[10px] uppercase ${
                String(ts.cost_evidence_status || "verified") === "verified"
                  ? "bg-[#DCFCE7] border-[#BBF7D0] text-[#166534]"
                  : String(ts.cost_evidence_status) === "unavailable"
                    ? "bg-[#FEE2E2] border-[#FECACA] text-[#991B1B]"
                    : "bg-[#FEF3C7] border-[#FDE68A] text-[#92400E]"
              }`}
              title="These are simulated historical cost estimates based on verified exchange/SEBI/DP circulars; actual broker contract notes may vary slightly."
            >
              Cost Schedule: {String(ts.cost_evidence_status || "verified")}
            </span>
            <span className="px-2.5 py-1 rounded-lg bg-[#F7F6F1] border border-[#E3E0D6] font-semibold">
              Final Cash: {fmtInr(sm.cash_balance_final)} (
              {(sm.cash_pct_final ?? 0).toFixed(2)}%)
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
          {[
            {
              k: "Gross Return (Pre-Cost)",
              v: fmtPct(Number(ts.gross_return_pct_before_costs || 0)),
            },
            { k: "Net Return (Post-Cost)", v: fmtPct(sm.total_return_pct) },
            {
              k: "Total Tx Cost Drag",
              v: `-${Number(ts.transaction_cost_drag_pct || 0).toFixed(2)}% (${fmtInr(Number(ts.total_transaction_costs || 0))})`,
            },
            {
              k: "Dividends Credited",
              v: `${fmtInr(Number(ts.dividend_receipts || 0))} (+${Number(ts.dividend_contribution_pct || 0).toFixed(2)}%)`,
            },
            {
              k: "Brokerage + DP + Slippage",
              v: fmtInr(
                Number(ts.brokerage || 0) +
                  Number(ts.dp_charges || 0) +
                  Number(ts.slippage_cost || 0),
              ),
            },
            {
              k: "Statutory (STT/Exch/IPFT/GST)",
              v: fmtInr(Number(ts.statutory_total || 0)),
            },
          ].map((b) => (
            <div
              key={b.k}
              className="p-3 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]"
            >
              <div className="text-[10px] font-bold uppercase text-[#526277]">
                {b.k}
              </div>
              <div className="font-bold text-[#142A3B] mt-1 tabular-nums">
                {b.v}
              </div>
            </div>
          ))}
        </div>

        <div className="p-4 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-bold text-[#142A3B]">
              Itemized Indian Equity Transaction &amp; DP Fee Schedule Breakdown
            </span>
            <span className="text-[11px] text-[#526277]">
              Simulated tariff estimate (
              {String(
                ts.fee_schedule_version ||
                  results.config.fee_schedule_version ||
                  "IN_COST_MODEL_2026_03_01",
              )}
              ); actual broker contract notes may vary slightly.
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5 text-[11px]">
            {[
              { label: "Brokerage", val: fmtInr(Number(ts.brokerage || 0)) },
              { label: "STT (Delivery)", val: fmtInr(Number(ts.stt || 0)) },
              {
                label: "NSE / BSE Exchange Tx",
                val: `${fmtInr(Number(ts.exchange_charges || 0))}`,
                sub:
                  Number(ts.bse_transaction_charges || 0) > 0
                    ? `NSE ${fmtInr(Number(ts.nse_transaction_charges || 0))} • BSE ${fmtInr(Number(ts.bse_transaction_charges || 0))}`
                    : undefined,
              },
              {
                label: "NSE IPFT Contribution",
                val: fmtInr(Number(ts.nse_ipft_charges || 0)),
              },
              {
                label: "SEBI Turnover Fee",
                val: fmtInr(Number(ts.sebi_charges || 0)),
              },
              {
                label: "Stamp Duty (Buy)",
                val: fmtInr(Number(ts.stamp_duty || 0)),
              },
              { label: "GST (18% Trading)", val: fmtInr(Number(ts.gst || 0)) },
              {
                label: `DP Charges (${Number(ts.dp_chargeable_scrip_days || 0)} sell scrip-days)`,
                val: fmtInr(Number(ts.dp_charges || 0)),
                sub: `Dep ${fmtInr(Number(ts.dp_depository_component || 0))} + Brk ${fmtInr(Number(ts.dp_broker_component || 0))} + GST ${fmtInr(Number(ts.dp_gst_component || 0))}`,
              },
              {
                label: "Slippage Cost",
                val: fmtInr(Number(ts.slippage_cost || 0)),
              },
              {
                label: "Total Simulated Costs",
                val: fmtInr(Number(ts.total_transaction_costs || 0)),
                emphasis: true,
              },
            ].map((item) => (
              <div
                key={item.label}
                className={`p-2.5 rounded-lg border ${
                  item.emphasis
                    ? "bg-[#142A3B] text-white border-[#142A3B]"
                    : "bg-white text-[#142A3B] border-[#E3E0D6]"
                }`}
              >
                <div
                  className={`text-[10px] font-bold uppercase ${item.emphasis ? "text-[#CBD5E1]" : "text-[#526277]"}`}
                >
                  {item.label}
                </div>
                <div className="font-bold mt-0.5 tabular-nums">{item.val}</div>
                {item.sub && (
                  <div
                    className={`text-[10px] mt-0.5 ${item.emphasis ? "text-[#CBD5E1]" : "text-[#526277]"}`}
                  >
                    {item.sub}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
          <span className="text-xs font-bold text-[#142A3B]">
            Simulated Trades &amp; Corporate Dividends ({filteredTrades.length})
          </span>
          <div className="flex gap-1.5">
            {(["ALL", "BUY", "SELL", "DIVIDEND"] as const).map((act) => (
              <button
                key={act}
                type="button"
                onClick={() => setActiveLedgerFilter(act)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer ${
                  activeLedgerFilter === act
                    ? "bg-[#142A3B] text-white"
                    : "bg-[#F7F6F1] text-[#4A5568] border border-[#E3E0D6]"
                }`}
              >
                {act}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto max-h-72 border border-[#E3E0D6] rounded-xl">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[10px] font-bold sticky top-0">
              <tr>
                <th className="px-3 py-2">Exec Date</th>
                <th className="px-3 py-2">Signal Date</th>
                <th className="px-3 py-2">Action</th>
                <th className="px-3 py-2">Symbol</th>
                <th className="px-3 py-2 text-right">Qty</th>
                <th className="px-3 py-2 text-right">Price</th>
                <th className="px-3 py-2 text-right">Gross (INR)</th>
                <th className="px-3 py-2 text-right">Exch/IPFT/DP</th>
                <th className="px-3 py-2 text-right">Total Cost</th>
                <th className="px-3 py-2">Schedule / Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EFECE4]">
              {(showAllTrades ? filteredTrades : filteredTrades.slice(0, 150)).map((t) => (
                <tr key={t.trade_id} className="hover:bg-[#FAF9F5]">
                  <td className="px-3 py-2 tabular-nums">{t.execution_date}</td>
                  <td className="px-3 py-2 tabular-nums text-[#526277]">
                    {t.signal_date}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        t.action === "BUY"
                          ? "bg-[#DCFCE7] text-[#166534]"
                          : t.action === "SELL"
                            ? "bg-[#FEE2E2] text-[#991B1B]"
                            : "bg-[#EEF4FA] text-[#1E4B7A]"
                      }`}
                    >
                      {t.action}
                    </span>
                  </td>
                  <td className="px-3 py-2 font-bold text-[#142A3B]">
                    {t.symbol}
                    <span className="ml-1 text-[10px] font-normal text-[#526277]">
                      {t.exchange}
                      {t.bse_group_used ? `/${t.bse_group_used}` : ""}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {t.quantity}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    ₹{t.execution_price.toFixed(2)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {fmtInr(t.gross_amount)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums text-[#526277]">
                    {fmtInr(
                      t.exchange_charges + Number(t.nse_ipft_charges || 0),
                    )}{" "}
                    / {fmtInr(t.dp_charges)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums font-semibold text-[#142A3B]">
                    {fmtInr(t.total_cost)}
                  </td>
                  <td className="px-3 py-2 text-[11px] text-[#4A5568]">
                    {t.reason || t.fee_schedule_id}
                    {t.cost_evidence_status &&
                      t.cost_evidence_status !== "verified" && (
                        <span className="ml-1.5 px-1.5 py-0.5 rounded bg-[#FEF3C7] text-[#92400E] text-[9px] font-bold uppercase">
                          {t.cost_evidence_status}
                        </span>
                      )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {filteredTrades.length > 150 && (
          <div className="flex items-center justify-between text-xs text-[#526277] pt-1">
            <span>
              Showing {showAllTrades ? filteredTrades.length : 150} of {filteredTrades.length} ledger rows.
            </span>
            <button
              type="button"
              onClick={() => setShowAllTrades((v) => !v)}
              className="font-bold text-[#285C4D] hover:underline cursor-pointer"
            >
              {showAllTrades ? "Show First 150 Rows" : `Show All ${filteredTrades.length} Rows`}
            </button>
          </div>
        )}
      </div>

      {/* Section I: Expandable Data Quality, Methodology & Disclosures */}
      <div className="rounded-2xl bg-white border border-[#E3E0D6] shadow-sm overflow-hidden">
        <button
          type="button"
          onClick={() => setShowMethodology(!showMethodology)}
          className="w-full px-6 py-4 flex items-center justify-between text-left bg-[#FAF9F5] hover:bg-[#F7F6F1] cursor-pointer"
        >
          <div className="flex items-center gap-2">
            <IconShield className="w-4 h-4 text-[#285C4D]" />
            <span className="text-sm font-bold text-[#142A3B]">
              Data Quality, Sources, Calculation Assumptions &amp; Regulatory
              Disclosures
            </span>
          </div>
          <span className="text-xs font-bold text-[#285C4D]">
            {showMethodology ? "Hide Details" : "Expand Details"}
          </span>
        </button>

        {showMethodology && (
          <div className="p-6 border-t border-[#E3E0D6] space-y-4 text-xs text-[#334155]">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-1.5">
                <div className="font-bold text-[#142A3B] uppercase text-[11px]">
                  Data Provenance &amp; Licensing
                </div>
                <p>
                  <strong>Stock OHLCV Source:</strong>{" "}
                  {String(
                    dq.provenance?.provider || "yfinance / PostgreSQL cache",
                  )}{" "}
                  (
                  {String(
                    dq.provenance?.provider_tier ||
                      "UNLICENSED_PUBLIC_DELAYED_OR_EOD",
                  )}
                  )
                </p>
                <p>
                  <strong>Commercial Redistribution Permitted:</strong>{" "}
                  {String(
                    dq.provenance?.commercial_redistribution_permitted ?? false,
                  )}
                </p>
                <p>
                  <strong>Nifty 50 Benchmark:</strong>{" "}
                  {dq.benchmark_sources?.NIFTY_50_TRI?.source_name ||
                    "NSE Indices Limited"}{" "}
                  [
                  {dq.benchmark_sources?.NIFTY_50_TRI?.index_type ||
                    "TOTAL_RETURNS_INDEX"}
                  ]
                </p>
                <p>
                  <strong>Nifty 500 Benchmark:</strong>{" "}
                  {dq.benchmark_sources?.NIFTY_500_TRI?.source_name ||
                    "NSE Indices Limited"}{" "}
                  [
                  {dq.benchmark_sources?.NIFTY_500_TRI?.index_type ||
                    "TOTAL_RETURNS_INDEX"}
                  ]
                </p>
                <p>
                  <strong>Evaluated Observations:</strong>{" "}
                  {dq.observations_evaluated ?? equityPoints.length} trading
                  sessions
                </p>
                {dq.replay_metadata && (
                  <>
                    <p>
                      <strong>Replay Type:</strong>{" "}
                      {String(dq.replay_metadata.replay_type || results.backtest_mode)}
                    </p>
                    <p>
                      <strong>LLM / News Mode:</strong>{" "}
                      {String(dq.replay_metadata.llm_mode || "N/A")} &bull;{" "}
                      {String(dq.replay_metadata.news_archive_mode || "N/A")}
                    </p>
                  </>
                )}
              </div>

              <div className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-1.5">
                <div className="font-bold text-[#142A3B] uppercase text-[11px]">
                  Execution &amp; Math Assumptions
                </div>
                <p>
                  <strong>Corporate Actions:</strong>{" "}
                  {String(
                    dq.assumptions?.corporate_actions ||
                      "Split-adjusted Close + Explicit ex-date dividends",
                  )}
                </p>
                <p>
                  <strong>Rebalancing Execution:</strong>{" "}
                  {String(
                    dq.assumptions?.signal_execution_convention ||
                      "T+1 execution (zero look-ahead)",
                  )}
                </p>
                <p>
                  <strong>Whole-Share Constraint:</strong> True (fractional
                  equities never purchased; unallocated INR stays in cash)
                </p>
                <p>
                  <strong>Timezone &amp; Annualization:</strong>{" "}
                  {String(dq.assumptions?.timezone || "Asia/Kolkata")} &bull;{" "}
                  {String(dq.assumptions?.trading_days_per_year || 252)} trading
                  days/yr &bull; Rf {results.config.risk_free_rate_pct}% p.a.
                </p>
                {dq.fee_assumptions && (
                  <p>
                    <strong>Cost Model:</strong>{" "}
                    {String(
                      dq.fee_assumptions.fee_schedule_version ||
                        "IN_COST_MODEL_2026_03_01",
                    )}{" "}
                    &bull;{" "}
                    {String(
                      dq.fee_assumptions.dp_frequency ||
                        "Once per sell ISIN/settlement day",
                    )}{" "}
                    (Evidence:{" "}
                    {String(
                      dq.fee_assumptions.cost_evidence_status || "verified",
                    )}
                    )
                  </p>
                )}
              </div>
            </div>

            {warnings.length > 0 && (
              <div className="p-4 rounded-xl bg-[#FFFBEB] border border-[#FDE68A] space-y-1">
                <div className="font-bold text-[#92400E]">
                  Data-Quality Notices Raised During Run
                </div>
                {warnings.map((w, i) => (
                  <p key={i}>&bull; {w}</p>
                ))}
              </div>
            )}

            <div className="p-4 rounded-xl bg-[#F8FAFC] border border-[#CBD5E1] space-y-1.5">
              <div className="font-bold text-[#142A3B]">
                Important Regulatory &amp; Methodology Disclosures
              </div>
              {(results.disclosures || []).map((d, idx) => (
                <p key={idx} className="leading-relaxed">
                  &bull; {d}
                </p>
              ))}
              {(dq.limitations || []).map((lim, idx) => (
                <p key={`lim-${idx}`} className="text-[#526277]">
                  &bull; Limitation: {lim}
                </p>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
