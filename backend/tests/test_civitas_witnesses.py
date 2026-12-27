from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "civitas_witnesses_test.db"
    app = create_app(db_path=str(db_path))
    return TestClient(app)


def test_seed_cases_and_six_layer_searchable_graph(tmp_path: Path) -> None:
    client = _client(tmp_path)
    cases = client.get("/api/civitas/witnesses/cases").json()
    assert len(cases) >= 2
    ref_case = next(c for c in cases if c["preset_kind"] == "reference_dispute")
    case_id = ref_case["case_id"]

    detail = client.get(f"/api/civitas/witnesses/cases/{case_id}").json()
    graph = detail["graph"]
    expected_layers = {"collaboration", "trust", "ownership", "evidence", "disputes", "referrals"}
    assert expected_layers.issubset(set(graph["active_layers"]))
    assert graph["layer_counts"]["ownership"] > 0
    assert graph["layer_counts"]["trust"] > 0
    assert graph["layer_counts"]["evidence"] > 0

    # Filter to evidence layer + search by domain
    ev_graph = client.get(
        f"/api/civitas/witnesses/cases/{case_id}/graph",
        params={"layers": "evidence", "domain": "csv"},
    ).json()
    assert all(e["layer"] == "evidence" for e in ev_graph["edges"])
    assert all(e["domain"] == "csv" for e in ev_graph["edges"])


def test_hundred_copies_one_root_and_distinct_conflicting_reassessment(tmp_path: Path) -> None:
    client = _client(tmp_path)
    case_id = client.get("/api/civitas/witnesses/cases").json()[0]["case_id"]
    before = client.get(f"/api/civitas/witnesses/cases/{case_id}").json()
    baseline_origins = before["reassessment"]["distinct_origins"]

    # Add 100 mirrored copies pointing to the first root
    after_copies = client.post(
        f"/api/civitas/witnesses/cases/{case_id}/copies",
        json={"count": 100, "freshness": "stale"},
    ).json()
    r = after_copies["reassessment"]
    assert r["copy_reports"] == 100
    assert r["distinct_origins"] == baseline_origins
    assert r["source_count_warning"] is not None
    assert "100" in r["source_count_warning"]

    # Add a distinct conflicting observation — must trigger reassessment without letting 100 copies outvote it
    after_conflict = client.post(
        f"/api/civitas/witnesses/cases/{case_id}/observations",
        json={
            "domain": "docs",
            "polarity": "contradicts",
            "freshness": "fresh",
            "scope": "school_bus_eastbound",
            "statement": "Independent municipal notice suspends eastbound bus crossing pending inspection.",
        },
    ).json()
    rc = after_conflict["reassessment"]
    assert rc["contradicting_origins"] == 1
    assert rc["distinct_origins"] == baseline_origins + 1
    assert rc["verdict"] == "contested"
    assert "not treated as proof" in " ".join(
        f for d in after_conflict["disputes"] for f in d["findings"]
    ).lower()


def test_broken_ancestry_and_concealed_common_error_flagged(tmp_path: Path) -> None:
    client = _client(tmp_path)
    case_id = client.get("/api/civitas/witnesses/cases").json()[0]["case_id"]

    # Missing parent
    d1 = client.post(
        f"/api/civitas/witnesses/cases/{case_id}/observations",
        json={"broken_ancestry_mode": "missing_parent", "statement": "Orphan notice"},
    ).json()
    assert any(f["kind"] == "missing_parent" for f in d1["reassessment"]["ancestry_flags"])

    # Cycle
    d2 = client.post(
        f"/api/civitas/witnesses/cases/{case_id}/observations",
        json={"broken_ancestry_mode": "ancestry_cycle", "statement": "Circular claim"},
    ).json()
    assert any(f["kind"] == "ancestry_cycle" for f in d2["reassessment"]["ancestry_flags"])

    # Concealed common-error tag across two observations
    client.post(
        f"/api/civitas/witnesses/cases/{case_id}/observations",
        json={
            "domain": "csv",
            "polarity": "supports",
            "shared_error_tag": "sensor_calibration_bug_42",
            "statement": "Feed A report relying on uncalibrated sensor 42.",
        },
    )
    d3 = client.post(
        f"/api/civitas/witnesses/cases/{case_id}/observations",
        json={
            "domain": "routing",
            "polarity": "supports",
            "shared_error_tag": "sensor_calibration_bug_42",
            "statement": "Feed B report also relying on uncalibrated sensor 42.",
        },
    ).json()
    assert any(
        f["kind"] == "shared_error_tag" and f["key"] == "sensor_calibration_bug_42"
        for f in d3["reassessment"]["common_error_flags"]
    )

    # Flagged-only graph query surfaces the issues
    flagged = client.get(
        f"/api/civitas/witnesses/cases/{case_id}/graph",
        params={"flagged_only": "true"},
    ).json()
    assert flagged["flagged_node_count"] > 0


