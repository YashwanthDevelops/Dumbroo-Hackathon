from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.civitas.mission_models import (
    AssignmentRecord,
    InboxMessage,
    MissionMessage,
    MissionRecord,
    SpecialistProposal,
)

OperationMode = Literal["manual", "supervised", "autonomous", "isolated"]

SourceMode = Literal["keyless_deterministic", "live_env", "recorded_replay"]

ActivityCardKind = Literal[
    "recruitment",
    "proposal",
    "specialist_created",
    "tool_call",
    "dispute",
    "verification",
    "artifact",
    "intervention",
]

InterventionType = Literal[
    "pause",
    "resume",
    "stop",
    "revoke_agent",
    "replace_agent",
    "reject_proposal",
    "add_evidence",
    "adjust_budget",
    "set_operation_mode",
    "follow_up_control",
    "add_verifier",
    "stop_chart_generation",
    "late_reply_blocked",
    "restart_guard",
    "recompute_finding",
]


class ArtifactFinding(BaseModel):
    finding_id: str
    label: str
    value: Any
    unit: str = ""
    source_ref: str = ""
    recomputable: bool = False
    recompute_spec: dict[str, Any] = Field(default_factory=dict)
    recompute_status: Literal["unverified", "confirmed", "changed", "unavailable"] = "unverified"
    recompute_note: str | None = None
    last_recomputed_at: str | None = None


class MissionArtifactVersion(BaseModel):
    artifact_id: str
    mission_id: str
    version: int
    title: str
    filename: str
    content_type: str = "text/markdown"
    format: Literal["markdown", "json", "csv"] = "markdown"
    content: str
    sha256: str
    authors: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    calculation_refs: list[dict[str, Any]] = Field(default_factory=list)
    findings: list[ArtifactFinding] = Field(default_factory=list)
    acceptance_status: Literal["pending", "verified", "disputed", "superseded", "stopped"] = "pending"
    parent_artifact_id: str | None = None
    plan_version: int = 1
    created_at: str


class MissionIntervention(BaseModel):
    intervention_id: str
    mission_id: str
    intervention_type: InterventionType
    actor: str = "coordinator-human"
    reason: str = ""
    target_id: str | None = None
    before_state: dict[str, Any] = Field(default_factory=dict)
    after_state: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class MissionControlEvent(BaseModel):
    event_id: str
    mission_id: str
    seq: int
    event_type: str
    actor: str
    summary: str
    card_kind: ActivityCardKind | None = None
    linked_agent_id: str | None = None
    linked_assignment_id: str | None = None
    linked_artifact_id: str | None = None
    linked_proposal_id: str | None = None
    source_mode: SourceMode = "keyless_deterministic"
    latency_ms: int = 0
    elapsed_ms: int = 0
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class MissionGraphNode(BaseModel):
    id: str
    node_type: Literal["coordinator", "assignment", "agent", "proposal", "artifact"]
    label: str
    subtitle: str = ""
    status: str = "pending"
    agent_id: str | None = None
    assignment_id: str | None = None
    proposal_id: str | None = None
    artifact_id: str | None = None
    agent_owner: str | None = None
    tools: list[str] = Field(default_factory=list)
    latency_ms: int = 0
    elapsed_ms: int = 0
    revoked: bool = False


class MissionGraphEdge(BaseModel):
    id: str
    source: str
    target: str
    edge_type: Literal["depends_on", "assigned_to", "proposes", "produces", "reviews", "inbox"]
    label: str = ""


class MissionGraphSnapshot(BaseModel):
    nodes: list[MissionGraphNode] = Field(default_factory=list)
    edges: list[MissionGraphEdge] = Field(default_factory=list)


class MissionControlMetadata(BaseModel):
    mission_id: str
    operation_mode: OperationMode = "supervised"
    paused: bool = False
    stopped_at: str | None = None
    reputation_frozen: bool = False
    credit_frozen: bool = False
    revoked_agent_ids: list[str] = Field(default_factory=list)
    late_replies_blocked: list[dict[str, Any]] = Field(default_factory=list)
    chart_generation_stopped: bool = False
    last_event_seq: int = 0
    updated_at: str


