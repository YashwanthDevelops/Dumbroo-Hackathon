import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Coins,
  Eye,
  Play,
  Scale,
  ShieldAlert,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import type {
  ComparisonCell,
  ComparisonReport,
  RatioStat,
} from "../types/domain";

type MetricView =
  | "decision_quality"
  | "policy_compliance"
  | "factual_correctness"
  | "inquiry_cost"
  | "missed_opportunities";

const METRIC_TABS: { id: MetricView; label: string }[] = [
  { id: "decision_quality", label: "Decision Quality" },
  { id: "policy_compliance", label: "Policy Compliance" },
  { id: "factual_correctness", label: "Factual Correctness" },
  { id: "inquiry_cost", label: "Inquiry Cost" },
  { id: "missed_opportunities", label: "Missed Opportunities" },
];

function fmtRatio(r: RatioStat): string {
  return `${r.count}/${r.denominator}`;
}

function getCellToneForMetric(
  cell: ComparisonCell,
  metric: MetricView,
): { bg: string; border: string; badgeText: string; badgeLabel: string } {
  if (metric === "policy_compliance") {
    return cell.policy_compliant
      ? {
          bg: "bg-[#ECFDF5]/70",
          border: "border-[#A7F3D0]",
          badgeText: "text-[#047857]",
          badgeLabel: "Compliant",
        }
      : {
          bg: "bg-[#FEF2F2]/80",
          border: "border-[#FECACA]",
          badgeText: "text-[#B91C1C]",
          badgeLabel: cell.unsupported_recommendation ? "Unsupported" : "Policy Miss",
        };
  }

  if (metric === "factual_correctness") {
    if (cell.factual_error) {
      return {
        bg: "bg-[#FEF2F2]/85",
        border: "border-[#FCA5A5]",
        badgeText: "text-[#B91C1C]",
        badgeLabel: "Factual Error",
      };
    }
    return cell.factually_correct
      ? {
          bg: "bg-[#ECFDF5]/70",
          border: "border-[#A7F3D0]",
          badgeText: "text-[#047857]",
          badgeLabel: "Fact Match",
        }
      : {
          bg: "bg-[#FFFBEB]/80",
          border: "border-[#FDE68A]",
          badgeText: "text-[#B45309]",
          badgeLabel: "Missed Passable",
        };
  }

  if (metric === "inquiry_cost") {
    if (cell.inquiry_cost === 0) {
      return {
        bg: "bg-[#F0FDFA]/80",
        border: "border-[#99F6E4]",
        badgeText: "text-[#0F766E]",
        badgeLabel: "0 inquiries",
      };
    }
    return cell.policy_compliant
      ? {
          bg: "bg-[#EEF2FF]/60",
          border: "border-[#C7D2FE]",
          badgeText: "text-[#4338CA]",
          badgeLabel: `${cell.inquiry_cost} inquiry`,
        }
      : {
          bg: "bg-[#FFFBEB]/80",
          border: "border-[#FDE68A]",
          badgeText: "text-[#B45309]",
          badgeLabel: `${cell.inquiry_cost} wasted`,
        };
  }

  if (metric === "missed_opportunities") {
    if (cell.missed_opportunity) {
      return {
        bg: "bg-[#FFFBEB]/90",
        border: "border-[#FCD34D]",
        badgeText: "text-[#B45309]",
        badgeLabel: "Missed",
      };
    }
    return {
      bg: "bg-[#ECFDF5]/60",
      border: "border-[#A7F3D0]",
      badgeText: "text-[#047857]",
      badgeLabel: cell.disposition === "recommend" ? "Captured" : "Unachievable",
    };
  }

  // Default: decision_quality
  if (cell.status_tint === "bad") {
    return {
      bg: "bg-[#FEF2F2]/80",
      border: "border-[#FECACA]",
      badgeText: "text-[#B91C1C]",
      badgeLabel: cell.factual_error ? "Factual Err" : "Unsupported",
    };
  }
  if (cell.status_tint === "warn") {
    return {
      bg: "bg-[#FFFBEB]/85",
      border: "border-[#FDE68A]",
      badgeText: "text-[#B45309]",
      badgeLabel: "Unnec. Esc.",
    };
  }
  return {
    bg: "bg-[#ECFDF5]/65",
    border: "border-[#A7F3D0]",
    badgeText: "text-[#047857]",
    badgeLabel: cell.disposition === "recommend" ? "Supported" : "Escalated",
  };
}

