from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.cli import main as cli_main


def _make_client(db_path: Path) -> TestClient:
    app = create_app(db_path=str(db_path))
    return TestClient(app)


def test_t01_create_retry_launch_retry_followup_retry_reconnect_and_restart(tmp_path: Path) -> None:
    """T01: Create, retry, reconnect from last event, and reopen after restart with zero duplicates."""
    db_path = tmp_path / "civitas_t01.db"
    client = _make_client(db_path)

    # 1. Create mission with idempotency key and retry the exact same request
    create_payload = {
        "workspace_id": "ws_fictional_education",
        "objective": "Analyze September attendance and check the school bus route.",
        "auto_launch": False,
        "idempotency_key": "t01-create-key-1",
    }
    r1 = client.post("/api/civitas/missions", json=create_payload)
    assert r1.status_code == 201, r1.text
    d1 = r1.json()

    r2 = client.post("/api/civitas/missions", json=create_payload)
    assert r2.status_code == 201, r2.text
    d2 = r2.json()

    assert d1["mission"]["mission_id"] == d2["mission"]["mission_id"]
    assert len(d1["messages"]) == len(d2["messages"])
    assert len(d1["events"]) == len(d2["events"])
    mission_id = d1["mission"]["mission_id"]

    # Only 1 mission exists
    listed = client.get("/api/civitas/missions").json()
    assert len([m for m in listed if m["mission_id"] == mission_id]) == 1

    # 2. Launch and retry launch (both with idempotency_key and without)
    l1 = client.post(f"/api/civitas/missions/{mission_id}/launch?idempotency_key=t01-launch-1")
    assert l1.status_code == 200, l1.text
    ld1 = l1.json()
    assert ld1["mission"]["status"] == "completed"
    budget_after_first = ld1["mission"]["budget_used"]
    events_after_first = len(ld1["events"])
    msgs_after_first = len(ld1["messages"])
    assert budget_after_first >= 0

    l2 = client.post(f"/api/civitas/missions/{mission_id}/launch?idempotency_key=t01-launch-1")
    assert l2.status_code == 200
    ld2 = l2.json()
    assert ld2["mission"]["budget_used"] == budget_after_first
    assert len(ld2["events"]) == events_after_first
    assert len(ld2["messages"]) == msgs_after_first

    l3 = client.post(f"/api/civitas/missions/{mission_id}/launch")
    assert l3.status_code == 200
    ld3 = l3.json()
    assert ld3["mission"]["budget_used"] == budget_after_first
    assert len(ld3["events"]) == events_after_first

    # 3. Follow-up retry with idempotency_key
    fu_payload = {
        "message": "Why was each agent selected?",
        "idempotency_key": "t01-fu-1",
    }
    f1 = client.post(f"/api/civitas/missions/{mission_id}/follow-up", json=fu_payload)
    assert f1.status_code == 200
    fd1 = f1.json()
    f2 = client.post(f"/api/civitas/missions/{mission_id}/follow-up", json=fu_payload)
    assert f2.status_code == 200
    fd2 = f2.json()
    assert len(fd1["messages"]) == len(fd2["messages"])
    assert len(fd1["events"]) == len(fd2["events"])
    assert fd1["mission"]["budget_used"] == fd2["mission"]["budget_used"]

    # 4. Reconnect from last event via MissionDetail (?after_seq) and MissionControl (/replay & /stream)
    last_seq = fd1["last_event_seq"]
    assert last_seq == fd1["events"][-1]["seq"]
    seqs = [e["seq"] for e in fd1["events"]]
    assert seqs == sorted(seqs) and len(seqs) == len(set(seqs))

    mid_seq = seqs[len(seqs) // 2]
    inc = client.get(f"/api/civitas/missions/{mission_id}?after_seq={mid_seq}").json()
    assert all(e["seq"] > mid_seq for e in inc["events"])
    assert len(inc["events"]) == len([s for s in seqs if s > mid_seq])

    empty_inc = client.get(f"/api/civitas/missions/{mission_id}?after_seq={last_seq}").json()
    assert empty_inc["events"] == []

    # Mission Control state & SSE stream reconnect
    mc_state = client.get(f"/api/civitas/mission-control/{mission_id}").json()
    assert mc_state["mission"]["mission_id"] == mission_id
    mc_last = mc_state["last_event_seq"]
    sse = client.get(
        f"/api/civitas/mission-control/{mission_id}/stream",
        headers={"Last-Event-ID": str(mc_last)},
    )
    assert sse.status_code == 200
    assert "event: mission_event" not in sse.text

    # 5. Reopen after simulated restart (fresh FastAPI app + stores on same SQLite DB)
    restarted_client = _make_client(db_path)
    reopened = restarted_client.get(f"/api/civitas/missions/{mission_id}").json()
    assert reopened["mission"]["mission_id"] == mission_id
    assert reopened["mission"]["status"] == "completed"
    assert reopened["mission"]["budget_used"] == budget_after_first
    assert len(reopened["messages"]) == len(fd1["messages"])
    assert len(reopened["events"]) == len(fd1["events"])

    # Restart check report via Mission Control
    rc = restarted_client.post(f"/api/civitas/mission-control/{mission_id}/restart-check").json()
    assert rc["idempotent"] is True
    assert rc["duplicate_message_seqs"] == 0
    assert rc["implicit_restart_triggered"] is False


def test_mission_detail_exposes_plan_agents_handoffs_tools_reviews_and_outcomes(tmp_path: Path) -> None:
    """AC 3 & AC 5: Expose active plan, selected agents, handoffs, tool outcomes, reviews, and outcome_state."""
    db_path = tmp_path / "civitas_detail.db"
    client = _make_client(db_path)

    resp = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Analyze September attendance and check the school bus route.",
            "auto_launch": True,
        },
    )
    assert resp.status_code == 201, resp.text
    detail = resp.json()

    assert detail["active_plan"] is not None
    assert detail["active_plan"]["version"] == detail["mission"]["plan_version"]
    assert len(detail["selected_agents"]) >= 2
    assert len(detail["handoffs"]) >= 1
    assert len(detail["tool_outcomes"]) >= 1
    assert len(detail["review_decisions"]) >= 1
    assert detail["last_event_seq"] == detail["events"][-1]["seq"]

    # Verified work is distinguished as accepted
    outcomes = {a["task_key"]: a["outcome_state"] for a in detail["assignments"]}
    assert "accepted" in outcomes.values()

    # Stopped mission distinguishes stopped outcome and is idempotent
    draft = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Analyze September attendance and check the school bus route.",
            "auto_launch": False,
        },
    ).json()
    mid = draft["mission"]["mission_id"]
    stopped1 = client.post(f"/api/civitas/missions/{mid}/stop").json()
    assert stopped1["mission"]["status"] == "stopped"
    assert all(a["outcome_state"] == "stopped" for a in stopped1["assignments"])
    ev_count = len(stopped1["events"])

    stopped2 = client.post(f"/api/civitas/missions/{mid}/stop").json()
    assert len(stopped2["events"]) == ev_count


