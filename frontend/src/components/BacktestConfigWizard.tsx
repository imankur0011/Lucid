"use client";

/**
 * Multi-step configuration wizard for historical basket (Mode A) and point-in-time (Mode B) backtests.
 * Supports importing Lucid portfolios, manual stock search, CSV upload, preflight checks, and execution.
 */
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  BacktestHoldingItem,
  BacktestImportPortfolio,
  BacktestImportValidationResult,
  BacktestMetadataResponse,
  BacktestPreflightResponse,
  BacktestReadinessReport,
  SecuritySearchCandidate,
  createBacktestRun,
  downloadBacktestCsvTemplate,
  fetchBacktestImportSources,
  fetchBacktestMetadata,
  fetchBacktestReadiness,
  fetchBacktestStatus,
  runBacktestPreflight,
  searchMarketSecurities,
  uploadBacktestCsv,
  validateBacktestImport,
} from "../lib/api";
import { IconAlertCircle, IconDownload, IconPlus, IconSearch, IconTrash, IconTrendingUp, IconUpload } from "./icons";

interface BacktestConfigWizardProps {
  preloadPortfolio?: { portfolioId: string; versionId?: string } | null;
  duplicateConfig?: Record<string, unknown> | null;
  onCancel: () => void;
  onCompleted: (backtestId: string) => void;
}

