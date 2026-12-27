from __future__ import annotations

from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class RunStatus(str, Enum):
    READY = "ready"
    INTERPRETING = "interpreting"
    INVESTIGATING = "investigating"
    DISCOVERING = "discovering"
    AWAITING_RESPONSE = "awaiting_response"
    VERIFYING = "verifying"
    REASSESSING = "reassessing"
    RECOMMENDED = "recommended"
    ESCALATED = "escalated"
    STOPPED = "stopped"
    FAILED = "failed"


class ConditionStatus(str, Enum):
    SUPPORTED = "supported"
    RULED_OUT = "ruled_out"
    UNRESOLVED = "unresolved"


class ObligationStatus(str, Enum):
    OPEN = "open"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


class CollaborationRecord(BaseModel):
    run_id: str
    partner_id: str
    task: str
    outcome: str
    timestamp: str


class AgentProfile(BaseModel):
    id: str
    name: str
    role: str
    owner: str
    capabilities: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    coverage_segments: list[str] = Field(default_factory=list)
    coverage_directions: list[str] = Field(default_factory=list)
    coverage_kinds: list[str] = Field(default_factory=list)
    available: bool = True
    response_minutes: int = 1
    standing: int = 50
    completed_checks: int = 0
    is_newcomer: bool = False
    is_mirror_only: bool = False
    category_color: str = "indigo"
    history: list[CollaborationRecord] = Field(default_factory=list)


class SignedEnvelope(BaseModel):
    message_id: str
    run_id: str
    sender_id: str
    recipient_id: str
    obligation_id: str | None = None
    nonce: str
    payload: dict[str, Any]
    payload_hash: str
    signature: str


class Observation(BaseModel):
    id: str
    source_agent_id: str
    segment: str
    direction: str  # eastbound, westbound, both, stop
    kind: Literal["physical_obstruction", "bus_authorization", "stop_clearance"]
    status: Literal["clear", "blocked", "restricted", "uncertain"]
    observed_at: str  # HH:MM
    expires_at: str | None = None
    vehicle_classes: list[str] = Field(default_factory=lambda: ["bus", "car"])
    text: str
    origin_id: str | None = None
    derived_from_id: str | None = None
    authoritative: bool = False


class Report(BaseModel):
    id: str
    reporter_id: str
    reported_at: str
    observation_id: str | None = None
    derived_from_report_id: str | None = None
    origin_id: str | None = None
    text: str


class RouteCondition(BaseModel):
    id: str
    route_id: str
    segment: str
    direction: str
    kind: Literal["physical_obstruction", "bus_authorization", "stop_clearance"]
    vehicle_class: str = "bus"
    window_start: str
    window_end: str
    max_age_minutes: int = 20
    requires_authority: bool = False
    status: ConditionStatus = ConditionStatus.UNRESOLVED
    supporting_observation_id: str | None = None
    reason: str = "Unverified"


class RouteOption(BaseModel):
    id: str
    name: str
    travel_minutes: int
    eta: str
    stops: list[str]
    crossing_window: str | None = None
    conditions: list[RouteCondition] = Field(default_factory=list)
    eligible: bool = False
    exclusion_reason: str | None = None


class Obligation(BaseModel):
    id: str
    run_id: str
    issuer_id: str
    provider_id: str
    condition_ids: list[str]
    segment: str
    direction: str
    kind: str
    kinds: list[str] = Field(default_factory=list)
    deadline: str
    status: ObligationStatus = ObligationStatus.OPEN


class LedgerEntry(BaseModel):
    id: str
    run_id: str
    agent_id: str
    capability: str
    before: int
    after: int
    delta: int
    reason: str
    obligation_id: str | None = None
    timestamp: str


class RunEvent(BaseModel):
    seq: int
    run_id: str
    timestamp: str
    type: str
    actor: str
    target: str | None = None
    title: str
    detail: str
    data: dict[str, Any] = Field(default_factory=dict)


