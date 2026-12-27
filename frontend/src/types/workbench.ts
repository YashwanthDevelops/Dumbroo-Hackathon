export type WorkbenchDomain = "csv" | "docs" | "routing";

export interface ArtifactDescriptor {
  name: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  download_url: string;
}

export interface WorkbenchReport {
  report_id: string;
  series_id: string;
  version: number;
  tool_domain: WorkbenchDomain;
  input_label: string;
  engine_version: string;
  created_at: string;
  parent_report_id: string | null;
  input_hash: string;
  output_hash: string;
  summary: string;
  inputs: Record<string, unknown>;
  output: Record<string, unknown>;
  artifacts: ArtifactDescriptor[];
  reproducibility_note: string;
}

export interface WorkbenchReportSummary {
  report_id: string;
  series_id: string;
  version: number;
  tool_domain: WorkbenchDomain;
  input_label: string;
  created_at: string;
  input_hash: string;
  output_hash: string;
  summary: string;
  parent_report_id: string | null;
  artifact_count: number;
}

export interface ReportDiffItem {
  path: string;
  left_value: unknown;
  right_value: unknown;
  delta: number | null;
  kind: "added" | "removed" | "changed";
}

export interface ReportComparison {
  left_report_id: string;
  right_report_id: string;
  tool_domain: WorkbenchDomain;
  inputs_identical: boolean;
  outputs_identical: boolean;
  left_input_hash: string;
  right_input_hash: string;
  left_output_hash: string;
  right_output_hash: string;
  differences: ReportDiffItem[];
  summary: string;
}

export interface ExpectationCheck {
  path: string;
  expected: unknown;
  actual: unknown;
  passed: boolean;
  tolerance: number | null;
  delta: number | null;
  note: string;
}

export interface ExpectationVerifyResult {
  report_id: string;
  tool_domain: WorkbenchDomain;
  all_passed: boolean;
  passed_count: number;
  failed_count: number;
  checks: ExpectationCheck[];
}

// Domain 1: CSV
export interface ColumnSchema {
  name: string;
  inferred_type: "numeric" | "date" | "boolean" | "categorical" | "empty";
  non_null_count: number;
  missing_count: number;
  missing_ratio: number;
  unique_count: number;
  sample_values: string[];
}

export interface ExcludedRow {
  row_number: number;
  reasons: string[];
  row: Record<string, unknown>;
}

export interface GroupStat {
  group: string;
  count: number;
  missing_count: number;
  sum: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
  min: number | null;
  max: number | null;
}

export interface TrendPoint {
  label: string;
  value: number;
  count: number;
  delta_from_prev: number | null;
}

export interface TrendSummary {
  metric_column: string | null;
  time_column: string | null;
  observation_count: number;
  slope: number | null;
  intercept: number | null;
  r_squared: number | null;
  direction: "increasing" | "decreasing" | "flat" | "insufficient_observations";
  points: TrendPoint[];
  note: string;
}

export interface CorrelationPair {
  x_column: string;
  y_column: string;
  n: number;
  pearson_r: number | null;
  strength: string;
  note: string;
}

export interface AnomalyRecord {
  row_number: number;
  column: string;
  value: number;
  z_score: number | null;
  method: string;
  group: string | null;
  time_label: string | null;
  reason: string;
}

export interface ChartSeries {
  chart_id: string;
  chart_type: "bar" | "line" | "scatter" | "histogram";
  title: string;
  x_label: string;
  y_label: string;
  points: Array<Record<string, unknown>>;
}

export interface CsvAnalysisResult {
  status: "ok" | "partial" | "error";
  errors: string[];
  warnings: string[];
  raw_row_count: number;
  cleaned_row_count: number;
  excluded_row_count: number;
  duplicate_row_count: number;
  total_missing_cells: number;
  schema_columns: ColumnSchema[];
  missing_by_column: Record<string, number>;
  excluded_rows: ExcludedRow[];
  cleaned_rows: Array<Record<string, unknown>>;
  cleaned_csv: string;
  numeric_summary: Record<string, Record<string, number | null>>;
  grouped_stats: GroupStat[];
  active_group_by: string | null;
  active_metric_column: string | null;
  trend: TrendSummary | null;
  correlations: CorrelationPair[];
  correlation_matrix: Record<string, Record<string, number | null>>;
  anomalies: AnomalyRecord[];
  charts: ChartSeries[];
}

