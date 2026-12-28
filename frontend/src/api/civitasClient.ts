import type {
  AgentExpertiseView,
  AgentMemoryRecord,
  AgentRecord,
  AgentVersionRecord,
  AssessmentRunRecord,
  AssessmentSuiteInfo,
  CatalogResponse,
  CreateAgentPayload,
  DiagnosticsReport,
  KnowledgeCollectionRecord,
  KnowledgeDocumentRecord,
  LeakageTestReport,
  MemoryDecisionResult,
  MemoryKind,
  MissionConstraints,
  MissionDetail,
  MissionRecord,
  ModelBenchmarkReport,
  ModelDiscoveryReport,
  PlaygroundRunRecord,
  PlaygroundRunRequest,
  PlaygroundToolDefinition,
  PublishDraftResult,
  QueueSnapshot,
  ScopedKnowledgeSearchResponse,
  SignedSubmissionEnvelope,
  SpecialistProposal,
  TemporarySpecialistMeta,
  VerifySubmissionResult,
  VersionComparisonReport,
  WorkflowRecord,
  WorkflowStep,
  WorkspaceExport,
  WorkspaceRecord,
} from "../types/civitas";

import { requestJson } from "./http";

const BASE = "/api";

const civitasFetch = <T>(url: string, init?: RequestInit): Promise<T> =>
  requestJson<T>(`${BASE}${url}`, init);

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
    qs.set("directory_only", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return civitasFetch<AgentRecord[]>(`/civitas/agents${suffix}`).then(agents =>
      agents.filter(agent => !(agent.is_sample && agent.agent_id.startsWith("agt_edu_")))
    );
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
  discoverModels: (probeTimeout = 3, includeApi = false, ollamaUrl?: string) => {
    const qs = new URLSearchParams({
      probe_timeout: String(probeTimeout),
      include_api: String(includeApi),
    });
    if (ollamaUrl && ollamaUrl.trim()) {
      qs.set("ollama_url", ollamaUrl.trim());
    }
    return civitasFetch<ModelDiscoveryReport>(`/civitas/runtime/models?${qs.toString()}`);
  },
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

  // Missions (Issue #12)
  listMissions: (workspaceId?: string) =>
    civitasFetch<MissionRecord[]>(
      workspaceId
        ? `/civitas/missions?workspace_id=${encodeURIComponent(workspaceId)}`
        : "/civitas/missions",
    ),
  getMission: (missionId: string, afterSeq = 0) =>
    civitasFetch<MissionDetail>(
      `/civitas/missions/${missionId}?after_seq=${afterSeq}`,
    ),
  createMission: (body: {
    workspace_id: string;
    objective: string;
    title?: string;
    input_mode?: "chat" | "structured";
    execution_mode?: "keyless" | "model";
    provider?: string | null;
    model?: string | null;
    ollama_url?: string | null;
    constraints?: Partial<MissionConstraints>;
    attachments?: { filename: string; content_type?: string; content: string }[];
    auto_launch?: boolean;
  }) =>
    civitasFetch<MissionDetail>("/civitas/missions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  switchMissionMode: (
    missionId: string,
    body: {
      execution_mode: "keyless" | "model";
      provider?: string | null;
      model?: string | null;
      auto_launch?: boolean;
    },
  ) =>
    civitasFetch<MissionDetail>(`/civitas/missions/${missionId}/switch-mode`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateMissionPlan: (
    missionId: string,
    body: { objective?: string; constraints?: Partial<MissionConstraints> },
  ) =>
    civitasFetch<MissionDetail>(`/civitas/missions/${missionId}/plan`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  launchMission: (missionId: string) =>
    civitasFetch<MissionDetail>(`/civitas/missions/${missionId}/launch`, {
      method: "POST",
    }),
  followUpMission: (
    missionId: string,
    body: { message: string; execute_immediately?: boolean },
  ) =>
    civitasFetch<MissionDetail>(`/civitas/missions/${missionId}/follow-up`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  stopMission: (missionId: string) =>
    civitasFetch<MissionDetail>(`/civitas/missions/${missionId}/stop`, {
      method: "POST",
    }),
  recoverMission: (missionId: string) =>
    civitasFetch<MissionDetail>(`/civitas/missions/${missionId}/recover`, {
      method: "POST",
    }),
  refuseAssignment: (
    missionId: string,
    assignmentId: string,
    body: { agent_id: string; reason: string; auto_reassign?: boolean },
  ) =>
    civitasFetch<MissionDetail>(
      `/civitas/missions/${missionId}/assignments/${assignmentId}/refuse`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),
  configureProposal: (
    missionId: string,
    proposalId: string,
    body: Partial<{
      display_name: string;
      handle: string;
      agent_owner: string;
      authorized_tools: string[];
      estimated_cost: number;
      ttl_minutes: number;
      max_tasks: number;
    }>,
  ) =>
    civitasFetch<SpecialistProposal>(
      `/civitas/missions/${missionId}/proposals/${proposalId}`,
      {
        method: "PATCH",
        body: JSON.stringify(body),
      },
    ),
  decideProposal: (
    missionId: string,
    proposalId: string,
    body: {
      decision: "approve" | "reject";
      note?: string;
      idempotency_key?: string;
    },
  ) =>
    civitasFetch<MissionDetail>(
      `/civitas/missions/${missionId}/proposals/${proposalId}/decide`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),
  promoteSpecialist: (missionId: string, agentId: string, note?: string) =>
    civitasFetch<TemporarySpecialistMeta>(
      `/civitas/missions/${missionId}/specialists/${agentId}/promote`,
      {
        method: "POST",
        body: JSON.stringify({ note }),
      },
    ),
  injectControlledFault: (
    missionId: string,
    assignmentId: string,
    body: {
      fault_kind:
        | "wrong_mean"
        | "wrong_direction_route"
        | "impersonation"
        | "fabricated_praise"
        | "tampered_submission"
        | "stale_submission"
        | "replay_submission"
        | "honest_uncertainty";
      auto_replace?: boolean;
    },
  ) =>
    civitasFetch<Record<string, unknown>>(
      `/civitas/missions/${missionId}/assignments/${assignmentId}/inject-fault`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),

  // Agent Studio, Knowledge, Memory & Skills (Issue #13)
  listAgentVersions: (agentId: string) =>
    civitasFetch<AgentVersionRecord[]>(
      `/civitas/studio/agents/${agentId}/versions`,
    ),
  saveAgentDraft: (
    agentId: string,
    body: {
      actor_owner: string;
      label?: string;
      change_note?: string;
      display_name?: string;
      instructions?: string;
      model_preference?: string;
      approved_tools?: string[];
      approved_knowledge_collections?: string[];
      declared_skills?: string[];
      working_preferences?: {
        max_concurrent_tasks: number;
        response_style: "concise" | "detailed" | "structured";
        require_evidence_links: boolean;
        preferred_budget_cap: number;
      };
    },
  ) =>
    civitasFetch<AgentVersionRecord>(
      `/civitas/studio/agents/${agentId}/drafts`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  compareAgentVersions: (
    agentId: string,
    fromVersion: number,
    toVersion: number,
  ) =>
    civitasFetch<VersionComparisonReport>(
      `/civitas/studio/agents/${agentId}/versions/compare?from_version=${fromVersion}&to_version=${toVersion}`,
    ),
  publishAgentDraft: (
    agentId: string,
    body: { actor_owner: string; version_number?: number; change_note?: string },
  ) =>
    civitasFetch<PublishDraftResult>(
      `/civitas/studio/agents/${agentId}/publish`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  listAssessmentSuites: () =>
    civitasFetch<AssessmentSuiteInfo[]>("/civitas/studio/assessments/suites"),
  getAgentExpertise: (agentId: string) =>
    civitasFetch<AgentExpertiseView>(
      `/civitas/studio/agents/${agentId}/expertise`,
    ),
  runAssessment: (body: { agent_id: string; suite_id: string }) =>
    civitasFetch<AssessmentRunRecord>("/civitas/studio/assessments/run", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listKnowledgeCollections: (workspaceId?: string) =>
    civitasFetch<KnowledgeCollectionRecord[]>(
      workspaceId
        ? `/civitas/studio/knowledge/collections?workspace_id=${encodeURIComponent(workspaceId)}`
        : "/civitas/studio/knowledge/collections",
    ),
  createKnowledgeCollection: (body: {
    workspace_id: string;
    collection_id: string;
    label: string;
    description?: string;
    owner: string;
    restricted: boolean;
  }) =>
    civitasFetch<KnowledgeCollectionRecord>(
      "/civitas/studio/knowledge/collections",
      { method: "POST", body: JSON.stringify(body) },
    ),
  uploadKnowledgeDocument: (
    collectionId: string,
    body: {
      workspace_id: string;
      title: string;
      content: string;
      doc_id?: string;
      restricted?: boolean;
    },
  ) =>
    civitasFetch<KnowledgeDocumentRecord>(
      `/civitas/studio/knowledge/collections/${encodeURIComponent(collectionId)}/documents`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  searchScopedKnowledge: (body: {
    workspace_id: string;
    agent_id: string;
    query: string;
    collection_ids?: string[];
    top_k?: number;
  }) =>
    civitasFetch<ScopedKnowledgeSearchResponse>(
      "/civitas/studio/knowledge/search",
      { method: "POST", body: JSON.stringify(body) },
    ),
  runLeakageTest: (body: {
    workspace_id: string;
    agent_id: string;
    restricted_collection_id: string;
    canary_token: string;
    query?: string;
  }) =>
    civitasFetch<LeakageTestReport>(
      "/civitas/studio/knowledge/leakage-test",
      { method: "POST", body: JSON.stringify(body) },
    ),
  listAgentMemory: (agentId: string) =>
    civitasFetch<AgentMemoryRecord[]>(
      `/civitas/studio/agents/${agentId}/memory`,
    ),
  createAgentMemory: (body: {
    workspace_id: string;
    agent_id: string;
    kind: MemoryKind;
    title: string;
    content: string;
    trigger_keywords?: string[];
    rule_key?: string;
    rule_value?: Record<string, unknown>;
  }) =>
    civitasFetch<AgentMemoryRecord>("/civitas/studio/memory", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  evaluateMemoryDecision: (body: {
    agent_id: string;
    scenario_key: "route_selection" | "attendance_threshold" | "policy_check";
    inputs?: Record<string, unknown>;
    use_memory?: boolean;
  }) =>
    civitasFetch<MemoryDecisionResult>(
      "/civitas/studio/memory/evaluate-decision",
      { method: "POST", body: JSON.stringify(body) },
    ),
  listAgentWorkflows: (agentId: string) =>
    civitasFetch<WorkflowRecord[]>(
      `/civitas/studio/agents/${agentId}/workflows`,
    ),
  saveAgentWorkflow: (body: {
    workspace_id: string;
    agent_id: string;
    workflow_id?: string;
    name: string;
    description?: string;
    status?: "draft" | "published";
    steps: WorkflowStep[];
    enforce_agent_scope?: boolean;
  }) =>
    civitasFetch<WorkflowRecord>("/civitas/studio/workflows", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
