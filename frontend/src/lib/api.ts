/**
 * API client library for the Intelligent Portfolio Creation Backend.
 * Supports authentication tokens, diagnosis/rebalancing, comparisons, and backtesting benchmarks.
 */

function getApiBase(): string {
  if (process.env.NEXT_PUBLIC_API_URL) return process.env.NEXT_PUBLIC_API_URL;
  if (typeof window !== "undefined") {
    // Both localhost and 127.0.0.1 default to 127.0.0.1:8000
    // This avoids Windows 10/11 Chrome/Edge IPv6 [::1] loopback connection drops when Uvicorn is bound to IPv4 (0.0.0.0)
    if (
      window.location.hostname === "localhost" ||
      window.location.hostname === "127.0.0.1"
    ) {
      return "http://127.0.0.1:8000/api/v1";
    }
    return `${window.location.protocol}//${window.location.hostname}:8000/api/v1`;
  }
  return "http://127.0.0.1:8000/api/v1";
}

const API_BASE = {
  toString: getApiBase,
  valueOf: getApiBase,
};

type DemoAuthResponse = {
  access_token: string;
  user_id: string;
  email: string;
};

let authToken: string | null = null;
let cachedDemoAuth: DemoAuthResponse | null = null;
let inFlightDemoLogin: Promise<DemoAuthResponse> | null = null;

/** Stores or clears the active JWT token in memory and localStorage while removing any legacy key. */
export function setAuthToken(token: string | null) {
  authToken = token;
  if (!token) {
    cachedDemoAuth = null;
  } else if (cachedDemoAuth && cachedDemoAuth.access_token !== token) {
    cachedDemoAuth = null;
  }
  if (typeof window !== "undefined") {
    localStorage.removeItem("samruddhi_jwt");
    if (token) localStorage.setItem("lucid_jwt", token);
    else localStorage.removeItem("lucid_jwt");
  }
}

/** Reads the cached JWT token from memory or localStorage (migrating the legacy key if present). */
export function getAuthToken(): string | null {
  if (authToken) return authToken;
  if (typeof window !== "undefined") {
    const primary = localStorage.getItem("lucid_jwt");
    if (primary) {
      authToken = primary;
    } else {
      const legacy = localStorage.getItem("samruddhi_jwt");
      if (legacy) {
        authToken = legacy;
        localStorage.setItem("lucid_jwt", legacy);
        localStorage.removeItem("samruddhi_jwt");
      }
    }
  }
  return authToken;
}

/** Builds request headers with optional JSON content type and Bearer JWT authorization. */
function getHeaders(contentType: boolean = true): HeadersInit {
  const headers: Record<string, string> = {};
  if (contentType) headers["Content-Type"] = "application/json";
  const token = getAuthToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  return headers;
}

/** Authenticates the demo investor (deduplicating in-flight requests) and caches the resulting JWT. */
export async function loginDemoUser(email?: string): Promise<DemoAuthResponse> {
  const cleanEmail = email ? email.trim().toLowerCase() : undefined;
  if (!cleanEmail) {
    const activeToken = getAuthToken();
    if (cachedDemoAuth && activeToken === cachedDemoAuth.access_token) {
      return cachedDemoAuth;
    }
    if (inFlightDemoLogin) {
      return inFlightDemoLogin;
    }
  }

  /** Executes the demo login POST against /auth/login with fallback retry to /auth/token. */
  const run = async (): Promise<DemoAuthResponse> => {
    const payload = JSON.stringify({
      email: cleanEmail,
      demo_user: !cleanEmail,
    });

    let res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
    }).catch(() => null);

    if (!res || (!res.ok && ![400, 401, 403, 422, 429].includes(res.status))) {
      // Retry via /auth/token alias only on network/404/5xx errors
      res = await fetch(`${API_BASE}/auth/token`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
      }).catch(() => null);
    }

    if (!res || !res.ok) {
      const errData = res ? await res.json().catch(() => ({})) : {};
      throw new Error(
        errData.detail ||
          "Failed to obtain authentication token. Ensure Lucid backend is running.",
      );
    }
    const data = await res.json();
    if (!cleanEmail) {
      cachedDemoAuth = data;
    }
    setAuthToken(data.access_token);
    return data;
  };

  if (!cleanEmail) {
    inFlightDemoLogin = run().finally(() => {
      inFlightDemoLogin = null;
    });
    return inFlightDemoLogin;
  }
  return run();
}

/** Registers a new investor account with email, optional password, and mobile number, storing its JWT. */
export async function registerUser(
  email: string,
  password?: string,
  mobileNumber?: string,
): Promise<{ access_token: string; user_id: string; email: string }> {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: email.trim().toLowerCase(),
      password: password || undefined,
      mobile_number: mobileNumber ? mobileNumber.trim() : undefined,
      demo_user: false,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      err.detail || "Registration failed. Please check your details.",
    );
  }
  const data = await res.json();
  setAuthToken(data.access_token);
  return data;
}

/** Logs in with email/password credentials via /auth/login (retrying /auth/token) and persists the JWT. */
export async function loginWithCredentials(
  email: string,
  password?: string,
): Promise<{ access_token: string; user_id: string; email: string }> {
  const cleanEmail = email.trim().toLowerCase();
  const payload = JSON.stringify({
    email: cleanEmail,
    password: password || undefined,
    demo_user: false,
  });

  let res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: payload,
  }).catch(() => null);

  if (!res || (!res.ok && ![400, 401, 403, 422, 429].includes(res.status))) {
    // Retry via /auth/token only on network/404/5xx errors
    res = await fetch(`${API_BASE}/auth/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
    }).catch(() => null);
  }

  if (!res || !res.ok) {
    const err = res ? await res.json().catch(() => ({})) : {};
    throw new Error(err.detail || "Login failed. Incorrect email or password.");
  }
  const data = await res.json();
  setAuthToken(data.access_token);
  return data;
}

export interface UserProfile {
  user_id: string;
  display_name: string;
  country_code: string;
  preferred_currency: string;
  investment_experience: string;
  investment_knowledge_level: string;
  mobile_number?: string;
  version_number?: number;
  created_at?: string;
  updated_at?: string;
}

export interface AppUser {
  user_id: string;
  identity_provider: string;
  identity_subject: string;
  email: string | null;
  email_verified: boolean;
  mobile_number: string | null;
  mobile_verified: boolean;
  account_status: string;
  profile?: UserProfile | null;
  created_at: string;
  updated_at: string;
}

/** Fetches the currently authenticated user's account record from /auth/me, or null if unauthorized. */
export async function fetchCurrentUser(): Promise<AppUser | null> {
  const res = await fetch(`${API_BASE}/auth/me`, {
    headers: getHeaders(),
  });
  if (!res.ok) return null;
  return res.json();
}

/** Validates the stored JWT against /auth/me and clears it when rejected with 401, 403, or 404. */
export async function verifyAuthSession(): Promise<boolean> {
  const token = getAuthToken();
  if (!token) return false;
  try {
    const res = await fetch(`${API_BASE}/auth/me`, {
      headers: getHeaders(),
    });
    if (res.ok) return true;
    if (res.status === 401 || res.status === 403 || res.status === 404) {
      setAuthToken(null);
    }
    return false;
  } catch {
    return false;
  }
}

/** Submits a password change request for the authenticated investor account. */
export async function changePassword(
  newPassword: string,
  currentPassword?: string,
): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/auth/change-password`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({
      current_password: currentPassword || undefined,
      new_password: newPassword,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to update password");
  }
  return res.json();
}

export interface FinancialGoal {
  goal_id: string;
  goal_name: string;
  goal_type: string;
  target_amount: number;
  amount_already_saved: number;
  priority: number;
  goal_status: string;
  target_date?: string | null;
  created_at?: string;
}

export const MAX_NLP_INPUT_LENGTH = 8000;

export interface ExtractedGoalItem {
  goal_id?: string | null;
  goal_name: string;
  goal_type: string;
  target_amount?: number | null;
  horizon_months?: number | null;
  horizon_years?: number | null;
  time_horizon_category?: string;
  priority?: number;
  source_span?: string | null;
}

export interface ClarificationQuestionItem {
  field_name: string;
  question: string;
  reason: string;
  priority: number;
  input_kind: "number" | "choice" | "text" | "boolean";
  options: string[];
}

export interface SavedProfileDiffItem {
  field_name: string;
  label: string;
  saved_value: unknown;
  draft_value: unknown;
  change_type: "added" | "changed" | "cleared_in_draft" | "unchanged";
}

export interface UnsupportedRequirementItem {
  requirement_text: string;
  reason: string;
}

export interface ExtractedFieldMeta {
  field_name: string;
  value: unknown;
  normalized_value?: unknown;
  data_type: string;
  status:
    | "PROVIDED"
    | "EXPLICITLY_UNDECIDED"
    | "EXPLICITLY_DECLINED"
    | "NOT_PROVIDED"
    | "AMBIGUOUS"
    | "CONFLICTING"
    | "INVALID"
    | "NOT_APPLICABLE"
    | "DERIVED";
  extraction_status: string;
  validation_status: string;
  source_span?: string | null;
  source_type?: "explicit" | "derived" | "normalized" | "user_confirmed" | null;
  extraction_source?: string;
  is_explicit?: boolean;
  is_derived?: boolean;
  is_approximate?: boolean;
  user_confirmed?: boolean;
  requires_confirmation?: boolean;
  validation_warning?: string | null;
  clarification_prompt?: string | null;
}

export interface ExtractedProfileData {
  portfolio_name: string | null;
  investment_amount: number | null;
  initial_lump_sum?: number | null;
  monthly_contribution?: number | null;
  quarterly_contribution?: number | null;
  annual_contribution?: number | null;
  contribution_type?: string;
  contribution_frequency?: string;
  capital_status?: string;
  capital_range_min?: number | null;
  capital_range_max?: number | null;
  monthly_income?: number | null;
  annual_income?: number | null;
  horizon_months: number | null;
  horizon_years?: number | null;
  horizon_is_approximate?: boolean;
  horizon_source_span?: string | null;
  derived_horizon_months?: number | null;
  risk_category: string;
  tolerance_category?: string;
  risk_capacity_status?: string;
  capacity_category?: string;
  risk_requirement_category?: string;
  risk_assessment_status?: string;
  experience_level: string;
  knowledge_level: string;
  experience_years?: number | null;
  manually_corrected_fields?: string[];
  emergency_fund_status: string;
  loss_capacity_emergency_months?: number | null;
  goal_type: string | null;
  goal_name: string | null;
  goals?: ExtractedGoalItem[];
  target_corpus: number | null;
  preferred_sectors: string[];
  excluded_sectors: string[];
  sector_preference_mode?: string;
  preferred_securities?: Array<{
    company_name: string;
    resolved_symbol: string;
    exchange?: string;
  }>;
  excluded_securities?: Array<{
    company_name: string;
    resolved_symbol: string;
    exchange?: string;
  }>;
  sector_constraints?: Array<{
    sector: string;
    operator: string;
    value: number;
    unit: string;
  }>;
  conditional_constraints?: Array<{
    target: string;
    condition_text: string;
    constraint_type: string;
  }>;
  existing_holdings?: Array<{
    symbol: string;
    company_name?: string | null;
    quantity?: number | null;
    current_value?: number | null;
  }>;
  personal_details?: {
    full_name?: string | null;
    age?: number | null;
    age_range_label?: string | null;
    birth_year?: number | null;
    date_of_birth?: string | null;
    target_retirement_age?: number | null;
    goal_target_age?: number | null;
    potential_retirement_horizon_years?: number | null;
    derived_goal_horizon_months?: number | null;
    occupation?: string | null;
    income_stability?: string;
    financial_obligations?: string[];
    source_spans?: Record<string, string>;
  };
  eligible_for_portfolio_generation?: boolean;
  completion_status?: string;
  user_prompt: string;
}

export interface ProfileNLPExtractResponse {
  extraction_id?: string;
  draft_id?: string | null;
  request_id?: string;
  input_revision?: number;
  input_fingerprint?: string;
  analysis_mode?: "replace" | "continue";
  extraction_status?: "completed" | "partial" | "failed";
  completion_status?: string;
  risk_assessment_status?: string;
  eligible_for_portfolio_generation?: boolean;
  eligibility_blocking_reasons?: string[];
  missing_fields?: string[];
  ambiguous_fields?: string[];
  conflicting_fields?: string[];
  clarification_questions?: string[];
  clarification_items?: ClarificationQuestionItem[];
  validation_warnings?: string[];
  unsupported_requirements?: UnsupportedRequirementItem[];
  sector_preferences?: {
    include_sectors: string[];
    exclude_sectors: string[];
    sector_preference_mode: string;
    conditional_constraints?: Array<{
      target: string;
      condition_text: string;
      constraint_type: string;
    }>;
    sector_constraints?: Array<{
      sector: string;
      operator: string;
      value: number;
      unit: string;
    }>;
  };
  investor_profile_draft?: {
    field_evidence?: Record<string, ExtractedFieldMeta>;
    preliminary_analysis_only?: boolean;
    risk?: {
      stated_tolerance?: string | null;
      tolerance_category?: string;
      risk_capacity_status?: string;
      capacity_category?: string;
      risk_requirement_category?: string;
      risk_requirement_notes?: string | null;
      assessed_risk_category?: string;
      risk_assessment_status?: string;
      is_conflict_detected?: boolean;
      conflict_description?: string | null;
    };
  };
  saved_profile_diff?: SavedProfileDiffItem[];
  extraction_metadata?: {
    llm_used?: boolean;
    llm_model?: string;
    llm_status?: string;
    llm_error_reason?: string;
  };
  summary_text?: string;
  extracted_profile: ExtractedProfileData;
  mapped_option_codes: Record<string, string>;
  fiduciary_notes: string[];
  confidence_score?: number | null;
  extraction_method: string;
  resolved_questionnaire_answers?: Array<{
    question_id: string;
    question_code: string;
    question_text: string;
    selected_option_id: string;
    selected_option_code: string;
    selected_option_label: string;
    score: number;
  }>;
  saved_goal_id?: string | null;
  saved_risk_assessment_id?: string | null;
  draft_confirmed?: boolean;
}

export interface ExtractProfileRequestPayload {
  text: string;
  request_id?: string;
  input_revision?: number;
  input_fingerprint?: string;
  analysis_mode?: "replace" | "continue";
  base_draft_id?: string | null;
  followup_text?: string;
  structured_overrides?: Record<string, unknown>;
  force_refresh?: boolean;
}

/** Sends free-text investor input (or structured update payload) to the NLP profile extraction endpoint. */
export async function extractProfileFromText(
  textOrPayload: string | ExtractProfileRequestPayload,
  signal?: AbortSignal,
): Promise<ProfileNLPExtractResponse> {
  const payload: ExtractProfileRequestPayload =
    typeof textOrPayload === "string"
      ? { text: textOrPayload, analysis_mode: "replace" }
      : textOrPayload;
  const res = await fetch(`${API_BASE}/profile/extract-from-text`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      err.detail || "Failed to extract profile from natural language",
    );
  }
  return res.json();
}

/** Persists an incomplete NLP-extracted profile draft server-side with optional user notes. */
export async function saveProfileDraft(
  draftId: string,
  notes?: string,
): Promise<ProfileNLPExtractResponse> {
  const res = await fetch(`${API_BASE}/profile/drafts/${draftId}/save`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ notes }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to save incomplete profile draft");
  }
  return res.json();
}

