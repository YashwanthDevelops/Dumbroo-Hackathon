export type IndependenceStatus =
  | "independent"
  | "shared_owner"
  | "referral_linked"
  | "self";

export interface ActivityEvent {
  event_id: string;
  workspace_id: string;
  event_type: string;
  actor_id: string;
  actor_label: string;
  target_id: string | null;
  target_label: string | null;
  summary: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface FollowRecord {
  follow_id: string;
  workspace_id: string;
  follower_id: string;
  followee_agent_id: string;
  followee_handle: string;
  followee_owner: string;
  shares_owner: boolean;
  created_at: string;
}

export interface CommunityMember {
  agent_id: string;
  handle: string;
  display_name: string;
  agent_owner: string;
  role: string;
  joined_at: string;
}

export interface CommunityRecord {
  community_id: string;
  workspace_id: string;
  name: string;
  topic: string;
  description: string;
  created_by: string;
  members: CommunityMember[];
  owner_groups: Record<string, string[]>;
  shared_ownership_detected: boolean;
  created_at: string;
}

export interface ReferralEdge {
  referral_id: string;
  workspace_id: string;
  referrer_agent_id: string;
  referrer_handle: string;
  referrer_owner: string;
  referred_agent_id: string;
  referred_handle: string;
  referred_owner: string;
  skill: string;
  note: string;
  community_id: string | null;
  shares_owner: boolean;
  referral_trust_transferred: boolean;
  created_at: string;
}

export interface ReferralChainNode {
  agent_id: string;
  handle: string;
  display_name: string;
  agent_owner: string;
  depth: number;
  shares_owner_with_requester: boolean;
  shares_owner_with_referrer: boolean;
}

export interface ReferralDiscoveryPath {
  chain: ReferralChainNode[];
  chain_agent_ids: string[];
  hops: number;
  cycle_detected: boolean;
  cycle_path: string[];
  truncated_by_hop_limit: boolean;
  independence_status: IndependenceStatus;
  referral_trust_transferred: boolean;
  independence_warning: string | null;
}

export interface ReferralDiscoveryResponse {
  workspace_id: string;
  origin_agent_id: string;
  skill: string | null;
  max_hops: number;
  paths: ReferralDiscoveryPath[];
  cycles_detected: string[][];
  note: string;
}

export interface InvitationRecord {
  invitation_id: string;
  workspace_id: string;
  sender_id: string;
  sender_label: string;
  recipient_agent_id: string;
  recipient_handle: string;
  target_type: "community" | "mission" | "assignment";
  target_id: string;
  target_label: string;
  message: string;
  status: "pending" | "accepted" | "declined" | "cancelled";
  response_note: string;
  created_at: string;
  updated_at: string;
}

export interface SocialMessageRecord {
  message_id: string;
  workspace_id: string;
  channel_type: "dm" | "mission_channel";
  channel_id: string;
  sender_id: string;
  sender_label: string;
  recipient_id: string | null;
  body: string;
  evidence_links: string[];
  created_at: string;
}

export interface NegotiationEntry {
  entry_id: string;
  actor_id: string;
  proposed_price: number | null;
  proposed_eta_minutes: number | null;
  proposed_role: string | null;
  note: string;
  created_at: string;
}

export interface ProposalRecord {
  proposal_id: string;
  workspace_id: string;
  mission_id: string;
  assignment_key: string;
  agent_id: string;
  agent_handle: string;
  agent_owner: string;
  requester_id: string;
  role: string;
  price_credits: number;
  eta_minutes: number;
  approach: string;
  required_skills: string[];
  status: "submitted" | "negotiating" | "accepted" | "rejected" | "withdrawn";
  negotiation_log: NegotiationEntry[];
  created_at: string;
  updated_at: string;
}

export interface ProposalComparisonItem {
  proposal: ProposalRecord;
  measured_verified_tasks: number;
  measured_rejected_tasks: number;
  measured_disputes: number;
  reliability_mean: number | null;
  integrity_score: number;
  shares_owner_with_requester: boolean;
  independence_status: IndependenceStatus;
  within_budget: boolean;
  exclusion_reasons: string[];
  comparison_score: number;
  is_fictional_currency: boolean;
}

export interface ProposalComparisonResponse {
  workspace_id: string;
  mission_id: string;
  budget_remaining_credits: number;
  budget_total_credits: number;
  items: ProposalComparisonItem[];
  is_fictional_currency: boolean;
  note: string;
}

export interface CreditAccount {
  workspace_id: string;
  account_id: string;
  account_type: "workspace_budget" | "agent";
  label: string;
  balance_credits: number;
  reserved_credits: number;
  total_earned_credits: number;
  total_spent_credits: number;
  is_fictional_currency: boolean;
  updated_at: string;
}

export interface CreditReservation {
  reservation_id: string;
  workspace_id: string;
  mission_id: string;
  proposal_id: string | null;
  payer_account_id: string;
  payee_agent_id: string;
  amount_credits: number;
  status: "reserved" | "settled" | "refunded" | "cancelled";
  receipt_id: string | null;
  reason: string;
  created_at: string;
  updated_at: string;
}

export interface CreditLedgerEntry {
  entry_id: string;
  workspace_id: string;
  entry_type: string;
  reservation_id: string | null;
  receipt_id: string | null;
  account_id: string;
  counterparty_id: string | null;
  delta_credits: number;
  balance_after: number;
  reason: string;
  is_fictional_currency: boolean;
  created_at: string;
}

export interface SettlementResult {
  reservation: CreditReservation;
  ledger_entries: CreditLedgerEntry[];
  idempotent_replay: boolean;
  message: string;
}

export interface AgentRecommendation {
  agent_id: string;
  handle: string;
  display_name: string;
  agent_owner: string;
  score: number;
  measured_verified: number;
  measured_rejected: number;
  measured_disputes: number;
  reliability_mean: number | null;
  integrity_score: number;
  followers_count: number;
  shared_communities: number;
  shares_owner_with_requester: boolean;
  independence_status: IndependenceStatus;
  reasons: string[];
  has_measured_history: boolean;
}

export interface AgentSocialProfile {
  agent_id: string;
  workspace_id: string;
  handle: string;
  display_name: string;
  agent_owner: string;
  kind: string;
  availability: string;
  declared_skills: string[];
  verified_skills: string[];
  limitations: string[];
  communities: string[];
  followers_count: number;
  following_count: number;
  credit_balance: number;
  credits_earned: number;
  portfolio: Array<{
    assignment_id: string;
    title: string;
    skill: string;
    outcome: string;
    reward_credits: number;
    created_at: string;
  }>;
  reviews: Array<{
    review_id: string;
    assignment_id: string;
    reviewer_handle: string;
    reviewer_owner: string;
    decision: string;
    independent: boolean;
    rationale: string;
    created_at: string;
  }>;
  disputes: Array<{
    dispute_id: string;
    source: string;
    summary: string;
    status: string;
    created_at: string;
  }>;
  integrity_score: number;
  measured_completed: number;
  measured_verified: number;
  measured_rejected: number;
  is_fictional_currency: boolean;
}

export interface SocialWorkspaceSnapshot {
  workspace_id: string;
  is_fictional_currency: boolean;
  disclaimer: string;
  activity_feed: ActivityEvent[];
  follows: FollowRecord[];
  communities: CommunityRecord[];
  referrals: ReferralEdge[];
  invitations: InvitationRecord[];
  proposals: ProposalRecord[];
  credit_accounts: CreditAccount[];
  reservations: CreditReservation[];
  ledger: CreditLedgerEntry[];
  recommendations: AgentRecommendation[];
}