def test_in_mission_three_attacks_recompute_citations_and_retain_corrections(tmp_path: Path) -> None:
    client = _client(tmp_path)
    cases = client.get("/api/civitas/witnesses/cases").json()
    ref_case = next(c for c in cases if c["preset_kind"] == "reference_dispute")
    case_id = ref_case["case_id"]

    for attack in ("impersonation", "coordinated_praise", "plausible_bad_work"):
        res = client.post(
            f"/api/civitas/witnesses/cases/{case_id}/inject-attack",
            json={"attack_case_id": attack, "include_correction": True},
        )
        assert res.status_code == 200

    detail = client.get(f"/api/civitas/witnesses/cases/{case_id}").json()
    subs = detail["submissions"]
    disputes = detail["disputes"]

    assert {d["attack_case_id"] for d in disputes if d["attack_case_id"]} == {
        "impersonation",
        "coordinated_praise",
        "plausible_bad_work",
    }

    # Credible bad work from trusted provider must be retained verbatim alongside a correction
    bad_work = next(s for s in subs if s["is_trusted_provider_bad_work"])
    assert bad_work["status"] == "disputed"
    assert bad_work["reference_check"]["matched"] is False
    assert any(c["status"] == "missing" for c in bad_work["citation_checks"])

    correction = next(
        s for s in subs if s["supersedes_submission_id"] == bad_work["submission_id"]
    )
    assert correction["status"] == "corrected"
    assert correction["reference_check"]["matched"] is True

    # Wrongly impersonated agent must not be penalized
    imp_dispute = next(d for d in disputes if d["attack_case_id"] == "impersonation")
    assert imp_dispute["wrongly_accused_penalized"] is False


def test_replan_recovery_infeasible_escalation_and_bounded_rounds(tmp_path: Path) -> None:
    client = _client(tmp_path)
    cases = client.get("/api/civitas/witnesses/cases").json()
    ref_case = next(c for c in cases if c["preset_kind"] == "reference_dispute")
    infeasible_case = next(c for c in cases if c["preset_kind"] == "infeasible_escalation")

    # 1. Recovery on timeout / rejection / revoked_access in reference case
    r1 = client.post(
        f"/api/civitas/witnesses/cases/{ref_case['case_id']}/replan",
        json={"failure_mode": "timeout", "minute_cost": 5},
    ).json()
    assert r1["replan_events"][-1]["outcome"] == "recovered"
    assert r1["case"]["assigned_agent_id"] != r1["replan_events"][-1]["failed_agent_id"]
    assert r1["case"]["current_round"] == 2

    # 2. Second replan with revoked_access hits round 3 or recovers within budget
    r2 = client.post(
        f"/api/civitas/witnesses/cases/{ref_case['case_id']}/replan",
        json={"failure_mode": "revoked_access", "minute_cost": 5},
    ).json()
    assert r2["case"]["current_round"] <= r2["case"]["max_dispute_rounds"]
    assert r2["replan_events"][-1]["failed_agent_id"] in r2["case"]["revoked_agent_ids"]

    # 3. Attempting another replan beyond max_dispute_rounds MUST escalate honestly
    r3 = client.post(
        f"/api/civitas/witnesses/cases/{ref_case['case_id']}/replan",
        json={"failure_mode": "rejection"},
    ).json()
    assert r3["replan_events"][-1]["outcome"] == "escalated"
    assert r3["case"]["status"] == "escalated"
    assert len(r3["case"]["escalation_reasons"]) > 0

    # 4. Infeasible preset escalates immediately due to remaining time/budget
    inf = client.post(
        f"/api/civitas/witnesses/cases/{infeasible_case['case_id']}/replan",
        json={"failure_mode": "rejection"},
    ).json()
    assert inf["replan_events"][-1]["outcome"] == "escalated"
    assert inf["case"]["status"] == "escalated"
    assert any(
        "budget" in reason.lower() or "time" in reason.lower()
        for reason in inf["case"]["escalation_reasons"]
    )
