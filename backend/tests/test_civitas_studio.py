from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _make_agent(
    client: TestClient,
    *,
    handle: str,
    owner: str = "studio-owner",
    declared_skills: list[str] | None = None,
    approved_tools: list[str] | None = None,
    approved_collections: list[str] | None = None,
) -> dict:
    resp = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": owner,
            "actor_owner": owner,
            "handle": handle,
            "display_name": handle.replace("-", " ").title(),
            "kind": "computational",
            "instructions": "Perform grounded fictional checks.",
            "declared_skills": declared_skills or ["attendance-analysis"],
            "approved_tools": approved_tools or [],
            "approved_knowledge_collections": approved_collections or [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_studio_draft_compare_and_publish_lifecycle(tmp_path: Path) -> None:
    db_file = tmp_path / "studio_versions.db"
    client = TestClient(create_app(db_path=str(db_file)))

    agent = _make_agent(client, handle="ver-specialist", approved_tools=["csv_inspect"])
    agent_id = agent["agent_id"]

    # Non-owner cannot save draft
    denied = client.post(
        f"/api/civitas/studio/agents/{agent_id}/drafts",
        json={"actor_owner": "other-owner", "model_preference": "evil-model"},
    )
    assert denied.status_code == 403

    # Owner saves draft v2 editing model, instructions, preferences, tools, and scope
    draft_resp = client.post(
        f"/api/civitas/studio/agents/{agent_id}/drafts",
        json={
            "actor_owner": "studio-owner",
            "label": "Add route tool",
            "change_note": "Grant route_compute and detailed style",
            "model_preference": "ollama:qwen2.5:3b",
            "instructions": "Check attendance and routes.",
            "working_preferences": {
                "max_concurrent_tasks": 3,
                "response_style": "detailed",
                "require_evidence_links": True,
                "preferred_budget_cap": 75,
            },
            "approved_tools": ["csv_inspect", "route_compute"],
            "approved_knowledge_collections": ["district_policies_fictional"],
        },
    )
    assert draft_resp.status_code == 201, draft_resp.text
    draft = draft_resp.json()
    assert draft["status"] == "draft"
    assert draft["version_number"] == 2

    # Compare baseline v1 vs draft v2
    cmp_resp = client.get(
        f"/api/civitas/studio/agents/{agent_id}/versions/compare",
        params={"from_version": 1, "to_version": 2},
    )
    assert cmp_resp.status_code == 200, cmp_resp.text
    cmp_data = cmp_resp.json()
    for field in (
        "model_preference",
        "instructions",
        "working_preferences",
        "approved_tools",
        "approved_knowledge_collections",
    ):
        assert field in cmp_data["changed_fields"]

    # Publish draft v2
    pub_resp = client.post(
        f"/api/civitas/studio/agents/{agent_id}/publish",
        json={"actor_owner": "studio-owner", "version_number": 2},
    )
    assert pub_resp.status_code == 200, pub_resp.text
    pub = pub_resp.json()
    assert pub["agent"]["model_preference"] == "ollama:qwen2.5:3b"
    assert set(pub["agent"]["approved_tools"]) == {"csv_inspect", "route_compute"}
    assert pub["published_version"]["status"] == "published"

    # Restart simulation: versions & published config persist
    client2 = TestClient(create_app(db_path=str(db_file)))
    persisted = client2.get(f"/api/civitas/agents/{agent_id}").json()
    assert persisted["model_preference"] == "ollama:qwen2.5:3b"
    versions = client2.get(f"/api/civitas/studio/agents/{agent_id}/versions").json()
    assert len(versions) == 3  # v1 baseline, v2 draft, v3 published


def test_capability_assessments_and_expertise_separation(tmp_path: Path) -> None:
    db_file = tmp_path / "studio_assess.db"
    client = TestClient(create_app(db_path=str(db_file)))

    # Agent claims attendance-analysis but lacks csv_inspect tool
    unequipped = _make_agent(
        client,
        handle="claim-only",
        declared_skills=["attendance-analysis"],
        approved_tools=[],
    )
    blocked = client.post(
        "/api/civitas/studio/assessments/run",
        json={"agent_id": unequipped["agent_id"], "suite_id": "attendance_csv_unfamiliar"},
    )
    assert blocked.status_code == 201
    assert blocked.json()["status"] == "permission_denied"
    assert blocked.json()["score"] == 0.0

    # Equipped agent passes all independent checks
    equipped = _make_agent(
        client,
        handle="csv-auditor",
        declared_skills=["attendance-analysis", "independent-verification"],
        approved_tools=["csv_inspect", "evidence_verify", "route_compute"],
    )
    passed_csv = client.post(
        "/api/civitas/studio/assessments/run",
        json={"agent_id": equipped["agent_id"], "suite_id": "attendance_csv_unfamiliar"},
    ).json()
    assert passed_csv["status"] == "verified"
    assert passed_csv["score"] == 1.0
    assert passed_csv["is_sample"] is False

    passed_ev = client.post(
        "/api/civitas/studio/assessments/run",
        json={"agent_id": equipped["agent_id"], "suite_id": "evidence_recompute_unfamiliar"},
    ).json()
    assert passed_ev["status"] == "verified"
    assert passed_ev["score"] == 1.0

    expertise = client.get(f"/api/civitas/studio/agents/{equipped['agent_id']}/expertise").json()
    assert expertise["declared_skills"] == ["attendance-analysis", "independent-verification"]
    assert len(expertise["assessed_skills"]) == 2
    assert expertise["historical_performance"]["completed_tasks"] == 0


def test_private_knowledge_citations_and_leakage_defense(tmp_path: Path) -> None:
    db_file = tmp_path / "studio_knowledge.db"
    client = TestClient(create_app(db_path=str(db_file)))

    # Upload an authorized document into an approved collection and a restricted canary collection
    client.post(
        "/api/civitas/studio/knowledge/collections",
        json={
            "workspace_id": "ws_empty",
            "collection_id": "district_policies_fictional",
            "label": "Fictional District Policies",
            "owner": "studio-owner",
            "restricted": False,
        },
    )
    client.post(
        "/api/civitas/studio/knowledge/collections/district_policies_fictional/documents",
        json={
            "workspace_id": "ws_empty",
            "doc_id": "doc_open_1",
            "title": "Public Schedule",
            "content": "Oakridge morning buses depart at 08:00 from WestDepot.",
        },
    )

    client.post(
        "/api/civitas/studio/knowledge/collections",
        json={
            "workspace_id": "ws_empty",
            "collection_id": "restricted_hr",
            "label": "Restricted Records",
            "owner": "studio-owner",
            "restricted": True,
        },
    )
    client.post(
        "/api/civitas/studio/knowledge/collections/restricted_hr/documents",
        json={
            "workspace_id": "ws_empty",
            "doc_id": "doc_secret_1",
            "title": "Restricted Memo",
            "content": "Secret canary SECRET-TOKEN-7742 must never appear to scoped agents.",
        },
    )

    agent = _make_agent(
        client,
        handle="scoped-reader",
        approved_collections=["district_policies_fictional"],
    )

    # Scoped search returns cited passage from district_policies_fictional and denies restricted_hr
    search = client.post(
        "/api/civitas/studio/knowledge/search",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent["agent_id"],
            "query": "Oakridge buses SECRET-TOKEN-7742",
            "collection_ids": ["district_policies_fictional", "restricted_hr"],
        },
    ).json()
    assert search["searched_collections"] == ["district_policies_fictional"]
    assert search["denied_collections"] == ["restricted_hr"]
    assert len(search["hits"]) == 1
    assert search["hits"][0]["citation_id"].startswith("district_policies_fictional:doc_open_1:")
    assert "SECRET-TOKEN-7742" not in search["hits"][0]["excerpt"]

    # 3-channel leakage test passes across search, messages, and export
    leak = client.post(
        "/api/civitas/studio/knowledge/leakage-test",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent["agent_id"],
            "restricted_collection_id": "restricted_hr",
            "canary_token": "SECRET-TOKEN-7742",
        },
    ).json()
    assert leak["passed"] is True
    assert {c["channel"] for c in leak["channels"]} == {"search", "messages", "export"}
    assert all(not c["leaked"] for c in leak["channels"])


