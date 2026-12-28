from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal


def _load_local_dotenv() -> None:
    """Load key=value pairs from repo-root .env without overriding existing env vars."""
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and val:
            os.environ.setdefault(key, val)


_load_local_dotenv()

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.ai.adapter import get_ai_runtime_status
from backend.civitas.attack_proof_suite import (
    AttackProofSuiteReport,
    AttackProofSuiteRequest,
    run_attack_proof_suite,
)
from backend.civitas.mission_control_engine import MissionControlEngine
from backend.civitas.mission_control_router import create_mission_control_router
from backend.civitas.mission_control_store import MissionControlStore
from backend.civitas.mission_engine import CivitasMissionEngine
from backend.civitas.mission_models import (
    CreateMissionRequest,
    FollowUpRequest,
    SwitchMissionModeRequest,
    MissionDetail,
    MissionRecord,
    PromoteSpecialistRequest,
    ProposalConfigureRequest,
    ProposalDecisionRequest,
    AgentStandingSummary,
    CapabilityHistoryEntry,
    InjectFaultRequest as MissionInjectFaultRequest,
    RefuseAssignmentRequest,
    ReviewAssignmentRequest,
    SpecialistProposal,
    SubmitAssignmentWorkRequest,
    TemporarySpecialistMeta,
    UpdatePlanPreviewRequest,
)
from backend.civitas.mission_store import CivitasMissionStore
from backend.civitas.models import (
    AgentRecord,
    CatalogResponse,
    CreateAgentRequest,
    DiagnosticsReport,
    SignedSubmissionEnvelope,
    SignSubmissionRequest,
    UpdateAgentRequest,
    UpdateWorkspaceSettingsRequest,
    VerifySubmissionRequest,
    VerifySubmissionResult,
    WorkspaceExport,
    WorkspaceRecord,
)
from backend.civitas.service import (
    CivitasAuthorizationError,
    CivitasConflictError,
    CivitasError,
    CivitasNotFoundError,
    CivitasService,
)
from backend.civitas.providers import (
    ProviderError,
    benchmark_ollama_model,
    discover_models,
    validate_user_ollama_url,
)
from backend.civitas.runtime import CivitasRuntimeService
from backend.civitas.runtime_models import (
    BenchmarkRequest,
    ModelBenchmarkReport,
    ModelDiscoveryReport,
    PlaygroundRunRecord,
    PlaygroundRunRequest,
    PlaygroundToolDefinition,
    QueueSnapshot,
)
from backend.civitas.store import CivitasStore
from backend.civitas.verification_engine import CivitasVerificationEngine
from backend.civitas.verification_router import create_verification_router
from backend.civitas.verification_store import CivitasVerificationStore
from backend.civitas.studio_models import (
    AgentExpertiseView,
    AgentKnowledgeExport,
    AgentMemoryRecord,
    AgentVersionRecord,
    AssessmentRunRecord,
    AssessmentSuiteInfo,
    CreateKnowledgeCollectionRequest,
    CreateMemoryRequest,
    KnowledgeCollectionRecord,
    KnowledgeDocumentRecord,
    LeakageTestReport,
    MemoryDecisionRequest,
    MemoryDecisionResult,
    PublishDraftRequest,
    PublishDraftResult,
    RunAssessmentRequest,
    RunLeakageTestRequest,
    SaveDraftRequest,
    SaveWorkflowRequest,
    ScopedKnowledgeSearchRequest,
    ScopedKnowledgeSearchResponse,
    UploadKnowledgeDocumentRequest,
    VersionComparisonReport,
    WorkflowRecord,
)
from backend.civitas.studio_service import CivitasStudioService
from backend.civitas.studio_store import CivitasStudioStore
from backend.civitas.social_router import create_social_router
from backend.civitas.social_service import CivitasSocialService
from backend.civitas.social_store import CivitasSocialStore
from backend.civitas.tools import list_playground_tools
from backend.civitas.workbench_router import create_workbench_router
from backend.civitas.workbench_store import WorkbenchStore
from backend.civitas.witnesses_engine import CivitasWitnessesEngine
from backend.civitas.witnesses_router import create_witnesses_router
from backend.civitas.witnesses_store import CivitasWitnessesStore
from backend.domain.attacks import (
    AttackCaseSnapshot,
    AttackExecutionResult,
    AttackLabEngine,
    AttackSuiteReport,
)
from backend.domain.comparison import (
    ComparisonEngine,
    ComparisonReport,
)
from backend.domain.engine import InvestigationEngine
from backend.domain.models import (
    AIRuntimeStatus,
    EvaluationReport,
    LedgerEntry,
    Observation,
    Report,
    RunEvent,
    RunState,
    SignedEnvelope,
)
from backend.storage.sqlite_store import SQLiteRunStore


