from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


MissionStatus = Literal[
    "draft",
    "needs_clarification",
    "running",
    "awaiting_approval",
    "paused",
    "completed",
    "stopped",
    "failed",
]

MissionInputMode = Literal["chat", "structured"]

ExecutionMode = Literal["keyless", "model"]

InterpretationMode = Literal["keyless_deterministic", "model_backed", "model_failed"]

GapKind = Literal["unavailable_expertise", "forbidden_tool"]

AssignmentStatus = Literal[
    "pending",
    "assigned",
    "running",
    "completed",
    "reviewed",
    "refused",
    "invalidated",
    "blocked",
    "failed",
    "stopped",
]

AssignmentOutcomeState = Literal[
    "pending",
    "work_submitted",
    "accepted",
    "blocked",
    "failed",
    "stopped",
]

AssignmentKind = Literal["coordinate", "analyze", "research", "route", "verify", "synthesize"]

ProposalStatus = Literal["pending", "approved", "rejected", "expired", "blocked"]

ReservationStatus = Literal["reserved", "settled", "released"]

InboxMessageType = Literal[
    "assignment_dispatched",
    "assignment_accepted",
    "assignment_refused",
    "work_submitted",
    "review_requested",
    "review_verdict",
    "plan_revised",
    "specialist_proposed",
    "specialist_approved",
    "specialist_rejected",
    "specialist_expired",
    "escalation",
    "checkpoint",
]

MissionRole = Literal["user", "coordinator", "system", "agent"]


class MissionAttachment(BaseModel):
    attachment_id: str
    mission_id: str
    filename: str
    content_type: str = "text/plain"
    size_bytes: int
    sha256: str
    content: str
    is_fictional: bool = True
    created_at: str


class MissionAttachmentInput(BaseModel):
    filename: str = Field(..., min_length=1, max_length=120)
    content_type: str = "text/plain"
    content: str = Field(..., max_length=200_000)


class MissionConstraints(BaseModel):
    time_scope: str | None = None
    deadline: str | None = None
    max_participants: int = Field(default=6, ge=1, le=20)
    budget_limit: int = Field(default=40, ge=0, le=500)
    evidence_requirements: list[str] = Field(
        default_factory=lambda: ["cite_inputs", "independent_review"]
    )
    require_independent_review: bool = True
    max_cycles: int = Field(default=3, ge=1, le=10)
    max_retries: int = Field(default=2, ge=0, le=5)


class CandidateEvaluation(BaseModel):
    agent_id: str
    handle: str
    display_name: str
    agent_owner: str
    selected: bool
    reasons: list[str] = Field(default_factory=list)
    exclusion_reasons: list[str] = Field(default_factory=list)
    score: float = 0.0
    standing: int = 50
    is_temporary: bool = False
    expires_at: str | None = None


class AssignmentRecord(BaseModel):
    assignment_id: str
    mission_id: str
    plan_version: int = 1
    task_key: str
    title: str
    description: str
    kind: AssignmentKind
    required_tools: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    required_collections: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)
    scope_tag: str = "all"
    deadline: str | None = None
    estimated_cost: int = 5
    status: AssignmentStatus = "pending"
    outcome_state: AssignmentOutcomeState = "pending"
    assigned_agent_id: str | None = None
    assigned_handle: str | None = None
    assigned_owner: str | None = None
    review_of_assignment_id: str | None = None
    candidate_evaluations: list[CandidateEvaluation] = Field(default_factory=list)
    refused_agent_ids: list[str] = Field(default_factory=list)
    refusal_reason: str | None = None
    output_summary: str | None = None
    output_data: dict[str, Any] | None = None
    submission_message_id: str | None = None
    submission_verified: bool = False
    review_verdict: Literal["approved", "changes_requested", "rejected"] | None = None
    review_notes: str | None = None
    retries_used: int = 0
    invalidated_by_version: int | None = None
    invalidation_reason: str | None = None
    created_at: str
    updated_at: str


class PlanVersionSnapshot(BaseModel):
    version: int
    summary: str
    time_scope: str | None = None
    constraints: MissionConstraints
    assignments: list[dict[str, Any]] = Field(default_factory=list)
    reason: str = "Initial plan"
    created_at: str


