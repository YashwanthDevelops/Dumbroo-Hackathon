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

import { requestJson } from "./http";

const BASE = "/api/civitas/verification";

const verifFetch = <T>(url: string, init?: RequestInit): Promise<T> =>
  requestJson<T>(`${BASE}${url}`, init);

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
