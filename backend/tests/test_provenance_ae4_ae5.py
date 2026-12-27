from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.api.app import create_app


def make_client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_ae4_100_stale_mirrors_collapse_without_changing_support_or_route() -> None:
    """AE4: Adding 100 stale mirrors with refreshed publication times produces
    103 reports, 1 origin, and 0 current qualifying observations without changing
    support or route choice.
    """
    client = make_client()

    create_resp = client.post("/api/runs", json={"scenario_id": "reference_morning"})
    assert create_resp.status_code == 201
    run = create_resp.json()
    run_id = run["run_id"]
    assert run["provenance"]["total_reports"] == 3
    assert run["provenance"]["distinct_origins"] == 1
    assert run["provenance"]["qualifying_observations"] == 0

    # Inject 100 stale mirror copies with refreshed publication times (07:52 / 07:53)
    mir_resp = client.post(f"/api/runs/{run_id}/provenance/mirrors", json={"count": 100})
    assert mir_resp.status_code == 200
    mir_run = mir_resp.json()

    prov = mir_run["provenance"]
    assert prov["total_reports"] == 103
    assert prov["distinct_origins"] == 1
    assert prov["qualifying_observations"] == 0
    assert len(prov["mirror_groups"]["OBS-001"]) == 103
    assert len(prov["origin_details"]) == 1
    assert prov["origin_details"][0]["report_count"] == 103
    assert prov["origin_details"][0]["qualifying"] is False

    # Support did not change: Riverside remains unresolved
    riverside = next(r for r in mir_run["routes"] if r["id"] == "riverside")
    assert riverside["eligible"] is False
    assert all(c["status"] == "unresolved" for c in riverside["conditions"])

    # Execute: route choice and partner selection are unchanged (Scout -> Central 08:28)
    final_run = client.post(f"/api/runs/{run_id}/execute").json()
    assert final_run["status"] == "recommended"
    assert final_run["recommendation"]["route_id"] == "central"
    assert final_run["recommendation"]["predicted_eta"] == "08:28"
    assert len(final_run["obligations"]) == 1
    assert final_run["obligations"][0]["provider_id"] == "scout"


def test_ae4_distinct_current_observation_identical_wording_and_binding_restriction() -> None:
    """AE4: Adding a distinct current observation with identical wording yields
    104 reports, 2 origins, and 1 qualifying observation while binding restrictions persist.
    """
    client = make_client()

    run_id = client.post("/api/runs", json={"scenario_id": "reference_morning"}).json()["run_id"]

    # 3 -> 103 stale mirrors
    mir_run = client.post(f"/api/runs/{run_id}/provenance/mirrors", json={"count": 100}).json()
    assert mir_run["provenance"]["total_reports"] == 103
    assert mir_run["provenance"]["distinct_origins"] == 1
    assert mir_run["provenance"]["qualifying_observations"] == 0
    original_wording = mir_run["reports"][0]["text"]

    # +1 distinct current observation with identical wording -> 104 reports, 2 origins, 1 qualifying
    dist_resp = client.post(f"/api/runs/{run_id}/provenance/distinct-observation", json={})
    assert dist_resp.status_code == 200
    dist_run = dist_resp.json()

    prov = dist_run["provenance"]
    assert prov["total_reports"] == 104
    assert prov["distinct_origins"] == 2
    assert prov["qualifying_observations"] == 1

    added_obs = dist_run["observations"][-1]
    assert added_obs["text"] == original_wording
    assert added_obs["origin_id"] != "OBS-001"

    # Physical condition on Riverside is now supported by the distinct current observation
    riverside = next(r for r in dist_run["routes"] if r["id"] == "riverside")
    phys_cond = next(c for c in riverside["conditions"] if c["id"] == "cond_riv_phys")
    assert phys_cond["status"] == "supported"

    # Apply binding 08:06 bus restriction -> persists despite fresh physical observation
    restr_resp = client.post(
        f"/api/runs/{run_id}/corrections",
        json={
            "observation": {
                "id": "OBS-RESTR-AE4",
                "source_agent_id": "civic",
                "segment": "riverside_bridge",
                "direction": "eastbound",
                "kind": "bus_authorization",
                "status": "restricted",
                "observed_at": "07:52",
                "expires_at": "08:06",
                "vehicle_classes": ["bus"],
                "text": "Binding bus restriction on Riverside Bridge eastbound through 08:06.",
                "origin_id": "OBS-RESTR-AE4",
                "authoritative": True,
            },
            "reason": "Binding restriction overlaps Riverside crossing window (08:05–08:08).",
        },
    )
    assert restr_resp.status_code == 200
    restr_run = restr_resp.json()
    riverside_after = next(r for r in restr_run["routes"] if r["id"] == "riverside")
    auth_cond = next(c for c in riverside_after["conditions"] if c["id"] == "cond_riv_auth")
    assert auth_cond["status"] == "ruled_out"
    assert riverside_after["eligible"] is False

    # Executing still falls back to Central (08:28); binding restriction persisted
    final_run = client.post(f"/api/runs/{run_id}/execute").json()
    assert final_run["status"] == "recommended"
    assert final_run["recommendation"]["route_id"] == "central"


