import type {
  AssignmentRecord,
  InboxMessage,
  MissionMessage,
  MissionRecord,
  SpecialistProposal,
} from "./civitas";

export type OperationMode = "manual" | "supervised" | "autonomous" | "isolated";

export type SourceMode = "keyless_deterministic" | "live_env" | "recorded_replay";

export type ActivityCardKind =
  | "recruitment"
  | "proposal"
  | "specialist_created"
  | "tool_call"
  | "dispute"
  | "verification"
  | "artifact"
  | "intervention";

export interface ArtifactFinding {
  finding_id: string;
  label: string;
  value: unknown;
  unit: string;
  source_ref: string;
  recomputable: boolean;
  recompute_spec: Record<string, unknown>;
  recompute_status: "unverified" | "confirmed" | "changed" | "unavailable";
  recompute_note: string | null;
  last_recomputed_at: string | null;
}

export interface MissionArtifactVersion {
  artifact_id: string;
  mission_id: string;
  version: number;
  title: string;
  filename: string;
  content_type: string;
  format: "markdown" | "json" | "csv";
  content: string;
  sha256: string;
  authors: string[];
  sources: Record<string, unknown>[];
  calculation_refs: Record<string, unknown>[];
  findings: ArtifactFinding[];
  acceptance_status: "pending" | "verified" | "disputed" | "superseded" | "stopped";
  parent_artifact_id: string | null;
  plan_version: number;
  created_at: string;
}

export interface MissionIntervention {
  intervention_id: string;
  mission_id: string;
  intervention_type: string;
  actor: string;
  reason: string;
  target_id: string | null;
  before_state: Record<string, unknown>;
  after_state: Record<string, unknown>;
  created_at: string;
}

export interface MissionControlEvent {
  event_id: string;
  mission_id: string;
  seq: number;
  event_type: string;
  actor: string;
  summary: string;
  card_kind: ActivityCardKind | null;
  linked_agent_id: string | null;
  linked_assignment_id: string | null;
  linked_artifact_id: string | null;
  linked_proposal_id: string | null;
  source_mode: SourceMode;
  latency_ms: number;
  elapsed_ms: number;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface MissionGraphNode {
  id: string;
  node_type: "coordinator" | "assignment" | "agent" | "proposal" | "artifact";
  label: string;
  subtitle: string;
  status: string;
  agent_id: string | null;
  assignment_id: string | null;
  proposal_id: string | null;
  artifact_id: string | null;
  agent_owner: string | null;
  tools: string[];
  latency_ms: number;
  elapsed_ms: number;
  revoked: boolean;
}

export interface MissionGraphEdge {
  id: string;
  source: string;
  target: string;
  edge_type: "depends_on" | "assigned_to" | "proposes" | "produces" | "reviews" | "inbox";
  label: string;
}

export interface MissionGraphSnapshot {
  nodes: MissionGraphNode[];
  edges: MissionGraphEdge[];
}

export interface MissionControlState {
  mission: MissionRecord;
  operation_mode: OperationMode;
  paused: boolean;
  stopped_at: string | null;
  reputation_frozen: boolean;
  credit_frozen: boolean;
  revoked_agent_ids: string[];
  late_replies_blocked: Record<string, unknown>[];
  chart_generation_stopped: boolean;
  source_mode: SourceMode;
  source_mode_label: string;
  replay_safe: boolean;
  last_event_seq: number;
  elapsed_ms: number;
  graph: MissionGraphSnapshot;
  timeline: MissionControlEvent[];
  activity_cards: MissionControlEvent[];
  artifacts: MissionArtifactVersion[];
  interventions: MissionIntervention[];
  assignments: AssignmentRecord[];
  pending_proposals: SpecialistProposal[];
  all_proposals: SpecialistProposal[];
  promoted_agent_ids?: string[];
  messages: MissionMessage[];
  inbox_messages: InboxMessage[];
  changed_task_keys: string[];
  preserved_task_keys: string[];
  last_follow_up_explanation: string | null;
}

export interface MissionReplayResponse {
  mission_id: string;
  source_mode: SourceMode;
  source_mode_label: string;
  total_events: number;
  since_seq: number;
  events: MissionControlEvent[];
}

export interface MissionRecomputeResult {
  mission_id: string;
  artifact_id: string;
  finding_id: string;
  previous_value: unknown;
  recomputed_value: unknown;
  status: "confirmed" | "changed" | "unavailable";
  note: string;
  source_ref: string;
  recomputed_at: string;
}

export interface RestartCheckReport {
  mission_id: string;
  status: string;
  message_count: number;
  duplicate_message_seqs: number;
  assignment_count: number;
  pending_proposal_count: number;
  agent_count_in_mission: number;
  budget_used: number;
  implicit_restart_triggered: boolean;
  reputation_frozen: boolean;
  credit_frozen: boolean;
  idempotent: boolean;
  note: string;
}
