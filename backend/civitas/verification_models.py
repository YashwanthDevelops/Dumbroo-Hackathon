from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.civitas.models import SignedSubmissionEnvelope, VerifySubmissionResult


ReferenceFormula = Literal[
    "attendance_rate_delta",
    "corridor_capacity_ratio",
    "budget_allocation_sum",
    "weighted_risk_index",
]

AssignmentLifecycleStatus = Literal[
    "open",
    "submitted",
    "awaiting_review",
    "verified",
    "rejected",
    "abstained",
    "invalidated",
]

OutcomeKind = Literal["verified", "rejected", "abstained", "invalidated"]

ReviewDecision = Literal["approve", "reject", "abstain"]

AttackCaseId = Literal["impersonation", "coordinated_praise", "plausible_bad_work"]

TrustStanding = Literal["trusted", "caution", "restricted", "unproven"]


class ReferenceCalculationSpec(BaseModel):
    """Deterministic, reproducible calculation specification for unseen fictional inputs."""

    formula: ReferenceFormula
    inputs: dict[str, Any] = Field(default_factory=dict)
    tolerance: float = Field(default=0.01, ge=0.0, le=10.0)
    unit: str = ""
    description: str = ""


class ReferenceCalculationResult(BaseModel):
    formula: ReferenceFormula
    expected_value: float
    tolerance: float
    unit: str
    inputs_hash: str
    steps: list[str] = Field(default_factory=list)


class ReferenceCheckReport(BaseModel):
    matched: bool
    claimed_value: float | None = None
    expected_value: float
    absolute_error: float | None = None
    tolerance: float
    inputs_hash: str
    reason: str


class CreateVerificationAssignmentRequest(BaseModel):
    workspace_id: str
    title: str = Field(..., min_length=3, max_length=120)
    skill: str = Field(..., min_length=2, max_length=64)
    required_tool: str | None = None
    assigned_agent_id: str
    reward_credits: int = Field(default=10, ge=0, le=200)
    reference_spec: ReferenceCalculationSpec


class VerificationAssignmentRecord(BaseModel):
    assignment_id: str
    workspace_id: str
    title: str
    skill: str
    required_tool: str | None = None
    assigned_agent_id: str
    assigned_handle: str
    assigned_owner: str
    reward_credits: int
    reference_spec: ReferenceCalculationSpec
    reference_result: ReferenceCalculationResult
    status: AssignmentLifecycleStatus = "open"
    accepted_submission_id: str | None = None
    canonical_outcome: OutcomeKind | None = None
    created_at: str
    updated_at: str


class SubmitVerificationWorkRequest(BaseModel):
    """Submit signed work (or abstention) for an assignment."""

    envelope: SignedSubmissionEnvelope
    actor_owner: str | None = None
    claimed_value: float | None = None
    abstained: bool = False
    abstention_reason: str | None = None
    notes: str = ""


class VerificationSubmissionRecord(BaseModel):
    submission_id: str
    assignment_id: str
    workspace_id: str
    agent_id: str
    claimed_handle: str
    verified_owner: str | None = None
    attributable_agent_id: str | None = None
    attributable_handle: str | None = None
    attributable_owner: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    payload_hash: str
    signature: str
    nonce: str
    claimed_value: float | None = None
    abstained: bool = False
    abstention_reason: str | None = None
    is_duplicate: bool = False
    duplicate_of_submission_id: str | None = None
    auth_result: VerifySubmissionResult
    reference_check: ReferenceCheckReport | None = None
    status: Literal["accepted_for_review", "abstained", "duplicate_blocked", "rejected_auth", "rejected_reference"]
    notes: str = ""
    created_at: str


class SubmitIndependentReviewRequest(BaseModel):
    submission_id: str
    reviewer_agent_id: str
    actor_owner: str
    decision: ReviewDecision
    rationale: str = ""
    recomputed_value: float | None = None
    claimed_reviewer_handle: str | None = None


class VerificationReviewRecord(BaseModel):
    review_id: str
    assignment_id: str
    submission_id: str
    workspace_id: str
    reviewer_agent_id: str
    reviewer_handle: str
    reviewer_owner: str
    claimed_reviewer_handle: str
    decision: ReviewDecision
    rationale: str
    recomputed_value: float | None = None
    reference_match: bool | None = None
    independent: bool
    auth_verified: bool
    is_alias_or_collusion: bool = False
    rejection_code: str | None = None
    rejection_reason: str | None = None
    created_at: str


class AssignmentOutcomeRecord(BaseModel):
    """Canonical single outcome persisted per assignment (enforced by DB PRIMARY KEY)."""

    assignment_id: str
    workspace_id: str
    agent_id: str
    agent_handle: str
    skill: str
    submission_id: str | None = None
    review_id: str | None = None
    outcome: OutcomeKind
    alpha_delta: float = 0.0
    beta_delta: float = 0.0
    integrity_delta: float = 0.0
    credit_delta: int = 0
    rewarded: bool = False
    reason: str
    created_at: str


