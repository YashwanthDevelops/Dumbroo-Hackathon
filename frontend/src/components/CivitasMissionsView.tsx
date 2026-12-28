import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  FileText,
  MessageSquare,
  Paperclip,
  Play,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Square,
  Users,
  XCircle,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";
import { useOpenbotsStore } from "../store/useOpenbotsStore";
import type {
  AssignmentRecord,
  MissionDetail,
  MissionRecord,
  SpecialistProposal,
} from "../types/civitas";

type InspectorPane = "assignments" | "inbox" | "specialists";

const STATUS_BADGE: Record<string, string> = {
  draft: "border-[#CBD5E1] bg-[#F8FAFC] text-[#334155]",
  needs_clarification: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
  running: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]",
  awaiting_approval: "border-[#FDBA74] bg-[#FFF7ED] text-[#C2410C]",
  paused: "border-[#E2E8F0] bg-[#F1F5F9] text-[#475569]",
  completed: "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]",
  stopped: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
  failed: "border-[#FCA5A5] bg-[#FEF2F2] text-[#991B1B]",
  reviewed: "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]",
  invalidated: "border-[#E2E8F0] bg-[#F8FAFC] text-[#94A3B8] line-through",
  blocked: "border-[#FED7AA] bg-[#FFF7ED] text-[#C2410C]",
  pending: "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569]",
  refused: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
  approved: "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]",
  rejected: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
};