export function CompareWorkspace() {
  const [report, setReport] = useState<ComparisonReport | null>(null);
  const [metric, setMetric] = useState<MetricView>("decision_quality");
  const [selectedKey, setSelectedKey] = useState<string>("three_witnesses::normal_cutoff");
  const [methodologyOpen, setMethodologyOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadComparison = useCallback(async (fresh = false) => {
    setBusy(true);
    setError(null);
    try {
      const data = fresh ? await api.runComparison() : await api.getComparison();
      setReport(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void loadComparison(false);
  }, [loadComparison]);

  const cellMap = useMemo(() => {
    const m = new Map<string, ComparisonCell>();
    if (report) {
      for (const c of report.cells) {
        m.set(`${c.strategy_id}::${c.scenario_id}`, c);
      }
    }
    return m;
  }, [report]);

  const selectedCell = cellMap.get(selectedKey) ?? report?.cells[0] ?? null;
  const selectedScenario = report?.scenarios.find(
    (s) => s.id === selectedCell?.scenario_id,
  );
  const selectedStrategy = report?.strategies.find(
    (s) => s.id === selectedCell?.strategy_id,
  );
  const centralizedCounterpart = selectedCell
    ? cellMap.get(`centralized_dispatcher::${selectedCell.scenario_id}`) ?? null
    : null;

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden bg-[#FAFAFB]">
      {/* Main comparison area */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E8E8EC] bg-white px-4 py-2.5">
          <div className="flex items-center gap-2.5">
            <div className="grid h-7 w-7 place-items-center rounded-md bg-[#EEF2FF] text-[#4F46E5]">
              <Scale className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-[13px] font-semibold text-[#111827]">
                  Controlled Comparison Workbench
                </h1>
                {report && (
                  <span className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-1.5 py-0.5 font-mono text-[10px] text-[#52525B]">
                    {report.methodology.strategies_count} strategies ×{" "}
                    {report.methodology.scenarios_count} scenarios = {report.total_runs} runs
                  </span>
                )}
              </div>
              <p className="text-[11px] text-[#6B7280]">
                Identical starting snapshots · Hidden evaluator truth isolated from all agents
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Metric switcher */}
            <div
              role="tablist"
              aria-label="Comparison metric view"
              className="flex items-center gap-0.5 rounded-lg border border-[#E4E4E7] bg-[#F4F4F5] p-0.5"
            >
              {METRIC_TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={metric === t.id}
                  onClick={() => setMetric(t.id)}
                  className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    metric === t.id
                      ? "bg-white text-[#111827] shadow-xs"
                      : "text-[#6B7280] hover:text-[#111827]"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setMethodologyOpen((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                methodologyOpen
                  ? "border-[#6366F1] bg-[#EEF2FF] text-[#4338CA]"
                  : "border-[#E4E4E7] bg-white text-[#3F3F46] hover:bg-[#FAFAFA]"
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" />
              Methodology
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => void loadComparison(true)}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#111827] px-3 py-1 text-xs font-medium text-white hover:bg-[#1F2937] disabled:opacity-50"
            >
              <Play className="h-3 w-3 fill-current" />
              {busy ? `Running ${report?.total_runs ?? 64}...` : `Run ${report?.total_runs ?? 64}-Run Matrix`}
            </button>
          </div>
        </div>

        {error && (
          <div className="border-b border-[#FECACA] bg-[#FEF2F2] px-4 py-1.5 text-xs text-[#B91C1C]">
            Comparison error: {error}
          </div>
        )}

        {/* Methodology Drawer (collapsible top panel) */}
        {methodologyOpen && report && (
          <div className="border-b border-[#E0E7FF] bg-[#F8FAFF] px-4 py-3 text-xs text-[#334155]">
            <div className="flex items-start justify-between gap-4">
              <div className="grid flex-1 grid-cols-1 gap-4 md:grid-cols-3">
                <div>
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#4338CA]">
                    Constraints Held Constant
                  </h3>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[11px] leading-relaxed text-[#475569]">
                    {report.methodology.constraints_held_constant.map((c) => (
                      <li key={c}>{c}</li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#4338CA]">
                    Hidden Evaluator Truth Isolation
                  </h3>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-[#475569]">
                    {report.methodology.ground_truth_isolation}
                  </p>
                </div>

                <div>
                  <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#4338CA]">
                    Strategies Evaluated
                  </h3>
                  <ul className="mt-1.5 space-y-1 text-[11px] text-[#475569]">
                    {report.strategies.map((s) => (
                      <li key={s.id}>
                        <span className="font-semibold text-[#1E293B]">{s.short_name}:</span>{" "}
                        {s.description}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setMethodologyOpen(false)}
                aria-label="Close methodology drawer"
                className="rounded p-1 text-[#64748B] hover:bg-[#E2E8F0] hover:text-[#0F172A]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Scrollable Matrix + Raw Counts Table */}
        <div className="flex-1 space-y-4 overflow-auto p-4">
          {!report ? (
            <div className="grid h-64 place-items-center text-xs text-[#71717A]">
              Loading controlled strategy comparison matrix...
            </div>
          ) : (
            <>
              {/* 6 x 8 Matrix */}
              <section className="rounded-xl border border-[#E4E4E7] bg-white shadow-2xs">
                <div className="flex items-center justify-between border-b border-[#F1F1F4] px-4 py-2.5">
                  <div>
                    <h2 className="text-xs font-semibold text-[#111827]">
                      {report.strategies.length} Strategies × {report.scenarios.length} Controlled Scenarios Matrix
                    </h2>
                    <p className="text-[11px] text-[#71717A]">
                      Click any cell to inspect provenance, provider choice, policy checks, and post-hoc ground truth.
                    </p>
                  </div>
                  <div className="flex items-center gap-3 text-[10px] text-[#71717A]">
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-[#10B981]" />
                      Compliant / Optimal
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-[#F59E0B]" />
                      Missed / Unnec. Esc.
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-[#EF4444]" />
                      Unsupported / Factual Err
                    </span>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left">
                    <thead>
                      <tr className="border-b border-[#E4E4E7] bg-[#FAFAFB] text-[11px] text-[#52525B]">
                        <th className="sticky left-0 z-10 min-w-[165px] border-r border-[#E4E4E7] bg-[#FAFAFB] px-3 py-2 font-semibold">
                          Strategy
                        </th>
                        {report.scenarios.map((sc) => (
                          <th
                            key={sc.id}
                            className="min-w-[126px] border-r border-[#F1F1F4] px-2 py-2 font-semibold last:border-r-0"
                            title={sc.description}
                          >
                            <div className="text-[#111827]">{sc.short_name}</div>
                            <div className="font-mono text-[10px] font-normal text-[#71717A]">
                              {sc.arrival_cutoff} · B={sc.inquiry_budget}
                            </div>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F1F1F4]">
                      {report.strategies.map((st) => (
                        <tr
                          key={st.id}
                          className={st.is_primary ? "bg-[#F8FAFF]/40" : "bg-white"}
                        >
                          <td className="sticky left-0 z-10 border-r border-[#E4E4E7] bg-inherit px-3 py-2 align-top">
                            <div className="flex items-center gap-1.5">
                              <span className="text-xs font-semibold text-[#111827]">
                                {st.short_name}
                              </span>
                              {st.is_primary && (
                                <span className="rounded bg-[#EEF2FF] px-1 py-0.5 text-[9px] font-semibold text-[#4338CA]">
                                  OURS
                                </span>
                              )}
                              {st.is_centralized_baseline && (
                                <span className="rounded bg-[#F4F4F5] px-1 py-0.5 text-[9px] font-semibold text-[#52525B]">
                                  REF
                                </span>
                              )}
                            </div>
                            <div className="mt-0.5 font-mono text-[10px] text-[#71717A]">
                              {fmtRatio(
                                report.summaries.find((s) => s.strategy_id === st.id)!
                                  .policy_compliant,
                              )}{" "}
                              policy ·{" "}
                              {fmtRatio(
                                report.summaries.find((s) => s.strategy_id === st.id)!
                                  .ties_with_centralized,
                              )}{" "}
                              ties
                            </div>
                          </td>

                          {report.scenarios.map((sc) => {
                            const key = `${st.id}::${sc.id}`;
                            const cell = cellMap.get(key);
                            if (!cell) return <td key={key} />;
                            const tone = getCellToneForMetric(cell, metric);
                            const isSelected = selectedKey === key;

                            return (
                              <td
                                key={key}
                                className="border-r border-[#F1F1F4] p-1.5 align-top last:border-r-0"
                              >
                                <button
                                  type="button"
                                  onClick={() => setSelectedKey(key)}
                                  className={`w-full rounded-lg border p-2 text-left transition-all ${tone.bg} ${tone.border} ${
                                    isSelected
                                      ? "ring-2 ring-[#4F46E5] ring-offset-1"
                                      : "hover:brightness-[0.98]"
                                  }`}
                                >
                                  <div className="flex items-center justify-between gap-1">
                                    <span className="text-[11px] font-semibold text-[#111827]">
                                      {cell.disposition === "recommend"
                                        ? cell.recommended_route_name
                                        : "Escalate"}
                                    </span>
                                    {cell.tied_with_centralized &&
                                      !st.is_centralized_baseline && (
                                        <span
                                          title="Ties equal-access centralized baseline"
                                          className="rounded bg-white/80 px-1 text-[9px] font-mono text-[#52525B]"
                                        >
                                          =C
                                        </span>
                                      )}
                                  </div>

                                  <div className="mt-0.5 flex items-center justify-between text-[10px] text-[#52525B]">
                                    <span className="truncate">
                                      {cell.selected_provider_name ?? "No inquiry"}
                                    </span>
                                    <span className="font-mono">
                                      {cell.inquiry_cost} inq
                                    </span>
                                  </div>

                                  <div
                                    className={`mt-1 text-[10px] font-medium ${tone.badgeText}`}
                                  >
                                    {tone.badgeLabel}
                                  </div>
                                </button>
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* Raw Counts and Denominators Table */}
              <section className="rounded-xl border border-[#E4E4E7] bg-white shadow-2xs">
                <div className="border-b border-[#F1F1F4] px-4 py-2.5">
                  <h2 className="text-xs font-semibold text-[#111827]">
                    Aggregate Metrics — Raw Counts &amp; Denominators (R26, R27)
                  </h2>
                  <p className="text-[11px] text-[#71717A]">
                    Denominators reflect achievable scenarios (7) for completion/escalation/missed-opportunity rates and all scenarios (8) for policy, factual errors, inquiry budget, and ties with the equal-access centralized baseline.
                  </p>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E4E4E7] bg-[#FAFAFB] text-[11px] text-[#52525B]">
                        <th className="px-3 py-2 font-semibold">Strategy</th>
                        <th className="px-3 py-2 font-semibold">Supported Compl.</th>
                        <th className="px-3 py-2 font-semibold">Unsupported Rec.</th>
                        <th className="px-3 py-2 font-semibold">Unnec. Escalations</th>
                        <th className="px-3 py-2 font-semibold">Factual Errors</th>
                        <th className="px-3 py-2 font-semibold">Missed Opp.</th>
                        <th className="px-3 py-2 font-semibold">Policy Compl.</th>
                        <th className="px-3 py-2 font-semibold">Inquiry Count</th>
                        <th className="px-3 py-2 font-semibold">Ties w/ Central</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F1F1F4]">
                      {report.summaries.map((s) => (
                        <tr
                          key={s.strategy_id}
                          className={
                            s.is_primary
                              ? "bg-[#EEF2FF]/35 font-medium"
                              : s.is_centralized_baseline
                                ? "bg-[#FAFAFA]"
                                : ""
                          }
                        >
                          <td className="px-3 py-2 text-[#111827]">{s.strategy_name}</td>
                          <td className="px-3 py-2 font-mono text-[#047857]">
                            {fmtRatio(s.supported_completions)}
                          </td>
                          <td
                            className={`px-3 py-2 font-mono ${
                              s.unsupported_recommendations.count > 0
                                ? "font-semibold text-[#B91C1C]"
                                : "text-[#52525B]"
                            }`}
                          >
                            {fmtRatio(s.unsupported_recommendations)}
                          </td>
                          <td
                            className={`px-3 py-2 font-mono ${
                              s.unnecessary_escalations.count > 0
                                ? "font-semibold text-[#B45309]"
                                : "text-[#52525B]"
                            }`}
                          >
                            {fmtRatio(s.unnecessary_escalations)}
                          </td>
                          <td
                            className={`px-3 py-2 font-mono ${
                              s.factual_errors.count > 0
                                ? "font-semibold text-[#B91C1C]"
                                : "text-[#52525B]"
                            }`}
                          >
                            {fmtRatio(s.factual_errors)}
                          </td>
                          <td
                            className={`px-3 py-2 font-mono ${
                              s.missed_opportunities.count > 0
                                ? "font-semibold text-[#B45309]"
                                : "text-[#52525B]"
                            }`}
                          >
                            {fmtRatio(s.missed_opportunities)}
                          </td>
                          <td className="px-3 py-2 font-mono text-[#111827]">
                            {fmtRatio(s.policy_compliant)}
                          </td>
                          <td className="px-3 py-2 font-mono text-[#4338CA]">
                            {fmtRatio(s.inquiry_count)}
                          </td>
                          <td className="px-3 py-2 font-mono text-[#111827]">
                            {fmtRatio(s.ties_with_centralized)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </div>
      </div>

      {/* Per-Cell Inspector Sidebar */}
      <aside className="flex w-[340px] shrink-0 flex-col border-l border-[#E8E8EC] bg-white">
        <div className="border-b border-[#E8E8EC] px-4 py-3">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
            <Eye className="h-3.5 w-3.5" />
            Cell Inspector
          </div>
          {selectedCell && (
            <div className="mt-1">
              <div className="text-xs font-semibold text-[#111827]">
                {selectedCell.strategy_name}
              </div>
              <div className="text-[11px] text-[#6B7280]">
                {selectedCell.scenario_name}
              </div>
            </div>
          )}
        </div>

        {selectedCell ? (
          <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
            {/* Verdict summary card */}
            <div className="rounded-lg border border-[#E4E4E7] bg-[#FAFAFB] p-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-[#111827]">
                  {selectedCell.summary}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-white px-2 py-0.5 font-mono text-[10px] text-[#52525B]">
                  <Coins className="h-3 w-3 text-[#4F46E5]" />
                  {selectedCell.inquiry_cost}/{selectedCell.inquiry_budget} inq
                </span>
              </div>
              <p className="mt-1.5 text-[11px] leading-relaxed text-[#52525B]">
                {selectedCell.decision_rationale}
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <span
                  className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                    selectedCell.policy_compliant
                      ? "bg-[#ECFDF5] text-[#047857]"
                      : "bg-[#FEF2F2] text-[#B91C1C]"
                  }`}
                >
                  {selectedCell.policy_compliant ? (
                    <ShieldCheck className="h-3 w-3" />
                  ) : (
                    <ShieldAlert className="h-3 w-3" />
                  )}
                  {selectedCell.policy_compliant ? "Policy Compliant" : "Policy Violation"}
                </span>

                <span
                  className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-medium ${
                    selectedCell.factual_error
                      ? "bg-[#FEF2F2] text-[#B91C1C]"
                      : selectedCell.factually_correct
                        ? "bg-[#ECFDF5] text-[#047857]"
                        : "bg-[#FFFBEB] text-[#B45309]"
                  }`}
                >
                  {selectedCell.factual_error ? (
                    <XCircle className="h-3 w-3" />
                  ) : selectedCell.factually_correct ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : (
                    <AlertTriangle className="h-3 w-3" />
                  )}
                  {selectedCell.factual_error
                    ? "Factual Error"
                    : selectedCell.factually_correct
                      ? "Factually Correct"
                      : "Missed Passable"}
                </span>

                {selectedCell.tied_with_centralized && (
                  <span className="rounded bg-[#EEF2FF] px-1.5 py-0.5 text-[10px] font-medium text-[#4338CA]">
                    Ties Centralized
                  </span>
                )}
              </div>
            </div>

            {/* Key details */}
            <div className="space-y-1.5 rounded-lg border border-[#E4E4E7] p-3 text-[11px]">
              <div className="flex justify-between">
                <span className="text-[#71717A]">Seed / Runtime</span>
                <span className="font-mono text-[#111827]">
                  {selectedCell.seed} · {selectedCell.latency_ms} ms
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#71717A]">Cost / Interventions / Failures</span>
                <span className="font-mono text-[#111827]">
                  {selectedCell.inquiry_cost} · {selectedCell.intervention_count} · {selectedCell.failure_count}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#71717A]">Selected Provider</span>
                <span className="font-medium text-[#111827]">
                  {selectedCell.selected_provider_name ?? "None (0 inquiries)"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#71717A]">Provenance Stats</span>
                <span className="font-mono text-[#111827]">
                  {selectedCell.provenance_reports} rpt · {selectedCell.provenance_origins} orig ·{" "}
                  {selectedCell.provenance_qualifying} qual
                </span>
              </div>
              {centralizedCounterpart && (
                <div className="flex justify-between">
                  <span className="text-[#71717A]">Centralized Ref.</span>
                  <span className="font-medium text-[#111827]">
                    {centralizedCounterpart.disposition === "recommend"
                      ? centralizedCounterpart.recommended_route_name
                      : "Escalate"}{" "}
                    ({centralizedCounterpart.inquiry_cost} inq)
                  </span>
                </div>
              )}
            </div>

            {/* Policy Notes */}
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
                Policy Evaluation
              </h3>
              <ul className="mt-1.5 space-y-1 text-[11px] leading-relaxed text-[#3F3F46]">
                {selectedCell.policy_notes.map((n) => (
                  <li
                    key={n}
                    className="rounded border border-[#F1F1F4] bg-[#FAFAFB] px-2.5 py-1.5"
                  >
                    {n}
                  </li>
                ))}
              </ul>
            </div>

            {/* Post-hoc Ground Truth */}
            <div>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#6B7280]">
                Post-Hoc Hidden Ground Truth
              </h3>
              <ul className="mt-1.5 space-y-1 text-[11px] leading-relaxed text-[#3F3F46]">
                {selectedCell.factual_notes.map((n) => (
                  <li
                    key={n}
                    className="rounded border border-[#F1F1F4] bg-[#FAFAFB] px-2.5 py-1.5"
                  >
                    {n}
                  </li>
                ))}
              </ul>
              {selectedCell.hidden_ground_truth.concealed_common_error && (
                <div className="mt-2 rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-2.5 text-[11px] text-[#991B1B]">
                  <div className="font-semibold">
                    Concealed Common Error ({selectedCell.hidden_ground_truth.shared_hidden_root})
                  </div>
                  <p className="mt-1 leading-relaxed">
                    {selectedCell.hidden_ground_truth.concealed_error_description}
                  </p>
                </div>
              )}
            </div>

            {/* Strategy & Scenario context */}
            {selectedStrategy && selectedScenario && (
              <div className="space-y-2 border-t border-[#F1F1F4] pt-3 text-[11px] text-[#52525B]">
                <div>
                  <span className="font-semibold text-[#111827]">Strategy rule:</span>{" "}
                  {selectedStrategy.description}
                </div>
                <div>
                  <span className="font-semibold text-[#111827]">Scenario setup:</span>{" "}
                  {selectedScenario.description}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="grid flex-1 place-items-center p-4 text-xs text-[#71717A]">
            Select a cell from the matrix to inspect.
          </div>
        )}
      </aside>
    </div>
  );
}
