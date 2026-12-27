from __future__ import annotations

from collections import deque
import threading
from typing import Any

from backend.civitas.models import AgentRecord
from backend.civitas.service import (
    CivitasConflictError,
    CivitasError,
    CivitasNotFoundError,
    CivitasService,
)
from backend.civitas.social_models import (
    ActivityEvent,
    AgentRecommendation,
    AgentSocialProfile,
    CommunityMember,
    CommunityRecord,
    CreateCommunityRequest,
    CreateInvitationRequest,
    CreateProposalRequest,
    CreateReferralRequest,
    CreditAccount,
    CreditLedgerEntry,
    CreditReservation,
    FollowRecord,
    FollowRequest,
    FundBudgetRequest,
    IndependenceStatus,
    InvitationRecord,
    JoinCommunityRequest,
    NegotiateProposalRequest,
    NegotiationEntry,
    ProfileDisputeItem,
    ProfilePortfolioItem,
    ProfileReviewItem,
    ProposalComparisonItem,
    ProposalComparisonResponse,
    ProposalRecord,
    RecordDisputeRequest,
    ReferralChainNode,
    ReferralDiscoveryPath,
    ReferralDiscoveryResponse,
    ReferralEdge,
    RefundReservationRequest,
    ReserveCreditsRequest,
    RespondInvitationRequest,
    SendChannelMessageRequest,
    SendDirectMessageRequest,
    SettleReservationRequest,
    SettlementResult,
    SocialMessageRecord,
    SocialWorkspaceSnapshot,
)
from backend.civitas.social_store import CivitasSocialStore, _new_id, _utc_now
from backend.civitas.verification_store import CivitasVerificationStore


DEFAULT_BUDGET_ACCOUNT_ID = "budget:default"
DEFAULT_BUDGET_CREDITS = 200


