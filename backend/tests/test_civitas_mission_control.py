from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _make_client(tmp_path) -> TestClient:
    app = create_app(db_path=str(tmp_path / "mc_test.db"))
    return TestClient(app)


def _create_sample_mission(client: TestClient, *, objective: str | None = None, auto_launch: bool = True) -> dict:
    resp = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": objective
            or "Analyze Oakridge fictional attendance CSV for September and generate chart summary.",
            "input_mode": "chat",
            "constraints": {
                "budget_limit": 40,
                "max_participants": 6,
                "time_scope": "September",
                "require_independent_review": True,
            },
            "attachments": [
                {
                    "filename": "attendance_fictional.csv",
                    "content_type": "text/csv",
                    "content": "campus,month,attendance_pct\nOakridge,September,94\nCedar,September,82\n",
                }
            ],
            "auto_launch": auto_launch,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_mission_control_state_sse_reconnect_and_replay(tmp_path):
    client = _make_client(tmp_path)
    created = _create_sample_mission(client)
    mid = created["mission"]["mission_id"]

    state_res = client.get(f"/api/civitas/mission-control/{mid}")
    assert state_res.status_code == 200
    state = state_res.json()
    assert state["operation_mode"] == "supervised"
    assert "Keyless" in state["source_mode_label"]
    assert len(state["graph"]["nodes"]) >= 2
    assert len(state["timeline"]) >= 1
    assert len(state["artifacts"]) == 1

    # Full SSE stream
    sse_full = client.get(f"/api/civitas/mission-control/{mid}/stream?since_seq=0")
    assert sse_full.status_code == 200
    assert "event: mission_event" in sse_full.text
    assert "event: stream_synced" in sse_full.text

    # Reconnect from last seq — should not duplicate earlier events
    last_seq = state["last_event_seq"]
    sse_tail = client.get(
        f"/api/civitas/mission-control/{mid}/stream",
        headers={"Last-Event-ID": str(last_seq)},
    )
    assert sse_tail.status_code == 200
    assert "event: mission_event" not in sse_tail.text
    assert "event: stream_synced" in sse_tail.text

    # Honest recorded replay label
    replay_res = client.get(f"/api/civitas/mission-control/{mid}/replay")
    assert replay_res.status_code == 200
    replay = replay_res.json()
    assert replay["source_mode"] == "recorded_replay"
    assert "Recorded Replay" in replay["source_mode_label"]
    assert all(e["source_mode"] == "recorded_replay" for e in replay["events"])


def test_operation_modes_interventions_and_stop_late_reply_guards(tmp_path):
    client = _make_client(tmp_path)
    created = _create_sample_mission(client, auto_launch=False)
    mid = created["mission"]["mission_id"]

    # Switch through all 4 operation modes
    for mode in ("manual", "autonomous", "isolated", "supervised"):
        r = client.post(
            f"/api/civitas/mission-control/{mid}/interventions",
            json={"intervention_type": "set_operation_mode", "operation_mode": mode},
        )
        assert r.status_code == 200
        assert r.json()["operation_mode"] == mode

    # Adjust budget
    r = client.post(
        f"/api/civitas/mission-control/{mid}/interventions",
        json={"intervention_type": "adjust_budget", "budget_limit": 55, "reason": "Allow extra verifier"},
    )
    assert r.status_code == 200
    assert r.json()["mission"]["constraints"]["budget_limit"] == 55

    # Pause then resume
    r = client.post(f"/api/civitas/mission-control/{mid}/interventions", json={"intervention_type": "pause"})
    assert r.status_code == 200
    assert r.json()["paused"] is True
    assert r.json()["mission"]["status"] == "paused"

    r = client.post(f"/api/civitas/mission-control/{mid}/interventions", json={"intervention_type": "resume"})
    assert r.status_code == 200
    assert r.json()["paused"] is False

    # Add evidence creates a new artifact version
    r = client.post(
        f"/api/civitas/mission-control/{mid}/interventions",
        json={
            "intervention_type": "add_evidence",
            "evidence_filename": "extra_notes.txt",
            "evidence_content": "Supplemental fictional memo confirming bus detour.",
        },
    )
    assert r.status_code == 200
    assert len(r.json()["artifacts"]) >= 2

    # Stop mission -> freezes reputation & credits
    r = client.post(f"/api/civitas/mission-control/{mid}/interventions", json={"intervention_type": "stop"})
    assert r.status_code == 200
    stopped = r.json()
    assert stopped["mission"]["status"] == "stopped"
    assert stopped["reputation_frozen"] is True
    assert stopped["credit_frozen"] is True
    budget_before_late = stopped["mission"]["budget_used"]

    # Attempting implicit resume must fail with 409
    r_resume = client.post(f"/api/civitas/mission-control/{mid}/interventions", json={"intervention_type": "resume"})
    assert r_resume.status_code == 409

    # Late reply arrives -> strictly blocked, zero credit, still stopped
    r_late = client.post(
        f"/api/civitas/mission-control/{mid}/late-reply",
        json={"payload_summary": "Late completion after stop", "claimed_credit": 10},
    )
    assert r_late.status_code == 200
    after_late = r_late.json()
    assert after_late["mission"]["status"] == "stopped"
    assert after_late["mission"]["budget_used"] == budget_before_late
    assert len(after_late["late_replies_blocked"]) == 1
    assert after_late["reputation_frozen"] is True
    assert after_late["credit_frozen"] is True

    # Follow-up on stopped mission must not restart
    r_fu = client.post(
        f"/api/civitas/mission-control/{mid}/follow-up",
        json={"message": "Continue running the stopped mission"},
    )
    assert r_fu.status_code == 200
    assert r_fu.json()["mission"]["status"] == "stopped"
    assert "cannot implicitly restart" in r_fu.json()["last_follow_up_explanation"].lower()


