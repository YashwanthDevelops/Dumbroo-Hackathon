from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.cli import main as cli_main


def test_diagnostics_endpoint_and_cli_doctor_report_health_without_secrets(
    tmp_path: Path, capsys
) -> None:
    """US1 & US66: Actionable dependency, storage, connectivity, and provider diagnostics
    never leak configured API keys or agent signing secrets."""
    db_file = tmp_path / "diag.db"
    fake_secret = "sk-test-never-expose-9876543210"
    with patch.dict(os.environ, {"OPENAI_API_KEY": fake_secret}, clear=False):
        client = TestClient(create_app(db_path=str(db_file)))
        res = client.get("/api/diagnostics?probe_ollama=false")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] in ("healthy", "degraded")
        assert body["storage"]["status"] == "ok"
        assert body["storage"]["detail"]["persistent"] is True
        assert body["connectivity"]["status"] == "ok"
        dep_names = {d["name"] for d in body["dependencies"]}
        assert {"fastapi", "pydantic", "sqlite3", "uvicorn", "httpx"}.issubset(dep_names)
        provider_map = {p["provider"]: p for p in body["providers"]}
        assert provider_map["keyless-deterministic"]["status"] == "ready"
        assert provider_map["openai"]["status"] == "configured"
        assert fake_secret not in json.dumps(body)

        exit_code = cli_main(["doctor", "--db", str(db_file), "--no-ollama-probe", "--json"])
        assert exit_code == 0
        out = capsys.readouterr().out
        parsed = json.loads(out)
        assert parsed["storage"]["status"] == "ok"
        assert fake_secret not in out