// Domain 2: Docs
export interface DocumentInput {
  doc_id: string;
  title: string;
  kind: "text" | "pdf_base64";
  text?: string | null;
  content_base64?: string | null;
  source_label?: string;
}

export interface SearchHit {
  passage_id: string;
  doc_id: string;
  doc_title: string;
  doc_kind: "text" | "pdf";
  page: number | null;
  passage_index: number;
  reference: string;
  score: number;
  matched_terms: string[];
  excerpt: string;
}

export interface EvidenceRef {
  passage_id: string;
  doc_id: string;
  doc_title: string;
  page: number | null;
  passage_index: number;
  reference: string;
  excerpt: string;
  relation: "supports" | "contradicts" | "uncertain";
  score: number;
  reason: string;
}

export interface ExtractedClaim {
  claim_id: string;
  text: string;
  origin: "extracted" | "user_supplied";
  source_doc_id: string | null;
  source_reference: string | null;
  status: "supported" | "contradicted" | "uncertain" | "unsupported";
  confidence_note: string;
  numbers: string[];
  evidence: EvidenceRef[];
}

export interface ContradictionPair {
  contradiction_id: string;
  topic_terms: string[];
  reason: string;
  passage_a: EvidenceRef;
  passage_b: EvidenceRef;
}

export interface DocsAnalysisResult {
  status: "ok" | "partial" | "error";
  errors: string[];
  warnings: string[];
  document_count: number;
  pdf_document_count: number;
  passage_count: number;
  query: string;
  search_hits: SearchHit[];
  claims: ExtractedClaim[];
  contradictions: ContradictionPair[];
  counts: Record<string, number>;
}

// Domain 3: Routing
export interface RoadNode {
  id: string;
  label: string;
  x: number;
  y: number;
}

export interface RoadEdge {
  id: string;
  from_node: string;
  to_node: string;
  label: string;
  minutes: number;
  distance_km: number;
  direction: "bidirectional" | "one_way";
  allowed_vehicles: string[];
  closed: boolean;
  closure_reason?: string | null;
  open_after_minute?: number | null;
  close_after_minute?: number | null;
}

export interface RoadGraph {
  graph_id: string;
  name: string;
  nodes: RoadNode[];
  edges: RoadEdge[];
}

export interface RouteSegmentStep {
  edge_id: string;
  label: string;
  from_node: string;
  to_node: string;
  minutes: number;
  distance_km: number;
  enter_minute: number;
  exit_minute: number;
}

export interface RouteOption {
  rank: number;
  path: string[];
  edge_ids: string[];
  segments: RouteSegmentStep[];
  total_minutes: number;
  total_distance_km: number;
  departure_minute: number;
  eta_minute: number;
  eta_clock: string;
  meets_deadline: boolean;
  deadline_slack_minutes: number | null;
  eligible: boolean;
  ineligibility_reasons: string[];
}

export interface IneligibleEdgeExplanation {
  edge_id: string;
  label: string;
  from_node: string;
  to_node: string;
  reason_code: string;
  explanation: string;
}

export interface GraphDeltaSummary {
  reference_graph_id: string;
  reference_preserved: boolean;
  reference_best_minutes: number | null;
  reference_best_path: string[];
  edited_best_minutes: number | null;
  edited_best_path: string[];
  delta_minutes: number | null;
  status: string;
  changed_edges: Array<Record<string, unknown>>;
}

export interface RoutingResult {
  status: "ok" | "no_eligible_route" | "error";
  errors: string[];
  warnings: string[];
  start: string;
  goal: string;
  vehicle_type: string;
  departure_minute: number;
  departure_clock: string;
  deadline_minute: number | null;
  deadline_clock: string | null;
  best_eligible_route: RouteOption | null;
  alternative_routes: RouteOption[];
  ineligible_routes: RouteOption[];
  ineligible_edges: IneligibleEdgeExplanation[];
  reference_comparison: GraphDeltaSummary;
  graph_snapshot: RoadGraph;
}

export interface WorkbenchFixtures {
  csv: {
    input_label: string;
    csv_text: string;
    group_by: string;
    metric_column: string;
    time_column: string;
    x_column: string;
    y_column: string;
  };
  docs: {
    input_label: string;
    query: string;
    documents: DocumentInput[];
  };
  routing: {
    input_label: string;
    start: string;
    goal: string;
    vehicle_type: string;
    departure_minute: number;
    deadline_minute: number;
    graph: RoadGraph;
  };
}
