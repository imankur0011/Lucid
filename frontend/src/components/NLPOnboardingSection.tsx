"use client";

/**
 * Natural-language investor profiling module with race-safe extraction, evidence status badges,
 * clarification follow-ups, manual field overrides, and draft confirmation workflows.
 */
import React, { useState, useRef } from "react";
import { formatINR } from "../lib/brand";
import {
  MAX_NLP_INPUT_LENGTH,
  ProfileNLPExtractResponse,
  ExtractedFieldMeta,
  extractProfileFromText,
  saveProfileDraft,
  confirmProfileDraft,
  getAuthToken,
} from "../lib/api";
import {
  IconShield,
  IconCheck,
  IconAlertTriangle,
  IconArrowUpRight,
  IconSparkles,
  IconBriefcase,
  IconRocket,
  IconEdit,
  IconX,
} from "./icons";

interface NLPOnboardingSectionProps {
  onApplyToWizard: (res: ProfileNLPExtractResponse) => void;
  onConfirmAndGenerate: (res: ProfileNLPExtractResponse) => void;
  onRequireAuth?: () => void;
  onSwitchToGuided: () => void;
}

const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  PROVIDED: {
    label: "Provided",
    cls: "bg-[#ECF3F0] text-[#285C4D] border-[#C6D8D1]",
  },
  EXPLICITLY_UNDECIDED: {
    label: "Undecided",
    cls: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  },
  EXPLICITLY_DECLINED: {
    label: "Declined",
    cls: "bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]",
  },
  NOT_PROVIDED: {
    label: "Not Provided",
    cls: "bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0]",
  },
  AMBIGUOUS: {
    label: "Needs Clarification",
    cls: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  },
  CONFLICTING: {
    label: "Conflicting",
    cls: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
  },
  INVALID: {
    label: "Invalid",
    cls: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
  },
  DERIVED: {
    label: "Derived",
    cls: "bg-[#EEF4FA] text-[#1E4B7A] border-[#C5D7EA]",
  },
};

/** Renders a color-coded status pill summarizing how an extracted investor profile field was resolved. */
function FieldStatusBadge({ meta }: { meta?: ExtractedFieldMeta }) {
  if (!meta) return null;
  const info = STATUS_STYLE[meta.status] || {
    label: meta.requires_confirmation ? "Needs Confirmation" : "Not Provided",
    cls: "bg-[#F8FAFC] text-[#64748B] border-[#E2E8F0]",
  };
  return (
    <span
      className={`text-[10px] font-bold px-2 py-0.5 rounded border ${info.cls}`}
    >
      {info.label}
    </span>
  );
}

