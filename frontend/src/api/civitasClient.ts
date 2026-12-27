import type {
  AgentRecord,
  CatalogResponse,
  CreateAgentPayload,
  DiagnosticsReport,
  ModelBenchmarkReport,
  ModelDiscoveryReport,
  PlaygroundRunRecord,
  PlaygroundRunRequest,
  PlaygroundToolDefinition,
  QueueSnapshot,
  SignedSubmissionEnvelope,
  VerifySubmissionResult,
  WorkspaceExport,
  WorkspaceRecord,
} from "../types/civitas";

const BASE = "/api";

async function civitasFetch<T>(url: string, init?: RequestInit): Promise<T> {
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

export const civitasApi = {
  getDiagnostics: (probeOllama = true) =>
    civitasFetch<DiagnosticsReport>(`/diagnostics?probe_ollama=${probeOllama}`),
  getCatalog: () => civitasFetch<CatalogResponse>("/civitas/catalog"),
  listWorkspaces: () => civitasFetch<WorkspaceRecord[]>("/civitas/workspaces"),
  updateWorkspace: (
    workspaceId: string,
    body: { onboarding_dismissed?: boolean; name?: string },
  ) =>
    civitasFetch<WorkspaceRecord>(`/civitas/workspaces/${workspaceId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  resetWorkspace: (workspaceId: string) =>
    civitasFetch<WorkspaceRecord>(`/civitas/workspaces/${workspaceId}/reset`, {
      method: "POST",
    }),
  exportWorkspace: (workspaceId: string) =>
    civitasFetch<WorkspaceExport>(`/civitas/workspaces/${workspaceId}/export`),
  searchAgents: (params: {
    workspace_id?: string;
    q?: string;
    agent_owner?: string;
    skill?: string;
    permission?: string;
    availability?: string;
    kind?: string;
  }) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && v.trim()) qs.set(k, v.trim());
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return civitasFetch<AgentRecord[]>(`/civitas/agents${suffix}`);
  },
  createAgent: (payload: CreateAgentPayload) =>
    civitasFetch<AgentRecord>("/civitas/agents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  signSubmission: (body: {
    workspace_id: string;
    agent_id: string;
    actor_owner: string;
    claimed_handle?: string;
    required_tool?: string;
    payload?: Record<string, unknown>;
  }) =>
    civitasFetch<SignedSubmissionEnvelope>("/civitas/submissions/sign", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  verifySubmission: (body: {
    envelope: SignedSubmissionEnvelope;
    expected_agent_id?: string;
    expected_handle?: string;
    required_tool?: string;
    record_nonce?: boolean;
  }) =>
    civitasFetch<VerifySubmissionResult>("/civitas/submissions/verify", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  discoverModels: (probeTimeout = 3) =>
    civitasFetch<ModelDiscoveryReport>(
      `/civitas/runtime/models?probe_timeout=${probeTimeout}`,
    ),
  benchmarkModel: (model: string, timeoutSeconds = 90) =>
    civitasFetch<ModelBenchmarkReport>("/civitas/runtime/benchmark", {
      method: "POST",
      body: JSON.stringify({ model, timeout_seconds: timeoutSeconds }),
    }),
  listPlaygroundTools: () =>
    civitasFetch<PlaygroundToolDefinition[]>("/civitas/runtime/tools"),
  getRuntimeQueues: () =>
    civitasFetch<Record<string, QueueSnapshot>>("/civitas/runtime/queues"),
  runPlayground: (payload: PlaygroundRunRequest) =>
    civitasFetch<PlaygroundRunRecord>("/civitas/runtime/runs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPlaygroundRuns: (workspaceId?: string) =>
    civitasFetch<PlaygroundRunRecord[]>(
      workspaceId
        ? `/civitas/runtime/runs?workspace_id=${encodeURIComponent(workspaceId)}`
        : "/civitas/runtime/runs",
    ),
  replayPlaygroundRun: (runId: string) =>
    civitasFetch<PlaygroundRunRecord>(`/civitas/runtime/runs/${runId}/replay`),
  cancelPlaygroundRun: (runId: string) =>
    civitasFetch<{ run_id: string; cancel_requested: boolean }>(
      `/civitas/runtime/runs/${runId}/cancel`,
      { method: "POST" },
    ),
};
