from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app


def make_client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_ae2_tight_cutoff_escalates_and_evidence_pivots_partner_selection() -> None:
    """AE2: At 08:20 with budget 1 and two Riverside gaps, escalate with missing facts;
    supplying authorization recruits Atlas; supplying physical status recruits Civic.
    """
    client = make_client()

    # 1. Tight cutoff 08:20, budget 1, no pre-supplied evidence -> escalates
    r_esc = client.post(
        "/api/runs",
        json={"scenario_id": "tight_cutoff", "arrival_cutoff": "08:20", "inquiry_budget": 1},
    )
    assert r_esc.status_code == 201
    esc_run = client.post(f"/api/runs/{r_esc.json()['run_id']}/execute").json()
    assert esc_run["status"] == "escalated"
    assert esc_run["recommendation"]["disposition"] == "escalate"
    assert len(esc_run["obligations"]) == 0
    unresolved_text = " ".join(esc_run["recommendation"]["unresolved_facts"]).lower()
    assert "physical obstruction" in unresolved_text
    assert "bus authorization" in unresolved_text

    # 2. Tight cutoff 08:20 + pre-supplied authorization -> recruits Atlas -> Riverside 08:12
    r_auth = client.post(
        "/api/runs",
        json={
            "scenario_id": "tight_cutoff",
            "arrival_cutoff": "08:20",
            "inquiry_budget": 1,
            "presupplied_authorization": True,
        },
    )
    assert r_auth.status_code == 201
    auth_run = client.post(f"/api/runs/{r_auth.json()['run_id']}/execute").json()
    assert auth_run["status"] == "recommended"
    assert auth_run["recommendation"]["route_id"] == "riverside"
    assert auth_run["recommendation"]["predicted_eta"] == "08:12"
    assert len(auth_run["obligations"]) == 1
    assert auth_run["obligations"][0]["provider_id"] == "atlas"
    assert len(auth_run["ledger"]) == 1
    assert auth_run["ledger"][0]["agent_id"] == "atlas"
    assert auth_run["ledger"][0]["delta"] == 5

    # 3. Tight cutoff 08:20 + pre-supplied physical status -> recruits Civic -> Riverside 08:12
    r_phys = client.post(
        "/api/runs",
        json={
            "scenario_id": "tight_cutoff",
            "arrival_cutoff": "08:20",
            "inquiry_budget": 1,
            "presupplied_physical_status": True,
        },
    )
    assert r_phys.status_code == 201
    phys_run = client.post(f"/api/runs/{r_phys.json()['run_id']}/execute").json()
    assert phys_run["status"] == "recommended"
    assert phys_run["recommendation"]["route_id"] == "riverside"
    assert phys_run["recommendation"]["predicted_eta"] == "08:12"
    assert len(phys_run["obligations"]) == 1
    assert phys_run["obligations"][0]["provider_id"] == "civic"
    assert len(phys_run["ledger"]) == 1
    assert phys_run["ledger"][0]["agent_id"] == "civic"
    assert phys_run["ledger"][0]["delta"] == 5


def test_ae2_combined_provider_and_budget_two_restore_feasibility() -> None:
    """AE2: Adding a combined multi-condition provider or inquiry budget 2 restores feasibility at 08:20."""
    client = make_client()

    # 1. Combined provider at 08:20 with budget 1 resolves both Riverside conditions in 1 inquiry
    r_comb = client.post(
        "/api/runs",
        json={
            "scenario_id": "tight_cutoff",
            "arrival_cutoff": "08:20",
            "inquiry_budget": 1,
            "combined_riverside_provider": True,
        },
    )
    assert r_comb.status_code == 201
    comb_run = client.post(f"/api/runs/{r_comb.json()['run_id']}/execute").json()
    assert comb_run["status"] == "recommended"
    assert comb_run["recommendation"]["route_id"] == "riverside"
    assert comb_run["recommendation"]["predicted_eta"] == "08:12"
    assert comb_run["inquiries_used"] == 1
    assert len(comb_run["obligations"]) == 1
    assert comb_run["obligations"][0]["provider_id"] == "atlas"
    assert set(comb_run["obligations"][0]["kinds"]) == {"physical_obstruction", "bus_authorization"}
    assert len(comb_run["ledger"]) == 1
    assert comb_run["ledger"][0]["delta"] == 5

    # 2. Separate providers at 08:20 with budget 2 -> bounded 2-step plan recruits Atlas then Civic
    r_b2 = client.post(
        "/api/runs",
        json={
            "scenario_id": "tight_cutoff",
            "arrival_cutoff": "08:20",
            "inquiry_budget": 2,
        },
    )
    assert r_b2.status_code == 201
    b2_run = client.post(f"/api/runs/{r_b2.json()['run_id']}/execute").json()
    assert b2_run["status"] == "recommended"
    assert b2_run["recommendation"]["route_id"] == "riverside"
    assert b2_run["recommendation"]["predicted_eta"] == "08:12"
    assert b2_run["inquiries_used"] == 2
    assert [ob["provider_id"] for ob in b2_run["obligations"]] == ["atlas", "civic"]
    assert len(b2_run["ledger"]) == 2


