/**
 * Client-side controller for the standalone external Broker Backtest Host web UI.
 * Handles basket imports (file, paste, URL hash handoff), backtest execution, SVG charts, and tables.
 */
(() => {
  "use strict";

  const state = {
    holdings: [],
    importMeta: null,
    activePreset: "1Y",
    metadata: null,
    activeResult: null,
    tradeFilter: "ALL",
  };

  /** Shorthand wrapper around document.getElementById. */
  const $ = (id) => document.getElementById(id);

  /** Escapes HTML special characters to safely render dynamic strings inside innerHTML templates. */
  function escapeHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /** Formats a numeric value as a rounded Indian Rupee string (or em-dash if missing). */
  function fmtInr(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    const num = Number(val);
    return `₹${Math.round(num).toLocaleString("en-IN")}`;
  }

  /** Formats a numeric value as an Indian Rupee string with two decimal places. */
  function fmtInrExact(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  /** Formats a percentage with explicit +/- sign and two decimal places. */
  function fmtPct(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "Unavailable";
    const n = Number(val);
    return `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`;
  }

  /** Formats a numeric ratio or metric to two decimal places (or em-dash if missing). */
  function fmtNum(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return Number(val).toFixed(2);
  }

  /** Displays an error message in the global alert banner, or hides it when empty. */
  function showError(msg) {
    const box = $("globalError");
    if (!msg) {
      box.classList.add("hidden");
      box.textContent = "";
      return;
    }
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  /** Decodes a URL-safe Base64 string into UTF-8 text for cross-host basket import payloads. */
  function decodeBase64UrlUtf8(b64url) {
    const padded = b64url.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((b64url.length + 3) % 4);
    const bin = atob(padded);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) {
      bytes[i] = bin.charCodeAt(i);
    }
    return new TextDecoder().decode(bytes);
  }

  /** Switches the active import tab button and shows only the matching upload, paste, or manual panel. */
  function setImportTab(tabName) {
    document.querySelectorAll("[data-import-tab]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.importTab === tabName);
    });
    ["upload", "paste", "manual"].forEach((t) => {
      const el = $(`importTab-${t}`);
      if (el) el.classList.toggle("hidden", t !== tabName);
    });
  }

  /** Maps backend import format codes to human-readable basket source labels. */
  function formatImportFormatLabel(fmt) {
    const map = {
      lucid_csv: "Lucid Standard Order CSV",
      zerodha_csv: "Zerodha Kite Basket CSV",
      lucid_json: "Lucid Broker Basket JSON",
      lucid_order_slip: "Lucid Order Slip Text",
      text_list: "Custom Ticker / Weight List",
    };
    return map[fmt] || "Imported Basket";
  }

  /** Updates the imported basket summary box, stats grid, and target-vs-order weight basis toggle. */
  function renderImportSummary() {
    const box = $("importSummaryBox");
    const m = state.importMeta;
    if (!box) return;
    if (!m || !state.holdings.length) {
      box.classList.add("hidden");
      return;
    }
    box.classList.remove("hidden");
    $("importFormatBadge").textContent = formatImportFormatLabel(m.source_format);
    $("importWeightBasisPill").textContent =
      m.activeBasis === "order"
        ? "Actual Order % (+Cash)"
        : m.weight_basis === "executed_order_value"
        ? "Derived from Qty × Price"
        : "Target Equity Weight (%)";

    const capVal = Number($("capitalInput").value || m.initial_capital || 0);
    const totalShares = state.holdings.reduce((a, h) => a + (Number(h.shares_quantity) || 0), 0);
    const totalOrderAmt = state.holdings.reduce((a, h) => a + (Number(h.allocated_amount) || 0), 0);
    const statItems = [
      `<div><strong>Extracted Stocks:</strong> ${state.holdings.length} (${escapeHtml(state.holdings[0]?.exchange || "NSE")})</div>`,
      `<div><strong>Initial Capital:</strong> ${fmtInrExact(capVal)}</div>`,
      totalShares > 0 ? `<div><strong>Total Shares Qty:</strong> ${totalShares.toLocaleString("en-IN")} sh</div>` : "",
      totalOrderAmt > 0 ? `<div><strong>Order Value:</strong> ${fmtInrExact(totalOrderAmt)}</div>` : "",
      m.exported_cash_reserve_inr != null
        ? `<div><strong>Exported Cash Reserve:</strong> ${fmtInrExact(m.exported_cash_reserve_inr)} (${Number(m.exported_cash_reserve_pct || 0).toFixed(2)}%)</div>`
        : "",
      `<div><strong>Cash Reserve Input:</strong> ${Number($("cashReserveInput").value || 0).toFixed(2)}%</div>`,
    ].filter(Boolean);
    $("importStatsGrid").innerHTML = statItems.join("");

    const canToggleOrderBasis =
      state.holdings.some((h) => h.target_weight_raw_pct != null && h.executed_weight_pct != null) &&
      Number(m.exported_cash_reserve_inr || 0) > 0;
    const toggleRow = $("importBasisToggleRow");
    if (canToggleOrderBasis) {
      toggleRow.classList.remove("hidden");
      $("useTargetWeightsBtn").className = m.activeBasis === "target" ? "btn btn-dark btn-sm" : "btn btn-outline btn-sm";
      $("useOrderWeightsBtn").className = m.activeBasis === "order" ? "btn btn-dark btn-sm" : "btn btn-outline btn-sm";
      $("useOrderWeightsBtn").textContent = `Use Actual Order % (+${Number(m.exported_cash_reserve_pct || 0).toFixed(2)}% Cash)`;
    } else {
      toggleRow.classList.add("hidden");
    }
  }

  /** Switches staged holdings between target equity weights and actual executed order percentages (+cash). */
  function applyWeightBasis(basis) {
    if (!state.holdings.length || !state.importMeta) return;
    if (basis === "order") {
      state.holdings.forEach((h) => {
        if (h.executed_weight_pct != null) {
          h.weight_pct = Number(h.executed_weight_pct);
        }
      });
      $("cashReserveInput").value = Number(state.importMeta.exported_cash_reserve_pct || 0).toFixed(2);
      state.importMeta.activeBasis = "order";
    } else {
      state.holdings.forEach((h) => {
        if (h.target_weight_raw_pct != null) {
          h.weight_pct = Number(h.target_weight_raw_pct);
        }
      });
      $("cashReserveInput").value = Number(state.importMeta.cash_reserve_pct || 0).toFixed(2);
      state.importMeta.activeBasis = "target";
    }
    renderImportSummary();
    renderHoldingsTable();
  }

  /** Updates the empty-state card to reflect either a staged imported basket or blank initial workspace. */
  function updateEmptyCardState(extractedInfo) {
    const kicker = $("emptyStateKicker");
    const title = $("emptyStateTitle");
    const desc = $("emptyStateDesc");
    const runExtBtn = $("emptyRunExtractedBtn");
    if (!kicker || !title || !desc || !runExtBtn) return;

    if (extractedInfo && state.holdings.length > 0) {
      kicker.textContent = "Basket Extracted & Validated";
      title.textContent = `Ready to Backtest ${state.holdings.length} Imported Stocks`;
      desc.textContent = extractedInfo;
      runExtBtn.classList.remove("hidden");
    } else {
      kicker.textContent = "External Broker Simulation Workspace";
      title.textContent = "Import a Lucid Stock Basket to Backtest";
      desc.innerHTML = `You are viewing the standalone Broker Backtest Host on <strong id="emptyHostSpan">${escapeHtml(window.location.host)}</strong>. Import stocks suggested by Lucid via CSV upload, Order Slip paste, or Lucid's 1-click <strong>Broker Backtest</strong> button, then evaluate historical returns against Nifty 50 TRI and Nifty 500 TRI.`;
      runExtBtn.classList.add("hidden");
    }
  }

  /** Clears active results, errors, and URL handoff fragments, returning the workspace to its ready state. */
  function resetBacktestWorkspace() {
    showError("");
    state.activeResult = null;
    $("resultsDashboard").classList.add("hidden");
    $("loadingCard").classList.add("hidden");
    $("handoffBanner").classList.add("hidden");
    $("extractionNudge").classList.add("hidden");
    if (window.location.hash && window.location.hash.includes("lucid_import=")) {
      window.history.replaceState(null, "", window.location.pathname);
    }
    const summaryText = state.holdings.length
      ? `${state.holdings.length} stocks currently staged (${fmtInrExact(Number($("capitalInput").value) || 100000)} capital). Upload a new CSV/JSON, adjust settings, or run a fresh backtest.`
      : null;
    updateEmptyCardState(summaryText);
    $("emptyStateCard").classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /** Loads parsed basket holdings and metadata into client state, surfaces row errors, and refreshes the UI. */
  function applyImportedBasket(data, opts = {}) {
    const valid = Array.isArray(data.holdings) ? data.holdings : [];
    state.holdings = valid.map((h) => ({
      symbol: h.symbol,
      company_name: h.company_name || h.symbol,
      exchange: h.exchange || "NSE",
      isin: h.isin || null,
      sector_name: h.sector_name || "Indian Equities",
      weight_pct: Number(h.weight_pct || 0),
      target_weight_raw_pct: h.target_weight_raw_pct != null ? Number(h.target_weight_raw_pct) : null,
      executed_weight_pct: h.executed_weight_pct != null ? Number(h.executed_weight_pct) : null,
      shares_quantity: h.shares_quantity != null ? Number(h.shares_quantity) : null,
      limit_price: h.limit_price != null ? Number(h.limit_price) : null,
      allocated_amount: h.allocated_amount != null ? Number(h.allocated_amount) : null,
      action: h.action || null,
    }));

    state.importMeta = {
      source_format: data.source_format || "imported_basket",
      filename: opts.filename || data.filename || null,
      initial_capital: data.initial_capital != null ? Number(data.initial_capital) : null,
      cash_reserve_pct: Number(data.cash_reserve_pct || 0),
      exported_order_value_inr: data.exported_order_value_inr != null ? Number(data.exported_order_value_inr) : null,
      exported_total_shares: data.exported_total_shares != null ? Number(data.exported_total_shares) : null,
      exported_cash_reserve_inr: data.exported_cash_reserve_inr != null ? Number(data.exported_cash_reserve_inr) : null,
      exported_cash_reserve_pct: Number(data.exported_cash_reserve_pct || 0),
      weight_basis: data.weight_basis || "target_weight_pct",
      activeBasis: "target",
    };

    if (data.title) $("titleInput").value = data.title;
    if (data.initial_capital && Number(data.initial_capital) >= 1000) {
      const cap = Number(data.initial_capital);
      $("capitalInput").value = Math.abs(cap - Math.round(cap)) < 0.005 ? String(Math.round(cap)) : cap.toFixed(2);
    }
    if (data.cash_reserve_pct !== undefined && data.cash_reserve_pct !== null) {
      $("cashReserveInput").value = String(Number(data.cash_reserve_pct).toFixed(2));
    }

    const errs = [];
    const val = data.validation || {};
    ["invalid_items", "inactive_items", "unsupported_items"].forEach((bucket) => {
      if (Array.isArray(val[bucket])) {
        val[bucket].forEach((x) => errs.push(`${x.symbol || "Row"}: ${x.reason}`));
      }
    });
    showError(errs.length ? `Some rows were rejected: ${errs.join(" | ")}` : "");
    renderImportSummary();
    renderHoldingsTable();

    if (opts.fromUserImport && state.holdings.length > 0) {
      if (window.location.hash && window.location.hash.includes("lucid_import=")) {
        window.history.replaceState(null, "", window.location.pathname);
      }
      state.activeResult = null;
      $("handoffBanner").classList.add("hidden");
      $("resultsDashboard").classList.add("hidden");

      const capNum = Number($("capitalInput").value || data.initial_capital || 100000);
      const totalSh = state.holdings.reduce((a, h) => a + (Number(h.shares_quantity) || 0), 0);
      const totalAmt = state.holdings.reduce((a, h) => a + (Number(h.allocated_amount) || 0), 0);
      const cashInr = data.exported_cash_reserve_inr;
      const srcName = state.importMeta.filename
        ? `${state.importMeta.filename} (${formatImportFormatLabel(state.importMeta.source_format)})`
        : formatImportFormatLabel(state.importMeta.source_format);
      const detailParts = [
        `${state.holdings.length} stocks extracted`,
        totalSh > 0 ? `${totalSh.toLocaleString("en-IN")} shares` : null,
        totalAmt > 0 ? `Order Value ${fmtInrExact(totalAmt)}` : null,
        cashInr != null ? `Cash Reserve ${fmtInrExact(cashInr)} (${Number(data.exported_cash_reserve_pct || 0).toFixed(2)}%)` : null,
        `Initial Capital ${fmtInrExact(capNum)}`,
      ].filter(Boolean);

      $("extractionNudgeTitle").textContent = `Extracted Successfully from ${srcName}`;
      $("extractionNudgeMeta").textContent = detailParts.join(" • ");
      $("extractionNudge").classList.remove("hidden");
      updateEmptyCardState(`${detailParts.join(" • ")}. Review parameters on the left or click below to simulate vs Nifty 50 & 500 TRI.`);
      $("emptyStateCard").classList.remove("hidden");
    }
  }

  /** Renders the editable staged holdings table with weight inputs and per-row remove buttons. */
  function renderHoldingsTable() {
    const tbody = $("holdingsTbody");
    $("holdingsCount").textContent = String(state.holdings.length);
    const sumWt = state.holdings.reduce((acc, h) => acc + (Number(h.weight_pct) || 0), 0);
    $("weightsSum").textContent = `${sumWt.toFixed(1)}%`;
    renderImportSummary();

    if (!state.holdings.length) {
      tbody.innerHTML =
        '<tr><td colspan="5" style="text-align: center; color: var(--subtle); padding: 18px;">No stocks imported yet. Upload a Lucid file or search stocks above.</td></tr>';
      return;
    }

    tbody.innerHTML = state.holdings
      .map(
        (h, idx) => `
        <tr>
          <td>
            <div style="font-weight: 700;">${escapeHtml(h.symbol)}</div>
            <div style="font-size: 11px; color: var(--subtle);">${escapeHtml(h.company_name || h.sector_name || "")}</div>
          </td>
          <td><span class="pill">${escapeHtml(h.exchange || "NSE")}</span></td>
          <td class="num" style="font-size: 11.5px; white-space: nowrap;">
            ${
              h.shares_quantity != null
                ? `<div style="font-weight: 700;">${h.shares_quantity} sh${h.limit_price != null ? ` @ ${fmtInrExact(h.limit_price)}` : ""}</div>
                   <div style="font-size: 10.5px; color: var(--subtle);">${h.allocated_amount != null ? fmtInrExact(h.allocated_amount) : ""}</div>`
                : '<span style="color: var(--subtle);">Target Weight</span>'
            }
          </td>
          <td class="num">
            <input
              type="number"
              class="input holding-wt-input"
              data-idx="${idx}"
              value="${Number(h.weight_pct || 0).toFixed(2)}"
              min="0"
              max="100"
              step="0.1"
              style="width: 72px; text-align: right; padding: 4px 6px;"
            />
          </td>
          <td class="num">
            <button type="button" class="btn btn-outline btn-sm remove-holding-btn" data-idx="${idx}">&times;</button>
          </td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll(".holding-wt-input").forEach((inp) => {
      inp.addEventListener("change", (e) => {
        const i = Number(e.target.dataset.idx);
        const val = Math.max(0, Math.min(100, Number(e.target.value) || 0));
        if (state.holdings[i]) {
          state.holdings[i].weight_pct = val;
          renderHoldingsTable();
        }
      });
    });

    tbody.querySelectorAll(".remove-holding-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const i = Number(e.currentTarget.dataset.idx);
        state.holdings.splice(i, 1);
        renderHoldingsTable();
      });
    });
  }

  /** Distributes the investable weight (100% minus cash reserve) equally across staged holdings. */
  function equalizeWeights() {
    if (!state.holdings.length) return;
    const cash = Math.max(0, Math.min(95, Number($("cashReserveInput").value) || 0));
    const investable = 100 - cash;
    const each = Number((investable / state.holdings.length).toFixed(2));
    state.holdings.forEach((h, idx) => {
      h.weight_pct = idx === 0 ? Number((investable - each * (state.holdings.length - 1)).toFixed(2)) : each;
    });
    renderHoldingsTable();
  }

  /** Proportionally rescales staged holding weights to sum to 100% minus the cash reserve percentage. */
  function normalizeWeights() {
    if (!state.holdings.length) return;
    const cash = Math.max(0, Math.min(95, Number($("cashReserveInput").value) || 0));
    const investable = 100 - cash;
    const curSum = state.holdings.reduce((acc, h) => acc + (Number(h.weight_pct) || 0), 0);
    if (curSum <= 0) {
      equalizeWeights();
      return;
    }
    let acc = 0;
    state.holdings.forEach((h, idx) => {
      if (idx === state.holdings.length - 1) {
        h.weight_pct = Number(Math.max(0, investable - acc).toFixed(2));
      } else {
        const scaled = Number(((Number(h.weight_pct) / curSum) * investable).toFixed(2));
        h.weight_pct = scaled;
        acc += scaled;
      }
    });
    renderHoldingsTable();
  }

  /** Uploads a CSV or JSON basket file to the broker import API and applies the validated holdings. */
  async function importFile(file) {
    showError("");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/broker/import/file", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to parse uploaded file.");
      applyImportedBasket(data, { fromUserImport: true, filename: file.name });
    } catch (err) {
      showError(err.message || "File import failed.");
    } finally {
      const fileInp = $("fileInput");
      if (fileInp) fileInp.value = "";
    }
  }

  /** Submits pasted or serialized basket text to the broker parser API and stages the imported holdings. */
  async function importText(mode, content, opts = {}) {
    showError("");
    const res = await fetch("/api/broker/import/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, content }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to import basket text.");
    applyImportedBasket(data, { fromUserImport: opts.fromUserImport !== false });
    return data;
  }

  /** Sends staged holdings and simulation settings to the broker backtest API and renders results. */
  async function runBacktest() {
    if (!state.holdings.length) {
      showError("Please import at least one NSE/BSE stock before running a backtest.");
      return;
    }
    showError("");
    $("emptyStateCard").classList.add("hidden");
    $("resultsDashboard").classList.add("hidden");
    $("loadingCard").classList.remove("hidden");
    $("runBacktestBtn").disabled = true;

    const payload = {
      title: $("titleInput").value.trim() || "External Broker Backtest",
      source_format: "broker_web_ui",
      holdings: state.holdings.map((h) => ({
        symbol: h.symbol,
        exchange: h.exchange,
        isin: h.isin,
        weight_pct: Number(h.weight_pct || 0),
      })),
      initial_capital: Number($("capitalInput").value) || 100000,
      cash_reserve_pct: Number($("cashReserveInput").value) || 0,
      date_preset: state.activePreset,
      start_date: state.activePreset === "CUSTOM" ? $("startDateInput").value || null : null,
      end_date: state.activePreset === "CUSTOM" ? $("endDateInput").value || null : null,
      allocation_method: $("allocationSelect").value,
      rebalance_frequency: $("rebalanceSelect").value,
      dividend_handling: $("dividendSelect").value,
      include_transaction_costs: $("includeCostsCheckbox").checked,
      broker_profile_id: $("brokerSelect").value,
      dp_account_type: $("dpTypeSelect").value,
      include_dp_charges: $("dpTypeSelect").value !== "none",
      slippage_bps: Number($("slippageInput").value) || 0,
      allow_live_fetch: true,
      allow_price_index_fallback: false,
    };

    try {
      const res = await fetch("/api/broker/backtest/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg =
          (data.detail && data.detail.message) ||
          (Array.isArray(data.detail?.errors) ? data.detail.errors.join("; ") : null) ||
          (typeof data.detail === "string" ? data.detail : null) ||
          "Backtest simulation failed.";
        throw new Error(msg);
      }
      state.activeResult = data;
      renderResults(data);
    } catch (err) {
      showError(err.message || "Unable to complete broker backtest.");
      $("emptyStateCard").classList.remove("hidden");
    } finally {
      $("loadingCard").classList.add("hidden");
      $("runBacktestBtn").disabled = false;
    }
  }

  /** Renders an interactive SVG line chart for portfolio equity curves or drawdowns vs Nifty 50/500 TRI. */
  function renderSvgLineChart(container, points, drawdownMode) {
    if (!points || points.length < 2) {
      container.innerHTML = '<div style="padding: 24px; color: var(--subtle); font-size: 13px;">Insufficient points for chart.</div>';
      return;
    }

    const W = 760;
    const H = drawdownMode ? 220 : 280;
    const PAD = { top: 18, right: 20, bottom: 32, left: 66 };
    const plotW = W - PAD.left - PAD.right;
    const plotH = H - PAD.top - PAD.bottom;

    // Extracts portfolio, Nifty 50, Nifty 500, and equal-weight series values for one point.
    const getVals = (pt) =>
      drawdownMode
        ? [
            Number(pt.portfolio_drawdown_pct || 0),
            pt.nifty50_drawdown_pct != null ? Number(pt.nifty50_drawdown_pct) : null,
            pt.nifty500_drawdown_pct != null ? Number(pt.nifty500_drawdown_pct) : null,
          ]
        : [
            Number(pt.portfolio_value || 0),
            pt.nifty50_tri_value != null ? Number(pt.nifty50_tri_value) : null,
            pt.nifty500_tri_value != null ? Number(pt.nifty500_tri_value) : null,
          ];

    let allY = [];
    points.forEach((pt) => {
      getVals(pt).forEach((v) => {
        if (v !== null && !Number.isNaN(v)) allY.push(v);
      });
    });
    let yMin = Math.min(...allY);
    let yMax = Math.max(...allY);
    if (drawdownMode) {
      yMax = 0;
      if (yMin >= 0) yMin = -5;
    } else if (yMax <= yMin) {
      yMax = yMin + 1000;
    }
    const padSpan = (yMax - yMin) * 0.06;
    if (!drawdownMode) {
      yMin = Math.max(0, yMin - padSpan);
      yMax = yMax + padSpan;
    } else {
      yMin = yMin - padSpan;
    }

    // Maps a point index to its horizontal SVG pixel coordinate.
    const xAt = (i) => PAD.left + (i / (points.length - 1)) * plotW;
    // Maps a data value to its vertical SVG pixel coordinate.
    const yAt = (v) => PAD.top + ((yMax - v) / (yMax - yMin || 1)) * plotH;

    // Builds an SVG path string across non-null values from the given extractor.
    const buildPath = (extractor) => {
      let d = "";
      let started = false;
      points.forEach((pt, idx) => {
        const v = extractor(pt);
        if (v === null || v === undefined || Number.isNaN(v)) return;
        const x = xAt(idx).toFixed(1);
        const y = yAt(Number(v)).toFixed(1);
        d += `${started ? "L" : "M"}${x},${y} `;
        started = true;
      });
      return d.trim();
    };

    const gridTicks = 4;
    let gridSvg = "";
    for (let g = 0; g <= gridTicks; g++) {
      const val = yMin + ((yMax - yMin) * g) / gridTicks;
      const y = yAt(val).toFixed(1);
      const label = drawdownMode ? `${val.toFixed(1)}%` : fmtInr(val);
      gridSvg += `<line x1="${PAD.left}" y1="${y}" x2="${W - PAD.right}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3" />`;
      gridSvg += `<text x="${PAD.left - 8}" y="${Number(y) + 4}" text-anchor="end" font-size="10.5" fill="#64748b">${escapeHtml(label)}</text>`;
    }

    const dPort = buildPath((p) => (drawdownMode ? p.portfolio_drawdown_pct : p.portfolio_value));
    const d50 = buildPath((p) => (drawdownMode ? p.nifty50_drawdown_pct : p.nifty50_tri_value));
    const d500 = buildPath((p) => (drawdownMode ? p.nifty500_drawdown_pct : p.nifty500_tri_value));

    const startLbl = points[0].trade_date;
    const midLbl = points[Math.floor(points.length / 2)].trade_date;
    const endLbl = points[points.length - 1].trade_date;

    container.innerHTML = `
      <div style="position: relative;">
        <svg viewBox="0 0 ${W} ${H}" style="width: 100%; height: auto; display: block;">
          ${gridSvg}
          ${d500 ? `<path d="${d500}" fill="none" stroke="#d97706" stroke-width="1.8" stroke-linejoin="round" />` : ""}
          ${d50 ? `<path d="${d50}" fill="none" stroke="#2563eb" stroke-width="2" stroke-linejoin="round" />` : ""}
          <path d="${dPort}" fill="none" stroke="#059669" stroke-width="2.5" stroke-linejoin="round" />
          <line class="hover-line hidden" x1="0" y1="${PAD.top}" x2="0" y2="${H - PAD.bottom}" stroke="#94a3b8" stroke-dasharray="3,3" />
          <text x="${PAD.left}" y="${H - 8}" font-size="10.5" fill="#64748b">${escapeHtml(startLbl)}</text>
          <text x="${PAD.left + plotW / 2}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="#64748b">${escapeHtml(midLbl)}</text>
          <text x="${W - PAD.right}" y="${H - 8}" text-anchor="end" font-size="10.5" fill="#64748b">${escapeHtml(endLbl)}</text>
        </svg>
        <div class="chart-tooltip hidden"></div>
      </div>
    `;

    const svg = container.querySelector("svg");
    const hoverLine = container.querySelector(".hover-line");
    const tooltip = container.querySelector(".chart-tooltip");

    svg.addEventListener("mousemove", (evt) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((evt.clientX - rect.left) / rect.width) * W;
      const ratio = Math.max(0, Math.min(1, (relX - PAD.left) / plotW));
      const idx = Math.min(points.length - 1, Math.max(0, Math.round(ratio * (points.length - 1))));
      const pt = points[idx];
      const cx = xAt(idx);
      hoverLine.setAttribute("x1", cx.toFixed(1));
      hoverLine.setAttribute("x2", cx.toFixed(1));
      hoverLine.classList.remove("hidden");

      const rows = drawdownMode
        ? [
            `<div>Portfolio DD: <strong>${fmtPct(pt.portfolio_drawdown_pct)}</strong></div>`,
            pt.nifty50_drawdown_pct != null ? `<div>Nifty 50 TRI DD: <strong>${fmtPct(pt.nifty50_drawdown_pct)}</strong></div>` : "",
            pt.nifty500_drawdown_pct != null ? `<div>Nifty 500 TRI DD: <strong>${fmtPct(pt.nifty500_drawdown_pct)}</strong></div>` : "",
          ]
        : [
            `<div>Portfolio: <strong>${fmtInrExact(pt.portfolio_value)}</strong></div>`,
            pt.nifty50_tri_value != null ? `<div>Nifty 50 TRI: <strong>${fmtInrExact(pt.nifty50_tri_value)}</strong></div>` : "",
            pt.nifty500_tri_value != null ? `<div>Nifty 500 TRI: <strong>${fmtInrExact(pt.nifty500_tri_value)}</strong></div>` : "",
          ];
      tooltip.innerHTML = `<div style="font-weight:700; margin-bottom:4px; color:#6ee7b7;">${escapeHtml(pt.trade_date)}</div>${rows.join("")}`;
      tooltip.classList.remove("hidden");

      const leftPct = (cx / W) * 100;
      tooltip.style.top = "12px";
      if (leftPct > 65) {
        tooltip.style.left = "auto";
        tooltip.style.right = `${100 - leftPct + 2}%`;
      } else {
        tooltip.style.right = "auto";
        tooltip.style.left = `${leftPct + 2}%`;
      }
    });

    svg.addEventListener("mouseleave", () => {
      hoverLine.classList.add("hidden");
      tooltip.classList.add("hidden");
    });
  }

  /** Populates KPI cards, benchmark comparison, charts, risk ratios, costs, sector/annual breakdowns, and disclosures. */
  function renderResults(res) {
    $("extractionNudge").classList.add("hidden");
    $("resultsDashboard").classList.remove("hidden");
    $("resTitle").textContent = res.title || "Broker Backtest Results";
    const sm = res.summary_metrics || {};
    const bm = res.benchmark_metrics || {};
    const n50 = bm.nifty50_tri || {};
    const n500 = bm.nifty500_tri || {};
    const ts = res.transaction_summary || {};
    const dq = res.data_quality || {};

    $("resSubtitle").textContent = `${res.effective_start_date} to ${res.effective_end_date} (${sm.trading_days || 0} trading days) • Broker: ${ts.broker_profile_name || res.config?.broker_profile_id} • Rebalance: ${res.config?.rebalance_frequency}`;

    const warnBox = $("warningsBox");
    if (dq.warnings && dq.warnings.length) {
      warnBox.innerHTML = `<strong>Data Quality &amp; Execution Notices:</strong> ${dq.warnings.map((w) => escapeHtml(w)).join(" • ")}`;
      warnBox.classList.remove("hidden");
    } else {
      warnBox.classList.add("hidden");
    }

    const retClass = Number(sm.total_return_pct || 0) >= 0 ? "pos" : "neg";
    const ex50 = sm.excess_return_vs_nifty50_tri_pct;
    const ex500 = sm.excess_return_vs_nifty500_tri_pct;

    const grossRetPct = sm.gross_return_pct ?? ts.gross_return_pct ?? ts.gross_return_pct_before_costs;

    $("kpiGrid").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Imported Basket Final Value</div>
        <div class="kpi-value">${fmtInrExact(sm.final_value)}</div>
        <div class="kpi-sub">Return: <span class="${retClass}">${fmtPct(sm.total_return_pct)}</span> &bull; CAGR: <strong>${fmtPct(sm.cagr_pct)}</strong></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Nifty 50 TRI Benchmark</div>
        <div class="kpi-value">${n50.final_value ? fmtInrExact(n50.final_value) : "Unavailable"}</div>
        <div class="kpi-sub">Return: <strong>${fmtPct(n50.total_return_pct)}</strong> &bull; Alpha: <span class="${Number(ex50) >= 0 ? "pos" : "neg"}">${fmtPct(ex50)}</span></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Nifty 500 TRI Benchmark</div>
        <div class="kpi-value">${n500.final_value ? fmtInrExact(n500.final_value) : "Unavailable"}</div>
        <div class="kpi-sub">Return: <strong>${fmtPct(n500.total_return_pct)}</strong> &bull; Alpha: <span class="${Number(ex500) >= 0 ? "pos" : "neg"}">${fmtPct(ex500)}</span></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Total Transaction Costs</div>
        <div class="kpi-value">${fmtInrExact(ts.total_transaction_costs || 0)}</div>
        <div class="kpi-sub">Gross: <strong>${fmtPct(grossRetPct)}</strong> &bull; Drag: <strong>-${Number(ts.transaction_cost_drag_pct || 0).toFixed(2)}%</strong></div>
      </div>
    `;

    const benchRows = [
      ["Final Portfolio Value", fmtInrExact(sm.final_value), n50.final_value ? fmtInrExact(n50.final_value) : "—", n500.final_value ? fmtInrExact(n500.final_value) : "—"],
      ["Total Return", fmtPct(sm.total_return_pct), fmtPct(n50.total_return_pct), fmtPct(n500.total_return_pct)],
      ["CAGR (Annualized)", fmtPct(sm.cagr_pct), fmtPct(n50.cagr_pct), fmtPct(n500.cagr_pct)],
      [
        "Annualized Volatility",
        sm.annualized_volatility_pct != null ? `${Number(sm.annualized_volatility_pct).toFixed(2)}%` : "—",
        n50.annualized_volatility_pct != null ? `${Number(n50.annualized_volatility_pct).toFixed(2)}%` : "—",
        n500.annualized_volatility_pct != null ? `${Number(n500.annualized_volatility_pct).toFixed(2)}%` : "—",
      ],
      [
        "Max Drawdown",
        sm.max_drawdown_pct != null ? `-${Number(sm.max_drawdown_pct).toFixed(2)}%` : "—",
        n50.max_drawdown_pct != null ? `-${Number(n50.max_drawdown_pct).toFixed(2)}%` : "—",
        n500.max_drawdown_pct != null ? `-${Number(n500.max_drawdown_pct).toFixed(2)}%` : "—",
      ],
      ["Sharpe Ratio", fmtNum(sm.sharpe_ratio), fmtNum(n50.sharpe_ratio), fmtNum(n500.sharpe_ratio)],
      ["Sortino Ratio", fmtNum(sm.sortino_ratio), fmtNum(n50.sortino_ratio), fmtNum(n500.sortino_ratio)],
      ["Calmar Ratio", fmtNum(sm.calmar_ratio), fmtNum(n50.calmar_ratio), fmtNum(n500.calmar_ratio)],
      ["Excess Return (vs Index)", "Baseline", fmtPct(sm.excess_return_vs_nifty50_tri_pct), fmtPct(sm.excess_return_vs_nifty500_tri_pct)],
      ["Portfolio Beta (vs Index)", "1.00", fmtNum(sm.beta_nifty50_tri), fmtNum(sm.beta_nifty500_tri)],
      ["Jensen's Alpha (vs Index)", "—", fmtPct(sm.alpha_nifty50_tri_pct), fmtPct(sm.alpha_nifty500_tri_pct)],
      [
        "Tracking Error",
        "—",
        sm.tracking_error_nifty50_tri_pct != null ? `${Number(sm.tracking_error_nifty50_tri_pct).toFixed(2)}%` : "—",
        sm.tracking_error_nifty500_tri_pct != null ? `${Number(sm.tracking_error_nifty500_tri_pct).toFixed(2)}%` : "—",
      ],
      ["Information Ratio", "—", fmtNum(sm.information_ratio_nifty50_tri), fmtNum(sm.information_ratio_nifty500_tri)],
    ];
    if ($("benchmarkTableBody")) {
      $("benchmarkTableBody").innerHTML = benchRows
        .map(
          ([m, pv, v50, v500]) => `
          <tr>
            <td style="font-weight: 600;">${escapeHtml(m)}</td>
            <td class="num" style="font-weight: 700;">${escapeHtml(pv)}</td>
            <td class="num">${escapeHtml(v50)}</td>
            <td class="num">${escapeHtml(v500)}</td>
          </tr>`
        )
        .join("");
    }

    renderSvgLineChart($("growthChartBox"), res.equity_curve || [], false);
    renderSvgLineChart($("drawdownChartBox"), res.equity_curve || [], true);

    const ratios = [
      ["Initial Capital", fmtInr(sm.initial_value)],
      ["Net Profit / Loss", fmtInrExact(sm.total_pnl)],
      ["Annualized Vol", sm.annualized_volatility_pct != null ? `${Number(sm.annualized_volatility_pct).toFixed(2)}%` : "—"],
      ["Max Drawdown", sm.max_drawdown_pct != null ? `-${Number(sm.max_drawdown_pct).toFixed(2)}%` : "—"],
      ["Sharpe Ratio", fmtNum(sm.sharpe_ratio)],
      ["Sortino Ratio", fmtNum(sm.sortino_ratio)],
      ["Calmar Ratio", fmtNum(sm.calmar_ratio)],
      ["Beta (vs N50)", fmtNum(sm.beta_nifty50_tri)],
      ["Jensen's Alpha", fmtPct(sm.alpha_nifty50_tri_pct)],
      ["Tracking Error", sm.tracking_error_nifty50_tri_pct != null ? `${Number(sm.tracking_error_nifty50_tri_pct).toFixed(2)}%` : "—"],
      ["Info Ratio", fmtNum(sm.information_ratio_nifty50_tri)],
      ["Dividends Rcvd", fmtInrExact(ts.dividend_receipts || 0)],
    ];
    $("riskMetricsGrid").innerHTML = ratios
      .map(([lbl, v]) => `<div class="metric-box"><div class="metric-box-label">${escapeHtml(lbl)}</div><div class="metric-box-val">${escapeHtml(v)}</div></div>`)
      .join("");

    const costRows = [
      ["Brokerage", fmtInrExact(ts.brokerage || 0)],
      ["STT (Delivery)", fmtInrExact(ts.stt || 0)],
      ["Exchange Tx (NSE + BSE)", fmtInrExact(ts.exchange_charges || 0)],
      ["NSE IPFT Contribution", fmtInrExact(ts.nse_ipft_charges || 0)],
      ["SEBI Turnover Fee", fmtInrExact(ts.sebi_charges || 0)],
      ["Stamp Duty (Buy)", fmtInrExact(ts.stamp_duty || 0)],
      ["GST (18% Trading)", fmtInrExact(ts.gst || 0)],
      [`DP Charges (${ts.dp_chargeable_scrip_days || 0} sell scrip-days)`, fmtInrExact(ts.dp_charges || 0)],
      ["Estimated Slippage", fmtInrExact(ts.slippage_cost || 0)],
      ["Reconciliation Diff (Exact)", fmtInrExact(ts.reconciliation_diff_inr || 0)],
    ];
    $("costTableBody").innerHTML = costRows
      .map(([k, v]) => `<tr><td style="font-weight: 600;">${escapeHtml(k)}</td><td class="num">${escapeHtml(v)}</td></tr>`)
      .join("");

    const secs = res.returns_breakdown?.sector_contributions || [];
    $("sectorTableBody").innerHTML = secs.length
      ? secs
          .map(
            (s) => `
          <tr>
            <td><strong>${escapeHtml(s.sector_name)}</strong></td>
            <td class="num">${s.stocks_count}</td>
            <td class="num">${Number(s.ending_weight_pct || 0).toFixed(1)}%</td>
            <td class="num ${Number(s.pnl_inr) >= 0 ? "pos" : "neg"}">${fmtInrExact(s.pnl_inr)}</td>
            <td class="num ${Number(s.contribution_to_return_pct) >= 0 ? "pos" : "neg"}">${fmtPct(s.contribution_to_return_pct)}</td>
          </tr>`
          )
          .join("")
      : '<tr><td colspan="5" style="color:var(--subtle);">No sector breakdown available.</td></tr>';

    const annualRets = res.returns_breakdown?.annual_returns || [];
    const annualEntries = Array.isArray(annualRets)
      ? annualRets.map((item) => [item.year, item.return_pct])
      : Object.entries(annualRets);
    $("calendarReturnsStrip").innerHTML = annualEntries
      .map(
        ([yr, pct]) => `
        <div class="metric-box">
          <div class="metric-box-label">CY ${escapeHtml(yr)}</div>
          <div class="metric-box-val ${Number(pct) >= 0 ? "pos" : "neg"}">${fmtPct(pct)}</div>
        </div>`
      )
      .join("");

    const contribs = res.contributions || [];
    $("contribTableBody").innerHTML = contribs
      .map(
        (c) => `
        <tr>
          <td><strong>${escapeHtml(c.symbol)}</strong></td>
          <td><span class="pill">${escapeHtml(c.exchange)}</span></td>
          <td>${escapeHtml(c.sector_name)}</td>
          <td class="num">${Number(c.target_weight_pct).toFixed(1)}%</td>
          <td class="num">${Number(c.ending_weight_pct).toFixed(1)}%</td>
          <td class="num">${fmtInrExact(c.start_price)}</td>
          <td class="num">${fmtInrExact(c.end_price)}</td>
          <td class="num ${Number(c.stock_return_pct) >= 0 ? "pos" : "neg"}">${fmtPct(c.stock_return_pct)}</td>
          <td class="num">${fmtInrExact(c.dividend_income)}</td>
          <td class="num">${fmtInrExact(c.transaction_costs)}</td>
          <td class="num ${Number(c.realized_unrealized_pnl) >= 0 ? "pos" : "neg"}">${fmtInrExact(c.realized_unrealized_pnl)}</td>
          <td class="num ${Number(c.contribution_to_return_pct) >= 0 ? "pos" : "neg"}">${fmtPct(c.contribution_to_return_pct)}</td>
        </tr>`
      )
      .join("");

    renderRebalancingTable(res);
    renderTradesTable();

    const discs = res.disclosures || [];
    $("disclosuresList").innerHTML = discs.map((d) => `<div>&bull; ${escapeHtml(d)}</div>`).join("");
  }

  /** Renders periodic rebalancing summary metrics and per-event buy, sell, and hold activity rows. */
  function renderRebalancingTable(res) {
    const alloc = res.allocation_snapshots || {};
    const events = alloc.rebalance_snapshots || [];
    const summary = alloc.rebalance_summary || {};
    $("rebalanceCountBadge").textContent = String(events.length);

    const kpis = [
      ["Initial Added (Day 0)", `${summary.initial_stocks_added ?? 0} stk (+${summary.initial_shares_bought ?? 0} sh)`],
      ["New Added (Cycles)", `${summary.total_new_stocks_added ?? 0} stocks`],
      ["Bought (Rebalances)", `${summary.total_stock_buys ?? 0} (+${summary.total_shares_bought ?? 0} sh)`],
      ["Sold (Rebalances)", `${summary.total_stock_sells ?? 0} (-${summary.total_shares_sold ?? 0} sh)`],
      ["Held Unchanged", `${summary.total_stock_holds ?? 0} checks`],
      ["Rebalance Fees", fmtInrExact(summary.total_rebalance_costs_inr ?? 0)],
    ];
    $("rebalanceSummaryStrip").innerHTML = kpis
      .map(([lbl, val]) => `<div class="metric-box"><div class="metric-box-label">${escapeHtml(lbl)}</div><div class="metric-box-val">${escapeHtml(val)}</div></div>`)
      .join("");

    $("rebalanceTableBody").innerHTML = events.length
      ? events
          .map((ev, idx) => {
            const actionBrief = (ev.actions || [])
              .map((a) => {
                const tag = a.delta_shares > 0 ? `+${a.delta_shares}` : a.delta_shares < 0 ? `${a.delta_shares}` : "HOLD";
                return `${a.symbol}:${tag}`;
              })
              .join(", ");
            return `
          <tr>
            <td><strong>#${ev.event_number || idx + 1} ${escapeHtml(ev.month_label || "")}</strong></td>
            <td>${escapeHtml(ev.execution_date || "")}</td>
            <td class="num">+${ev.new_stocks_added_count ?? 0}</td>
            <td class="num pos">${ev.stocks_bought_count ?? 0} (+${ev.total_bought_shares ?? 0} / ${fmtInrExact(ev.total_buy_value_inr ?? 0)})</td>
            <td class="num neg">${ev.stocks_sold_count ?? 0} (-${ev.total_sold_shares ?? 0} / ${fmtInrExact(ev.total_sell_value_inr ?? 0)})</td>
            <td class="num">${ev.stocks_held_count ?? 0} (${ev.held_unchanged_shares ?? 0} sh)</td>
            <td class="num">${fmtInrExact(ev.total_cost_inr ?? 0)}</td>
            <td style="font-size: 11px; color: var(--subtle);">${escapeHtml(actionBrief || ev.reason || "")}</td>
          </tr>`;
          })
          .join("")
      : '<tr><td colspan="8" style="text-align:center; color:var(--subtle); padding:14px;">No periodic rebalancing cycles under selected strategy (switch to Monthly to inspect monthly buys, sells, and holds).</td></tr>';
  }

  /** Renders the trade execution ledger filtered by the currently selected ALL/BUY/SELL filter. */
  function renderTradesTable() {
    const allTrades = state.activeResult?.trades || [];
    const filtered = state.tradeFilter === "ALL" ? allTrades : allTrades.filter((t) => t.action === state.tradeFilter);
    $("tradesCount").textContent = String(filtered.length);
    $("tradesTableBody").innerHTML = filtered.length
      ? filtered
          .map(
            (t) => `
          <tr>
            <td>${escapeHtml(t.execution_date)}</td>
            <td><strong>${escapeHtml(t.symbol)}</strong></td>
            <td><span class="pill ${t.action === "BUY" ? "pill-green" : ""}">${escapeHtml(t.action)}</span></td>
            <td class="num">${t.quantity}</td>
            <td class="num">${fmtInrExact(t.execution_price)}</td>
            <td class="num">${fmtInrExact(t.gross_amount)}</td>
            <td class="num">${fmtInrExact(t.total_cost)}</td>
            <td style="font-size: 11px; color: var(--subtle);">${escapeHtml(t.reason || "")}</td>
          </tr>`
          )
          .join("")
      : '<tr><td colspan="8" style="text-align:center; color:var(--subtle); padding:14px;">No ledger entries match this filter.</td></tr>';
  }

  /** Fetches available backtest date bounds and broker fee profiles from the backend to populate controls. */
  async function initMetadata() {
    $("hostBadge").textContent = `External Host: ${window.location.host}`;
    $("emptyHostSpan").textContent = window.location.host;
    try {
      const res = await fetch("/api/broker/metadata");
      if (!res.ok) return;
      const meta = await res.json();
      state.metadata = meta;
      if (meta.min_date && meta.max_date) {
        $("startDateInput").min = meta.min_date;
        $("startDateInput").max = meta.max_date;
        $("endDateInput").min = meta.min_date;
        $("endDateInput").max = meta.max_date;
        $("startDateInput").value = meta.min_date;
        $("endDateInput").value = meta.max_date;
      }
      if (Array.isArray(meta.broker_profiles) && meta.broker_profiles.length) {
        $("brokerSelect").innerHTML = meta.broker_profiles
          .map((b) => `<option value="${escapeHtml(b.broker_id)}">${escapeHtml(b.broker_name)}</option>`)
          .join("");
      }
    } catch {
      // Defaults remain functional
    }
  }

  /** Checks URL fragment or query parameters for a Lucid cross-host basket handoff and optionally auto-runs it. */
  async function checkIncomingLucidImport() {
    const params = new URLSearchParams(window.location.search);
    const handoffId = params.get("handoff");
    const hash = window.location.hash || "";
    const autoRun = params.get("autorun") === "1" || hash.includes("autorun=1");

    let rawJson = null;
    if (hash.includes("lucid_import=")) {
      const m = hash.match(/lucid_import=([^&]+)/);
      if (m && m[1]) {
        try {
          rawJson = decodeBase64UrlUtf8(m[1]);
        } catch {
          showError("Invalid cross-host import payload in URL fragment.");
        }
      }
    }

    if (rawJson) {
      const parsed = await importText("json", rawJson, { fromUserImport: false });
      $("handoffBanner").classList.remove("hidden");
      $("handoffTitle").textContent = `Imported Portfolio from Lucid (${parsed.holdings.length} stocks)`;
      $("handoffMeta").textContent = `Basket: ${parsed.title} • Capital: ${fmtInr(parsed.initial_capital)} • Host Isolation Active (${window.location.host})`;
      if (autoRun && parsed.can_proceed) {
        await runBacktest();
      }
      return;
    }

    if (handoffId) {
      try {
        const res = await fetch(`/api/broker/handoff/${encodeURIComponent(handoffId)}`);
        if (!res.ok) throw new Error("Handoff basket expired or not found.");
        const parsed = await res.json();
        applyImportedBasket(parsed, { fromUserImport: false });
        $("handoffBanner").classList.remove("hidden");
        $("handoffTitle").textContent = `Imported Portfolio from Lucid (${parsed.holdings.length} stocks)`;
        $("handoffMeta").textContent = `Basket: ${parsed.title} • Capital: ${fmtInr(parsed.initial_capital)}`;
        if (autoRun && parsed.can_proceed) {
          await runBacktest();
        }
      } catch (err) {
        showError(err.message || "Could not load Lucid handoff basket.");
      }
    }
  }

  /** Binds DOM event listeners for tabs, drag-and-drop import, ticker search, weight tools, filters, and buttons. */
  function wireEvents() {
    document.querySelectorAll("[data-import-tab]").forEach((btn) => {
      btn.addEventListener("click", () => setImportTab(btn.dataset.importTab));
    });

    const dz = $("dropzone");
    const fileInp = $("fileInput");
    $("browseFileBtn").addEventListener("click", (e) => {
      e.stopPropagation();
      fileInp.click();
    });
    dz.addEventListener("click", () => fileInp.click());
    fileInp.addEventListener("change", () => {
      if (fileInp.files && fileInp.files[0]) importFile(fileInp.files[0]);
    });
    dz.addEventListener("dragover", (e) => {
      e.preventDefault();
      dz.classList.add("dragover");
    });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      if (e.dataTransfer?.files?.[0]) importFile(e.dataTransfer.files[0]);
    });

    $("parsePasteBtn").addEventListener("click", async () => {
      try {
        await importText("auto", $("pasteTextarea").value);
      } catch (err) {
        showError(err.message || "Failed to parse pasted text.");
      }
    });

    // Loads a sample order slip into the paste input box for quick testing.
    const loadSample = async () => {
      const sampleText = "RELIANCE: 25\nTCS: 25\nHDFCBANK: 25\nINFY: 25";
      $("pasteTextarea").value = sampleText;
      await importText("text", sampleText);
    };
    $("loadSampleBtn").addEventListener("click", loadSample);
    $("emptySampleBtn").addEventListener("click", async () => {
      await loadSample();
      await runBacktest();
    });

    let searchTimer = null;
    $("symbolSearchInput").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      const q = e.target.value.trim();
      const dd = $("searchResults");
      if (q.length < 2) {
        dd.classList.add("hidden");
        return;
      }
      searchTimer = setTimeout(async () => {
        try {
          const res = await fetch(`/api/broker/securities/search?q=${encodeURIComponent(q)}&limit=8`);
          const data = await res.json();
          const items = data.results || [];
          if (!items.length) {
            dd.classList.add("hidden");
            return;
          }
          dd.innerHTML = items
            .map(
              (c) => `
              <button type="button" class="search-item" data-sym="${escapeHtml(c.symbol)}" data-name="${escapeHtml(c.company_name || c.security_name || c.symbol)}" data-exch="${escapeHtml(c.exchange || "NSE")}" data-isin="${escapeHtml(c.isin || "")}">
                <span><strong>${escapeHtml(c.symbol)}</strong> &mdash; ${escapeHtml(c.company_name || c.security_name || "")}</span>
                <span class="pill">${escapeHtml(c.exchange || "NSE")}</span>
              </button>`
            )
            .join("");
          dd.classList.remove("hidden");
          dd.querySelectorAll(".search-item").forEach((btn) => {
            btn.addEventListener("click", () => {
              const sym = btn.dataset.sym;
              if (!state.holdings.some((h) => h.symbol === sym)) {
                state.holdings.push({
                  symbol: sym,
                  company_name: btn.dataset.name,
                  exchange: btn.dataset.exch || "NSE",
                  isin: btn.dataset.isin || null,
                  weight_pct: state.holdings.length ? 0 : 100,
                });
                equalizeWeights();
              }
              dd.classList.add("hidden");
              $("symbolSearchInput").value = "";
            });
          });
        } catch {
          dd.classList.add("hidden");
        }
      }, 180);
    });

    $("equalWeightBtn").addEventListener("click", equalizeWeights);
    $("normalizeWeightBtn").addEventListener("click", normalizeWeights);
    if ($("useTargetWeightsBtn")) {
      $("useTargetWeightsBtn").addEventListener("click", () => applyWeightBasis("target"));
    }
    if ($("useOrderWeightsBtn")) {
      $("useOrderWeightsBtn").addEventListener("click", () => applyWeightBasis("order"));
    }
    $("capitalInput").addEventListener("input", renderImportSummary);
    $("cashReserveInput").addEventListener("input", renderImportSummary);

    $("presetGroup").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preset]");
      if (!btn) return;
      state.activePreset = btn.dataset.preset;
      document.querySelectorAll("#presetGroup .preset-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      $("customDatesRow").classList.toggle("hidden", state.activePreset !== "CUSTOM");
    });

    $("runBacktestBtn").addEventListener("click", runBacktest);
    $("rerunHandoffBtn").addEventListener("click", runBacktest);
    if ($("nudgeRunBacktestBtn")) $("nudgeRunBacktestBtn").addEventListener("click", runBacktest);
    if ($("emptyRunExtractedBtn")) $("emptyRunExtractedBtn").addEventListener("click", runBacktest);
    if ($("topRerunBtn")) $("topRerunBtn").addEventListener("click", runBacktest);
    if ($("newBacktestBtn")) $("newBacktestBtn").addEventListener("click", resetBacktestWorkspace);
    if ($("nudgeResetBtn")) $("nudgeResetBtn").addEventListener("click", resetBacktestWorkspace);
    if ($("handoffNewBtn")) $("handoffNewBtn").addEventListener("click", resetBacktestWorkspace);

    $("tradeFilterGroup").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-side]");
      if (!btn) return;
      state.tradeFilter = btn.dataset.side;
      document.querySelectorAll("#tradeFilterGroup .preset-btn").forEach((b) => {
        b.classList.toggle("active", b === btn);
      });
      renderTradesTable();
    });

    document.querySelectorAll(".export-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const bid = state.activeResult?.backtest_id;
        if (!bid) return;
        window.open(`/api/broker/backtest/${encodeURIComponent(bid)}/export?format=${encodeURIComponent(btn.dataset.fmt)}`, "_blank", "noopener");
      });
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    wireEvents();
    await initMetadata();
    await checkIncomingLucidImport();
  });
})();
