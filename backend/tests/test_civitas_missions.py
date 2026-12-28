from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app


SAMPLE_CSV = (
    "campus,month,attendance_pct\n"
    "Oakridge,August,95\n"
    "Cedar,August,91\n"
    "Oakridge,September,94\n"
    "Cedar,September,81\n"
)


def _client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "civitas_missions.db"
    return TestClient(create_app(db_path=str(db_file)))


def test_mission_reuse_existing_agents_three_plus_and_follow_up_revision(tmp_path: Path) -> None:
    """Launch a mission via chat with CSV attachment, verify >=3 independent agents complete work,
    ask a selection explanation question without restarting, then send 'Focus on September only'
    to invalidate affected work while preserving unaffected work and version history.
    """
    client = _client(tmp_path)

    create_res = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Analyze Oakridge attendance CSV and verify bridge route clearance before 08:30.",
            "input_mode": "chat",
            "constraints": {
                "budget_limit": 50,
                "max_participants": 6,
                "require_independent_review": True,
            },
            "attachments": [
                {
                    "filename": "attendance.csv",
                    "content_type": "text/csv",
                    "content": SAMPLE_CSV,
                }
            ],
        },
    )
    assert create_res.status_code == 201, create_res.text
    detail = create_res.json()
    mission_id = detail["mission"]["mission_id"]
    assert detail["mission"]["status"] == "draft"
    assert len(detail["attachments"]) == 1
    assert len(detail["assignments"]) >= 3

    # Launch execution
    launch_res = client.post(f"/api/civitas/missions/{mission_id}/launch")
    assert launch_res.status_code == 200, launch_res.text
    launched = launch_res.json()
    assert launched["mission"]["status"] == "completed"

    completed = [a for a in launched["assignments"] if a["status"] in ("completed", "reviewed")]
    unique_agents = {a["assigned_agent_id"] for a in completed if a["assigned_agent_id"]}
    assert len(unique_agents) >= 3, f"Expected >=3 agents, got {unique_agents}"
    assert all(a["submission_verified"] for a in completed)

    # Verify owner independence for independent review assignment
    review_asg = next(a for a in completed if a["kind"] == "verify")
    executor_owners = {a["assigned_owner"] for a in completed if a["kind"] != "verify"}
    assert review_asg["assigned_owner"] not in executor_owners

    # Typed inbox messages delivered and ordered events recorded
    assert len(launched["inbox_messages"]) >= 4
    seqs = [ev["seq"] for ev in launched["events"]]
    assert seqs == sorted(seqs) and len(seqs) == len(set(seqs))

    # Selection explanation question answered without restarting / changing plan_version
    plan_v_before = launched["mission"]["plan_version"]
    explain_res = client.post(
        f"/api/civitas/missions/{mission_id}/follow-up",
        json={"message": "Why was each agent selected or excluded?"},
    )
    assert explain_res.status_code == 200
    explained = explain_res.json()
    assert explained["mission"]["plan_version"] == plan_v_before
    assert any(m["kind"] == "explanation" for m in explained["messages"])

    # Follow-up revision: "Focus on September only"
    rev_res = client.post(
        f"/api/civitas/missions/{mission_id}/follow-up",
        json={"message": "Focus on September only", "execute_immediately": True},
    )
    assert rev_res.status_code == 200
    revised = rev_res.json()
    assert revised["mission"]["plan_version"] == plan_v_before + 1
    assert revised["mission"]["constraints"]["time_scope"] == "September"
    assert len(revised["mission"]["plan_versions"]) >= 2

    invalidated = [a for a in revised["assignments"] if a["status"] == "invalidated"]
    preserved_v1 = [
        a for a in revised["assignments"] if a["plan_version"] == 1 and a["status"] == "completed"
    ]
    recomputed_v2 = [
        a for a in revised["assignments"] if a["plan_version"] == 2 and a["status"] in ("completed", "reviewed")
    ]
    assert len(invalidated) >= 1
    assert len(preserved_v1) >= 1  # policy/route work preserved
    assert len(recomputed_v2) >= 1  # affected data/review recomputed
    assert any("2 row(s)" in (a["output_summary"] or "") for a in recomputed_v2)


