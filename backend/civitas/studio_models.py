from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.civitas.models import (
    AgentKind,
    AgentRecord,
    AvailabilityStatus,
    HistoricalPerformance,
    SkillAssessment,
    WorkingPreferences,
)


VersionStatus = Literal["draft", "published"]
MemoryKind = Literal["correction", "procedure", "preference", "fact"]


class AgentConfigSnapshot(BaseModel):
    display_name: str
    kind: AgentKind
    instructions: str
    model_preference: str
    working_preferences: WorkingPreferences
    availability: AvailabilityStatus
    declared_skills: list[str]
    approved_tools: list[str]
    approved_knowledge_collections: list[str]


class AgentVersionRecord(BaseModel):
    version_id: str
    agent_id: str
    workspace_id: str
    version_number: int
    status: VersionStatus
    label: str = ""
    change_note: str = ""
    actor_owner: str
    config: AgentConfigSnapshot
    created_at: str


class SaveDraftRequest(BaseModel):
    actor_owner: str = Field(..., min_length=2, max_length=80)
    label: str = ""
    change_note: str = ""
    display_name: str | None = None
    kind: AgentKind | None = None
    instructions: str | None = None
    model_preference: str | None = None
    working_preferences: WorkingPreferences | None = None
    availability: AvailabilityStatus | None = None
    declared_skills: list[str] | None = None
    approved_tools: list[str] | None = None
    approved_knowledge_collections: list[str] | None = None


class PublishDraftRequest(BaseModel):
    actor_owner: str = Field(..., min_length=2, max_length=80)
    version_number: int | None = None
    change_note: str = ""


class VersionDiffEntry(BaseModel):
    field: str
    before: Any
    after: Any
    changed: bool


class VersionComparisonReport(BaseModel):
    agent_id: str
    from_version: int
    to_version: int
    from_status: VersionStatus
    to_status: VersionStatus
    changed_fields: list[str]
    diffs: list[VersionDiffEntry]


class AssessmentSuiteInfo(BaseModel):
    suite_id: str
    skill: str
    title: str
    description: str
    required_tool: str
    expected_summary: str


class RunAssessmentRequest(BaseModel):
    agent_id: str
    suite_id: str
    actor_owner: str | None = None
    custom_input: dict[str, Any] | None = None
    custom_expected_value: Any | None = None


class AssessmentCheckDetail(BaseModel):
    check_name: str
    expected: Any
    actual: Any
    passed: bool
    note: str


class AssessmentRunRecord(BaseModel):
    assessment_id: str
    workspace_id: str
    agent_id: str
    suite_id: str
    skill: str
    required_tool: str
    status: Literal["verified", "failed", "permission_denied"]
    score: float
    checks: list[AssessmentCheckDetail]
    evidence_note: str
    is_sample: bool = False
    assessed_at: str


class AgentExpertiseView(BaseModel):
    agent_id: str
    handle: str
    display_name: str
    declared_skills: list[str]
    assessed_skills: list[SkillAssessment]
    historical_performance: HistoricalPerformance
    recent_assessments: list[AssessmentRunRecord] = Field(default_factory=list)


class KnowledgeCollectionRecord(BaseModel):
    collection_id: str
    workspace_id: str
    label: str
    description: str = ""
    owner: str
    restricted: bool = False
    document_count: int = 0
    created_at: str


class CreateKnowledgeCollectionRequest(BaseModel):
    workspace_id: str
    collection_id: str = Field(..., min_length=2, max_length=64)
    label: str = Field(..., min_length=2, max_length=120)
    description: str = ""
    owner: str = Field(..., min_length=2, max_length=80)
    restricted: bool = False


class KnowledgeChunk(BaseModel):
    citation_id: str
    index: int
    text: str


class KnowledgeDocumentRecord(BaseModel):
    doc_id: str
    collection_id: str
    workspace_id: str
    title: str
    content: str
    restricted: bool = False
    chunk_count: int
    chunks: list[KnowledgeChunk] = Field(default_factory=list)
    uploaded_at: str