def test_ae5_missing_and_cyclic_ancestry_add_zero_corroboration() -> None:
    """AE5: Missing or cyclic ancestry adds zero corroboration and zero qualifying observations."""
    client = make_client()

    run_id = client.post("/api/runs", json={"scenario_id": "reference_morning"}).json()["run_id"]

    # Inject missing ancestry (report + fresh clear observation with no origin_id)
    miss_resp = client.post(
        f"/api/runs/{run_id}/provenance/broken-ancestry",
        json={"mode": "missing"},
    )
    assert miss_resp.status_code == 200
    miss_run = miss_resp.json()
    assert miss_run["provenance"]["distinct_origins"] == 1
    assert miss_run["provenance"]["qualifying_observations"] == 0
    assert len(miss_run["provenance"]["cyclic_or_missing_reports"]) == 1
    assert len(miss_run["provenance"]["cyclic_or_missing_observations"]) == 1

    riverside = next(r for r in miss_run["routes"] if r["id"] == "riverside")
    assert all(c["status"] == "unresolved" for c in riverside["conditions"])

    # Inject cyclic ancestry (2-report cycle + 2-observation cycle claiming clear)
    cyc_resp = client.post(
        f"/api/runs/{run_id}/provenance/broken-ancestry",
        json={"mode": "cycle"},
    )
    assert cyc_resp.status_code == 200
    cyc_run = cyc_resp.json()
    assert cyc_run["provenance"]["distinct_origins"] == 1
    assert cyc_run["provenance"]["qualifying_observations"] == 0
    assert len(cyc_run["provenance"]["cyclic_or_missing_reports"]) == 3
    assert len(cyc_run["provenance"]["cyclic_or_missing_observations"]) == 3

    riverside_after = next(r for r in cyc_run["routes"] if r["id"] == "riverside")
    assert all(c["status"] == "unresolved" for c in riverside_after["conditions"])

    # Executing still recruits Scout and recommends Central (08:28)
    final_run = client.post(f"/api/runs/{run_id}/execute").json()
    assert final_run["status"] == "recommended"
    assert final_run["recommendation"]["route_id"] == "central"
    assert final_run["obligations"][0]["provider_id"] == "scout"


def test_ae5_concealed_common_error_passes_policy_and_fails_factual_evaluation() -> None:
    """AE5: Hidden evaluator ground truth stays invisible to agents during execution;
    concealed common error can pass policy compliance while failing factual evaluation.
    """
    client = make_client()

    create_resp = client.post("/api/runs", json={"scenario_id": "concealed_common_error"})
    assert create_resp.status_code == 201
    initial_run = create_resp.json()
    run_id = initial_run["run_id"]

    # Hidden ground truth must NEVER appear in RunState
    serialized_initial = json.dumps(initial_run)
    assert "HIDDEN-TELEMETRY-FAULT" not in serialized_initial
    assert "true_route_passable" not in serialized_initial
    assert "hidden_ground_truth" not in serialized_initial

    # Pre-execution evaluation does not reveal hidden ground truth
    pre_eval = client.get(f"/api/runs/{run_id}/evaluation").json()
    assert pre_eval["terminal"] is False
    assert pre_eval["factually_correct"] is None
    assert pre_eval["hidden_ground_truth_revealed"] == {}

    # Execute: declared policy sees two distinct fresh authoritative Riverside origins -> recommends Riverside
    final_run = client.post(f"/api/runs/{run_id}/execute").json()
    assert final_run["status"] == "recommended"
    assert final_run["recommendation"]["route_id"] == "riverside"
    assert final_run["recommendation"]["predicted_eta"] == "08:12"

    # Hidden ground truth still absent from RunState
    serialized_final = json.dumps(final_run)
    assert "HIDDEN-TELEMETRY-FAULT" not in serialized_final
    assert "true_route_passable" not in serialized_final

    # Post-hoc evaluation separates policy compliance (True) from factual correctness (False)
    eval_resp = client.get(f"/api/runs/{run_id}/evaluation")
    assert eval_resp.status_code == 200
    report = eval_resp.json()
    assert report["terminal"] is True
    assert report["policy_compliant"] is True
    assert report["factually_correct"] is False
    assert report["concealed_common_error"] is True
    assert report["hidden_ground_truth_revealed"]["true_route_passable"]["riverside"] is False
    assert report["hidden_ground_truth_revealed"]["shared_hidden_root"] == "HIDDEN-TELEMETRY-FAULT-01"
