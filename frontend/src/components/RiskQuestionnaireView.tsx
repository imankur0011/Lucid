"use client";

/**
 * Standalone risk assessment questionnaire view displaying progress tracking and canonical 5-tier options.
 */
import React from "react";
import { RiskQuestion } from "../lib/api";
import {
  getDisplayOptionLabel,
  getDisplayQuestionText,
  getQuestionGuidance,
} from "../lib/questionnaireGuidance";
import { IconTarget, IconCheck } from "./icons";

interface RiskQuestionnaireViewProps {
  questions: RiskQuestion[];
  selectedAnswers: Record<string, string>;
  setSelectedAnswers: (answers: Record<string, string>) => void;
  experienceLevel?: "beginner" | "intermediate" | "experienced";
  loading: boolean;
  onSubmit: () => void;
}

/** Renders the investor suitability questionnaire with completion progress, tier guidance, and submit control. */
export function RiskQuestionnaireView({
  questions,
  selectedAnswers,
  setSelectedAnswers,
  experienceLevel = "beginner",
  loading,
  onSubmit,
}: RiskQuestionnaireViewProps) {
  const requiredQuestions = questions.filter((q) => q.is_required !== false);
  const requiredAnsweredCount = requiredQuestions.filter((q) => Boolean(selectedAnswers[q.question_id])).length;
  const answeredCount = questions.filter((q) => Boolean(selectedAnswers[q.question_id])).length;
  const totalCount = questions.length;
  const progressPct = totalCount > 0 ? (answeredCount / totalCount) * 100 : 0;
  const isComplete =
    requiredQuestions.length > 0 &&
    requiredQuestions.every((q) => Boolean(selectedAnswers[q.question_id]));

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {/* Header Panel */}
      <div className="p-6 sm:p-7 rounded-2xl bg-white border border-[#E5E5DF] shadow-sm space-y-3">
        <div className="flex items-center gap-2 mb-1">
          <span className="text-xs font-bold text-[#1E4B7A] uppercase tracking-wider">
            Suitability &amp; Risk Profiling
          </span>
          <span className="text-[#94A3B8]">&bull;</span>
          <span className="text-xs text-[#64748B]">Canonical 5-Tier Taxonomy</span>
        </div>
        <h2 className="text-xl font-bold text-[#0C192C] flex items-center gap-2">
          <IconTarget className="w-5 h-5 text-[#0C192C]" />
          <span>Investor Risk Assessment Questionnaire</span>
        </h2>
        <p className="text-xs sm:text-sm text-[#64748B] leading-relaxed">
          Evaluates your investment horizon, financial loss capacity, and psychological risk tolerance to compute a deterministic risk envelope: Very Conservative, Conservative, Moderate, Growth, or Aggressive.{" "}
          <strong className="text-[#0C192C]">
            {requiredQuestions.length === totalCount
              ? `All ${totalCount} questions are mandatory.`
              : `${requiredQuestions.length} of ${totalCount} questions are mandatory.`}
          </strong>
        </p>

        {/* Progress Bar */}
        <div className="pt-2">
          <div className="flex justify-between items-center text-xs mb-1.5">
            <span className="font-semibold text-[#0C192C]">
              Progress: {answeredCount} of {totalCount} Questions Answered
            </span>
            <span className="font-bold text-[#1E4B7A] tabular-nums">
              {progressPct.toFixed(0)}%
            </span>
          </div>
          <div className="w-full h-2 rounded-full bg-[#FAF9F5] border border-[#E5E5DF] overflow-hidden">
            <div
              className="h-full bg-[#0C192C] rounded-full transition-all duration-300"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>
      </div>

      {/* Questions List */}
      <div className="space-y-6">
        {questions.map((q, idx) => {
          const isAnswered = Boolean(selectedAnswers[q.question_id]);
          return (
            <div
              key={q.question_id}
              className={`p-6 rounded-2xl bg-white border transition-all space-y-3.5 ${
                isAnswered
                  ? "border-[#E5E5DF] shadow-sm"
                  : "border-[#CBD5E1] shadow-xs"
              }`}
            >
              <div className="flex justify-between items-center gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-[#1E4B7A] uppercase tracking-wider">
                    Question {idx + 1} of {questions.length}
                  </span>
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
                {isAnswered && (
                  <span className="text-xs font-bold text-[#166534] bg-[#F0FDF4] px-2.5 py-0.5 rounded border border-[#BBF7D0] flex items-center gap-1">
                    <IconCheck className="w-3 h-3 text-[#166534]" />
                    <span>Answered</span>
                  </span>
                )}
              </div>

              <h3 className="text-base font-semibold text-[#0C192C] leading-snug">
                {getDisplayQuestionText(q.question_code, q.question_text, experienceLevel)}
              </h3>

              {(() => {
                const guide = getQuestionGuidance(
                  q.question_code,
                  experienceLevel,
                  undefined,
                  q.guidance_by_tier
                );
                if (!guide) return null;
                return (
                  <div className="p-3 rounded-lg bg-[#FAF9F5] border border-[#E5E5DF] text-xs text-[#475569] space-y-1 leading-relaxed">
                    <p>{guide.helper_text}</p>
                    <p className="text-[#0C192C] font-medium">{guide.example_text}</p>
                    <p className="text-[11px] text-[#285C4D]">
                      <strong>Why we ask:</strong> {guide.why_we_ask}
                    </p>
                  </div>
                );
              })()}

              <div className="space-y-2 pt-1">
                {q.options.map((opt) => {
                  const isSelected = selectedAnswers[q.question_id] === opt.option_id;
                  return (
                    <button
                      key={opt.option_id}
                      type="button"
                      onClick={() =>
                        setSelectedAnswers({
                          ...selectedAnswers,
                          [q.question_id]: opt.option_id,
                        })
                      }
                      className={`w-full text-left p-4 rounded-xl border transition-all text-sm flex items-center justify-between cursor-pointer ${
                        isSelected
                          ? "bg-[#FAF9F5] border-[#0C192C] text-[#0C192C] font-semibold ring-1 ring-[#0C192C] shadow-xs"
                          : "bg-white border-[#E5E5DF] text-[#475569] hover:border-[#CBD5E1] hover:bg-[#FAF9F5]"
                      }`}
                    >
                      <span>
                        {getDisplayOptionLabel(
                          opt.option_code,
                          opt.option_label,
                          experienceLevel
                        )}
                      </span>
                      {isSelected ? (
                        <span className="w-5 h-5 rounded-full bg-[#0C192C] text-white flex items-center justify-center flex-shrink-0">
                          <IconCheck className="w-3 h-3 text-white" />
                        </span>
                      ) : (
                        <span className="w-5 h-5 rounded-full border border-[#CBD5E1] flex-shrink-0"></span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}

        {/* Submit Action */}
        <div className="space-y-3">
          <button
            onClick={onSubmit}
            disabled={loading || !isComplete}
            type="button"
            className="w-full py-4 rounded-xl font-bold text-base bg-[#0C192C] hover:bg-[#1E293B] text-white shadow-md transition-all disabled:opacity-50 cursor-pointer flex items-center justify-center gap-3"
          >
            {loading ? (
              <>
                <span className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin"></span>
                <span>Calculating Deterministic Suitability Score...</span>
              </>
            ) : (
              <>
                <IconTarget className="w-5 h-5 text-emerald-400" />
                <span>Submit Risk Assessment &amp; Calculate Profile</span>
              </>
            )}
          </button>

          {!isComplete && (
            <p className="text-center text-xs text-[#B45309] font-medium">
              Please answer all {requiredQuestions.length} required questions before submitting ({Math.max(0, requiredQuestions.length - requiredAnsweredCount)} remaining).
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
