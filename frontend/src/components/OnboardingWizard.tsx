"use client";

/**
 * Six-step guided investor onboarding wizard plus optional natural-language profiling mode.
 * Computes SEBI-aligned fiduciary risk scores, gathers sector preferences, and emits final generation config.
 */
import React, { useState, useMemo } from "react";
import { BRAND, formatINR } from "../lib/brand";
import {
  RiskQuestion,
  RiskAssessment,
  UserProfile,
  createGoal,
  updateProfile,
  submitRiskAssessment,
  ProfileNLPExtractResponse,
  getAuthToken,
} from "../lib/api";
import { NLPOnboardingSection } from "./NLPOnboardingSection";
import {
  getDisplayOptionLabel,
  getDisplayQuestionText,
  getQuestionGuidance,
  type ExperienceTier,
} from "../lib/questionnaireGuidance";
import {
  IconShield,
  IconCheck,
  IconArrowUpRight,
  IconSparkles,
  IconFileText,
  IconLightbulb,
  IconX,
  IconTrendingUp,
  IconSun,
  IconAcademicCap,
} from "./icons";

export interface OnboardingConfig {
  portfolioName: string;
  investmentAmount: number;
  horizonMonths: number;
  excludedSectors: string[];
  preferredSectors?: string[];
  includedSectorsOnly?: string[];
  sectorPreferenceMode?: string;
  excludedInstruments?: string[];
  maxStockWeight: number;
  maxSectorWeight: number;
  minStocksCount?: number;
  portfolioStyle?: "focused" | "balanced" | "broad";
  userPrompt: string;
  experienceLevel: string;
  knowledgeLevel: string;
  goalType: string;
  goalName: string;
  targetCorpus: number;
  riskCategory: string;
  riskAssessmentId?: string;
  nlpDraftId?: string;
  selectedAnswers: Record<string, string>;
}

interface OnboardingWizardProps {
  questions: RiskQuestion[];
  existingAssessment: RiskAssessment | null;
  profile: UserProfile | null;
  onComplete: (config: OnboardingConfig) => void;
  onCancel: () => void;
  onRequireAuth?: () => void;
  loading: boolean;
  generationStage: string;
}