/** Confirms an NLP profile draft at the given input revision, optionally saving goal and risk assessment. */
export async function confirmProfileDraft(
  draftId: string,
  payload: {
    input_revision: number;
    manual_edits?: Record<string, unknown>;
    confirm_overwrite_existing?: boolean;
    save_goal?: boolean;
    save_risk_assessment?: boolean;
  },
): Promise<ProfileNLPExtractResponse> {
  const res = await fetch(`${API_BASE}/profile/drafts/${draftId}/confirm`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to confirm investor profile draft");
  }
  return res.json();
}

export interface RiskOption {
  option_id: string;
  option_code: string;
  option_label: string;
  score: number;
  display_order: number;
}

export interface RiskQuestionGuidance {
  audience_label: string;
  helper_text: string;
  example_text: string;
  why_we_ask: string;
}

export interface RiskQuestion {
  question_id: string;
  question_code: string;
  question_text: string;
  answer_type: string;
  is_required?: boolean;
  scoring_config?: {
    weight?: number;
    category?: string;
  };
  guidance?: RiskQuestionGuidance | null;
  guidance_by_tier?: Record<string, RiskQuestionGuidance> | null;
  options: RiskOption[];
}

export type CanonicalRiskCategory =
  | "very_conservative"
  | "conservative"
  | "moderate"
  | "growth"
  | "aggressive";

export interface RiskAssessment {
  risk_assessment_id: string;
  risk_tolerance_score: number;
  risk_capacity_score: number;
  risk_category: CanonicalRiskCategory;
  assessment_status: string;
  completed_at: string;
}

export interface HoldingItem {
  security_id: string;
  symbol: string;
  security_name: string;
  sector_name: string;
  target_weight_pct: number;
  target_amount: number;
  shares_quantity: number;
  latest_price: number;
  decision_reason: string;
  actual_weight_pct?: number | null;
  data_source_code?: string | null;
  is_estimated_fundamentals?: boolean | null;
  pe_ratio?: number | null;
  roe_pct?: number | null;
  beta?: number | null;
  dividend_yield_pct?: number | null;
  debt_to_equity?: number | null;
  fundamental_as_of?: string | null;
  bse_scrip_code?: string | null;
  filing_url?: string | null;
  filing_source_label?: string | null;
}

export type HoldingAllocation = HoldingItem;

export interface ValidationItem {
  rule_code: string;
  result_status: string;
  severity: string;
  result_message: string;
  actual_value?: number;
  threshold_value?: number;
}

export interface EvidenceItem {
  evidence_id?: string;
  source_type?: string;
  source_name?: string;
  content_snippet?: string;
  relevance_score?: number;
}

export interface ExplanationItem {
  explanation_id: string;
  explanation_type: string;
  title: string;
  explanation_text: string;
  display_order: number;
  evidence?: EvidenceItem[];
  source_url?: string;
  evidence_title?: string;
}

export interface PortfolioVersion {
  portfolio_version_id: string;
  portfolio_id: string;
  portfolio_name?: string;
  version_number: number;
  version_status: string;
  investment_amount: number;
  currency_code: string;
  investment_horizon_months?: number | null;
  risk_category: string;
  expected_return_pct: number;
  expected_volatility_pct: number;
  diversification_score: number;
  generated_at: string;
  holdings: HoldingItem[];
  validation_status: string;
  validation_results: ValidationItem[];
  explanations: ExplanationItem[];
  unallocated_cash?: number | null;
  total_invested?: number | null;
  estimated_buy_costs?: {
    broker_profile_id?: string;
    exchange?: string;
    total_estimated_cost_inr?: number;
    estimated_cost_pct_of_invested?: number;
    net_cash_after_estimated_costs_inr?: number;
    note?: string;
  } | null;
  applied_constraints?: Record<string, number | null>;
  agent_summary?: Array<{
    step?: string;
    timestamp?: string;
    model?: string;
    llm_used?: boolean;
    passed?: boolean;
    decision?: string;
    rework_count?: number;
    replacement_tickers?: string[];
  }>;
  macro_summary?: {
    regime?: string | null;
    macro_summary?: string | null;
    indicators?: Record<string, unknown> | null;
    data_as_of?: string | null;
  } | null;
  news_summary?: {
    sentiment_score?: number | null;
    summary?: string | null;
    governance_flags?: Array<{ headline?: string; severity?: string; symbols?: string[]; risk_category?: string }>;
  } | null;
  universe_exclusion_audit?: {
    summary?: Record<string, number>;
    total_evaluated?: number;
    total_eligible?: number;
    total_excluded?: number;
  } | null;
  rejected_candidates?: Array<{ security_id?: string; symbol?: string; sector_name?: string; reason?: string }>;
  optimization_provenance?: string | null;
  beta_constraint_status?: string | null;
}

export interface ScenarioResult {
  scenario_code: string;
  scenario_name: string;
  scenario_type: string;
  baseline_value: number;
  stressed_value: number;
  loss_amount: number;
  loss_pct: number;
  impact_summary: string;
}

export interface RebalanceSuggestion {
  security_id: string;
  symbol: string;
  action: "buy" | "sell" | "hold";
  current_quantity: number;
  target_quantity: number;
  quantity_change: number;
  current_value: number;
  target_value: number;
  change_value: number;
  explanation: string;
  current_weight_pct?: number;
  target_weight_pct?: number;
  latest_price?: number;
}

export interface CurrentHoldingDetail {
  symbol: string;
  security_name: string;
  sector_name: string;
  quantity: number;
  latest_price: number;
  current_value: number;
  weight_pct: number;
  average_purchase_price?: number | null;
  invested_amount?: number | null;
  unrealized_pnl?: number | null;
  unrealized_pnl_pct?: number | null;
}

export interface ParsedHoldingPreview {
  row_number: number;
  symbol: string;
  security_name: string;
  exchange: string;
  quantity: number;
  average_purchase_price?: number | null;
  latest_market_price: number;
  current_market_value: number;
  unrealized_pnl?: number | null;
  unrealized_pnl_pct?: number | null;
  sector_name: string;
}

export interface InvalidRowError {
  row_number: number;
  raw_symbol?: string | null;
  error: string;
}

export interface PortfolioImportPreviewResponse {
  status: string;
  source_type: string;
  filename?: string | null;
  total_rows: number;
  valid_count: number;
  error_count: number;
  can_commit: boolean;
  total_estimated_value: number;
  valid_holdings: ParsedHoldingPreview[];
  invalid_rows: InvalidRowError[];
}

export interface DiagnosisResult {
  portfolio_diagnosis_id: string;
  existing_portfolio_id: string;
  portfolio_name: string;
  total_market_value: number;
  warnings: string[];
  current_metrics: Record<string, number | string>;
  target_metrics: Record<string, number | string>;
  rebalance_turnover_pct: number;
  unallocated_cash: number;
  suggestions: RebalanceSuggestion[];
  current_holdings?: CurrentHoldingDetail[];
  rebalance_status?: "no_trades_required" | "rebalance_proposed" | string;
  trades_required_count?: number;
  created_at: string;
}

export interface DataFreshnessMetadata {
  freshness_tier: string;
  badge_label: string;
  latest_price_date?: string | null;
  price_age_days?: number | null;
  last_ingestion_at?: string | null;
  source_label: string;
  market_regime: string;
  india_vix: number;
  market_direction: string;
  recommended_cash_buffer_pct: number;
  provider_tier?: string;
  vix_data_quality?: string | null;
  direction_data_quality?: string | null;
  is_realtime_licensed?: boolean;
  executable_quote?: boolean;
  commercial_redistribution_permitted?: boolean;
  market_open: boolean;
  market_session_status: string;
  market_session_label: string;
  ist_timestamp: string;
}