def test_ambiguous_request_flagged_and_clarified(tmp_path: Path) -> None:
    client = _client(tmp_path)
    res = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Compare attendance trend report",
            "input_mode": "chat",
        },
    )
    assert res.status_code == 201
    detail = res.json()
    mission_id = detail["mission"]["mission_id"]
    assert detail["mission"]["status"] == "needs_clarification"
    assert "missing_time_scope" in detail["mission"]["ambiguity_flags"]

    # Launching before clarification must be rejected
    bad_launch = client.post(f"/api/civitas/missions/{mission_id}/launch")
    assert bad_launch.status_code == 400

    # Clarifying in chat resolves ambiguity and runs the mission
    clarify = client.post(
        f"/api/civitas/missions/{mission_id}/follow-up",
        json={"message": "Use September only please.", "execute_immediately": True},
    )
    assert clarify.status_code == 200
    assert clarify.json()["mission"]["status"] == "completed"
    assert clarify.json()["mission"]["constraints"]["time_scope"] == "September"


def test_missing_expertise_spawns_unproven_specialist_with_idempotency(tmp_path: Path) -> None:
    """In the empty workspace, missing expertise triggers a specialist proposal.
    Approving creates ONE authenticated unproven agent, runs real work, and rejects duplicate approvals.
    """
    client = _client(tmp_path)

    # Create mission in empty workspace where no agents exist
    res = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_empty",
            "objective": "Analyze attendance CSV dataset for September anomalies.",
            "input_mode": "structured",
            "constraints": {
                "budget_limit": 20,
                "require_independent_review": False,
            },
            "attachments": [
                {"filename": "sept.csv", "content_type": "text/csv", "content": SAMPLE_CSV}
            ],
            "structured_tasks": [
                {
                    "task_key": "analyze_csv",
                    "title": "Inspect September CSV",
                    "description": "Profile fictional attendance CSV.",
                    "kind": "analyze",
                    "required_tools": ["csv_inspect"],
                    "required_skills": ["attendance-analysis"],
                    "required_collections": ["attendance_records_fictional"],
                    "depends_on": [],
                    "scope_tag": "data:september",
                    "estimated_cost": 6,
                }
            ],
            "auto_launch": True,
        },
    )
    assert res.status_code == 201, res.text
    detail = res.json()
    mission_id = detail["mission"]["mission_id"]
    assert detail["mission"]["status"] == "awaiting_approval"
    assert len(detail["proposals"]) == 1
    prop = detail["proposals"][0]
    assert prop["status"] == "pending"
    assert prop["authorized_tools"] == ["csv_inspect"]

    # Configure before approving
    cfg = client.patch(
        f"/api/civitas/missions/{mission_id}/proposals/{prop['proposal_id']}",
        json={"estimated_cost": 5, "ttl_minutes": 30},
    )
    assert cfg.status_code == 200
    assert cfg.json()["estimated_cost"] == 5

    # Approve proposal
    approve = client.post(
        f"/api/civitas/missions/{mission_id}/proposals/{prop['proposal_id']}/decide",
        json={"decision": "approve", "idempotency_key": "k1"},
    )
    assert approve.status_code == 200, approve.text
    after = approve.json()
    assert after["mission"]["status"] == "completed"
    assert after["mission"]["budget_used"] == 5
    created_agent_id = after["proposals"][0]["created_agent_id"]
    assert created_agent_id is not None

    # Created agent is authenticated, unproven, and scoped
    agent = client.get(f"/api/civitas/agents/{created_agent_id}").json()
    assert agent["assessed_skills"] == []
    assert agent["historical_performance"]["completed_tasks"] == 0
    assert agent["approved_tools"] == ["csv_inspect"]
    assert len(agent["identity_fingerprint"]) == 16

    other = client.post("/api/civitas/missions", json={
        "workspace_id": "ws_empty",
        "objective": "Inspect September attendance data again",
        "structured_tasks": [{"task_key": "second", "kind": "analyze",
                              "title": "Profile CSV", "required_tools": ["csv_inspect"]}],
        "auto_launch": True,
    }).json()
    assert other["mission"]["status"] == "awaiting_approval"
    candidates = other["assignments"][0]["candidate_evaluations"]
    assert any(c["agent_id"] == created_agent_id and not c["selected"]
               and "temporary specialist belongs to another mission" in c["exclusion_reasons"]
               for c in candidates)

    # Duplicate approval must NOT create a second agent or double-charge budget
    dup = client.post(
        f"/api/civitas/missions/{mission_id}/proposals/{prop['proposal_id']}/decide",
        json={"decision": "approve", "idempotency_key": "k2"},
    )
    assert dup.status_code == 200
    assert dup.json()["mission"]["budget_used"] == 5
    ws_agents = client.get("/api/civitas/agents?workspace_id=ws_empty").json()
    assert len(ws_agents) == 1


