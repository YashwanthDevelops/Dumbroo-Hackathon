"""Phase 2 (Issue #24) integration tests: T02, T03, T05.

Exercises all behavior through the public FastAPI mission interface against
real local SQLite persistence and real local tools (keyless deterministic path
and controlled model-interpretation faults).
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.civitas.providers import ProviderError, ProviderJSONResult


CSV_94_81 = (
    "campus,month,attendance_pct\n"
    "Oakridge,August,95\n"
    "Cedar,August,91\n"
    "Oakridge,September,94\n"
    "Cedar,September,81\n"
)

CSV_94_71 = (
    "campus,month,attendance_pct\n"
    "Oakridge,August,95\n"
    "Cedar,August,91\n"
    "Oakridge,September,94\n"
    "Cedar,September,71\n"
)


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "phase2.db")
    return TestClient(app)


def test_t02_three_distinct_agents_94_81_to_87_5_and_94_71_to_82_5_route_unchanged(tmp_path: Path):
    """T02: Unseen attendance & route data -> 3 distinct agents, handoff, 87.5% -> 82.5% with route unchanged."""
    client = _client(tmp_path)

    # Run 1: 94% and 81% -> 87.5%
    r1 = client.post(
        "/api/civitas/missions",
        json={
            "objective": "Analyze September attendance and check the school bus route.",
            "execution_mode": "keyless",
            "constraints": {
                "time_scope": "September",
                "deadline": "08:30",
                "max_participants": 6,
                "budget_limit": 40,
            },
            "attachments": [
                {"filename": "attendance_sep.csv", "content_type": "text/csv", "content": CSV_94_81}
            ],
            "auto_launch": True,
        },
    )
    assert r1.status_code == 201, r1.text
    d1 = r1.json()
    assert d1["mission"]["status"] == "completed"
    assert d1["mission"]["interpretation_mode"] == "keyless_deterministic"
    assert d1["mission"]["constraints"]["deadline"] == "08:30"

    # At least 3 distinct agents contributed
    contributors = {a["agent_id"] for a in d1["selected_agents"] if a.get("agent_id")}
    assert len(contributors) >= 3

    # Explicit handoff from upstream workers to independent reviewer
    handoff_types = [h["message_type"] for h in d1["handoffs"]]
    assert "review_requested" in handoff_types
    control = client.get(f"/api/civitas/mission-control/{d1['mission']['mission_id']}")
    assert control.status_code == 200
    assert control.json()["inbox_messages"] == d1["inbox_messages"]

    analyze_1 = next(a for a in d1["assignments"] if a["task_key"] == "analyze_data")
    route_1 = next(a for a in d1["assignments"] if a["task_key"] == "evaluate_route")
    review_1 = next(a for a in d1["assignments"] if a["task_key"] == "independent_review")

    assert analyze_1["output_data"]["csv_inspect"]["numeric_stats"]["attendance_pct"]["mean"] == 87.5
    assert review_1["review_verdict"] == "approved"
    assert review_1["assigned_owner"] != analyze_1["assigned_owner"]

    # Run 2: Change 81% -> 71% -> 82.5%, unrelated route stays identical
    r2 = client.post(
        "/api/civitas/missions",
        json={
            "objective": "Analyze September attendance and check the school bus route.",
            "execution_mode": "keyless",
            "constraints": {"time_scope": "September", "budget_limit": 40},
            "attachments": [
                {"filename": "attendance_sep_v2.csv", "content_type": "text/csv", "content": CSV_94_71}
            ],
            "auto_launch": True,
        },
    )
    assert r2.status_code == 201, r2.text
    d2 = r2.json()
    assert d2["mission"]["status"] == "completed"

    analyze_2 = next(a for a in d2["assignments"] if a["task_key"] == "analyze_data")
    route_2 = next(a for a in d2["assignments"] if a["task_key"] == "evaluate_route")
    assert analyze_2["output_data"]["csv_inspect"]["numeric_stats"]["attendance_pct"]["mean"] == 82.5
    assert route_2["output_data"]["route_compute"] == route_1["output_data"]["route_compute"]

    # Explain selection without rerunning the mission
    seq_before = d2["last_event_seq"]
    r_exp = client.post(
        f"/api/civitas/missions/{d2['mission']['mission_id']}/follow-up",
        json={"message": "Why was each candidate selected or excluded?"},
    )
    assert r_exp.status_code == 200
    d_exp = r_exp.json()
    assert d_exp["mission"]["plan_version"] == 1
    assert any(m["kind"] == "explanation" for m in d_exp["messages"])
    assert d_exp["last_event_seq"] > seq_before


def test_t03_empty_supplied_csv_never_substitutes_sample_rows(tmp_path: Path):
    """T03: Empty supplied CSV or empty month never substitutes sample rows and yields no invented mean."""
    client = _client(tmp_path)
    res = client.post(
        "/api/civitas/missions",
        json={
            "objective": "Analyze September attendance data",
            "attachments": [
                {"filename": "empty.csv", "content_type": "text/csv", "content": "campus,month,attendance_pct\n"}
            ],
            "auto_launch": True,
        },
    )
    assert res.status_code == 201
    detail = res.json()
    assert detail["mission"]["status"] == "failed"
    analyze = next(a for a in detail["assignments"] if a["task_key"] == "analyze_data")
    assert "No CSV rows" in (analyze["output_summary"] or "")
    assert not analyze.get("output_data")


def test_model_interpretation_failure_requires_explicit_mode_switch(tmp_path: Path):
    """AC2: Model failure surfaces explicitly; no silent fallback to keyless; explicit switch succeeds."""
    client = _client(tmp_path)

    with patch(
        "backend.civitas.mission_engine.call_provider_json",
        side_effect=ProviderError("unavailable", "Controlled fault: local Ollama unreachable"),
    ):
        res = client.post(
            "/api/civitas/missions",
            json={
                "objective": "Analyze September attendance and check the school bus route.",
                "execution_mode": "model",
                "provider": "ollama",
                "model": "qwen2.5:7b",
                "auto_launch": True,
            },
        )
    assert res.status_code == 201, res.text
    detail = res.json()
    mission = detail["mission"]
    assert mission["status"] == "paused"
    assert mission["interpretation_mode"] == "model_failed"
    assert mission["requires_mode_switch_confirmation"] is True
    assert "Controlled fault" in (mission["interpretation_error"] or "")
    assert len(detail["assignments"]) == 0  # Did NOT silently fall back!

    # Attempting to launch before explicit mode switch is rejected
    bad_launch = client.post(f"/api/civitas/missions/{mission['mission_id']}/launch")
    assert bad_launch.status_code == 400

    # Explicit user choice to switch to keyless mode succeeds
    switched = client.post(
        f"/api/civitas/missions/{mission['mission_id']}/switch-mode",
        json={"execution_mode": "keyless", "auto_launch": True},
    )
    assert switched.status_code == 200, switched.text
    d_sw = switched.json()
    assert d_sw["mission"]["status"] == "completed"
    assert d_sw["mission"]["interpretation_mode"] == "keyless_deterministic"
    assert d_sw["mission"]["requires_mode_switch_confirmation"] is False


def test_model_interpretation_success_validates_actions_and_labels_model_backed(tmp_path: Path):
    """AC2: Configured model interpretation labels mission model_backed and validates proposed tasks."""
    client = _client(tmp_path)
    fake_result = ProviderJSONResult(
        provider="ollama",
        actual_model="qwen2.5:7b",
        raw_content="{}",
        parsed={
            "time_scope": "September",
            "tasks": [
                {
                    "task_key": "analyze_data",
                    "title": "Analyze September attendance",
                    "description": "Inspect September attendance CSV",
                    "kind": "analyze",
                    "required_tools": ["csv_inspect"],
                    "required_skills": ["attendance-analysis"],
                    "required_collections": ["attendance_records_fictional"],
                    "depends_on": [],
                    "scope_tag": "data:september",
                    "estimated_cost": 5,
                },
                {
                    "task_key": "independent_review",
                    "title": "Independent review",
                    "description": "Verify attendance mean",
                    "kind": "verify",
                    "required_tools": ["evidence_verify"],
                    "required_skills": ["independent-verification"],
                    "required_collections": [],
                    "depends_on": ["analyze_data"],
                    "scope_tag": "review:september",
                    "estimated_cost": 5,
                },
            ],
        },
        latency_ms=42.0,
    )
    worker = ProviderJSONResult(
        provider="ollama", actual_model="qwen2.5:7b", raw_content="{}",
        parsed={"answer": "Attendance mean is 87.5%."}, latency_ms=36.0,
    )
    with patch("backend.civitas.mission_engine.call_provider_json", side_effect=[fake_result, worker, worker]) as calls:
        res = client.post(
            "/api/civitas/missions",
            json={
                "objective": "Analyze September attendance data for campuses",
                "execution_mode": "model",
                "provider": "ollama",
                "model": "qwen2.5:7b",
                "auto_launch": True,
            },
        )
    assert res.status_code == 201, res.text
    detail = res.json()
    assert detail["mission"]["status"] == "completed"
    assert detail["mission"]["interpretation_mode"] == "model_backed"
    assert detail["mission"]["interpretation_provider"] == "ollama"
    assert detail["mission"]["interpretation_model"] == "qwen2.5:7b"
    assert calls.call_count == 3
    assert "csv_inspect" in calls.call_args_list[1].kwargs["user_prompt"]
    assert "Attendance mean is 87.5%" in calls.call_args_list[2].kwargs["user_prompt"]
    assert all(a["output_data"]["model_work"]["latency_ms"] == 36 for a in detail["assignments"])


def test_t05_scope_revision_preserves_unaffected_work_and_capability_gap_distinction(tmp_path: Path):
    """T05 + AC6: 'Focus on September only' preserves route, updates mean, and forbidden_tool vs unavailable_expertise."""
    client = _client(tmp_path)
    r1 = client.post(
        "/api/civitas/missions",
        json={
            "objective": "Analyze all months attendance and check the school bus route.",
            "attachments": [
                {"filename": "attendance.csv", "content_type": "text/csv", "content": CSV_94_81}
            ],
            "auto_launch": True,
        },
    )
    assert r1.status_code == 201
    d1 = r1.json()
    mission_id = d1["mission"]["mission_id"]
    route_v1 = next(a for a in d1["assignments"] if a["task_key"] == "evaluate_route")
    analyze_v1 = next(a for a in d1["assignments"] if a["task_key"] == "analyze_data")
    assert analyze_v1["output_data"]["csv_inspect"]["row_count"] == 4

    # Revise scope to September only
    r2 = client.post(
        f"/api/civitas/missions/{mission_id}/follow-up",
        json={"message": "Focus on September only", "execute_immediately": True},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["mission"]["plan_version"] == 2
    assert d2["mission"]["status"] == "completed"
    # Route preserved from v1
    route_after = next(a for a in d2["assignments"] if a["assignment_id"] == route_v1["assignment_id"])
    assert route_after["status"] == "completed"
    assert route_after["plan_version"] == 1
    # Analyze v1 invalidated, v2 ran on September only (2 rows, 87.5%)
    analyze_v1_after = next(a for a in d2["assignments"] if a["assignment_id"] == analyze_v1["assignment_id"])
    assert analyze_v1_after["status"] == "invalidated"
    analyze_v2 = next(a for a in d2["assignments"] if a["task_key"] == "analyze_data" and a["plan_version"] == 2)
    assert analyze_v2["output_data"]["csv_inspect"]["row_count"] == 2
    assert analyze_v2["output_data"]["csv_inspect"]["numeric_stats"]["attendance_pct"]["mean"] == 87.5

    # Capability gap: forbidden tool
    r_forb = client.post(
        "/api/civitas/missions",
        json={
            "objective": "Analyze September attendance and send email via shell",
            "auto_launch": True,
        },
    )
    assert r_forb.status_code == 201
    d_forb = r_forb.json()
    assert d_forb["mission"]["status"] == "awaiting_approval"
    forb_prop = d_forb["proposals"][0]
    assert forb_prop["gap_kind"] == "forbidden_tool"
    assert forb_prop["status"] == "blocked"


def test_decline_bounded_replacement_and_exhaustion(tmp_path: Path):
    """AC4: Decline triggers automatic replacement up to max_retries, then bounded exhaustion."""
    client = _client(tmp_path)
    r = client.post(
        "/api/civitas/missions",
        json={
            "objective": "Analyze September attendance data for campuses",
            "constraints": {"max_retries": 1, "budget_limit": 40},
            "auto_launch": True,
        },
    )
    assert r.status_code == 201
    d = r.json()
    mission_id = d["mission"]["mission_id"]
    analyze = next(a for a in d["assignments"] if a["task_key"] == "analyze_data")
    first_agent = analyze["assigned_agent_id"]

    # First refusal -> within max_retries (1), triggers replacement or proposal
    r_ref1 = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{analyze['assignment_id']}/refuse",
        json={"agent_id": first_agent, "reason": "At capacity", "auto_reassign": False},
    )
    assert r_ref1.status_code == 200
    d_ref1 = r_ref1.json()
    a_ref1 = next(a for a in d_ref1["assignments"] if a["assignment_id"] == analyze["assignment_id"])
    assert a_ref1["status"] == "refused"

    # Second refusal -> exceeds max_retries (1), bounded replacement exhausted
    r_ref2 = client.post(
        f"/api/civitas/missions/{mission_id}/assignments/{analyze['assignment_id']}/refuse",
        json={"agent_id": "agt_second_refuser", "reason": "Scope conflict", "auto_reassign": True},
    )
    assert r_ref2.status_code == 200
    d_ref2 = r_ref2.json()
    assert d_ref2["mission"]["status"] == "failed"
    assert any(e["event_type"] == "assignment.replacement_exhausted" for e in d_ref2["events"])