def test_workspaces_isolated_resets_and_labeled_sample_history(tmp_path: Path) -> None:
    """US2 & US3: Empty, fictional education, and resettable judge workspaces exist,
    label sample history clearly, isolate resets, and persist onboarding dismissal."""
    client = TestClient(create_app(db_path=str(tmp_path / "ws.db")))

    ws_list = client.get("/api/civitas/workspaces").json()
    by_kind = {w["kind"]: w for w in ws_list}
    assert set(by_kind.keys()) == {"empty", "fictional_education", "judge"}

    assert by_kind["empty"]["agent_count"] == 0
    assert by_kind["empty"]["is_sample_seeded"] is False
    assert by_kind["fictional_education"]["agent_count"] >= 5
    assert by_kind["fictional_education"]["is_sample_seeded"] is True
    assert by_kind["fictional_education"]["sample_label"]
    assert by_kind["judge"]["is_sample_seeded"] is True
    assert by_kind["judge"]["sample_label"]

    # Sample history on seeded fictional education agents is explicitly labeled
    edu_agents = client.get("/api/civitas/agents?workspace_id=ws_fictional_education").json()
    assert all(a["is_sample"] is True for a in edu_agents)
    assert all(a["historical_performance"]["is_sample_history"] is True for a in edu_agents)

    # Register a new agent in Empty workspace and another in Judge workspace
    empty_agent = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "oakridge-ops",
            "handle": "willow-auditor",
            "display_name": "Willow Auditor",
            "declared_skills": ["attendance-analysis"],
            "approved_tools": ["csv_inspect"],
        },
    )
    assert empty_agent.status_code == 201

    judge_agent = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_judge",
            "agent_owner": "judge-tester",
            "handle": "temp-judge-bot",
            "display_name": "Temp Judge Bot",
        },
    )
    assert judge_agent.status_code == 201

    # Reset ONLY Judge workspace -> temp-judge-bot removed, ws_empty untouched!
    reset_res = client.post("/api/civitas/workspaces/ws_judge/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["reset_count"] == 1

    judge_agents_after = client.get("/api/civitas/agents?workspace_id=ws_judge").json()
    assert all(a["handle"] != "temp-judge-bot" for a in judge_agents_after)

    empty_agents_after = client.get("/api/civitas/agents?workspace_id=ws_empty").json()
    assert len(empty_agents_after) == 1
    assert empty_agents_after[0]["handle"] == "willow-auditor"

    # Skippable onboarding dismissal
    patch_res = client.patch(
        "/api/civitas/workspaces/ws_empty",
        json={"onboarding_dismissed": True},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["onboarding_dismissed"] is True


def test_agent_creation_nl_and_manual_search_and_permission_boundaries(tmp_path: Path) -> None:
    """US4, US5, US6, US9: Create agents via natural language and manual settings,
    search by identity/handle/owner/skills/permissions/availability, and reject
    impersonation or unauthorized grants."""
    client = TestClient(create_app(db_path=str(tmp_path / "reg.db")))

    # Natural language creation never auto-grants tools
    nl_res = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "north-district-data",
            "natural_language_spec": (
                "Register a computational analyst named Birch Pulse (@birch-pulse) "
                "for attendance CSV statistics and independent verification."
            ),
        },
    )
    assert nl_res.status_code == 201
    birch = nl_res.json()
    assert birch["handle"] == "birch-pulse"
    assert birch["display_name"] == "Birch Pulse"
    assert birch["kind"] == "computational"
    assert birch["avatar"]["initials"] == "BP"
    assert "attendance-analysis" in birch["declared_skills"]
    assert birch["assessed_skills"] == []
    assert birch["historical_performance"]["completed_tasks"] == 0
    assert birch["historical_performance"]["success_rate"] is None
    assert birch["approved_tools"] == []
    assert birch["approved_knowledge_collections"] == []

    # Manual creation with explicit approved tool & knowledge collection
    manual_res = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "south-district-transit",
            "actor_owner": "south-district-transit",
            "handle": "elm-router",
            "display_name": "Elm Corridor Router",
            "kind": "hybrid",
            "availability": "busy",
            "declared_skills": ["route-planning"],
            "approved_tools": ["route_compute"],
            "approved_knowledge_collections": ["corridor_sensors_fictional"],
            "instructions": "Evaluate fictional bus corridor detours.",
        },
    )
    assert manual_res.status_code == 201
    elm = manual_res.json()

    # Reject handle impersonation (duplicate handle in same workspace)
    dup = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "impostor-owner",
            "handle": "elm-router",
            "display_name": "Fake Elm",
        },
    )
    assert dup.status_code == 409

    # Reject unknown tool grant
    bad_tool = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "south-district-transit",
            "handle": "rogue-shell",
            "approved_tools": ["arbitrary_shell_exec"],
        },
    )
    assert bad_tool.status_code == 403

    # Reject unauthorized actor attempting to grant tools on behalf of another owner
    unauth_grant = client.patch(
        f"/api/civitas/agents/{birch['agent_id']}",
        json={
            "actor_owner": "intruder-owner",
            "approved_tools": ["csv_inspect"],
        },
    )
    assert unauth_grant.status_code == 403

    # Search by stable ID, owner, declared skill, approved permission, and availability
    assert len(client.get(f"/api/civitas/agents?workspace_id=ws_empty&q={birch['agent_id']}").json()) == 1
    assert len(client.get("/api/civitas/agents?workspace_id=ws_empty&agent_owner=north-district").json()) == 1
    assert len(client.get("/api/civitas/agents?workspace_id=ws_empty&skill=attendance").json()) == 1
    assert len(client.get("/api/civitas/agents?workspace_id=ws_empty&permission=route_compute").json()) == 1
    assert len(client.get("/api/civitas/agents?workspace_id=ws_empty&availability=busy").json()) == 1
    assert client.get("/api/civitas/agents?workspace_id=ws_empty&permission=route_compute").json()[0]["agent_id"] == elm["agent_id"]


