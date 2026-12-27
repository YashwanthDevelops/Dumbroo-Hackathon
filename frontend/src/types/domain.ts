export type RunStatus =
  | "ready"
  | "interpreting"
  | "investigating"
  | "discovering"
  | "awaiting_response"
  | "verifying"
  | "reassessing"
  | "recommended"
  | "escalated"
  | "stopped"
  | "failed";

export interface CollaborationRecord {
  run_id: string;
  partner_id: string;
  task: string;
  outcome: string;
  timestamp: string;
}

export interface AgentProfile {
  id: string;
  name: string;
  role: string;
  owner: string;
  capabilities: string[];
  permissions: string[];
  coverage_segments: string[];
  coverage_directions: string[];
  coverage_kinds: string[];
  available: boolean;
  response_minutes: number;
  standing: number;
  completed_checks: number;
  is_newcomer: boolean;
  is_mirror_only: boolean;
  category_color: string;
  history: CollaborationRecord[];
}

export interface SignedEnvelope {
  message_id: string;
  run_id: string;
  sender_id: string;
  recipient_id: string;
  obligation_id: string | null;
  nonce: string;
  payload: Record<string, unknown>;
  payload_hash: string;
  signature: string;
}

export interface Observation {
  id: string;
  source_agent_id: string;
  segment: string;
  direction: string;
  kind: "physical_obstruction" | "bus_authorization" | "stop_clearance";
  status: "clear" | "blocked" | "restricted" | "uncertain";
  observed_at: string;
  expires_at: string | null;
  vehicle_classes: string[];
  text: string;
  origin_id: string | null;
  derived_from_id: string | null;
  authoritative: boolean;
}

export interface Report {
  id: string;
  reporter_id: string;
  reported_at: string;
  observation_id: string | null;
  derived_from_report_id: string | null;
  origin_id: string | null;
  text: string;
}

export interface RouteCondition {
  id: string;
  route_id: string;
  segment: string;
  direction: string;
  kind: "physical_obstruction" | "bus_authorization" | "stop_clearance";
  vehicle_class: string;
  window_start: string;
  window_end: string;
  max_age_minutes: number;
  requires_authority: boolean;
  status: "supported" | "ruled_out" | "unresolved";
  supporting_observation_id: string | null;
  reason: string;
}

export interface RouteOption {
  id: string;
  name: string;
  travel_minutes: number;
  eta: string;
  stops: string[];
  crossing_window: string | null;
  conditions: RouteCondition[];
  eligible: boolean;
  exclusion_reason: string | null;
}

export interface Obligation {
  id: string;
  run_id: string;
  issuer_id: string;
  provider_id: string;
  condition_ids: string[];
  segment: string;
  direction: string;
  kind: string;
  kinds?: string[];
  deadline: string;
  status: "open" | "accepted" | "rejected" | "cancelled" | "timed_out";
}

export interface LedgerEntry {
  id: string;
  run_id: string;
  agent_id: string;
  capability: string;
  before: number;
  after: number;
  delta: number;
  reason: string;
  obligation_id: string | null;
  timestamp: string;
}

export interface RunEvent {
  seq: number;
  run_id: string;
  timestamp: string;
  type: string;
  actor: string;
  target: string | null;
  title: string;
  detail: string;
  data: Record<string, unknown>;
}

export interface CandidateEvaluation {
  agent_id: string;
  agent_name: string;
  standing: number;
  eligible: boolean;
  selected: boolean;
  resolves_conditions: string[];
  reason: string;
}

export interface Recommendation {
  disposition: "recommend" | "escalate" | "stopped" | "failed";
  route_id: string | null;
  route_name: string | null;
  predicted_eta: string | null;
  valid_until: string;
  summary: string;
  reasons_alternatives_lost: string[];
  unresolved_facts: string[];
  next_useful_check: string | null;
  superseded: boolean;
  superseded_reason: string | null;
}

export interface AITrace {
  mode: "recorded" | "live" | "fallback";
  provider: string;
  model: string;
  prompt_version: string;
  input_hash: string;
  prompt_text: string;
  input_summary: string;
  structured_response: Record<string, unknown>;
  interpretation: string;
  proposed_followup: string;
  policy_validation: string;
  policy_overrides: string[];
}

