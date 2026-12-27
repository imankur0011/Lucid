"use client";

/**
 * Side-by-side portfolio version comparison modal displaying allocation deltas, added/removed stocks,
 * risk metric changes, and quick links to activate or backtest a selected version.
 */
import React, { useState, useEffect, useMemo } from "react";
import {
  PortfolioSummary,
  PortfolioVersion,
  PortfolioComparisonResult,
  comparePortfolioVersions,
  fetchPortfolioVersion,
  fetchPortfolioVersions,
} from "../lib/api";
import {
  IconCompare,
  IconX,
  IconArrowUpRight,
  IconArrowDownRight,
  IconAlertCircle,
  IconShield,
} from "./icons";

interface VersionComparisonModalProps {
  isOpen: boolean;
  onClose: () => void;
  allPortfolios: PortfolioSummary[];
  onBacktestVersion?: (portfolioId: string, versionId: string) => void;
  onSelectVersion?: (version: PortfolioVersion) => void;
}

export interface ComparisonOption {
  version_id: string;
  portfolio_id: string;
  portfolio_name: string;
  version_number: number;
  risk_category: string;
  investment_amount: number;
  holdings_count: number;
  label: string;
}

/** Compares any two portfolio versions across holdings, weights, capital, and projected metrics. */
export function VersionComparisonModal({
  isOpen,
  onClose,
  allPortfolios,
  onBacktestVersion,
  onSelectVersion,
}: VersionComparisonModalProps) {
  // Build initial options from allPortfolios version_history (instant, covers all versions) + latest_version
  const initialOptions: ComparisonOption[] = useMemo(() => {
    return allPortfolios.flatMap((p) => {
      const lv = p.latest_version;
      const latestHoldingsCount = lv?.holdings?.length ?? 0;
      if (p.version_history && p.version_history.length > 0) {
        return p.version_history.map((vh) => {
          const capital = vh.investment_amount
            ? Number(vh.investment_amount).toLocaleString("en-IN")
            : "2,50,000";
          const risk = (vh.risk_category || "moderate").replace(/_/g, " ").toUpperCase();
          const hCount =
            lv && vh.portfolio_version_id === lv.portfolio_version_id ? latestHoldingsCount : undefined;
          return {
            version_id: vh.portfolio_version_id,
            portfolio_id: p.portfolio_id,
            portfolio_name: p.portfolio_name || `Portfolio v#${vh.version_number}`,
            version_number: vh.version_number,
            risk_category: vh.risk_category || "moderate",
            investment_amount: Number(vh.investment_amount) || 0,
            holdings_count: hCount ?? latestHoldingsCount,
            label: `${p.portfolio_name || "Portfolio"} • v#${vh.version_number} (${risk} • ₹${capital}${hCount !== undefined ? ` • ${hCount} stocks` : ""})`,
          };
        });
      }
      if (!lv) return [];
      const capital = lv.investment_amount
        ? Number(lv.investment_amount).toLocaleString("en-IN")
        : "2,50,000";
      const risk = (lv.risk_category || "moderate").replace(/_/g, " ").toUpperCase();
      return [
        {
          version_id: lv.portfolio_version_id,
          portfolio_id: p.portfolio_id,
          portfolio_name: p.portfolio_name || `Portfolio v#${lv.version_number}`,
          version_number: lv.version_number,
          risk_category: lv.risk_category || "moderate",
          investment_amount: Number(lv.investment_amount) || 0,
          holdings_count: latestHoldingsCount,
          label: `${p.portfolio_name || "Portfolio"} • v#${lv.version_number} (${risk} • ₹${capital} • ${latestHoldingsCount} stocks)`,
        },
      ];
    });
  }, [allPortfolios]);

  const [openingVersionId, setOpeningVersionId] = useState<string | null>(null);

  const [fetchedOptions, setFetchedOptions] = useState<ComparisonOption[] | null>(null);
  const [selectedVersionAId, setVersionAId] = useState<string>("");
  const [selectedVersionBId, setVersionBId] = useState<string>("");
  const [loadedComparisonKey, setLoadedComparisonKey] = useState<string>("");
  const [comparisonResult, setComparisonResult] = useState<PortfolioComparisonResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [searchFilter, setSearchFilter] = useState<string>("");
  const [activeViewMode, setActiveViewMode] = useState<"stocks" | "sectors">("stocks");

  const options = fetchedOptions && fetchedOptions.length > 0 ? fetchedOptions : initialOptions;

  // Fetch all historical versions for each portfolio to uncover past versions (v1, v2, etc.)
  useEffect(() => {
    let isMounted = true;
    // Fetches all saved portfolios and versions to populate comparison dropdowns.
    async function loadAllVersions() {
      if (!allPortfolios || allPortfolios.length === 0) return;
      try {
        const results = await Promise.all(
          allPortfolios.map(async (p) => {
            try {
              const versions = await fetchPortfolioVersions(p.portfolio_id);
              if (versions && versions.length > 0) {
                return versions.map((v) => {
                  const capital = v.investment_amount
                    ? Number(v.investment_amount).toLocaleString("en-IN")
                    : "2,50,000";
                  const holdings = v.holdings?.length ?? 0;
                  const risk = (v.risk_category || "moderate").replace("_", " ").toUpperCase();
                  return {
                    version_id: v.portfolio_version_id,
                    portfolio_id: p.portfolio_id,
                    portfolio_name: p.portfolio_name || `Portfolio v#${v.version_number}`,
                    version_number: v.version_number,
                    risk_category: v.risk_category || "moderate",
                    investment_amount: Number(v.investment_amount) || 0,
                    holdings_count: holdings,
                    label: `${p.portfolio_name || "Portfolio"} • v#${v.version_number} (${risk} • ₹${capital} • ${holdings} stocks)`,
                  };
                });
              }
            } catch {
              // Ignore failure for individual portfolio version fetch
            }
            return [];
          })
        );

        const flattened = results.flat();
        if (isMounted && flattened.length > 0) {
          const seen = new Set<string>();
          const deduped: ComparisonOption[] = [];
          for (const item of flattened) {
            if (!seen.has(item.version_id)) {
              seen.add(item.version_id);
              deduped.push(item);
            }
          }
          if (deduped.length > 0) {
            setFetchedOptions(deduped);
          }
        }
      } catch {
        // Non-blocking fallback
      }
    }

    if (isOpen && !allPortfolios.some((p) => (p.version_history?.length ?? 0) > 0)) {
      void loadAllVersions();
    }

    return () => {
      isMounted = false;
    };
  }, [allPortfolios, isOpen]);

  // Resolves the active baseline version ID selected for comparison slot A.
  const versionAId = useMemo(() => {
    if (selectedVersionAId && options.some((o) => o.version_id === selectedVersionAId)) {
      return selectedVersionAId;
    }
    return options[0]?.version_id ?? "";
  }, [options, selectedVersionAId]);

  // Resolves the active comparison version ID selected for comparison slot B.
  const versionBId = useMemo(() => {
    if (selectedVersionBId && options.some((o) => o.version_id === selectedVersionBId)) {
      return selectedVersionBId;
    }
    return options[1]?.version_id ?? options[0]?.version_id ?? "";
  }, [options, selectedVersionBId]);

  const activeComparisonKey = isOpen && versionAId && versionBId ? `${versionAId}:${versionBId}` : "";
  const loading = Boolean(activeComparisonKey) && loadedComparisonKey !== activeComparisonKey;

  // Automatically trigger comparison when selections change
  useEffect(() => {
    if (!isOpen || !versionAId || !versionBId) return;
    let isMounted = true;
    const itemA = options.find((o) => o.version_id === versionAId);
    const itemB = options.find((o) => o.version_id === versionBId);
    const portId = itemA && itemB && itemA.portfolio_id === itemB.portfolio_id ? itemA.portfolio_id : null;
    const targetKey = `${versionAId}:${versionBId}`;

    comparePortfolioVersions(portId, versionAId, versionBId)
      .then((res) => {
        if (!isMounted) return;
        setError(null);
        setComparisonResult(res);
        setLoadedComparisonKey(targetKey);
      })
      .catch((err: unknown) => {
        if (!isMounted) return;
        const message = err instanceof Error ? err.message : "Failed to compare versions";
        setError(message);
        setLoadedComparisonKey(targetKey);
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, versionAId, versionBId, options]);

    // Opens the selected portfolio and version in the main dashboard view.
    const handleOpenInDashboard = async (pid?: string, vid?: string) => {
      if (!pid || !vid || !onSelectVersion) return;
      setOpeningVersionId(vid);
      try {
        const fullVer = await fetchPortfolioVersion(pid, vid);
        onSelectVersion(fullVer);
        onClose();
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Failed to load selected portfolio version");
      } finally {
        setOpeningVersionId(null);
      }
    };

  // Swap sides button
  const handleSwapSides = () => {
    setVersionAId(versionBId);
    setVersionBId(versionAId);
  };

  // Selected option entities
  const selectedA = options.find((o) => o.version_id === versionAId);
  const selectedB = options.find((o) => o.version_id === versionBId);

  // Sector differences computed from holdings
  const sectorDifferences = useMemo(() => {
    if (!comparisonResult) return [];
    const map: Record<string, { sector: string; weightA: number; weightB: number }> = {};
    for (const h of comparisonResult.holdings_comparison) {
      const sec = h.sector_name || "General";
      if (!map[sec]) map[sec] = { sector: sec, weightA: 0, weightB: 0 };
      map[sec].weightA += h.weight_version_a;
      map[sec].weightB += h.weight_version_b;
    }
    return Object.values(map)
      .map((s) => ({
        ...s,
        weightA: Math.round(s.weightA * 100) / 100,
        weightB: Math.round(s.weightB * 100) / 100,
        delta: Math.round((s.weightB - s.weightA) * 100) / 100,
      }))
      .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
  }, [comparisonResult]);

  // Filtered holdings for search
  const filteredHoldings = useMemo(() => {
    if (!comparisonResult) return [];
    const q = searchFilter.trim().toLowerCase();
    if (!q) return comparisonResult.holdings_comparison;
    return comparisonResult.holdings_comparison.filter(
      (h) =>
        h.symbol.toLowerCase().includes(q) ||
        h.security_name.toLowerCase().includes(q) ||
        h.sector_name.toLowerCase().includes(q)
    );
  }, [comparisonResult, searchFilter]);

  if (!isOpen) return null;

  const isIdentical = versionAId === versionBId;

  return (
    <div className="fixed inset-0 z-50 bg-[#142A3B]/50 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4 overflow-y-auto animate-fadeIn">
      <div className="bg-white border border-[#E3E0D6] rounded-3xl max-w-5xl w-full p-5 sm:p-7 shadow-2xl relative my-6 max-h-[92vh] flex flex-col animate-scaleUp">
        {/* Modal Header */}
        <div className="flex justify-between items-start pb-4 border-b border-[#E3E0D6] shrink-0">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                Portfolio &amp; Version Comparison
              </span>
              <span className="text-[#94A3B8]">&bull;</span>
              <span className="text-xs text-[#526277]">Side-by-Side Allocation &amp; Risk Audit</span>
            </div>
            <h2 className="text-xl font-bold text-[#142A3B] flex items-center gap-2">
              <IconCompare className="w-5 h-5 text-[#285C4D]" />
              <span>Compare Portfolios &amp; Versions</span>
            </h2>
          </div>
          <button
            onClick={onClose}
            type="button"
            className="p-2 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] hover:border-[#D6D3C8] text-[#526277] hover:text-[#142A3B] transition-colors cursor-pointer"
            aria-label="Close comparison dialog"
          >
            <IconX className="w-5 h-5" />
          </button>
        </div>

        {/* Dropdown Selectors Toolbar (NO raw UUIDs!) */}
        <div className="py-4 border-b border-[#E3E0D6] shrink-0 bg-[#FDFBF7] -mx-5 sm:-mx-7 px-5 sm:px-7">
          <div className="grid grid-cols-1 md:grid-cols-11 gap-3 items-center">
            {/* Baseline Dropdown (Version A) */}
            <div className="md:col-span-5 space-y-1">
              <label
                htmlFor="compare-select-a"
                className="block text-xs font-bold text-[#4A5568] uppercase tracking-wider flex items-center gap-1.5"
              >
                <span className="w-2 h-2 rounded-full bg-[#142A3B]"></span>
                <span>Baseline (Portfolio / Version A)</span>
              </label>
              <select
                id="compare-select-a"
                value={versionAId}
                onChange={(e) => setVersionAId(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl bg-white border border-[#E3E0D6] text-xs font-medium text-[#142A3B] shadow-2xs focus:outline-none focus:border-[#285C4D] focus:ring-1 focus:ring-[#285C4D] cursor-pointer"
              >
                {options.map((opt) => (
                  <option key={`a-${opt.version_id}`} value={opt.version_id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Quick Swap Button */}
            <div className="md:col-span-1 flex items-center justify-center pt-2 md:pt-4">
              <button
                onClick={handleSwapSides}
                type="button"
                className="p-2 rounded-xl bg-white hover:bg-[#F7F6F1] border border-[#E3E0D6] hover:border-[#285C4D] text-[#142A3B] transition-all cursor-pointer shadow-2xs flex items-center justify-center"
                title="Swap baseline and target comparison"
                aria-label="Swap sides"
              >
                <IconCompare className="w-4 h-4 text-[#285C4D]" />
              </button>
            </div>

            {/* Target Dropdown (Version B) */}
            <div className="md:col-span-5 space-y-1">
              <label
                htmlFor="compare-select-b"
                className="block text-xs font-bold text-[#4A5568] uppercase tracking-wider flex items-center gap-1.5"
              >
                <span className="w-2 h-2 rounded-full bg-[#285C4D]"></span>
                <span>Comparison Target (Portfolio / Version B)</span>
              </label>
              <select
                id="compare-select-b"
                value={versionBId}
                onChange={(e) => setVersionBId(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl bg-white border border-[#E3E0D6] text-xs font-medium text-[#142A3B] shadow-2xs focus:outline-none focus:border-[#285C4D] focus:ring-1 focus:ring-[#285C4D] cursor-pointer"
              >
                {options.map((opt) => (
                  <option key={`b-${opt.version_id}`} value={opt.version_id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Contextual guidance */}
          {options.length <= 1 ? (
            <div className="mt-3 p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-center gap-2">
              <IconShield className="w-4 h-4 text-amber-700 shrink-0" />
              <span>
                You currently have 1 portfolio version saved. Build an additional portfolio or rebalance to compare two distinct allocations side-by-side.
              </span>
            </div>
          ) : isIdentical ? (
            <div className="mt-2 text-center text-xs text-[#526277]">
              Comparing the same portfolio version against itself. Pick a different target from the dropdown above to observe allocation and risk deltas.
            </div>
          ) : null}
        </div>

        {error && (
          <div className="my-3 p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs flex items-center gap-2">
            <IconAlertCircle className="w-4 h-4 text-red-600 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Modal Scrollable Body */}
        <div className="flex-1 overflow-y-auto py-4 space-y-5">
          {loading ? (
            <div className="py-16 text-center text-xs text-[#526277] space-y-2">
              <div className="inline-block w-6 h-6 border-2 border-[#285C4D]/30 border-t-[#285C4D] rounded-full animate-spin"></div>
              <p className="font-semibold text-[#142A3B]">Computing cross-portfolio deltas and holdings...</p>
            </div>
          ) : comparisonResult ? (
            <div className="space-y-5">
              {/* Visual Side-by-Side Summary Cards */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Side A Card */}
                <div className="p-4 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-bold text-[#142A3B] uppercase tracking-wider bg-white px-2 py-0.5 rounded border border-[#E3E0D6]">
                      BASELINE (SIDE A)
                    </span>
                    <div className="flex items-center gap-2">
                      {onSelectVersion && selectedA && (
                        <button
                          onClick={() => handleOpenInDashboard(selectedA.portfolio_id, selectedA.version_id)}
                          disabled={openingVersionId === selectedA.version_id}
                          type="button"
                          className="text-[11px] font-bold px-2 py-0.5 rounded bg-white hover:bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1] cursor-pointer disabled:opacity-50"
                        >
                          {openingVersionId === selectedA.version_id ? "Opening..." : "Open in Dashboard"}
                        </button>
                      )}
                      <span className="text-xs text-[#526277] font-semibold">
                        v#{comparisonResult.version_a.version_number}
                      </span>
                    </div>
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-[#142A3B] truncate">
                      {comparisonResult.version_a.portfolio_name || selectedA?.portfolio_name || "Portfolio A"}
                    </h3>
                    <div className="text-xs text-[#526277] flex items-center gap-2 mt-0.5">
                      <span className="font-bold text-[#285C4D]">
                        ₹{Number(comparisonResult.version_a.investment_amount).toLocaleString("en-IN")}
                      </span>
                      <span>•</span>
                      <span className="uppercase font-semibold text-[#4A5568]">
                        {(comparisonResult.version_a.risk_category || selectedA?.risk_category || "moderate").replace("_", " ")}
                      </span>
                      <span>•</span>
                      <span>{comparisonResult.version_a.holdings_count ?? selectedA?.holdings_count ?? 0} holdings</span>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-1 border-t border-[#E3E0D6]/60 text-xs">
                    <div>
                      <span className="text-[#526277] text-[10px] uppercase font-bold block">Exp Return</span>
                      <span className="font-bold text-[#142A3B]">{comparisonResult.version_a.expected_return_pct?.toFixed(2)}%</span>
                    </div>
                    <div>
                      <span className="text-[#526277] text-[10px] uppercase font-bold block">Volatility</span>
                      <span className="font-bold text-[#142A3B]">{comparisonResult.version_a.expected_volatility_pct?.toFixed(2)}%</span>
                    </div>
                    <div>
                      <span className="text-[#526277] text-[10px] uppercase font-bold block">Diversification</span>
                      <span className="font-bold text-[#285C4D]">{comparisonResult.version_a.diversification_score?.toFixed(1)}/100</span>
                    </div>
                  </div>
                </div>

                {/* Side B Card */}
                <div className="p-4 rounded-2xl bg-[#ECF3F0]/60 border border-[#C6D8D1] space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-bold text-[#285C4D] uppercase tracking-wider bg-white px-2 py-0.5 rounded border border-[#C6D8D1]">
                      TARGET (SIDE B)
                    </span>
                    <div className="flex items-center gap-2">
                      {onSelectVersion && selectedB && (
                        <button
                          onClick={() => handleOpenInDashboard(selectedB.portfolio_id, selectedB.version_id)}
                          disabled={openingVersionId === selectedB.version_id}
                          type="button"
                          className="text-[11px] font-bold px-2 py-0.5 rounded bg-white hover:bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1] cursor-pointer disabled:opacity-50"
                        >
                          {openingVersionId === selectedB.version_id ? "Opening..." : "Open in Dashboard"}
                        </button>
                      )}
                      <span className="text-xs text-[#285C4D] font-semibold">
                        v#{comparisonResult.version_b.version_number}
                      </span>
                    </div>
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-[#142A3B] truncate">
                      {comparisonResult.version_b.portfolio_name || selectedB?.portfolio_name || "Portfolio B"}
                    </h3>
                    <div className="text-xs text-[#526277] flex items-center gap-2 mt-0.5">
                      <span className="font-bold text-[#285C4D]">
                        ₹{Number(comparisonResult.version_b.investment_amount).toLocaleString("en-IN")}
                      </span>
                      <span>•</span>
                      <span className="uppercase font-semibold text-[#4A5568]">
                        {(comparisonResult.version_b.risk_category || selectedB?.risk_category || "moderate").replace("_", " ")}
                      </span>
                      <span>•</span>
                      <span>{comparisonResult.version_b.holdings_count ?? selectedB?.holdings_count ?? 0} holdings</span>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-1 border-t border-[#C6D8D1]/60 text-xs">
                    <div>
                      <span className="text-[#285C4D] text-[10px] uppercase font-bold block">Exp Return</span>
                      <span className="font-bold text-[#142A3B]">{comparisonResult.version_b.expected_return_pct?.toFixed(2)}%</span>
                    </div>
                    <div>
                      <span className="text-[#285C4D] text-[10px] uppercase font-bold block">Volatility</span>
                      <span className="font-bold text-[#142A3B]">{comparisonResult.version_b.expected_volatility_pct?.toFixed(2)}%</span>
                    </div>
                    <div>
                      <span className="text-[#285C4D] text-[10px] uppercase font-bold block">Diversification</span>
                      <span className="font-bold text-[#285C4D]">{comparisonResult.version_b.diversification_score?.toFixed(1)}/100</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Metric Deltas Highlights */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] shadow-2xs">
                  <div className="text-[11px] text-[#526277] font-bold uppercase tracking-wider">
                    Expected Return Delta
                  </div>
                  <div
                    className={`text-xl font-bold mt-1 tabular-nums flex items-center gap-1 ${
                      comparisonResult.deltas.delta_return_pct > 0
                        ? "text-[#166534]"
                        : comparisonResult.deltas.delta_return_pct < 0
                        ? "text-[#B91C1C]"
                        : "text-[#526277]"
                    }`}
                  >
                    {comparisonResult.deltas.delta_return_pct > 0 ? (
                      <IconArrowUpRight className="w-4 h-4" />
                    ) : comparisonResult.deltas.delta_return_pct < 0 ? (
                      <IconArrowDownRight className="w-4 h-4" />
                    ) : null}
                    <span>
                      {comparisonResult.deltas.delta_return_pct > 0 ? "+" : ""}
                      {comparisonResult.deltas.delta_return_pct.toFixed(2)}%
                    </span>
                  </div>
                  <div className="text-[11px] text-[#526277] mt-0.5">
                    {comparisonResult.version_a.expected_return_pct?.toFixed(2)}% &rarr; {comparisonResult.version_b.expected_return_pct?.toFixed(2)}%
                  </div>
                </div>

                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] shadow-2xs">
                  <div className="text-[11px] text-[#526277] font-bold uppercase tracking-wider">
                    Expected Volatility Delta
                  </div>
                  <div
                    className={`text-xl font-bold mt-1 tabular-nums flex items-center gap-1 ${
                      comparisonResult.deltas.delta_volatility_pct < 0
                        ? "text-[#166534]"
                        : comparisonResult.deltas.delta_volatility_pct > 0
                        ? "text-[#B45309]"
                        : "text-[#526277]"
                    }`}
                  >
                    <span>
                      {comparisonResult.deltas.delta_volatility_pct > 0 ? "+" : ""}
                      {comparisonResult.deltas.delta_volatility_pct.toFixed(2)}%
                    </span>
                  </div>
                  <div className="text-[11px] text-[#526277] mt-0.5">
                    {comparisonResult.version_a.expected_volatility_pct?.toFixed(2)}% &rarr; {comparisonResult.version_b.expected_volatility_pct?.toFixed(2)}%
                  </div>
                </div>

                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] shadow-2xs">
                  <div className="text-[11px] text-[#526277] font-bold uppercase tracking-wider">
                    Diversification Delta
                  </div>
                  <div
                    className={`text-xl font-bold mt-1 tabular-nums flex items-center gap-1 ${
                      comparisonResult.deltas.delta_diversification > 0
                        ? "text-[#285C4D]"
                        : comparisonResult.deltas.delta_diversification < 0
                        ? "text-[#B91C1C]"
                        : "text-[#526277]"
                    }`}
                  >
                    <span>
                      {comparisonResult.deltas.delta_diversification > 0 ? "+" : ""}
                      {comparisonResult.deltas.delta_diversification.toFixed(1)} pts
                    </span>
                  </div>
                  <div className="text-[11px] text-[#526277] mt-0.5">
                    {comparisonResult.version_a.diversification_score?.toFixed(1)} &rarr; {comparisonResult.version_b.diversification_score?.toFixed(1)} / 100
                  </div>
                </div>
              </div>

              {/* Narrated Version-to-Version Change Log (FR-D07) */}
              {comparisonResult.change_log && (
                <div className="p-4 sm:p-5 rounded-2xl bg-[#ECF3F0]/60 border border-[#C6D8D1] space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                      Narrated Change Log (v{comparisonResult.version_a.version_number} &rarr; v{comparisonResult.version_b.version_number})
                    </span>
                    <div className="flex flex-wrap gap-1.5 text-[11px] font-bold">
                      <span className="px-2 py-0.5 rounded bg-white text-[#166534] border border-[#BBF7D0]">
                        +{comparisonResult.change_log.counts.added} Added
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white text-[#991B1B] border border-[#FECACA]">
                        -{comparisonResult.change_log.counts.removed} Exited
                      </span>
                      <span className="px-2 py-0.5 rounded bg-white text-[#142A3B] border border-[#E3E0D6]">
                        {comparisonResult.change_log.counts.increased + comparisonResult.change_log.counts.trimmed} Adjusted
                      </span>
                    </div>
                  </div>
                  <p className="text-xs sm:text-sm font-bold text-[#142A3B]">
                    {comparisonResult.change_log.headline}
                  </p>
                  <p className="text-xs text-[#334155] leading-relaxed">
                    {comparisonResult.change_log.summary_text}
                  </p>
                  {comparisonResult.change_log.position_actions.length > 0 && (
                    <ul className="grid grid-cols-1 md:grid-cols-2 gap-1.5 pt-1 text-xs text-[#4A5568]">
                      {comparisonResult.change_log.position_actions.slice(0, 6).map((act, idx) => (
                        <li key={idx} className="bg-white/90 px-2.5 py-1.5 rounded-lg border border-[#E3E0D6]">
                          <strong className="text-[#142A3B]">{act.action}:</strong> {act.narrative}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              {/* Comparison Tabs (Stocks vs Sectors) */}
              <div className="rounded-2xl border border-[#E3E0D6] overflow-hidden bg-white shadow-xs">
                <div className="px-4 py-3 bg-[#FDFBF7] border-b border-[#E3E0D6] flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3">
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setActiveViewMode("stocks")}
                      type="button"
                      className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                        activeViewMode === "stocks"
                          ? "bg-[#142A3B] text-white shadow-2xs"
                          : "bg-white text-[#526277] border border-[#E3E0D6] hover:bg-[#F7F6F1]"
                      }`}
                    >
                      Individual Stocks ({comparisonResult.holdings_comparison.length})
                    </button>
                    <button
                      onClick={() => setActiveViewMode("sectors")}
                      type="button"
                      className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                        activeViewMode === "sectors"
                          ? "bg-[#142A3B] text-white shadow-2xs"
                          : "bg-white text-[#526277] border border-[#E3E0D6] hover:bg-[#F7F6F1]"
                      }`}
                    >
                      Sector Distribution ({sectorDifferences.length})
                    </button>
                  </div>

                  {activeViewMode === "stocks" && (
                    <input
                      type="text"
                      placeholder="Search stock or sector..."
                      value={searchFilter}
                      onChange={(e) => setSearchFilter(e.target.value)}
                      className="w-full sm:w-56 px-3 py-1.5 rounded-lg bg-white border border-[#E3E0D6] text-xs focus:outline-none focus:border-[#285C4D]"
                    />
                  )}
                </div>

                {/* Tab 1: Individual Stocks Table */}
                {activeViewMode === "stocks" && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase border-b border-[#E3E0D6] text-[11px] font-bold">
                        <tr>
                          <th className="px-4 py-3">Instrument &amp; Company</th>
                          <th className="px-4 py-3">Sector</th>
                          <th className="px-4 py-3 text-right">Baseline Wt (A)</th>
                          <th className="px-4 py-3 text-right">Target Wt (B)</th>
                          <th className="px-4 py-3 text-right">Weight Delta</th>
                          <th className="px-4 py-3 text-center">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E3E0D6]">
                        {filteredHoldings.map((item) => {
                          const isUp = item.weight_delta > 0;
                          const isDown = item.weight_delta < 0;
                          const inA = item.weight_version_a > 0;
                          const inB = item.weight_version_b > 0;

                          return (
                            <tr key={item.symbol} className="hover:bg-[#FDFBF7] transition-colors">
                              <td className="px-4 py-3 font-bold text-[#142A3B]">
                                <div>{item.symbol}</div>
                                <div className="text-[11px] font-normal text-[#526277] truncate max-w-[200px]">
                                  {item.security_name}
                                </div>
                              </td>
                              <td className="px-4 py-3 text-[#4A5568] font-medium">{item.sector_name}</td>
                              <td className="px-4 py-3 text-right font-medium tabular-nums">
                                {item.weight_version_a > 0 ? `${item.weight_version_a.toFixed(2)}%` : "—"}
                              </td>
                              <td className="px-4 py-3 text-right font-medium tabular-nums">
                                {item.weight_version_b > 0 ? `${item.weight_version_b.toFixed(2)}%` : "—"}
                              </td>
                              <td className="px-4 py-3 text-right font-bold tabular-nums">
                                <span
                                  className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                                    isUp
                                      ? "bg-[#F0FDF4] text-[#166534] border border-[#BBF7D0]"
                                      : isDown
                                      ? "bg-[#FEF2F2] text-[#B91C1C] border border-[#FECACA]"
                                      : "text-[#526277]"
                                  }`}
                                >
                                  {isUp ? "+" : ""}
                                  {item.weight_delta.toFixed(2)}%
                                </span>
                              </td>
                              <td className="px-4 py-3 text-center">
                                {inA && inB ? (
                                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                                    Both Held
                                  </span>
                                ) : inB ? (
                                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-green-50 text-green-700 border border-green-200">
                                    + Added in B
                                  </span>
                                ) : (
                                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200">
                                    Removed in B
                                  </span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}

                {/* Tab 2: Sector Distribution Table */}
                {activeViewMode === "sectors" && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase border-b border-[#E3E0D6] text-[11px] font-bold">
                        <tr>
                          <th className="px-4 py-3">Economic Sector</th>
                          <th className="px-4 py-3 text-right">Baseline Wt (A)</th>
                          <th className="px-4 py-3 text-right">Target Wt (B)</th>
                          <th className="px-4 py-3 text-right">Net Sector Shift</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E3E0D6]">
                        {sectorDifferences.map((sec) => {
                          const isUp = sec.delta > 0;
                          const isDown = sec.delta < 0;
                          return (
                            <tr key={sec.sector} className="hover:bg-[#FDFBF7] transition-colors">
                              <td className="px-4 py-3 font-bold text-[#142A3B]">{sec.sector}</td>
                              <td className="px-4 py-3 text-right font-medium tabular-nums">
                                {sec.weightA.toFixed(2)}%
                              </td>
                              <td className="px-4 py-3 text-right font-medium tabular-nums">
                                {sec.weightB.toFixed(2)}%
                              </td>
                              <td className="px-4 py-3 text-right font-bold tabular-nums">
                                <span
                                  className={`px-2 py-0.5 rounded text-[11px] font-bold ${
                                    isUp
                                      ? "bg-[#F0FDF4] text-[#166534] border border-[#BBF7D0]"
                                      : isDown
                                      ? "bg-[#FEF2F2] text-[#B91C1C] border border-[#FECACA]"
                                      : "text-[#526277]"
                                  }`}
                                >
                                  {isUp ? "+" : ""}
                                  {sec.delta.toFixed(2)}%
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="py-16 text-center text-xs text-[#526277]">
              Choose two portfolios or versions from the dropdowns above to generate comparison metrics.
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="pt-4 border-t border-[#E3E0D6] flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div className="text-[11px] text-[#526277]">
            Lucid Risk Advisory: Comparative models reflect mathematical weight deltas and historical factor sensitivities.
          </div>
          <div className="flex items-center gap-2">
            {selectedB && onBacktestVersion && (
              <button
                type="button"
                onClick={() => {
                  onBacktestVersion(selectedB.portfolio_id, selectedB.version_id);
                  onClose();
                }}
                className="px-4 py-2.5 rounded-xl bg-[#ECF3F0] hover:bg-[#DDF0E8] border border-[#C6D8D1] text-[#285C4D] text-xs font-bold transition-all cursor-pointer"
              >
                Backtest This Portfolio (v#{selectedB.version_number})
              </button>
            )}
            <button
              onClick={onClose}
              type="button"
              className="px-5 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-bold transition-all cursor-pointer shadow-xs"
            >
              Close Comparison
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default VersionComparisonModal;
