from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ToolDomain = Literal["csv", "docs", "routing"]


# ---------------------------------------------------------------------------
# Shared Versioning, Comparison & Artifact Models
# ---------------------------------------------------------------------------


class ArtifactDescriptor(BaseModel):
    name: str
    content_type: str
    size_bytes: int
    sha256: str
    download_url: str


class WorkbenchReport(BaseModel):
    report_id: str
    series_id: str
    version: int
    tool_domain: ToolDomain
    input_label: str
    engine_version: str = "1.0.0"
    created_at: str
    parent_report_id: str | None = None
    input_hash: str
    output_hash: str
    summary: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[ArtifactDescriptor] = Field(default_factory=list)
    reproducibility_note: str = (
        "Deterministic local execution. Re-running with identical inputs produces the same output_hash."
    )


class WorkbenchReportSummary(BaseModel):
    report_id: str
    series_id: str
    version: int
    tool_domain: ToolDomain
    input_label: str
    created_at: str
    input_hash: str
    output_hash: str
    summary: str
    parent_report_id: str | None = None
    artifact_count: int = 0


class ReportDiffItem(BaseModel):
    path: str
    left_value: Any
    right_value: Any
    delta: float | None = None
    kind: Literal["added", "removed", "changed"]


class ReportComparison(BaseModel):
    left_report_id: str
    right_report_id: str
    tool_domain: ToolDomain
    inputs_identical: bool
    outputs_identical: bool
    left_input_hash: str
    right_input_hash: str
    left_output_hash: str
    right_output_hash: str
    differences: list[ReportDiffItem] = Field(default_factory=list)
    summary: str


class ExpectationCheck(BaseModel):
    path: str
    expected: Any
    actual: Any
    passed: bool
    tolerance: float | None = None
    delta: float | None = None
    note: str = ""


class ExpectationVerifyRequest(BaseModel):
    report_id: str
    expectations: dict[str, Any] = Field(default_factory=dict)
    tolerance: float = Field(default=1e-4, ge=0.0)


class ExpectationVerifyResult(BaseModel):
    report_id: str
    tool_domain: ToolDomain
    all_passed: bool
    passed_count: int
    failed_count: int
    checks: list[ExpectationCheck] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Domain 1: CSV Analysis
# ---------------------------------------------------------------------------


class CsvAnalysisRequest(BaseModel):
    csv_text: str
    input_label: str = "Fictional CSV Input"
    series_id: str | None = None
    group_by: str | None = None
    metric_column: str | None = None
    time_column: str | None = None
    x_column: str | None = None
    y_column: str | None = None
    anomaly_z_threshold: float = Field(default=2.0, gt=0.5, le=10.0)
    drop_duplicates: bool = True
    drop_missing_metric: bool = True
    persist_report: bool = True


class ColumnSchema(BaseModel):
    name: str
    inferred_type: Literal["numeric", "date", "boolean", "categorical", "empty"]
    non_null_count: int
    missing_count: int
    missing_ratio: float
    unique_count: int
    sample_values: list[str] = Field(default_factory=list)


class ExcludedRow(BaseModel):
    row_number: int
    reasons: list[str]
    row: dict[str, Any]


class GroupStat(BaseModel):
    group: str
    count: int
    missing_count: int
    sum: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    min: float | None = None
    max: float | None = None


class TrendPoint(BaseModel):
    label: str
    value: float
    count: int
    delta_from_prev: float | None = None


class TrendSummary(BaseModel):
    metric_column: str | None
    time_column: str | None
    observation_count: int
    slope: float | None = None
    intercept: float | None = None
    r_squared: float | None = None
    direction: Literal["increasing", "decreasing", "flat", "insufficient_observations"]
    points: list[TrendPoint] = Field(default_factory=list)
    note: str = ""


