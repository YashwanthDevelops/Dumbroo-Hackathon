import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  GitBranch,
  History,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Square,
  UserX,
  XCircle,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { missionControlApi } from "../api/missionControlClient";
import { useCivitasStore } from "../store/useCivitasStore";
import type { MissionRecord, SpecialistProposal } from "../types/civitas";
import type {
  MissionControlEvent,
  MissionControlState,
  OperationMode,
  RestartCheckReport,
} from "../types/missionControl";

type RightTab = "graph" | "timeline" | "artifacts" | "interventions";

const CARD_STYLE: Record<string, string> = {
  recruitment: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]",
  proposal: "border-[#FDBA74] bg-[#FFF7ED] text-[#C2410C]",
  specialist_created: "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]",
  tool_call: "border-[#E2E8F0] bg-[#F8FAFC] text-[#334155]",
  dispute: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
  verification: "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]",
  artifact: "border-[#DDD6FE] bg-[#F5F3FF] text-[#6D28D9]",
  intervention: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
};

const NODE_STATUS_FILL: Record<string, string> = {
  completed: "#ECFDF5",
  reviewed: "#ECFDF5",
  approved: "#ECFDF5",
  verified: "#ECFDF5",
  active: "#EFF6FF",
  assigned: "#EFF6FF",
  running: "#EFF6FF",
  pending: "#F8FAFC",
  awaiting_approval: "#FFF7ED",
  paused: "#FFFBEB",
  stopped: "#FEF2F2",
  failed: "#FEF2F2",
  rejected: "#FEF2F2",
  revoked: "#FEF2F2",
  blocked: "#FFF7ED",
  disputed: "#FEF2F2",
  invalidated: "#F1F5F9",
};

const NODE_STATUS_STROKE: Record<string, string> = {
  completed: "#10B981",
  reviewed: "#059669",
  approved: "#10B981",
  verified: "#10B981",
  active: "#3B82F6",
  assigned: "#3B82F6",
  running: "#2563EB",
  pending: "#94A3B8",
  awaiting_approval: "#EA580C",
  paused: "#D97706",
  stopped: "#DC2626",
  failed: "#DC2626",
  rejected: "#DC2626",
  revoked: "#DC2626",
  blocked: "#EA580C",
  disputed: "#DC2626",
  invalidated: "#94A3B8",
};

const QUICK_FOLLOW_UPS = [
  "Add another independent verifier",
  "Stop chart generation",
  "Why this agent?",
];

const OPERATION_MODES: { id: OperationMode; label: string }[] = [
  { id: "manual", label: "Manual" },
  { id: "supervised", label: "Supervised" },
  { id: "autonomous", label: "Autonomous" },
  { id: "isolated", label: "Isolated" },
];

