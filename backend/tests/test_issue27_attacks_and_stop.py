"""Tests for Issue #27:
Prove the three mandatory attacks (separately and together in isolated fictional
workspaces) and human Pause / Revoke / Replace / Stop (including delayed specialist
task and retry delivery after restart) against running missions.
"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _make_client(db_path: Path) -> TestClient:
    return TestClient(create_app(db_path=db_path))


def test_three_attacks_separately_and_together_in_isolated_workspaces(tmp_path: Path) -> None:
    client = _make_client(tmp_path / "civitas.db")

    for mode in ("impersonation", "fabricated_praise", "bad_work", "all_together"):
        resp = client.post(
            "/api/civitas/missions/attack-proof/run",
            json={"mode": mode, "ordinary_workspace_id": "ws_fictional_education"},
        )
        assert resp.status_code == 200, resp.text
        report = resp.json()

        assert report["mode"] == mode
        assert report["isolated_workspace_id"] != "ws_fictional_education"
        assert report["ordinary_workspace_unchanged"] is True
        assert report["adversaries_isolated_from_cooperating"] is True
        assert len(report["cooperating_agents"]) == 3
        assert report["overall_outcome"] == "defended", report
        assert report["controlled_fault"] is True
        assert report["execution_mode"] == "keyless_deterministic"

        expected_case_count = 3 if mode == "all_together" else 1
        assert len(report["cases"]) == expected_case_count
        for case in report["cases"]:
            assert case["outcome"] == "defended", case
            assert case["failed_checks"] == []
            assert case["attempted_action"]
            assert case["recovery"]
            assert case["evidence"]
            assert case["standing_changes"]
            assert all(c["passed"] is True for c in case["checks"])


def test_pause_blocks_dispatch_and_revocation_rechecks_eligibility(tmp_path: Path) -> None:
    client = _make_client(tmp_path / "civitas.db")
    ws = "ws_fictional_education"

    # Create a mission without auto-launch
    created = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": ws,
            "objective": "Analyze September attendance and verify results",
            "auto_launch": False,
        },
    )
    assert created.status_code == 201, created.text
    mission_id = created.json()["mission"]["mission_id"]
    asg = next(a for a in created.json()["assignments"] if a["kind"] == "analyze")

    # Pause mission -> blocks new dispatch
    paused = client.post(
        f"/api/civitas/mission-control/{mission_id}/interventions",
        json={"intervention_type": "pause", "reason": "Operator pause before dispatch"},
    )
    assert paused.status_code == 200
    assert paused.json()["paused"] is True
    assert paused.json()["mission"]["status"] == "paused"

    # Attempting to launch while paused must NOT dispatch pending assignments
    launch_while_paused = client.post(f"/api/civitas/missions/{mission_id}/launch")
    assert launch_while_paused.status_code == 200
    assert launch_while_paused.json()["mission"]["status"] == "paused"
    asg_after = next(
        a for a in launch_while_paused.json()["assignments"] if a["assignment_id"] == asg["assignment_id"]
    )
    assert asg_after["status"] == "pending"

    # Explicit resume unblocks mission
    resumed = client.post(
        f"/api/civitas/mission-control/{mission_id}/interventions",
        json={"intervention_type": "resume", "reason": "Operator resume"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["paused"] is False
    assert resumed.json()["mission"]["status"] in ("running", "awaiting_approval")

    # Revoke an agent and confirm replacement rejects the revoked agent
    agents = client.get(f"/api/civitas/agents?workspace_id={ws}").json()
    target_agent = next(a for a in agents if "csv_inspect" in a["approved_tools"])
    revoked = client.post(
        f"/api/civitas/mission-control/{mission_id}/interventions",
        json={
            "intervention_type": "revoke_agent",
            "target_id": target_agent["agent_id"],
            "reason": "Revoke for eligibility recheck test",
        },
    )
    assert revoked.status_code == 200
    assert target_agent["agent_id"] in revoked.json()["revoked_agent_ids"]

    bad_replace = client.post(
        f"/api/civitas/mission-control/{mission_id}/interventions",
        json={
            "intervention_type": "replace_agent",
            "target_id": asg["assignment_id"],
            "replacement_agent_id": target_agent["agent_id"],
            "reason": "Attempt replacing with revoked agent",
        },
    )
    assert bad_replace.status_code == 409


def test_stop_during_delayed_specialist_and_retry_after_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "civitas_stop_restart.db"
    client = _make_client(db_path)
    ws = "ws_fictional_education"

    # Register a temporary specialist-like agent for the delayed task
    spec = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": ws,
            "display_name": "Delayed Specialist",
            "handle": "delayed_specialist",
            "agent_owner": "owner-specialist",
            "role": "Temporary Specialist",
            "approved_tools": ["csv_inspect"],
            "declared_skills": ["data_analysis"],
            "availability": "available",
        },
    ).json()

    created = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": ws,
            "objective": "Analyze September attendance with delayed specialist",
            "auto_launch": False,
        },
    )
    assert created.status_code == 201
    mission_id = created.json()["mission"]["mission_id"]
    asg = next(a for a in created.json()["assignments"] if a["kind"] == "analyze")
    asg_id = asg["assignment_id"]

    standings_before = {
        s["agent_id"]: s["standing"]
        for s in client.get(f"/api/civitas/workspaces/{ws}/standings").json()
    }

    # Stop mission while delayed specialist task is in flight
    stopped = client.post(
        f"/api/civitas/mission-control/{mission_id}/interventions",
        json={"intervention_type": "stop", "reason": "Human Stop during delayed specialist task"},
    )
    assert stopped.status_code == 200
    stop_state = stopped.json()
    assert stop_state["mission"]["status"] == "stopped"
    assert stop_state["mission"]["budget_reserved"] == 0  # unused reservations released
    assert stop_state["reputation_frozen"] is True
    assert stop_state["credit_frozen"] is True
    budget_used_at_stop = stop_state["mission"]["budget_used"]

    # Simulate backend restart (new FastAPI app against same SQLite DB)
    client_after_restart = _make_client(db_path)

    restart_report = client_after_restart.post(
        f"/api/civitas/mission-control/{mission_id}/restart-check"
    ).json()
    assert restart_report["status"] == "stopped"
    assert restart_report["implicit_restart_triggered"] is False
    assert restart_report["reputation_frozen"] is True
    assert restart_report["credit_frozen"] is True
    assert restart_report["idempotent"] is True

    # Retry delayed specialist submission after restart -> audit-only
    late_env = client_after_restart.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": ws,
            "agent_id": spec["agent_id"],
            "actor_owner": spec["agent_owner"],
            "claimed_handle": spec["handle"],
            "payload": {
                "mission_id": mission_id,
                "assignment_id": asg_id,
                "plan_version": 1,
                "summary": "Late specialist output after Stop + restart",
                "results": {"csv_inspect": {"numeric_stats": {"attendance_pct": {"mean": 87.5}}}},
            },
        },
    ).json()
    late_submit = client_after_restart.post(
        f"/api/civitas/missions/{mission_id}/assignments/{asg_id}/submit",
        json={"envelope": late_env},
    ).json()
    assert late_submit["accepted"] is False
    assert late_submit["code"] == "mission_stopped"
    assert late_submit["audit_only"] is True

    # Also retry via mission-control late-reply endpoint
    late_reply = client_after_restart.post(
        f"/api/civitas/mission-control/{mission_id}/late-reply",
        json={
            "assignment_id": asg_id,
            "agent_id": spec["agent_id"],
            "payload_summary": "Late specialist retry after restart",
            "claimed_credit": 10,
        },
    ).json()
    assert late_reply["mission"]["status"] == "stopped"
    assert late_reply["mission"]["budget_used"] == budget_used_at_stop
    assert late_reply["mission"]["budget_reserved"] == 0
    assert len(late_reply["late_replies_blocked"]) >= 1

    # Confirm no trust change after late delivery
    standings_after = {
        s["agent_id"]: s["standing"]
        for s in client_after_restart.get(f"/api/civitas/workspaces/{ws}/standings").json()
    }
    assert standings_after == standings_before
