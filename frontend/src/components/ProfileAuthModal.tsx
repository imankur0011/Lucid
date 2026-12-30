"use client";

/**
 * Tabbed investor account modal covering profile details, preferences, security/verification,
 * connected portfolios (with batch delete), DPDP data export, and account deletion.
 */
import React, { useState, useEffect, useCallback, useRef } from "react";
import {
  UserProfile,
  AppUser,
  FinancialGoal,
  RiskAssessment,
  PortfolioVersion,
  PortfolioSummary,
  fetchCurrentUser,
  fetchProfile,
  fetchGoals,
  fetchLatestAssessment,
  fetchPortfolios,
  updateProfile,
  requestVerification,
  verifyCode,
  changePassword,
  logoutUser,
  exportUserData,
  deleteAccount,
} from "../lib/api";
import {
  IconLock,
  IconUser,
  IconX,
  IconCheck,
  IconShield,
  IconLightbulb,
  IconLayers,
  IconAlertTriangle,
  IconMail,
  IconPhone,
  IconEdit,
  IconArrowRight,
  IconTrash,
  IconDownloadCloud,
  IconAlertCircle,
} from "./icons";
import { DeletePortfolioModal } from "./DeletePortfolioModal";

interface ProfileAuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  profile: UserProfile | null;
  goals: FinancialGoal[];
  jwtToken: string | null;
  onTokenUpdated: (token: string | null) => void;
  assessment?: RiskAssessment | null;
  onStartOnboarding?: () => void;
  onLogout?: () => void;
  activePortfolio?: PortfolioVersion | null;
  allPortfolios?: PortfolioSummary[];
  onPortfolioDeleted?: () => void;
  onSelectPortfolio?: (version: PortfolioVersion) => void;
}

type AccountTab = "profile" | "preferences" | "security" | "connected" | "account";

