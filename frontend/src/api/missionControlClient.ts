import type {
  MissionArtifactVersion,
  MissionControlState,
  MissionRecomputeResult,
  MissionReplayResponse,
  OperationMode,
  RestartCheckReport,
} from "../types/missionControl";

const API_BASE = "";

async function mcRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Mission Control API ${res.status}: ${text || res.statusText}`);
  }
  return (await res.json()) as T;
}

export const missionControlApi = {
  getState: (missionId: string) =>
    mcRequest<MissionControlState>(`/api/civitas/mission-control/${missionId}`),

  getReplay: (missionId: string, sinceSeq = 0) =>
    mcRequest<MissionReplayResponse>(
      `/api/civitas/mission-control/${missionId}/replay?since_seq=${sinceSeq}`,
    ),

  streamUrl: (missionId: string, sinceSeq = 0) =>
    `${API_BASE}/api/civitas/mission-control/${missionId}/stream?since_seq=${sinceSeq}`,

  applyIntervention: (
    missionId: string,
    payload: {
      intervention_type:
        | "pause"
        | "resume"
        | "stop"
        | "revoke_agent"
        | "replace_agent"
        | "reject_proposal"
        | "add_evidence"
        | "adjust_budget"
        | "set_operation_mode";
      actor?: string;
      reason?: string;
      target_id?: string | null;
      operation_mode?: OperationMode;
      budget_limit?: number;
      evidence_filename?: string;
      evidence_content?: string;
      replacement_agent_id?: string;
    },
  ) =>
    mcRequest<MissionControlState>(`/api/civitas/mission-control/${missionId}/interventions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  postFollowUp: (missionId: string, message: string, senderLabel = "Coordinator") =>
    mcRequest<MissionControlState>(`/api/civitas/mission-control/${missionId}/follow-up`, {
      method: "POST",
      body: JSON.stringify({ message, sender_label: senderLabel }),
    }),

  deliverLateReply: (
    missionId: string,
    payload: { assignment_id?: string; agent_id?: string; payload_summary?: string; claimed_credit?: number },
  ) =>
    mcRequest<MissionControlState>(`/api/civitas/mission-control/${missionId}/late-reply`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  checkRestart: (missionId: string) =>
    mcRequest<RestartCheckReport>(`/api/civitas/mission-control/${missionId}/restart-check`, {
      method: "POST",
    }),

  snapshotArtifact: (missionId: string, title?: string) =>
    mcRequest<MissionArtifactVersion>(
      `/api/civitas/mission-control/${missionId}/artifacts/snapshot${title ? `?title=${encodeURIComponent(title)}` : ""}`,
      { method: "POST" },
    ),

  downloadArtifactUrl: (missionId: string, artifactId: string, fmt: "markdown" | "json" | "csv") =>
    `${API_BASE}/api/civitas/mission-control/${missionId}/artifacts/${artifactId}/download?fmt=${fmt}`,

  recomputeFinding: (missionId: string, artifactId: string, findingId: string) =>
    mcRequest<MissionRecomputeResult>(
      `/api/civitas/mission-control/${missionId}/artifacts/${artifactId}/findings/${findingId}/recompute`,
      { method: "POST" },
    ),
};
