from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def _step_until_status(client: TestClient, run_id: str, target_status: str, max_steps: int = 12) -> dict:
    state: dict = client.get(f"/api/runs/{run_id}").json()
    for _ in range(max_steps):
        if state["status"] == target_status:
            return state
        resp = client.post(f"/api/runs/{run_id}/step")
        assert resp.status_code == 200
        state = resp.json()
    raise AssertionError(f"Did not reach status '{target_status}'; stuck at '{state['status']}'")


# ── AE6: Verified work flips subsequent tie & mid-flight revocation reconsiders Nova ──


def test_ae6_verified_work_improves_standing_and_wins_subsequent_tie() -> None:
    """AE6: Verified work raises Nova's standing (+5) and lets Nova beat Scout in a later equivalent tie."""
    client = _client()

    # Baseline check: with Scout at 52 and Nova at 50 (both authorized), Scout wins
    baseline = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "standing_overrides": {"scout": 52, "nova": 50},
        },
    ).json()
    base_final = client.post(f"/api/runs/{baseline['run_id']}/execute").json()
    assert base_final["obligations"][0]["provider_id"] == "scout"

    # Run 1: Scout temporarily lacks verify:stop_clearance, so newcomer Nova completes the verified check (+5 -> 55)
    run1 = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "standing_overrides": {"scout": 52, "nova": 50},
            "permission_overrides": {"scout": []},
        },
    ).json()
    run1_final = client.post(f"/api/runs/{run1['run_id']}/execute").json()
    assert run1_final["status"] == "recommended"
    assert run1_final["obligations"][0]["provider_id"] == "nova"
    assert run1_final["obligations"][0]["status"] == "accepted"

    nova_after_1 = next(a for a in run1_final["agents"] if a["id"] == "nova")
    assert nova_after_1["standing"] == 55
    assert nova_after_1["completed_checks"] == 1

    # Run 2: Intentional continuation restores Scout's permission; both are equally eligible,
    # and Nova (55) now beats Scout (52) because of earned standing from verified work.
    run2 = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "continue_from_run_id": run1["run_id"],
        },
    )
    assert run2.status_code == 201
    run2_state = run2.json()
    assert run2_state["continued_from_run_id"] == run1["run_id"]

    run2_final = client.post(f"/api/runs/{run2_state['run_id']}/execute").json()
    assert run2_final["status"] == "recommended"
    assert run2_final["obligations"][0]["provider_id"] == "nova"
    assert run2_final["recommendation"]["route_id"] == "central"


def test_ae6_mid_flight_revocation_blocks_acceptance_and_reconsiders_nova() -> None:
    """AE6: Revoking Scout's permission mid-flight rejects its response and replans to Nova when timely."""
    client = _client()
    # With budget 2 and Riverside's authorization provider unavailable (permission revoked),
    # Central is the feasible route; Scout (rep 65) is preferred over newcomer Nova (rep 50).
    run = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "inquiry_budget": 2,
            "permission_overrides": {"civic": []},
        },
    ).json()
    run_id = run["run_id"]

    awaiting = _step_until_status(client, run_id, "awaiting_response")
    assert awaiting["obligations"][0]["provider_id"] == "scout"
    assert awaiting["obligations"][0]["status"] == "open"

    # Revoke Scout's permission while check is in flight
    revoked = client.patch(
        f"/api/runs/{run_id}/agents/scout/permissions",
        json={"permissions": []},
    )
    assert revoked.status_code == 200

    # Complete execution: Scout's response is rejected, Nova is recruited in time, Central recommended
    final = client.post(f"/api/runs/{run_id}/execute").json()
    assert final["status"] == "recommended"
    assert final["recommendation"]["route_id"] == "central"
    assert final["recommendation"]["predicted_eta"] == "08:28"

    assert len(final["obligations"]) == 2
    assert final["obligations"][0]["provider_id"] == "scout"
    assert final["obligations"][0]["status"] == "rejected"
    assert final["obligations"][1]["provider_id"] == "nova"
    assert final["obligations"][1]["status"] == "accepted"

    # Scout received no credit; Nova received +5
    scout = next(a for a in final["agents"] if a["id"] == "scout")
    nova = next(a for a in final["agents"] if a["id"] == "nova")
    assert scout["standing"] == 65
    assert nova["standing"] == 55

    event_types = [e["type"] for e in final["events"]]
    assert "acceptance_rejected" in event_types
    assert "reassess_continue" in event_types


