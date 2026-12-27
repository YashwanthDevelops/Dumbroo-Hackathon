export type WorkspaceKind = "empty" | "fictional_education" | "judge";
export type AgentKind = "cognitive" | "computational" | "hybrid";
export type AvailabilityStatus = "available" | "busy" | "offline";

export interface AvatarSpec {
  seed: string;
  initials: string;
  bg_color: string;
  accent_color: string;
  shape: "hex" | "circle" | "rounded";
}

export interface WorkingPreferences {
  max_concurrent_tasks: number;
  response_style: "concise" | "detailed" | "structured";
  require_evidence_links: boolean;
  preferred_budget_cap: number;
}

export interface SkillAssessment {
  skill: string;
  status: "unassessed" | "verified" | "failed";
  score: number | null;
  assessed_at: string | null;
  evidence_note: string;
  is_sample: boolean;
}

export interface CapabilityHistory {
  completed: number;
  verified: number;
  rejected: number;
}

export interface HistoricalPerformance {
  completed_tasks: number;
  verified_tasks: number;
  rejected_tasks: number;
  success_rate: number | null;
  is_sample_history: boolean;
  sample_note: string | null;
  by_capability: Record<string, CapabilityHistory>;
}

export interface WorkspaceRecord {
  workspace_id: string;
  name: string;
  kind: WorkspaceKind;
  description: string;
  is_sample_seeded: boolean;
  sample_label: string | null;
  onboarding_dismissed: boolean;
  reset_count: number;
  agent_count: number;
  created_at: string;
  updated_at: string;
}

