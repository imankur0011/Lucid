"use client";

/**
 * Top-level backtesting workspace coordinating run history, new backtest setup, detailed results,
 * strategy baseline comparisons, and external broker host launch controls.
 */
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

/** Manages navigation between saved backtest runs, configuration wizard, results dashboard, and baselines. */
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
  const [loadingList, setLoadingList] = useState(true);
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
  const openResultsReqIdRef = React.useRef(0);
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

  // Loads the user's saved historical backtest runs from the backend API.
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
      .catch((err) => {
        if (active) setErrorMsg(err instanceof Error ? err.message : "Unable to load saved backtests");
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => {
      active = false;
    };
  }, []);

  /** Fetches results, equity curve, trades, and contributions for a run in parallel and opens results view. */
  const handleOpenResults = async (backtestId: string) => {
    const reqId = ++openResultsReqIdRef.current;
    setLoadingResults(true);
    setErrorMsg(null);
    try {
      const [res, curve, tr, ct] = await Promise.all([
        fetchBacktestResults(backtestId),
        fetchBacktestEquityCurve(backtestId),
        fetchBacktestTrades(backtestId),
        fetchBacktestContributions(backtestId),
      ]);
      if (reqId !== openResultsReqIdRef.current) return;
      setActiveResults(res);
      setActivePoints(curve.points || []);
      setActiveTrades(tr.trades || []);
      setActiveContribs(ct.contributions || []);
      setActiveSectorContribs(ct.sector_contributions || []);
      setSubView("results");
    } catch (err: unknown) {
      if (reqId !== openResultsReqIdRef.current) return;
      setErrorMsg(err instanceof Error ? err.message : "Failed to load backtest details");
    } finally {
      if (reqId === openResultsReqIdRef.current) setLoadingResults(false);
    }
  };

  /** Fetches an existing run's configuration and pre-populates the wizard to duplicate or change rebalance frequency. */
  const handleDuplicateFromId = async (backtestId: string, overrideRebalanceFreq?: string) => {
    setErrorMsg(null);
    try {
      const st = await fetchBacktestStatus(backtestId);
      const nextFreq = overrideRebalanceFreq || st.rebalance_frequency || "monthly";
      setDuplicateConfig({
        title: overrideRebalanceFreq
          ? `${String(st.title || "Backtest")} (${overrideRebalanceFreq.replace(/_/g, " ")})`
          : `${String(st.title || "Backtest")} (Copy)`,
        backtest_mode: st.backtest_mode,
        source_type: st.source_type,
        portfolio_id: st.portfolio_id,
        portfolio_version_id: st.portfolio_version_id,
        pit_universe_code: st.pit_universe_code,
        style_benchmark_code: st.style_benchmark_code,
        regime_tilt_enabled: st.regime_tilt_enabled,
        risk_category: st.risk_category,
        mode_b_max_holdings: st.mode_b_max_holdings,
        holdings: st.input_composition || [],
        initial_capital: st.initial_capital || 100000,
        cash_reserve_pct: st.cash_reserve_pct,
        allocation_method: st.allocation_method || "custom",
        rebalance_frequency: nextFreq,
        drift_threshold_pct: st.drift_threshold_pct,
        dividend_handling: st.dividend_handling,
        start_date: st.requested_start_date,
        end_date: st.requested_end_date,
        include_transaction_costs: st.include_transaction_costs,
        broker_profile_id: st.broker_profile_id,
        custom_brokerage_pct: st.custom_brokerage_pct,
        custom_brokerage_flat: st.custom_brokerage_flat,
        slippage_bps: st.slippage_bps,
        include_dp_charges: st.include_dp_charges,
        dp_account_type: st.dp_account_type,
        custom_dp_charge: st.custom_dp_charge,
      });
      setActivePreload(null);
      setSubView("configure");
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to duplicate configuration");
    }
  };

  /** Deletes a saved backtest run, clears it if currently open, and refreshes the run history list. */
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
      {/* Top Mode Switcher Strip (Executive Deep Navy Command Band) */}
      {subView !== "configure" && subView !== "results" && (
        <div className="lucid-navy-hero p-6 sm:p-8 rounded-[1.5rem] flex flex-wrap items-center justify-between gap-5">
          <div className="relative z-10 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-[#7FD4B5]">
                Historical Portfolio Evaluation
              </span>
              <span className="text-white/30" aria-hidden="true">&bull;</span>
              <span className="text-xs font-medium text-white/70">Rolling 5-Year NSE/BSE &amp; Official Nifty TRI</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-editorial text-white flex items-center gap-2.5">
              <IconTrendingUp className="w-6 h-6 text-[#7FD4B5]" />
              <span>Backtesting</span>
            </h1>
            <p className="text-xs sm:text-sm text-white/75 max-w-2xl leading-relaxed">
              Evaluate any portfolio created by Lucid (or upload custom NSE/BSE baskets) over historical periods up to 5 years and compare growth, drawdowns, and risk-adjusted returns simultaneously against Nifty 50 TRI and Nifty 500 TRI.
            </p>
          </div>

          <div className="relative z-10 flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => {
                setDuplicateConfig(null);
                setActivePreload(preloadPortfolio || null);
                setSubView("configure");
              }}
              className="h-10 px-4 rounded-xl bg-[#347864] hover:bg-[#285C4D] text-white text-xs sm:text-sm font-bold inline-flex items-center gap-1.5 cursor-pointer border border-[#5CC4A1]/30 btn-fiduciary whitespace-nowrap"
            >
              <IconPlus className="w-4 h-4" />
              <span>Start New Backtest</span>
            </button>
            <button
              type="button"
              onClick={() => openInExternalBroker(null)}
              className="h-10 px-3.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs font-bold cursor-pointer inline-flex items-center gap-1.5 whitespace-nowrap btn-fiduciary"
              title="Open standalone external Broker Backtest Terminal on separate host (127.0.0.1:4000)"
            >
              <span>External Broker Host (127.0.0.1:4000)</span>
              <span aria-hidden="true">↗</span>
            </button>
            <button
              type="button"
              onClick={() => setSubView(subView === "strategy_baseline" ? "overview" : "strategy_baseline")}
              className={`h-10 px-3.5 rounded-xl text-xs font-bold border cursor-pointer whitespace-nowrap btn-fiduciary ${
                subView === "strategy_baseline"
                  ? "bg-white text-[#142A3B] border-white"
                  : "bg-white/8 text-white border-white/20 hover:bg-white/15"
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
          key={activeResults.backtest_id}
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
        <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-[#142A3B]">Saved Backtests ({runs.length})</h2>
            {loadingResults && <span className="text-xs font-bold text-[#285C4D]">Loading backtest results...</span>}
          </div>

          {loadingList && runs.length === 0 ? (
            <div className="py-10 text-center text-xs text-[#526277]">Loading backtest history...</div>
          ) : runs.length === 0 ? (
            <div className="py-12 text-center space-y-3 bg-[#FAF9F5] rounded-xl border border-dashed border-[#CBD5E1]">
              <p className="text-sm font-bold text-[#142A3B]">No historical backtests saved yet</p>
              <p className="text-xs text-[#526277] max-w-md mx-auto">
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
                <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[11px] font-bold border-b border-[#E3E0D6]">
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
                          <div className="text-[10px] text-[#526277]">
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
                        <td className="px-3 py-3 text-right tabular-nums text-[#1E4B7A] font-semibold">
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
                                  onClick={() =>
                                    exportBacktestFile(r.backtest_id, "pdf").catch((err) =>
                                      setErrorMsg(
                                        err instanceof Error ? err.message : "Failed to export PDF report."
                                      )
                                    )
                                  }
                                  className="p-1.5 rounded-lg bg-[#F7F6F1] border border-[#E3E0D6] text-[#142A3B] cursor-pointer"
                                  title="Export PDF Report"
                                >
                                  <IconDownload className="w-3.5 h-3.5" />
                                </button>
                              </>
                            )}
                            <button
                              type="button"
                              onClick={() => handleDuplicateFromId(r.backtest_id)}
                              className="px-2 py-1 rounded-lg bg-[#F7F6F1] border border-[#E3E0D6] text-[#4A5568] text-[11px] font-semibold cursor-pointer"
                            >
                              Duplicate
                            </button>
                            {deleteConfirmId === r.backtest_id ? (
                              <span className="inline-flex items-center gap-1">
                                <button
                                  type="button"
                                  onClick={() => handleDeleteBacktest(r.backtest_id)}
                                  className="px-2 py-1 rounded-lg bg-[#B91C1C] text-white text-[11px] font-bold cursor-pointer"
                                >
                                  Confirm Delete
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setDeleteConfirmId(null)}
                                  className="px-2 py-1 rounded-lg bg-[#F7F6F1] border border-[#E3E0D6] text-[#4A5568] text-[11px] font-semibold cursor-pointer"
                                >
                                  Cancel
                                </button>
                              </span>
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
