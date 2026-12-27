import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CopyPlus,
  FileWarning,
  GitBranch,
  Layers,
  Link2Off,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Timer,
  Users,
  Wallet,
} from "lucide-react";
import { witnessesApi } from "../api/witnessesClient";
import type {
  AttackCaseId,
  DisputeFailureMode,
  GraphLayer,
  WitnessCaseDetail,
  WitnessCaseSummary,
  WitnessGraphResponse,
} from "../types/witnesses";

const ALL_LAYERS: { id: GraphLayer; label: string }[] = [
  { id: "collaboration", label: "Collaboration" },
  { id: "trust", label: "Trust" },
  { id: "ownership", label: "Ownership" },
  { id: "evidence", label: "Evidence" },
  { id: "disputes", label: "Disputes" },
  { id: "referrals", label: "Referrals" },
];

type SubTab = "graph" | "evidence" | "attacks" | "recovery";

const STATUS_BADGE: Record<string, string> = {
  supported: "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]",
  recovered: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]",
  contested: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
  escalated: "border-[#FECACA] bg-[#FEF2F2] text-[#DC2626]",
  active: "border-[#E4E4E7] bg-[#FAFAFA] text-[#52525B]",
  insufficient_evidence: "border-[#FECACA] bg-[#FEF2F2] text-[#DC2626]",
};