def test_planner_preserves_supported_fallback_and_only_improves_when_feasible() -> None:
    """When Central is already supported at 08:30:
    - With budget 1 (cannot finish 2-gap Riverside), do not waste inquiry; recommend Central.
    - With budget 2, improve to Riverside (08:12) without risking the supported Central fallback.
    """
    client = make_client()
    central_obs = {
        "id": "OBS-PRE-CEN",
        "source_agent_id": "scout",
        "segment": "central_stop",
        "direction": "stop",
        "kind": "stop_clearance",
        "status": "clear",
        "observed_at": "07:50",
        "expires_at": "08:45",
        "vehicle_classes": ["bus", "car"],
        "text": "Pre-supplied Central stop clearance.",
        "origin_id": "OBS-PRE-CEN",
        "authoritative": True,
    }

    # Budget 1: Central already qualifies, Riverside needs 2 -> 0 inquiries used, Central recommended
    r1 = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "arrival_cutoff": "08:30",
            "inquiry_budget": 1,
            "presupplied_observations": [central_obs],
        },
    )
    run1 = client.post(f"/api/runs/{r1.json()['run_id']}/execute").json()
    assert run1["status"] == "recommended"
    assert run1["recommendation"]["route_id"] == "central"
    assert run1["inquiries_used"] == 0

    # Budget 2: Central already qualifies, Riverside feasible in 2 -> investigates Riverside -> wins at 08:12
    r2 = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "arrival_cutoff": "08:30",
            "inquiry_budget": 2,
            "presupplied_observations": [central_obs],
        },
    )
    run2 = client.post(f"/api/runs/{r2.json()['run_id']}/execute").json()
    assert run2["status"] == "recommended"
    assert run2["recommendation"]["route_id"] == "riverside"
    assert run2["recommendation"]["predicted_eta"] == "08:12"
    central_route = next(r for r in run2["routes"] if r["id"] == "central")
    assert central_route["eligible"] is True


def test_ae3_moving_cars_and_ambiguous_language_never_lift_overlapping_bus_restriction() -> None:
    """AE3: Moving cars and ambiguous incident language never lift an overlapping bus restriction
    through 08:06 (overlaps Riverside crossing window 08:05–08:08).
    """
    client = make_client()

    moving_cars_obs = {
        "id": "OBS-CARS-01",
        "source_agent_id": "atlas",
        "segment": "riverside_bridge",
        "direction": "eastbound",
        "kind": "physical_obstruction",
        "status": "clear",
        "observed_at": "07:52",
        "expires_at": "08:30",
        "vehicle_classes": ["car"],
        "text": "Traffic camera shows passenger cars moving freely eastbound across Riverside Bridge.",
        "origin_id": "OBS-CARS-01",
        "authoritative": True,
    }
    bus_restriction_obs = {
        "id": "OBS-RESTR-0806",
        "source_agent_id": "civic",
        "segment": "riverside_bridge",
        "direction": "eastbound",
        "kind": "bus_authorization",
        "status": "restricted",
        "observed_at": "07:51",
        "expires_at": "08:06",
        "vehicle_classes": ["bus"],
        "text": "Municipal bus restriction active on Riverside Bridge eastbound through 08:06.",
        "origin_id": "OBS-RESTR-0806",
        "authoritative": True,
    }
    ambiguous_report = {
        "id": "RPT-AMB-01",
        "reporter_id": "echo",
        "reported_at": "07:52",
        "observation_id": "OBS-CARS-01",
        "origin_id": "OBS-CARS-01",
        "text": "Bridge looks mostly open with moving cars; buses may be allowed shortly.",
    }

    # Even with budget 2 and pre-supplied physical clearance for buses, the 08:06 bus restriction rules out Riverside
    resp = client.post(
        "/api/runs",
        json={
            "scenario_id": "tight_cutoff",
            "arrival_cutoff": "08:20",
            "inquiry_budget": 2,
            "presupplied_physical_status": True,
            "presupplied_observations": [moving_cars_obs, bus_restriction_obs],
            "presupplied_reports": [ambiguous_report],
        },
    )
    assert resp.status_code == 201
    run = client.post(f"/api/runs/{resp.json()['run_id']}/execute").json()

    riverside = next(r for r in run["routes"] if r["id"] == "riverside")
    auth_cond = next(c for c in riverside["conditions"] if c["id"] == "cond_riv_auth")
    assert auth_cond["status"] == "ruled_out"
    assert riverside["eligible"] is False
    assert run["status"] == "escalated"

    # At 08:30 with the same overlapping restriction, network falls back to Scout/Central instead of Riverside
    resp_830 = client.post(
        "/api/runs",
        json={
            "scenario_id": "reference_morning",
            "arrival_cutoff": "08:30",
            "inquiry_budget": 2,
            "presupplied_observations": [moving_cars_obs, bus_restriction_obs],
            "presupplied_reports": [ambiguous_report],
        },
    )
    run_830 = client.post(f"/api/runs/{resp_830.json()['run_id']}/execute").json()
    assert run_830["status"] == "recommended"
    assert run_830["recommendation"]["route_id"] == "central"
    assert run_830["obligations"][0]["provider_id"] == "scout"