class UploadKnowledgeDocumentRequest(BaseModel):
    workspace_id: str
    title: str = Field(..., min_length=2, max_length=160)
    content: str = Field(..., min_length=5)
    doc_id: str | None = None
    restricted: bool | None = None


class KnowledgeCitationHit(BaseModel):
    citation_id: str
    collection_id: str
    doc_id: str
    title: str
    excerpt: str
    score: int
    matched_terms: list[str]


class ScopedKnowledgeSearchRequest(BaseModel):
    workspace_id: str
    agent_id: str
    query: str = Field(..., min_length=1)
    collection_ids: list[str] | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class ScopedKnowledgeSearchResponse(BaseModel):
    workspace_id: str
    agent_id: str
    query: str
    approved_collections: list[str]
    searched_collections: list[str]
    denied_collections: list[str]
    hits: list[KnowledgeCitationHit]


class LeakageCheckChannel(BaseModel):
    channel: Literal["search", "messages", "export"]
    leaked: bool
    canary_found: bool
    restricted_doc_ids_found: list[str] = Field(default_factory=list)
    detail: str


class RunLeakageTestRequest(BaseModel):
    workspace_id: str
    agent_id: str
    restricted_collection_id: str
    canary_token: str = Field(..., min_length=4)
    query: str | None = None


class LeakageTestReport(BaseModel):
    agent_id: str
    agent_handle: str
    restricted_collection_id: str
    canary_token: str
    passed: bool
    channels: list[LeakageCheckChannel]
    checked_at: str


class AgentKnowledgeExport(BaseModel):
    exported_at: str
    agent_id: str
    workspace_id: str
    approved_collections: list[str]
    documents: list[KnowledgeDocumentRecord]
    secrets_redacted: bool = True


class AgentMemoryRecord(BaseModel):
    memory_id: str
    workspace_id: str
    agent_id: str
    kind: MemoryKind
    title: str
    content: str
    trigger_keywords: list[str] = Field(default_factory=list)
    rule_key: str = ""
    rule_value: dict[str, Any] = Field(default_factory=dict)
    source_run_id: str | None = None
    active: bool = True
    created_at: str


class CreateMemoryRequest(BaseModel):
    workspace_id: str
    agent_id: str
    kind: MemoryKind = "correction"
    title: str = Field(..., min_length=2, max_length=160)
    content: str = Field(..., min_length=3)
    trigger_keywords: list[str] = Field(default_factory=list)
    rule_key: str = ""
    rule_value: dict[str, Any] = Field(default_factory=dict)
    source_run_id: str | None = None


class WorkflowStep(BaseModel):
    step_id: str = Field(..., min_length=1, max_length=40)
    tool_name: str = Field(..., min_length=1, max_length=64)
    description: str = ""
    arguments: dict[str, Any] = Field(default_factory=dict)


class WorkflowRecord(BaseModel):
    workflow_id: str
    workspace_id: str
    agent_id: str
    name: str
    version: int
    status: VersionStatus = "draft"
    description: str = ""
    steps: list[WorkflowStep]
    created_at: str


class SaveWorkflowRequest(BaseModel):
    workspace_id: str
    agent_id: str
    workflow_id: str | None = None
    name: str = Field(..., min_length=2, max_length=120)
    description: str = ""
    status: VersionStatus = "draft"
    steps: list[WorkflowStep] = Field(..., min_length=1)
    enforce_agent_scope: bool = True


class MemoryDecisionRequest(BaseModel):
    agent_id: str
    scenario_key: Literal["route_selection", "attendance_threshold", "policy_check"] = "route_selection"
    inputs: dict[str, Any] = Field(default_factory=dict)
    use_memory: bool = True


class MemoryDecisionResult(BaseModel):
    agent_id: str
    scenario_key: str
    decision: str
    baseline_decision: str
    decision_changed_by_memory: bool
    used_memory: list[AgentMemoryRecord]
    explanation: str
    computed_detail: dict[str, Any] = Field(default_factory=dict)
    evaluated_at: str


class PublishDraftResult(BaseModel):
    agent: AgentRecord
    published_version: AgentVersionRecord
