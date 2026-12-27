import type {
  AttackCaseId,
  DisputeFailureMode,
  EvidenceDomain,
  FreshnessState,
  GraphLayer,
  ObservationPolarity,
  WitnessCaseDetail,
  WitnessCaseSummary,
  WitnessGraphResponse,
} from "../types/witnesses";

const API_BASE = "";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}${body ? `: ${body}` : ""}`);
  }
  return (await res.json()) as T;
}

export const witnessesApi = {
  listCases: (workspaceId = "ws_fictional_education") =>
    req<WitnessCaseSummary[]>(
      `/api/civitas/witnesses/cases?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),

  getCase: (
    caseId: string,
    opts?: {
      q?: string;
      layers?: GraphLayer[];
      domain?: string;
      freshness?: string;
      flaggedOnly?: boolean;
    },
  ) => {
    const params = new URLSearchParams();
    if (opts?.q) params.set("q", opts.q);
    if (opts?.layers && opts.layers.length > 0) params.set("layers", opts.layers.join(","));
    if (opts?.domain) params.set("domain", opts.domain);
    if (opts?.freshness) params.set("freshness", opts.freshness);
    if (opts?.flaggedOnly) params.set("flagged_only", "true");
    const qs = params.toString();
    return req<WitnessCaseDetail>(`/api/civitas/witnesses/cases/${encodeURIComponent(caseId)}${qs ? `?${qs}` : ""}`);
  },

  getGraph: (
    caseId: string,
    opts?: {
      q?: string;
      layers?: GraphLayer[];
      domain?: string;
      freshness?: string;
      flaggedOnly?: boolean;
    },
  ) => {
    const params = new URLSearchParams();
    if (opts?.q) params.set("q", opts.q);
    if (opts?.layers && opts.layers.length > 0) params.set("layers", opts.layers.join(","));
    if (opts?.domain) params.set("domain", opts.domain);
    if (opts?.freshness) params.set("freshness", opts.freshness);
    if (opts?.flaggedOnly) params.set("flagged_only", "true");
    const qs = params.toString();
    return req<WitnessGraphResponse>(`/api/civitas/witnesses/cases/${encodeURIComponent(caseId)}/graph${qs ? `?${qs}` : ""}`);
  },

  injectCopies: (caseId: string, count = 100, freshness: FreshnessState = "stale") =>
    req<WitnessCaseDetail>(`/api/civitas/witnesses/cases/${encodeURIComponent(caseId)}/copies`, {
      method: "POST",
      body: JSON.stringify({ count, freshness }),
    }),

  addObservation: (
    caseId: string,
    payload: {
      domain?: EvidenceDomain;
      polarity?: ObservationPolarity;
      freshness?: FreshnessState;
      scope?: string;
      statement?: string;
      shared_error_tag?: string | null;
      broken_ancestry_mode?: "missing_parent" | "ancestry_cycle" | null;
    },
  ) =>
    req<WitnessCaseDetail>(`/api/civitas/witnesses/cases/${encodeURIComponent(caseId)}/observations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  injectAttack: (caseId: string, attackCaseId: AttackCaseId, includeCorrection = true) =>
    req<WitnessCaseDetail>(`/api/civitas/witnesses/cases/${encodeURIComponent(caseId)}/inject-attack`, {
      method: "POST",
      body: JSON.stringify({ attack_case_id: attackCaseId, include_correction: includeCorrection }),
    }),

  replan: (
    caseId: string,
    payload: {
      failure_mode: DisputeFailureMode;
      reason?: string;
      minute_cost?: number;
      exhaust_resources?: boolean;
    },
  ) =>
    req<WitnessCaseDetail>(`/api/civitas/witnesses/cases/${encodeURIComponent(caseId)}/replan`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
