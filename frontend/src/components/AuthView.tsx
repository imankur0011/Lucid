"use client";

/**
 * Split-screen registration, login, and demo investor authentication view.
 * Validates inputs, persists profile details on signup, and hands control back on success.
 */
import React, { useState } from "react";
import { BRAND } from "../lib/brand";
import { registerUser, loginWithCredentials, loginDemoUser, updateProfile, UserProfile } from "../lib/api";
import { IconShield, IconAlertTriangle, IconBolt, IconCheck, IconTrendingUp, IconLightbulb } from "./icons";

interface AuthViewProps {
  initialMode?: "register" | "login";
  onSuccess: (authMethod?: "register" | "login" | "demo") => void | Promise<void>;
  onCancel: () => void;
  onProfileUpdated?: (profile: UserProfile) => void;
}

/** Renders Lucid's sign-in and account creation screen with an optional one-click demo investor flow. */
export function AuthView({
  initialMode = "register",
  onSuccess,
  onCancel,
  onProfileUpdated,
}: AuthViewProps) {
  const [mode, setMode] = useState<"register" | "login">(initialMode);
  const [fullName, setFullName] = useState("");
  const [mobileNumber, setMobileNumber] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [agreedToTerms, setAgreedToTerms] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /** Validates form fields and submits either investor registration or credential login requests. */
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !cleanEmail.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }

    if (mode === "register") {
      if (!fullName.trim()) {
        setError("Please enter your name so we can personalize your portfolio.");
        return;
      }
      if (password.length < 6) {
        setError("Password must be at least 6 characters.");
        return;
      }
      if (!agreedToTerms) {
        setError("Please accept the fiduciary simulation terms to proceed.");
        return;
      }
    }

    setLoading(true);
    try {
      if (mode === "register") {
        await registerUser(cleanEmail, password, mobileNumber.trim() || undefined);
        try {
          const updated = await updateProfile({
            display_name: fullName.trim(),
            mobile_number: mobileNumber.trim() || undefined,
          });
          if (onProfileUpdated) onProfileUpdated(updated);
        } catch {
          // Non-blocking profile name update
        }
      } else {
        await loginWithCredentials(cleanEmail, password);
      }
      await onSuccess(mode);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Authentication failed. Please check your credentials.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  /** Signs into the shared demo investor account and triggers the parent authentication callback. */
  const handleDemoLogin = async () => {
    setLoading(true);
    setError(null);
    try {
      await loginDemoUser();
      await onSuccess("demo");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to load demo account.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto my-4 sm:my-8 space-y-4">
      <button
        onClick={onCancel}
        type="button"
        className="text-xs font-semibold text-[var(--text-muted)] hover:text-[var(--text-primary)] inline-flex items-center gap-1.5 transition-colors cursor-pointer"
      >
        ← Back to Overview
      </button>

      {/* Dramatic Split-Screen Auth Shell */}
      <div className="grid grid-cols-1 lg:grid-cols-12 rounded-[1.5rem] overflow-hidden border border-[var(--border-light)] shadow-lg bg-[var(--bg-surface)]">
        {/* Left: Deep Navy Editorial Brand Manifesto */}
        <aside className="hidden lg:flex lg:col-span-5 lucid-navy-hero p-8 xl:p-10 flex-col justify-between">
          <div className="relative z-10 space-y-6">
            <div className="flex items-center gap-2.5">
              <div className="w-10 h-10 rounded-xl bg-white/10 border border-white/20 text-white flex items-center justify-center font-bold text-lg">
                {BRAND.symbol}
              </div>
              <div>
                <div className="text-base font-extrabold text-white tracking-tight">{BRAND.name}</div>
                <div className="text-[11px] text-white/65">Indian Equity Decision Support</div>
              </div>
            </div>

            <div className="space-y-3 pt-4">
              <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-[#7FD4B5]">
                Private-Wealth Clarity
              </p>
              <h2 className="text-3xl font-editorial text-white leading-[1.15]">
                Calm, transparent math for long-term Indian equity investing.
              </h2>
              <p className="text-sm text-white/70 leading-relaxed">
                No hype tips, no black-box picks, no fractional share confusion — only audited data, explicit rules, and whole-share execution plans.
              </p>
            </div>
          </div>

          <div className="relative z-10 space-y-4 pt-8 border-t border-white/12">
            {[
              {
                icon: <IconShield className="w-4 h-4 text-[#7FD4B5]" />,
                title: "Non-Custodial by Design",
                desc: "Your investments stay inside your existing broker account.",
              },
              {
                icon: <IconLightbulb className="w-4 h-4 text-[#7FD4B5]" />,
                title: "Cited Multi-Agent Theses",
                desc: "Understand the P/E, ROE, and risk rationale for every stock.",
              },
              {
                icon: <IconTrendingUp className="w-4 h-4 text-[#7FD4B5]" />,
                title: "5-Year Nifty TRI Backtests",
                desc: "Real historical costs, STT, DP fees, and drawdowns.",
              },
            ].map((p) => (
              <div key={p.title} className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-lg bg-white/8 border border-white/12 flex items-center justify-center shrink-0 mt-0.5">
                  {p.icon}
                </div>
                <div>
                  <div className="text-xs font-bold text-white">{p.title}</div>
                  <div className="text-[11px] text-white/65 leading-relaxed">{p.desc}</div>
                </div>
              </div>
            ))}

            <div className="pt-2 flex items-center gap-2 text-[11px] text-white/60">
              <IconCheck className="w-3.5 h-3.5 text-[#7FD4B5]" />
              <span>Argon2id hashing &bull; DPDP Act, 2023 aligned exports</span>
            </div>
          </div>
        </aside>

        {/* Right: Crisp Auth Workspace */}
        <div className="lg:col-span-7 p-6 sm:p-8 xl:p-10 space-y-5">
          <div className="space-y-1.5">
            <div className="flex items-center gap-2 lg:hidden mb-3">
              <div className="w-9 h-9 rounded-xl bg-[var(--brand-navy)] text-white flex items-center justify-center font-bold text-base">
                {BRAND.symbol}
              </div>
              <span className="font-extrabold text-[var(--text-primary)]">{BRAND.name}</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-editorial text-[var(--text-primary)]">
              {mode === "register" ? "Create Your Investor Profile" : "Welcome Back"}
            </h1>
            <p className="text-xs sm:text-sm text-[var(--text-muted)]">
              {mode === "register"
                ? "Start building your personalized, whole-share Indian stock portfolio."
                : "Access your saved portfolios, rebalance analysis, and order baskets."}
            </p>
          </div>

          {/* 1-Click Demo Shortcut */}
          <div className="p-4 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-light)] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
            <div>
              <div className="text-sm font-bold text-[var(--text-primary)]">Want to test immediately?</div>
              <div className="text-xs text-[var(--text-muted)]">No sign-up or verification needed</div>
            </div>
            <button
              onClick={handleDemoLogin}
              disabled={loading}
              type="button"
              className="w-full sm:w-auto h-9 px-4 rounded-lg bg-[var(--brand-primary)] hover:bg-[var(--brand-primary-hover)] text-white text-xs font-bold transition-colors btn-fiduciary cursor-pointer disabled:opacity-50 whitespace-nowrap inline-flex items-center justify-center gap-1.5"
            >
              {loading ? (
                "Connecting..."
              ) : (
                <>
                  <IconBolt className="w-3.5 h-3.5" />
                  <span>Continue as Demo</span>
                </>
              )}
            </button>
          </div>

          <div className="flex items-center gap-3" role="separator" aria-label="Or continue with email">
            <div className="flex-1 border-t border-[var(--border-light)]" />
            <span className="text-[11px] text-[var(--text-muted)] uppercase font-bold tracking-[0.08em] whitespace-nowrap">
              or continue with email
            </span>
            <div className="flex-1 border-t border-[var(--border-light)]" />
          </div>

          {/* Tab Switcher */}
          <div role="tablist" aria-label="Authentication mode" className="flex rounded-xl bg-[var(--bg-surface-elevated)] p-1 border border-[var(--border-light)]">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "register"}
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`flex-1 py-2 text-xs font-bold rounded-lg transition-all cursor-pointer ${
                mode === "register"
                  ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Create Account
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "login"}
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 py-2 text-xs font-bold rounded-lg transition-all cursor-pointer ${
                mode === "login"
                  ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-xs"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              Log In
            </button>
          </div>

          {/* Error Notification */}
          {error && (
            <div
              role="alert"
              className="p-3.5 rounded-xl bg-[var(--accent-rose-bg)] border border-[var(--accent-rose-border)] text-[var(--accent-rose)] text-xs flex items-center gap-2"
            >
              <IconAlertTriangle className="w-4 h-4 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Main Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="auth-full-name" className="block text-xs font-semibold text-[var(--text-primary)] mb-1.5">
                    Full Name
                  </label>
                  <input
                    id="auth-full-name"
                    type="text"
                    autoComplete="name"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Vikram Sharma"
                    className="w-full h-10 px-3.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] text-sm text-[var(--text-primary)] placeholder-[#64748B] focus:outline-none focus:border-[var(--brand-navy)] focus:ring-2 focus:ring-[var(--brand-navy)]/15"
                  />
                </div>

                <div>
                  <label htmlFor="auth-mobile" className="block text-xs font-semibold text-[var(--text-primary)] mb-1.5">
                    Mobile Phone Number
                  </label>
                  <input
                    id="auth-mobile"
                    type="tel"
                    autoComplete="tel"
                    aria-describedby="auth-mobile-hint"
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value)}
                    placeholder="+91 98765 43210"
                    className="w-full h-10 px-3.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] text-sm text-[var(--text-primary)] placeholder-[#64748B] focus:outline-none focus:border-[var(--brand-navy)] focus:ring-2 focus:ring-[var(--brand-navy)]/15"
                  />
                </div>
                <p id="auth-mobile-hint" className="sm:col-span-2 text-[11px] text-[var(--text-muted)] -mt-2">
                  Mobile number is optional and used for OTP verification and portfolio drift alerts.
                </p>
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-xs font-semibold text-[var(--text-primary)] mb-1.5">
                Email Address
              </label>
              <input
                id="auth-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="e.g. vikram@example.com"
                className="w-full h-10 px-3.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] text-sm text-[var(--text-primary)] placeholder-[#64748B] focus:outline-none focus:border-[var(--brand-navy)] focus:ring-2 focus:ring-[var(--brand-navy)]/15"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label htmlFor="auth-password" className="text-xs font-semibold text-[var(--text-primary)]">
                  Password
                </label>
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] font-semibold cursor-pointer"
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
              <input
                id="auth-password"
                type={showPassword ? "text" : "password"}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="w-full h-10 px-3.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)] text-sm text-[var(--text-primary)] placeholder-[#64748B] focus:outline-none focus:border-[var(--brand-navy)] focus:ring-2 focus:ring-[var(--brand-navy)]/15"
              />
            </div>

            {mode === "register" && (
              <div className="flex items-start gap-2.5 pt-1">
                <input
                  type="checkbox"
                  id="terms"
                  checked={agreedToTerms}
                  onChange={(e) => setAgreedToTerms(e.target.checked)}
                  className="mt-0.5 rounded border-[var(--border-strong)] text-[var(--brand-navy)] focus:ring-[var(--brand-navy)] cursor-pointer"
                />
                <label htmlFor="terms" className="text-xs text-[var(--text-secondary)] leading-relaxed cursor-pointer">
                  I understand that {BRAND.name} provides simulated, non-custodial portfolio recommendations under SEBI (Investment Advisers) Regulations, 2013 standards.
                </label>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full h-11 rounded-xl bg-[var(--brand-navy)] hover:bg-[var(--brand-navy-hover)] text-white text-sm font-bold transition-all shadow-sm btn-fiduciary cursor-pointer disabled:opacity-50"
            >
              {loading
                ? "Processing..."
                : mode === "register"
                ? "Create Profile & Continue →"
                : "Log In to Lucid →"}
            </button>
          </form>

          <div className="flex items-center justify-center gap-1.5 text-[11px] text-[var(--text-muted)] pt-1">
            <IconShield className="w-3.5 h-3.5 text-[var(--brand-primary)]" />
            <span>Encrypted JWT Sessions &amp; Fiduciary Protection</span>
          </div>
        </div>
      </div>
    </div>
  );
}
