"use client";

/**
 * Interactive SVG visualizations for portfolio backtest results.
 * Provides growth curve comparisons, underwater drawdown plots, and stock PnL contribution bars.
 */
import React, { useMemo, useState } from "react";
import {
  BacktestEquityPointItem,
  BacktestStockContributionItem,
} from "../lib/api";

interface GrowthChartProps {
  points: BacktestEquityPointItem[];
  initialCapital: number;
  hasNifty50: boolean;
  hasNifty500: boolean;
  hasStyleBenchmark?: boolean;
  styleBenchmarkLabel?: string;
}

type ZoomWindow = "ALL" | "3Y" | "1Y" | "6M" | "3M";

/** Formats a numeric value as an Indian Rupee string with two decimal places. */
function fmtInrExact(val: number): string {
  return `₹${val.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** Formats a signed Indian Rupee delta with an explicit leading +/- sign and two decimal places. */
function fmtSignedInrExact(val: number): string {
  if (Math.abs(val) < 0.005) return "₹0.00";
  const absFormatted = Math.abs(val).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${val > 0 ? "+" : "-"}₹${absFormatted}`;
}

/** Returns the first finite positive numeric value extracted from a series of equity curve points. */
function findFirstPositive(
  points: BacktestEquityPointItem[],
  getter: (p: BacktestEquityPointItem) => number | null,
): number | null {
  for (const p of points) {
    const v = getter(p);
    if (v !== null && Number.isFinite(v) && v > 0) return v;
  }
  return null;
}

/** Slices equity curve points to the trailing zoom window (3Y, 1Y, 6M, 3M) relative to the final date. */
function filterPointsByWindow(points: BacktestEquityPointItem[], win: ZoomWindow): BacktestEquityPointItem[] {
  if (win === "ALL" || points.length < 2) return points;
  const daysMap: Record<Exclude<ZoomWindow, "ALL">, number> = {
    "3Y": 1095,
    "1Y": 365,
    "6M": 182,
    "3M": 91,
  };
  const endTs = new Date(points[points.length - 1].trade_date).getTime();
  const cutoffTs = endTs - daysMap[win] * 86400000;
  const sliced = points.filter((p) => new Date(p.trade_date).getTime() >= cutoffTs);
  return sliced.length >= 2 ? sliced : points;
}

/** Rebases sub-window portfolio and benchmark series to start from initialCapital for visual comparison. */
function rebaseWindowPoints(
  visiblePoints: BacktestEquityPointItem[],
  isSubWindow: boolean,
  initialCapital: number,
  hasNifty50: boolean,
  hasNifty500: boolean,
  hasStyleBenchmark: boolean,
): BacktestEquityPointItem[] {
  if (!isSubWindow || visiblePoints.length < 2 || initialCapital <= 0) {
    return visiblePoints;
  }

  const baseLucid = findFirstPositive(visiblePoints, (p) => p.portfolio_value);
  const baseN50 = hasNifty50 ? findFirstPositive(visiblePoints, (p) => p.nifty50_tri_value) : null;
  const baseN500 = hasNifty500 ? findFirstPositive(visiblePoints, (p) => p.nifty500_tri_value) : null;
  const baseStyle = hasStyleBenchmark
    ? findFirstPositive(visiblePoints, (p) => p.style_benchmark_value ?? null)
    : null;

  return visiblePoints.map((p) => ({
    ...p,
    portfolio_value:
      baseLucid !== null && baseLucid > 0
        ? initialCapital * (p.portfolio_value / baseLucid)
        : p.portfolio_value,
    nifty50_tri_value:
      hasNifty50 && p.nifty50_tri_value !== null && baseN50 !== null && baseN50 > 0
        ? initialCapital * (p.nifty50_tri_value / baseN50)
        : hasNifty50
        ? p.nifty50_tri_value
        : null,
    nifty500_tri_value:
      hasNifty500 && p.nifty500_tri_value !== null && baseN500 !== null && baseN500 > 0
        ? initialCapital * (p.nifty500_tri_value / baseN500)
        : hasNifty500
        ? p.nifty500_tri_value
        : null,
    style_benchmark_value:
      hasStyleBenchmark &&
      p.style_benchmark_value !== null &&
      p.style_benchmark_value !== undefined &&
      baseStyle !== null &&
      baseStyle > 0
        ? initialCapital * (p.style_benchmark_value / baseStyle)
        : hasStyleBenchmark
        ? (p.style_benchmark_value ?? null)
        : null,
  }));
}

