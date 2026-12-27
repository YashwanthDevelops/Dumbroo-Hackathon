import type {
  AIRuntimeStatus,
  AttackCaseSnapshot,
  AttackExecutionResult,
  AttackSuiteReport,
  ComparisonReport,
  EvaluationReport,
  LedgerEntry,
  Observation,
  RunEvent,
  RunState,
  ScenarioMeta,
  SignedEnvelope,
} from "../types/domain";

const BASE = "/api";

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getAIStatus: () => jsonFetch<AIRuntimeStatus>("/ai/status"),
  listScenarios: () => jsonFetch<ScenarioMeta[]>("/scenarios"),
  createRun: (params: {
    scenario_id?: string;
    arrival_cutoff?: string;
    inquiry_budget?: number;
    presupplied_authorization?: boolean;
    presupplied_physical_status?: boolean;
    combined_riverside_provider?: boolean;
    concealed_common_error?: boolean;
    continue_from_run_id?: string;
    human_authorized?: boolean;
    standing_overrides?: Record<string, number>;
    timeout_providers?: string[];
  }) =>
    jsonFetch<RunState>("/runs", {
      method: "POST",
      body: JSON.stringify(params),
    }),
  getRun: (runId: string) => jsonFetch<RunState>(`/runs/${runId}`),
  stepRun: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/step`, { method: "POST" }),
  executeRun: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/execute`, { method: "POST" }),
  pauseRun: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/pause`, { method: "POST" }),
  resumeRun: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/resume`, { method: "POST" }),
  stopRun: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/stop`, { method: "POST" }),
  deliverLateReply: (
    runId: string,
    body?: { obligation_id?: string; provider_id?: string },
  ) =>
    jsonFetch<RunState>(`/runs/${runId}/late-reply`, {
      method: "POST",
      body: JSON.stringify(body ?? {}),
    }),
  timeoutPending: (runId: string, reason?: string) =>
    jsonFetch<RunState>(`/runs/${runId}/timeout`, {
      method: "POST",
      body: JSON.stringify(reason ? { reason } : {}),
    }),
  injectFault: (runId: string, reason?: string) =>
    jsonFetch<RunState>(`/runs/${runId}/fault`, {
      method: "POST",
      body: JSON.stringify(reason ? { reason } : {}),
    }),
  updateAgentPermissions: (
    runId: string,
    agentId: string,
    permissions: string[],
  ) =>
    jsonFetch<RunState>(`/runs/${runId}/agents/${agentId}/permissions`, {
      method: "PATCH",
      body: JSON.stringify({ permissions }),
    }),
  applyCorrection: (
    runId: string,
    body: { observation: Observation; reason?: string },
  ) =>
    jsonFetch<RunState>(`/runs/${runId}/corrections`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  injectMirrors: (runId: string, count = 100) =>
    jsonFetch<RunState>(`/runs/${runId}/provenance/mirrors`, {
      method: "POST",
      body: JSON.stringify({ count }),
    }),
  addDistinctObservation: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/provenance/distinct-observation`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  injectBrokenAncestry: (runId: string, mode: "missing" | "cycle") =>
    jsonFetch<RunState>(`/runs/${runId}/provenance/broken-ancestry`, {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  evaluateRun: (runId: string) =>
    jsonFetch<EvaluationReport>(`/runs/${runId}/evaluation`),
  getEvents: (runId: string) => jsonFetch<RunEvent[]>(`/runs/${runId}/events`),
  getLedger: (runId: string) => jsonFetch<LedgerEntry[]>(`/runs/${runId}/ledger`),
  getEnvelopes: (runId: string) => jsonFetch<SignedEnvelope[]>(`/runs/${runId}/envelopes`),
  replayRun: (runId: string) =>
    jsonFetch<{ run_id: string; read_only: boolean; events: RunEvent[]; ledger: LedgerEntry[] }>(
      `/runs/${runId}/replay`,
    ),
  listAttacks: () => jsonFetch<AttackCaseSnapshot[]>("/attacks"),
  runAttack: (caseId: string) =>
    jsonFetch<AttackExecutionResult>(`/attacks/${caseId}/run`, {
      method: "POST",
    }),
  resetAttack: (caseId: string) =>
    jsonFetch<AttackCaseSnapshot>(`/attacks/${caseId}/reset`, {
      method: "POST",
    }),
  runAllAttacks: () =>
    jsonFetch<AttackSuiteReport>("/attacks/run-all", { method: "POST" }),
  resetAllAttacks: () =>
    jsonFetch<AttackCaseSnapshot[]>("/attacks/reset", { method: "POST" }),
  getComparison: () => jsonFetch<ComparisonReport>("/comparison"),
  runComparison: () =>
    jsonFetch<ComparisonReport>("/comparison/run", { method: "POST" }),
};