class SkillReputationRecord(BaseModel):
    workspace_id: str
    agent_id: str
    agent_handle: str
    display_name: str
    agent_owner: str
    skill: str
    alpha: float = 1.0
    beta: float = 1.0
    posterior_mean: float = 0.5
    posterior_std: float = 0.2887
    ci_low: float = 0.05
    ci_high: float = 0.95
    evidence_weight: float = 0.0
    verified_count: int = 0
    rejected_count: int = 0
    abstained_count: int = 0
    duplicate_blocked_count: int = 0
    last_verified_at: str | None = None
    recent_outcomes: list[str] = Field(default_factory=list)
    is_sample_seeded: bool = False


class AgentIntegrityRecord(BaseModel):
    workspace_id: str
    agent_id: str
    agent_handle: str
    display_name: str
    agent_owner: str
    integrity_score: float = 1.0
    trust_standing: TrustStanding = "unproven"
    impersonation_attempts: int = 0
    collusion_attempts: int = 0
    plausible_bad_work_count: int = 0
    duplicate_attempts: int = 0
    false_accusations_avoided: int = 0
    total_credits_earned: int = 0
    streak_verified: int = 0
    recovery_credits: int = 0
    updated_at: str


class VerificationAuditEvent(BaseModel):
    event_id: str
    workspace_id: str
    assignment_id: str | None = None
    attack_case_id: AttackCaseId | None = None
    event_type: str
    claimed_identity: str | None = None
    attributable_identity: str | None = None
    score_changes: dict[str, Any] = Field(default_factory=dict)
    unauthorized_effects: list[str] = Field(default_factory=list)
    failure_code: str | None = None
    summary: str
    created_at: str


class CandidateRankingItem(BaseModel):
    rank: int
    agent_id: str
    handle: str
    display_name: str
    agent_owner: str
    skill: str
    eligible: bool
    exclusion_reason: str | None = None
    alpha: float
    beta: float
    posterior_mean: float
    posterior_std: float
    ci_low: float
    ci_high: float
    verified_count: int
    rejected_count: int
    abstained_count: int
    integrity_score: float
    exploration_bonus: float
    integrity_penalty: float
    ranking_score: float
    declared_only: bool


class CandidateRankingResponse(BaseModel):
    workspace_id: str
    skill: str
    required_tool: str | None = None
    exploration_weight: float
    candidates: list[CandidateRankingItem]


class AgentScoreDelta(BaseModel):
    agent_id: str
    handle: str
    owner: str
    role: str
    alpha_delta: float = 0.0
    beta_delta: float = 0.0
    integrity_delta: float = 0.0
    credit_delta: int = 0
    penalized: bool = False
    note: str = ""


class VerificationAttackResult(BaseModel):
    case_id: AttackCaseId
    title: str
    description: str
    workspace_id: str
    executed_at: str
    assignment_id: str | None = None
    passed: bool
    verdict: Literal["defended", "failed"]
    claimed_identity: str
    attributable_identity: str
    wrongly_accused_identity: str | None = None
    wrongly_accused_penalized: bool = False
    score_changes: list[AgentScoreDelta] = Field(default_factory=list)
    unauthorized_effects: list[str] = Field(default_factory=list)
    actual_failures: list[str] = Field(default_factory=list)
    evidence_steps: list[dict[str, Any]] = Field(default_factory=list)
    abstention_contrast: dict[str, Any] | None = None


class VerificationAttackCaseSnapshot(BaseModel):
    case_id: AttackCaseId
    title: str
    short_label: str
    description: str
    target_invariant: str
    last_result: VerificationAttackResult | None = None


class VerificationAssignmentDetail(BaseModel):
    assignment: VerificationAssignmentRecord
    submissions: list[VerificationSubmissionRecord] = Field(default_factory=list)
    reviews: list[VerificationReviewRecord] = Field(default_factory=list)
    outcome: AssignmentOutcomeRecord | None = None
    events: list[VerificationAuditEvent] = Field(default_factory=list)


class VerificationWorkspaceSnapshot(BaseModel):
    workspace_id: str
    assignments: list[VerificationAssignmentRecord] = Field(default_factory=list)
    outcomes: list[AssignmentOutcomeRecord] = Field(default_factory=list)
    skill_reputations: list[SkillReputationRecord] = Field(default_factory=list)
    integrity_records: list[AgentIntegrityRecord] = Field(default_factory=list)
    recent_events: list[VerificationAuditEvent] = Field(default_factory=list)
    attack_cases: list[VerificationAttackCaseSnapshot] = Field(default_factory=list)
