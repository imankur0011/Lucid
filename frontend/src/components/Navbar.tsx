"use client";

/**
 * Context-aware top navigation bar adapting between landing, auth, onboarding, and dashboard modes.
 * Displays market freshness badge, notifications bell, risk tier tag, responsive drawer, and auth actions.
 */
import React, { useState, useEffect } from "react";
import { BRAND, NavigationTab } from "../lib/brand";
import {
  IconShield,
  IconChartBar,
  IconLightbulb,
  IconRefresh,
  IconBolt,
  IconMenu,
  IconX,
  IconUser,
  IconArrowUpRight,
  IconTrendingUp,
} from "./icons";
import { RiskAssessment, DataFreshnessMetadata, fetchMarketDataHealth } from "../lib/api";
import { NotificationsPanel } from "./NotificationsPanel";

interface NavbarProps {
  appView: "landing" | "auth" | "onboarding" | "dashboard";
  activeTab: NavigationTab;
  onTabChange: (tab: NavigationTab) => void;
  assessment: RiskAssessment | null;
  activeRiskCategory?: string | null;
  onOpenAuthModal: () => void;
  onLogin?: () => void;
  onStartOnboarding: () => void;
  onGoToLanding: () => void;
  onGoToDashboard: () => void;
  onGoToBacktesting?: () => void;
  onLogout: () => void;
  isAuthenticated: boolean;
  hasPortfolio: boolean;
}