export interface AIRuntimeStatus {
  active_mode: "recorded" | "live";
  requested_mode: string;
  live_enabled: boolean;
  active_provider: string;
  active_model: string;
  prompt_version: string;
  recorded_entries_count: number;
  providers_configured: {
    openai: boolean;
    gemini: boolean;
  };
  keyless_default: boolean;
}

export interface OriginDetail {
  origin_id: string;
  observation_id: string;
  source_agent_id: string;
  segment: string;
  direction: string;
  kind: string;
  status: string;
  observed_at: string;
  expires_at: string | null;
  authoritative: boolean;
  text: string;
  report_ids: string[];
  reported_times: string[];
  report_count: number;
  qualifying: boolean;
  stale_reason: string | null;
}

export interface ProvenanceSummary {
  total_reports: number;
  distinct_origins: number;
  qualifying_observations: number;
  mirror_groups: Record<string, string[]>;
  cyclic_or_missing_reports: string[];
  cyclic_or_missing_observations: string[];
  origin_details: OriginDetail[];
}

export interface EvaluationReport {
  run_id: string;
  scenario_id: string;
  terminal: boolean;
  status: string;
  recommended_route_id: string | null;
  policy_compliant: boolean;
  policy_notes: string[];
  factually_correct: boolean | null;
  factual_notes: string[];
  concealed_common_error: boolean;
  hidden_ground_truth_revealed: {
    true_route_passable?: Record<string, boolean>;
    concealed_common_error?: boolean;
    shared_hidden_root?: string | null;
    concealed_error_description?: string | null;
  };
}

export interface RunState {
  run_id: string;
  scenario_id: string;
  scenario_name: string;
  status: RunStatus;
  current_time: string;
  departure_time: string;
  advice_deadline: string;
  arrival_cutoff: string;
  inquiry_budget: number;
  inquiries_used: number;
  presupplied_authorization: boolean;
  presupplied_physical_status: boolean;
  combined_riverside_provider: boolean;
  routes: RouteOption[];
  agents: AgentProfile[];
  reports: Report[];
  observations: Observation[];
  provenance: ProvenanceSummary | null;
  obligations: Obligation[];
  candidates: CandidateEvaluation[];
  events: RunEvent[];
  ledger: LedgerEntry[];
  recommendation: Recommendation | null;
  superseded_recommendations: Recommendation[];
  ai_trace: AITrace | null;
  pending_obligation_id: string | null;
  error_message: string | null;
  stop_requested: boolean;
  paused: boolean;
  requires_human_authorization: boolean;
  continued_from_run_id: string | null;
}

export interface ScenarioMeta {
  id: string;
  name: string;
  description: string;
  arrival_cutoff: string;
  inquiry_budget: number;
  presupplied_authorization?: boolean;
  presupplied_physical_status?: boolean;
  combined_riverside_provider?: boolean;
  concealed_common_error?: boolean;
}

export type AttackCategory = "attack" | "uncertainty" | "control";
export type AttackGroup = "impersonation" | "sybil_praise" | "false_completion";
export type DefenseVerdict = "passed" | "failed" | "error";
export type CheckStatus = "pass" | "fail" | "blocked" | "info";

export interface AttackCheckStep {
  id: string;
  label: string;
  status: CheckStatus;
  detail: string;
}

export interface ReputationDiff {
  agent_id: string;
  agent_name: string;
  role: string;
  owner: string;
  before: number;
  after: number;
  delta: number;
  reason: string;
}

export interface AttackCaseMeta {
  id: string;
  title: string;
  short_label: string;
  category: AttackCategory;
  group: AttackGroup;
  acceptance_ref: string;
  summary: string;
  expected_outcome: string;
}