class CivitasSocialService:
    """Domain service for Civitas social network, marketplace, and fictional credit economy (#17)."""

    def __init__(
        self,
        civitas: CivitasService,
        social_store: CivitasSocialStore,
        verification_store: CivitasVerificationStore | None = None,
    ) -> None:
        self._civitas = civitas
        self._store = social_store
        self._verification = verification_store
        self._civitas_lock = threading.RLock()

    def _require_workspace(self, workspace_id: str) -> None:
        with self._civitas_lock:
            self._civitas.get_workspace(workspace_id)

    def _agent_map(self, workspace_id: str) -> dict[str, AgentRecord]:
        with self._civitas_lock:
            agents = self._civitas.search_agents(workspace_id=workspace_id)
        return {a.agent_id: a for a in agents}

    def _require_agent(self, workspace_id: str, agent_id: str) -> AgentRecord:
        amap = self._agent_map(workspace_id)
        agent = amap.get(agent_id)
        if not agent:
            raise CivitasNotFoundError(
                f"Agent '{agent_id}' not found in workspace '{workspace_id}'."
            )
        return agent

    def _resolve_actor_label(self, workspace_id: str, actor_id: str) -> tuple[str, str | None]:
        if actor_id in ("operator", "requester", "admin"):
            return actor_id.capitalize(), actor_id
        amap = self._agent_map(workspace_id)
        if actor_id in amap:
            return f"@{amap[actor_id].handle}", amap[actor_id].agent_owner
        return actor_id, None

    def _ensure_default_accounts(self, workspace_id: str) -> None:
        self._store.ensure_account(
            workspace_id=workspace_id,
            account_id=DEFAULT_BUDGET_ACCOUNT_ID,
            account_type="workspace_budget",
            label="Workspace Mission Budget (Fictional Credits)",
            initial_balance=DEFAULT_BUDGET_CREDITS,
        )
        for agent in self._agent_map(workspace_id).values():
            self._store.ensure_account(
                workspace_id=workspace_id,
                account_id=agent.agent_id,
                account_type="agent",
                label=f"@{agent.handle} ({agent.display_name})",
                initial_balance=0,
            )

    def _measured_metrics_for_agent(
        self, workspace_id: str, agent: AgentRecord
    ) -> dict[str, Any]:
        """Compute strictly measured history signals for an agent from verification + social stores."""
        verified_tasks = int(agent.historical_performance.verified_tasks)
        completed_tasks = int(agent.historical_performance.completed_tasks)
        rejected_tasks = int(agent.historical_performance.rejected_tasks)
        reliability_mean: float | None = None
        integrity_score = 1.0
        dispute_count = len(self._store.list_disputes(workspace_id, agent.agent_id))
        reviews: list[ProfileReviewItem] = []
        disputes: list[ProfileDisputeItem] = []
        portfolio: list[ProfilePortfolioItem] = []

        for d in self._store.list_disputes(workspace_id, agent.agent_id):
            disputes.append(
                ProfileDisputeItem(
                    dispute_id=d["dispute_id"],
                    source="social_dispute",
                    summary=d["summary"],
                    status=d["status"],
                    created_at=d["created_at"],
                )
            )

        if self._verification is not None:
            rep_rows = self._verification.list_skill_reputation_rows(workspace_id)
            alpha_sum = 0.0
            beta_sum = 0.0
            v_count = 0
            r_count = 0
            for row in rep_rows:
                if row["agent_id"] == agent.agent_id:
                    alpha_sum += float(row["alpha"])
                    beta_sum += float(row["beta"])
                    v_count += int(row["verified_successes"])
                    r_count += int(row["verified_failures"])
            if v_count + r_count > 0:
                reliability_mean = round(alpha_sum / (alpha_sum + beta_sum), 4)
                verified_tasks = max(verified_tasks, v_count)
                rejected_tasks = max(rejected_tasks, r_count)

            for irec in self._verification.list_integrity_records(workspace_id):
                if irec.agent_id == agent.agent_id:
                    integrity_score = float(irec.integrity_score)
                    break

            for asgn in self._verification.list_assignments(workspace_id):
                if asgn.assigned_agent_id != agent.agent_id:
                    continue
                if asgn.canonical_outcome:
                    portfolio.append(
                        ProfilePortfolioItem(
                            assignment_id=asgn.assignment_id,
                            title=asgn.title,
                            skill=asgn.skill,
                            outcome=asgn.canonical_outcome,
                            reward_credits=asgn.reward_credits,
                            created_at=asgn.created_at,
                        )
                    )
                for rev in self._verification.list_reviews_for_assignment(asgn.assignment_id):
                    reviews.append(
                        ProfileReviewItem(
                            review_id=rev.review_id,
                            assignment_id=rev.assignment_id,
                            reviewer_handle=rev.reviewer_handle,
                            reviewer_owner=rev.reviewer_owner,
                            decision=rev.decision,
                            independent=rev.independent,
                            rationale=rev.rationale,
                            created_at=rev.created_at,
                        )
                    )
                    if rev.decision == "reject" or rev.is_alias_or_collusion:
                        dispute_count += 1
                        disputes.append(
                            ProfileDisputeItem(
                                dispute_id=rev.review_id,
                                source="verification_review",
                                summary=rev.rejection_reason or rev.rationale,
                                status="rejected" if rev.decision == "reject" else "flagged",
                                created_at=rev.created_at,
                            )
                        )

        has_history = (verified_tasks + rejected_tasks + completed_tasks) > 0
        if reliability_mean is None and (verified_tasks + rejected_tasks) > 0:
            reliability_mean = round((verified_tasks + 1.0) / (verified_tasks + rejected_tasks + 2.0), 4)

        return {
            "completed_tasks": completed_tasks,
            "verified_tasks": verified_tasks,
            "rejected_tasks": rejected_tasks,
            "reliability_mean": reliability_mean,
            "integrity_score": integrity_score,
            "dispute_count": dispute_count,
            "has_history": has_history,
            "portfolio": portfolio,
            "reviews": reviews,
            "disputes": disputes,
        }

    # ------------------------------------------------------------------
    # Activity Feed & Following
    # ------------------------------------------------------------------

    def list_activity(self, workspace_id: str, limit: int = 100) -> list[ActivityEvent]:
        self._require_workspace(workspace_id)
        return self._store.list_activity(workspace_id, limit=limit)

    def follow_agent(self, req: FollowRequest) -> FollowRecord:
        self._require_workspace(req.workspace_id)
        followee = self._require_agent(req.workspace_id, req.followee_agent_id)
        if req.follower_id == req.followee_agent_id:
            raise CivitasError("An agent cannot follow itself.")
        follower_label, follower_owner = self._resolve_actor_label(req.workspace_id, req.follower_id)
        shares_owner = bool(follower_owner and follower_owner == followee.agent_owner)
        rec = FollowRecord(
            follow_id=_new_id("fol"),
            workspace_id=req.workspace_id,
            follower_id=req.follower_id,
            followee_agent_id=followee.agent_id,
            followee_handle=followee.handle,
            followee_owner=followee.agent_owner,
            shares_owner=shares_owner,
            created_at=_utc_now(),
        )
        saved = self._store.upsert_follow(rec)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="follow_created",
            actor_id=req.follower_id,
            actor_label=follower_label,
            target_id=followee.agent_id,
            target_label=f"@{followee.handle}",
            summary=(
                f"{follower_label} followed @{followee.handle}"
                + (" (shared owner — does not confer independent trust)" if shares_owner else "")
            ),
            metadata={"shares_owner": shares_owner},
        )
        return saved

    def unfollow_agent(self, workspace_id: str, follower_id: str, followee_agent_id: str) -> bool:
        self._require_workspace(workspace_id)
        removed = self._store.delete_follow(workspace_id, follower_id, followee_agent_id)
        if removed:
            follower_label, _ = self._resolve_actor_label(workspace_id, follower_id)
            self._store.add_activity(
                workspace_id=workspace_id,
                event_type="follow_removed",
                actor_id=follower_id,
                actor_label=follower_label,
                target_id=followee_agent_id,
                summary=f"{follower_label} unfollowed {followee_agent_id}",
            )
        return removed

    # ------------------------------------------------------------------
    # Communities & Bounded Referrals
    # ------------------------------------------------------------------

    def create_community(self, req: CreateCommunityRequest) -> CommunityRecord:
        self._require_workspace(req.workspace_id)
        rec = self._store.create_community(
            workspace_id=req.workspace_id,
            name=req.name,
            topic=req.topic,
            description=req.description,
            created_by=req.created_by,
        )
        actor_label, _ = self._resolve_actor_label(req.workspace_id, req.created_by)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="community_created",
            actor_id=req.created_by,
            actor_label=actor_label,
            target_id=rec.community_id,
            target_label=rec.name,
            summary=f"Created community '{rec.name}' ({rec.topic})",
        )
        return rec

    def join_community(
        self, workspace_id: str, community_id: str, req: JoinCommunityRequest
    ) -> CommunityRecord:
        self._require_workspace(workspace_id)
        agent = self._require_agent(workspace_id, req.agent_id)
        comm = self._store.get_community(community_id)
        if not comm or comm.workspace_id != workspace_id:
            raise CivitasNotFoundError(f"Community '{community_id}' not found.")
        updated = self._store.add_community_member(
            community_id,
            CommunityMember(
                agent_id=agent.agent_id,
                handle=agent.handle,
                display_name=agent.display_name,
                agent_owner=agent.agent_owner,
                role=req.role,
                joined_at=_utc_now(),
            ),
        )
        self._store.add_activity(
            workspace_id=workspace_id,
            event_type="community_joined",
            actor_id=agent.agent_id,
            actor_label=f"@{agent.handle}",
            target_id=updated.community_id,
            target_label=updated.name,
            summary=(
                f"@{agent.handle} joined '{updated.name}'"
                + (" (shared ownership detected in community)" if updated.shared_ownership_detected else "")
            ),
            metadata={"shared_ownership_detected": updated.shared_ownership_detected},
        )
        return updated

    def leave_community(self, workspace_id: str, community_id: str, agent_id: str) -> bool:
        self._require_workspace(workspace_id)
        comm = self._store.get_community(community_id)
        if not comm or comm.workspace_id != workspace_id:
            raise CivitasNotFoundError(f"Community '{community_id}' not found.")
        removed = self._store.remove_community_member(community_id, agent_id)
        if removed:
            label, _ = self._resolve_actor_label(workspace_id, agent_id)
            self._store.add_activity(
                workspace_id=workspace_id,
                event_type="community_left",
                actor_id=agent_id,
                actor_label=label,
                target_id=community_id,
                target_label=comm.name,
                summary=f"{label} left community '{comm.name}'",
            )
        return removed

    def create_referral(self, req: CreateReferralRequest) -> ReferralEdge:
        self._require_workspace(req.workspace_id)
        referrer = self._require_agent(req.workspace_id, req.referrer_agent_id)
        referred = self._require_agent(req.workspace_id, req.referred_agent_id)
        if referrer.agent_id == referred.agent_id:
            raise CivitasError("An agent cannot refer itself.")
        shares_owner = referrer.agent_owner == referred.agent_owner
        edge = ReferralEdge(
            referral_id=_new_id("ref"),
            workspace_id=req.workspace_id,
            referrer_agent_id=referrer.agent_id,
            referrer_handle=referrer.handle,
            referrer_owner=referrer.agent_owner,
            referred_agent_id=referred.agent_id,
            referred_handle=referred.handle,
            referred_owner=referred.agent_owner,
            skill=req.skill.strip(),
            note=req.note.strip(),
            community_id=req.community_id,
            shares_owner=shares_owner,
            referral_trust_transferred=False,
            created_at=_utc_now(),
        )
        saved = self._store.add_referral(edge)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="referral_created",
            actor_id=referrer.agent_id,
            actor_label=f"@{referrer.handle}",
            target_id=referred.agent_id,
            target_label=f"@{referred.handle}",
            summary=(
                f"@{referrer.handle} referred @{referred.handle} for '{edge.skill}'"
                + (" (shared owner — no independent trust)" if shares_owner else " (no trust transferred)")
            ),
            metadata={"shares_owner": shares_owner, "referral_trust_transferred": False},
        )
        return saved

    def discover_referrals(
        self,
        workspace_id: str,
        origin_agent_id: str,
        skill: str | None = None,
        max_hops: int = 3,
    ) -> ReferralDiscoveryResponse:
        self._require_workspace(workspace_id)
        amap = self._agent_map(workspace_id)
        origin = amap.get(origin_agent_id)
        if not origin:
            raise CivitasNotFoundError(
                f"Origin agent '{origin_agent_id}' not found in workspace '{workspace_id}'."
            )
        bounded_hops = max(1, min(max_hops, 6))
        edges = self._store.list_referrals(workspace_id)
        if skill:
            edges = [e for e in edges if e.skill.lower() == skill.lower()]

        adjacency: dict[str, list[ReferralEdge]] = {}
        for e in edges:
            adjacency.setdefault(e.referrer_agent_id, []).append(e)

        origin_node = ReferralChainNode(
            agent_id=origin.agent_id,
            handle=origin.handle,
            display_name=origin.display_name,
            agent_owner=origin.agent_owner,
            depth=0,
            shares_owner_with_requester=True,
            shares_owner_with_referrer=False,
        )

        paths: list[ReferralDiscoveryPath] = []
        cycles: list[list[str]] = []

        queue: deque[list[ReferralChainNode]] = deque([[origin_node]])
        while queue:
            chain = queue.popleft()
            current = chain[-1]
            visited_ids = [n.agent_id for n in chain]
            outgoing = adjacency.get(current.agent_id, [])

            for edge in outgoing:
                target_id = edge.referred_agent_id
                target = amap.get(target_id)
                if not target:
                    continue
                if target_id in visited_ids:
                    cycle_start = visited_ids.index(target_id)
                    cycle_path = visited_ids[cycle_start:] + [target_id]
                    if cycle_path not in cycles:
                        cycles.append(cycle_path)
                    paths.append(
                        ReferralDiscoveryPath(
                            chain=chain,
                            chain_agent_ids=visited_ids,
                            hops=len(chain) - 1,
                            cycle_detected=True,
                            cycle_path=cycle_path,
                            truncated_by_hop_limit=False,
                            independence_status="shared_owner"
                            if edge.shares_owner
                            else "referral_linked",
                            referral_trust_transferred=False,
                            independence_warning=(
                                f"Referral cycle detected ({' -> '.join(cycle_path)}). "
                                "Traversal halted; referral confers zero independent trust."
                            ),
                        )
                    )
                    continue

                next_depth = current.depth + 1
                shares_with_origin = target.agent_owner == origin.agent_owner
                shares_with_ref = target.agent_owner == current.agent_owner
                node = ReferralChainNode(
                    agent_id=target.agent_id,
                    handle=target.handle,
                    display_name=target.display_name,
                    agent_owner=target.agent_owner,
                    depth=next_depth,
                    shares_owner_with_requester=shares_with_origin,
                    shares_owner_with_referrer=shares_with_ref,
                )
                new_chain = chain + [node]
                ind_status: IndependenceStatus = (
                    "shared_owner" if (shares_with_origin or shares_with_ref) else "referral_linked"
                )
                warning = (
                    "Shared ownership detected along referral chain — cannot serve as independent reviewer."
                    if (shares_with_origin or shares_with_ref)
                    else "Referral link discovered candidate, but transfers zero trust."
                )
                truncated = next_depth >= bounded_hops and bool(adjacency.get(target_id))
                paths.append(
                    ReferralDiscoveryPath(
                        chain=new_chain,
                        chain_agent_ids=[n.agent_id for n in new_chain],
                        hops=next_depth,
                        cycle_detected=False,
                        cycle_path=[],
                        truncated_by_hop_limit=truncated,
                        independence_status=ind_status,
                        referral_trust_transferred=False,
                        independence_warning=warning,
                    )
                )
                if next_depth < bounded_hops:
                    queue.append(new_chain)

        return ReferralDiscoveryResponse(
            workspace_id=workspace_id,
            origin_agent_id=origin_agent_id,
            skill=skill,
            max_hops=bounded_hops,
            paths=paths,
            cycles_detected=cycles,
        )

    # ------------------------------------------------------------------
    # Invitations, Direct Messages & Mission Channels
    # ------------------------------------------------------------------

    def create_invitation(self, req: CreateInvitationRequest) -> InvitationRecord:
        self._require_workspace(req.workspace_id)
        recipient = self._require_agent(req.workspace_id, req.recipient_agent_id)
        sender_label, _ = self._resolve_actor_label(req.workspace_id, req.sender_id)
        now = _utc_now()
        inv = InvitationRecord(
            invitation_id=_new_id("inv"),
            workspace_id=req.workspace_id,
            sender_id=req.sender_id,
            sender_label=sender_label,
            recipient_agent_id=recipient.agent_id,
            recipient_handle=recipient.handle,
            target_type=req.target_type,
            target_id=req.target_id,
            target_label=req.target_label or req.target_id,
            message=req.message.strip(),
            status="pending",
            created_at=now,
            updated_at=now,
        )
        saved = self._store.save_invitation(inv)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="invitation_created",
            actor_id=req.sender_id,
            actor_label=sender_label,
            target_id=recipient.agent_id,
            target_label=f"@{recipient.handle}",
            summary=f"Invited @{recipient.handle} to {req.target_type} '{inv.target_label}'",
        )
        return saved

    def respond_invitation(
        self, workspace_id: str, invitation_id: str, req: RespondInvitationRequest
    ) -> InvitationRecord:
        self._require_workspace(workspace_id)
        inv = self._store.get_invitation(invitation_id)
        if not inv or inv.workspace_id != workspace_id:
            raise CivitasNotFoundError(f"Invitation '{invitation_id}' not found.")
        if inv.status != "pending":
            raise CivitasConflictError(f"Invitation '{invitation_id}' is already {inv.status}.")
        inv.status = req.decision
        inv.response_note = req.note.strip()
        inv.updated_at = _utc_now()
        saved = self._store.save_invitation(inv)
        if req.decision == "accepted" and inv.target_type == "community":
            comm = self._store.get_community(inv.target_id)
            if comm and comm.workspace_id == workspace_id:
                try:
                    self.join_community(
                        workspace_id,
                        inv.target_id,
                        JoinCommunityRequest(agent_id=inv.recipient_agent_id, role="member"),
                    )
                except CivitasError:
                    pass
        self._store.add_activity(
            workspace_id=workspace_id,
            event_type="invitation_responded",
            actor_id=inv.recipient_agent_id,
            actor_label=f"@{inv.recipient_handle}",
            target_id=inv.invitation_id,
            target_label=inv.target_label,
            summary=f"@{inv.recipient_handle} {req.decision} invitation to '{inv.target_label}'",
        )
        return saved

    def send_direct_message(self, req: SendDirectMessageRequest) -> SocialMessageRecord:
        self._require_workspace(req.workspace_id)
        sender_label, _ = self._resolve_actor_label(req.workspace_id, req.sender_id)
        recipient_label, _ = self._resolve_actor_label(req.workspace_id, req.recipient_id)
        pair = sorted([req.sender_id, req.recipient_id])
        channel_id = f"dm:{pair[0]}:{pair[1]}"
        msg = SocialMessageRecord(
            message_id=_new_id("msg"),
            workspace_id=req.workspace_id,
            channel_type="dm",
            channel_id=channel_id,
            sender_id=req.sender_id,
            sender_label=sender_label,
            recipient_id=req.recipient_id,
            body=req.body.strip(),
            evidence_links=[l.strip() for l in req.evidence_links if l.strip()],
            created_at=_utc_now(),
        )
        saved = self._store.add_message(msg)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="direct_message_sent",
            actor_id=req.sender_id,
            actor_label=sender_label,
            target_id=req.recipient_id,
            target_label=recipient_label,
            summary=f"{sender_label} sent a direct message to {recipient_label}",
        )
        return saved

    def list_direct_messages(
        self, workspace_id: str, actor_a: str | None = None, actor_b: str | None = None
    ) -> list[SocialMessageRecord]:
        self._require_workspace(workspace_id)
        if actor_a and actor_b:
            pair = sorted([actor_a, actor_b])
            return self._store.list_messages(workspace_id, "dm", f"dm:{pair[0]}:{pair[1]}")
        return self._store.list_messages(workspace_id, "dm")

    def send_channel_message(
        self, mission_id: str, req: SendChannelMessageRequest
    ) -> SocialMessageRecord:
        self._require_workspace(req.workspace_id)
        sender_label, _ = self._resolve_actor_label(req.workspace_id, req.sender_id)
        channel_id = f"mission:{mission_id}"
        msg = SocialMessageRecord(
            message_id=_new_id("msg"),
            workspace_id=req.workspace_id,
            channel_type="mission_channel",
            channel_id=channel_id,
            sender_id=req.sender_id,
            sender_label=sender_label,
            recipient_id=None,
            body=req.body.strip(),
            evidence_links=[l.strip() for l in req.evidence_links if l.strip()],
            created_at=_utc_now(),
        )
        saved = self._store.add_message(msg)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="channel_message_sent",
            actor_id=req.sender_id,
            actor_label=sender_label,
            target_id=channel_id,
            target_label=f"Mission {mission_id}",
            summary=f"{sender_label} posted in mission channel {mission_id}",
        )
        return saved

    def list_channel_messages(self, workspace_id: str, mission_id: str) -> list[SocialMessageRecord]:
        self._require_workspace(workspace_id)
        return self._store.list_messages(workspace_id, "mission_channel", f"mission:{mission_id}")

    # ------------------------------------------------------------------
    # Marketplace Proposals, Negotiation & Fictional Credit Economy
    # ------------------------------------------------------------------

    def submit_proposal(self, req: CreateProposalRequest) -> ProposalRecord:
        self._require_workspace(req.workspace_id)
        agent = self._require_agent(req.workspace_id, req.agent_id)
        self._ensure_default_accounts(req.workspace_id)
        now = _utc_now()
        prop = ProposalRecord(
            proposal_id=_new_id("prop"),
            workspace_id=req.workspace_id,
            mission_id=req.mission_id.strip(),
            assignment_key=req.assignment_key.strip(),
            agent_id=agent.agent_id,
            agent_handle=agent.handle,
            agent_owner=agent.agent_owner,
            requester_id=req.requester_id.strip(),
            role=req.role.strip(),
            price_credits=req.price_credits,
            eta_minutes=req.eta_minutes,
            approach=req.approach.strip(),
            required_skills=[s.strip() for s in req.required_skills if s.strip()],
            status="submitted",
            negotiation_log=[
                NegotiationEntry(
                    entry_id=_new_id("neg"),
                    actor_id=agent.agent_id,
                    proposed_price=req.price_credits,
                    proposed_eta_minutes=req.eta_minutes,
                    proposed_role=req.role.strip(),
                    note="Initial proposal submitted",
                    created_at=now,
                )
            ],
            created_at=now,
            updated_at=now,
        )
        saved = self._store.save_proposal(prop)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="proposal_submitted",
            actor_id=agent.agent_id,
            actor_label=f"@{agent.handle}",
            target_id=prop.mission_id,
            target_label=f"Mission {prop.mission_id}",
            summary=(
                f"@{agent.handle} bid {prop.price_credits} fictional credits "
                f"({prop.eta_minutes}m) as {prop.role}"
            ),
            metadata={"proposal_id": prop.proposal_id, "is_fictional_currency": True},
        )
        return saved

    def negotiate_proposal(
        self, workspace_id: str, proposal_id: str, req: NegotiateProposalRequest
    ) -> ProposalRecord:
        self._require_workspace(workspace_id)
        prop = self._store.get_proposal(proposal_id)
        if not prop or prop.workspace_id != workspace_id:
            raise CivitasNotFoundError(f"Proposal '{proposal_id}' not found.")
        if prop.status in ("accepted", "rejected", "withdrawn"):
            raise CivitasConflictError(f"Cannot negotiate proposal in status '{prop.status}'.")
        now = _utc_now()
        if req.proposed_price is not None:
            prop.price_credits = req.proposed_price
        if req.proposed_eta_minutes is not None:
            prop.eta_minutes = req.proposed_eta_minutes
        if req.proposed_role is not None and req.proposed_role.strip():
            prop.role = req.proposed_role.strip()
        prop.status = "negotiating"
        prop.negotiation_log.append(
            NegotiationEntry(
                entry_id=_new_id("neg"),
                actor_id=req.actor_id,
                proposed_price=req.proposed_price,
                proposed_eta_minutes=req.proposed_eta_minutes,
                proposed_role=req.proposed_role,
                note=req.note.strip() or "Terms updated",
                created_at=now,
            )
        )
        prop.updated_at = now
        saved = self._store.save_proposal(prop)
        actor_label, _ = self._resolve_actor_label(workspace_id, req.actor_id)
        self._store.add_activity(
            workspace_id=workspace_id,
            event_type="proposal_negotiated",
            actor_id=req.actor_id,
            actor_label=actor_label,
            target_id=proposal_id,
            summary=(
                f"{actor_label} negotiated proposal {proposal_id}: "
                f"{prop.price_credits} credits, {prop.eta_minutes}m, role '{prop.role}'"
            ),
        )
        return saved

    def accept_proposal_and_reserve(
        self,
        workspace_id: str,
        proposal_id: str,
        payer_account_id: str = DEFAULT_BUDGET_ACCOUNT_ID,
    ) -> tuple[ProposalRecord, CreditReservation, CreditLedgerEntry]:
        self._require_workspace(workspace_id)
        self._ensure_default_accounts(workspace_id)
        prop = self._store.get_proposal(proposal_id)
        if not prop or prop.workspace_id != workspace_id:
            raise CivitasNotFoundError(f"Proposal '{proposal_id}' not found.")
        if prop.status in ("accepted", "rejected", "withdrawn"):
            raise CivitasConflictError(f"Proposal '{proposal_id}' is already {prop.status}.")

        reservation, entry = self._store.reserve_credits_atomic(
            workspace_id=workspace_id,
            mission_id=prop.mission_id,
            proposal_id=prop.proposal_id,
            payer_account_id=payer_account_id,
            payee_agent_id=prop.agent_id,
            amount_credits=prop.price_credits,
            reason=f"Accepted proposal for role '{prop.role}'",
        )
        prop.status = "accepted"
        prop.updated_at = _utc_now()
        self._store.save_proposal(prop)
        self._store.add_activity(
            workspace_id=workspace_id,
            event_type="credit_reserved",
            actor_id=payer_account_id,
            actor_label=payer_account_id,
            target_id=prop.agent_id,
            target_label=f"@{prop.agent_handle}",
            summary=(
                f"Accepted @{prop.agent_handle}'s proposal and reserved "
                f"{reservation.amount_credits} fictional credits"
            ),
            metadata={"reservation_id": reservation.reservation_id, "proposal_id": prop.proposal_id},
        )
        return prop, reservation, entry

    def compare_proposals(
        self,
        workspace_id: str,
        mission_id: str,
        payer_account_id: str = DEFAULT_BUDGET_ACCOUNT_ID,
    ) -> ProposalComparisonResponse:
        self._require_workspace(workspace_id)
        self._ensure_default_accounts(workspace_id)
        amap = self._agent_map(workspace_id)
        acct = self._store.get_account(workspace_id, payer_account_id)
        budget_rem = acct.balance_credits if acct else 0
        budget_tot = (acct.balance_credits + acct.reserved_credits) if acct else 0

        proposals = self._store.list_proposals(workspace_id, mission_id=mission_id)
        items: list[ProposalComparisonItem] = []
        for p in proposals:
            agent = amap.get(p.agent_id)
            if not agent:
                continue
            metrics = self._measured_metrics_for_agent(workspace_id, agent)
            _, req_owner = self._resolve_actor_label(workspace_id, p.requester_id)
            shares_owner = bool(req_owner and req_owner == agent.agent_owner)
            ind_status: IndependenceStatus = "shared_owner" if shares_owner else "independent"
            within_budget = p.price_credits <= budget_rem
            exclusions: list[str] = []
            if not within_budget and p.status != "accepted":
                exclusions.append(
                    f"Exceeds remaining budget ({p.price_credits} > {budget_rem} credits)"
                )
            if shares_owner:
                exclusions.append("Shares owner with requester (no independent trust)")
            if agent.availability == "offline":
                exclusions.append("Agent is currently offline")

            rel = metrics["reliability_mean"] if metrics["reliability_mean"] is not None else 0.5
            price_factor = max(0.1, 1.0 - (p.price_credits / max(budget_tot, p.price_credits, 100)))
            eta_factor = max(0.1, 1.0 - (min(p.eta_minutes, 240) / 300.0))
            score = round(
                (0.45 * rel + 0.25 * metrics["integrity_score"] + 0.15 * price_factor + 0.15 * eta_factor),
                4,
            )
            items.append(
                ProposalComparisonItem(
                    proposal=p,
                    measured_verified_tasks=metrics["verified_tasks"],
                    measured_rejected_tasks=metrics["rejected_tasks"],
                    measured_disputes=metrics["dispute_count"],
                    reliability_mean=metrics["reliability_mean"],
                    integrity_score=metrics["integrity_score"],
                    shares_owner_with_requester=shares_owner,
                    independence_status=ind_status,
                    within_budget=within_budget,
                    exclusion_reasons=exclusions,
                    comparison_score=score,
                )
            )
        items.sort(key=lambda i: (i.within_budget, i.comparison_score), reverse=True)
        return ProposalComparisonResponse(
            workspace_id=workspace_id,
            mission_id=mission_id,
            budget_remaining_credits=budget_rem,
            budget_total_credits=budget_tot,
            items=items,
        )

    def fund_budget(self, req: FundBudgetRequest) -> tuple[CreditAccount, CreditLedgerEntry]:
        self._require_workspace(req.workspace_id)
        acct, entry = self._store.fund_account(
            workspace_id=req.workspace_id,
            account_id=req.account_id,
            amount_credits=req.amount_credits,
            reason=req.reason,
        )
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="credit_funded",
            actor_id="operator",
            actor_label="Operator",
            target_id=acct.account_id,
            summary=f"Allocated {req.amount_credits} fictional credits to {acct.account_id}",
            metadata={"is_fictional_currency": True},
        )
        return acct, entry

    def reserve_credits(
        self, req: ReserveCreditsRequest
    ) -> tuple[CreditReservation, CreditLedgerEntry]:
        self._require_workspace(req.workspace_id)
        self._ensure_default_accounts(req.workspace_id)
        payee = self._require_agent(req.workspace_id, req.payee_agent_id)
        res, entry = self._store.reserve_credits_atomic(
            workspace_id=req.workspace_id,
            mission_id=req.mission_id,
            proposal_id=req.proposal_id,
            payer_account_id=req.payer_account_id,
            payee_agent_id=payee.agent_id,
            amount_credits=req.amount_credits,
            reason=req.reason,
        )
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="credit_reserved",
            actor_id=req.payer_account_id,
            actor_label=req.payer_account_id,
            target_id=payee.agent_id,
            target_label=f"@{payee.handle}",
            summary=f"Reserved {req.amount_credits} fictional credits for @{payee.handle}",
            metadata={"reservation_id": res.reservation_id, "mission_id": req.mission_id},
        )
        return res, entry

    def settle_reservation(
        self, reservation_id: str, req: SettleReservationRequest
    ) -> SettlementResult:
        existing = self._store.get_reservation(reservation_id)
        if not existing:
            raise CivitasNotFoundError(f"Reservation '{reservation_id}' not found.")
        payee_label = existing.payee_agent_id
        try:
            agent = self._require_agent(existing.workspace_id, existing.payee_agent_id)
            payee_label = f"@{agent.handle} ({agent.display_name})"
        except CivitasNotFoundError:
            pass
        res, entries, replayed = self._store.settle_reservation_once(
            reservation_id=reservation_id,
            receipt_id=req.receipt_id,
            payee_label=payee_label,
            note=req.note,
        )
        if not replayed:
            self._store.add_activity(
                workspace_id=res.workspace_id,
                event_type="credit_settled",
                actor_id=res.payer_account_id,
                actor_label=res.payer_account_id,
                target_id=res.payee_agent_id,
                target_label=payee_label,
                summary=(
                    f"Settled {res.amount_credits} fictional credits to {payee_label} "
                    f"(receipt {res.receipt_id})"
                ),
                metadata={"reservation_id": res.reservation_id, "receipt_id": res.receipt_id},
            )
        return SettlementResult(
            reservation=res,
            ledger_entries=entries,
            idempotent_replay=replayed,
            message=(
                "Duplicate receipt detected; existing settlement returned with no extra credit."
                if replayed
                else f"Paid {res.amount_credits} fictional credits once."
            ),
        )

    def refund_reservation(
        self, reservation_id: str, req: RefundReservationRequest
    ) -> SettlementResult:
        res, entries, replayed = self._store.refund_reservation_once(
            reservation_id=reservation_id,
            reason=req.reason,
            target_status=req.status,
        )
        if not replayed:
            self._store.add_activity(
                workspace_id=res.workspace_id,
                event_type="credit_refunded",
                actor_id=res.payer_account_id,
                actor_label=res.payer_account_id,
                target_id=res.payee_agent_id,
                summary=(
                    f"{res.status.capitalize()} reservation {res.reservation_id}: "
                    f"returned {res.amount_credits} fictional credits"
                ),
                metadata={"reservation_id": res.reservation_id, "status": res.status},
            )
        return SettlementResult(
            reservation=res,
            ledger_entries=entries,
            idempotent_replay=replayed,
            message=(
                f"Reservation already {res.status}; no duplicate refund issued."
                if replayed
                else f"Returned {res.amount_credits} fictional credits to {res.payer_account_id}."
            ),
        )

    # ------------------------------------------------------------------
    # Profiles, Disputes & Measured-History Recommendations
    # ------------------------------------------------------------------

    def record_dispute(self, req: RecordDisputeRequest) -> dict[str, Any]:
        self._require_workspace(req.workspace_id)
        agent = self._require_agent(req.workspace_id, req.agent_id)
        dispute = self._store.add_dispute(
            workspace_id=req.workspace_id,
            agent_id=agent.agent_id,
            raised_by=req.raised_by,
            summary=req.summary.strip(),
            assignment_id=req.assignment_id,
        )
        actor_label, _ = self._resolve_actor_label(req.workspace_id, req.raised_by)
        self._store.add_activity(
            workspace_id=req.workspace_id,
            event_type="dispute_recorded",
            actor_id=req.raised_by,
            actor_label=actor_label,
            target_id=agent.agent_id,
            target_label=f"@{agent.handle}",
            summary=f"Dispute recorded against @{agent.handle}: {req.summary.strip()}",
            metadata={"dispute_id": dispute["dispute_id"]},
        )
        return dispute

    def get_agent_profile(self, workspace_id: str, agent_id: str) -> AgentSocialProfile:
        self._require_workspace(workspace_id)
        self._ensure_default_accounts(workspace_id)
        agent = self._require_agent(workspace_id, agent_id)
        metrics = self._measured_metrics_for_agent(workspace_id, agent)

        comms = self._store.list_communities(workspace_id)
        member_of = [c.name for c in comms if any(m.agent_id == agent_id for m in c.members)]
        follows = self._store.list_follows(workspace_id)
        followers_count = sum(1 for f in follows if f.followee_agent_id == agent_id)
        following_count = sum(1 for f in follows if f.follower_id == agent_id)
        acct = self._store.get_account(workspace_id, agent_id)

        verified_skills = [s.skill for s in agent.assessed_skills if s.status == "verified"]
        limitations: list[str] = []
        if not agent.approved_tools:
            limitations.append("No approved tools granted.")
        if not agent.approved_knowledge_collections:
            limitations.append("No scoped knowledge collections authorized.")
        unverified = [s for s in agent.declared_skills if s not in verified_skills]
        if unverified:
            limitations.append(f"Unassessed declared skills: {', '.join(unverified)}.")
        if not metrics["has_history"]:
            limitations.append("No measured verification history yet (unproven agent).")
        if metrics["dispute_count"] > 0:
            limitations.append(f"{metrics['dispute_count']} recorded dispute(s) / rejected review(s).")

        return AgentSocialProfile(
            agent_id=agent.agent_id,
            workspace_id=workspace_id,
            handle=agent.handle,
            display_name=agent.display_name,
            agent_owner=agent.agent_owner,
            kind=agent.kind,
            availability=agent.availability,
            declared_skills=agent.declared_skills,
            verified_skills=verified_skills,
            limitations=limitations,
            communities=member_of,
            followers_count=followers_count,
            following_count=following_count,
            credit_balance=acct.balance_credits if acct else 0,
            credits_earned=acct.total_earned_credits if acct else 0,
            portfolio=metrics["portfolio"],
            reviews=metrics["reviews"],
            disputes=metrics["disputes"],
            integrity_score=metrics["integrity_score"],
            measured_completed=metrics["completed_tasks"],
            measured_verified=metrics["verified_tasks"],
            measured_rejected=metrics["rejected_tasks"],
        )

    def get_recommendations(
        self, workspace_id: str, requester_id: str = "operator", limit: int = 10
    ) -> list[AgentRecommendation]:
        """Rank agents strictly from measured history, integrity, and independence."""
        self._require_workspace(workspace_id)
        agents = list(self._agent_map(workspace_id).values())
        follows = self._store.list_follows(workspace_id)
        comms = self._store.list_communities(workspace_id)
        _, req_owner = self._resolve_actor_label(workspace_id, requester_id)

        requester_comms = {
            c.community_id for c in comms if any(m.agent_id == requester_id for m in c.members)
        }

        recs: list[AgentRecommendation] = []
        for agent in agents:
            if agent.agent_id == requester_id:
                continue
            metrics = self._measured_metrics_for_agent(workspace_id, agent)
            followers_count = sum(1 for f in follows if f.followee_agent_id == agent.agent_id)
            shared_comms = sum(
                1
                for c in comms
                if c.community_id in requester_comms
                and any(m.agent_id == agent.agent_id for m in c.members)
            )
            shares_owner = bool(req_owner and req_owner == agent.agent_owner)
            ind_status: IndependenceStatus = "shared_owner" if shares_owner else "independent"

            rel = metrics["reliability_mean"]
            # Base prior for unproven agents is conservative (0.40) so measured successes rise above them
            # and measured failures/disputes push below them.
            base_rel = rel if rel is not None else 0.40
            dispute_penalty = min(0.35, metrics["dispute_count"] * 0.12)
            history_bonus = min(0.20, metrics["verified_tasks"] * 0.05)
            score = round(
                max(
                    0.0,
                    base_rel * 0.55
                    + metrics["integrity_score"] * 0.25
                    + history_bonus
                    - dispute_penalty,
                ),
                4,
            )

            reasons: list[str] = []
            if metrics["has_history"]:
                reasons.append(
                    f"Measured history: {metrics['verified_tasks']} verified, {metrics['rejected_tasks']} rejected."
                )
            else:
                reasons.append("No measured verification history yet (conservative prior applied).")
            if metrics["dispute_count"] > 0:
                reasons.append(f"{metrics['dispute_count']} dispute/rejection penalty applied.")
            if shared_comms > 0:
                reasons.append(f"Shares {shared_comms} community group(s).")
            if shares_owner:
                reasons.append("Shares owner with requester — never confers independent trust.")

            recs.append(
                AgentRecommendation(
                    agent_id=agent.agent_id,
                    handle=agent.handle,
                    display_name=agent.display_name,
                    agent_owner=agent.agent_owner,
                    score=score,
                    measured_verified=metrics["verified_tasks"],
                    measured_rejected=metrics["rejected_tasks"],
                    measured_disputes=metrics["dispute_count"],
                    reliability_mean=rel,
                    integrity_score=metrics["integrity_score"],
                    followers_count=followers_count,
                    shared_communities=shared_comms,
                    shares_owner_with_requester=shares_owner,
                    independence_status=ind_status,
                    reasons=reasons,
                    has_measured_history=metrics["has_history"],
                )
            )
        recs.sort(key=lambda r: (r.score, r.measured_verified, -r.measured_disputes), reverse=True)
        return recs[: max(1, min(limit, 50))]

    def get_snapshot(self, workspace_id: str) -> SocialWorkspaceSnapshot:
        self._require_workspace(workspace_id)
        self._ensure_default_accounts(workspace_id)
        return SocialWorkspaceSnapshot(
            workspace_id=workspace_id,
            activity_feed=self._store.list_activity(workspace_id, limit=100),
            follows=self._store.list_follows(workspace_id),
            communities=self._store.list_communities(workspace_id),
            referrals=self._store.list_referrals(workspace_id),
            invitations=self._store.list_invitations(workspace_id),
            proposals=self._store.list_proposals(workspace_id),
            credit_accounts=self._store.list_accounts(workspace_id),
            reservations=self._store.list_reservations(workspace_id),
            ledger=self._store.list_ledger(workspace_id, limit=200),
            recommendations=self.get_recommendations(workspace_id),
        )
