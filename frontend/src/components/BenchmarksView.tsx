"use client";

/**
 * Strategy baseline comparison view plotting the SLSQP mean-variance optimizer against 1/N equal-weight
 * and NIFTY 50 index equity curves across risk tiers.
 */
import React from "react";
import { BenchmarkComparison } from "../lib/api";
import { IconTrendingUp, IconShield, IconCheck } from "./icons";

interface BenchmarksViewProps {
  benchmarkData: BenchmarkComparison | null;
  selectedRiskCategory?: string;
  loadingBenchmark?: boolean;
  onChangeRiskCategory?: (riskCategory: string) => void;
}

const RISK_OPTIONS = [
  { id: "very_conservative", label: "Very Conservative" },
  { id: "conservative", label: "Conservative" },
  { id: "moderate", label: "Moderate" },
  { id: "growth", label: "Growth" },
  { id: "aggressive", label: "Aggressive" },
];

/** Displays quantitative benchmark metrics, SVG equity curves, and risk-category switcher controls. */
export function BenchmarksView({
  benchmarkData,
  selectedRiskCategory,
  loadingBenchmark = false,
  onChangeRiskCategory,
}: BenchmarksViewProps) {
  if (!benchmarkData) {
    return (
      <div className="p-12 text-center rounded-2xl bg-white border border-[#E3E0D6] shadow-sm max-w-xl mx-auto my-8">
        <div className="w-12 h-12 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] text-[#526277] flex items-center justify-center mx-auto mb-3">
          <IconTrendingUp className="w-6 h-6 text-[#142A3B]" />
        </div>
        <h3 className="text-lg font-bold text-[#142A3B] mb-2">Loading Benchmark Data...</h3>
        <p className="text-xs text-[#526277]">
          Fetching empirical backtest results comparing SLSQP Mean-Variance Optimizer against 1/N and NIFTY 50 baselines.
        </p>
      </div>
    );
  }

  const activeRisk = (selectedRiskCategory || benchmarkData.risk_category || "moderate").toLowerCase();
  const optCurve = benchmarkData.strategies.optimized?.equity_curve || [];
  const eqCurve = benchmarkData.strategies.equal_weight?.equity_curve || [];
  const mktCurve = benchmarkData.strategies.market_index?.equity_curve || [];

  const allCurveVals = [...optCurve, ...eqCurve, ...mktCurve].map((pt) => pt.value);
  const minVal = allCurveVals.length > 0 ? Math.min(...allCurveVals) * 0.99 : 0;
  const maxVal = allCurveVals.length > 0 ? Math.max(...allCurveVals) * 1.01 : 100;
  const valRange = Math.max(1, maxVal - minVal);

  /** Converts a series of curve points into an SVG polyline coordinate string scaled to plot bounds. */
  const buildPolyline = (pts: Array<{ value: number }>) => {
    if (pts.length < 2) return "";
    return pts
      .map((pt, i) => {
        const x = (i / (pts.length - 1)) * 680 + 20;
        const y = 175 - ((pt.value - minVal) / valRange) * 145;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");
  };

  return (
    <div className="space-y-6">
      {/* Header Panel with Interactive Risk Switcher */}
      <div className="p-6 sm:p-7 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <span className="text-xs font-bold text-[#1E4B7A] uppercase tracking-wider">
                Quantitative Performance Evaluation
              </span>
              <span className="text-[#94A3B8]">&bull;</span>
              <span className="text-xs font-semibold px-2 py-0.5 rounded bg-[#DCFCE7] text-[#166534] border border-[#86EFAC]">
                {benchmarkData.strategies.optimized?.backtest_mode === "EMPIRICAL_DB_HISTORY"
                  ? `Empirical DB History (${benchmarkData.strategies.optimized?.trading_days_evaluated || 0} trading days)`
                  : "252-Day Horizon Comparison"}
              </span>
            </div>
            <h2 className="text-xl font-bold text-[#142A3B] flex items-center gap-2">
              <IconTrendingUp className="w-5 h-5 text-[#142A3B]" />
              <span>Backtesting &amp; Benchmark Comparative Evaluation</span>
            </h2>
            <p className="text-xs sm:text-sm text-[#526277] mt-1 leading-relaxed">
              Evaluating the AI Disciplined Quadratic Programming Engine (₹{Number(benchmarkData.investment_capital).toLocaleString("en-IN")})
              against Equal-Weight (1/N) and Market Proxy (NIFTY 50 Proxy) baselines.
            </p>
          </div>
          {onChangeRiskCategory && (
            <div className="flex flex-wrap gap-1.5">
              {RISK_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  disabled={loadingBenchmark}
                  onClick={() => onChangeRiskCategory(opt.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                    activeRisk === opt.id
                      ? "bg-[#142A3B] text-white shadow-xs"
                      : "bg-[#F7F6F1] text-[#4A5568] border border-[#E3E0D6] hover:bg-white"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Cumulative Trajectory SVG Comparison Chart */}
        {optCurve.length >= 2 && (
          <div className="pt-3 border-t border-[#EFECE4]">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2 text-xs">
              <span className="font-bold text-[#142A3B]">Cumulative Portfolio Growth Trajectory</span>
              <div className="flex flex-wrap items-center gap-4 text-[11px] font-semibold">
                <span className="flex items-center gap-1.5 text-[#166534]">
                  <span className="w-3 h-0.5 bg-[#166534] inline-block" /> AI Optimizer
                </span>
                <span className="flex items-center gap-1.5 text-[#1E4B7A]">
                  <span className="w-3 h-0.5 bg-[#1E4B7A] inline-block" /> Equal Weight (1/N)
                </span>
                <span className="flex items-center gap-1.5 text-[#B45309]">
                  <span className="w-3 h-0.5 bg-[#B45309] inline-block" /> NIFTY 50 Proxy
                </span>
              </div>
            </div>
            <svg viewBox="0 0 720 190" className="w-full h-44 bg-[#FAF9F5] rounded-xl border border-[#EFECE4]">
              <line x1="20" y1="30" x2="700" y2="30" stroke="#E3E0D6" strokeDasharray="3 3" />
              <line x1="20" y1="102" x2="700" y2="102" stroke="#E3E0D6" strokeDasharray="3 3" />
              <line x1="20" y1="175" x2="700" y2="175" stroke="#E3E0D6" />
              {mktCurve.length >= 2 && (
                <polyline fill="none" stroke="#B45309" strokeWidth="2" strokeDasharray="5 3" points={buildPolyline(mktCurve)} />
              )}
              {eqCurve.length >= 2 && (
                <polyline fill="none" stroke="#1E4B7A" strokeWidth="2" points={buildPolyline(eqCurve)} />
              )}
              <polyline fill="none" stroke="#166534" strokeWidth="3" points={buildPolyline(optCurve)} />
            </svg>
          </div>
        )}
      </div>

      {/* 3 Strategy Comparison Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {Object.entries(benchmarkData.strategies).map(([key, strat]) => {
          const isOptimized = key === "optimized";
          return (
            <div
              key={key}
              data-testid={`benchmark-card-${key}`}
              className={`p-6 rounded-2xl border transition-all flex flex-col justify-between ${
                isOptimized
                  ? "bg-white border-[#142A3B] shadow-md ring-1 ring-[#142A3B]"
                  : "bg-white border-[#E3E0D6] shadow-sm hover:border-[#D6D3C8]"
              }`}
            >
              <div>
                <div className="flex justify-between items-start mb-4 gap-2">
                  <div>
                    <h3 className="font-bold text-[#142A3B] text-base">{strat.strategy_name}</h3>
                    <span className="text-xs text-[#526277] block">
                      {isOptimized ? "Disciplined Mean-Variance" : "Comparative Benchmark"}
                    </span>
                    {strat.weighting_summary && (
                      <span className="text-[11px] text-[#4A5568] mt-1 block leading-snug">
                        {strat.weighting_summary}
                      </span>
                    )}
                  </div>
                  {isOptimized && (
                    <span className="text-xs uppercase font-bold px-2.5 py-0.5 rounded-full bg-[#F0FDF4] text-[#166534] border border-[#BBF7D0]">
                      SLSQP Optimizer
                    </span>
                  )}
                </div>

                <div className="space-y-3 pt-2">
                  <div className="flex justify-between items-center text-xs pb-2 border-b border-[#EFECE4]">
                    <span className="text-[#526277]">Annualized Return:</span>
                    <span className="font-extrabold text-[#166534] tabular-nums text-sm">
                      {strat.annualized_return_pct.toFixed(2)}%
                    </span>
                  </div>

                  <div className="flex justify-between items-center text-xs pb-2 border-b border-[#EFECE4]">
                    <span className="text-[#526277]">Annualized Volatility:</span>
                    <span className="font-bold text-[#B45309] tabular-nums text-sm">
                      {strat.annualized_volatility_pct.toFixed(2)}%
                    </span>
                  </div>

                  <div className="flex justify-between items-center text-xs pb-2 border-b border-[#EFECE4]">
                    <span className="text-[#526277]">Sharpe Ratio (7% Rf):</span>
                    <span className="font-extrabold text-[#142A3B] tabular-nums text-sm">
                      {strat.sharpe_ratio.toFixed(2)}
                    </span>
                  </div>

                  <div className="flex justify-between items-center text-xs pb-2 border-b border-[#EFECE4]">
                    <span className="text-[#526277]">Max Drawdown:</span>
                    <span className="font-bold text-[#B91C1C] tabular-nums text-sm">
                      -{strat.max_drawdown_pct.toFixed(2)}%
                    </span>
                  </div>

                  <div className="flex justify-between items-center text-xs">
                    <span className="text-[#526277]">Diversification Score:</span>
                    <span className="font-bold text-[#1E4B7A] tabular-nums text-sm">
                      {strat.diversification_score}/100
                    </span>
                  </div>
                </div>
              </div>

              {isOptimized && (
                <div className="mt-5 pt-3 border-t border-[#EFECE4] text-xs text-[#166534] font-semibold flex items-center gap-1.5">
                  <IconShield className="w-3.5 h-3.5" />
                  <span>Enforces &le;25% stock &amp; &le;40% sector caps</span>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Academic Evaluation Findings */}
      <div className="p-6 sm:p-7 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-3">
        <h3 className="font-bold text-[#142A3B] text-base flex items-center gap-2">
          <IconShield className="w-4 h-4 text-[#166534]" />
          <span>Academic Evaluation Findings &amp; Insights:</span>
        </h3>
        <ul className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm text-[#4A5568] pt-1">
          {benchmarkData.key_findings.map((f, i) => (
            <li key={i} className="flex items-start gap-2.5 p-3 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
              <span className="w-4 h-4 rounded-full bg-[#F0FDF4] text-[#166534] flex items-center justify-center flex-shrink-0 mt-0.5">
                <IconCheck className="w-2.5 h-2.5 text-[#166534]" />
              </span>
              <span className="leading-relaxed">{f}</span>
            </li>
          ))}
        </ul>

        {/* Methodology Notes */}
        <div className="pt-3 border-t border-[#E3E0D6] text-xs text-[#4A5568] space-y-1">
          <p>
            <strong className="text-[#142A3B]">Methodology &amp; Assumptions:</strong> {benchmarkData.methodology_notes}
          </p>
          <p className="text-xs text-[#526277]">
            Historical performance is simulated using adjusted daily closing prices and does not guarantee future investment returns.
          </p>
        </div>
      </div>
    </div>
  );
}
