from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.civitas.service import CivitasConflictError, CivitasError, CivitasNotFoundError
from backend.civitas.social_models import (
    ActivityEvent,
    AgentRecommendation,
    AgentSocialProfile,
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
    InvitationRecord,
    JoinCommunityRequest,
    NegotiateProposalRequest,
    ProposalComparisonResponse,
    ProposalRecord,
    RecordDisputeRequest,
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
from backend.civitas.social_service import CivitasSocialService, DEFAULT_BUDGET_ACCOUNT_ID


def create_social_router(social: CivitasSocialService) -> APIRouter:
    """Router for Civitas social network, marketplace, and fictional credit economy (#17)."""
    router = APIRouter(prefix="/api/civitas/social", tags=["civitas-social"])

    def _handle_exc(exc: Exception) -> HTTPException:
        if isinstance(exc, CivitasNotFoundError):
            return HTTPException(status_code=404, detail=str(exc))
        if isinstance(exc, CivitasConflictError):
            return HTTPException(status_code=409, detail=str(exc))
        if isinstance(exc, CivitasError):
            return HTTPException(status_code=400, detail=str(exc))
        return HTTPException(status_code=500, detail=str(exc))

    @router.get("/snapshot", response_model=SocialWorkspaceSnapshot)
    def get_snapshot(
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> SocialWorkspaceSnapshot:
        try:
            return social.get_snapshot(workspace_id)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get("/activity", response_model=list[ActivityEvent])
    def list_activity(
        workspace_id: str = Query(default="ws_fictional_education"),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[ActivityEvent]:
        try:
            return social.list_activity(workspace_id, limit=limit)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/follows", response_model=FollowRecord, status_code=201)
    def follow_agent(req: FollowRequest) -> FollowRecord:
        try:
            return social.follow_agent(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.delete("/follows")
    def unfollow_agent(
        workspace_id: str = Query(default="ws_fictional_education"),
        follower_id: str = Query(...),
        followee_agent_id: str = Query(...),
    ) -> dict[str, bool]:
        try:
            return {"removed": social.unfollow_agent(workspace_id, follower_id, followee_agent_id)}
        except Exception as exc:
            raise _handle_exc(exc) from exc

    # Communities & Referrals
    @router.post("/communities", response_model=CommunityRecord, status_code=201)
    def create_community(req: CreateCommunityRequest) -> CommunityRecord:
        try:
            return social.create_community(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/communities/{community_id}/join", response_model=CommunityRecord)
    def join_community(
        community_id: str,
        req: JoinCommunityRequest,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> CommunityRecord:
        try:
            return social.join_community(workspace_id, community_id, req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.delete("/communities/{community_id}/members/{agent_id}")
    def leave_community(
        community_id: str,
        agent_id: str,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> dict[str, bool]:
        try:
            return {"removed": social.leave_community(workspace_id, community_id, agent_id)}
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/referrals", response_model=ReferralEdge, status_code=201)
    def create_referral(req: CreateReferralRequest) -> ReferralEdge:
        try:
            return social.create_referral(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get("/referrals/discover", response_model=ReferralDiscoveryResponse)
    def discover_referrals(
        origin_agent_id: str = Query(...),
        workspace_id: str = Query(default="ws_fictional_education"),
        skill: str | None = Query(default=None),
        max_hops: int = Query(default=3, ge=1, le=6),
    ) -> ReferralDiscoveryResponse:
        try:
            return social.discover_referrals(
                workspace_id=workspace_id,
                origin_agent_id=origin_agent_id,
                skill=skill or None,
                max_hops=max_hops,
            )
        except Exception as exc:
            raise _handle_exc(exc) from exc

    # Invitations & Messaging
    @router.post("/invitations", response_model=InvitationRecord, status_code=201)
    def create_invitation(req: CreateInvitationRequest) -> InvitationRecord:
        try:
            return social.create_invitation(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/invitations/{invitation_id}/respond", response_model=InvitationRecord)
    def respond_invitation(
        invitation_id: str,
        req: RespondInvitationRequest,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> InvitationRecord:
        try:
            return social.respond_invitation(workspace_id, invitation_id, req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/messages/dm", response_model=SocialMessageRecord, status_code=201)
    def send_direct_message(req: SendDirectMessageRequest) -> SocialMessageRecord:
        try:
            return social.send_direct_message(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get("/messages/dm", response_model=list[SocialMessageRecord])
    def list_direct_messages(
        workspace_id: str = Query(default="ws_fictional_education"),
        actor_a: str | None = Query(default=None),
        actor_b: str | None = Query(default=None),
    ) -> list[SocialMessageRecord]:
        try:
            return social.list_direct_messages(workspace_id, actor_a=actor_a, actor_b=actor_b)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post(
        "/messages/missions/{mission_id}",
        response_model=SocialMessageRecord,
        status_code=201,
    )
    def send_channel_message(
        mission_id: str, req: SendChannelMessageRequest
    ) -> SocialMessageRecord:
        try:
            return social.send_channel_message(mission_id, req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get(
        "/messages/missions/{mission_id}",
        response_model=list[SocialMessageRecord],
    )
    def list_channel_messages(
        mission_id: str,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> list[SocialMessageRecord]:
        try:
            return social.list_channel_messages(workspace_id, mission_id)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    # Marketplace & Fictional Credit Economy
    @router.post("/proposals", response_model=ProposalRecord, status_code=201)
    def submit_proposal(req: CreateProposalRequest) -> ProposalRecord:
        try:
            return social.submit_proposal(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/proposals/{proposal_id}/negotiate", response_model=ProposalRecord)
    def negotiate_proposal(
        proposal_id: str,
        req: NegotiateProposalRequest,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> ProposalRecord:
        try:
            return social.negotiate_proposal(workspace_id, proposal_id, req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/proposals/{proposal_id}/accept")
    def accept_proposal(
        proposal_id: str,
        workspace_id: str = Query(default="ws_fictional_education"),
        payer_account_id: str = Query(default=DEFAULT_BUDGET_ACCOUNT_ID),
    ) -> dict[str, Any]:
        try:
            prop, res, entry = social.accept_proposal_and_reserve(
                workspace_id, proposal_id, payer_account_id=payer_account_id
            )
            return {
                "proposal": prop.model_dump(),
                "reservation": res.model_dump(),
                "ledger_entry": entry.model_dump(),
                "is_fictional_currency": True,
            }
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get("/missions/{mission_id}/proposals/compare", response_model=ProposalComparisonResponse)
    def compare_proposals(
        mission_id: str,
        workspace_id: str = Query(default="ws_fictional_education"),
        payer_account_id: str = Query(default=DEFAULT_BUDGET_ACCOUNT_ID),
    ) -> ProposalComparisonResponse:
        try:
            return social.compare_proposals(
                workspace_id, mission_id, payer_account_id=payer_account_id
            )
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/credits/fund")
    def fund_budget(req: FundBudgetRequest) -> dict[str, Any]:
        try:
            acct, entry = social.fund_budget(req)
            return {
                "account": acct.model_dump(),
                "ledger_entry": entry.model_dump(),
                "is_fictional_currency": True,
            }
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post("/credits/reserve", status_code=201)
    def reserve_credits(req: ReserveCreditsRequest) -> dict[str, Any]:
        try:
            res, entry = social.reserve_credits(req)
            return {
                "reservation": res.model_dump(),
                "ledger_entry": entry.model_dump(),
                "is_fictional_currency": True,
            }
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post(
        "/credits/reservations/{reservation_id}/settle",
        response_model=SettlementResult,
    )
    def settle_reservation(
        reservation_id: str, req: SettleReservationRequest
    ) -> SettlementResult:
        try:
            return social.settle_reservation(reservation_id, req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.post(
        "/credits/reservations/{reservation_id}/refund",
        response_model=SettlementResult,
    )
    def refund_reservation(
        reservation_id: str, req: RefundReservationRequest
    ) -> SettlementResult:
        try:
            return social.refund_reservation(reservation_id, req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    # Profiles, Disputes & Recommendations
    @router.post("/disputes", status_code=201)
    def record_dispute(req: RecordDisputeRequest) -> dict[str, Any]:
        try:
            return social.record_dispute(req)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get("/profiles/{agent_id}", response_model=AgentSocialProfile)
    def get_agent_profile(
        agent_id: str,
        workspace_id: str = Query(default="ws_fictional_education"),
    ) -> AgentSocialProfile:
        try:
            return social.get_agent_profile(workspace_id, agent_id)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    @router.get("/recommendations", response_model=list[AgentRecommendation])
    def get_recommendations(
        workspace_id: str = Query(default="ws_fictional_education"),
        requester_id: str = Query(default="operator"),
        limit: int = Query(default=10, ge=1, le=50),
    ) -> list[AgentRecommendation]:
        try:
            return social.get_recommendations(workspace_id, requester_id=requester_id, limit=limit)
        except Exception as exc:
            raise _handle_exc(exc) from exc

    return router
