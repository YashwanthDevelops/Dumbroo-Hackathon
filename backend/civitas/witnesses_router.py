from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.civitas.service import CivitasError, CivitasNotFoundError
from backend.civitas.witnesses_engine import CivitasWitnessesEngine
from backend.civitas.witnesses_models import (
    AddWitnessObservationRequest,
    CreateWitnessCaseRequest,
    GraphLayer,
    InjectCopiesRequest,
    InjectMissionAttackRequest,
    ReplanRequest,
    WitnessCaseDetail,
    WitnessCaseSummary,
    WitnessGraphResponse,
)


def create_witnesses_router(witnesses: CivitasWitnessesEngine) -> APIRouter:
    """Router for Civitas Three Witnesses, disputes, and autonomous recovery (#18)."""
    router = APIRouter(prefix="/api/civitas/witnesses", tags=["civitas-witnesses"])

    @router.get("/cases", response_model=list[WitnessCaseSummary])
    def list_witness_cases(
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> list[WitnessCaseSummary]:
        return witnesses.list_cases(workspace_id)

    @router.post("/cases", response_model=WitnessCaseDetail, status_code=201)
    def create_witness_case(req: CreateWitnessCaseRequest) -> WitnessCaseDetail:
        try:
            return witnesses.create_case(req)
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/cases/{case_id}", response_model=WitnessCaseDetail)
    def get_witness_case(
        case_id: str,
        q: str = Query(default=""),
        layers: str | None = Query(default=None),
        domain: str | None = Query(default=None),
        freshness: str | None = Query(default=None),
        flagged_only: bool = Query(default=False),
    ) -> WitnessCaseDetail:
        try:
            parsed_layers: list[GraphLayer] | None = (
                [l.strip() for l in layers.split(",") if l.strip()]  # type: ignore[misc]
                if layers
                else None
            )
            return witnesses.get_case_detail(
                case_id,
                query=q,
                layers=parsed_layers,
                domain=domain or None,
                freshness=freshness or None,
                flagged_only=flagged_only,
            )
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.get("/cases/{case_id}/graph", response_model=WitnessGraphResponse)
    def get_witness_graph(
        case_id: str,
        q: str = Query(default=""),
        layers: str | None = Query(default=None),
        domain: str | None = Query(default=None),
        freshness: str | None = Query(default=None),
        flagged_only: bool = Query(default=False),
    ) -> WitnessGraphResponse:
        try:
            parsed_layers: list[GraphLayer] | None = (
                [l.strip() for l in layers.split(",") if l.strip()]  # type: ignore[misc]
                if layers
                else None
            )
            return witnesses.build_graph(
                case_id,
                query=q,
                layers=parsed_layers,
                domain=domain or None,
                freshness=freshness or None,
                flagged_only=flagged_only,
            )
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/cases/{case_id}/copies", response_model=WitnessCaseDetail)
    def inject_copies(case_id: str, req: InjectCopiesRequest) -> WitnessCaseDetail:
        try:
            return witnesses.inject_copies(case_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/cases/{case_id}/observations", response_model=WitnessCaseDetail)
    def add_observation(case_id: str, req: AddWitnessObservationRequest) -> WitnessCaseDetail:
        try:
            return witnesses.add_observation(case_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/cases/{case_id}/inject-attack", response_model=WitnessCaseDetail)
    def inject_mission_attack(
        case_id: str, req: InjectMissionAttackRequest
    ) -> WitnessCaseDetail:
        try:
            return witnesses.inject_attack(case_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/cases/{case_id}/replan", response_model=WitnessCaseDetail)
    def replan_case(case_id: str, req: ReplanRequest) -> WitnessCaseDetail:
        try:
            return witnesses.replan(case_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
