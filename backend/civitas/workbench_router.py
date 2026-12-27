from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from backend.civitas.workbench_csv import FICTIONAL_CSV_FIXTURE, analyze_csv
from backend.civitas.workbench_docs import analyze_documents, get_fictional_docs_fixture
from backend.civitas.workbench_models import (
    ArtifactDescriptor,
    CsvAnalysisRequest,
    CsvAnalysisResult,
    DocsAnalysisRequest,
    DocsAnalysisResult,
    ExpectationVerifyRequest,
    ExpectationVerifyResult,
    ReportComparison,
    RoutingRequest,
    RoutingResult,
    ToolDomain,
    WorkbenchReport,
    WorkbenchReportSummary,
)
from backend.civitas.workbench_routing import compute_routes, get_reference_graph
from backend.civitas.workbench_store import WorkbenchStore


class CsvRunResponse(BaseModel):
    result: CsvAnalysisResult
    report: WorkbenchReport | None = None


class DocsRunResponse(BaseModel):
    result: DocsAnalysisResult
    report: WorkbenchReport | None = None


class RoutingRunResponse(BaseModel):
    result: RoutingResult
    report: WorkbenchReport | None = None


def create_workbench_router(store: WorkbenchStore) -> APIRouter:
    router = APIRouter(prefix="/api/civitas/workbench", tags=["Civitas Workbench"])

    @router.get("/fixtures")
    def get_fixtures() -> dict[str, Any]:
        return {
            "csv": {
                "input_label": "Fictional Campus Transit CSV",
                "csv_text": FICTIONAL_CSV_FIXTURE,
                "group_by": "campus",
                "metric_column": "on_time_rate",
                "time_column": "date",
                "x_column": "on_time_rate",
                "y_column": "attendance_pct",
            },
            "docs": {
                "input_label": "Fictional Riverside Bridge Corpus (PDF + Text)",
                "query": "Riverside Bridge school buses closed cleared",
                "documents": get_fictional_docs_fixture(),
            },
            "routing": {
                "input_label": "Fictional School Corridor (Reference)",
                "start": "Depot",
                "goal": "School",
                "vehicle_type": "bus",
                "departure_minute": 480,
                "deadline_minute": 510,
                "graph": get_reference_graph().model_dump(),
            },
        }

    @router.post("/csv/analyze", response_model=CsvRunResponse)
    def run_csv_analysis(req: CsvAnalysisRequest) -> CsvRunResponse:
        result = analyze_csv(req)
        report: WorkbenchReport | None = None
        if req.persist_report:
            summary = (
                f"Analyzed {result.raw_row_count} rows -> {result.cleaned_row_count} cleaned, "
                f"{result.excluded_row_count} excluded, {result.total_missing_cells} missing cells, "
                f"{len(result.anomalies)} anomaly/anomalies."
            )
            inputs = req.model_dump(exclude={"persist_report"})
            report = store.save_report(
                tool_domain="csv",
                input_label=req.input_label,
                inputs=inputs,
                output=result.model_dump(),
                summary=summary,
                series_id=req.series_id,
            )
        return CsvRunResponse(result=result, report=report)

    @router.post("/docs/analyze", response_model=DocsRunResponse)
    def run_docs_analysis(req: DocsAnalysisRequest) -> DocsRunResponse:
        result = analyze_documents(req)
        report: WorkbenchReport | None = None
        if req.persist_report:
            summary = (
                f"Indexed {result.document_count} doc(s) ({result.pdf_document_count} PDF, "
                f"{result.passage_count} passages); {len(result.search_hits)} hit(s), "
                f"{len(result.claims)} claim(s), {len(result.contradictions)} contradiction(s)."
            )
            # Store compact inputs without duplicating huge raw binary payloads? Keep hashable inputs faithful
            inputs = req.model_dump(exclude={"persist_report"})
            report = store.save_report(
                tool_domain="docs",
                input_label=req.input_label,
                inputs=inputs,
                output=result.model_dump(),
                summary=summary,
                series_id=req.series_id,
            )
        return DocsRunResponse(result=result, report=report)

    @router.post("/routing/compute", response_model=RoutingRunResponse)
    def run_routing(req: RoutingRequest) -> RoutingRunResponse:
        result = compute_routes(req)
        report: WorkbenchReport | None = None
        if req.persist_report:
            best = result.best_eligible_route
            if best:
                summary = (
                    f"{req.vehicle_type} {req.start}->{req.goal}: best eligible route "
                    f"{' -> '.join(best.path)} in {best.total_minutes:g} min (ETA {best.eta_clock}); "
                    f"vs reference: {result.reference_comparison.status}."
                )
            else:
                summary = (
                    f"{req.vehicle_type} {req.start}->{req.goal}: no eligible route; "
                    f"{len(result.ineligible_edges)} blocked edge(s)."
                )
            inputs = req.model_dump(exclude={"persist_report"})
            report = store.save_report(
                tool_domain="routing",
                input_label=req.input_label,
                inputs=inputs,
                output=result.model_dump(),
                summary=summary,
                series_id=req.series_id,
            )
        return RoutingRunResponse(result=result, report=report)

    @router.get("/reports", response_model=list[WorkbenchReportSummary])
    def list_reports(
        domain: ToolDomain | None = Query(default=None),
        series_id: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> list[WorkbenchReportSummary]:
        return store.list_reports(domain=domain, series_id=series_id, limit=limit)

    @router.get("/reports/compare", response_model=ReportComparison)
    def compare_reports(
        left_id: str = Query(...),
        right_id: str = Query(...),
    ) -> ReportComparison:
        try:
            return store.compare_reports(left_id, right_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/reports/{report_id}", response_model=WorkbenchReport)
    def get_report(report_id: str) -> WorkbenchReport:
        report = store.get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
        return report

    @router.get("/reports/{report_id}/artifacts", response_model=list[ArtifactDescriptor])
    def list_report_artifacts(report_id: str) -> list[ArtifactDescriptor]:
        report = store.get_report(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found.")
        return report.artifacts

    @router.get("/reports/{report_id}/artifacts/{artifact_name}")
    def download_report_artifact(report_id: str, artifact_name: str) -> Response:
        art = store.get_artifact(report_id, artifact_name)
        if art is None:
            raise HTTPException(
                status_code=404,
                detail=f"Artifact '{artifact_name}' not found for report '{report_id}'.",
            )
        content_type, data = art
        return Response(
            content=data,
            media_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{report_id}-{artifact_name}"',
            },
        )

    @router.post("/verify-expectation", response_model=ExpectationVerifyResult)
    def verify_expectation(req: ExpectationVerifyRequest) -> ExpectationVerifyResult:
        try:
            return store.verify_expectations(
                report_id=req.report_id,
                expectations=req.expectations,
                tolerance=req.tolerance,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return router
