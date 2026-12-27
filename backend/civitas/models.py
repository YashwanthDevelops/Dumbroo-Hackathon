from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


WorkspaceKind = Literal["empty", "fictional_education", "judge"]
AgentKind = Literal["cognitive", "computational", "hybrid"]
AvailabilityStatus = Literal["available", "busy", "offline"]
DiagnosticStatus = Literal["ok", "degraded", "error"]


APPROVED_TOOL_CATALOG: tuple[dict[str, str], ...] = (
    {
        "id": "csv_inspect",
        "label": "CSV Inspection & Profiling",
        "description": "Read authorized CSV columns, missing values, and summary statistics.",
    },
    {
        "id": "doc_search",
        "label": "Scoped Document Search",
        "description": "Search authorized fictional policy and memo collections with citations.",
    },
    {
        "id": "route_compute",
        "label": "Road Graph & Route Evaluator",
        "description": "Evaluate fictional road closures, travel times, and vehicle eligibility.",
    },
    {
        "id": "school_plan_compute",
        "label": "School Continuity Planner",
        "description": "Combine fictional school needs, policy, flood evidence, fleet capacity, and routes into a sourced plan for human review.",
    },
    {
        "id": "provenance_trace",
        "label": "Three Witnesses Provenance Tracer",
        "description": "Trace observation derivations, collapse mirrors, and surface broken ancestry.",
    },
    {
        "id": "evidence_verify",
        "label": "Independent Evidence Verifier",
        "description": "Recompute numerical claims and verify citations independently.",
    },
    {
        "id": "stop_clearance_check",
        "label": "Stop Clearance Check",
        "description": "Verify school bus stop clearance conditions within a time window.",
    },
    {
        "id": "bus_authorization_check",
        "label": "Municipal Bus Authorization Check",
        "description": "Verify municipal authorization for school bus bridge crossings.",
    },
    {
        "id": "physical_road_check",
        "label": "Physical Roadway Clearance Check",
        "description": "Verify physical roadway obstruction status on a corridor.",
    },
)

APPROVED_KNOWLEDGE_COLLECTIONS: tuple[dict[str, str], ...] = (
    {
        "id": "district_policies_fictional",
        "label": "Fictional District Policies",
        "description": "Synthetic school continuity and transportation policy memos.",
    },
    {
        "id": "attendance_records_fictional",
        "label": "Fictional Attendance Datasets",
        "description": "Synthetic anonymized school attendance CSV fixtures.",
    },
    {
        "id": "corridor_sensors_fictional",
        "label": "Fictional Corridor & Bridge Sensors",
        "description": "Synthetic bridge, flood, and roadway sensor logs.",
    },
    {
        "id": "fleet_inventory_fictional",
        "label": "Fictional Vehicle Fleet Inventory",
        "description": "Synthetic bus capacities, accessibility classes, and depot schedules.",
    },
)

APPROVED_TOOL_IDS: frozenset[str] = frozenset(t["id"] for t in APPROVED_TOOL_CATALOG)
APPROVED_COLLECTION_IDS: frozenset[str] = frozenset(c["id"] for c in APPROVED_KNOWLEDGE_COLLECTIONS)


class AvatarSpec(BaseModel):
    seed: str
    initials: str
    bg_color: str
    accent_color: str
    shape: Literal["hex", "circle", "rounded"] = "rounded"


class WorkingPreferences(BaseModel):
    max_concurrent_tasks: int = Field(default=2, ge=1, le=10)
    response_style: Literal["concise", "detailed", "structured"] = "concise"
    require_evidence_links: bool = True
    preferred_budget_cap: int = Field(default=50, ge=0, le=500)


class SkillAssessment(BaseModel):
    skill: str
    status: Literal["unassessed", "verified", "failed"] = "unassessed"
    score: float | None = None
    assessed_at: str | None = None
    evidence_note: str = ""
    is_sample: bool = False


class CapabilityHistory(BaseModel):
    completed: int = 0
    verified: int = 0
    rejected: int = 0


class HistoricalPerformance(BaseModel):
    completed_tasks: int = 0
    verified_tasks: int = 0
    rejected_tasks: int = 0
    success_rate: float | None = None
    is_sample_history: bool = False
    sample_note: str | None = None
    by_capability: dict[str, CapabilityHistory] = Field(default_factory=dict)