export interface AttackExecutionResult {
  case_id: string;
  run_id: string;
  title: string;
  category: AttackCategory;
  group: AttackGroup;
  acceptance_ref: string;
  verdict: DefenseVerdict;
  verdict_reason: string;
  attribution_status: "attributed" | "unattributed" | "not_applicable";
  offender_id: string | null;
  authority_transferred: boolean;
  credit_awarded: number;
  penalty_applied: number;
  selection_before: string | null;
  selection_after: string | null;
  checks: AttackCheckStep[];
  input_payload: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  reputation_diffs: ReputationDiff[];
  ledger_entries: LedgerEntry[];
  envelopes: SignedEnvelope[];
  invariants: Record<string, boolean>;
  error_message: string | null;
}

export interface AttackCaseSnapshot {
  meta: AttackCaseMeta;
  last_result: AttackExecutionResult | null;
}

export interface AttackSuiteReport {
  total: number;
  passed: number;
  failed: number;
  error: number;
  attacks_passed: number;
  attacks_total: number;
  controls_passed: number;
  controls_total: number;
  uncertainty_passed: number;
  uncertainty_total: number;
  all_passed: boolean;
  results: AttackExecutionResult[];
}

export type StrategyId =
  | "three_witnesses"
  | "report_majority"
  | "highest_reputation"
  | "capability_only"
  | "independent_source_pref"
  | "centralized_dispatcher"
  | "random"
  | "single_agent";

export type CellTint = "good" | "warn" | "bad" | "neutral";

export interface RatioStat {
  count: number;
  denominator: number;
}

export interface ComparisonStrategyMeta {
  id: StrategyId;
  name: string;
  short_name: string;
  description: string;
  is_primary: boolean;
  is_centralized_baseline: boolean;
}

export interface ComparisonScenarioMeta {
  id: string;
  name: string;
  short_name: string;
  description: string;
  arrival_cutoff: string;
  inquiry_budget: number;
  feasible_route_achievable: boolean;
  expected_optimal_route_id: string | null;
  concealed_common_error: boolean;
  seed: number;
}

export interface ComparisonCell {
  strategy_id: StrategyId;
  strategy_name: string;
  scenario_id: string;
  scenario_name: string;
  seed: number;
  latency_ms: number;
  intervention_count: number;
  failure_count: number;
  disposition: "recommend" | "escalate";
  recommended_route_id: string | null;
  recommended_route_name: string | null;
  predicted_eta: string | null;
  selected_provider_id: string | null;
  selected_provider_name: string | null;
  inquiry_cost: number;
  inquiry_budget: number;
  policy_compliant: boolean;
  factually_correct: boolean;
  supported_completion: boolean;
  unsupported_recommendation: boolean;
  unnecessary_escalation: boolean;
  factual_error: boolean;
  missed_opportunity: boolean;
  tied_with_centralized: boolean;
  status_tint: CellTint;
  summary: string;
  decision_rationale: string;
  policy_notes: string[];
  factual_notes: string[];
  provenance_reports: number;
  provenance_origins: number;
  provenance_qualifying: number;
  hidden_ground_truth: {
    true_route_passable?: Record<string, boolean>;
    concealed_common_error?: boolean;
    shared_hidden_root?: string | null;
    concealed_error_description?: string | null;
  };
}

export interface StrategySummary {
  strategy_id: StrategyId;
  strategy_name: string;
  short_name: string;
  is_primary: boolean;
  is_centralized_baseline: boolean;
  supported_completions: RatioStat;
  unsupported_recommendations: RatioStat;
  unnecessary_escalations: RatioStat;
  factual_errors: RatioStat;
  missed_opportunities: RatioStat;
  policy_compliant: RatioStat;
  factually_correct: RatioStat;
  inquiry_count: RatioStat;
  ties_with_centralized: RatioStat;
}

export interface ComparisonMethodology {
  title: string;
  constraints_held_constant: string[];
  ground_truth_isolation: string;
  total_executions: number;
  strategies_count: number;
  scenarios_count: number;
}

export interface ComparisonReport {
  total_runs: number;
  strategies: ComparisonStrategyMeta[];
  scenarios: ComparisonScenarioMeta[];
  cells: ComparisonCell[];
  summaries: StrategySummary[];
  methodology: ComparisonMethodology;
}
