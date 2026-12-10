"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  BacktestEquityPointItem,
  BacktestResultsResponse,
  BacktestRunSummary,
  BacktestStockContributionItem,
  BacktestTradeItem,
  BenchmarkComparison,
  deleteBacktestRun,
  exportBacktestFile,
  fetchBacktestContributions,
  fetchBacktestEquityCurve,
  fetchBacktestResults,
  fetchBacktestStatus,
  fetchBacktestTrades,
  listBacktestRuns,
} from "../lib/api";
import { BacktestConfigWizard } from "./BacktestConfigWizard";
import { BacktestResultsDashboard } from "./BacktestResultsDashboard";
import { BenchmarksView } from "./BenchmarksView";
import { IconDownload, IconPlus, IconTrash, IconTrendingUp } from "./icons";
import { openInExternalBroker } from "../lib/brokerHandoff";

interface BacktestingWorkspaceProps {
  preloadPortfolio?: { portfolioId: string; versionId?: string } | null;
  onClearPreload?: () => void;
  benchmarkData: BenchmarkComparison | null;
  selectedRiskCategory?: string;
  loadingBenchmark?: boolean;
  onChangeRiskCategory?: (riskCategory: string) => void;
}

export function BacktestingWorkspace({
  preloadPortfolio,
  onClearPreload,
  benchmarkData,
  selectedRiskCategory,
  loadingBenchmark,
  onChangeRiskCategory,
}: BacktestingWorkspaceProps) {
  const [subView, setSubView] = useState<"overview" | "configure" | "results" | "strategy_baseline">(
    preloadPortfolio ? "configure" : "overview",
  );
  const [runs, setRuns] = useState<BacktestRunSummary[]>([]);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingResults, setLoadingResults] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [activeResults, setActiveResults] = useState<BacktestResultsResponse | null>(null);
  const [activePoints, setActivePoints] = useState<BacktestEquityPointItem[]>([]);
  const [activeTrades, setActiveTrades] = useState<BacktestTradeItem[]>([]);
  const [activeContribs, setActiveContribs] = useState<BacktestStockContributionItem[]>([]);
  const [activeSectorContribs, setActiveSectorContribs] = useState<
    Array<{
      sector_name: string;
      pnl_inr: number;
      contribution_to_return_pct: number;
      ending_weight_pct: number;
      stocks_count: number;
    }>
  >([]);

  const [duplicateConfig, setDuplicateConfig] = useState<Record<string, unknown> | null>(null);
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const [activePreload, setActivePreload] = useState<{ portfolioId: string; versionId?: string } | null>(
    preloadPortfolio || null,
  );
  const [trackedPreload, setTrackedPreload] = useState(preloadPortfolio);
  if (preloadPortfolio !== trackedPreload) {
    setTrackedPreload(preloadPortfolio);
    if (preloadPortfolio) {
      setActivePreload(preloadPortfolio);
      setDuplicateConfig(null);
      setSubView("configure");
    }
  }

  const loadRuns = useCallback(() => {
    setLoadingList(true);
    listBacktestRuns()
      .then((res) => {
        setRuns(res.backtests || []);
      })
      .catch((err) => {
        setErrorMsg(err instanceof Error ? err.message : "Unable to load saved backtests");
      })
      .finally(() => setLoadingList(false));
  }, []);

  useEffect(() => {
    let active = true;
    listBacktestRuns()
      .then((res) => {
        if (active) setRuns(res.backtests || []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleOpenResults = async (backtestId: string) => {
    setLoadingResults(true);
    setErrorMsg(null);
    try {
      const [res, curve, tr, ct] = await Promise.all([
        fetchBacktestResults(backtestId),
        fetchBacktestEquityCurve(backtestId),
        fetchBacktestTrades(backtestId),
        fetchBacktestContributions(backtestId),
      ]);
      setActiveResults(res);
      setActivePoints(curve.points || []);
      setActiveTrades(tr.trades || []);
      setActiveContribs(ct.contributions || []);
      setActiveSectorContribs(ct.sector_contributions || []);
      setSubView("results");
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load backtest details");
    } finally {
      setLoadingResults(false);
    }
  };

  const handleDuplicateFromId = async (backtestId: string, overrideRebalanceFreq?: string) => {
    setErrorMsg(null);
    try {
      const st = await fetchBacktestStatus(backtestId);
      const nextFreq = overrideRebalanceFreq || st.rebalance_frequency || "monthly";
      setDuplicateConfig({
        title: overrideRebalanceFreq
          ? `${String(st.title || "Backtest")} (${overrideRebalanceFreq.replace(/_/g, " ")})`
          : `${String(st.title || "Backtest")} (Copy)`,
        holdings: st.input_composition || [],
        initial_capital: st.initial_capital || 100000,
        allocation_method: st.allocation_method || "custom",
        rebalance_frequency: nextFreq,
        start_date: st.requested_start_date,
        end_date: st.requested_end_date,
        broker_profile_id: st.broker_profile_id,
      });
      setActivePreload(null);
      setSubView("configure");
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to duplicate configuration");
    }
  };

  const handleDeleteBacktest = async (backtestId: string) => {
    setErrorMsg(null);
    try {
      await deleteBacktestRun(backtestId);
      setDeleteConfirmId(null);
      if (activeResults?.backtest_id === backtestId) {
        setActiveResults(null);
        setSubView("overview");
      }
      loadRuns();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to delete backtest");
    }
  };

  return (
    <div className="space-y-6" data-testid="backtesting-workspace">
      {/* Top Mode Switcher Strip (Overview vs Strategy Optimizer Baseline) */}
      {subView !== "configure" && subView !== "results" && (
        <div className="p-6 rounded-2xl bg-white border border-[#E5E3DA] shadow-sm flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-[#285C4D]">
                Historical Portfolio Evaluation
              </span>
              <span className="text-[#CBD5E1]">&bull;</span>
              <span className="text-xs font-semibold text-[#66758A]">Rolling 5-Year NSE/BSE &amp; Official Nifty TRI</span>
            </div>
            <h1 className="text-2xl font-bold text-[#142A3B] flex items-center gap-2">
              <IconTrendingUp className="w-5 h-5 text-[#166534]" />
              <span>Backtesting</span>
            </h1>
            <p className="text-xs sm:text-sm text-[#4A5568] max-w-2xl">
              Evaluate any portfolio created by Lucid (or upload custom NSE/BSE baskets) over historical periods up to 5 years and compare growth, drawdowns, and risk-adjusted returns simultaneously against Nifty 50 TRI and Nifty 500 TRI.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setDuplicateConfig(null);
                setActivePreload(preloadPortfolio || null);
                setSubView("configure");
              }}
              className="px-4 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs sm:text-sm font-bold flex items-center gap-1.5 cursor-pointer shadow-xs"
            >
              <IconPlus className="w-4 h-4" />
              <span>Start New Backtest</span>
            </button>
            <button
              type="button"
              onClick={() => openInExternalBroker(null)}
              className="px-3.5 py-2.5 rounded-xl bg-[#0B1324] hover:bg-[#1E293B] text-white text-xs font-bold cursor-pointer shadow-xs"
              title="Open standalone external Broker Backtest Terminal on separate host (127.0.0.1:4000)"
            >
              External Broker Host (127.0.0.1:4000) &nearr;
            </button>
            <button
              type="button"
              onClick={() => setSubView(subView === "strategy_baseline" ? "overview" : "strategy_baseline")}
              className={`px-3.5 py-2.5 rounded-xl text-xs font-bold border cursor-pointer ${
                subView === "strategy_baseline"
                  ? "bg-[#285C4D] text-white border-[#285C4D]"
                  : "bg-[#F7F6F1] text-[#142A3B] border-[#E5E3DA] hover:bg-[#EFECE4]"
              }`}
            >
              {subView === "strategy_baseline" ? "Saved Backtests" : "SLSQP Optimizer Baseline"}
            </button>
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B]">
          {errorMsg}
        </div>
      )}

      {/* Page 2: Portfolio Import & Configuration */}
      {subView === "configure" && (
        <BacktestConfigWizard
          preloadPortfolio={activePreload}
          duplicateConfig={duplicateConfig}
          onCancel={() => {
            onClearPreload?.();
            setActivePreload(null);
            setDuplicateConfig(null);
            setSubView("overview");
          }}
          onCompleted={(newId) => {
            onClearPreload?.();
            setActivePreload(null);
            setDuplicateConfig(null);
            loadRuns();
            handleOpenResults(newId);
          }}
        />
      )}

      {/* Page 3: Complete Results Dashboard */}
      {subView === "results" && activeResults && (
        <BacktestResultsDashboard
          results={activeResults}
          equityPoints={activePoints}
          trades={activeTrades}
          contributions={activeContribs}
          sectorContributions={activeSectorContribs}
          onBackToOverview={() => {
            loadRuns();
            setSubView("overview");
          }}
          onDuplicateConfig={() => handleDuplicateFromId(activeResults.backtest_id)}
          onDuplicateWithRebalance={(freq) => handleDuplicateFromId(activeResults.backtest_id, freq)}
        />
      )}

      {/* Legacy SLSQP vs 1/N Comparative Benchmark Baseline Sub-View */}
      {subView === "strategy_baseline" && (
        <BenchmarksView
          benchmarkData={benchmarkData}
          selectedRiskCategory={selectedRiskCategory}
          loadingBenchmark={loadingBenchmark}
          onChangeRiskCategory={onChangeRiskCategory}
        />
      )}

      {/* Page 1: Backtesting Overview & Saved Runs List */}
      {subView === "overview" && (
        <div className="p-6 rounded-2xl bg-white border border-[#E5E3DA] shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[#142A3B]">Saved Backtests ({runs.length})</h2>
            {loadingResults && <span className="text-xs font-bold text-[#285C4D]">Loading backtest results...</span>}
          </div>

          {loadingList && runs.length === 0 ? (
            <div className="py-10 text-center text-xs text-[#66758A]">Loading backtest history...</div>
          ) : runs.length === 0 ? (
            <div className="py-12 text-center space-y-3 bg-[#FAF9F5] rounded-xl border border-dashed border-[#CBD5E1]">
              <p className="text-sm font-bold text-[#142A3B]">No historical backtests saved yet</p>
              <p className="text-xs text-[#66758A] max-w-md mx-auto">
                Import your Lucid-generated portfolio with one click or enter custom NSE/BSE holdings to simulate returns and drawdowns against Nifty 50 TRI &amp; Nifty 500 TRI.
              </p>
              <button
                type="button"
                onClick={() => setSubView("configure")}
                className="px-4 py-2 rounded-xl bg-[#285C4D] text-white text-xs font-bold cursor-pointer"
              >
                Create Your First Backtest
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[11px] font-bold border-b border-[#E5E3DA]">
                  <tr>
                    <th className="px-3 py-3">Portfolio / Title</th>
                    <th className="px-3 py-3">Period</th>
                    <th className="px-3 py-3 text-right">Capital</th>
                    <th className="px-3 py-3 text-right">Portfolio Ret</th>
                    <th className="px-3 py-3 text-right">Nifty 50 TRI</th>
                    <th className="px-3 py-3 text-right">Nifty 500 TRI</th>
                    <th className="px-3 py-3 text-center">Status</th>
                    <th className="px-3 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFECE4]">
                  {runs.map((r) => {
                    const isReady = r.status === "completed" || r.status === "completed_with_warnings";
                    return (
                      <tr key={r.backtest_id} className="hover:bg-[#FAF9F5]">
                        <td className="px-3 py-3">
                          <div className="font-bold text-[#142A3B]">{r.title}</div>
                          <div className="text-[10px] text-[#66758A]">
                            {r.holdings_count} stocks &bull; {r.rebalance_frequency.replace(/_/g, " ")} &bull;{" "}
                            {new Date(r.created_at).toLocaleDateString("en-IN")}
                          </div>
                        </td>
                        <td className="px-3 py-3 tabular-nums text-[#4A5568]">
                          {r.effective_start_date || r.requested_start_date} &rarr;{" "}
                          {r.effective_end_date || r.requested_end_date}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold tabular-nums">
                          ₹{Math.round(r.initial_capital).toLocaleString("en-IN")}
                        </td>
                        <td
                          className={`px-3 py-3 text-right font-bold tabular-nums ${
                            (r.portfolio_return_pct ?? 0) >= 0 ? "text-[#166534]" : "text-[#B91C1C]"
                          }`}
                        >
                          {r.portfolio_return_pct !== null && r.portfolio_return_pct !== undefined
                            ? `${r.portfolio_return_pct >= 0 ? "+" : ""}${r.portfolio_return_pct.toFixed(2)}%`
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[#1D4ED8] font-semibold">
                          {r.nifty50_tri_return_pct !== null && r.nifty50_tri_return_pct !== undefined
                            ? `${r.nifty50_tri_return_pct >= 0 ? "+" : ""}${r.nifty50_tri_return_pct.toFixed(2)}%`
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[#B45309] font-semibold">
                          {r.nifty500_tri_return_pct !== null && r.nifty500_tri_return_pct !== undefined
                            ? `${r.nifty500_tri_return_pct >= 0 ? "+" : ""}${r.nifty500_tri_return_pct.toFixed(2)}%`
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-center">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                              r.status === "completed"
                                ? "bg-[#DCFCE7] text-[#166534]"
                                : r.status === "completed_with_warnings"
                                ? "bg-[#FEF3C7] text-[#92400E]"
                                : r.status === "failed"
                                ? "bg-[#FEE2E2] text-[#991B1B]"
                                : "bg-[#E2E8F0] text-[#334155]"
                            }`}
                          >
                            {r.status.replace(/_/g, " ")}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {isReady && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleOpenResults(r.backtest_id)}
                                  className="px-2.5 py-1 rounded-lg bg-[#142A3B] text-white text-[11px] font-bold cursor-pointer"
                                >
                                  View
                                </button>
                                <button
                                  type="button"
                                  onClick={() => exportBacktestFile(r.backtest_id, "pdf")}
                                  className="p-1.5 rounded-lg bg-[#F7F6F1] border border-[#E5E3DA] text-[#142A3B] cursor-pointer"
                                  title="Export PDF Report"
                                >
                                  <IconDownload className="w-3.5 h-3.5" />
                                </button>
                              </>
                            )}
                            <button
                              type="button"
                              onClick={() => handleDuplicateFromId(r.backtest_id)}
                              className="px-2 py-1 rounded-lg bg-[#F7F6F1] border border-[#E5E3DA] text-[#4A5568] text-[11px] font-semibold cursor-pointer"
                            >
                              Duplicate
                            </button>
                            {deleteConfirmId === r.backtest_id ? (
                              <button
                                type="button"
                                onClick={() => handleDeleteBacktest(r.backtest_id)}
                                className="px-2 py-1 rounded-lg bg-[#B91C1C] text-white text-[11px] font-bold cursor-pointer"
                              >
                                Confirm Delete
                              </button>
                            ) : (
                              <button
                                type="button"
                                onClick={() => setDeleteConfirmId(r.backtest_id)}
                                className="p-1.5 rounded-lg text-red-500 hover:bg-red-50 cursor-pointer"
                                title="Delete Backtest"
                              >
                                <IconTrash className="w-3.5 h-3.5" />
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