/** Displays investor profile, security settings, portfolio management, export, and account deletion tabs. */
export function ProfileAuthModal({
  isOpen,
  onClose,
  profile,
  goals,
  jwtToken,
  onTokenUpdated,
  assessment,
  onStartOnboarding,
  onLogout,
  activePortfolio,
  allPortfolios,
  onPortfolioDeleted,
  onSelectPortfolio,
}: ProfileAuthModalProps) {
  const [activeTab, setActiveTab] = useState<AccountTab>("profile");
  const scrollBodyRef = useRef<HTMLDivElement>(null);
  const [horizonRefMs, setHorizonRefMs] = useState<number | null>(null);

  // User account state from /auth/me, /profile, /goals, and /risk-assessments/latest
  const [currentUser, setCurrentUser] = useState<AppUser | null>(null);
  const [fetchedUserProfile, setFetchedUserProfile] = useState<UserProfile | null>(null);
  const [fetchedGoals, setFetchedGoals] = useState<FinancialGoal[] | null>(null);
  const [fetchedAssessment, setFetchedAssessment] = useState<RiskAssessment | null>(null);
  const userProfile = fetchedUserProfile ?? profile;
  const effectiveGoals = fetchedGoals ?? goals;
  const effectiveAssessment = fetchedAssessment ?? assessment ?? null;

  // Edit Profile mode state
  const [isEditing, setIsEditing] = useState(false);
  const [displayNameInput, setDisplayNameInput] = useState("");
  const [mobileInput, setMobileInput] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Edit Preferences mode state
  const [isEditingPreferences, setIsEditingPreferences] = useState(false);
  const [prefExpInput, setPrefExpInput] = useState<string>(
    (profile?.investment_experience || "beginner").toLowerCase()
  );
  const [prefKnowledgeInput, setPrefKnowledgeInput] = useState<string>(
    (profile?.investment_knowledge_level || "basic").toLowerCase()
  );
  const [savingPreferences, setSavingPreferences] = useState(false);
  const [preferencesMessage, setPreferencesMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Verification state (Email / Mobile OTP)
  const [verifyType, setVerifyType] = useState<"email_verification" | "mobile_verification">("email_verification");
  const [verifyRecipient, setVerifyRecipient] = useState("");
  const [verifyCodeInput, setVerifyCodeInput] = useState("");
  const [verifyRequested, setVerifyRequested] = useState(false);
  const [verifyDemoCode, setVerifyDemoCode] = useState<string | null>(null);
  const [verifyStatusMessage, setVerifyStatusMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);

  // Change Password state
  const [currentPasswordInput, setCurrentPasswordInput] = useState("");
  const [newPasswordInput, setNewPasswordInput] = useState("");
  const [confirmPasswordInput, setConfirmPasswordInput] = useState("");
  const [isChangingPassword, setIsChangingPassword] = useState(false);
  const [passwordStatusMessage, setPasswordStatusMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Account & Data Management state
  const [accountDeletePassword, setAccountDeletePassword] = useState("");
  const [accountDeletePhrase, setAccountDeletePhrase] = useState("");
  const [isDeletingAccount, setIsDeletingAccount] = useState(false);
  const [accountDeleteError, setAccountDeleteError] = useState<string | null>(null);
  const [accountDeleteSuccess, setAccountDeleteSuccess] = useState(false);
  const [isExportingData, setIsExportingData] = useState(false);
  const [exportSuccessMessage, setExportSuccessMessage] = useState<string | null>(null);
  const [exportErrorMessage, setExportErrorMessage] = useState<string | null>(null);

  // Portfolio Management & Deletion state
  const [fetchedPortfolios, setFetchedPortfolios] = useState<PortfolioSummary[] | null>(null);
  const portfoliosList = fetchedPortfolios ?? (allPortfolios || []);
  const [selectedPortfolioIds, setSelectedPortfolioIds] = useState<string[]>([]);
  const [deleteTargets, setDeleteTargets] = useState<PortfolioSummary[]>([]);
  const [isDeleteAllMode, setIsDeleteAllMode] = useState<boolean>(false);
  const [isDeletePortfolioModalOpen, setIsDeletePortfolioModalOpen] = useState(false);
  const [portfolioNotice, setPortfolioNotice] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Load fresh portfolios when tab switches to account or modal opens
  const refreshPortfolios = useCallback(async () => {
    try {
      const data = await fetchPortfolios();
      setFetchedPortfolios(data);
      const validIds = new Set(data.map((p) => p.portfolio_id));
      setSelectedPortfolioIds((prev) => prev.filter((id) => validIds.has(id)));
    } catch {
      // Non-blocking
    }
  }, []);

  useEffect(() => {
    if (!isOpen || activeTab !== "account") return;
    let active = true;
    fetchPortfolios()
      .then((data) => {
        if (active) {
          setFetchedPortfolios(data);
          const validIds = new Set(data.map((p) => p.portfolio_id));
          setSelectedPortfolioIds((prev) => prev.filter((id) => validIds.has(id)));
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [isOpen, activeTab]);

  // Reset modal content scroll position cleanly when switching tabs or reopening
  useEffect(() => {
    if (isOpen && scrollBodyRef.current) {
      scrollBodyRef.current.scrollTop = 0;
    }
  }, [isOpen, activeTab]);

  // Portfolio Selection Handlers
  const handleToggleSelectPortfolio = (id: string) => {
    setSelectedPortfolioIds((prev) =>
      prev.includes(id) ? prev.filter((pId) => pId !== id) : [...prev, id]
    );
  };

  /** Selects all portfolios for bulk deletion, or clears selection when all are already selected. */
  const handleToggleSelectAll = () => {
    if (selectedPortfolioIds.length === portfoliosList.length) {
      setSelectedPortfolioIds([]);
    } else {
      setSelectedPortfolioIds(portfoliosList.map((p) => p.portfolio_id));
    }
  };

  /** Opens the deletion confirmation modal scoped to a single portfolio summary row. */
  const handleRequestDeleteSingle = (p: PortfolioSummary) => {
    setDeleteTargets([p]);
    setIsDeleteAllMode(false);
    setIsDeletePortfolioModalOpen(true);
  };

  /** Opens the deletion confirmation modal for all currently checked portfolio IDs. */
  const handleRequestDeleteSelected = () => {
    const targets = portfoliosList.filter((p) => selectedPortfolioIds.includes(p.portfolio_id));
    if (targets.length === 0) return;
    setDeleteTargets(targets);
    setIsDeleteAllMode(false);
    setIsDeletePortfolioModalOpen(true);
  };

  /** Opens the deletion confirmation modal in delete-all mode targeting every user portfolio. */
  const handleRequestDeleteAll = () => {
    if (portfoliosList.length === 0) return;
    setDeleteTargets(portfoliosList);
    setIsDeleteAllMode(true);
    setIsDeletePortfolioModalOpen(true);
  };

  /** Clears selection state, shows a success notice, refreshes portfolio listings, and notifies parent. */
  const handlePortfoliosDeleted = async () => {
    const count = isDeleteAllMode ? portfoliosList.length : deleteTargets.length;
    setSelectedPortfolioIds([]);
    setDeleteTargets([]);
    setIsDeleteAllMode(false);
    setPortfolioNotice({
      type: "success",
      text: `Successfully deleted ${count} portfolio${count > 1 ? "s" : ""}.`,
    });
    await refreshPortfolios();
    if (onPortfolioDeleted) onPortfolioDeleted();
  };

  useEffect(() => {
    if (!isOpen) return;
    let active = true;
    Promise.all([
      fetchCurrentUser().catch(() => null),
      fetchProfile().catch(() => null),
      fetchGoals().catch(() => null),
      fetchLatestAssessment().catch(() => null),
    ])
      .then(([u, p, gList, latestAss]) => {
        if (!active) return;
        setHorizonRefMs(Date.now());
        setIsEditing(false);
        setIsEditingPreferences(false);
        setProfileMessage(null);
        setPreferencesMessage(null);
        setPasswordStatusMessage(null);
        setVerifyStatusMessage(null);
        if (gList) setFetchedGoals(gList);
        if (latestAss) setFetchedAssessment(latestAss);
        if (u) {
          setCurrentUser(u);
          setDisplayNameInput(u.profile?.display_name || p?.display_name || profile?.display_name || "Investor");
          setMobileInput(u.mobile_number || u.profile?.mobile_number || p?.mobile_number || profile?.mobile_number || "");
          setVerifyRecipient(u.email || "");
        }
        const resolvedProf = p ?? u?.profile ?? profile;
        if (resolvedProf) {
          setFetchedUserProfile(resolvedProf);
          setPrefExpInput((resolvedProf.investment_experience || "beginner").toLowerCase());
          setPrefKnowledgeInput((resolvedProf.investment_knowledge_level || "basic").toLowerCase());
        } else {
          setDisplayNameInput(profile?.display_name || "Investor");
          setMobileInput(profile?.mobile_number || "");
        }
      })
      .catch(() => {
        if (!active) return;
        setDisplayNameInput(profile?.display_name || "Investor");
        setMobileInput(profile?.mobile_number || "");
        if (profile) {
          setFetchedUserProfile(profile);
          setPrefExpInput((profile.investment_experience || "beginner").toLowerCase());
          setPrefKnowledgeInput((profile.investment_knowledge_level || "basic").toLowerCase());
        }
      });

    return () => {
      active = false;
    };
  }, [isOpen, profile]);

  if (!isOpen) return null;

  // Handle Edit Profile Save
  const handleSaveProfile = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setSavingProfile(true);
    setProfileMessage(null);
    try {
      const updated = await updateProfile({
        display_name: displayNameInput.trim() || undefined,
        mobile_number: mobileInput.trim() || undefined,
      });
      setFetchedUserProfile(updated);
      setIsEditing(false);
      setProfileMessage({ type: "success", text: "Your profile information has been updated." });
      if (currentUser) {
        setCurrentUser({
          ...currentUser,
          mobile_number: mobileInput.trim() || currentUser.mobile_number,
          profile: updated,
        });
      }
      onTokenUpdated(jwtToken);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to save profile changes";
      setProfileMessage({ type: "error", text: msg });
    } finally {
      setSavingProfile(false);
    }
  };

  // Handle Edit Investment Preferences Save
  const handleSavePreferences = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setSavingPreferences(true);
    setPreferencesMessage(null);
    try {
      const updated = await updateProfile({
        investment_experience: prefExpInput as "beginner" | "intermediate" | "experienced",
        investment_knowledge_level: prefKnowledgeInput as "basic" | "intermediate" | "advanced",
      });
      setFetchedUserProfile(updated);
      setIsEditingPreferences(false);
      setPreferencesMessage({
        type: "success",
        text: "Investment preferences updated successfully.",
      });
      if (currentUser) {
        setCurrentUser({
          ...currentUser,
          profile: updated,
        });
      }
      onTokenUpdated(jwtToken);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to update investment preferences";
      setPreferencesMessage({ type: "error", text: msg });
    } finally {
      setSavingPreferences(false);
    }
  };

  // Handle Verification OTP Request
  const handleRequestVerification = async () => {
    setIsVerifying(true);
    setVerifyStatusMessage(null);
    const targetRecipient = verifyRecipient.trim() || (verifyType === "email_verification" ? (currentUser?.email || "") : (currentUser?.mobile_number || mobileInput || ""));
    if (!targetRecipient) {
      setVerifyStatusMessage({
        type: "error",
        text: verifyType === "email_verification"
          ? "Please provide a registered email address to send the verification code."
          : "Please provide a mobile phone number to send the SMS verification code.",
      });
      setIsVerifying(false);
      return;
    }

    try {
      const res = await requestVerification(targetRecipient, verifyType);
      setVerifyRequested(true);
      setVerifyDemoCode(res.demo_code || null);
      if (res.demo_code) setVerifyCodeInput(res.demo_code);
      setVerifyStatusMessage({ type: "success", text: res.message || `Verification code sent to ${targetRecipient}` });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to send verification code";
      setVerifyStatusMessage({ type: "error", text: msg });
    } finally {
      setIsVerifying(false);
    }
  };

  // Handle Verification OTP Submission
  const handleVerifyCode = async () => {
    setIsVerifying(true);
    setVerifyStatusMessage(null);
    const targetRecipient = verifyRecipient.trim() || (verifyType === "email_verification" ? (currentUser?.email || "") : (currentUser?.mobile_number || mobileInput || ""));
    try {
      const res = await verifyCode(targetRecipient, verifyCodeInput.trim(), verifyType);
      setVerifyStatusMessage({
        type: "success",
        text: res.message || `${verifyType === "email_verification" ? "Email" : "Mobile number"} verified successfully!`,
      });
      setVerifyRequested(false);
      setVerifyDemoCode(null);
      setVerifyCodeInput("");
      const [u, p] = await Promise.all([
        fetchCurrentUser().catch(() => null),
        fetchProfile().catch(() => null),
      ]);
      if (u) setCurrentUser(u);
      const resolvedProf = p ?? u?.profile ?? profile;
      if (resolvedProf) setFetchedUserProfile(resolvedProf);
      onTokenUpdated(jwtToken);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Invalid or expired verification code";
      setVerifyStatusMessage({ type: "error", text: msg });
    } finally {
      setIsVerifying(false);
    }
  };

  // Handle Change Password Submission
  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordStatusMessage(null);

    if (newPasswordInput.length < 6) {
      setPasswordStatusMessage({ type: "error", text: "New password must be at least 6 characters long." });
      return;
    }
    if (newPasswordInput !== confirmPasswordInput) {
      setPasswordStatusMessage({ type: "error", text: "New password and confirmation do not match." });
      return;
    }

    setIsChangingPassword(true);
    try {
      const res = await changePassword(newPasswordInput, currentPasswordInput || undefined);
      setPasswordStatusMessage({ type: "success", text: res.message || "Password updated successfully." });
      setCurrentPasswordInput("");
      setNewPasswordInput("");
      setConfirmPasswordInput("");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to update password. Please verify current password.";
      setPasswordStatusMessage({ type: "error", text: msg });
    } finally {
      setIsChangingPassword(false);
    }
  };

  // Handle Sign Out
  const handleSignOut = async () => {
    try {
      await logoutUser();
    } catch {
      // Ignore network errors on logout
    }
    onTokenUpdated(null);
    if (onLogout) onLogout();
    onClose();
  };

  // Handle Export Data
  const handleExportData = async () => {
    setIsExportingData(true);
    setExportErrorMessage(null);
    setExportSuccessMessage(null);
    try {
      const data = await exportUserData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `lucid_data_export_${currentUser?.user_id || "investor"}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      setExportSuccessMessage("Your complete Lucid investor data archive has been downloaded.");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to export data";
      setExportErrorMessage(msg);
    } finally {
      setIsExportingData(false);
    }
  };

  // Handle Permanent Account Deletion
  const handlePermanentAccountDeletion = async () => {
    if (accountDeletePhrase.trim().toUpperCase() !== "DELETE MY ACCOUNT") {
      setAccountDeleteError("Please type 'DELETE MY ACCOUNT' exactly to confirm.");
      return;
    }
    setIsDeletingAccount(true);
    setAccountDeleteError(null);
    try {
      await deleteAccount({
        password: accountDeletePassword || undefined,
        confirmationPhrase: accountDeletePhrase.trim(),
      });
      setAccountDeleteSuccess(true);
      setTimeout(() => {
        onTokenUpdated(null);
        if (onLogout) onLogout();
        onClose();
      }, 1500);
    } catch (err: unknown) {
      setIsDeletingAccount(false);
      const msg = err instanceof Error ? err.message : "Failed to delete account";
      setAccountDeleteError(msg);
    }
  };

  // Helper date parser avoiding UTC midnight shift on YYYY-MM-DD strings across timezones.
  const parseIsoDateSafe = (raw: string): Date => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw.trim());
    if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return new Date(raw);
  };

  // Helper date formatter
  const memberCreatedAt = currentUser?.created_at || userProfile?.created_at;
  const formattedMemberSince = memberCreatedAt
    ? parseIsoDateSafe(memberCreatedAt).toLocaleDateString("en-IN", {
        year: "numeric",
        month: "long",
        day: "numeric",
      })
    : null;

  const emailDisplay = currentUser?.email || "";
  const mobileDisplay = currentUser?.mobile_number || userProfile?.mobile_number || mobileInput || "";
  const nameDisplay = userProfile?.display_name || currentUser?.profile?.display_name || profile?.display_name || "Investor";
  const primaryGoal =
    effectiveGoals.find((g) => g.goal_status === "active") ||
    (effectiveGoals.length > 0 ? effectiveGoals[0] : null);

  // Genuine profile completeness calculation (5 core suitability & identity items)
  const completedChecks = [
    Boolean(emailDisplay),
    Boolean(nameDisplay && nameDisplay !== "Investor"),
    Boolean(mobileDisplay),
    Boolean(userProfile?.investment_experience && userProfile?.investment_knowledge_level),
    Boolean(effectiveAssessment?.risk_category || activePortfolio?.risk_category),
  ].filter(Boolean).length;
  const profileCompletionPct = Math.round((completedChecks / 5) * 100);

  // Compute accurate horizon label from goal target_date or active portfolio horizon months
  const formatHorizonLabel = (): string => {
    if (primaryGoal?.target_date) {
      const targetDateObj = parseIsoDateSafe(primaryGoal.target_date);
      const targetMs = targetDateObj.getTime();
      const baseMs = horizonRefMs ?? (primaryGoal.created_at ? parseIsoDateSafe(primaryGoal.created_at).getTime() : null);
      if (!Number.isNaN(targetMs)) {
        if (baseMs && !Number.isNaN(baseMs)) {
          const diffMonths = Math.max(1, Math.round((targetMs - baseMs) / (1000 * 60 * 60 * 24 * 30.4375)));
          if (diffMonths >= 12) {
            const yrs = diffMonths / 12;
            return `${Number.isInteger(yrs) ? yrs : yrs.toFixed(1)} Years (${targetDateObj.getFullYear()})`;
          }
          return `${diffMonths} Months`;
        }
        return `Target ${targetDateObj.getFullYear()}`;
      }
    }
    const portMonths = activePortfolio?.investment_horizon_months;
    if (portMonths && portMonths > 0) {
      if (portMonths >= 12) {
        const yrs = portMonths / 12;
        return `${Number.isInteger(yrs) ? yrs : yrs.toFixed(1)} Years`;
      }
      return `${portMonths} Months`;
    }
    return "Flexible Horizon";
  };

  // Portfolio summary aggregate capital calculation
  const totalPortfoliosCapital = portfoliosList.reduce(
    (sum, item) => sum + Number(item.latest_version?.investment_amount || 0),
    0
  );
  const selectedPortfoliosCapital = portfoliosList
    .filter((item) => selectedPortfolioIds.includes(item.portfolio_id))
    .reduce((sum, item) => sum + Number(item.latest_version?.investment_amount || 0), 0);

  const EXPERIENCE_CONFIG: Record<string, { label: string; desc: string }> = {
    beginner: {
      label: "Beginner",
      desc: "New to direct equities; prioritizing established large-caps and capital protection.",
    },
    intermediate: {
      label: "Intermediate",
      desc: "Familiar with mutual funds and equities; seeking disciplined factor growth.",
    },
    experienced: {
      label: "Experienced",
      desc: "Active equity participant with verified market cycle familiarity.",
    },
  };

  const KNOWLEDGE_CONFIG: Record<string, { label: string; desc: string }> = {
    basic: {
      label: "Basic / Beginner",
      desc: "Primary background in bank deposits, fixed income, or mutual fund SIPs.",
    },
    intermediate: {
      label: "Intermediate",
      desc: "Understands balance sheets, index benchmarks, and diversification principles.",
    },
    advanced: {
      label: "Advanced",
      desc: "Understands standard deviation, drawdowns, and fundamental financial statements.",
    },
  };

  const RISK_CONFIG: Record<string, { label: string; vol: string; desc: string }> = {
    very_conservative: {
      label: "Very Conservative",
      vol: "8.0% Target Volatility",
      desc: "Prioritizes capital protection with minimal price volatility and resilient dividend leaders.",
    },
    conservative: {
      label: "Conservative",
      vol: "10.0% Target Volatility",
      desc: "Lower-volatility equity allocation focused on established large-cap bluechips.",
    },
    moderate: {
      label: "Moderate",
      vol: "12.5% Target Volatility",
      desc: "Balanced portfolio balancing capital growth with defensive sector allocation.",
    },
    growth: {
      label: "Growth",
      vol: "15.0% Target Volatility",
      desc: "Optimized for capital compounding with high Sharpe ratio quality leaders.",
    },
    aggressive: {
      label: "Aggressive",
      vol: "18.0% Target Volatility",
      desc: "High-conviction growth equities engineered for maximum long-term capital appreciation.",
    },
  };

  const activeExp = (
    userProfile?.investment_experience ||
    currentUser?.profile?.investment_experience ||
    profile?.investment_experience ||
    "beginner"
  ).toLowerCase();

  const activeKnowledge = (
    userProfile?.investment_knowledge_level ||
    currentUser?.profile?.investment_knowledge_level ||
    profile?.investment_knowledge_level ||
    "basic"
  ).toLowerCase();

  const resolvedRiskKey = (
    effectiveAssessment?.risk_category ||
    activePortfolio?.risk_category ||
    ""
  ).toLowerCase();
  const currentRiskConfig = resolvedRiskKey ? RISK_CONFIG[resolvedRiskKey] || null : null;

  return (
    <div className="fixed inset-0 z-50 bg-[#142A3B]/60 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4 overscroll-contain animate-fadeIn">
      <div
        className="bg-white border border-[#E3E0D6] rounded-3xl max-w-2xl w-full max-h-[90vh] flex flex-col shadow-2xl relative overflow-hidden transition-all"
        role="dialog"
        aria-modal="true"
        aria-labelledby="profile-modal-title"
      >
        {/* Sticky Header */}
        <div className="flex justify-between items-start px-6 pt-6 pb-4 sm:px-8 sm:pt-7 border-b border-[#E3E0D6] shrink-0">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-bold text-[#166534] uppercase tracking-wider">
                Lucid Investor Account
              </span>
              <span className="text-[#526277]">&bull;</span>
              <span className="text-xs text-[#526277]">
                Account Settings &amp; Preferences
              </span>
            </div>
            <h2 id="profile-modal-title" className="text-xl sm:text-2xl font-bold text-[#142A3B] flex items-center gap-2.5">
              <IconUser className="w-5 h-5 text-[#285C4D]" />
              <span>Investor Profile &amp; Account</span>
            </h2>
          </div>
          <button
            onClick={onClose}
            type="button"
            aria-label="Close Account Modal"
            className="p-2 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] hover:border-[#D6D3C8] text-[#526277] hover:text-[#142A3B] transition-colors cursor-pointer"
          >
            <IconX className="w-5 h-5" />
          </button>
        </div>

        {/* Sticky Account Tab Navigation */}
        <div className="flex border-b border-[#E3E0D6] px-6 sm:px-8 pt-3 gap-2 text-xs sm:text-sm font-semibold overflow-x-auto shrink-0">
          <button
            onClick={() => setActiveTab("profile")}
            type="button"
            className={`pb-2.5 px-3 border-b-2 transition-colors cursor-pointer whitespace-nowrap flex items-center gap-1.5 ${
              activeTab === "profile"
                ? "border-[#142A3B] text-[#142A3B] font-bold"
                : "border-transparent text-[#526277] hover:text-[#142A3B]"
            }`}
          >
            <IconUser className="w-4 h-4 text-[#285C4D]" />
            <span>Account Details</span>
          </button>
          <button
            onClick={() => setActiveTab("preferences")}
            type="button"
            className={`pb-2.5 px-3 border-b-2 transition-colors cursor-pointer whitespace-nowrap flex items-center gap-1.5 ${
              activeTab === "preferences"
                ? "border-[#142A3B] text-[#142A3B] font-bold"
                : "border-transparent text-[#526277] hover:text-[#142A3B]"
            }`}
          >
            <IconLightbulb className="w-4 h-4 text-[#D97706]" />
            <span>Investment Preferences</span>
          </button>
          <button
            onClick={() => setActiveTab("security")}
            type="button"
            className={`pb-2.5 px-3 border-b-2 transition-colors cursor-pointer whitespace-nowrap flex items-center gap-1.5 ${
              activeTab === "security"
                ? "border-[#142A3B] text-[#142A3B] font-bold"
                : "border-transparent text-[#526277] hover:text-[#142A3B]"
            }`}
          >
            <IconShield className="w-4 h-4 text-[#166534]" />
            <span>Security &amp; Password</span>
          </button>
          <button
            onClick={() => setActiveTab("connected")}
            type="button"
            className={`pb-2.5 px-3 border-b-2 transition-colors cursor-pointer whitespace-nowrap flex items-center gap-1.5 ${
              activeTab === "connected"
                ? "border-[#142A3B] text-[#142A3B] font-bold"
                : "border-transparent text-[#526277] hover:text-[#142A3B]"
            }`}
          >
            <IconLayers className="w-4 h-4 text-[#3B82F6]" />
            <span>Connected Demat</span>
          </button>
          <button
            onClick={() => setActiveTab("account")}
            type="button"
            className={`pb-2.5 px-3 border-b-2 transition-colors cursor-pointer whitespace-nowrap flex items-center gap-1.5 ${
              activeTab === "account"
                ? "border-red-600 text-red-600 font-bold"
                : "border-transparent text-[#526277] hover:text-[#142A3B]"
            }`}
          >
            <IconTrash className="w-4 h-4 text-red-500" />
            <span>Account &amp; Data</span>
          </button>
        </div>

        {/* Scrollable Tab Content */}
        <div
          ref={scrollBodyRef}
          data-testid="profile-modal-scroll-body"
          className="flex-1 min-h-0 overflow-y-auto overscroll-contain px-6 sm:px-8 py-5"
        >
          {/* TAB 1: ACCOUNT DETAILS */}
          {activeTab === "profile" && (
            <div className="space-y-5 animate-fadeIn">
              {profileMessage && (
                <div
                  className={`p-3.5 rounded-xl text-xs flex items-center gap-2 ${
                    profileMessage.type === "success"
                      ? "bg-[#F0FDF4] border border-[#BBF7D0] text-[#166534]"
                      : "bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B]"
                  }`}
                >
                  {profileMessage.type === "success" ? (
                    <IconCheck className="w-4 h-4 text-[#166534]" />
                  ) : (
                    <IconAlertTriangle className="w-4 h-4 text-[#991B1B]" />
                  )}
                  <span>{profileMessage.text}</span>
                </div>
              )}

              {/* Profile Card Header */}
              <div className="p-4 sm:p-5 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                <div className="flex items-center gap-3.5">
                  <div className="w-12 h-12 rounded-full bg-[#142A3B] text-white flex items-center justify-center font-bold text-base shadow-sm">
                    {nameDisplay.charAt(0).toUpperCase()}
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-bold text-[#142A3B] text-base sm:text-lg">
                        {nameDisplay}
                      </h3>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#DCFCE7] text-[#166534] border border-[#BBF7D0]">
                        Active Investor
                      </span>
                    </div>
                    <p className="text-xs text-[#526277] mt-0.5">
                      {formattedMemberSince ? `Member since ${formattedMemberSince}` : "Active Investor Account"}
                    </p>
                  </div>
                </div>

                {!isEditing && (
                  <button
                    onClick={() => setIsEditing(true)}
                    type="button"
                    className="px-3.5 py-1.5 rounded-xl bg-white border border-[#E3E0D6] hover:border-[#142A3B] text-xs font-semibold text-[#142A3B] flex items-center gap-1.5 transition-all cursor-pointer shadow-xs"
                  >
                    <IconEdit className="w-3.5 h-3.5 text-[#285C4D]" />
                    <span>Edit Profile</span>
                  </button>
                )}
              </div>

              {/* Profile Details (Read-only vs Edit Form) */}
              {!isEditing ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider flex items-center gap-1">
                      <IconMail className="w-3 h-3 text-[#526277]" />
                      Registered Email
                    </span>
                    <p className="text-sm font-semibold text-[#142A3B] break-all">{emailDisplay || "Not Provided"}</p>
                    <div className="pt-1">
                      {currentUser?.email_verified ? (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#166534] bg-[#DCFCE7] px-2.5 py-0.5 rounded-full border border-[#BBF7D0]">
                          <IconCheck className="w-3 h-3" />
                          Verified Email
                        </span>
                      ) : (
                        <div className="flex items-center gap-2">
                          <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#B45309] bg-[#FEF3C7] px-2.5 py-0.5 rounded-full border border-[#FDE68A]">
                            <IconAlertTriangle className="w-3 h-3 text-[#B45309]" />
                            Unverified Email
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              setActiveTab("security");
                              setVerifyType("email_verification");
                              setVerifyRecipient(emailDisplay);
                              setVerifyRequested(false);
                              setVerifyStatusMessage(null);
                            }}
                            className="text-[11px] font-semibold text-[#285C4D] hover:underline cursor-pointer"
                          >
                            Verify via OTP →
                          </button>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider flex items-center gap-1">
                      <IconPhone className="w-3 h-3 text-[#526277]" />
                      Mobile Number
                    </span>
                    <p className={`text-sm font-semibold ${mobileDisplay ? "text-[#142A3B]" : "text-[#526277] italic"}`}>
                      {mobileDisplay || "Not Provided"}
                    </p>
                    <div className="pt-1">
                      {mobileDisplay ? (
                        currentUser?.mobile_verified ? (
                          <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#166534] bg-[#DCFCE7] px-2.5 py-0.5 rounded-full border border-[#BBF7D0]">
                            <IconCheck className="w-3 h-3" />
                            Verified Mobile
                          </span>
                        ) : (
                          <div className="flex items-center gap-2">
                            <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#B45309] bg-[#FEF3C7] px-2.5 py-0.5 rounded-full border border-[#FDE68A]">
                              <IconAlertTriangle className="w-3 h-3 text-[#B45309]" />
                              Unverified Mobile
                            </span>
                            <button
                              type="button"
                              onClick={() => {
                                setActiveTab("security");
                                setVerifyType("mobile_verification");
                                setVerifyRecipient(mobileDisplay);
                                setVerifyRequested(false);
                                setVerifyStatusMessage(null);
                              }}
                              className="text-[11px] font-semibold text-[#285C4D] hover:underline cursor-pointer"
                            >
                              Verify via OTP →
                            </button>
                          </div>
                        )
                      ) : (
                        <div className="flex items-center gap-2">
                          <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#64748B] bg-[#F1F5F9] px-2.5 py-0.5 rounded-full border border-[#E2E8F0]">
                            Not Provided
                          </span>
                          <button
                            type="button"
                            onClick={() => setIsEditing(true)}
                            className="text-[11px] font-semibold text-[#285C4D] hover:underline cursor-pointer"
                          >
                            + Add Mobile
                          </button>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider">
                      Base Currency &amp; Country
                    </span>
                    <p className="text-sm font-semibold text-[#142A3B]">
                      INR (₹) &bull; India (IN)
                    </p>
                    <p className="text-[11px] text-[#526277]">NSE &amp; BSE Equity Denomination</p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider">
                      Profile Status
                    </span>
                    <p className={`text-sm font-semibold flex items-center gap-1 ${profileCompletionPct === 100 ? "text-[#166534]" : "text-[#142A3B]"}`}>
                      <IconCheck className={`w-4 h-4 ${profileCompletionPct === 100 ? "text-[#166534]" : "text-[#285C4D]"}`} />
                      {profileCompletionPct}% Completed ({completedChecks}/5)
                    </p>
                    <p className="text-[11px] text-[#526277]">
                      {effectiveAssessment?.risk_category ? "SEBI Suitability Profile Active" : "Suitability Calibration Pending"}
                    </p>
                  </div>
                </div>
              ) : (
                <form onSubmit={handleSaveProfile} className="space-y-4 p-4 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6]">
                  <div className="text-xs font-bold text-[#142A3B] uppercase tracking-wider pb-1 border-b border-[#E3E0D6]">
                    Update Profile Details
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-[#4A5568] mb-1">
                      Display Name
                    </label>
                    <input
                      type="text"
                      value={displayNameInput}
                      onChange={(e) => setDisplayNameInput(e.target.value)}
                      placeholder="Your Full Name"
                      required
                      className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-[#E3E0D6] text-sm font-medium text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-[#4A5568] mb-1">
                      Mobile Number
                    </label>
                    <input
                      type="tel"
                      value={mobileInput}
                      onChange={(e) => setMobileInput(e.target.value)}
                      placeholder="+91 98765 43210"
                      className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-[#E3E0D6] text-sm font-medium text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                    />
                    <span className="text-[11px] text-[#526277] mt-1 block">
                      Used for critical portfolio security notifications and two-factor alerts.
                    </span>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-[#4A5568] mb-1">
                      Registered Email
                    </label>
                    <input
                      type="email"
                      value={emailDisplay}
                      disabled
                      className="w-full px-3.5 py-2.5 rounded-xl bg-[#EFECE4] border border-[#E3E0D6] text-sm font-medium text-[#526277] cursor-not-allowed"
                    />
                    <span className="text-[11px] text-[#526277] mt-1 block">
                      Primary email address is anchored to your regulatory audit identity.
                    </span>
                  </div>

                  <div className="flex gap-2.5 pt-2">
                    <button
                      type="submit"
                      disabled={savingProfile}
                      className="px-5 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-semibold transition-all cursor-pointer shadow-xs disabled:opacity-50"
                    >
                      {savingProfile ? "Saving..." : "Save Changes"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setIsEditing(false)}
                      disabled={savingProfile}
                      className="px-4 py-2.5 rounded-xl bg-white hover:bg-[#EFECE4] border border-[#E3E0D6] text-xs font-semibold text-[#4A5568] transition-all cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}

          {/* TAB 2: INVESTMENT PREFERENCES */}
          {activeTab === "preferences" && (
            <div className="space-y-5 animate-fadeIn">
              <div className="p-4 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] flex items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-bold text-[#142A3B] uppercase tracking-wider mb-0.5">
                    Fiduciary Suitability Profile
                  </div>
                  <p className="text-xs text-[#526277]">
                    Preferences calibrated to construct your target risk-adjusted portfolio.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setIsEditingPreferences(!isEditingPreferences);
                      setPreferencesMessage(null);
                      if (!isEditingPreferences) {
                        setPrefExpInput(activeExp);
                        setPrefKnowledgeInput(activeKnowledge);
                      }
                    }}
                    className="px-3.5 py-2 rounded-xl bg-white hover:bg-[#EFECE4] border border-[#E3E0D6] text-[#142A3B] text-xs font-semibold transition-all cursor-pointer flex items-center gap-1.5 shadow-xs"
                  >
                    <IconEdit className="w-3.5 h-3.5 text-[#285C4D]" />
                    <span>{isEditingPreferences ? "Cancel" : "Edit Preferences"}</span>
                  </button>
                  {onStartOnboarding && (
                    <button
                      onClick={() => {
                        onClose();
                        onStartOnboarding();
                      }}
                      type="button"
                      className="px-3.5 py-2 rounded-xl bg-[#285C4D] hover:bg-[#1E463A] text-white text-xs font-bold transition-all shadow-xs flex items-center gap-1 cursor-pointer"
                    >
                      <span>Recalibrate</span>
                      <IconArrowRight className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              {preferencesMessage && (
                <div
                  className={`p-3.5 rounded-xl text-xs flex items-center gap-2 ${
                    preferencesMessage.type === "success"
                      ? "bg-[#F0FDF4] border border-[#BBF7D0] text-[#166534]"
                      : "bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B]"
                  }`}
                >
                  {preferencesMessage.type === "success" ? (
                    <IconCheck className="w-4 h-4 text-[#166534]" />
                  ) : (
                    <IconAlertTriangle className="w-4 h-4 text-[#991B1B]" />
                  )}
                  <span>{preferencesMessage.text}</span>
                </div>
              )}

              {isEditingPreferences ? (
                <form
                  onSubmit={handleSavePreferences}
                  className="space-y-4 p-4 sm:p-5 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6]"
                >
                  <div className="text-xs font-bold text-[#142A3B] uppercase tracking-wider pb-1 border-b border-[#E3E0D6]">
                    Adjust Investment Preferences
                  </div>

                  {/* Experience Selector */}
                  <div className="space-y-2">
                    <label className="block text-xs font-semibold text-[#4A5568]">
                      Investment Experience
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      {[
                        { id: "beginner", label: "Beginner", desc: "New to direct equity investing" },
                        { id: "intermediate", label: "Intermediate", desc: "Mutual funds and select equities" },
                        { id: "experienced", label: "Experienced", desc: "Active direct equity participant" },
                      ].map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setPrefExpInput(item.id)}
                          className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                            prefExpInput === item.id
                              ? "border-[#142A3B] bg-white text-[#142A3B] font-bold shadow-xs"
                              : "border-[#E3E0D6] bg-[#FAFAF8] text-[#4A5568] hover:border-[#D6D3C8]"
                          }`}
                        >
                          <div className="text-xs font-bold">{item.label}</div>
                          <div className="text-[11px] text-[#526277] mt-0.5 leading-snug">{item.desc}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Knowledge Selector */}
                  <div className="space-y-2 pt-2">
                    <label className="block text-xs font-semibold text-[#4A5568]">
                      Market Knowledge Level
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      {[
                        { id: "basic", label: "Basic / Beginner", desc: "Bank deposits, FDs & mutual fund SIPs" },
                        { id: "intermediate", label: "Intermediate", desc: "Balance sheets & diversification" },
                        { id: "advanced", label: "Advanced", desc: "Valuation ratios & market drawdowns" },
                      ].map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setPrefKnowledgeInput(item.id)}
                          className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                            prefKnowledgeInput === item.id
                              ? "border-[#142A3B] bg-white text-[#142A3B] font-bold shadow-xs"
                              : "border-[#E3E0D6] bg-[#FAFAF8] text-[#4A5568] hover:border-[#D6D3C8]"
                          }`}
                        >
                          <div className="text-xs font-bold">{item.label}</div>
                          <div className="text-[11px] text-[#526277] mt-0.5 leading-snug">{item.desc}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="flex gap-2.5 pt-3 border-t border-[#E3E0D6]">
                    <button
                      type="submit"
                      disabled={savingPreferences}
                      className="px-5 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-semibold transition-all cursor-pointer shadow-xs disabled:opacity-50"
                    >
                      {savingPreferences ? "Saving..." : "Save Preferences"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setIsEditingPreferences(false)}
                      disabled={savingPreferences}
                      className="px-4 py-2.5 rounded-xl bg-white hover:bg-[#EFECE4] border border-[#E3E0D6] text-xs font-semibold text-[#4A5568] transition-all cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider">
                      Investment Experience
                    </span>
                    <p className="text-sm font-bold text-[#142A3B] capitalize">
                      {EXPERIENCE_CONFIG[activeExp]?.label || "Beginner"}
                    </p>
                    <p className="text-[11px] text-[#526277]">
                      {EXPERIENCE_CONFIG[activeExp]?.desc || EXPERIENCE_CONFIG.beginner.desc}
                    </p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider">
                      Market Knowledge Level
                    </span>
                    <p className="text-sm font-bold text-[#142A3B] capitalize">
                      {KNOWLEDGE_CONFIG[activeKnowledge]?.label || "Basic / Beginner"}
                    </p>
                    <p className="text-[11px] text-[#526277]">
                      {KNOWLEDGE_CONFIG[activeKnowledge]?.desc || KNOWLEDGE_CONFIG.basic.desc}
                    </p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider">
                      Active Risk Calibration
                    </span>
                    <div className="flex items-center gap-2 pt-0.5 flex-wrap">
                      <span className="text-sm font-bold text-[#285C4D] uppercase">
                        {currentRiskConfig ? currentRiskConfig.label : "Not Calibrated"}
                      </span>
                      {currentRiskConfig && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#ECF3F0] text-[#285C4D] font-bold border border-[#C6D8D1]">
                          {activePortfolio?.expected_volatility_pct
                            ? `${Number(activePortfolio.expected_volatility_pct).toFixed(2)}% Portfolio Vol (${currentRiskConfig.vol})`
                            : currentRiskConfig.vol}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-[#526277]">
                      {currentRiskConfig
                        ? currentRiskConfig.desc
                        : "Complete the suitability assessment during onboarding to calibrate your target risk mandate."}
                    </p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                    <span className="text-[11px] font-semibold text-[#526277] uppercase tracking-wider">
                      Primary Financial Goal
                    </span>
                    <p className="text-sm font-bold text-[#142A3B]">
                      {primaryGoal?.goal_name || activePortfolio?.portfolio_name || "No Financial Goal Saved"}
                    </p>
                    <p className="text-[11px] text-[#526277]">
                      {primaryGoal
                        ? `Target Capital: ₹${Number(primaryGoal.target_amount).toLocaleString("en-IN")}${
                            Number(primaryGoal.amount_already_saved || 0) > 0
                              ? ` • Saved: ₹${Number(primaryGoal.amount_already_saved).toLocaleString("en-IN")}`
                              : ""
                          } • Horizon: ${formatHorizonLabel()}`
                        : activePortfolio?.investment_amount
                        ? `Portfolio Budget: ₹${Number(activePortfolio.investment_amount).toLocaleString("en-IN")} • Horizon: ${formatHorizonLabel()}`
                        : "Set a goal or build a portfolio in onboarding to track your target horizon."}
                    </p>
                  </div>
                </div>
              )}

              {/* Fiduciary Guardrails Summary */}
              <div className="p-4 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0] space-y-1.5 text-xs text-[#166534]">
                <div className="font-bold flex items-center gap-1.5">
                  <IconShield className="w-4 h-4 text-[#166534]" />
                  <span>SEBI Regulatory &amp; Fiduciary Guardrails Active</span>
                </div>
                <p className="text-[#14532D]">
                  Every generated portfolio enforces a maximum 25% single-stock cap and 40% sector allocation limit, calculated exclusively with integer whole shares to avoid fractional leakage.
                </p>
              </div>
            </div>
          )}

          {/* TAB 3: SECURITY & PASSWORD */}
          {activeTab === "security" && (
            <div className="space-y-6 animate-fadeIn">
              {/* Verification Section */}
              <div className="p-4 sm:p-5 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-3.5">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-xs font-bold text-[#142A3B] uppercase tracking-wider flex items-center gap-1.5">
                      <IconShield className="w-4 h-4 text-[#166534]" />
                      <span>Contact Verification (OTP)</span>
                    </h3>
                    <p className="text-xs text-[#526277] mt-0.5">
                      Verify your email or mobile number with a one-time security passkey.
                    </p>
                  </div>
                  {verifyType === "email_verification" ? (
                    currentUser?.email_verified ? (
                      <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#DCFCE7] text-[#166534] border border-[#BBF7D0] inline-flex items-center gap-1">
                        <IconCheck className="w-3 h-3 text-[#166534]" />
                        <span>Email Verified</span>
                      </span>
                    ) : (
                      <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#FEF3C7] text-[#B45309] border border-[#FDE68A] inline-flex items-center gap-1">
                        <IconAlertTriangle className="w-3 h-3 text-[#B45309]" />
                        <span>Email Unverified</span>
                      </span>
                    )
                  ) : (
                    currentUser?.mobile_verified ? (
                      <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#DCFCE7] text-[#166534] border border-[#BBF7D0] inline-flex items-center gap-1">
                        <IconCheck className="w-3 h-3 text-[#166534]" />
                        <span>Mobile Verified</span>
                      </span>
                    ) : (
                      <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#FEF3C7] text-[#B45309] border border-[#FDE68A] inline-flex items-center gap-1">
                        <IconAlertTriangle className="w-3 h-3 text-[#B45309]" />
                        <span>Mobile Unverified</span>
                      </span>
                    )
                  )}
                </div>

                <div className="flex gap-4 text-xs font-medium text-[#4A5568]">
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="radio"
                      name="verifyType"
                      checked={verifyType === "email_verification"}
                      onChange={() => {
                        setVerifyType("email_verification");
                        setVerifyRecipient(currentUser?.email || emailDisplay || "");
                        setVerifyRequested(false);
                        setVerifyStatusMessage(null);
                        setVerifyDemoCode(null);
                        setVerifyCodeInput("");
                      }}
                    />
                    <span>Email OTP</span>
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="radio"
                      name="verifyType"
                      checked={verifyType === "mobile_verification"}
                      onChange={() => {
                        setVerifyType("mobile_verification");
                        setVerifyRecipient(currentUser?.mobile_number || mobileInput || "");
                        setVerifyRequested(false);
                        setVerifyStatusMessage(null);
                        setVerifyDemoCode(null);
                        setVerifyCodeInput("");
                      }}
                    />
                    <span>Mobile SMS OTP</span>
                  </label>
                </div>

                <div className="flex gap-2">
                  <input
                    type="text"
                    value={verifyRecipient}
                    onChange={(e) => setVerifyRecipient(e.target.value)}
                    placeholder={
                      verifyType === "email_verification"
                        ? (emailDisplay || "Enter email address")
                        : (mobileDisplay || "Enter mobile phone number e.g. +91 98765 43210")
                    }
                    className="flex-1 px-3.5 py-2.5 rounded-xl bg-white border border-[#E3E0D6] text-xs font-medium text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                  />
                  <button
                    onClick={handleRequestVerification}
                    disabled={isVerifying}
                    type="button"
                    className="px-4 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-semibold transition-all disabled:opacity-50 cursor-pointer shadow-xs whitespace-nowrap"
                  >
                    {isVerifying ? "Sending..." : verifyType === "email_verification" ? "Send Email OTP" : "Send Mobile SMS OTP"}
                  </button>
                </div>

                {verifyDemoCode && (
                  <div className="p-2.5 rounded-xl bg-[#EEF4FA] border border-[#C5D7EA] text-xs text-[#1E40AF]">
                    <strong>Development OTP Preview:</strong> Use code <code className="font-mono bg-white px-1.5 py-0.5 rounded font-bold">{verifyDemoCode}</code>
                  </div>
                )}

                {verifyRequested && (
                  <div className="space-y-2 pt-2 border-t border-[#E3E0D6]">
                    <label className="block text-xs font-medium text-[#4A5568]">
                      Enter 6-Digit Verification Code
                    </label>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        maxLength={6}
                        value={verifyCodeInput}
                        onChange={(e) => setVerifyCodeInput(e.target.value)}
                        placeholder="123456"
                        className="w-36 px-3 py-2 rounded-xl bg-white border border-[#E3E0D6] text-center font-mono font-bold tracking-widest text-sm text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                      />
                      <button
                        onClick={handleVerifyCode}
                        disabled={isVerifying || verifyCodeInput.length < 4}
                        type="button"
                        className="px-5 py-2 rounded-xl bg-[#166534] hover:bg-[#14532D] text-white text-xs font-semibold transition-all disabled:opacity-50 cursor-pointer shadow-xs"
                      >
                        {isVerifying ? "Verifying..." : "Confirm Code"}
                      </button>
                    </div>
                  </div>
                )}

                {verifyStatusMessage && (
                  <div
                    className={`p-3 rounded-xl text-xs flex items-center gap-2 ${
                      verifyStatusMessage.type === "success"
                        ? "bg-[#F0FDF4] border border-[#BBF7D0] text-[#166534]"
                        : "bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B]"
                    }`}
                  >
                    {verifyStatusMessage.type === "success" ? (
                      <IconCheck className="w-4 h-4 text-[#166534]" />
                    ) : (
                      <IconAlertTriangle className="w-4 h-4 text-[#991B1B]" />
                    )}
                    <span>{verifyStatusMessage.text}</span>
                  </div>
                )}
              </div>

              {/* Change Password Section */}
              <form onSubmit={handleChangePassword} className="p-4 sm:p-5 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-3.5">
                <div>
                  <h3 className="text-xs font-bold text-[#142A3B] uppercase tracking-wider flex items-center gap-1.5">
                    <IconLock className="w-4 h-4 text-[#142A3B]" />
                    <span>Change Password</span>
                  </h3>
                  <p className="text-xs text-[#526277] mt-0.5">
                    Keep your account secure by choosing a unique, strong password.
                  </p>
                </div>

                <div className="space-y-3 pt-1">
                  <div>
                    <label className="block text-xs font-medium text-[#4A5568] mb-1">
                      Current Password (Optional for demo accounts)
                    </label>
                    <input
                      type="password"
                      value={currentPasswordInput}
                      onChange={(e) => setCurrentPasswordInput(e.target.value)}
                      placeholder="••••••••"
                      className="w-full px-3.5 py-2 rounded-xl bg-white border border-[#E3E0D6] text-xs text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-xs font-medium text-[#4A5568] mb-1">
                        New Password
                      </label>
                      <input
                        type="password"
                        value={newPasswordInput}
                        onChange={(e) => setNewPasswordInput(e.target.value)}
                        placeholder="Min 6 characters"
                        required
                        className="w-full px-3.5 py-2 rounded-xl bg-white border border-[#E3E0D6] text-xs text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#4A5568] mb-1">
                        Confirm New Password
                      </label>
                      <input
                        type="password"
                        value={confirmPasswordInput}
                        onChange={(e) => setConfirmPasswordInput(e.target.value)}
                        placeholder="Re-enter password"
                        required
                        className="w-full px-3.5 py-2 rounded-xl bg-white border border-[#E3E0D6] text-xs text-[#142A3B] focus:outline-none focus:border-[#142A3B]"
                      />
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={isChangingPassword || !newPasswordInput}
                    className="w-full sm:w-auto px-5 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-xs font-semibold transition-all disabled:opacity-50 cursor-pointer shadow-xs"
                  >
                    {isChangingPassword ? "Updating Password..." : "Update Password"}
                  </button>

                  {passwordStatusMessage && (
                    <div
                      className={`p-3 rounded-xl text-xs flex items-center gap-2 ${
                        passwordStatusMessage.type === "success"
                          ? "bg-[#F0FDF4] border border-[#BBF7D0] text-[#166534]"
                          : "bg-[#FEF2F2] border border-[#FECACA] text-[#991B1B]"
                      }`}
                    >
                      {passwordStatusMessage.type === "success" ? (
                        <IconCheck className="w-4 h-4 text-[#166534]" />
                      ) : (
                        <IconAlertTriangle className="w-4 h-4 text-[#991B1B]" />
                      )}
                      <span>{passwordStatusMessage.text}</span>
                    </div>
                  )}
                </div>
              </form>

              {/* Active Session & Sign Out */}
              <div className="p-4 rounded-xl bg-white border border-[#E3E0D6] flex items-center justify-between">
                <div>
                  <span className="text-xs font-bold text-[#142A3B]">Active Session</span>
                  <p className="text-xs text-[#526277]">
                    Signed in securely via cryptographic session token.
                  </p>
                </div>
                <button
                  onClick={handleSignOut}
                  type="button"
                  className="px-4 py-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] hover:bg-[#FEE2E2] text-xs font-bold text-[#B91C1C] transition-colors cursor-pointer"
                >
                  Sign Out
                </button>
              </div>
            </div>
          )}

          {/* TAB 4: CONNECTED DEMAT / BROKERS */}
          {activeTab === "connected" && (
            <div className="space-y-4 animate-fadeIn">
              <div className="p-4 rounded-2xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-1">
                <div className="text-xs font-bold text-[#142A3B] uppercase tracking-wider">
                  Non-Custodial Architecture
                </div>
                <p className="text-xs text-[#526277]">
                  Lucid does not hold user funds, custody equity shares, or store brokerage trading credentials. All trade allocations are calculated with mathematical rigor and executed directly by you in your broker app.
                </p>
              </div>

              <div className="space-y-2.5">
                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] flex items-center justify-between">
                  <div>
                    <strong className="text-xs text-[#142A3B] block">Zerodha Kite</strong>
                    <span className="text-[11px] text-[#526277]">Manual / Non-Custodial Order Dispatch</span>
                  </div>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                    Self-Directed
                  </span>
                </div>

                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] flex items-center justify-between">
                  <div>
                    <strong className="text-xs text-[#142A3B] block">Groww Demat</strong>
                    <span className="text-[11px] text-[#526277]">Integer Share Basket Import</span>
                  </div>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                    Self-Directed
                  </span>
                </div>

                <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] flex items-center justify-between">
                  <div>
                    <strong className="text-xs text-[#142A3B] block">Upstox &amp; Angel One</strong>
                    <span className="text-[11px] text-[#526277]">NSE / BSE Whole Share Order Compatibility</span>
                  </div>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                    Self-Directed
                  </span>
                </div>
              </div>

              <div className="p-3.5 rounded-xl bg-[#EEF4FA] border border-[#C5D7EA] text-xs text-[#1E40AF]">
                <strong>Fiduciary Safety Note:</strong> When you execute recommendations, always review final market prices and transaction costs. Lucid will never automatically place live financial orders without your manual review and approval.
              </div>
            </div>
          )}

          {/* TAB 5: ACCOUNT & DATA MANAGEMENT */}
          {activeTab === "account" && (
            <div className="space-y-6 animate-fadeIn">
              {/* Introduction */}
              <div className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6]">
                <h4 className="text-sm font-bold text-[#142A3B] mb-1">
                  User Data Management &amp; Privacy Rights
                </h4>
                <p className="text-xs text-[#526277] leading-relaxed">
                  Lucid operates with non-custodial fiduciary transparency. You maintain full ownership and control over your personal data, saved portfolios, self-service JSON export, and permanent cascade deletion under India&apos;s DPDP Act, 2023, SEBI fiduciary standards, and GDPR data portability principles.
                </p>
              </div>

              {/* Section 1: Pre-Deletion Data Portability / Export */}
              <div className="p-5 rounded-xl bg-white border border-[#E3E0D6] space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h4 className="text-sm font-bold text-[#142A3B] flex items-center gap-2">
                      <IconDownloadCloud className="w-4 h-4 text-[#285C4D]" />
                      <span>Download Your Saved Data (JSON)</span>
                    </h4>
                    <p className="text-xs text-[#526277] mt-1 leading-relaxed">
                      Download a structured archive containing your profile, preferences, financial goals, risk assessments, and portfolio holdings before initiating account deletion.
                    </p>
                  </div>
                </div>

                {exportSuccessMessage && (
                  <div className="p-3 rounded-lg bg-green-50 border border-green-200 text-green-800 text-xs flex items-center gap-2">
                    <IconCheck className="w-4 h-4 text-green-600 shrink-0" />
                    <span>{exportSuccessMessage}</span>
                  </div>
                )}
                {exportErrorMessage && (
                  <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-800 text-xs flex items-center gap-2">
                    <IconAlertCircle className="w-4 h-4 text-red-600 shrink-0" />
                    <span>{exportErrorMessage}</span>
                  </div>
                )}

                <button
                  onClick={handleExportData}
                  disabled={isExportingData}
                  type="button"
                  className="px-4 py-2 rounded-xl bg-[#285C4D] hover:bg-[#1E463A] disabled:opacity-50 text-white text-xs font-bold flex items-center gap-2 transition-colors cursor-pointer shadow-xs"
                >
                  {isExportingData ? (
                    <>
                      <div className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                      <span>Exporting Data...</span>
                    </>
                  ) : (
                    <>
                      <IconDownloadCloud className="w-3.5 h-3.5" />
                      <span>Download My Data (JSON)</span>
                    </>
                  )}
                </button>
              </div>

              {/* Section 2: Portfolio Deletion & Management */}
              <div className="p-5 rounded-xl bg-white border border-[#E3E0D6] space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <h4 className="text-sm font-bold text-[#142A3B] flex items-center gap-2">
                      <IconLayers className="w-4 h-4 text-[#285C4D]" />
                      <span>Manage &amp; Delete Portfolios</span>
                      <span className="text-xs px-2 py-0.5 rounded-full bg-[#F7F6F1] text-[#4A5568] border border-[#E3E0D6] font-semibold">
                        {portfoliosList.length} {portfoliosList.length === 1 ? "portfolio" : "portfolios"}
                      </span>
                    </h4>
                    <p className="text-xs text-[#526277] mt-1 leading-relaxed">
                      Switch directly to any saved portfolio, select specific portfolios to delete, or wipe all portfolios without deleting your account.
                    </p>
                  </div>

                  {portfoliosList.length > 0 && (
                    <div className="flex items-center gap-2 shrink-0 flex-wrap">
                      {selectedPortfolioIds.length > 0 && (
                        <button
                          onClick={handleRequestDeleteSelected}
                          type="button"
                          className="px-3 py-1.5 rounded-lg border border-red-300 bg-red-50 hover:bg-red-100 text-red-700 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer"
                        >
                          <IconTrash className="w-3.5 h-3.5" />
                          <span>Delete Selected ({selectedPortfolioIds.length})</span>
                        </button>
                      )}
                      <button
                        onClick={handleRequestDeleteAll}
                        type="button"
                        className="px-3 py-1.5 rounded-lg border border-[#E3E0D6] hover:border-red-200 bg-white hover:bg-red-50 text-red-600 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
                      >
                        <IconTrash className="w-3.5 h-3.5" />
                        <span>Delete All Portfolios</span>
                      </button>
                    </div>
                  )}
                </div>

                {portfolioNotice && (
                  <div
                    className={`p-3 rounded-xl text-xs flex items-center justify-between gap-2 animate-fadeIn ${
                      portfolioNotice.type === "success"
                        ? "bg-green-50 border border-green-200 text-green-800"
                        : "bg-red-50 border border-red-200 text-red-800"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      {portfolioNotice.type === "success" ? (
                        <IconCheck className="w-4 h-4 text-green-600 shrink-0" />
                      ) : (
                        <IconAlertCircle className="w-4 h-4 text-red-600 shrink-0" />
                      )}
                      <span>{portfolioNotice.text}</span>
                    </div>
                    <button
                      onClick={() => setPortfolioNotice(null)}
                      type="button"
                      className="p-1 hover:bg-black/5 rounded cursor-pointer"
                    >
                      <IconX className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )}

                {portfoliosList.length === 0 ? (
                  <div className="p-6 text-center rounded-xl bg-[#FDFBF7] border border-dashed border-[#E3E0D6] space-y-1.5">
                    <p className="text-xs font-semibold text-[#142A3B]">No portfolios currently saved</p>
                    <p className="text-[11px] text-[#526277]">
                      You have no active or historical portfolios. Build a new portfolio to get personalized recommendations.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2">
                    {/* Select All Toolbar */}
                    <div className="flex items-center justify-between text-xs px-2.5 py-1.5 bg-[#FDFBF7] border border-[#E3E0D6] rounded-lg text-[#526277]">
                      <label className="flex items-center gap-2 cursor-pointer font-medium select-none">
                        <input
                          type="checkbox"
                          checked={portfoliosList.length > 0 && selectedPortfolioIds.length === portfoliosList.length}
                          onChange={handleToggleSelectAll}
                          className="w-3.5 h-3.5 rounded border-[#E3E0D6] text-[#285C4D] focus:ring-0 cursor-pointer"
                        />
                        <span>
                          {selectedPortfolioIds.length === portfoliosList.length ? "Deselect All" : "Select All"}
                        </span>
                      </label>
                      <span className="tabular-nums">
                        {selectedPortfolioIds.length} of {portfoliosList.length} selected
                        {totalPortfoliosCapital > 0 && (
                          <>
                            {" "}
                            &bull;{" "}
                            <strong className="text-[#142A3B]">
                              {selectedPortfolioIds.length > 0
                                ? `Selected: ₹${selectedPortfoliosCapital.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`
                                : `Total Budget: ₹${totalPortfoliosCapital.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`}
                            </strong>
                          </>
                        )}
                      </span>
                    </div>

                    {/* Portfolio items list (scrolls cleanly with modal body; capped height only when many portfolios exist) */}
                    <div className={`${portfoliosList.length > 5 ? "max-h-72 overflow-y-auto pr-1" : ""} space-y-2`}>
                      {portfoliosList.map((p) => {
                        const isSelected = selectedPortfolioIds.includes(p.portfolio_id);
                        const isActive = activePortfolio?.portfolio_id === p.portfolio_id;
                        const lv = p.latest_version;
                        const pName = p.portfolio_name || `Portfolio v#${lv?.version_number || 1}`;
                        const targetBudget = lv?.investment_amount !== undefined ? Number(lv.investment_amount) : null;
                        const rawHoldings = lv?.holdings || [];
                        const activeHoldings = rawHoldings.filter((h) => Number(h.shares_quantity || 0) > 0);
                        const holdingsCount = activeHoldings.length || rawHoldings.length;
                        const investedValue = rawHoldings.reduce(
                          (acc, h) => acc + Number(h.shares_quantity || 0) * Number(h.latest_price || 0),
                          0
                        );
                        const cashReserve =
                          targetBudget !== null && investedValue > 0
                            ? Math.max(0, Math.round(targetBudget - investedValue))
                            : null;
                        const capitalDisplay =
                          targetBudget !== null && targetBudget > 0
                            ? `₹${targetBudget.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`
                            : "—";
                        const risk = lv?.risk_category?.replace(/_/g, " ") || "Unclassified";
                        const dateStr = p.created_at
                          ? new Date(p.created_at).toLocaleDateString("en-IN", {
                              month: "short",
                              day: "numeric",
                              year: "numeric",
                            })
                          : "—";

                        return (
                          <div
                            key={p.portfolio_id}
                            className={`p-3 rounded-xl border transition-all flex items-center justify-between gap-3 text-xs ${
                              isSelected
                                ? "bg-red-50/40 border-red-300 shadow-2xs"
                                : "bg-white border-[#E3E0D6] hover:border-[#CBD5E1]"
                            }`}
                          >
                            <div className="flex items-center gap-3 min-w-0">
                              <input
                                type="checkbox"
                                checked={isSelected}
                                onChange={() => handleToggleSelectPortfolio(p.portfolio_id)}
                                aria-label={`Select ${pName}`}
                                className="w-4 h-4 rounded border-[#E3E0D6] text-[#285C4D] focus:ring-0 cursor-pointer shrink-0"
                              />
                              <div className="min-w-0">
                                <div className="flex items-center gap-2 flex-wrap">
                                  <span className="font-bold text-[#142A3B] truncate">{pName}</span>
                                  {lv?.version_number && (
                                    <span className="text-[10px] px-1.5 py-0.2 rounded bg-[#EFECE4] border border-[#E3E0D6] text-[#4A5568] font-semibold">
                                      v#{lv.version_number}
                                    </span>
                                  )}
                                  {isActive && (
                                    <span className="px-2 py-0.5 rounded-full bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1] text-[10px] font-bold">
                                      Active Portfolio
                                    </span>
                                  )}
                                  <span className="text-[10px] px-1.5 py-0.2 rounded bg-[#F7F6F1] border border-[#E3E0D6] text-[#526277] uppercase font-semibold">
                                    {risk}
                                  </span>
                                </div>
                                <div className="text-[11px] text-[#526277] flex items-center gap-2 mt-0.5 flex-wrap tabular-nums">
                                  <span>{capitalDisplay}</span>
                                  {cashReserve !== null && cashReserve > 0 && (
                                    <>
                                      <span>•</span>
                                      <span>Cash ₹{cashReserve.toLocaleString("en-IN")}</span>
                                    </>
                                  )}
                                  <span>•</span>
                                  <span>{holdingsCount} {holdingsCount === 1 ? "stock" : "stocks"}</span>
                                  <span>•</span>
                                  <span>Created {dateStr}</span>
                                </div>
                              </div>
                            </div>

                            <div className="flex items-center gap-1.5 shrink-0">
                              {!isActive && lv && onSelectPortfolio && (
                                <button
                                  onClick={() => {
                                    onSelectPortfolio(lv);
                                    onClose();
                                  }}
                                  type="button"
                                  aria-label={`Open portfolio ${pName}`}
                                  data-testid={`open-portfolio-${p.portfolio_id}`}
                                  className="px-2.5 py-1.5 rounded-lg border border-[#C6D8D1] bg-[#ECF3F0] hover:bg-[#DCEAE4] text-[#285C4D] font-bold text-xs flex items-center gap-1 transition-colors cursor-pointer"
                                >
                                  <span>Open</span>
                                  <IconArrowRight className="w-3 h-3" />
                                </button>
                              )}
                              <button
                                onClick={() => handleRequestDeleteSingle(p)}
                                type="button"
                                aria-label={`Delete portfolio ${pName}`}
                                className="px-2.5 py-1.5 rounded-lg border border-[#E3E0D6] hover:border-red-300 bg-white hover:bg-red-50 text-red-600 font-semibold text-xs flex items-center gap-1.5 transition-colors cursor-pointer"
                              >
                                <IconTrash className="w-3.5 h-3.5" />
                                <span className="hidden sm:inline">Delete</span>
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* Section 3: Permanent Account Deletion (Danger Zone) */}
              <div className="p-5 rounded-xl bg-red-50/40 border border-red-200 space-y-4">
                <div className="flex items-center gap-2.5 text-red-700">
                  <IconAlertCircle className="w-5 h-5 shrink-0 text-red-600" />
                  <h4 className="text-sm font-bold">Permanently Delete Account</h4>
                </div>

                <p className="text-xs text-[#4A5568] leading-relaxed">
                  Deleting your Lucid account will remove your access to the application and initiate the permanent deletion or anonymization of your associated personal information and saved investment data, subject to applicable legal and retention requirements. <strong>This action is irreversible.</strong>
                </p>

                <div className="p-3 rounded-lg bg-white border border-red-100 text-xs text-[#526277] space-y-1">
                  <div className="font-semibold text-red-800">Records permanently removed:</div>
                  <ul className="list-disc list-inside space-y-0.5 text-[11px] text-[#4A5568]">
                    <li>Account profile, email, and verified mobile records</li>
                    <li>All saved portfolios, holdings, version history, and order slips</li>
                    <li>Financial goals and SEBI risk assessment questionnaire answers</li>
                    <li>AI conversational copilot memory cache and session history</li>
                    <li>Active login sessions and cryptographic JWT tokens</li>
                  </ul>
                </div>

                {accountDeleteSuccess && (
                  <div className="p-3.5 rounded-xl bg-green-50 border border-green-200 text-green-800 text-xs font-semibold flex items-center gap-2 animate-fadeIn">
                    <IconCheck className="w-4 h-4 text-green-600 shrink-0" />
                    <span>Your Lucid account and records have been permanently deleted. Logging out...</span>
                  </div>
                )}

                {accountDeleteError && (
                  <div className="p-3 rounded-xl bg-red-100 border border-red-300 text-red-800 text-xs flex items-center gap-2">
                    <IconAlertCircle className="w-4 h-4 text-red-600 shrink-0" />
                    <span>{accountDeleteError}</span>
                  </div>
                )}

                {!accountDeleteSuccess && (
                  <div className="space-y-3 pt-1">
                    {/* Password verification input (if password account) */}
                    <div>
                      <label className="block text-xs font-semibold text-[#142A3B] mb-1">
                        Current Password (if set)
                      </label>
                      <input
                        type="password"
                        placeholder="Enter account password"
                        value={accountDeletePassword}
                        onChange={(e) => setAccountDeletePassword(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-[#E3E0D6] bg-white focus:outline-hidden focus:border-red-500"
                      />
                    </div>

                    {/* Confirmation phrase input */}
                    <div>
                      <label className="block text-xs font-semibold text-[#142A3B] mb-1">
                        Type <span className="font-mono text-red-600 bg-red-100 px-1 py-0.5 rounded">DELETE MY ACCOUNT</span> to confirm
                      </label>
                      <input
                        type="text"
                        placeholder="DELETE MY ACCOUNT"
                        value={accountDeletePhrase}
                        onChange={(e) => setAccountDeletePhrase(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-[#E3E0D6] bg-white font-mono focus:outline-hidden focus:border-red-500"
                      />
                    </div>

                    <button
                      onClick={handlePermanentAccountDeletion}
                      disabled={isDeletingAccount || accountDeletePhrase.trim().toUpperCase() !== "DELETE MY ACCOUNT"}
                      type="button"
                      className="w-full py-2.5 rounded-xl bg-red-600 hover:bg-red-700 disabled:opacity-40 text-white text-xs font-bold flex items-center justify-center gap-2 transition-colors cursor-pointer shadow-xs"
                    >
                      {isDeletingAccount ? (
                        <>
                          <div className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin" />
                          <span>Permanently Deleting Account...</span>
                        </>
                      ) : (
                        <>
                          <IconTrash className="w-3.5 h-3.5" />
                          <span>Permanently Delete My Account</span>
                        </>
                      )}
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Delete Portfolio Confirmation Modal inside Profile */}
        <DeletePortfolioModal
          isOpen={isDeletePortfolioModalOpen}
          onClose={() => setIsDeletePortfolioModalOpen(false)}
          portfolios={deleteTargets}
          isDeleteAll={isDeleteAllMode}
          onDeleted={handlePortfoliosDeleted}
        />

        {/* Sticky Footer */}
        <div className="px-6 py-4 sm:px-8 border-t border-[#E3E0D6] bg-[#FDFBF7] flex items-center justify-between shrink-0">
          <span className="text-[11px] text-[#526277]">
            Lucid Portfolio Engine &bull; Non-Custodial Wealth Analytics
          </span>
          <button
            onClick={onClose}
            type="button"
            className="px-5 py-2.5 rounded-xl bg-[#F7F6F1] hover:bg-[#EFECE4] border border-[#E3E0D6] text-[#142A3B] text-xs font-semibold transition-all cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