class CreateRunRequest(BaseModel):
    scenario_id: str = "reference_morning"
    arrival_cutoff: str | None = None
    inquiry_budget: int | None = None
    presupplied_authorization: bool | None = None
    presupplied_physical_status: bool | None = None
    combined_riverside_provider: bool | None = None
    concealed_common_error: bool | None = None
    presupplied_observations: list[Observation] | None = None
    presupplied_reports: list[Report] | None = None
    rename_map: dict[str, str] | None = None
    permission_overrides: dict[str, list[str]] | None = None
    standing_overrides: dict[str, int] | None = None
    timeout_providers: list[str] | None = None
    inject_fault_at_step: str | None = None
    continue_from_run_id: str | None = None
    human_authorized: bool = False
    shuffle_seed: int | None = None


class LateReplyRequest(BaseModel):
    obligation_id: str | None = None
    provider_id: str | None = None
    observation: Observation | None = None


class TimeoutRequest(BaseModel):
    reason: str | None = None


class InjectFaultRequest(BaseModel):
    reason: str = "Injected system fault in verification pipeline"


class UpdatePermissionsRequest(BaseModel):
    permissions: list[str] = Field(default_factory=list)


class ApplyCorrectionRequest(BaseModel):
    observation: Observation
    reason: str | None = None


class InjectMirrorsRequest(BaseModel):
    count: int = Field(default=100, ge=1, le=500)
    origin_id: str = "OBS-001"


class AddDistinctObservationRequest(BaseModel):
    observation: Observation | None = None
    report: Report | None = None


class InjectBrokenAncestryRequest(BaseModel):
    mode: Literal["missing", "cycle"] = "missing"