class MissionMessage(BaseModel):
    message_id: str
    mission_id: str
    seq: int
    role: MissionRole
    sender_label: str
    agent_id: str | None = None
    kind: Literal[
        "chat",
        "plan_preview",
        "clarification",
        "follow_up",
        "explanation",
        "proposal",
        "result",
        "system",
    ] = "chat"
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class SpecialistProposal(BaseModel):
    proposal_id: str
    mission_id: str
    assignment_id: str
    status: ProposalStatus = "pending"
    gap_kind: GapKind = "unavailable_expertise"
    gap_description: str
    role: str
    display_name: str
    handle: str
    agent_owner: str = "mission-temp-owner"
    model_preference: str = "keyless-deterministic"
    requested_tools: list[str] = Field(default_factory=list)
    authorized_tools: list[str] = Field(default_factory=list)
    unavailable_tools: list[str] = Field(default_factory=list)
    data_access_collections: list[str] = Field(default_factory=list)
    data_access_attachments: list[str] = Field(default_factory=list)
    estimated_cost: int = 6
    ttl_minutes: int = 60
    max_tasks: int = 3
    limitation_note: str | None = None
    created_agent_id: str | None = None
    decided_by: str | None = None
    decided_at: str | None = None
    decision_note: str | None = None
    idempotency_key: str | None = None
    created_at: str
    updated_at: str


class TemporarySpecialistMeta(BaseModel):
    agent_id: str
    workspace_id: str
    mission_id: str
    proposal_id: str
    is_temporary: bool = True
    promoted: bool = False
    expires_at: str
    max_tasks: int = 3
    tasks_completed: int = 0
    created_at: str
    promoted_at: str | None = None
    expired: bool = False


class ResourceReservation(BaseModel):
    reservation_id: str
    mission_id: str
    assignment_id: str | None = None
    proposal_id: str | None = None
    amount: int = Field(..., ge=0)
    status: ReservationStatus = "reserved"
    reason: str = ""
    settled_at: str | None = None
    released_at: str | None = None
    created_at: str
    updated_at: str


class InboxMessage(BaseModel):
    inbox_id: str
    mission_id: str
    seq: int
    to_agent_id: str
    to_handle: str
    from_agent_id: str | None = None
    from_handle: str
    message_type: InboxMessageType
    assignment_id: str | None = None
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class MissionEvent(BaseModel):
    event_id: str
    mission_id: str
    seq: int
    event_type: str
    actor: str
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)
    checkpoint_safe: bool = True
    created_at: str


class MissionRecord(BaseModel):
    mission_id: str
    workspace_id: str
    title: str
    objective: str
    input_mode: MissionInputMode = "chat"
    status: MissionStatus = "draft"
    plan_version: int = 1
    constraints: MissionConstraints = Field(default_factory=MissionConstraints)
    budget_used: int = 0
    budget_reserved: int = 0
    ambiguity_flags: list[str] = Field(default_factory=list)
    clarification_prompt: str | None = None
    plan_summary: str = ""
    plan_versions: list[PlanVersionSnapshot] = Field(default_factory=list)
    final_synthesis: str | None = None
    last_checkpoint_seq: int = 0
    recovery_needed: bool = False
    cycles_used: int = 0
    created_by: str = "coordinator-human"
    branch_of_mission_id: str | None = None
    excluded_agent_ids: list[str] = Field(default_factory=list)
    execution_mode: ExecutionMode = "keyless"
    interpretation_mode: InterpretationMode = "keyless_deterministic"
    interpretation_provider: str | None = None
    interpretation_model: str | None = None
    interpretation_error: str | None = None
    ollama_url: str | None = None
    requires_mode_switch_confirmation: bool = False
    created_at: str
    updated_at: str


class CapabilityHistoryEntry(BaseModel):
    entry_id: str
    workspace_id: str
    agent_id: str
    agent_handle: str
    agent_owner: str
    mission_id: str | None = None
    assignment_id: str | None = None
    obligation: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    attribution: str
    reason: str
    delta: int
    before_standing: int = Field(..., ge=0, le=100)
    after_standing: int = Field(..., ge=0, le=100)
    controlled_fault: bool = False
    created_at: str


class AgentStandingSummary(BaseModel):
    workspace_id: str
    agent_id: str
    handle: str
    agent_owner: str
    standing: int = Field(default=50, ge=0, le=100)
    history_count: int = 0
    last_updated_at: str | None = None


class WithheldClaimRecord(BaseModel):
    claim_id: str
    mission_id: str
    assignment_id: str
    agent_id: str
    agent_handle: str
    claim_type: str
    claimed_summary: str
    discrepancy: str
    controlled_fault: bool = False
    replacement_assignment_id: str | None = None
    created_at: str


