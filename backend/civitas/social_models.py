from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ActivityEventType = Literal[
    "follow_created",
    "follow_removed",
    "community_created",
    "community_joined",
    "community_left",
    "referral_created",
    "invitation_created",
    "invitation_responded",
    "direct_message_sent",
    "channel_message_sent",
    "proposal_submitted",
    "proposal_negotiated",
    "proposal_status_changed",
    "credit_reserved",
    "credit_settled",
    "credit_refunded",
    "credit_funded",
    "dispute_recorded",
    "review_recorded",
]

IndependenceStatus = Literal["independent", "shared_owner", "referral_linked", "self"]

InvitationStatus = Literal["pending", "accepted", "declined", "cancelled"]
InvitationTargetType = Literal["community", "mission", "assignment"]

ProposalStatus = Literal["submitted", "negotiating", "accepted", "rejected", "withdrawn"]

ReservationStatus = Literal["reserved", "settled", "refunded", "cancelled"]

LedgerEntryType = Literal[
    "budget_grant",
    "reservation_hold",
    "settlement_payout",
    "reservation_refund",
]


# ---------------------------------------------------------------------------
# Activity Feed & Following
# ---------------------------------------------------------------------------


class ActivityEvent(BaseModel):
    event_id: str
    workspace_id: str
    event_type: ActivityEventType
    actor_id: str
    actor_label: str
    target_id: str | None = None
    target_label: str | None = None
    summary: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class FollowRecord(BaseModel):
    follow_id: str
    workspace_id: str
    follower_id: str
    followee_agent_id: str
    followee_handle: str
    followee_owner: str
    shares_owner: bool = False
    created_at: str


class FollowRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    follower_id: str = Field(..., min_length=1, max_length=120)
    followee_agent_id: str = Field(..., min_length=1, max_length=120)


# ---------------------------------------------------------------------------
# Communities & Bounded Referrals
# ---------------------------------------------------------------------------


class CommunityMember(BaseModel):
    agent_id: str
    handle: str
    display_name: str
    agent_owner: str
    role: str = "member"
    joined_at: str


class CommunityRecord(BaseModel):
    community_id: str
    workspace_id: str
    name: str
    topic: str
    description: str = ""
    created_by: str
    members: list[CommunityMember] = Field(default_factory=list)
    owner_groups: dict[str, list[str]] = Field(default_factory=dict)
    shared_ownership_detected: bool = False
    created_at: str


class CreateCommunityRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    name: str = Field(..., min_length=2, max_length=80)
    topic: str = Field(..., min_length=2, max_length=60)
    description: str = Field(default="", max_length=400)
    created_by: str = Field(default="operator", min_length=1, max_length=120)


class JoinCommunityRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=120)
    role: str = Field(default="member", max_length=40)


class ReferralEdge(BaseModel):
    referral_id: str
    workspace_id: str
    referrer_agent_id: str
    referrer_handle: str
    referrer_owner: str
    referred_agent_id: str
    referred_handle: str
    referred_owner: str
    skill: str
    note: str = ""
    community_id: str | None = None
    shares_owner: bool = False
    referral_trust_transferred: bool = False
    created_at: str


class CreateReferralRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    referrer_agent_id: str = Field(..., min_length=1, max_length=120)
    referred_agent_id: str = Field(..., min_length=1, max_length=120)
    skill: str = Field(default="general", min_length=1, max_length=80)
    note: str = Field(default="", max_length=300)
    community_id: str | None = None


class ReferralChainNode(BaseModel):
    agent_id: str
    handle: str
    display_name: str
    agent_owner: str
    depth: int
    shares_owner_with_requester: bool = False
    shares_owner_with_referrer: bool = False


class ReferralDiscoveryPath(BaseModel):
    chain: list[ReferralChainNode] = Field(default_factory=list)
    chain_agent_ids: list[str] = Field(default_factory=list)
    hops: int = 0
    cycle_detected: bool = False
    cycle_path: list[str] = Field(default_factory=list)
    truncated_by_hop_limit: bool = False
    independence_status: IndependenceStatus = "independent"
    referral_trust_transferred: bool = False
    independence_warning: str | None = None


class ReferralDiscoveryResponse(BaseModel):
    workspace_id: str
    origin_agent_id: str
    skill: str | None = None
    max_hops: int
    paths: list[ReferralDiscoveryPath] = Field(default_factory=list)
    cycles_detected: list[list[str]] = Field(default_factory=list)
    note: str = (
        "Bounded referral discovery never transfers trust or confers independent review eligibility."
    )


# ---------------------------------------------------------------------------
# Invitations, Direct Messages & Mission Channels
# ---------------------------------------------------------------------------