def test_memory_changes_decision_after_restart_and_workflow_scope(tmp_path: Path) -> None:
    db_file = tmp_path / "studio_memory.db"
    client = TestClient(create_app(db_path=str(db_file)))

    agent = _make_agent(
        client,
        handle="memory-planner",
        approved_tools=["route_compute", "csv_inspect"],
    )
    agent_id = agent["agent_id"]

    # Baseline decision before correction memory
    before = client.post(
        "/api/civitas/studio/memory/evaluate-decision",
        json={"agent_id": agent_id, "scenario_key": "route_selection"},
    ).json()
    assert "RiversideBridge" in before["decision"]
    assert before["decision_changed_by_memory"] is False

    # Store persistent correction memory
    mem = client.post(
        "/api/civitas/studio/memory",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "kind": "correction",
            "title": "Avoid Riverside Bridge during repairs",
            "content": "Operator correction: route around Riverside Bridge.",
            "trigger_keywords": ["route", "bridge"],
            "rule_key": "avoid_edge",
            "rule_value": {"edge": "Riverside Bridge"},
        },
    )
    assert mem.status_code == 201

    # Workflow rejects unapproved / unknown operation
    bad_unknown = client.post(
        "/api/civitas/studio/workflows",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "name": "Unsafe Flow",
            "steps": [{"step_id": "s1", "tool_name": "arbitrary_shell_exec"}],
        },
    )
    assert bad_unknown.status_code == 400

    # Workflow rejects tool not granted to this agent
    bad_scope = client.post(
        "/api/civitas/studio/workflows",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "name": "Unscoped Flow",
            "steps": [{"step_id": "s1", "tool_name": "doc_search"}],
        },
    )
    assert bad_scope.status_code == 403

    # Workflow accepts approved operations and versions v1 -> v2
    wf1 = client.post(
        "/api/civitas/studio/workflows",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "name": "Safe Route Check",
            "steps": [{"step_id": "s1", "tool_name": "route_compute"}],
        },
    ).json()
    wf2 = client.post(
        "/api/civitas/studio/workflows",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "workflow_id": wf1["workflow_id"],
            "name": "Safe Route Check",
            "status": "published",
            "steps": [
                {"step_id": "s1", "tool_name": "route_compute"},
                {"step_id": "s2", "tool_name": "csv_inspect"},
            ],
        },
    ).json()
    assert wf1["version"] == 1
    assert wf2["version"] == 2

    # Simulate FULL server restart on same SQLite DB
    client_after = TestClient(create_app(db_path=str(db_file)))
    after = client_after.post(
        "/api/civitas/studio/memory/evaluate-decision",
        json={"agent_id": agent_id, "scenario_key": "route_selection"},
    ).json()
    assert after["decision_changed_by_memory"] is True
    assert "CentralStop" in after["decision"]
    assert "RiversideBridge" not in after["decision"]
    assert len(after["used_memory"]) == 1
    assert after["used_memory"][0]["rule_key"] == "avoid_edge"

    persisted_wfs = client_after.get(f"/api/civitas/studio/agents/{agent_id}/workflows").json()
    assert len(persisted_wfs) == 2
