import type {
  AttackCaseId,
  CandidateRankingResponse,
  ReferenceCalculationResult,
  ReferenceCalculationSpec,
  ReviewDecision,
  SubmitVerificationWorkPayload,
  VerificationAssignmentDetail,
  VerificationAssignmentRecord,
  VerificationAttackResult,
  VerificationReviewRecord,
  VerificationSubmissionRecord,
  VerificationWorkspaceSnapshot,
  AssignmentOutcomeRecord,
} from "../types/verification";

const BASE = "/api/civitas/verification";

async function verifFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = await res.text();
    try {
      const parsed = JSON.parse(detail) as { detail?: string };
      if (parsed.detail) detail = parsed.detail;
    } catch {
      // keep raw text
    }
    throw new Error(detail || `API ${res.status}`);
  }
  return (await res.json()) as T;
}

export const verificationApi = {
  getSnapshot: (workspaceId: string) =>
    verifFetch<VerificationWorkspaceSnapshot>(
      `/snapshot?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),
  computeReference: (spec: ReferenceCalculationSpec) =>
    verifFetch<ReferenceCalculationResult>("/reference/compute", {
      method: "POST",
      body: JSON.stringify(spec),
    }),
  createAssignment: (body: {
    workspace_id: string;
    title: string;
    skill: string;
    required_tool?: string | null;
    assigned_agent_id: string;
    reward_credits: number;
    reference_spec: ReferenceCalculationSpec;
  }) =>
    verifFetch<VerificationAssignmentRecord>("/assignments", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getAssignment: (assignmentId: string) =>
    verifFetch<VerificationAssignmentDetail>(`/assignments/${assignmentId}`),
  submitWork: (assignmentId: string, body: SubmitVerificationWorkPayload) =>
    verifFetch<VerificationSubmissionRecord>(
      `/assignments/${assignmentId}/submit`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),
  submitReview: (
    assignmentId: string,
    body: {
      submission_id: string;
      reviewer_agent_id: string;
      actor_owner: string;
      decision: ReviewDecision;
      rationale?: string;
      recomputed_value?: number | null;
    },
  ) =>
    verifFetch<{
      review: VerificationReviewRecord;
      outcome: AssignmentOutcomeRecord | null;
    }>(`/assignments/${assignmentId}/review`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getRanking: (params: {
    workspace_id: string;
    skill: string;
    required_tool?: string;
    exploration_weight?: number;
  }) => {
    const qs = new URLSearchParams({
      workspace_id: params.workspace_id,
      skill: params.skill,
      exploration_weight: String(params.exploration_weight ?? 0.25),
    });
    if (params.required_tool) qs.set("required_tool", params.required_tool);
    return verifFetch<CandidateRankingResponse>(`/ranking?${qs.toString()}`);
  },
  runAttackCase: (caseId: AttackCaseId, workspaceId: string) =>
    verifFetch<VerificationAttackResult>(
      `/attack-lab/${caseId}/run?workspace_id=${encodeURIComponent(workspaceId)}`,
      { method: "POST" },
    ),
  resetAttackCase: (caseId: AttackCaseId, workspaceId: string) =>
    verifFetch<{ status: string }>(
      `/attack-lab/${caseId}/reset?workspace_id=${encodeURIComponent(workspaceId)}`,
      { method: "POST" },
    ),
};
