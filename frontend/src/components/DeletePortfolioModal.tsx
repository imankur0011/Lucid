"use client";

/**
 * Confirmation modal for permanently deleting a single portfolio, a selected batch, or all portfolios.
 * Summarizes affected capital and holding counts while clarifying that user account data stays intact.
 */
import React, { useState, useMemo } from "react";
import { PortfolioVersion, PortfolioSummary, deletePortfolio, deletePortfoliosBatch, deleteAllPortfolios } from "../lib/api";
import { IconTrash, IconX, IconAlertCircle } from "./icons";

export interface DeletePortfolioItem {
  portfolio_id: string;
  portfolio_name?: string;
  version_number?: number;
  investment_amount?: number;
  holdings_count?: number;
  risk_category?: string;
}

interface DeletePortfolioModalProps {
  isOpen: boolean;
  onClose: () => void;
  portfolio?: PortfolioVersion | PortfolioSummary | null;
  portfolios?: (PortfolioSummary | PortfolioVersion | DeletePortfolioItem)[];
  isDeleteAll?: boolean;
  onDeleted: () => void;
}

/** Normalizes PortfolioSummary, PortfolioVersion, or DeletePortfolioItem inputs into a uniform display record. */
function toDeleteItem(raw: PortfolioSummary | PortfolioVersion | DeletePortfolioItem): DeletePortfolioItem {
  if ("latest_version" in raw) {
    const lv = raw.latest_version;
    const rawHoldings = Array.isArray(lv?.holdings) ? lv.holdings : [];
    const activeHoldings = rawHoldings.filter((h) => Number(h.shares_quantity || 0) > 0);
    return {
      portfolio_id: raw.portfolio_id,
      portfolio_name: raw.portfolio_name || lv?.portfolio_name || `Portfolio v#${lv?.version_number || 1}`,
      version_number: lv?.version_number ?? 1,
      investment_amount: lv?.investment_amount !== undefined ? Number(lv.investment_amount) : 0,
      holdings_count: activeHoldings.length || rawHoldings.length,
      risk_category: lv?.risk_category || "unclassified",
    };
  }
  if ("holdings" in raw) {
    const rawHoldings = Array.isArray(raw.holdings) ? raw.holdings : [];
    const activeHoldings = rawHoldings.filter((h) => Number(h.shares_quantity || 0) > 0);
    return {
      portfolio_id: raw.portfolio_id,
      portfolio_name: raw.portfolio_name || `Portfolio v#${raw.version_number || 1}`,
      version_number: raw.version_number ?? 1,
      investment_amount: raw.investment_amount !== undefined ? Number(raw.investment_amount) : 0,
      holdings_count: activeHoldings.length || rawHoldings.length,
      risk_category: raw.risk_category || "unclassified",
    };
  }
  const item = raw as DeletePortfolioItem;
  return {
    portfolio_id: item.portfolio_id,
    portfolio_name: item.portfolio_name || `Portfolio v#${item.version_number || 1}`,
    version_number: item.version_number ?? 1,
    investment_amount: item.investment_amount !== undefined ? Number(item.investment_amount) : 0,
    holdings_count: item.holdings_count ?? 0,
    risk_category: item.risk_category || "unclassified",
  };
}