def test_ae6_mid_flight_revocation_without_remaining_budget_escalates() -> None:
    """AE6: When budget is exhausted after mid-flight revocation, no unauthorized advice is issued."""
    client = _client()
    run = client.post(
        "/api/runs",
        json={"scenario_id": "reference_morning", "inquiry_budget": 1},
    ).json()
    run_id = run["run_id"]

    _step_until_status(client, run_id, "awaiting_response")
    client.patch(f"/api/runs/{run_id}/agents/scout/permissions", json={"permissions": []})

    final = client.post(f"/api/runs/{run_id}/execute").json()
    assert final["status"] == "escalated"
    assert final["recommendation"]["disposition"] == "escalate"
    assert len(final["obligations"]) == 1
    assert final["obligations"][0]["status"] == "rejected"
    assert final["ledger"] == []


# ── AE8: Provider timeout fallback/escalation & explicit system fault ─────────────────


def test_ae8_provider_timeout_exhausting_budget_escalates_with_missing_fact() -> None:
    """AE8: Provider timeout after budget exhaustion yields explained escalation with no penalty."""
    client = _client()
    run = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "inquiry_budget": 1,
            "timeout_providers": ["scout"],
        },
    ).json()
    run_id = run["run_id"]

    final = client.post(f"/api/runs/{run_id}/execute").json()
    assert final["status"] == "escalated"
    assert final["recommendation"]["disposition"] == "escalate"
    assert "timeout" in final["recommendation"]["summary"].lower()
    assert len(final["recommendation"]["unresolved_facts"]) >= 1

    assert final["obligations"][0]["provider_id"] == "scout"
    assert final["obligations"][0]["status"] == "timed_out"
    # Timeout incurs no reputation penalty and awards no credit
    scout = next(a for a in final["agents"] if a["id"] == "scout")
    assert scout["standing"] == 65
    assert final["ledger"] == []

    event_types = [e["type"] for e in final["events"]]
    assert "provider_timeout" in event_types


def test_ae8_provider_timeout_with_supported_fallback_recommends_fallback() -> None:
    """AE8: When a faster route's inquiry times out after budget exhaustion, issue the supported fallback."""
    client = _client()
    # Central is already supported via pre-supplied clearance; Riverside needs only Atlas (auth supplied).
    # Trace tries to improve to Riverside (08:12) by asking Atlas, who times out.
    # Budget is now exhausted, so Relay recommends the supported fallback: Central (08:28).
    central_obs = {
        "id": "OBS-PRE-CEN-FALLBACK",
        "source_agent_id": "scout",
        "segment": "central_stop",
        "direction": "stop",
        "kind": "stop_clearance",
        "status": "clear",
        "observed_at": "07:50",
        "expires_at": "08:45",
        "vehicle_classes": ["bus", "car"],
        "text": "Pre-supplied Central temporary bus bay clearance.",
        "origin_id": "OBS-PRE-CEN-FALLBACK",
        "derived_from_id": None,
        "authoritative": True,
    }
    run = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "arrival_cutoff": "08:30",
            "inquiry_budget": 1,
            "presupplied_authorization": True,
            "presupplied_observations": [central_obs],
            "timeout_providers": ["atlas"],
        },
    ).json()

    final = client.post(f"/api/runs/{run['run_id']}/execute").json()
    assert final["status"] == "recommended"
    assert final["recommendation"]["disposition"] == "recommend"
    assert final["recommendation"]["route_id"] == "central"
    assert final["recommendation"]["predicted_eta"] == "08:28"
    assert "fallback" in final["recommendation"]["summary"].lower()
    assert final["obligations"][0]["provider_id"] == "atlas"
    assert final["obligations"][0]["status"] == "timed_out"


def test_ae8_injected_system_fault_produces_failed_run_distinct_from_escalation() -> None:
    """AE8: Injected system fault yields status='failed' and disposition='failed', distinct from escalation."""
    client = _client()
    run = client.post("/api/runs", json={"scenario_id": "reference_morning"}).json()
    run_id = run["run_id"]

    _step_until_status(client, run_id, "awaiting_response")

    faulted = client.post(
        f"/api/runs/{run_id}/fault",
        json={"reason": "Simulated verification store crash"},
    )
    assert faulted.status_code == 200
    state = faulted.json()
    assert state["status"] == "failed"
    assert state["recommendation"]["disposition"] == "failed"
    assert state["error_message"] == "Simulated verification store crash"
    assert state["pending_obligation_id"] is None
    assert state["obligations"][0]["status"] == "cancelled"

    event_types = [e["type"] for e in state["events"]]
    assert "system_fault" in event_types

    # Evaluation distinguishes failed run from escalation
    ev = client.get(f"/api/runs/{run_id}/evaluation").json()
    assert ev["terminal"] is True
    assert ev["status"] == "failed"
    assert ev["policy_compliant"] is False
    assert ev["factually_correct"] is None


def test_ae8_scheduled_fault_at_step() -> None:
    """AE8: A run configured to fault at a given step terminates in FAILED."""
    client = _client()
    run = client.post(
        "/api/runs",
        json={"scenario_id": "reference_morning", "inject_fault_at_step": "discovering"},
    ).json()
    final = client.post(f"/api/runs/{run['run_id']}/execute").json()
    assert final["status"] == "failed"
    assert final["recommendation"]["disposition"] == "failed"