def test_follow_up_controls_and_restart_idempotency(tmp_path):
    client = _make_client(tmp_path)
    created = _create_sample_mission(client, auto_launch=True)
    mid = created["mission"]["mission_id"]

    # Add another independent verifier
    r_ver = client.post(
        f"/api/civitas/mission-control/{mid}/follow-up",
        json={"message": "Add another independent verifier"},
    )
    assert r_ver.status_code == 200
    ver_state = r_ver.json()
    assert len(ver_state["changed_task_keys"]) == 1
    assert len(ver_state["preserved_task_keys"]) >= 1
    assert any(k.startswith("independent_review_") for k in ver_state["changed_task_keys"])

    detail = client.get(f"/api/civitas/missions/{mid}").json()
    review = next(a for a in detail["assignments"] if a["task_key"] in ver_state["changed_task_keys"])
    assert review["status"] in {"reviewed", "blocked"}
    if review["status"] == "reviewed":
        assert review["submission_verified"]
        assert review["assigned_owner"] not in {a["assigned_owner"] for a in created["assignments"]}

    note = "Please retain this decision for audit."
    client.post(f"/api/civitas/mission-control/{mid}/follow-up", json={"message": note}).raise_for_status()
    messages = client.get(f"/api/civitas/missions/{mid}").json()["messages"]
    assert sum(m["content"] == note and m["role"] == "user" for m in messages) == 1

    # Stop chart generation
    r_chart = client.post(
        f"/api/civitas/mission-control/{mid}/follow-up",
        json={"message": "Stop chart generation"},
    )
    assert r_chart.status_code == 200
    assert r_chart.json()["chart_generation_stopped"] is True
    assert len(r_chart.json()["preserved_task_keys"]) >= 1

    # Why this agent?
    r_why = client.post(
        f"/api/civitas/mission-control/{mid}/follow-up",
        json={"message": "Why this agent?"},
    )
    assert r_why.status_code == 200
    assert r_why.json()["last_follow_up_explanation"]

    # Restart idempotency check
    r_restart = client.post(f"/api/civitas/mission-control/{mid}/restart-check")
    assert r_restart.status_code == 200
    report = r_restart.json()
    assert report["idempotent"] is True
    assert report["duplicate_message_seqs"] == 0
    assert report["implicit_restart_triggered"] is False


def test_artifact_versions_download_and_real_recompute(tmp_path):
    client = _make_client(tmp_path)
    created = _create_sample_mission(client, auto_launch=True)
    mid = created["mission"]["mission_id"]

    state = client.get(f"/api/civitas/mission-control/{mid}").json()
    art = state["artifacts"][0]
    aid = art["artifact_id"]

    assert len(art["authors"]) >= 1
    assert len(art["sources"]) >= 1
    assert len(art["calculation_refs"]) >= 1
    assert len(art["findings"]) >= 2

    # Downloads in markdown, json, csv
    for fmt, ctype in (("markdown", "text/markdown"), ("json", "application/json"), ("csv", "text/csv")):
        dl = client.get(f"/api/civitas/mission-control/{mid}/artifacts/{aid}/download?fmt={fmt}")
        assert dl.status_code == 200
        assert ctype in dl.headers["content-type"]
        assert len(dl.text) > 10

    # Real deterministic recompute on CSV row count finding
    row_finding = next(f for f in art["findings"] if f["recompute_spec"].get("type") == "csv_row_count")
    rec = client.post(
        f"/api/civitas/mission-control/{mid}/artifacts/{aid}/findings/{row_finding['finding_id']}/recompute"
    )
    assert rec.status_code == 200
    rec_data = rec.json()
    assert rec_data["status"] == "confirmed"
    assert rec_data["recomputed_value"] == 2

    # Snapshot preserves prior version
    snap = client.post(f"/api/civitas/mission-control/{mid}/artifacts/snapshot?title=Follow-up%20Snapshot")
    assert snap.status_code == 201
    arts = client.get(f"/api/civitas/mission-control/{mid}/artifacts").json()
    assert len(arts) >= 2
    assert arts[0]["parent_artifact_id"] == aid


