"use client";

/**
 * Primary portfolio holdings dashboard displaying allocation charts, KPI summary, version switcher,
 * drift monitoring, alternative strategies, corporate risk alerts, order exports, and broker handoff.
 */
import React, { useState, useRef, useEffect } from "react";
import {
  PortfolioVersion,
  PortfolioSummary,
  exportPortfolioOrders,
  fetchPortfolioVersion,
  fetchPortfolioMonitoring,
  checkPortfolioDriftAndTrigger,
  fetchPortfolioAlternatives,
  adoptPortfolioAlternative,
  fetchPortfolioChangeLog,
  fetchCorporateRiskAlerts,
  triggerCorporateNewsRiskScan,
  safeExternalHref,
  PortfolioMonitoringResponse,
  RebalancePreviewResponse,
  PortfolioAlternativesResponse,
  AlternativeScenarioVariant,
  NarratedChangeLogEntry,
  CorporateRiskScanResponse,
} from "../lib/api";
import { AllocationVisualizer } from "./AllocationVisualizer";
import {
  IconChartBar,
  IconCompare,
  IconChevronDown,
  IconChevronUp,
  IconLightbulb,
  IconShield,
  IconDownload,
  IconClipboard,
  IconCheck,
  IconArrowUpRight,
  IconTrash,
  IconRefresh,
  IconTrendingUp,
} from "./icons";
import { DeletePortfolioModal } from "./DeletePortfolioModal";
import { RebalancePreviewModal } from "./RebalancePreviewModal";
import {
  downloadBrokerBasketJson,
  openInExternalBroker,
} from "../lib/brokerHandoff";

interface HoldingsViewProps {
  portfolio: PortfolioVersion | null;
  allPortfolios: PortfolioSummary[];
  onSelectVersion: (version: PortfolioVersion) => void;
  onOpenCompareModal: () => void;
  onGoToGenerator: () => void;
  onAskAboutStock?: (symbol: string) => void;
  onViewReasoning?: (symbol?: string) => void;
  onPortfolioDeleted?: () => void;
  onOpenStockWhy?: (symbol: string, companyName?: string) => void;
  onPortfolioUpdated?: (version: PortfolioVersion) => void;
  onViewBenchmarks?: () => void;
}