# ── AE9: Serialized Human Stop, late reply auditing, and explicit authorization ───────


def test_ae9_stop_pending_check_and_valid_late_reply_has_no_effect() -> None:
    """AE9: Stop cancels pending check; valid late reply yields no delegation, advice, credit, or restart."""
    client = _client()
    run = client.post(
        "/api/runs",
        json={"scenario_id": "reference_morning", "inquiry_budget": 2},
    ).json()
    run_id = run["run_id"]

    awaiting = _step_until_status(client, run_id, "awaiting_response")
    ob_id = awaiting["pending_obligation_id"]
    assert ob_id is not None

    # Human Stop during pending check
    stopped = client.post(f"/api/runs/{run_id}/stop")
    assert stopped.status_code == 200
    stopped_state = stopped.json()
    assert stopped_state["status"] == "stopped"
    assert stopped_state["recommendation"]["disposition"] == "stopped"
    assert stopped_state["recommendation"]["route_id"] is None
    assert stopped_state["requires_human_authorization"] is True
    assert stopped_state["pending_obligation_id"] is None
    assert stopped_state["obligations"][0]["status"] == "cancelled"

    # Deliver a valid HMAC-signed positive late reply from Scout
    after_late = client.post(
        f"/api/runs/{run_id}/late-reply",
        json={"obligation_id": ob_id, "provider_id": "scout"},
    )
    assert after_late.status_code == 200
    late_state = after_late.json()

    # No replacement delegation, no recommendation, no credit, no automatic restart
    assert late_state["status"] == "stopped"
    assert late_state["recommendation"]["disposition"] == "stopped"
    assert late_state["recommendation"]["route_id"] is None
    assert len(late_state["obligations"]) == 1
    assert late_state["obligations"][0]["status"] == "cancelled"
    assert late_state["ledger"] == []
    scout = next(a for a in late_state["agents"] if a["id"] == "scout")
    assert scout["standing"] == 65

    # Late reply was audited with valid HMAC
    audit_events = [e for e in late_state["events"] if e["type"] == "late_reply_audited"]
    assert len(audit_events) == 1
    assert audit_events[0]["data"]["hmac_verified"] is True
    assert audit_events[0]["data"]["credit_awarded"] == 0
    assert audit_events[0]["data"]["effect"] == "ignored_after_stop"

    # Stepping or executing after Stop does nothing
    step_after = client.post(f"/api/runs/{run_id}/step").json()
    assert step_after["status"] == "stopped"
    assert len(step_after["obligations"]) == 1

    # Resuming a stopped run is rejected (409)
    resume_resp = client.post(f"/api/runs/{run_id}/resume")
    assert resume_resp.status_code == 409

    # Starting a new run from a stopped run without human_authorized=True is rejected (409)
    unauth = client.post(
        "/api/runs",
        json={"scenario_id": "reference_morning", "continue_from_run_id": run_id},
    )
    assert unauth.status_code == 409

    # Starting a new run WITH explicit human authorization succeeds (201)
    auth = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "continue_from_run_id": run_id,
            "human_authorized": True,
        },
    )
    assert auth.status_code == 201
    assert auth.json()["status"] == "ready"


# ── Execution controls: Pause, Step, Resume ───────────────────────────────────────────


def test_execution_controls_pause_step_and_resume() -> None:
    """Pause halts execute_run, allows deterministic single-stepping, and Resume completes the run."""
    client = _client()
    run = client.post("/api/runs", json={"scenario_id": "reference_morning"}).json()
    run_id = run["run_id"]

    # Step once to interpreting
    s1 = client.post(f"/api/runs/{run_id}/step").json()
    assert s1["status"] == "interpreting"

    # Pause
    paused = client.post(f"/api/runs/{run_id}/pause").json()
    assert paused["paused"] is True
    assert any(e["type"] == "run_paused" for e in paused["events"])

    # Execute while paused does not advance
    still_paused = client.post(f"/api/runs/{run_id}/execute").json()
    assert still_paused["status"] == "interpreting"
    assert still_paused["paused"] is True

    # Single step while paused advances exactly one step
    stepped = client.post(f"/api/runs/{run_id}/step").json()
    assert stepped["status"] == "investigating"
    assert stepped["paused"] is True

    # Resume and execute to completion
    resumed = client.post(f"/api/runs/{run_id}/resume").json()
    assert resumed["paused"] is False
    assert any(e["type"] == "run_resumed" for e in resumed["events"])

    final = client.post(f"/api/runs/{run_id}/execute").json()
    assert final["status"] == "recommended"
    assert final["recommendation"]["route_id"] == "central"