/** Renders an interactive multi-series equity growth chart comparing Lucid against Nifty and style benchmarks. */
export function BacktestGrowthChart({
  points,
  initialCapital,
  hasNifty50,
  hasNifty500,
  hasStyleBenchmark = false,
  styleBenchmarkLabel = "Style Peer Benchmark",
}: GrowthChartProps) {
  const [zoomWindow, setZoomWindow] = useState<ZoomWindow>("ALL");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  // Slices equity curve points down to the currently selected timeframe window.
  const visiblePoints = useMemo(() => filterPointsByWindow(points, zoomWindow), [points, zoomWindow]);
  const isSubWindow =
    zoomWindow !== "ALL" &&
    visiblePoints.length >= 2 &&
    visiblePoints[0].trade_date !== points[0]?.trade_date;

  // Rebases visible equity curve points so returns compare cleanly from the window start.
  const displayPoints = useMemo(
    () =>
      rebaseWindowPoints(
        visiblePoints,
        isSubWindow,
        initialCapital,
        hasNifty50,
        hasNifty500,
        hasStyleBenchmark,
      ),
    [visiblePoints, isSubWindow, initialCapital, hasNifty50, hasNifty500, hasStyleBenchmark],
  );

  const { minVal, valRange, pathLucid, pathN50, pathN500, pathStyle, yTicks, baselineY } = useMemo(() => {
    if (displayPoints.length < 2) {
      return {
        minVal: 0,
        valRange: Math.max(1, initialCapital * 0.2),
        pathLucid: "",
        pathN50: "",
        pathN500: "",
        pathStyle: "",
        yTicks: [],
        baselineY: null as number | null,
      };
    }

    // Rebased curves all originate at initialCapital so relative gains and losses align vertically
    const vals: number[] = Number.isFinite(initialCapital) && initialCapital > 0 ? [initialCapital] : [];
    for (const p of displayPoints) {
      if (Number.isFinite(p.portfolio_value)) vals.push(p.portfolio_value);
      if (hasNifty50 && p.nifty50_tri_value != null && Number.isFinite(p.nifty50_tri_value)) vals.push(p.nifty50_tri_value);
      if (hasNifty500 && p.nifty500_tri_value != null && Number.isFinite(p.nifty500_tri_value)) vals.push(p.nifty500_tri_value);
      if (hasStyleBenchmark && p.style_benchmark_value != null && Number.isFinite(p.style_benchmark_value)) {
        vals.push(p.style_benchmark_value);
      }
    }
    const rawMin = vals.length > 0 ? Math.min(...vals) : 0;
    const rawMax = vals.length > 0 ? Math.max(...vals) : Math.max(1, initialCapital);
    const pad = Math.max(initialCapital * 0.005, (rawMax - rawMin) * 0.08);
    const lo = Math.max(0, rawMin - pad);
    const hi = rawMax + pad;
    const rng = Math.max(1, hi - lo);

    // Builds an SVG line path for an equity curve series across non-null points.
    const buildPath = (getter: (p: BacktestEquityPointItem) => number | null) => {
      const coords: string[] = [];
      displayPoints.forEach((pt, idx) => {
        const v = getter(pt);
        if (v === null) return;
        const x = 64 + (idx / Math.max(1, displayPoints.length - 1)) * 716;
        const y = 240 - ((v - lo) / rng) * 205;
        coords.push(`${coords.length === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`);
      });
      return coords.join(" ");
    };

    const ticks = [0, 0.25, 0.5, 0.75, 1].map((frac) => ({
      y: 240 - frac * 205,
      value: lo + frac * rng,
    }));

    const refBaselineY = initialCapital > 0 ? 240 - ((initialCapital - lo) / rng) * 205 : null;

    return {
      minVal: lo,
      valRange: rng,
      pathLucid: buildPath((p) => p.portfolio_value),
      pathN50: hasNifty50 ? buildPath((p) => p.nifty50_tri_value) : "",
      pathN500: hasNifty500 ? buildPath((p) => p.nifty500_tri_value) : "",
      pathStyle: hasStyleBenchmark ? buildPath((p) => p.style_benchmark_value ?? null) : "",
      yTicks: ticks,
      baselineY: refBaselineY,
    };
  }, [displayPoints, initialCapital, hasNifty50, hasNifty500, hasStyleBenchmark]);

  const activePoint =
    hoverIdx !== null && displayPoints[hoverIdx]
      ? displayPoints[hoverIdx]
      : displayPoints[displayPoints.length - 1] || null;

  const activeX =
    hoverIdx !== null && displayPoints.length > 1
      ? 64 + (hoverIdx / (displayPoints.length - 1)) * 716
      : null;

  const basePoint = displayPoints[0] || null;
  /** Computes percentage return of a series value relative to initialCapital. */
  const pctFromBase = (cur: number | null) => {
    if (cur === null || initialCapital <= 0) return null;
    return ((cur / initialCapital) - 1) * 100;
  };

  /** Maps cursor X position inside the chart SVG to the nearest equity curve point index for hover readout. */
  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (displayPoints.length < 2) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const relX = ((e.clientX - rect.left) / rect.width) * 800;
    const norm = Math.max(0, Math.min(1, (relX - 64) / 716));
    setHoverIdx(Math.round(norm * (displayPoints.length - 1)));
  };

  const lucidDisplayPct = pctFromBase(activePoint?.portfolio_value ?? null) ?? 0;
  const lucidDisplayPnl = activePoint ? activePoint.portfolio_value - initialCapital : 0;
  const n50DisplayPct = pctFromBase(activePoint?.nifty50_tri_value ?? null) ?? 0;
  const n50DisplayPnl =
    activePoint?.nifty50_tri_value !== null && activePoint?.nifty50_tri_value !== undefined
      ? activePoint.nifty50_tri_value - initialCapital
      : 0;
  const n500DisplayPct = pctFromBase(activePoint?.nifty500_tri_value ?? null) ?? 0;
  const n500DisplayPnl =
    activePoint?.nifty500_tri_value !== null && activePoint?.nifty500_tri_value !== undefined
      ? activePoint.nifty500_tri_value - initialCapital
      : 0;
  const styleVal = activePoint?.style_benchmark_value ?? null;
  const styleDisplayPct = pctFromBase(styleVal) ?? 0;
  const styleDisplayPnl = styleVal !== null ? styleVal - initialCapital : 0;

  return (
    <div className="space-y-3" data-testid="backtest-growth-chart">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-4 text-xs font-semibold">
          <span className="flex items-center gap-1.5 text-[#166534]">
            <span className="w-3 h-3 rounded-full bg-[#16A34A] inline-block" /> Lucid Portfolio
          </span>
          {hasNifty50 && (
            <span className="flex items-center gap-1.5 text-[#1E4B7A]">
              <span className="w-3 h-3 rounded-full bg-[#2563EB] inline-block" /> Nifty 50 TRI
            </span>
          )}
          {hasNifty500 && (
            <span className="flex items-center gap-1.5 text-[#B45309]">
              <span className="w-3 h-3 rounded-full bg-[#D97706] inline-block" /> Nifty 500 TRI
            </span>
          )}
          {hasStyleBenchmark && (
            <span className="flex items-center gap-1.5 text-[#6D28D9]">
              <span className="w-3 h-3 rounded-full bg-[#7C3AED] inline-block" /> {styleBenchmarkLabel}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1 bg-[#F7F6F1] p-1 rounded-xl border border-[#E3E0D6]">
          {(["ALL", "3Y", "1Y", "6M", "3M"] as ZoomWindow[]).map((w) => (
            <button
              key={w}
              type="button"
              onClick={() => {
                setZoomWindow(w);
                setHoverIdx(null);
              }}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-colors cursor-pointer ${
                zoomWindow === w
                  ? "bg-[#142A3B] text-white"
                  : "text-[#4A5568] hover:text-[#142A3B]"
              }`}
            >
              {w === "ALL" ? "Full Period" : w}
            </button>
          ))}
        </div>
      </div>

      {/* Live Hover Inspection Strip */}
      {activePoint && basePoint && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 px-4 py-2.5 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] text-xs">
          <div>
            <span className="text-[10px] font-bold uppercase text-[#526277] block">
              {hoverIdx !== null ? "Inspected Date" : "Latest Valuation"}
            </span>
            <span className="font-bold text-[#142A3B] tabular-nums block">{activePoint.trade_date}</span>
            <span className="text-[10px] text-[#526277] tabular-nums block mt-0.5">
              {isSubWindow ? `Window-rebased (${zoomWindow}): ` : "Base: "}
              {fmtInrExact(initialCapital)}
            </span>
          </div>
          <div data-testid="growth-strip-lucid">
            <span className="text-[10px] font-bold uppercase text-[#166534] block">Lucid Portfolio</span>
            <span
              data-testid="growth-lucid-value"
              className="font-bold text-[#142A3B] tabular-nums block"
            >
              {fmtInrExact(activePoint.portfolio_value)}
            </span>
            <span
              data-testid="growth-lucid-return"
              className={`text-[11px] font-semibold tabular-nums block mt-0.5 ${
                lucidDisplayPct >= 0 ? "text-[#166534]" : "text-[#B91C1C]"
              }`}
            >
              {fmtSignedInrExact(lucidDisplayPnl)} ({lucidDisplayPct >= 0 ? "+" : ""}
              {lucidDisplayPct.toFixed(2)}%)
            </span>
          </div>
          {hasNifty50 && (
            <div data-testid="growth-strip-n50">
              <span className="text-[10px] font-bold uppercase text-[#1E4B7A] block">Nifty 50 TRI</span>
              <span
                data-testid="growth-n50-value"
                className="font-bold text-[#142A3B] tabular-nums block"
              >
                {activePoint.nifty50_tri_value != null && Number.isFinite(activePoint.nifty50_tri_value)
                  ? fmtInrExact(activePoint.nifty50_tri_value)
                  : "N/A"}
              </span>
              {activePoint.nifty50_tri_value != null && Number.isFinite(activePoint.nifty50_tri_value) && (
                <span
                  data-testid="growth-n50-return"
                  className={`text-[11px] font-semibold tabular-nums block mt-0.5 ${
                    n50DisplayPct >= 0 ? "text-[#1E4B7A]" : "text-[#B91C1C]"
                  }`}
                >
                  {fmtSignedInrExact(n50DisplayPnl)} ({n50DisplayPct >= 0 ? "+" : ""}
                  {n50DisplayPct.toFixed(2)}%)
                </span>
              )}
            </div>
          )}
          {hasNifty500 && (
            <div data-testid="growth-strip-n500">
              <span className="text-[10px] font-bold uppercase text-[#B45309] block">Nifty 500 TRI</span>
              <span
                data-testid="growth-n500-value"
                className="font-bold text-[#142A3B] tabular-nums block"
              >
                {activePoint.nifty500_tri_value != null && Number.isFinite(activePoint.nifty500_tri_value)
                  ? fmtInrExact(activePoint.nifty500_tri_value)
                  : "N/A"}
              </span>
              {activePoint.nifty500_tri_value != null && Number.isFinite(activePoint.nifty500_tri_value) && (
                <span
                  data-testid="growth-n500-return"
                  className={`text-[11px] font-semibold tabular-nums block mt-0.5 ${
                    n500DisplayPct >= 0 ? "text-[#B45309]" : "text-[#B91C1C]"
                  }`}
                >
                  {fmtSignedInrExact(n500DisplayPnl)} ({n500DisplayPct >= 0 ? "+" : ""}
                  {n500DisplayPct.toFixed(2)}%)
                </span>
              )}
            </div>
          )}
          {hasStyleBenchmark && (
            <div data-testid="growth-strip-style">
              <span className="text-[10px] font-bold uppercase text-[#6D28D9] block">
                {styleBenchmarkLabel}
              </span>
              <span className="font-bold text-[#142A3B] tabular-nums block">
                {styleVal !== null ? fmtInrExact(styleVal) : "N/A"}
              </span>
              {styleVal !== null && (
                <span
                  className={`text-[11px] font-semibold tabular-nums block mt-0.5 ${
                    styleDisplayPct >= 0 ? "text-[#6D28D9]" : "text-[#B91C1C]"
                  }`}
                >
                  {fmtSignedInrExact(styleDisplayPnl)} ({styleDisplayPct >= 0 ? "+" : ""}
                  {styleDisplayPct.toFixed(2)}%)
                </span>
              )}
            </div>
          )}
          {activePoint.market_regime && (
            <div className="ml-auto text-right">
              <span className="text-[10px] font-bold uppercase text-[#526277] block">As-Of Regime</span>
              <span className="px-2 py-0.5 rounded bg-white border border-[#CBD5E1] font-bold text-[#142A3B] inline-block mt-0.5">
                {activePoint.market_regime}
                {activePoint.india_vix != null ? ` (VIX ${activePoint.india_vix.toFixed(1)})` : ""}
              </span>
            </div>
          )}
        </div>
      )}

      <div className="rounded-2xl border border-[#E3E0D6] bg-[#FCFBF8] p-2 sm:p-3 overflow-hidden">
        <svg
          viewBox="0 0 800 270"
          className="w-full h-64 sm:h-72 select-none cursor-crosshair"
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setHoverIdx(null)}
          role="img"
          aria-label="Portfolio Growth Comparison against Nifty 50 TRI, Nifty 500 TRI, and Style Benchmarks"
        >
          {/* Horizontal gridlines & INR Y-axis labels */}
          {yTicks.map((tk, i) => (
            <g key={i}>
              <line x1="64" y1={tk.y} x2="780" y2={tk.y} stroke="#E3E0D6" strokeDasharray="3 4" />
              <text x="58" y={tk.y + 3} textAnchor="end" fontSize="9.5" fill="#526277" fontWeight="600">
                ₹{Math.round(tk.value).toLocaleString("en-IN")}
              </text>
            </g>
          ))}

          {/* Break-even baseline at initial hypothetical capital */}
          {baselineY !== null && baselineY >= 30 && baselineY <= 242 && (
            <line
              x1="64"
              y1={baselineY}
              x2="780"
              y2={baselineY}
              stroke="#94A3B8"
              strokeWidth="1.2"
              strokeDasharray="5 4"
            />
          )}

          {/* X-axis start and end labels */}
          {displayPoints.length >= 2 && (
            <>
              <text x="64" y="260" textAnchor="start" fontSize="10" fill="#526277" fontWeight="600">
                {displayPoints[0].trade_date}
              </text>
              <text x="422" y="260" textAnchor="middle" fontSize="10" fill="#526277" fontWeight="600">
                {displayPoints[Math.floor(displayPoints.length / 2)].trade_date}
              </text>
              <text x="780" y="260" textAnchor="end" fontSize="10" fill="#526277" fontWeight="600">
                {displayPoints[displayPoints.length - 1].trade_date}
              </text>
            </>
          )}

          {/* Curves */}
          {pathStyle && (
            <path d={pathStyle} fill="none" stroke="#7C3AED" strokeWidth="2.0" strokeDasharray="5 3" strokeLinecap="round" />
          )}
          {pathN500 && <path d={pathN500} fill="none" stroke="#D97706" strokeWidth="2.2" strokeLinecap="round" />}
          {pathN50 && <path d={pathN50} fill="none" stroke="#2563EB" strokeWidth="2.4" strokeLinecap="round" />}
          {pathLucid && <path d={pathLucid} fill="none" stroke="#16A34A" strokeWidth="3.2" strokeLinecap="round" />}

          {/* Crosshair indicator */}
          {activeX !== null && activePoint && (
            <g>
              <line x1={activeX} y1="28" x2={activeX} y2="240" stroke="#142A3B" strokeWidth="1" strokeDasharray="3 3" />
              <circle
                cx={activeX}
                cy={240 - ((activePoint.portfolio_value - minVal) / valRange) * 205}
                r="4.5"
                fill="#16A34A"
                stroke="#FFFFFF"
                strokeWidth="1.5"
              />
              {hasNifty50 && activePoint.nifty50_tri_value !== null && (
                <circle
                  cx={activeX}
                  cy={240 - ((activePoint.nifty50_tri_value - minVal) / valRange) * 205}
                  r="4"
                  fill="#2563EB"
                  stroke="#FFFFFF"
                  strokeWidth="1.5"
                />
              )}
              {hasNifty500 && activePoint.nifty500_tri_value !== null && (
                <circle
                  cx={activeX}
                  cy={240 - ((activePoint.nifty500_tri_value - minVal) / valRange) * 205}
                  r="4"
                  fill="#D97706"
                  stroke="#FFFFFF"
                  strokeWidth="1.5"
                />
              )}
              {hasStyleBenchmark && styleVal !== null && (
                <circle
                  cx={activeX}
                  cy={240 - ((styleVal - minVal) / valRange) * 205}
                  r="4"
                  fill="#7C3AED"
                  stroke="#FFFFFF"
                  strokeWidth="1.5"
                />
              )}
            </g>
          )}
        </svg>
        <div className="px-2 pt-1 text-[11px] text-[#526277]">
          Values normalized to initial hypothetical capital ({fmtInrExact(initialCapital)}) at effective start ({displayPoints[0]?.trade_date}) — dashed line marks break-even capital.
        </div>
      </div>
    </div>
  );
}

/** Renders an interactive drawdown SVG chart showing peak-to-trough declines vs Nifty 50/500 TRI. */
export function BacktestDrawdownChart({
  points,
  hasNifty50,
  hasNifty500,
}: {
  points: BacktestEquityPointItem[];
  hasNifty50: boolean;
  hasNifty500: boolean;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const { minDd, pathLucid, pathN50, pathN500, ticks } = useMemo(() => {
    if (points.length < 2) return { minDd: -10, pathLucid: "", pathN50: "", pathN500: "", ticks: [] };
    const allDd: number[] = [0];
    for (const p of points) {
      allDd.push(p.portfolio_drawdown_pct);
      if (hasNifty50 && p.nifty50_drawdown_pct !== null) allDd.push(p.nifty50_drawdown_pct);
      if (hasNifty500 && p.nifty500_drawdown_pct !== null) allDd.push(p.nifty500_drawdown_pct);
    }
    const lo = Math.min(-2, Math.min(...allDd) * 1.1);
    const rng = Math.abs(lo);

    // Builds an SVG line path for a drawdown series across non-null points.
    const buildPath = (getter: (p: BacktestEquityPointItem) => number | null) => {
      const coords: string[] = [];
      points.forEach((pt, idx) => {
        const v = getter(pt);
        if (v === null) return;
        const x = 60 + (idx / Math.max(1, points.length - 1)) * 720;
        const y = 24 + ((0 - v) / rng) * 170;
        coords.push(`${coords.length === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`);
      });
      return coords.join(" ");
    };

    const yTicks = [0, 0.33, 0.66, 1].map((f) => ({
      y: 24 + f * 170,
      val: -(f * rng),
    }));

    return {
      minDd: lo,
      pathLucid: buildPath((p) => p.portfolio_drawdown_pct),
      pathN50: hasNifty50 ? buildPath((p) => p.nifty50_drawdown_pct) : "",
      pathN500: hasNifty500 ? buildPath((p) => p.nifty500_drawdown_pct) : "",
      ticks: yTicks,
    };
  }, [points, hasNifty50, hasNifty500]);

  const active = hoverIdx !== null && points[hoverIdx] ? points[hoverIdx] : points[points.length - 1];

  return (
    <div className="space-y-2.5">
      {active && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs px-3 py-2 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6]">
          <span className="font-bold text-[#142A3B]">Drawdown on {active.trade_date}</span>
          <div className="flex flex-wrap gap-4 tabular-nums font-semibold">
            <span className="text-[#166534]">Lucid: {active.portfolio_drawdown_pct.toFixed(2)}%</span>
            {hasNifty50 && active.nifty50_drawdown_pct !== null && (
              <span className="text-[#2563EB]">Nifty 50 TRI: {active.nifty50_drawdown_pct.toFixed(2)}%</span>
            )}
            {hasNifty500 && active.nifty500_drawdown_pct !== null && (
              <span className="text-[#8F570E]">Nifty 500 TRI: {active.nifty500_drawdown_pct.toFixed(2)}%</span>
            )}
          </div>
        </div>
      )}
      <div className="rounded-2xl border border-[#E3E0D6] bg-[#FCFBF8] p-2 sm:p-3">
        <svg
          viewBox="0 0 800 220"
          className="w-full h-52 cursor-crosshair select-none"
          onMouseMove={(e) => {
            if (points.length < 2) return;
            const rect = e.currentTarget.getBoundingClientRect();
            const relX = ((e.clientX - rect.left) / rect.width) * 800;
            const norm = Math.max(0, Math.min(1, (relX - 60) / 720));
            setHoverIdx(Math.round(norm * (points.length - 1)));
          }}
          onMouseLeave={() => setHoverIdx(null)}
        >
          {ticks.map((tk, i) => (
            <g key={i}>
              <line x1="60" y1={tk.y} x2="780" y2={tk.y} stroke="#E3E0D6" strokeDasharray="3 3" />
              <text x="54" y={tk.y + 3} textAnchor="end" fontSize="9.5" fill="#526277" fontWeight="600">
                {tk.val.toFixed(1)}%
              </text>
            </g>
          ))}
          {pathN500 && <path d={pathN500} fill="none" stroke="#D97706" strokeWidth="1.8" />}
          {pathN50 && <path d={pathN50} fill="none" stroke="#2563EB" strokeWidth="2" />}
          {pathLucid && <path d={pathLucid} fill="none" stroke="#B91C1C" strokeWidth="2.5" />}
          {minDd < 0 && points.length >= 2 && (
            <>
              <text x="60" y="212" fontSize="9.5" fill="#526277">{points[0].trade_date}</text>
              <text x="780" y="212" textAnchor="end" fontSize="9.5" fill="#526277">
                {points[points.length - 1].trade_date}
              </text>
            </>
          )}
        </svg>
      </div>
    </div>
  );
}

/** Renders horizontal PnL contribution bars scaled against the largest absolute stock contributor. */
export function StockContributionBarChart({
  contributions,
}: {
  contributions: BacktestStockContributionItem[];
}) {
  // Finds the largest absolute drawdown magnitude to scale the drawdown chart axis.
  const maxAbs = useMemo(() => {
    const m = Math.max(1, ...contributions.map((c) => Math.abs(c.realized_unrealized_pnl)));
    return m;
  }, [contributions]);

  return (
    <div className="space-y-2.5">
      {contributions.map((c) => {
        const pos = c.realized_unrealized_pnl >= 0;
        const pctWidth = Math.min(100, (Math.abs(c.realized_unrealized_pnl) / maxAbs) * 100);
        return (
          <div key={c.symbol} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span className="font-bold text-[#142A3B]">{c.symbol}</span>
                <span className="text-[11px] text-[#526277]">{c.sector_name}</span>
              </div>
              <div className="tabular-nums font-bold">
                <span className={pos ? "text-[#166534]" : "text-[#B91C1C]"}>
                  {pos ? "+" : ""}₹{Math.round(c.realized_unrealized_pnl).toLocaleString("en-IN")}
                </span>
                <span className="ml-2 text-[11px] font-semibold text-[#526277]">
                  ({c.contribution_to_return_pct >= 0 ? "+" : ""}
                  {c.contribution_to_return_pct.toFixed(2)}% contrib)
                </span>
              </div>
            </div>
            <div className="w-full h-2.5 bg-[#F1F5F9] rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full ${pos ? "bg-[#16A34A]" : "bg-[#DC2626]"}`}
                style={{ width: `${Math.max(3, pctWidth)}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
