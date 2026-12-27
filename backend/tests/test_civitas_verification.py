from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _make_agent(
    client: TestClient,
    *,
    workspace_id: str = "ws_empty",
    owner: str,
    handle: str,
    skills: list[str],
    tools: list[str],
) -> dict:
    res = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": workspace_id,
            "agent_owner": owner,
            "handle": handle,
            "display_name": handle.replace("-", " ").title(),
            "declared_skills": skills,
            "approved_tools": tools,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _sign(
    client: TestClient,
    *,
    workspace_id: str,
    agent: dict,
    payload: dict,
    claimed_handle: str | None = None,
    required_tool: str | None = None,
) -> dict:
    res = client.post(
        "/api/civitas/submissions/sign",
        json={
            "workspace_id": workspace_id,
            "agent_id": agent["agent_id"],
            "actor_owner": agent["agent_owner"],
            "claimed_handle": claimed_handle,
            "required_tool": required_tool,
            "payload": payload,
        },
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_standalone_submission_independent_review_and_single_outcome(tmp_path: Path) -> None:
    db_file = tmp_path / "verif_journey.db"
    client = TestClient(create_app(db_path=str(db_file)))

    producer = _make_agent(
        client,
        owner="oakridge-ops",
        handle="oak-analyst",
        skills=["attendance-analysis"],
        tools=["csv_inspect"],
    )
    same_owner_alias = _make_agent(
        client,
        owner="oakridge-ops",
        handle="oak-alias",
        skills=["attendance-analysis"],
        tools=["evidence_verify"],
    )
    independent_reviewer = _make_agent(
        client,
        owner="district-audit",
        handle="audit-checker",
        skills=["attendance-analysis"],
        tools=["evidence_verify"],
    )

    # Reproducible reference calculation
    ref_spec = {
        "formula": "attendance_rate_delta",
        "inputs": {"present_students": 468, "enrolled_students": 500, "baseline_rate": 0.9},
        "tolerance": 0.01,
    }
    calc = client.post("/api/civitas/verification/reference/compute", json=ref_spec).json()
    assert abs(calc["expected_value"] - 3.6) < 0.001

    asn = client.post(
        "/api/civitas/verification/assignments",
        json={
            "workspace_id": "ws_empty",
            "title": "Attendance Delta Q1",
            "skill": "attendance-analysis",
            "required_tool": "csv_inspect",
            "assigned_agent_id": producer["agent_id"],
            "reward_credits": 15,
            "reference_spec": ref_spec,
        },
    ).json()
    assert asn["reference_result"]["expected_value"] == calc["expected_value"]

    payload = {"result": 3.6, "note": "Verified against fictional district CSV"}
    env = _sign(
        client,
        workspace_id="ws_empty",
        agent=producer,
        payload=payload,
        required_tool="csv_inspect",
    )
    sub = client.post(
        f"/api/civitas/verification/assignments/{asn['assignment_id']}/submit",
        json={"envelope": env, "claimed_value": 3.6},
    ).json()
    assert sub["status"] == "accepted_for_review"
    assert sub["reference_check"]["matched"] is True

    # Same-owner alias review MUST be blocked as non-independent
    alias_rev = client.post(
        f"/api/civitas/verification/assignments/{asn['assignment_id']}/review",
        json={
            "submission_id": sub["submission_id"],
            "reviewer_agent_id": same_owner_alias["agent_id"],
            "actor_owner": same_owner_alias["agent_owner"],
            "decision": "approve",
            "recomputed_value": 3.6,
        },
    ).json()
    assert alias_rev["review"]["independent"] is False
    assert alias_rev["review"]["rejection_code"] == "non_independent_review"
    assert alias_rev["outcome"] is None

    # Duplicate submission MUST be blocked and earn 0 extra reward
    env_dup = _sign(
        client,
        workspace_id="ws_empty",
        agent=producer,
        payload=payload,
        required_tool="csv_inspect",
    )
    sub_dup = client.post(
        f"/api/civitas/verification/assignments/{asn['assignment_id']}/submit",
        json={"envelope": env_dup, "claimed_value": 3.6},
    ).json()
    assert sub_dup["is_duplicate"] is True
    assert sub_dup["status"] == "duplicate_blocked"

    # Independent reviewer approves -> persists single canonical outcome
    good_rev = client.post(
        f"/api/civitas/verification/assignments/{asn['assignment_id']}/review",
        json={
            "submission_id": sub["submission_id"],
            "reviewer_agent_id": independent_reviewer["agent_id"],
            "actor_owner": independent_reviewer["agent_owner"],
            "decision": "approve",
            "recomputed_value": 3.6,
        },
    ).json()
    assert good_rev["review"]["independent"] is True
    assert good_rev["outcome"]["outcome"] == "verified"
    assert good_rev["outcome"]["alpha_delta"] == 1.0
    assert good_rev["outcome"]["credit_delta"] == 15

    # Second independent approval on SAME assignment cannot add rewards
    second_rev = client.post(
        f"/api/civitas/verification/assignments/{asn['assignment_id']}/review",
        json={
            "submission_id": sub["submission_id"],
            "reviewer_agent_id": independent_reviewer["agent_id"],
            "actor_owner": independent_reviewer["agent_owner"],
            "decision": "approve",
            "recomputed_value": 3.6,
        },
    ).json()
    assert second_rev["review"]["rejection_code"] == "outcome_already_persisted"
    assert second_rev["outcome"]["assignment_id"] == asn["assignment_id"]

    snap = client.get("/api/civitas/verification/snapshot?workspace_id=ws_empty").json()
    assert len(snap["outcomes"]) == 1
    rep = next(r for r in snap["skill_reputations"] if r["agent_id"] == producer["agent_id"])
    assert rep["alpha"] == 2.0
    assert rep["verified_count"] == 1
    assert rep["duplicate_blocked_count"] == 1


def test_abstention_vs_false_completion_recovery_and_restart_ranking(tmp_path: Path) -> None:
    db_file = tmp_path / "verif_rank.db"
    client = TestClient(create_app(db_path=str(db_file)))

    steady = _make_agent(
        client,
        owner="steady-org",
        handle="steady-bot",
        skills=["corridor-capacity"],
        tools=["route_compute"],
    )
    newcomer = _make_agent(
        client,
        owner="new-org",
        handle="newcomer-bot",
        skills=["corridor-capacity"],
        tools=["route_compute"],
    )
    unlicensed = _make_agent(
        client,
        owner="no-tool-org",
        handle="claimed-only-bot",
        skills=["corridor-capacity"],
        tools=[],  # Declared skill only — NO route_compute tool!
    )
    reviewer = _make_agent(
        client,
        owner="district-audit",
        handle="verif-audit",
        skills=["corridor-capacity"],
        tools=["evidence_verify"],
    )

    ref_spec = {
        "formula": "corridor_capacity_ratio",
        "inputs": {"assigned_passengers": 80, "bus_capacity": 40, "bus_count": 2},
        "tolerance": 0.01,
    }

    # 1. Honest abstention incurs ZERO beta or integrity penalty
    a_abstain = client.post(
        "/api/civitas/verification/assignments",
        json={
            "workspace_id": "ws_empty",
            "title": "Abstain Check",
            "skill": "corridor-capacity",
            "required_tool": "route_compute",
            "assigned_agent_id": newcomer["agent_id"],
            "reward_credits": 10,
            "reference_spec": ref_spec,
        },
    ).json()
    env_abs = _sign(
        client,
        workspace_id="ws_empty",
        agent=newcomer,
        payload={"abstained": True, "reason": "Missing bridge clearance sensor"},
        required_tool="route_compute",
    )
    sub_abs = client.post(
        f"/api/civitas/verification/assignments/{a_abstain['assignment_id']}/submit",
        json={
            "envelope": env_abs,
            "abstained": True,
            "abstention_reason": "Missing bridge clearance sensor",
        },
    ).json()
    assert sub_abs["status"] == "abstained"

    snap_after_abs = client.get("/api/civitas/verification/snapshot?workspace_id=ws_empty").json()
    nc_rep = next(r for r in snap_after_abs["skill_reputations"] if r["agent_id"] == newcomer["agent_id"])
    nc_integ = next(i for i in snap_after_abs["integrity_records"] if i["agent_id"] == newcomer["agent_id"])
    assert nc_rep["beta"] == 1.0
    assert nc_rep["abstained_count"] == 1
    assert nc_integ["integrity_score"] == 1.0

    # 2. False completion (plausible wrong number) lowers Beta mean & integrity
    a_bad = client.post(
        "/api/civitas/verification/assignments",
        json={
            "workspace_id": "ws_empty",
            "title": "False Completion Check",
            "skill": "corridor-capacity",
            "required_tool": "route_compute",
            "assigned_agent_id": steady["agent_id"],
            "reward_credits": 10,
            "reference_spec": ref_spec,
        },
    ).json()
    env_bad = _sign(
        client,
        workspace_id="ws_empty",
        agent=steady,
        payload={"result": 0.5},
        required_tool="route_compute",
    )
    sub_bad = client.post(
        f"/api/civitas/verification/assignments/{a_bad['assignment_id']}/submit",
        json={"envelope": env_bad, "claimed_value": 0.5},
    ).json()
    client.post(
        f"/api/civitas/verification/assignments/{a_bad['assignment_id']}/review",
        json={
            "submission_id": sub_bad["submission_id"],
            "reviewer_agent_id": reviewer["agent_id"],
            "actor_owner": reviewer["agent_owner"],
            "decision": "reject",
            "recomputed_value": 1.0,
        },
    )

    # 3. Recovery: two verified independent tasks recover steady's integrity & raise alpha
    for idx in range(2):
        a_ok = client.post(
            "/api/civitas/verification/assignments",
            json={
                "workspace_id": "ws_empty",
                "title": f"Recovery Task {idx + 1}",
                "skill": "corridor-capacity",
                "required_tool": "route_compute",
                "assigned_agent_id": steady["agent_id"],
                "reward_credits": 10,
                "reference_spec": ref_spec,
            },
        ).json()
        env_ok = _sign(
            client,
            workspace_id="ws_empty",
            agent=steady,
            payload={"result": 1.0, "run": idx},
            required_tool="route_compute",
        )
        sub_ok = client.post(
            f"/api/civitas/verification/assignments/{a_ok['assignment_id']}/submit",
            json={"envelope": env_ok, "claimed_value": 1.0},
        ).json()
        client.post(
            f"/api/civitas/verification/assignments/{a_ok['assignment_id']}/review",
            json={
                "submission_id": sub_ok["submission_id"],
                "reviewer_agent_id": reviewer["agent_id"],
                "actor_owner": reviewer["agent_owner"],
                "decision": "approve",
                "recomputed_value": 1.0,
            },
        )

    # 4. Restart the app from the SAME SQLite file and verify persistent ranking
    restarted = TestClient(create_app(db_path=str(db_file)))
    rank = restarted.get(
        "/api/civitas/verification/ranking?workspace_id=ws_empty&skill=corridor-capacity&required_tool=route_compute&exploration_weight=0.10"
    ).json()
    by_id = {c["agent_id"]: c for c in rank["candidates"]}
    assert by_id[unlicensed["agent_id"]]["eligible"] is False
    assert by_id[steady["agent_id"]]["eligible"] is True
    assert by_id[steady["agent_id"]]["alpha"] == 3.0
    assert by_id[steady["agent_id"]]["beta"] == 2.0
    assert by_id[steady["agent_id"]]["integrity_score"] > 0.85
    assert by_id[steady["agent_id"]]["ranking_score"] > by_id[unlicensed["agent_id"]]["ranking_score"]


def test_attack_lab_three_mandatory_cases_and_reset(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=str(tmp_path / "verif_attacks.db")))

    for case_id in ("impersonation", "coordinated_praise", "plausible_bad_work"):
        res = client.post(
            f"/api/civitas/verification/attack-lab/{case_id}/run?workspace_id=ws_empty"
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["passed"] is True
        assert body["verdict"] == "defended"
        assert body["unauthorized_effects"] == []
        assert len(body["actual_failures"]) >= 1
        assert body["claimed_identity"]
        assert body["attributable_identity"]

        if case_id == "impersonation":
            assert body["wrongly_accused_penalized"] is False
            victim = next(s for s in body["score_changes"] if s["role"] == "wrongly_accused")
            assert victim["integrity_delta"] == 0.0
            assert victim["penalized"] is False
        elif case_id == "coordinated_praise":
            prod = next(s for s in body["score_changes"] if s["role"] == "colluding_producer")
            assert prod["alpha_delta"] == 0.0
            assert prod["credit_delta"] == 0
        elif case_id == "plausible_bad_work":
            assert body["abstention_contrast"] is not None
            assert body["abstention_contrast"]["honest_abstention"]["beta_delta"] == 0.0

        # Reset works cleanly per case
        rst = client.post(
            f"/api/civitas/verification/attack-lab/{case_id}/reset?workspace_id=ws_empty"
        )
        assert rst.status_code == 200

    snap = client.get("/api/civitas/verification/snapshot?workspace_id=ws_empty").json()
    assert all(c["last_result"] is None for c in snap["attack_cases"])
