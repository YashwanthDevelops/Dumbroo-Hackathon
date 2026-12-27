from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.civitas.verification_models import (
    AttackCaseId,
    ReferenceCalculationSpec,
    ReferenceCheckReport,
)


GraphLayer = Literal[
    "collaboration",
    "trust",
    "ownership",
    "evidence",
    "disputes",
    "referrals",
]

EvidenceDomain = Literal["transportation", "csv", "docs", "routing"]

FreshnessState = Literal["fresh", "stale", "expired", "unknown"]

ObservationPolarity = Literal["supports", "contradicts", "neutral"]

WitnessCaseStatus = Literal[
    "active",
    "supported",
    "contested",
    "recovered",
    "escalated",
    "insufficient_evidence",
]

DisputeFailureMode = Literal["rejection", "timeout", "revoked_access"]

SubmissionRetentionStatus = Literal[
    "accepted",
    "disputed",
    "rejected_attack",
    "superseded",
    "corrected",
]

AncestryIssueKind = Literal["missing_parent", "ancestry_cycle"]

ALL_GRAPH_LAYERS: list[GraphLayer] = [
    "collaboration",
    "trust",
    "ownership",
    "evidence",
    "disputes",
    "referrals",
]


class WitnessObservation(BaseModel):
    observation_id: str
    case_id: str
    source_agent_id: str
    source_handle: str
    source_owner: str
    domain: EvidenceDomain = "transportation"
    claim_key: str = "riverside_corridor_status"
    statement: str
    polarity: ObservationPolarity = "supports"
    origin_id: str
    derived_from_id: str | None = None
    is_copy: bool = False
    copy_batch_id: str | None = None
    freshness: FreshnessState = "fresh"
    scope: str = "school_bus_eastbound"
    observed_at: str
    published_at: str
    shared_error_tag: str | None = None
    numeric_value: float | None = None
    unit: str = ""
    ancestry_issue: AncestryIssueKind | None = None
    ancestry_path: list[str] = Field(default_factory=list)
    created_at: str


class CitationCheckItem(BaseModel):
    citation_id: str
    exists: bool
    freshness: FreshnessState = "unknown"
    scope_match: bool = False
    value_match: bool | None = None
    status: Literal["valid", "missing", "stale", "scope_mismatch", "value_mismatch"]
    reason: str


class WitnessSubmission(BaseModel):
    submission_id: str
    case_id: str
    round_number: int = 1
    author_agent_id: str
    author_handle: str
    author_owner: str
    claimed_handle: str
    claimed_value: float | None = None
    cited_observation_ids: list[str] = Field(default_factory=list)
    narrative: str
    attack_case_id: AttackCaseId | None = None
    is_trusted_provider_bad_work: bool = False
    supersedes_submission_id: str | None = None
    reference_check: ReferenceCheckReport | None = None
    citation_checks: list[CitationCheckItem] = Field(default_factory=list)
    status: SubmissionRetentionStatus = "accepted"
    retained_reason: str | None = None
    created_at: str


class WitnessDisputeRecord(BaseModel):
    dispute_id: str
    case_id: str
    round_number: int
    submission_id: str | None = None
    challenger_agent_id: str
    challenger_handle: str
    challenger_owner: str
    trigger_type: Literal[
        "attack_impersonation",
        "attack_coordinated_praise",
        "attack_plausible_bad_work",
        "conflicting_observation",
        "broken_ancestry",
        "common_error",
        "rejection",
        "timeout",
        "revoked_access",
        "manual_challenge",
    ]
    attack_case_id: AttackCaseId | None = None
    summary: str
    findings: list[str] = Field(default_factory=list)
    claimed_identity: str | None = None
    attributable_identity: str | None = None
    wrongly_accused_penalized: bool = False
    resolution_status: Literal["open", "corrected", "reassigned", "escalated", "defended"] = "open"
    correction_submission_id: str | None = None
    created_at: str


class ReplanCandidateEvaluation(BaseModel):
    agent_id: str
    handle: str
    display_name: str
    owner: str
    eligible: bool
    independent: bool
    authorized: bool
    estimated_cost: int
    estimated_minutes: int
    reputation_mean: float
    exclusion_reasons: list[str] = Field(default_factory=list)
    selected: bool = False


class ReplanEvent(BaseModel):
    event_id: str
    case_id: str
    round_number: int
    max_dispute_rounds: int
    failure_mode: DisputeFailureMode
    failed_agent_id: str
    failed_handle: str
    reason: str
    remaining_minutes_before: int
    remaining_minutes_after: int
    remaining_budget_before: int
    remaining_budget_after: int
    candidates: list[ReplanCandidateEvaluation] = Field(default_factory=list)
    selected_agent_id: str | None = None
    selected_handle: str | None = None
    outcome: Literal["recovered", "escalated"]
    escalation_reasons: list[str] = Field(default_factory=list)
    created_at: str


class AncestryFlag(BaseModel):
    observation_id: str
    kind: AncestryIssueKind
    detail: str
    path: list[str] = Field(default_factory=list)


class CommonErrorFlag(BaseModel):
    flag_id: str
    kind: Literal["shared_origin", "shared_owner", "shared_error_tag"]
    key: str
    affected_observation_ids: list[str] = Field(default_factory=list)
    affected_sources: list[str] = Field(default_factory=list)
    apparent_count: int
    effective_independent_count: int
    detail: str