def test_ae7_both_qualify_riverside_wins_then_restriction_supersedes_with_conditional_central_fallback() -> None:
    """AE7: When both routes qualify, Riverside (08:12) is recommended; a subsequent applicable
    restriction marks Riverside advice superseded and falls back to Central only if Central is unaffected.
    """
    client = make_client()

    # Case 1: Both Riverside and Central qualify -> Riverside (08:12) recommended
    r1 = client.post("/api/runs", json={"scenario_id": "both_qualify"})
    assert r1.status_code == 201
    run_id = r1.json()["run_id"]
    executed = client.post(f"/api/runs/{run_id}/execute").json()

    assert executed["status"] == "recommended"
    assert executed["recommendation"]["route_id"] == "riverside"
    assert executed["recommendation"]["predicted_eta"] == "08:12"
    assert executed["recommendation"]["superseded"] is False
    assert len(executed["superseded_recommendations"]) == 0

    # Material correction: applicable bus restriction on Riverside through 08:06
    corr_resp = client.post(
        f"/api/runs/{run_id}/corrections",
        json={
            "observation": {
                "id": "OBS-CORR-0806",
                "source_agent_id": "civic",
                "segment": "riverside_bridge",
                "direction": "eastbound",
                "kind": "bus_authorization",
                "status": "restricted",
                "observed_at": "07:54",
                "expires_at": "08:06",
                "vehicle_classes": ["bus"],
                "text": "Urgent municipal restriction: buses barred from Riverside Bridge through 08:06.",
                "origin_id": "OBS-CORR-0806",
                "authoritative": True,
            },
            "reason": "New binding municipal bus restriction overlaps 08:05–08:08 crossing window.",
        },
    )
    assert corr_resp.status_code == 200
    after_corr = corr_resp.json()

    # Riverside advice preserved as superseded; Central is unaffected so fallback succeeds
    assert len(after_corr["superseded_recommendations"]) == 1
    superseded = after_corr["superseded_recommendations"][0]
    assert superseded["route_id"] == "riverside"
    assert superseded["predicted_eta"] == "08:12"
    assert superseded["superseded"] is True
    assert "08:05–08:08" in superseded["superseded_reason"]

    assert after_corr["status"] == "recommended"
    assert after_corr["recommendation"]["route_id"] == "central"
    assert after_corr["recommendation"]["predicted_eta"] == "08:28"
    assert after_corr["recommendation"]["superseded"] is False

    events = client.get(f"/api/runs/{run_id}/events").json()
    event_types = [e["type"] for e in events]
    assert "material_correction_received" in event_types
    assert "advice_superseded" in event_types

    # Case 2: Central is ALSO affected (blocked stop) -> Riverside superseded, must ESCALATE (no fallback)
    r2 = client.post("/api/runs", json={"scenario_id": "both_qualify"})
    run2_id = r2.json()["run_id"]
    client.post(f"/api/runs/{run2_id}/execute")

    # First block Central stop (does not yet invalidate Riverside)
    client.post(
        f"/api/runs/{run2_id}/corrections",
        json={
            "observation": {
                "id": "OBS-CEN-BLOCK",
                "source_agent_id": "scout",
                "segment": "central_stop",
                "direction": "stop",
                "kind": "stop_clearance",
                "status": "blocked",
                "observed_at": "07:54",
                "expires_at": "08:40",
                "vehicle_classes": ["bus"],
                "text": "Central temporary stop bay blocked by utility crew.",
                "origin_id": "OBS-CEN-BLOCK",
                "authoritative": True,
            }
        },
    )
    # Now apply Riverside bus restriction -> Central is affected, so network must escalate
    corr2 = client.post(
        f"/api/runs/{run2_id}/corrections",
        json={
            "observation": {
                "id": "OBS-CORR-0806-B",
                "source_agent_id": "civic",
                "segment": "riverside_bridge",
                "direction": "eastbound",
                "kind": "bus_authorization",
                "status": "restricted",
                "observed_at": "07:54",
                "expires_at": "08:06",
                "vehicle_classes": ["bus"],
                "text": "Binding bus restriction through 08:06 on Riverside Bridge.",
                "origin_id": "OBS-CORR-0806-B",
                "authoritative": True,
            }
        },
    )
    assert corr2.status_code == 200
    after_corr2 = corr2.json()
    assert len(after_corr2["superseded_recommendations"]) == 1
    assert after_corr2["superseded_recommendations"][0]["route_id"] == "riverside"
    assert after_corr2["status"] == "escalated"
    assert after_corr2["recommendation"]["disposition"] == "escalate"
