"use client";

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
}

type ZoomWindow = "ALL" | "3Y" | "1Y" | "6M" | "3M";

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

export function BacktestGrowthChart({
  points,
  initialCapital,
  hasNifty50,
  hasNifty500,
}: GrowthChartProps) {
  const [zoomWindow, setZoomWindow] = useState<ZoomWindow>("ALL");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const visiblePoints = useMemo(() => filterPointsByWindow(points, zoomWindow), [points, zoomWindow]);

  const { minVal, valRange, pathLucid, pathN50, pathN500, yTicks } = useMemo(() => {
    if (visiblePoints.length < 2) {
      return {
        minVal: 0,
        valRange: Math.max(1, initialCapital * 0.2),
        pathLucid: "",
        pathN50: "",
        pathN500: "",
        yTicks: [],
      };
    }

    // Inside a zoomed sub-range, display actual simulated INR values directly from backend curve
    const vals: number[] = [];
    for (const p of visiblePoints) {
      vals.push(p.portfolio_value);
      if (hasNifty50 && p.nifty50_tri_value !== null) vals.push(p.nifty50_tri_value);
      if (hasNifty500 && p.nifty500_tri_value !== null) vals.push(p.nifty500_tri_value);
    }
    const rawMin = Math.min(...vals);
    const rawMax = Math.max(...vals);
    const pad = Math.max(1000, (rawMax - rawMin) * 0.08);
    const lo = Math.max(0, rawMin - pad);
    const hi = rawMax + pad;
    const rng = Math.max(1, hi - lo);

    const buildPath = (getter: (p: BacktestEquityPointItem) => number | null) => {
      const coords: string[] = [];
      visiblePoints.forEach((pt, idx) => {
        const v = getter(pt);
        if (v === null) return;
        const x = 64 + (idx / Math.max(1, visiblePoints.length - 1)) * 716;
        const y = 240 - ((v - lo) / rng) * 205;
        coords.push(`${coords.length === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`);
      });
      return coords.join(" ");
    };

    const ticks = [0, 0.25, 0.5, 0.75, 1].map((frac) => ({
      y: 240 - frac * 205,
      value: lo + frac * rng,
    }));

    return {
      minVal: lo,
      valRange: rng,
      pathLucid: buildPath((p) => p.portfolio_value),
      pathN50: hasNifty50 ? buildPath((p) => p.nifty50_tri_value) : "",
      pathN500: hasNifty500 ? buildPath((p) => p.nifty500_tri_value) : "",
      yTicks: ticks,
    };
  }, [visiblePoints, initialCapital, hasNifty50, hasNifty500]);

  const activePoint =
    hoverIdx !== null && visiblePoints[hoverIdx]
      ? visiblePoints[hoverIdx]
      : visiblePoints[visiblePoints.length - 1] || null;

  const activeX =
    hoverIdx !== null && visiblePoints.length > 1
      ? 64 + (hoverIdx / (visiblePoints.length - 1)) * 716
      : null;

  const basePoint = visiblePoints[0] || null;
  const pctFromStart = (cur: number | null, base: number | null) => {
    if (cur === null || base === null || base <= 0) return null;
    return ((cur / base) - 1) * 100;
  };

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (visiblePoints.length < 2) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * 800;
    const norm = Math.max(0, Math.min(1, (relX - 64) / 716));
    setHoverIdx(Math.round(norm * (visiblePoints.length - 1)));
  };

  const lucidBaseVal = zoomWindow === "ALL" ? initialCapital : (basePoint?.portfolio_value ?? initialCapital);
  const n50BaseVal = zoomWindow === "ALL" ? initialCapital : (basePoint?.nifty50_tri_value ?? initialCapital);
  const n500BaseVal = zoomWindow === "ALL" ? initialCapital : (basePoint?.nifty500_tri_value ?? initialCapital);
  const lucidDisplayPct = pctFromStart(activePoint?.portfolio_value ?? null, lucidBaseVal) ?? 0;
  const n50DisplayPct = pctFromStart(activePoint?.nifty50_tri_value ?? null, n50BaseVal) ?? 0;
  const n500DisplayPct = pctFromStart(activePoint?.nifty500_tri_value ?? null, n500BaseVal) ?? 0;

  return (
    <div className="space-y-3" data-testid="backtest-growth-chart">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-4 text-xs font-semibold">
          <span className="flex items-center gap-1.5 text-[#166534]">
            <span className="w-3 h-3 rounded-full bg-[#16A34A] inline-block" /> Lucid Portfolio
          </span>
          {hasNifty50 && (
            <span className="flex items-center gap-1.5 text-[#1D4ED8]">
              <span className="w-3 h-3 rounded-full bg-[#2563EB] inline-block" /> Nifty 50 TRI
            </span>
          )}
          {hasNifty500 && (
            <span className="flex items-center gap-1.5 text-[#B45309]">
              <span className="w-3 h-3 rounded-full bg-[#D97706] inline-block" /> Nifty 500 TRI
            </span>
          )}
        </div>

        <div className="flex items-center gap-1 bg-[#F7F6F1] p-1 rounded-xl border border-[#E5E3DA]">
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
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 px-4 py-2.5 rounded-xl bg-[#FAF9F5] border border-[#E5E3DA] text-xs">
          <div>
            <span className="text-[10px] font-bold uppercase text-[#66758A] block">
              {hoverIdx !== null ? "Inspected Date" : "Latest Valuation"}
            </span>
            <span className="font-bold text-[#142A3B] tabular-nums">{activePoint.trade_date}</span>
          </div>
          <div>
            <span className="text-[10px] font-bold uppercase text-[#166534] block">Lucid Portfolio</span>
            <span className="font-bold text-[#142A3B] tabular-nums">
              ₹{activePoint.portfolio_value.toLocaleString("en-IN")}
            </span>
            <span className={`ml-1.5 text-[11px] font-semibold ${lucidDisplayPct >= 0 ? "text-[#166534]" : "text-[#B91C1C]"}`}>
              ({lucidDisplayPct >= 0 ? "+" : ""}
              {lucidDisplayPct.toFixed(2)}%)
            </span>
          </div>
          {hasNifty50 && (
            <div>
              <span className="text-[10px] font-bold uppercase text-[#1D4ED8] block">Nifty 50 TRI</span>
              <span className="font-bold text-[#142A3B] tabular-nums">
                {activePoint.nifty50_tri_value !== null
                  ? `₹${activePoint.nifty50_tri_value.toLocaleString("en-IN")}`
                  : "N/A"}
              </span>
              {activePoint.nifty50_tri_value !== null && basePoint.nifty50_tri_value !== null && (
                <span className="ml-1.5 text-[11px] font-semibold text-[#1D4ED8]">
                  ({n50DisplayPct >= 0 ? "+" : ""}
                  {n50DisplayPct.toFixed(2)}%)
                </span>
              )}
            </div>
          )}
          {hasNifty500 && (
            <div>
              <span className="text-[10px] font-bold uppercase text-[#B45309] block">Nifty 500 TRI</span>
              <span className="font-bold text-[#142A3B] tabular-nums">
                {activePoint.nifty500_tri_value !== null
                  ? `₹${activePoint.nifty500_tri_value.toLocaleString("en-IN")}`
                  : "N/A"}
              </span>
              {activePoint.nifty500_tri_value !== null && basePoint.nifty500_tri_value !== null && (
                <span className="ml-1.5 text-[11px] font-semibold text-[#B45309]">
                  ({n500DisplayPct >= 0 ? "+" : ""}
                  {n500DisplayPct.toFixed(2)}%)
                </span>
              )}
            </div>
          )}
        </div>
      )}

      <div className="rounded-2xl border border-[#E5E3DA] bg-[#FCFBF8] p-2 sm:p-3 overflow-hidden">
        <svg
          viewBox="0 0 800 270"
          className="w-full h-64 sm:h-72 select-none cursor-crosshair"
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setHoverIdx(null)}
          role="img"
          aria-label="Portfolio Growth Comparison against Nifty 50 TRI and Nifty 500 TRI"
        >
          {/* Horizontal gridlines & INR Y-axis labels */}
          {yTicks.map((tk, i) => (
            <g key={i}>
              <line x1="64" y1={tk.y} x2="780" y2={tk.y} stroke="#E5E3DA" strokeDasharray="3 4" />
              <text x="58" y={tk.y + 3} textAnchor="end" fontSize="9.5" fill="#66758A" fontWeight="600">
                ₹{Math.round(tk.value).toLocaleString("en-IN")}
              </text>
            </g>
          ))}

          {/* X-axis start and end labels */}
          {visiblePoints.length >= 2 && (
            <>
              <text x="64" y="260" textAnchor="start" fontSize="10" fill="#66758A" fontWeight="600">
                {visiblePoints[0].trade_date}
              </text>
              <text x="422" y="260" textAnchor="middle" fontSize="10" fill="#66758A" fontWeight="600">
                {visiblePoints[Math.floor(visiblePoints.length / 2)].trade_date}
              </text>
              <text x="780" y="260" textAnchor="end" fontSize="10" fill="#66758A" fontWeight="600">
                {visiblePoints[visiblePoints.length - 1].trade_date}
              </text>
            </>
          )}

          {/* Curves */}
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
            </g>
          )}
        </svg>
        <div className="px-2 pt-1 text-[11px] text-[#66758A]">
          Values normalized to initial hypothetical capital at effective start ({visiblePoints[0]?.trade_date}).
        </div>
      </div>
    </div>
  );
}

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
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs px-3 py-2 rounded-xl bg-[#FAF9F5] border border-[#E5E3DA]">
          <span className="font-bold text-[#142A3B]">Drawdown on {active.trade_date}</span>
          <div className="flex flex-wrap gap-4 tabular-nums font-semibold">
            <span className="text-[#166534]">Lucid: {active.portfolio_drawdown_pct.toFixed(2)}%</span>
            {hasNifty50 && active.nifty50_drawdown_pct !== null && (
              <span className="text-[#2563EB]">Nifty 50 TRI: {active.nifty50_drawdown_pct.toFixed(2)}%</span>
            )}
            {hasNifty500 && active.nifty500_drawdown_pct !== null && (
              <span className="text-[#D97706]">Nifty 500 TRI: {active.nifty500_drawdown_pct.toFixed(2)}%</span>
            )}
          </div>
        </div>
      )}
      <div className="rounded-2xl border border-[#E5E3DA] bg-[#FCFBF8] p-2 sm:p-3">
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
              <line x1="60" y1={tk.y} x2="780" y2={tk.y} stroke="#E5E3DA" strokeDasharray="3 3" />
              <text x="54" y={tk.y + 3} textAnchor="end" fontSize="9.5" fill="#66758A" fontWeight="600">
                {tk.val.toFixed(1)}%
              </text>
            </g>
          ))}
          {pathN500 && <path d={pathN500} fill="none" stroke="#D97706" strokeWidth="1.8" />}
          {pathN50 && <path d={pathN50} fill="none" stroke="#2563EB" strokeWidth="2" />}
          {pathLucid && <path d={pathLucid} fill="none" stroke="#B91C1C" strokeWidth="2.5" />}
          {minDd < 0 && points.length >= 2 && (
            <>
              <text x="60" y="212" fontSize="9.5" fill="#66758A">{points[0].trade_date}</text>
              <text x="780" y="212" textAnchor="end" fontSize="9.5" fill="#66758A">
                {points[points.length - 1].trade_date}
              </text>
            </>
          )}
        </svg>
      </div>
    </div>
  );
}

export function StockContributionBarChart({
  contributions,
}: {
  contributions: BacktestStockContributionItem[];
}) {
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
                <span className="text-[11px] text-[#66758A]">{c.sector_name}</span>
              </div>
              <div className="tabular-nums font-bold">
                <span className={pos ? "text-[#166534]" : "text-[#B91C1C]"}>
                  {pos ? "+" : ""}₹{Math.round(c.realized_unrealized_pnl).toLocaleString("en-IN")}
                </span>
                <span className="ml-2 text-[11px] font-semibold text-[#66758A]">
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
