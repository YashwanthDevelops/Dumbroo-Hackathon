from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.domain.engine import InvestigationEngine
from backend.domain.models import LedgerEntry, RunEvent, RunState, SignedEnvelope
from backend.storage.sqlite_store import SQLiteRunStore


class CreateRunRequest(BaseModel):
    scenario_id: str = "reference_morning"
    arrival_cutoff: str | None = None
    inquiry_budget: int | None = None
    rename_map: dict[str, str] | None = None
    permission_overrides: dict[str, list[str]] | None = None
    shuffle_seed: int | None = None


class UpdatePermissionsRequest(BaseModel):
    permissions: list[str] = Field(default_factory=list)


def create_app(db_path: str = ":memory:") -> FastAPI:
    app = FastAPI(
        title="Three Witnesses, One Source API",
        version="0.1.0",
        description="Autonomous multi-agent verification and provenance-aware discovery API.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    engine = InvestigationEngine()
    store = SQLiteRunStore(db_path=db_path)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/scenarios")
    def list_scenarios() -> list[dict[str, Any]]:
        return engine.list_scenarios()

    @app.post("/api/runs", response_model=RunState, status_code=201)
    def create_run(req: CreateRunRequest | None = None) -> RunState:
        body = req or CreateRunRequest()
        state = engine.create_run(
            scenario_id=body.scenario_id,
            arrival_cutoff=body.arrival_cutoff,
            inquiry_budget=body.inquiry_budget,
            rename_map=body.rename_map,
            permission_overrides=body.permission_overrides,
            shuffle_seed=body.shuffle_seed,
        )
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

    @app.post("/api/runs/{run_id}/stop", response_model=RunState)
    def stop_run(run_id: str) -> RunState:
        try:
            state = engine.stop_run(run_id)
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

    return app


app = create_app()
