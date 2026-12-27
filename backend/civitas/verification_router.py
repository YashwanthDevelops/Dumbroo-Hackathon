from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.civitas.service import CivitasConflictError, CivitasError, CivitasNotFoundError
from backend.civitas.verification_engine import (
    CivitasVerificationEngine,
    compute_reference_calculation,
)
from backend.civitas.verification_models import (
    AttackCaseId,
    CandidateRankingResponse,
    CreateVerificationAssignmentRequest,
    ReferenceCalculationResult,
    ReferenceCalculationSpec,
    SubmitIndependentReviewRequest,
    SubmitVerificationWorkRequest,
    VerificationAssignmentDetail,
    VerificationAssignmentRecord,
    VerificationAttackResult,
    VerificationSubmissionRecord,
    VerificationWorkspaceSnapshot,
)


def create_verification_router(verification: CivitasVerificationEngine) -> APIRouter:
    """Router for Civitas independent verification, Beta reputation, and Attack Lab (#14)."""
    router = APIRouter(prefix="/api/civitas/verification", tags=["civitas-verification"])

    @router.get("/snapshot", response_model=VerificationWorkspaceSnapshot)
    def get_verification_snapshot(
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> VerificationWorkspaceSnapshot:
        try:
            return verification.get_workspace_snapshot(workspace_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/reference/compute", response_model=ReferenceCalculationResult)
    def compute_reference(spec: ReferenceCalculationSpec) -> ReferenceCalculationResult:
        try:
            return compute_reference_calculation(spec)
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/assignments", response_model=VerificationAssignmentRecord, status_code=201)
    def create_verification_assignment(
        req: CreateVerificationAssignmentRequest,
    ) -> VerificationAssignmentRecord:
        try:
            return verification.create_assignment(req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/assignments/{assignment_id}", response_model=VerificationAssignmentDetail)
    def get_verification_assignment(assignment_id: str) -> VerificationAssignmentDetail:
        try:
            return verification.get_assignment_detail(assignment_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post(
        "/assignments/{assignment_id}/submit",
        response_model=VerificationSubmissionRecord,
    )
    def submit_verification_work(
        assignment_id: str, req: SubmitVerificationWorkRequest
    ) -> VerificationSubmissionRecord:
        try:
            return verification.submit_work(assignment_id, req)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/assignments/{assignment_id}/review")
    def submit_verification_review(
        assignment_id: str, req: SubmitIndependentReviewRequest
    ) -> dict[str, Any]:
        try:
            review, outcome = verification.submit_review(assignment_id, req)
            return {
                "review": review.model_dump(),
                "outcome": outcome.model_dump() if outcome else None,
            }
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/ranking", response_model=CandidateRankingResponse)
    def get_verification_ranking(
        workspace_id: str = Query(default="ws_fictional_education"),
        skill: str = Query(default="attendance-analysis"),
        required_tool: str | None = Query(default=None),
        exploration_weight: float = Query(default=0.25, ge=0.0, le=2.0),
    ) -> CandidateRankingResponse:
        try:
            return verification.rank_candidates(
                workspace_id,
                skill,
                required_tool=required_tool or None,
                exploration_weight=exploration_weight,
            )
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/attack-lab/{case_id}/run", response_model=VerificationAttackResult)
    def run_verification_attack_case(
        case_id: AttackCaseId,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> VerificationAttackResult:
        try:
            return verification.run_attack_case(workspace_id, case_id)
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CivitasError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/attack-lab/{case_id}/reset")
    def reset_verification_attack_case(
        case_id: AttackCaseId,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> dict[str, Any]:
        try:
            verification.reset_attack_case(workspace_id, case_id)
            return {"status": "reset", "workspace_id": workspace_id, "case_id": case_id}
        except CivitasNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return router