export function CivitasMissionsView() {
  const { activeWorkspaceId, refreshAgents } = useCivitasStore();
  const { activeMissionDetail } = useOpenbotsStore();
  const [missions, setMissions] = useState<MissionRecord[]>([]);
  const [detail, setDetail] = useState<MissionDetail | null>(activeMissionDetail);
  const [inspector, setInspector] = useState<InspectorPane>("assignments");
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Composer state for new mission
  const [creating, setCreating] = useState(!activeMissionDetail);

  useEffect(() => {
    if (activeMissionDetail) {
      setDetail(activeMissionDetail);
      setCreating(false);
    }
  }, [activeMissionDetail]);
  const [inputMode, setInputMode] = useState<"chat" | "structured">("chat");
  const [objective, setObjective] = useState("");
  const [budgetLimit, setBudgetLimit] = useState(40);
  const [maxParticipants, setMaxParticipants] = useState(6);
  const [timeScope, setTimeScope] = useState("");
  const [deadline, setDeadline] = useState("");
  const [executionMode, setExecutionMode] = useState<"keyless" | "model">("keyless");
  const [attachName, setAttachName] = useState("attendance_fictional.csv");
  const [attachContent, setAttachContent] = useState(
    "campus,month,attendance_pct\nOakridge,August,95\nCedar,August,91\nOakridge,September,94\nCedar,September,81\n",
  );
  const [includeAttachment, setIncludeAttachment] = useState(false);

  // Follow-up chat state
  const [followUp, setFollowUp] = useState("");

  // Proposal configure state
  const [editingProposalId, setEditingProposalId] = useState<string | null>(null);
  const [editCost, setEditCost] = useState<number>(6);
  const [editTtl, setEditTtl] = useState<number>(60);
  const [editOwner, setEditOwner] = useState<string>("");
  const [editMaxTasks, setEditMaxTasks] = useState<number>(2);
  const [editTools, setEditTools] = useState<string>("");

  const loadMissions = useCallback(
    async (selectId?: string) => {
      try {
        const list = await civitasApi.listMissions(activeWorkspaceId);
        setMissions(list);
        const targetId = selectId;
        if (targetId && list.some((m) => m.mission_id === targetId)) {
          const d = await civitasApi.getMission(targetId);
          setDetail(d);
        } else if (!targetId) {
          setDetail(null);
          setCreating(true);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    },
    [activeWorkspaceId],
  );

  useEffect(() => {
    void loadMissions();
  }, [loadMissions]);

  const handleCreateMission = async () => {
    if (isBusy || !objective.trim()) return;
    setIsBusy(true);
    setError(null);
    try {
      const created = await civitasApi.createMission({
        workspace_id: activeWorkspaceId,
        objective: objective.trim(),
        input_mode: inputMode,
        execution_mode: executionMode,
        constraints: {
          budget_limit: budgetLimit,
          max_participants: maxParticipants,
          time_scope: timeScope.trim() || null,
          deadline: deadline.trim() || null,
          require_independent_review: true,
        },
        attachments:
          includeAttachment && attachName.trim() && attachContent.trim()
            ? [
                {
                  filename: attachName.trim(),
                  content_type: attachName.endsWith(".csv")
                    ? "text/csv"
                    : "text/plain",
                  content: attachContent,
                },
              ]
            : [],
      });
      setDetail(created);
      setInspector("assignments");
      setCreating(false);
      setObjective("");
      setIncludeAttachment(false);
      setTimeScope("");
      setDeadline("");
      if (inputMode === "chat" && created.mission.status === "draft") {
        const result = await civitasApi.launchMission(created.mission.mission_id);
        setDetail(result);
        await refreshAgents();
      }
      await loadMissions(created.mission.mission_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleSwitchToKeyless = async () => {
    if (!detail) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await civitasApi.switchMissionMode(
        detail.mission.mission_id,
        { execution_mode: "keyless", auto_launch: true },
      );
      setDetail(updated);
      await loadMissions(updated.mission.mission_id);
      await refreshAgents();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleLaunch = async () => {
    if (!detail) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await civitasApi.launchMission(detail.mission.mission_id);
      setDetail(updated);
      await loadMissions(updated.mission.mission_id);
      await refreshAgents();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleStop = async () => {
    if (!detail) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await civitasApi.stopMission(detail.mission.mission_id);
      setDetail(updated);
      await loadMissions(updated.mission.mission_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleRecover = async () => {
    if (!detail) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await civitasApi.recoverMission(detail.mission.mission_id);
      setDetail(updated);
      await loadMissions(updated.mission.mission_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleFollowUp = async () => {
    if (!detail || !followUp.trim()) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await civitasApi.followUpMission(
        detail.mission.mission_id,
        { message: followUp.trim(), execute_immediately: true },
      );
      setDetail(updated);
      setFollowUp("");
      await loadMissions(updated.mission.mission_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleProposalDecision = async (
    proposal: SpecialistProposal,
    decision: "approve" | "reject",
  ) => {
    if (!detail) return;
    setIsBusy(true);
    setError(null);
    try {
      if (editingProposalId === proposal.proposal_id && decision === "approve") {
        await civitasApi.configureProposal(
          detail.mission.mission_id,
          proposal.proposal_id,
          {
            estimated_cost: editCost,
            ttl_minutes: editTtl,
            agent_owner: editOwner || proposal.agent_owner,
            max_tasks: editMaxTasks,
            authorized_tools: editTools
              .split(",")
              .map((t) => t.trim())
              .filter(Boolean),
          },
        );
      }
      const updated = await civitasApi.decideProposal(
        detail.mission.mission_id,
        proposal.proposal_id,
        { decision, idempotency_key: `${proposal.proposal_id}-${decision}` },
      );
      setEditingProposalId(null);
      setDetail(updated);
      await loadMissions(updated.mission.mission_id);
      await refreshAgents();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handlePromote = async (agentId: string) => {
    if (!detail) return;
    setIsBusy(true);
    setError(null);
    try {
      await civitasApi.promoteSpecialist(
        detail.mission.mission_id,
        agentId,
        "Promoted from mission thread",
      );
      const updated = await civitasApi.getMission(detail.mission.mission_id);
      setDetail(updated);
      await refreshAgents();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  const handleRefuse = async (asg: AssignmentRecord) => {
    if (!detail || !asg.assigned_agent_id) return;
    setIsBusy(true);
    setError(null);
    try {
      const updated = await civitasApi.refuseAssignment(
        detail.mission.mission_id,
        asg.assignment_id,
        {
          agent_id: asg.assigned_agent_id,
          reason: "Operator-simulated refusal for reassignment check",
          auto_reassign: true,
        },
      );
      setDetail(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden bg-[#F8FAFC]">
      {/* Left sidebar: Mission threads */}
      <aside className="flex w-44 lg:w-64 shrink-0 flex-col border-r border-[#E2E8F0] bg-white">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-3 py-2.5">
          <div>
            <div className="text-xs font-semibold text-[#0F172A]">Missions</div>
            <div className="text-[10px] text-[#64748B]">
              Resumable chat threads
            </div>
          </div>
          <button
            type="button"
            disabled={isBusy} onClick={() => { setCreating(true); setError(null); }}
            className="inline-flex items-center gap-1 rounded-md bg-[#1D4ED8] px-2 py-1 text-[11px] font-medium text-white hover:bg-[#1E40AF]"
          >
            <Plus className="h-3 w-3" />
            New
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
          {missions.length === 0 && (
            <div className="rounded-lg border border-dashed border-[#CBD5E1] p-3 text-center text-[11px] text-[#64748B]">
              No missions yet in this workspace.
            </div>
          )}
          {missions.map((m) => {
            const active = !creating && detail?.mission.mission_id === m.mission_id;
            return (
              <button
                key={m.mission_id} disabled={isBusy}
                type="button"
                onClick={() => {
                  setCreating(false);
                  void loadMissions(m.mission_id);
                }}
                className={`w-full rounded-lg border p-2.5 text-left transition ${
                  active
                    ? "border-[#1D4ED8] bg-[#EFF6FF]"
                    : "border-[#E2E8F0] bg-white hover:bg-[#F8FAFC]"
                }`}
              >
                <div className="truncate text-xs font-medium text-[#0F172A]">
                  {m.title}
                </div>
                <div className="mt-1 flex items-center justify-between gap-1">
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[9px] font-medium ${
                      STATUS_BADGE[m.status] ?? STATUS_BADGE.draft
                    }`}
                  >
                    {m.status.replace("_", " ")}
                  </span>
                  <span className="font-mono text-[10px] text-[#64748B]">
                    v{m.plan_version}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </aside>

      {/* Center: New Mission Composer OR Persistent Chat Thread */}
      <main className="flex min-w-0 flex-1 flex-col">
        {error && (
          <div className="flex items-center gap-2 border-b border-[#FECACA] bg-[#FEF2F2] px-4 py-1.5 text-xs text-[#B91C1C]">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {creating || !detail ? (
          <div className="flex-1 overflow-y-auto p-6">
            <div className="mx-auto max-w-2xl space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs">
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-widest text-blue-700">Civitas / Local agents</p>
                <h1 className="text-2xl font-semibold tracking-tight text-slate-900">What should the agents work on?</h1>
                <p className="mt-2 text-sm text-slate-600">
                  Ask about fictional attendance, route planning or source provenance.
                  Agents use local tools and request approval for missing specialists.
                </p>
              </div>
              <textarea
                aria-label="Mission objective"
                value={objective}
                onChange={e => setObjective(e.target.value)}
                onKeyDown={e => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    void handleCreateMission();
                  }
                }}
                disabled={isBusy}
                rows={4}
                className="w-full rounded-lg border border-slate-300 p-3 text-sm focus:border-blue-600 focus:outline-none"
                placeholder="Analyze September attendance and check the school bus route."
              />
              <div className="flex flex-wrap gap-2">
                {["Analyze September attendance and check the school bus route.", "Trace the provenance of mirrored corridor reports today."].map(example =>
                  <button key={example} type="button" onClick={() => setObjective(example)}
                    className="rounded-lg border border-slate-200 px-3 py-2 text-left text-xs text-slate-600 hover:bg-blue-50">{example}</button>
                )}
              </div>
              <p className="text-xs text-slate-500">
                {includeAttachment ? "Using your attached fictional data." : "Uses built-in fictional examples, including September attendance."}
                {" "}Enter to submit, Shift+Enter for a new line.
              </p>
              <details className="space-y-3">
                <summary className="cursor-pointer text-sm font-medium text-slate-700">Data, scope, deadline, budget and mode</summary>
              <div className="grid gap-3 sm:grid-cols-4">
                <div>
                  <label className="block text-[11px] font-medium text-[#334155]">
                    Time Scope
                  </label>
                  <input
                    value={timeScope}
                    onChange={(e) => setTimeScope(e.target.value)}
                    className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
                    placeholder="September"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-[#334155]">
                    Deadline
                  </label>
                  <input
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                    className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
                    placeholder="08:30"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-[#334155]">
                    Budget Limit
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={500}
                    value={budgetLimit}
                    onChange={(e) => setBudgetLimit(Number(e.target.value))}
                    className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-[#334155]">
                    Max Participants
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={maxParticipants}
                    onChange={(e) => setMaxParticipants(Number(e.target.value))}
                    className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-xs text-[#334155]">
                <span className="font-medium">Interpretation Mode:</span>
                <label className="flex items-center gap-1.5">
                  <input
                    type="radio"
                    name="execution-mode"
                    checked={executionMode === "keyless"}
                    onChange={() => setExecutionMode("keyless")}
                  />
                  Keyless deterministic
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="radio"
                    name="execution-mode"
                    checked={executionMode === "model"}
                    onChange={() => setExecutionMode("model")}
                  />
                  Configured model
                </label>
              </div>

              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <label className="flex items-center gap-2 text-xs font-medium text-[#334155]">
                  <input
                    type="checkbox"
                    checked={includeAttachment}
                    onChange={(e) => setIncludeAttachment(e.target.checked)}
                  />
                  <Paperclip className="h-3.5 w-3.5 text-[#64748B]" />
                  Attach fictional input dataset
                </label>
                {includeAttachment && (
                  <div className="mt-2 space-y-2">
                    <input
                      value={attachName}
                      onChange={(e) => setAttachName(e.target.value)}
                      className="w-full rounded border border-[#CBD5E1] bg-white px-2 py-1 text-xs"
                    />
                    <textarea
                      value={attachContent}
                      onChange={(e) => setAttachContent(e.target.value)}
                      rows={4}
                      className="w-full rounded border border-[#CBD5E1] bg-white p-2 font-mono text-[11px]"
                    />
                  </div>
                )}
              </div>

              </details>
              <div className="flex items-center justify-end gap-2">
                <label className="mr-auto flex items-center gap-2 text-xs text-slate-600">
                  <input type="checkbox" checked={inputMode === "structured"}
                    onChange={e => setInputMode(e.target.checked ? "structured" : "chat")} />
                  Preview plan before launch
                </label>
                {detail && (
                  <button
                    type="button"
                    onClick={() => setCreating(false)}
                    className="rounded-md border border-[#E2E8F0] px-3 py-1.5 text-xs font-medium text-[#475569]"
                  >
                    Cancel
                  </button>
                )}
                <button
                  type="button"
                  disabled={isBusy || !objective.trim()}
                  onClick={() => void handleCreateMission()}
                  className="inline-flex items-center gap-1.5 rounded-md bg-[#1D4ED8] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF] disabled:opacity-50"
                >
                  <MessageSquare className="h-3.5 w-3.5" />
                  {isBusy ? "Working?" : inputMode === "chat" ? "Send mission" : "Preview plan"}
                </button>
              </div>
            </div>
          </div>
        ) : (
          <>
            {/* Thread header */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] bg-white px-4 py-2.5">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h2 className="truncate text-sm font-semibold text-[#0F172A]">
                    {detail.mission.title}
                  </h2>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                      STATUS_BADGE[detail.mission.status] ?? STATUS_BADGE.draft
                    }`}
                  >
                    {detail.mission.status.replace("_", " ")}
                  </span>
                  <span className="font-mono text-[10px] text-[#64748B]">
                    plan v{detail.mission.plan_version} · budget{" "}
                    {detail.mission.budget_used}
                    {(detail.mission.budget_reserved ?? 0) > 0
                      ? ` (+${detail.mission.budget_reserved} reserved)`
                      : ""}
                    /{detail.mission.constraints.budget_limit}
                  </span>
                  <span className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 font-mono text-[10px] text-[#475569]">
                    {detail.mission.interpretation_mode === "model_backed"
                      ? `model: ${detail.mission.interpretation_provider || "live"}`
                      : detail.mission.interpretation_mode === "model_failed"
                        ? "model failed"
                        : "keyless deterministic"}
                  </span>
                </div>
                <div className="mt-0.5 text-[11px] text-[#64748B]">
                  Scope: {detail.mission.constraints.time_scope || "All"}
                  {detail.mission.constraints.deadline
                    ? ` · Deadline: ${detail.mission.constraints.deadline}`
                    : ""}{" "}
                  · Checkpoint seq #{detail.mission.last_checkpoint_seq} ·{" "}
                  {detail.attachments.length} attachment(s)
                </div>
                {detail.mission.requires_mode_switch_confirmation && (
                  <div className="mt-2 flex flex-wrap items-center gap-2 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1.5 text-xs text-[#92400E]">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    <span>
                      Model interpretation failed ({detail.mission.interpretation_error || "provider unavailable"}).
                      No silent fallback occurred.
                    </span>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleSwitchToKeyless()}
                      className="rounded bg-[#1D4ED8] px-2 py-0.5 text-[11px] font-medium text-white hover:bg-[#1E40AF] disabled:opacity-50"
                    >
                      Switch to Keyless Mode
                    </button>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-1.5">
                {detail.mission.status === "draft" && (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleLaunch()}
                    className="inline-flex items-center gap-1 rounded-md bg-[#15803D] px-2.5 py-1 text-xs font-medium text-white hover:bg-[#166534] disabled:opacity-50"
                  >
                    <Play className="h-3 w-3" />
                    Launch
                  </button>
                )}
                {(detail.mission.status === "paused" ||
                  detail.mission.status === "awaiting_approval") && (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void handleRecover()}
                    className="inline-flex items-center gap-1 rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Recover
                  </button>
                )}
                {!["stopped", "completed", "failed"].includes(detail.mission.status) && (
                  <button
                    type="button"
                    onClick={() => void handleStop()}
                    className="inline-flex items-center gap-1 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1 text-xs font-medium text-[#B91C1C] hover:bg-[#FEE2E2]"
                  >
                    <Square className="h-3 w-3 fill-current" />
                    Stop
                  </button>
                )}
              </div>
            </div>

            {isBusy && <div role="status" className="bg-blue-50 px-4 py-2 text-xs text-blue-800">
              Waiting for the mission coordinator...
            </div>}
            {/* Messages & inline specialist proposal cards */}
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {detail.attachments.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {detail.attachments.map((att) => (
                    <span
                      key={att.attachment_id}
                      className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-white px-2 py-0.5 text-[10px] text-[#475569]"
                    >
                      <FileText className="h-3 w-3 text-[#64748B]" />
                      {att.filename} ({att.size_bytes}B · {att.sha256.slice(0, 6)})
                    </span>
                  ))}
                </div>
              )}

              {detail.messages.map((msg) => (
                <div
                  key={msg.message_id}
                  className={`rounded-lg border p-3 text-xs ${
                    msg.role === "user"
                      ? "ml-8 border-[#BFDBFE] bg-[#EFF6FF]"
                      : msg.kind === "clarification"
                        ? "border-[#FDE68A] bg-[#FFFBEB]"
                        : msg.kind === "result"
                          ? "border-[#BBF7D0] bg-[#F0FDF4]"
                          : "mr-8 border-[#E2E8F0] bg-white"
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between text-[10px] text-[#64748B]">
                    <span className="font-semibold text-[#334155]">
                      {msg.sender_label} · {msg.kind}
                    </span>
                    <span className="font-mono">#{msg.seq}</span>
                  </div>
                  <div className="whitespace-pre-wrap leading-relaxed text-[#0F172A]">
                    {msg.content}
                  </div>
                </div>
              ))}

              {/* Specialist Proposals */}
              {detail.proposals.map((prop) => {
                const isEditing = editingProposalId === prop.proposal_id;
                return (
                  <div
                    key={prop.proposal_id}
                    className="rounded-xl border border-[#FDBA74] bg-[#FFF7ED] p-3.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 font-semibold text-[#9A3412]">
                        <Bot className="h-4 w-4" />
                        Specialist Proposal: @{prop.handle}
                      </div>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                          STATUS_BADGE[prop.status] ?? STATUS_BADGE.pending
                        }`}
                      >
                        {prop.status}
                      </span>
                    </div>
                    <p className="mt-1 text-[#7C2D12]">{prop.gap_description}</p>
                    <div className="mt-2 grid gap-1.5 text-[11px] text-[#431407] sm:grid-cols-2">
                      <div>
                        <strong>Role:</strong> {prop.role}
                      </div>
                      <div>
                        <strong>Owner:</strong> {prop.agent_owner}
                      </div>
                      <div>
                        <strong>Model:</strong> {prop.model_preference}
                      </div>
                      <div>
                        <strong>Cost / Expiry:</strong> {prop.estimated_cost}{" "}
                        units · {prop.ttl_minutes}m · max {prop.max_tasks} tasks
                      </div>
                      <div className="sm:col-span-2">
                        <strong>Authorized tools:</strong>{" "}
                        {prop.authorized_tools.join(", ") || "none"}
                      </div>
                      {prop.limitation_note && (
                        <div className="sm:col-span-2 rounded border border-[#FECACA] bg-[#FEF2F2] p-2 text-[#991B1B]">
                          <strong>Limitation:</strong> {prop.limitation_note}
                        </div>
                      )}
                    </div>

                    {isEditing && (
                      <div className="mt-2.5 grid gap-2 rounded-lg border border-[#FED7AA] bg-white p-2.5 sm:grid-cols-3">
                        <label className="text-[10px] text-[#475569]">
                          Cost (fictional)
                          <input
                            type="number"
                            value={editCost}
                            onChange={(e) => setEditCost(Number(e.target.value))}
                            className="mt-0.5 w-full rounded border border-[#CBD5E1] px-1.5 py-1 text-xs"
                          />
                        </label>
                        <label className="text-[10px] text-[#475569]">
                          Expiry (min)
                          <input
                            type="number"
                            value={editTtl}
                            onChange={(e) => setEditTtl(Number(e.target.value))}
                            className="mt-0.5 w-full rounded border border-[#CBD5E1] px-1.5 py-1 text-xs"
                          />
                        </label>
                        <label className="text-[10px] text-[#475569]">
                          Task Cap
                          <input
                            type="number"
                            min={1}
                            value={editMaxTasks}
                            onChange={(e) => setEditMaxTasks(Number(e.target.value))}
                            className="mt-0.5 w-full rounded border border-[#CBD5E1] px-1.5 py-1 text-xs"
                          />
                        </label>
                        <label className="text-[10px] text-[#475569]">
                          Owner
                          <input
                            value={editOwner}
                            onChange={(e) => setEditOwner(e.target.value)}
                            className="mt-0.5 w-full rounded border border-[#CBD5E1] px-1.5 py-1 text-xs"
                          />
                        </label>
                        <label className="text-[10px] text-[#475569] sm:col-span-2">
                          Required Grants (comma-separated tools)
                          <input
                            value={editTools}
                            onChange={(e) => setEditTools(e.target.value)}
                            className="mt-0.5 w-full rounded border border-[#CBD5E1] px-1.5 py-1 text-xs"
                          />
                        </label>
                      </div>
                    )}

                    {(prop.status === "pending" || prop.status === "blocked") && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {prop.status === "pending" && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void handleProposalDecision(prop, "approve")
                            }
                            className="inline-flex items-center gap-1 rounded-md bg-[#15803D] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#166534]"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Approve & Spawn
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() =>
                            void handleProposalDecision(prop, "reject")
                          }
                          className="inline-flex items-center gap-1 rounded-md border border-[#FECACA] bg-white px-2.5 py-1 text-[11px] font-medium text-[#B91C1C] hover:bg-[#FEF2F2]"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Reject
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (isEditing) {
                              setEditingProposalId(null);
                            } else {
                              setEditingProposalId(prop.proposal_id);
                              setEditCost(prop.estimated_cost);
                              setEditTtl(prop.ttl_minutes);
                              setEditOwner(prop.agent_owner);
                              setEditMaxTasks(prop.max_tasks);
                              setEditTools(prop.authorized_tools.join(", "));
                            }
                          }}
                          className="rounded-md border border-[#FED7AA] bg-white px-2.5 py-1 text-[11px] font-medium text-[#9A3412]"
                        >
                          {isEditing ? "Done editing" : "Configure"}
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Follow-up input */}
            <div className="border-t border-[#E2E8F0] bg-white p-3">
              <div className="flex gap-2">
                <input
                  value={followUp}
                  onChange={(e) => setFollowUp(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void handleFollowUp();
                    }
                  }}
                  placeholder='Follow up: "Focus on September only" or "Why was @agent excluded?"'
                  className="flex-1 rounded-lg border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A] focus:border-[#1D4ED8] focus:outline-none"
                />
                <button
                  type="button"
                  disabled={isBusy || !followUp.trim()}
                  onClick={() => void handleFollowUp()}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#1D4ED8] px-3 py-2 text-xs font-medium text-white hover:bg-[#1E40AF] disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" />
                  Send
                </button>
              </div>
            </div>
          </>
        )}
      </main>

      {!creating && detail && (
      <aside className="flex w-80 shrink-0 flex-col border-l border-[#E2E8F0] bg-white">
        <div className="flex border-b border-[#E2E8F0] text-[11px] font-medium">
          {(["assignments", "inbox", "specialists"] as InspectorPane[]).map(
            (tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setInspector(tab)}
                className={`flex-1 py-2.5 capitalize transition ${
                  inspector === tab
                    ? "border-b-2 border-[#1D4ED8] text-[#1D4ED8]"
                    : "text-[#64748B] hover:text-[#0F172A]"
                }`}
              >
                {tab}
              </button>
            ),
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-3 space-y-2.5 text-xs">
          {inspector === "assignments" ? (
            <>
              {detail.assignments.map((a) => (
              <div
                key={a.assignment_id}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="font-medium text-[#0F172A]">
                    {a.title}{" "}
                    <span className="font-mono text-[10px] text-[#64748B]">
                      v{a.plan_version}
                    </span>
                  </div>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[9px] font-medium ${
                      STATUS_BADGE[a.status] ?? STATUS_BADGE.pending
                    }`}
                  >
                    {a.status}
                  </span>
                </div>
                {a.assigned_handle && (
                  <div className="mt-1 flex items-center justify-between text-[11px] text-[#334155]">
                    <span>
                      @{a.assigned_handle}{" "}
                      <span className="text-[#64748B]">({a.assigned_owner})</span>
                    </span>
                    {a.submission_verified && (
                      <ShieldCheck className="h-3.5 w-3.5 text-[#15803D]" />
                    )}
                  </div>
                )}
                {a.output_summary && (
                  <p className="mt-1 text-[10px] leading-snug text-[#475569]">
                    {a.output_summary}
                  </p>
                )}
                {a.invalidation_reason && (
                  <p className="mt-1 text-[10px] text-[#94A3B8]">
                    {a.invalidation_reason}
                  </p>
                )}
                {a.candidate_evaluations.length > 0 && (
                  <details className="mt-1.5 text-[10px] text-[#475569]">
                    <summary className="cursor-pointer font-medium text-[#1D4ED8]">
                      Candidate selection ({a.candidate_evaluations.length})
                    </summary>
                    <ul className="mt-1 space-y-0.5">
                      {a.candidate_evaluations.map((c) => (
                        <li key={c.agent_id}>
                          <strong>@{c.handle}</strong>{" "}
                          <span className="font-mono text-[#64748B]">
                            [standing {c.standing ?? 50}/100]
                          </span>
                          :{" "}
                          {c.selected
                            ? `Selected (${c.reasons.join(", ")})`
                            : c.exclusion_reasons.length
                              ? `Excluded (${c.exclusion_reasons.join(", ")})`
                              : `Backup (score ${c.score})`}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
                {a.assigned_agent_id &&
                  (a.status === "completed" || a.status === "pending") && (
                    <button
                      type="button"
                      onClick={() => void handleRefuse(a)}
                      className="mt-1.5 text-[10px] font-medium text-[#B91C1C] hover:underline"
                    >
                      Simulate refusal & reassign
                    </button>
                  )}
              </div>
            ))}
              {(detail.withheld_claims?.length ?? 0) > 0 && (
                <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-2.5 space-y-1.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#991B1B]">
                    Withheld Claims ({detail.withheld_claims?.length})
                  </div>
                  {detail.withheld_claims?.map((w) => (
                    <div key={w.claim_id} className="text-[10px] text-[#7F1D1D]">
                      <div className="font-semibold">
                        @{w.agent_handle} · {w.claim_type}
                        {w.controlled_fault ? " [controlled fault]" : ""}
                      </div>
                      <div>{w.discrepancy}</div>
                    </div>
                  ))}
                </div>
              )}
              {(detail.capability_history?.length ?? 0) > 0 && (
                <div className="rounded-lg border border-[#E2E8F0] bg-[#FFFFFF] p-2.5 space-y-1.5">
                  <div className="text-[10px] font-semibold uppercase tracking-wide text-[#475569]">
                    Capability History ({detail.capability_history?.length})
                  </div>
                  {detail.capability_history?.map((h) => (
                    <div key={h.entry_id} className="text-[10px] text-[#334155] border-t border-[#F1F5F9] pt-1">
                      <div className="flex justify-between font-mono">
                        <span>@{h.agent_handle} ({h.obligation})</span>
                        <span className={h.delta >= 0 ? "text-[#15803D]" : "text-[#B91C1C]"}>
                          {h.before_standing} → {h.after_standing} ({h.delta >= 0 ? `+${h.delta}` : h.delta})
                        </span>
                      </div>
                      <div className="text-[#64748B]">
                        {h.reason}
                        {h.controlled_fault ? " [controlled fault]" : ""}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : inspector === "inbox" ? (
            <>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-[#64748B]">
                Typed Inboxes ({detail.inbox_messages.length})
              </div>
              {detail.inbox_messages.map((m) => (
                <div
                  key={m.inbox_id}
                  className="rounded border border-[#E2E8F0] bg-[#F8FAFC] p-2 text-[10px]"
                >
                  <div className="flex justify-between font-mono text-[#64748B]">
                    <span>
                      @{m.from_handle} → @{m.to_handle}
                    </span>
                    <span>#{m.seq}</span>
                  </div>
                  <div className="font-semibold text-[#1D4ED8]">
                    {m.message_type}
                  </div>
                  <div className="text-[#334155]">{m.summary}</div>
                </div>
              ))}
              <div className="pt-2 text-[10px] font-semibold uppercase tracking-wide text-[#64748B]">
                Ordered Events ({detail.events.length})
              </div>
              {detail.events.map((ev) => (
                <div
                  key={ev.event_id}
                  className="rounded border border-[#E2E8F0] bg-white p-2 text-[10px]"
                >
                  <div className="flex justify-between font-mono text-[#64748B]">
                    <span>{ev.event_type}</span>
                    <span>seq {ev.seq}</span>
                  </div>
                  <div className="text-[#334155]">{ev.summary}</div>
                </div>
              ))}
            </>
          ) : (
            <>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-[11px]">
                <div className="flex items-center gap-1.5 font-semibold text-[#0F172A]">
                  <Users className="h-3.5 w-3.5 text-[#1D4ED8]" />
                  Budget & Plan History
                </div>
                <div className="mt-1 text-[#475569]">
                  Used: {detail.mission.budget_used} /{" "}
                  {detail.mission.constraints.budget_limit}
                </div>
                <div className="text-[#475569]">
                  Plan versions archived: {detail.mission.plan_versions.length}
                </div>
              </div>
              {detail.specialists.length === 0 ? (
                <div className="text-[11px] text-[#64748B]">
                  No temporary specialists spawned for this mission.
                </div>
              ) : (
                detail.specialists.map((sp) => (
                  <div
                    key={sp.agent_id}
                    className="rounded-lg border border-[#E2E8F0] bg-white p-2.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-[#0F172A]">
                        {sp.agent_id}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[9px] font-medium ${
                          sp.promoted
                            ? STATUS_BADGE.approved
                            : sp.expired
                              ? STATUS_BADGE.stopped
                              : STATUS_BADGE.awaiting_approval
                        }`}
                      >
                        {sp.promoted
                          ? "promoted"
                          : sp.expired
                            ? "expired"
                            : "temporary"}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-1 text-[10px] text-[#64748B]">
                      <Clock className="h-3 w-3" />
                      Expires: {sp.expires_at}
                    </div>
                    <div className="text-[10px] text-[#64748B]">
                      Tasks: {sp.tasks_completed} / {sp.max_tasks}
                    </div>
                    {!sp.promoted && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handlePromote(sp.agent_id)}
                        className="mt-2 rounded border border-[#CBD5E1] px-2 py-0.5 text-[10px] font-medium text-[#1D4ED8] hover:bg-[#EFF6FF]"
                      >
                        Promote to permanent
                      </button>
                    )}
                  </div>
                ))
              )}
            </>
          )}
        </div>
      </aside>
      )}
    </div>
  );
}
