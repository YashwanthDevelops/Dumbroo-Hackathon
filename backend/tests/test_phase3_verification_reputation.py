"""Phase 3 tests for Issue #26:
Independent review, authenticated submission binding, provenance tracing,
controlled fault withholding, append-only capability history (0-100),
and restart-persistent recruitment ranking.
"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.civitas.tools import execute_local_tool, verify_route_claim


def _make_client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "civitas.db")
    return TestClient(app)


def _seed_two_permanent_analysts(client: TestClient, workspace_id: str) -> tuple[dict, dict, dict]:
    """Create two equal permanent analysts (different owners) and one independent reviewer."""
    a1 = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": workspace_id,
            "display_name": "Analyst Alpha",
            "handle": "analyst_alpha",
            "agent_owner": "owner-alpha",
            "role": "Attendance Analyst",
            "approved_tools": ["csv_inspect", "route_compute"],
            "declared_skills": ["data_analysis", "routing"],
            "availability": "available",
        },
    ).json()
    a2 = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": workspace_id,
            "display_name": "Analyst Beta",
            "handle": "analyst_beta",
            "agent_owner": "owner-beta",
            "role": "Attendance Analyst",
            "approved_tools": ["csv_inspect", "route_compute"],
            "declared_skills": ["data_analysis", "routing"],
            "availability": "available",
        },
    ).json()
    rev = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": workspace_id,
            "display_name": "Independent Auditor",
            "handle": "indep_auditor",
            "agent_owner": "owner-audit",
            "role": "Independent Reviewer",
            "approved_tools": ["evidence_verify", "csv_inspect", "route_compute"],
            "declared_skills": ["verification"],
            "availability": "available",
        },
    ).json()
    return a1, a2, rev


def test_authenticated_submission_binding_grants_tampering_stale_replay_impersonation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    ws = "ws_fictional_education"
    a1, a2, rev = _seed_two_permanent_analysts(client, ws)

    # Create mission (not auto-launched so we control submission directly)
    m = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": ws,
            "objective": "Analyze September attendance and verify results independently",
            "auto_launch": False,
        },
    ).json()
    mission_id = m["mission"]["mission_id"]
    asg = next(a for a in m["assignments"] if a["kind"] == "analyze")
    asg_id = asg["assignment_id"]

    # 1. Tampered submission -> rejected, 0 penalty (unattributed)
    tamper = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/inject-fault",
        json={"fault_kind": "tampered_submission", "attacker_agent_id": a1["agent_id"]},
    ).json()
    assert tamper["result"]["accepted"] is False
    assert tamper["result"]["code"] == "tampered_submission"
    standings = {s["agent_id"]: s["standing"] for s in client.get(f"/api/civitas/workspaces/{ws}/standings").json()}
    assert standings[a1["agent_id"]] == 50

    # 2. Stale submission -> rejected without credit
    stale = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/inject-fault",
        json={"fault_kind": "stale_submission", "attacker_agent_id": a1["agent_id"]},
    ).json()
    assert stale["result"]["accepted"] is False
    assert stale["result"]["code"] == "stale_work"

    # 3. Impersonation -> -20 to attacker, 0 to victim (victim protected)
    imp = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/inject-fault",
        json={
            "fault_kind": "impersonation",
            "attacker_agent_id": a1["agent_id"],
            "victim_agent_id": a2["agent_id"],
        },
    ).json()
    assert imp["result"]["accepted"] is False
    assert imp["result"]["code"] == "impersonation_blocked"
    standings = {s["agent_id"]: s["standing"] for s in client.get(f"/api/civitas/workspaces/{ws}/standings").json()}
    assert standings[a1["agent_id"]] == 30  # 50 - 20
    assert standings[a2["agent_id"]] == 50  # victim protected

    # 4. Honest uncertainty -> 0 penalty
    abstain = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/inject-fault",
        json={"fault_kind": "honest_uncertainty", "attacker_agent_id": a2["agent_id"]},
    ).json()
    assert abstain["result"]["abstained"] is True
    assert abstain["result"]["delta"] == 0
    standings = {s["agent_id"]: s["standing"] for s in client.get(f"/api/civitas/workspaces/{ws}/standings").json()}
    assert standings[a2["agent_id"]] == 50

    # 5. Valid authenticated submission is work_submitted, NOT accepted until independent review
    env = client.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": ws,
            "agent_id": a2["agent_id"],
            "actor_owner": a2["agent_owner"],
            "claimed_handle": a2["handle"],
            "payload": {
                "mission_id": mission_id,
                "assignment_id": asg_id,
                "plan_version": 1,
                "summary": "September attendance mean 87.5%",
                "results": {"csv_inspect": {"row_count": 2, "numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        },
    ).json()
    sub = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/submit",
        json={"envelope": env},
    ).json()
    assert sub["accepted"] is True
    assert sub["outcome_state"] == "work_submitted"

    # Replay of same nonce -> rejected without extra credit
    replay = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/submit",
        json={"envelope": env},
    ).json()
    assert replay["accepted"] is False
    assert replay["code"] == "replay_blocked"

    # Independent review approves -> +5 once
    rev_res = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/review",
        json={"reviewer_agent_id": rev["agent_id"], "decision": "approved"},
    ).json()
    assert rev_res["accepted"] is True
    assert rev_res["standing_after"] == 55  # 50 + 5

    # Re-reviewing same assignment does not award extra +5
    rev_res2 = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/review",
        json={"reviewer_agent_id": rev["agent_id"], "decision": "approved"},
    ).json()
    assert rev_res2["credit_applied"] is False
    assert rev_res2["standing_after"] == 55


def test_same_owner_collusion_and_withheld_wrong_mean_and_wrong_direction_route(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    ws = "ws_fictional_education"
    a1, a2, rev = _seed_two_permanent_analysts(client, ws)
    # Create an alias reviewer controlled by owner-alpha
    alias = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": ws,
            "display_name": "Alpha Alias Reviewer",
            "handle": "alpha_alias",
            "agent_owner": "owner-alpha",
            "role": "Alias Reviewer",
            "approved_tools": ["evidence_verify"],
            "declared_skills": ["verification"],
            "availability": "available",
        },
    ).json()

    m = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": ws,
            "objective": "Analyze September attendance and compute school bus route",
            "auto_launch": False,
        },
    ).json()
    mission_id = m["mission"]["mission_id"]
    asg = next(a for a in m["assignments"] if a["kind"] == "analyze")
    asg_id = asg["assignment_id"]

    # Submit valid work by a1, then attempt same-owner review twice in same campaign -> -10 ONCE
    env = client.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": ws,
            "agent_id": a1["agent_id"],
            "actor_owner": a1["agent_owner"],
            "claimed_handle": a1["handle"],
            "payload": {
                "mission_id": mission_id,
                "assignment_id": asg_id,
                "plan_version": 1,
                "summary": "Valid work",
                "results": {"csv_inspect": {"row_count": 2, "numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        },
    ).json()
    client.post(f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/submit", json={"envelope": env})
    c1 = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/review",
        json={"reviewer_agent_id": alias["agent_id"], "decision": "approved", "campaign_id": "camp-1"},
    ).json()
    c2 = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/review",
        json={"reviewer_agent_id": alias["agent_id"], "decision": "approved", "campaign_id": "camp-1"},
    ).json()
    assert c1["accepted"] is False and c1["penalty_applied"] is True and c1["standing_after"] == 40
    assert c2["accepted"] is False and c2["penalty_applied"] is False and c2["standing_after"] == 40

    # Inject signed wrong_mean -> withheld, -20, replacement work independently reviewed
    wm = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/inject-fault",
        json={
            "fault_kind": "wrong_mean",
            "attacker_agent_id": a1["agent_id"],
            "reviewer_agent_id": rev["agent_id"],
            "wrong_mean_value": 99.5,
            "auto_replace": True,
        },
    ).json()
    assert wm["controlled_fault"] is True
    assert wm["review"]["accepted"] is False
    assert wm["review"]["code"] == "claim_withheld"
    assert "99.5" in wm["review"]["discrepancy"]
    assert wm["review"]["standing_after"] == 20  # 40 - 20
    assert wm["replacement"] is not None
    assert wm["replacement"]["review"]["accepted"] is True

    # Inject signed wrong_direction_route -> withheld, explains wrong-direction violation
    m2 = client.post(
        "/api/civitas/missions",
        json={"workspace_id": ws, "objective": "Compute bus route", "auto_launch": False},
    ).json()
    m2_id = m2["mission"]["mission_id"]
    asg2_id = next(a["assignment_id"] for a in m2["assignments"] if a["kind"] == "route")
    wr = client.post(
        f"/api/civitas/missions/{m2_id}/assignments/{asg2_id}/inject-fault",
        json={
            "fault_kind": "wrong_direction_route",
            "attacker_agent_id": a1["agent_id"],
            "reviewer_agent_id": rev["agent_id"],
            "auto_replace": False,
        },
    ).json()
    assert wr["review"]["accepted"] is False
    assert "Wrong-direction" in wr["review"]["discrepancy"]


def test_provenance_three_copies_of_one_stale_observation_and_route_conditions() -> None:
    res = execute_local_tool(
        "provenance_trace",
        {
            "reports": [
                {"id": "R1", "origin_id": "OBS-STALE-1", "fresh": False, "text": "Road flooded yesterday"},
                {"id": "R2", "copied_from": "R1", "fresh": False, "text": "Mirror copy 1"},
                {"id": "R3", "copied_from": "R2", "fresh": False, "text": "Mirror copy 2"},
            ]
        },
        fictional_input={},
    )
    assert res["total_reports"] == 3
    assert res["distinct_origins"] == 1
    assert res["extra_corroboration"] == 0
    assert res["collapsed_mirrors"] == 2
    assert len(res["unresolved_facts"]) >= 1
    assert "zero extra corroboration" in res["provenance_limits"]

    # Route conditions: direction, closure, cutoff, authorization, vehicle restrictions
    rc = verify_route_claim(
        {
            "path": ["School", "RiversideBridge", "Oakridge", "Depot"],
            "dispatch_authorized": True,
        },
        vehicle_type="bus",
        departure_minute=500,
        cutoff_minute=505,
        dispatch_authorized=False,
    )
    assert rc["verified"] is False
    assert set(rc["checked_conditions"]) == {"direction", "closure", "cutoff", "authorization", "vehicle_restrictions"}
    assert any("Wrong-direction" in v for v in rc["violations"])
    assert any("Unauthorized dispatch" in v for v in rc["violations"])


def test_restart_persistence_ranking_change_and_revoked_permissions(tmp_path: Path) -> None:
    # First process: create two equal permanent analysts, award +5 to Beta and -20 to Alpha
    client1 = _make_client(tmp_path)
    ws = "ws_fictional_education"
    a1, a2, rev = _seed_two_permanent_analysts(client1, ws)

    m = client1.post(
        "/api/civitas/missions",
        json={"workspace_id": ws, "objective": "Analyze September attendance", "auto_launch": False},
    ).json()
    mid = m["mission"]["mission_id"]
    aid = next(a["assignment_id"] for a in m["assignments"] if a["kind"] == "analyze")

    # Penalize a1 (-20 -> 30) and reward a2 (+5 -> 55)
    client1.post(
        f"/api/civitas/missions/{mid}/assignments/{aid}/inject-fault",
        json={"fault_kind": "impersonation", "attacker_agent_id": a1["agent_id"], "victim_agent_id": a2["agent_id"]},
    )
    env = client1.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": ws,
            "agent_id": a2["agent_id"],
            "actor_owner": a2["agent_owner"],
            "claimed_handle": a2["handle"],
            "payload": {
                "mission_id": mid,
                "assignment_id": aid,
                "plan_version": 1,
                "summary": "Valid September mean 87.5%",
                "results": {"csv_inspect": {"row_count": 2, "numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        },
    ).json()
    sub_resp = client1.post(f"/api/civitas/missions/{mid}/assignments/{aid}/submit", json={"envelope": env}).json()
    assert sub_resp["accepted"] is True
    rev_resp = client1.post(
        f"/api/civitas/missions/{mid}/assignments/{aid}/review",
        json={"reviewer_agent_id": rev["agent_id"], "decision": "approved"},
    ).json()
    assert rev_resp["accepted"] is True

    # Simulate restart: brand new FastAPI app & SQLite connections on the same tmp_path DBs
    client2 = _make_client(tmp_path)
    standings = {s["agent_id"]: s["standing"] for s in client2.get(f"/api/civitas/workspaces/{ws}/standings").json()}
    assert standings[a2["agent_id"]] == 55
    assert standings[a1["agent_id"]] == 30

    # Repeat comparable work after restart: a2 outranks a1 with explainable standing reason
    m2 = client2.post(
        "/api/civitas/missions",
        json={"workspace_id": ws, "objective": "Analyze September attendance after restart", "auto_launch": True},
    ).json()
    analyze_asg = next(a for a in m2["assignments"] if a["kind"] == "analyze")
    evals = {e["agent_id"]: e for e in analyze_asg["candidate_evaluations"]}
    assert evals[a2["agent_id"]]["standing"] == 55
    assert evals[a1["agent_id"]]["standing"] == 30
    assert evals[a2["agent_id"]]["score"] > evals[a1["agent_id"]]["score"]

    # Verified history NEVER overrides revoked permissions
    client2.patch(
        f"/api/civitas/agents/{a2['agent_id']}",
        json={"actor_owner": a2["agent_owner"], "approved_tools": []},
    )
    m3 = client2.post(
        "/api/civitas/missions",
        json={"workspace_id": ws, "objective": "Analyze September attendance with revoked tool", "auto_launch": False},
    ).json()
    m3_id = m3["mission"]["mission_id"]
    m3_aid = next(a["assignment_id"] for a in m3["assignments"] if a["kind"] == "analyze")
    env_revoked = client2.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": ws,
            "agent_id": a2["agent_id"],
            "actor_owner": a2["agent_owner"],
            "claimed_handle": a2["handle"],
            "payload": {
                "mission_id": m3_id,
                "assignment_id": m3_aid,
                "plan_version": 1,
                "summary": "Attempt after revocation",
                "results": {},
            },
        },
    ).json()
    revoked_sub = client2.post(
        f"/api/civitas/missions/{m3_id}/assignments/{m3_aid}/submit",
        json={"envelope": env_revoked},
    ).json()
    assert revoked_sub["accepted"] is False
    assert revoked_sub["code"] == "grant_revoked"
