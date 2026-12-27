import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CopyPlus,
  Eye,
  FilePlus2,
  GitBranch,
  Link2Off,
  RefreshCw,
  ShieldCheck,
  ShieldX,
} from "lucide-react";
import { useNetworkStore } from "../store/useNetworkStore";

export function ProvenanceView() {
  const {
    run,
    evaluation,
    isBusy,
    injectStaleMirrors,
    addDistinctFreshObservation,
    injectBrokenAncestry,
    evaluateCurrentRun,
  } = useNetworkStore();

  const [expandedOrigins, setExpandedOrigins] = useState<Record<string, boolean>>({});
  const [showAllForOrigin, setShowAllForOrigin] = useState<Record<string, boolean>>({});

  const reportsById = useMemo(() => {
    const map = new Map<string, NonNullable<typeof run>["reports"][number]>();
    for (const r of run?.reports ?? []) {
      map.set(r.id, r);
    }
    return map;
  }, [run?.reports]);

  const obsById = useMemo(() => {
    const map = new Map<string, NonNullable<typeof run>["observations"][number]>();
    for (const o of run?.observations ?? []) {
      map.set(o.id, o);
    }
    return map;
  }, [run?.observations]);

  if (!run) {
    return (
      <div className="grid h-full place-items-center text-xs text-[#71717A]">
        Loading provenance graph…
      </div>
    );
  }

  const prov = run.provenance;
  const totalReports = prov?.total_reports ?? run.reports.length;
  const distinctOrigins = prov?.distinct_origins ?? 0;
  const qualifyingObs = prov?.qualifying_observations ?? 0;
  const cyclicOrMissingReports = prov?.cyclic_or_missing_reports ?? [];
  const cyclicOrMissingObs = prov?.cyclic_or_missing_observations ?? [];
  const quarantinedCount = cyclicOrMissingReports.length + cyclicOrMissingObs.length;
  const originDetails = prov?.origin_details ?? [];

  const toggleExpand = (originId: string) =>
    setExpandedOrigins((prev) => ({ ...prev, [originId]: !prev[originId] }));

  return (
    <div className="flex h-full flex-col overflow-y-auto bg-[#FAFAFB] px-5 pt-14 pb-16">
      {/* Header & Summary Strip */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[#111827]">
            Provenance &amp; Ancestry Graph
          </h2>
          <p className="mt-0.5 text-[11px] text-[#6B7280]">
            Distinguishes publication time from observation time, collapses mirrors to
            upstream origins, and quarantines missing or cyclic ancestry.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="rounded-lg border border-[#E8E8EC] bg-white px-3 py-1.5 text-center">
            <div className="font-mono text-sm font-bold text-[#111827]">{totalReports}</div>
            <div className="text-[10px] font-medium text-[#71717A]">Reports</div>
          </div>
          <div className="rounded-lg border border-[#E8E8EC] bg-white px-3 py-1.5 text-center">
            <div className="font-mono text-sm font-bold text-[#4F46E5]">{distinctOrigins}</div>
            <div className="text-[10px] font-medium text-[#71717A]">Origins</div>
          </div>
          <div className="rounded-lg border border-[#BBF7D0] bg-[#F0FDF4] px-3 py-1.5 text-center">
            <div className="font-mono text-sm font-bold text-[#15803D]">{qualifyingObs}</div>
            <div className="text-[10px] font-medium text-[#166534]">Qualifying</div>
          </div>
          <div
            className={`rounded-lg border px-3 py-1.5 text-center ${
              quarantinedCount > 0
                ? "border-[#FECACA] bg-[#FEF2F2]"
                : "border-[#E8E8EC] bg-white"
            }`}
          >
            <div
              className={`font-mono text-sm font-bold ${
                quarantinedCount > 0 ? "text-[#DC2626]" : "text-[#71717A]"
              }`}
            >
              {quarantinedCount}
            </div>
            <div className="text-[10px] font-medium text-[#71717A]">Quarantined</div>
          </div>
        </div>
      </div>

      {/* Stress-Test Controls */}
      <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-[#E8E8EC] bg-white p-2.5">
        <span className="px-1 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
          Stress tests
        </span>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => void injectStaleMirrors(100)}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1 text-[11px] font-medium text-[#92400E] transition hover:bg-[#FEF3C7] disabled:opacity-50"
        >
          <CopyPlus className="h-3.5 w-3.5" />
          +100 Stale Mirrors (AE4)
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => void addDistinctFreshObservation()}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#C7D2FE] bg-[#EEF2FF] px-2.5 py-1 text-[11px] font-medium text-[#3730A3] transition hover:bg-[#E0E7FF] disabled:opacity-50"
        >
          <FilePlus2 className="h-3.5 w-3.5" />
          +1 Distinct Fresh, Same Wording (AE4)
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => void injectBrokenAncestry("missing")}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1 text-[11px] font-medium text-[#991B1B] transition hover:bg-[#FEE2E2] disabled:opacity-50"
        >
          <Link2Off className="h-3.5 w-3.5" />
          +Missing Ancestry (AE5)
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => void injectBrokenAncestry("cycle")}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1 text-[11px] font-medium text-[#991B1B] transition hover:bg-[#FEE2E2] disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          +Citation Cycle (AE5)
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => void evaluateCurrentRun()}
          className="ml-auto inline-flex items-center gap-1.5 rounded-md border border-[#D4D4D8] bg-[#18181B] px-2.5 py-1 text-[11px] font-medium text-white transition hover:bg-[#27272A] disabled:opacity-50"
        >
          <Eye className="h-3.5 w-3.5" />
          Evaluate Policy vs. Truth
        </button>
      </div>

      {/* Post-hoc Policy vs. Hidden Ground Truth Evaluation */}
      {evaluation && (
        <div className="mt-4 rounded-xl border border-[#E4E4E7] bg-white p-3.5 shadow-2xs">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[#111827]">
              Post-Hoc Evaluator Report (Hidden Ground Truth Separated from Agents)
            </span>
            <span className="rounded bg-[#F4F4F5] px-2 py-0.5 font-mono text-[10px] text-[#52525B]">
              {evaluation.status}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {/* Declared Policy Compliance */}
            <div
              className={`rounded-lg border p-2.5 text-[11px] ${
                evaluation.policy_compliant
                  ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                  : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
              }`}
            >
              <div className="flex items-center gap-1.5 font-semibold">
                {evaluation.policy_compliant ? (
                  <ShieldCheck className="h-3.5 w-3.5 text-[#15803D]" />
                ) : (
                  <ShieldX className="h-3.5 w-3.5 text-[#DC2626]" />
                )}
                <span>
                  Policy Compliance: {evaluation.policy_compliant ? "PASS" : "FAIL"}
                </span>
              </div>
              <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[10.5px]">
                {evaluation.policy_notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </div>

            {/* Hidden Evaluator Factual Truth */}
            <div
              className={`rounded-lg border p-2.5 text-[11px] ${
                evaluation.factually_correct === true
                  ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                  : evaluation.factually_correct === false
                    ? "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
                    : "border-[#E4E4E7] bg-[#FAFAFA] text-[#52525B]"
              }`}
            >
              <div className="flex items-center gap-1.5 font-semibold">
                {evaluation.factually_correct === true ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#15803D]" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5" />
                )}
                <span>
                  Factual Evaluation:{" "}
                  {evaluation.factually_correct === true
                    ? "CORRECT"
                    : evaluation.factually_correct === false
                      ? "FACTUAL MISS"
                      : "PENDING"}
                </span>
              </div>
              <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[10.5px]">
                {evaluation.factual_notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
              {evaluation.concealed_common_error && (
                <div className="mt-2 rounded border border-[#FCA5A5] bg-white/80 px-2 py-1 font-mono text-[10px] text-[#991B1B]">
                  Concealed common error revealed · hidden root:{" "}
                  {evaluation.hidden_ground_truth_revealed.shared_hidden_root ?? "unknown"}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Grouped Mirror Clusters by Distinct Upstream Origin */}
      <div className="mt-4">
        <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
          <GitBranch className="h-3 w-3" />
          <span>Distinct Upstream Origins ({originDetails.length})</span>
        </div>

        <div className="flex flex-col gap-2.5">
          {originDetails.map((origin) => {
            const expanded = Boolean(expandedOrigins[origin.origin_id]);
            const showAll = Boolean(showAllForOrigin[origin.origin_id]);
            const visibleReportIds = showAll
              ? origin.report_ids
              : origin.report_ids.slice(0, 12);

            return (
              <div
                key={origin.origin_id}
                className={`rounded-xl border bg-white p-3 transition ${
                  origin.status === "restricted" || origin.status === "blocked"
                    ? "border-[#FECACA]"
                    : origin.qualifying
                      ? "border-[#BBF7D0]"
                      : "border-[#FDE68A]"
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#111827]">
                        {origin.origin_id}
                      </span>
                      <span className="rounded bg-[#F4F4F5] px-1.5 py-0.5 font-mono text-[10px] text-[#52525B]">
                        {origin.source_agent_id} · {origin.segment} · {origin.kind}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          origin.status === "restricted" || origin.status === "blocked"
                            ? "bg-[#FEF2F2] text-[#B91C1C]"
                            : origin.qualifying
                              ? "bg-[#DCFCE7] text-[#15803D]"
                              : "bg-[#FEF3C7] text-[#B45309]"
                        }`}
                      >
                        {origin.status === "restricted" || origin.status === "blocked"
                          ? `Binding ${origin.status}`
                          : origin.qualifying
                            ? "Qualifying current"
                            : "Stale — 0 support"}
                      </span>
                    </div>

                    <p className="mt-1.5 text-[11.5px] leading-snug text-[#3F3F46]">
                      {origin.text}
                    </p>

                    <div className="mt-1.5 flex flex-wrap items-center gap-3 font-mono text-[10px] text-[#71717A]">
                      <span>Observed: {origin.observed_at}</span>
                      {origin.reported_times.length > 0 && (
                        <span>
                          Published:{" "}
                          {origin.reported_times.length === 1
                            ? origin.reported_times[0]
                            : `${origin.reported_times[0]}–${origin.reported_times[origin.reported_times.length - 1]}`}
                        </span>
                      )}
                      {origin.expires_at && <span>Expires: {origin.expires_at}</span>}
                      {origin.stale_reason && (
                        <span className="text-[#B45309]">{origin.stale_reason}</span>
                      )}
                    </div>
                  </div>

                  {/* Mirror cluster collapse pill */}
                  {origin.report_count > 0 && (
                    <button
                      type="button"
                      onClick={() => toggleExpand(origin.origin_id)}
                      className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] px-2.5 py-1 text-[11px] font-medium text-[#3F3F46] hover:bg-[#F4F4F5]"
                    >
                      {expanded ? (
                        <ChevronDown className="h-3.5 w-3.5" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5" />
                      )}
                      <span>
                        {origin.report_count} report{origin.report_count === 1 ? "" : "s"}
                      </span>
                    </button>
                  )}
                </div>

                {/* Expandable individual mirror records */}
                {expanded && origin.report_ids.length > 0 && (
                  <div className="mt-2.5 border-t border-[#F0F0F3] pt-2">
                    <div className="mb-1.5 text-[10px] font-semibold text-[#71717A]">
                      Individual Records Collapsed to {origin.origin_id}
                    </div>
                    <div className="flex max-h-48 flex-col gap-1 overflow-y-auto pr-1">
                      {visibleReportIds.map((rid) => {
                        const rep = reportsById.get(rid);
                        if (!rep) return null;
                        return (
                          <div
                            key={rid}
                            className="flex items-start justify-between gap-2 rounded border border-[#F0F0F3] bg-[#FAFAFA] px-2 py-1 text-[10.5px]"
                          >
                            <div className="min-w-0 flex-1">
                              <span className="font-mono font-semibold text-[#111827]">
                                {rep.id}
                              </span>
                              <span className="ml-1.5 text-[#71717A]">
                                by {rep.reporter_id}
                                {rep.derived_from_report_id
                                  ? ` ← ${rep.derived_from_report_id}`
                                  : ` ← ${rep.observation_id ?? rep.origin_id}`}
                              </span>
                              <div className="truncate text-[#52525B]">{rep.text}</div>
                            </div>
                            <span className="shrink-0 font-mono text-[10px] text-[#71717A]">
                              pub {rep.reported_at}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                    {origin.report_ids.length > 12 && !showAll && (
                      <button
                        type="button"
                        onClick={() =>
                          setShowAllForOrigin((prev) => ({
                            ...prev,
                            [origin.origin_id]: true,
                          }))
                        }
                        className="mt-1.5 text-[10.5px] font-medium text-[#4F46E5] hover:underline"
                      >
                        Show all {origin.report_ids.length} records
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Quarantined Broken / Cyclic Ancestry */}
      {quarantinedCount > 0 && (
        <div className="mt-4">
          <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold tracking-wider text-[#DC2626] uppercase">
            <Link2Off className="h-3 w-3" />
            <span>Quarantined Missing or Cyclic Ancestry — 0 Corroboration Added</span>
          </div>
          <div className="flex flex-col gap-1.5 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-[11px]">
            {cyclicOrMissingReports.map((rid) => {
              const rep = reportsById.get(rid);
              return (
                <div
                  key={rid}
                  className="flex items-center justify-between rounded border border-[#FECACA] bg-white px-2.5 py-1.5"
                >
                  <div>
                    <span className="font-mono font-semibold text-[#991B1B]">{rid}</span>
                    <span className="ml-2 text-[#52525B]">
                      {rep?.text ?? "Report with missing or cyclic ancestry"}
                    </span>
                  </div>
                  <span className="rounded bg-[#FEE2E2] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#B91C1C]">
                    0 support
                  </span>
                </div>
              );
            })}
            {cyclicOrMissingObs.map((oid) => {
              const obs = obsById.get(oid);
              return (
                <div
                  key={oid}
                  className="flex items-center justify-between rounded border border-[#FECACA] bg-white px-2.5 py-1.5"
                >
                  <div>
                    <span className="font-mono font-semibold text-[#991B1B]">{oid}</span>
                    <span className="ml-2 text-[#52525B]">
                      {obs?.text ?? "Observation with missing or cyclic ancestry"}
                    </span>
                  </div>
                  <span className="rounded bg-[#FEE2E2] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#B91C1C]">
                    0 support
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
