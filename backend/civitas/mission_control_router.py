from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, StreamingResponse

from backend.civitas.mission_control_engine import MissionControlEngine
from backend.civitas.mission_control_models import (
    MissionArtifactVersion,
    MissionControlState,
    MissionFollowUpControlRequest,
    MissionInterventionRequest,
    MissionLateReplyRequest,
    MissionRecomputeResult,
    MissionReplayResponse,
    RestartCheckReport,
)
from backend.civitas.mission_models import BranchMissionRequest, MissionBranchResponse
from backend.civitas.service import (
    CivitasConflictError,
    CivitasError,
    CivitasNotFoundError,
)


def create_mission_control_router(engine: MissionControlEngine) -> APIRouter:
    router = APIRouter(prefix="/api/civitas/mission-control", tags=["mission-control"])

    @router.post(
        "/{mission_id}/branches",
        response_model=MissionBranchResponse,
        status_code=201,
    )
    def create_mission_branch(
        mission_id: str, req: BranchMissionRequest
    ) -> MissionBranchResponse:
        try:
            return engine.create_branch(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/{mission_id}", response_model=MissionControlState)
    def get_mission_control_state(mission_id: str) -> MissionControlState:
        try:
            return engine.get_state(mission_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/{mission_id}/stream")
    def stream_mission_control_events(
        mission_id: str,
        request: Request,
        since_seq: int = Query(default=0, ge=0),
    ) -> StreamingResponse:
        header_last_id = request.headers.get("last-event-id")
        effective_since = since_seq
        if header_last_id and header_last_id.isdigit():
            effective_since = max(effective_since, int(header_last_id))
        try:
            gen = engine.stream_events_sse(mission_id, since_seq=effective_since)
            # Touch first validation eagerly so 404 returns cleanly
            first_chunks = list(gen)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        def _replay_chunks():
            for chunk in first_chunks:
                yield chunk

        return StreamingResponse(
            _replay_chunks(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @router.get("/{mission_id}/replay", response_model=MissionReplayResponse)
    def replay_mission_control(
        mission_id: str,
        since_seq: int = Query(default=0, ge=0),
    ) -> MissionReplayResponse:
        try:
            return engine.get_replay(mission_id, since_seq=since_seq)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/{mission_id}/interventions", response_model=MissionControlState)
    def apply_mission_intervention(
        mission_id: str, req: MissionInterventionRequest
    ) -> MissionControlState:
        try:
            return engine.apply_intervention(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{mission_id}/follow-up", response_model=MissionControlState)
    def post_mission_control_follow_up(
        mission_id: str, req: MissionFollowUpControlRequest
    ) -> MissionControlState:
        try:
            return engine.handle_follow_up(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{mission_id}/late-reply", response_model=MissionControlState)
    def deliver_late_reply(
        mission_id: str, req: MissionLateReplyRequest
    ) -> MissionControlState:
        try:
            return engine.deliver_late_reply(mission_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/{mission_id}/restart-check", response_model=RestartCheckReport)
    def check_restart(mission_id: str) -> RestartCheckReport:
        try:
            return engine.check_restart_idempotency(mission_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/{mission_id}/artifacts", response_model=list[MissionArtifactVersion])
    def list_artifacts(mission_id: str) -> list[MissionArtifactVersion]:
        try:
            return engine.list_artifacts(mission_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/{mission_id}/artifacts/snapshot", response_model=MissionArtifactVersion, status_code=201)
    def snapshot_artifact(
        mission_id: str,
        title: str | None = Query(default=None),
    ) -> MissionArtifactVersion:
        try:
            return engine.create_artifact_snapshot(mission_id, title=title)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/{mission_id}/artifacts/{artifact_id}/download")
    def download_artifact(
        mission_id: str,
        artifact_id: str,
        fmt: str = Query(default="markdown", pattern="^(markdown|json|csv)$"),
    ) -> PlainTextResponse:
        try:
            content, filename, content_type = engine.download_artifact(mission_id, artifact_id, fmt=fmt)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return PlainTextResponse(
            content=content,
            media_type=content_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.post(
        "/{mission_id}/artifacts/{artifact_id}/findings/{finding_id}/recompute",
        response_model=MissionRecomputeResult,
    )
    def recompute_finding(
        mission_id: str, artifact_id: str, finding_id: str
    ) -> MissionRecomputeResult:
        try:
            return engine.recompute_finding(mission_id, artifact_id, finding_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return router