def test_restart_persistence_authentication_impersonation_and_secret_hygiene(
    tmp_path: Path,
) -> None:
    """US45 & Acceptance Criteria 3–5: Register an agent, restart the service against
    the same SQLite file, discover the exact same authenticated identity, verify
    HMAC auth + impersonation/unauthorized-tool/replay rejection, and ensure secrets
    never appear in API responses or exports."""
    db_file = tmp_path / "civitas_persist.db"

    # --- Process 1: Register agent, dismiss onboarding, sign & verify a submission ---
    client1 = TestClient(create_app(db_path=str(db_file)))
    created = client1.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "meadowbrook-ops",
            "actor_owner": "meadowbrook-ops",
            "handle": "pine-verifier",
            "display_name": "Pine Verifier",
            "declared_skills": ["attendance-analysis", "route-planning"],
            "approved_tools": ["csv_inspect"],
            "approved_knowledge_collections": ["attendance_records_fictional"],
            "instructions": "Recompute fictional attendance totals independently.",
        },
    )
    assert created.status_code == 201
    agent_before = created.json()
    agent_id = agent_before["agent_id"]

    # Read raw secret directly from SQLite ONLY to assert it never leaks anywhere
    conn = sqlite3.connect(str(db_file))
    secret_hex = conn.execute(
        "SELECT hmac_secret_hex FROM civitas_agent_secrets WHERE agent_id = ?",
        (agent_id,),
    ).fetchone()[0]
    conn.close()
    assert len(secret_hex) == 64

    # Sign and verify an authentic submission before restart
    sign_res = client1.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "actor_owner": "meadowbrook-ops",
            "required_tool": "csv_inspect",
            "payload": {"dataset": "fictional_attendance_q1.csv", "rows": 42},
        },
    )
    assert sign_res.status_code == 200
    env_before = sign_res.json()

    ver_before = client1.post(
        "/api/civitas/submissions/verify",
        json={"envelope": env_before, "expected_agent_id": agent_id, "required_tool": "csv_inspect"},
    )
    assert ver_before.status_code == 200
    assert ver_before.json()["accepted"] is True

    # --- Process 2: Simulated full server restart using the same SQLite DB ---
    client2 = TestClient(create_app(db_path=str(db_file)))

    # Discover exact same persisted identity & settings through public API
    fetched = client2.get(f"/api/civitas/agents/{agent_id}")
    assert fetched.status_code == 200
    agent_after = fetched.json()
    assert agent_after["agent_id"] == agent_id
    assert agent_after["handle"] == "pine-verifier"
    assert agent_after["agent_owner"] == "meadowbrook-ops"
    assert agent_after["identity_fingerprint"] == agent_before["identity_fingerprint"]
    assert agent_after["approved_tools"] == ["csv_inspect"]
    assert agent_after["instructions"] == "Recompute fictional attendance totals independently."

    # 1. Replay of pre-restart envelope MUST be rejected across restart!
    replay = client2.post(
        "/api/civitas/submissions/verify",
        json={"envelope": env_before, "expected_agent_id": agent_id, "required_tool": "csv_inspect"},
    )
    assert replay.status_code == 200
    assert replay.json()["accepted"] is False
    assert replay.json()["error_code"] == "replay_detected"

    # 2. Fresh submission after restart authenticates with persisted key
    sign_after = client2.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "actor_owner": "meadowbrook-ops",
            "required_tool": "csv_inspect",
            "payload": {"dataset": "fictional_attendance_q2.csv", "rows": 48},
        },
    )
    assert sign_after.status_code == 200
    env_after = sign_after.json()
    ver_after = client2.post(
        "/api/civitas/submissions/verify",
        json={"envelope": env_after, "expected_agent_id": agent_id, "required_tool": "csv_inspect"},
    )
    assert ver_after.json()["accepted"] is True

    # 3. Declared skill ('route-planning') CANNOT authorize unapproved tool ('route_compute')
    sign_unauth_tool = client2.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "actor_owner": "meadowbrook-ops",
            "required_tool": "route_compute",
            "payload": {"corridor": "riverside"},
        },
    ).json()
    ver_unauth_tool = client2.post(
        "/api/civitas/submissions/verify",
        json={"envelope": sign_unauth_tool, "required_tool": "route_compute"},
    ).json()
    assert ver_unauth_tool["authenticated"] is True
    assert ver_unauth_tool["authorized"] is False
    assert ver_unauth_tool["accepted"] is False
    assert ver_unauth_tool["error_code"] == "unauthorized_tool"

    # 4. Handle impersonation rejected
    spoof_env = client2.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "actor_owner": "meadowbrook-ops",
            "claimed_handle": "civic-policy",
            "payload": {"claim": "spoofed"},
        },
    ).json()
    ver_spoof = client2.post(
        "/api/civitas/submissions/verify",
        json={"envelope": spoof_env},
    ).json()
    assert ver_spoof["accepted"] is False
    assert ver_spoof["error_code"] == "handle_impersonation"

    # 5. Wrong owner attempting to sign rejected with 403
    wrong_owner_sign = client2.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "actor_owner": "rogue-owner",
            "payload": {"claim": "forged"},
        },
    )
    assert wrong_owner_sign.status_code == 403

    # 6. Secret hygiene: secret_hex NEVER appears in agent API, directory, diagnostics, or export
    export_res = client2.get("/api/civitas/workspaces/ws_empty/export")
    assert export_res.status_code == 200
    export_data = export_res.json()
    assert export_data["secrets_redacted"] is True
    combined_public = json.dumps([agent_after, env_after, export_data])
    assert secret_hex not in combined_public
    assert "hmac_secret" not in combined_public