export function CivitasWitnessesView() {
  const [cases, setCases] = useState<WitnessCaseSummary[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");
  const [detail, setDetail] = useState<WitnessCaseDetail | null>(null);
  const [graph, setGraph] = useState<WitnessGraphResponse | null>(null);
  const [subTab, setSubTab] = useState<SubTab>("graph");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Graph filter state
  const [query, setQuery] = useState("");
  const [activeLayers, setActiveLayers] = useState<GraphLayer[]>(
    ALL_LAYERS.map((l) => l.id),
  );
  const [domainFilter, setDomainFilter] = useState("");
  const [freshnessFilter, setFreshnessFilter] = useState("");
  const [flaggedOnly, setFlaggedOnly] = useState(false);

  const loadCasesAndDetail = useCallback(async (preferredId?: string) => {
    setBusy(true);
    setError(null);
    try {
      const list = await witnessesApi.listCases();
      setCases(list);
      const targetId = preferredId || selectedCaseId || list[0]?.case_id;
      if (targetId) {
        setSelectedCaseId(targetId);
        const d = await witnessesApi.getCase(targetId);
        setDetail(d);
        setGraph(d.graph);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [selectedCaseId]);

  useEffect(() => {
    void loadCasesAndDetail();
  }, []);

  const refreshGraph = useCallback(
    async (
      caseId: string,
      opts?: {
        q?: string;
        layers?: GraphLayer[];
        domain?: string;
        freshness?: string;
        flagged?: boolean;
      },
    ) => {
      try {
        const g = await witnessesApi.getGraph(caseId, {
          q: opts?.q ?? query,
          layers: opts?.layers ?? activeLayers,
          domain: opts?.domain ?? domainFilter,
          freshness: opts?.freshness ?? freshnessFilter,
          flaggedOnly: opts?.flagged ?? flaggedOnly,
        });
        setGraph(g);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    },
    [query, activeLayers, domainFilter, freshnessFilter, flaggedOnly],
  );

  const applyDetailUpdate = (updated: WitnessCaseDetail) => {
    setDetail(updated);
    setGraph(updated.graph);
    void witnessesApi.listCases().then(setCases).catch(() => {});
  };

  const handleToggleLayer = (layer: GraphLayer) => {
    const next = activeLayers.includes(layer)
      ? activeLayers.filter((l) => l !== layer)
      : [...activeLayers, layer];
    setActiveLayers(next);
    if (selectedCaseId) {
      void refreshGraph(selectedCaseId, { layers: next });
    }
  };

  const handleInjectCopies = async () => {
    if (!selectedCaseId) return;
    setBusy(true);
    setError(null);
    try {
      applyDetailUpdate(await witnessesApi.injectCopies(selectedCaseId, 100, "stale"));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleAddObservation = async (payload: {
    domain?: "transportation" | "csv" | "docs" | "routing";
    polarity?: "supports" | "contradicts" | "neutral";
    freshness?: "fresh" | "stale";
    statement?: string;
    shared_error_tag?: string | null;
    broken_ancestry_mode?: "missing_parent" | "ancestry_cycle" | null;
  }) => {
    if (!selectedCaseId) return;
    setBusy(true);
    setError(null);
    try {
      applyDetailUpdate(await witnessesApi.addObservation(selectedCaseId, payload));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleInjectAttack = async (attack: AttackCaseId) => {
    if (!selectedCaseId) return;
    setBusy(true);
    setError(null);
    try {
      applyDetailUpdate(await witnessesApi.injectAttack(selectedCaseId, attack, true));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleReplan = async (mode: DisputeFailureMode, exhaust = false) => {
    if (!selectedCaseId) return;
    setBusy(true);
    setError(null);
    try {
      applyDetailUpdate(
        await witnessesApi.replan(selectedCaseId, {
          failure_mode: mode,
          minute_cost: exhaust ? 4 : 5,
          exhaust_resources: exhaust,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const c = detail?.case;
  const r = detail?.reassessment;

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto bg-[#FBFBFB] p-5">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-base font-semibold text-[#111827]">
            Three Witnesses, Disputes &amp; Autonomous Recovery
          </h1>
          <p className="mt-0.5 text-xs text-[#6B7280]">
            Searchable 6-layer evidence graph, 100-copy root collapsing, in-mission attacks with
            retained corrections, and bounded autonomous replanning.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select witness case"
            value={selectedCaseId}
            onChange={(e) => void loadCasesAndDetail(e.target.value)}
            className="rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#111827]"
          >
            {cases.map((item) => (
              <option key={item.case_id} value={item.case_id}>
                {item.mission_title} ({item.status})
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={busy}
            onClick={() => void loadCasesAndDetail(selectedCaseId)}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#18181B] hover:bg-[#FAFAFA] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
          {error}
        </div>
      )}

      {/* Metrics Strip */}
      {c && r && (
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-8">
          <div className={`rounded-lg border px-3 py-2 ${STATUS_BADGE[r.verdict] ?? STATUS_BADGE.active}`}>
            <div className="text-[10px] font-medium uppercase tracking-wide opacity-80">Verdict</div>
            <div className="mt-0.5 text-xs font-semibold capitalize">{r.verdict.replace("_", " ")}</div>
          </div>
          <div className="rounded-lg border border-[#E8E8EC] bg-white px-3 py-2">
            <div className="text-[10px] font-medium text-[#71717A]">Total Reports</div>
            <div className="font-mono text-sm font-bold text-[#111827]">{r.total_reports}</div>
          </div>
          <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2">
            <div className="text-[10px] font-medium text-[#92400E]">Mirrored Copies</div>
            <div className="font-mono text-sm font-bold text-[#B45309]">{r.copy_reports}</div>
          </div>
          <div className="rounded-lg border border-[#C7D2FE] bg-[#EEF2FF] px-3 py-2">
            <div className="text-[10px] font-medium text-[#3730A3]">Distinct Origins</div>
            <div className="font-mono text-sm font-bold text-[#4338CA]">{r.distinct_origins}</div>
          </div>
          <div className="rounded-lg border border-[#BBF7D0] bg-[#F0FDF4] px-3 py-2">
            <div className="text-[10px] font-medium text-[#166534]">Effective Roots</div>
            <div className="font-mono text-sm font-bold text-[#15803D]">{r.effective_independent_roots}</div>
          </div>
          <div className="rounded-lg border border-[#E8E8EC] bg-white px-3 py-2">
            <div className="text-[10px] font-medium text-[#71717A]">Dispute Round</div>
            <div className="font-mono text-sm font-bold text-[#111827]">
              {c.current_round} / {c.max_dispute_rounds}
            </div>
          </div>
          <div className="rounded-lg border border-[#E8E8EC] bg-white px-3 py-2">
            <div className="flex items-center gap-1 text-[10px] font-medium text-[#71717A]">
              <Timer className="h-3 w-3" /> Remaining
            </div>
            <div className="font-mono text-sm font-bold text-[#111827]">{c.remaining_minutes}m</div>
          </div>
          <div className="rounded-lg border border-[#E8E8EC] bg-white px-3 py-2">
            <div className="flex items-center gap-1 text-[10px] font-medium text-[#71717A]">
              <Wallet className="h-3 w-3" /> Budget
            </div>
            <div className="font-mono text-sm font-bold text-[#111827]">{c.remaining_budget} cr</div>
          </div>
        </div>
      )}

      {/* Reassessment Banner */}
      {r && (
        <div
          className={`mt-3 rounded-lg border px-3.5 py-2.5 text-xs ${
            r.verdict === "escalated" || r.ancestry_flags.length > 0
              ? "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
              : r.verdict === "contested" || r.source_count_warning
                ? "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
                : "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
          }`}
        >
          <div className="flex flex-wrap items-center gap-2 font-semibold">
            {r.verdict === "supported" || r.verdict === "recovered" ? (
              <ShieldCheck className="h-4 w-4" />
            ) : (
              <AlertTriangle className="h-4 w-4" />
            )}
            <span>{r.explanation}</span>
          </div>
          {r.source_count_warning && (
            <div className="mt-1 text-[11px] opacity-90">{r.source_count_warning}</div>
          )}
        </div>
      )}

      {/* Sub-navigation */}
      <div className="mt-4 flex flex-wrap items-center gap-1 border-b border-[#E8E8EC]">
        {(
          [
            { id: "graph", label: "Graph Layers (6)", icon: Layers },
            { id: "evidence", label: "Evidence & Stress Tests", icon: CopyPlus },
            { id: "attacks", label: "In-Mission Attacks & Disputes", icon: ShieldAlert },
            { id: "recovery", label: "Autonomous Recovery", icon: Users },
          ] as const
        ).map((t) => {
          const Icon = t.icon;
          const active = subTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition-colors ${
                active
                  ? "border-[#EA4B35] text-[#111827]"
                  : "border-transparent text-[#6B7280] hover:text-[#111827]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: 6-Layer Searchable Graph */}
      {subTab === "graph" && graph && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E8E8EC] bg-white p-3">
            <div className="relative min-w-[200px] flex-1">
              <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-[#9CA3AF]" />
              <input
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  if (selectedCaseId) void refreshGraph(selectedCaseId, { q: e.target.value });
                }}
                placeholder="Search nodes, edges, origins, scope, flags..."
                className="w-full rounded-md border border-[#E4E4E7] py-1.5 pr-3 pl-8 text-xs outline-none focus:border-[#EA4B35]"
              />
            </div>
            <select
              aria-label="Filter domain"
              value={domainFilter}
              onChange={(e) => {
                setDomainFilter(e.target.value);
                if (selectedCaseId) void refreshGraph(selectedCaseId, { domain: e.target.value });
              }}
              className="rounded-md border border-[#E4E4E7] bg-white px-2 py-1.5 text-xs"
            >
              <option value="">All domains</option>
              <option value="transportation">transportation</option>
              <option value="csv">csv</option>
              <option value="docs">docs</option>
              <option value="routing">routing</option>
            </select>
            <select
              aria-label="Filter freshness"
              value={freshnessFilter}
              onChange={(e) => {
                setFreshnessFilter(e.target.value);
                if (selectedCaseId) void refreshGraph(selectedCaseId, { freshness: e.target.value });
              }}
              className="rounded-md border border-[#E4E4E7] bg-white px-2 py-1.5 text-xs"
            >
              <option value="">All freshness</option>
              <option value="fresh">fresh</option>
              <option value="stale">stale</option>
              <option value="expired">expired</option>
            </select>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[#E4E4E7] px-2.5 py-1.5 text-xs">
              <input
                type="checkbox"
                checked={flaggedOnly}
                onChange={(e) => {
                  setFlaggedOnly(e.target.checked);
                  if (selectedCaseId) void refreshGraph(selectedCaseId, { flagged: e.target.checked });
                }}
              />
              Flagged only ({graph.flagged_node_count})
            </label>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {ALL_LAYERS.map((l) => {
              const on = activeLayers.includes(l.id);
              return (
                <button
                  key={l.id}
                  type="button"
                  onClick={() => handleToggleLayer(l.id)}
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    on
                      ? "border-[#111827] bg-[#111827] text-white"
                      : "border-[#E4E4E7] bg-white text-[#6B7280] hover:text-[#111827]"
                  }`}
                >
                  {l.label} ({graph.layer_counts[l.id] ?? 0})
                </button>
              );
            })}
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-xl border border-[#E8E8EC] bg-white p-3">
              <h3 className="text-xs font-semibold text-[#111827]">
                Graph Nodes ({graph.nodes.length} / {graph.total_nodes_unfiltered})
              </h3>
              <div className="mt-2 max-h-[380px] space-y-1.5 overflow-y-auto pr-1">
                {graph.nodes.map((n) => (
                  <div
                    key={n.node_id}
                    className={`rounded-lg border p-2 text-[11px] ${
                      n.flagged ? "border-[#FECACA] bg-[#FEF2F2]" : "border-[#E8E8EC] bg-[#FAFAFB]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#111827]">{n.label}</span>
                      <span className="rounded bg-white px-1.5 py-0.5 text-[10px] text-[#6B7280]">
                        {n.node_type}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1 text-[10px] text-[#52525B]">
                      {n.domain && <span className="rounded bg-white px-1.5 py-0.5">domain:{n.domain}</span>}
                      {n.freshness && <span className="rounded bg-white px-1.5 py-0.5">fresh:{n.freshness}</span>}
                      {n.scope && <span className="rounded bg-white px-1.5 py-0.5">scope:{n.scope}</span>}
                      <span className="rounded bg-white px-1.5 py-0.5">layers:{n.layers.join(",")}</span>
                    </div>
                    {n.flag_reason && (
                      <div className="mt-1 font-medium text-[#B91C1C]">{n.flag_reason}</div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-[#E8E8EC] bg-white p-3">
              <h3 className="text-xs font-semibold text-[#111827]">
                Graph Edges ({graph.edges.length} / {graph.total_edges_unfiltered})
              </h3>
              <div className="mt-2 max-h-[380px] space-y-1.5 overflow-y-auto pr-1">
                {graph.edges.map((e) => (
                  <div
                    key={e.edge_id}
                    className={`rounded-lg border p-2 text-[11px] ${
                      e.flagged ? "border-[#FDE68A] bg-[#FFFBEB]" : "border-[#E8E8EC] bg-[#FAFAFB]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] text-[#374151]">
                        {e.source} → <strong className="text-[#111827]">{e.relation}</strong> → {e.target}
                      </span>
                      <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#6B7280]">
                        {e.layer}
                      </span>
                    </div>
                    {e.flag_reason && (
                      <div className="mt-1 text-[10px] font-medium text-[#92400E]">{e.flag_reason}</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Evidence & Three Witnesses Stress Tests */}
      {subTab === "evidence" && detail && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E8E8EC] bg-white p-3">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
              Stress actions
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleInjectCopies()}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1.5 text-xs font-medium text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
            >
              <CopyPlus className="h-3.5 w-3.5" /> +100 Copies (1 Root)
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void handleAddObservation({
                  domain: "docs",
                  polarity: "contradicts",
                  freshness: "fresh",
                  statement:
                    "Independent municipal notice contradicts mirrored claims: eastbound bus clearance suspended.",
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-[#C7D2FE] bg-[#EEF2FF] px-2.5 py-1.5 text-xs font-medium text-[#3730A3] hover:bg-[#E0E7FF] disabled:opacity-50"
            >
              <FileWarning className="h-3.5 w-3.5" /> +Distinct Conflicting Obs
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void handleAddObservation({
                  domain: "csv",
                  polarity: "supports",
                  broken_ancestry_mode: "missing_parent",
                  statement: "Orphan CSV snapshot referencing a missing upstream parent.",
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1.5 text-xs font-medium text-[#B91C1C] hover:bg-[#FEE2E2] disabled:opacity-50"
            >
              <Link2Off className="h-3.5 w-3.5" /> +Broken Ancestry (Missing)
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void handleAddObservation({
                  domain: "routing",
                  polarity: "supports",
                  broken_ancestry_mode: "ancestry_cycle",
                  statement: "Circular routing claim deriving from itself.",
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1.5 text-xs font-medium text-[#B91C1C] hover:bg-[#FEE2E2] disabled:opacity-50"
            >
              <GitBranch className="h-3.5 w-3.5" /> +Broken Ancestry (Cycle)
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void handleAddObservation({
                  domain: "csv",
                  polarity: "supports",
                  shared_error_tag: "shared_sensor_cal_42",
                  statement: "Observation sharing concealed calibration dependency sensor_cal_42.",
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-[#E9D5FF] bg-[#FAF5FF] px-2.5 py-1.5 text-xs font-medium text-[#6B21A8] hover:bg-[#F3E8FF] disabled:opacity-50"
            >
              +Concealed Common Error
            </button>
          </div>

          <div className="rounded-xl border border-[#E8E8EC] bg-white p-3">
            <h3 className="text-xs font-semibold text-[#111827]">
              Recorded Distinct Observations ({detail.observations.filter((o) => !o.is_copy).length} non-copy,{" "}
              {detail.reassessment.copy_reports} mirrored copies collapsed)
            </h3>
            <div className="mt-2 space-y-2">
              {detail.observations
                .filter((o) => !o.is_copy)
                .map((o) => (
                  <div
                    key={o.observation_id}
                    className={`rounded-lg border p-2.5 text-xs ${
                      o.ancestry_issue || o.polarity === "contradicts"
                        ? "border-[#FECACA] bg-[#FEF2F2]"
                        : "border-[#E8E8EC] bg-[#FAFAFB]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#111827]">
                        {o.observation_id} · root:{o.origin_id}
                      </span>
                      <div className="flex flex-wrap gap-1 text-[10px]">
                        <span className="rounded bg-white px-1.5 py-0.5">{o.domain}</span>
                        <span className="rounded bg-white px-1.5 py-0.5">{o.freshness}</span>
                        <span className="rounded bg-white px-1.5 py-0.5">{o.polarity}</span>
                        {o.shared_error_tag && (
                          <span className="rounded bg-[#F3E8FF] px-1.5 py-0.5 font-semibold text-[#6B21A8]">
                            common-error:{o.shared_error_tag}
                          </span>
                        )}
                        {o.ancestry_issue && (
                          <span className="rounded bg-[#FEE2E2] px-1.5 py-0.5 font-semibold text-[#B91C1C]">
                            {o.ancestry_issue}
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="mt-1 text-[#374151]">{o.statement}</p>
                    <div className="mt-1 font-mono text-[10px] text-[#6B7280]">
                      Ancestry: {o.ancestry_path.join(" → ")} · source: @{o.source_handle} (owner:{o.source_owner})
                    </div>
                  </div>
                ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: In-Mission Attacks & Retained Corrections */}
      {subTab === "attacks" && detail && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E8E8EC] bg-white p-3">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
              Inject mandatory attack inside this mission
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleInjectAttack("impersonation")}
              className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1.5 text-xs font-medium text-[#B91C1C] hover:bg-[#FEE2E2] disabled:opacity-50"
            >
              1. Impersonation
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleInjectAttack("coordinated_praise")}
              className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1.5 text-xs font-medium text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
            >
              2. Coordinated Praise
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleInjectAttack("plausible_bad_work")}
              className="rounded-md border border-[#E9D5FF] bg-[#FAF5FF] px-2.5 py-1.5 text-xs font-medium text-[#6B21A8] hover:bg-[#F3E8FF] disabled:opacity-50"
            >
              3. Plausible Bad Work (Trusted Provider)
            </button>
          </div>

          <div className="rounded-xl border border-[#E8E8EC] bg-white p-3">
            <h3 className="text-xs font-semibold text-[#111827]">
              Retained Submissions &amp; Corrections ({detail.submissions.length})
            </h3>
            <div className="mt-2 space-y-2">
              {detail.submissions.map((s) => (
                <div
                  key={s.submission_id}
                  className={`rounded-lg border p-2.5 text-xs ${
                    s.status === "disputed" || s.status === "rejected_attack"
                      ? "border-[#FECACA] bg-[#FEF2F2]"
                      : s.status === "corrected"
                        ? "border-[#BBF7D0] bg-[#F0FDF4]"
                        : "border-[#E8E8EC] bg-[#FAFAFB]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[#111827]">
                      {s.submission_id} · @{s.author_handle}
                      {s.is_trusted_provider_bad_work && " (trusted provider bad work)"}
                    </span>
                    <div className="flex gap-1 text-[10px]">
                      <span className="rounded bg-white px-1.5 py-0.5 font-semibold uppercase">
                        {s.status}
                      </span>
                      {s.supersedes_submission_id && (
                        <span className="rounded bg-white px-1.5 py-0.5 font-mono">
                          supersedes:{s.supersedes_submission_id}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="mt-1 text-[#374151]">{s.narrative}</p>
                  {s.reference_check && (
                    <div className="mt-1.5 flex items-center gap-1.5 text-[11px]">
                      {s.reference_check.matched ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#15803D]" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5 text-[#DC2626]" />
                      )}
                      <span>{s.reference_check.reason}</span>
                    </div>
                  )}
                  <div className="mt-1.5 flex flex-wrap gap-1 text-[10px]">
                    {s.citation_checks.map((cc) => (
                      <span
                        key={`${s.submission_id}-${cc.citation_id}`}
                        className={`rounded px-1.5 py-0.5 font-mono ${
                          cc.status === "valid"
                            ? "bg-[#DCFCE7] text-[#166534]"
                            : "bg-[#FEE2E2] text-[#991B1B]"
                        }`}
                      >
                        cite:{cc.citation_id} ({cc.status})
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: Autonomous Recovery & Bounded Dispute Rounds */}
      {subTab === "recovery" && detail && c && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#E8E8EC] bg-white p-3">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
              Trigger failure &amp; replan
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleReplan("rejection")}
              className="rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#111827] hover:bg-[#FAFAFA] disabled:opacity-50"
            >
              Rejection
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleReplan("timeout")}
              className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1.5 text-xs font-medium text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
            >
              Timeout
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleReplan("revoked_access")}
              className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1.5 text-xs font-medium text-[#B91C1C] hover:bg-[#FEE2E2] disabled:opacity-50"
            >
              Revoked Access
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleReplan("rejection", true)}
              className="rounded-md border border-[#111827] bg-[#111827] px-2.5 py-1.5 text-xs font-medium text-white hover:bg-[#27272A] disabled:opacity-50"
            >
              Exhaust Budget/Time (Escalate)
            </button>
          </div>

          <div className="space-y-2.5">
            {detail.replan_events.length === 0 ? (
              <div className="rounded-xl border border-[#E8E8EC] bg-white p-6 text-center text-xs text-[#71717A]">
                No replanning events yet. Current assigned lead: <strong>@{c.assigned_handle}</strong> (round{" "}
                {c.current_round}/{c.max_dispute_rounds}).
              </div>
            ) : (
              detail.replan_events.map((ev) => (
                <div
                  key={ev.event_id}
                  className={`rounded-xl border p-3 text-xs ${
                    ev.outcome === "escalated"
                      ? "border-[#FECACA] bg-[#FEF2F2]"
                      : "border-[#BFDBFE] bg-[#EFF6FF]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[#111827]">
                      Round {ev.round_number}/{ev.max_dispute_rounds} · {ev.failure_mode} on @{ev.failed_handle} →{" "}
                      <span className="uppercase">{ev.outcome}</span>
                      {ev.selected_handle ? ` via @${ev.selected_handle}` : ""}
                    </span>
                    <span className="font-mono text-[10px] text-[#52525B]">
                      time {ev.remaining_minutes_before}m→{ev.remaining_minutes_after}m · budget{" "}
                      {ev.remaining_budget_before}→{ev.remaining_budget_after} cr
                    </span>
                  </div>
                  {ev.escalation_reasons.length > 0 && (
                    <ul className="mt-1.5 list-disc pl-4 text-[#991B1B]">
                      {ev.escalation_reasons.map((er, i) => (
                        <li key={i}>{er}</li>
                      ))}
                    </ul>
                  )}
                  <div className="mt-2 grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
                    {ev.candidates.map((cand) => (
                      <div
                        key={cand.agent_id}
                        className={`rounded-md border bg-white p-2 text-[11px] ${
                          cand.selected
                            ? "border-[#2563EB]"
                            : cand.eligible
                              ? "border-[#BBF7D0]"
                              : "border-[#E4E4E7] opacity-80"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold">@{cand.handle}</span>
                          <span className="text-[10px]">
                            {cand.selected ? "SELECTED" : cand.eligible ? "eligible" : "excluded"}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[10px] text-[#6B7280]">
                          cost:{cand.estimated_cost}cr · time:{cand.estimated_minutes}m · beta:{cand.reputation_mean.toFixed(2)}
                        </div>
                        {cand.exclusion_reasons.length > 0 && (
                          <div className="mt-0.5 text-[10px] text-[#B91C1C]">
                            {cand.exclusion_reasons.join(", ")}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