/** Renders primary branding, tab navigation, live freshness indicator, notifications, and profile controls. */
export function Navbar({
  appView,
  activeTab,
  onTabChange,
  assessment,
  activeRiskCategory,
  onOpenAuthModal,
  onLogin,
  onStartOnboarding,
  onGoToLanding,
  onGoToDashboard,
  onGoToBacktesting,
  onLogout,
  isAuthenticated,
  hasPortfolio,
}: NavbarProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [freshness, setFreshness] = useState<DataFreshnessMetadata | null>(null);

  useEffect(() => {
    if (appView !== "dashboard") return;
    let active = true;
    fetchMarketDataHealth()
      .then((res) => {
        if (active && res?.data_freshness) {
          setFreshness(res.data_freshness);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [appView]);

  const tabIcons: Record<string, React.ReactNode> = {
    results: <IconChartBar className="w-4 h-4" />,
    why: <IconLightbulb className="w-4 h-4" />,
    scenarios: <IconBolt className="w-4 h-4" />,
    diagnosis: <IconRefresh className="w-4 h-4" />,
    benchmarks: <IconTrendingUp className="w-4 h-4" />,
  };

  return (
    <header className="border-b border-[var(--border-light)] bg-[var(--bg-surface)]/95 backdrop-blur-md sticky top-0 z-50 transition-colors">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Top Main Brand Header */}
      <div className="w-full max-w-[1440px] 2xl:max-w-[1536px] mx-auto px-3 sm:px-6 lg:px-10 h-16 flex items-center justify-between gap-2">
        {/* Brand Logo & Descriptor (semantic button for keyboard accessibility) */}
        <button
          type="button"
          onClick={onGoToLanding}
          aria-label={`${BRAND.name} — Return to home`}
          className="flex items-center gap-2.5 sm:gap-3 cursor-pointer group select-none text-left shrink-0 rounded-xl p-1 -ml-1"
        >
          <div className="w-9 h-9 rounded-xl bg-[var(--brand-navy)] text-white flex items-center justify-center font-bold text-lg shadow-xs group-hover:bg-[var(--brand-navy-hover)] transition-colors shrink-0">
            {BRAND.symbol}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-extrabold tracking-tight text-lg sm:text-xl text-[var(--text-primary)] leading-none">
                {BRAND.name}
              </span>
              <span className="hidden lg:inline-block text-[11px] px-2.5 py-0.5 rounded-full font-semibold bg-[var(--bg-surface-elevated)] text-[var(--text-secondary)] border border-[var(--border-light)] whitespace-nowrap">
                {BRAND.version}
              </span>
            </div>
            <p className="text-[11px] text-[var(--text-muted)] font-medium hidden lg:block mt-0.5 whitespace-nowrap">
              {BRAND.descriptor}
            </p>
          </div>
        </button>

        {/* Right Action Controls depending on View */}
        <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
          {/* Landing / Auth View Header Controls */}
          {appView === "landing" && (
            <div className="flex items-center gap-2 sm:gap-2.5">
              {hasPortfolio ? (
                <>
                  <button
                    onClick={onGoToDashboard}
                    type="button"
                    className="h-9 sm:h-10 px-3.5 sm:px-4 rounded-xl bg-[var(--brand-primary)] hover:bg-[var(--brand-primary-hover)] text-white text-xs sm:text-sm font-bold transition-colors btn-fiduciary cursor-pointer inline-flex items-center gap-1.5 whitespace-nowrap"
                  >
                    <span>My Portfolio</span>
                    <IconArrowUpRight className="w-3.5 h-3.5" />
                  </button>
                  {onGoToBacktesting && (
                    <button
                      onClick={onGoToBacktesting}
                      type="button"
                      className="hidden md:inline-flex h-10 px-3.5 rounded-xl bg-[var(--bg-canvas)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-light)] text-[var(--text-primary)] text-sm font-semibold transition-colors btn-fiduciary cursor-pointer items-center gap-1.5 whitespace-nowrap"
                    >
                      <IconTrendingUp className="w-3.5 h-3.5 text-[var(--accent-forest)]" />
                      <span>Backtesting</span>
                    </button>
                  )}
                </>
              ) : null}

              {isAuthenticated && hasPortfolio && (
                <button
                  onClick={onStartOnboarding}
                  type="button"
                  className="hidden sm:inline-flex h-10 px-4 rounded-xl bg-[var(--brand-navy)] hover:bg-[var(--brand-navy-hover)] text-white text-sm font-bold transition-colors btn-fiduciary cursor-pointer items-center whitespace-nowrap"
                >
                  New Portfolio
                </button>
              )}

              {isAuthenticated ? (
                <button
                  onClick={onOpenAuthModal}
                  type="button"
                  aria-label="Profile Account"
                  className="w-9 h-9 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-light)] hover:border-[var(--border-strong)] text-[var(--text-secondary)] flex items-center justify-center transition-colors btn-fiduciary cursor-pointer"
                  title="Investor Profile"
                >
                  <IconUser className="w-4 h-4" />
                </button>
              ) : (
                <button
                  onClick={onLogin || onOpenAuthModal}
                  type="button"
                  className="h-9 sm:h-10 px-4 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] text-sm font-semibold text-[var(--text-primary)] hover:bg-[var(--bg-canvas)] transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
                >
                  Log In
                </button>
              )}
            </div>
          )}

          {/* Onboarding View Header Controls */}
          {appView === "onboarding" && (
            <div className="flex items-center gap-2 sm:gap-3">
              <span className="hidden sm:inline-block text-sm text-[var(--text-secondary)] font-medium whitespace-nowrap">
                Investor Setup Wizard
              </span>
              <button
                onClick={onGoToLanding}
                type="button"
                className="h-9 text-sm font-bold text-[var(--text-muted)] hover:text-[var(--text-primary)] px-3 rounded-lg hover:bg-[var(--bg-canvas)] transition-colors cursor-pointer inline-flex items-center gap-1.5 whitespace-nowrap"
              >
                <IconX className="w-3.5 h-3.5" />
                <span>Close</span>
              </button>
            </div>
          )}

          {/* Dashboard View Header Controls */}
          {appView === "dashboard" && (
            <div className="flex items-center gap-1.5 sm:gap-2.5">
              {/* Live Market Regime & Data Freshness Chip */}
              {freshness && (
                <div
                  className="hidden xl:flex items-center gap-1.5 text-[11px] bg-[var(--bg-canvas)] border border-[var(--border-light)] px-2.5 py-1.5 rounded-lg text-[var(--text-secondary)] font-semibold whitespace-nowrap"
                  title={`${freshness.market_session_label} • ${freshness.source_label}`}
                >
                  <span
                    className={`w-2 h-2 rounded-full ${
                      freshness.market_open ? "bg-[#1E5645]" : "bg-[#526277]"
                    }`}
                  />
                  <span>{freshness.market_regime}</span>
                  <span className="text-[var(--border-strong)]" aria-hidden="true">&bull;</span>
                  <span className="tabular-nums">
                    VIX {freshness.india_vix != null && Number.isFinite(freshness.india_vix) ? freshness.india_vix.toFixed(1) : "—"}
                  </span>
                </div>
              )}

              {/* Active Risk Profile Pill */}
              {(activeRiskCategory || assessment?.risk_category) && (
                <div className="hidden md:flex items-center gap-1.5 text-xs bg-[var(--accent-forest-bg)] border border-[var(--accent-forest-border)] px-3 py-1.5 rounded-lg text-[var(--accent-forest)] font-bold uppercase tracking-wide whitespace-nowrap">
                  <IconShield className="w-3.5 h-3.5 text-[var(--accent-forest)]" />
                  <span>{(activeRiskCategory || assessment?.risk_category || "moderate").replace(/_/g, " ")}</span>
                </div>
              )}

              {/* Create New Portfolio Button (compact on mobile so navbar never clips) */}
              <button
                onClick={onStartOnboarding}
                type="button"
                aria-label="Create New Portfolio"
                className="h-9 sm:h-10 px-2.5 sm:px-4 rounded-xl bg-[var(--brand-navy)] hover:bg-[var(--brand-navy-hover)] text-white text-xs sm:text-sm font-bold transition-colors btn-fiduciary cursor-pointer inline-flex items-center gap-1 whitespace-nowrap"
              >
                <span aria-hidden="true">+</span>
                <span className="sm:hidden">New</span>
                <span className="hidden sm:inline">New Portfolio</span>
              </button>

              {/* Notifications & Alert Bell */}
              <NotificationsPanel onNavigateTab={onTabChange} />

              {/* Profile & Account Trigger (icon-only on mobile, labeled on sm+) */}
              <button
                onClick={onOpenAuthModal}
                type="button"
                aria-label="User Account Profile"
                className="h-9 sm:h-10 w-9 sm:w-auto sm:px-3.5 flex items-center justify-center gap-2 text-sm bg-[var(--bg-canvas)] hover:bg-[var(--bg-surface-elevated)] border border-[var(--border-light)] hover:border-[var(--border-strong)] rounded-xl text-[var(--text-primary)] transition-colors btn-fiduciary cursor-pointer whitespace-nowrap"
                title="Investor Profile & Account"
              >
                <IconUser className="w-4 h-4 text-[var(--brand-primary)]" />
                <span className="hidden sm:inline font-semibold text-xs sm:text-sm">Profile</span>
              </button>

              {/* Logout Button (hidden inside mobile menu below sm so 390px stays spotless) */}
              <button
                onClick={onLogout}
                type="button"
                className="hidden sm:inline-flex h-9 items-center text-sm font-semibold text-[var(--text-muted)] hover:text-[var(--accent-rose)] px-2.5 rounded-lg hover:bg-[var(--accent-rose-bg)] transition-colors cursor-pointer whitespace-nowrap"
                title="Log Out"
              >
                Exit
              </button>

              {/* Mobile Menu Toggle */}
              <button
                onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
                type="button"
                aria-label="Toggle navigation menu"
                aria-expanded={mobileMenuOpen}
                className="lg:hidden h-9 w-9 flex items-center justify-center rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-light)] text-[var(--text-primary)] cursor-pointer"
              >
                {mobileMenuOpen ? <IconX className="w-5 h-5" /> : <IconMenu className="w-5 h-5" />}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Secondary Bar: Dashboard Tabs (Desktop) */}
      {appView === "dashboard" && (
        <>
          <nav
            aria-label="Portfolio sections"
            className="hidden lg:flex w-full max-w-[1440px] 2xl:max-w-[1536px] mx-auto px-4 sm:px-6 lg:px-10 gap-7 text-sm font-medium border-t border-[var(--border-light)]"
          >
            <div role="tablist" aria-label="Dashboard views" className="flex items-center gap-7">
              {BRAND.navItems.map((item) => {
                const tabKey = item.id as NavigationTab;
                const isActive = activeTab === tabKey;
                return (
                  <button
                    key={item.id}
                    role="tab"
                    aria-selected={isActive}
                    onClick={() => onTabChange(tabKey)}
                    type="button"
                    className={`py-3.5 border-b-2 transition-colors flex items-center gap-2 cursor-pointer text-sm whitespace-nowrap ${
                      isActive
                        ? "border-[var(--brand-navy)] text-[var(--text-primary)] font-bold"
                        : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <span className={isActive ? "text-[var(--brand-primary)]" : "text-[var(--text-muted)]"}>
                      {tabIcons[tabKey]}
                    </span>
                    <span>{item.label}</span>
                    {item.id === "scenarios" && (
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-[var(--accent-forest-bg)] text-[var(--accent-forest)] border border-[var(--accent-forest-border)] uppercase tracking-wider">
                        Live AI
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </nav>

          {/* Mobile Drawer Navigation for Dashboard */}
          {mobileMenuOpen && (
            <nav
              aria-label="Mobile portfolio sections"
              className="lg:hidden border-t border-[var(--border-light)] bg-[var(--bg-surface)] px-4 py-3 space-y-1.5 shadow-lg view-transition"
            >
              {BRAND.navItems.map((item) => {
                const tabKey = item.id as NavigationTab;
                const isActive = activeTab === tabKey;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      onTabChange(tabKey);
                      setMobileMenuOpen(false);
                    }}
                    type="button"
                    className={`w-full text-left px-3.5 py-3 rounded-xl text-sm font-medium flex items-center gap-2.5 transition-colors cursor-pointer min-h-[44px] ${
                      isActive
                        ? "bg-[var(--bg-canvas)] text-[var(--text-primary)] font-bold border border-[var(--brand-navy)]"
                        : "text-[var(--text-secondary)] hover:bg-[var(--bg-canvas)]"
                    }`}
                  >
                    <span className={isActive ? "text-[var(--brand-primary)]" : "text-[var(--text-muted)]"}>
                      {tabIcons[tabKey]}
                    </span>
                    <span>{item.label}</span>
                    {item.id === "scenarios" && (
                      <span className="ml-auto text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-[var(--accent-forest-bg)] text-[var(--accent-forest)] border border-[var(--accent-forest-border)] uppercase tracking-wider">
                        Live AI
                      </span>
                    )}
                  </button>
                );
              })}
              <div className="pt-2 mt-2 border-t border-[var(--border-light)] flex items-center justify-between px-1">
                {(activeRiskCategory || assessment?.risk_category) && (
                  <span className="inline-flex items-center gap-1.5 text-xs bg-[var(--accent-forest-bg)] border border-[var(--accent-forest-border)] px-2.5 py-1 rounded-lg text-[var(--accent-forest)] font-bold uppercase">
                    <IconShield className="w-3.5 h-3.5" />
                    {(activeRiskCategory || assessment?.risk_category || "moderate").replace(/_/g, " ")}
                  </span>
                )}
                <button
                  onClick={() => {
                    setMobileMenuOpen(false);
                    onLogout();
                  }}
                  type="button"
                  className="ml-auto text-sm font-semibold text-[var(--accent-rose)] px-3 py-2 rounded-lg hover:bg-[var(--accent-rose-bg)] cursor-pointer min-h-[40px]"
                >
                  Log Out
                </button>
              </div>
            </nav>
          )}
        </>
      )}
    </header>
  );
}