class MissionControlState(BaseModel):
    mission: MissionRecord
    operation_mode: OperationMode = "supervised"
    paused: bool = False
    stopped_at: str | None = None
    reputation_frozen: bool = False
    credit_frozen: bool = False
    revoked_agent_ids: list[str] = Field(default_factory=list)
    late_replies_blocked: list[dict[str, Any]] = Field(default_factory=list)
    chart_generation_stopped: bool = False
    source_mode: SourceMode = "keyless_deterministic"
    source_mode_label: str = "Keyless Deterministic (Honest Local)"
    replay_safe: bool = True
    last_event_seq: int = 0
    elapsed_ms: int = 0
    graph: MissionGraphSnapshot = Field(default_factory=MissionGraphSnapshot)
    timeline: list[MissionControlEvent] = Field(default_factory=list)
    activity_cards: list[MissionControlEvent] = Field(default_factory=list)
    artifacts: list[MissionArtifactVersion] = Field(default_factory=list)
    interventions: list[MissionIntervention] = Field(default_factory=list)
    assignments: list[AssignmentRecord] = Field(default_factory=list)
    pending_proposals: list[SpecialistProposal] = Field(default_factory=list)
    all_proposals: list[SpecialistProposal] = Field(default_factory=list)
    promoted_agent_ids: list[str] = Field(default_factory=list)
    inbox_messages: list[InboxMessage] = Field(default_factory=list)
    messages: list[MissionMessage] = Field(default_factory=list)
    changed_task_keys: list[str] = Field(default_factory=list)
    preserved_task_keys: list[str] = Field(default_factory=list)
    last_follow_up_explanation: str | None = None


class MissionReplayResponse(BaseModel):
    mission_id: str
    source_mode: SourceMode = "recorded_replay"
    source_mode_label: str = "Recorded Replay (Persisted Events)"
    total_events: int
    since_seq: int = 0
    events: list[MissionControlEvent] = Field(default_factory=list)


class MissionRecomputeResult(BaseModel):
    mission_id: str
    artifact_id: str
    finding_id: str
    previous_value: Any
    recomputed_value: Any
    status: Literal["confirmed", "changed", "unavailable"]
    note: str
    source_ref: str
    recomputed_at: str


class RestartCheckReport(BaseModel):
    mission_id: str
    status: str
    message_count: int
    duplicate_message_seqs: int
    assignment_count: int
    pending_proposal_count: int
    agent_count_in_mission: int
    budget_used: int
    implicit_restart_triggered: bool = False
    reputation_frozen: bool = False
    credit_frozen: bool = False
    idempotent: bool = True
    note: str


# ------------------------------------------------------------------
# API Requests
# ------------------------------------------------------------------
class MissionInterventionRequest(BaseModel):
    intervention_type: Literal[
        "pause",
        "resume",
        "stop",
        "revoke_agent",
        "replace_agent",
        "reject_proposal",
        "add_evidence",
        "adjust_budget",
        "set_operation_mode",
    ]
    actor: str = "coordinator-human"
    reason: str = ""
    target_id: str | None = None
    operation_mode: OperationMode | None = None
    budget_limit: int | None = Field(default=None, ge=0, le=500)
    evidence_filename: str | None = None
    evidence_content: str | None = None
    replacement_agent_id: str | None = None


class MissionFollowUpControlRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    sender_label: str = "Coordinator"
    actor: str = "coordinator-human"
    idempotency_key: str | None = None


class MissionLateReplyRequest(BaseModel):
    assignment_id: str | None = None
    agent_id: str | None = None
    payload_summary: str = "Late completion payload arrived after stop"
    claimed_credit: int = Field(default=5, ge=0, le=100)
