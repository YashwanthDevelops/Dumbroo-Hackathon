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
