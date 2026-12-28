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

// ------------------------------------------------------------------
// Issue #12: Autonomous Missions, Persistent Chat & Specialist Spawning
// ------------------------------------------------------------------
export type MissionStatus =
  | "draft"
  | "needs_clarification"
  | "running"
  | "awaiting_approval"
  | "paused"
  | "completed"
  | "stopped"
  | "failed";

export interface MissionAttachment {
  attachment_id: string;
  mission_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  content: string;
  is_fictional: boolean;
  created_at: string;
}

export interface MissionConstraints {
  time_scope: string | null;
  deadline: string | null;
  max_participants: number;
  budget_limit: number;
  evidence_requirements: string[];
  require_independent_review: boolean;
  max_cycles: number;
  max_retries: number;
}

export interface CandidateEvaluation {
  agent_id: string;
  handle: string;
  display_name: string;
  agent_owner: string;
  selected: boolean;
  reasons: string[];
  exclusion_reasons: string[];
  score: number;
  standing?: number;
  is_temporary: boolean;
  expires_at: string | null;
}

export interface AssignmentRecord {
  assignment_id: string;
  mission_id: string;
  plan_version: number;
  task_key: string;
  title: string;
  description: string;
  kind: "coordinate" | "analyze" | "research" | "route" | "verify" | "synthesize";
  required_tools: string[];
  required_skills: string[];
  required_collections: string[];
  depends_on: string[];
  scope_tag: string;
  deadline: string | null;
  estimated_cost: number;
  status:
    | "pending"
    | "assigned"
    | "running"
    | "completed"
    | "reviewed"
    | "refused"
    | "invalidated"
    | "blocked"
    | "failed";
  assigned_agent_id: string | null;
  assigned_handle: string | null;
  assigned_owner: string | null;
  candidate_evaluations: CandidateEvaluation[];
  refused_agent_ids: string[];
  refusal_reason: string | null;
  output_summary: string | null;
  output_data?: Record<string, unknown> & {
    model_work?: {
      provider: string;
      model: string;
      latency_ms: number;
      prompt_tokens: number | null;
      completion_tokens: number | null;
      answer: string;
      tool_summary: string;
      handoffs: Record<string, string>;
    };
  } | null;
  submission_message_id: string | null;
  submission_verified: boolean;
  review_verdict: "approved" | "changes_requested" | "rejected" | null;
  review_notes: string | null;
  invalidated_by_version: number | null;
  invalidation_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface MissionMessage {
  message_id: string;
  mission_id: string;
  seq: number;
  role: "user" | "coordinator" | "system" | "agent";
  sender_label: string;
  agent_id: string | null;
  kind:
    | "chat"
    | "plan_preview"
    | "clarification"
    | "follow_up"
    | "explanation"
    | "proposal"
    | "result"
    | "system";
  content: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface SpecialistProposal {
  proposal_id: string;
  mission_id: string;
  assignment_id: string;
  status: "pending" | "approved" | "rejected" | "expired" | "blocked";
  gap_kind?: "unavailable_expertise" | "forbidden_tool";
  gap_description: string;
  role: string;
  display_name: string;
  handle: string;
  agent_owner: string;
  model_preference: string;
  requested_tools: string[];
  authorized_tools: string[];
  unavailable_tools: string[];
  data_access_collections: string[];
  data_access_attachments: string[];
  estimated_cost: number;
  ttl_minutes: number;
  max_tasks: number;
  limitation_note: string | null;
  created_agent_id: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface TemporarySpecialistMeta {
  agent_id: string;
  workspace_id: string;
  mission_id: string;
  proposal_id: string;
  is_temporary: boolean;
  promoted: boolean;
  expires_at: string;
  max_tasks: number;
  tasks_completed: number;
  created_at: string;
  promoted_at: string | null;
  expired: boolean;
}

export interface InboxMessage {
  inbox_id: string;
  mission_id: string;
  seq: number;
  to_agent_id: string;
  to_handle: string;
  from_agent_id: string | null;
  from_handle: string;
  message_type: string;
  assignment_id: string | null;
  summary: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface MissionEvent {
  event_id: string;
  mission_id: string;
  seq: number;
  event_type: string;
  actor: string;
  summary: string;
  payload: Record<string, unknown>;
  checkpoint_safe: boolean;
  created_at: string;
}

export interface PlanVersionSnapshot {
  version: number;
  summary: string;
  time_scope: string | null;
  constraints: MissionConstraints;
  assignments: Record<string, unknown>[];
  reason: string;
  created_at: string;
}

export interface MissionRecord {
  mission_id: string;
  workspace_id: string;
  title: string;
  objective: string;
  input_mode: "chat" | "structured";
  status: MissionStatus;
  plan_version: number;
  constraints: MissionConstraints;
  budget_used: number;
  budget_reserved?: number;
  ambiguity_flags: string[];
  clarification_prompt: string | null;
  plan_summary: string;
  plan_versions: PlanVersionSnapshot[];
  final_synthesis: string | null;
  last_checkpoint_seq: number;
  recovery_needed: boolean;
  cycles_used: number;
  created_by: string;
  execution_mode?: "keyless" | "model";
  interpretation_mode?: "keyless_deterministic" | "model_backed" | "model_failed";
  interpretation_provider?: string | null;
  interpretation_model?: string | null;
  interpretation_error?: string | null;
  requires_mode_switch_confirmation?: boolean;
  created_at: string;
  updated_at: string;
}

export interface CapabilityHistoryEntry {
  entry_id: string;
  workspace_id: string;
  agent_id: string;
  agent_handle: string;
  agent_owner: string;
  mission_id: string | null;
  assignment_id: string | null;
  obligation: string;
  evidence: Record<string, unknown>;
  attribution: string;
  reason: string;
  delta: number;
  before_standing: number;
  after_standing: number;
  controlled_fault: boolean;
  created_at: string;
}

export interface WithheldClaimRecord {
  claim_id: string;
  mission_id: string;
  assignment_id: string;
  agent_id: string;
  agent_handle: string;
  claim_type: string;
  claimed_summary: string;
  discrepancy: string;
  controlled_fault: boolean;
  replacement_assignment_id: string | null;
  created_at: string;
}

export interface MissionDetail {
  mission: MissionRecord;
  messages: MissionMessage[];
  attachments: MissionAttachment[];
  assignments: AssignmentRecord[];
  proposals: SpecialistProposal[];
  specialists: TemporarySpecialistMeta[];
  capability_history?: CapabilityHistoryEntry[];
  withheld_claims?: WithheldClaimRecord[];
  agent_standings?: Record<string, number>;
  reservations?: Array<{
    reservation_id: string;
    mission_id: string;
    assignment_id: string | null;
    proposal_id: string | null;
    amount: number;
    status: "reserved" | "settled" | "released";
    reason: string;
    settled_at: string | null;
    released_at: string | null;
    created_at: string;
    updated_at: string;
  }>;
  inbox_messages: InboxMessage[];
  events: MissionEvent[];
}

// ------------------------------------------------------------------
// Agent Studio, Knowledge, Memory & Skills (Issue #13)
// ------------------------------------------------------------------
export type VersionStatus = "draft" | "published";
export type MemoryKind = "correction" | "procedure" | "preference" | "fact";

export interface AgentConfigSnapshot {
  display_name: string;
  kind: AgentKind;
  instructions: string;
  model_preference: string;
  working_preferences: WorkingPreferences;
  availability: AvailabilityStatus;
  declared_skills: string[];
  approved_tools: string[];
  approved_knowledge_collections: string[];
}

export interface AgentVersionRecord {
  version_id: string;
  agent_id: string;
  workspace_id: string;
  version_number: number;
  status: VersionStatus;
  label: string;
  change_note: string;
  actor_owner: string;
  config: AgentConfigSnapshot;
  created_at: string;
}

export interface VersionDiffEntry {
  field: string;
  before: unknown;
  after: unknown;
  changed: boolean;
}

export interface VersionComparisonReport {
  agent_id: string;
  from_version: number;
  to_version: number;
  from_status: VersionStatus;
  to_status: VersionStatus;
  changed_fields: string[];
  diffs: VersionDiffEntry[];
}

export interface PublishDraftResult {
  agent: AgentRecord;
  published_version: AgentVersionRecord;
}

export interface AssessmentSuiteInfo {
  suite_id: string;
  skill: string;
  title: string;
  description: string;
  required_tool: string;
  expected_summary: string;
}

export interface AssessmentCheckDetail {
  check_name: string;
  expected: unknown;
  actual: unknown;
  passed: boolean;
  note: string;
}

export interface AssessmentRunRecord {
  assessment_id: string;
  workspace_id: string;
  agent_id: string;
  suite_id: string;
  skill: string;
  required_tool: string;
  status: "verified" | "failed" | "permission_denied";
  score: number;
  checks: AssessmentCheckDetail[];
  evidence_note: string;
  is_sample: boolean;
  assessed_at: string;
}

export interface AgentExpertiseView {
  agent_id: string;
  handle: string;
  display_name: string;
  declared_skills: string[];
  assessed_skills: SkillAssessment[];
  historical_performance: HistoricalPerformance;
  recent_assessments: AssessmentRunRecord[];
}

export interface KnowledgeCollectionRecord {
  collection_id: string;
  workspace_id: string;
  label: string;
  description: string;
  owner: string;
  restricted: boolean;
  document_count: number;
  created_at: string;
}

export interface KnowledgeChunk {
  citation_id: string;
  index: number;
  text: string;
}

export interface KnowledgeDocumentRecord {
  doc_id: string;
  collection_id: string;
  workspace_id: string;
  title: string;
  content: string;
  restricted: boolean;
  chunk_count: number;
  chunks: KnowledgeChunk[];
  uploaded_at: string;
}

export interface KnowledgeCitationHit {
  citation_id: string;
  collection_id: string;
  doc_id: string;
  title: string;
  excerpt: string;
  score: number;
  matched_terms: string[];
}

export interface ScopedKnowledgeSearchResponse {
  workspace_id: string;
  agent_id: string;
  query: string;
  approved_collections: string[];
  searched_collections: string[];
  denied_collections: string[];
  hits: KnowledgeCitationHit[];
}

export interface LeakageCheckChannel {
  channel: "search" | "messages" | "export";
  leaked: boolean;
  canary_found: boolean;
  restricted_doc_ids_found: string[];
  detail: string;
}

export interface LeakageTestReport {
  agent_id: string;
  agent_handle: string;
  restricted_collection_id: string;
  canary_token: string;
  passed: boolean;
  channels: LeakageCheckChannel[];
  checked_at: string;
}

export interface AgentMemoryRecord {
  memory_id: string;
  workspace_id: string;
  agent_id: string;
  kind: MemoryKind;
  title: string;
  content: string;
  trigger_keywords: string[];
  rule_key: string;
  rule_value: Record<string, unknown>;
  source_run_id: string | null;
  active: boolean;
  created_at: string;
}

export interface WorkflowStep {
  step_id: string;
  tool_name: string;
  description: string;
  arguments: Record<string, unknown>;
}

export interface WorkflowRecord {
  workflow_id: string;
  workspace_id: string;
  agent_id: string;
  name: string;
  version: number;
  status: VersionStatus;
  description: string;
  steps: WorkflowStep[];
  created_at: string;
}

export interface MemoryDecisionResult {
  agent_id: string;
  scenario_key: string;
  decision: string;
  baseline_decision: string;
  decision_changed_by_memory: boolean;
  used_memory: AgentMemoryRecord[];
  explanation: string;
  computed_detail: Record<string, unknown>;
  evaluated_at: string;
}