class CandidateEvaluation(BaseModel):
    agent_id: str
    agent_name: str
    standing: int
    eligible: bool
    selected: bool = False
    resolves_conditions: list[str] = Field(default_factory=list)
    reason: str


class Recommendation(BaseModel):
    disposition: Literal["recommend", "escalate", "stopped", "failed"]
    route_id: str | None = None
    route_name: str | None = None
    predicted_eta: str | None = None
    valid_until: str
    summary: str
    reasons_alternatives_lost: list[str] = Field(default_factory=list)
    unresolved_facts: list[str] = Field(default_factory=list)
    next_useful_check: str | None = None
    superseded: bool = False
    superseded_reason: str | None = None


class AITrace(BaseModel):
    mode: Literal["recorded", "live", "fallback"]
    provider: str = "recorded-gemini"
    model: str
    prompt_version: str
    input_hash: str = ""
    prompt_text: str = ""
    input_summary: str
    structured_response: dict[str, Any] = Field(default_factory=dict)
    interpretation: str
    proposed_followup: str
    policy_validation: str
    policy_overrides: list[str] = Field(default_factory=list)


class AIRuntimeStatus(BaseModel):
    active_mode: Literal["recorded", "live"]
    requested_mode: str
    live_enabled: bool
    active_provider: str
    active_model: str
    prompt_version: str
    recorded_entries_count: int
    providers_configured: dict[str, bool]
    keyless_default: bool = True


class OriginDetail(BaseModel):
    origin_id: str
    observation_id: str
    source_agent_id: str
    segment: str
    direction: str
    kind: str
    status: str
    observed_at: str
    expires_at: str | None = None
    authoritative: bool = False
    text: str
    report_ids: list[str] = Field(default_factory=list)
    reported_times: list[str] = Field(default_factory=list)
    report_count: int = 0
    qualifying: bool = False
    stale_reason: str | None = None


class ProvenanceSummary(BaseModel):
    total_reports: int
    distinct_origins: int
    qualifying_observations: int
    mirror_groups: dict[str, list[str]] = Field(default_factory=dict)
    cyclic_or_missing_reports: list[str] = Field(default_factory=list)
    cyclic_or_missing_observations: list[str] = Field(default_factory=list)
    origin_details: list[OriginDetail] = Field(default_factory=list)


class EvaluationReport(BaseModel):
    """Post-hoc evaluation separating policy compliance from hidden evaluator ground truth."""

    run_id: str
    scenario_id: str
    terminal: bool
    status: str
    recommended_route_id: str | None = None
    policy_compliant: bool
    policy_notes: list[str] = Field(default_factory=list)
    factually_correct: bool | None = None
    factual_notes: list[str] = Field(default_factory=list)
    concealed_common_error: bool = False
    hidden_ground_truth_revealed: dict[str, Any] = Field(default_factory=dict)


class RunState(BaseModel):
    run_id: str
    scenario_id: str
    scenario_name: str
    status: RunStatus = RunStatus.READY
    current_time: str = "07:53"
    departure_time: str = "08:00"
    advice_deadline: str = "07:55"
    arrival_cutoff: str = "08:30"
    inquiry_budget: int = 1
    inquiries_used: int = 0
    presupplied_authorization: bool = False
    presupplied_physical_status: bool = False
    combined_riverside_provider: bool = False
    routes: list[RouteOption] = Field(default_factory=list)
    agents: list[AgentProfile] = Field(default_factory=list)
    reports: list[Report] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    provenance: ProvenanceSummary | None = None
    obligations: list[Obligation] = Field(default_factory=list)
    candidates: list[CandidateEvaluation] = Field(default_factory=list)
    events: list[RunEvent] = Field(default_factory=list)
    ledger: list[LedgerEntry] = Field(default_factory=list)
    recommendation: Recommendation | None = None
    superseded_recommendations: list[Recommendation] = Field(default_factory=list)
    ai_trace: AITrace | None = None
    pending_obligation_id: str | None = None
    error_message: str | None = None
    stop_requested: bool = False
    paused: bool = False
    requires_human_authorization: bool = False
    continued_from_run_id: str | None = None
