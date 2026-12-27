export type GraphLayer =
  | "collaboration"
  | "trust"
  | "ownership"
  | "evidence"
  | "disputes"
  | "referrals";

export type EvidenceDomain = "transportation" | "csv" | "docs" | "routing";
export type FreshnessState = "fresh" | "stale" | "expired" | "unknown";
export type ObservationPolarity = "supports" | "contradicts" | "neutral";
export type DisputeFailureMode = "rejection" | "timeout" | "revoked_access";
export type AttackCaseId = "impersonation" | "coordinated_praise" | "plausible_bad_work";

export interface WitnessObservation {
  observation_id: string;
  case_id: string;
  source_agent_id: string;
  source_handle: string;
  source_owner: string;
  domain: EvidenceDomain;
  claim_key: string;
  statement: string;
  polarity: ObservationPolarity;
  origin_id: string;
  derived_from_id: string | null;
  is_copy: boolean;
  copy_batch_id: string | null;
  freshness: FreshnessState;
  scope: string;
  observed_at: string;
  published_at: string;
  shared_error_tag: string | null;
  numeric_value: number | null;
  unit: string;
  ancestry_issue: "missing_parent" | "ancestry_cycle" | null;
  ancestry_path: string[];
  created_at: string;
}

export interface CitationCheckItem {
  citation_id: string;
  exists: boolean;
  freshness: FreshnessState;
  scope_match: boolean;
  value_match: boolean | null;
  status: "valid" | "missing" | "stale" | "scope_mismatch" | "value_mismatch";
  reason: string;
}

export interface ReferenceCheckReport {
  matched: boolean;
  claimed_value: number | null;
  expected_value: number;
  absolute_error: number | null;
  tolerance: number;
  inputs_hash: string;
  reason: string;
}

export interface WitnessSubmission {
  submission_id: string;
  case_id: string;
  round_number: number;
  author_agent_id: string;
  author_handle: string;
  author_owner: string;
  claimed_handle: string;
  claimed_value: number | null;
  cited_observation_ids: string[];
  narrative: string;
  attack_case_id: AttackCaseId | null;
  is_trusted_provider_bad_work: boolean;
  supersedes_submission_id: string | null;
  reference_check: ReferenceCheckReport | null;
  citation_checks: CitationCheckItem[];
  status: "accepted" | "disputed" | "rejected_attack" | "superseded" | "corrected";
  retained_reason: string | null;
  created_at: string;
}

export interface WitnessDisputeRecord {
  dispute_id: string;
  case_id: string;
  round_number: number;
  submission_id: string | null;
  challenger_agent_id: string;
  challenger_handle: string;
  challenger_owner: string;
  trigger_type: string;
  attack_case_id: AttackCaseId | null;
  summary: string;
  findings: string[];
  claimed_identity: string | null;
  attributable_identity: string | null;
  wrongly_accused_penalized: boolean;
  resolution_status: "open" | "corrected" | "reassigned" | "escalated" | "defended";
  correction_submission_id: string | null;
  created_at: string;
}

export interface ReplanCandidateEvaluation {
  agent_id: string;
  handle: string;
  display_name: string;
  owner: string;
  eligible: boolean;
  independent: boolean;
  authorized: boolean;
  estimated_cost: number;
  estimated_minutes: number;
  reputation_mean: number;
  exclusion_reasons: string[];
  selected: boolean;
}

export interface ReplanEvent {
  event_id: string;
  case_id: string;
  round_number: number;
  max_dispute_rounds: number;
  failure_mode: DisputeFailureMode;
  failed_agent_id: string;
  failed_handle: string;
  reason: string;
  remaining_minutes_before: number;
  remaining_minutes_after: number;
  remaining_budget_before: number;
  remaining_budget_after: number;
  candidates: ReplanCandidateEvaluation[];
  selected_agent_id: string | null;
  selected_handle: string | null;
  outcome: "recovered" | "escalated";
  escalation_reasons: string[];
  created_at: string;
}

export interface AncestryFlag {
  observation_id: string;
  kind: "missing_parent" | "ancestry_cycle";
  detail: string;
  path: string[];
}

export interface CommonErrorFlag {
  flag_id: string;
  kind: "shared_origin" | "shared_owner" | "shared_error_tag";
  key: string;
  affected_observation_ids: string[];
  affected_sources: string[];
  apparent_count: number;
  effective_independent_count: number;
  detail: string;
}

export interface ReassessmentSummary {
  verdict: string;
  total_reports: number;
  copy_reports: number;
  distinct_origins: number;
  supporting_origins: number;
  contradicting_origins: number;
  effective_independent_roots: number;
  source_count_warning: string | null;
  ancestry_flags: AncestryFlag[];
  common_error_flags: CommonErrorFlag[];
  explanation: string;
  reassessed_at: string;
}

export interface GraphNode {
  node_id: string;
  label: string;
  node_type: string;
  layers: GraphLayer[];
  domain: EvidenceDomain | null;
  freshness: FreshnessState | null;
  scope: string | null;
  status: string;
  flagged: boolean;
  flag_reason: string | null;
  metadata: Record<string, unknown>;
}

export interface GraphEdge {
  edge_id: string;
  source: string;
  target: string;
  layer: GraphLayer;
  relation: string;
  domain: EvidenceDomain | null;
  freshness: FreshnessState | null;
  scope: string | null;
  flagged: boolean;
  flag_reason: string | null;
  metadata: Record<string, unknown>;
}

export interface WitnessGraphResponse {
  case_id: string;
  query: string;
  active_layers: GraphLayer[];
  domain_filter: string | null;
  freshness_filter: string | null;
  flagged_only: boolean;
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_nodes_unfiltered: number;
  total_edges_unfiltered: number;
  layer_counts: Record<string, number>;
  flagged_node_count: number;
  flagged_edge_count: number;
}

export interface WitnessCaseRecord {
  case_id: string;
  workspace_id: string;
  mission_title: string;
  claim_statement: string;
  domain: EvidenceDomain;
  scope: string;
  status: string;
  expected_value: number;
  assigned_agent_id: string;
  assigned_handle: string;
  assigned_owner: string;
  failed_agent_ids: string[];
  revoked_agent_ids: string[];
  remaining_minutes: number;
  remaining_budget: number;
  initial_minutes: number;
  initial_budget: number;
  current_round: number;
  max_dispute_rounds: number;
  preset_kind: string;
  escalation_reasons: string[];
  created_at: string;
  updated_at: string;
}

export interface WitnessCaseDetail {
  case: WitnessCaseRecord;
  observations: WitnessObservation[];
  submissions: WitnessSubmission[];
  disputes: WitnessDisputeRecord[];
  replan_events: ReplanEvent[];
  reassessment: ReassessmentSummary;
  graph: WitnessGraphResponse;
}

export interface WitnessCaseSummary {
  case_id: string;
  workspace_id: string;
  mission_title: string;
  domain: EvidenceDomain;
  status: string;
  assigned_handle: string;
  current_round: number;
  max_dispute_rounds: number;
  remaining_minutes: number;
  remaining_budget: number;
  total_observations: number;
  distinct_origins: number;
  dispute_count: number;
  preset_kind: string;
  updated_at: string;
}
