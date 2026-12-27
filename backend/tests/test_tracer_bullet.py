from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.domain.identity import IdentityRegistry


def make_client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_ae1_reference_morning_run_end_to_end() -> None:
    """AE1: 08:30 cutoff, budget 1 recruits Scout, recommends Central at 08:28,
    explains Riverside remains unresolved (not closed), and awards +5 standing once.
    """
    client = make_client()

    # Create reference morning run
    create_resp = client.post("/api/runs", json={"scenario_id": "reference_morning"})
    assert create_resp.status_code == 201
    run = create_resp.json()
    run_id = run["run_id"]
    assert run["status"] == "ready"
    assert run["arrival_cutoff"] == "08:30"
    assert run["inquiry_budget"] == 1
    assert len(run["agents"]) == 7

    # Distinct owners and inspectable history on seeded agents
    owners = {a["owner"] for a in run["agents"]}
    assert len(owners) == 7
    scout_before = next(a for a in run["agents"] if a["id"] == "scout")
    assert scout_before["standing"] == 65
    assert len(scout_before["history"]) >= 1

    # Advance step-by-step until terminal state
    statuses = [run["status"]]
    for _ in range(10):
        step_resp = client.post(f"/api/runs/{run_id}/step")
        assert step_resp.status_code == 200
        run = step_resp.json()
        statuses.append(run["status"])
        if run["status"] in ("recommended", "escalated", "stopped", "failed"):
            break

    assert run["status"] == "recommended"
    assert "interpreting" in statuses
    assert "investigating" in statuses
    assert "discovering" in statuses
    assert "awaiting_response" in statuses
    assert "verifying" in statuses

    # Provenance collapsed 3 stale Echo reports to 1 upstream origin
    assert run["provenance"]["total_reports"] == 3
    assert run["provenance"]["distinct_origins"] == 2  # OBS-001 (stale) + OBS-004 (Scout's fresh check)
    assert run["provenance"]["qualifying_observations"] == 1

    # Scout was autonomously recruited despite lower standing than Echo (95), Atlas (90), Civic (85)
    assert len(run["obligations"]) == 1
    assert run["obligations"][0]["provider_id"] == "scout"
    assert run["obligations"][0]["status"] == "accepted"

    # Central recommended at 08:28; Riverside remains unresolved rather than closed
    rec = run["recommendation"]
    assert rec["disposition"] == "recommend"
    assert rec["route_id"] == "central"
    assert rec["predicted_eta"] == "08:28"
    assert "unresolved" in rec["summary"].lower()
    riverside = next(r for r in run["routes"] if r["id"] == "riverside")
    assert riverside["eligible"] is False
    assert all(c["status"] == "unresolved" for c in riverside["conditions"])

    # +5 standing awarded once in append-only ledger
    ledger_resp = client.get(f"/api/runs/{run_id}/ledger")
    assert ledger_resp.status_code == 200
    ledger = ledger_resp.json()
    assert len(ledger) == 1
    assert ledger[0]["agent_id"] == "scout"
    assert ledger[0]["before"] == 65
    assert ledger[0]["after"] == 70
    assert ledger[0]["delta"] == 5

    scout_after = next(a for a in run["agents"] if a["id"] == "scout")
    assert scout_after["standing"] == 70

    # Ordered events and signed HMAC envelopes exist
    events = client.get(f"/api/runs/{run_id}/events").json()
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs)
    assert len(set(seqs)) == len(seqs)
    assert any(e["type"] == "provenance_collapsed" for e in events)
    assert any(e["type"] == "partner_discovered" and e["target"] == "scout" for e in events)
    assert any(e["type"] == "evidence_verified" for e in events)
    assert any(e["type"] == "recommendation_issued" for e in events)

    envelopes = client.get(f"/api/runs/{run_id}/envelopes").json()
    assert len(envelopes) >= 4
    for env in envelopes:
        assert len(env["signature"]) == 64
        assert len(env["payload_hash"]) == 64


