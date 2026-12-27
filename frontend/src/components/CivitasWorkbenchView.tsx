import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Download,
  FileSearch,
  GitCompare,
  Play,
  RotateCcw,
  Route,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { workbenchApi } from "../api/workbenchClient";
import type {
  ChartSeries,
  CsvAnalysisResult,
  DocsAnalysisResult,
  DocumentInput,
  ExpectationVerifyResult,
  ReportComparison,
  RoadEdge,
  RoadGraph,
  RoutingResult,
  WorkbenchDomain,
  WorkbenchReport,
  WorkbenchReportSummary,
} from "../types/workbench";

type SubTab = WorkbenchDomain | "reports";

function formatClock(minutes: number): string {
  const m = ((Math.round(minutes) % 1440) + 1440) % 1440;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

function ChartCard({ chart }: { chart: ChartSeries }) {
  const w = 360;
  const h = 160;
  const padL = 36;
  const padR = 14;
  const padT = 16;
  const padB = 34;
  const innerW = w - padL - padR;
  const innerH = h - padT - padB;

  if (!chart.points.length) return null;

  if (chart.chart_type === "bar" || chart.chart_type === "histogram") {
    const ys = chart.points.map((p) => Number(p.y ?? 0));
    const maxY = Math.max(1e-6, ...ys);
    const barW = Math.max(12, innerW / chart.points.length - 8);
    return (
      <div className="rounded-lg border border-[#E4E4E7] bg-white p-3">
        <div className="mb-1.5 text-[11px] font-semibold text-[#18181B]">
          {chart.title}
        </div>
        <svg viewBox={`0 0 ${w} ${h}`} className="w-full">
          <line x1={padL} y1={padT + innerH} x2={w - padR} y2={padT + innerH} stroke="#D4D4D8" />
          <line x1={padL} y1={padT} x2={padL} y2={padT + innerH} stroke="#D4D4D8" />
          {chart.points.map((p, i) => {
            const val = Number(p.y ?? 0);
            const bh = Math.max(2, (val / maxY) * innerH);
            const x = padL + (i + 0.5) * (innerW / chart.points.length) - barW / 2;
            const y = padT + innerH - bh;
            return (
              <g key={i}>
                <rect
                  x={x}
                  y={y}
                  width={barW}
                  height={bh}
                  rx={3}
                  fill={chart.chart_type === "histogram" ? "#2563EB" : "#EA4B35"}
                  opacity={0.88}
                />
                <text x={x + barW / 2} y={y - 3} textAnchor="middle" fontSize="8" fill="#3F3F46">
                  {Number.isInteger(val) ? val : val.toFixed(1)}
                </text>
                <text
                  x={x + barW / 2}
                  y={padT + innerH + 12}
                  textAnchor="middle"
                  fontSize="7.5"
                  fill="#71717A"
                >
                  {String(p.x ?? "").slice(0, 12)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    );
  }

  if (chart.chart_type === "line") {
    const ys = chart.points.map((p) => Number(p.y ?? 0));
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const span = maxY - minY || 1;
    const coords = chart.points.map((p, i) => {
      const x =
        chart.points.length === 1
          ? padL + innerW / 2
          : padL + (i / (chart.points.length - 1)) * innerW;
      const y = padT + innerH - ((Number(p.y ?? 0) - minY) / span) * innerH;
      return { x, y, label: String(p.x ?? ""), val: Number(p.y ?? 0) };
    });
    const d = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
    return (
      <div className="rounded-lg border border-[#E4E4E7] bg-white p-3">
        <div className="mb-1.5 text-[11px] font-semibold text-[#18181B]">
          {chart.title}
        </div>
        <svg viewBox={`0 0 ${w} ${h}`} className="w-full">
          <line x1={padL} y1={padT + innerH} x2={w - padR} y2={padT + innerH} stroke="#D4D4D8" />
          <line x1={padL} y1={padT} x2={padL} y2={padT + innerH} stroke="#D4D4D8" />
          <text x={padL - 4} y={padT + 6} textAnchor="end" fontSize="8" fill="#71717A">
            {maxY.toFixed(1)}
          </text>
          <text x={padL - 4} y={padT + innerH} textAnchor="end" fontSize="8" fill="#71717A">
            {minY.toFixed(1)}
          </text>
          <path d={d} fill="none" stroke="#16A34A" strokeWidth="2.2" />
          {coords.map((c, i) => (
            <g key={i}>
              <circle cx={c.x} cy={c.y} r={3.5} fill="#16A34A" />
              <text x={c.x} y={c.y - 6} textAnchor="middle" fontSize="7.5" fill="#18181B">
                {c.val.toFixed(1)}
              </text>
              <text x={c.x} y={padT + innerH + 12} textAnchor="middle" fontSize="7.5" fill="#71717A">
                {c.label.slice(5)}
              </text>
            </g>
          ))}
        </svg>
      </div>
    );
  }

  // Scatter
  const xs = chart.points.map((p) => Number(p.x ?? 0));
  const ys = chart.points.map((p) => Number(p.y ?? 0));
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;
  return (
    <div className="rounded-lg border border-[#E4E4E7] bg-white p-3">
      <div className="mb-1.5 text-[11px] font-semibold text-[#18181B]">
        {chart.title}
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full">
        <line x1={padL} y1={padT + innerH} x2={w - padR} y2={padT + innerH} stroke="#D4D4D8" />
        <line x1={padL} y1={padT} x2={padL} y2={padT + innerH} stroke="#D4D4D8" />
        {chart.points.map((p, i) => {
          const cx = padL + ((Number(p.x ?? 0) - minX) / spanX) * innerW;
          const cy = padT + innerH - ((Number(p.y ?? 0) - minY) / spanY) * innerH;
          return <circle key={i} cx={cx} cy={cy} r={3.5} fill="#7C3AED" opacity={0.8} />;
        })}
        <text x={padL + innerW / 2} y={h - 6} textAnchor="middle" fontSize="8" fill="#52525B">
          {chart.x_label}
        </text>
        <text x={padL - 4} y={padT + 6} textAnchor="end" fontSize="8" fill="#71717A">
          {maxY.toFixed(1)}
        </text>
      </svg>
    </div>
  );
}

function ArtifactBar({ report }: { report: WorkbenchReport | null }) {
  if (!report) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] px-3 py-2 text-[11px]">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded bg-[#18181B] px-1.5 py-0.5 font-mono text-[10px] text-white">
          {report.report_id} · v{report.version}
        </span>
        <span className="font-mono text-[10px] text-[#71717A]">
          in:{report.input_hash.slice(0, 8)} out:{report.output_hash.slice(0, 8)}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {report.artifacts.map((art) => (
          <a
            key={art.name}
            href={art.download_url}
            download
            className="inline-flex items-center gap-1 rounded border border-[#D4D4D8] bg-white px-2 py-0.5 text-[10px] font-medium text-[#18181B] hover:bg-[#F4F4F5]"
          >
            <Download className="h-3 w-3" />
            {art.name}
          </a>
        ))}
      </div>
    </div>
  );
}

export function CivitasWorkbenchView() {
  const [subTab, setSubTab] = useState<SubTab>("csv");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // CSV state
  const [csvText, setCsvText] = useState("");
  const [csvLabel, setCsvLabel] = useState("Fictional Campus Transit CSV");
  const [csvGroupBy, setCsvGroupBy] = useState("campus");
  const [csvMetric, setCsvMetric] = useState("on_time_rate");
  const [csvTime, setCsvTime] = useState("date");
  const [csvX, setCsvX] = useState("on_time_rate");
  const [csvY, setCsvY] = useState("attendance_pct");
  const [csvResult, setCsvResult] = useState<CsvAnalysisResult | null>(null);
  const [csvReport, setCsvReport] = useState<WorkbenchReport | null>(null);

  // Docs state
  const [docsQuery, setDocsQuery] = useState("Riverside Bridge school buses closed cleared");
  const [docsClaimsText, setDocsClaimsText] = useState("");
  const [documents, setDocuments] = useState<DocumentInput[]>([]);
  const [docsResult, setDocsResult] = useState<DocsAnalysisResult | null>(null);
  const [docsReport, setDocsReport] = useState<WorkbenchReport | null>(null);

  // Routing state
  const [referenceGraph, setReferenceGraph] = useState<RoadGraph | null>(null);
  const [graph, setGraph] = useState<RoadGraph | null>(null);
  const [routeStart, setRouteStart] = useState("Depot");
  const [routeGoal, setRouteGoal] = useState("School");
  const [vehicleType, setVehicleType] = useState("bus");
  const [departureMin, setDepartureMin] = useState(480);
  const [deadlineMin, setDeadlineMin] = useState(510);
  const [routingResult, setRoutingResult] = useState<RoutingResult | null>(null);
  const [routingReport, setRoutingReport] = useState<WorkbenchReport | null>(null);

  // Reports / compare / expectation state
  const [reports, setReports] = useState<WorkbenchReportSummary[]>([]);
  const [leftId, setLeftId] = useState("");
  const [rightId, setRightId] = useState("");
  const [comparison, setComparison] = useState<ReportComparison | null>(null);
  const [expectReportId, setExpectReportId] = useState("");
  const [expectJson, setExpectJson] = useState('{"cleaned_row_count": 14, "excluded_row_count": 2}');
  const [verifyResult, setVerifyResult] = useState<ExpectationVerifyResult | null>(null);

  const refreshReports = useCallback(async () => {
    try {
      const list = await workbenchApi.listReports();
      setReports(list);
      if (list.length >= 1 && !expectReportId) {
        setExpectReportId(list[0].report_id);
      }
      if (list.length >= 2 && !leftId && !rightId) {
        setLeftId(list[1].report_id);
        setRightId(list[0].report_id);
      }
    } catch {
      // ignore initial empty errors
    }
  }, [expectReportId, leftId, rightId]);

  useEffect(() => {
    void (async () => {
      try {
        const fx = await workbenchApi.getFixtures();
        setCsvText(fx.csv.csv_text);
        setCsvLabel(fx.csv.input_label);
        setCsvGroupBy(fx.csv.group_by);
        setCsvMetric(fx.csv.metric_column);
        setCsvTime(fx.csv.time_column);
        setCsvX(fx.csv.x_column);
        setCsvY(fx.csv.y_column);
        setDocsQuery(fx.docs.query);
        setDocuments(fx.docs.documents);
        setReferenceGraph(structuredClone(fx.routing.graph));
        setGraph(structuredClone(fx.routing.graph));
        setRouteStart(fx.routing.start);
        setRouteGoal(fx.routing.goal);
        setVehicleType(fx.routing.vehicle_type);
        setDepartureMin(fx.routing.departure_minute);
        setDeadlineMin(fx.routing.deadline_minute);
        await refreshReports();
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    })();
  }, [refreshReports]);

  const handleRunCsv = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await workbenchApi.analyzeCsv({
        csv_text: csvText,
        input_label: csvLabel,
        series_id: "csv-workbench",
        group_by: csvGroupBy || null,
        metric_column: csvMetric || null,
        time_column: csvTime || null,
        x_column: csvX || null,
        y_column: csvY || null,
      });
      setCsvResult(res.result);
      setCsvReport(res.report);
      if (res.report) setExpectReportId(res.report.report_id);
      await refreshReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleCsvUpload = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setCsvText(String(reader.result ?? ""));
      setCsvLabel(file.name);
    };
    reader.readAsText(file);
  };

  const handleRunDocs = async () => {
    setBusy(true);
    setError(null);
    try {
      const claims = docsClaimsText
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await workbenchApi.analyzeDocs({
        documents,
        query: docsQuery,
        claims_to_check: claims,
        input_label: "Fictional Document Analysis",
        series_id: "docs-workbench",
      });
      setDocsResult(res.result);
      setDocsReport(res.report);
      if (res.report) setExpectReportId(res.report.report_id);
      await refreshReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDocUpload = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const isPdf = file.name.toLowerCase().endsWith(".pdf") || file.type === "application/pdf";
    const reader = new FileReader();
    reader.onload = () => {
      const id = `UPLOAD-${documents.length + 1}`;
      if (isPdf) {
        const resultStr = String(reader.result ?? "");
        const b64 = resultStr.includes(",") ? resultStr.split(",")[1] : resultStr;
        setDocuments((prev) => [
          ...prev,
          { doc_id: id, title: file.name, kind: "pdf_base64", content_base64: b64, source_label: "uploaded_pdf" },
        ]);
      } else {
        setDocuments((prev) => [
          ...prev,
          { doc_id: id, title: file.name, kind: "text", text: String(reader.result ?? ""), source_label: "uploaded_text" },
        ]);
      }
    };
    if (isPdf) reader.readAsDataURL(file);
    else reader.readAsText(file);
  };

  const handleRunRouting = async () => {
    if (!graph) return;
    setBusy(true);
    setError(null);
    try {
      const res = await workbenchApi.computeRouting({
        graph,
        start: routeStart,
        goal: routeGoal,
        vehicle_type: vehicleType,
        departure_minute: departureMin,
        deadline_minute: deadlineMin,
        input_label: `${vehicleType} ${routeStart}->${routeGoal}`,
        series_id: "routing-workbench",
      });
      setRoutingResult(res.result);
      setRoutingReport(res.report);
      if (res.report) setExpectReportId(res.report.report_id);
      await refreshReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const updateEdge = (edgeId: string, patch: Partial<RoadEdge>) => {
    setGraph((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        edges: prev.edges.map((e) => (e.id === edgeId ? { ...e, ...patch } : e)),
      };
    });
  };

  const handleCompare = async () => {
    if (!leftId || !rightId) return;
    setBusy(true);
    setError(null);
    try {
      const cmp = await workbenchApi.compareReports(leftId, rightId);
      setComparison(cmp);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyExpectation = async () => {
    if (!expectReportId) return;
    setBusy(true);
    setError(null);
    try {
      const parsed = JSON.parse(expectJson) as Record<string, unknown>;
      const vr = await workbenchApi.verifyExpectation({
        report_id: expectReportId,
        expectations: parsed,
      });
      setVerifyResult(vr);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const bestEdgeIds = new Set(routingResult?.best_eligible_route?.edge_ids ?? []);

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-[#FBFBFB]">
      {/* Sub-header */}
      <div className="flex items-center justify-between border-b border-[#E8E8EC] bg-white px-5 py-2.5">
        <div>
          <h1 className="text-sm font-semibold text-[#111827]">
            Computational Intelligence Workbench
          </h1>
          <p className="text-[11px] text-[#71717A]">
            Standalone real execution across CSV analytics, PDF/text grounding, and multi-constraint routing — no mission UI required.
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-lg border border-[#E4E4E7] bg-[#F4F4F5] p-0.5">
          {[
            { id: "csv" as const, label: "CSV Analytics", icon: BarChart3 },
            { id: "docs" as const, label: "PDF & Text Docs", icon: FileSearch },
            { id: "routing" as const, label: "Road Routing", icon: Route },
            { id: "reports" as const, label: `Reports & Verify (${reports.length})`, icon: GitCompare },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setSubTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                subTab === id
                  ? "bg-white text-[#111827] shadow-xs"
                  : "text-[#6B7280] hover:text-[#111827]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="border-b border-[#FECACA] bg-[#FEF2F2] px-5 py-1.5 text-xs text-[#B91C1C]">
          {error}
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto p-5">
        {/* ---------------- TAB 1: CSV ---------------- */}
        {subTab === "csv" && (
          <div className="mx-auto max-w-6xl space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="space-y-2 rounded-xl border border-[#E4E4E7] bg-white p-4 lg:col-span-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#18181B]">
                    Fictional CSV Input
                  </span>
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#D4D4D8] bg-[#FAFAFA] px-2 py-1 text-[11px] font-medium text-[#18181B] hover:bg-[#F4F4F5]">
                    <Upload className="h-3 w-3" />
                    Upload .csv
                    <input type="file" accept=".csv,text/csv" className="hidden" onChange={handleCsvUpload} />
                  </label>
                </div>
                <textarea
                  value={csvText}
                  onChange={(e) => setCsvText(e.target.value)}
                  rows={8}
                  className="w-full rounded-lg border border-[#D4D4D8] bg-[#FAFAFA] p-2 font-mono text-[11px] text-[#18181B] focus:border-[#18181B] focus:outline-none"
                />
              </div>

              <div className="space-y-2.5 rounded-xl border border-[#E4E4E7] bg-white p-4">
                <div className="text-xs font-semibold text-[#18181B]">Parameters</div>
                <label className="block text-[11px] text-[#52525B]">
                  Report label
                  <input
                    value={csvLabel}
                    onChange={(e) => setCsvLabel(e.target.value)}
                    className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                  />
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <label className="block text-[11px] text-[#52525B]">
                    Group by
                    <input
                      value={csvGroupBy}
                      onChange={(e) => setCsvGroupBy(e.target.value)}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block text-[11px] text-[#52525B]">
                    Metric column
                    <input
                      value={csvMetric}
                      onChange={(e) => setCsvMetric(e.target.value)}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block text-[11px] text-[#52525B]">
                    Time column
                    <input
                      value={csvTime}
                      onChange={(e) => setCsvTime(e.target.value)}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block text-[11px] text-[#52525B]">
                    X / Y correlation
                    <div className="mt-0.5 flex gap-1">
                      <input
                        value={csvX}
                        onChange={(e) => setCsvX(e.target.value)}
                        className="w-1/2 rounded border border-[#D4D4D8] px-1.5 py-1 text-[11px]"
                        placeholder="x"
                      />
                      <input
                        value={csvY}
                        onChange={(e) => setCsvY(e.target.value)}
                        className="w-1/2 rounded border border-[#D4D4D8] px-1.5 py-1 text-[11px]"
                        placeholder="y"
                      />
                    </div>
                  </label>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRunCsv()}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#EA4B35] px-3 py-2 text-xs font-semibold text-white hover:bg-[#D63F2A] disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  Run CSV Analysis
                </button>
              </div>
            </div>

            <ArtifactBar report={csvReport} />

            {csvResult && (
              <div className="space-y-4">
                {(csvResult.errors.length > 0 || csvResult.warnings.length > 0) && (
                  <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-3 text-[11px] text-[#92400E]">
                    {csvResult.errors.map((e, i) => (
                      <div key={`e-${i}`} className="font-semibold text-[#B91C1C]">
                        Error: {e}
                      </div>
                    ))}
                    {csvResult.warnings.map((w, i) => (
                      <div key={`w-${i}`}>Warning: {w}</div>
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  {[
                    ["Raw Rows", csvResult.raw_row_count],
                    ["Cleaned Rows", csvResult.cleaned_row_count],
                    ["Excluded", csvResult.excluded_row_count],
                    ["Missing Cells", csvResult.total_missing_cells],
                    ["Anomalies", csvResult.anomalies.length],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="rounded-lg border border-[#E4E4E7] bg-white p-3">
                      <div className="text-[10px] font-medium uppercase tracking-wide text-[#71717A]">
                        {k}
                      </div>
                      <div className="mt-1 font-mono text-lg font-semibold text-[#18181B]">{v}</div>
                    </div>
                  ))}
                </div>

                {csvResult.charts.length > 0 && (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {csvResult.charts.map((ch) => (
                      <ChartCard key={ch.chart_id} chart={ch} />
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                    <div className="mb-2 text-xs font-semibold text-[#18181B]">
                      Schema & Missing Values
                    </div>
                    <table className="w-full text-left text-[11px]">
                      <thead className="border-b border-[#E4E4E7] text-[#71717A]">
                        <tr>
                          <th className="py-1">Column</th>
                          <th>Type</th>
                          <th>Missing</th>
                          <th>Unique</th>
                        </tr>
                      </thead>
                      <tbody>
                        {csvResult.schema_columns.map((c) => (
                          <tr key={c.name} className="border-b border-[#F4F4F5]">
                            <td className="py-1 font-mono font-medium">{c.name}</td>
                            <td>{c.inferred_type}</td>
                            <td>{c.missing_count}</td>
                            <td>{c.unique_count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                    <div className="mb-2 text-xs font-semibold text-[#18181B]">
                      Grouped Statistics ({csvResult.active_group_by ?? "none"})
                    </div>
                    <table className="w-full text-left text-[11px]">
                      <thead className="border-b border-[#E4E4E7] text-[#71717A]">
                        <tr>
                          <th className="py-1">Group</th>
                          <th>N</th>
                          <th>Mean</th>
                          <th>Median</th>
                          <th>Std</th>
                        </tr>
                      </thead>
                      <tbody>
                        {csvResult.grouped_stats.map((g) => (
                          <tr key={g.group} className="border-b border-[#F4F4F5]">
                            <td className="py-1 font-medium">{g.group}</td>
                            <td className="font-mono">{g.count}</td>
                            <td className="font-mono">{g.mean ?? "—"}</td>
                            <td className="font-mono">{g.median ?? "—"}</td>
                            <td className="font-mono">{g.std ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                    <div className="mb-2 text-xs font-semibold text-[#18181B]">
                      Correlations & Trend
                    </div>
                    {csvResult.trend && (
                      <div className="mb-2 rounded border border-[#E4E4E7] bg-[#FAFAFA] p-2 text-[11px]">
                        Trend ({csvResult.trend.metric_column}): <strong>{csvResult.trend.direction}</strong>
                        {csvResult.trend.slope !== null && ` · slope=${csvResult.trend.slope} · R²=${csvResult.trend.r_squared}`}
                      </div>
                    )}
                    <div className="space-y-1 text-[11px]">
                      {csvResult.correlations.map((cp) => (
                        <div key={`${cp.x_column}-${cp.y_column}`} className="flex justify-between border-b border-[#F4F4F5] py-1">
                          <span className="font-mono">
                            {cp.x_column} × {cp.y_column} (n={cp.n})
                          </span>
                          <span className="font-mono font-semibold">
                            r={cp.pearson_r ?? "N/A"} ({cp.strength})
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                    <div className="mb-2 text-xs font-semibold text-[#18181B]">
                      Exclusions & Anomalies
                    </div>
                    <div className="space-y-1.5 text-[11px]">
                      {csvResult.excluded_rows.map((er) => (
                        <div key={`ex-${er.row_number}`} className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-1">
                          Row #{er.row_number} excluded: <span className="font-mono text-[#B91C1C]">{er.reasons.join(", ")}</span>
                        </div>
                      ))}
                      {csvResult.anomalies.map((an) => (
                        <div key={`an-${an.row_number}-${an.column}`} className="rounded border border-[#FDE68A] bg-[#FFFBEB] px-2 py-1">
                          Anomaly Row #{an.row_number} ({an.column}={an.value}): {an.reason}
                        </div>
                      ))}
                      {!csvResult.excluded_rows.length && !csvResult.anomalies.length && (
                        <div className="text-[#71717A]">No exclusions or anomalies detected.</div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ---------------- TAB 2: DOCS / PDF ---------------- */}
        {subTab === "docs" && (
          <div className="mx-auto max-w-6xl space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="space-y-2 rounded-xl border border-[#E4E4E7] bg-white p-4 lg:col-span-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#18181B]">
                    Corpus ({documents.length} document{documents.length === 1 ? "" : "s"})
                  </span>
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#D4D4D8] bg-[#FAFAFA] px-2 py-1 text-[11px] font-medium text-[#18181B] hover:bg-[#F4F4F5]">
                    <Upload className="h-3 w-3" />
                    Add .pdf / .txt
                    <input type="file" accept=".pdf,.txt,.md,application/pdf,text/plain" className="hidden" onChange={handleDocUpload} />
                  </label>
                </div>
                <div className="space-y-1.5">
                  {documents.map((d) => (
                    <div key={d.doc_id} className="flex items-center justify-between rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2.5 py-1.5 text-[11px]">
                      <div>
                        <span className="font-mono font-semibold">{d.doc_id}</span> · {d.title}
                        <span className="ml-2 rounded bg-[#E4E4E7] px-1.5 py-0.5 text-[10px]">
                          {d.kind === "pdf_base64" ? "PDF" : "TEXT"}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => setDocuments((prev) => prev.filter((x) => x.doc_id !== d.doc_id))}
                        className="text-[#71717A] hover:text-[#DC2626]"
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2.5 rounded-xl border border-[#E4E4E7] bg-white p-4">
                <label className="block text-[11px] text-[#52525B]">
                  Search query
                  <input
                    value={docsQuery}
                    onChange={(e) => setDocsQuery(e.target.value)}
                    className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                  />
                </label>
                <label className="block text-[11px] text-[#52525B]">
                  Optional claims to check (one per line)
                  <textarea
                    value={docsClaimsText}
                    onChange={(e) => setDocsClaimsText(e.target.value)}
                    rows={4}
                    placeholder="Leave empty to auto-extract claims from documents"
                    className="mt-0.5 w-full rounded border border-[#D4D4D8] p-2 text-[11px]"
                  />
                </label>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRunDocs()}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#EA4B35] px-3 py-2 text-xs font-semibold text-white hover:bg-[#D63F2A] disabled:opacity-50"
                >
                  <FileSearch className="h-3.5 w-3.5" />
                  Search & Ground Claims
                </button>
              </div>
            </div>

            <ArtifactBar report={docsReport} />

            {docsResult && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  {[
                    ["Passages", docsResult.passage_count],
                    ["Supported", docsResult.counts.supported ?? 0],
                    ["Contradicted", docsResult.counts.contradicted ?? 0],
                    ["Uncertain", docsResult.counts.uncertain ?? 0],
                    ["Unsupported", docsResult.counts.unsupported ?? 0],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="rounded-lg border border-[#E4E4E7] bg-white p-3">
                      <div className="text-[10px] font-medium uppercase text-[#71717A]">{k}</div>
                      <div className="mt-1 font-mono text-lg font-semibold">{v}</div>
                    </div>
                  ))}
                </div>

                {docsResult.contradictions.length > 0 && (
                  <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-4">
                    <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#991B1B]">
                      <AlertTriangle className="h-4 w-4" />
                      Detected Contradictions ({docsResult.contradictions.length})
                    </div>
                    <div className="space-y-2 text-[11px]">
                      {docsResult.contradictions.map((c) => (
                        <div key={c.contradiction_id} className="rounded-lg border border-[#FCA5A5] bg-white p-2.5">
                          <div className="font-semibold text-[#991B1B]">{c.reason}</div>
                          <div className="mt-1 grid grid-cols-1 gap-2 md:grid-cols-2">
                            <div className="rounded bg-[#FAFAFA] p-2">
                              <div className="font-mono text-[10px] font-semibold text-[#52525B]">{c.passage_a.reference}</div>
                              <div>{c.passage_a.excerpt}</div>
                            </div>
                            <div className="rounded bg-[#FAFAFA] p-2">
                              <div className="font-mono text-[10px] font-semibold text-[#52525B]">{c.passage_b.reference}</div>
                              <div>{c.passage_b.excerpt}</div>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                  <div className="mb-2 text-xs font-semibold text-[#18181B]">
                    Search Hits ({docsResult.search_hits.length})
                  </div>
                  <div className="space-y-1.5 text-[11px]">
                    {docsResult.search_hits.map((h) => (
                      <div key={h.passage_id} className="rounded border border-[#E4E4E7] bg-[#FAFAFA] p-2">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-[#18181B]">{h.reference}</span>
                          <span className="font-mono text-[10px] text-[#71717A]">score={h.score}</span>
                        </div>
                        <div className="mt-0.5 text-[#3F3F46]">{h.excerpt}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                  <div className="mb-2 text-xs font-semibold text-[#18181B]">
                    Extracted & Verified Claims ({docsResult.claims.length})
                  </div>
                  <div className="space-y-2 text-[11px]">
                    {docsResult.claims.map((cl) => {
                      const badge =
                        cl.status === "supported"
                          ? "bg-[#DCFCE7] text-[#166534]"
                          : cl.status === "contradicted"
                            ? "bg-[#FEE2E2] text-[#991B1B]"
                            : cl.status === "uncertain"
                              ? "bg-[#FEF3C7] text-[#92400E]"
                              : "bg-[#E4E4E7] text-[#3F3F46]";
                      return (
                        <div key={cl.claim_id} className="rounded-lg border border-[#E4E4E7] p-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-[10px] font-semibold">
                              {cl.claim_id} {cl.source_reference ? `· ${cl.source_reference}` : ""}
                            </span>
                            <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${badge}`}>
                              {cl.status}
                            </span>
                          </div>
                          <div className="mt-1 font-medium text-[#18181B]">{cl.text}</div>
                          <div className="mt-0.5 text-[10px] text-[#71717A]">{cl.confidence_note}</div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ---------------- TAB 3: ROUTING ---------------- */}
        {subTab === "routing" && graph && (
          <div className="mx-auto max-w-6xl space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              <div className="rounded-xl border border-[#E4E4E7] bg-white p-4 lg:col-span-2">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#18181B]">
                    Road Graph Visualization (Green = Best Eligible, Dashed Red = Closed)
                  </span>
                  <button
                    type="button"
                    onClick={() => referenceGraph && setGraph(structuredClone(referenceGraph))}
                    className="inline-flex items-center gap-1 rounded border border-[#D4D4D8] bg-[#FAFAFA] px-2 py-1 text-[11px] font-medium hover:bg-[#F4F4F5]"
                  >
                    <RotateCcw className="h-3 w-3" />
                    Reset to Reference Case
                  </button>
                </div>
                <svg viewBox="0 0 820 330" className="w-full rounded-lg border border-[#E4E4E7] bg-[#FAFAFA]">
                  {graph.edges.map((e) => {
                    const u = graph.nodes.find((n) => n.id === e.from_node);
                    const v = graph.nodes.find((n) => n.id === e.to_node);
                    if (!u || !v) return null;
                    const isBest = bestEdgeIds.has(e.id);
                    const color = isBest ? "#16A34A" : e.closed ? "#DC2626" : "#A1A1AA";
                    const mx = (u.x + v.x) / 2;
                    const my = (u.y + v.y) / 2 - 7;
                    return (
                      <g key={e.id}>
                        <line
                          x1={u.x}
                          y1={u.y}
                          x2={v.x}
                          y2={v.y}
                          stroke={color}
                          strokeWidth={isBest ? 4 : 2}
                          strokeDasharray={e.closed ? "6,4" : undefined}
                        />
                        <text x={mx} y={my} textAnchor="middle" fontSize="10" fill={color} fontWeight={isBest ? 700 : 500}>
                          {e.id}: {e.minutes}m {e.direction === "one_way" ? "→" : "↔"}
                        </text>
                      </g>
                    );
                  })}
                  {graph.nodes.map((n) => {
                    const fill = n.id === routeStart ? "#2563EB" : n.id === routeGoal ? "#EA4B35" : "#FFFFFF";
                    const txt = n.id === routeStart || n.id === routeGoal ? "#FFFFFF" : "#18181B";
                    return (
                      <g key={n.id}>
                        <circle cx={n.x} cy={n.y} r={20} fill={fill} stroke="#18181B" strokeWidth={1.5} />
                        <text x={n.x} y={n.y + 4} textAnchor="middle" fontSize="9" fontWeight={600} fill={txt}>
                          {n.id.slice(0, 6)}
                        </text>
                        <text x={n.x} y={n.y + 34} textAnchor="middle" fontSize="10" fill="#52525B">
                          {n.label}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              </div>

              <div className="space-y-2.5 rounded-xl border border-[#E4E4E7] bg-white p-4">
                <div className="text-xs font-semibold text-[#18181B]">Route Constraints</div>
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <label>
                    Start
                    <select
                      value={routeStart}
                      onChange={(e) => setRouteStart(e.target.value)}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    >
                      {graph.nodes.map((n) => (
                        <option key={n.id} value={n.id}>{n.id}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Goal
                    <select
                      value={routeGoal}
                      onChange={(e) => setRouteGoal(e.target.value)}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    >
                      {graph.nodes.map((n) => (
                        <option key={n.id} value={n.id}>{n.id}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <label className="block text-[11px]">
                  Vehicle type
                  <select
                    value={vehicleType}
                    onChange={(e) => setVehicleType(e.target.value)}
                    className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                  >
                    {["bus", "van", "car", "ambulance", "bike"].map((v) => (
                      <option key={v} value={v}>{v}</option>
                    ))}
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <label>
                    Departure ({formatClock(departureMin)})
                    <input
                      type="number"
                      value={departureMin}
                      onChange={(e) => setDepartureMin(Number(e.target.value))}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    />
                  </label>
                  <label>
                    Deadline ({formatClock(deadlineMin)})
                    <input
                      type="number"
                      value={deadlineMin}
                      onChange={(e) => setDeadlineMin(Number(e.target.value))}
                      className="mt-0.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                    />
                  </label>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRunRouting()}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#EA4B35] px-3 py-2 text-xs font-semibold text-white hover:bg-[#D63F2A] disabled:opacity-50"
                >
                  <Route className="h-3.5 w-3.5" />
                  Compute Routes vs Reference
                </button>
              </div>
            </div>

            <ArtifactBar report={routingReport} />

            {/* Editable edges table */}
            <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
              <div className="mb-2 text-xs font-semibold text-[#18181B]">
                Edit Fictional Road Edges (Reference Case Preserved Server-Side)
              </div>
              <table className="w-full text-left text-[11px]">
                <thead className="border-b border-[#E4E4E7] text-[#71717A]">
                  <tr>
                    <th className="py-1">ID</th>
                    <th>Edge</th>
                    <th>Minutes</th>
                    <th>Direction</th>
                    <th>Vehicles</th>
                    <th>Closed</th>
                  </tr>
                </thead>
                <tbody>
                  {graph.edges.map((e) => (
                    <tr key={e.id} className="border-b border-[#F4F4F5]">
                      <td className="py-1 font-mono font-semibold">{e.id}</td>
                      <td>
                        {e.label} ({e.from_node} → {e.to_node})
                      </td>
                      <td>
                        <input
                          type="number"
                          min={1}
                          value={e.minutes}
                          onChange={(ev) => updateEdge(e.id, { minutes: Math.max(1, Number(ev.target.value)) })}
                          className="w-16 rounded border border-[#D4D4D8] px-1.5 py-0.5 font-mono"
                        />
                      </td>
                      <td>
                        <select
                          value={e.direction}
                          onChange={(ev) => updateEdge(e.id, { direction: ev.target.value as "bidirectional" | "one_way" })}
                          className="rounded border border-[#D4D4D8] px-1 py-0.5 text-[11px]"
                        >
                          <option value="bidirectional">bidirectional</option>
                          <option value="one_way">one_way</option>
                        </select>
                      </td>
                      <td className="font-mono text-[10px] text-[#52525B]">
                        {e.allowed_vehicles.join(", ")}
                      </td>
                      <td>
                        <input
                          type="checkbox"
                          checked={e.closed}
                          onChange={(ev) =>
                            updateEdge(e.id, {
                              closed: ev.target.checked,
                              closure_reason: ev.target.checked ? "Manual closure test" : null,
                            })
                          }
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {routingResult && (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                  <div className="mb-2 text-xs font-semibold text-[#18181B]">
                    Eligible Paths ({routingResult.alternative_routes.length}) · vs Reference: {routingResult.reference_comparison.status}
                  </div>
                  <div className="mb-2 rounded bg-[#FAFAFA] p-2 text-[11px]">
                    Reference: <strong>{routingResult.reference_comparison.reference_best_minutes ?? "N/A"} min</strong> · Edited:{" "}
                    <strong>{routingResult.reference_comparison.edited_best_minutes ?? "None"} min</strong>
                    {routingResult.reference_comparison.delta_minutes !== null &&
                      ` (Δ ${routingResult.reference_comparison.delta_minutes >= 0 ? "+" : ""}${routingResult.reference_comparison.delta_minutes} min)`}
                  </div>
                  <div className="space-y-1.5 text-[11px]">
                    {routingResult.alternative_routes.map((r) => (
                      <div key={r.edge_ids.join("-")} className="rounded border border-[#BBF7D0] bg-[#F0FDF4] p-2">
                        <div className="flex justify-between font-semibold text-[#166534]">
                          <span>#{r.rank} {r.path.join(" → ")}</span>
                          <span className="font-mono">{r.total_minutes} min · ETA {r.eta_clock}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                  <div className="mb-2 text-xs font-semibold text-[#18181B]">
                    Ineligible Edges & Rejected Paths
                  </div>
                  <div className="space-y-1.5 text-[11px]">
                    {routingResult.ineligible_edges.map((ie, i) => (
                      <div key={`${ie.edge_id}-${i}`} className="rounded border border-[#FECACA] bg-[#FEF2F2] p-2 text-[#991B1B]">
                        <span className="font-mono font-semibold">[{ie.reason_code}]</span> {ie.explanation}
                      </div>
                    ))}
                    {routingResult.ineligible_routes.map((r, i) => (
                      <div key={`ir-${i}`} className="rounded border border-[#FDE68A] bg-[#FFFBEB] p-2 text-[#92400E]">
                        <div className="font-semibold">{r.path.join(" → ")} ({r.total_minutes}m)</div>
                        <div>{r.ineligibility_reasons.join("; ")}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ---------------- TAB 4: REPORTS & VERIFY ---------------- */}
        {subTab === "reports" && (
          <div className="mx-auto max-w-6xl space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="space-y-2 rounded-xl border border-[#E4E4E7] bg-white p-4">
                <div className="text-xs font-semibold text-[#18181B]">Compare Two Versioned Reports</div>
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <select value={leftId} onChange={(e) => setLeftId(e.target.value)} className="rounded border border-[#D4D4D8] px-2 py-1">
                    <option value="">Select baseline...</option>
                    {reports.map((r) => (
                      <option key={r.report_id} value={r.report_id}>
                        {r.report_id} ({r.tool_domain} v{r.version})
                      </option>
                    ))}
                  </select>
                  <select value={rightId} onChange={(e) => setRightId(e.target.value)} className="rounded border border-[#D4D4D8] px-2 py-1">
                    <option value="">Select comparison...</option>
                    {reports.map((r) => (
                      <option key={r.report_id} value={r.report_id}>
                        {r.report_id} ({r.tool_domain} v{r.version})
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  disabled={busy || !leftId || !rightId}
                  onClick={() => void handleCompare()}
                  className="inline-flex items-center gap-1.5 rounded bg-[#18181B] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  <GitCompare className="h-3.5 w-3.5" />
                  Compare Reports
                </button>
                {comparison && (
                  <div className="mt-2 rounded border border-[#E4E4E7] bg-[#FAFAFA] p-2 text-[11px]">
                    <div className="font-semibold">{comparison.summary}</div>
                    {comparison.differences.map((d) => (
                      <div key={d.path} className="mt-1 flex justify-between font-mono text-[10px]">
                        <span>{d.path}</span>
                        <span>
                          {String(d.left_value)} → {String(d.right_value)}
                          {d.delta !== null ? ` (Δ ${d.delta})` : ""}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-2 rounded-xl border border-[#E4E4E7] bg-white p-4">
                <div className="text-xs font-semibold text-[#18181B]">Verify Against Independent Expectations</div>
                <select
                  value={expectReportId}
                  onChange={(e) => setExpectReportId(e.target.value)}
                  className="w-full rounded border border-[#D4D4D8] px-2 py-1 text-[11px]"
                >
                  <option value="">Select report...</option>
                  {reports.map((r) => (
                    <option key={r.report_id} value={r.report_id}>
                      {r.report_id} ({r.tool_domain} v{r.version})
                    </option>
                  ))}
                </select>
                <textarea
                  value={expectJson}
                  onChange={(e) => setExpectJson(e.target.value)}
                  rows={3}
                  className="w-full rounded border border-[#D4D4D8] bg-[#FAFAFA] p-2 font-mono text-[11px]"
                />
                <button
                  type="button"
                  disabled={busy || !expectReportId}
                  onClick={() => void handleVerifyExpectation()}
                  className="inline-flex items-center gap-1.5 rounded bg-[#16A34A] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Verify Expectations
                </button>
                {verifyResult && (
                  <div className="mt-2 space-y-1 text-[11px]">
                    <div className={`flex items-center gap-1 font-semibold ${verifyResult.all_passed ? "text-[#166534]" : "text-[#991B1B]"}`}>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {verifyResult.passed_count} passed, {verifyResult.failed_count} failed
                    </div>
                    {verifyResult.checks.map((ck) => (
                      <div key={ck.path} className="flex justify-between rounded bg-[#FAFAFA] px-2 py-1 font-mono text-[10px]">
                        <span>{ck.path}</span>
                        <span className={ck.passed ? "text-[#166534]" : "text-[#B91C1C]"}>
                          expected={JSON.stringify(ck.expected)} actual={JSON.stringify(ck.actual)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
              <div className="mb-2 text-xs font-semibold text-[#18181B]">
                Versioned Report History ({reports.length})
              </div>
              <table className="w-full text-left text-[11px]">
                <thead className="border-b border-[#E4E4E7] text-[#71717A]">
                  <tr>
                    <th className="py-1">Report ID</th>
                    <th>Domain</th>
                    <th>Ver</th>
                    <th>Summary</th>
                    <th>Hashes</th>
                    <th>Download</th>
                  </tr>
                </thead>
                <tbody>
                  {reports.map((r) => (
                    <tr key={r.report_id} className="border-b border-[#F4F4F5]">
                      <td className="py-1.5 font-mono font-semibold">{r.report_id}</td>
                      <td className="uppercase">{r.tool_domain}</td>
                      <td className="font-mono">v{r.version}</td>
                      <td className="max-w-xs truncate pr-2 text-[#52525B]">{r.summary}</td>
                      <td className="font-mono text-[10px] text-[#71717A]">
                        {r.input_hash.slice(0, 6)}/{r.output_hash.slice(0, 6)}
                      </td>
                      <td>
                        <div className="flex gap-1">
                          <a
                            href={`/api/civitas/workbench/reports/${r.report_id}/artifacts/report.json`}
                            download
                            className="rounded border border-[#D4D4D8] px-1.5 py-0.5 text-[10px] hover:bg-[#F4F4F5]"
                          >
                            JSON
                          </a>
                          <a
                            href={`/api/civitas/workbench/reports/${r.report_id}/artifacts/report.md`}
                            download
                            className="rounded border border-[#D4D4D8] px-1.5 py-0.5 text-[10px] hover:bg-[#F4F4F5]"
                          >
                            MD
                          </a>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {!reports.length && (
                    <tr>
                      <td colSpan={6} className="py-4 text-center text-[#71717A]">
                        Run any tool above to generate a reproducible versioned report.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