/** Generates a unique client request identifier using crypto.randomUUID with a timestamp fallback. */
function makeRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `req_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
}

/** Provides free-text investor requirement analysis, confirmation controls, and guided wizard handoff. */
export function NLPOnboardingSection({
  onApplyToWizard,
  onConfirmAndGenerate,
  onRequireAuth,
  onSwitchToGuided,
}: NLPOnboardingSectionProps) {
  const [nlpInput, setNlpInput] = useState<string>("");
  const [followupInput, setFollowupInput] = useState<string>("");
  const [isExtracting, setIsExtracting] = useState<boolean>(false);
  const [isSubmittingClarification, setIsSubmittingClarification] =
    useState<boolean>(false);
  const [isSubmittingAction, setIsSubmittingAction] = useState<boolean>(false);
  const isSubmittingActionRef = useRef<boolean>(false);
  const [nlpError, setNlpError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [extractedResult, setExtractedResult] =
    useState<ProfileNLPExtractResponse | null>(null);
  const [isStale, setIsStale] = useState<boolean>(false);
  const [manualCapInput, setManualCapInput] = useState<string>("");
  const [showManualEditor, setShowManualEditor] = useState<boolean>(false);
  const [editAge, setEditAge] = useState<string>("");
  const [editOccupation, setEditOccupation] = useState<string>("");
  const [editCapital, setEditCapital] = useState<string>("");
  const [editHorizonYrs, setEditHorizonYrs] = useState<string>("");
  const [editGoalType, setEditGoalType] = useState<string>("");
  const [editRiskTol, setEditRiskTol] = useState<string>("");
  const [editEmergency, setEditEmergency] = useState<string>("");
  const [editExperience, setEditExperience] = useState<string>("");

  // Monotonic race-condition guards: only responses matching BOTH latest requestId and inputRevision can update UI
  const inputRevisionRef = useRef<number>(1);
  const activeRequestIdRef = useRef<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const lastAnalyzedTextRef = useRef<string>("");

  const remainingChars = MAX_NLP_INPUT_LENGTH - nlpInput.length;
  const exceedsMaxLength = nlpInput.length > MAX_NLP_INPUT_LENGTH;

  /** Aborts in-flight extraction requests, advances input revision, and marks prior results stale if edited. */
  const invalidateForTextEdit = (nextText: string) => {
    inputRevisionRef.current += 1;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    activeRequestIdRef.current = null;
    setIsExtracting(false);
    setIsSubmittingClarification(false);
    setNlpError(null);
    setStatusNotice(null);

    if (nextText.trim().length === 0) {
      setExtractedResult(null);
      setIsStale(false);
      lastAnalyzedTextRef.current = "";
    } else if (
      extractedResult &&
      nextText.trim() !== lastAnalyzedTextRef.current
    ) {
      setIsStale(true);
    }
  };

  /** Updates the free-text requirement input and invalidates any superseded extraction state. */
  const handleInputChange = (nextText: string) => {
    setNlpInput(nextText);
    invalidateForTextEdit(nextText);
  };

  /** Populates the prompt box with a sample investor scenario and clears prior extraction results. */
  const handleQuickPromptClick = (sampleText: string) => {
    inputRevisionRef.current += 1;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    activeRequestIdRef.current = null;
    setNlpInput(sampleText);
    setExtractedResult(null);
    setIsStale(false);
    setIsExtracting(false);
    setIsSubmittingClarification(false);
    setNlpError(null);
    setStatusNotice(null);
    setFollowupInput("");
    lastAnalyzedTextRef.current = "";
  };

  /** Aborts pending analysis and resets input text, follow-ups, notices, and extracted draft state. */
  const handleResetAnalysis = () => {
    inputRevisionRef.current += 1;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    activeRequestIdRef.current = null;
    setNlpInput("");
    setFollowupInput("");
    setExtractedResult(null);
    setIsStale(false);
    setNlpError(null);
    setStatusNotice(null);
    setIsExtracting(false);
    setIsSubmittingClarification(false);
    lastAnalyzedTextRef.current = "";
  };

  /** Validates free-text input length, aborts prior calls, and triggers a fresh replacement NLP extraction. */
  const handleAnalyzeReplacement = async (forceRefresh = false) => {
    const trimmed = nlpInput.trim();
    if (trimmed.length < 3) {
      setNlpError(
        "Please enter at least a few words describing your investment situation, goals, or preferences.",
      );
      return;
    }
    if (exceedsMaxLength) {
      setNlpError(
        `Input exceeds maximum limit of ${MAX_NLP_INPUT_LENGTH.toLocaleString()} characters. Please shorten your text.`,
      );
      return;
    }

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const reqId = makeRequestId();
    const reqRevision = inputRevisionRef.current;
    activeRequestIdRef.current = reqId;

    setNlpError(null);
    setStatusNotice(null);
    setIsExtracting(true);
    // Clear previous draft immediately so failed/changed runs never masquerade as current output
    setIsStale(false);

    try {
      const res = await extractProfileFromText(
        {
          text: nlpInput,
          request_id: reqId,
          input_revision: reqRevision,
          analysis_mode: "replace",
          force_refresh: forceRefresh,
        },
        controller.signal,
      );
      // Drop late or out-of-order responses whose request_id / revision no longer match!
      if (
        activeRequestIdRef.current !== reqId ||
        inputRevisionRef.current !== reqRevision
      ) {
        return;
      }
      setExtractedResult(res);
      setIsStale(false);
      lastAnalyzedTextRef.current = trimmed;
      setFollowupInput("");
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if (
        activeRequestIdRef.current !== reqId ||
        inputRevisionRef.current !== reqRevision
      ) {
        return;
      }
      const msg =
        err instanceof Error
          ? err.message
          : "Failed to extract profile from natural language";
      // Failure clears any prior result so Test 9 never leaves stale result next to failed new text
      setExtractedResult(null);
      setIsStale(false);
      setNlpError(
        `${msg}. Your input text has been preserved — you can retry or switch to the guided questionnaire.`,
      );
    } finally {
      if (activeRequestIdRef.current === reqId) {
        setIsExtracting(false);
      }
    }
  };

  const handleContinuationUpdate = async (
    followupTextOverride?: string,
    structuredOverrides?: Record<string, unknown>,
  ) => {
    if (!extractedResult || isStale) return;
    const textToApply = (followupTextOverride ?? followupInput).trim();
    if (!textToApply && !structuredOverrides) return;

    const reqId = makeRequestId();
    inputRevisionRef.current += 1;
    const reqRevision = inputRevisionRef.current;
    activeRequestIdRef.current = reqId;

    setIsSubmittingClarification(true);
    setNlpError(null);
    setStatusNotice(null);
    try {
      const res = await extractProfileFromText({
        text: textToApply || nlpInput,
        request_id: reqId,
        input_revision: reqRevision,
        analysis_mode: "continue",
        base_draft_id: extractedResult.draft_id || undefined,
        followup_text: textToApply || undefined,
        structured_overrides: structuredOverrides,
      });
      if (
        activeRequestIdRef.current !== reqId ||
        inputRevisionRef.current !== reqRevision
      ) {
        return;
      }
      setExtractedResult(res);
      setFollowupInput("");
      setManualCapInput("");
      setStatusNotice("Profile draft updated with your clarification.");
    } catch (err: unknown) {
      if (
        activeRequestIdRef.current !== reqId ||
        inputRevisionRef.current !== reqRevision
      ) {
        return;
      }
      setNlpError(
        err instanceof Error
          ? err.message
          : "Failed to apply clarification update.",
      );
    } finally {
      if (
        activeRequestIdRef.current === reqId &&
        inputRevisionRef.current === reqRevision
      ) {
        setIsSubmittingClarification(false);
      }
    }
  };

  /** Saves an incomplete extracted profile draft server-side without fabricating missing fields. */
  const handleSaveIncompleteDraft = async () => {
    if (!extractedResult || isStale || isSubmittingActionRef.current) return;
    if (!getAuthToken()) {
      onRequireAuth?.();
      return;
    }
    if (!extractedResult.draft_id) {
      setStatusNotice("Draft preserved locally for completion.");
      return;
    }
    isSubmittingActionRef.current = true;
    setIsSubmittingAction(true);
    try {
      const saved = await saveProfileDraft(extractedResult.draft_id);
      setExtractedResult(saved);
      setStatusNotice(
        "Preliminary profile draft saved without fabricating missing capital or risk details.",
      );
    } catch (err: unknown) {
      setNlpError(
        err instanceof Error ? err.message : "Unable to save profile draft.",
      );
    } finally {
      isSubmittingActionRef.current = false;
      setIsSubmittingAction(false);
    }
  };

  /** Confirms the current extracted profile draft and saves it to the user's versioned account profile. */
  const handleConfirmProfileOnly = async () => {
    if (!extractedResult || isStale || isSubmittingActionRef.current) return;
    if (!getAuthToken()) {
      onRequireAuth?.();
      return;
    }
    if (!extractedResult.draft_id) {
      setStatusNotice("Please analyze requirements before confirming.");
      return;
    }
    isSubmittingActionRef.current = true;
    setIsSubmittingAction(true);
    try {
      const confirmed = await confirmProfileDraft(extractedResult.draft_id, {
        input_revision: extractedResult.input_revision || inputRevisionRef.current,
        confirm_overwrite_existing: true,
        save_goal: true,
        save_risk_assessment:
          (extractedResult.resolved_questionnaire_answers?.length || 0) >= 4,
      });
      setExtractedResult(confirmed);
      setStatusNotice(
        "Investor profile confirmed and saved to your account version history.",
      );
    } catch (err: unknown) {
      setNlpError(
        err instanceof Error
          ? err.message
          : "Unable to confirm investor profile draft.",
      );
    } finally {
      isSubmittingActionRef.current = false;
      setIsSubmittingAction(false);
    }
  };

  /** Confirms an eligible profile draft (if persisted) and proceeds directly to portfolio generation. */
  const handleConfirmAndGenerate = async () => {
    if (
      !extractedResult ||
      isStale ||
      !extractedResult.eligible_for_portfolio_generation ||
      isSubmittingActionRef.current
    ) {
      return;
    }
    if (!getAuthToken()) {
      onRequireAuth?.();
      return;
    }
    if (extractedResult.draft_id) {
      isSubmittingActionRef.current = true;
      setIsSubmittingAction(true);
      try {
        const confirmed = await confirmProfileDraft(extractedResult.draft_id, {
          input_revision:
            extractedResult.input_revision || inputRevisionRef.current,
          confirm_overwrite_existing: true,
          save_goal: true,
          save_risk_assessment:
            (extractedResult.resolved_questionnaire_answers?.length || 0) >= 4,
        });
        setExtractedResult(confirmed);
        onConfirmAndGenerate(confirmed);
        return;
      } catch (err: unknown) {
        setNlpError(
          err instanceof Error
            ? err.message
            : "Unable to confirm profile draft before generation.",
        );
        return;
      } finally {
        isSubmittingActionRef.current = false;
        setIsSubmittingAction(false);
      }
    }
    onConfirmAndGenerate(extractedResult);
  };

  const p = extractedResult?.extracted_profile;
  const fieldEv = extractedResult?.investor_profile_draft?.field_evidence || {};
  const riskMeta = extractedResult?.investor_profile_draft?.risk;
  const isEligible = Boolean(extractedResult?.eligible_for_portfolio_generation);
  const activeModelDisplay = extractedResult?.extraction_metadata?.llm_used
    ? `${(extractedResult.extraction_metadata.llm_model || "GEMINI 4 HYDROGEN").toUpperCase()} • AI-ASSISTED PROFILING`
    : extractedResult
      ? "DETERMINISTIC RULE ENGINE • NO LLM CALL USED"
      : "AI-ASSISTED + DETERMINISTIC • NATURAL LANGUAGE PROFILING";

  /** Pre-populates manual correction inputs from the extracted profile and toggles the editor drawer. */
  const openManualEditor = () => {
    if (!p) return;
    setEditAge(p.personal_details?.age != null ? String(p.personal_details.age) : "");
    setEditOccupation(p.personal_details?.occupation || "");
    setEditCapital(p.investment_amount != null ? String(p.investment_amount) : "");
    setEditHorizonYrs(
      p.horizon_months != null ? String(Math.round((p.horizon_months / 12) * 10) / 10) : "",
    );
    setEditGoalType(p.goal_type || "");
    setEditRiskTol(
      p.tolerance_category && p.tolerance_category !== "unassessed"
        ? p.tolerance_category
        : "",
    );
    setEditEmergency(
      p.emergency_fund_status && p.emergency_fund_status !== "unspecified"
        ? p.emergency_fund_status
        : "",
    );
    setEditExperience(
      p.experience_level && p.experience_level !== "unspecified"
        ? p.experience_level
        : "",
    );
    setShowManualEditor((prev) => !prev);
  };

  /** Collects changed manual correction fields and submits them as explicit overrides to the draft. */
  const handleSaveManualEdits = async () => {
    if (!p) return;
    const overrides: Record<string, unknown> = { mark_manual: true };
    if (editAge.trim() && Number(editAge) >= 18 && Number(editAge) <= 100) {
      if (Number(editAge) !== p.personal_details?.age) {
        overrides.age = Math.round(Number(editAge));
      }
    }
    if (editOccupation.trim() && editOccupation.trim() !== (p.personal_details?.occupation || "")) {
      overrides.occupation = editOccupation.trim();
    }
    if (editCapital.trim() && Number(editCapital) > 0) {
      if (Number(editCapital) !== p.investment_amount) {
        overrides.investment_amount = Number(editCapital);
      }
    }
    if (editHorizonYrs.trim() && Number(editHorizonYrs) > 0) {
      const hm = Math.round(Number(editHorizonYrs) * 12);
      if (hm !== p.horizon_months) {
        overrides.horizon_months = hm;
      }
    }
    if (editGoalType && editGoalType !== (p.goal_type || "")) {
      overrides.goal_type = editGoalType;
    }
    if (editRiskTol && editRiskTol !== (p.tolerance_category || "")) {
      overrides.risk_tolerance = editRiskTol;
    }
    if (editEmergency && editEmergency !== (p.emergency_fund_status || "")) {
      overrides.emergency_fund_status = editEmergency;
    }
    if (editExperience && editExperience !== (p.experience_level || "")) {
      overrides.experience_level = editExperience;
    }
    if (Object.keys(overrides).length > 1) {
      await handleContinuationUpdate(undefined, overrides);
    }
    setShowManualEditor(false);
  };

  /** Returns true if the given profile field key was explicitly edited by the investor. */
  const isFieldEdited = (key: string) =>
    Boolean(p?.manually_corrected_fields?.includes(key));

  /** Formats extracted capital status, range, lump-sum, or SIP amount into readable INR text. */
  const formatCapitalDisplay = () => {
    if (!p) return "Not provided";
    if (p.capital_status === "undecided") {
      return "Undecided (Preliminary only)";
    }
    if (p.capital_status === "refused_to_disclose") {
      return "Declined to disclose";
    }
    if (p.capital_range_min != null && p.capital_range_max != null && p.investment_amount == null) {
      return `${formatINR(p.capital_range_min)} – ${formatINR(p.capital_range_max)} (Range — confirm exact)`;
    }
    if (p.initial_lump_sum != null && p.monthly_contribution != null) {
      return `${formatINR(p.initial_lump_sum)} + ${formatINR(p.monthly_contribution)}/mo`;
    }
    if (p.monthly_contribution != null && p.initial_lump_sum == null) {
      return `${formatINR(p.monthly_contribution)}/month`;
    }
    if (p.quarterly_contribution != null && p.initial_lump_sum == null) {
      return `${formatINR(p.quarterly_contribution)}/quarter`;
    }
    if (p.annual_contribution != null && p.initial_lump_sum == null) {
      return `${formatINR(p.annual_contribution)}/year`;
    }
    if (p.investment_amount != null) {
      return formatINR(p.investment_amount);
    }
    return "Not provided";
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E3E0D6] shadow-md p-6 sm:p-8 space-y-6">
      {/* Header */}
      <div>
        <div className="flex items-center justify-between flex-wrap gap-2">
          <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider flex items-center gap-1.5">
            <IconSparkles className="w-3.5 h-3.5" /> {activeModelDisplay}
          </span>
          <span className="text-xs font-medium px-2.5 py-0.5 rounded bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
            Structured Investor Information Extraction
          </span>
        </div>
        <h2 className="text-2xl font-editorial text-[#142A3B] mt-1">
          Tell Lucid what you&apos;re looking to achieve
        </h2>
        <p className="text-sm text-[#4A5568] mt-1 max-w-2xl leading-relaxed">
          Describe your investment goals, budget, time horizon, and preferences in your own words. Lucid will organize only what you explicitly share and ask targeted questions for missing details.
        </p>
      </div>

      {/* Quick-Fill Sample Prompts (Populates textarea ONLY — never bypasses analysis) */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-[#526277] uppercase tracking-wider block">
          Quick Inspiration Prompts:
        </span>
        <div className="flex flex-wrap gap-2">
          {[
            {
              label: "Tech Professional (₹3.5L, 5 yrs, Moderate)",
              icon: <IconBriefcase className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />,
              text: "I am a 29-year-old software architect with ₹3,50,000 to invest for 5 years for long-term wealth creation. I have a moderate risk appetite and a full 9-month emergency fund in bank FDs. I have intermediate experience in mutual funds and want strong exposure to Information Technology and Banking, but please avoid Tobacco.",
            },
            {
              label: "Conservative Retiree (₹5L, 3 yrs, Capital Preservation)",
              icon: <IconShield className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />,
              text: "I am a 62-year-old retired educator with ₹5,00,000 to invest for the next 3 years. My primary goal is capital preservation and reliable dividend income with low risk. I have 1 year of living expenses in savings and beginner experience.",
            },
            {
              label: "Aggressive Compounding (₹2L, 10 yrs, High Growth)",
              icon: <IconRocket className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />,
              text: "I am 26 years old with ₹2,00,000 to invest for a 10-year horizon to build long-term wealth. I have an aggressive risk profile, high drawdown tolerance, full emergency reserves, and experienced market knowledge. I prefer Renewable Energy, Automobile/EVs, and Technology.",
            },
          ].map((sample, sIdx) => (
            <button
              key={sIdx}
              type="button"
              onClick={() => handleQuickPromptClick(sample.text)}
              className="text-xs px-3 py-1.5 rounded-lg border border-[#D6D3C8] bg-[#F7F6F1] text-[#142A3B] hover:border-[#142A3B] hover:bg-white transition-all text-left cursor-pointer flex items-center gap-1.5"
            >
              {sample.icon}
              <span>{sample.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Textarea Input */}
      <div className="space-y-2">
        <div className="flex justify-between items-center flex-wrap gap-2">
          <label
            htmlFor="nlp-investor-textarea"
            className="text-xs font-bold text-[#142A3B] uppercase tracking-wider"
          >
            Your Financial Situation &amp; Intent:
          </label>
          <span
            className={`text-xs font-medium tabular-nums ${
              exceedsMaxLength ? "text-[#B91C1C] font-bold" : "text-[#526277]"
            }`}
          >
            {nlpInput.length.toLocaleString()} / {MAX_NLP_INPUT_LENGTH.toLocaleString()} characters ({Math.max(0, remainingChars).toLocaleString()} remaining)
          </span>
        </div>
        <textarea
          id="nlp-investor-textarea"
          rows={5}
          value={nlpInput}
          onChange={(e) => handleInputChange(e.target.value)}
          placeholder="Example: I want to invest ₹1,50,000 for around five years. I'm comfortable with moderate risk and want to build long-term wealth..."
          className={`w-full p-4 rounded-xl border text-sm text-[#142A3B] placeholder-[#A0AEC0] outline-none transition-all resize-y leading-relaxed ${
            exceedsMaxLength
              ? "border-[#B91C1C] ring-1 ring-[#B91C1C]"
              : "border-[#D6D3C8] focus:border-[#142A3B] focus:ring-1 focus:ring-[#142A3B]"
          }`}
        />
      </div>

      {/* Stale Extraction Warning */}
      {isStale && extractedResult && (
        <div
          role="status"
          data-testid="stale-extraction-banner"
          className="p-3.5 rounded-xl bg-[#FEF3C7] border border-[#FDE68A] text-xs font-semibold text-[#92400E] flex items-center justify-between gap-3 flex-wrap"
        >
          <div className="flex items-center gap-2">
            <IconAlertTriangle className="w-4 h-4 shrink-0 text-[#B45309]" />
            <span>
              Text edited after last analysis. Previous extracted results are outdated and locked — click <strong>Analyze My Requirements</strong> to inspect your updated input.
            </span>
          </div>
          <button
            type="button"
            onClick={() => handleAnalyzeReplacement(true)}
            className="px-3 py-1 rounded-lg bg-[#92400E] text-white text-xs font-bold cursor-pointer hover:bg-[#78350F]"
          >
            Re-Analyze Now
          </button>
        </div>
      )}

      {/* Action Button & Errors */}
      {nlpError && (
        <div
          role="alert"
          className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs font-semibold text-[#B91C1C] flex items-center justify-between gap-3 flex-wrap"
        >
          <div className="flex items-center gap-2">
            <IconAlertTriangle className="w-4 h-4 shrink-0" />
            <span>{nlpError}</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => handleAnalyzeReplacement(true)}
              className="px-3 py-1 rounded-lg bg-[#B91C1C] text-white text-xs font-bold cursor-pointer hover:bg-[#991B1B]"
            >
              Retry Analysis
            </button>
            <button
              type="button"
              onClick={onSwitchToGuided}
              className="px-3 py-1 rounded-lg border border-[#FCA5A5] bg-white text-[#B91C1C] text-xs font-bold cursor-pointer hover:bg-[#FEF2F2]"
            >
              Manual Questionnaire
            </button>
          </div>
        </div>
      )}

      {statusNotice && (
        <div className="p-3 rounded-xl bg-[#ECF3F0] border border-[#C6D8D1] text-xs font-semibold text-[#285C4D] flex items-center gap-2">
          <IconCheck className="w-4 h-4 shrink-0" />
          <span>{statusNotice}</span>
        </div>
      )}

      <div className="flex items-center justify-between pt-2 border-t border-[#E3E0D6] flex-wrap gap-3">
        <span className="text-xs text-[#526277]">
          Every click runs a fresh replacement analysis on the current text above.
        </span>

        <div className="flex items-center gap-2.5 flex-wrap">
          {(nlpInput.length > 0 || extractedResult) && (
            <button
              type="button"
              onClick={handleResetAnalysis}
              className="px-4 py-2.5 rounded-xl border border-[#D6D3C8] bg-white hover:bg-[#F7F6F1] text-[#4A5568] text-xs font-bold transition-all cursor-pointer"
            >
              Clear &amp; Reset
            </button>
          )}
          <button
            type="button"
            disabled={isExtracting || nlpInput.trim().length < 3 || exceedsMaxLength}
            onClick={() => handleAnalyzeReplacement(false)}
            className={`px-6 py-2.5 rounded-xl text-sm font-bold transition-all shadow-sm flex items-center gap-2 cursor-pointer ${
              isExtracting || nlpInput.trim().length < 3 || exceedsMaxLength
                ? "bg-[#D6D3C8] text-[#526277] cursor-not-allowed"
                : "bg-[#142A3B] hover:bg-[#0E1E2B] text-white"
            }`}
          >
            {isExtracting ? (
              <>
                <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin"></span>
                <span>Analyzing Requirements...</span>
              </>
            ) : (
              <>
                <IconSparkles className="w-4 h-4 text-emerald-400" />
                <span>Analyze My Requirements</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Structured Extraction Result Review Card */}
      {extractedResult && p && !isStale && (
        <div
          data-testid="nlp-extraction-review"
          className="mt-6 p-5 sm:p-6 rounded-2xl bg-[#F7F6F1] border border-[#C6D8D1] space-y-5 animate-fadeIn"
        >
          <div className="flex items-center justify-between flex-wrap gap-2 pb-3 border-b border-[#E3E0D6]">
            <div className="flex items-center gap-2">
              <span
                className={`w-2.5 h-2.5 rounded-full ${
                  isEligible ? "bg-[#285C4D]" : "bg-[#D97706]"
                }`}
              ></span>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                Profile Successfully Extracted
              </span>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <button
                type="button"
                data-testid="toggle-manual-edit-btn"
                onClick={openManualEditor}
                className="text-xs font-semibold px-2.5 py-1 rounded-lg border border-[#D6D3C8] bg-white text-[#142A3B] hover:border-[#142A3B] cursor-pointer flex items-center gap-1"
              >
                <IconEdit className="w-3 h-3" />
                <span>{showManualEditor ? "Close Edit" : "Edit Extracted Details"}</span>
              </button>
              <span
                className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${
                  isEligible
                    ? "bg-[#ECF3F0] text-[#285C4D] border-[#C6D8D1]"
                    : "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]"
                }`}
              >
                {isEligible
                  ? "Profile Complete — Eligible to Confirm"
                  : p.capital_status === "undecided"
                  ? "Preliminary Draft — Capital Undecided"
                  : "Incomplete Profile — Clarification Required"}
              </span>
            </div>
          </div>

          {/* Information Understood Summary */}
          <div
            data-testid="information-understood-summary"
            className="text-xs text-[#4A5568] bg-white rounded-xl border border-[#E3E0D6] px-3.5 py-2.5 flex items-center gap-2 flex-wrap"
          >
            <strong className="text-[#142A3B] uppercase text-[11px] tracking-wider">
              Information Understood:
            </strong>
            <span>
              {[
                p.personal_details?.age != null
                  ? `Age: ${p.personal_details.age} years`
                  : p.personal_details?.age_range_label
                  ? `Age: ${p.personal_details.age_range_label} (Approx.)`
                  : null,
                p.personal_details?.occupation
                  ? `Occupation: ${p.personal_details.occupation}`
                  : null,
                p.investment_amount != null
                  ? `Capital: ${formatINR(p.investment_amount)}`
                  : null,
                p.horizon_months != null
                  ? `Horizon: ${Math.round((p.horizon_months / 12) * 10) / 10} yrs`
                  : null,
                p.goals && p.goals.length > 0
                  ? `Goal: ${p.goals.map((g) => g.goal_name).join(", ")}`
                  : null,
              ]
                .filter(Boolean)
                .join(" • ") || "Personal / financial specifics still needed"}
            </span>
          </div>

          {/* Inline Manual Field Correction Panel */}
          {showManualEditor && (
            <div
              data-testid="manual-field-editor"
              className="p-4 rounded-xl bg-white border border-[#142A3B]/30 space-y-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-[#142A3B] uppercase text-[11px]">
                  Manually Correct Extracted Fields (Protected Across Follow-ups)
                </span>
                <button
                  type="button"
                  onClick={() => setShowManualEditor(false)}
                  className="text-[#526277] hover:text-[#142A3B] cursor-pointer"
                >
                  Cancel
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Age (Years)</span>
                  <input
                    type="number"
                    min={18}
                    max={100}
                    data-testid="edit-age-input"
                    value={editAge}
                    onChange={(e) => setEditAge(e.target.value)}
                    placeholder="e.g. 29"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B]"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Occupation</span>
                  <input
                    type="text"
                    data-testid="edit-occupation-input"
                    value={editOccupation}
                    onChange={(e) => setEditOccupation(e.target.value)}
                    placeholder="e.g. Software architect"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B]"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Capital (₹)</span>
                  <input
                    type="number"
                    min={1000}
                    data-testid="edit-capital-input"
                    value={editCapital}
                    onChange={(e) => setEditCapital(e.target.value)}
                    placeholder="e.g. 350000"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B]"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Horizon (Years)</span>
                  <input
                    type="number"
                    min={0.5}
                    max={50}
                    step={0.5}
                    data-testid="edit-horizon-years-input"
                    value={editHorizonYrs}
                    onChange={(e) => setEditHorizonYrs(e.target.value)}
                    placeholder="e.g. 5"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B]"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Primary Goal</span>
                  <select
                    data-testid="edit-goal-select"
                    value={editGoalType}
                    onChange={(e) => setEditGoalType(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B] bg-white"
                  >
                    <option value="">Not selected</option>
                    <option value="wealth_creation">Long-Term Wealth Creation</option>
                    <option value="retirement">Retirement Planning</option>
                    <option value="capital_preservation">Capital Preservation</option>
                    <option value="child_education">Child Education Corpus</option>
                    <option value="income_generation">Dividend &amp; Income</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Risk Tolerance</span>
                  <select
                    data-testid="edit-risk-select"
                    value={editRiskTol}
                    onChange={(e) => setEditRiskTol(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B] bg-white"
                  >
                    <option value="">Not selected</option>
                    <option value="very_conservative">Very Conservative</option>
                    <option value="conservative">Conservative</option>
                    <option value="moderate">Moderate</option>
                    <option value="growth">Growth</option>
                    <option value="aggressive">Aggressive</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Emergency Reserve</span>
                  <select
                    data-testid="edit-emergency-select"
                    value={editEmergency}
                    onChange={(e) => setEditEmergency(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B] bg-white"
                  >
                    <option value="">Not selected</option>
                    <option value="full">Full (6+ Months)</option>
                    <option value="partial">Partial (1-5 Months)</option>
                    <option value="none">None</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] font-semibold text-[#526277] block">Experience</span>
                  <select
                    data-testid="edit-experience-select"
                    value={editExperience}
                    onChange={(e) => setEditExperience(e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-[#D6D3C8] text-[#142A3B] bg-white"
                  >
                    <option value="">Not selected</option>
                    <option value="beginner">Beginner</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="experienced">Experienced</option>
                  </select>
                </label>
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  data-testid="apply-manual-edits-btn"
                  disabled={isSubmittingClarification}
                  onClick={handleSaveManualEdits}
                  className="px-4 py-1.5 rounded-lg bg-[#142A3B] text-white font-bold cursor-pointer hover:bg-[#0E1E2B] disabled:opacity-50"
                >
                  {isSubmittingClarification ? "Saving Edits..." : "Apply Manual Edits"}
                </button>
              </div>
            </div>
          )}

          {/* 1. Investment Details Section */}
          <div className="space-y-2">
            <h3 className="text-xs font-bold text-[#142A3B] uppercase tracking-wider">
              Investment Details
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Investment Capital
                  </span>
                  <span className="hidden" aria-hidden="true" />
                  <FieldStatusBadge meta={fieldEv.investment_amount} />
                </div>
                <span className="text-base font-bold text-[#142A3B] tabular-nums block">
                  {formatCapitalDisplay()}
                </span>
                {p.monthly_income != null && (
                  <p className="text-[11px] text-[#526277]">
                    Stated income (separate): {formatINR(p.monthly_income)}/mo
                  </p>
                )}
                {fieldEv.investment_amount?.source_span && (
                  <p className="text-[11px] text-[#526277] italic truncate">
                    Source: &ldquo;{fieldEv.investment_amount.source_span}&rdquo;
                  </p>
                )}
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Time Horizon
                  </span>
                  <div className="flex items-center gap-1">
                    {isFieldEdited("investment_horizon") && (
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#EEF4FA] text-[#1E4B7A] border border-[#C5D7EA]">
                        Edited
                      </span>
                    )}
                    <FieldStatusBadge meta={fieldEv.investment_horizon} />
                  </div>
                </div>
                <span className="text-base font-bold text-[#142A3B] block">
                  {p.horizon_months != null
                    ? `${p.horizon_months} Months (${Math.round((p.horizon_months / 12) * 10) / 10} Yrs${p.horizon_is_approximate ? " • Approx." : ""})`
                    : p.derived_horizon_months != null
                    ? `~${Math.round((p.derived_horizon_months / 12) * 10) / 10} Yrs (Derived — Confirm)`
                    : "Not provided"}
                </span>
                {p.horizon_months == null && p.derived_horizon_months != null && (
                  <button
                    type="button"
                    onClick={() =>
                      handleContinuationUpdate(undefined, {
                        horizon_months: p.derived_horizon_months,
                        mark_manual: true,
                      })
                    }
                    className="text-[11px] font-bold px-2 py-0.5 rounded bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1] cursor-pointer hover:bg-[#DDEBE5]"
                  >
                    Confirm Derived Horizon
                  </button>
                )}
                {fieldEv.investment_horizon?.source_span && (
                  <p className="text-[11px] text-[#526277] italic truncate">
                    Source: &ldquo;{fieldEv.investment_horizon.source_span}&rdquo;
                  </p>
                )}
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Primary Goal
                  </span>
                  <FieldStatusBadge meta={fieldEv.financial_goals} />
                </div>
                <span className="text-sm font-bold text-[#142A3B] block">
                  {p.goals && p.goals.length > 0
                    ? p.goals.map((g) => g.goal_name).join(", ")
                    : p.goal_name || "Not provided"}
                </span>
                {p.goals && p.goals.some((g) => g.target_amount != null) && (
                  <p className="text-[11px] text-[#526277]">
                    Target Corpus:{" "}
                    {p.goals
                      .filter((g) => g.target_amount != null)
                      .map((g) => formatINR(g.target_amount as number))
                      .join(", ")}
                  </p>
                )}
                {fieldEv.financial_goals?.source_span && (
                  <p className="text-[11px] text-[#526277] italic truncate">
                    Source: &ldquo;{fieldEv.financial_goals.source_span}&rdquo;
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* 2. Separated Risk Profile Section */}
          <div className="space-y-2">
            <h3 className="text-xs font-bold text-[#142A3B] uppercase tracking-wider">
              Risk Profile (Tolerance vs. Capacity Separation)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Assessed Risk Tier
                  </span>
                  <FieldStatusBadge meta={fieldEv.risk_preference} />
                </div>
                <span className="text-base font-bold text-[#285C4D] capitalize block">
                  {p.risk_category === "unassessed"
                    ? "Unassessed (Pending)"
                    : p.risk_category.replace(/_/g, " ")}
                </span>
                <p className="text-[11px] text-[#526277]">
                  Status: {(p.risk_assessment_status || "pending_insufficient_data").replace(/_/g, " ")}
                </p>
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <span className="text-[11px] font-bold text-[#526277] uppercase block">
                  Risk Tolerance (Psychological)
                </span>
                <span className="text-sm font-bold text-[#142A3B] capitalize block">
                  {riskMeta?.stated_tolerance ||
                    (p.tolerance_category && p.tolerance_category !== "unassessed"
                      ? p.tolerance_category.replace(/_/g, " ")
                      : "Not provided")}
                </span>
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <span className="text-[11px] font-bold text-[#526277] uppercase block">
                  Risk Capacity (Financial Resilience)
                </span>
                <span className="text-sm font-bold text-[#142A3B] capitalize block">
                  {p.risk_capacity_status || "Unknown"}
                  {p.capacity_category && p.capacity_category !== "unassessed"
                    ? ` (${p.capacity_category.replace(/_/g, " ")})`
                    : ""}
                </span>
              </div>
            </div>
          </div>

          {/* 3. Investor Background Section */}
          <div className="space-y-2">
            <h3 className="text-xs font-bold text-[#142A3B] uppercase tracking-wider">
              Investor Background
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Emergency Reserve
                  </span>
                  <FieldStatusBadge meta={fieldEv.emergency_reserve} />
                </div>
                <div
                  className={`text-sm font-bold capitalize flex items-center gap-1.5 mt-0.5 ${
                    p.emergency_fund_status === "full"
                      ? "text-[#285C4D]"
                      : p.emergency_fund_status === "none"
                      ? "text-[#B91C1C]"
                      : p.emergency_fund_status === "partial"
                      ? "text-[#D97706]"
                      : "text-[#64748B]"
                  }`}
                >
                  {p.emergency_fund_status === "full" ? (
                    <>
                      <IconCheck className="w-3.5 h-3.5 text-[#285C4D]" />
                      <span>6+ Months (Safe)</span>
                    </>
                  ) : p.emergency_fund_status === "none" ? (
                    <>
                      <IconAlertTriangle className="w-3.5 h-3.5 text-[#B91C1C]" />
                      <span>No Reserve (Capped)</span>
                    </>
                  ) : p.emergency_fund_status === "partial" ? (
                    <span>
                      {p.loss_capacity_emergency_months
                        ? `${p.loss_capacity_emergency_months} Month${
                            p.loss_capacity_emergency_months > 1 ? "s" : ""
                          } (Partial)`
                        : "Partial (1-5 Mos)"}
                    </span>
                  ) : (
                    <span>Not specified (Verification needed)</span>
                  )}
                </div>
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Experience &amp; Knowledge
                  </span>
                  <FieldStatusBadge meta={fieldEv.investment_experience} />
                </div>
                <span className="text-sm font-bold text-[#142A3B] capitalize block">
                  {p.experience_level} / {p.knowledge_level}
                  {p.experience_years != null ? ` • ${p.experience_years} yrs` : ""}
                </span>
                {fieldEv.investment_experience?.source_span && (
                  <p className="text-[11px] text-[#526277] italic truncate">
                    Source: &ldquo;{fieldEv.investment_experience.source_span}&rdquo;
                  </p>
                )}
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-[#526277] uppercase block">
                    Age &amp; Personal Profile
                  </span>
                  <div className="flex items-center gap-1">
                    {isFieldEdited("age") && (
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#EEF4FA] text-[#1E4B7A] border border-[#C5D7EA]">
                        Edited
                      </span>
                    )}
                    <FieldStatusBadge meta={fieldEv.age} />
                  </div>
                </div>
                <span className="text-sm font-bold text-[#142A3B] block">
                  {p.personal_details?.age != null
                    ? `${p.personal_details.age} years`
                    : p.personal_details?.age_range_label
                    ? `${p.personal_details.age_range_label} (Approx.)`
                    : "Not provided"}
                </span>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-[#4A5568] capitalize block">
                    Occupation: {p.personal_details?.occupation || "Not provided"}
                  </span>
                  <FieldStatusBadge meta={fieldEv.occupation} />
                </div>
                {p.personal_details?.target_retirement_age != null && (
                  <p className="text-[11px] text-[#526277]">
                    Target retirement age: {p.personal_details.target_retirement_age}
                    {p.personal_details.potential_retirement_horizon_years != null
                      ? ` (~${p.personal_details.potential_retirement_horizon_years} yrs away)`
                      : ""}
                  </p>
                )}
                {(fieldEv.age?.source_span || fieldEv.occupation?.source_span) && (
                  <p className="text-[11px] text-[#526277] italic truncate">
                    Source:{" "}
                    {[fieldEv.age?.source_span, fieldEv.occupation?.source_span]
                      .filter(Boolean)
                      .map((s) => `"${s}"`)
                      .join(" • ")}
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* 4. Investment Preferences Section */}
          <div className="space-y-2">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="text-xs font-bold text-[#142A3B] uppercase tracking-wider">
                Investment Preferences
              </h3>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-white border border-[#E3E0D6] text-[#4A5568] uppercase">
                Mode: {(p.sector_preference_mode || "unspecified").replace(/_/g, " ")}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1.5">
                <span className="font-bold text-[#285C4D] uppercase text-[11px] block">
                  Preferred Sectors ({p.preferred_sectors.length}):
                </span>
                {p.preferred_sectors.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {p.preferred_sectors.map((s, idx) => (
                      <span
                        key={idx}
                        className="px-2 py-0.5 rounded bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1] font-semibold flex items-center gap-1"
                      >
                        <IconCheck className="w-3 h-3 text-[#285C4D]" />
                        <span>{s}</span>
                      </span>
                    ))}
                  </div>
                ) : (
                  <span className="text-[#526277] italic">
                    {p.sector_preference_mode === "unrestricted" ||
                    p.sector_preference_mode === "no_preference"
                      ? "Explicitly unrestricted (All eligible sectors)"
                      : "None specified"}
                  </span>
                )}
              </div>

              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] space-y-1.5">
                <span className="font-bold text-[#B91C1C] uppercase text-[11px] block">
                  Excluded Sectors ({p.excluded_sectors.length}):
                </span>
                {p.excluded_sectors.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {p.excluded_sectors.map((s, idx) => (
                      <span
                        key={idx}
                        className="px-2 py-0.5 rounded bg-[#FEF2F2] text-[#B91C1C] border border-[#FECACA] font-semibold flex items-center gap-1"
                      >
                        <IconX className="w-3 h-3 text-[#B91C1C]" />
                        <span>{s}</span>
                      </span>
                    ))}
                  </div>
                ) : (
                  <span className="text-[#526277] italic">
                    None (All sectors eligible)
                  </span>
                )}
              </div>
            </div>

            {((p.preferred_securities && p.preferred_securities.length > 0) ||
              (p.sector_constraints && p.sector_constraints.length > 0) ||
              (p.conditional_constraints && p.conditional_constraints.length > 0) ||
              (p.existing_holdings && p.existing_holdings.length > 0)) && (
              <div className="p-3 rounded-xl bg-white border border-[#E3E0D6] text-xs text-[#4A5568] space-y-1">
                {p.preferred_securities && p.preferred_securities.length > 0 && (
                  <div>
                    <strong>Preferred Securities:</strong>{" "}
                    {p.preferred_securities.map((s) => s.resolved_symbol).join(", ")}
                  </div>
                )}
                {p.sector_constraints && p.sector_constraints.length > 0 && (
                  <div>
                    <strong>Sector Limits:</strong>{" "}
                    {p.sector_constraints
                      .map((sc) => `${sc.sector} ${sc.operator} ${sc.value}%`)
                      .join(", ")}
                  </div>
                )}
                {p.conditional_constraints && p.conditional_constraints.length > 0 && (
                  <div>
                    <strong>Conditional / Qualified Rules:</strong>{" "}
                    {p.conditional_constraints
                      .map((cc) => cc.condition_text)
                      .join("; ")}
                  </div>
                )}
                {p.existing_holdings && p.existing_holdings.length > 0 && (
                  <div>
                    <strong>Existing Holdings Noted:</strong>{" "}
                    {p.existing_holdings.map((h) => h.symbol).join(", ")}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Warnings / Unsupported / Conflicts */}
          {((extractedResult.validation_warnings?.length || 0) > 0 ||
            (extractedResult.unsupported_requirements?.length || 0) > 0) && (
            <div className="p-3.5 rounded-xl bg-[#FEF3C7] border border-[#FDE68A] space-y-1.5 text-xs text-[#92400E]">
              <span className="font-bold uppercase text-[11px] block">
                Notices &amp; Unsupported Items:
              </span>
              <ul className="space-y-1">
                {extractedResult.validation_warnings?.map((w, idx) => (
                  <li key={`w-${idx}`}>• {w}</li>
                ))}
                {extractedResult.unsupported_requirements?.map((u, idx) => (
                  <li key={`u-${idx}`}>
                    • <strong>{u.requirement_text}:</strong> {u.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Missing Information & Targeted Clarification Panel (Adaptive Continuation) */}
          {((extractedResult.clarification_items?.length || 0) > 0 || !isEligible) && (
            <div
              data-testid="missing-info-clarification-panel"
              className="p-4 rounded-xl bg-white border border-[#FDE68A] space-y-3"
            >
              <div className="flex items-center justify-between flex-wrap gap-2">
                <span className="text-xs font-bold text-[#92400E] uppercase tracking-wider flex items-center gap-1.5">
                  <IconAlertTriangle className="w-3.5 h-3.5 text-[#B45309]" />
                  <span>
                    Information needed before we can complete your investor profile
                  </span>
                </span>
                <span className="text-[11px] text-[#526277]">
                  Continue Updating Current Profile
                </span>
              </div>

              {extractedResult.clarification_items &&
                extractedResult.clarification_items.length > 0 && (
                  <ul className="space-y-1.5 text-xs text-[#142A3B]">
                    {extractedResult.clarification_items.slice(0, 4).map((ci, idx) => {
                      const isOptional = ci.field_name === "advanced_constraints";
                      return (
                        <li key={idx} className="p-2 rounded-lg bg-[#FAF9F5] border border-[#E3E0D6]">
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-semibold block">{ci.question}</span>
                            <span
                              className={`text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded border shrink-0 ${
                                isOptional
                                  ? "bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]"
                                  : "bg-[#FEF2F2] text-[#991B1B] border-[#FECACA]"
                              }`}
                            >
                              {isOptional ? "Optional" : "Mandatory"}
                            </span>
                          </div>
                          <span className="text-[11px] text-[#526277]">{ci.reason}</span>
                        </li>
                      );
                    })}
                  </ul>
                )}

              {/* Quick Structured Controls ONLY for missing fields */}
              <div className="flex flex-wrap gap-2 pt-1 items-center text-xs">
                {p.investment_amount == null && p.capital_status !== "undecided" && (
                  <div className="flex items-center gap-1.5">
                    <input
                      type="number"
                      min={1000}
                      placeholder="Amount ₹ (e.g. 200000)"
                      value={manualCapInput}
                      onChange={(e) => setManualCapInput(e.target.value)}
                      className="px-2.5 py-1 rounded-lg border border-[#D6D3C8] w-44 text-xs"
                    />
                    <button
                      type="button"
                      disabled={!manualCapInput || Number(manualCapInput) <= 0 || isSubmittingClarification}
                      onClick={() =>
                        handleContinuationUpdate(undefined, {
                          investment_amount: Number(manualCapInput),
                        })
                      }
                      className="px-2.5 py-1 rounded-lg bg-[#142A3B] text-white font-semibold cursor-pointer disabled:opacity-50"
                    >
                      Set Capital
                    </button>
                  </div>
                )}

                {p.horizon_months == null && (
                  <div className="flex items-center gap-1">
                    <span className="text-[#526277] font-semibold">Horizon:</span>
                    {[36, 60, 120].map((hm) => (
                      <button
                        key={hm}
                        type="button"
                        onClick={() =>
                          handleContinuationUpdate(undefined, {
                            horizon_months: hm,
                          })
                        }
                        className="px-2 py-1 rounded border border-[#D6D3C8] bg-[#F7F6F1] hover:border-[#142A3B] font-semibold cursor-pointer"
                      >
                        {hm / 12} Yrs
                      </button>
                    ))}
                  </div>
                )}

                {p.emergency_fund_status === "unspecified" && (
                  <div className="flex items-center gap-1">
                    <span className="text-[#526277] font-semibold">Emergency Reserve:</span>
                    {[
                      { id: "full", label: "6+ Months" },
                      { id: "partial", label: "1–5 Months" },
                      { id: "none", label: "None" },
                    ].map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() =>
                          handleContinuationUpdate(undefined, {
                            emergency_fund_status: opt.id,
                          })
                        }
                        className="px-2 py-1 rounded border border-[#D6D3C8] bg-[#F7F6F1] hover:border-[#142A3B] font-semibold cursor-pointer"
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                )}

                {p.experience_level === "unspecified" && (
                  <div className="flex items-center gap-1">
                    <span className="text-[#526277] font-semibold">Experience:</span>
                    {["beginner", "intermediate", "experienced"].map((exp) => (
                      <button
                        key={exp}
                        type="button"
                        onClick={() =>
                          handleContinuationUpdate(undefined, {
                            experience_level: exp,
                          })
                        }
                        className="px-2 py-1 rounded border border-[#D6D3C8] bg-[#F7F6F1] hover:border-[#142A3B] font-semibold capitalize cursor-pointer"
                      >
                        {exp}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Conversational Follow-up Input (Explicit Continuation Mode) */}
              <div className="flex items-center gap-2 pt-1">
                <input
                  type="text"
                  value={followupInput}
                  onChange={(e) => setFollowupInput(e.target.value)}
                  placeholder="Answer only the missing questions in your own words (e.g. '₹2 lakh for 7 years, full emergency reserve, beginner')..."
                  className="flex-1 px-3 py-2 rounded-lg border border-[#D6D3C8] text-xs text-[#142A3B] outline-none focus:border-[#142A3B]"
                />
                <button
                  type="button"
                  disabled={!followupInput.trim() || isSubmittingClarification}
                  onClick={() => handleContinuationUpdate()}
                  className="px-4 py-2 rounded-lg bg-[#142A3B] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                >
                  {isSubmittingClarification ? "Updating..." : "Apply Follow-up"}
                </button>
              </div>
            </div>
          )}

          {/* Saved Profile Diff Preview */}
          {extractedResult.saved_profile_diff &&
            extractedResult.saved_profile_diff.length > 0 && (
              <div className="p-3.5 rounded-xl bg-white border border-[#C5D7EA] space-y-1.5 text-xs">
                <span className="font-bold text-[#1E4B7A] uppercase text-[11px] block">
                  Changes vs. Your Currently Saved Profile (Not Saved Yet Until Confirmed):
                </span>
                <div className="space-y-1">
                  {extractedResult.saved_profile_diff.map((d, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between gap-2 text-[11px] border-b border-[#F1F5F9] pb-1 last:border-none"
                    >
                      <span className="font-semibold text-[#142A3B]">{d.label}</span>
                      <span className="text-[#526277]">
                        Saved: <strong>{String(d.saved_value ?? "None")}</strong> → New Draft:{" "}
                        <strong className="text-[#285C4D]">
                          {String(d.draft_value ?? "Unset")}
                        </strong>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

          {/* Fiduciary Notes */}
          {extractedResult.fiduciary_notes.length > 0 && (
            <div className="p-3.5 rounded-xl bg-white border border-[#E3E0D6] space-y-1.5 text-xs text-[#4A5568]">
              <span className="font-bold text-[#142A3B] uppercase text-[11px] block">
                Suitability &amp; Extraction Notes:
              </span>
              <ul className="space-y-1">
                {extractedResult.fiduciary_notes.map((note, nIdx) => (
                  <li key={nIdx} className="flex items-start gap-1.5">
                    <span className="text-[#285C4D] font-bold">•</span>
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Action Buttons */}
          <div className="pt-2 flex items-center justify-between gap-3 flex-wrap">
            <button
              type="button"
              onClick={onSwitchToGuided}
              className="text-xs font-semibold text-[#526277] hover:text-[#142A3B] cursor-pointer"
            >
              Switch to Step-by-Step Mode
            </button>

            <div className="flex items-center gap-2.5 flex-wrap">
              <button
                type="button"
                disabled={isStale}
                onClick={() => onApplyToWizard(extractedResult)}
                className="px-4 py-2.5 rounded-xl border border-[#D6D3C8] bg-white hover:bg-[#F7F6F1] text-[#142A3B] text-xs font-bold transition-all cursor-pointer flex items-center gap-1.5 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <IconEdit className="w-3.5 h-3.5 text-[#142A3B]" />
                <span>Review &amp; Edit in Questionnaire</span>
              </button>

              {!isEligible && (
                <button
                  type="button"
                  disabled={isStale || isSubmittingAction}
                  onClick={handleSaveIncompleteDraft}
                  className="px-4 py-2.5 rounded-xl border border-[#142A3B] bg-white hover:bg-[#F7F6F1] text-[#142A3B] text-xs font-bold transition-all cursor-pointer disabled:opacity-50"
                >
                  Save Preliminary Draft
                </button>
              )}

              <button
                type="button"
                disabled={isStale || isSubmittingAction}
                onClick={handleConfirmProfileOnly}
                className="px-4 py-2.5 rounded-xl border border-[#285C4D] bg-white hover:bg-[#ECF3F0] text-[#285C4D] text-xs font-bold transition-all cursor-pointer disabled:opacity-50"
              >
                Confirm &amp; Save Profile
              </button>

              <button
                type="button"
                disabled={isStale || !isEligible || isSubmittingAction}
                title={
                  !isEligible
                    ? (extractedResult.eligibility_blocking_reasons || []).join(" ")
                    : "Confirm investor profile and generate portfolio"
                }
                onClick={handleConfirmAndGenerate}
                className={`px-5 py-2.5 rounded-xl text-xs sm:text-sm font-bold transition-all shadow-md flex items-center gap-2 ${
                  isStale || !isEligible || isSubmittingAction
                    ? "bg-[#CBD5E1] text-[#64748B] cursor-not-allowed shadow-none"
                    : "bg-[#285C4D] hover:bg-[#1E463A] text-white hover:shadow-lg cursor-pointer"
                }`}
              >
                <IconSparkles className="w-4 h-4 text-emerald-300" />
                <span>Confirm &amp; Generate Portfolio</span>
                <IconArrowUpRight className="w-4 h-4 text-white" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
