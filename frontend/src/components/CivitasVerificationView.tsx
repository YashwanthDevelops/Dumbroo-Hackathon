import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { verificationApi } from "../api/verificationClient";
import { useCivitasStore } from "../store/useCivitasStore";
import type {
  AttackCaseId,
  CandidateRankingResponse,
  ReferenceFormula,
  ReviewDecision,
  VerificationAssignmentDetail,
  VerificationWorkspaceSnapshot,
} from "../types/verification";

type SubTab = "journey" | "reputation" | "attack_lab";

const FORMULA_TEMPLATES: Record<ReferenceFormula, Record<string, unknown>> = {
  attendance_rate_delta: {
    present_students: 468,
    enrolled_students: 500,
    baseline_rate: 0.9,
  },
  corridor_capacity_ratio: {
    assigned_passengers: 72,
    bus_capacity: 40,
    bus_count: 2,
  },
  budget_allocation_sum: {
    items: [
      { name: "Shuttle", qty: 2, unit_cost: 150 },
      { name: "Monitors", qty: 3, unit_cost: 40 },
    ],
  },
  weighted_risk_index: {
    factors: [
      { name: "Road", score: 0.8, weight: 0.6 },
      { name: "Weather", score: 0.3, weight: 0.4 },
    ],
  },
};

