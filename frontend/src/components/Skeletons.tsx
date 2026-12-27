"use client";

/**
 * Reusable shimmer loading skeleton placeholders for metric cards, holdings tables, and explainability views.
 */
import React from "react";

/** Renders an animated placeholder skeleton matching a KPI metric summary card. */
export function MetricCardSkeleton() {
  return (
    <div
      className="p-5 rounded-2xl bg-[var(--bg-surface)] border border-[var(--border-light)] space-y-3"
      aria-hidden="true"
    >
      <div className="h-3 w-28 skeleton-shimmer rounded-md" />
      <div className="h-8 w-24 skeleton-shimmer rounded-md" />
      <div className="h-3 w-36 skeleton-shimmer rounded-md" />
    </div>
  );
}

/** Renders an animated placeholder skeleton matching a five-row portfolio holdings table. */
export function HoldingsTableSkeleton() {
  return (
    <div
      className="p-6 sm:p-7 rounded-2xl bg-[var(--bg-surface)] border border-[var(--border-light)] space-y-4"
      aria-hidden="true"
    >
      <div className="flex justify-between items-center pb-3 border-b border-[var(--border-subtle)]">
        <div className="h-5 w-48 skeleton-shimmer rounded-md" />
        <div className="h-4 w-24 skeleton-shimmer rounded-md" />
      </div>
      <div className="space-y-3">
        {[1, 2, 3, 4, 5].map((i) => (
          <div
            key={i}
            className="flex justify-between items-center py-2.5 border-b border-[var(--bg-surface-subtle)]"
          >
            <div className="space-y-1.5">
              <div className="h-4 w-32 skeleton-shimmer rounded-md" />
              <div className="h-3 w-20 skeleton-shimmer rounded-md" />
            </div>
            <div className="flex gap-6">
              <div className="h-4 w-12 skeleton-shimmer rounded-md" />
              <div className="h-4 w-16 skeleton-shimmer rounded-md" />
              <div className="h-4 w-20 skeleton-shimmer rounded-md" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Renders an animated placeholder skeleton matching the explainability dashboard layout. */
export function ExplainabilitySkeleton() {
  return (
    <div
      className="p-6 sm:p-8 rounded-2xl bg-[var(--bg-surface)] border border-[var(--border-light)] space-y-6"
      aria-hidden="true"
    >
      <div className="space-y-2.5">
        <div className="h-3 w-32 skeleton-shimmer rounded-md" />
        <div className="h-7 w-64 skeleton-shimmer rounded-md" />
        <div className="h-4 w-full max-w-md skeleton-shimmer rounded-md" />
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="p-3 rounded-xl border border-[var(--border-light)] skeleton-shimmer h-16" />
        ))}
      </div>
      <div className="p-5 rounded-xl bg-[var(--bg-surface-subtle)] border border-[var(--border-light)] space-y-3">
        <div className="h-4 w-40 skeleton-shimmer rounded-md" />
        <div className="h-3 w-full skeleton-shimmer rounded-md" />
        <div className="h-3 w-4/5 skeleton-shimmer rounded-md" />
      </div>
    </div>
  );
}