export interface AgentRecord {
  agent_id: string;
  workspace_id: string;
  handle: string;
  display_name: string;
  avatar: AvatarSpec;
  agent_owner: string;
  kind: AgentKind;
  instructions: string;
  model_preference: string;
  working_preferences: WorkingPreferences;
  availability: AvailabilityStatus;
  declared_skills: string[];
  assessed_skills: SkillAssessment[];
  historical_performance: HistoricalPerformance;
  approved_tools: string[];
  approved_knowledge_collections: string[];
  is_sample: boolean;
  sample_label: string | null;
  identity_fingerprint: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface CatalogItem {
  id: string;
  label: string;
  description: string;
}

export interface CatalogResponse {
  tools: CatalogItem[];
  knowledge_collections: CatalogItem[];
}

export interface CreateAgentPayload {
  workspace_id: string;
  agent_owner: string;
  handle?: string;
  display_name?: string;
  natural_language_spec?: string;
  kind?: AgentKind;
  instructions?: string;
  model_preference?: string;
  working_preferences?: WorkingPreferences;
  availability?: AvailabilityStatus;
  declared_skills?: string[];
  approved_tools?: string[];
  approved_knowledge_collections?: string[];
  actor_owner?: string;
}

export interface SignedSubmissionEnvelope {
  message_id: string;
  workspace_id: string;
  agent_id: string;
  claimed_handle: string;
  required_tool: string | null;
  nonce: string;
  payload: Record<string, unknown>;
  payload_hash: string;
  signature: string;
  identity_fingerprint: string;
}

export interface VerifySubmissionResult {
  authenticated: boolean;
  authorized: boolean;
  accepted: boolean;
  reason: string;
  error_code: string | null;
  agent_id: string;
  claimed_handle: string;
  verified_owner: string | null;
  identity_fingerprint: string | null;
  required_tool: string | null;
}

export interface DiagnosticCheck {
  name: string;
  status: "ok" | "degraded" | "error";
  summary: string;
  detail: Record<string, unknown>;
  remediation: string | null;
}

export interface ProviderDiagnostic {
  provider: string;
  status: "ready" | "configured" | "unavailable" | "not_configured";
  mode: "keyless" | "local" | "cloud_env";
  summary: string;
  remediation: string | null;
}

export interface DiagnosticsReport {
  status: "healthy" | "degraded" | "error";
  checked_at: string;
  python_version: string;
  db_path: string;
  dependencies: DiagnosticCheck[];
  storage: DiagnosticCheck;
  connectivity: DiagnosticCheck;
  providers: ProviderDiagnostic[];
  runtime_queues: Record<string, unknown>;
  actionable_steps: string[];
}

export interface WorkspaceExport {
  exported_at: string;
  workspace: WorkspaceRecord;
  agents: AgentRecord[];
  secrets_redacted: boolean;
}

// ------------------------------------------------------------------
// Issue #11: AI Runtime, Model Discovery, Benchmark & Playground
// ------------------------------------------------------------------
export type ExecutionMode = "cognitive" | "computational" | "hybrid";
export type ProviderKind =
  | "ollama"
  | "openai"
  | "gemini"
  | "openai_compatible"
  | "keyless";
export type RunOutcomeStatus =
  | "completed"
  | "abstained"
  | "failed"
  | "cancelled"
  | "timed_out"
  | "permission_denied";

export interface DiscoveredModel {
  name: string;
  provider: ProviderKind;
  size_bytes: number | null;
  parameter_size: string | null;
  quantization: string | null;
  context_length: number | null;
  family: string | null;
  runner: string | null;
  capabilities: string[];
  available: boolean;
  error: string | null;
}

export interface OptionalProviderStatus {
  provider: "openai" | "gemini" | "openai_compatible" | "keyless";
  configured: boolean;
  default_model: string;
  base_url: string | null;
  credential_env_vars: string[];
  summary: string;
}

export interface ModelDiscoveryReport {
  checked_at: string;
  ollama_url: string;
  ollama_available: boolean;
  ollama_error: string | null;
  models: DiscoveredModel[];
  optional_providers: OptionalProviderStatus[];
}

export interface BenchmarkCheckResult {
  case_name: string;
  category:
    | "load"
    | "latency"
    | "structured_output"
    | "tool_choice"
    | "concurrency";
  passed: boolean;
  latency_ms: number | null;
  detail: string;
  error: string | null;
}

export interface ReliabilitySummary {
  passed: number;
  total: number;
  rate: number | null;
  failures: string[];
}

export interface ConcurrencyBenchmark {
  concurrent_requests: number;
  succeeded: number;
  failed: number;
  total_wall_ms: number | null;
  errors: string[];
}

export interface ModelBenchmarkReport {
  benchmark_id: string;
  provider: "ollama";
  model: string;
  status: "ok" | "partial" | "failed";
  started_at: string;
  completed_at: string;
  load_time_ms: number | null;
  cold_latency_ms: number | null;
  warm_latency_ms: number | null;
  memory_bytes_vram: number | null;
  memory_bytes_total: number | null;
  memory_note: string;
  structured_output: ReliabilitySummary;
  tool_choice: ReliabilitySummary;
  concurrency: ConcurrencyBenchmark;
  checks: BenchmarkCheckResult[];
  failures: string[];
}

export interface PlaygroundToolDefinition {
  id: string;
  label: string;
  description: string;
  input_schema: Record<string, unknown>;
  offline_capable: boolean;
}

export interface PlaygroundToolCallReceipt {
  call_id: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  authorized: boolean;
  decision_reason: string;
  status: "executed" | "denied" | "error";
  result: Record<string, unknown> | null;
  error: string | null;
  latency_ms: number;
  started_at: string;
  completed_at: string;
}

export interface PlaygroundTurn {
  turn_index: number;
  phase: "plan" | "tool_execution" | "observe" | "finalize" | "abstain" | "error";
  context_scope: "cognitive" | "computational" | "tool_sandbox";
  input_preview: string;
  raw_output_preview: string | null;
  parsed_action: Record<string, unknown> | null;
  decision_summary: string;
  latency_ms: number;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  retry_count: number;
  status: "ok" | "abstained" | "denied" | "failed" | "cancelled" | "timed_out";
  error: string | null;
}

export interface QueueSnapshot {
  queue_name: ExecutionMode;
  max_size: number;
  max_concurrent: number;
  active: number;
  waiting: number;
  wait_ms: number;
  total_completed: number;
  total_rejected: number;
  rejected_due_to_full: boolean;
}

export interface PlaygroundRunRecord {
  run_id: string;
  workspace_id: string;
  agent_id: string | null;
  agent_handle: string | null;
  execution_mode: ExecutionMode;
  provider: ProviderKind;
  requested_model: string | null;
  actual_model: string | null;
  status: RunOutcomeStatus;
  objective: string;
  permitted_inputs_summary: Record<string, unknown>;
  distinct_contexts: Record<string, string>;
  queue_metrics: QueueSnapshot;
  turns: PlaygroundTurn[];
  tool_receipts: PlaygroundToolCallReceipt[];
  computed_result: Record<string, unknown> | null;
  final_answer: string | null;
  abstention_reason: string | null;
  error: string | null;
  error_code: string | null;
  timing: {
    started_at: string;
    completed_at: string;
    total_ms: number;
    inference_ms: number;
    tool_ms: number;
  };
  usage: {
    prompt_tokens: number | null;
    completion_tokens: number | null;
    total_tokens: number | null;
    measured: boolean;
    note: string;
  };
  bounds: {
    max_turns: number;
    max_retries: number;
    timeout_seconds: number;
    turns_used: number;
    retries_used: number;
  };
  is_replay: boolean;
  recorded_fallback_used: boolean;
}

export interface PlaygroundRunRequest {
  workspace_id: string;
  agent_id?: string | null;
  execution_mode: ExecutionMode;
  provider: ProviderKind;
  model?: string | null;
  objective: string;
  fictional_input: Record<string, unknown>;
  allowed_tools?: string[] | null;
  preferred_tool?: string | null;
  max_turns?: number;
  max_retries?: number;
  timeout_seconds?: number;
  inject_fault?: "none" | "malformed_json" | "timeout" | "unavailable";
}