def test_branching_a_mission_creates_an_isolated_fork(tmp_path):
    client = _make_client(tmp_path)
    source = _create_sample_mission(client, auto_launch=False)
    source_id = source["mission"]["mission_id"]
    source_before = client.get(f"/api/civitas/missions/{source_id}").json()
    available_agents = client.get(
        "/api/civitas/agents?workspace_id=ws_fictional_education"
    ).json()
    excluded_agent_ids = [agent["agent_id"] for agent in available_agents]
    workspace_before = client.get("/api/civitas/workspaces/ws_fictional_education").json()

    branch_res = client.post(
        f"/api/civitas/mission-control/{source_id}/branches",
        json={
            "name": "remove-current-specialist",
            "objective": "Compare recruitment after changing the participant network.",
            "excluded_agent_ids": excluded_agent_ids,
        },
    )
    assert branch_res.status_code == 201, branch_res.text
    branch = branch_res.json()
    branch_id = branch["mission"]["mission_id"]

    assert branch_id != source_id
    assert branch["mission"]["branch_of_mission_id"] == source_id
    assert branch["mission"]["objective"] == "Compare recruitment after changing the participant network."
    assert branch["mission"]["constraints"] == source_before["mission"]["constraints"]
    assert branch["mission"]["budget_used"] == 0
    assert [
        (item["filename"], item["content_type"], item["content"], item["sha256"])
        for item in branch["attachments"]
    ] == [
        (item["filename"], item["content_type"], item["content"], item["sha256"])
        for item in source_before["attachments"]
    ]
    assert branch["experiment"]["operation_mode"] == "isolated"
    assert branch["experiment"]["excluded_agent_ids"] == excluded_agent_ids
    branch_excluded_agent_ids = set(branch["experiment"]["excluded_branch_agent_ids"])
    assert branch_excluded_agent_ids == {
        branch["experiment"]["agent_id_map"][agent_id] for agent_id in excluded_agent_ids
    }
    branch_agents = client.get(
        f"/api/civitas/agents?workspace_id={branch['experiment']['workspace_id']}"
    ).json()
    assert len(branch_agents) == len(available_agents)
    assert all(agent["historical_performance"]["completed_tasks"] == 0 for agent in branch_agents)
    assert branch["experiment"]["source_checkpoint_seq"] == source_before["mission"]["last_checkpoint_seq"]
    assert {item["task_key"] for item in branch["assignments"]} == {
        item["task_key"] for item in source_before["assignments"]
    }

    launched = client.post(f"/api/civitas/missions/{branch_id}/launch")
    assert launched.status_code == 200, launched.text
    excluded_candidates = [
        candidate
        for assignment in launched.json()["assignments"]
        for candidate in assignment["candidate_evaluations"]
        if candidate["agent_id"] in branch_excluded_agent_ids
    ]
    assert excluded_candidates
    assert all(
        "excluded from this isolated experiment branch" in candidate["exclusion_reasons"]
        for candidate in excluded_candidates
    )

    proposal = next(
        item for item in launched.json()["proposals"] if item["status"] == "pending"
    )
    approved = client.post(
        f"/api/civitas/missions/{branch_id}/proposals/{proposal['proposal_id']}/decide",
        json={"decision": "approve", "note": "Approve the isolated replacement specialist."},
    )
    assert approved.status_code == 200, approved.text
    created_agent_id = next(
        item["created_agent_id"]
        for item in approved.json()["proposals"]
        if item["proposal_id"] == proposal["proposal_id"]
    )
    assert created_agent_id in {
        agent["agent_id"]
        for agent in client.get(
            f"/api/civitas/agents?workspace_id={branch['experiment']['workspace_id']}"
        ).json()
    }

    source_after = client.get(f"/api/civitas/missions/{source_id}").json()
    assert source_after == source_before
    assert client.get("/api/civitas/agents?workspace_id=ws_fictional_education").json() == available_agents
    assert client.get("/api/civitas/workspaces/ws_fictional_education").json() == workspace_before