class MissionDetail(BaseModel):
    mission: MissionRecord
    messages: list[MissionMessage] = Field(default_factory=list)
    attachments: list[MissionAttachment] = Field(default_factory=list)
    assignments: list[AssignmentRecord] = Field(default_factory=list)
    proposals: list[SpecialistProposal] = Field(default_factory=list)
    specialists: list[TemporarySpecialistMeta] = Field(default_factory=list)
    reservations: list[ResourceReservation] = Field(default_factory=list)
    inbox_messages: list[InboxMessage] = Field(default_factory=list)
    events: list[MissionEvent] = Field(default_factory=list)
    active_plan: PlanVersionSnapshot | None = None
    selected_agents: list[dict[str, Any]] = Field(default_factory=list)
    handoffs: list[dict[str, Any]] = Field(default_factory=list)
    tool_outcomes: list[dict[str, Any]] = Field(default_factory=list)
    review_decisions: list[dict[str, Any]] = Field(default_factory=list)
    capability_history: list[CapabilityHistoryEntry] = Field(default_factory=list)
    withheld_claims: list[WithheldClaimRecord] = Field(default_factory=list)
    agent_standings: dict[str, int] = Field(default_factory=dict)
    last_event_seq: int = 0


# ------------------------------------------------------------------
# API Requests
# ------------------------------------------------------------------
class CreateMissionRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    objective: str = Field(..., min_length=3, max_length=3000)
    title: str | None = None
    input_mode: MissionInputMode = "chat"
    constraints: MissionConstraints | None = None
    attachments: list[MissionAttachmentInput] = Field(default_factory=list)
    structured_tasks: list[dict[str, Any]] | None = None
    auto_launch: bool = False
    created_by: str = "coordinator-human"
    idempotency_key: str | None = None
    execution_mode: ExecutionMode = "keyless"
    provider: str | None = None
    model: str | None = None
    ollama_url: str | None = None


class SwitchMissionModeRequest(BaseModel):
    execution_mode: ExecutionMode = "keyless"
    provider: str | None = None
    model: str | None = None
    ollama_url: str | None = None
    auto_launch: bool = False


class BranchMissionRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    objective: str | None = Field(default=None, min_length=3, max_length=3000)
    excluded_agent_ids: list[str] = Field(default_factory=list, max_length=20)
    budget_limit: int | None = Field(default=None, ge=0, le=500)


class MissionBranchResponse(BaseModel):
    mission: MissionRecord
    attachments: list[MissionAttachment]
    assignments: list[AssignmentRecord]
    experiment: dict[str, Any]


class UpdatePlanPreviewRequest(BaseModel):
    objective: str | None = None
    constraints: MissionConstraints | None = None
    task_overrides: list[dict[str, Any]] | None = None


class FollowUpRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    attachments: list[MissionAttachmentInput] = Field(default_factory=list)
    sender_label: str = "Coordinator"
    execute_immediately: bool = True
    idempotency_key: str | None = None


class ProposalConfigureRequest(BaseModel):
    display_name: str | None = None
    handle: str | None = None
    agent_owner: str | None = None
    model_preference: str | None = None
    authorized_tools: list[str] | None = None
    data_access_collections: list[str] | None = None
    data_access_attachments: list[str] | None = None
    estimated_cost: int | None = Field(default=None, ge=0, le=500)
    ttl_minutes: int | None = Field(default=None, ge=1, le=10080)
    max_tasks: int | None = Field(default=None, ge=1, le=50)


class ProposalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    actor: str = "coordinator-human"
    note: str | None = None
    idempotency_key: str | None = None
    edits: ProposalConfigureRequest | None = None


class RefuseAssignmentRequest(BaseModel):
    agent_id: str
    reason: str = "Capacity or scope conflict"
    auto_reassign: bool = True


class PromoteSpecialistRequest(BaseModel):
    actor: str = "coordinator-human"
    note: str | None = None


class SubmitAssignmentWorkRequest(BaseModel):
    envelope: dict[str, Any]
    abstained: bool = False
    abstention_reason: str | None = None
    controlled_fault: bool = False


class ReviewAssignmentRequest(BaseModel):
    reviewer_agent_id: str
    decision: Literal["approved", "changes_requested", "rejected"] = "approved"
    rationale: str = ""
    campaign_id: str | None = None
    controlled_fault: bool = False


FaultKind = Literal[
    "wrong_mean",
    "wrong_direction_route",
    "impersonation",
    "fabricated_praise",
    "tampered_submission",
    "stale_submission",
    "replay_submission",
    "honest_uncertainty",
]


class InjectFaultRequest(BaseModel):
    fault_kind: FaultKind
    attacker_agent_id: str | None = None
    victim_agent_id: str | None = None
    reviewer_agent_id: str | None = None
    campaign_id: str | None = None
    wrong_mean_value: float = 99.5
    auto_replace: bool = True
