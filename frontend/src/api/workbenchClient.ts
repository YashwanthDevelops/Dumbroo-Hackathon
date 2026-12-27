import type {
  CsvAnalysisResult,
  DocsAnalysisResult,
  DocumentInput,
  ExpectationVerifyResult,
  ReportComparison,
  RoadGraph,
  RoutingResult,
  WorkbenchDomain,
  WorkbenchFixtures,
  WorkbenchReport,
  WorkbenchReportSummary,
} from "../types/workbench";

const BASE = "/api/civitas/workbench";

async function wbFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = await res.text();
    try {
      const parsed = JSON.parse(detail) as { detail?: string };
      if (parsed.detail) detail = parsed.detail;
    } catch {
      // keep raw
    }
    throw new Error(detail || `API ${res.status}`);
  }
  return (await res.json()) as T;
}

export const workbenchApi = {
  getFixtures: () => wbFetch<WorkbenchFixtures>("/fixtures"),
  analyzeCsv: (body: {
    csv_text: string;
    input_label?: string;
    series_id?: string | null;
    group_by?: string | null;
    metric_column?: string | null;
    time_column?: string | null;
    x_column?: string | null;
    y_column?: string | null;
    anomaly_z_threshold?: number;
    drop_duplicates?: boolean;
    drop_missing_metric?: boolean;
  }) =>
    wbFetch<{ result: CsvAnalysisResult; report: WorkbenchReport | null }>(
      "/csv/analyze",
      { method: "POST", body: JSON.stringify(body) },
    ),
  analyzeDocs: (body: {
    documents: DocumentInput[];
    query: string;
    claims_to_check?: string[];
    input_label?: string;
    series_id?: string | null;
    top_k?: number;
  }) =>
    wbFetch<{ result: DocsAnalysisResult; report: WorkbenchReport | null }>(
      "/docs/analyze",
      { method: "POST", body: JSON.stringify(body) },
    ),
  computeRouting: (body: {
    graph: RoadGraph;
    start: string;
    goal: string;
    vehicle_type: string;
    departure_minute: number;
    deadline_minute: number | null;
    max_alternatives?: number;
    input_label?: string;
    series_id?: string | null;
  }) =>
    wbFetch<{ result: RoutingResult; report: WorkbenchReport | null }>(
      "/routing/compute",
      { method: "POST", body: JSON.stringify(body) },
    ),
  listReports: (domain?: WorkbenchDomain) =>
    wbFetch<WorkbenchReportSummary[]>(
      domain ? `/reports?domain=${domain}` : "/reports",
    ),
  compareReports: (leftId: string, rightId: string) =>
    wbFetch<ReportComparison>(
      `/reports/compare?left_id=${encodeURIComponent(leftId)}&right_id=${encodeURIComponent(rightId)}`,
    ),
  verifyExpectation: (body: {
    report_id: string;
    expectations: Record<string, unknown>;
    tolerance?: number;
  }) =>
    wbFetch<ExpectationVerifyResult>("/verify-expectation", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