export function CivitasMissionControlView() {
  const { activeWorkspaceId, refreshAgents } = useCivitasStore();
  const [missions, setMissions] = useState<MissionRecord[]>([]);
  const [selectedMissionId, setSelectedMissionId] = useState<string>("");
  const [state, setState] = useState<MissionControlState | null>(null);
  const [rightTab, setRightTab] = useState<RightTab>("graph");
  const [replayMode, setReplayMode] = useState(false);
  const [replayEvents, setReplayEvents] = useState<MissionControlEvent[]>([]);
  const [streamStatus, setStreamStatus] = useState<"idle" | "connected" | "reconnecting">("idle");
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [restartReport, setRestartReport] = useState<RestartCheckReport | null>(null);

  const [composer, setComposer] = useState("");
  const [budgetInput, setBudgetInput] = useState<number>(40);
  const [evidenceName, setEvidenceName] = useState("supplemental_fictional.csv");
  const [evidenceContent, setEvidenceContent] = useState(
    "campus,month,attendance_pct\nOakridge,October,96\nCedar,October,88\n",
  );
  const [editingProposalId, setEditingProposalId] = useState<string | null>(null);
  const [editCost, setEditCost] = useState<number>(6);
  const [editTtl, setEditTtl] = useState<number>(60);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const lastSeqRef = useRef<number>(0);

  const loadMissions = useCallback(async () => {
    try {
      const list = await civitasApi.listMissions(activeWorkspaceId);
      setMissions(list);
      if (!selectedMissionId && list.length > 0) {
        setSelectedMissionId(list[0].mission_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [activeWorkspaceId, selectedMissionId]);

  const loadState = useCallback(async (missionId: string) => {
    if (!missionId) return;
    try {
      const s = await missionControlApi.getState(missionId);
      setState(s);
      lastSeqRef.current = s.last_event_seq;
      setBudgetInput(s.mission.constraints.budget_limit);
      if (s.artifacts.length > 0) {
        setSelectedArtifactId((prev) =>
          prev && s.artifacts.some((a) => a.artifact_id === prev) ? prev : s.artifacts[0].artifact_id,
        );
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void loadMissions();
  }, [loadMissions]);

  useEffect(() => {
    if (!selectedMissionId) return;
    void loadState(selectedMissionId);
  }, [selectedMissionId, loadState]);

  // SSE reconnect-safe stream subscription
  useEffect(() => {
    if (!selectedMissionId || replayMode) return;
    setStreamStatus("connected");
    const es = new EventSource(missionControlApi.streamUrl(selectedMissionId, lastSeqRef.current));
    es.addEventListener("mission_event", (evt) => {
      try {
        const parsed = JSON.parse((evt as MessageEvent).data) as MissionControlEvent;
        lastSeqRef.current = Math.max(lastSeqRef.current, parsed.seq);
        setState((prev) => {
          if (!prev || prev.mission.mission_id !== parsed.mission_id) return prev;
          if (prev.timeline.some((e) => e.seq === parsed.seq)) return prev;
          const nextTimeline = [...prev.timeline, parsed].sort((a, b) => a.seq - b.seq);
          return {
            ...prev,
            last_event_seq: lastSeqRef.current,
            timeline: nextTimeline,
            activity_cards: nextTimeline.filter((e) => e.card_kind !== null),
          };
        });
      } catch {
        // ignore malformed frame
      }
    });
    es.addEventListener("stream_synced", () => setStreamStatus("connected"));
    es.onerror = () => setStreamStatus("reconnecting");
    return () => {
      es.close();
      setStreamStatus("idle");
    };
  }, [selectedMissionId, replayMode]);

  const handleFollowUp = async (text?: string) => {
    const msg = (text ?? composer).trim();
    if (!msg || !selectedMissionId) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await missionControlApi.postFollowUp(selectedMissionId, msg);
      setState(updated);
      lastSeqRef.current = updated.last_event_seq;
      if (!text) setComposer("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleIntervention = async (
    payload: Parameters<typeof missionControlApi.applyIntervention>[1],
  ) => {
    if (!selectedMissionId) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await missionControlApi.applyIntervention(selectedMissionId, payload);
      setState(updated);
      lastSeqRef.current = updated.last_event_seq;
      await refreshAgents();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleDecideProposal = async (
    proposal: SpecialistProposal,
    decision: "approve" | "reject",
  ) => {
    if (!selectedMissionId) return;
    setIsBusy(true);
    setError(null);
    try {
      if (editingProposalId === proposal.proposal_id) {
        await civitasApi.configureProposal(selectedMissionId, proposal.proposal_id, {
          estimated_cost: editCost,
          ttl_minutes: editTtl,
        });
      }
      await civitasApi.decideProposal(selectedMissionId, proposal.proposal_id, {
        decision,
        note: decision === "approve" ? "Approved inline via Mission Control." : "Rejected inline via Mission Control.",
        idempotency_key: `mc_${proposal.proposal_id}_${decision}`,
      });
      setEditingProposalId(null);
      await loadState(selectedMissionId);
      await refreshAgents();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleToggleReplay = async () => {
    if (!selectedMissionId) return;
    if (replayMode) {
      setReplayMode(false);
      await loadState(selectedMissionId);
      return;
    }
    try {
      const r = await missionControlApi.getReplay(selectedMissionId, 0);
      setReplayEvents(r.events);
      setReplayMode(true);
      setRightTab("timeline");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRecomputeFinding = async (artifactId: string, findingId: string) => {
    if (!selectedMissionId) return;
    setIsBusy(true);
    setError(null);
    try {
      await missionControlApi.recomputeFinding(selectedMissionId, artifactId, findingId);
      await loadState(selectedMissionId);
      setSelectedFindingId(findingId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleRestartCheck = async () => {
    if (!selectedMissionId) return;
    try {
      const report = await missionControlApi.checkRestart(selectedMissionId);
      setRestartReport(report);
      await loadState(selectedMissionId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleLateReplyTest = async () => {
    if (!selectedMissionId) return;
    setIsBusy(true);
    try {
      const updated = await missionControlApi.deliverLateReply(selectedMissionId, {
        payload_summary: "Late reply injected from Mission Control verification panel",
        claimed_credit: 5,
      });
      setState(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const selectedArtifact = useMemo(() => {
    if (!state || state.artifacts.length === 0) return null;
    return state.artifacts.find((a) => a.artifact_id === selectedArtifactId) ?? state.artifacts[0];
  }, [state, selectedArtifactId]);

  // Compute deterministic layered SVG layout from real graph snapshot
  const layout = useMemo(() => {
    if (!state) return { nodes: [], width: 720, height: 320 };
    const tiers: Record<string, number> = {
      coordinator: 0,
      assignment: 1,
      agent: 2,
      proposal: 2,
      artifact: 3,
    };
    const grouped: Record<number, typeof state.graph.nodes> = { 0: [], 1: [], 2: [], 3: [] };
    for (const n of state.graph.nodes) {
      const t = tiers[n.node_type] ?? 1;
      grouped[t].push(n);
    }
    const maxRow = Math.max(1, ...Object.values(grouped).map((g) => g.length));
    const width = Math.max(680, maxRow * 185);
    const height = 410;
    const positioned = state.graph.nodes.map((n) => {
      const t = tiers[n.node_type] ?? 1;
      const group = grouped[t];
      const idx = group.findIndex((g) => g.id === n.id);
      const spacing = width / (group.length + 1);
      return {
        ...n,
        x: spacing * (idx + 1),
        y: 55 + t * 102,
      };
    });
    return { nodes: positioned, width, height };
  }, [state]);

  const posMap = useMemo(() => {
    const m = new Map<string, { x: number; y: number }>();
    for (const n of layout.nodes) m.set(n.id, { x: n.x, y: n.y });
    return m;
  }, [layout.nodes]);

  const handleLinkClick = (ev: MissionControlEvent) => {
    const target =
      (ev.linked_assignment_id && `asgn_${ev.linked_assignment_id}`) ||
      (ev.linked_proposal_id && `prop_${ev.linked_proposal_id}`) ||
      (ev.linked_agent_id && `agent_${ev.linked_agent_id}`) ||
      (ev.linked_artifact_id && `art_${ev.linked_artifact_id}`) ||
      ev.event_id;
    setHighlightedId(target);
    if (ev.linked_artifact_id) {
      setSelectedArtifactId(ev.linked_artifact_id);
      setRightTab("artifacts");
    } else {
      setRightTab("graph");
    }
  };

  const timelineToRender = replayMode ? replayEvents : state?.timeline ?? [];

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-[#F8F9FA] text-[#111827]">
      {/* Header strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E8E8EC] bg-white px-4 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <Activity className="h-4 w-4 text-[#EA4B35]" />
          <span className="text-sm font-semibold">Live Mission Control</span>
          <select
            value={selectedMissionId}
            onChange={(e) => setSelectedMissionId(e.target.value)}
            className="rounded-md border border-[#D4D4D8] bg-white px-2 py-1 text-xs font-medium"
          >
            {missions.length === 0 && <option value="">No missions yet</option>}
            {missions.map((m) => (
              <option key={m.mission_id} value={m.mission_id}>
                {m.title} ({m.status})
              </option>
            ))}
          </select>
          {state && (
            <>
              <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-[11px] font-medium text-[#334155]">
                {replayMode ? "Recorded Replay (Honest)" : state.source_mode_label}
              </span>
              <span className="rounded border border-[#E2E8F0] bg-white px-2 py-0.5 font-mono text-[10px] text-[#64748B]">
                mode: {state.operation_mode} · seq #{state.last_event_seq} · SSE {streamStatus}
              </span>
              {state.reputation_frozen && (
                <span className="rounded border border-[#FECACA] bg-[#FEF2F2] px-2 py-0.5 text-[10px] font-semibold text-[#B91C1C]">
                  Reputation & Credits Frozen
                </span>
              )}
            </>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => void handleToggleReplay()}
            disabled={!selectedMissionId}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs font-medium ${
              replayMode
                ? "border-[#2563EB] bg-[#EFF6FF] text-[#1D4ED8]"
                : "border-[#D4D4D8] bg-white text-[#334155] hover:bg-[#F8FAFC]"
            }`}
          >
            <History className="h-3 w-3" />
            {replayMode ? "Exit Replay" : "Recorded Replay"}
          </button>
          <button
            type="button"
            onClick={() => void loadState(selectedMissionId)}
            disabled={!selectedMissionId || isBusy}
            className="inline-flex items-center gap-1 rounded-md border border-[#D4D4D8] bg-white px-2 py-1 text-xs font-medium text-[#334155] hover:bg-[#F8FAFC]"
          >
            <RefreshCw className="h-3 w-3" />
            Reconnect
          </button>
        </div>
      </div>

      {error && (
        <div className="border-b border-[#FECACA] bg-[#FEF2F2] px-4 py-1.5 text-xs text-[#B91C1C]">
          {error}
        </div>
      )}

      {!state ? (
        <div className="flex flex-1 items-center justify-center p-8 text-sm text-[#6B7280]">
          Create or launch a mission in the <strong className="mx-1">Missions</strong> tab to inspect it in Live Mission Control.
        </div>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-12">
          {/* LEFT: Live Conversational Stream + Activity Cards + Inline Proposals + Composer */}
          <section className="flex min-h-0 flex-col border-r border-[#E8E8EC] bg-white lg:col-span-5">
            <div className="flex items-center justify-between border-b border-[#E8E8EC] px-3 py-2 text-xs">
              <span className="font-semibold text-[#111827]">
                Conversation & Activity Cards ({state.messages.length} msgs · {state.activity_cards.length} cards)
              </span>
              <span className="font-mono text-[10px] text-[#64748B]">
                Budget {state.mission.budget_used}/{state.mission.constraints.budget_limit}
              </span>
            </div>

            <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
              {/* Inline pending specialist proposals */}
              {state.pending_proposals.map((p) => (
                <div
                  key={p.proposal_id}
                  className="rounded-lg border border-[#FDBA74] bg-[#FFF7ED] p-3 text-xs shadow-2xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1 font-semibold text-[#C2410C]">
                      <Bot className="h-3.5 w-3.5" />
                      Pending Specialist Proposal: {p.display_name} (@{p.handle})
                    </span>
                    <span className="font-mono text-[10px] text-[#9A3412]">
                      est. {p.estimated_cost} · TTL {p.ttl_minutes}m
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#7C2D12]">{p.gap_description}</p>
                  {p.limitation_note && (
                    <p className="mt-1 rounded bg-white/70 px-2 py-1 text-[10px] text-[#9A3412]">
                      {p.limitation_note}
                    </p>
                  )}
                  {editingProposalId === p.proposal_id && (
                    <div className="mt-2 flex items-center gap-2 rounded bg-white p-2 text-[11px]">
                      <label className="flex items-center gap-1">
                        Cost
                        <input
                          type="number"
                          value={editCost}
                          onChange={(e) => setEditCost(Number(e.target.value))}
                          className="w-14 rounded border border-[#D4D4D8] px-1 py-0.5"
                        />
                      </label>
                      <label className="flex items-center gap-1">
                        TTL(m)
                        <input
                          type="number"
                          value={editTtl}
                          onChange={(e) => setEditTtl(Number(e.target.value))}
                          className="w-16 rounded border border-[#D4D4D8] px-1 py-0.5"
                        />
                      </label>
                    </div>
                  )}
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleDecideProposal(p, "approve")}
                      className="inline-flex items-center gap-1 rounded bg-[#15803D] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#166534] disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      Approve
                    </button>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleDecideProposal(p, "reject")}
                      className="inline-flex items-center gap-1 rounded bg-[#DC2626] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#B91C1C] disabled:opacity-50"
                    >
                      <XCircle className="h-3 w-3" />
                      Reject
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingProposalId(editingProposalId === p.proposal_id ? null : p.proposal_id);
                        setEditCost(p.estimated_cost);
                        setEditTtl(p.ttl_minutes);
                      }}
                      className="inline-flex items-center gap-1 rounded border border-[#FDBA74] bg-white px-2 py-1 text-[11px] font-medium text-[#9A3412]"
                    >
                      <SlidersHorizontal className="h-3 w-3" />
                      Configure
                    </button>
                  </div>
                </div>
              ))}

              {/* Messages */}
              {state.messages.map((m) => (
                <div
                  key={m.message_id}
                  className={`rounded-lg border px-3 py-2 text-xs ${
                    m.role === "user"
                      ? "ml-6 border-[#BFDBFE] bg-[#EFF6FF]"
                      : "mr-2 border-[#E2E8F0] bg-[#F8FAFC]"
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between text-[10px] text-[#64748B]">
                    <span className="font-semibold text-[#334155]">
                      #{m.seq} · {m.sender_label}
                    </span>
                    <span>{m.kind}</span>
                  </div>
                  <div className="whitespace-pre-wrap text-[#1E293B]">{m.content}</div>
                </div>
              ))}

              {/* Linked Activity Cards */}
              {state.activity_cards.length > 0 && (
                <div className="space-y-1.5 pt-2">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#64748B]">
                    Linked Activity Cards (click to focus graph/artifact)
                  </div>
                  {state.activity_cards.slice(-12).map((ev) => (
                    <button
                      key={ev.event_id}
                      type="button"
                      onClick={() => handleLinkClick(ev)}
                      className={`flex w-full items-start justify-between gap-2 rounded-md border px-2.5 py-1.5 text-left text-[11px] transition hover:shadow-xs ${
                        CARD_STYLE[ev.card_kind ?? "tool_call"] ?? CARD_STYLE.tool_call
                      }`}
                    >
                      <div>
                        <span className="mr-1.5 font-mono text-[9px] uppercase opacity-80">
                          {ev.card_kind}
                        </span>
                        <span className="font-medium">{ev.summary}</span>
                      </div>
                      <span className="shrink-0 font-mono text-[9px] opacity-75">
                        #{ev.seq} · {ev.latency_ms}ms
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {/* Changed vs Preserved tasks notice */}
              {(state.changed_task_keys.length > 0 || state.preserved_task_keys.length > 0) && (
                <div className="rounded-md border border-[#BBF7D0] bg-[#F0FDF4] p-2 text-[11px] text-[#166534]">
                  <div>
                    <strong>Changed tasks:</strong>{" "}
                    {state.changed_task_keys.length > 0 ? state.changed_task_keys.join(", ") : "none"}
                  </div>
                  <div>
                    <strong>Preserved tasks:</strong>{" "}
                    {state.preserved_task_keys.length > 0 ? state.preserved_task_keys.join(", ") : "none"}
                  </div>
                </div>
              )}
            </div>

            {/* Always-usable Composer */}
            <div className="border-t border-[#E8E8EC] bg-[#FAFAFA] p-2.5">
              <div className="mb-1.5 flex flex-wrap gap-1">
                {QUICK_FOLLOW_UPS.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleFollowUp(chip)}
                    className="rounded-full border border-[#D4D4D8] bg-white px-2 py-0.5 text-[10px] font-medium text-[#334155] hover:border-[#EA4B35] hover:text-[#EA4B35]"
                  >
                    {chip}
                  </button>
                ))}
              </div>
              <form
                className="flex gap-1.5"
                onSubmit={(e) => {
                  e.preventDefault();
                  void handleFollowUp();
                }}
              >
                <input
                  value={composer}
                  onChange={(e) => setComposer(e.target.value)}
                  placeholder="Send follow-up control (always usable during work)..."
                  className="flex-1 rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5 text-xs outline-none focus:border-[#EA4B35]"
                />
                <button
                  type="submit"
                  disabled={isBusy || !composer.trim()}
                  className="inline-flex items-center gap-1 rounded-md bg-[#EA4B35] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#D43D28] disabled:opacity-50"
                >
                  <Send className="h-3 w-3" />
                  Send
                </button>
              </form>
            </div>
          </section>

          {/* RIGHT: Live Graph | Timeline | Artifacts | Interventions */}
          <section className="flex min-h-0 flex-col bg-[#F8F9FA] lg:col-span-7">
            <div className="flex items-center gap-1 border-b border-[#E8E8EC] bg-white px-3 py-1.5">
              {(
                [
                  { id: "graph", label: "Live Graph", icon: GitBranch },
                  { id: "timeline", label: `Timeline (${timelineToRender.length})`, icon: Clock },
                  { id: "artifacts", label: `Artifacts (${state.artifacts.length})`, icon: FileText },
                  { id: "interventions", label: `Interventions (${state.interventions.length})`, icon: ShieldAlert },
                ] as const
              ).map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setRightTab(id)}
                  className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium ${
                    rightTab === id
                      ? "bg-[#111827] text-white"
                      : "text-[#475569] hover:bg-[#F1F5F9]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-y-auto p-3">
              {/* LIVE GRAPH TAB */}
              {rightTab === "graph" && (
                <div className="space-y-3">
                  <div className="overflow-x-auto rounded-lg border border-[#E2E8F0] bg-white p-2">
                    <svg
                      width={layout.width}
                      height={layout.height}
                      viewBox={`0 0 ${layout.width} ${layout.height}`}
                      className="mx-auto block"
                    >
                      {state.graph.edges.map((e) => {
                        const s = posMap.get(e.source);
                        const t = posMap.get(e.target);
                        if (!s || !t) return null;
                        return (
                          <g key={e.id}>
                            <line
                              x1={s.x}
                              y1={s.y + 22}
                              x2={t.x}
                              y2={t.y - 22}
                              stroke={e.edge_type === "depends_on" ? "#64748B" : "#CBD5E1"}
                              strokeWidth={e.edge_type === "depends_on" ? 1.8 : 1.3}
                              strokeDasharray={e.edge_type === "proposes" ? "4 3" : undefined}
                            />
                            <text
                              x={(s.x + t.x) / 2}
                              y={(s.y + t.y) / 2}
                              textAnchor="middle"
                              fontSize="9"
                              fill="#64748B"
                            >
                              {e.label}
                            </text>
                          </g>
                        );
                      })}
                      {layout.nodes.map((n) => {
                        const isHi = highlightedId === n.id;
                        const fill = NODE_STATUS_FILL[n.status] ?? "#F8FAFC";
                        const stroke = isHi ? "#EA4B35" : NODE_STATUS_STROKE[n.status] ?? "#94A3B8";
                        return (
                          <g
                            key={n.id}
                            transform={`translate(${n.x - 76}, ${n.y - 24})`}
                            onClick={() => setHighlightedId(n.id)}
                            className="cursor-pointer"
                          >
                            <rect
                              width="152"
                              height="48"
                              rx="8"
                              fill={fill}
                              stroke={stroke}
                              strokeWidth={isHi ? 2.5 : 1.4}
                            />
                            <text x="10" y="18" fontSize="10.5" fontWeight="600" fill="#111827">
                              {n.label.slice(0, 22)}
                            </text>
                            <text x="10" y="33" fontSize="9" fill="#475569">
                              {n.subtitle.slice(0, 26)}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  </div>
                </div>
              )}

              {/* TIMELINE TAB */}
              {rightTab === "timeline" && (
                <div className="space-y-1.5">
                  {timelineToRender.map((ev) => (
                    <div
                      key={ev.event_id}
                      className={`rounded-md border bg-white px-3 py-2 text-xs ${
                        highlightedId === ev.event_id ? "border-[#EA4B35]" : "border-[#E2E8F0]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px] text-[#64748B]">
                        <span className="font-mono font-semibold text-[#334155]">
                          #{ev.seq} · {ev.event_type} · {ev.actor}
                        </span>
                        <span className="font-mono">
                          {ev.source_mode} · +{ev.latency_ms}ms · total {ev.elapsed_ms}ms
                        </span>
                      </div>
                      <div className="mt-0.5 text-[#1E293B]">{ev.summary}</div>
                    </div>
                  ))}
                </div>
              )}

              {/* ARTIFACTS TAB */}
              {rightTab === "artifacts" && selectedArtifact && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-white p-2.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {state.artifacts.map((art) => (
                        <button
                          key={art.artifact_id}
                          type="button"
                          onClick={() => setSelectedArtifactId(art.artifact_id)}
                          className={`rounded-md border px-2 py-1 text-xs font-medium ${
                            selectedArtifact.artifact_id === art.artifact_id
                              ? "border-[#111827] bg-[#111827] text-white"
                              : "border-[#D4D4D8] bg-white text-[#334155]"
                          }`}
                        >
                          v{art.version} ({art.acceptance_status})
                        </button>
                      ))}
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() =>
                          void missionControlApi
                            .snapshotArtifact(selectedMissionId)
                            .then(() => loadState(selectedMissionId))
                        }
                        className="inline-flex items-center gap-1 rounded-md border border-[#D4D4D8] bg-[#F8FAFC] px-2 py-1 text-xs font-medium text-[#334155]"
                      >
                        <Plus className="h-3 w-3" />
                        Snapshot
                      </button>
                    </div>
                    <div className="flex items-center gap-1">
                      {(["markdown", "json", "csv"] as const).map((fmt) => (
                        <a
                          key={fmt}
                          href={missionControlApi.downloadArtifactUrl(
                            selectedMissionId,
                            selectedArtifact.artifact_id,
                            fmt,
                          )}
                          className="inline-flex items-center gap-1 rounded border border-[#D4D4D8] bg-white px-2 py-1 text-[11px] font-medium text-[#334155] hover:bg-[#F8FAFC]"
                        >
                          <Download className="h-3 w-3" />
                          {fmt.toUpperCase()}
                        </a>
                      ))}
                    </div>
                  </div>

                  {/* Metadata */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3 text-xs">
                    <div className="font-semibold text-[#111827]">{selectedArtifact.title}</div>
                    <div className="mt-1 grid grid-cols-2 gap-2 text-[11px] text-[#475569]">
                      <div>
                        <strong>Authors:</strong> {selectedArtifact.authors.join(", ")}
                      </div>
                      <div>
                        <strong>Acceptance:</strong> {selectedArtifact.acceptance_status}
                      </div>
                      <div>
                        <strong>Sources:</strong> {selectedArtifact.sources.length}
                      </div>
                      <div className="font-mono text-[10px]">
                        sha256: {selectedArtifact.sha256.slice(0, 16)}
                      </div>
                    </div>
                  </div>

                  {/* Selectable / Recomputable findings */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                    <div className="mb-2 text-xs font-semibold text-[#111827]">
                      Findings & Recompute
                    </div>
                    <div className="space-y-1.5">
                      {selectedArtifact.findings.map((f) => (
                        <div
                          key={f.finding_id}
                          className={`flex items-center justify-between gap-2 rounded-md border px-2.5 py-2 text-xs ${
                            selectedFindingId === f.finding_id
                              ? "border-[#EA4B35] bg-[#FFF7ED]"
                              : "border-[#E2E8F0] bg-[#F8FAFC]"
                          }`}
                        >
                          <div>
                            <div className="font-medium text-[#111827]">
                              {f.label}: <span className="font-mono">{String(f.value)} {f.unit}</span>
                            </div>
                            <div className="text-[10px] text-[#64748B]">
                              source: {f.source_ref} · status: {f.recompute_status}
                              {f.recompute_note ? ` — ${f.recompute_note}` : ""}
                            </div>
                          </div>
                          {f.recomputable && (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() =>
                                void handleRecomputeFinding(selectedArtifact.artifact_id, f.finding_id)
                              }
                              className="inline-flex shrink-0 items-center gap-1 rounded border border-[#15803D] bg-white px-2 py-1 text-[11px] font-medium text-[#15803D] hover:bg-[#F0FDF4]"
                            >
                              <ShieldCheck className="h-3 w-3" />
                              Recompute
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Raw Artifact Content */}
                  <pre className="max-h-60 overflow-auto rounded-lg border border-[#E2E8F0] bg-[#0F172A] p-3 text-[11px] text-[#E2E8F0]">
                    {selectedArtifact.content}
                  </pre>
                </div>
              )}

              {/* INTERVENTIONS TAB */}
              {rightTab === "interventions" && (
                <div className="space-y-3">
                  {/* Operation mode */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                    <div className="mb-2 text-xs font-semibold">Operation Mode</div>
                    <div className="flex flex-wrap gap-1.5">
                      {OPERATION_MODES.map((m) => (
                        <button
                          key={m.id}
                          type="button"
                          disabled={isBusy}
                          onClick={() =>
                            void handleIntervention({
                              intervention_type: "set_operation_mode",
                              operation_mode: m.id,
                            })
                          }
                          className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                            state.operation_mode === m.id
                              ? "border-[#EA4B35] bg-[#EA4B35] text-white"
                              : "border-[#D4D4D8] bg-white text-[#334155]"
                          }`}
                        >
                          {m.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Lifecycle controls */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                    <div className="mb-2 text-xs font-semibold">Execution & Guard Controls</div>
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleIntervention({ intervention_type: "pause" })}
                        className="inline-flex items-center gap-1 rounded border border-[#D97706] bg-[#FFFBEB] px-2.5 py-1 text-xs font-medium text-[#B45309]"
                      >
                        <Pause className="h-3 w-3" /> Pause
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleIntervention({ intervention_type: "resume" })}
                        className="inline-flex items-center gap-1 rounded border border-[#15803D] bg-[#F0FDF4] px-2.5 py-1 text-xs font-medium text-[#15803D]"
                      >
                        <Play className="h-3 w-3" /> Resume
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleIntervention({ intervention_type: "stop" })}
                        className="inline-flex items-center gap-1 rounded border border-[#DC2626] bg-[#FEF2F2] px-2.5 py-1 text-xs font-medium text-[#B91C1C]"
                      >
                        <Square className="h-3 w-3" /> Stop & Freeze
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleLateReplyTest()}
                        className="inline-flex items-center gap-1 rounded border border-[#64748B] bg-white px-2.5 py-1 text-xs font-medium text-[#334155]"
                      >
                        <AlertTriangle className="h-3 w-3" /> Test Late Reply
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleRestartCheck()}
                        className="inline-flex items-center gap-1 rounded border border-[#2563EB] bg-[#EFF6FF] px-2.5 py-1 text-xs font-medium text-[#1D4ED8]"
                      >
                        <RefreshCw className="h-3 w-3" /> Check Restart Idempotency
                      </button>
                    </div>
                    {restartReport && (
                      <div className="mt-2 rounded border border-[#BBF7D0] bg-[#F0FDF4] p-2 text-[11px] text-[#166534]">
                        {restartReport.note} (msgs: {restartReport.message_count}, dupes:{" "}
                        {restartReport.duplicate_message_seqs}, implicit restart:{" "}
                        {String(restartReport.implicit_restart_triggered)})
                      </div>
                    )}
                  </div>

                  {/* Budget & Evidence */}
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                      <div className="mb-1.5 text-xs font-semibold">Adjust Budget</div>
                      <div className="flex gap-1.5">
                        <input
                          type="number"
                          value={budgetInput}
                          onChange={(e) => setBudgetInput(Number(e.target.value))}
                          className="w-24 rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                        />
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() =>
                            void handleIntervention({
                              intervention_type: "adjust_budget",
                              budget_limit: budgetInput,
                            })
                          }
                          className="rounded bg-[#111827] px-2.5 py-1 text-xs font-medium text-white"
                        >
                          Update
                        </button>
                      </div>
                    </div>

                    <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                      <div className="mb-1.5 text-xs font-semibold">Add Evidence</div>
                      <input
                        value={evidenceName}
                        onChange={(e) => setEvidenceName(e.target.value)}
                        className="mb-1.5 w-full rounded border border-[#D4D4D8] px-2 py-1 text-xs"
                      />
                      <textarea
                        rows={2}
                        value={evidenceContent}
                        onChange={(e) => setEvidenceContent(e.target.value)}
                        className="mb-1.5 w-full rounded border border-[#D4D4D8] px-2 py-1 font-mono text-[10px]"
                      />
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() =>
                          void handleIntervention({
                            intervention_type: "add_evidence",
                            evidence_filename: evidenceName,
                            evidence_content: evidenceContent,
                          })
                        }
                        className="rounded bg-[#111827] px-2.5 py-1 text-xs font-medium text-white"
                      >
                        Attach Evidence
                      </button>
                    </div>
                  </div>

                  {/* Per-assignment Revoke / Replace */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                    <div className="mb-2 text-xs font-semibold">Agent Revoke & Replace</div>
                    <div className="space-y-1.5">
                      {state.assignments.map((a) => (
                        <div
                          key={a.assignment_id}
                          className="flex items-center justify-between rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs"
                        >
                          <div>
                            <span className="font-semibold">{a.task_key}</span>{" "}
                            <span className="text-[#64748B]">
                              ({a.assigned_handle ?? "unassigned"} · {a.status})
                            </span>
                          </div>
                          <div className="flex gap-1">
                            {a.assigned_agent_id && (
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() =>
                                  void handleIntervention({
                                    intervention_type: "revoke_agent",
                                    target_id: a.assigned_agent_id,
                                  })
                                }
                                className="inline-flex items-center gap-1 rounded border border-[#FECACA] bg-white px-2 py-0.5 text-[10px] font-medium text-[#B91C1C]"
                              >
                                <UserX className="h-3 w-3" /> Revoke
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() =>
                                void handleIntervention({
                                  intervention_type: "replace_agent",
                                  target_id: a.assignment_id,
                                })
                              }
                              className="rounded border border-[#D4D4D8] bg-white px-2 py-0.5 text-[10px] font-medium text-[#334155]"
                            >
                              Replace
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Intervention audit log */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                    <div className="mb-2 text-xs font-semibold">Recorded Interventions</div>
                    <div className="space-y-1">
                      {state.interventions.length === 0 && (
                        <div className="text-[11px] text-[#64748B]">No interventions recorded yet.</div>
                      )}
                      {state.interventions.map((item) => (
                        <div
                          key={item.intervention_id}
                          className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-[11px]"
                        >
                          <span className="font-mono font-semibold text-[#111827]">
                            {item.intervention_type}
                          </span>{" "}
                          by {item.actor}: {item.reason}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