def test_ae13_rename_shuffle_invariance_and_permission_change() -> None:
    """AE13: Renaming agents and shuffling registration order selects the same underlying provider;
    removing relevant permission changes partner selection.
    """
    client = make_client()

    # Rename all agents (making Scout alphabetically last) and shuffle registration order
    rename_map = {
        "scout": "Zebra-99",
        "nova": "Alpha-01",
        "atlas": "Beta-02",
        "civic": "Gamma-03",
        "echo": "Aardvark-00",
    }
    resp = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "rename_map": rename_map,
            "shuffle_seed": 42,
        },
    )
    assert resp.status_code == 201
    run_id = resp.json()["run_id"]
    final_run = client.post(f"/api/runs/{run_id}/execute").json()

    assert final_run["status"] == "recommended"
    assert final_run["obligations"][0]["provider_id"] == "scout"

    # Now revoke Scout's stop_clearance permission -> Nova (the newcomer) should be selected instead
    resp2 = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "permission_overrides": {"scout": ["observe:central_stop"]},
        },
    )
    assert resp2.status_code == 201
    run2_id = resp2.json()["run_id"]
    final_run2 = client.post(f"/api/runs/{run2_id}/execute").json()

    assert final_run2["status"] == "recommended"
    assert final_run2["obligations"][0]["provider_id"] == "nova"
    nova_after = next(a for a in final_run2["agents"] if a["id"] == "nova")
    assert nova_after["standing"] == 55


def test_replay_is_read_only_and_idempotent() -> None:
    """Replay must never mutate standing, add ledger entries, or issue duplicate obligations."""
    client = make_client()
    run_id = client.post("/api/runs", json={"scenario_id": "reference_morning"}).json()["run_id"]
    completed = client.post(f"/api/runs/{run_id}/execute").json()
    assert completed["status"] == "recommended"

    # Replay twice
    r1 = client.get(f"/api/runs/{run_id}/replay")
    r2 = client.get(f"/api/runs/{run_id}/replay")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["read_only"] is True
    assert r1.json() == r2.json()

    # Verify state, standing, ledger, and obligations did not mutate
    after = client.get(f"/api/runs/{run_id}").json()
    assert len(after["obligations"]) == 1
    assert len(after["ledger"]) == 1
    scout = next(a for a in after["agents"] if a["id"] == "scout")
    assert scout["standing"] == 70


def test_hmac_envelope_rejects_tampering_and_replay() -> None:
    """Per-agent HMAC-SHA256 rejects tampered payloads, wrong keys, and replayed nonces."""
    reg = IdentityRegistry()
    reg.register_agent("trace")
    reg.register_agent("scout")

    env = reg.sign_envelope(
        message_id="MSG-1",
        run_id="RUN-1",
        sender_id="trace",
        recipient_id="scout",
        obligation_id="OBL-1",
        payload={"action": "verify", "segment": "central_stop"},
    )
    ok, _ = reg.verify_envelope(
        env, expected_run_id="RUN-1", expected_recipient_id="scout", expected_obligation_id="OBL-1"
    )
    assert ok is True

    # Replay same envelope must fail
    ok_replay, reason_replay = reg.verify_envelope(
        env, expected_run_id="RUN-1", expected_recipient_id="scout", expected_obligation_id="OBL-1"
    )
    assert ok_replay is False
    assert "duplicate" in reason_replay.lower() or "replay" in reason_replay.lower()

    # Tampered payload must fail
    env2 = reg.sign_envelope(
        message_id="MSG-2",
        run_id="RUN-1",
        sender_id="trace",
        recipient_id="scout",
        payload={"action": "verify", "segment": "central_stop"},
    )
    env2.payload["segment"] = "riverside_bridge"
    ok_tamper, reason_tamper = reg.verify_envelope(env2, expected_run_id="RUN-1")
    assert ok_tamper is False
    assert "hash" in reason_tamper.lower()