class WorkspaceRecord(BaseModel):
    workspace_id: str
    name: str
    kind: WorkspaceKind
    description: str
    is_sample_seeded: bool = False
    sample_label: str | None = None
    onboarding_dismissed: bool = False
    reset_count: int = 0
    agent_count: int = 0
    created_at: str
    updated_at: str


class AgentRecord(BaseModel):
    """Public agent identity and profile. Never includes secret signing keys or API keys."""

    agent_id: str
    workspace_id: str
    handle: str
    display_name: str
    avatar: AvatarSpec
    agent_owner: str
    kind: AgentKind = "hybrid"
    instructions: str = ""
    model_preference: str = "keyless-deterministic"
    working_preferences: WorkingPreferences = Field(default_factory=WorkingPreferences)
    availability: AvailabilityStatus = "available"
    declared_skills: list[str] = Field(default_factory=list)
    assessed_skills: list[SkillAssessment] = Field(default_factory=list)
    historical_performance: HistoricalPerformance = Field(default_factory=HistoricalPerformance)
    approved_tools: list[str] = Field(default_factory=list)
    approved_knowledge_collections: list[str] = Field(default_factory=list)
    is_sample: bool = False
    sample_label: str | None = None
    identity_fingerprint: str
    version: int = 1
    created_at: str
    updated_at: str


class CreateAgentRequest(BaseModel):
    workspace_id: str
    agent_owner: str = Field(..., min_length=2, max_length=80)
    handle: str | None = None
    display_name: str | None = None
    natural_language_spec: str | None = None
    kind: AgentKind | None = None
    instructions: str | None = None
    model_preference: str | None = None
    working_preferences: WorkingPreferences | None = None
    availability: AvailabilityStatus | None = None
    declared_skills: list[str] | None = None
    approved_tools: list[str] = Field(default_factory=list)
    approved_knowledge_collections: list[str] = Field(default_factory=list)
    actor_owner: str | None = None


class UpdateAgentRequest(BaseModel):
    actor_owner: str = Field(..., min_length=2, max_length=80)
    display_name: str | None = None
    instructions: str | None = None
    model_preference: str | None = None
    working_preferences: WorkingPreferences | None = None
    availability: AvailabilityStatus | None = None
    declared_skills: list[str] | None = None
    approved_tools: list[str] | None = None
    approved_knowledge_collections: list[str] | None = None


class UpdateWorkspaceSettingsRequest(BaseModel):
    onboarding_dismissed: bool | None = None
    name: str | None = None


class SignSubmissionRequest(BaseModel):
    workspace_id: str
    agent_id: str
    actor_owner: str
    claimed_handle: str | None = None
    required_tool: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    nonce: str | None = None


class SignedSubmissionEnvelope(BaseModel):
    message_id: str
    workspace_id: str
    agent_id: str
    claimed_handle: str
    required_tool: str | None = None
    nonce: str
    payload: dict[str, Any]
    payload_hash: str
    signature: str
    identity_fingerprint: str


class VerifySubmissionRequest(BaseModel):
    envelope: SignedSubmissionEnvelope
    expected_agent_id: str | None = None
    expected_handle: str | None = None
    required_tool: str | None = None
    record_nonce: bool = True


class VerifySubmissionResult(BaseModel):
    authenticated: bool
    authorized: bool
    accepted: bool
    reason: str
    error_code: str | None = None
    agent_id: str
    claimed_handle: str
    verified_owner: str | None = None
    identity_fingerprint: str | None = None
    required_tool: str | None = None


class DiagnosticCheck(BaseModel):
    name: str
    status: DiagnosticStatus
    summary: str
    detail: dict[str, Any] = Field(default_factory=dict)
    remediation: str | None = None


class ProviderDiagnostic(BaseModel):
    provider: str
    status: Literal["ready", "configured", "unavailable", "not_configured"]
    mode: Literal["keyless", "local", "cloud_env"]
    summary: str
    remediation: str | None = None


class DiagnosticsReport(BaseModel):
    status: Literal["healthy", "degraded", "error"]
    checked_at: str
    python_version: str
    db_path: str
    dependencies: list[DiagnosticCheck]
    storage: DiagnosticCheck
    connectivity: DiagnosticCheck
    providers: list[ProviderDiagnostic]
    runtime_queues: dict[str, Any]
    actionable_steps: list[str]


class CatalogResponse(BaseModel):
    tools: list[dict[str, str]]
    knowledge_collections: list[dict[str, str]]


class WorkspaceExport(BaseModel):
    exported_at: str
    workspace: WorkspaceRecord
    agents: list[AgentRecord]
    secrets_redacted: bool = True