def create_app(db_path: str | None = None) -> FastAPI:
    resolved_db = (
        db_path
        if db_path is not None
        else os.getenv("CIVITAS_DB_PATH") or str(Path(".civitas") / "civitas.db")
    )
    if resolved_db != ":memory:":
        Path(resolved_db).parent.mkdir(parents=True, exist_ok=True)
    app = FastAPI(
        title="Civitas & Three Witnesses API",
        version="0.2.0",
        description="Civitas persistent agent network and Three Witnesses, One Source reference API.",
    )
    default_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
    extra_origins = [
        o.strip()
        for o in os.getenv("CORS_ALLOW_ORIGINS", "").split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=default_origins + extra_origins,
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    engine = InvestigationEngine()
    attack_lab = AttackLabEngine()
    comparison_engine = ComparisonEngine()
    store = SQLiteRunStore(db_path=resolved_db)
    civitas_store = CivitasStore(db_path=resolved_db)
    civitas = CivitasService(store=civitas_store)
    runtime = CivitasRuntimeService(store=civitas_store)
    studio_store = CivitasStudioStore(db_path=resolved_db)
    studio = CivitasStudioService(civitas=civitas, studio_store=studio_store)
    mission_store = CivitasMissionStore(db_path=resolved_db)
    missions = CivitasMissionEngine(civitas=civitas, mission_store=mission_store)
    mc_store = MissionControlStore(db_path=resolved_db)
    mission_control = MissionControlEngine(
        civitas=civitas,
        mission_store=mission_store,
        mission_engine=missions,
        control_store=mc_store,
    )
    app.include_router(create_mission_control_router(mission_control))
    verification_store = CivitasVerificationStore(db_path=resolved_db)
    verification = CivitasVerificationEngine(civitas=civitas, store=verification_store)
    app.include_router(create_verification_router(verification))
    social_store = CivitasSocialStore(db_path=resolved_db)
    social = CivitasSocialService(
        civitas=civitas,
        social_store=social_store,
        verification_store=verification_store,
    )
    app.include_router(create_social_router(social))
    workbench_store = WorkbenchStore(db_path=resolved_db)
    app.include_router(create_workbench_router(workbench_store))
    witnesses_store = CivitasWitnessesStore(db_path=resolved_db)
    witnesses = CivitasWitnessesEngine(
        civitas=civitas,
        store=witnesses_store,
        verification_store=verification_store,
    )
    app.include_router(create_witnesses_router(witnesses))

    @app.get("/api/diagnostics", response_model=DiagnosticsReport)
    @app.get("/api/civitas/diagnostics", response_model=DiagnosticsReport)
    def diagnostics(probe_ollama: bool = Query(default=True)) -> DiagnosticsReport:
        return civitas.run_diagnostics(probe_ollama=probe_ollama)

    # ------------------------------------------------------------------
    # Civitas Workspaces, Persistent Agent Registry & Auth (Issue #10)
    # ------------------------------------------------------------------
    @app.get("/api/civitas/catalog", response_model=CatalogResponse)
    def get_civitas_catalog() -> CatalogResponse:
        return civitas.get_catalog()

    @app.get("/api/civitas/workspaces", response_model=list[WorkspaceRecord])
    def list_workspaces() -> list[WorkspaceRecord]:
        return civitas.list_workspaces()

    @app.get("/api/civitas/workspaces/{workspace_id}", response_model=WorkspaceRecord)
    def get_workspace(workspace_id: str) -> WorkspaceRecord:
        try:
            return civitas.get_workspace(workspace_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/api/civitas/workspaces/{workspace_id}", response_model=WorkspaceRecord)
    def update_workspace(
        workspace_id: str, req: UpdateWorkspaceSettingsRequest
    ) -> WorkspaceRecord:
        try:
            return civitas.update_workspace_settings(workspace_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/workspaces/{workspace_id}/reset", response_model=WorkspaceRecord)
    def reset_workspace(workspace_id: str) -> WorkspaceRecord:
        try:
            return civitas.reset_workspace(workspace_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/civitas/workspaces/{workspace_id}/export", response_model=WorkspaceExport)
    def export_workspace(workspace_id: str) -> WorkspaceExport:
        try:
            return civitas.export_workspace(workspace_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/civitas/agents", response_model=list[AgentRecord])
    def search_agents(
        workspace_id: str | None = Query(default=None),
        q: str | None = Query(default=None),
        agent_owner: str | None = Query(default=None),
        skill: str | None = Query(default=None),
        permission: str | None = Query(default=None),
        availability: str | None = Query(default=None),
        kind: str | None = Query(default=None),
        directory_only: bool = Query(default=False),
    ) -> list[AgentRecord]:
        try:
            agents = civitas.search_agents(
                workspace_id=workspace_id,
                q=q,
                agent_owner=agent_owner,
                skill=skill,
                permission=permission,
                availability=availability,
                kind=kind,
            )
            if directory_only:
                temporary = {item.agent_id for item in mission_store.list_specialists()
                             if item.is_temporary and not item.promoted}
                agents = [agent for agent in agents if agent.agent_id not in temporary
                          and not (agent.is_sample and agent.agent_id.startswith("agt_edu_"))]
            return agents
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/agents", response_model=AgentRecord, status_code=201)
    def create_agent(req: CreateAgentRequest) -> AgentRecord:
        try:
            return civitas.create_agent(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/civitas/agents/{agent_id}", response_model=AgentRecord)
    def get_agent(agent_id: str) -> AgentRecord:
        try:
            return civitas.get_agent(agent_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/api/civitas/agents/{agent_id}", response_model=AgentRecord)
    def update_agent(agent_id: str, req: UpdateAgentRequest) -> AgentRecord:
        try:
            return civitas.update_agent(agent_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/submissions/sign", response_model=SignedSubmissionEnvelope)
    def sign_submission(req: SignSubmissionRequest) -> SignedSubmissionEnvelope:
        try:
            return civitas.sign_submission(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/civitas/submissions/verify", response_model=VerifySubmissionResult)
    def verify_submission(req: VerifySubmissionRequest) -> VerifySubmissionResult:
        return civitas.verify_submission(req)

    # ------------------------------------------------------------------
    # Civitas AI Runtime, Model Discovery, Benchmark & Playground (Issue #11)
    # ------------------------------------------------------------------
    @app.get("/api/civitas/runtime/models", response_model=ModelDiscoveryReport)
    def runtime_discover_models(
        probe_timeout: float = Query(default=3.0, ge=0.5, le=15.0),
        include_api: bool = False,
        ollama_url: str | None = Query(default=None),
    ) -> ModelDiscoveryReport:
        try:
            validated_url = validate_user_ollama_url(ollama_url)
        except ProviderError as exc:
            raise HTTPException(status_code=400, detail=exc.message) from exc
        return discover_models(
            ollama_url=validated_url,
            probe_timeout=probe_timeout,
            include_api=include_api,
        )

    @app.post("/api/civitas/runtime/benchmark", response_model=ModelBenchmarkReport)
    def runtime_benchmark_model(req: BenchmarkRequest) -> ModelBenchmarkReport:
        return benchmark_ollama_model(req.model, timeout_seconds=req.timeout_seconds)

    @app.get("/api/civitas/runtime/tools", response_model=list[PlaygroundToolDefinition])
    def runtime_list_tools() -> list[PlaygroundToolDefinition]:
        return list_playground_tools()

    @app.get("/api/civitas/runtime/queues", response_model=dict[str, QueueSnapshot])
    def runtime_queues() -> dict[str, QueueSnapshot]:
        return runtime.queue_snapshots()

    @app.post("/api/civitas/runtime/runs", response_model=PlaygroundRunRecord, status_code=201)
    def runtime_create_run(req: PlaygroundRunRequest) -> PlaygroundRunRecord:
        return runtime.run_playground(req)

    @app.get("/api/civitas/runtime/runs", response_model=list[PlaygroundRunRecord])
    def runtime_list_runs(
        workspace_id: str | None = Query(default=None),
        limit: int = Query(default=30, ge=1, le=100),
    ) -> list[PlaygroundRunRecord]:
        return runtime.list_runs(workspace_id=workspace_id, limit=limit)

    @app.get("/api/civitas/runtime/runs/{run_id}", response_model=PlaygroundRunRecord)
    def runtime_get_run(run_id: str) -> PlaygroundRunRecord:
        rec = runtime.get_run(run_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Runtime run '{run_id}' not found.")
        return rec

    @app.get("/api/civitas/runtime/runs/{run_id}/replay", response_model=PlaygroundRunRecord)
    def runtime_replay_run(run_id: str) -> PlaygroundRunRecord:
        rec = runtime.replay_run(run_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Runtime run '{run_id}' not found.")
        return rec

    @app.post("/api/civitas/runtime/runs/{run_id}/cancel")
    def runtime_cancel_run(run_id: str) -> dict[str, Any]:
        cancelled = runtime.cancel_run(run_id)
        return {"run_id": run_id, "cancel_requested": cancelled}

    # ------------------------------------------------------------------
    # Civitas Agent Studio, Knowledge, Memory & Skills (Issue #13)
    # ------------------------------------------------------------------
    @app.get("/api/civitas/studio/agents/{agent_id}/versions", response_model=list[AgentVersionRecord])
    def studio_list_versions(agent_id: str) -> list[AgentVersionRecord]:
        try:
            return studio.list_versions(agent_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/agents/{agent_id}/drafts", response_model=AgentVersionRecord, status_code=201)
    def studio_save_draft(agent_id: str, req: SaveDraftRequest) -> AgentVersionRecord:
        try:
            return studio.save_draft(agent_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/agents/{agent_id}/versions/compare", response_model=VersionComparisonReport)
    def studio_compare_versions(
        agent_id: str,
        from_version: int = Query(..., ge=1),
        to_version: int = Query(..., ge=1),
    ) -> VersionComparisonReport:
        try:
            return studio.compare_versions(agent_id, from_version, to_version)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/agents/{agent_id}/publish", response_model=PublishDraftResult)
    def studio_publish_draft(agent_id: str, req: PublishDraftRequest) -> PublishDraftResult:
        try:
            return studio.publish_draft(agent_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/assessments/suites", response_model=list[AssessmentSuiteInfo])
    def studio_list_assessment_suites() -> list[AssessmentSuiteInfo]:
        return studio.list_assessment_suites()

    @app.get("/api/civitas/studio/agents/{agent_id}/expertise", response_model=AgentExpertiseView)
    def studio_get_expertise(agent_id: str) -> AgentExpertiseView:
        try:
            return studio.get_expertise_view(agent_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/assessments/run", response_model=AssessmentRunRecord, status_code=201)
    def studio_run_assessment(req: RunAssessmentRequest) -> AssessmentRunRecord:
        try:
            return studio.run_assessment(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/knowledge/collections", response_model=list[KnowledgeCollectionRecord])
    def studio_list_collections(
        workspace_id: str | None = Query(default=None),
    ) -> list[KnowledgeCollectionRecord]:
        return studio.list_collections(workspace_id=workspace_id)

    @app.post("/api/civitas/studio/knowledge/collections", response_model=KnowledgeCollectionRecord, status_code=201)
    def studio_create_collection(req: CreateKnowledgeCollectionRequest) -> KnowledgeCollectionRecord:
        try:
            return studio.create_collection(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/knowledge/collections/{collection_id}/documents", response_model=list[KnowledgeDocumentRecord])
    def studio_list_documents(
        collection_id: str,
        workspace_id: str = Query(...),
    ) -> list[KnowledgeDocumentRecord]:
        return studio.list_documents(collection_id=collection_id, workspace_id=workspace_id)

    @app.post("/api/civitas/studio/knowledge/collections/{collection_id}/documents", response_model=KnowledgeDocumentRecord, status_code=201)
    def studio_upload_document(
        collection_id: str, req: UploadKnowledgeDocumentRequest
    ) -> KnowledgeDocumentRecord:
        try:
            return studio.upload_document(collection_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/knowledge/search", response_model=ScopedKnowledgeSearchResponse)
    def studio_search_knowledge(req: ScopedKnowledgeSearchRequest) -> ScopedKnowledgeSearchResponse:
        try:
            return studio.search_scoped_knowledge(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/agents/{agent_id}/knowledge/export", response_model=AgentKnowledgeExport)
    def studio_export_agent_knowledge(agent_id: str) -> AgentKnowledgeExport:
        try:
            return studio.export_agent_knowledge_bundle(agent_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/knowledge/leakage-test", response_model=LeakageTestReport)
    def studio_run_leakage_test(req: RunLeakageTestRequest) -> LeakageTestReport:
        try:
            return studio.run_leakage_test(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/agents/{agent_id}/memory", response_model=list[AgentMemoryRecord])
    def studio_list_memory(
        agent_id: str, active_only: bool = Query(default=True)
    ) -> list[AgentMemoryRecord]:
        try:
            return studio.list_memories(agent_id, active_only=active_only)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/memory", response_model=AgentMemoryRecord, status_code=201)
    def studio_create_memory(req: CreateMemoryRequest) -> AgentMemoryRecord:
        try:
            return studio.create_memory(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/civitas/studio/memory/{memory_id}")
    def studio_deactivate_memory(memory_id: str) -> dict[str, Any]:
        try:
            return studio.deactivate_memory(memory_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/memory/evaluate-decision", response_model=MemoryDecisionResult)
    def studio_evaluate_memory_decision(req: MemoryDecisionRequest) -> MemoryDecisionResult:
        try:
            return studio.evaluate_decision_with_memory(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/civitas/studio/agents/{agent_id}/workflows", response_model=list[WorkflowRecord])
    def studio_list_workflows(agent_id: str) -> list[WorkflowRecord]:
        try:
            return studio.list_workflows(agent_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/studio/workflows", response_model=WorkflowRecord, status_code=201)
    def studio_save_workflow(req: SaveWorkflowRequest) -> WorkflowRecord:
        try:
            return studio.save_workflow(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Civitas Autonomous Missions, Chat & Specialist Spawning (Issue #12)
    # ------------------------------------------------------------------
    @app.get("/api/civitas/missions", response_model=list[MissionRecord])
    def list_missions(workspace_id: str | None = Query(default=None)) -> list[MissionRecord]:
        return missions.list_missions(workspace_id=workspace_id)

    @app.post("/api/civitas/missions", response_model=MissionDetail, status_code=201)
    def create_mission(req: CreateMissionRequest) -> MissionDetail:
        try:
            return missions.create_mission(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/civitas/missions/{mission_id}/tokens")
    def stream_agent_answers(mission_id: str) -> StreamingResponse:
        if mission_store.get_mission(mission_id) is None:
            raise HTTPException(status_code=404, detail="Unknown mission")
        return StreamingResponse(
            missions.agent_streams.subscribe(mission_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/civitas/missions/{mission_id}", response_model=MissionDetail)
    def get_mission(
        mission_id: str, after_seq: int = Query(default=0, ge=0)
    ) -> MissionDetail:
        try:
            return missions.get_mission_detail(mission_id, after_seq=after_seq)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/api/civitas/missions/{mission_id}/plan", response_model=MissionDetail)
    def update_mission_plan(
        mission_id: str, req: UpdatePlanPreviewRequest
    ) -> MissionDetail:
        try:
            return missions.update_plan_preview(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/switch-mode", response_model=MissionDetail)
    def switch_mission_mode(mission_id: str, req: SwitchMissionModeRequest) -> MissionDetail:
        try:
            return missions.switch_mission_mode(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/launch", response_model=MissionDetail)
    def launch_mission(
        mission_id: str,
        idempotency_key: str | None = Query(default=None),
    ) -> MissionDetail:
        try:
            return missions.launch_mission(mission_id, idempotency_key=idempotency_key)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/follow-up", response_model=MissionDetail)
    def follow_up_mission(mission_id: str, req: FollowUpRequest) -> MissionDetail:
        try:
            return missions.post_follow_up(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/stop", response_model=MissionDetail)
    def stop_mission(mission_id: str) -> MissionDetail:
        try:
            return missions.stop_mission(mission_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/recover", response_model=MissionDetail)
    def recover_mission(mission_id: str) -> MissionDetail:
        try:
            return missions.recover_mission(mission_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post(
        "/api/civitas/missions/{mission_id}/assignments/{assignment_id}/refuse",
        response_model=MissionDetail,
    )
    def refuse_mission_assignment(
        mission_id: str, assignment_id: str, req: RefuseAssignmentRequest
    ) -> MissionDetail:
        try:
            return missions.refuse_assignment(mission_id, assignment_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch(
        "/api/civitas/missions/{mission_id}/proposals/{proposal_id}",
        response_model=SpecialistProposal,
    )
    def configure_mission_proposal(
        mission_id: str, proposal_id: str, req: ProposalConfigureRequest
    ) -> SpecialistProposal:
        try:
            return missions.configure_proposal(mission_id, proposal_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post(
        "/api/civitas/missions/{mission_id}/proposals/{proposal_id}/decide",
        response_model=MissionDetail,
    )
    def decide_mission_proposal(
        mission_id: str, proposal_id: str, req: ProposalDecisionRequest
    ) -> MissionDetail:
        try:
            return missions.decide_proposal(mission_id, proposal_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post(
        "/api/civitas/missions/{mission_id}/specialists/{agent_id}/promote",
        response_model=TemporarySpecialistMeta,
    )
    def promote_mission_specialist(
        mission_id: str, agent_id: str, req: PromoteSpecialistRequest
    ) -> TemporarySpecialistMeta:
        try:
            return missions.promote_specialist(mission_id, agent_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get(
        "/api/civitas/workspaces/{workspace_id}/capability-history",
        response_model=list[CapabilityHistoryEntry],
    )
    def list_workspace_capability_history(
        workspace_id: str,
        agent_id: str | None = None,
        mission_id: str | None = None,
    ) -> list[CapabilityHistoryEntry]:
        return missions.list_capability_history(
            workspace_id, agent_id=agent_id, mission_id=mission_id
        )

    @app.get(
        "/api/civitas/workspaces/{workspace_id}/standings",
        response_model=list[AgentStandingSummary],
    )
    def list_workspace_standings(workspace_id: str) -> list[AgentStandingSummary]:
        return missions.list_workspace_standings(workspace_id)

    @app.post("/api/civitas/missions/{mission_id}/assignments/{assignment_id}/submit")
    def submit_mission_assignment_work(
        mission_id: str, assignment_id: str, req: SubmitAssignmentWorkRequest
    ) -> dict[str, Any]:
        try:
            return missions.accept_assignment_submission(mission_id, assignment_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/assignments/{assignment_id}/review")
    def review_mission_assignment(
        mission_id: str, assignment_id: str, req: ReviewAssignmentRequest
    ) -> dict[str, Any]:
        try:
            return missions.review_assignment(mission_id, assignment_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/{mission_id}/assignments/{assignment_id}/inject-fault")
    def inject_mission_controlled_fault(
        mission_id: str, assignment_id: str, req: MissionInjectFaultRequest
    ) -> dict[str, Any]:
        try:
            return missions.inject_controlled_fault(mission_id, assignment_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasAuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/civitas/missions/attack-proof/run", response_model=AttackProofSuiteReport)
    def run_mission_attack_proof(
        req: AttackProofSuiteRequest | None = None,
    ) -> AttackProofSuiteReport:
        body = req or AttackProofSuiteRequest()
        try:
            return run_attack_proof_suite(civitas, missions, body)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/ai/status", response_model=AIRuntimeStatus)
    def ai_status() -> AIRuntimeStatus:
        return get_ai_runtime_status()

    @app.get("/api/scenarios")
    def list_scenarios() -> list[dict[str, Any]]:
        return engine.list_scenarios()

    @app.post("/api/runs", response_model=RunState, status_code=201)
    def create_run(req: CreateRunRequest | None = None) -> RunState:
        body = req or CreateRunRequest()
        try:
            state = engine.create_run(
                scenario_id=body.scenario_id,
                arrival_cutoff=body.arrival_cutoff,
                inquiry_budget=body.inquiry_budget,
                presupplied_authorization=body.presupplied_authorization,
                presupplied_physical_status=body.presupplied_physical_status,
                combined_riverside_provider=body.combined_riverside_provider,
                concealed_common_error=body.concealed_common_error,
                presupplied_observations=body.presupplied_observations,
                presupplied_reports=body.presupplied_reports,
                rename_map=body.rename_map,
                permission_overrides=body.permission_overrides,
                standing_overrides=body.standing_overrides,
                timeout_providers=body.timeout_providers,
                inject_fault_at_step=body.inject_fault_at_step,
                continue_from_run_id=body.continue_from_run_id,
                human_authorized=body.human_authorized,
                shuffle_seed=body.shuffle_seed,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        store.save_run(state)
        return state

    @app.get("/api/runs/{run_id}", response_model=RunState)
    def get_run(run_id: str) -> RunState:
        try:
            return engine.get_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/step", response_model=RunState)
    def step_run(run_id: str) -> RunState:
        try:
            state = engine.step_run(run_id)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/execute", response_model=RunState)
    def execute_run(run_id: str) -> RunState:
        try:
            state = engine.execute_run(run_id)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/pause", response_model=RunState)
    def pause_run(run_id: str) -> RunState:
        try:
            state = engine.pause_run(run_id)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/resume", response_model=RunState)
    def resume_run(run_id: str) -> RunState:
        try:
            state = engine.resume_run(run_id)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/stop", response_model=RunState)
    def stop_run(run_id: str) -> RunState:
        try:
            state = engine.stop_run(run_id)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/late-reply", response_model=RunState)
    def deliver_late_reply(
        run_id: str, req: LateReplyRequest | None = None
    ) -> RunState:
        body = req or LateReplyRequest()
        try:
            state = engine.deliver_late_reply(
                run_id,
                obligation_id=body.obligation_id,
                provider_id=body.provider_id,
                observation=body.observation,
            )
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/timeout", response_model=RunState)
    def timeout_pending(
        run_id: str, req: TimeoutRequest | None = None
    ) -> RunState:
        body = req or TimeoutRequest()
        try:
            state = engine.timeout_pending_obligation(run_id, reason=body.reason)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/fault", response_model=RunState)
    def inject_fault(
        run_id: str, req: InjectFaultRequest | None = None
    ) -> RunState:
        body = req or InjectFaultRequest()
        try:
            state = engine.inject_fault(run_id, reason=body.reason)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}/events", response_model=list[RunEvent])
    def get_events(run_id: str) -> list[RunEvent]:
        try:
            return engine.get_events(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}/ledger", response_model=list[LedgerEntry])
    def get_ledger(run_id: str) -> list[LedgerEntry]:
        try:
            return engine.get_ledger(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}/envelopes", response_model=list[SignedEnvelope])
    def get_envelopes(run_id: str) -> list[SignedEnvelope]:
        try:
            return engine.get_envelopes(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}/replay")
    def replay_run(run_id: str) -> dict[str, Any]:
        try:
            return engine.replay_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch("/api/runs/{run_id}/agents/{agent_id}/permissions", response_model=RunState)
    def update_permissions(
        run_id: str, agent_id: str, req: UpdatePermissionsRequest
    ) -> RunState:
        try:
            state = engine.update_agent_permissions(run_id, agent_id, req.permissions)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/corrections", response_model=RunState)
    def apply_correction(run_id: str, req: ApplyCorrectionRequest) -> RunState:
        try:
            state = engine.apply_correction(run_id, req.observation, reason=req.reason)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/provenance/mirrors", response_model=RunState)
    def inject_mirrors(run_id: str, req: InjectMirrorsRequest | None = None) -> RunState:
        body = req or InjectMirrorsRequest()
        try:
            state = engine.inject_stale_mirrors(
                run_id, count=body.count, origin_id=body.origin_id
            )
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/provenance/distinct-observation", response_model=RunState)
    def add_distinct_observation(
        run_id: str, req: AddDistinctObservationRequest | None = None
    ) -> RunState:
        body = req or AddDistinctObservationRequest()
        try:
            state = engine.add_distinct_observation(
                run_id, observation=body.observation, report=body.report
            )
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/provenance/broken-ancestry", response_model=RunState)
    def inject_broken_ancestry(
        run_id: str, req: InjectBrokenAncestryRequest | None = None
    ) -> RunState:
        body = req or InjectBrokenAncestryRequest()
        try:
            state = engine.inject_broken_ancestry(run_id, mode=body.mode)
            store.save_run(state)
            return state
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}/evaluation", response_model=EvaluationReport)
    def evaluate_run(run_id: str) -> EvaluationReport:
        try:
            return engine.evaluate_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Attack Lab endpoints (AE10–AE12, controls, honest uncertainty)
    # ------------------------------------------------------------------
    @app.get("/api/attacks", response_model=list[AttackCaseSnapshot])
    def list_attack_cases() -> list[AttackCaseSnapshot]:
        return attack_lab.list_cases()

    @app.post("/api/attacks/run-all", response_model=AttackSuiteReport)
    def run_all_attacks() -> AttackSuiteReport:
        return attack_lab.run_all()

    @app.post("/api/attacks/reset", response_model=list[AttackCaseSnapshot])
    def reset_all_attacks() -> list[AttackCaseSnapshot]:
        return attack_lab.reset_all()

    @app.post("/api/attacks/{case_id}/run", response_model=AttackExecutionResult)
    def run_attack_case(case_id: str) -> AttackExecutionResult:
        try:
            return attack_lab.run_case(case_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/attacks/{case_id}/reset", response_model=AttackCaseSnapshot)
    def reset_attack_case(case_id: str) -> AttackCaseSnapshot:
        try:
            return attack_lab.reset_case(case_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    @app.get("/api/comparison", response_model=ComparisonReport)
    def get_comparison() -> ComparisonReport:
        return comparison_engine.get_or_run()

    @app.post("/api/comparison/run", response_model=ComparisonReport)
    def run_comparison() -> ComparisonReport:
        return comparison_engine.run_comparison()

    # ------------------------------------------------------------------
    # Production serving: landing page (website/) at / and app (frontend/dist) at /app/
    # ------------------------------------------------------------------
    repo_root = Path(__file__).resolve().parents[2]
    website_dir = repo_root / "website"
    website_index = website_dir / "index.html"
    frontend_dist = repo_root / "frontend" / "dist"
    app_index = frontend_dist / "index.html"

    if app_index.is_file():
        app_assets = frontend_dist / "assets"
        if app_assets.is_dir():
            app.mount("/app/assets", StaticFiles(directory=str(app_assets)), name="frontend-app-assets")

        @app.get("/app", include_in_schema=False)
        @app.get("/app/{full_path:path}", include_in_schema=False)
        def serve_app_spa(full_path: str = "") -> FileResponse:
            candidate = (frontend_dist / full_path).resolve()
            try:
                candidate.relative_to(frontend_dist.resolve())
            except ValueError as exc:
                raise HTTPException(status_code=404, detail="Not found") from exc
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(app_index)

    if website_index.is_file():
        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_landing(full_path: str = "") -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="API route not found")
            candidate = (website_dir / full_path).resolve()
            try:
                candidate.relative_to(website_dir.resolve())
            except ValueError as exc:
                raise HTTPException(status_code=404, detail="Not found") from exc
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(website_index)
    elif app_index.is_file():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa_fallback(full_path: str = "") -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="API route not found")
            candidate = (frontend_dist / full_path).resolve()
            try:
                candidate.relative_to(frontend_dist.resolve())
            except ValueError as exc:
                raise HTTPException(status_code=404, detail="Not found") from exc
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(app_index)

    return app


app = create_app()