def test_reject_proposal_and_unavailable_tool_limitation(tmp_path: Path) -> None:
    client = _client(tmp_path)

    # 1) Reject proposal -> zero agents, zero budget charge
    res = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_empty",
            "objective": "Run policy search for district memos in September.",
            "structured_tasks": [
                {
                    "task_key": "policy_search",
                    "title": "Search policy memos",
                    "description": "Search approved policy memos.",
                    "kind": "research",
                    "required_tools": ["doc_search"],
                    "required_skills": ["policy-research"],
                    "required_collections": ["district_policies_fictional"],
                    "estimated_cost": 7,
                }
            ],
            "auto_launch": True,
        },
    )
    d = res.json()
    mid = d["mission"]["mission_id"]
    pid = d["proposals"][0]["proposal_id"]

    rej = client.post(
        f"/api/civitas/missions/{mid}/proposals/{pid}/decide",
        json={"decision": "reject"},
    )
    assert rej.status_code == 200
    assert rej.json()["mission"]["budget_used"] == 0
    assert rej.json()["proposals"][0]["status"] == "rejected"
    assert client.get("/api/civitas/agents?workspace_id=ws_empty").json() == []

    # 2) Unavailable tool proposal explains limitation and blocks approval
    res2 = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_empty",
            "objective": "Execute shell terminal command on host for September.",
            "auto_launch": True,
        },
    )
    d2 = res2.json()
    mid2 = d2["mission"]["mission_id"]
    prop2 = d2["proposals"][0]
    assert prop2["status"] == "blocked"
    assert "shell_exec" in prop2["unavailable_tools"]
    assert prop2["limitation_note"] is not None

    bad_approve = client.post(
        f"/api/civitas/missions/{mid2}/proposals/{prop2['proposal_id']}/decide",
        json={"decision": "approve"},
    )
    assert bad_approve.status_code == 403


def test_stopped_mission_blocks_stale_approval_and_restart_persists_events(tmp_path: Path) -> None:
    db_file = tmp_path / "restart.db"
    client1 = TestClient(create_app(db_path=str(db_file)))

    res = client1.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_empty",
            "objective": "Analyze September CSV dataset for continuity.",
            "structured_tasks": [
                {
                    "task_key": "csv_task",
                    "title": "Profile CSV",
                    "kind": "analyze",
                    "required_tools": ["csv_inspect"],
                    "required_skills": ["attendance-analysis"],
                    "estimated_cost": 4,
                }
            ],
            "auto_launch": True,
        },
    )
    d = res.json()
    mid = d["mission"]["mission_id"]
    pid = d["proposals"][0]["proposal_id"]

    # Stop the mission
    stop_res = client1.post(f"/api/civitas/missions/{mid}/stop")
    assert stop_res.status_code == 200
    assert stop_res.json()["mission"]["status"] == "stopped"

    # Restart server pointing at the same SQLite DB
    client2 = TestClient(create_app(db_path=str(db_file)))
    reopened = client2.get(f"/api/civitas/missions/{mid}")
    assert reopened.status_code == 200
    assert reopened.json()["mission"]["status"] == "stopped"
    assert len(reopened.json()["events"]) >= 2

    # Incremental event recovery via after_seq
    inc = client2.get(f"/api/civitas/missions/{mid}?after_seq=1").json()
    assert all(ev["seq"] > 1 for ev in inc["events"])

    # Stale approval cannot revive stopped mission or create agent
    stale = client2.post(
        f"/api/civitas/missions/{mid}/proposals/{pid}/decide",
        json={"decision": "approve"},
    )
    assert stale.status_code == 409
    assert client2.get("/api/civitas/agents?workspace_id=ws_empty").json() == []