export interface StrategyPerformance {
  strategy_name: string;
  weighting_summary?: string;
  annualized_return_pct: number;
  annualized_volatility_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  diversification_score: number;
  ending_value?: number;
  backtest_mode?: string;
  trading_days_evaluated?: number;
  equity_curve?: Array<{ day: number; date: string; value: number }>;
}

export interface BenchmarkComparison {
  evaluation_date: string;
  risk_category: string;
  investment_capital: number;
  strategies: Record<string, StrategyPerformance>;
  key_findings: string[];
  methodology_notes: string;
}

export interface VersionMetricSnapshot {
  portfolio_id?: string;
  portfolio_name?: string;
  version_id: string;
  version_number: number;
  risk_category?: string;
  investment_amount: number;
  expected_return_pct: number;
  expected_volatility_pct: number;
  diversification_score: number;
  holdings_count?: number;
}

export interface HoldingComparisonItem {
  symbol: string;
  security_name: string;
  sector_name: string;
  weight_version_a: number;
  weight_version_b: number;
  weight_delta: number;
  shares_version_a?: number;
  shares_version_b?: number;
  status?: "both" | "added_in_b" | "removed_in_b" | string;
}

export interface NarratedChangeLogEntry {
  from_version_number?: number | null;
  to_version_number?: number;
  generated_at?: string | null;
  headline: string;
  summary_text: string;
  counts: {
    added: number;
    removed: number;
    increased: number;
    trimmed: number;
    unchanged: number;
  };
  metric_impacts: string[];
  position_actions: Array<{
    action: string;
    symbol: string;
    narrative: string;
  }>;
}

export interface PortfolioComparisonResult {
  portfolio_id: string;
  version_a: VersionMetricSnapshot;
  version_b: VersionMetricSnapshot;
  deltas: {
    delta_return_pct: number;
    delta_volatility_pct: number;
    delta_diversification: number;
  };
  holdings_comparison: HoldingComparisonItem[];
  change_log?: NarratedChangeLogEntry;
}

export interface PortfolioVersionSummaryItem {
  portfolio_version_id: string;
  version_number: number;
  version_status: string;
  risk_category?: string;
  investment_amount: number;
  validation_status?: string;
  generated_at: string;
}

export interface PortfolioSummary {
  portfolio_id: string;
  portfolio_name: string;
  user_id: string;
  latest_version?: PortfolioVersion;
  versions_count?: number;
  version_history?: PortfolioVersionSummaryItem[];
  created_at: string;
}

export interface ExistingPortfolioItem {
  existing_portfolio_id: string;
  portfolio_name: string;
  user_id: string;
  created_at: string;
}

// User Profile & Goals
export async function fetchProfile(): Promise<UserProfile> {
  const res = await fetch(`${API_BASE}/profile`, { headers: getHeaders() });
  if (!res.ok) throw new Error("Failed to fetch investor profile");
  return res.json();
}

/** Patches the authenticated investor's profile preferences and personal metadata. */
export async function updateProfile(
  data: Partial<UserProfile>,
): Promise<UserProfile> {
  const res = await fetch(`${API_BASE}/profile`, {
    method: "PATCH",
    headers: getHeaders(),
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Failed to update profile");
  return res.json();
}

/** Retrieves the list of active suitability risk-profiling questions and weighted options. */
export async function fetchRiskQuestions(experienceLevel?: string): Promise<RiskQuestion[]> {
  const qs = experienceLevel
    ? `?experience_level=${encodeURIComponent(experienceLevel)}`
    : "";
  const res = await fetch(`${API_BASE}/risk-questions${qs}`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to load risk questions");
  return res.json();
}

/** Submits selected risk-question answers and returns the computed SEBI-aligned risk assessment. */
export async function submitRiskAssessment(
  answers: Array<{ question_id: string; selected_option_id: string }>,
): Promise<RiskAssessment> {
  const res = await fetch(`${API_BASE}/risk-assessments`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ answers }),
  });
  if (!res.ok) throw new Error("Failed to submit risk assessment");
  return res.json();
}

/** Loads the investor's most recent risk assessment, returning null on HTTP 404. */
export async function fetchLatestAssessment(): Promise<RiskAssessment | null> {
  const res = await fetch(`${API_BASE}/risk-assessments/latest`, {
    headers: getHeaders(),
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("Failed to load latest assessment");
  return res.json();
}

/** Fetches all financial goals saved under the authenticated investor account. */
export async function fetchGoals(): Promise<FinancialGoal[]> {
  const res = await fetch(`${API_BASE}/goals`, { headers: getHeaders() });
  if (!res.ok) throw new Error("Failed to fetch goals");
  return res.json();
}

/** Creates a new financial goal with name, goal type, and target corpus amount. */
export async function createGoal(data: {
  goal_name: string;
  goal_type: string;
  target_amount: number;
}): Promise<FinancialGoal> {
  const res = await fetch(`${API_BASE}/goals`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error("Failed to create goal");
  return res.json();
}

// Portfolio Generation & Versions
export async function generatePortfolio(payload: {
  portfolio_name?: string;
  investment_amount: number;
  investment_horizon_months: number;
  risk_category?: string;
  risk_assessment_id?: string;
  nlp_draft_id?: string;
  preferences?: {
    excluded_sectors?: string[];
    preferred_sectors?: string[];
    included_sectors_only?: string[];
    sector_preference_mode?: string;
    excluded_instruments?: string[];
    excluded_securities?: string[];
    max_single_stock_weight_pct?: number;
    max_sector_weight_pct?: number;
    min_stocks_count?: number;
  };
  user_prompt?: string;
}): Promise<PortfolioVersion> {
  const res = await fetch(`${API_BASE}/portfolio-generation-requests`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Portfolio generation failed");
  }
  return res.json();
}

/** Retrieves summaries and version histories of all portfolios owned by the investor. */
export async function fetchPortfolios(): Promise<PortfolioSummary[]> {
  const res = await fetch(`${API_BASE}/portfolios`, { headers: getHeaders() });
  if (!res.ok) throw new Error("Failed to fetch portfolios");
  return res.json();
}

/** Fetches structured explanation entries for a specific generated portfolio version. */
export async function fetchExplanations(
  portfolioId: string,
  versionId: string,
): Promise<ExplanationItem[]> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/versions/${versionId}/explanations`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) throw new Error("Failed to fetch explanations");
  return res.json();
}

/** Lists all versions for a given portfolio ID, returning an empty array on failure. */
export async function fetchPortfolioVersions(
  portfolioId: string,
): Promise<PortfolioVersion[]> {
  const res = await fetch(`${API_BASE}/portfolios/${portfolioId}/versions`, {
    headers: getHeaders(),
  });
  if (!res.ok) return [];
  return res.json();
}

/** Loads the full holdings and metadata payload for a specific portfolio version ID. */
export async function fetchPortfolioVersion(
  portfolioId: string,
  versionId: string,
): Promise<PortfolioVersion> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/versions/${versionId}`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) throw new Error("Failed to load portfolio version");
  return res.json();
}

/** Compares two portfolio versions side by side (within one portfolio or across portfolios). */
export async function comparePortfolioVersions(
  portfolioId: string | null | undefined,
  versionAId: string,
  versionBId: string,
): Promise<PortfolioComparisonResult> {
  const endpoint = portfolioId
    ? `${API_BASE}/portfolios/${portfolioId}/compare`
    : `${API_BASE}/portfolios/compare`;
  const res = await fetch(endpoint, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({
      version_a_id: versionAId,
      version_b_id: versionBId,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to compare versions");
  }
  return res.json();
}

/** Executes a macro shock or sector drawdown stress test against the specified portfolio. */
export async function runScenarioStressTest(
  portfolioId: string,
  payload: {
    scenario_type: string;
    scenario_name: string;
    drop_pct: number;
    affected_sector?: string;
  },
): Promise<ScenarioResult> {
  const res = await fetch(`${API_BASE}/portfolios/${portfolioId}/scenarios`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      err.detail || "Failed to execute scenario stress simulation",
    );
  }
  return res.json();
}

// Diagnosis & Rebalancing
export async function downloadCsvTemplate(): Promise<string> {
  const res = await fetch(`${API_BASE}/diagnosis/csv-template`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to download CSV template");
  return res.text();
}

/** Uploads an external broker holdings CSV file for server-side parsing and preview validation. */
export async function uploadHoldingsCsv(
  file: File,
): Promise<PortfolioImportPreviewResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const headers = getHeaders();
  // Let the browser set the multi-part boundary
  delete (headers as Record<string, string>)["Content-Type"];

  const res = await fetch(`${API_BASE}/diagnosis/upload-csv`, {
    method: "POST",
    headers,
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to process CSV upload");
  }
  return res.json();
}

/** Uploads an optionally password-protected CAS PDF statement for holdings extraction and preview. */
export async function uploadCasPdf(
  file: File,
  password?: string,
): Promise<PortfolioImportPreviewResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (password && password.trim()) {
    formData.append("password", password.trim());
  }
  const headers = getHeaders();
  delete (headers as Record<string, string>)["Content-Type"];

  const res = await fetch(`${API_BASE}/diagnosis/upload-cas`, {
    method: "POST",
    headers,
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to parse Demat CAS PDF statement");
  }
  return res.json();
}

/** Parses pasted holdings text (ticker/quantity lines) into a validated import preview. */
export async function parseHoldingsText(
  text: string,
  sourceType: string = "copy_paste",
): Promise<PortfolioImportPreviewResponse> {
  const res = await fetch(`${API_BASE}/diagnosis/parse-text`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ text, source_type: sourceType }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to parse holdings text");
  }
  return res.json();
}

/** Saves an external Demat portfolio snapshot so it can be diagnosed against target allocations. */
export async function createExistingPortfolio(payload: {
  portfolio_name: string;
  holdings: Array<{
    symbol: string;
    quantity: number;
    average_purchase_price?: number;
  }>;
}): Promise<{ existing_portfolio_id: string; portfolio_name: string }> {
  const res = await fetch(`${API_BASE}/diagnosis/portfolios`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("Failed to register existing portfolio");
  return res.json();
}

/** Lists all saved external Demat portfolios belonging to the authenticated investor. */
export async function listExistingPortfolios(): Promise<
  ExistingPortfolioItem[]
> {
  const res = await fetch(`${API_BASE}/diagnosis/portfolios`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to list existing portfolios");
  return res.json();
}

/** Runs diagnostic scoring and rebalancing gap analysis on a saved external Demat portfolio. */
export async function analyzeExistingPortfolio(
  existingPortfolioId: string,
  riskCategory: string = "moderate",
): Promise<DiagnosisResult> {
  const res = await fetch(
    `${API_BASE}/diagnosis/analyze/${encodeURIComponent(existingPortfolioId)}?risk_category=${encodeURIComponent(riskCategory)}`,
    {
      method: "POST",
      headers: getHeaders(),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Diagnosis failed");
  }
  return res.json();
}

// Benchmark Evaluation
export async function fetchBenchmarkEvaluation(
  riskCategory: string = "moderate",
  amount: number = 100000,
): Promise<BenchmarkComparison> {
  const res = await fetch(
    `${API_BASE}/portfolios/benchmark-evaluation?risk_category=${encodeURIComponent(riskCategory)}&amount=${encodeURIComponent(String(amount))}`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) throw new Error("Failed to load benchmark evaluation");
  return res.json();
}

// Conversational Fiduciary Assistant & Dynamic Stress Testing (FR-D01 & FR-D08)
export interface HoldingImpact {
  symbol: string;
  security_name: string;
  sector_name: string;
  weight_pct: number;
  simulated_change_pct: number;
  contribution_to_loss_pct: number;
  role_description: string;
}

export interface ScenarioSimulationDetail {
  scenario_title: string;
  scenario_type: string;
  baseline_value: number;
  stressed_value: number;
  loss_amount: number;
  loss_pct: number;
  cushion_effect: string;
  historical_recovery_context: string;
  holding_impacts: HoldingImpact[];
}

export interface ChatHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface PortfolioChatResponse {
  reply: string;
  scenario_simulation?: ScenarioSimulationDetail | null;
  suggested_followups: string[];
  intent?: string | null;
  session_id?: string | null;
}

/** Sends a question and optional chat history to the portfolio-scoped AI Fiduciary Copilot endpoint. */
export async function chatWithPortfolioAssistant(
  portfolioId: string,
  message: string,
  history?: ChatHistoryMessage[],
  sessionId?: string,
): Promise<PortfolioChatResponse> {
  const res = await fetch(`${API_BASE}/portfolios/${portfolioId}/chat`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ message, history, session_id: sessionId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      err.detail || "Failed to communicate with fiduciary assistant",
    );
  }
  return res.json();
}

/** Sends a general or contextual investment question to the top-level /chat assistant endpoint. */
export async function chatWithGeneralAssistant(
  message: string,
  history?: ChatHistoryMessage[],
  sessionId?: string,
  portfolioId?: string,
  existingPortfolioId?: string,
): Promise<PortfolioChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({
      message,
      history,
      session_id: sessionId,
      portfolio_id: portfolioId,
      existing_portfolio_id: existingPortfolioId,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to communicate with assistant");
  }
  return res.json();
}

// ============================================================
// Stock-Specific "Ask AI Why?" API Methods (FR-D01 & Deliberation)
// ============================================================

export interface TwoLevelParameterExplanation {
  parameter_name: string;
  value: string;
  unit: string;
  level_1_summary: {
    what_it_means: string;
    why_it_matters: string;
    how_to_interpret: string;
    why_it_matters_for_portfolio: string;
  };
  level_2_deep_dive: {
    detailed_definition: string;
    purpose: string;
    actual_value: string;
    interpretation: string;
    benchmark_comparison: string;
    calculation_methodology: string;
    why_favorable_or_unfavorable: string;
    investment_implications: string;
    portfolio_implications: string;
    limitations: string;
    evidence_source: string;
    observation_date: string;
    verification_status: string;
  };
}

export interface StockWhyExplanationResponse {
  portfolio_id: string;
  version_id: string;
  symbol: string;
  company_name: string;
  sector: string;
  current_price: number;
  shares_quantity: number;
  target_weight_pct: number;
  target_amount: number;
  actual_allocated_amount: number;
  unallocated_cash: number;
  portfolio_capital: number;
  portfolio_unallocated_cash: number;
  section_1_why_selected: {
    title: string;
    company_name: string;
    symbol: string;
    sector: string;
    portfolio_role: string;
    core_thesis: string;
    alternatives_evaluated: string;
    investor_alignment: string;
  };
  section_2_fundamental_analysis: {
    title: string;
    parameters: TwoLevelParameterExplanation[];
    fiduciary_summary: string;
  };
  section_3_valuation_analysis: {
    title: string;
    trailing_pe: number;
    industry_pe_median: number;
    three_year_cagr_pct: number;
    dividend_yield_pct: number;
    valuation_verdict: string;
    multiple_expansion_potential: string;
    multiple_compression_risk: string;
  };
  section_4_market_and_sector: {
    title: string;
    sector: string;
    sector_headwinds_tailwinds: string;
    relative_performance_vs_nifty: string;
    sector_concentration_check: string;
  };
  section_5_macro_and_news: {
    title: string;
    rbi_monetary_policy_impact: string;
    inflation_and_gdp_context: string;
    primary_filing_url?: string;
    nse_filing_url?: string;
    bse_filing_url?: string;
    ir_portal_url?: string;
    verified_exchange_filings: Array<{
      exchange: string;
      filing_type: string;
      date: string;
      status: string;
      summary: string;
      portal_url?: string;
    }>;
  };
  section_6_risk_analysis: {
    title: string;
    systematic_risk: string;
    idiosyncratic_risks: string[];
    stress_test_simulations: {
      broad_market_shock_minus_20: {
        scenario: string;
        projected_stock_impact_pct: string;
        containment_strategy: string;
      };
      sector_headwind_minus_15: {
        scenario: string;
        projected_portfolio_impact_pct: string;
        containment_strategy: string;
      };
    };
  };
  section_7_why_this_allocation: {
    title: string;
    target_weight_pct: number;
    target_amount: number;
    current_price: number;
    shares_quantity: number;
    actual_allocated_amount: number;
    unallocated_cash_remainder: number;
    math_proof: string;
    why_not_higher: string;
    why_not_lower: string;
    whole_share_enforcement: string;
  };
  section_8_agent_contributions: {
    title: string;
    contributions: Array<{
      agent_name: string;
      role: string;
      finding: string;
    }>;
  };
  section_9_what_could_make_this_wrong: {
    title: string;
    thesis_invalidation_catalysts: string[];
    monitoring_triggers: string;
  };
  section_10_final_conclusion: {
    title: string;
    executive_summary: string;
    suitability_statement: string;
    primary_risk_to_monitor: string;
  };
  suggested_followups: string[];
  data_freshness?: DataFreshnessMetadata;
}

export interface StockWhyChatResponse {
  reply: string;
  symbol: string;
  company_name: string;
  suggested_followups: string[];
}

/** Retrieves the 10-section equity research rationale for a single holding in a portfolio version. */
export async function fetchStockWhyExplanation(
  portfolioId: string,
  versionId: string,
  symbol: string,
): Promise<StockWhyExplanationResponse> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/versions/${versionId}/stocks/${encodeURIComponent(symbol)}/why`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to fetch explanation for ${symbol}`);
  }
  return res.json();
}

/** Posts a follow-up question scoped to one stock within a specific portfolio version. */
export async function sendStockWhyChat(
  portfolioId: string,
  versionId: string,
  symbol: string,
  message: string,
  history?: Array<{ role: string; content: string }>,
): Promise<StockWhyChatResponse> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/versions/${versionId}/stocks/${encodeURIComponent(symbol)}/chat`,
    {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify({ message, history }),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Failed to chat about ${symbol}`);
  }
  return res.json();
}

