from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.api.app import create_app


def test_school_continuity_mission_combines_fictional_evidence_and_respects_budget(tmp_path):
    client = TestClient(create_app(db_path=str(tmp_path / "school-continuity.db")))
    scenario = {
        "schools": [
            {"id": "SCH-CEDAR", "name": "Cedar Campus", "location": "Cedar", "attendance_pct": 82, "students_affected": 38},
            {"id": "SCH-OAK", "name": "Oakridge Campus", "location": "Oakridge", "attendance_pct": 94, "students_affected": 25},
        ],
        "policies": [
            {"id": "POL-17", "text": "School buses may use a bridge only when physical clearance and municipal authorization are current.", "restricted_roads": ["Riverside Bridge"], "requires_clearance": True, "requires_authorization": True}
        ],
        "flood_reports": [
            {"id": "FLOOD-4", "road": "Riverside Bridge", "status": "closed", "fresh": True}
        ],
        "vehicles": [
            {"id": "BUS-1", "type": "bus", "available": True, "capacity": 48},
            {"id": "BUS-2", "type": "bus", "available": True, "capacity": 48},
        ],
        "roads": [
            {"id": "R1", "from": "Depot", "to": "Oakridge", "label": "Oakridge Ave", "minutes": 8, "allowed_vehicles": ["bus", "van"]},
            {"id": "R2", "from": "Oakridge", "to": "Cedar", "label": "Riverside Bridge", "minutes": 5, "allowed_vehicles": ["bus"]},
            {"id": "R3", "from": "Oakridge", "to": "Cedar", "label": "Central Detour", "minutes": 18, "allowed_vehicles": ["bus", "van"]},
        ],
        "departure_minute": 480,
        "arrival_cutoff": 510,
        "minimum_attendance_pct": 90,
        "provider_submissions": [
            {"provider_id": "agt_edu_scout", "school_id": "SCH-CEDAR", "roads": ["Oakridge Ave", "Riverside Bridge"]}
        ],
    }
    response = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "title": "Fictional school continuity plan",
            "objective": "Create a sourced school continuity plan using attendance, policy, flood reports, vehicles, and feasible routes.",
            "constraints": {"budget_limit": 150, "max_participants": 8, "max_cycles": 5, "require_independent_review": True},
            "attachments": [
                {"filename": "schools.csv", "content_type": "text/csv", "content": "campus,attendance_pct\nCedar Campus,82\nOakridge Campus,94\n"},
                {"filename": "school_inputs.json", "content_type": "application/json", "content": json.dumps(scenario)},
                {"filename": "policy_and_flood_notes.txt", "content_type": "text/plain", "content": "POL-17: School buses may use a bridge only when physical clearance and municipal authorization are current. FLOOD-4: Riverside Bridge is closed after a fresh flood report."},
            ],
            "structured_tasks": [
                {"task_key": "attendance", "title": "Analyze fictional attendance", "kind": "analyze", "required_tools": ["csv_inspect"], "required_skills": ["attendance-analysis"], "estimated_cost": 20},
                {"task_key": "policy_flood", "title": "Review policy and flood evidence", "kind": "research", "required_tools": ["doc_search"], "required_skills": ["policy-research"], "required_collections": ["district_policies_fictional"], "estimated_cost": 25},
                {"task_key": "school_routes", "title": "Evaluate school routes and vehicles", "kind": "route", "required_tools": ["route_compute"], "required_skills": ["route-planning"], "required_collections": ["fleet_inventory_fictional"], "estimated_cost": 30},
                {"task_key": "continuity_plan", "title": "Synthesize school-level continuity plan", "kind": "analyze", "required_tools": ["school_plan_compute"], "required_skills": ["mission-coordination"], "required_collections": ["district_policies_fictional", "fleet_inventory_fictional", "attendance_records_fictional", "corridor_sensors_fictional"], "depends_on": ["attendance", "policy_flood", "school_routes"], "estimated_cost": 40},
                {"task_key": "independent_review", "title": "Independently review continuity plan", "kind": "verify", "required_tools": ["evidence_verify"], "required_skills": ["independent-verification"], "depends_on": ["continuity_plan"], "estimated_cost": 20},
            ],
        },
    )

    assert response.status_code == 201, response.text
    mission = response.json()
    assert mission["mission"]["constraints"]["budget_limit"] == 150
    assert sum(a["estimated_cost"] for a in mission["assignments"]) == 135
    mid = mission["mission"]["mission_id"]

    launched = client.post(f"/api/civitas/missions/{mid}/launch")
    assert launched.status_code == 200, launched.text
    tasks = {a["task_key"]: a for a in launched.json()["assignments"]}
    assert tasks["continuity_plan"]["status"] in {"completed", "reviewed"}, {
        task_key: (task["status"], task.get("output_summary")) for task_key, task in tasks.items()
    }
    plan = tasks["continuity_plan"]["output_data"]["school_plan_compute"]
    cedar = next(item for item in plan["schools"] if item["school_id"] == "SCH-CEDAR")
    assert cedar["attendance_action"] == "operator_review"
    assert cedar["recommended_route"]["roads"] == ["Oakridge Ave", "Central Detour"]
    assert plan["policy_restricted_roads"] == ["riverside bridge"]
    assert cedar["recommended_vehicle"] == "BUS-1"
    assert "POL-17" in cedar["source_ids"]
    assert "FLOOD-4" in cedar["source_ids"]
    assert plan["challenged_submissions"][0]["provider_id"] == "agt_edu_scout"
    assert "conflicts with current flood" in plan["challenged_submissions"][0]["reason"]
    assert plan["human_decisions_required"]
    assert plan["dispatch_authorized"] is False

    control = client.get(f"/api/civitas/mission-control/{mid}").json()
    artifact = control["artifacts"][0]
    assert "School Continuity Plan" in artifact["content"]
    assert "Human Decisions" in artifact["content"]
    route_assignment = tasks["school_routes"]
    original_provider = route_assignment["assigned_agent_id"]
    replaced = client.post(
        f"/api/civitas/mission-control/{mid}/interventions",
        json={
            "intervention_type": "replace_agent",
            "target_id": route_assignment["assignment_id"],
            "reason": "Challenge unsupported bridge route and verify with a different provider.",
        },
    )
    assert replaced.status_code == 200, replaced.text
    replacement = next(item for item in replaced.json()["assignments"] if item["assignment_id"] == route_assignment["assignment_id"])
    assert replacement["assigned_agent_id"] != original_provider
    assert replacement["status"] == "completed"
    replacement_tasks = {item["task_key"]: item for item in replaced.json()["assignments"]}
    assert replacement_tasks["continuity_plan"]["status"] == "completed"
    assert replacement_tasks["independent_review"]["output_data"]["evidence_verify"]["verified"] is True
    assert "Challenged Provider Submissions" in replaced.json()["artifacts"][0]["content"]
    finding = next(item for item in artifact["findings"] if item["finding_id"] == "school_plan_SCH-CEDAR")
    scenario["flood_reports"].append(
        {"id": "FLOOD-5", "road": "Central Detour", "status": "closed", "fresh": True}
    )
    changed = client.post(
        f"/api/civitas/mission-control/{mid}/interventions",
        json={
            "intervention_type": "add_evidence",
            "evidence_filename": "school_inputs.json",
            "evidence_content": json.dumps(scenario),
            "reason": "New fictional flood closure report",
        },
    )
    assert changed.status_code == 200, changed.text
    recomputed = client.post(
        f"/api/civitas/mission-control/{mid}/artifacts/{artifact['artifact_id']}/findings/{finding['finding_id']}/recompute"
    )
    assert recomputed.status_code == 200, recomputed.text
    assert recomputed.json()["status"] == "changed"
    assert recomputed.json()["recomputed_value"]["recommended_route"] is None


def test_school_continuity_plan_is_rejected_when_its_cost_exceeds_150_cap(tmp_path):
    client = TestClient(create_app(db_path=str(tmp_path / "school-budget.db")))
    response = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Create a fictional school continuity plan.",
            "constraints": {"budget_limit": 150},
            "structured_tasks": [
                {"task_key": "attendance", "title": "Attendance", "kind": "analyze", "required_tools": ["csv_inspect"], "estimated_cost": 80},
                {"task_key": "route", "title": "Routing", "kind": "route", "required_tools": ["route_compute"], "estimated_cost": 75},
            ],
        },
    )
    assert response.status_code == 400
    assert "planned cost 155 exceeds mission budget limit 150" in response.json()["detail"].lower()

    over_cap = client.post(
        "/api/civitas/missions",
        json={
            "workspace_id": "ws_fictional_education",
            "objective": "Create a fictional school continuity plan.",
            "constraints": {"budget_limit": 151},
            "structured_tasks": [
                {"task_key": "plan", "title": "Plan", "kind": "analyze", "required_tools": ["school_plan_compute"], "estimated_cost": 5}
            ],
        },
    )
    assert over_cap.status_code == 400
    assert "hard cap of 150 fictional credits" in over_cap.json()["detail"].lower()
