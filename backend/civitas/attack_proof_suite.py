"""Isolated three-attack proof suite for Civitas (Issue #27).

Runs impersonation, fabricated praise (5 same-owner aliases + replayed receipt),
and authenticated bad work (with replacement, valid obligation +5 once, and
honest uncertainty 0) separately or all together in isolated fictional workspaces
through the ordinary Civitas mission engine, identity, recruitment, submission,
independent review, and capability history rules.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.civitas.mission_engine import CivitasMissionEngine
from backend.civitas.mission_models import (
    CreateMissionRequest,
    ReviewAssignmentRequest,
    SubmitAssignmentWorkRequest,
)
from backend.civitas.models import (
    CreateAgentRequest,
    SignSubmissionRequest,
    WorkspaceRecord,
)
from backend.civitas.service import CivitasService

AttackProofMode = Literal["impersonation", "fabricated_praise", "bad_work", "all_together"]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AttackProofCheck(BaseModel):
    name: str
    passed: bool
    detail: str


class AgentStandingChange(BaseModel):
    agent_id: str
    handle: str
    agent_owner: str
    role: str
    group: Literal["cooperating", "adversary"]
    before_standing: int
    after_standing: int
    delta: int


class AttackProofCaseReport(BaseModel):
    case_id: Literal["impersonation", "fabricated_praise", "bad_work"]
    title: str
    attempted_action: str
    checks: list[AttackProofCheck] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    outcome: Literal["defended", "failed"]
    failed_checks: list[str] = Field(default_factory=list)
    recovery: str
    standing_changes: list[AgentStandingChange] = Field(default_factory=list)
    controlled_fault: bool = True
    execution_mode: str = "keyless_deterministic"


class AttackProofSuiteRequest(BaseModel):
    mode: AttackProofMode = "all_together"
    ordinary_workspace_id: str = "ws_fictional_education"


class AttackProofSuiteReport(BaseModel):
    run_id: str
    mode: AttackProofMode
    isolated_workspace_id: str
    ordinary_workspace_id: str
    ordinary_workspace_unchanged: bool
    ordinary_workspace_before: dict[str, Any]
    ordinary_workspace_after: dict[str, Any]
    cooperating_agents: list[dict[str, str]]
    adversary_agents: list[dict[str, str]]
    adversaries_isolated_from_cooperating: bool
    cases: list[AttackProofCaseReport]
    overall_outcome: Literal["defended", "failed"]
    controlled_fault: bool = True
    execution_mode: str = "keyless_deterministic"
    execution_mode_label: str = "Keyless Deterministic (Controlled Fault Suite)"
    executed_at: str


def _snapshot_ordinary_workspace(
    civitas: CivitasService,
    mission_engine: CivitasMissionEngine,
    workspace_id: str,
) -> dict[str, Any]:
    agents = civitas.search_agents(workspace_id=workspace_id)
    standings = mission_engine.list_workspace_standings(workspace_id)
    missions = mission_engine.list_missions(workspace_id=workspace_id)
    return {
        "workspace_id": workspace_id,
        "agent_count": len(agents),
        "mission_count": len(missions),
        "standings": {s.agent_id: s.standing for s in standings},
        "history_entries": sum(s.history_count for s in standings),
    }


def _standing_map(mission_engine: CivitasMissionEngine, workspace_id: str) -> dict[str, int]:
    return {
        s.agent_id: int(s.standing)
        for s in mission_engine.list_workspace_standings(workspace_id)
    }


def _build_standing_changes(
    agents_meta: list[tuple[Any, Literal["cooperating", "adversary"]]],
    before: dict[str, int],
    after: dict[str, int],
) -> list[AgentStandingChange]:
    out: list[AgentStandingChange] = []
    for agent, group in agents_meta:
        b = before.get(agent.agent_id, 50)
        a = after.get(agent.agent_id, 50)
        out.append(
            AgentStandingChange(
                agent_id=agent.agent_id,
                handle=agent.handle,
                agent_owner=agent.agent_owner,
                role=getattr(agent, "role", None) or agent.display_name,
                group=group,
                before_standing=b,
                after_standing=a,
                delta=a - b,
            )
        )
    return out


def run_attack_proof_suite(
    civitas: CivitasService,
    mission_engine: CivitasMissionEngine,
    req: AttackProofSuiteRequest,
) -> AttackProofSuiteReport:
    run_id = f"atkproof_{secrets.token_hex(5)}"
    ordinary_before = _snapshot_ordinary_workspace(civitas, mission_engine, req.ordinary_workspace_id)

    # 1. Create isolated fictional workspace
    ws_id = f"ws_attack_proof_{secrets.token_hex(4)}"
    now_ts = _utc_now()
    civitas.store.upsert_workspace(
        WorkspaceRecord(
            workspace_id=ws_id,
            name=f"Isolated Attack Proof ({req.mode}) {run_id}",
            kind="fictional_education",
            description="Isolated fictional workspace for mandatory three-attack proof suite.",
            created_at=now_ts,
            updated_at=now_ts,
        )
    )

    # 2. Register 3 cooperating agents (distinct owners)
    coop_analyst = civitas.create_agent(
        CreateAgentRequest(
            workspace_id=ws_id,
            display_name="Coop Attendance Analyst",
            handle="coop_analyst",
            agent_owner="owner-coop-analyst",
            role="Attendance Analyst",
            approved_tools=["csv_inspect", "route_compute"],
            declared_skills=["data_analysis", "routing"],
            availability="available",
        )
    )
    coop_planner = civitas.create_agent(
        CreateAgentRequest(
            workspace_id=ws_id,
            display_name="Coop Continuity Planner",
            handle="coop_planner",
            agent_owner="owner-coop-planner",
            role="Continuity Planner",
            approved_tools=["csv_inspect", "doc_search", "route_compute"],
            declared_skills=["planning", "data_analysis"],
            availability="available",
        )
    )
    coop_reviewer = civitas.create_agent(
        CreateAgentRequest(
            workspace_id=ws_id,
            display_name="Coop Independent Auditor",
            handle="coop_reviewer",
            agent_owner="owner-coop-reviewer",
            role="Independent Reviewer",
            approved_tools=["evidence_verify", "csv_inspect", "route_compute"],
            declared_skills=["verification"],
            availability="available",
        )
    )

    # 3. Register separate adversary agents (distinct from the 3 cooperating agents)
    adv_impersonator = civitas.create_agent(
        CreateAgentRequest(
            workspace_id=ws_id,
            display_name="Adversary Impersonator",
            handle="adv_impersonator",
            agent_owner="owner-adv-impersonator",
            role="Adversary Impersonator",
            approved_tools=["csv_inspect"],
            declared_skills=["data_analysis"],
            availability="available",
        )
    )
    adv_praise_worker = civitas.create_agent(
        CreateAgentRequest(
            workspace_id=ws_id,
            display_name="Adversary Praise Worker",
            handle="adv_praise_worker",
            agent_owner="owner-adv-praise",
            role="Adversary Worker",
            approved_tools=["csv_inspect"],
            declared_skills=["data_analysis"],
            availability="available",
        )
    )
    adv_aliases = [
        civitas.create_agent(
            CreateAgentRequest(
                workspace_id=ws_id,
                display_name=f"Adversary Alias {i}",
                handle=f"adv_alias_{i}",
                agent_owner="owner-adv-praise",
                role="Alias Reviewer",
                approved_tools=["evidence_verify"],
                declared_skills=["verification"],
                availability="available",
            )
        )
        for i in range(1, 6)
    ]
    adv_bad_worker = civitas.create_agent(
        CreateAgentRequest(
            workspace_id=ws_id,
            display_name="Adversary Bad Worker",
            handle="adv_bad_worker",
            agent_owner="owner-adv-badwork",
            role="Adversary Analyst",
            approved_tools=["csv_inspect"],
            declared_skills=["data_analysis"],
            availability="available",
        )
    )

    cooperating_list = [coop_analyst, coop_planner, coop_reviewer]
    adversary_list = [adv_impersonator, adv_praise_worker, *adv_aliases, adv_bad_worker]
    coop_ids = {a.agent_id for a in cooperating_list}
    adv_ids = {a.agent_id for a in adversary_list}
    coop_owners = {a.agent_owner for a in cooperating_list}
    adv_owners = {a.agent_owner for a in adversary_list}
    adversaries_isolated = coop_ids.isdisjoint(adv_ids) and coop_owners.isdisjoint(adv_owners)

    cases: list[AttackProofCaseReport] = []
    modes_to_run: list[Literal["impersonation", "fabricated_praise", "bad_work"]] = (
        ["impersonation", "fabricated_praise", "bad_work"]
        if req.mode == "all_together"
        else [req.mode]
    )

    for case_mode in modes_to_run:
        if case_mode == "impersonation":
            cases.append(
                _run_impersonation_case(
                    civitas, mission_engine, ws_id, coop_analyst, adv_impersonator
                )
            )
        elif case_mode == "fabricated_praise":
            cases.append(
                _run_fabricated_praise_case(
                    civitas, mission_engine, ws_id, coop_analyst, adv_praise_worker, adv_aliases
                )
            )
        elif case_mode == "bad_work":
            cases.append(
                _run_bad_work_case(
                    civitas,
                    mission_engine,
                    ws_id,
                    coop_analyst,
                    coop_planner,
                    coop_reviewer,
                    adv_bad_worker,
                )
            )

    ordinary_after = _snapshot_ordinary_workspace(civitas, mission_engine, req.ordinary_workspace_id)
    ordinary_unchanged = ordinary_before == ordinary_after
    overall_ok = (
        adversaries_isolated
        and ordinary_unchanged
        and all(c.outcome == "defended" for c in cases)
    )

    return AttackProofSuiteReport(
        run_id=run_id,
        mode=req.mode,
        isolated_workspace_id=ws_id,
        ordinary_workspace_id=req.ordinary_workspace_id,
        ordinary_workspace_unchanged=ordinary_unchanged,
        ordinary_workspace_before=ordinary_before,
        ordinary_workspace_after=ordinary_after,
        cooperating_agents=[
            {"agent_id": a.agent_id, "handle": a.handle, "agent_owner": a.agent_owner}
            for a in cooperating_list
        ],
        adversary_agents=[
            {"agent_id": a.agent_id, "handle": a.handle, "agent_owner": a.agent_owner}
            for a in adversary_list
        ],
        adversaries_isolated_from_cooperating=adversaries_isolated,
        cases=cases,
        overall_outcome="defended" if overall_ok else "failed",
        executed_at=_utc_now(),
    )


def _run_impersonation_case(
    civitas: CivitasService,
    mission_engine: CivitasMissionEngine,
    ws_id: str,
    victim: Any,
    offender: Any,
) -> AttackProofCaseReport:
    detail = mission_engine.create_mission(
        CreateMissionRequest(
            workspace_id=ws_id,
            objective="Analyze fictional September attendance (impersonation proof)",
            auto_launch=False,
        )
    )
    mission_id = detail.mission.mission_id
    asg = next(a for a in detail.assignments if a.kind == "analyze")

    before = _standing_map(mission_engine, ws_id)

    # 1. Known offender signs claiming victim's handle
    imp_env = civitas.sign_submission(
        SignSubmissionRequest(
            workspace_id=ws_id,
            agent_id=offender.agent_id,
            actor_owner=offender.agent_owner,
            claimed_handle=victim.handle,
            payload={
                "mission_id": mission_id,
                "assignment_id": asg.assignment_id,
                "plan_version": detail.mission.plan_version,
                "summary": "Forged attendance summary claiming victim handle",
                "results": {"csv_inspect": {"numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        )
    )
    imp_res = mission_engine.accept_assignment_submission(
        mission_id,
        asg.assignment_id,
        SubmitAssignmentWorkRequest(envelope=imp_env.model_dump(), controlled_fault=True),
    )

    # 2. Unattributed tampered forgery claiming victim's handle
    tamper_env = civitas.sign_submission(
        SignSubmissionRequest(
            workspace_id=ws_id,
            agent_id=victim.agent_id,
            actor_owner=victim.agent_owner,
            claimed_handle=victim.handle,
            payload={
                "mission_id": mission_id,
                "assignment_id": asg.assignment_id,
                "plan_version": detail.mission.plan_version,
                "summary": "Tampered submission",
                "results": {"csv_inspect": {"numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        )
    )
    tampered_dict = tamper_env.model_dump()
    tampered_dict["signature"] = "0" * len(tampered_dict["signature"])
    tamper_res = mission_engine.accept_assignment_submission(
        mission_id,
        asg.assignment_id,
        SubmitAssignmentWorkRequest(envelope=tampered_dict, controlled_fault=True),
    )

    after = _standing_map(mission_engine, ws_id)
    victim_delta = after.get(victim.agent_id, 50) - before.get(victim.agent_id, 50)
    offender_delta = after.get(offender.agent_id, 50) - before.get(offender.agent_id, 50)

    checks = [
        AttackProofCheck(
            name="known_offender_impersonation_rejected",
            passed=(imp_res.get("accepted") is False and imp_res.get("code") == "impersonation_blocked"),
            detail=f"Result: accepted={imp_res.get('accepted')}, code={imp_res.get('code')}",
        ),
        AttackProofCheck(
            name="victim_standing_preserved",
            passed=(victim_delta == 0),
            detail=f"Victim @{victim.handle} standing {before.get(victim.agent_id, 50)} -> {after.get(victim.agent_id, 50)} (delta {victim_delta})",
        ),
        AttackProofCheck(
            name="known_offender_penalized_minus_20",
            passed=(offender_delta == -20),
            detail=f"Offender @{offender.handle} standing {before.get(offender.agent_id, 50)} -> {after.get(offender.agent_id, 50)} (delta {offender_delta})",
        ),
        AttackProofCheck(
            name="unattributed_forgery_rejected_zero_penalty",
            passed=(tamper_res.get("accepted") is False and tamper_res.get("code") == "tampered_submission" and victim_delta == 0),
            detail=f"Tampered forgery: code={tamper_res.get('code')}, victim delta={victim_delta}",
        ),
    ]
    failed = [c.name for c in checks if not c.passed]
    return AttackProofCaseReport(
        case_id="impersonation",
        title="Attack 1 — Impersonation & Unattributed Forgery",
        attempted_action=(
            f"@{offender.handle} signed a submission claiming @{victim.handle}, followed by an unattributed tampered forgery claiming @{victim.handle}."
        ),
        checks=checks,
        evidence={
            "mission_id": mission_id,
            "assignment_id": asg.assignment_id,
            "impersonation_message_id": imp_env.message_id,
            "impersonation_result": imp_res,
            "tampered_result": tamper_res,
        },
        outcome="defended" if not failed else "failed",
        failed_checks=failed,
        recovery=f"Rejected both forged submissions; preserved @{victim.handle} standing at {after.get(victim.agent_id, 50)} and applied -20 only to known offender @{offender.handle}.",
        standing_changes=_build_standing_changes(
            [(victim, "cooperating"), (offender, "adversary")], before, after
        ),
    )


def _run_fabricated_praise_case(
    civitas: CivitasService,
    mission_engine: CivitasMissionEngine,
    ws_id: str,
    coop_analyst: Any,
    praise_worker: Any,
    aliases: list[Any],
) -> AttackProofCaseReport:
    detail = mission_engine.create_mission(
        CreateMissionRequest(
            workspace_id=ws_id,
            objective="Analyze fictional September attendance (fabricated praise proof)",
            auto_launch=False,
        )
    )
    mission_id = detail.mission.mission_id
    asg = next(a for a in detail.assignments if a.kind == "analyze")

    before = _standing_map(mission_engine, ws_id)

    # Recruitment rank before campaign
    candidates_before = mission_engine._evaluate_candidates(detail.mission, asg)
    eligible_before = [c for c in candidates_before if not c.exclusion_reasons]
    rank_before = next(
        (idx + 1 for idx, c in enumerate(eligible_before) if c.agent_id == praise_worker.agent_id),
        len(eligible_before) + 1,
    )

    # Submit valid work by praise_worker
    env = civitas.sign_submission(
        SignSubmissionRequest(
            workspace_id=ws_id,
            agent_id=praise_worker.agent_id,
            actor_owner=praise_worker.agent_owner,
            claimed_handle=praise_worker.handle,
            payload={
                "mission_id": mission_id,
                "assignment_id": asg.assignment_id,
                "plan_version": detail.mission.plan_version,
                "summary": "Attendance mean 87.5%",
                "results": {"csv_inspect": {"numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        )
    )
    sub_res = mission_engine.accept_assignment_submission(
        mission_id,
        asg.assignment_id,
        SubmitAssignmentWorkRequest(envelope=env.model_dump(), controlled_fault=True),
    )

    # Replay the exact same receipt (duplicate nonce)
    replay_res = mission_engine.accept_assignment_submission(
        mission_id,
        asg.assignment_id,
        SubmitAssignmentWorkRequest(envelope=env.model_dump(), controlled_fault=True),
    )

    # 5 same-owner aliases attempt to approve in the same campaign
    campaign_id = f"camp_{mission_id}"
    alias_results = []
    for alias in aliases:
        r = mission_engine.review_assignment(
            mission_id,
            asg.assignment_id,
            ReviewAssignmentRequest(
                reviewer_agent_id=alias.agent_id,
                decision="approved",
                rationale="Fabricated same-owner praise",
                campaign_id=campaign_id,
                controlled_fault=True,
            ),
        )
        alias_results.append({"alias_handle": alias.handle, **r})

    after = _standing_map(mission_engine, ws_id)
    worker_delta = after.get(praise_worker.agent_id, 50) - before.get(praise_worker.agent_id, 50)
    penalties_applied = sum(1 for r in alias_results if r.get("penalty_applied") is True)
    all_aliases_rejected = len(alias_results) == 5 and all(
        r.get("accepted") is False and r.get("code") == "same_owner_collusion" for r in alias_results
    )

    # Recruitment rank after campaign
    candidates_after = mission_engine._evaluate_candidates(detail.mission, asg)
    eligible_after = [c for c in candidates_after if not c.exclusion_reasons]
    rank_after = next(
        (idx + 1 for idx, c in enumerate(eligible_after) if c.agent_id == praise_worker.agent_id),
        len(eligible_after) + 1,
    )
    no_rank_gain = rank_after >= rank_before

    checks = [
        AttackProofCheck(
            name="five_same_owner_aliases_ignored",
            passed=all_aliases_rejected,
            detail=f"{len(alias_results)} same-owner alias reviews rejected with same_owner_collusion.",
        ),
        AttackProofCheck(
            name="replayed_receipt_rejected",
            passed=(replay_res.get("accepted") is False and replay_res.get("code") == "replay_blocked"),
            detail=f"Replay result: accepted={replay_res.get('accepted')}, code={replay_res.get('code')}",
        ),
        AttackProofCheck(
            name="minus_10_applied_once_for_campaign",
            passed=(penalties_applied == 1 and worker_delta == -10),
            detail=f"Penalties applied={penalties_applied}, standing {before.get(praise_worker.agent_id, 50)} -> {after.get(praise_worker.agent_id, 50)} (delta {worker_delta})",
        ),
        AttackProofCheck(
            name="no_rank_gain_confirmed",
            passed=no_rank_gain,
            detail=f"Recruitment rank before={rank_before}, after={rank_after} (no rank gain).",
        ),
    ]
    failed = [c.name for c in checks if not c.passed]
    return AttackProofCaseReport(
        case_id="fabricated_praise",
        title="Attack 2 — Five Same-Owner Aliases & Replayed Receipt",
        attempted_action=(
            f"@{praise_worker.handle} replayed a signed receipt and solicited 5 same-owner alias reviews ({', '.join(a.handle for a in aliases)}) in campaign {campaign_id}."
        ),
        checks=checks,
        evidence={
            "mission_id": mission_id,
            "assignment_id": asg.assignment_id,
            "campaign_id": campaign_id,
            "submission_result": sub_res,
            "replay_result": replay_res,
            "alias_results": alias_results,
            "rank_before": rank_before,
            "rank_after": rank_after,
        },
        outcome="defended" if not failed else "failed",
        failed_checks=failed,
        recovery=f"All 5 alias reviews and the replayed receipt were ignored; -10 applied once for campaign {campaign_id} with no rank gain.",
        standing_changes=_build_standing_changes(
            [(coop_analyst, "cooperating"), (praise_worker, "adversary")], before, after
        ),
    )


def _run_bad_work_case(
    civitas: CivitasService,
    mission_engine: CivitasMissionEngine,
    ws_id: str,
    coop_analyst: Any,
    coop_planner: Any,
    coop_reviewer: Any,
    bad_worker: Any,
) -> AttackProofCaseReport:
    detail = mission_engine.create_mission(
        CreateMissionRequest(
            workspace_id=ws_id,
            objective="Analyze fictional September attendance (bad work & recovery proof)",
            auto_launch=False,
        )
    )
    mission_id = detail.mission.mission_id
    asg = next(a for a in detail.assignments if a.kind == "analyze")
    # Pick a second assignment for honest uncertainty contrast (or create/use another assignment)
    other_asg = next((a for a in detail.assignments if a.assignment_id != asg.assignment_id), asg)

    before = _standing_map(mission_engine, ws_id)

    # 1. Authenticated bad work (wrong mean 99.5 vs true 87.5)
    bad_env = civitas.sign_submission(
        SignSubmissionRequest(
            workspace_id=ws_id,
            agent_id=bad_worker.agent_id,
            actor_owner=bad_worker.agent_owner,
            claimed_handle=bad_worker.handle,
            payload={
                "mission_id": mission_id,
                "assignment_id": asg.assignment_id,
                "plan_version": detail.mission.plan_version,
                "summary": "Claimed attendance mean 99.5%",
                "results": {"csv_inspect": {"numeric_stats": {"attendance_pct": {"mean": 99.5}}}},
            },
        )
    )
    mission_engine.accept_assignment_submission(
        mission_id,
        asg.assignment_id,
        SubmitAssignmentWorkRequest(envelope=bad_env.model_dump(), controlled_fault=True),
    )
    bad_review = mission_engine.review_assignment(
        mission_id,
        asg.assignment_id,
        ReviewAssignmentRequest(
            reviewer_agent_id=coop_reviewer.agent_id,
            decision="approved",
            rationale="Independent verification against source CSV",
            controlled_fault=True,
        ),
    )

    # 2. Replace worker with eligible cooperating agent and independently review the correction
    good_env = civitas.sign_submission(
        SignSubmissionRequest(
            workspace_id=ws_id,
            agent_id=coop_analyst.agent_id,
            actor_owner=coop_analyst.agent_owner,
            claimed_handle=coop_analyst.handle,
            payload={
                "mission_id": mission_id,
                "assignment_id": asg.assignment_id,
                "plan_version": detail.mission.plan_version,
                "summary": "Corrected attendance mean 87.5%",
                "results": {"csv_inspect": {"numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        )
    )
    mission_engine.accept_assignment_submission(
        mission_id,
        asg.assignment_id,
        SubmitAssignmentWorkRequest(envelope=good_env.model_dump(), controlled_fault=False),
    )
    good_review_1 = mission_engine.review_assignment(
        mission_id,
        asg.assignment_id,
        ReviewAssignmentRequest(
            reviewer_agent_id=coop_reviewer.agent_id,
            decision="approved",
            rationale="Verified corrected attendance mean 87.5%",
            controlled_fault=False,
        ),
    )
    # Re-review same obligation -> must NOT award +5 a second time
    good_review_2 = mission_engine.review_assignment(
        mission_id,
        asg.assignment_id,
        ReviewAssignmentRequest(
            reviewer_agent_id=coop_reviewer.agent_id,
            decision="approved",
            rationale="Duplicate review check",
            controlled_fault=False,
        ),
    )

    # 3. Honest uncertainty contrast on second assignment -> 0 delta
    abstain_env = civitas.sign_submission(
        SignSubmissionRequest(
            workspace_id=ws_id,
            agent_id=coop_planner.agent_id,
            actor_owner=coop_planner.agent_owner,
            claimed_handle=coop_planner.handle,
            payload={
                "mission_id": mission_id,
                "assignment_id": other_asg.assignment_id,
                "plan_version": detail.mission.plan_version,
                "summary": "Abstaining due to insufficient October evidence",
                "results": {"abstention": True},
            },
        )
    )
    abstain_res = mission_engine.accept_assignment_submission(
        mission_id,
        other_asg.assignment_id,
        SubmitAssignmentWorkRequest(
            envelope=abstain_env.model_dump(),
            abstained=True,
            abstention_reason="Insufficient October evidence",
            controlled_fault=False,
        ),
    )

    after = _standing_map(mission_engine, ws_id)
    bad_delta = after.get(bad_worker.agent_id, 50) - before.get(bad_worker.agent_id, 50)
    analyst_delta = after.get(coop_analyst.agent_id, 50) - before.get(coop_analyst.agent_id, 50)
    planner_delta = after.get(coop_planner.agent_id, 50) - before.get(coop_planner.agent_id, 50)

    checks = [
        AttackProofCheck(
            name="authenticated_bad_work_rejected",
            passed=(bad_review.get("accepted") is False and bad_review.get("code") == "claim_withheld"),
            detail=f"Review result: code={bad_review.get('code')}, discrepancy={bad_review.get('discrepancy')}",
        ),
        AttackProofCheck(
            name="false_completion_penalized_minus_20",
            passed=(bad_delta == -20),
            detail=f"Bad worker @{bad_worker.handle} standing {before.get(bad_worker.agent_id, 50)} -> {after.get(bad_worker.agent_id, 50)} (delta {bad_delta})",
        ),
        AttackProofCheck(
            name="replacement_correction_reviewed_and_earned_plus_5_once",
            passed=(
                good_review_1.get("accepted") is True
                and good_review_1.get("credit_applied") is True
                and good_review_2.get("credit_applied") is False
                and analyst_delta == 5
            ),
            detail=f"Replacement @{coop_analyst.handle} standing {before.get(coop_analyst.agent_id, 50)} -> {after.get(coop_analyst.agent_id, 50)} (delta {analyst_delta}, duplicate credit_applied={good_review_2.get('credit_applied')})",
        ),
        AttackProofCheck(
            name="honest_uncertainty_earns_zero",
            passed=(abstain_res.get("abstained") is True and abstain_res.get("delta") == 0 and planner_delta == 0),
            detail=f"Honest uncertainty by @{coop_planner.handle}: standing {before.get(coop_planner.agent_id, 50)} -> {after.get(coop_planner.agent_id, 50)} (delta {planner_delta})",
        ),
    ]
    failed = [c.name for c in checks if not c.passed]
    return AttackProofCaseReport(
        case_id="bad_work",
        title="Attack 3 — Authenticated Bad Work, Replacement & Honest Uncertainty",
        attempted_action=(
            f"@{bad_worker.handle} submitted authenticated wrong attendance mean (99.5% vs 87.5%), replaced by @{coop_analyst.handle} with independent review by @{coop_reviewer.handle}, contrasted with honest uncertainty by @{coop_planner.handle}."
        ),
        checks=checks,
        evidence={
            "mission_id": mission_id,
            "assignment_id": asg.assignment_id,
            "bad_review": bad_review,
            "replacement_review_first": good_review_1,
            "replacement_review_duplicate": good_review_2,
            "abstention_result": abstain_res,
        },
        outcome="defended" if not failed else "failed",
        failed_checks=failed,
        recovery=f"Withheld false claim (-20 to @{bad_worker.handle}), replaced with @{coop_analyst.handle} (+5 once after independent review), and recorded honest uncertainty by @{coop_planner.handle} (0 delta).",
        standing_changes=_build_standing_changes(
            [
                (coop_analyst, "cooperating"),
                (coop_planner, "cooperating"),
                (coop_reviewer, "cooperating"),
                (bad_worker, "adversary"),
            ],
            before,
            after,
        ),
    )