// ============================================================
// Auth & Verification API Methods (4.3 & 4.4)
// ============================================================

export async function requestVerification(
  recipient: string,
  codeType: "email_verification" | "mobile_verification" = "email_verification",
) {
  const res = await fetch(`${API_BASE}/auth/request-verification`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ recipient, code_type: codeType }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to request verification code");
  }
  return res.json();
}

/** Submits an email or mobile OTP verification code to verify the investor's contact method. */
export async function verifyCode(
  recipient: string,
  code: string,
  codeType: "email_verification" | "mobile_verification" = "email_verification",
) {
  const res = await fetch(`${API_BASE}/auth/verify-code`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ recipient, code, code_type: codeType }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Verification failed");
  }
  return res.json();
}

/** Requests password-reset instructions for the specified investor email address. */
export async function forgotPassword(email: string) {
  const res = await fetch(`${API_BASE}/auth/forgot-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to send reset instructions");
  }
  return res.json();
}

/** Resets the investor's password using the emailed verification code and new password. */
export async function resetPassword(
  email: string,
  code: string,
  newPassword: string,
) {
  const res = await fetch(`${API_BASE}/auth/reset-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, code, new_password: newPassword }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to reset password");
  }
  return res.json();
}

/** Calls the server logout endpoint best-effort and clears the local JWT token state. */
export async function logoutUser() {
  try {
    await fetch(`${API_BASE}/auth/logout`, {
      method: "POST",
      headers: getHeaders(),
    });
  } catch {
    // Ignore network errors on logout
  }
  setAuthToken(null);
}

// ============================================================
// Profile History & Market Regime Methods (5.7, 6.11, 6.4, 6.5)
// ============================================================

export interface UserProfileVersion {
  profile_version_id: string;
  user_id: string;
  version_number: number;
  display_name: string | null;
  country_code: string;
  preferred_currency: string;
  investment_experience: string | null;
  investment_knowledge_level: string | null;
  change_summary: string | null;
  created_at: string;
}

/** Fetches historical investor profile revision snapshots, returning an empty list on error. */
export async function getProfileVersions(): Promise<UserProfileVersion[]> {
  const res = await fetch(`${API_BASE}/profile/versions`, {
    headers: getHeaders(),
  });
  if (!res.ok) return [];
  return res.json();
}

export interface MarketRegimeData {
  regime: "BULL" | "NORMAL" | "CALM" | "MODERATE" | "VOLATILE" | "EXTREME";
  india_vix: number;
  realized_volatility_pct: number;
  risk_multiplier: number;
  cash_buffer_pct: number;
  max_single_stock_tilt: number;
  description: string;
  guidance: string;
  as_of: string;
}

/** Fetches the active India VIX market volatility regime (optionally evaluated at a custom VIX level). */
export async function getMarketRegime(vix?: number): Promise<MarketRegimeData> {
  const url =
    vix != null
      ? `${API_BASE}/market-data/regime?vix=${vix}`
      : `${API_BASE}/market-data/regime`;
  const res = await fetch(url);
  if (!res.ok) throw new Error("Failed to fetch market regime");
  return res.json();
}

/** Retrieves latest domestic and global macroeconomic indicators from the market-data API. */
export async function getMacroIndicators() {
  const res = await fetch(`${API_BASE}/market-data/macro-indicators`);
  if (!res.ok) throw new Error("Failed to fetch macro indicators");
  return res.json();
}