class CorrelationPair(BaseModel):
    x_column: str
    y_column: str
    n: int
    pearson_r: float | None = None
    strength: Literal[
        "strong_positive",
        "moderate_positive",
        "weak",
        "moderate_negative",
        "strong_negative",
        "insufficient_observations",
    ]
    note: str = ""


class AnomalyRecord(BaseModel):
    row_number: int
    column: str
    value: float
    z_score: float | None = None
    method: Literal["z_score", "iqr", "z_score_and_iqr"]
    group: str | None = None
    time_label: str | None = None
    reason: str
    row: dict[str, Any] = Field(default_factory=dict)


class ChartSeries(BaseModel):
    chart_id: str
    chart_type: Literal["bar", "line", "scatter", "histogram"]
    title: str
    x_label: str
    y_label: str
    points: list[dict[str, Any]] = Field(default_factory=list)


class CsvAnalysisResult(BaseModel):
    status: Literal["ok", "partial", "error"]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    raw_row_count: int
    cleaned_row_count: int
    excluded_row_count: int
    duplicate_row_count: int
    total_missing_cells: int
    schema_columns: list[ColumnSchema] = Field(default_factory=list)
    missing_by_column: dict[str, int] = Field(default_factory=dict)
    excluded_rows: list[ExcludedRow] = Field(default_factory=list)
    cleaned_rows: list[dict[str, Any]] = Field(default_factory=list)
    cleaned_csv: str = ""
    numeric_summary: dict[str, dict[str, float | int | None]] = Field(default_factory=dict)
    grouped_stats: list[GroupStat] = Field(default_factory=list)
    active_group_by: str | None = None
    active_metric_column: str | None = None
    trend: TrendSummary | None = None
    correlations: list[CorrelationPair] = Field(default_factory=list)
    correlation_matrix: dict[str, dict[str, float | None]] = Field(default_factory=dict)
    anomalies: list[AnomalyRecord] = Field(default_factory=list)
    charts: list[ChartSeries] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Domain 2: PDF & Text Document Search, Claim Extraction & Grounding
# ---------------------------------------------------------------------------


class DocumentInput(BaseModel):
    doc_id: str
    title: str
    kind: Literal["text", "pdf_base64"] = "text"
    text: str | None = None
    content_base64: str | None = None
    source_label: str = "fictional"


class DocsAnalysisRequest(BaseModel):
    documents: list[DocumentInput] = Field(default_factory=list)
    query: str = ""
    claims_to_check: list[str] = Field(default_factory=list)
    input_label: str = "Fictional Document Corpus"
    series_id: str | None = None
    top_k: int = Field(default=8, ge=1, le=50)
    persist_report: bool = True


class PassageRecord(BaseModel):
    passage_id: str
    doc_id: str
    doc_title: str
    doc_kind: Literal["text", "pdf"]
    page: int | None = None
    passage_index: int
    char_start: int
    char_end: int
    text: str


class SearchHit(BaseModel):
    passage_id: str
    doc_id: str
    doc_title: str
    doc_kind: Literal["text", "pdf"]
    page: int | None = None
    passage_index: int
    reference: str
    score: float
    matched_terms: list[str] = Field(default_factory=list)
    excerpt: str


class EvidenceRef(BaseModel):
    passage_id: str
    doc_id: str
    doc_title: str
    page: int | None = None
    passage_index: int
    reference: str
    excerpt: str
    relation: Literal["supports", "contradicts", "uncertain"]
    score: float
    reason: str


class ExtractedClaim(BaseModel):
    claim_id: str
    text: str
    origin: Literal["extracted", "user_supplied"]
    source_doc_id: str | None = None
    source_reference: str | None = None
    status: Literal["supported", "contradicted", "uncertain", "unsupported"]
    confidence_note: str
    numbers: list[str] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)


class ContradictionPair(BaseModel):
    contradiction_id: str
    topic_terms: list[str]
    reason: str
    passage_a: EvidenceRef
    passage_b: EvidenceRef


