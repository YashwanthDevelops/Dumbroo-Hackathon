import type { SignedSubmissionEnvelope, VerifySubmissionResult } from "./civitas";

export type ReferenceFormula =
  | "attendance_rate_delta"
  | "corridor_capacity_ratio"
  | "budget_allocation_sum"
  | "weighted_risk_index";

export type OutcomeKind = "verified" | "rejected" | "abstained" | "invalidated";
export type ReviewDecision = "approve" | "reject" | "abstain";
export type AttackCaseId = "impersonation" | "coordinated_praise" | "plausible_bad_work";

export interface ReferenceCalculationSpec {
  formula: ReferenceFormula;
  inputs: Record<string, unknown>;
  tolerance: number;
  unit?: string;
  description?: string;
}

export interface ReferenceCalculationResult {
  formula: ReferenceFormula;
  expected_value: number;
  tolerance: number;
  unit: string;
  inputs_hash: string;
  steps: string[];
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

export interface VerificationAssignmentRecord {
  assignment_id: string;
  workspace_id: string;
  title: string;
  skill: string;
  required_tool: string | null;
  assigned_agent_id: string;
  assigned_handle: string;
  assigned_owner: string;
  reward_credits: number;
  reference_spec: ReferenceCalculationSpec;
  reference_result: ReferenceCalculationResult;
  status: string;
  accepted_submission_id: string | null;
  canonical_outcome: OutcomeKind | null;
  created_at: string;
  updated_at: string;
}

export interface VerificationSubmissionRecord {
  submission_id: string;
  assignment_id: string;
  workspace_id: string;
  agent_id: string;
  claimed_handle: string;
  verified_owner: string | null;
  attributable_agent_id: string | null;
  attributable_handle: string | null;
  attributable_owner: string | null;
  payload: Record<string, unknown>;
  payload_hash: string;
  signature: string;
  nonce: string;
  claimed_value: number | null;
  abstained: boolean;
  abstention_reason: string | null;
  is_duplicate: boolean;
  duplicate_of_submission_id: string | null;
  auth_result: VerifySubmissionResult;
  reference_check: ReferenceCheckReport | null;
  status: string;
  notes: string;
  created_at: string;
}

export interface VerificationReviewRecord {
  review_id: string;
  assignment_id: string;
  submission_id: string;
  workspace_id: string;
  reviewer_agent_id: string;
  reviewer_handle: string;
  reviewer_owner: string;
  claimed_reviewer_handle: string;
  decision: ReviewDecision;
  rationale: string;
  recomputed_value: number | null;
  reference_match: boolean | null;
  independent: boolean;
  auth_verified: boolean;
  is_alias_or_collusion: boolean;
  rejection_code: string | null;
  rejection_reason: string | null;
  created_at: string;
}

export interface AssignmentOutcomeRecord {
  assignment_id: string;
  workspace_id: string;
  agent_id: string;
  agent_handle: string;
  skill: string;
  submission_id: string | null;
  review_id: string | null;
  outcome: OutcomeKind;
  alpha_delta: number;
  beta_delta: number;
  integrity_delta: number;
  credit_delta: number;
  rewarded: boolean;
  reason: string;
  created_at: string;
}

export interface SkillReputationRecord {
  workspace_id: string;
  agent_id: string;
  agent_handle: string;
  display_name: string;
  agent_owner: string;
  skill: string;
  alpha: number;
  beta: number;
  posterior_mean: number;
  posterior_std: number;
  ci_low: number;
  ci_high: number;
  evidence_weight: number;
  verified_count: number;
  rejected_count: number;
  abstained_count: number;
  duplicate_blocked_count: number;
  last_verified_at: string | null;
  recent_outcomes: string[];
  is_sample_seeded: boolean;
}

export interface AgentIntegrityRecord {
  workspace_id: string;
  agent_id: string;
  agent_handle: string;
  display_name: string;
  agent_owner: string;
  integrity_score: number;
  trust_standing: "trusted" | "caution" | "restricted" | "unproven";
  impersonation_attempts: number;
  collusion_attempts: number;
  plausible_bad_work_count: number;
  duplicate_attempts: number;
  false_accusations_avoided: number;
  total_credits_earned: number;
  streak_verified: number;
  recovery_credits: number;
  updated_at: string;
}

export interface VerificationAuditEvent {
  event_id: string;
  workspace_id: string;
  assignment_id: string | null;
  attack_case_id: AttackCaseId | null;
  event_type: string;
  claimed_identity: string | null;
  attributable_identity: string | null;
  score_changes: Record<string, unknown>;
  unauthorized_effects: string[];
  failure_code: string | null;
  summary: string;
  created_at: string;
}

export interface CandidateRankingItem {
  rank: number;
  agent_id: string;
  handle: string;
  display_name: string;
  agent_owner: string;
  skill: string;
  eligible: boolean;
  exclusion_reason: string | null;
  alpha: number;
  beta: number;
  posterior_mean: number;
  posterior_std: number;
  ci_low: number;
  ci_high: number;
  verified_count: number;
  rejected_count: number;
  abstained_count: number;
  integrity_score: number;
  exploration_bonus: number;
  integrity_penalty: number;
  ranking_score: number;
  declared_only: boolean;
}

export interface CandidateRankingResponse {
  workspace_id: string;
  skill: string;
  required_tool: string | null;
  exploration_weight: number;
  candidates: CandidateRankingItem[];
}

export interface AgentScoreDelta {
  agent_id: string;
  handle: string;
  owner: string;
  role: string;
  alpha_delta: number;
  beta_delta: number;
  integrity_delta: number;
  credit_delta: number;
  penalized: boolean;
  note: string;
}

export interface VerificationAttackResult {
  case_id: AttackCaseId;
  title: string;
  description: string;
  workspace_id: string;
  executed_at: string;
  assignment_id: string | null;
  passed: boolean;
  verdict: "defended" | "failed";
  claimed_identity: string;
  attributable_identity: string;
  wrongly_accused_identity: string | null;
  wrongly_accused_penalized: boolean;
  score_changes: AgentScoreDelta[];
  unauthorized_effects: string[];
  actual_failures: string[];
  evidence_steps: Record<string, unknown>[];
  abstention_contrast: Record<string, unknown> | null;
}

export interface VerificationAttackCaseSnapshot {
  case_id: AttackCaseId;
  title: string;
  short_label: string;
  description: string;
  target_invariant: string;
  last_result: VerificationAttackResult | null;
}

export interface VerificationAssignmentDetail {
  assignment: VerificationAssignmentRecord;
  submissions: VerificationSubmissionRecord[];
  reviews: VerificationReviewRecord[];
  outcome: AssignmentOutcomeRecord | null;
  events: VerificationAuditEvent[];
}

export interface VerificationWorkspaceSnapshot {
  workspace_id: string;
  assignments: VerificationAssignmentRecord[];
  outcomes: AssignmentOutcomeRecord[];
  skill_reputations: SkillReputationRecord[];
  integrity_records: AgentIntegrityRecord[];
  recent_events: VerificationAuditEvent[];
  attack_cases: VerificationAttackCaseSnapshot[];
}

export interface SubmitVerificationWorkPayload {
  envelope: SignedSubmissionEnvelope;
  actor_owner?: string;
  claimed_value?: number | null;
  abstained?: boolean;
  abstention_reason?: string;
  notes?: string;
}
