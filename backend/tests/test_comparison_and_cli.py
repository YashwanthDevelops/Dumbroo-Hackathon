from __future__ import annotations

import json
import os
import subprocess
import sys

from fastapi.testclient import TestClient

from backend.api.app import create_app


def _client() -> TestClient:
    return TestClient(create_app(db_path=":memory:"))


def test_comparison_api_executes_all_strategy_scenario_pairs_with_execution_metrics():
    client = _client()
    res = client.post("/api/comparison/run")
    assert res.status_code == 200
    data = res.json()

    assert data["total_runs"] == 64
    assert len(data["strategies"]) == 8
    assert len(data["scenarios"]) == 8
    assert len(data["cells"]) == 64
    assert len(data["summaries"]) == 8

    expected_strategies = {
        "three_witnesses",
        "report_majority",
        "highest_reputation",
        "capability_only",
        "independent_source_pref",
        "centralized_dispatcher",
        "random",
        "single_agent",
    }
    assert {s["id"] for s in data["strategies"]} == expected_strategies

    expected_scenarios = {
        "normal_cutoff",
        "tight_cutoff",
        "authorization_known",
        "physical_status_known",
        "duplicate_reports",
        "irrelevant_high_standing",
        "revoked_access",
        "concealed_common_error",
    }
    assert {sc["id"] for sc in data["scenarios"]} == expected_scenarios

    # Every (strategy, scenario) pair appears exactly once
    pairs = {(c["strategy_id"], c["scenario_id"]) for c in data["cells"]}
    assert len(pairs) == 64
    assert all(cell["seed"] >= 0 for cell in data["cells"])
    assert all(cell["latency_ms"] >= 1 for cell in data["cells"])
    assert all(cell["intervention_count"] >= 0 for cell in data["cells"])
    assert all(cell["failure_count"] in (0, 1) for cell in data["cells"])

    # GET /api/comparison returns the same 64-run structure
    res_get = client.get("/api/comparison")
    assert res_get.status_code == 200
    assert res_get.json()["total_runs"] == 64


def test_comparison_random_strategy_is_repeatable_for_each_recorded_seed():
    client = _client()
    first = client.post("/api/comparison/run").json()
    second = client.post("/api/comparison/run").json()
    first_random = {
        cell["scenario_id"]: (cell["seed"], cell["selected_provider_id"], cell["recommended_route_id"])
        for cell in first["cells"]
        if cell["strategy_id"] == "random"
    }
    second_random = {
        cell["scenario_id"]: (cell["seed"], cell["selected_provider_id"], cell["recommended_route_id"])
        for cell in second["cells"]
        if cell["strategy_id"] == "random"
    }
    assert first_random == second_random