class DocsAnalysisResult(BaseModel):
    status: Literal["ok", "partial", "error"]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    document_count: int
    pdf_document_count: int
    passage_count: int
    query: str
    search_hits: list[SearchHit] = Field(default_factory=list)
    claims: list[ExtractedClaim] = Field(default_factory=list)
    contradictions: list[ContradictionPair] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    passages: list[PassageRecord] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Domain 3: Fictional Road Graph & Multi-Constraint Routing
# ---------------------------------------------------------------------------


VehicleType = Literal["bus", "van", "car", "ambulance", "bike"]


class RoadNode(BaseModel):
    id: str
    label: str
    x: float
    y: float


class RoadEdge(BaseModel):
    id: str
    from_node: str
    to_node: str
    label: str
    minutes: float = Field(gt=0.0)
    distance_km: float = Field(default=1.0, gt=0.0)
    direction: Literal["bidirectional", "one_way"] = "bidirectional"
    allowed_vehicles: list[str] = Field(
        default_factory=lambda: ["bus", "van", "car", "ambulance", "bike"]
    )
    closed: bool = False
    closure_reason: str | None = None
    open_after_minute: int | None = None
    close_after_minute: int | None = None


class RoadGraph(BaseModel):
    graph_id: str = "fictional_school_corridor_v1"
    name: str = "Fictional School Corridor"
    nodes: list[RoadNode] = Field(default_factory=list)
    edges: list[RoadEdge] = Field(default_factory=list)


class RoutingRequest(BaseModel):
    graph: RoadGraph | None = None
    start: str = "Depot"
    goal: str = "School"
    vehicle_type: str = "bus"
    departure_minute: int = Field(default=480, ge=0, le=1439)
    deadline_minute: int | None = Field(default=510, ge=0, le=1439)
    max_alternatives: int = Field(default=4, ge=1, le=8)
    input_label: str = "Fictional Road Graph Scenario"
    series_id: str | None = None
    persist_report: bool = True


class RouteSegmentStep(BaseModel):
    edge_id: str
    label: str
    from_node: str
    to_node: str
    minutes: float
    distance_km: float
    enter_minute: float
    exit_minute: float


class RouteOption(BaseModel):
    rank: int
    path: list[str]
    edge_ids: list[str]
    segments: list[RouteSegmentStep]
    total_minutes: float
    total_distance_km: float
    departure_minute: int
    eta_minute: float
    eta_clock: str
    meets_deadline: bool
    deadline_slack_minutes: float | None = None
    eligible: bool
    ineligibility_reasons: list[str] = Field(default_factory=list)


class IneligibleEdgeExplanation(BaseModel):
    edge_id: str
    label: str
    from_node: str
    to_node: str
    reason_code: Literal[
        "edge_closed",
        "vehicle_restricted",
        "wrong_direction",
        "outside_time_window",
    ]
    explanation: str


class GraphDeltaSummary(BaseModel):
    reference_graph_id: str
    reference_preserved: bool = True
    reference_best_minutes: float | None = None
    reference_best_path: list[str] = Field(default_factory=list)
    edited_best_minutes: float | None = None
    edited_best_path: list[str] = Field(default_factory=list)
    delta_minutes: float | None = None
    status: Literal["unchanged", "rerouted", "faster", "slower", "unreachable", "reference_unreachable"]
    changed_edges: list[dict[str, Any]] = Field(default_factory=list)


class RoutingResult(BaseModel):
    status: Literal["ok", "no_eligible_route", "error"]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    start: str
    goal: str
    vehicle_type: str
    departure_minute: int
    departure_clock: str
    deadline_minute: int | None
    deadline_clock: str | None
    best_eligible_route: RouteOption | None = None
    alternative_routes: list[RouteOption] = Field(default_factory=list)
    ineligible_routes: list[RouteOption] = Field(default_factory=list)
    ineligible_edges: list[IneligibleEdgeExplanation] = Field(default_factory=list)
    reference_comparison: GraphDeltaSummary
    graph_snapshot: RoadGraph