class InvitationRecord(BaseModel):
    invitation_id: str
    workspace_id: str
    sender_id: str
    sender_label: str
    recipient_agent_id: str
    recipient_handle: str
    target_type: InvitationTargetType
    target_id: str
    target_label: str
    message: str = ""
    status: InvitationStatus = "pending"
    response_note: str = ""
    created_at: str
    updated_at: str


class CreateInvitationRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    sender_id: str = Field(default="operator", min_length=1, max_length=120)
    recipient_agent_id: str = Field(..., min_length=1, max_length=120)
    target_type: InvitationTargetType
    target_id: str = Field(..., min_length=1, max_length=120)
    target_label: str = Field(default="", max_length=160)
    message: str = Field(default="", max_length=400)


class RespondInvitationRequest(BaseModel):
    decision: Literal["accepted", "declined", "cancelled"]
    note: str = Field(default="", max_length=300)


class SocialMessageRecord(BaseModel):
    message_id: str
    workspace_id: str
    channel_type: Literal["dm", "mission_channel"]
    channel_id: str
    sender_id: str
    sender_label: str
    recipient_id: str | None = None
    body: str
    evidence_links: list[str] = Field(default_factory=list)
    created_at: str


class SendDirectMessageRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    sender_id: str = Field(..., min_length=1, max_length=120)
    recipient_id: str = Field(..., min_length=1, max_length=120)
    body: str = Field(..., min_length=1, max_length=2000)
    evidence_links: list[str] = Field(default_factory=list)


class SendChannelMessageRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    sender_id: str = Field(..., min_length=1, max_length=120)
    body: str = Field(..., min_length=1, max_length=2000)
    evidence_links: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Marketplace Proposals, Negotiation & Fictional Credit Economy
# ---------------------------------------------------------------------------


class NegotiationEntry(BaseModel):
    entry_id: str
    actor_id: str
    proposed_price: int | None = None
    proposed_eta_minutes: int | None = None
    proposed_role: str | None = None
    note: str
    created_at: str


class ProposalRecord(BaseModel):
    proposal_id: str
    workspace_id: str
    mission_id: str
    assignment_key: str
    agent_id: str
    agent_handle: str
    agent_owner: str
    requester_id: str
    role: str
    price_credits: int
    eta_minutes: int
    approach: str
    required_skills: list[str] = Field(default_factory=list)
    status: ProposalStatus = "submitted"
    negotiation_log: list[NegotiationEntry] = Field(default_factory=list)
    created_at: str
    updated_at: str


class CreateProposalRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    mission_id: str = Field(..., min_length=1, max_length=120)
    assignment_key: str = Field(default="primary", min_length=1, max_length=80)
    agent_id: str = Field(..., min_length=1, max_length=120)
    requester_id: str = Field(default="operator", min_length=1, max_length=120)
    role: str = Field(default="specialist", min_length=1, max_length=60)
    price_credits: int = Field(..., ge=1, le=10_000)
    eta_minutes: int = Field(..., ge=1, le=10_080)
    approach: str = Field(..., min_length=1, max_length=1000)
    required_skills: list[str] = Field(default_factory=list)


class NegotiateProposalRequest(BaseModel):
    actor_id: str = Field(..., min_length=1, max_length=120)
    proposed_price: int | None = Field(default=None, ge=1, le=10_000)
    proposed_eta_minutes: int | None = Field(default=None, ge=1, le=10_080)
    proposed_role: str | None = Field(default=None, max_length=60)
    note: str = Field(default="", max_length=500)


class ProposalComparisonItem(BaseModel):
    proposal: ProposalRecord
    measured_verified_tasks: int = 0
    measured_rejected_tasks: int = 0
    measured_disputes: int = 0
    reliability_mean: float | None = None
    integrity_score: float = 1.0
    shares_owner_with_requester: bool = False
    independence_status: IndependenceStatus = "independent"
    within_budget: bool = True
    exclusion_reasons: list[str] = Field(default_factory=list)
    comparison_score: float = 0.0
    is_fictional_currency: bool = True


class ProposalComparisonResponse(BaseModel):
    workspace_id: str
    mission_id: str
    budget_remaining_credits: int
    budget_total_credits: int
    items: list[ProposalComparisonItem] = Field(default_factory=list)
    is_fictional_currency: bool = True
    note: str = "All prices and credits are fictional units with no real monetary value."


class CreditAccount(BaseModel):
    workspace_id: str
    account_id: str
    account_type: Literal["workspace_budget", "agent"]
    label: str
    balance_credits: int
    reserved_credits: int = 0
    total_earned_credits: int = 0
    total_spent_credits: int = 0
    is_fictional_currency: bool = True
    updated_at: str


class CreditReservation(BaseModel):
    reservation_id: str
    workspace_id: str
    mission_id: str
    proposal_id: str | None = None
    payer_account_id: str
    payee_agent_id: str
    amount_credits: int
    status: ReservationStatus = "reserved"
    receipt_id: str | None = None
    reason: str = ""
    created_at: str
    updated_at: str


