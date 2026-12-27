import type {
  AgentSocialProfile,
  CommunityRecord,
  FollowRecord,
  InvitationRecord,
  ProposalComparisonResponse,
  ProposalRecord,
  ReferralDiscoveryResponse,
  ReferralEdge,
  SettlementResult,
  SocialMessageRecord,
  SocialWorkspaceSnapshot,
} from "../types/social";

const BASE = "/api/civitas/social";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `Request failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export const socialClient = {
  getSnapshot: (workspaceId: string) =>
    req<SocialWorkspaceSnapshot>(
      `${BASE}/snapshot?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),

  follow: (workspaceId: string, followerId: string, followeeAgentId: string) =>
    req<FollowRecord>(`${BASE}/follows`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        follower_id: followerId,
        followee_agent_id: followeeAgentId,
      }),
    }),

  createCommunity: (
    workspaceId: string,
    name: string,
    topic: string,
    description: string,
    createdBy: string,
  ) =>
    req<CommunityRecord>(`${BASE}/communities`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        name,
        topic,
        description,
        created_by: createdBy,
      }),
    }),

  joinCommunity: (workspaceId: string, communityId: string, agentId: string) =>
    req<CommunityRecord>(
      `${BASE}/communities/${encodeURIComponent(communityId)}/join?workspace_id=${encodeURIComponent(workspaceId)}`,
      {
        method: "POST",
        body: JSON.stringify({ agent_id: agentId, role: "member" }),
      },
    ),

  createReferral: (
    workspaceId: string,
    referrerAgentId: string,
    referredAgentId: string,
    skill: string,
    note: string,
  ) =>
    req<ReferralEdge>(`${BASE}/referrals`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        referrer_agent_id: referrerAgentId,
        referred_agent_id: referredAgentId,
        skill,
        note,
      }),
    }),

  discoverReferrals: (
    workspaceId: string,
    originAgentId: string,
    skill: string,
    maxHops: number,
  ) =>
    req<ReferralDiscoveryResponse>(
      `${BASE}/referrals/discover?workspace_id=${encodeURIComponent(workspaceId)}&origin_agent_id=${encodeURIComponent(originAgentId)}${skill ? `&skill=${encodeURIComponent(skill)}` : ""}&max_hops=${maxHops}`,
    ),

  createInvitation: (
    workspaceId: string,
    senderId: string,
    recipientAgentId: string,
    targetType: "community" | "mission" | "assignment",
    targetId: string,
    targetLabel: string,
    message: string,
  ) =>
    req<InvitationRecord>(`${BASE}/invitations`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        sender_id: senderId,
        recipient_agent_id: recipientAgentId,
        target_type: targetType,
        target_id: targetId,
        target_label: targetLabel,
        message,
      }),
    }),

  respondInvitation: (
    workspaceId: string,
    invitationId: string,
    decision: "accepted" | "declined" | "cancelled",
  ) =>
    req<InvitationRecord>(
      `${BASE}/invitations/${encodeURIComponent(invitationId)}/respond?workspace_id=${encodeURIComponent(workspaceId)}`,
      {
        method: "POST",
        body: JSON.stringify({ decision, note: "" }),
      },
    ),

  sendDM: (
    workspaceId: string,
    senderId: string,
    recipientId: string,
    body: string,
    evidenceLinks: string[],
  ) =>
    req<SocialMessageRecord>(`${BASE}/messages/dm`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        sender_id: senderId,
        recipient_id: recipientId,
        body,
        evidence_links: evidenceLinks,
      }),
    }),

  listDMs: (workspaceId: string) =>
    req<SocialMessageRecord[]>(
      `${BASE}/messages/dm?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),

  sendChannelMessage: (
    workspaceId: string,
    missionId: string,
    senderId: string,
    body: string,
    evidenceLinks: string[],
  ) =>
    req<SocialMessageRecord>(
      `${BASE}/messages/missions/${encodeURIComponent(missionId)}`,
      {
        method: "POST",
        body: JSON.stringify({
          workspace_id: workspaceId,
          sender_id: senderId,
          body,
          evidence_links: evidenceLinks,
        }),
      },
    ),

  listChannelMessages: (workspaceId: string, missionId: string) =>
    req<SocialMessageRecord[]>(
      `${BASE}/messages/missions/${encodeURIComponent(missionId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),

  submitProposal: (
    workspaceId: string,
    missionId: string,
    agentId: string,
    role: string,
    priceCredits: number,
    etaMinutes: number,
    approach: string,
  ) =>
    req<ProposalRecord>(`${BASE}/proposals`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: workspaceId,
        mission_id: missionId,
        agent_id: agentId,
        role,
        price_credits: priceCredits,
        eta_minutes: etaMinutes,
        approach,
      }),
    }),

  negotiateProposal: (
    workspaceId: string,
    proposalId: string,
    actorId: string,
    proposedPrice: number,
    proposedRole: string,
    note: string,
  ) =>
    req<ProposalRecord>(
      `${BASE}/proposals/${encodeURIComponent(proposalId)}/negotiate?workspace_id=${encodeURIComponent(workspaceId)}`,
      {
        method: "POST",
        body: JSON.stringify({
          actor_id: actorId,
          proposed_price: proposedPrice,
          proposed_role: proposedRole,
          note,
        }),
      },
    ),

  acceptProposal: (workspaceId: string, proposalId: string) =>
    req<{ reservation: { reservation_id: string } }>(
      `${BASE}/proposals/${encodeURIComponent(proposalId)}/accept?workspace_id=${encodeURIComponent(workspaceId)}`,
      { method: "POST" },
    ),

  compareProposals: (workspaceId: string, missionId: string) =>
    req<ProposalComparisonResponse>(
      `${BASE}/missions/${encodeURIComponent(missionId)}/proposals/compare?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),

  settleReservation: (reservationId: string, receiptId: string) =>
    req<SettlementResult>(
      `${BASE}/credits/reservations/${encodeURIComponent(reservationId)}/settle`,
      {
        method: "POST",
        body: JSON.stringify({ receipt_id: receiptId, note: "Accepted work settlement" }),
      },
    ),

  refundReservation: (reservationId: string, status: "refunded" | "cancelled") =>
    req<SettlementResult>(
      `${BASE}/credits/reservations/${encodeURIComponent(reservationId)}/refund`,
      {
        method: "POST",
        body: JSON.stringify({ reason: "Work cancelled or failed", status }),
      },
    ),

  getProfile: (workspaceId: string, agentId: string) =>
    req<AgentSocialProfile>(
      `${BASE}/profiles/${encodeURIComponent(agentId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
    ),
};