/** Collects holdings, dates, rebalancing, cost, and benchmark settings to validate and launch a backtest run. */
export function BacktestConfigWizard({
  preloadPortfolio,
  duplicateConfig,
  onCancel,
  onCompleted,
}: BacktestConfigWizardProps) {
  const [metadata, setMetadata] = useState<BacktestMetadataResponse | null>(null);
  const [importSources, setImportSources] = useState<BacktestImportPortfolio[]>([]);

  // Import state
  const [sourceTab, setSourceTab] = useState<"lucid" | "manual" | "csv">("lucid");
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<string>("");
  const [selectedVersionId, setSelectedVersionId] = useState<string>("");
  const [holdings, setHoldings] = useState<BacktestHoldingItem[]>([]);
  const [originalLucidHoldings, setOriginalLucidHoldings] = useState<BacktestHoldingItem[]>([]);
  const [csvValidation, setCsvValidation] = useState<BacktestImportValidationResult | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  // Manual search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SecuritySearchCandidate[]>([]);
  const [searching, setSearching] = useState(false);

  // Simulation parameters
  const [title, setTitle] = useState("");
  const [backtestMode, setBacktestMode] = useState<"MODE_A_HISTORICAL_BASKET" | "MODE_B_POINT_IN_TIME">(
    "MODE_A_HISTORICAL_BASKET",
  );
  const [pitUniverseCode, setPitUniverseCode] = useState<string>("NIFTY_50");
  const [styleBenchmarkCode, setStyleBenchmarkCode] = useState<string>("NIFTY_MIDCAP_150");
  const [riskCategory, setRiskCategory] = useState<string>("moderate");
  const [regimeTiltEnabled, setRegimeTiltEnabled] = useState<boolean>(true);
  const [modeBMaxHoldings, setModeBMaxHoldings] = useState<string>("12");
  const [readiness, setReadiness] = useState<BacktestReadinessReport | null>(null);
  const [readinessLoading, setReadinessLoading] = useState<boolean>(false);
  const [initialCapital, setInitialCapital] = useState<string>("100000");
  const [cashReservePct, setCashReservePct] = useState<string>("0");
  const [datePreset, setDatePreset] = useState<string>("1Y");
  const [customStartDate, setCustomStartDate] = useState<string>("");
  const [customEndDate, setCustomEndDate] = useState<string>("");
  const [allocationMethod, setAllocationMethod] = useState<"lucid_recommended" | "equal_weight" | "custom">(
    "lucid_recommended",
  );
  const [rebalanceFrequency, setRebalanceFrequency] = useState<string>("monthly");
  const [driftThresholdPct, setDriftThresholdPct] = useState<string>("5");
  const [dividendHandling, setDividendHandling] = useState<"reinvest_pro_rata" | "accumulate_cash">(
    "reinvest_pro_rata",
  );
  const [includeCosts, setIncludeCosts] = useState<boolean>(true);
  const [brokerProfileId, setBrokerProfileId] = useState<string>("zerodha");
  const [customBrokeragePct, setCustomBrokeragePct] = useState<string>("");
  const [customBrokerageFlat, setCustomBrokerageFlat] = useState<string>("");
  const [slippageBps, setSlippageBps] = useState<string>("5");
  const [includeDpCharges, setIncludeDpCharges] = useState<boolean>(true);
  const [dpAccountType, setDpAccountType] = useState<"standard" | "female_primary" | "custom_dp" | "none">("standard");
  const [customDpCharge, setCustomDpCharge] = useState<string>("15.34");
  const [missingDataPolicy, setMissingDataPolicy] = useState<"common_start" | "strict_fail">("common_start");
  const [allowPriFallback, setAllowPriFallback] = useState<boolean>(false);

  // Preflight & Execution status
  const [initLoading, setInitLoading] = useState<boolean>(true);
  const [preflight, setPreflight] = useState<BacktestPreflightResponse | null>(null);
  const [preflightLoading, setPreflightLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [runProgressMsg, setRunProgressMsg] = useState<string>("");
  const [runError, setRunError] = useState<string | null>(null);
  const isMountedRef = React.useRef(true);
  const universeReqIdRef = React.useRef(0);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  // Fetches saved portfolios and backtest readiness metadata when the wizard opens.
  const loadInitialConfig = useCallback(async (isActive?: () => boolean, preserveEdits = false) => {
    const withTransientRetry = async <T,>(fn: () => Promise<T>, maxRetries = 2): Promise<T> => {
      let lastErr: unknown;
      for (let attempt = 0; attempt <= maxRetries; attempt++) {
        try {
          return await fn();
        } catch (err) {
          lastErr = err;
          const msg = (err instanceof Error ? err.message : String(err)).toLowerCase();
          const isTransient =
            msg.includes("load failed") ||
            msg.includes("failed to fetch") ||
            msg.includes("networkerror") ||
            msg.includes("network request failed");
          if (!isTransient || attempt === maxRetries) {
            throw err;
          }
          await new Promise((resolve) => setTimeout(resolve, 400 * (attempt + 1)));
          if (isActive && !isActive()) throw err;
        }
      }
      throw lastErr;
    };

    try {
      const [metaRes, sourcesRes] = await Promise.allSettled([
        withTransientRetry(() => fetchBacktestMetadata()),
        withTransientRetry(() => fetchBacktestImportSources()),
      ]);
      if (isActive && !isActive()) return;

      const errs: string[] = [];
      if (metaRes.status === "fulfilled") {
        const meta = metaRes.value;
        setMetadata(meta);
        if (!preserveEdits) {
          setCustomEndDate(meta.max_date);
          const parts = meta.max_date.split("-").map(Number);
          const safeYr = (parts[0] || 2026) - 1;
          const safeMo = parts[1] || 1;
          const safeDay = Math.min(parts[2] || 1, safeMo === 2 && (safeYr % 4 !== 0 || (safeYr % 100 === 0 && safeYr % 400 !== 0)) ? 28 : parts[2] || 1);
          const iso1Y = `${String(safeYr).padStart(4, "0")}-${String(safeMo).padStart(2, "0")}-${String(safeDay).padStart(2, "0")}`;
          setCustomStartDate(iso1Y < meta.min_date ? meta.min_date : iso1Y);
        }
      } else {
        const raw = metaRes.reason instanceof Error ? metaRes.reason.message : "Failed to load metadata";
        errs.push(raw);
      }

      if (duplicateConfig && !preserveEdits) {
        const dupHoldings = (duplicateConfig.holdings as BacktestHoldingItem[]) || [];
        setHoldings(dupHoldings);
        setSourceTab(duplicateConfig.portfolio_id ? "lucid" : "manual");
        if (duplicateConfig.portfolio_id) {
          setSelectedPortfolioId(String(duplicateConfig.portfolio_id));
        }
        if (duplicateConfig.portfolio_version_id) {
          setSelectedVersionId(String(duplicateConfig.portfolio_version_id));
        }
        setTitle(String(duplicateConfig.title || ""));
        if (
          duplicateConfig.backtest_mode === "MODE_A_HISTORICAL_BASKET" ||
          duplicateConfig.backtest_mode === "MODE_B_POINT_IN_TIME"
        ) {
          setBacktestMode(duplicateConfig.backtest_mode);
        }
        if (duplicateConfig.pit_universe_code) {
          setPitUniverseCode(String(duplicateConfig.pit_universe_code));
        }
        if (duplicateConfig.style_benchmark_code) {
          setStyleBenchmarkCode(String(duplicateConfig.style_benchmark_code));
        }
        if (typeof duplicateConfig.regime_tilt_enabled === "boolean") {
          setRegimeTiltEnabled(duplicateConfig.regime_tilt_enabled);
        }
        if (duplicateConfig.risk_category) {
          setRiskCategory(String(duplicateConfig.risk_category));
        }
        if (duplicateConfig.mode_b_max_holdings != null && Number.isFinite(Number(duplicateConfig.mode_b_max_holdings))) {
          setModeBMaxHoldings(String(duplicateConfig.mode_b_max_holdings));
        }
        setInitialCapital(String(duplicateConfig.initial_capital || "100000"));
        if (duplicateConfig.cash_reserve_pct != null) {
          setCashReservePct(String(duplicateConfig.cash_reserve_pct));
        }
        setAllocationMethod(
          (duplicateConfig.allocation_method as "lucid_recommended" | "equal_weight" | "custom") || "custom",
        );
        setRebalanceFrequency(String(duplicateConfig.rebalance_frequency || "monthly"));
        if (duplicateConfig.drift_threshold_pct != null) {
          setDriftThresholdPct(String(duplicateConfig.drift_threshold_pct));
        }
        if (
          duplicateConfig.dividend_handling === "reinvest_pro_rata" ||
          duplicateConfig.dividend_handling === "accumulate_cash"
        ) {
          setDividendHandling(duplicateConfig.dividend_handling);
        }
        if (duplicateConfig.start_date && duplicateConfig.end_date) {
          setDatePreset("CUSTOM");
          setCustomStartDate(String(duplicateConfig.start_date));
          setCustomEndDate(String(duplicateConfig.end_date));
        }
        if (typeof duplicateConfig.include_transaction_costs === "boolean") {
          setIncludeCosts(duplicateConfig.include_transaction_costs);
        }
        if (duplicateConfig.broker_profile_id) {
          setBrokerProfileId(String(duplicateConfig.broker_profile_id));
        }
        if (duplicateConfig.custom_brokerage_pct != null) {
          setCustomBrokeragePct(String(duplicateConfig.custom_brokerage_pct));
        }
        if (duplicateConfig.custom_brokerage_flat != null) {
          setCustomBrokerageFlat(String(duplicateConfig.custom_brokerage_flat));
        }
        if (duplicateConfig.slippage_bps != null) {
          setSlippageBps(String(duplicateConfig.slippage_bps));
        }
        if (typeof duplicateConfig.include_dp_charges === "boolean") {
          setIncludeDpCharges(duplicateConfig.include_dp_charges);
        }
        if (
          duplicateConfig.dp_account_type === "standard" ||
          duplicateConfig.dp_account_type === "female_primary" ||
          duplicateConfig.dp_account_type === "custom_dp" ||
          duplicateConfig.dp_account_type === "none"
        ) {
          setDpAccountType(duplicateConfig.dp_account_type);
        }
        if (duplicateConfig.custom_dp_charge != null) {
          setCustomDpCharge(String(duplicateConfig.custom_dp_charge));
        }
      }

      if (sourcesRes.status === "fulfilled") {
        const list = sourcesRes.value.portfolios || [];
        setImportSources(list);

        if (!duplicateConfig && !preserveEdits && list.length > 0) {
          const targetPort =
            (preloadPortfolio?.portfolioId &&
              list.find((p) => p.portfolio_id === preloadPortfolio.portfolioId)) ||
            list[0];
          setSelectedPortfolioId(targetPort.portfolio_id);
          const targetVer =
            (preloadPortfolio?.versionId &&
              targetPort.versions.find((v) => v.portfolio_version_id === preloadPortfolio.versionId)) ||
            targetPort.versions[0];
          if (targetVer) {
            setSelectedVersionId(targetVer.portfolio_version_id);
            setHoldings(targetVer.holdings);
            setOriginalLucidHoldings(targetVer.holdings);
            setAllocationMethod("lucid_recommended");
          }
        }
      } else {
        const raw = sourcesRes.reason instanceof Error ? sourcesRes.reason.message : "Failed to load saved portfolios";
        errs.push(raw);
      }

      if (errs.length > 0) {
        const hasNetworkErr = errs.some((m) => {
          const low = m.toLowerCase();
          return low.includes("load failed") || low.includes("failed to fetch") || low.includes("network");
        });
        setImportError(
          hasNetworkErr
            ? "Unable to reach the Lucid backend API while loading backtest settings. Ensure the backend service is running and click Retry."
            : errs[0],
        );
      } else {
        setImportError(null);
      }
    } finally {
      if (!isActive || isActive()) {
        setInitLoading(false);
      }
    }
  }, [preloadPortfolio, duplicateConfig]);

  useEffect(() => {
    let active = true;
    loadInitialConfig(() => active);
    return () => {
      active = false;
    };
  }, [loadInitialConfig]);

  // Looks up the currently selected saved portfolio from the loaded list.
  const currentSelectedPortfolio = useMemo(
    () => importSources.find((p) => p.portfolio_id === selectedPortfolioId) || null,
    [importSources, selectedPortfolioId],
  );

  /** Switches the selected Lucid portfolio and loads its latest version's holdings into the wizard. */
  const handleSelectPortfolio = (pid: string) => {
    setSelectedPortfolioId(pid);
    const port = importSources.find((p) => p.portfolio_id === pid);
    if (port && port.versions.length > 0) {
      const v = port.versions[0];
      setSelectedVersionId(v.portfolio_version_id);
      setHoldings(v.holdings);
      setOriginalLucidHoldings(v.holdings);
      setAllocationMethod("lucid_recommended");
      setPreflight(null);
    }
  };

  /** Loads holdings from the chosen historical version of the currently selected portfolio. */
  const handleSelectVersion = (vid: string) => {
    setSelectedVersionId(vid);
    const v = currentSelectedPortfolio?.versions.find((x) => x.portfolio_version_id === vid);
    if (v) {
      setHoldings(v.holdings);
      setOriginalLucidHoldings(v.holdings);
      setAllocationMethod("lucid_recommended");
      setPreflight(null);
    }
  };

  /** Queries NSE/BSE security master matches for the current manual stock search term. */
  const handleSearchStock = async () => {
    const q = searchQuery.trim();
    if (!q) return;
    setSearching(true);
    setImportError(null);
    try {
      const res = await searchMarketSecurities(q, 8);
      setSearchResults(res.candidate_matches || []);
      if ((res.candidate_matches || []).length === 0) {
        setImportError(`No matching NSE/BSE security found for "${q}".`);
      }
    } catch (err: unknown) {
      setImportError(err instanceof Error ? err.message : "Security lookup failed");
    } finally {
      setSearching(false);
    }
  };

  /** Validates a selected stock candidate via the backend and appends it to the basket if eligible. */
  const handleAddManualStock = async (cand: SecuritySearchCandidate) => {
    setImportError(null);
    const nextList = [
      ...holdings,
      {
        symbol: cand.symbol,
        company_name: cand.company_name,
        exchange: cand.exchange || "NSE",
        isin: cand.isin || null,
        sector_name: cand.sector || "Indian Equities",
        weight_pct: holdings.length === 0 ? 100 : 0,
      },
    ];
    try {
      const val = await validateBacktestImport(
        nextList.map((h) => ({
          symbol: h.symbol,
          exchange: h.exchange,
          isin: h.isin,
          weight_pct: h.weight_pct,
        })),
      );
      if (val.duplicate_items.length > 0) {
        setImportError(val.duplicate_items[0].reason);
        return;
      }
      if (val.invalid_items.length > 0 || val.inactive_items.length > 0 || val.unsupported_items.length > 0) {
        setImportError(
          val.invalid_items[0]?.reason ||
            val.inactive_items[0]?.reason ||
            val.unsupported_items[0]?.reason ||
            "Security cannot be added.",
        );
        return;
      }
      setHoldings(val.valid_items);
      setSearchResults([]);
      setSearchQuery("");
      setPreflight(null);
    } catch (err: unknown) {
      setImportError(err instanceof Error ? err.message : "Validation failed");
    }
  };

  /** Uploads a holdings CSV file for server validation and adopts any valid rows into the staged basket. */
  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setImportError(null);
    setPreflight(null);
    try {
      const res = await uploadBacktestCsv(file);
      setCsvValidation(res);
      if (res.valid_items.length > 0) {
        setHoldings(res.valid_items);
        const allWeighted = res.valid_items.every((x) => typeof x.weight_pct === "number" && (x.weight_pct ?? 0) > 0);
        setAllocationMethod(allWeighted ? "custom" : "equal_weight");
      }
    } catch (err: unknown) {
      setImportError(err instanceof Error ? err.message : "CSV upload failed");
    }
  };

  // Normalizes displayed holding weights according to Lucid, equal, or custom weighting.
  const normalizedDisplayHoldings = useMemo(() => {
    const cashNum = Math.max(0, Math.min(99, Number(cashReservePct) || 0));
    const investable = 100 - cashNum;
    if (allocationMethod === "equal_weight" && holdings.length > 0) {
      const eq = investable / holdings.length;
      return holdings.map((h) => ({ ...h, weight_pct: Number(eq.toFixed(2)) }));
    }
    return holdings;
  }, [holdings, allocationMethod, cashReservePct]);

  // Sums the displayed holding weights so the UI can validate they total 100%.
  const totalWeightsPct = useMemo(
    () => normalizedDisplayHoldings.reduce((acc, h) => acc + Number(h.weight_pct || 0), 0),
    [normalizedDisplayHoldings],
  );
  const cashNum = Math.max(0, Math.min(99, Number(cashReservePct) || 0));
  const combinedTotal = totalWeightsPct + (allocationMethod === "custom" ? cashNum : 0);

  /** Loads the live 8-row PostgreSQL data readiness report for the current mode, universe, and window. */
  const handleLoadReadiness = async () => {
    setReadinessLoading(true);
    setRunError(null);
    try {
      const rep = await fetchBacktestReadiness({
        backtest_mode: backtestMode,
        pit_universe_code: pitUniverseCode,
        date_preset: datePreset,
        start_date: datePreset === "CUSTOM" ? customStartDate : undefined,
        end_date: datePreset === "CUSTOM" ? customEndDate : undefined,
      });
      setReadiness(rep);
    } catch (err: unknown) {
      setRunError(err instanceof Error ? err.message : "Failed to load historical data readiness");
    } finally {
      setReadinessLoading(false);
    }
  };

  /** Runs backend coverage and TRI benchmark preflight checks for the current basket and date range. */
  const handleRunPreflight = async () => {
    if (!isModeBUniverse && normalizedDisplayHoldings.length === 0) return;
    setPreflightLoading(true);
    setRunError(null);
    try {
      const res = await runBacktestPreflight({
        holdings: isModeBUniverse
          ? []
          : normalizedDisplayHoldings.map((h) => ({
              symbol: h.symbol,
              exchange: h.exchange,
              isin: h.isin,
              weight_pct: h.weight_pct,
            })),
        date_preset: datePreset,
        start_date: datePreset === "CUSTOM" ? customStartDate : undefined,
        end_date: datePreset === "CUSTOM" ? customEndDate : undefined,
        backtest_mode: backtestMode,
        pit_universe_code: pitUniverseCode,
        allow_price_index_fallback: allowPriFallback,
      });
      setPreflight(res);
      const rRep = (res as unknown as { readiness_report?: BacktestReadinessReport }).readiness_report;
      if (rRep) setReadiness(rRep);
      if (res.mode_b_error) {
        setRunError(res.mode_b_error);
      }
    } catch (err: unknown) {
      setRunError(err instanceof Error ? err.message : "Preflight check failed");
    } finally {
      setPreflightLoading(false);
    }
  };

  const isModeBUniverse = backtestMode === "MODE_B_POINT_IN_TIME" && pitUniverseCode !== "CUSTOM_BASKET";

  /** Updates the Mode B point-in-time universe selection and refreshes eligible metadata bounds. */
  const handlePitUniverseChange = async (nextCode: string) => {
    setPitUniverseCode(nextCode);
    setReadiness(null);
    setPreflight(null);
    const reqId = ++universeReqIdRef.current;
    try {
      const m = await fetchBacktestMetadata(nextCode);
      if (isMountedRef.current && reqId === universeReqIdRef.current) {
        setMetadata(m);
      }
    } catch (err: unknown) {
      if (isMountedRef.current && reqId === universeReqIdRef.current) {
        setRunError(err instanceof Error ? err.message : "Failed to refresh universe availability metadata.");
      }
    }
  };

  /** Validates form inputs, submits the backtest run payload to the API, and polls until completion. */
  const handleExecuteBacktest = async () => {
    setRunError(null);
    const capNum = Number(initialCapital);
    if (!Number.isFinite(capNum) || capNum < 1000) {
      setRunError("Initial investment amount must be at least ₹1,000.");
      return;
    }
    if (datePreset === "CUSTOM") {
      if (!customStartDate || !customEndDate) {
        setRunError("Please select both a start date and an end date for a custom period.");
        return;
      }
      if (customStartDate > customEndDate) {
        setRunError("Custom start date cannot be after end date.");
        return;
      }
      if (metadata && (customStartDate < metadata.min_date || customEndDate > metadata.max_date)) {
        setRunError(`Custom dates must fall within ${metadata.min_date} to ${metadata.max_date} IST.`);
        return;
      }
    }
    const maxHoldingsNum = Number(modeBMaxHoldings || 12);
    if (backtestMode === "MODE_B_POINT_IN_TIME" && (!Number.isFinite(maxHoldingsNum) || maxHoldingsNum < 3 || maxHoldingsNum > 50)) {
      setRunError("Mode B Max Rebalance Holdings must be a number between 3 and 50.");
      return;
    }
    if (includeCosts) {
      const slipNum = Number(slippageBps || 0);
      if (!Number.isFinite(slipNum) || slipNum < 0 || slipNum > 500) {
        setRunError("Slippage must be between 0 and 500 bps.");
        return;
      }
    }
    if (!isModeBUniverse && normalizedDisplayHoldings.length === 0) {
      setRunError("Select or import at least one valid stock before running a backtest.");
      return;
    }
    if (!isModeBUniverse && allocationMethod === "custom" && Math.abs(combinedTotal - 100) > 0.5) {
      setRunError(`Custom stock weights (${totalWeightsPct.toFixed(2)}%) + cash (${cashNum.toFixed(2)}%) must equal 100%.`);
      return;
    }

    setRunning(true);
    setRunProgressMsg("Preparing backtest job...");
    try {
      const payload: Record<string, unknown> = {
        title: title.trim() || undefined,
        backtest_mode: backtestMode,
        pit_universe_code: backtestMode === "MODE_B_POINT_IN_TIME" ? pitUniverseCode : undefined,
        style_benchmark_code: styleBenchmarkCode,
        risk_category: riskCategory,
        regime_tilt_enabled: regimeTiltEnabled,
        mode_b_max_holdings: backtestMode === "MODE_B_POINT_IN_TIME" ? Math.max(3, Math.min(50, Number(modeBMaxHoldings || 12))) : undefined,
        source_type: isModeBUniverse ? "manual" : (sourceTab === "lucid" ? "lucid_portfolio" : sourceTab === "csv" ? "csv" : "manual"),
        portfolio_id: !isModeBUniverse && sourceTab === "lucid" && selectedPortfolioId ? selectedPortfolioId : undefined,
        portfolio_version_id: !isModeBUniverse && sourceTab === "lucid" && selectedVersionId ? selectedVersionId : undefined,
        holdings: isModeBUniverse
          ? []
          : normalizedDisplayHoldings.map((h) => ({
              symbol: h.symbol,
              exchange: h.exchange,
              isin: h.isin,
              weight_pct: h.weight_pct,
            })),
        initial_capital: capNum,
        cash_reserve_pct: allocationMethod === "lucid_recommended" ? 0 : cashNum,
        date_preset: datePreset,
        start_date: datePreset === "CUSTOM" ? customStartDate : undefined,
        end_date: datePreset === "CUSTOM" ? customEndDate : undefined,
        allocation_method: allocationMethod,
        rebalance_frequency: rebalanceFrequency,
        drift_threshold_pct: rebalanceFrequency === "drift_threshold" ? Number(driftThresholdPct || 5) : undefined,
        dividend_handling: dividendHandling,
        include_transaction_costs: includeCosts,
        broker_profile_id: brokerProfileId,
        custom_brokerage_pct:
          brokerProfileId === "custom_pct" && customBrokeragePct ? Number(customBrokeragePct) : undefined,
        custom_brokerage_flat:
          brokerProfileId === "custom_flat" && customBrokerageFlat ? Number(customBrokerageFlat) : undefined,
        slippage_bps: includeCosts ? Number(slippageBps || 0) : 0,
        include_dp_charges: includeCosts && includeDpCharges && dpAccountType !== "none",
        dp_account_type: includeCosts && includeDpCharges ? dpAccountType : "none",
        custom_dp_charge:
          includeCosts && includeDpCharges && dpAccountType === "custom_dp" && customDpCharge !== ""
            ? Number(customDpCharge)
            : undefined,
        missing_data_policy: missingDataPolicy,
        allow_price_index_fallback: allowPriFallback,
        run_sync: false,
      };

      const created = await createBacktestRun(payload);
      const bId = created.backtest_id;

      // Poll persisted status cleanly until terminal completion, failure, or component unmount
      let attempts = 0;
      while (attempts < 120) {
        if (!isMountedRef.current) return;
        const st = await fetchBacktestStatus(bId);
        if (!isMountedRef.current) return;
        const statusStr = String(st.status || "preparing");
        setRunProgressMsg(String(st.status_message || `Status: ${statusStr}`));
        if (statusStr === "completed" || statusStr === "completed_with_warnings") {
          setRunning(false);
          onCompleted(bId);
          return;
        }
        if (statusStr === "failed" || statusStr === "cancelled") {
          setRunError(String(st.error_message || st.status_message || "Backtest execution failed."));
          setRunning(false);
          return;
        }
        attempts += 1;
        await new Promise((r) => setTimeout(r, 750));
      }
      if (isMountedRef.current) {
        setRunError("Backtest timed out waiting for completion. Check saved backtests overview.");
        setRunning(false);
      }
    } catch (err: unknown) {
      setRunError(err instanceof Error ? err.message : "Failed to run backtest");
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6" data-testid="backtest-config-wizard">
      {/* Header */}
      <div className="p-5 sm:p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <button type="button" onClick={onCancel} className="text-xs font-bold text-[var(--brand-primary)] hover:underline cursor-pointer">
            ← Back to Backtesting Overview
          </button>
          <h1 className="text-xl sm:text-2xl font-editorial text-[var(--text-primary)] mt-1">Configure &amp; Run Historical Backtest</h1>
          <p className="text-xs text-[var(--text-muted)] mt-0.5">
            Import a Lucid portfolio or custom stocks, choose any date window across the last 5 years{" "}
            {metadata ? `(${metadata.min_date} to ${metadata.max_date} IST)` : "(rolling 5-year IST window)"}, and compare against Nifty 50 TRI &amp; Nifty 500 TRI.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 w-full">
          <button
            type="button"
            onClick={() => setBacktestMode("MODE_A_HISTORICAL_BASKET")}
            className={`p-4 rounded-xl text-left cursor-pointer border transition-colors ${
              backtestMode === "MODE_A_HISTORICAL_BASKET"
                ? "bg-[#142A3B] text-white border-[#142A3B]"
                : "bg-[#F7F6F1] text-[#142A3B] border-[#E3E0D6] hover:bg-[#EFECE4]"
            }`}
          >
            <div className="text-[11px] font-bold uppercase tracking-wider opacity-80">Option A &bull; Retrospective</div>
            <div className="text-sm font-bold mt-0.5">Current Recommendations — Historical Simulation</div>
            <p className={`text-xs mt-1 leading-relaxed ${backtestMode === "MODE_A_HISTORICAL_BASKET" ? "text-white/80" : "text-[#526277]"}`}>
              See how your currently recommended Lucid portfolio would have performed over a selected historical period (selection-bias disclosed).
            </p>
          </button>
          <button
            type="button"
            onClick={() => setBacktestMode("MODE_B_POINT_IN_TIME")}
            className={`p-4 rounded-xl text-left cursor-pointer border transition-colors ${
              backtestMode === "MODE_B_POINT_IN_TIME"
                ? "bg-[#142A3B] text-white border-[#142A3B]"
                : "bg-[#F7F6F1] text-[#142A3B] border-[#E3E0D6] hover:bg-[#EFECE4]"
            }`}
            title={metadata?.modes.MODE_B_POINT_IN_TIME.description}
          >
            <div className="text-[11px] font-bold uppercase tracking-wider opacity-80">
              Option B &bull; Point-in-Time {metadata?.modes.MODE_B_POINT_IN_TIME.available ? "(Research Replay)" : "(Gated)"}
            </div>
            <div className="text-sm font-bold mt-0.5">Historical Strategy Replay — Zero Look-Ahead</div>
            <p className={`text-xs mt-1 leading-relaxed ${backtestMode === "MODE_B_POINT_IN_TIME" ? "text-white/80" : "text-[#526277]"}`}>
              Travel back in time, reconstruct only the filings, constituents, prices &amp; VIX known then, and re-run stock selection at every rebalance.
            </p>
          </button>
        </div>
      </div>

      {backtestMode === "MODE_B_POINT_IN_TIME" && (
        <div className="p-5 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
          {!metadata?.modes.MODE_B_POINT_IN_TIME.available ? (
            <div className="p-4 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] space-y-1">
              <strong className="block">Mode B Currently Unavailable (Strict Non-Substitution Enforced) &mdash; {pitUniverseCode}</strong>
              <p>{metadata?.modes.MODE_B_POINT_IN_TIME.description}</p>
            </div>
          ) : (
            <div className="p-3.5 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-xs text-[#065F46] space-y-1">
              <strong className="block">Mode B Ready — Zero-Look-Ahead Point-in-Time Engine Active</strong>
              <p>{metadata?.modes.MODE_B_POINT_IN_TIME.description}</p>
              <p className="text-[11px] text-[#047857]">
                Uses historical index constituents, NSE XBRL filings stamped by filing date, trailing prices, and India VIX/Nifty regime strictly &le; each rebalance date. Historical news sentiment &amp; Gemini LLM agents are excluded (no free multi-year RSS archive; prevents LLM memorization bias).
              </p>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
            <label className="space-y-1">
              <span className="font-bold text-[#142A3B] block">Point-in-Time Universe</span>
              <select
                value={pitUniverseCode}
                onChange={(e) => handlePitUniverseChange(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#D8D4C9] bg-[#FCFBF8] text-[#142A3B] font-medium"
                data-testid="pit-universe-select"
              >
                {(
                  metadata?.pit_universes || [
                    { id: "NIFTY_50", label: "Nifty 50 Historical Ledger (2021–2026 Verified)", evidence: "verified" },
                    { id: "NIFTY_500", label: "Nifty 500 Universe (Official Snapshot)", evidence: "official_snapshot" },
                    { id: "NIFTY_MIDCAP_150", label: "Nifty Midcap 150 (Official Snapshot)", evidence: "official_snapshot" },
                    { id: "NIFTY_SMALLCAP_250", label: "Nifty Smallcap 250 (Official Snapshot)", evidence: "official_snapshot" },
                    { id: "SURVIVORSHIP_NSE_ALL", label: "Survivorship-Free NSE Pool (Incl. Delisted)", evidence: "survivorship_nse_master" },
                  ]
                ).map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="font-bold text-[#142A3B] block">Fixed Investor Profile</span>
              <select
                value={riskCategory}
                onChange={(e) => setRiskCategory(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#D8D4C9] bg-[#FCFBF8] text-[#142A3B] font-medium"
                data-testid="mode-b-risk-select"
              >
                <option value="very_conservative">Very Conservative</option>
                <option value="conservative">Conservative</option>
                <option value="moderate">Moderate</option>
                <option value="growth">Growth</option>
                <option value="aggressive">Aggressive</option>
              </select>
            </label>

            <label className="space-y-1">
              <span className="font-bold text-[#142A3B] block">Cap/Style Peer Benchmark</span>
              <select
                value={styleBenchmarkCode}
                onChange={(e) => setStyleBenchmarkCode(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#D8D4C9] bg-[#FCFBF8] text-[#142A3B] font-medium"
                data-testid="style-benchmark-select"
              >
                {(
                  metadata?.style_benchmark_options || [
                    { id: "AUTO", label: "Auto-Match Style / Market Cap" },
                    { id: "NIFTY_MIDCAP_150", label: "Nifty Midcap 150" },
                    { id: "NIFTY_SMALLCAP_250", label: "Nifty Smallcap 250" },
                    { id: "NONE", label: "None (Nifty 50 + Nifty 500 TRI Only)" },
                  ]
                ).map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="font-bold text-[#142A3B] block">Max Rebalance Holdings</span>
              <input
                type="number"
                min={3}
                max={50}
                value={modeBMaxHoldings}
                onChange={(e) => setModeBMaxHoldings(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-[#D8D4C9] bg-[#FCFBF8] text-[#142A3B] font-medium"
              />
            </label>

            <label className="flex items-start gap-2.5 p-2.5 rounded-xl border border-[#E3E0D6] bg-[#FCFBF8] cursor-pointer">
              <input
                type="checkbox"
                checked={regimeTiltEnabled}
                onChange={(e) => setRegimeTiltEnabled(e.target.checked)}
                className="mt-0.5 rounded border-[#CBD5E1]"
              />
              <div>
                <span className="font-bold text-[#142A3B] block">Historical Regime Replay</span>
                <span className="text-[11px] text-[#526277]">
                  Dynamic VIX + 50/200-DMA defensive tilt strictly &le; t
                </span>
              </div>
            </label>
          </div>
        </div>
      )}

      {/* Step 1: Select / Import Portfolio */}
      {!isModeBUniverse && (
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-bold text-[#142A3B]">1. Select or Import Stock Basket</h2>
          <div className="flex flex-wrap gap-1.5">
            {[
              { id: "lucid" as const, label: "Import Lucid Portfolio" },
              { id: "manual" as const, label: "Search & Add Manually" },
              { id: "csv" as const, label: "Import CSV" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setSourceTab(t.id);
                  if (t.id === "lucid" && importSources.length > 0) {
                    const matchedPort =
                      importSources.find((p) => p.portfolio_id === selectedPortfolioId) || importSources[0];
                    if (matchedPort.portfolio_id !== selectedPortfolioId) {
                      setSelectedPortfolioId(matchedPort.portfolio_id);
                    }
                    const matchedVer =
                      matchedPort.versions.find((v) => v.portfolio_version_id === selectedVersionId) ||
                      matchedPort.versions[0];
                    if (matchedVer) {
                      if (matchedVer.portfolio_version_id !== selectedVersionId) {
                        setSelectedVersionId(matchedVer.portfolio_version_id);
                      }
                      if (holdings.length === 0) {
                        setHoldings(matchedVer.holdings);
                        setOriginalLucidHoldings(matchedVer.holdings);
                        setAllocationMethod("lucid_recommended");
                      }
                    }
                  }
                }}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                  sourceTab === t.id
                    ? "bg-[#285C4D] text-white"
                    : "bg-[#F7F6F1] text-[#4A5568] border border-[#E3E0D6]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        {/* Source Tab A: Lucid Portfolios & Saved Versions */}
        {sourceTab === "lucid" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label htmlFor="bt-portfolio-select" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Saved Lucid Portfolio</label>
              <select
                id="bt-portfolio-select"
                value={selectedPortfolioId}
                onChange={(e) => handleSelectPortfolio(e.target.value)}
                className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-sm text-[var(--text-primary)]"
              >
                {initLoading && importSources.length === 0 && (
                  <option value="">Loading saved portfolios...</option>
                )}
                {importSources.map((p) => (
                  <option key={p.portfolio_id} value={p.portfolio_id}>
                    {p.portfolio_name || "Generated Portfolio"} ({p.versions.length} version{p.versions.length === 1 ? "" : "s"})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="bt-version-select" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Portfolio Version</label>
              <select
                id="bt-version-select"
                value={selectedVersionId}
                onChange={(e) => handleSelectVersion(e.target.value)}
                className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-sm text-[var(--text-primary)]"
              >
                {(currentSelectedPortfolio?.versions || []).map((v) => (
                  <option key={v.portfolio_version_id} value={v.portfolio_version_id}>
                    v#{v.version_number} &bull; {v.risk_category || "moderate"} &bull; {v.holdings_count} stocks &bull; ₹
                    {v.investment_amount.toLocaleString("en-IN")}
                  </option>
                ))}
              </select>
            </div>
          </div>
        )}

        {/* Source Tab B: Search NSE/BSE Universe */}
        {sourceTab === "manual" && (
          <div className="space-y-3">
            <div className="flex gap-2">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSearchStock()}
                placeholder="Search NSE/BSE stock symbol, company name, or ISIN (e.g. RELIANCE, TCS, INE009A01021)..."
                className="flex-1 px-3.5 py-2 rounded-xl border border-[#E3E0D6] bg-[#FAF9F5] text-sm"
              />
              <button
                type="button"
                onClick={handleSearchStock}
                disabled={searching}
                className="px-4 py-2 rounded-xl bg-[#142A3B] text-white text-xs font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <IconSearch className="w-3.5 h-3.5" />
                <span>{searching ? "Searching..." : "Search"}</span>
              </button>
            </div>
            {searchResults.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 p-3 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6]">
                {searchResults.map((cand) => (
                  <button
                    key={`${cand.symbol}-${cand.exchange}`}
                    type="button"
                    onClick={() => handleAddManualStock(cand)}
                    className="p-2.5 rounded-lg bg-white hover:bg-[#ECF3F0] border border-[#E3E0D6] text-left flex items-center justify-between text-xs cursor-pointer"
                  >
                    <div>
                      <div className="font-bold text-[#142A3B]">{cand.symbol} ({cand.exchange})</div>
                      <div className="text-[11px] text-[#526277]">{cand.company_name}</div>
                    </div>
                    <span className="text-[#285C4D] font-bold flex items-center gap-1">
                      <IconPlus className="w-3.5 h-3.5" /> Add
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Source Tab C: CSV Import */}
        {sourceTab === "csv" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-3 p-4 rounded-xl bg-[#FAF9F5] border border-dashed border-[#CBD5E1]">
              <label className="px-4 py-2 rounded-xl bg-[#142A3B] text-white text-xs font-bold flex items-center gap-1.5 cursor-pointer">
                <IconUpload className="w-3.5 h-3.5" />
                <span>Choose CSV File</span>
                <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
              </label>
              <button
                type="button"
                onClick={() => downloadBacktestCsvTemplate()}
                className="px-3.5 py-2 rounded-xl bg-white border border-[#E3E0D6] text-xs font-bold text-[#142A3B] flex items-center gap-1.5 cursor-pointer"
              >
                <IconDownload className="w-3.5 h-3.5" />
                <span>Download CSV Template</span>
              </button>
              <span className="text-xs text-[#526277]">
                Columns: <code>symbol,exchange,weight_pct,isin</code> (validated dynamically against NSE/BSE universe)
              </span>
            </div>

            {csvValidation && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0]">
                  <strong className="text-[#166534]">Valid Securities ({csvValidation.valid_items.length})</strong>
                  <p className="text-[#15803D] mt-0.5">
                    {csvValidation.valid_items.map((v) => `${v.symbol} (${v.exchange})`).join(", ") || "None"}
                  </p>
                </div>
                {(csvValidation.invalid_items.length > 0 ||
                  csvValidation.inactive_items.length > 0 ||
                  csvValidation.duplicate_items.length > 0 ||
                  csvValidation.unsupported_items.length > 0) && (
                  <div className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FECACA] space-y-1 text-[#991B1B]">
                    {csvValidation.invalid_items.length > 0 && (
                      <div><strong>Invalid:</strong> {csvValidation.invalid_items.map((x) => `${x.symbol}: ${x.reason}`).join(" | ")}</div>
                    )}
                    {csvValidation.inactive_items.length > 0 && (
                      <div><strong>Inactive:</strong> {csvValidation.inactive_items.map((x) => x.symbol).join(", ")}</div>
                    )}
                    {csvValidation.duplicate_items.length > 0 && (
                      <div><strong>Duplicates (ISIN/Listing):</strong> {csvValidation.duplicate_items.map((x) => `${x.symbol} (${x.duplicate_of})`).join(", ")}</div>
                    )}
                    {csvValidation.unsupported_items.length > 0 && (
                      <div><strong>Unsupported:</strong> {csvValidation.unsupported_items.map((x) => `${x.symbol}: ${x.reason}`).join(" | ")}</div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {importError && (
          <div className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] flex flex-wrap items-center justify-between gap-2">
            <span>{importError}</span>
            <button
              type="button"
              onClick={() => {
                setInitLoading(true);
                setImportError(null);
                loadInitialConfig(undefined, true);
              }}
              disabled={initLoading}
              data-testid="retry-backtest-config"
              className="px-3 py-1 rounded-lg bg-[#991B1B] text-white font-bold cursor-pointer hover:bg-[#7F1D1D] disabled:opacity-50"
            >
              {initLoading ? "Retrying..." : "Retry"}
            </button>
          </div>
        )}

        {/* Selected Basket Table + Allocation Method */}
        <div className="space-y-3 pt-2 border-t border-[#EFECE4]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-bold text-[#142A3B]">Allocation Weighting:</span>
              {[
                { id: "lucid_recommended" as const, label: "Lucid Weights" },
                { id: "equal_weight" as const, label: "Equal Weight (1/N)" },
                { id: "custom" as const, label: "Custom Weights" },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setAllocationMethod(m.id)}
                  className={`px-3 py-1 rounded-lg font-bold cursor-pointer ${
                    allocationMethod === m.id
                      ? "bg-[#142A3B] text-white"
                      : "bg-[#F7F6F1] text-[#4A5568] border border-[#E3E0D6]"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-3 text-xs">
              <span className="font-semibold text-[#4A5568]">
                {normalizedDisplayHoldings.length} stocks &bull; Total Equity: <strong>{totalWeightsPct.toFixed(1)}%</strong>
              </span>
              {originalLucidHoldings.length > 0 && sourceTab === "lucid" && (
                <button
                  type="button"
                  onClick={() => {
                    setHoldings(originalLucidHoldings);
                    setAllocationMethod("lucid_recommended");
                    setPreflight(null);
                  }}
                  className="text-[#285C4D] font-bold hover:underline cursor-pointer"
                >
                  Restore Lucid Original
                </button>
              )}
              {holdings.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setHoldings([]);
                    setPreflight(null);
                  }}
                  className="text-red-600 font-bold hover:underline cursor-pointer"
                >
                  Reset Basket
                </button>
              )}
            </div>
          </div>

          {normalizedDisplayHoldings.length > 0 && (
            <div className="overflow-x-auto border border-[#E3E0D6] rounded-xl">
              <table className="w-full text-xs text-left">
                <thead className="bg-[#F7F6F1] text-[#4A5568] uppercase text-[10px] font-bold">
                  <tr>
                    <th className="px-3 py-2">Symbol</th>
                    <th className="px-3 py-2">Exchange / ISIN</th>
                    <th className="px-3 py-2">Sector</th>
                    <th className="px-3 py-2 text-right">Allocation %</th>
                    <th className="px-3 py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFECE4]">
                  {normalizedDisplayHoldings.map((h, idx) => (
                    <tr key={`${h.symbol}-${idx}`}>
                      <td className="px-3 py-2">
                        <div className="font-bold text-[#142A3B]">{h.symbol}</div>
                        {h.rationale && (
                          <div className="text-[10.5px] text-[#526277] max-w-xs line-clamp-2 mt-0.5" title={h.rationale}>
                            {h.rationale}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2 text-[#526277]">
                        {h.exchange || "NSE"} {h.isin ? `• ${h.isin}` : ""}
                      </td>
                      <td className="px-3 py-2 text-[#4A5568]">{h.sector_name || "Indian Equities"}</td>
                      <td className="px-3 py-2 text-right">
                        {allocationMethod === "custom" ? (
                          <input
                            type="number"
                            step="0.5"
                            min="0"
                            max="100"
                            value={h.weight_pct ?? 0}
                            onChange={(e) => {
                              const val = Number(e.target.value);
                              setHoldings((prev) =>
                                prev.map((item, i) => (i === idx ? { ...item, weight_pct: val } : item)),
                              );
                            }}
                            className="w-20 px-2 py-1 text-right rounded-lg border border-[#CBD5E1] tabular-nums font-bold"
                          />
                        ) : (
                          <span className="font-bold tabular-nums">{Number(h.weight_pct || 0).toFixed(2)}%</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          onClick={() => setHoldings((prev) => prev.filter((_, i) => i !== idx))}
                          className="text-red-500 hover:text-red-700 cursor-pointer"
                          title="Remove stock"
                        >
                          <IconTrash className="w-3.5 h-3.5 inline" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
      )}

      {/* Step 2 & 3: Capital, Rolling 5-Year Period, Rebalancing, Costs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
          <h2 className="text-base font-bold text-[#142A3B]">2. Capital &amp; Historical Period (IST)</h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
            <div>
              <label htmlFor="bt-initial-capital" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Hypothetical Capital (INR)</label>
              <input
                id="bt-initial-capital"
                type="number"
                min="1000"
                step="1000"
                value={initialCapital}
                onChange={(e) => setInitialCapital(e.target.value)}
                className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-sm font-bold tabular-nums text-[var(--text-primary)]"
              />
            </div>
            <div>
              <label htmlFor="bt-title" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Backtest Title (Optional)</label>
              <input
                id="bt-title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Auto-named from portfolio & dates"
                className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-sm text-[var(--text-primary)]"
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="text-xs font-bold text-[#4A5568] block">
              Rolling 5-Year Horizon Presets {metadata ? `(${metadata.min_date} to ${metadata.max_date})` : ""}
            </label>
            <div className="flex flex-wrap gap-1.5">
              {(metadata?.presets || ["1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "CUSTOM"]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => {
                    setDatePreset(p);
                    setPreflight(null);
                  }}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer ${
                    datePreset === p
                      ? "bg-[#142A3B] text-white"
                      : "bg-[#F7F6F1] text-[#4A5568] border border-[#E3E0D6]"
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>

          {datePreset === "CUSTOM" && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-bold text-[#4A5568] block mb-1">Start Date</label>
                <input
                  type="date"
                  min={metadata?.min_date}
                  max={customEndDate || metadata?.max_date}
                  value={customStartDate}
                  onChange={(e) => setCustomStartDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-[#E3E0D6] text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-bold text-[#4A5568] block mb-1">End Date</label>
                <input
                  type="date"
                  min={customStartDate || metadata?.min_date}
                  max={metadata?.max_date}
                  value={customEndDate}
                  onChange={(e) => setCustomEndDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-[#E3E0D6] text-sm"
                />
              </div>
            </div>
          )}

          {allocationMethod === "custom" && (
            <div>
              <label className="text-xs font-bold text-[#4A5568] block mb-1">Explicit Cash Reserve %</label>
              <input
                type="number"
                min="0"
                max="95"
                step="0.5"
                value={cashReservePct}
                onChange={(e) => setCashReservePct(e.target.value)}
                className="w-36 px-3 py-2 rounded-xl border border-[#E3E0D6] bg-[#FAF9F5] text-sm font-bold"
              />
            </div>
          )}
        </div>

        <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
          <h2 className="text-base font-bold text-[#142A3B]">3. Rebalancing, Dividends &amp; Transaction Costs</h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
            <div>
              <label htmlFor="bt-rebalance-freq" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Rebalancing Strategy</label>
              <select
                id="bt-rebalance-freq"
                value={rebalanceFrequency}
                onChange={(e) => setRebalanceFrequency(e.target.value)}
                className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-sm text-[var(--text-primary)]"
              >
                {(metadata?.rebalance_options || [
                  { id: "monthly", label: "Monthly Rebalancing (Default)" },
                  { id: "buy_and_hold", label: "Buy and Hold" },
                  { id: "quarterly", label: "Quarterly Rebalancing" },
                  { id: "half_yearly", label: "Half-Yearly Rebalancing" },
                  { id: "yearly", label: "Yearly Rebalancing" },
                  { id: "drift_threshold", label: "Drift-Threshold Rebalancing" },
                ]).map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="bt-dividend-handling" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Dividend Handling</label>
              <select
                id="bt-dividend-handling"
                value={dividendHandling}
                onChange={(e) => setDividendHandling(e.target.value as "reinvest_pro_rata" | "accumulate_cash")}
                className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-sm text-[var(--text-primary)]"
              >
                <option value="reinvest_pro_rata">Reinvest Dividends (T+1 Whole Shares)</option>
                <option value="accumulate_cash">Keep Dividends in Cash Balance</option>
              </select>
            </div>
          </div>

          {rebalanceFrequency === "drift_threshold" && (
            <div>
              <label htmlFor="bt-drift-threshold" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Deviation Drift Threshold (%)</label>
              <input
                id="bt-drift-threshold"
                type="number"
                min="1"
                max="50"
                step="0.5"
                value={driftThresholdPct}
                onChange={(e) => setDriftThresholdPct(e.target.value)}
                className="w-36 h-10 px-3 rounded-xl border border-[var(--border-strong)] text-sm font-bold text-[var(--text-primary)]"
              />
            </div>
          )}

          <div className="pt-2 border-t border-[#EFECE4] space-y-3">
            <label className="flex items-center gap-2 text-xs font-bold text-[#142A3B] cursor-pointer">
              <input
                type="checkbox"
                checked={includeCosts}
                onChange={(e) => setIncludeCosts(e.target.checked)}
                className="rounded"
              />
              <span>Include Effective-Dated SEBI Statutory Charges, Brokerage &amp; Slippage</span>
            </label>

            {includeCosts && (
              <div className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 items-end">
                  <div>
                    <label htmlFor="bt-broker-profile" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Broker Tariff Profile</label>
                    <select
                      id="bt-broker-profile"
                      value={brokerProfileId}
                      onChange={(e) => setBrokerProfileId(e.target.value)}
                      className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-xs text-[var(--text-primary)]"
                    >
                      <option value="zerodha">Zerodha (₹0 Delivery; DP ₹15.34 / ₹15.93 hist.)</option>
                      <option value="groww">Groww (0.05% capped ₹20; DP ₹23.60 Oct 2024+)</option>
                      <option value="flat_20">Flat ₹20 / Order (Generic Discount Est.)</option>
                      <option value="full_service">Full-Service (0.15%; Generic Est.)</option>
                      <option value="custom_pct">Custom Percentage (%)</option>
                      <option value="custom_flat">Custom Flat INR / Order</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="bt-slippage-bps" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Slippage (bps)</label>
                    <input
                      id="bt-slippage-bps"
                      type="number"
                      min="0"
                      max="200"
                      value={slippageBps}
                      onChange={(e) => setSlippageBps(e.target.value)}
                      className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] text-xs font-bold tabular-nums text-[var(--text-primary)]"
                    />
                  </div>
                  <div className="sm:col-span-2 lg:col-span-1">
                    <label htmlFor="bt-dp-profile" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">DP Account Profile</label>
                    <select
                      id="bt-dp-profile"
                      value={includeDpCharges ? dpAccountType : "none"}
                      onChange={(e) => {
                        const val = e.target.value as "standard" | "female_primary" | "custom_dp" | "none";
                        if (val === "none") {
                          setIncludeDpCharges(false);
                          setDpAccountType("none");
                        } else {
                          setIncludeDpCharges(true);
                          setDpAccountType(val);
                        }
                      }}
                      className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface-subtle)] text-xs text-[var(--text-primary)]"
                    >
                      <option value="standard">Standard Holder (Default Tariff)</option>
                      <option value="female_primary">Female Primary Holder (₹0.25 CDSL Waiver)</option>
                      <option value="custom_dp">Custom DP Charge (₹/Sell ISIN-Day)</option>
                      <option value="none">Exclude DP Charges (₹0)</option>
                    </select>
                  </div>
                  {includeDpCharges && dpAccountType === "custom_dp" && (
                    <div>
                      <label htmlFor="bt-custom-dp" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Custom DP Charge (₹ incl. GST)</label>
                      <input
                        id="bt-custom-dp"
                        type="number"
                        step="0.01"
                        min="0"
                        max="500"
                        value={customDpCharge}
                        onChange={(e) => setCustomDpCharge(e.target.value)}
                        className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] text-xs font-bold tabular-nums text-[var(--text-primary)]"
                      />
                    </div>
                  )}
                  {brokerProfileId === "custom_pct" && (
                    <div>
                      <label htmlFor="bt-custom-pct" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Custom Brokerage %</label>
                      <input
                        id="bt-custom-pct"
                        type="number"
                        step="0.01"
                        min="0"
                        max="2.5"
                        value={customBrokeragePct}
                        onChange={(e) => setCustomBrokeragePct(e.target.value)}
                        className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] text-xs text-[var(--text-primary)]"
                      />
                    </div>
                  )}
                  {brokerProfileId === "custom_flat" && (
                    <div>
                      <label htmlFor="bt-custom-flat" className="text-xs font-bold text-[var(--text-secondary)] block mb-1">Custom Flat Brokerage (INR)</label>
                      <input
                        id="bt-custom-flat"
                        type="number"
                        step="1"
                        min="0"
                        max="1000"
                        value={customBrokerageFlat}
                        onChange={(e) => setCustomBrokerageFlat(e.target.value)}
                        className="w-full h-10 px-3 rounded-xl border border-[var(--border-strong)] text-xs text-[var(--text-primary)]"
                      />
                    </div>
                  )}
                </div>

                <div className="p-3 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] text-[11px] text-[#4A5568] space-y-1">
                  <div className="font-bold text-[#142A3B]">
                    Effective-Dated Fee Schedule &amp; Estimation Disclosures ({metadata?.cost_model_version || "IN_COST_MODEL_2026_03_01"})
                  </div>
                  <p>
                    &bull; <strong>NSE Equity Cash:</strong> Historical NSE/IPFT transitions enforced through{" "}
                    <code>NSE/FA/73061</code> (from Mar 1, 2026: 0.0030699% tx + 0.0000001% IPFT = 0.00307% combined, +18% GST).
                  </p>
                  <p>
                    &bull; <strong>BSE Equity Cash:</strong> Client-facing group schedules applied where available (Group A/B:
                    0.00345% Mar 2021–Nov 2022, 0.00375% Dec 2022+); missing historical BSE groups default to Group A/B and flag as{" "}
                    <em>Estimated</em>.
                  </p>
                  <p>
                    &bull; <strong>Depository Participant (DP) Fees:</strong> Charged once per sell ISIN/scrip per settlement day
                    (Zerodha verified ₹15.93 through Sep 30, 2024 &rarr; ₹15.34 standard / ₹15.05 female primary Oct 1, 2024+;
                    Groww pre-Oct 2024 and generic broker profiles flagged as estimates).
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Step 4: Benchmarks & Data Coverage Preflight + Run */}
      <div className="p-6 rounded-2xl bg-white border border-[#E3E0D6] shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#142A3B]">4. Nifty 50 TRI &amp; Nifty 500 TRI Verification &amp; Launch</h2>
            <p className="text-xs text-[#526277]">
              Both official Total Returns Indexes (TRI, including reinvested index dividends) will be simulated from identical ₹
              {Number(initialCapital || 100000).toLocaleString("en-IN")} starting capital.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {backtestMode === "MODE_A_HISTORICAL_BASKET" && (
              <select
                value={styleBenchmarkCode}
                onChange={(e) => setStyleBenchmarkCode(e.target.value)}
                aria-label="Cap or Style Peer Benchmark"
                className="px-3 py-2 rounded-xl border border-[#D8D4C9] bg-[#FCFBF8] text-xs font-semibold text-[#142A3B]"
                data-testid="style-benchmark-select-mode-a"
              >
                {(
                  metadata?.style_benchmark_options || [
                    { id: "AUTO", label: "Style Peer: Auto-Match" },
                    { id: "NIFTY_MIDCAP_150", label: "Style Peer: Nifty Midcap 150" },
                    { id: "NIFTY_SMALLCAP_250", label: "Style Peer: Nifty Smallcap 250" },
                    { id: "NONE", label: "Style Peer: None" },
                  ]
                ).map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.label}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              disabled={readinessLoading}
              onClick={handleLoadReadiness}
              className="px-4 py-2 rounded-xl bg-white hover:bg-[#F7F6F1] border border-[#D8D4C9] text-xs font-bold text-[#142A3B] cursor-pointer"
            >
              {readinessLoading ? "Checking DB Readiness..." : "View Data Readiness Table"}
            </button>
            <button
              type="button"
              disabled={preflightLoading || (!isModeBUniverse && normalizedDisplayHoldings.length === 0)}
              onClick={handleRunPreflight}
              className="px-4 py-2 rounded-xl bg-[#F7F6F1] hover:bg-[#EFECE4] border border-[#E3E0D6] text-xs font-bold text-[#142A3B] cursor-pointer"
            >
              {preflightLoading ? "Checking Historical Coverage & TRI..." : "Check Data Coverage"}
            </button>
          </div>
        </div>

        {readiness && (
          <div className="rounded-xl border border-[#E3E0D6] bg-[#FCFBF8] overflow-hidden text-xs" data-testid="backtest-readiness-table">
            <div className="px-4 py-2.5 bg-[#F7F6F1] border-b border-[#E3E0D6] flex flex-wrap items-center justify-between gap-2">
              <strong className="text-[#142A3B]">
                Live Historical Data Readiness ({readiness.universe_index_code} &bull; {readiness.start_date} &rarr; {readiness.end_date})
              </strong>
              <span
                className={`px-2 py-0.5 rounded font-bold text-[10px] ${
                  readiness.ready_for_mode ? "bg-[#DCFCE7] text-[#166534]" : "bg-[#FEE2E2] text-[#991B1B]"
                }`}
              >
                {readiness.ready_for_mode ? "READY" : "GATED"}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[11px]">
                <thead className="bg-[#FAF9F5] text-[#526277] uppercase text-[10px] font-bold border-b border-[#E3E0D6]">
                  <tr>
                    <th className="px-3 py-2">Data Category</th>
                    <th className="px-3 py-2">Required</th>
                    <th className="px-3 py-2">Available</th>
                    <th className="px-3 py-2">Coverage</th>
                    <th className="px-3 py-2 text-center">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EFECE4]">
                  {readiness.rows.map((row) => (
                    <tr key={row.category}>
                      <td className="px-3 py-2 font-bold text-[#142A3B]">{row.category}</td>
                      <td className="px-3 py-2 text-[#526277]">{row.required}</td>
                      <td className="px-3 py-2 text-[#334155]">{row.available}</td>
                      <td className="px-3 py-2 text-[#4A5568]">{row.coverage}</td>
                      <td className="px-3 py-2 text-center">
                        <span
                          className={`px-2 py-0.5 rounded text-[9.5px] font-bold ${
                            row.status === "READY"
                              ? "bg-[#DCFCE7] text-[#166534]"
                              : row.status === "GATED" || row.status === "UNAVAILABLE"
                              ? "bg-[#FEE2E2] text-[#991B1B]"
                              : "bg-[#FEF3C7] text-[#92400E]"
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {preflight && (
          <div className="space-y-3 p-4 rounded-xl bg-[#FAF9F5] border border-[#E3E0D6] text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-bold text-[#142A3B]">
                Preflight Window: {preflight.requested_start_date} to {preflight.requested_end_date}
              </span>
              <div className="flex flex-wrap gap-2">
                {preflight.benchmark_metadata?.NIFTY_50_TRI && (
                  <span
                    className={`px-2 py-0.5 rounded font-bold ${
                      preflight.benchmark_metadata.NIFTY_50_TRI.is_available
                        ? "bg-[#DCFCE7] text-[#166534]"
                        : "bg-[#FEE2E2] text-[#991B1B]"
                    }`}
                  >
                    Nifty 50 TRI: {preflight.benchmark_metadata.NIFTY_50_TRI.is_available ? "Verified" : "Unavailable"}
                  </span>
                )}
                {preflight.benchmark_metadata?.NIFTY_500_TRI && (
                  <span
                    className={`px-2 py-0.5 rounded font-bold ${
                      preflight.benchmark_metadata.NIFTY_500_TRI.is_available
                        ? "bg-[#DCFCE7] text-[#166534]"
                        : "bg-[#FEE2E2] text-[#991B1B]"
                    }`}
                  >
                    Nifty 500 TRI: {preflight.benchmark_metadata.NIFTY_500_TRI.is_available ? "Verified" : "Unavailable"}
                  </span>
                )}
              </div>
            </div>

            {preflight.warnings && preflight.warnings.length > 0 && (
              <div className="p-3 rounded-lg bg-[#FFFBEB] border border-[#FDE68A] text-[#92400E] space-y-1">
                {preflight.warnings.map((w, i) => (
                  <div key={i}>&bull; {w}</div>
                ))}
                <div className="pt-2 flex flex-wrap gap-3 text-[#142A3B]">
                  <label className="flex items-center gap-1.5 font-semibold cursor-pointer">
                    <input
                      type="radio"
                      checked={missingDataPolicy === "common_start"}
                      onChange={() => setMissingDataPolicy("common_start")}
                    />
                    <span>Proceed from earliest common trading date</span>
                  </label>
                  <label className="flex items-center gap-1.5 font-semibold cursor-pointer">
                    <input
                      type="radio"
                      checked={missingDataPolicy === "strict_fail"}
                      onChange={() => setMissingDataPolicy("strict_fail")}
                    />
                    <span>Require complete 100% history for every stock</span>
                  </label>
                  <label className="flex items-center gap-1.5 font-semibold cursor-pointer">
                    <input
                      type="checkbox"
                      checked={allowPriFallback}
                      onChange={(e) => setAllowPriFallback(e.target.checked)}
                    />
                    <span>Allow explicitly labeled Price Index only if TRI feed is unavailable</span>
                  </label>
                </div>
              </div>
            )}
          </div>
        )}

        {runError && (
          <div className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs text-[#991B1B] flex items-start gap-2">
            <IconAlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{runError}</span>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4 pt-2 border-t border-[#EFECE4]">
          <div className="text-xs text-[#4A5568]">
            Summary:{" "}
            <strong>
              {isModeBUniverse ? `${pitUniverseCode} Dynamic PIT Pool` : `${normalizedDisplayHoldings.length} stocks`}
            </strong>{" "}
            &bull; <strong>₹{Number(initialCapital || 0).toLocaleString("en-IN")}</strong> &bull;{" "}
            <strong>{datePreset}</strong> &bull; <strong>{rebalanceFrequency.replace(/_/g, " ")}</strong> &bull;{" "}
            Benchmarks: <strong>Nifty 50 TRI + Nifty 500 TRI</strong>
            {styleBenchmarkCode !== "NONE" && (
              <>
                {" "}
                + <strong>{styleBenchmarkCode === "AUTO" ? "Style Peer (Auto)" : styleBenchmarkCode.replace(/_/g, " ")}</strong>
              </>
            )}
          </div>

          <button
            type="button"
            disabled={
              running ||
              (!isModeBUniverse && normalizedDisplayHoldings.length === 0) ||
              (backtestMode === "MODE_B_POINT_IN_TIME" && metadata?.modes.MODE_B_POINT_IN_TIME.available === false)
            }
            onClick={handleExecuteBacktest}
            className="px-6 py-3 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-sm font-bold flex items-center gap-2 cursor-pointer disabled:opacity-60 shadow-sm"
          >
            <IconTrendingUp className="w-4 h-4" />
            <span>{running ? runProgressMsg || "Running Backtest..." : "Run Historical Backtest"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