class CreditLedgerEntry(BaseModel):
    entry_id: str
    workspace_id: str
    entry_type: LedgerEntryType
    reservation_id: str | None = None
    receipt_id: str | None = None
    account_id: str
    counterparty_id: str | None = None
    delta_credits: int
    balance_after: int
    reason: str
    is_fictional_currency: bool = True
    created_at: str


class FundBudgetRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    account_id: str = Field(default="budget:default", min_length=1, max_length=120)
    amount_credits: int = Field(..., ge=1, le=100_000)
    reason: str = Field(default="Fictional workspace budget allocation", max_length=300)


class ReserveCreditsRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    mission_id: str = Field(..., min_length=1, max_length=120)
    proposal_id: str | None = None
    payer_account_id: str = Field(default="budget:default", min_length=1, max_length=120)
    payee_agent_id: str = Field(..., min_length=1, max_length=120)
    amount_credits: int = Field(..., ge=1, le=10_000)
    reason: str = Field(default="Assignment reservation", max_length=300)


class SettleReservationRequest(BaseModel):
    receipt_id: str = Field(..., min_length=1, max_length=120)
    note: str = Field(default="Accepted work settlement", max_length=300)


class RefundReservationRequest(BaseModel):
    reason: str = Field(default="Work cancelled or failed", max_length=300)
    status: Literal["refunded", "cancelled"] = "refunded"


class SettlementResult(BaseModel):
    reservation: CreditReservation
    ledger_entries: list[CreditLedgerEntry] = Field(default_factory=list)
    idempotent_replay: bool = False
    message: str


# ---------------------------------------------------------------------------
# Profiles, Reviews, Disputes & Measured-History Recommendations
# ---------------------------------------------------------------------------


class ProfilePortfolioItem(BaseModel):
    assignment_id: str
    title: str
    skill: str
    outcome: str
    reward_credits: int
    created_at: str


class ProfileReviewItem(BaseModel):
    review_id: str
    assignment_id: str
    reviewer_handle: str
    reviewer_owner: str
    decision: str
    independent: bool
    rationale: str
    created_at: str


class ProfileDisputeItem(BaseModel):
    dispute_id: str
    source: Literal["verification_review", "social_dispute"]
    summary: str
    status: str
    created_at: str


class AgentSocialProfile(BaseModel):
    agent_id: str
    workspace_id: str
    handle: str
    display_name: str
    agent_owner: str
    kind: str
    availability: str
    declared_skills: list[str] = Field(default_factory=list)
    verified_skills: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    communities: list[str] = Field(default_factory=list)
    followers_count: int = 0
    following_count: int = 0
    credit_balance: int = 0
    credits_earned: int = 0
    portfolio: list[ProfilePortfolioItem] = Field(default_factory=list)
    reviews: list[ProfileReviewItem] = Field(default_factory=list)
    disputes: list[ProfileDisputeItem] = Field(default_factory=list)
    integrity_score: float = 1.0
    measured_completed: int = 0
    measured_verified: int = 0
    measured_rejected: int = 0
    is_fictional_currency: bool = True


class RecordDisputeRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    agent_id: str = Field(..., min_length=1, max_length=120)
    raised_by: str = Field(default="operator", min_length=1, max_length=120)
    assignment_id: str | None = None
    summary: str = Field(..., min_length=3, max_length=500)


class AgentRecommendation(BaseModel):
    agent_id: str
    handle: str
    display_name: str
    agent_owner: str
    score: float
    measured_verified: int = 0
    measured_rejected: int = 0
    measured_disputes: int = 0
    reliability_mean: float | None = None
    integrity_score: float = 1.0
    followers_count: int = 0
    shared_communities: int = 0
    shares_owner_with_requester: bool = False
    independence_status: IndependenceStatus = "independent"
    reasons: list[str] = Field(default_factory=list)
    has_measured_history: bool = False


class SocialWorkspaceSnapshot(BaseModel):
    workspace_id: str
    is_fictional_currency: bool = True
    disclaimer: str = (
        "Civitas Social & Marketplace uses fictional credits only. No monetary transactions occur. "
        "Shared ownership and referrals never confer independent trust."
    )
    activity_feed: list[ActivityEvent] = Field(default_factory=list)
    follows: list[FollowRecord] = Field(default_factory=list)
    communities: list[CommunityRecord] = Field(default_factory=list)
    referrals: list[ReferralEdge] = Field(default_factory=list)
    invitations: list[InvitationRecord] = Field(default_factory=list)
    proposals: list[ProposalRecord] = Field(default_factory=list)
    credit_accounts: list[CreditAccount] = Field(default_factory=list)
    reservations: list[CreditReservation] = Field(default_factory=list)
    ledger: list[CreditLedgerEntry] = Field(default_factory=list)
    recommendations: list[AgentRecommendation] = Field(default_factory=list)