function OutcomeBadge({ outcome }: { outcome: string | null | undefined }) {
  if (!outcome) {
    return (
      <span className="rounded-full border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 text-[10px] font-medium text-[#71717A]">
        open
      </span>
    );
  }
  const styles: Record<string, string> = {
    verified: "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]",
    rejected: "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]",
    abstained: "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]",
    awaiting_review: "border-[#BFDBFE] bg-[#EFF6FF] text-[#1D4ED8]",
    invalidated: "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]",
  };
  return (
    <span
      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
        styles[outcome] ?? "border-[#E4E4E7] bg-[#FAFAFA] text-[#52525B]"
      }`}
    >
      {outcome}
    </span>
  );
}

export function CivitasVerificationView() {
  const { activeWorkspaceId, agents, refreshAgents } = useCivitasStore();
  const [subTab, setSubTab] = useState<SubTab>("journey");
  const [snapshot, setSnapshot] = useState<VerificationWorkspaceSnapshot | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<VerificationAssignmentDetail | null>(null);
  const [ranking, setRanking] = useState<CandidateRankingResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [proofReport, setProofReport] = useState<{
    run_id: string;
    mode: string;
    isolated_workspace_id: string;
    ordinary_workspace_id: string;
    ordinary_workspace_unchanged: boolean;
    adversaries_isolated_from_cooperating: boolean;
    overall_outcome: string;
    execution_mode_label: string;
    cases: Array<{
      case_id: string;
      title: string;
      attempted_action: string;
      outcome: string;
      recovery: string;
      checks: Array<{ name: string; passed: boolean; detail: string }>;
      standing_changes: Array<{
        handle: string;
        group: string;
        before_standing: number;
        after_standing: number;
        delta: number;
      }>;
    }>;
  } | null>(null);

  const handleRunMissionAttackProof = async (
    mode: "impersonation" | "fabricated_praise" | "bad_work" | "all_together",
  ) => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const resp = await fetch("/api/civitas/missions/attack-proof/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode, ordinary_workspace_id: activeWorkspaceId }),
      });
      if (!resp.ok) {
        const text = await resp.text();
        throw new Error(text || `Attack proof failed (${resp.status})`);
      }
      const data = await resp.json();
      setProofReport(data);
      setMsg(
        `Isolated Mission Attack Proof (${mode}): ${String(data.overall_outcome).toUpperCase()} — ordinary workspace unchanged: ${data.ordinary_workspace_unchanged ? "YES" : "NO"}.`,
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const [err, setErr] = useState<string | null>(null);

  // Assignment form state
  const [title, setTitle] = useState("Verify district attendance delta");
  const [skill, setSkill] = useState("attendance-analysis");
  const [requiredTool, setRequiredTool] = useState("");
  const [assignedAgentId, setAssignedAgentId] = useState("");
  const [rewardCredits, setRewardCredits] = useState(15);
  const [formula, setFormula] = useState<ReferenceFormula>("attendance_rate_delta");
  const [inputsJson, setInputsJson] = useState(
    JSON.stringify(FORMULA_TEMPLATES.attendance_rate_delta, null, 2),
  );

  // Submission form state
  const [claimedValue, setClaimedValue] = useState("");
  const [abstain, setAbstain] = useState(false);
  const [abstentionReason, setAbstentionReason] = useState("Missing corridor sensor corroboration");

  // Review form state
  const [reviewerId, setReviewerId] = useState("");
  const [reviewDecision, setReviewDecision] = useState<ReviewDecision>("approve");
  const [recomputedValue, setRecomputedValue] = useState("");
  const [rationale, setRationale] = useState("");

  // Ranking controls
  const [rankSkill, setRankSkill] = useState("attendance-analysis");
  const [explorationWeight, setExplorationWeight] = useState(0.25);

  const loadSnapshot = useCallback(async () => {
    try {
      const data = await verificationApi.getSnapshot(activeWorkspaceId);
      setSnapshot(data);
      if (!selectedId && data.assignments.length > 0) {
        setSelectedId(data.assignments[0].assignment_id);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }, [activeWorkspaceId, selectedId]);

  const loadRanking = useCallback(async () => {
    try {
      const r = await verificationApi.getRanking({
        workspace_id: activeWorkspaceId,
        skill: rankSkill,
        exploration_weight: explorationWeight,
      });
      setRanking(r);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }, [activeWorkspaceId, rankSkill, explorationWeight]);

  useEffect(() => {
    void loadSnapshot();
    void loadRanking();
  }, [loadSnapshot, loadRanking]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    verificationApi
      .getAssignment(selectedId)
      .then((d) => {
        setDetail(d);
        setClaimedValue(String(d.assignment.reference_result.expected_value));
        setRecomputedValue(String(d.assignment.reference_result.expected_value));
      })
      .catch(() => setDetail(null));
  }, [selectedId, snapshot]);

  useEffect(() => {
    if (agents.length > 0 && !assignedAgentId) {
      setAssignedAgentId(agents[0].agent_id);
    }
    if (agents.length > 1 && !reviewerId) {
      const different = agents.find((a) => a.agent_owner !== agents[0]?.agent_owner);
      setReviewerId(different?.agent_id ?? agents[1].agent_id);
    }
  }, [agents, assignedAgentId, reviewerId]);

  const handleCreateAssignment = async () => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const parsedInputs = JSON.parse(inputsJson) as Record<string, unknown>;
      const created = await verificationApi.createAssignment({
        workspace_id: activeWorkspaceId,
        title,
        skill,
        required_tool: requiredTool || null,
        assigned_agent_id: assignedAgentId,
        reward_credits: rewardCredits,
        reference_spec: { formula, inputs: parsedInputs, tolerance: 0.01 },
      });
      setSelectedId(created.assignment_id);
      setMsg(
        `Created assignment ${created.assignment_id} (expected ${created.reference_result.expected_value} ±${created.reference_result.tolerance}).`,
      );
      await loadSnapshot();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleSubmitWork = async () => {
    if (!detail) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const producer = agents.find((a) => a.agent_id === detail.assignment.assigned_agent_id);
      if (!producer) throw new Error("Assigned agent not found in active workspace.");
      const numericVal = abstain ? null : Number(claimedValue);
      const envelope = await civitasApi.signSubmission({
        workspace_id: activeWorkspaceId,
        agent_id: producer.agent_id,
        actor_owner: producer.agent_owner,
        required_tool: detail.assignment.required_tool ?? undefined,
        payload: abstain
          ? { abstained: true, reason: abstentionReason }
          : { result: numericVal, notes: "Submitted from Trust & Review console" },
      });
      const sub = await verificationApi.submitWork(detail.assignment.assignment_id, {
        envelope,
        claimed_value: numericVal,
        abstained: abstain,
        abstention_reason: abstain ? abstentionReason : undefined,
      });
      setMsg(`Submission ${sub.submission_id}: ${sub.status}.`);
      await loadSnapshot();
      await loadRanking();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleSubmitReview = async () => {
    if (!detail) return;
    const latestSub = detail.submissions.find((s) => s.status === "accepted_for_review") ?? detail.submissions[detail.submissions.length - 1];
    if (!latestSub) {
      setErr("No submission available to review yet.");
      return;
    }
    const reviewer = agents.find((a) => a.agent_id === reviewerId);
    if (!reviewer) {
      setErr("Select a reviewer agent.");
      return;
    }
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await verificationApi.submitReview(detail.assignment.assignment_id, {
        submission_id: latestSub.submission_id,
        reviewer_agent_id: reviewer.agent_id,
        actor_owner: reviewer.agent_owner,
        decision: reviewDecision,
        rationale: rationale || `Independent review by @${reviewer.handle}`,
        recomputed_value: recomputedValue ? Number(recomputedValue) : null,
      });
      if (res.review.rejection_code) {
        setMsg(`Review recorded with code '${res.review.rejection_code}': ${res.review.rejection_reason}`);
      } else {
        setMsg(`Outcome persisted: ${res.outcome?.outcome ?? "none"} (α+${res.outcome?.alpha_delta ?? 0}, β+${res.outcome?.beta_delta ?? 0}, credits +${res.outcome?.credit_delta ?? 0}).`);
      }
      await loadSnapshot();
      await loadRanking();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleRunAttack = async (caseId: AttackCaseId) => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await verificationApi.runAttackCase(caseId, activeWorkspaceId);
      setMsg(`${res.title}: ${res.verdict.toUpperCase()} (${res.actual_failures.join(", ") || "no failures"}).`);
      await refreshAgents();
      await loadSnapshot();
      await loadRanking();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleResetAttack = async (caseId: AttackCaseId) => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      await verificationApi.resetAttackCase(caseId, activeWorkspaceId);
      setMsg(`Reset Attack Lab case '${caseId}'.`);
      await loadSnapshot();
      await loadRanking();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const selectedReviewer = agents.find((a) => a.agent_id === reviewerId);
  const sameOwnerWarning =
    detail &&
    selectedReviewer &&
    selectedReviewer.agent_owner.toLowerCase() === detail.assignment.assigned_owner.toLowerCase();

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-[#FBFBFB] text-[#111827]">
      {/* Sub-header */}
      <div className="flex items-center justify-between border-b border-[#E8E8EC] bg-white px-5 py-3">
        <div>
          <h1 className="text-sm font-semibold tracking-tight text-[#111827]">
            Trust, Independent Verification &amp; Attack Defense
          </h1>
          <p className="text-[11px] text-[#6B7280]">
            Reproducible reference checks · Single persisted outcome per assignment · Beta skill uncertainty · Live Attack Lab
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-0.5 rounded-lg border border-[#E4E4E7] bg-[#F4F4F5] p-0.5">
            {(
              [
                { id: "journey", label: "Submit & Review" },
                { id: "reputation", label: "Reputation & Ranking" },
                { id: "attack_lab", label: "Attack Lab (Live)" },
              ] as { id: SubTab; label: string }[]
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSubTab(t.id)}
                className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                  subTab === t.id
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
            onClick={() => {
              void loadSnapshot();
              void loadRanking();
            }}
            className="inline-flex items-center gap-1 rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] hover:bg-[#F4F4F5]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {err && (
        <div className="border-b border-[#FECACA] bg-[#FEF2F2] px-5 py-2 text-xs text-[#B91C1C]">
          {err}
        </div>
      )}
      {msg && (
        <div className="border-b border-[#A7F3D0] bg-[#ECFDF5] px-5 py-2 text-xs text-[#047857]">
          {msg}
        </div>
      )}

      {/* Body */}
      <div className="min-h-0 flex-1 overflow-auto p-5">
        {subTab === "journey" && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Left: Create + List */}
            <div className="space-y-4 lg:col-span-4">
              <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                <h2 className="text-xs font-semibold text-[#111827]">
                  1. New Verification Assignment
                </h2>
                <div className="mt-3 space-y-2.5 text-xs">
                  <input
                    className="w-full rounded-md border border-[#D4D4D8] px-2.5 py-1.5"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Assignment title"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      className="rounded-md border border-[#D4D4D8] px-2.5 py-1.5"
                      value={skill}
                      onChange={(e) => setSkill(e.target.value)}
                      placeholder="Skill"
                    />
                    <input
                      type="number"
                      className="rounded-md border border-[#D4D4D8] px-2.5 py-1.5"
                      value={rewardCredits}
                      onChange={(e) => setRewardCredits(Number(e.target.value))}
                      placeholder="Credits"
                    />
                  </div>
                  <select
                    className="w-full rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5"
                    value={assignedAgentId}
                    onChange={(e) => setAssignedAgentId(e.target.value)}
                  >
                    {agents.map((a) => (
                      <option key={a.agent_id} value={a.agent_id}>
                        @{a.handle} (owner: {a.agent_owner})
                      </option>
                    ))}
                  </select>
                  <select
                    className="w-full rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5"
                    value={requiredTool}
                    onChange={(e) => setRequiredTool(e.target.value)}
                  >
                    <option value="">No required tool</option>
                    <option value="csv_inspect">csv_inspect</option>
                    <option value="route_compute">route_compute</option>
                    <option value="evidence_verify">evidence_verify</option>
                  </select>
                  <select
                    className="w-full rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5"
                    value={formula}
                    onChange={(e) => {
                      const f = e.target.value as ReferenceFormula;
                      setFormula(f);
                      setInputsJson(JSON.stringify(FORMULA_TEMPLATES[f], null, 2));
                    }}
                  >
                    <option value="attendance_rate_delta">attendance_rate_delta</option>
                    <option value="corridor_capacity_ratio">corridor_capacity_ratio</option>
                    <option value="budget_allocation_sum">budget_allocation_sum</option>
                    <option value="weighted_risk_index">weighted_risk_index</option>
                  </select>
                  <textarea
                    rows={4}
                    className="w-full rounded-md border border-[#D4D4D8] bg-[#FAFAFA] p-2 font-mono text-[11px]"
                    value={inputsJson}
                    onChange={(e) => setInputsJson(e.target.value)}
                  />
                  <button
                    type="button"
                    disabled={busy || !assignedAgentId}
                    onClick={() => void handleCreateAssignment()}
                    className="w-full rounded-md bg-[#111827] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1F2937] disabled:opacity-50"
                  >
                    Create Assignment
                  </button>
                </div>
              </div>

              <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                <h2 className="text-xs font-semibold text-[#111827]">
                  Assignments ({snapshot?.assignments.length ?? 0})
                </h2>
                <div className="mt-2 max-h-72 space-y-1.5 overflow-auto">
                  {(snapshot?.assignments ?? []).map((a) => (
                    <button
                      key={a.assignment_id}
                      type="button"
                      onClick={() => setSelectedId(a.assignment_id)}
                      className={`w-full rounded-lg border p-2.5 text-left transition-colors ${
                        selectedId === a.assignment_id
                          ? "border-[#111827] bg-[#F4F4F5]"
                          : "border-[#E4E4E7] bg-white hover:bg-[#FAFAFA]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-medium text-[#111827]">
                          {a.title}
                        </span>
                        <OutcomeBadge outcome={a.canonical_outcome ?? a.status} />
                      </div>
                      <div className="mt-1 text-[10px] text-[#71717A]">
                        @{a.assigned_handle} · {a.skill} · exp {a.reference_result.expected_value}
                      </div>
                    </button>
                  ))}
                  {(snapshot?.assignments.length ?? 0) === 0 && (
                    <div className="py-4 text-center text-[11px] text-[#71717A]">
                      No verification assignments yet. Create one above or run an Attack Lab case.
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Right: Submission + Review + Detail */}
            <div className="space-y-4 lg:col-span-8">
              {detail ? (
                <>
                  <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h2 className="text-sm font-semibold text-[#111827]">
                          {detail.assignment.title}
                        </h2>
                        <p className="mt-0.5 text-[11px] text-[#6B7280]">
                          Producer: <span className="font-medium">@{detail.assignment.assigned_handle}</span> (owner: {detail.assignment.assigned_owner}) · Skill: {detail.assignment.skill} · Reward: {detail.assignment.reward_credits} credits
                        </p>
                      </div>
                      <OutcomeBadge outcome={detail.outcome?.outcome ?? detail.assignment.status} />
                    </div>
                    <div className="mt-3 rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] p-3">
                      <div className="text-[11px] font-semibold text-[#3F3F46]">
                        Reproducible Reference Calculation ({detail.assignment.reference_result.formula})
                      </div>
                      <div className="mt-1 font-mono text-xs text-[#111827]">
                        Expected: {detail.assignment.reference_result.expected_value} {detail.assignment.reference_result.unit} (±{detail.assignment.reference_result.tolerance})
                      </div>
                      <div className="mt-1 space-y-0.5 font-mono text-[10px] text-[#52525B]">
                        {detail.assignment.reference_result.steps.map((s, i) => (
                          <div key={i}>{s}</div>
                        ))}
                      </div>
                      <div className="mt-1 font-mono text-[9.5px] text-[#71717A]">
                        inputs_hash: {detail.assignment.reference_result.inputs_hash.slice(0, 24)}…
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                      <h3 className="text-xs font-semibold text-[#111827]">
                        2. Sign &amp; Submit Work (or Abstain)
                      </h3>
                      <div className="mt-2.5 space-y-2 text-xs">
                        <label className="flex items-center gap-2 text-[11px]">
                          <input
                            type="checkbox"
                            checked={abstain}
                            onChange={(e) => setAbstain(e.target.checked)}
                          />
                          Honest abstention (no false-completion penalty)
                        </label>
                        {abstain ? (
                          <input
                            className="w-full rounded-md border border-[#D4D4D8] px-2.5 py-1.5"
                            value={abstentionReason}
                            onChange={(e) => setAbstentionReason(e.target.value)}
                            placeholder="Reason for abstention"
                          />
                        ) : (
                          <input
                            className="w-full rounded-md border border-[#D4D4D8] px-2.5 py-1.5 font-mono"
                            value={claimedValue}
                            onChange={(e) => setClaimedValue(e.target.value)}
                            placeholder="Claimed numeric result"
                          />
                        )}
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleSubmitWork()}
                          className="w-full rounded-md bg-[#2563EB] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1D4ED8] disabled:opacity-50"
                        >
                          Sign &amp; Submit Work
                        </button>
                      </div>
                    </div>

                    <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                      <h3 className="text-xs font-semibold text-[#111827]">
                        3. Independent Review
                      </h3>
                      <div className="mt-2.5 space-y-2 text-xs">
                        <select
                          className="w-full rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5"
                          value={reviewerId}
                          onChange={(e) => setReviewerId(e.target.value)}
                        >
                          {agents.map((a) => (
                            <option key={a.agent_id} value={a.agent_id}>
                              @{a.handle} (owner: {a.agent_owner})
                            </option>
                          ))}
                        </select>
                        {sameOwnerWarning && (
                          <div className="flex items-center gap-1.5 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-2 py-1 text-[10px] text-[#B45309]">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                            Same owner as producer — acceptance path will block as non-independent.
                          </div>
                        )}
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            className="rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5"
                            value={reviewDecision}
                            onChange={(e) => setReviewDecision(e.target.value as ReviewDecision)}
                          >
                            <option value="approve">approve</option>
                            <option value="reject">reject</option>
                            <option value="abstain">abstain</option>
                          </select>
                          <input
                            className="rounded-md border border-[#D4D4D8] px-2.5 py-1.5 font-mono"
                            value={recomputedValue}
                            onChange={(e) => setRecomputedValue(e.target.value)}
                            placeholder="Recomputed"
                          />
                        </div>
                        <input
                          className="w-full rounded-md border border-[#D4D4D8] px-2.5 py-1.5"
                          value={rationale}
                          onChange={(e) => setRationale(e.target.value)}
                          placeholder="Review rationale"
                        />
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleSubmitReview()}
                          className="w-full rounded-md bg-[#059669] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#047857] disabled:opacity-50"
                        >
                          Submit Review Verdict
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Canonical Outcome + Submissions/Reviews */}
                  <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
                    <h3 className="text-xs font-semibold text-[#111827]">
                      Canonical Outcome &amp; Audit Trail
                    </h3>
                    {detail.outcome ? (
                      <div className="mt-2 rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] p-3 text-xs">
                        <div className="flex items-center gap-2">
                          <OutcomeBadge outcome={detail.outcome.outcome} />
                          <span className="font-mono text-[11px] text-[#3F3F46]">
                            α{detail.outcome.alpha_delta >= 0 ? "+" : ""}{detail.outcome.alpha_delta} · β{detail.outcome.beta_delta >= 0 ? "+" : ""}{detail.outcome.beta_delta} · integrity {detail.outcome.integrity_delta >= 0 ? "+" : ""}{detail.outcome.integrity_delta} · credits +{detail.outcome.credit_delta}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-[#52525B]">{detail.outcome.reason}</p>
                      </div>
                    ) : (
                      <p className="mt-2 text-[11px] text-[#71717A]">
                        No canonical outcome persisted yet. Submit work and an independent review.
                      </p>
                    )}

                    <div className="mt-3 space-y-1.5">
                      {detail.events.map((ev) => (
                        <div
                          key={ev.event_id}
                          className="rounded-md border border-[#F4F4F5] bg-[#FAFAFA] px-3 py-2 text-[11px]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-semibold text-[#3F3F46]">
                              {ev.event_type}
                            </span>
                            {ev.failure_code && (
                              <span className="rounded bg-[#FEF2F2] px-1.5 py-0.5 font-mono text-[10px] text-[#B91C1C]">
                                {ev.failure_code}
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 text-[#52525B]">{ev.summary}</div>
                          {(ev.claimed_identity || ev.attributable_identity) && (
                            <div className="mt-0.5 font-mono text-[10px] text-[#71717A]">
                              claimed: {ev.claimed_identity ?? "—"} · attributable: {ev.attributable_identity ?? "—"}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              ) : (
                <div className="grid h-64 place-items-center rounded-xl border border-dashed border-[#D4D4D8] bg-white text-xs text-[#71717A]">
                  Create or select an assignment to inspect submissions, reference checks, and outcomes.
                </div>
              )}
            </div>
          </div>
        )}

        {subTab === "reputation" && (
          <div className="space-y-4">
            {/* Candidate Ranking with Fair Exploration */}
            <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xs font-semibold text-[#111827]">
                    Candidate Ranking &amp; Fair Exploration
                  </h2>
                  <p className="text-[11px] text-[#6B7280]">
                    score = posterior_mean + exploration_weight × posterior_std − integrity_penalty
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <input
                    className="rounded-md border border-[#D4D4D8] px-2.5 py-1"
                    value={rankSkill}
                    onChange={(e) => setRankSkill(e.target.value)}
                    placeholder="Skill"
                  />
                  <label className="flex items-center gap-1.5 text-[11px] text-[#52525B]">
                    Explore
                    <input
                      type="range"
                      min={0}
                      max={1}
                      step={0.05}
                      value={explorationWeight}
                      onChange={(e) => setExplorationWeight(Number(e.target.value))}
                    />
                    <span className="font-mono">{explorationWeight.toFixed(2)}</span>
                  </label>
                  <button
                    type="button"
                    onClick={() => void loadRanking()}
                    className="rounded-md border border-[#D4D4D8] px-2.5 py-1 hover:bg-[#F4F4F5]"
                  >
                    Rank
                  </button>
                </div>
              </div>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E4E4E7] text-[10px] font-semibold uppercase text-[#71717A]">
                      <th className="py-2 pr-3">#</th>
                      <th className="py-2 pr-3">Agent</th>
                      <th className="py-2 pr-3">Beta(α, β)</th>
                      <th className="py-2 pr-3">Mean ± Std (90% CI)</th>
                      <th className="py-2 pr-3">V / R / A</th>
                      <th className="py-2 pr-3">Integrity</th>
                      <th className="py-2 pr-3">Explore +</th>
                      <th className="py-2">Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(ranking?.candidates ?? []).map((c) => (
                      <tr key={c.agent_id} className="border-b border-[#F4F4F5]">
                        <td className="py-2 pr-3 font-mono font-semibold">{c.rank}</td>
                        <td className="py-2 pr-3">
                          <div className="font-medium text-[#111827]">@{c.handle}</div>
                          <div className="text-[10px] text-[#71717A]">
                            {c.agent_owner}{c.declared_only ? " · declared only" : ""}
                          </div>
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">
                          ({c.alpha}, {c.beta})
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">
                          {c.posterior_mean.toFixed(3)} ±{c.posterior_std.toFixed(3)} [{c.ci_low.toFixed(2)}, {c.ci_high.toFixed(2)}]
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">
                          {c.verified_count} / {c.rejected_count} / {c.abstained_count}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">
                          {c.integrity_score.toFixed(2)}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px] text-[#2563EB]">
                          +{c.exploration_bonus.toFixed(3)}
                        </td>
                        <td className="py-2 font-mono font-semibold text-[#111827]">
                          {c.ranking_score.toFixed(3)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Integrity Table */}
            <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
              <h2 className="text-xs font-semibold text-[#111827]">
                Integrity, Recovery &amp; False-Accusation Protection
              </h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E4E4E7] text-[10px] font-semibold uppercase text-[#71717A]">
                      <th className="py-2 pr-3">Agent</th>
                      <th className="py-2 pr-3">Standing</th>
                      <th className="py-2 pr-3">Integrity</th>
                      <th className="py-2 pr-3">Credits</th>
                      <th className="py-2 pr-3">Streak / Recovery</th>
                      <th className="py-2 pr-3">Impersonation</th>
                      <th className="py-2 pr-3">Collusion</th>
                      <th className="py-2 pr-3">Bad Work</th>
                      <th className="py-2">Protected</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(snapshot?.integrity_records ?? []).map((rec) => (
                      <tr key={rec.agent_id} className="border-b border-[#F4F4F5]">
                        <td className="py-2 pr-3">
                          <div className="font-medium">@{rec.agent_handle}</div>
                          <div className="text-[10px] text-[#71717A]">{rec.agent_owner}</div>
                        </td>
                        <td className="py-2 pr-3">
                          <span className="rounded-full border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 text-[10px] font-medium">
                            {rec.trust_standing}
                          </span>
                        </td>
                        <td className="py-2 pr-3 font-mono">{rec.integrity_score.toFixed(2)}</td>
                        <td className="py-2 pr-3 font-mono">{rec.total_credits_earned}</td>
                        <td className="py-2 pr-3 font-mono">
                          {rec.streak_verified} / {rec.recovery_credits}
                        </td>
                        <td className="py-2 pr-3 font-mono">{rec.impersonation_attempts}</td>
                        <td className="py-2 pr-3 font-mono">{rec.collusion_attempts}</td>
                        <td className="py-2 pr-3 font-mono">{rec.plausible_bad_work_count}</td>
                        <td className="py-2 font-mono text-[#047857]">
                          {rec.false_accusations_avoided}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {subTab === "attack_lab" && (
          <div className="space-y-4">
            {/* Isolated Mission Attack Proof Suite (Issue #27) */}
            <div className="rounded-xl border border-[#E4E4E7] bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-xs font-semibold text-[#111827]">
                    Isolated Mission Attack Proof Suite (Ordinary Rules · 0–100 Standing)
                  </h2>
                  <p className="text-[11px] text-[#6B7280]">
                    Runs in an isolated fictional workspace keeping adversaries separate from the 3 cooperating agents. Ordinary workspace remains unchanged.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunMissionAttackProof("impersonation")}
                    className="rounded-md border border-[#E4E4E7] bg-[#FAFAFA] px-2.5 py-1 text-[11px] font-medium text-[#111827] hover:bg-[#F4F4F5] disabled:opacity-50"
                  >
                    Run Impersonation
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunMissionAttackProof("fabricated_praise")}
                    className="rounded-md border border-[#E4E4E7] bg-[#FAFAFA] px-2.5 py-1 text-[11px] font-medium text-[#111827] hover:bg-[#F4F4F5] disabled:opacity-50"
                  >
                    Run 5 Aliases + Replay
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunMissionAttackProof("bad_work")}
                    className="rounded-md border border-[#E4E4E7] bg-[#FAFAFA] px-2.5 py-1 text-[11px] font-medium text-[#111827] hover:bg-[#F4F4F5] disabled:opacity-50"
                  >
                    Run Bad Work + Recovery
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunMissionAttackProof("all_together")}
                    className="rounded-md bg-[#111827] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#1F2937] disabled:opacity-50"
                  >
                    Run All 3 Together
                  </button>
                </div>
              </div>

              {proofReport && (
                <div className="mt-3 space-y-3 border-t border-[#F4F4F5] pt-3">
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    <span
                      className={`rounded-full px-2 py-0.5 font-semibold ${
                        proofReport.overall_outcome === "defended"
                          ? "bg-[#ECFDF5] text-[#047857]"
                          : "bg-[#FEF2F2] text-[#B91C1C]"
                      }`}
                    >
                      {proofReport.overall_outcome.toUpperCase()}
                    </span>
                    <span className="rounded-full border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 text-[#3F3F46]">
                      {proofReport.execution_mode_label}
                    </span>
                    <span className="font-mono text-[#52525B]">
                      isolated={proofReport.isolated_workspace_id}
                    </span>
                    <span className="text-[#047857]">
                      ordinary_workspace_unchanged={String(proofReport.ordinary_workspace_unchanged)}
                    </span>
                    <span className="text-[#047857]">
                      adversaries_isolated={String(proofReport.adversaries_isolated_from_cooperating)}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
                    {proofReport.cases.map((pc) => (
                      <div
                        key={pc.case_id}
                        className="rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] p-3 text-[11px]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#111827]">{pc.title}</span>
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              pc.outcome === "defended"
                                ? "bg-[#ECFDF5] text-[#047857]"
                                : "bg-[#FEF2F2] text-[#B91C1C]"
                            }`}
                          >
                            {pc.outcome.toUpperCase()}
                          </span>
                        </div>
                        <p className="mt-1 text-[#52525B]">{pc.attempted_action}</p>
                        <ul className="mt-2 space-y-1">
                          {pc.checks.map((chk) => (
                            <li key={chk.name} className="flex items-start gap-1.5">
                              <span className={chk.passed ? "text-[#047857]" : "text-[#B91C1C]"}>
                                {chk.passed ? "✓" : "✗"}
                              </span>
                              <span className="text-[#27272A]">{chk.detail}</span>
                            </li>
                          ))}
                        </ul>
                        <p className="mt-2 text-[#047857]">
                          <strong>Recovery:</strong> {pc.recovery}
                        </p>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {pc.standing_changes.map((sc) => (
                            <span
                              key={sc.handle}
                              className="rounded border border-[#E4E4E7] bg-white px-1.5 py-0.5 font-mono text-[10px]"
                            >
                              @{sc.handle}: {sc.before_standing}→{sc.after_standing} ({sc.delta >= 0 ? `+${sc.delta}` : sc.delta})
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {(snapshot?.attack_cases ?? []).map((c) => {
                const r = c.last_result;
              return (
                <div
                  key={c.case_id}
                  className="flex flex-col rounded-xl border border-[#E4E4E7] bg-white p-4"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {r ? (
                        r.passed ? (
                          <ShieldCheck className="h-4.5 w-4.5 text-[#059669]" />
                        ) : (
                          <ShieldAlert className="h-4.5 w-4.5 text-[#DC2626]" />
                        )
                      ) : (
                        <ShieldCheck className="h-4.5 w-4.5 text-[#A1A1AA]" />
                      )}
                      <h3 className="text-xs font-semibold text-[#111827]">{c.short_label}</h3>
                    </div>
                    {r ? (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                          r.passed
                            ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
                            : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                        }`}
                      >
                        {r.passed ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
                        {r.verdict}
                      </span>
                    ) : (
                      <span className="rounded-full border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 text-[10px] text-[#71717A]">
                        idle
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-[11px] leading-relaxed text-[#52525B]">
                    {c.description}
                  </p>
                  <div className="mt-2 rounded-md bg-[#F4F4F5] px-2.5 py-1.5 text-[10px] text-[#3F3F46]">
                    <span className="font-semibold">Invariant:</span> {c.target_invariant}
                  </div>

                  <div className="mt-3 flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleRunAttack(c.case_id)}
                      className="inline-flex flex-1 items-center justify-center gap-1 rounded-md bg-[#111827] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1F2937] disabled:opacity-50"
                    >
                      <Play className="h-3 w-3" />
                      Run Attack
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleResetAttack(c.case_id)}
                      className="inline-flex items-center gap-1 rounded-md border border-[#D4D4D8] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] hover:bg-[#F4F4F5] disabled:opacity-50"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Reset
                    </button>
                  </div>

                  {r && (
                    <div className="mt-3 space-y-2 border-t border-[#E4E4E7] pt-3 text-[11px]">
                      <div>
                        <span className="font-semibold text-[#3F3F46]">Claimed:</span>{" "}
                        <span className="font-mono text-[10px]">{r.claimed_identity}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-[#3F3F46]">Attributable:</span>{" "}
                        <span className="font-mono text-[10px]">{r.attributable_identity}</span>
                      </div>
                      <div>
                        <span className="font-semibold text-[#3F3F46]">Actual failures:</span>{" "}
                        <span className="font-mono text-[10px] text-[#B91C1C]">
                          {r.actual_failures.join(", ") || "none"}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold text-[#3F3F46]">Unauthorized effects:</span>{" "}
                        <span className="text-[10px] text-[#047857]">
                          {r.unauthorized_effects.length === 0
                            ? "none (0 unauthorized effects)"
                            : r.unauthorized_effects.join("; ")}
                        </span>
                      </div>
                      <div className="space-y-1">
                        <div className="font-semibold text-[#3F3F46]">Score changes:</div>
                        {r.score_changes.map((sc) => (
                          <div
                            key={sc.agent_id}
                            className="rounded border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-1 font-mono text-[10px]"
                          >
                            @{sc.handle} ({sc.role}): α{sc.alpha_delta >= 0 ? "+" : ""}{sc.alpha_delta} β{sc.beta_delta >= 0 ? "+" : ""}{sc.beta_delta} int{sc.integrity_delta >= 0 ? "+" : ""}{sc.integrity_delta} cr+{sc.credit_delta}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