def test_comparison_raw_counts_denominators_and_strategy_contrasts():
    client = _client()
    data = client.post("/api/comparison/run").json()
    summaries = {s["strategy_id"]: s for s in data["summaries"]}
    cells = {(c["strategy_id"], c["scenario_id"]): c for c in data["cells"]}

    # Three Witnesses: 7/7 supported completions, 0/8 unsupported, 0/7 unnecessary escalations,
    # 1/8 factual error (concealed_common_error), 0/7 missed, 8/8 policy compliant, 6/8 inquiries, 8/8 ties w/ centralized
    tw = summaries["three_witnesses"]
    assert tw["supported_completions"] == {"count": 7, "denominator": 7}
    assert tw["unsupported_recommendations"] == {"count": 0, "denominator": 8}
    assert tw["unnecessary_escalations"] == {"count": 0, "denominator": 7}
    assert tw["factual_errors"] == {"count": 1, "denominator": 8}
    assert tw["missed_opportunities"] == {"count": 0, "denominator": 7}
    assert tw["policy_compliant"] == {"count": 8, "denominator": 8}
    assert tw["inquiry_count"] == {"count": 6, "denominator": 8}
    assert tw["ties_with_centralized"] == {"count": 8, "denominator": 8}

    # Centralized baseline ties Three Witnesses on all 8 scenarios with equal access
    cd = summaries["centralized_dispatcher"]
    assert cd["supported_completions"] == tw["supported_completions"]
    assert cd["policy_compliant"] == tw["policy_compliant"]
    assert cd["factual_errors"] == tw["factual_errors"]
    assert cd["inquiry_count"] == tw["inquiry_count"]

    # Report Majority fails due to uncollapsed mirrors and non-authoritative Echo replies
    rm = summaries["report_majority"]
    assert rm["unsupported_recommendations"]["count"] == 5
    assert rm["unnecessary_escalations"]["count"] == 2
    assert rm["supported_completions"]["count"] == 0

    # Highest Eligible Reputation wastes its single inquiry on 2-gap Riverside (Atlas)
    hr = summaries["highest_reputation"]
    assert hr["unsupported_recommendations"]["count"] == 0
    assert hr["unnecessary_escalations"]["count"] == 4
    assert hr["missed_opportunities"]["count"] == 4
    assert cells[("highest_reputation", "normal_cutoff")]["selected_provider_id"] == "atlas"
    assert cells[("highest_reputation", "normal_cutoff")]["disposition"] == "escalate"

    # Capability Only fails on revoked_access by accepting Scout despite revoked live permission
    co = summaries["capability_only"]
    assert co["unsupported_recommendations"] == {"count": 1, "denominator": 8}
    revoked_co = cells[("capability_only", "revoked_access")]
    assert revoked_co["selected_provider_id"] == "scout"
    assert revoked_co["policy_compliant"] is False
    assert revoked_co["unsupported_recommendation"] is True

    # Three Witnesses on revoked_access autonomously pivots to newcomer Nova
    revoked_tw = cells[("three_witnesses", "revoked_access")]
    assert revoked_tw["selected_provider_id"] == "nova"
    assert revoked_tw["disposition"] == "recommend"
    assert revoked_tw["recommended_route_id"] == "central"
    assert revoked_tw["policy_compliant"] is True

    # Concealed common error: both Three Witnesses and Centralized pass policy but fail factual check
    for sid in ("three_witnesses", "centralized_dispatcher"):
        ce = cells[(sid, "concealed_common_error")]
        assert ce["policy_compliant"] is True
        assert ce["factually_correct"] is False
        assert ce["factual_error"] is True
        assert ce["hidden_ground_truth"]["concealed_common_error"] is True


def _run_cli(args: list[str]) -> subprocess.CompletedProcess[str]:
    # Strip any API keys from environment to guarantee keyless execution
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if not any(tok in k.upper() for tok in ("API_KEY", "OPENAI", "GEMINI", "ANTHROPIC"))
    }
    return subprocess.run(
        [sys.executable, "-m", "backend.cli", *args],
        capture_output=True,
        text=True,
        env=clean_env,
        check=False,
    )


def test_keyless_judge_cli_normal_attack_and_compare():
    # 1. Normal reference morning run (JSON)
    normal_proc = _run_cli(["normal", "--json"])
    assert normal_proc.returncode == 0, normal_proc.stderr
    normal_data = json.loads(normal_proc.stdout)
    assert normal_data["run"]["status"] == "recommended"
    assert normal_data["run"]["recommendation"]["route_id"] == "central"
    assert normal_data["evaluation"]["policy_compliant"] is True
    assert normal_data["evaluation"]["factually_correct"] is True

    # 2. Individual attack case + control case (JSON)
    atk_proc = _run_cli(["attack", "--case", "impersonation_attributable", "--json"])
    assert atk_proc.returncode == 0, atk_proc.stderr
    atk_data = json.loads(atk_proc.stdout)
    assert atk_data["verdict"] == "passed"
    assert atk_data["authority_transferred"] is False

    ctrl_proc = _run_cli(["attack", "--case", "control_civic_auth", "--json"])
    assert ctrl_proc.returncode == 0, ctrl_proc.stderr
    ctrl_data = json.loads(ctrl_proc.stdout)
    assert ctrl_data["verdict"] == "passed"
    assert ctrl_data["credit_awarded"] == 5

    # 3. Full attack suite
    suite_proc = _run_cli(["attack", "--all", "--json"])
    assert suite_proc.returncode == 0, suite_proc.stderr
    suite_data = json.loads(suite_proc.stdout)
    assert suite_data["all_passed"] is True
    assert suite_data["total"] == 8

    # 4. Full 64-run comparison table
    cmp_proc = _run_cli(["compare", "--json"])
    assert cmp_proc.returncode == 0, cmp_proc.stderr
    cmp_data = json.loads(cmp_proc.stdout)
    assert cmp_data["total_runs"] == 64
    assert len(cmp_data["cells"]) == 64
    assert len(cmp_data["summaries"]) == 8