/** Walks investors through goals, capital, horizon, risk profiling, and sector exclusions before portfolio creation. */
export function OnboardingWizard({
  questions,
  existingAssessment,
  profile,
  onComplete,
  onCancel,
  onRequireAuth,
  loading,
  generationStage,
}: OnboardingWizardProps) {
  const [currentStep, setCurrentStep] = useState<number>(1);
  const totalSteps = 6;

  // Step 1: About You (single unified experience selector also drives knowledge & Q4)
  const [experience, setExperience] = useState<string>(
    profile?.investment_experience || "beginner"
  );
  const [knowledge, setKnowledge] = useState<string>(
    profile?.investment_knowledge_level || "basic"
  );
  const [mobileNumber, setMobileNumber] = useState<string>(
    profile?.mobile_number || ""
  );

  // Step 2: Financial Goals
  const [goalType, setGoalType] = useState<string>("wealth_creation");
  const [goalName, setGoalName] = useState<string>("Long-Term Wealth 2030");
  const [targetCorpus, setTargetCorpus] = useState<number>(1000000);

  // Step 3: Capital & Horizon
  const [capital, setCapital] = useState<number>(250000);
  const [horizonMonths, setHorizonMonths] = useState<number>(60);

  // Step 4: Risk Assessment (never fake "moderate" before all mandatory questions are answered)
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [reuseSavedAssessment, setReuseSavedAssessment] = useState<boolean>(false);
  const [validationError, setValidationError] = useState<string>("");
  const [calculatedRisk, setCalculatedRisk] = useState<string>("");

  // Step 5: Preferences & Exclusions
  const [excludedSectors, setExcludedSectors] = useState<string[]>([]);
  const [preferredSectors, setPreferredSectors] = useState<string[]>([]);
  const [sectorPrefMode, setSectorPrefMode] = useState<"soft_prefer" | "include_only">("soft_prefer");
  const [excludedSymbolsText, setExcludedSymbolsText] = useState<string>("");
  const maxStockWeight = 25.0;
  const maxSectorWeight = 40.0;

  // Natural Language AI Mode State
  const [wizardMode, setWizardMode] = useState<"guided" | "natural_language">("guided");
  const [isSubmittingFinal, setIsSubmittingFinal] = useState<boolean>(false);
  const isSubmittingFinalRef = React.useRef<boolean>(false);

  /** Copies validated fields from an NLP extraction response into the guided wizard's form state. */
  const handleApplyNLPToWizard = (extractedNLPResult: ProfileNLPExtractResponse) => {
    const p = extractedNLPResult.extracted_profile;
    if (p.investment_amount != null && p.investment_amount > 0) {
      setCapital(p.investment_amount);
    }
    if (p.horizon_months != null && p.horizon_months > 0) {
      setHorizonMonths(p.horizon_months);
    }
    if (p.risk_category && p.risk_category !== "unassessed") {
      setCalculatedRisk(p.risk_category);
    }
    if (p.experience_level && p.experience_level !== "unspecified") {
      setExperience(p.experience_level);
    }
    if (p.knowledge_level && p.knowledge_level !== "unspecified") {
      setKnowledge(p.knowledge_level);
    }
    if (p.goal_type) {
      setGoalType(p.goal_type);
    }
    if (p.goal_name) {
      setGoalName(p.goal_name);
    }
    if (p.target_corpus != null && p.target_corpus > 0) {
      setTargetCorpus(p.target_corpus);
    }
    setExcludedSectors(p.excluded_sectors || []);
    setPreferredSectors(p.preferred_sectors || []);
    setSectorPrefMode(
      p.sector_preference_mode === "include_only" ? "include_only" : "soft_prefer"
    );
    const exclSyms = Array.isArray(p.excluded_securities)
      ? p.excluded_securities
          .map((s) => (typeof s === "string" ? s : s.resolved_symbol || ""))
          .filter(Boolean)
      : [];
    setExcludedSymbolsText(exclSyms.join(", "));
    setReuseSavedAssessment(false);
    setValidationError("");

    // Replace questionnaire answers cleanly rather than keeping stale answers from previous drafts
    const newAns: Record<string, string> = {};
    if (extractedNLPResult.resolved_questionnaire_answers) {
      extractedNLPResult.resolved_questionnaire_answers.forEach((ra) => {
        newAns[ra.question_id] = ra.selected_option_id;
      });
    }
    setAnswers(newAns);

    setWizardMode("guided");
    setCurrentStep(1);
    if (typeof window !== "undefined") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  const handleConfirmAndGenerateFromNLP = async (
    extractedNLPResult: ProfileNLPExtractResponse,
  ) => {
    if (!getAuthToken()) {
      onRequireAuth?.();
      return;
    }
    const p = extractedNLPResult.extracted_profile;
    if (!extractedNLPResult.eligible_for_portfolio_generation || p.investment_amount == null || p.horizon_months == null || p.risk_category === "unassessed") {
      return;
    }

    const safeExp = ["beginner", "intermediate", "experienced"].includes(p.experience_level)
      ? p.experience_level
      : "beginner";
    const safeKnow = ["basic", "intermediate", "advanced"].includes(p.knowledge_level)
      ? p.knowledge_level
      : "basic";

    const alreadyConfirmed = Boolean(extractedNLPResult.draft_confirmed);
    let savedAssessmentId: string | undefined =
      extractedNLPResult.saved_risk_assessment_id || undefined;

    if (!alreadyConfirmed) {
      if (p.goal_name && p.goal_type && p.target_corpus != null) {
        try {
          await createGoal({
            goal_name: p.goal_name,
            goal_type: p.goal_type,
            target_amount: p.target_corpus,
          });
        } catch {
          // Non-blocking
        }
      }

      if (extractedNLPResult.resolved_questionnaire_answers && extractedNLPResult.resolved_questionnaire_answers.length > 0) {
        try {
          const payload = extractedNLPResult.resolved_questionnaire_answers.map((ra) => ({
            question_id: ra.question_id,
            selected_option_id: ra.selected_option_id,
          }));
          const newAssessment = await submitRiskAssessment(payload);
          savedAssessmentId = newAssessment.risk_assessment_id;
        } catch (err) {
          setValidationError(
            err instanceof Error
              ? `Could not save risk assessment: ${err.message}`
              : "Could not save risk assessment. Please review and try again."
          );
          return;
        }
      }

      try {
        await updateProfile({
          investment_experience: safeExp,
          investment_knowledge_level: safeKnow,
        });
      } catch {
        // Non-blocking
      }
    }

    const ansMap: Record<string, string> = {};
    if (extractedNLPResult.resolved_questionnaire_answers) {
      extractedNLPResult.resolved_questionnaire_answers.forEach((ra) => {
        ansMap[ra.question_id] = ra.selected_option_id;
      });
    }

    const prefSectors = extractedNLPResult.sector_preferences?.include_sectors || p.preferred_sectors || [];
    const prefMode = extractedNLPResult.sector_preferences?.sector_preference_mode || undefined;
    const rawExclSecs = ((p as unknown as { excluded_securities?: Array<string | { resolved_symbol?: string; isin?: string }> }).excluded_securities || [])
      .map((s) => (typeof s === "string" ? s : s.resolved_symbol || s.isin || ""))
      .filter(Boolean);

    const config: OnboardingConfig = {
      portfolioName: p.portfolio_name || "Personalized Equity Portfolio",
      investmentAmount: p.investment_amount,
      horizonMonths: p.horizon_months,
      excludedSectors: p.excluded_sectors || [],
      preferredSectors: prefMode === "include_only" ? [] : prefSectors,
      includedSectorsOnly: prefMode === "include_only" ? prefSectors : [],
      sectorPreferenceMode: prefMode,
      excludedInstruments: rawExclSecs,
      maxStockWeight: maxStockWeight,
      maxSectorWeight: maxSectorWeight,
      userPrompt: p.user_prompt,
      experienceLevel: safeExp,
      knowledgeLevel: safeKnow,
      goalType: p.goal_type || "wealth_creation",
      goalName: p.goal_name || "Personalized Equity Goal",
      targetCorpus: p.target_corpus ?? p.investment_amount * 2,
      riskCategory: p.risk_category,
      riskAssessmentId: savedAssessmentId,
      nlpDraftId: extractedNLPResult.draft_id || undefined,
      selectedAnswers: ansMap,
    };

    onComplete(config);
  };

  // Synchronize Q1 (from Step 3 horizon) and Q4 (from Step 1 knowledge) without effect cascading
  const resolvedAnswers = useMemo(() => {
    if (!questions || questions.length === 0) return answers;
    const next: Record<string, string> = { ...answers };
    const horizonQ = questions.find((q) => q.question_code === "INVESTMENT_HORIZON");
    if (horizonQ && !next[horizonQ.question_id]) {
      const targetCode =
        horizonMonths < 12
          ? "HORIZON_LESS_1YR"
          : horizonMonths <= 36
          ? "HORIZON_1_3YR"
          : horizonMonths <= 60
          ? "HORIZON_3_5YR"
          : "HORIZON_5PLUS";
      const targetOpt = horizonQ.options.find((o) => o.option_code === targetCode);
      if (targetOpt) {
        next[horizonQ.question_id] = targetOpt.option_id;
      }
    }
    const knowQ = questions.find((q) => q.question_code === "INVESTMENT_KNOWLEDGE");
    if (knowQ && !next[knowQ.question_id]) {
      const codeMap: Record<string, string> = {
        basic: "EXP_NONE",
        intermediate: "EXP_MUTUAL_FUNDS",
        advanced: "EXP_DIRECT_EQUITY",
      };
      const targetOpt = knowQ.options.find((o) => o.option_code === codeMap[knowledge]);
      if (targetOpt) {
        next[knowQ.question_id] = targetOpt.option_id;
      }
    }
    return next;
  }, [questions, knowledge, horizonMonths, answers]);

  // Compute unanswered mandatory risk questions for strict Step 4 & final submit enforcement
  const requiredQuestions = useMemo(
    () => questions.filter((q) => q.is_required !== false),
    [questions]
  );
  const unansweredRequiredQuestions = useMemo(
    () => requiredQuestions.filter((q) => !resolvedAnswers[q.question_id]),
    [requiredQuestions, resolvedAnswers]
  );
  const isStep3Valid = capital >= 10000 && horizonMonths > 0 && horizonMonths <= 360;
  const isStep4Valid =
    questions.length === 0
      ? Boolean(calculatedRisk)
      : reuseSavedAssessment && Boolean(existingAssessment)
      ? true
      : unansweredRequiredQuestions.length === 0;
  const canProceedFromCurrentStep =
    currentStep === 3 ? isStep3Valid : currentStep === 4 ? isStep4Valid : true;

  // Helper for step progression (blocks advancing past incomplete mandatory steps)
  const handleNext = () => {
    if (currentStep === 3 && !isStep3Valid) {
      setValidationError(
        "Please enter an investment capital of at least ₹10,000 and a valid horizon (1–360 months)."
      );
      return;
    }
    if (currentStep === 4 && !isStep4Valid) {
      setValidationError(
        `Please answer all ${requiredQuestions.length} mandatory risk questions (${unansweredRequiredQuestions.length} remaining)${
          existingAssessment ? ' or click "Use saved assessment"' : ""
        } before continuing.`
      );
      return;
    }
    setValidationError("");
    if (currentStep < totalSteps) {
      setCurrentStep(currentStep + 1);
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    }
  };

  /** Navigates to the previous wizard step and smoothly scrolls back to the top of the viewport. */
  const handleBack = () => {
    if (currentStep > 1) {
      setCurrentStep(currentStep - 1);
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    }
  };

  // Fiduciary Risk Calculation engine matching SEBI IA Master Circular suitability rules
  const computeFiduciaryRiskCategory = (currentAnswers: Record<string, string>): string => {
    let totalWeightedScore = 0;
    let totalWeight = 0;
    let capacitySum = 0;
    let capacityWeight = 0;
    let toleranceSum = 0;
    let toleranceWeight = 0;
    let zeroEmergencyFund = false;
    let shortHorizon = false;
    let beginnerKnowledge = false;

    questions.forEach((q, idx) => {
      const selectedOptId = currentAnswers[q.question_id];
      if (!selectedOptId) return;
      const opt = q.options.find((o) => o.option_id === selectedOptId);
      if (!opt || typeof opt.score !== "number") return;

      const qCode = (q.question_code || "").toLowerCase();
      const cfg = q.scoring_config || {};
      let category = cfg.category;
      let weight = cfg.weight;

      if (!category) {
        if (qCode.includes("horizon") || idx === 0) category = "capacity";
        else if (qCode.includes("emergency") || idx === 4) category = "capacity";
        else if (qCode.includes("knowledge") || idx === 3) category = "knowledge";
        else category = "tolerance";
      }

      if (typeof weight !== "number") {
        if (idx === 0) weight = 0.20;
        else if (idx === 1) weight = 0.25;
        else if (idx === 2) weight = 0.25;
        else if (idx === 3) weight = 0.15;
        else if (idx === 4) weight = 0.15;
        else weight = 0.20;
      }

      const score = opt.score;

      // Fiduciary triggers
      if ((qCode.includes("emergency") || idx === 4) && score <= 25) {
        zeroEmergencyFund = true;
      }
      if ((qCode.includes("horizon") || idx === 0) && score <= 25) {
        shortHorizon = true;
      }
      if ((qCode.includes("knowledge") || idx === 3) && score <= 25) {
        beginnerKnowledge = true;
      }

      totalWeightedScore += score * weight;
      totalWeight += weight;

      if (category === "capacity") {
        capacitySum += score * weight;
        capacityWeight += weight;
      } else if (category === "tolerance") {
        toleranceSum += score * weight;
        toleranceWeight += weight;
      }
    });

    if (totalWeight === 0) {
      return existingAssessment?.risk_category || "moderate";
    }

    const overallScore = totalWeightedScore / totalWeight;
    const tolScore = toleranceWeight > 0 ? toleranceSum / toleranceWeight : overallScore;
    const capScore = capacityWeight > 0 ? capacitySum / capacityWeight : overallScore;

    // Converts the questionnaire score into its corresponding SEBI-aligned risk category.
    const scoreToCat = (score: number): string => {
      if (score < 35.0) return "very_conservative";
      if (score < 50.0) return "conservative";
      if (score < 70.0) return "moderate";
      if (score < 85.0) return "growth";
      return "aggressive";
    };

    const CATEGORY_RANKS: Record<string, number> = {
      very_conservative: 1,
      conservative: 2,
      moderate: 3,
      growth: 4,
      aggressive: 5,
    };
    const RANK_TO_CAT: Record<number, string> = {
      1: "very_conservative",
      2: "conservative",
      3: "moderate",
      4: "growth",
      5: "aggressive",
    };

    let tolRank = CATEGORY_RANKS[scoreToCat(tolScore)] || 3;
    let capRank = CATEGORY_RANKS[scoreToCat(capScore)] || 3;

    // SEBI Fiduciary Constraint 1: Zero emergency fund strictly caps loss capacity to Conservative (Rank 2)
    if (zeroEmergencyFund) {
      capRank = Math.min(capRank, 2);
    }
    // SEBI Fiduciary Constraint 2: Investment horizon < 1 year strictly caps loss capacity to Conservative (Rank 2)
    if (shortHorizon) {
      capRank = Math.min(capRank, 2);
    }
    // SEBI Fiduciary Constraint 3: Beginner with no equity knowledge cannot be Aggressive (caps tolerance at Moderate, Rank 3)
    if (beginnerKnowledge) {
      tolRank = Math.min(tolRank, 3);
    }

    // SEBI Fiduciary Rule: Actionable risk posture cannot exceed financial loss capacity
    const finalRank = Math.min(tolRank, capRank);
    return RANK_TO_CAT[finalRank] || "moderate";
  };

  /** Records a questionnaire option choice, syncs knowledge level if applicable, and recalculates risk tier. */
  const handleSelectAnswer = (questionId: string, optionId: string) => {
    const updated = { ...resolvedAnswers, [questionId]: optionId };
    setAnswers(updated);
    setReuseSavedAssessment(false);
    setValidationError("");

    // Sync knowledge level (Q4) and horizon months (Q1) bidirectionally so users never face contradictions
    const q = questions.find((item) => item.question_id === questionId);
    if (q && q.question_code === "INVESTMENT_KNOWLEDGE") {
      const opt = q.options.find((o) => o.option_id === optionId);
      if (opt) {
        if (opt.option_code === "EXP_NONE" || opt.score <= 30) {
          setKnowledge("basic");
        } else if (opt.option_code === "EXP_MUTUAL_FUNDS" || opt.score <= 65) {
          setKnowledge("intermediate");
        } else {
          setKnowledge("advanced");
        }
      }
    } else if (q && q.question_code === "INVESTMENT_HORIZON") {
      const opt = q.options.find((o) => o.option_id === optionId);
      if (opt) {
        const monthsMap: Record<string, number> = {
          HORIZON_LESS_1YR: 9,
          HORIZON_1_3YR: 36,
          HORIZON_3_5YR: 60,
          HORIZON_5PLUS: 84,
        };
        if (monthsMap[opt.option_code]) {
          setHorizonMonths(monthsMap[opt.option_code]);
        }
      }
    }

    // Only surface a computed risk tier once ALL mandatory questions are answered
    const allReqAnswered =
      requiredQuestions.length > 0 &&
      requiredQuestions.every((rq) => Boolean(updated[rq.question_id]));
    setCalculatedRisk(allReqAnswered ? computeFiduciaryRiskCategory(updated) : "");
  };

  /** Toggles a sector in the exclusion list and removes it from preferred sectors if newly excluded. */
  const toggleSectorExclusion = (sector: string) => {
    if (excludedSectors.includes(sector)) {
      setExcludedSectors(excludedSectors.filter((s) => s !== sector));
    } else {
      setExcludedSectors([...excludedSectors, sector]);
      setPreferredSectors(preferredSectors.filter((s) => s !== sector));
    }
  };

  /** Toggles a sector in the preferred list and removes it from excluded sectors if newly preferred. */
  const togglePreferredSector = (sector: string) => {
    if (preferredSectors.includes(sector)) {
      setPreferredSectors(preferredSectors.filter((s) => s !== sector));
    } else {
      setPreferredSectors([...preferredSectors, sector]);
      setExcludedSectors(excludedSectors.filter((s) => s !== sector));
    }
  };

  // Parses comma-separated excluded stock tickers entered by the user in Step 5.
  const parsedExcludedSymbols = useMemo(
    () =>
      excludedSymbolsText
        .split(/[\s,;]+/)
        .map((t) => t.trim().toUpperCase())
        .filter((t) => /^[A-Z0-9&-]{1,20}$/.test(t)),
    [excludedSymbolsText]
  );

  /** Verifies authentication, persists profile/goal/risk updates best-effort, and launches portfolio generation. */
  const handleFinalSubmit = async () => {
    if (isSubmittingFinalRef.current || loading) return;
    // Require explicit authentication before persisting or generating a portfolio
    if (!getAuthToken()) {
      onRequireAuth?.();
      return;
    }

    // Strict mandatory validation — never silently fall back to "moderate"
    if (!isStep3Valid) {
      setCurrentStep(3);
      setValidationError(
        "Please enter an investment capital of at least ₹10,000 and a valid horizon (1–360 months)."
      );
      return;
    }
    if (!isStep4Valid) {
      setCurrentStep(4);
      setValidationError(
        `Please answer all ${requiredQuestions.length} mandatory risk questions (${unansweredRequiredQuestions.length} remaining)${
          existingAssessment ? ' or click "Use saved assessment"' : ""
        } before generating your portfolio.`
      );
      return;
    }
    setValidationError("");
    isSubmittingFinalRef.current = true;
    setIsSubmittingFinal(true);

    try {
      // Optionally persist goal and profile changes in background
      try {
        const validExperiences = ["beginner", "intermediate", "experienced"];
        const validKnowledge = ["basic", "intermediate", "advanced"];
        const cleanExp = validExperiences.includes(experience) ? experience : "beginner";
        const cleanKnow = validKnowledge.includes(knowledge) ? knowledge : "basic";

        await updateProfile({
          investment_experience: cleanExp,
          investment_knowledge_level: cleanKnow,
          ...(mobileNumber.trim() ? { mobile_number: mobileNumber.trim() } : {}),
        }).catch((e) => console.warn("Non-blocking profile update notice:", e));

        if (goalName && goalType && targetCorpus > 0) {
          await createGoal({
            goal_name: goalName,
            goal_type: goalType,
            target_amount: targetCorpus,
          }).catch(() => {});
        }
      } catch {
        // Non-blocking persistence
      }

      let savedAssessmentId: string | undefined =
        reuseSavedAssessment && existingAssessment
          ? existingAssessment.risk_assessment_id
          : undefined;
      let effectiveRiskCategory =
        reuseSavedAssessment && existingAssessment
          ? existingAssessment.risk_category
          : calculatedRisk;
      const answeredPairs = Object.entries(resolvedAnswers)
        .filter(([, optId]) => Boolean(optId))
        .map(([qId, optId]) => ({ question_id: qId, selected_option_id: optId }));

      if (!reuseSavedAssessment && answeredPairs.length > 0 && unansweredRequiredQuestions.length === 0) {
        try {
          const saved = await submitRiskAssessment(answeredPairs);
          if (saved && saved.risk_assessment_id) {
            savedAssessmentId = saved.risk_assessment_id;
            effectiveRiskCategory = saved.risk_category || effectiveRiskCategory;
          }
        } catch (err) {
          console.warn("Risk assessment submission error:", err);
          setCurrentStep(4);
          setValidationError("Could not save your risk assessment. Please check all 5 answers and try again.");
          return;
        }
      }

      if (!effectiveRiskCategory) {
        setCurrentStep(4);
        setValidationError("Please complete the mandatory risk assessment before generating your portfolio.");
        return;
      }

      const config: OnboardingConfig = {
        portfolioName: goalName.trim() ? `${goalName.trim()} Portfolio` : "Personalized Equity Portfolio",
        investmentAmount: capital,
        horizonMonths: horizonMonths,
        excludedSectors: excludedSectors,
        preferredSectors: sectorPrefMode === "soft_prefer" ? preferredSectors : [],
        includedSectorsOnly: sectorPrefMode === "include_only" ? preferredSectors : [],
        sectorPreferenceMode: preferredSectors.length > 0 ? sectorPrefMode : undefined,
        excludedInstruments: parsedExcludedSymbols,
        maxStockWeight: maxStockWeight,
        maxSectorWeight: maxSectorWeight,
        userPrompt: `Disciplined Indian equity portfolio designed for ${experience} investor with ${effectiveRiskCategory} risk profile targeting ${goalName || "Wealth Creation"} (${goalType}) with dynamically optimized holdings for capital ₹${capital.toLocaleString("en-IN")}.`,
        experienceLevel: experience,
        knowledgeLevel: knowledge,
        goalType: goalType,
        goalName: goalName.trim() || "Wealth Creation",
        targetCorpus: targetCorpus,
        riskCategory: effectiveRiskCategory,
        riskAssessmentId: savedAssessmentId,
        selectedAnswers: resolvedAnswers,
      };

      onComplete(config);
    } finally {
      isSubmittingFinalRef.current = false;
      setIsSubmittingFinal(false);
    }
  };

  // If currently generating, show the honest multi-stage loader
  if (loading) {
    return (
      <div className="max-w-2xl mx-auto my-12 bg-white rounded-2xl border border-[#E3E0D6] shadow-md p-8 sm:p-10 text-center space-y-6">
        <div className="w-16 h-16 rounded-2xl bg-[#142A3B] text-white flex items-center justify-center font-bold text-2xl mx-auto animate-pulse">
          {BRAND.symbol}
        </div>

        <div className="space-y-2">
          <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
            MATHEMATICAL OPTIMIZATION RUNNING
          </span>
          <h2 className="text-2xl font-editorial text-[#142A3B]">
            Building Your Personalized Portfolio
          </h2>
          <p className="text-xs text-[#526277] max-w-md mx-auto">
            Our fiduciary engine is solving for optimal risk-adjusted weights and calculating whole shares.
          </p>
        </div>

        {/* Dynamic Multi-Stage Message */}
        <div className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] text-xs font-semibold text-[#142A3B] flex items-center justify-center gap-2.5">
          <span className="w-2.5 h-2.5 rounded-full bg-[#285C4D] animate-ping"></span>
          <span>{generationStage || "Analyzing risk tolerance and historical covariance..."}</span>
        </div>

        {/* Stepper Feedback */}
        <div className="space-y-2.5 text-left max-w-sm mx-auto text-xs text-[#4A5568]">
          <div className="flex items-center gap-2">
            <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
            <span>Risk capacity & horizon parameters verified</span>
          </div>
          <div className="flex items-center gap-2">
            <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
            <span>Nifty 50 fundamentals & excluded sectors filtered</span>
          </div>
          <div className="flex items-center gap-2">
            <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
            <span>SLSQP Sharpe ratio solver executing</span>
          </div>
          <div className="flex items-center gap-2">
            <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
            <span>Integer whole-share lot rounding applied</span>
          </div>
          <div className="flex items-center gap-2">
            <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
            <span>Compiling plain-English investment thesis</span>
          </div>
        </div>
      </div>
    );
  }

  const stepTitles = [
    "About You",
    "Your Financial Goal",
    "Capital & Horizon",
    "Risk Assessment",
    "Preferences & Safety",
    "Review & Confirm",
  ];

  return (
    <div className="w-full max-w-4xl 2xl:max-w-5xl mx-auto my-6 sm:my-8 space-y-6">
      {/* Wizard Top Header */}
      <div className="flex items-center justify-between">
        <button
          onClick={onCancel}
          type="button"
          className="text-xs font-semibold text-[#526277] hover:text-[#142A3B] transition-colors cursor-pointer flex items-center gap-1.5"
        >
          <IconX className="w-3.5 h-3.5" />
          <span>Save & Exit</span>
        </button>

        <div className="text-right">
          <span className="text-xs font-bold text-[#142A3B]">
            Step {currentStep} of {totalSteps}: {stepTitles[currentStep - 1]}
          </span>
        </div>
      </div>

      {/* Introductory Section & Mode Chooser */}
      <div className="bg-[#FAF9F5] border border-[#E3E0D6] rounded-2xl p-5 sm:p-6 space-y-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-editorial font-bold text-[#142A3B]">
            Let&apos;s understand your investment goals
          </h1>
          <p className="text-xs sm:text-sm text-[#526277] mt-1">
            Choose how you would like to share your investment requirements.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
          {/* Option 1: Describe your goals to Lucid (Recommended) */}
          <button
            type="button"
            onClick={() => setWizardMode("natural_language")}
            className={`p-4 rounded-xl text-left border transition-all cursor-pointer relative ${
              wizardMode === "natural_language"
                ? "bg-white border-[#142A3B] shadow-sm ring-1 ring-[#142A3B]"
                : "bg-white border-[#E3E0D6] hover:border-[#CBD5E1]"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-bold text-[#142A3B] flex items-center gap-1.5">
                <IconSparkles className="w-4 h-4 text-[#285C4D]" />
                <span>Describe your goals to Lucid</span>
              </span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#ECF3F0] text-[#285C4D] border border-[#C6D8D1]">
                Recommended
              </span>
            </div>
            <p className="text-xs text-[#526277] mt-1.5 leading-relaxed">
              Express your targets, budget, and risk comfort in your own words. Lucid AI extracts everything automatically.
            </p>
          </button>

          {/* Option 2: Answer a few questions */}
          <button
            type="button"
            onClick={() => setWizardMode("guided")}
            className={`p-4 rounded-xl text-left border transition-all cursor-pointer relative ${
              wizardMode === "guided"
                ? "bg-white border-[#142A3B] shadow-sm ring-1 ring-[#142A3B]"
                : "bg-white border-[#E3E0D6] hover:border-[#CBD5E1]"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-bold text-[#142A3B] flex items-center gap-1.5">
                <IconFileText className="w-4 h-4 text-[#285C4D]" />
                <span>Answer a few questions</span>
              </span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                Step-by-Step
              </span>
            </div>
            <p className="text-xs text-[#526277] mt-1.5 leading-relaxed">
              Step-by-step structured questionnaire covering risk tolerance, time horizons, and sector guardrails.
            </p>
          </button>
        </div>
      </div>

      {wizardMode === "natural_language" ? (
        <NLPOnboardingSection
          onApplyToWizard={handleApplyNLPToWizard}
          onConfirmAndGenerate={handleConfirmAndGenerateFromNLP}
          onRequireAuth={onRequireAuth}
          onSwitchToGuided={() => setWizardMode("guided")}
        />
      ) : (
        <>
          {/* Progress Bar */}
          <div className="w-full bg-[#E3E0D6] h-1.5 rounded-full overflow-hidden">
            <div
              className="bg-[#142A3B] h-full transition-all duration-300 rounded-full"
              style={{ width: `${(currentStep / totalSteps) * 100}%` }}
            ></div>
          </div>

          {/* Main Wizard Card */}
          <div className="bg-white rounded-2xl border border-[#E3E0D6] shadow-md p-6 sm:p-8 space-y-8">
        {/* ======================================================= */}
        {/* STAGE 1: ABOUT YOU */}
        {/* ======================================================= */}
        {currentStep === 1 && (
          <div className="space-y-6">
            <div>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                STAGE 1 &bull; INVESTOR PROFILE
              </span>
              <h2 className="text-2xl font-editorial text-[#142A3B] mt-1">
                Tell us about your investment background
              </h2>
              <p className="text-sm text-[#4A5568] mt-1">
                This helps us tailor the recommendations and avoid unnecessary complexity.
              </p>
            </div>

            <div className="space-y-4">
              <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                <span>What is your experience with the Indian stock market?</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#FEF2F2] text-[#991B1B] border border-[#FECACA]">
                  Mandatory
                </span>
              </label>

              <div className="grid grid-cols-1 gap-3">
                {[
                  {
                    id: "beginner",
                    title: "Beginner",
                    desc: "I am new to direct stocks. I want guidance and proven, stable blue-chip companies.",
                    badge: "Guided & Safe",
                  },
                  {
                    id: "intermediate",
                    title: "Intermediate",
                    desc: "I invest in mutual funds or have owned a few stocks. I want a structured portfolio.",
                    badge: "Balanced Strategy",
                  },
                  {
                    id: "experienced",
                    title: "Experienced",
                    desc: "I actively trade or invest in equities and understand company valuations.",
                    badge: "Factor Optimized",
                  },
                ].map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setExperience(item.id);
                      const expToKnow: Record<string, string> = {
                        beginner: "basic",
                        intermediate: "intermediate",
                        experienced: "advanced",
                      };
                      const mappedKnow = expToKnow[item.id] || "basic";
                      setKnowledge(mappedKnow);
                      const knowQ = questions.find((q) => q.question_code === "INVESTMENT_KNOWLEDGE");
                      if (knowQ) {
                        const codeMap: Record<string, string> = {
                          basic: "EXP_NONE",
                          intermediate: "EXP_MUTUAL_FUNDS",
                          advanced: "EXP_DIRECT_EQUITY",
                        };
                        const targetOpt = knowQ.options.find((o) => o.option_code === codeMap[mappedKnow]);
                        if (targetOpt) {
                          handleSelectAnswer(knowQ.question_id, targetOpt.option_id);
                        }
                      }
                    }}
                    className={`p-4 rounded-xl border text-left transition-all cursor-pointer flex items-start justify-between gap-3 ${
                      experience === item.id
                        ? "border-[#142A3B] bg-[#F7F6F1] shadow-xs"
                        : "border-[#E3E0D6] hover:border-[#D6D3C8]"
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-base font-bold text-[#142A3B]">{item.title}</span>
                        <span className="text-xs font-semibold px-2.5 py-0.5 rounded bg-[#EFECE4] text-[#4A5568]">
                          {item.badge}
                        </span>
                      </div>
                      <p className="text-sm text-[#4A5568] mt-1 leading-relaxed">{item.desc}</p>
                    </div>
                    <div
                      className={`w-5 h-5 rounded-full border flex items-center justify-center flex-shrink-0 mt-0.5 ${
                        experience === item.id
                          ? "border-[#142A3B] bg-[#142A3B] text-white"
                          : "border-[#D6D3C8]"
                      }`}
                    >
                      {experience === item.id && <IconCheck className="w-3 h-3 text-white" />}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Mobile Contact Number (Optional) */}
            <div className="p-4 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-light)] space-y-2">
              <label htmlFor="onboarding-mobile" className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)]">
                <span>Mobile Phone Number</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                  Optional
                </span>
              </label>
              <input
                id="onboarding-mobile"
                type="tel"
                autoComplete="tel"
                aria-describedby="onboarding-mobile-hint"
                value={mobileNumber}
                onChange={(e) => setMobileNumber(e.target.value)}
                placeholder="+91 98765 43210"
                className="w-full max-w-sm h-10 px-3.5 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-strong)] text-sm font-medium text-[var(--text-primary)] focus:outline-none focus:border-[var(--brand-navy)]"
              />
              <p id="onboarding-mobile-hint" className="text-xs text-[var(--text-muted)]">
                Used for SMS OTP verification, two-factor authorization, and portfolio drift alerts.
              </p>
            </div>

            {/* SEBI Fiduciary Note */}
            <div className="p-4 rounded-xl bg-[#ECF3F0] border border-[#C6D8D1] flex items-start gap-3">
              <IconShield className="w-5 h-5 text-[#285C4D] flex-shrink-0 mt-0.5" />
              <p className="text-sm text-[#285C4D] leading-relaxed">
                <strong>Why we ask:</strong> Under SEBI (Investment Advisers) Regulations, fiduciary suitability requires aligning portfolio risk with your investor background.
              </p>
            </div>
          </div>
        )}

        {/* ======================================================= */}
        {/* STAGE 2: FINANCIAL GOALS */}
        {/* ======================================================= */}
        {currentStep === 2 && (
          <div className="space-y-6">
            <div>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                STAGE 2 &bull; FINANCIAL GOAL
              </span>
              <h2 className="text-2xl font-editorial text-[#142A3B] mt-1 flex flex-wrap items-center gap-2">
                <span>What are you investing this capital for?</span>
                <span className="text-[10px] font-sans font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                  Optional
                </span>
              </h2>
              <p className="text-sm text-[#4A5568] mt-1">
                Every rupee should have a clear purpose and destination.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                {
                  id: "wealth_creation",
                  title: "Wealth Creation",
                  desc: "Long-term compounding over 5-10 years.",
                  icon: <IconTrendingUp className="w-5 h-5 text-[#285C4D]" />,
                },
                {
                  id: "retirement",
                  title: "Retirement Corpus",
                  desc: "Building financial independence for later years.",
                  icon: <IconSun className="w-5 h-5 text-[#285C4D]" />,
                },
                {
                  id: "child_education",
                  title: "Child's Higher Education",
                  desc: "College expenses in India or abroad.",
                  icon: <IconAcademicCap className="w-5 h-5 text-[#285C4D]" />,
                },
                {
                  id: "capital_preservation",
                  title: "Capital Preservation",
                  desc: "Beating inflation with minimal drawdowns.",
                  icon: <IconShield className="w-5 h-5 text-[#285C4D]" />,
                },
              ].map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => {
                    setGoalType(g.id);
                    setGoalName(g.title);
                    // Pre-fill Q2 (PRIMARY_OBJECTIVE) when user explicitly chooses Capital Preservation
                    if (g.id === "capital_preservation") {
                      const objQ = questions.find((q) => q.question_code === "PRIMARY_OBJECTIVE");
                      const capOpt = objQ?.options.find((o) => o.option_code === "OBJ_CAPITAL_PRESERVATION");
                      if (objQ && capOpt) {
                        handleSelectAnswer(objQ.question_id, capOpt.option_id);
                      }
                    }
                  }}
                  className={`p-4 rounded-xl border text-left transition-all cursor-pointer ${
                    goalType === g.id
                      ? "border-[#142A3B] bg-[#F7F6F1] shadow-xs"
                      : "border-[#E3E0D6] hover:border-[#D6D3C8]"
                  }`}
                >
                  <div className="w-9 h-9 rounded-xl bg-[#ECF3F0] border border-[#C6D8D1] flex items-center justify-center mb-2.5">
                    {g.icon}
                  </div>
                  <div className="text-base font-bold text-[#142A3B]">{g.title}</div>
                  <div className="text-sm text-[#4A5568] mt-1">{g.desc}</div>
                </button>
              ))}
            </div>

            <div className="space-y-3 pt-2">
              <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                <span>Goal Name / Label</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                  Optional
                </span>
              </label>
              <input
                type="text"
                value={goalName}
                onChange={(e) => setGoalName(e.target.value)}
                placeholder="e.g. 2030 Wealth Builder"
                className="w-full px-3.5 py-2.5 rounded-xl border border-[#D6D3C8] bg-white text-sm text-[#142A3B] focus:outline-none focus:ring-2 focus:ring-[#142A3B]"
              />
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                  <span>Target Future Corpus</span>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                    Optional
                  </span>
                </label>
                <span className="text-sm font-bold text-[#285C4D] tabular-nums">
                  {formatINR(targetCorpus)}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {[500000, 1000000, 2500000, 5000000, 10000000].map((amt) => (
                  <button
                    key={amt}
                    type="button"
                    onClick={() => setTargetCorpus(amt)}
                    className={`px-3.5 py-2 rounded-lg text-sm font-semibold border transition-all cursor-pointer ${
                      targetCorpus === amt
                        ? "bg-[#142A3B] text-white border-[#142A3B]"
                        : "bg-[#EFECE4] text-[#4A5568] border-[#E3E0D6] hover:border-[#D6D3C8]"
                    }`}
                  >
                    {amt >= 10000000
                      ? `₹${amt / 10000000} Cr`
                      : `₹${amt / 100000} Lakh`}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* ======================================================= */}
        {/* STAGE 3: CAPITAL & HORIZON */}
        {/* ======================================================= */}
        {currentStep === 3 && (
          <div className="space-y-6">
            <div>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                STAGE 3 &bull; CAPITAL & TIME HORIZON
              </span>
              <h2 className="text-2xl font-editorial text-[#142A3B] mt-1">
                How much are you investing and for how long?
              </h2>
              <p className="text-sm text-[#4A5568] mt-1">
                We will calculate whole shares and integer execution specifically for this amount.
              </p>
            </div>

            {/* Capital Amount Input */}
            <div className="space-y-3">
              <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                <span>Initial Investment Capital (₹)</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#FEF2F2] text-[#991B1B] border border-[#FECACA]">
                  Mandatory
                </span>
              </label>
              <div className="relative">
                <span className="absolute left-3.5 top-2.5 text-base font-bold text-[#526277]">
                  ₹
                </span>
                <input
                  type="number"
                  min={10000}
                  step={5000}
                  value={capital === 0 ? "" : capital}
                  onChange={(e) => {
                    const raw = e.target.value;
                    setCapital(raw === "" ? 0 : Math.max(0, Number(raw) || 0));
                  }}
                  className="w-full pl-8 pr-4 py-2.5 rounded-xl border border-[#D6D3C8] bg-white text-base font-bold text-[#142A3B] focus:outline-none focus:ring-2 focus:ring-[#142A3B] tabular-nums"
                />
              </div>

              {/* Quick Capital Preset Chips */}
              <div className="flex flex-wrap gap-2 pt-1">
                {[50000, 100000, 250000, 500000, 1000000].map((amt) => (
                  <button
                    key={amt}
                    type="button"
                    onClick={() => setCapital(amt)}
                    className={`px-3.5 py-2 rounded-lg text-sm font-semibold border transition-all cursor-pointer ${
                      capital === amt
                        ? "bg-[#142A3B] text-white border-[#142A3B]"
                        : "bg-[#EFECE4] text-[#4A5568] border-[#E3E0D6] hover:border-[#D6D3C8]"
                    }`}
                  >
                    {formatINR(amt)}
                  </button>
                ))}
              </div>
            </div>

            {/* Time Horizon */}
            <div className="space-y-3 pt-2">
              <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                <span>Intended Investment Horizon</span>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#FEF2F2] text-[#991B1B] border border-[#FECACA]">
                  Mandatory
                </span>
              </label>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {[
                  {
                    months: 9,
                    label: "< 1 Year",
                    sub: "Short-Term",
                    desc: "Near-term goal; caps portfolio risk at Conservative.",
                  },
                  {
                    months: 36,
                    label: "3 Years",
                    sub: "Medium-Term",
                    desc: "Balanced allocations with lower downside volatility.",
                  },
                  {
                    months: 60,
                    label: "5 Years",
                    sub: "Recommended",
                    desc: "Ideal compounding window through corporate earnings cycles.",
                  },
                  {
                    months: 84,
                    label: "7+ Years",
                    sub: "Wealth Builder",
                    desc: "Full equity exposure to maximize long-term real CAGR.",
                  },
                ].map((h) => (
                  <button
                    key={h.months}
                    type="button"
                    onClick={() => {
                      setHorizonMonths(h.months);
                      const horizonQ = questions.find((q) => q.question_code === "INVESTMENT_HORIZON");
                      if (horizonQ) {
                        const targetCode =
                          h.months < 12
                            ? "HORIZON_LESS_1YR"
                            : h.months <= 36
                            ? "HORIZON_1_3YR"
                            : h.months <= 60
                            ? "HORIZON_3_5YR"
                            : "HORIZON_5PLUS";
                        const targetOpt = horizonQ.options.find((o) => o.option_code === targetCode);
                        if (targetOpt) {
                          const updated = { ...resolvedAnswers, [horizonQ.question_id]: targetOpt.option_id };
                          setAnswers(updated);
                          const allReqDone =
                            requiredQuestions.length > 0 &&
                            requiredQuestions.every((rq) => Boolean(updated[rq.question_id]));
                          if (!reuseSavedAssessment && allReqDone) {
                            setCalculatedRisk(computeFiduciaryRiskCategory(updated));
                          }
                        }
                      }
                    }}
                    className={`p-4 rounded-xl border text-left transition-all cursor-pointer ${
                      horizonMonths === h.months
                        ? "border-[#142A3B] bg-[#F7F6F1] shadow-xs"
                        : "border-[#E3E0D6] hover:border-[#D6D3C8]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-base font-bold text-[#142A3B]">{h.label}</span>
                      <span
                        className={`text-xs font-semibold px-2.5 py-0.5 rounded ${
                          h.sub === "Recommended"
                            ? "bg-[#ECF3F0] text-[#285C4D] font-bold"
                            : "bg-[#EFECE4] text-[#526277]"
                        }`}
                      >
                        {h.sub}
                      </span>
                    </div>
                    <p className="text-sm text-[#4A5568] mt-1.5 leading-relaxed">{h.desc}</p>
                  </button>
                ))}
              </div>
            </div>

            {/* Horizon Guidance Note */}
            <div className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] text-sm text-[#4A5568] leading-relaxed flex items-start gap-2.5">
              <IconLightbulb className="w-4 h-4 text-[#285C4D] shrink-0 mt-0.5" />
              <span><strong>Why horizon matters:</strong> Equities fluctuate in the short run. A 3-to-5 year window provides the time needed for quality companies to grow earnings and recover from short-term market dips.</span>
            </div>
          </div>
        )}

        {/* ======================================================= */}
        {/* STAGE 4: RISK ASSESSMENT */}
        {/* ======================================================= */}
        {currentStep === 4 && (
          <div className="space-y-6">
            <div>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                STAGE 4 &bull; SEBI RISK EVALUATION
              </span>
              <h2 className="text-2xl font-editorial text-[#142A3B] mt-1">
                Your Comfort with Market Movements
              </h2>
              <p className="text-sm text-[#4A5568] mt-1">
                We balance your financial capacity to take risk against your emotional comfort.
              </p>
            </div>

            {/* Capacity vs Tolerance Explainer */}
            <div className="p-4 rounded-xl bg-[#ECF3F0] border border-[#C6D8D1] grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
              <div>
                <span className="font-bold text-[#285C4D]">Risk Capacity:</span>
                <p className="text-[#2D3748] mt-0.5">
                  Your objective financial ability to absorb paper losses without impacting your lifestyle or emergency funds.
                </p>
              </div>
              <div>
                <span className="font-bold text-[#285C4D]">Risk Tolerance:</span>
                <p className="text-[#2D3748] mt-0.5">
                  Your psychological peace of mind when market headlines report drops of 10% to 20%.
                </p>
              </div>
            </div>

            {/* Experience-Adaptive Guidance Banner */}
            <div className="p-3.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs">
              <span className="font-bold text-[#142A3B]">
                Tailored for:{" "}
                <span className="text-[#285C4D]">
                  {experience === "experienced"
                    ? "Experienced (Valuation & Drawdown Context)"
                    : experience === "intermediate"
                    ? "Intermediate (Mutual Fund & SIP Context)"
                    : "Beginner (Plain-English Examples)"}
                </span>
              </span>
              <span className="text-[#526277]">
                All {questions.length || 5} questions are <strong className="text-[#991B1B]">Mandatory</strong> &amp; share identical scoring for fair SEBI-aligned assessment.
              </span>
            </div>

            {existingAssessment && (
              <div className="p-3.5 rounded-xl bg-[#ECF3F0] border border-[#C6D8D1] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 text-xs">
                <div className="text-[#142A3B]">
                  <strong>Saved assessment on file:</strong>{" "}
                  <span className="uppercase font-bold text-[#285C4D]">
                    {existingAssessment.risk_category.replace("_", " ")}
                  </span>
                  . Answer all {requiredQuestions.length || 5} questions below to recalculate, or explicitly reuse your saved assessment.
                </div>
                <button
                  type="button"
                  onClick={() => {
                    const next = !reuseSavedAssessment;
                    setReuseSavedAssessment(next);
                    if (next) {
                      setCalculatedRisk(existingAssessment.risk_category);
                      setValidationError("");
                    } else if (unansweredRequiredQuestions.length > 0) {
                      setCalculatedRisk("");
                    }
                  }}
                  className={`px-3 py-1.5 rounded-lg font-bold border transition-all cursor-pointer shrink-0 ${
                    reuseSavedAssessment
                      ? "bg-[#285C4D] text-white border-[#285C4D]"
                      : "bg-white text-[#285C4D] border-[#285C4D] hover:bg-[#F0FDF4]"
                  }`}
                >
                  {reuseSavedAssessment ? "✓ Using saved assessment" : "Use saved assessment"}
                </button>
              </div>
            )}

            {/* Already Captured Summary Bar (avoids re-asking Horizon & Experience in Step 4) */}
            {questions.length > 0 && (
              <div className="p-3.5 rounded-xl bg-white border border-[#C6D8D1] grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-[#ECF3F0]">
                  <div>
                    <span className="block text-[10px] font-bold uppercase tracking-wider text-[#285C4D]">
                      Carried Over from Step 1 (15% Knowledge)
                    </span>
                    <span className="font-bold text-[#142A3B] capitalize">
                      Experience: {experience}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setCurrentStep(1)}
                    className="text-[#1E4B7A] font-bold hover:underline cursor-pointer shrink-0"
                  >
                    Edit
                  </button>
                </div>
                <div className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-[#ECF3F0]">
                  <div>
                    <span className="block text-[10px] font-bold uppercase tracking-wider text-[#285C4D]">
                      Carried Over from Step 3 (20% Capacity)
                    </span>
                    <span className="font-bold text-[#142A3B]">
                      Horizon: {horizonMonths < 12 ? "< 1 Year" : `${horizonMonths / 12} Years`}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setCurrentStep(3)}
                    className="text-[#1E4B7A] font-bold hover:underline cursor-pointer shrink-0"
                  >
                    Edit
                  </button>
                </div>
              </div>
            )}

            {/* Questions List (shows only remaining non-duplicate questions; Q1 & Q4 are carried over above) */}
            <div className="space-y-5">
              {(questions.length > 0
                ? questions.filter(
                    (q) =>
                      q.question_code !== "INVESTMENT_HORIZON" &&
                      q.question_code !== "INVESTMENT_KNOWLEDGE"
                  )
                : []
              ).map((q, idx) => {
                const activeTier: ExperienceTier =
                  experience === "experienced" || experience === "intermediate"
                    ? experience
                    : "beginner";
                const tierGuide = getQuestionGuidance(
                  q.question_code,
                  activeTier,
                  capital,
                  q.guidance_by_tier
                );
                return (
                <div key={q.question_id} className="p-4 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-3">
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div className="text-sm font-bold text-[#142A3B]">
                        {idx + 1}. {getDisplayQuestionText(q.question_code, q.question_text, activeTier, capital)}
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {q.is_required === false ? (
                          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                            Optional
                          </span>
                        ) : (
                          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#FEF2F2] text-[#991B1B] border border-[#FECACA]">
                            Mandatory
                          </span>
                        )}
                      </div>
                    </div>
                    {tierGuide && (
                      <div className="p-2.5 rounded-lg bg-white border border-[#E3E0D6] text-xs text-[#4A5568] space-y-1 leading-relaxed">
                        <p>{tierGuide.helper_text}</p>
                        <p className="text-[#142A3B] font-medium">{tierGuide.example_text}</p>
                        <p className="text-[11px] text-[#285C4D]"><strong>Why we ask:</strong> {tierGuide.why_we_ask}</p>
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-2">
                    {q.options.map((opt) => {
                      const isSelected = resolvedAnswers[q.question_id] === opt.option_id;
                      return (
                        <button
                          key={opt.option_id}
                          type="button"
                          data-option-code={opt.option_code}
                          onClick={() => handleSelectAnswer(q.question_id, opt.option_id)}
                          className={`p-3.5 rounded-lg border text-left text-sm font-medium transition-all cursor-pointer flex items-center justify-between ${
                            isSelected
                              ? "border-[#142A3B] bg-white text-[#142A3B] font-bold shadow-xs"
                              : "border-[#E3E0D6] bg-white text-[#4A5568] hover:border-[#D6D3C8]"
                          }`}
                        >
                          <span>
                            {getDisplayOptionLabel(
                              opt.option_code,
                              opt.option_label,
                              activeTier
                            )}
                          </span>
                          <span
                            className={`w-4 h-4 rounded-full border flex items-center justify-center text-xs ${
                              isSelected
                                ? "border-[#142A3B] bg-[#142A3B] text-white"
                                : "border-[#D6D3C8]"
                            }`}
                          >
                            {isSelected && <IconCheck className="w-2.5 h-2.5 text-white" />}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                  {activeTier === "beginner" &&
                    q.question_code === "MARKET_DOWNTURN_REACTION" &&
                    (() => {
                      const saferOpt = q.options.find(
                        (o) => o.option_code === "REACT_SELL_SOME"
                      );
                      if (!saferOpt) return null;
                      return (
                        <button
                          type="button"
                          onClick={() => handleSelectAnswer(q.question_id, saferOpt.option_id)}
                          className="text-xs font-semibold text-[#285C4D] hover:underline cursor-pointer"
                        >
                          Not sure yet? Choose the safer option for me
                        </button>
                      );
                    })()}
                </div>
                );
              })}

              {/* If no backend questions yet loaded, show fallback selector */}
              {questions.length === 0 && (
                <div className="space-y-3">
                  <label className="block text-sm font-bold text-[#142A3B]">
                    Select Your Risk Profile Category
                  </label>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    {[
                      {
                        cat: "conservative",
                        title: "Conservative",
                        desc: "High emphasis on capital safety and low volatility.",
                      },
                      {
                        cat: "moderate",
                        title: "Moderate (Recommended)",
                        desc: "Balanced growth with measured risk exposure.",
                      },
                      {
                        cat: "aggressive",
                        title: "Aggressive / Growth",
                        desc: "Maximum wealth compounding, ready for short-term swings.",
                      },
                    ].map((item) => (
                      <button
                        key={item.cat}
                        type="button"
                        onClick={() => setCalculatedRisk(item.cat)}
                        className={`p-4 rounded-xl border text-left transition-all cursor-pointer ${
                          calculatedRisk === item.cat
                            ? "border-[#142A3B] bg-[#F7F6F1] shadow-xs"
                            : "border-[#E3E0D6] hover:border-[#D6D3C8]"
                        }`}
                      >
                        <div className="text-base font-bold text-[#142A3B]">{item.title}</div>
                        <div className="text-sm text-[#4A5568] mt-1">{item.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Live Profile Calculated Pill */}
            <div className="p-4 sm:p-5 rounded-2xl bg-white border border-[#E3E0D6] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 shadow-xs">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold text-[#142A3B]">Assessed Risk Category:</span>
                  <span className="text-xs text-[#526277]">
                    (SEBI Suitability Guardrail Active)
                  </span>
                </div>
                <p className="text-xs text-[#4A5568] mt-1 max-w-lg leading-relaxed">
                  {!calculatedRisk && "Answer all 5 mandatory questions above (or reuse your saved assessment) to compute your SEBI-aligned risk category."}
                  {calculatedRisk === "aggressive" && "High risk tolerance and complete emergency reserve capacity. Calibrated for maximum equity compounding."}
                  {calculatedRisk === "growth" && "Growth orientation with confirmed capacity to absorb market cyclicality for above-benchmark returns."}
                  {calculatedRisk === "moderate" && "Balanced growth and measured drawdown exposure; calibrated for disciplined wealth creation."}
                  {(calculatedRisk === "conservative" || calculatedRisk === "very_conservative") && "Capital protection focus. Guardrails prevent aggressive allocation due to lack of a 6-month emergency reserve or shorter time horizon."}
                </p>
              </div>
              <span
                data-testid="assessed-risk-category"
                className={`px-4 py-2 rounded-full text-xs font-bold uppercase tracking-wider shrink-0 ${
                !calculatedRisk
                  ? "bg-[#EFECE4] text-[#526277] border border-[#D6D3C8]"
                  : calculatedRisk === "aggressive"
                  ? "bg-[#991B1B] text-white"
                  : calculatedRisk === "growth"
                  ? "bg-[#C2410C] text-white"
                  : calculatedRisk === "moderate"
                  ? "bg-[#166534] text-white"
                  : "bg-[#1E4B7A] text-white"
              }`}>
                {calculatedRisk ? calculatedRisk.replace("_", " ") : "Pending"}
              </span>
            </div>
          </div>
        )}

        {/* ======================================================= */}
        {/* STAGE 5: PREFERENCES & SAFETY */}
        {/* ======================================================= */}
        {currentStep === 5 && (
          <div className="space-y-6">
            <div>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                STAGE 5 &bull; PREFERENCES & SAFETY
              </span>
              <h2 className="text-2xl font-editorial text-[#142A3B] mt-1">
                Customize your portfolio rules
              </h2>
              <p className="text-sm text-[#4A5568] mt-1">
                Exclude specific sectors or refine company concentration to match your values.
              </p>
            </div>

            {/* Sector & Activity Exclusions */}
            <div className="space-y-3">
              <div>
                <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                  <span>Do you wish to exclude any industries or themes?</span>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                    Optional
                  </span>
                </label>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Thematic exclusions apply company &amp; activity rules (e.g. Tobacco, Alcohol, Defense, Fossil Fuels); sector exclusions remove the entire NSE/BSE sector.
                </p>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {[
                  { id: "Tobacco", label: "Tobacco & Cigarettes", kind: "Theme" },
                  { id: "Alcohol", label: "Alcohol & Liquor", kind: "Theme" },
                  { id: "Gambling", label: "Gambling & Gaming", kind: "Theme" },
                  { id: "Defense", label: "Defense & Weapons", kind: "Theme" },
                  { id: "Fossil Fuels", label: "Oil & Fossil Fuels", kind: "Theme" },
                  { id: "Information Technology", label: "IT & Software", kind: "Sector" },
                  { id: "Financial Services", label: "Banking & Financials", kind: "Sector" },
                  { id: "Metals & Mining", label: "Metals & Mining", kind: "Sector" },
                  { id: "Power & Utilities", label: "Power & Utilities", kind: "Sector" },
                ].map((s) => {
                  const isExcluded = excludedSectors.includes(s.id);
                  return (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => toggleSectorExclusion(s.id)}
                      className={`p-3.5 rounded-xl border text-sm font-medium text-left transition-all cursor-pointer ${
                        isExcluded
                          ? "border-[#B91C1C] bg-[#FEF2F2] text-[#B91C1C] font-bold"
                          : "border-[#E3E0D6] bg-white text-[#4A5568] hover:border-[#D6D3C8]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span>{s.label}</span>
                        {isExcluded ? <IconX className="w-3.5 h-3.5 text-[#B91C1C] shrink-0" /> : <span className="font-bold shrink-0">+</span>}
                      </div>
                      <span className="block text-[10px] uppercase tracking-wider text-[#64748B] mt-0.5 font-semibold">
                        {s.kind}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Preferred / Include-Only Sectors & Specific Stock Exclusions */}
            <div className="space-y-4 pt-2 border-t border-[#EFECE4]">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <div>
                  <label className="flex items-center gap-2 text-sm font-bold text-[#142A3B]">
                    <span>Preferred or Restrict-Only Sectors</span>
                    <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                      Optional
                    </span>
                  </label>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Leave empty for zero sector bias. &ldquo;Soft Boost&rdquo; adds ranking priority; &ldquo;Restrict Only&rdquo; limits picks solely to chosen sectors.
                  </p>
                </div>
                <div className="inline-flex rounded-lg border border-[#D6D3C8] bg-[#EFECE4] p-0.5 text-xs font-semibold shrink-0">
                  <button
                    type="button"
                    onClick={() => setSectorPrefMode("soft_prefer")}
                    className={`px-2.5 py-1 rounded-md cursor-pointer transition-all ${
                      sectorPrefMode === "soft_prefer"
                        ? "bg-white text-[#142A3B] shadow-xs"
                        : "text-[#526277]"
                    }`}
                  >
                    Soft Boost
                  </button>
                  <button
                    type="button"
                    onClick={() => setSectorPrefMode("include_only")}
                    className={`px-2.5 py-1 rounded-md cursor-pointer transition-all ${
                      sectorPrefMode === "include_only"
                        ? "bg-[#142A3B] text-white shadow-xs"
                        : "text-[#526277]"
                    }`}
                  >
                    Restrict Only
                  </button>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                {[
                  "Information Technology",
                  "Banking & Financial Services",
                  "Healthcare & Pharmaceuticals",
                  "Fast Moving Consumer Goods",
                  "Automotive",
                  "Infrastructure & Capital Goods",
                  "Energy & Petrochemicals",
                  "Metals & Mining",
                  "Power & Utilities",
                  "Telecommunications",
                ].map((sec) => {
                  const isSelected = preferredSectors.includes(sec);
                  return (
                    <button
                      key={sec}
                      type="button"
                      onClick={() => togglePreferredSector(sec)}
                      className={`px-3 py-1.5 rounded-lg border text-xs font-semibold transition-all cursor-pointer ${
                        isSelected
                          ? sectorPrefMode === "include_only"
                            ? "bg-[#142A3B] text-white border-[#142A3B]"
                            : "bg-[#ECF3F0] text-[#285C4D] border-[#285C4D]"
                          : "bg-white text-[#4A5568] border-[#E3E0D6] hover:border-[#D6D3C8]"
                      }`}
                    >
                      {isSelected ? "✓ " : "+ "}
                      {sec}
                    </button>
                  );
                })}
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="wizard-excluded-symbols"
                  className="flex items-center gap-2 text-xs font-bold text-[#142A3B]"
                >
                  <span>Exclude Specific Stock Tickers</span>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] border border-[#CBD5E1]">
                    Optional
                  </span>
                </label>
                <input
                  id="wizard-excluded-symbols"
                  type="text"
                  value={excludedSymbolsText}
                  onChange={(e) => setExcludedSymbolsText(e.target.value)}
                  placeholder="e.g. ITC, HDFCBANK, TCS (comma-separated NSE/BSE symbols)"
                  className="w-full px-3.5 py-2 rounded-xl border border-[#D6D3C8] bg-white text-xs text-[#142A3B] focus:outline-none focus:ring-2 focus:ring-[#142A3B]"
                />
                {parsedExcludedSymbols.length > 0 && (
                  <p className="text-[11px] text-[#B91C1C] font-medium">
                    Excluding tickers: {parsedExcludedSymbols.join(", ")}
                  </p>
                )}
              </div>
            </div>

            {/* AI Dynamic Stock Count & Capital Sizing Engine */}
            <div className="p-5 rounded-2xl bg-gradient-to-br from-[#142A3B]/5 via-white to-[#285C4D]/10 border border-[#285C4D]/25 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-[#285C4D] text-white flex items-center justify-center font-bold text-sm shadow-xs">
                    <IconSparkles className="w-4 h-4 text-emerald-300" />
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-[#142A3B]">
                      AI Dynamic Stock Count &amp; Allocation Sizing
                    </h3>
                    <p className="text-xs text-[#285C4D] font-medium">
                      Holding count automatically determined by Lucid AI
                    </p>
                  </div>
                </div>
                <span className="text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded bg-[#285C4D] text-white">
                  Automated
                </span>
              </div>

              <p className="text-sm text-[#4A5568] leading-relaxed">
                Rather than forcing a manual stock count, Lucid&apos;s multi-agent optimization engine dynamically determines the optimal number of companies for your exact capital budget (<strong>{formatINR(capital)}</strong>). This prevents integer-share cash drag on NSE/BSE, aligns candidate selection with your stated goal, and strictly enforces Lucid risk policy guardrails (&le;25% single stock, &le;40% single sector, under SEBI suitability norms).
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1 text-xs text-[#142A3B]">
                <div className="p-3 rounded-lg bg-white/90 border border-[#E3E0D6] flex items-center gap-2">
                  <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
                  <span><strong>Zero Cash Drag:</strong> Calibrated to whole-share lot sizes</span>
                </div>
                <div className="p-3 rounded-lg bg-white/90 border border-[#E3E0D6] flex items-center gap-2">
                  <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
                  <span><strong>Goal-Tuned Picks:</strong> Tailored to {goalName}</span>
                </div>
                <div className="p-3 rounded-lg bg-white/90 border border-[#E3E0D6] flex items-center gap-2">
                  <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
                  <span><strong>Risk Policies:</strong> &le;25% stock / &le;40% sector</span>
                </div>
              </div>
            </div>

            {/* Built-in Safety Rules */}
            <div className="p-4.5 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] space-y-2">
              <span className="text-xs font-bold text-[#142A3B] uppercase tracking-wider">
                Fiduciary Concentration Rules (Active by Default)
              </span>
              <div className="space-y-2 text-sm text-[#4A5568]">
                <div className="flex items-center gap-2">
                  <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
                  <span>Maximum single stock weight capped at 25%</span>
                </div>
                <div className="flex items-center gap-2">
                  <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
                  <span>Maximum single sector weight capped at 40%</span>
                </div>
                <div className="flex items-center gap-2">
                  <IconCheck className="w-3.5 h-3.5 text-[#285C4D] shrink-0" />
                  <span>Strict integer lot sizing (NSE/BSE whole shares only)</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ======================================================= */}
        {/* STAGE 6: REVIEW & CONFIRM */}
        {/* ======================================================= */}
        {currentStep === 6 && (
          <div className="space-y-6">
            <div>
              <span className="text-xs font-bold text-[#285C4D] uppercase tracking-wider">
                STAGE 6 &bull; REVIEW & CONFIRMATION
              </span>
              <h2 className="text-2xl font-editorial text-[#142A3B] mt-1">
                Everything is ready. Review your plan.
              </h2>
              <p className="text-sm text-[#4A5568] mt-1">
                Confirm your preferences below before our optimizer generates your custom portfolio.
              </p>
            </div>

            {/* Summary Review Cards */}
            <div className="divide-y divide-[#E3E0D6] border border-[#E3E0D6] rounded-xl overflow-hidden bg-[#F7F6F1]">
              <div className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#526277] uppercase font-bold">Investment Capital</div>
                  <div className="text-lg font-bold text-[#142A3B] tabular-nums">
                    {formatINR(capital)}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setCurrentStep(3)}
                  className="text-sm font-bold text-[#1E4B7A] hover:underline cursor-pointer"
                >
                  Edit
                </button>
              </div>

              <div className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#526277] uppercase font-bold">Investment Horizon</div>
                  <div className="text-lg font-bold text-[#142A3B]">
                    {horizonMonths / 12} Years ({horizonMonths} Months)
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setCurrentStep(3)}
                  className="text-sm font-bold text-[#1E4B7A] hover:underline cursor-pointer"
                >
                  Edit
                </button>
              </div>

              <div className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#526277] uppercase font-bold">Assessed Risk Profile</div>
                  <div className="text-lg font-bold text-[#285C4D] uppercase tracking-wide">
                    {calculatedRisk ? calculatedRisk.replace("_", " ") : "Pending"}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setCurrentStep(4)}
                  className="text-sm font-bold text-[#1E4B7A] hover:underline cursor-pointer"
                >
                  Edit
                </button>
              </div>

              <div className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#526277] uppercase font-bold">Goal Name</div>
                  <div className="text-lg font-bold text-[#142A3B]">
                    {goalName}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setCurrentStep(2)}
                  className="text-sm font-bold text-[#1E4B7A] hover:underline cursor-pointer"
                >
                  Edit
                </button>
              </div>

              <div className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#526277] uppercase font-bold">Sector &amp; Stock Rules</div>
                  <div className="text-sm font-semibold text-[#142A3B] space-y-0.5">
                    <div>
                      Excluded:{" "}
                      {excludedSectors.length > 0
                        ? excludedSectors.join(", ")
                        : "None"}
                      {parsedExcludedSymbols.length > 0
                        ? ` • Tickers: ${parsedExcludedSymbols.join(", ")}`
                        : ""}
                    </div>
                    {preferredSectors.length > 0 && (
                      <div className="text-xs text-[#285C4D]">
                        {sectorPrefMode === "include_only" ? "Restrict only to" : "Soft boost"}:{" "}
                        {preferredSectors.join(", ")}
                      </div>
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setCurrentStep(5)}
                  className="text-sm font-bold text-[#1E4B7A] hover:underline cursor-pointer"
                >
                  Edit
                </button>
              </div>

              <div className="p-4 flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#526277] uppercase font-bold">Stock Count &amp; Allocation Sizing</div>
                  <div className="text-base font-semibold text-[#142A3B]">
                    Dynamically Determined by Lucid AI (Calibrated to {formatINR(capital)})
                  </div>
                </div>
                <span className="text-xs font-semibold px-2.5 py-1 rounded bg-[#ECF3F0] text-[#285C4D]">
                  Automatic
                </span>
              </div>
            </div>

            {/* Reassurance Callout */}
            <div className="p-4 rounded-xl bg-[#ECF3F0] border border-[#C6D8D1] flex items-start gap-3">
              <IconCheck className="w-5 h-5 text-[#285C4D] flex-shrink-0 mt-0.5" />
              <p className="text-sm text-[#285C4D] leading-relaxed">
                Clicking <strong>Generate My Portfolio</strong> will run our multi-step optimization engine to balance corporate fundamentals, risk metrics, and whole-share execution.
              </p>
            </div>
          </div>
        )}

        {/* Validation Notice for Mandatory Steps */}
        {(validationError || !canProceedFromCurrentStep) && (
          <div
            role="alert"
            data-testid="wizard-mandatory-alert"
            className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FECACA] text-xs font-semibold text-[#991B1B]"
          >
            {validationError ||
              (currentStep === 3
                ? "Please enter an investment capital of at least ₹10,000 and a valid horizon (1–360 months)."
                : requiredQuestions.length === 0
                ? "Please select a risk profile category to continue."
                : `Please answer all ${requiredQuestions.length} mandatory risk questions (${unansweredRequiredQuestions.length} remaining)${
                    existingAssessment ? ' or click "Use saved assessment" above' : ""
                  } to continue.`)}
          </div>
        )}

        {/* Wizard Navigation Footer */}
        <div className="flex items-center justify-between pt-4 border-t border-[#E3E0D6]">
          {currentStep > 1 ? (
            <button
              onClick={handleBack}
              type="button"
              className="px-6 py-2.5 rounded-xl border border-[#D6D3C8] bg-white text-[#4A5568] hover:text-[#142A3B] text-sm font-bold transition-all cursor-pointer"
            >
              ← Back
            </button>
          ) : (
            <button
              onClick={onCancel}
              type="button"
              className="px-6 py-2.5 rounded-xl border border-[#D6D3C8] bg-white text-[#4A5568] hover:text-[#142A3B] text-sm font-bold transition-all cursor-pointer"
            >
              Cancel
            </button>
          )}

          {currentStep < totalSteps ? (
            <button
              onClick={handleNext}
              disabled={!canProceedFromCurrentStep}
              type="button"
              className="px-7 py-2.5 rounded-xl bg-[#142A3B] hover:bg-[#0E1E2B] text-white text-sm font-bold transition-all shadow-sm cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-1.5"
            >
              <span>Continue →</span>
            </button>
          ) : (
            <button
              onClick={handleFinalSubmit}
              disabled={!isStep3Valid || !isStep4Valid || isSubmittingFinal}
              type="button"
              className="px-8 py-3 rounded-xl bg-[#285C4D] hover:bg-[#1E463A] text-white text-sm font-bold transition-all shadow-md hover:shadow-lg cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed flex items-center gap-2"
            >
              <IconSparkles className="w-4 h-4 text-emerald-300" />
              <span>{isSubmittingFinal ? "Submitting..." : "Generate My Portfolio"}</span>
              <IconArrowUpRight className="w-4 h-4 text-white" />
            </button>
          )}
        </div>
      </div>
      </>
      )}
    </div>
  );
}