def test_cli_and_http_share_same_mission_identity_and_decisions(tmp_path: Path, capsys) -> None:
    """AC 2: Chat, live controls and CLI actions use the same mission decisions and persistence."""
    db_path = tmp_path / "civitas_cli.db"

    rc = cli_main([
        "mission",
        "create",
        "--objective",
        "Analyze September attendance and check the school bus route.",
        "--auto-launch",
        "--idempotency-key",
        "cli-key-1",
        "--db",
        str(db_path),
        "--json",
    ])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out)
    mission_id = cli_out["mission"]["mission_id"]
    assert cli_out["mission"]["status"] == "completed"

    # Retry via CLI with same idempotency key -> same mission_id
    rc2 = cli_main([
        "mission",
        "create",
        "--objective",
        "Analyze September attendance and check the school bus route.",
        "--auto-launch",
        "--idempotency-key",
        "cli-key-1",
        "--db",
        str(db_path),
        "--json",
    ])
    assert rc2 == 0
    cli_out2 = json.loads(capsys.readouterr().out)
    assert cli_out2["mission"]["mission_id"] == mission_id

    # Inspect the exact same mission through HTTP Mission API and Mission Control API
    client = _make_client(db_path)
    http_detail = client.get(f"/api/civitas/missions/{mission_id}").json()
    assert http_detail["mission"]["mission_id"] == mission_id
    assert http_detail["mission"]["status"] == "completed"
    assert http_detail["last_event_seq"] == cli_out["last_event_seq"]

    mc_state = client.get(f"/api/civitas/mission-control/{mission_id}").json()
    assert mc_state["mission"]["mission_id"] == mission_id
    assert mc_state["mission"]["status"] == "completed"


def test_optional_exercise_failure_does_not_block_mission_start(tmp_path: Path, monkeypatch) -> None:
    """AC 2: A failed optional exercise cannot prevent a mission from starting."""
    db_path = tmp_path / "civitas_isolation.db"
    app = create_app(db_path=str(db_path))
    client = TestClient(app)

    # Simulate an optional exercise (Attack Lab) failing
    from backend.domain import attacks as attacks_mod

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated optional exercise failure")

    monkeypatch.setattr(attacks_mod.AttackLabEngine, "run_case", _boom)

    # Mission creation and launch still succeed cleanly
    resp = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Analyze September attendance and check the school bus route.",
            "auto_launch": True,
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["mission"]["status"] == "completed"