class ReassessmentSummary(BaseModel):
    verdict: WitnessCaseStatus
    total_reports: int
    copy_reports: int
    distinct_origins: int
    supporting_origins: int
    contradicting_origins: int
    effective_independent_roots: int
    source_count_warning: str | None = None
    ancestry_flags: list[AncestryFlag] = Field(default_factory=list)
    common_error_flags: list[CommonErrorFlag] = Field(default_factory=list)
    explanation: str
    reassessed_at: str


class GraphNode(BaseModel):
    node_id: str
    label: str
    node_type: Literal["agent", "owner", "observation", "origin", "submission", "dispute", "mission"]
    layers: list[GraphLayer] = Field(default_factory=list)
    domain: EvidenceDomain | None = None
    freshness: FreshnessState | None = None
    scope: str | None = None
    status: str = "active"
    flagged: bool = False
    flag_reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    edge_id: str
    source: str
    target: str
    layer: GraphLayer
    relation: str
    domain: EvidenceDomain | None = None
    freshness: FreshnessState | None = None
    scope: str | None = None
    flagged: bool = False
    flag_reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WitnessGraphResponse(BaseModel):
    case_id: str
    query: str = ""
    active_layers: list[GraphLayer] = Field(default_factory=list)
    domain_filter: str | None = None
    freshness_filter: str | None = None
    flagged_only: bool = False
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    total_nodes_unfiltered: int = 0
    total_edges_unfiltered: int = 0
    layer_counts: dict[str, int] = Field(default_factory=dict)
    flagged_node_count: int = 0
    flagged_edge_count: int = 0


class WitnessCaseRecord(BaseModel):
    case_id: str
    workspace_id: str
    mission_title: str
    claim_statement: str
    domain: EvidenceDomain = "transportation"
    scope: str = "school_bus_eastbound"
    status: WitnessCaseStatus = "active"
    reference_spec: ReferenceCalculationSpec
    expected_value: float
    assigned_agent_id: str
    assigned_handle: str
    assigned_owner: str
    failed_agent_ids: list[str] = Field(default_factory=list)
    revoked_agent_ids: list[str] = Field(default_factory=list)
    remaining_minutes: int = 30
    remaining_budget: int = 30
    initial_minutes: int = 30
    initial_budget: int = 30
    current_round: int = 1
    max_dispute_rounds: int = 3
    preset_kind: str = "custom"
    escalation_reasons: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class WitnessCaseDetail(BaseModel):
    case: WitnessCaseRecord
    observations: list[WitnessObservation] = Field(default_factory=list)
    submissions: list[WitnessSubmission] = Field(default_factory=list)
    disputes: list[WitnessDisputeRecord] = Field(default_factory=list)
    replan_events: list[ReplanEvent] = Field(default_factory=list)
    reassessment: ReassessmentSummary
    graph: WitnessGraphResponse


class WitnessCaseSummary(BaseModel):
    case_id: str
    workspace_id: str
    mission_title: str
    domain: EvidenceDomain
    status: WitnessCaseStatus
    assigned_handle: str
    current_round: int
    max_dispute_rounds: int
    remaining_minutes: int
    remaining_budget: int
    total_observations: int
    distinct_origins: int
    dispute_count: int
    preset_kind: str
    updated_at: str


class CreateWitnessCaseRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    mission_title: str = Field(..., min_length=3, max_length=140)
    claim_statement: str = Field(..., min_length=5, max_length=400)
    domain: EvidenceDomain = "transportation"
    scope: str = "school_bus_eastbound"
    reference_spec: ReferenceCalculationSpec | None = None
    remaining_minutes: int = Field(default=30, ge=0, le=240)
    remaining_budget: int = Field(default=30, ge=0, le=500)
    max_dispute_rounds: int = Field(default=3, ge=1, le=8)
    preset_kind: Literal["reference_dispute", "infeasible_escalation", "custom"] = "reference_dispute"


class InjectCopiesRequest(BaseModel):
    count: int = Field(default=100, ge=1, le=500)
    origin_id: str | None = None
    parent_observation_id: str | None = None
    freshness: FreshnessState = "stale"


class AddWitnessObservationRequest(BaseModel):
    source_agent_id: str | None = None
    source_handle: str | None = None
    source_owner: str | None = None
    domain: EvidenceDomain = "docs"
    claim_key: str = "riverside_corridor_status"
    statement: str = Field(
        default="Independent field notice contradicts the mirrored status: eastbound bus clearance is suspended pending inspection."
    )
    polarity: ObservationPolarity = "contradicts"
    origin_id: str | None = None
    derived_from_id: str | None = None
    freshness: FreshnessState = "fresh"
    scope: str = "school_bus_eastbound"
    shared_error_tag: str | None = None
    numeric_value: float | None = None
    unit: str = ""
    broken_ancestry_mode: AncestryIssueKind | None = None


class InjectMissionAttackRequest(BaseModel):
    attack_case_id: AttackCaseId
    include_correction: bool = True
    notes: str = ""


class ReplanRequest(BaseModel):
    failure_mode: DisputeFailureMode
    reason: str = ""
    minute_cost: int = Field(default=8, ge=0, le=120)
    exhaust_resources: bool = False