/** Renders an irreversible deletion confirmation dialog supporting single, batch, and delete-all modes. */
export function DeletePortfolioModal({
  isOpen,
  onClose,
  portfolio,
  portfolios,
  isDeleteAll = false,
  onDeleted,
}: DeletePortfolioModalProps) {
  const [isDeleting, setIsDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Normalize targets into an array of items to delete
  const itemsToDelete: DeletePortfolioItem[] = useMemo(() => {
    if (portfolios && portfolios.length > 0) {
      return portfolios.map(toDeleteItem);
    }

    if (portfolio) {
      return [toDeleteItem(portfolio)];
    }

    return [];
  }, [portfolio, portfolios]);

  if (!isOpen || itemsToDelete.length === 0) return null;

  const totalCapital = itemsToDelete.reduce((acc, curr) => acc + (curr.investment_amount || 0), 0);
  const count = itemsToDelete.length;

  /** Invokes the matching single, batch, or delete-all API endpoint and notifies parent on completion. */
  const handleDelete = async () => {
    setIsDeleting(true);
    setError(null);
    try {
      if (isDeleteAll) {
        await deleteAllPortfolios();
      } else if (itemsToDelete.length > 1) {
        await deletePortfoliosBatch(itemsToDelete.map((i) => i.portfolio_id));
      } else {
        await deletePortfolio(itemsToDelete[0].portfolio_id);
      }
      setIsDeleting(false);
      onDeleted();
      onClose();
    } catch (err: unknown) {
      setIsDeleting(false);
      const msg = err instanceof Error ? err.message : "Failed to delete portfolio(s)";
      setError(msg);
    }
  };

  const dialogTitle = isDeleteAll
    ? "Delete All Portfolios"
    : count > 1
    ? `Delete ${count} Selected Portfolios`
    : `Delete Portfolio`;

  const confirmButtonText = isDeleteAll
    ? "Delete All Portfolios"
    : count > 1
    ? `Delete ${count} Portfolios`
    : "Delete Portfolio";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs overscroll-contain animate-fadeIn">
      <div
        className="w-full max-w-lg max-h-[90vh] flex flex-col rounded-2xl bg-white border border-[#E3E0D6] shadow-xl overflow-hidden animate-scaleUp"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-portfolio-title"
      >
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-[#E3E0D6] bg-[#FDFBF7] shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-red-50 border border-red-200 text-red-600 flex items-center justify-center shrink-0">
              <IconTrash className="w-5 h-5" />
            </div>
            <div>
              <h3 id="delete-portfolio-title" className="text-base font-bold text-[#142A3B]">
                {dialogTitle}
              </h3>
              <p className="text-xs text-[#526277]">
                {isDeleteAll
                  ? "Wiping all saved portfolios from account"
                  : count > 1
                  ? `Batch deletion of ${count} investor portfolios`
                  : "Irreversible portfolio removal"}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            disabled={isDeleting}
            type="button"
            className="p-1.5 text-[#526277] hover:text-[#142A3B] hover:bg-[#E3E0D6]/50 rounded-lg transition-colors cursor-pointer"
            aria-label="Close dialog"
          >
            <IconX className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-5 space-y-4 text-left flex-1 min-h-0 overflow-y-auto overscroll-contain">
          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-800 text-xs flex items-center gap-2">
              <IconAlertCircle className="w-4 h-4 text-red-600 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* List of portfolios to be deleted */}
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs font-semibold text-[#4A5568]">
              <span>Portfolios targeted for deletion ({count}):</span>
              {totalCapital > 0 && (
                <span className="text-[#142A3B] font-bold">
                  Total: ₹{totalCapital.toLocaleString("en-IN")}
                </span>
              )}
            </div>

            <div className="max-h-48 overflow-y-auto space-y-2 border border-[#E3E0D6] rounded-xl p-2.5 bg-[#FDFBF7]">
              {itemsToDelete.map((item) => (
                <div
                  key={item.portfolio_id}
                  className="p-2.5 rounded-lg bg-white border border-[#E3E0D6] flex items-center justify-between gap-3 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-bold text-[#142A3B] truncate">{item.portfolio_name}</div>
                    <div className="text-[11px] text-[#526277] flex items-center gap-2 mt-0.5">
                      <span>v#{item.version_number}</span>
                      <span>•</span>
                      <span className="uppercase text-[#285C4D] font-medium">
                        {item.risk_category?.replace(/_/g, " ")}
                      </span>
                      <span>•</span>
                      <span>{item.holdings_count} stocks</span>
                    </div>
                  </div>
                  {item.investment_amount ? (
                    <div className="text-right shrink-0 font-bold text-[#142A3B]">
                      ₹{item.investment_amount.toLocaleString("en-IN")}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          </div>

          <div className="text-xs text-[#4A5568] leading-relaxed space-y-2">
            <p>
              Are you sure you want to permanently delete{" "}
              {isDeleteAll
                ? "all saved portfolios"
                : count > 1
                ? `these ${count} portfolios`
                : "this portfolio"}
              ? This action will immediately remove:
            </p>
            <ul className="list-disc list-inside space-y-1 text-[#526277] pl-1">
              <li>Stock allocations, integer whole-share decisions, and execution order slips</li>
              <li>Agent deliberation audit logs, reasoning evidence, and SEC/BSE filings links</li>
              <li>Scenario stress simulations and historical version snapshots</li>
            </ul>
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-xs">
              <strong>Account Safety:</strong> Your Lucid investor account and other portfolios will remain untouched. Registered credentials, financial goals, and SEBI suitability assessment answers are safely preserved.
            </div>
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center justify-end gap-3 p-4 border-t border-[#E3E0D6] bg-[#FDFBF7] shrink-0">
          <button
            onClick={onClose}
            disabled={isDeleting}
            type="button"
            className="px-4 py-2 rounded-xl border border-[#E3E0D6] bg-white text-xs font-bold text-[#142A3B] hover:bg-[#F7F6F1] transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            onClick={handleDelete}
            disabled={isDeleting}
            type="button"
            className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white text-xs font-bold flex items-center gap-2 transition-colors cursor-pointer shadow-xs"
          >
            {isDeleting ? (
              <>
                <div className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                <span>Deleting...</span>
              </>
            ) : (
              <>
                <IconTrash className="w-3.5 h-3.5" />
                <span>{confirmButtonText}</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

export default DeletePortfolioModal;