/** Renders the active portfolio overview, interactive holdings table, monitoring widgets, and action modals. */
export function HoldingsView({
  portfolio,
  allPortfolios,
  onSelectVersion,
  onOpenCompareModal,
  onGoToGenerator,
  onAskAboutStock,
  onViewReasoning,
  onPortfolioDeleted,
  onOpenStockWhy,
  onPortfolioUpdated,
  onViewBenchmarks,
}: HoldingsViewProps) {
  const currentVersionKey = `${portfolio?.portfolio_id ?? ""}:${portfolio?.portfolio_version_id ?? ""}`;
  const [expandedState, setExpandedState] = useState<{ ownerKey: string; symbol: string | null }>({
    ownerKey: "",
    symbol: null,
  });
  const expandedSymbol = expandedState.ownerKey === currentVersionKey ? expandedState.symbol : null;
  const [isExportMenuOpen, setIsExportMenuOpen] = useState(false);
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  const [copiedState, setCopiedState] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [switchingVersion, setSwitchingVersion] = useState(false);

  const exportMenuRef = useRef<HTMLDivElement>(null);

  const [monitoringState, setMonitoringState] = useState<{
    ownerKey: string;
    data: PortfolioMonitoringResponse | null;
  }>({ ownerKey: "", data: null });
  const monitoringData = monitoringState.ownerKey === currentVersionKey ? monitoringState.data : null;
  const [rebalancePreview, setRebalancePreview] =
    useState<RebalancePreviewResponse | null>(null);
  const [isRebalanceModalOpen, setIsRebalanceModalOpen] = useState(false);
  const [rebalanceChecking, setRebalanceChecking] = useState(false);

  // FR-D03 Alternative Scenarios, FR-D07 Narrated Change Log, FR-D08 Corporate Risk Radar
  const [altState, setAltState] = useState<{
    ownerKey: string;
    data: PortfolioAlternativesResponse | null;
    refreshRound: number;
    seenSymbols: string[];
    expandedKeys: Record<string, boolean>;
  }>({
    ownerKey: "",
    data: null,
    refreshRound: 0,
    seenSymbols: [],
    expandedKeys: {},
  });
  const isAltStateCurrent = altState.ownerKey === currentVersionKey;
  const alternativesData = isAltStateCurrent ? altState.data : null;
  const altRefreshRound = isAltStateCurrent ? altState.refreshRound : 0;
  const seenAltSymbols = isAltStateCurrent ? altState.seenSymbols : [];
  const expandedAltKeys = isAltStateCurrent ? altState.expandedKeys : {};
  const [alternativesLoading, setAlternativesLoading] = useState(false);
  const [adoptingKey, setAdoptingKey] = useState<string | null>(null);
  const [changeLogState, setChangeLogState] = useState<{
    ownerKey: string;
    entries: NarratedChangeLogEntry[];
  }>({ ownerKey: "", entries: [] });
  const changeLogEntries = changeLogState.ownerKey === currentVersionKey ? changeLogState.entries : [];
  const [riskScanState, setRiskScanState] = useState<{
    ownerKey: string;
    data: CorporateRiskScanResponse | null;
  }>({ ownerKey: "", data: null });
  const riskScan = riskScanState.ownerKey === currentVersionKey ? riskScanState.data : null;
  const [scanningRisks, setScanningRisks] = useState(false);
  const [showLiveFeedDetails, setShowLiveFeedDetails] = useState(false);
  const [showMarketWideAlerts, setShowMarketWideAlerts] = useState(true);
  const [activeInsightTab, setActiveInsightTab] = useState<
    "alternatives" | "changelog" | "risks"
  >("alternatives");

  const holdingSymbolsKey = (
    portfolio?.holdings?.map((h) => h.symbol).filter(Boolean) || []
  ).join(",");

  useEffect(() => {
    if (!portfolio?.portfolio_id) return;
    const ownerKey = `${portfolio.portfolio_id}:${portfolio.portfolio_version_id ?? ""}`;
    let isSubscribed = true;
    fetchPortfolioMonitoring(portfolio.portfolio_id)
      .then((data) => {
        if (isSubscribed && data) {
          setMonitoringState({ ownerKey, data });
        }
      })
      .catch((err) => console.debug("Monitoring fetch error:", err));

    fetchPortfolioChangeLog(portfolio.portfolio_id)
      .then((res) => {
        if (isSubscribed && res?.entries) setChangeLogState({ ownerKey, entries: res.entries });
      })
      .catch(() => {});

    const syms = holdingSymbolsKey ? holdingSymbolsKey.split(",") : [];
    fetchCorporateRiskAlerts(syms, false)
      .then((res) => {
        if (isSubscribed && res) setRiskScanState({ ownerKey, data: res });
      })
      .catch(() => {});

    return () => {
      isSubscribed = false;
    };
  }, [
    portfolio?.portfolio_id,
    portfolio?.portfolio_version_id,
    holdingSymbolsKey,
  ]);

  const handleLoadAlternatives = async (
    mode: "initial" | "refresh" | "more" = "initial",
  ) => {
    if (!portfolio?.portfolio_id || alternativesLoading) return;
    const requestOwnerKey = currentVersionKey;
    setAlternativesLoading(true);
    try {
      const isReset = mode === "initial";
      const nextRound = isReset ? 0 : altRefreshRound + 1;
      const existingAlts = alternativesData?.alternatives || [];

      const excludeStrategies = isReset
        ? []
        : Array.from(new Set(existingAlts.map((a) => a.strategy_key)));

      // Collect top picks from current cards so subsequent retries explore fresh stocks
      const currentTopSymbols = existingAlts.flatMap((a) =>
        a.holdings.slice(0, 3).map((h) => h.symbol),
      );
      const excludeSymbols = isReset
        ? []
        : Array.from(new Set([...seenAltSymbols, ...currentTopSymbols])).slice(
            -36,
          );

      const res = await fetchPortfolioAlternatives(portfolio.portfolio_id, {
        refreshRound: nextRound,
        excludeStrategies,
        excludeSymbols,
        dynamic: nextRound > 0,
      });

      if (res) {
        setAltState((prev) => {
          const prevAlts =
            mode === "more" && prev.ownerKey === requestOwnerKey && prev.data
              ? prev.data.alternatives
              : [];
          return {
            ownerKey: requestOwnerKey,
            data:
              mode === "more" && prevAlts.length > 0
                ? { ...res, alternatives: [...prevAlts, ...res.alternatives] }
                : res,
            refreshRound: nextRound,
            seenSymbols: excludeSymbols,
            expandedKeys:
              mode === "more" && prev.ownerKey === requestOwnerKey
                ? prev.expandedKeys
                : {},
          };
        });
      }
    } catch (err) {
      console.debug("Failed to load alternatives:", err);
    } finally {
      setAlternativesLoading(false);
    }
  };

  /** Persists a chosen alternative strategy variant as a new portfolio version and resets cached alternatives. */
  const handleAdoptAlternative = async (alt: AlternativeScenarioVariant) => {
    if (!portfolio?.portfolio_id || adoptingKey) return;
    setAdoptingKey(alt.strategy_key);
    try {
      const newVer = await adoptPortfolioAlternative(
        portfolio.portfolio_id,
        alt.strategy_key,
        {
          refreshRound: alt.parameters_used?.refresh_round ?? 0,
          excludeSymbols: alt.parameters_used?.effective_exclude_symbols ?? [],
        },
      );
      onSelectVersion(newVer);
      onPortfolioUpdated?.(newVer);
      setAltState({
        ownerKey: "",
        data: null,
        refreshRound: 0,
        seenSymbols: [],
        expandedKeys: {},
      });
    } catch (err) {
      console.error("Failed to adopt alternative:", err);
    } finally {
      setAdoptingKey(null);
    }
  };

  /** Triggers an on-demand live corporate news risk scan for the active portfolio's stock symbols. */
  const handleTriggerLiveRiskScan = async () => {
    const requestOwnerKey = currentVersionKey;
    setScanningRisks(true);
    try {
      const syms = holdingSymbolsKey ? holdingSymbolsKey.split(",") : [];
      const res = await triggerCorporateNewsRiskScan(true, syms);
      if (res) {
        setRiskScanState({ ownerKey: requestOwnerKey, data: res });
        setShowLiveFeedDetails(true);
      }
    } catch (err) {
      console.debug("News risk scan note:", err);
    } finally {
      setScanningRisks(false);
    }
  };

  /** Evaluates portfolio drift, opens the rebalance preview modal, and refreshes monitoring telemetry. */
  const handleCheckDriftAndRebalance = async () => {
    if (!portfolio?.portfolio_id) return;
    const requestOwnerKey = currentVersionKey;
    setRebalancePreview(null);
    setRebalanceChecking(true);
    setIsRebalanceModalOpen(true);
    try {
      const res = await checkPortfolioDriftAndTrigger(portfolio.portfolio_id);
      setRebalancePreview(res);
      const updatedMon = await fetchPortfolioMonitoring(portfolio.portfolio_id);
      if (updatedMon) setMonitoringState({ ownerKey: requestOwnerKey, data: updatedMon });
    } catch (err) {
      console.error("Failed to check drift and rebalance:", err);
      setRebalancePreview(null);
    } finally {
      setRebalanceChecking(false);
    }
  };

  useEffect(() => {
    // Closes the portfolio switcher dropdown when the user clicks outside it.
    function handleClickOutside(event: MouseEvent) {
      if (
        exportMenuRef.current &&
        !exportMenuRef.current.contains(event.target as Node)
      ) {
        setIsExportMenuOpen(false);
      }
    }
    if (isExportMenuOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isExportMenuOpen]);

  if (!portfolio) {
    return (
      <div className="p-12 text-center rounded-2xl bg-white border border-[#E3E0D6] shadow-sm max-w-xl mx-auto my-8">
        <div className="w-12 h-12 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] text-[#526277] flex items-center justify-center mx-auto mb-3">
          <IconChartBar className="w-6 h-6 text-[#142A3B]" />
        </div>
        <h3 className="text-lg font-bold text-[#142A3B] mb-2">
          No Portfolio Generated Yet
        </h3>
        <p className="text-xs text-[#526277] mb-5 leading-relaxed">
          Configure capital, investment horizon, and sector exclusions in the
          Generator to create your first mathematically optimized equity
          allocation.
        </p>
        <button
          onClick={onGoToGenerator}
          type="button"
          className="px-5 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white font-semibold text-xs transition-all shadow-sm cursor-pointer"
        >
          Go to Portfolio Generator
        </button>
      </div>
    );
  }

  // Calculate actual invested capital in whole shares
  const actualInvestedCapital = portfolio.holdings.reduce(
    (acc, h) =>
      acc + Number(h.shares_quantity || 0) * Number(h.latest_price || 0),
    0,
  );
  const totalBudget = Number(portfolio.investment_amount) || 0;
  // Liquid cash reserve remaining due to integer rounding
  const unallocatedCash = Math.max(0, totalBudget - actualInvestedCapital);

  // Sharpe ratio using the backend's 7.0% risk-free rate proxy (N/A if inputs are missing)
  const sharpeRatio =
    portfolio.expected_return_pct != null &&
    portfolio.expected_volatility_pct != null &&
    portfolio.expected_volatility_pct > 0
      ? ((portfolio.expected_return_pct - 7.0) / portfolio.expected_volatility_pct).toFixed(2)
      : "N/A";

  /** Expands or collapses the inline detail drawer for the clicked holding symbol. */
  const toggleExpand = (symbol: string) => {
    setExpandedState((prev) => ({
      ownerKey: currentVersionKey,
      symbol: prev.ownerKey === currentVersionKey && prev.symbol === symbol ? null : symbol,
    }));
  };

  /** Exports portfolio trade orders as a standard or Zerodha-formatted CSV file download. */
  const handleDownloadCSV = async (format: "csv" | "zerodha_csv") => {
    if (!portfolio) return;
    setExporting(true);
    try {
      const csvData = await exportPortfolioOrders(
        portfolio.portfolio_id,
        portfolio.portfolio_version_id,
        format,
      );
      if (typeof csvData === "string") {
        const blob = new Blob([csvData], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.setAttribute(
          "download",
          `lucid_orders_v${portfolio.version_number}_${format}.csv`,
        );
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
      }
    } catch (err) {
      console.error("Failed to export orders:", err);
    } finally {
      setExporting(false);
      setIsExportMenuOpen(false);
    }
  };

  /** Formats the active portfolio's whole-share buy orders as plain text and copies them to the clipboard. */
  const handleCopyOrderSlip = () => {
    if (!portfolio) return;
    const lines = [
      `LUCID EXECUTION ORDER BASKET (Version #${portfolio.version_number})`,
      `Capital: ₹${Number(portfolio.investment_amount).toLocaleString("en-IN")} | Risk Category: ${portfolio.risk_category.toUpperCase()}`,
      `Generated: ${new Date(portfolio.generated_at).toLocaleDateString("en-IN")}`,
      `----------------------------------------------------------------------`,
      ...portfolio.holdings
        .filter((h) => h.shares_quantity > 0)
        .map(
          (h) =>
            `${h.symbol.padEnd(12)} | BUY ${String(h.shares_quantity).padStart(4)} sh @ ₹${Number(h.latest_price).toFixed(2).padStart(8)} = ₹${Number(h.target_amount).toLocaleString("en-IN").padStart(10)} (${h.target_weight_pct.toFixed(1)}%) [${h.sector_name}]`,
        ),
      `----------------------------------------------------------------------`,
      `Cash Reserve: ₹${Math.round(unallocatedCash).toLocaleString("en-IN")}`,
    ];
    navigator.clipboard.writeText(lines.join("\n"));
    setCopiedState(true);
    setTimeout(() => setCopiedState(false), 2500);
    setIsExportMenuOpen(false);
  };

  const activePortfolioSummary = allPortfolios.find(
    (p) => p.portfolio_id === portfolio.portfolio_id,
  );
  const versionHistory = activePortfolioSummary?.version_history || [];

  /** Fetches the full payload for a selected historical portfolio version and activates it in view. */
  const handleVersionChange = async (versionId: string) => {
    if (!portfolio?.portfolio_id || versionId === portfolio.portfolio_version_id) return;
    setSwitchingVersion(true);
    try {
      const fullVer = await fetchPortfolioVersion(portfolio.portfolio_id, versionId);
      onSelectVersion(fullVer);
    } catch (err) {
      console.error("Failed to switch portfolio version:", err);
    } finally {
      setSwitchingVersion(false);
    }
  };

  return (
    <div className="space-y-8">
      {/* Executive Deep Navy Portfolio Command Band (dropdown-safe outer container) */}
      <div className="relative rounded-[1.5rem] bg-[#142A3B] p-6 sm:p-8 text-white shadow-lg">
        <div className="lucid-navy-hero absolute inset-0 rounded-[1.5rem] pointer-events-none" aria-hidden="true" />

        <div className="relative z-10 space-y-6">
          {/* Top Row: Eyebrow/Switcher + Target Capital */}
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-5">
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-bold text-[#7FD4B5] uppercase tracking-[0.14em]">
                  Portfolio Command Center
                </span>
                <span className="text-white/30" aria-hidden="true">&bull;</span>
                {allPortfolios.length > 1 ? (
                  <label className="inline-flex items-center gap-1.5 text-xs text-white/80">
                    <span className="font-semibold">Portfolio:</span>
                    <select
                      aria-label="Select Active Portfolio"
                      data-testid="portfolio-selector"
                      value={portfolio.portfolio_id}
                      onChange={(e) => {
                        const chosen = allPortfolios.find(
                          (p) => p.portfolio_id === e.target.value,
                        );
                        if (chosen?.latest_version) {
                          onSelectVersion(chosen.latest_version);
                        }
                      }}
                      className="text-xs border border-white/25 rounded-md px-2 py-0.5 bg-[#0F2030] text-white font-bold cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#5CC4A1]"
                    >
                      {allPortfolios.map((p) => {
                        const lv = p.latest_version;
                        const cap = lv?.investment_amount
                          ? `₹${Math.round(Number(lv.investment_amount)).toLocaleString("en-IN")}`
                          : "";
                        const vc = p.versions_count || p.version_history?.length || 1;
                        return lv ? (
                          <option key={p.portfolio_id} value={p.portfolio_id} className="bg-[#0F2030] text-white">
                            {p.portfolio_name} ({vc}v{cap ? ` • ${cap}` : ""})
                          </option>
                        ) : null;
                      })}
                    </select>
                    <span className="text-[11px] text-white/60 font-medium">
                      ({allPortfolios.length} saved)
                    </span>
                  </label>
                ) : (
                  <span className="text-xs sm:text-sm text-white/75 font-medium">
                    {activePortfolioSummary?.portfolio_name || "Balanced by design"}
                  </span>
                )}
              </div>

              <h1 className="text-3xl sm:text-4xl font-editorial text-white tracking-[-0.02em]">
                Your Money, in Perspective
              </h1>

              <div className="flex flex-wrap items-center gap-2">
                <span className="px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-[#5CC4A1]/20 text-[#86E0BE] border border-[#5CC4A1]/30">
                  {portfolio.validation_status.toUpperCase()}
                </span>
                <span className="px-2.5 py-0.5 rounded-md text-[11px] font-bold bg-white/10 text-white border border-white/20 uppercase">
                  {portfolio.risk_category.replace("_", " ")}
                </span>
                {versionHistory.length > 1 ? (
                  <select
                    aria-label="Select Portfolio Version"
                    data-testid="version-selector"
                    disabled={switchingVersion}
                    value={portfolio.portfolio_version_id}
                    onChange={(e) => handleVersionChange(e.target.value)}
                    className="text-[11px] border border-white/25 rounded-md px-2 py-0.5 bg-[#0F2030] text-white font-bold cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#5CC4A1] disabled:opacity-60"
                    title="Switch between saved historical versions of this portfolio"
                  >
                    {versionHistory.map((vh) => (
                      <option key={vh.portfolio_version_id} value={vh.portfolio_version_id} className="bg-[#0F2030] text-white">
                        Version #{vh.version_number}
                        {vh.risk_category ? ` • ${vh.risk_category.replace(/_/g, " ").toUpperCase()}` : ""}
                        {` • ₹${Math.round(Number(vh.investment_amount || 0)).toLocaleString("en-IN")}`}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="px-2.5 py-0.5 rounded-md text-[11px] font-semibold bg-white/10 text-white/85 border border-white/15">
                    Version #{portfolio.version_number}
                  </span>
                )}
                {switchingVersion && (
                  <span className="text-xs text-[#7FD4B5] font-semibold">
                    Loading version...
                  </span>
                )}
                {monitoringData && (
                  <span
                    className={`px-2.5 py-0.5 rounded-md text-[11px] font-bold border ${
                      monitoringData.health_status === "HEALTHY" ||
                      monitoringData.health_status === "OPTIMAL"
                        ? "bg-[#5CC4A1]/20 text-[#A7E6CE] border-[#5CC4A1]/35"
                        : monitoringData.health_status === "MILD_DRIFT"
                          ? "bg-[#F59E0B]/20 text-[#FDE68A] border-[#F59E0B]/35"
                          : "bg-[#EF4444]/20 text-[#FECACA] border-[#EF4444]/35"
                    }`}
                  >
                    {monitoringData.health_status === "HEALTHY" ||
                    monitoringData.health_status === "OPTIMAL"
                      ? "Optimal Alignment (Drift < 5%)"
                      : monitoringData.health_status === "MILD_DRIFT"
                        ? "Mild Drift Detected"
                        : "Rebalancing Recommended"}
                  </span>
                )}
                {monitoringData?.data_freshness && (
                  <span
                    className="px-2.5 py-0.5 rounded-md text-[11px] font-semibold bg-white/8 text-white/80 border border-white/15"
                    title={`${monitoringData.data_freshness.market_session_label} • Checked ${monitoringData.data_freshness.ist_timestamp} • ${monitoringData.data_freshness.source_label}`}
                  >
                    {monitoringData.data_freshness.badge_label}
                  </span>
                )}
              </div>

              <p className="text-xs sm:text-sm text-white/65">
                A clearer view of risk, diversification, and trade-offs &bull; Generated{" "}
                {new Date(portfolio.generated_at).toLocaleString("en-IN", {
                  dateStyle: "medium",
                  timeStyle: "short",
                })}
              </p>
            </div>

            <div className="text-left lg:text-right shrink-0 bg-white/[0.06] border border-white/12 rounded-2xl px-5 py-4">
              <div className="text-[11px] uppercase tracking-[0.12em] text-white/65 font-bold">
                Target Capital
              </div>
              <div className="text-3xl sm:text-4xl font-editorial font-medium text-white tabular-nums leading-tight mt-0.5">
                ₹{Number(portfolio.investment_amount).toLocaleString("en-IN")}
              </div>
              {unallocatedCash > 0 && (
                <div className="text-xs text-[#7FD4B5] font-semibold tabular-nums mt-1">
                  Cash Reserve: ₹
                  {Math.round(unallocatedCash).toLocaleString("en-IN")}
                </div>
              )}
            </div>
          </div>

          {/* Bottom Hairline Toolbar inside Navy Command Band */}
          <div className="pt-4 border-t border-white/12 flex flex-wrap items-center gap-2">
            {/* Export Order Basket Dropdown */}
            <div className="relative" ref={exportMenuRef}>
              <button
                onClick={() => setIsExportMenuOpen(!isExportMenuOpen)}
                type="button"
                className="h-9 sm:h-10 px-3.5 rounded-xl bg-[#347864] hover:bg-[#285C4D] border border-[#5CC4A1]/30 text-white text-xs sm:text-sm font-bold inline-flex items-center gap-1.5 transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
                title="Export order basket for broker trade placement"
                aria-expanded={isExportMenuOpen}
              >
                <IconDownload className="w-4 h-4 text-white shrink-0" />
                <span>Export Basket</span>
                <IconChevronDown
                  className={`w-3.5 h-3.5 transition-transform shrink-0 ${isExportMenuOpen ? "rotate-180" : ""}`}
                />
              </button>

              {isExportMenuOpen && (
                <div className="absolute left-0 mt-2 w-72 max-w-[calc(100vw-3rem)] rounded-xl bg-white border border-[#E3E0D6] shadow-lg p-2 z-30 animate-fadeIn space-y-1">
                  <div className="px-3 py-1.5 text-xs font-bold uppercase tracking-wider text-[#526277] border-b border-[#E3E0D6]">
                    Execution Order Options
                  </div>

                  <button
                    onClick={() => handleDownloadCSV("csv")}
                    disabled={exporting}
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm font-semibold text-[#142A3B] hover:bg-[#F7F6F1] rounded-lg flex items-center gap-2.5 transition-colors cursor-pointer"
                  >
                    <IconDownload className="w-4 h-4 text-[#285C4D]" />
                    <div>
                      <div>Download Standard CSV</div>
                      <div className="text-xs text-[#526277] font-normal">
                        Full order slip with sectors &amp; cash
                      </div>
                    </div>
                  </button>

                  <button
                    onClick={() => handleDownloadCSV("zerodha_csv")}
                    disabled={exporting}
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm font-semibold text-[#142A3B] hover:bg-[#F7F6F1] rounded-lg flex items-center gap-2.5 transition-colors cursor-pointer"
                  >
                    <IconDownload className="w-4 h-4 text-[#1E4B7A]" />
                    <div>
                      <div>Zerodha Kite Basket CSV</div>
                      <div className="text-xs text-[#526277] font-normal">
                        Direct import for Zerodha baskets
                      </div>
                    </div>
                  </button>

                  <button
                    onClick={handleCopyOrderSlip}
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm font-semibold text-[#142A3B] hover:bg-[#F7F6F1] rounded-lg flex items-center gap-2.5 transition-colors cursor-pointer"
                  >
                    {copiedState ? (
                      <IconCheck className="w-4 h-4 text-[#166534]" />
                    ) : (
                      <IconClipboard className="w-4 h-4 text-[#B45309]" />
                    )}
                    <div>
                      <div>
                        {copiedState ? "Order Slip Copied!" : "Copy Order Slip"}
                      </div>
                      <div className="text-xs text-[#526277] font-normal">
                        Formatted text for quick paste
                      </div>
                    </div>
                  </button>

                  <button
                    onClick={() => {
                      downloadBrokerBasketJson(portfolio);
                      setIsExportMenuOpen(false);
                    }}
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm font-semibold text-[#142A3B] hover:bg-[#F7F6F1] rounded-lg flex items-center gap-2.5 transition-colors cursor-pointer"
                  >
                    <IconDownload className="w-4 h-4 text-[#059669]" />
                    <div>
                      <div>Download Broker JSON</div>
                      <div className="text-xs text-[#526277] font-normal">
                        Import into External Broker UI
                      </div>
                    </div>
                  </button>

                  <button
                    onClick={() => {
                      openInExternalBroker(portfolio);
                      setIsExportMenuOpen(false);
                    }}
                    type="button"
                    className="w-full text-left px-3 py-2 text-sm font-semibold text-[#065F46] bg-[#ECFDF5] hover:bg-[#D1FAE5] rounded-lg flex items-center gap-2.5 transition-colors cursor-pointer"
                  >
                    <IconArrowUpRight className="w-4 h-4 text-[#059669]" />
                    <div>
                      <div>Open in Broker Backtester</div>
                      <div className="text-xs text-[#047857] font-normal">
                        Launch on external host (127.0.0.1:4000)
                      </div>
                    </div>
                  </button>
                </div>
              )}
            </div>

            {/* Check Drift & Rebalance Trigger */}
            <button
              onClick={handleCheckDriftAndRebalance}
              disabled={rebalanceChecking}
              type="button"
              className="h-9 sm:h-10 px-3.5 rounded-xl bg-white text-[#142A3B] hover:bg-[#F7F6F1] disabled:opacity-60 text-xs sm:text-sm font-bold inline-flex items-center gap-1.5 transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
              title="Audit latest holding drift and preview whole-share rebalance trades"
            >
              <IconRefresh
                className={`w-4 h-4 shrink-0 ${rebalanceChecking ? "animate-spin text-[#285C4D]" : "text-[#285C4D]"}`}
              />
              <span>
                {rebalanceChecking ? "Auditing..." : "Drift & Rebalance"}
              </span>
            </button>

            {/* Compare Versions Trigger */}
            {allPortfolios.length > 0 && (
              <button
                onClick={onOpenCompareModal}
                type="button"
                className="h-9 sm:h-10 px-3.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs sm:text-sm font-bold inline-flex items-center gap-1.5 transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
                title="Compare saved portfolio versions"
              >
                <IconCompare className="w-4 h-4 text-[#7FD4B5] shrink-0" />
                <span>Compare</span>
              </button>
            )}

            {/* Backtest This Portfolio Trigger */}
            {onViewBenchmarks && (
              <button
                onClick={onViewBenchmarks}
                type="button"
                aria-label="Backtest this portfolio"
                className="h-9 sm:h-10 px-3.5 rounded-xl bg-[#5CC4A1]/18 hover:bg-[#5CC4A1]/28 border border-[#5CC4A1]/35 text-[#B4F0DA] text-xs sm:text-sm font-bold inline-flex items-center gap-1.5 transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
                title="Import this portfolio into historical backtesting vs Nifty 50 TRI & Nifty 500 TRI"
              >
                <IconTrendingUp className="w-4 h-4 text-[#7FD4B5] shrink-0" />
                <span>Backtest This Portfolio</span>
              </button>
            )}

            {/* Open on External Broker Host Trigger */}
            <button
              onClick={() => openInExternalBroker(portfolio)}
              type="button"
              data-testid="open-external-broker-btn"
              className="h-9 sm:h-10 px-3.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/20 text-white text-xs sm:text-sm font-bold inline-flex items-center gap-1.5 transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
              title="Send these Lucid stocks to the external Broker Backtest host (127.0.0.1:4000)"
            >
              <span>Broker Host</span>
              <IconArrowUpRight className="w-4 h-4 text-[#7FD4B5] shrink-0" />
            </button>

            {/* Delete Portfolio Trigger */}
            <button
              onClick={() => setIsDeleteModalOpen(true)}
              type="button"
              aria-label="Delete this portfolio"
              className="sm:ml-auto h-9 sm:h-10 px-3 rounded-xl bg-white/6 hover:bg-[#A91D1D]/25 border border-white/15 hover:border-[#F87171]/40 text-white/80 hover:text-[#FECACA] text-xs sm:text-sm font-semibold inline-flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap"
              title="Permanently delete this portfolio"
            >
              <IconTrash className="w-4 h-4 shrink-0" />
              <span className="hidden sm:inline">Delete</span>
            </button>
          </div>
        </div>
      </div>

      {/* Unified Architectural KPI Hairline Strip */}
      <div className="lucid-kpi-strip">
        <div className="grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 divide-x divide-[var(--border-light)]">
          <div className="p-5 sm:p-6 bg-white border-t-[3px] border-t-[#1E5645]">
            <div className="text-[11px] uppercase tracking-[0.08em] text-[#526277] font-bold">
              Expected Annual Return
            </div>
            <div className="text-2xl sm:text-3xl font-medium text-[#1E5645] mt-1.5 tabular-nums font-editorial">
              {portfolio.expected_return_pct != null
                ? `${portfolio.expected_return_pct.toFixed(2)}%`
                : "N/A"}
            </div>
            <div className="text-xs text-[#526277] mt-1">
              Weighted historical projection
            </div>
          </div>

          <div className="p-5 sm:p-6 bg-white border-t-[3px] border-t-[#8F570E]">
            <div className="text-[11px] uppercase tracking-[0.08em] text-[#526277] font-bold">
              Expected Volatility
            </div>
            <div className="text-2xl sm:text-3xl font-medium text-[#8F570E] mt-1.5 tabular-nums font-editorial">
              {portfolio.expected_volatility_pct != null
                ? `${portfolio.expected_volatility_pct.toFixed(2)}%`
                : "N/A"}
            </div>
            <div className="text-xs text-[#526277] mt-1">
              Annualized standard deviation
            </div>
          </div>

          <div className="p-5 sm:p-6 bg-white border-t-[3px] border-t-[#142A3B]">
            <div className="text-[11px] uppercase tracking-[0.08em] text-[#526277] font-bold">
              Sharpe Ratio
            </div>
            <div className="text-2xl sm:text-3xl font-medium text-[#142A3B] mt-1.5 tabular-nums font-editorial">
              {sharpeRatio}
            </div>
            <div className="text-xs text-[#526277] mt-1">
              Excess return over 7.0% Rf
            </div>
          </div>

          <div className="p-5 sm:p-6 bg-white border-t-[3px] border-t-[#1B6B6E]">
            <div className="text-[11px] uppercase tracking-[0.08em] text-[#526277] font-bold">
              Diversification Score
            </div>
            <div className="text-2xl sm:text-3xl font-medium text-[#1B6B6E] mt-1.5 tabular-nums font-editorial">
              {portfolio.diversification_score != null
                ? `${portfolio.diversification_score.toFixed(1)}/100`
                : "N/A"}
            </div>
            <div className="text-xs text-[#526277] mt-1">
              Herfindahl normalized index
            </div>
          </div>
        </div>
      </div>

      {/* Visual Asset Allocation Donut & Sector Bars */}
      <AllocationVisualizer
        holdings={portfolio.holdings}
        totalCapital={portfolio.investment_amount}
      />

      {/* Interactive AI Copilot Gateway */}
      {onAskAboutStock && (
        <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-white via-[#F7F6F1] to-[#ECF3F0] border border-[#E3E0D6] shadow-xs flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-[#285C4D] text-white flex items-center justify-center font-bold shadow-2xs flex-shrink-0">
              <IconLightbulb className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-[#142A3B] text-sm sm:text-base">
                  Have questions about this portfolio?
                </span>
                <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                  Live Copilot
                </span>
              </div>
              <p className="text-xs sm:text-sm text-[#4A5568] mt-0.5">
                Inspect stock selections, simulate macroeconomic shocks, or ask
                about risk guardrails.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
            {portfolio.holdings.slice(0, 2).map((h) => (
              <button
                key={h.symbol}
                type="button"
                onClick={() =>
                  onAskAboutStock(
                    `Why did you recommend ${h.symbol} for my portfolio?`,
                  )
                }
                className="text-xs px-3 py-1.5 rounded-lg bg-white hover:bg-[#F7F6F1] border border-[#E3E0D6] text-[#285C4D] font-semibold transition-colors cursor-pointer shadow-2xs"
              >
                Why {h.symbol}? &rarr;
              </button>
            ))}
            <button
              type="button"
              onClick={() =>
                onAskAboutStock(
                  "Can you explain how diversification protects my capital in this allocation?",
                )
              }
              className="text-xs px-3.5 py-1.5 rounded-lg bg-[#142A3B] hover:bg-[#0E1E2B] text-white font-bold transition-all cursor-pointer shadow-xs flex items-center gap-1.5"
            >
              <span>Ask AI Copilot</span>
              <IconArrowUpRight className="w-3.5 h-3.5 text-[#285C4D]" />
            </button>
          </div>
        </div>
      )}

      {/* Tabular Holdings List with Expandable Deep AI Theses */}
      <div className="rounded-2xl bg-white border border-[#E3E0D6] overflow-hidden shadow-sm">
        <div className="px-6 py-4 border-b border-[#E3E0D6] flex flex-col sm:flex-row justify-between items-start sm:items-center gap-2 bg-[#F7F6F1]">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-bold text-[#142A3B] text-base">
                Allocated Equities &amp; Investment Theses
              </h2>
              <span className="text-xs font-bold px-2.5 py-0.5 rounded bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                AI Fiduciary Reasoning (FR-D01)
              </span>
            </div>
            <p className="text-xs sm:text-sm text-[#4A5568] mt-1">
              Click any row or &ldquo;View Thesis&rdquo; to inspect
              multi-sentence AI reasoning, audited ratios, and risk roles.
            </p>
          </div>
          <span className="text-sm text-[#4A5568] font-medium bg-white px-3 py-1 rounded-md border border-[#E3E0D6]">
            {portfolio.holdings.length} Securities Selected
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-[#F7F6F1] text-[#4A5568] text-xs uppercase tracking-wider border-b border-[#E3E0D6]">
              <tr>
                <th className="px-5 py-3.5 font-bold">Instrument</th>
                <th className="px-4 py-3.5 font-bold">Sector</th>
                <th className="px-4 py-3.5 font-bold text-right">
                  Target Weight
                </th>
                <th className="px-4 py-3.5 font-bold text-right">
                  Allocated Value
                </th>
                <th className="px-4 py-3.5 font-bold text-right">
                  Whole Shares
                </th>
                <th className="px-4 py-3.5 font-bold text-right">Price</th>
                <th className="px-5 py-3.5 font-bold text-center">
                  AI Rationale
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E3E0D6] text-[#142A3B]">
              {portfolio.holdings.map((h) => {
                const isExpanded = expandedSymbol === h.symbol;

                return (
                  <React.Fragment key={h.symbol}>
                    <tr
                      onClick={() => toggleExpand(h.symbol)}
                      className={`hover:bg-[#F7F6F1] transition-colors cursor-pointer ${
                        isExpanded ? "bg-[#F7F6F1]/70" : ""
                      }`}
                    >
                      <td className="px-5 py-4 font-bold text-[#142A3B]">
                        <div className="flex items-center gap-2.5">
                          <button
                            type="button"
                            aria-label={
                              isExpanded ? "Collapse thesis" : "Expand thesis"
                            }
                            className="p-1 rounded-md hover:bg-[#E3E0D6] text-[#526277] transition-colors"
                          >
                            {isExpanded ? (
                              <IconChevronUp className="w-4 h-4 text-[#285C4D]" />
                            ) : (
                              <IconChevronDown className="w-4 h-4 text-[#526277]" />
                            )}
                          </button>
                          <div className="flex flex-col">
                            <span className="text-sm font-extrabold">
                              {h.symbol}
                            </span>
                            <span className="text-xs font-normal text-[#4A5568]">
                              {h.security_name}
                            </span>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-4">
                        <span className="text-xs px-2.5 py-1 rounded-md bg-[#EFECE4] text-[#4A5568] border border-[#E3E0D6] font-medium whitespace-nowrap">
                          {h.sector_name}
                        </span>
                      </td>
                      <td className="px-4 py-4 text-right tabular-nums">
                        <div className="font-extrabold text-[#166534]">
                          {h.target_weight_pct.toFixed(2)}%
                        </div>
                        {(() => {
                          const mon = monitoringData?.holdings?.find(
                            (m) => m.symbol === h.symbol,
                          );
                          if (!mon) return null;
                          const isAligned =
                            Math.abs(mon.weight_drift_pct) <= 2.0;
                          const isMild = Math.abs(mon.weight_drift_pct) <= 5.0;
                          return (
                            <div
                              className="flex items-center justify-end gap-1 mt-0.5"
                              title={`Current weight: ${mon.current_weight_pct.toFixed(2)}%`}
                            >
                              <span className="text-[10px] text-[#526277]">
                                Cur: {mon.current_weight_pct.toFixed(1)}%
                              </span>
                              <span
                                className={`text-[9px] font-bold px-1 py-0.2 rounded ${
                                  isAligned
                                    ? "bg-[#DCFCE7] text-[#166534]"
                                    : isMild
                                      ? "bg-[#FEF9C3] text-[#854D0E]"
                                      : "bg-[#FEE2E2] text-[#991B1B]"
                                }`}
                              >
                                {mon.weight_drift_pct > 0 ? "+" : ""}
                                {mon.weight_drift_pct.toFixed(1)}%
                              </span>
                            </div>
                          );
                        })()}
                      </td>
                      <td className="px-4 py-4 font-semibold text-[#142A3B] tabular-nums text-right">
                        ₹
                        {Number(h.target_amount).toLocaleString("en-IN", {
                          minimumFractionDigits: 0,
                          maximumFractionDigits: 0,
                        })}
                      </td>
                      <td className="px-4 py-4 font-semibold text-[#142A3B] tabular-nums text-right">
                        {h.shares_quantity} sh
                      </td>
                      <td className="px-4 py-4 text-[#4A5568] tabular-nums text-right">
                        ₹
                        {Number(h.latest_price).toLocaleString("en-IN", {
                          minimumFractionDigits: 2,
                          maximumFractionDigits: 2,
                        })}
                      </td>
                      <td className="px-5 py-4 text-center">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleExpand(h.symbol);
                          }}
                          className={`text-xs px-2.5 py-1.5 rounded-lg border font-semibold transition-colors cursor-pointer inline-flex items-center gap-1.5 ${
                            isExpanded
                              ? "bg-[#285C4D] text-white border-[#285C4D]"
                              : "bg-[#ECF3F0] text-[#285C4D] border-[#C6D8D1] hover:bg-[#E2F0EA]"
                          }`}
                        >
                          <IconLightbulb className="w-3.5 h-3.5" />
                          <span>
                            {isExpanded ? "Hide Thesis" : "View AI Thesis"}
                          </span>
                        </button>
                      </td>
                    </tr>

                    {/* Expandable Deep AI Reasoning Drawer Row */}
                    {isExpanded && (
                      <tr className="bg-[#F7F6F1]/90 border-b border-[#E3E0D6]">
                        <td colSpan={7} className="px-6 py-5">
                          <div className="bg-white rounded-xl p-6 border border-[#E3E0D6] shadow-xs space-y-5">
                            {/* Header: Strategic Role & Cap Adherence */}
                            <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 pb-3.5 border-b border-[#E3E0D6]">
                              <div className="flex items-center gap-2.5">
                                <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider bg-[#ECF3F0] px-3 py-1 rounded-md border border-[#C6D8D1]">
                                  {h.sector_name || "Equity"} Allocation
                                </span>
                                <span className="text-sm font-semibold text-[#142A3B]">
                                  BSE:{" "}
                                  <span className="font-mono">
                                    {h.bse_scrip_code || "N/A"}
                                  </span>{" "}
                                  &bull; NSE:{" "}
                                  <span className="font-mono">{h.symbol}</span>
                                </span>
                              </div>
                              <div className="flex items-center gap-2 text-xs font-semibold">
                                <span className="text-[#526277]">
                                  Concentration Rule:
                                </span>
                                <span className="text-[#285C4D] bg-[#ECF3F0] px-2.5 py-0.5 rounded border border-[#C6D8D1] font-bold">
                                  {h.target_weight_pct.toFixed(1)}% &le; 25.0%
                                  Fiduciary Cap
                                </span>
                              </div>
                            </div>

                            {/* Section 1: Business Architecture & Competitive Moat */}
                            <div className="space-y-1.5">
                              <h4 className="text-sm font-bold text-[#142A3B] flex items-center gap-1.5">
                                <IconShield className="w-4 h-4 text-[#285C4D]" />
                                <span>
                                  Fiduciary Investment Thesis &amp; AI Selection
                                  Rationale
                                </span>
                              </h4>
                              <div className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                                Live Engine Selection Rationale
                              </div>
                              <p className="text-sm text-[#4A5568] leading-relaxed">
                                {h.decision_reason ||
                                  `Selected in ${h.sector_name || "Indian equities"} within portfolio risk and concentration guardrails (${h.target_weight_pct.toFixed(1)}% target weight).`}
                              </p>
                            </div>

                            {/* Section 2: Catalysts & Headwinds (Honest Live Guidance) */}
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                              <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-1">
                                <div className="text-xs font-bold uppercase tracking-wider text-[#285C4D]">
                                  Provenance &amp; Data Freshness
                                </div>
                                <p className="text-xs text-[#334155] leading-relaxed">
                                  {h.data_source_code
                                    ? `Metrics sourced from ${h.data_source_code}${h.fundamental_as_of ? ` (period end ${h.fundamental_as_of})` : ""}${h.is_estimated_fundamentals ? " — contains stale or partial entries; verify latest filing." : "."}`
                                    : "Stored financial ratios are not yet ingested for this security; verify directly via the exchange disclosure link below."}
                                </p>
                              </div>
                              <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-1">
                                <div className="text-xs font-bold uppercase tracking-wider text-[#B45309]">
                                  Per-Stock Catalysts &amp; Risk Deep Dive
                                </div>
                                <p className="text-xs text-[#334155] leading-relaxed">
                                  Click &ldquo;Ask AI Why&rdquo; below to generate an on-demand breakdown grounded in this holding&apos;s live numbers, news flags, and portfolio constraints.
                                </p>
                              </div>
                            </div>

                            {/* Section 3: Database Fundamental Financial Metrics (No Static Fallbacks) */}
                            <div className="space-y-2">
                              <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-bold text-[#526277] uppercase tracking-wider">
                                <span>Database Fundamental Metrics</span>
                                <span className="normal-case font-medium text-[11px] text-[#64748B]">
                                  {h.data_source_code
                                    ? `${h.data_source_code}${h.fundamental_as_of ? ` • as of ${h.fundamental_as_of}` : ""}${h.is_estimated_fundamentals ? " • stale/estimated" : ""}`
                                    : "Not yet stored in DB (verify filing)"}
                                </span>
                              </div>
                              {(() => {
                                const isBankOrFin =
                                  (h.sector_name || "").toLowerCase().includes("bank") ||
                                  (h.sector_name || "").toLowerCase().includes("financial");
                                return (
                                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                                    <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
                                      <div className="text-xs text-[#4A5568] font-medium">
                                        Trailing P/E
                                      </div>
                                      <div className="text-base font-bold text-[#142A3B] mt-0.5 tabular-nums">
                                        {h.pe_ratio != null ? `${h.pe_ratio.toFixed(2)}x` : "N/A"}
                                      </div>
                                    </div>
                                    <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
                                      <div className="text-xs text-[#4A5568] font-medium">
                                        Return on Equity
                                      </div>
                                      <div className="text-base font-bold text-[#285C4D] mt-0.5 tabular-nums">
                                        {h.roe_pct != null ? `${h.roe_pct.toFixed(1)}%` : "N/A"}
                                      </div>
                                    </div>
                                    <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
                                      <div className="text-xs text-[#4A5568] font-medium">
                                        Systematic Beta
                                      </div>
                                      <div className="text-base font-bold text-[#142A3B] mt-0.5 tabular-nums">
                                        {h.beta != null ? h.beta.toFixed(2) : "N/A"}
                                      </div>
                                    </div>
                                    <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
                                      <div className="text-xs text-[#4A5568] font-medium">
                                        Dividend Yield
                                      </div>
                                      <div className="text-base font-bold text-[#142A3B] mt-0.5 tabular-nums">
                                        {h.dividend_yield_pct != null ? `${h.dividend_yield_pct.toFixed(2)}%` : "N/A"}
                                      </div>
                                    </div>
                                    <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
                                      <div className="text-xs text-[#4A5568] font-medium">
                                        Debt / Equity
                                      </div>
                                      <div className="text-base font-bold text-[#142A3B] mt-0.5 tabular-nums">
                                        {isBankOrFin
                                          ? "N/A (bank)"
                                          : h.debt_to_equity != null
                                          ? `${h.debt_to_equity.toFixed(2)}x`
                                          : "N/A"}
                                      </div>
                                    </div>
                                  </div>
                                );
                              })()}
                            </div>

                            {/* Section 4: Verified Filing Source & Actions */}
                            <div className="pt-3 border-t border-[#EFECE4] flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3">
                              <div className="flex items-center gap-2 text-xs text-[#4A5568]">
                                <span className="font-semibold">
                                  Exchange Disclosure:
                                </span>
                                <span className="text-[#142A3B]">
                                  {h.filing_source_label || `NSE Corporate Disclosures (${h.symbol})`}
                                </span>
                              </div>

                              <div className="flex flex-wrap items-center gap-2">
                                {/* Direct Gateway to Full Multi-Agent Reasoning in ExplainabilityView */}
                                {onViewReasoning && (
                                  <button
                                    type="button"
                                    onClick={() => onViewReasoning(h.symbol)}
                                    className="text-xs px-3.5 py-2 rounded-lg bg-[#ECF3F0] hover:bg-[#DDF0E8] border border-[#C6D8D1] text-[#285C4D] font-bold flex items-center gap-1.5 transition-colors cursor-pointer shadow-xs"
                                    title="View full multi-agent pipeline trace and audit trail"
                                  >
                                    <IconShield className="w-3.5 h-3.5" />
                                    <span>
                                      View Full Pipeline &amp; Audit Trail &rarr;
                                    </span>
                                  </button>
                                )}

                                {/* Clickable Exchange Hyperlink */}
                                <a
                                  href={safeExternalHref(h.filing_url) || `https://www.nseindia.com/companies-listing/corporate-filings-announcements?symbol=${encodeURIComponent(h.symbol)}`}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  title={`View verified filings: ${h.filing_source_label || "NSE Corporate Disclosures"}`}
                                  className="text-xs px-3.5 py-2 rounded-lg bg-white border border-[#D6D3C8] hover:border-[#142A3B] text-[#142A3B] font-bold flex items-center gap-1.5 transition-colors cursor-pointer shadow-xs"
                                >
                                  <span>Exchange Filings</span>
                                  <IconArrowUpRight className="w-3.5 h-3.5 text-[#285C4D]" />
                                </a>

                                {/* Quick Action: Ask Conversational Assistant or Dedicated Stock Why */}
                                {onOpenStockWhy ? (
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      onOpenStockWhy(h.symbol, h.security_name);
                                    }}
                                    className="text-xs px-3.5 py-2 rounded-lg bg-[#285C4D] hover:bg-[#1E463A] text-white font-bold flex items-center gap-1.5 transition-colors cursor-pointer shadow-xs"
                                  >
                                    <IconLightbulb className="w-3.5 h-3.5" />
                                    <span>Ask AI why {h.symbol} &rarr;</span>
                                  </button>
                                ) : onAskAboutStock ? (
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      onAskAboutStock(
                                        `Why did you recommend ${h.symbol} for my portfolio?`,
                                      );
                                    }}
                                    className="text-xs px-3.5 py-2 rounded-lg bg-[#285C4D] hover:bg-[#1E463A] text-white font-bold flex items-center gap-1.5 transition-colors cursor-pointer shadow-xs"
                                  >
                                    <IconLightbulb className="w-3.5 h-3.5" />
                                    <span>Ask AI why {h.symbol} &rarr;</span>
                                  </button>
                                ) : null}
                              </div>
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

          {/* Whole-Share Liquid Cash Reserve Callout Card */}
          <div className="p-4 sm:p-5 bg-[#ECF3F0] border-t border-[#C6D8D1] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <div className="w-8 h-8 rounded-lg bg-[#D3E4DE] text-[#285C4D] flex items-center justify-center font-bold text-sm flex-shrink-0 mt-0.5">
                ₹
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold text-[#285C4D]">
                    Liquid Cash Reserve: ₹
                    {Math.round(unallocatedCash).toLocaleString("en-IN")} (
                    {((unallocatedCash / (totalBudget || 1)) * 100).toFixed(1)}
                    %)
                  </span>
                  <span className="px-2 py-0.5 rounded text-xs font-bold bg-[#D3E4DE] text-[#285C4D]">
                    NSE/BSE Whole Share Rule
                  </span>
                </div>
                <p className="text-sm text-[#334155] mt-1 leading-relaxed">
                  Indian stock exchanges only permit buying whole shares (no
                  fractional shares). We keep the remaining ₹
                  {Math.round(unallocatedCash).toLocaleString("en-IN")} safely
                  unallocated so you never exceed your investment budget.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Institutional Strategy Alternatives, Narrated Change Log & News Risk Radar */}
      <div className="rounded-2xl bg-white border border-[#E3E0D6] shadow-sm overflow-hidden">
        <div className="px-5 py-4 border-b border-[#E3E0D6] bg-[#FAF9F5] flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-[11px] font-bold text-[#285C4D] uppercase tracking-wider">
              Portfolio Intelligence Suite
            </span>
            <h2 className="text-base font-bold text-[#142A3B]">
              Alternative Scenarios, Version Evolution &amp; Corporate Risk
              Radar
            </h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              {
                id: "alternatives" as const,
                label: "Alternative Scenarios (FR-D03)",
              },
              {
                id: "changelog" as const,
                label: `Narrated Change Log (${changeLogEntries.length})`,
              },
              {
                id: "risks" as const,
                label: `News & Governance Radar (${riskScan?.alerts_count ?? 0})`,
              },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setActiveInsightTab(tab.id);
                  if (
                    tab.id === "alternatives" &&
                    !alternativesData &&
                    !alternativesLoading
                  ) {
                    handleLoadAlternatives("initial");
                  }
                }}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all cursor-pointer ${
                  activeInsightTab === tab.id
                    ? "bg-[#142A3B] text-white shadow-xs"
                    : "bg-white text-[#4A5568] border border-[#E3E0D6] hover:bg-[#F7F6F1]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="p-5 sm:p-6">
          {/* Tab 1: Alternative Scenarios (FR-D03) */}
          {activeInsightTab === "alternatives" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <p className="text-xs sm:text-sm text-[#4A5568]">
                    Compare parallel optimizer runs built on your exact ₹
                    {totalBudget.toLocaleString("en-IN")} capital across{" "}
                    {alternativesData?.available_strategies_count ?? 9}{" "}
                    distinct strategy mandates. Click{" "}
                    <strong>Refresh Alternatives</strong> or{" "}
                    <strong>Suggest More</strong> to rotate into unseen
                    strategies and fresh equity cohorts.
                  </p>
                  {alternativesData?.portfolio_context && (
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#526277]">
                      <span className="px-2 py-0.5 rounded bg-[#F7F6F1] border border-[#E3E0D6] font-semibold text-[#142A3B]">
                        Current Basket:{" "}
                        {alternativesData.portfolio_context.weighted_beta.toFixed(
                          2,
                        )}
                        x Beta &bull;{" "}
                        {alternativesData.portfolio_context.current_holdings_count}{" "}
                        stocks
                      </span>
                      {alternativesData.portfolio_context.overweight_sectors
                        .length > 0 && (
                        <span>
                          Overweight sectors:{" "}
                          <strong className="text-[#142A3B]">
                            {alternativesData.portfolio_context.overweight_sectors.join(
                              ", ",
                            )}
                          </strong>
                        </span>
                      )}
                      {altRefreshRound > 0 && (
                        <span className="px-2 py-0.5 rounded bg-[#ECFDF5] border border-[#BBF7D0] font-semibold text-[#166534]">
                          Dynamic Batch #{altRefreshRound + 1} &bull;{" "}
                          {seenAltSymbols.length} prior picks rotated out
                        </span>
                      )}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {!alternativesData ? (
                    <button
                      type="button"
                      onClick={() => handleLoadAlternatives("initial")}
                      disabled={alternativesLoading}
                      className="px-4 py-2 rounded-xl bg-[#285C4D] hover:bg-[#1E463A] text-white text-xs font-bold transition-all cursor-pointer disabled:opacity-60"
                    >
                      {alternativesLoading
                        ? "Solving Parallel Optimizations..."
                        : "Generate Defensive / Balanced / Growth"}
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => handleLoadAlternatives("refresh")}
                        disabled={alternativesLoading}
                        data-testid="refresh-alternatives-btn"
                        className="px-4 py-2 rounded-xl bg-[#285C4D] hover:bg-[#1E463A] text-white text-xs font-bold transition-all cursor-pointer disabled:opacity-60"
                      >
                        {alternativesLoading
                          ? "Generating Fresh Scenarios..."
                          : "Refresh Alternatives"}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleLoadAlternatives("more")}
                        disabled={alternativesLoading}
                        data-testid="suggest-more-alternatives-btn"
                        className="px-3.5 py-2 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-bold transition-all cursor-pointer disabled:opacity-60"
                      >
                        Suggest More (+3)
                      </button>
                      {(altRefreshRound > 0 ||
                        alternativesData.alternatives.length > 3) && (
                        <button
                          type="button"
                          onClick={() => handleLoadAlternatives("initial")}
                          disabled={alternativesLoading}
                          className="px-3 py-2 rounded-xl bg-white hover:bg-[#F7F6F1] border border-[#E3E0D6] text-[#4A5568] text-xs font-semibold transition-all cursor-pointer disabled:opacity-60"
                        >
                          Reset Core 3
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>

              {alternativesData && alternativesData.alternatives.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
                  {alternativesData.alternatives.map((alt, altIdx) => {
                    const cardKey = `${alt.strategy_key}-${alt.cohort_tier ?? 1}-${altIdx}`;
                    const isExpanded = Boolean(expandedAltKeys[cardKey]);
                    const params = alt.parameters_used;
                    const realized = alt.realized_characteristics;
                    return (
                      <div
                        key={cardKey}
                        data-testid={`alt-card-${alt.strategy_key}`}
                        className={`p-4 rounded-2xl border flex flex-col justify-between space-y-3 ${
                          alt.is_current_risk
                            ? "bg-[#ECF3F0]/60 border-[#285C4D] ring-1 ring-[#285C4D]"
                            : "bg-[#F7F6F1] border-[#E3E0D6]"
                        }`}
                      >
                        <div className="space-y-2.5">
                          <div className="flex flex-wrap items-start justify-between gap-1.5">
                            <div>
                              <span className="text-sm font-bold text-[#142A3B] block">
                                {alt.label}
                              </span>
                              {alt.focus_tag && (
                                <span className="text-[10px] font-semibold text-[#285C4D]">
                                  {alt.focus_tag}
                                  {alt.cohort_tier && alt.cohort_tier > 1
                                    ? ` • Cohort #${alt.cohort_tier}`
                                    : ""}
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-1">
                              <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-white border border-[#E3E0D6] text-[#4A5568] uppercase">
                                {alt.risk_category.replace(/_/g, " ")}
                              </span>
                              {alt.is_current_risk && (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-[#285C4D] text-white uppercase">
                                  Active Risk
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="p-2.5 rounded-xl bg-white/80 border border-[#E3E0D6] space-y-1">
                            <span className="text-[10px] font-bold uppercase text-[#526277] block">
                              What This Recommendation Means
                            </span>
                            <p className="text-[11.5px] text-[#334155] leading-relaxed">
                              {alt.what_it_means || alt.summary}
                            </p>
                          </div>

                          <div className="grid grid-cols-2 gap-2 pt-1 text-xs">
                            <div>
                              <span className="text-[10px] text-[#526277] uppercase font-bold block">
                                Exp. Return
                              </span>
                              <span
                                className={`font-bold tabular-nums ${
                                  alt.expected_return_pct >= 0
                                    ? "text-[#166534]"
                                    : "text-[#B91C1C]"
                                }`}
                              >
                                {alt.expected_return_pct.toFixed(2)}%
                              </span>
                            </div>
                            <div>
                              <span className="text-[10px] text-[#526277] uppercase font-bold block">
                                Volatility
                              </span>
                              <span className="font-bold text-[#B45309] tabular-nums">
                                {alt.expected_volatility_pct.toFixed(2)}%
                              </span>
                            </div>
                            <div>
                              <span className="text-[10px] text-[#526277] uppercase font-bold block">
                                Sharpe
                              </span>
                              <span className="font-bold text-[#142A3B] tabular-nums">
                                {alt.sharpe_ratio.toFixed(2)}
                              </span>
                            </div>
                            <div>
                              <span className="text-[10px] text-[#526277] uppercase font-bold block">
                                Diversification
                              </span>
                              <span className="font-bold text-[#1E4B7A] tabular-nums">
                                {alt.diversification_score.toFixed(1)}/100
                              </span>
                            </div>
                          </div>

                          {realized && (
                            <div className="grid grid-cols-4 gap-1.5 px-2.5 py-2 rounded-xl bg-white border border-[#E3E0D6] text-[10px]">
                              <div>
                                <span className="text-[#526277] block">
                                  Beta
                                </span>
                                <strong className="text-[#142A3B] tabular-nums">
                                  {realized.weighted_beta.toFixed(2)}x
                                </strong>
                              </div>
                              <div>
                                <span className="text-[#526277] block">ROE</span>
                                <strong className="text-[#142A3B] tabular-nums">
                                  {realized.weighted_roe_pct.toFixed(1)}%
                                </strong>
                              </div>
                              <div>
                                <span className="text-[#526277] block">
                                  Div Yld
                                </span>
                                <strong className="text-[#166534] tabular-nums">
                                  {realized.weighted_dividend_yield_pct.toFixed(
                                    2,
                                  )}
                                  %
                                </strong>
                              </div>
                              <div>
                                <span className="text-[#526277] block">
                                  P/E
                                </span>
                                <strong className="text-[#142A3B] tabular-nums">
                                  {realized.weighted_pe_ratio.toFixed(1)}x
                                </strong>
                              </div>
                            </div>
                          )}

                          {params && (
                            <div className="p-2.5 rounded-xl bg-white/90 border border-[#E3E0D6] space-y-1.5 text-[10.5px]">
                              <div className="flex items-center justify-between">
                                <span className="font-bold uppercase text-[#142A3B]">
                                  Parameters &amp; Weights Used
                                </span>
                                <span className="text-[#526277] tabular-nums">
                                  &lambda;={params.risk_aversion_lambda} &bull;{" "}
                                  {params.max_single_stock_pct}%/
                                  {params.max_sector_pct}% caps
                                </span>
                              </div>
                              <div className="flex flex-wrap gap-1">
                                {Object.entries(params.scoring_weights).map(
                                  ([metricName, wtLabel]) => (
                                    <span
                                      key={metricName}
                                      className="px-1.5 py-0.5 rounded bg-[#F7F6F1] border border-[#E3E0D6] text-[#334155]"
                                    >
                                      {metricName}: <strong>{wtLabel}</strong>
                                    </span>
                                  ),
                                )}
                              </div>
                              <div className="text-[#526277]">
                                {alt.holdings_count} stocks &bull; Invested ₹
                                {alt.total_invested.toLocaleString("en-IN")}{" "}
                                &bull; Cash ₹
                                {alt.unallocated_cash.toLocaleString("en-IN")}{" "}
                                &bull;{" "}
                                {alt.new_picks_count ??
                                  Math.max(
                                    0,
                                    alt.holdings_count -
                                      alt.overlap_with_current,
                                  )}{" "}
                                new picks
                              </div>
                            </div>
                          )}

                          <div className="text-[11px] text-[#526277] flex items-center justify-between gap-2">
                            <span className="truncate">
                              Top picks:{" "}
                              <strong className="text-[#142A3B]">
                                {alt.holdings
                                  .slice(0, 4)
                                  .map((h) => h.symbol)
                                  .join(", ")}
                              </strong>
                            </span>
                            <button
                              type="button"
                              onClick={() =>
                                setAltState((prev) => {
                                  const sameOwner =
                                    prev.ownerKey === currentVersionKey;
                                  const baseExpanded = sameOwner
                                    ? prev.expandedKeys
                                    : {};
                                  return {
                                    ownerKey: currentVersionKey,
                                    data: sameOwner ? prev.data : alternativesData,
                                    refreshRound: sameOwner
                                      ? prev.refreshRound
                                      : altRefreshRound,
                                    seenSymbols: sameOwner
                                      ? prev.seenSymbols
                                      : seenAltSymbols,
                                    expandedKeys: {
                                      ...baseExpanded,
                                      [cardKey]: !baseExpanded[cardKey],
                                    },
                                  };
                                })
                              }
                              className="text-[10.5px] font-bold text-[#285C4D] hover:underline shrink-0 cursor-pointer"
                            >
                              {isExpanded
                                ? "Hide Details"
                                : `Inspect All ${alt.holdings_count} Stocks`}
                            </button>
                          </div>

                          {isExpanded && (
                            <div className="p-2.5 rounded-xl bg-white border border-[#E3E0D6] space-y-2 text-[10.5px]">
                              {params?.selection_rules && (
                                <div className="space-y-0.5 text-[#4A5568]">
                                  <span className="font-bold text-[#142A3B] uppercase text-[9.5px] block">
                                    Selection &amp; Solver Rules
                                  </span>
                                  {params.selection_rules.map((rule, rIdx) => (
                                    <div key={rIdx}>&bull; {rule}</div>
                                  ))}
                                  <div className="text-[#526277] pt-0.5">
                                    Eval basis: {params.metrics_methodology}
                                  </div>
                                </div>
                              )}
                              <div className="overflow-x-auto border-t border-[#E3E0D6] pt-1.5">
                                <table className="w-full text-left text-[10px]">
                                  <thead className="text-[#526277] uppercase border-b border-[#E3E0D6]">
                                    <tr>
                                      <th className="py-1 pr-2">Stock</th>
                                      <th className="py-1 pr-2 text-right">
                                        Sh / Wt
                                      </th>
                                      <th className="py-1 pr-2 text-right">
                                        &beta; / ROE
                                      </th>
                                      <th className="py-1 text-right">
                                        Yld / PE
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-[#F1EFE9]">
                                    {alt.holdings.map((h) => (
                                      <tr key={h.symbol}>
                                        <td className="py-1 pr-2">
                                          <strong className="text-[#142A3B]">
                                            {h.symbol}
                                          </strong>
                                          <span className="block text-[9px] text-[#526277] truncate max-w-[105px]">
                                            {h.sector_name}
                                          </span>
                                        </td>
                                        <td className="py-1 pr-2 text-right tabular-nums">
                                          <strong>{h.shares_quantity}</strong>{" "}
                                          sh
                                          <span className="block text-[9px] text-[#526277]">
                                            {h.target_weight_pct.toFixed(1)}%
                                          </span>
                                        </td>
                                        <td className="py-1 pr-2 text-right tabular-nums">
                                          {h.beta != null ? `${h.beta.toFixed(2)}x` : "N/A"}
                                          <span className="block text-[9px] text-[#526277]">
                                            {h.roe_pct != null ? `${h.roe_pct.toFixed(1)}%` : "N/A"}
                                          </span>
                                        </td>
                                        <td className="py-1 text-right tabular-nums">
                                          {h.dividend_yield_pct != null ? `${h.dividend_yield_pct.toFixed(2)}%` : "N/A"}
                                          <span className="block text-[9px] text-[#526277]">
                                            {h.pe_ratio != null ? `${h.pe_ratio.toFixed(1)}x` : "N/A"}
                                          </span>
                                        </td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          )}
                        </div>

                        <button
                          type="button"
                          disabled={adoptingKey !== null}
                          onClick={() => handleAdoptAlternative(alt)}
                          className="w-full py-2 rounded-xl bg-white hover:bg-[#142A3B] hover:text-white border border-[#142A3B] text-[#142A3B] text-xs font-bold transition-all cursor-pointer disabled:opacity-50"
                        >
                          {adoptingKey === alt.strategy_key
                            ? "Promoting Version..."
                            : `Adopt ${alt.label} (New Version)`}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* Tab 2: Narrated Change Log Timeline (FR-D07) */}
          {activeInsightTab === "changelog" && (
            <div className="space-y-3">
              {changeLogEntries.length === 0 ? (
                <p className="text-xs text-[#526277]">
                  Version history logs are being assembled.
                </p>
              ) : (
                changeLogEntries.map((entry, idx) => (
                  <div
                    key={idx}
                    className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold text-[#142A3B]">
                        {entry.headline}
                      </span>
                      {entry.generated_at && (
                        <span className="text-[11px] text-[#526277]">
                          {new Date(entry.generated_at).toLocaleString("en-IN")}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[#334155] leading-relaxed">
                      {entry.summary_text}
                    </p>
                    {entry.metric_impacts.length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {entry.metric_impacts.map((imp, i) => (
                          <span
                            key={i}
                            className="text-[11px] bg-white px-2.5 py-1 rounded-lg border border-[#E3E0D6] text-[#142A3B]"
                          >
                            {imp}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {/* Tab 3: Dynamic Corporate News & Governance Risk Radar (FR-D08) */}
          {activeInsightTab === "risks" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs sm:text-sm text-[#4A5568]">
                  Automated scanner auditing exchange disclosures &amp; live Indian
                  financial RSS feeds for SEBI orders, fraud investigations,
                  credit defaults, and auditor flags.
                </p>
                <button
                  type="button"
                  onClick={handleTriggerLiveRiskScan}
                  disabled={scanningRisks}
                  data-testid="run-live-risk-scan-btn"
                  className="px-4 py-2 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-bold transition-all cursor-pointer disabled:opacity-60"
                >
                  {scanningRisks
                    ? "Scanning Live RSS & Disclosures..."
                    : "Run Live Governance Risk Scan"}
                </button>
              </div>

              {riskScan && (
                <div className="p-3 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <div className="flex flex-wrap items-center gap-2 text-[#4A5568]">
                    {riskScan.live_rss_scanned ? (
                      <span
                        className={`px-2 py-0.5 rounded font-bold ${
                          (riskScan.live_rss_online_feeds ?? 0) > 0
                            ? "bg-[#DCFCE7] text-[#166534]"
                            : "bg-[#FEF3C7] text-[#92400E]"
                        }`}
                      >
                        {(riskScan.live_rss_online_feeds ?? 0) > 0
                          ? `LIVE RSS CONNECTED (${riskScan.live_rss_online_feeds}/${riskScan.live_rss_total_feeds ?? 5} feeds)`
                          : "RSS OFFLINE / RATE-LIMITED (DB-ONLY)"}
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded font-bold bg-[#EEF4FA] text-[#1E4B7A]">
                        DB DISCLOSURE CACHE
                      </span>
                    )}
                    <span>
                      Checked{" "}
                      <strong className="text-[#142A3B]">
                        {riskScan.live_rss_scanned
                          ? `${riskScan.live_articles_scanned ?? 0} live headlines`
                          : `${riskScan.scanned_articles_count} stored disclosures`}
                      </strong>
                      {riskScan.scan_timestamp && (
                        <>
                          {" "}
                          &bull; Updated{" "}
                          {new Date(riskScan.scan_timestamp).toLocaleTimeString(
                            "en-IN",
                          )}
                        </>
                      )}
                    </span>
                  </div>
                  {riskScan.live_rss_scanned && (
                    <button
                      type="button"
                      onClick={() =>
                        setShowLiveFeedDetails(!showLiveFeedDetails)
                      }
                      data-testid="toggle-live-feed-details"
                      className="font-bold text-[#285C4D] hover:underline cursor-pointer"
                    >
                      {showLiveFeedDetails
                        ? "Hide Live Feed Proof"
                        : `Inspect ${riskScan.live_headlines_sample?.length ?? 0} Live Headlines`}
                    </button>
                  )}
                </div>
              )}

              {riskScan && riskScan.live_rss_scanned && showLiveFeedDetails && (
                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-3 text-xs">
                  {riskScan.feed_statuses && riskScan.feed_statuses.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {riskScan.feed_statuses.map((fs) => (
                        <span
                          key={fs.feed_name}
                          className={`px-2 py-1 rounded-lg border text-[10.5px] font-semibold ${
                            fs.status === "OK"
                              ? "bg-[#F0FDF4] border-[#BBF7D0] text-[#166534]"
                              : "bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]"
                          }`}
                        >
                          {fs.feed_name}:{" "}
                          {fs.status === "OK"
                            ? `HTTP ${fs.http_status} • ${fs.articles_fetched} articles (${fs.latency_ms}ms)`
                            : fs.error || "Offline"}
                        </span>
                      ))}
                    </div>
                  )}
                  {riskScan.live_headlines_sample &&
                    riskScan.live_headlines_sample.length > 0 && (
                      <div className="space-y-1.5 border-t border-[#EFECE4] pt-2">
                        <div className="text-[10px] font-bold uppercase text-[#526277]">
                          Latest Live Market Headlines Audited Just Now
                        </div>
                        {riskScan.live_headlines_sample.map((hl, idx) => (
                          <div
                            key={`${hl.feed_name}-${idx}`}
                            className="flex flex-wrap items-center justify-between gap-2 py-1 border-b border-[#F7F6F1] last:border-b-0 text-[11px]"
                          >
                            <div className="flex items-center gap-2 min-w-0 flex-1">
                              <span className="px-1.5 py-0.5 rounded bg-[#F7F6F1] border border-[#E3E0D6] text-[9.5px] font-bold text-[#4A5568] shrink-0">
                                {hl.feed_name}
                              </span>
                              {safeExternalHref(hl.article_url) ? (
                                <a
                                  href={safeExternalHref(hl.article_url)!}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-[#142A3B] hover:text-[#285C4D] hover:underline truncate"
                                >
                                  {hl.headline}
                                </a>
                              ) : (
                                <span className="text-[#142A3B] truncate">
                                  {hl.headline}
                                </span>
                              )}
                            </div>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[9.5px] font-bold shrink-0 ${
                                hl.risk_flagged
                                  ? "bg-[#FEE2E2] text-[#991B1B]"
                                  : "bg-[#F0FDF4] text-[#166534]"
                              }`}
                            >
                              {hl.risk_flagged
                                ? `${hl.severity} • ${hl.risk_category}`
                                : "Clean"}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                </div>
              )}

              {riskScan && riskScan.alerts.length === 0 ? (
                <div className="p-4 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0] text-xs text-[#166534] font-semibold flex items-center gap-2">
                  <IconCheck className="w-4 h-4 shrink-0" />
                  <span>
                    All Clear on your active holdings across{" "}
                    {riskScan.live_rss_scanned
                      ? `${riskScan.live_articles_scanned ?? 0} live RSS items & ${riskScan.scanned_articles_count} DB disclosures`
                      : `${riskScan.scanned_articles_count} audited disclosures`}{" "}
                    — zero SEBI enforcement bans, defaults, or governance alerts
                    detected on your stocks.
                  </span>
                </div>
              ) : riskScan && riskScan.alerts.length > 0 ? (
                <div className="space-y-2.5">
                  <div className="text-[11px] font-bold uppercase text-[#991B1B]">
                    Direct Holding Governance Alerts ({riskScan.alerts.length})
                  </div>
                  {riskScan.alerts.map((al) => (
                    <div
                      key={al.news_article_id}
                      className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FECACA] space-y-1"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded bg-[#B91C1C] text-white text-[10px] font-bold">
                            {al.severity} &bull; {al.risk_category}
                          </span>
                          <span className="text-xs font-bold text-[#142A3B]">
                            {al.symbols.join(", ")}
                          </span>
                        </div>
                        {al.auto_exclude_recommended && (
                          <span className="text-[11px] font-bold text-[#B91C1C]">
                            Auto-Exclude Flagged
                          </span>
                        )}
                      </div>
                      <p className="text-xs font-semibold text-[#142A3B]">
                        {al.headline}
                      </p>
                      <p className="text-[11px] text-[#4A5568]">
                        Recommended Action: {al.recommended_action}
                      </p>
                    </div>
                  ))}
                </div>
              ) : null}

              {riskScan &&
                riskScan.market_wide_alerts &&
                riskScan.market_wide_alerts.length > 0 && (
                  <div className="pt-2 border-t border-[#EFECE4] space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-bold uppercase text-[#526277]">
                        Broader Market Disclosures Outside Your Portfolio (
                        {riskScan.market_wide_alerts.length})
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setShowMarketWideAlerts(!showMarketWideAlerts)
                        }
                        className="text-[11px] font-bold text-[#4A5568] hover:underline cursor-pointer"
                      >
                        {showMarketWideAlerts ? "Collapse" : "Show"}
                      </button>
                    </div>
                    {showMarketWideAlerts &&
                      riskScan.market_wide_alerts.map((al) => (
                        <div
                          key={al.news_article_id}
                          className="p-3 rounded-xl bg-[#FFFBEB] border border-[#FDE68A] space-y-1"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="px-2 py-0.5 rounded bg-[#B45309] text-white text-[10px] font-bold">
                                {al.severity} &bull; {al.risk_category}
                              </span>
                              <span className="text-[11px] font-bold text-[#142A3B]">
                                {al.symbols.join(", ")}
                              </span>
                              {al.published_at && (
                                <span className="text-[10px] text-[#526277]">
                                  {new Date(al.published_at).toLocaleDateString(
                                    "en-IN",
                                  )}
                                </span>
                              )}
                            </div>
                            <span className="text-[10px] font-semibold text-[#92400E]">
                              Not in Your Portfolio
                            </span>
                          </div>
                          <p className="text-xs font-semibold text-[#142A3B]">
                            {al.headline}
                          </p>
                        </div>
                      ))}
                  </div>
                )}
            </div>
          )}
        </div>
      </div>

      {/* Delete Portfolio Confirmation Modal */}
      <DeletePortfolioModal
        isOpen={isDeleteModalOpen}
        onClose={() => setIsDeleteModalOpen(false)}
        portfolio={portfolio}
        onDeleted={() => {
          onPortfolioDeleted?.();
        }}
      />

      {/* Rebalance Preview Modal */}
      <RebalancePreviewModal
        isOpen={isRebalanceModalOpen}
        onClose={() => setIsRebalanceModalOpen(false)}
        previewData={rebalancePreview}
        isLoading={rebalanceChecking}
        onPortfolioUpdated={(newVer) => {
          onSelectVersion(newVer);
          onPortfolioUpdated?.(newVer);
          if (portfolio?.portfolio_id) {
            const newOwnerKey = `${newVer.portfolio_id}:${newVer.portfolio_version_id}`;
            fetchPortfolioMonitoring(portfolio.portfolio_id)
              .then((m) => {
                if (m) setMonitoringState({ ownerKey: newOwnerKey, data: m });
              })
              .catch(() => {});
          }
        }}
      />
    </div>
  );
}
