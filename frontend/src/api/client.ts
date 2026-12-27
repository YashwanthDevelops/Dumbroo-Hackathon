import type { LedgerEntry, RunEvent, RunState, ScenarioMeta, SignedEnvelope } from "../types/domain";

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
  listScenarios: () => jsonFetch<ScenarioMeta[]>("/scenarios"),
  createRun: (params: {
    scenario_id?: string;
    arrival_cutoff?: string;
    inquiry_budget?: number;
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
  stopRun: (runId: string) =>
    jsonFetch<RunState>(`/runs/${runId}/stop`, { method: "POST" }),
  getEvents: (runId: string) => jsonFetch<RunEvent[]>(`/runs/${runId}/events`),
  getLedger: (runId: string) => jsonFetch<LedgerEntry[]>(`/runs/${runId}/ledger`),
  getEnvelopes: (runId: string) => jsonFetch<SignedEnvelope[]>(`/runs/${runId}/envelopes`),
  replayRun: (runId: string) =>
    jsonFetch<{ run_id: string; read_only: boolean; events: RunEvent[]; ledger: LedgerEntry[] }>(
      `/runs/${runId}/replay`,
    ),
};