def test_refusal_reassignment_and_specialist_expiry_promotion(tmp_path: Path) -> None:
    db_file = tmp_path / "expiry.db"
    client = TestClient(create_app(db_path=str(db_file)))

    # 1) Refusal & reassignment with existing education workspace agents
    res = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Trace provenance of September corridor reports.",
            "auto_launch": True,
        },
    )
    d = res.json()
    mid = d["mission"]["mission_id"]
    prov_asg = next(a for a in d["assignments"] if a["task_key"] == "audit_provenance")
    orig_agent = prov_asg["assigned_agent_id"]
    assert orig_agent is not None

    ref = client.post(
        f"/api/civitas/missions/{mid}/assignments/{prov_asg['assignment_id']}/refuse",
        json={"agent_id": orig_agent, "reason": "At capacity", "auto_reassign": True},
    )
    assert ref.status_code == 200
    updated_asg = next(a for a in ref.json()["assignments"] if a["assignment_id"] == prov_asg["assignment_id"])
    assert orig_agent in updated_asg["refused_agent_ids"]

    # 2) Spawn temporary specialist in empty workspace, force expiry, then promote
    m2 = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_empty",
            "objective": "Profile September attendance CSV.",
            "structured_tasks": [
                {
                    "task_key": "csv_only",
                    "title": "CSV Task",
                    "kind": "analyze",
                    "required_tools": ["csv_inspect"],
                    "estimated_cost": 4,
                }
            ],
            "auto_launch": True,
        },
    ).json()
    mid2 = m2["mission"]["mission_id"]
    pid2 = m2["proposals"][0]["proposal_id"]
    approved = client.post(
        f"/api/civitas/missions/{mid2}/proposals/{pid2}/decide",
        json={"decision": "approve"},
    ).json()
    spec_id = approved["proposals"][0]["created_agent_id"]

    # Expire specialist directly in DB to simulate elapsed TTL
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).replace(microsecond=0).isoformat()
    conn = sqlite3.connect(str(db_file))
    conn.execute("UPDATE civitas_mission_specialists SET expires_at = ? WHERE agent_id = ?", (past, spec_id))
    conn.commit()
    conn.close()

    checked = client.get(f"/api/civitas/missions/{mid2}").json()
    assert checked["specialists"][0]["expired"] is True
    assert client.get(f"/api/civitas/agents/{spec_id}").json()["availability"] == "offline"

    # Explicit promotion restores access
    prom = client.post(
        f"/api/civitas/missions/{mid2}/specialists/{spec_id}/promote",
        json={"note": "Passed independent verification"},
    )
    assert prom.status_code == 200
    assert prom.json()["promoted"] is True
    assert client.get(f"/api/civitas/agents/{spec_id}").json()["availability"] == "available"

def test_signed_incorrect_attendance_mean_fails_review(tmp_path, monkeypatch):
    from backend.civitas import mission_engine

    execute = mission_engine.execute_local_tool
    def wrong_profile(tool, *args, **kwargs):
        result = execute(tool, *args, **kwargs)
        if tool == "csv_inspect":
            result["numeric_stats"]["attendance_pct"]["mean"] = 100
        return result

    monkeypatch.setattr(mission_engine, "execute_local_tool", wrong_profile)
    result = _client(tmp_path).post("/api/civitas/missions", json={
        "objective": "Analyze fictional September attendance data",
        "auto_launch": True,
    }).json()
    review = next(a for a in result["assignments"] if a["kind"] == "verify")
    assert review["review_verdict"] == "changes_requested"
    assert review["output_data"]["evidence_verify"]["checks"][0]["delta"] == -12.5
    assert result["mission"]["status"] == "failed"
    assert not result["mission"]["final_synthesis"]


def test_missing_month_does_not_substitute_other_rows(tmp_path):
    result = _client(tmp_path).post("/api/civitas/missions", json={
        "objective": "Analyze fictional October attendance data",
        "attachments": [{"filename": "school.csv", "content_type": "text/csv", "content": SAMPLE_CSV}],
        "auto_launch": True,
    }).json()
    assert result["mission"]["status"] == "failed"
    task = next(a for a in result["assignments"] if a["task_key"] == "analyze_data")
    assert "No CSV rows" in task["output_summary"]


def test_unrelated_message_does_not_launch_policy_search(tmp_path):
    response = _client(tmp_path).post("/api/civitas/missions", json={
        "objective": "Write a poem about September", "auto_launch": True,
    })
    assert response.status_code == 400
    assert "Unsupported objective" in response.text


def test_modal_verb_may_does_not_trigger_month_scope_or_september_only_error(tmp_path):
    from backend.civitas.mission_engine import extract_time_scope

    assert extract_time_scope("Analyze how data may contain anomalies") is None
    assert extract_time_scope("This budget may increase next year") is None
    assert extract_time_scope("Focus on May only") == "May"
    assert extract_time_scope("Analyze May attendance") == "May"
    assert extract_time_scope("in May 2026") == "May"

    # Prompt with modal verb "may" and "data" succeeds without falsely setting time_scope="May"
    res1 = _client(tmp_path).post("/api/civitas/missions", json={
        "objective": "Analyze how attendance data may show campus anomalies",
        "auto_launch": True,
    })
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["mission"]["constraints"]["time_scope"] is None
    assert body1["mission"]["status"] == "completed"

    # Explicit non-September scope without an attachment also succeeds cleanly
    res2 = _client(tmp_path).post("/api/civitas/missions", json={
        "objective": "Analyze May attendance data for Oakridge and Cedar",
        "constraints": {"time_scope": "May"},
        "auto_launch": True,
    })
    assert res2.status_code == 201
    body2 = res2.json()
    assert body2["mission"]["status"] == "completed"