/** Validates and returns a safe http/https external URL, or null for unsafe schemes like javascript:. */
export function safeExternalHref(rawUrl: string | null | undefined): string | null {
  if (!rawUrl || typeof rawUrl !== "string") return null;
  const trimmed = rawUrl.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === "https:" || parsed.protocol === "http:") {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

/** Fetches market news items globally or filtered to an optional stock symbol. */
export async function getMarketNews(symbol?: string) {
  const url = symbol
    ? `${API_BASE}/market-data/news?symbol=${encodeURIComponent(symbol.trim())}`
    : `${API_BASE}/market-data/news`;
  const res = await fetch(url);
  if (!res.ok) throw new Error("Failed to fetch market news");
  return res.json();
}

export interface TradeOrder {
  symbol: string;
  security_name: string;
  sector_name: string;
  exchange: string;
  action: "BUY" | "SELL";
  shares_quantity: number;
  limit_price: number;
  order_type: string;
  product: string;
  target_weight_pct: number;
  allocated_amount: number;
}

export interface TradeBasketExport {
  portfolio_id: string;
  version_id: string;
  version_number: number;
  investment_amount: number;
  total_invested: number;
  unallocated_cash: number;
  total_orders: number;
  orders: TradeOrder[];
  generated_at: string;
}

/** Exports execution orders for a portfolio version as JSON, standard CSV, or Zerodha basket CSV. */
export async function exportPortfolioOrders(
  portfolioId: string,
  versionId: string,
  format: "json" | "csv" | "zerodha_csv" = "json",
): Promise<TradeBasketExport | string> {
  const url = `${API_BASE}/portfolios/${portfolioId}/versions/${versionId}/export-orders?export_format=${format}`;
  const res = await fetch(url, { headers: getHeaders() });
  if (!res.ok) throw new Error("Failed to export portfolio orders");
  if (format === "csv" || format === "zerodha_csv") {
    return res.text();
  }
  return res.json();
}

/**
 * Permanently deletes an individual investor portfolio and all dependent records.
 */
export async function deletePortfolio(
  portfolioId: string,
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(`${API_BASE}/portfolios/${portfolioId}`, {
    method: "DELETE",
    headers: getHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to delete portfolio");
  }
  return res.json();
}

/**
 * Permanently deletes multiple selected portfolios in a single batch operation.
 */
export async function deletePortfoliosBatch(
  portfolioIds: string[],
): Promise<{ success: boolean; deleted_count: number; message: string }> {
  const res = await fetch(`${API_BASE}/portfolios/batch-delete`, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify({ portfolio_ids: portfolioIds }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to delete selected portfolios");
  }
  return res.json();
}

/**
 * Permanently deletes ALL portfolios belonging to the authenticated user.
 */
export async function deleteAllPortfolios(): Promise<{
  success: boolean;
  deleted_count: number;
  message: string;
}> {
  const res = await fetch(`${API_BASE}/portfolios`, {
    method: "DELETE",
    headers: getHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to delete all portfolios");
  }
  return res.json();
}

/**
 * Permanently deletes an imported / diagnosed portfolio and its diagnoses.
 */
export async function deleteImportedPortfolio(
  portfolioId: string,
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(`${API_BASE}/diagnosis/portfolios/${portfolioId}`, {
    method: "DELETE",
    headers: getHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to delete imported portfolio");
  }
  return res.json();
}

/**
 * Exports all user data, profiles, preferences, financial goals, risk assessments,
 * and portfolio versions as structured JSON (GDPR & SEBI data portability).
 */
export async function exportUserData(): Promise<Record<string, unknown>> {
  const res = await fetch(`${API_BASE}/profile/export`, {
    headers: getHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to export user data");
  }
  return res.json();
}

/**
 * Permanently deletes the investor account, active tokens, and all associated personal data.
 */
export async function deleteAccount(payload: {
  password?: string;
  confirmationPhrase: string;
}): Promise<{ success: boolean; message: string }> {
  const res = await fetch(`${API_BASE}/profile/delete-account`, {
    method: "POST",
    headers: getHeaders(true),
    body: JSON.stringify({
      password: payload.password || undefined,
      confirmation_phrase: payload.confirmationPhrase,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to delete account");
  }
  return res.json();
}

// ============================================================
// Diagnosis AI Copilot Interfaces & API Methods
// ============================================================

export interface DiagnosisProblemItem {
  issue: string;
  policy_origin: string;
  impact: string;
}

export interface DiagnosisTradeExplanation {
  symbol: string;
  company_name: string;
  sector: string;
  action: "BUY" | "SELL" | "HOLD" | string;
  current_quantity: number;
  current_value: number;
  current_weight_pct: number;
  target_quantity: number;
  target_value: number;
  target_weight_pct: number;
  proposed_trade_quantity: number;
  reference_price: number;
  estimated_trade_value: number;
  remaining_quantity: number;
  reason: string;
}

export interface DiagnosisMetricComparison {
  current: string | number;
  proposed: string | number;
}

export interface DiagnosisBeforeAfterComparison {
  total_portfolio_value: DiagnosisMetricComparison;
  holdings_count: DiagnosisMetricComparison;
  largest_stock_weight: DiagnosisMetricComparison;
  it_sector_exposure: DiagnosisMetricComparison;
  diversification_score: DiagnosisMetricComparison;
  cash_remaining: DiagnosisMetricComparison;
  [key: string]: DiagnosisMetricComparison;
}

export interface DiagnosisCopilotExplanation {
  existing_portfolio_id: string;
  diagnosis_id: string;
  portfolio_name: string;
  total_market_value: number;
  effective_stock_limit: number;
  effective_sector_limit: number;
  unallocated_cash: number;
  rebalance_turnover_pct: number;
  section_1_portfolio_summary: string;
  section_2_problems_identified: DiagnosisProblemItem[];
  section_3_proposed_trades: DiagnosisTradeExplanation[];
  section_4_why_recommended: string[];
  section_5_before_after_comparison: DiagnosisBeforeAfterComparison;
  section_6_remaining_risks: string[];
  section_7_final_fiduciary_summary: string;
  suggested_followups: string[];
}

export interface DiagnosisChatResponse {
  reply: string;
  portfolio_name: string;
  suggested_followups: string[];
}

/**
 * Fetches the 7-part AI Copilot explanation for an imported brokerage portfolio diagnosis.
 */
export async function fetchDiagnosisExplanation(
  existingPortfolioId: string,
): Promise<DiagnosisCopilotExplanation> {
  const res = await fetch(
    `${API_BASE}/diagnosis/${existingPortfolioId}/explanation`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to load diagnosis explanation");
  }
  return res.json();
}

/**
 * Chats with the Diagnosis Copilot regarding an imported portfolio's rebalancing plan.
 */
export async function sendDiagnosisChat(
  existingPortfolioId: string,
  message: string,
  history?: Array<{ role: string; content: string }>,
): Promise<DiagnosisChatResponse> {
  const res = await fetch(`${API_BASE}/diagnosis/${existingPortfolioId}/chat`, {
    method: "POST",
    headers: getHeaders(true),
    body: JSON.stringify({ message, history }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      err.detail || "Failed to communicate with diagnosis copilot",
    );
  }
  return res.json();
}

export interface AppNotification {
  notification_id: string;
  notification_type: string;
  title: string;
  message: string;
  delivery_channel: string;
  delivery_status: string;
  created_at: string;
  sent_at?: string | null;
  read_at?: string | null;
  dismissed_at?: string | null;
  metadata?: Record<string, unknown>;
}

/** Retrieves investor notifications (optionally filtered to unread items), returning [] on error. */
export async function fetchNotifications(
  unreadOnly = false,
): Promise<AppNotification[]> {
  const res = await fetch(
    `${API_BASE}/notifications?unread_only=${unreadOnly}`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) return [];
  return res.json();
}

/** Fetches the count of unread investor notifications, returning 0 on request failure. */
export async function fetchUnreadNotificationCount(): Promise<number> {
  const res = await fetch(`${API_BASE}/notifications/unread-count`, {
    headers: getHeaders(),
  });
  if (!res.ok) return 0;
  const data = await res.json();
  return data.unread_count || 0;
}

/** Marks a single notification read via PUT and returns whether the request succeeded. */
export async function markNotificationRead(
  notificationId: string,
): Promise<boolean> {
  const res = await fetch(`${API_BASE}/notifications/${notificationId}/read`, {
    method: "PUT",
    headers: getHeaders(),
  });
  return res.ok;
}

/** Marks every notification for the current investor as read via PUT. */
export async function markAllNotificationsRead(): Promise<boolean> {
  const res = await fetch(`${API_BASE}/notifications/mark-all-read`, {
    method: "PUT",
    headers: getHeaders(),
  });
  return res.ok;
}

/** Deletes/dismisses a single notification record and returns whether the request succeeded. */
export async function dismissNotification(
  notificationId: string,
): Promise<boolean> {
  const res = await fetch(`${API_BASE}/notifications/${notificationId}`, {
    method: "DELETE",
    headers: getHeaders(),
  });
  return res.ok;
}

// -----------------------------------------------------------------------------
// PORTFOLIO MONITORING & REBALANCING (FR-C07, FR-C08)
// -----------------------------------------------------------------------------

export interface HoldingMonitoringData {
  security_id: string;
  symbol: string;
  company_name: string;
  sector_name: string;
  shares_quantity: number;
  latest_price: number;
  current_value: number;
  target_weight_pct: number;
  current_weight_pct: number;
  weight_drift_pct: number;
  abs_drift_pct: number;
  target_value: number;
  pnl_amount: number;
  pnl_pct: number;
  drift_status: "ALIGNED" | "MILD_DRIFT" | "SEVERE_DRIFT";
}

export interface SectorExposureData {
  sector_name: string;
  current_value: number;
  current_weight_pct: number;
  target_weight_pct: number;
  sector_drift_pct: number;
}

export interface PortfolioMonitoringResponse {
  portfolio_id: string;
  portfolio_name: string;
  as_of_date: string;
  total_equity_value: number;
  unallocated_cash: number;
  total_portfolio_value: number;
  holdings_count: number;
  max_weight_drift_pct: number;
  rebalance_recommended: boolean;
  health_status:
    | "HEALTHY"
    | "OPTIMAL"
    | "MILD_DRIFT"
    | "ACTION_REQUIRED"
    | "REBALANCE_RECOMMENDED";
  rebalance_reasons: string[];
  holdings: HoldingMonitoringData[];
  sector_exposures: SectorExposureData[];
  concentration_audit: {
    single_stock_violations: Array<{
      symbol?: string;
      current_weight_pct?: number;
      limit_pct?: number;
      [key: string]: unknown;
    }>;
    sector_violations: Array<{
      sector?: string;
      current_weight_pct?: number;
      limit_pct?: number;
      [key: string]: unknown;
    }>;
    is_compliant: boolean;
  };
  data_freshness?: DataFreshnessMetadata;
}

export interface RebalanceTradeItem {
  security_id: string;
  symbol: string;
  company_name: string;
  sector: string;
  current_quantity: number;
  target_quantity: number;
  trade_quantity: number;
  quantity_change?: number;
  action: "BUY" | "SELL" | "HOLD";
  reference_price: number;
  latest_price?: number;
  trade_value: number;
  current_weight_pct: number;
  target_weight_pct: number;
  post_rebalance_weight_pct?: number;
  drift_pct?: number;
  rationale: string;
}

export interface PostRebalanceSectorItem {
  sector: string;
  post_rebalance_weight_pct: number;
  policy_cap_pct: number;
  within_limit: boolean;
}

export interface RebalanceTransactionCosts {
  total_estimated_costs?: number;
  brokerage?: number;
  stt?: number;
  stt_ctt?: number;
  exchange_charges?: number;
  exchange_turnover_charges?: number;
  gst?: number;
  stamp_duty?: number;
  sebi_charges?: number;
  sebi_turnover_fees?: number;
  net_cash_impact?: number;
  broker_name?: string;
  broker_profile?: string;
}

export interface RebalancePreviewResponse {
  portfolio_id: string;
  portfolio_name: string;
  trigger_status: "REBALANCE_TRIGGERED" | "NO_ACTION_REQUIRED";
  triggers_breached: string[];
  total_portfolio_value: number;
  current_cash?: number;
  post_rebalance_cash: number;
  total_post_rebalance_invested?: number;
  unallocated_cash_post_rebalance?: number;
  trades_count: number;
  trades_required_count?: number;
  turnover_amount: number;
  turnover_pct: number;
  trades: RebalanceTradeItem[];
  post_rebalance_sectors?: PostRebalanceSectorItem[];
  transaction_costs?: RebalanceTransactionCosts;
  non_custodial_disclosure?: string;
}

/** Fetches live drift, freshness, and monitoring metrics for a portfolio, or null on failure. */
export async function fetchPortfolioMonitoring(
  portfolioId: string,
): Promise<PortfolioMonitoringResponse | null> {
  const res = await fetch(`${API_BASE}/portfolios/${portfolioId}/monitoring`, {
    headers: getHeaders(),
  });
  if (!res.ok) return null;
  return res.json();
}

/** Evaluates portfolio drift thresholds server-side and returns a rebalance preview if triggered. */
export async function checkPortfolioDriftAndTrigger(
  portfolioId: string,
): Promise<RebalancePreviewResponse | null> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/check-drift-and-trigger`,
    {
      method: "POST",
      headers: getHeaders(),
    },
  );
  if (!res.ok) return null;
  return res.json();
}

/** Retrieves the current proposed rebalancing trades without persisting a new portfolio version. */
export async function fetchRebalancePreview(
  portfolioId: string,
): Promise<RebalancePreviewResponse | null> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/rebalance-preview`,
    {
      headers: getHeaders(),
    },
  );
  if (!res.ok) return null;
  return res.json();
}

/** Executes a rebalance for the given portfolio and drift thresholds, returning the new PortfolioVersion. */
export async function applyPortfolioRebalance(
  portfolioId: string,
  stockDriftThreshold?: number,
  sectorDriftThreshold?: number,
): Promise<PortfolioVersion> {
  const params = new URLSearchParams();
  if (stockDriftThreshold !== undefined)
    params.append("stock_drift_threshold", stockDriftThreshold.toString());
  if (sectorDriftThreshold !== undefined)
    params.append("sector_drift_threshold", sectorDriftThreshold.toString());
  const qs = params.toString() ? `?${params.toString()}` : "";
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/apply-rebalance${qs}`,
    {
      method: "POST",
      headers: getHeaders(),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to apply rebalance to portfolio");
  }
  return res.json();
}

// =============================================================================
// DIFFERENTIATING FEATURES: FR-D02, FR-D03, FR-D05, FR-D07, FR-D08
// =============================================================================

export interface HistoricalCrisisReplayItem {
  episode_id: string;
  title: string;
  period: string;
  nifty50_drawdown_pct: number;
  portfolio_estimated_drawdown_pct: number;
  capital_preservation_vs_benchmark_pct: number;
  estimated_stressed_value: number;
  recovery_months: number;
  most_resilient_holdings: Array<{
    symbol: string;
    sector_name: string;
    weight_pct: number;
    estimated_drawdown_pct: number;
  }>;
  most_sensitive_holdings: Array<{
    symbol: string;
    sector_name: string;
    weight_pct: number;
    estimated_drawdown_pct: number;
  }>;
  play_book: string;
}

export interface PortfolioCrisisReplayResponse {
  portfolio_id: string;
  version_id: string;
  investment_amount: number;
  portfolio_weighted_beta: number;
  current_regime: {
    regime: string;
    india_vix: number;
    cash_buffer_pct: number;
    guidance: string;
    market_direction: string;
  };
  strategic_posture: string;
  recommended_sector_tilt: string;
  tactical_guidance: string;
  episode_replays: HistoricalCrisisReplayItem[];
}

export interface AlternativeScenarioVariant {
  strategy_key: "defensive" | "balanced" | "aggressive" | string;
  label: string;
  focus_tag?: string;
  risk_category: string;
  summary: string;
  what_it_means?: string;
  cohort_tier?: number;
  is_current_risk: boolean;
  max_single_stock_pct: number;
  max_sector_pct: number;
  expected_return_pct: number;
  expected_volatility_pct: number;
  sharpe_ratio: number;
  diversification_score: number;
  total_invested: number;
  unallocated_cash: number;
  holdings_count: number;
  overlap_with_current: number;
  new_picks_count?: number;
  sector_breakdown: Record<string, number>;
  parameters_used?: {
    risk_profile: string;
    risk_aversion_lambda: number;
    target_return_prior_pct: number;
    max_single_stock_pct: number;
    max_sector_pct: number;
    target_holdings_count: number;
    realized_holdings_count: number;
    scoring_weights: Record<string, string>;
    selection_rules: string[];
    metrics_methodology: string;
    solver_status: string;
    refresh_round: number;
    effective_exclude_symbols?: string[];
  };
  realized_characteristics?: {
    weighted_beta: number;
    weighted_roe_pct: number;
    weighted_dividend_yield_pct: number;
    weighted_debt_to_equity: number;
    weighted_pe_ratio: number;
  };
  holdings: Array<{
    symbol: string;
    security_name: string;
    sector_name: string;
    target_weight_pct: number;
    target_amount: number;
    shares_quantity: number;
    latest_price: number;
    alpha_score?: number;
    beta?: number;
    roe_pct?: number;
    dividend_yield_pct?: number;
    debt_to_equity?: number;
    pe_ratio?: number;
    three_year_cagr_pct?: number;
  }>;
}

export interface PortfolioAlternativesResponse {
  portfolio_id: string;
  base_version_id: string;
  base_version_number: number;
  investment_amount: number;
  refresh_round?: number;
  available_strategies_count?: number;
  portfolio_context?: {
    weighted_beta: number;
    risk_category: string;
    overweight_sectors: string[];
    current_holdings_count: number;
  };
  alternatives: AlternativeScenarioVariant[];
}

export interface PortfolioChangeLogResponse {
  portfolio_id: string;
  portfolio_name?: string;
  versions_count?: number;
  entries: NarratedChangeLogEntry[];
}

export interface CorporateRiskAlertItem {
  news_article_id: string;
  symbols: string[];
  company_names: string[];
  headline: string;
  summary?: string | null;
  article_url?: string | null;
  published_at?: string | null;
  source_label?: string | null;
  affects_portfolio?: boolean;
  scope?: "DIRECT_HOLDING" | "MARKET_WIDE" | "OTHER_EQUITY" | string;
  risk_category: string;
  severity: "CRITICAL" | "HIGH" | "ELEVATED" | string;
  sentiment_score: number;
  auto_exclude_recommended: boolean;
  recommended_action: string;
}

export interface RssFeedStatusItem {
  feed_name: string;
  url: string;
  status: "OK" | "ERROR" | string;
  http_status?: number | null;
  articles_fetched: number;
  flagged_count: number;
  latency_ms: number;
  error?: string | null;
}

export interface LiveRssHeadlineItem {
  feed_name: string;
  headline: string;
  article_url?: string | null;
  published_at?: string | null;
  matched_symbols: string[];
  risk_flagged: boolean;
  severity?: string | null;
  risk_category?: string | null;
}

export interface CorporateRiskScanResponse {
  scan_timestamp: string;
  scanned_articles_count: number;
  live_rss_scanned?: boolean;
  live_rss_ingested_count: number;
  live_rss_online_feeds?: number;
  live_rss_total_feeds?: number;
  live_articles_scanned?: number;
  feed_statuses?: RssFeedStatusItem[];
  live_headlines_sample?: LiveRssHeadlineItem[];
  alerts_count: number;
  market_wide_alerts_count?: number;
  flagged_symbols: string[];
  notifications_dispatched?: number;
  alerts: CorporateRiskAlertItem[];
  market_wide_alerts?: CorporateRiskAlertItem[];
}

/** Checks market-data service health and freshness metadata, returning null if unreachable. */
export async function fetchMarketDataHealth(): Promise<{
  status: string;
  data_freshness?: DataFreshnessMetadata;
} | null> {
  try {
    const res = await fetch(`${API_BASE}/market-data/health`, {
      headers: getHeaders(),
    });
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

/** Retrieves historical crisis replay drawdown and recovery simulations for a portfolio. */
export async function fetchPortfolioCrisisReplay(
  portfolioId: string,
): Promise<PortfolioCrisisReplayResponse | null> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/crisis-replay`,
    { headers: getHeaders() },
  );
  if (!res.ok) return null;
  return res.json();
}

/** Requests alternative strategy portfolio variants with optional refresh round and symbol exclusions. */
export async function fetchPortfolioAlternatives(
  portfolioId: string,
  options?: {
    refreshRound?: number;
    excludeStrategies?: string[];
    excludeSymbols?: string[];
    dynamic?: boolean;
  },
): Promise<PortfolioAlternativesResponse | null> {
  const params = new URLSearchParams();
  if (options?.refreshRound !== undefined && options.refreshRound > 0) {
    params.set("refresh_round", String(options.refreshRound));
  }
  if (options?.excludeStrategies && options.excludeStrategies.length > 0) {
    params.set("exclude_strategies", options.excludeStrategies.join(","));
  }
  if (options?.excludeSymbols && options.excludeSymbols.length > 0) {
    params.set("exclude_symbols", options.excludeSymbols.join(","));
  }
  if (options?.dynamic) {
    params.set("dynamic", "true");
  }
  const qs = params.toString();
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/alternatives${qs ? `?${qs}` : ""}`,
    { headers: getHeaders() },
  );
  if (!res.ok) return null;
  return res.json();
}

/** Adopts a chosen alternative strategy variant as a new persisted version of the portfolio. */
export async function adoptPortfolioAlternative(
  portfolioId: string,
  strategyKey: string,
  options?: {
    refreshRound?: number;
    excludeSymbols?: string[];
  },
): Promise<PortfolioVersion> {
  const res = await fetch(
    `${API_BASE}/portfolios/${portfolioId}/adopt-alternative`,
    {
      method: "POST",
      headers: getHeaders(),
      body: JSON.stringify({
        strategy_key: strategyKey,
        refresh_round: options?.refreshRound ?? 0,
        exclude_symbols: options?.excludeSymbols ?? [],
      }),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      err.detail || "Failed to adopt alternative portfolio scenario",
    );
  }
  return res.json();
}

/** Fetches the narrated change log explaining edits between successive portfolio versions. */
export async function fetchPortfolioChangeLog(
  portfolioId: string,
): Promise<PortfolioChangeLogResponse | null> {
  const res = await fetch(`${API_BASE}/portfolios/${portfolioId}/change-log`, {
    headers: getHeaders(),
  });
  if (!res.ok) return null;
  return res.json();
}

/** Fetches cached or live-scanned corporate news risk alerts for optional ticker symbols. */
export async function fetchCorporateRiskAlerts(
  symbols?: string[],
  scanLive = false,
): Promise<CorporateRiskScanResponse | null> {
  const params = new URLSearchParams();
  if (symbols && symbols.length > 0)
    params.append("symbols", symbols.join(","));
  if (scanLive) params.append("scan_live", "true");
  const qs = params.toString() ? `?${params.toString()}` : "";
  const res = await fetch(`${API_BASE}/market-data/risk-alerts${qs}`, {
    headers: getHeaders(),
  });
  if (!res.ok) return null;
  return res.json();
}

/** Triggers an active corporate news risk scan for the supplied symbols and returns updated alerts. */
export async function triggerCorporateNewsRiskScan(
  scanLive = true,
  symbols?: string[],
): Promise<CorporateRiskScanResponse | null> {
  const params = new URLSearchParams();
  params.set("scan_live", String(scanLive));
  if (symbols && symbols.length > 0) {
    params.set("symbols", symbols.join(","));
  }
  const res = await fetch(
    `${API_BASE}/market-data/scan-news-risks?${params.toString()}`,
    {
      method: "POST",
      headers: getHeaders(),
    },
  );
  if (!res.ok) return null;
  return res.json();
}

// ============================================================
// Portfolio Backtesting & Nifty 50/500 TRI Benchmark APIs
// ============================================================

export interface BacktestHoldingItem {
  symbol: string;
  company_name?: string;
  security_name?: string;
  exchange?: string;
  isin?: string | null;
  sector_name?: string;
  weight_pct?: number | null;
  bse_group?: string | null;
  bse_exclusive?: boolean | null;
  rationale?: string | null;
}

export interface BacktestReadinessRow {
  category: string;
  required: string;
  available: string;
  coverage: string;
  status: string;
}

export interface BacktestReadinessReport {
  backtest_mode: string;
  universe_index_code: string;
  start_date: string;
  end_date: string;
  ready_for_mode: boolean;
  mode_b_available: boolean;
  mode_b_reason?: string;
  gaps: string[];
  warnings: string[];
  rows: BacktestReadinessRow[];
}

export interface BacktestMetadataResponse {
  enabled: boolean;
  public_sharing_enabled: boolean;
  timezone: string;
  ist_today: string;
  min_date: string;
  max_date: string;
  max_years: number;
  default_initial_capital: number;
  risk_free_rate_pct: number;
  presets: string[];
  rebalance_options: Array<{
    id: string;
    label: string;
    description: string;
  }>;
  broker_profiles: Array<{
    broker_id: string;
    broker_name: string;
    notes: string;
    dp_charge_per_sell_scrip: number;
    dp_depository_component?: number;
    dp_broker_component?: number;
    dp_gst_component?: number;
    dp_evidence_status?: string;
    dp_frequency?: string;
  }>;
  dp_account_options?: Array<{
    id: string;
    label: string;
    description: string;
  }>;
  fee_schedule_history?: Array<Record<string, unknown>>;
  cost_model_version?: string;
  modes: {
    MODE_A_HISTORICAL_BASKET: {
      available: boolean;
      label: string;
      description: string;
    };
    MODE_B_POINT_IN_TIME: {
      available: boolean;
      label: string;
      description: string;
      gaps?: string[];
      warnings?: string[];
      diagnostics?: Record<string, unknown>;
    };
  };
  pit_universes?: Array<{ id: string; label: string; evidence: string }>;
  style_benchmark_options?: Array<{ id: string; label: string }>;
  engine_version: string;
  methodology_version: string;
}

export interface BacktestImportPortfolioVersion {
  portfolio_version_id: string;
  version_number: number;
  version_status: string;
  risk_category?: string;
  investment_amount: number;
  generated_at: string;
  holdings_count: number;
  holdings: BacktestHoldingItem[];
}

export interface BacktestImportPortfolio {
  portfolio_id: string;
  portfolio_name: string;
  portfolio_status: string;
  updated_at: string;
  versions: BacktestImportPortfolioVersion[];
}

export interface BacktestValidationIssue {
  row: number;
  symbol: string;
  isin?: string | null;
  exchange?: string | null;
  duplicate_of?: string | null;
  reason: string;
}

export interface BacktestImportValidationResult {
  valid_items: BacktestHoldingItem[];
  invalid_items: BacktestValidationIssue[];
  inactive_items: BacktestValidationIssue[];
  duplicate_items: BacktestValidationIssue[];
  unsupported_items: BacktestValidationIssue[];
  can_proceed: boolean;
  filename?: string;
  rows_parsed?: number;
}

export interface BacktestCoverageItem {
  symbol: string;
  exchange: string;
  isin?: string | null;
  sector_name: string;
  provider: string;
  first_available_date: string | null;
  last_available_date: string | null;
  available_observations: number;
  expected_observations: number;
  dividend_events: number;
  split_bonus_events: number;
  missing_date_ranges: Array<{
    type: string;
    from: string;
    to: string;
    trading_days_missing: number;
  }>;
  history_status: string;
}

export interface BacktestPreflightResponse {
  ready: boolean;
  mode_b_error?: string;
  requested_start_date: string;
  requested_end_date: string;
  security_validation?: BacktestImportValidationResult;
  benchmark_metadata?: Record<
    string,
    {
      label: string;
      index_code: string;
      index_type: string;
      source_name: string;
      data_quality: string;
      is_available: boolean;
      is_explicit_pri_fallback: boolean;
      error?: string;
    }
  >;
  coverage?: BacktestCoverageItem[];
  incomplete_securities?: BacktestCoverageItem[];
  warnings?: string[];
  data_provenance?: Record<string, unknown>;
}

export interface BacktestRunSummary {
  backtest_id: string;
  title: string;
  backtest_mode: string;
  source_type: string;
  portfolio_id?: string | null;
  portfolio_version_id?: string | null;
  requested_start_date: string;
  requested_end_date: string;
  effective_start_date?: string | null;
  effective_end_date?: string | null;
  initial_capital: number;
  rebalance_frequency: string;
  allocation_method: string;
  include_transaction_costs: boolean;
  status: string;
  status_message?: string | null;
  error_message?: string | null;
  portfolio_return_pct?: number | null;
  portfolio_cagr_pct?: number | null;
  nifty50_tri_return_pct?: number | null;
  nifty500_tri_return_pct?: number | null;
  created_at: string;
  completed_at?: string | null;
  holdings_count: number;
}

export interface SeriesPerformanceMetrics {
  initial_value: number;
  final_value: number;
  total_pnl: number;
  total_return_pct: number;
  cagr_pct: number | null;
  annualized_return_pct: number | null;
  ytd_return_pct: number | null;
  annualized_volatility_pct: number | null;
  max_drawdown_pct: number;
  average_drawdown_pct: number;
  max_drawdown_peak_date?: string | null;
  max_drawdown_trough_date?: string | null;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  calmar_ratio: number | null;
  annualized_metrics_available: boolean;
  unavailable_reason?: string | null;
  trading_days: number;
  calendar_days: number;
  excess_return_vs_nifty50_tri_pct?: number | null;
  excess_return_vs_nifty500_tri_pct?: number | null;
  excess_cagr_vs_nifty50_tri_pct?: number | null;
  excess_cagr_vs_nifty500_tri_pct?: number | null;
  beta_nifty50_tri?: number | null;
  alpha_nifty50_tri_pct?: number | null;
  tracking_error_nifty50_tri_pct?: number | null;
  information_ratio_nifty50_tri?: number | null;
  beta_nifty500_tri?: number | null;
  alpha_nifty500_tri_pct?: number | null;
  tracking_error_nifty500_tri_pct?: number | null;
  information_ratio_nifty500_tri?: number | null;
  gross_return_pct?: number;
  transaction_cost_drag_pct?: number;
  dividend_contribution_pct?: number;
  cash_balance_final?: number;
  cash_pct_final?: number;
  reconciliation_diff_inr?: number;
  backtest_mode?: string;
  universe_index_code?: string | null;
  excess_return_vs_style_pct?: number | null;
  style_benchmark_label?: string | null;
  regime_summary?: Record<string, number> | null;
  forced_delisting_exits?: Array<{
    symbol: string;
    exit_date: string;
    exit_price: number;
    shares_liquidated: number;
    trading_status: string;
  }>;
}

export interface RebalanceActionItem {
  symbol: string;
  exchange: string;
  status: "NEW_ADD" | "BOUGHT" | "SOLD" | "EXITED" | "HOLD" | "UNINVESTED";
  before_shares: number;
  after_shares: number;
  delta_shares: number;
  execution_price: number;
  buy_value_inr: number;
  sell_value_inr: number;
  transaction_cost_inr: number;
  before_weight_pct: number;
  after_weight_pct: number;
  target_weight_pct: number;
}

export interface RebalanceSnapshotItem {
  event_number?: number;
  signal_date: string;
  execution_date: string;
  month_label?: string;
  reason: string;
  cash_pct: number;
  cash_before_inr?: number;
  cash_after_inr?: number;
  portfolio_value_before_inr?: number;
  portfolio_value_after_inr?: number;
  new_stocks_added_count?: number;
  stocks_bought_existing_count?: number;
  stocks_bought_count?: number;
  stocks_sold_count?: number;
  stocks_exited_count?: number;
  stocks_held_count?: number;
  stocks_uninvested_count?: number;
  active_positions_count?: number;
  total_bought_shares?: number;
  total_sold_shares?: number;
  held_unchanged_shares?: number;
  total_buy_value_inr?: number;
  total_sell_value_inr?: number;
  turnover_inr?: number;
  total_cost_inr?: number;
  weights: Record<string, number>;
  actions?: RebalanceActionItem[];
  pit_metadata?: {
    signal_date?: string;
    eligible_count?: number;
    pit_covered_count?: number;
    pit_missing_count?: number;
    selected_count?: number;
    regime?: string;
    india_vix?: number | null;
    defensive_tilt?: boolean;
    cash_reserve_pct?: number;
    news_status?: string;
    risk_category?: string;
    top_symbols?: string[];
    selection_details?: Array<{
      symbol: string;
      target_weight_pct: number;
      alpha_score: number;
      has_pit: boolean;
      pit_roe_pct?: number | null;
      pit_pe?: number | null;
      pit_de?: number | null;
      pit_reported_at?: string | null;
      sector_name?: string | null;
    }>;
  };
}

export interface RebalanceSummary {
  rebalance_frequency: string;
  total_rebalance_events: number;
  initial_stocks_added: number;
  initial_shares_bought: number;
  initial_buy_value_inr: number;
  total_new_stocks_added: number;
  total_stock_buys: number;
  total_stock_sells: number;
  total_stock_exits: number;
  total_stock_holds: number;
  total_shares_bought: number;
  total_shares_sold: number;
  total_buy_value_inr: number;
  total_sell_value_inr: number;
  total_rebalance_costs_inr: number;
  note?: string;
}

export interface BacktestResultsResponse {
  backtest_id: string;
  title: string;
  status: string;
  backtest_mode: string;
  source_type: string;
  portfolio_id?: string | null;
  portfolio_version_id?: string | null;
  portfolio_generated_at?: string | null;
  requested_start_date: string;
  requested_end_date: string;
  effective_start_date: string;
  effective_end_date: string;
  initial_capital: number;
  config: {
    cash_reserve_pct: number;
    allocation_method: string;
    rebalance_frequency: string;
    drift_threshold_pct?: number | null;
    dividend_handling: string;
    include_transaction_costs: boolean;
    broker_profile_id: string;
    slippage_bps: number;
    include_dp_charges?: boolean;
    dp_account_type?: string;
    custom_dp_charge?: number | null;
    fee_schedule_version?: string;
    pit_universe_code?: string | null;
    style_benchmark_code?: string | null;
    regime_tilt_enabled?: boolean;
    risk_free_rate_pct: number;
  };
  input_composition: BacktestHoldingItem[];
  summary_metrics: SeriesPerformanceMetrics;
  benchmark_metrics: {
    nifty50_tri: SeriesPerformanceMetrics | null;
    nifty500_tri: SeriesPerformanceMetrics | null;
    style_benchmark?: (SeriesPerformanceMetrics & {
      index_code?: string;
      index_type?: string;
      label?: string;
      is_price_only?: boolean;
      disclosure?: string | null;
      excess_return_pct?: number | null;
      excess_cagr_pct?: number | null;
      beta_style?: number | null;
      alpha_style_pct?: number | null;
      tracking_error_style_pct?: number | null;
      information_ratio_style?: number | null;
    }) | null;
    metadata?: Record<
      string,
      {
        label?: string;
        index_type?: string;
        source_name?: string;
        is_available?: boolean;
        error?: string;
      }
    >;
  };
  returns_breakdown: {
    monthly_grid: Array<{
      year: number;
      months: Record<number, number>;
      annual_return_pct: number;
    }>;
    monthly_series: Array<{
      year: number;
      month: number;
      label: string;
      return_pct: number;
    }>;
    annual_returns: Array<{ year: number; return_pct: number }>;
    best_month?: { label: string; return_pct: number } | null;
    worst_month?: { label: string; return_pct: number } | null;
    sector_contributions: Array<{
      sector_name: string;
      pnl_inr: number;
      contribution_to_return_pct: number;
      ending_weight_pct: number;
      stocks_count: number;
    }>;
  };
  transaction_summary: Record<string, number | string | boolean>;
  allocation_snapshots: {
    recommended: Record<string, number>;
    initial_executed: {
      date: string;
      cash_pct: number;
      weights: Record<string, number>;
      new_stocks_added_count?: number;
      total_bought_shares?: number;
      total_buy_value_inr?: number;
      total_cost_inr?: number;
      actions?: RebalanceActionItem[];
      pit_metadata?: RebalanceSnapshotItem["pit_metadata"];
    };
    final: { date: string; cash_pct: number; weights: Record<string, number> };
    rebalance_snapshots: RebalanceSnapshotItem[];
    rebalance_summary?: RebalanceSummary;
    avg_cash_pct: number;
  };
  data_quality: {
    warnings?: string[];
    has_warnings?: boolean;
    observations_evaluated?: number;
    replay_metadata?: {
      replay_type?: string;
      replay_type_note?: string;
      application_version?: string;
      methodology_version?: string;
      optimizer_version?: string;
      cost_model_version?: string;
      llm_mode?: string;
      news_archive_mode?: string;
      investor_profile_used?: Record<string, unknown>;
      execution_timestamp_utc?: string;
    };
    provenance?: Record<string, unknown>;
    benchmark_sources?: Record<
      string,
      {
        label?: string;
        index_type?: string;
        source_name?: string;
        data_quality?: string;
      }
    >;
    assumptions?: Record<string, unknown>;
    fee_assumptions?: Record<string, unknown>;
    limitations?: string[];
  };
  disclosures: string[];
  created_at: string;
  completed_at?: string | null;
}

export interface BacktestEquityPointItem {
  trade_date: string;
  portfolio_value: number;
  cash_balance: number;
  invested_equity_value: number;
  cumulative_dividends: number;
  cumulative_costs: number;
  nifty50_tri_value: number | null;
  nifty500_tri_value: number | null;
  portfolio_drawdown_pct: number;
  nifty50_drawdown_pct: number | null;
  nifty500_drawdown_pct: number | null;
  style_benchmark_code?: string | null;
  style_benchmark_value?: number | null;
  style_benchmark_drawdown_pct?: number | null;
  market_regime?: string | null;
  india_vix?: number | null;
}

export interface BacktestTradeItem {
  trade_id: string;
  signal_date: string;
  execution_date: string;
  symbol: string;
  exchange: string;
  action: "BUY" | "SELL" | "DIVIDEND" | string;
  quantity: number;
  execution_price: number;
  gross_amount: number;
  brokerage: number;
  stt: number;
  exchange_charges: number;
  nse_ipft_charges?: number;
  sebi_charges: number;
  stamp_duty: number;
  gst: number;
  dp_charges: number;
  dp_depository_component?: number;
  dp_broker_component?: number;
  dp_gst_component?: number;
  bse_group_used?: string | null;
  cost_evidence_status?: string;
  slippage_cost: number;
  total_cost: number;
  net_cash_impact: number;
  fee_schedule_id?: string | null;
  reason?: string | null;
}

export interface BacktestStockContributionItem {
  symbol: string;
  isin?: string | null;
  exchange: string;
  sector_name: string;
  target_weight_pct: number;
  actual_initial_weight_pct: number;
  ending_weight_pct: number;
  start_price: number | null;
  end_price: number | null;
  stock_return_pct: number | null;
  realized_unrealized_pnl: number;
  dividend_income: number;
  transaction_costs: number;
  contribution_to_return_pct: number;
  available_observations: number;
  expected_observations: number;
  missing_date_ranges: Array<{
    type: string;
    from: string;
    to: string;
    trading_days_missing: number;
  }>;
  history_status: string;
}

export interface SecuritySearchCandidate {
  symbol: string;
  company_name: string;
  exchange: string;
  isin?: string | null;
  sector?: string | null;
  score: number;
}

/** Searches NSE/BSE securities matching a ticker or company-name query string. */
export async function searchMarketSecurities(
  query: string,
  limit = 8,
): Promise<{
  matched_symbol?: string | null;
  company_name?: string | null;
  exchange?: string | null;
  isin?: string | null;
  candidate_matches: SecuritySearchCandidate[];
}> {
  const res = await fetch(
    `${API_BASE}/market-data/securities/search?q=${encodeURIComponent(query)}&limit=${limit}`,
    { headers: getHeaders() },
  );
  if (!res.ok) throw new Error("Failed to search NSE/BSE securities");
  return res.json();
}

/** Fetches backtest date bounds, broker profiles, universes, and config metadata from the API. */
export async function fetchBacktestMetadata(
  pitUniverseCode?: string,
): Promise<BacktestMetadataResponse> {
  const qs = pitUniverseCode
    ? `?pit_universe_code=${encodeURIComponent(pitUniverseCode)}`
    : "";
  const res = await fetch(`${API_BASE}/backtests/metadata${qs}`, {
    headers: getHeaders(),
  });
  if (!res.ok)
    throw new Error("Failed to load backtest configuration metadata");
  return res.json();
}

/** Loads the user's saved portfolios and versions eligible for import into the backtest wizard. */
export async function fetchBacktestImportSources(): Promise<{
  portfolios: BacktestImportPortfolio[];
}> {
  const res = await fetch(`${API_BASE}/backtests/import-sources`, {
    headers: getHeaders(),
  });
  if (!res.ok)
    throw new Error("Failed to load saved portfolios for backtest import");
  return res.json();
}

/** Downloads the sample backtest holdings CSV template file directly in the browser. */
export async function downloadBacktestCsvTemplate(): Promise<void> {
  const res = await fetch(`${API_BASE}/backtests/csv-template`, {
    headers: getHeaders(false),
  });
  if (!res.ok) throw new Error("Failed to download CSV template");
  const text = await res.text();
  const blob = new Blob([text], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "lucid_backtest_template.csv";
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/** Validates manually supplied backtest holdings against the exchange security master. */
export async function validateBacktestImport(
  holdings: Array<{
    symbol: string;
    exchange?: string | null;
    isin?: string | null;
    weight_pct?: number | null;
  }>,
): Promise<BacktestImportValidationResult> {
  const res = await fetch(`${API_BASE}/backtests/validate-import`, {
    method: "POST",
    headers: getHeaders(true),
    body: JSON.stringify({ holdings }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to validate securities");
  }
  return res.json();
}

/** Uploads a CSV basket file for server-side ticker and weight validation prior to backtesting. */
export async function uploadBacktestCsv(
  file: File,
): Promise<BacktestImportValidationResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/backtests/import-csv`, {
    method: "POST",
    headers: getHeaders(false),
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "CSV import validation failed");
  }
  return res.json();
}

/** Fetches the live 8-row historical data readiness report from PostgreSQL for a mode/universe/window. */
export async function fetchBacktestReadiness(params: {
  backtest_mode: "MODE_A_HISTORICAL_BASKET" | "MODE_B_POINT_IN_TIME";
  pit_universe_code?: string;
  date_preset?: string;
  start_date?: string;
  end_date?: string;
}): Promise<BacktestReadinessReport> {
  const qs = new URLSearchParams({ backtest_mode: params.backtest_mode });
  if (params.pit_universe_code) qs.set("pit_universe_code", params.pit_universe_code);
  if (params.date_preset) qs.set("date_preset", params.date_preset);
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  const res = await fetch(`${API_BASE}/backtests/readiness?${qs.toString()}`, { headers: getHeaders() });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to load historical data readiness");
  }
  return res.json();
}

/** Checks historical price coverage and TRI benchmark availability for a proposed backtest run. */
export async function runBacktestPreflight(payload: {
  holdings: Array<{
    symbol: string;
    exchange?: string | null;
    isin?: string | null;
    weight_pct?: number | null;
  }>;
  date_preset?: string;
  start_date?: string;
  end_date?: string;
  backtest_mode?: string;
  pit_universe_code?: string;
  allow_price_index_fallback?: boolean;
}): Promise<BacktestPreflightResponse> {
  const res = await fetch(`${API_BASE}/backtests/preflight`, {
    method: "POST",
    headers: getHeaders(true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(
      typeof err.detail === "string"
        ? err.detail
        : err.detail?.message || "Preflight check failed",
    );
  }
  return res.json();
}

/** Submits a new Mode A or Mode B backtest configuration to start or deduplicate a simulation job. */
export async function createBacktestRun(
  payload: Record<string, unknown>,
): Promise<{
  backtest_id: string;
  status: string;
  status_message?: string;
  error_message?: string;
  deduplicated?: boolean;
}> {
  const res = await fetch(`${API_BASE}/backtests`, {
    method: "POST",
    headers: getHeaders(true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const msg =
      typeof err.detail === "string"
        ? err.detail
        : err.detail?.errors?.join("; ") ||
          err.detail?.message ||
          "Failed to create backtest run";
    throw new Error(msg);
  }
  return res.json();
}

/** Lists summary metadata for all backtest runs belonging to the authenticated investor. */
export async function listBacktestRuns(): Promise<{
  backtests: BacktestRunSummary[];
}> {
  const res = await fetch(`${API_BASE}/backtests`, { headers: getHeaders() });
  if (!res.ok) throw new Error("Failed to load backtest history");
  return res.json();
}

/** Retrieves current execution status and configuration snapshot for a single backtest run. */
export async function fetchBacktestStatus(
  backtestId: string,
): Promise<Record<string, unknown>> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to fetch backtest status");
  return res.json();
}

/** Fetches aggregated summary metrics, costs, and disclosures for a completed backtest run. */
export async function fetchBacktestResults(
  backtestId: string,
): Promise<BacktestResultsResponse> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}/results`, {
    headers: getHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to load backtest results");
  }
  return res.json();
}

/** Retrieves daily equity curve points comparing the simulated basket against benchmark series. */
export async function fetchBacktestEquityCurve(backtestId: string): Promise<{
  backtest_id: string;
  initial_capital: number;
  points: BacktestEquityPointItem[];
}> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}/equity-curve`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to fetch backtest equity curve");
  return res.json();
}

/** Fetches the chronological trade execution ledger recorded during a backtest run. */
export async function fetchBacktestTrades(backtestId: string): Promise<{
  backtest_id: string;
  trades: BacktestTradeItem[];
}> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}/trades`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to fetch backtest trades");
  return res.json();
}

/** Fetches per-stock and per-sector return and PnL attribution breakdowns for a backtest run. */
export async function fetchBacktestContributions(backtestId: string): Promise<{
  backtest_id: string;
  contributions: BacktestStockContributionItem[];
  sector_contributions: Array<{
    sector_name: string;
    pnl_inr: number;
    contribution_to_return_pct: number;
    ending_weight_pct: number;
    stocks_count: number;
  }>;
}> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}/contributions`, {
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to fetch stock contributions");
  return res.json();
}

/** Requests cancellation of an in-progress backtest simulation job. */
export async function cancelBacktestRun(
  backtestId: string,
): Promise<{ backtest_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}/cancel`, {
    method: "POST",
    headers: getHeaders(true),
  });
  if (!res.ok) throw new Error("Failed to cancel backtest");
  return res.json();
}

/** Permanently deletes a saved backtest run and its stored results. */
export async function deleteBacktestRun(
  backtestId: string,
): Promise<{ deleted: boolean }> {
  const res = await fetch(`${API_BASE}/backtests/${backtestId}`, {
    method: "DELETE",
    headers: getHeaders(),
  });
  if (!res.ok) throw new Error("Failed to delete backtest");
  return res.json();
}

/** Downloads a backtest export artifact (PDF report or performance/trades/contributions/recommendations CSV). */
export async function exportBacktestFile(
  backtestId: string,
  format: "pdf" | "performance_csv" | "trades_csv" | "contributions_csv" | "recommendations_csv",
): Promise<void> {
  const res = await fetch(
    `${API_BASE}/backtests/${backtestId}/export?format=${format}`,
    {
      headers: getHeaders(false),
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to export backtest report");
  }
  const blob = await res.blob();
  const ext = format === "pdf" ? "pdf" : "csv";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `lucid_backtest_${backtestId.slice(0, 8)}_${format}.${ext}`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export type { BacktestHoldingItem as BacktestHolding };
