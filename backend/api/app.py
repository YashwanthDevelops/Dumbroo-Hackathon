from __future__ import annotations

import os
from pathlib import Path
from typing import Any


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
from backend.civitas.tools import list_playground_tools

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

    civitas_store = CivitasStore(db_path=resolved_db)
    civitas = CivitasService(store=civitas_store)
    runtime = CivitasRuntimeService(store=civitas_store)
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

    @app.get("/api/diagnostics", response_model=DiagnosticsReport)
    @app.get("/api/civitas/diagnostics", response_model=DiagnosticsReport)
    def diagnostics(probe_ollama: bool = Query(default=True)) -> DiagnosticsReport:
        return civitas.run_diagnostics(probe_ollama=probe_ollama)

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
