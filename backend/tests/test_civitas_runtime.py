from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.civitas.providers import ProviderError, ProviderJSONResult
from backend.cli import main as cli_main


def test_model_discovery_reports_ollama_and_optional_providers_without_secrets(
    tmp_path: Path,
) -> None:
    fake_key = "sk-never-leak-runtime-12345"
    client = TestClient(create_app(db_path=str(tmp_path / "rt.db")))
    with patch.dict(
        os.environ,
        {"OPENAI_API_KEY": fake_key, "GEMINI_API_KEY": ""},
        clear=False,
    ):
        res = client.get("/api/civitas/runtime/models?probe_timeout=1.5")
    assert res.status_code == 200
    body = res.json()
    assert fake_key not in json.dumps(body)
    by_prov = {p["provider"]: p for p in body["optional_providers"]}
    assert by_prov["keyless"]["configured"] is True
    assert by_prov["openai"]["configured"] is True
    assert by_prov["gemini"]["configured"] is False


def test_keyless_computational_tools_work_offline_and_abstain_when_missing(
    tmp_path: Path,
) -> None:
    client = TestClient(create_app(db_path=str(tmp_path / "offline.db")))

    # CSV inspection
    res_csv = client.post(
        "/api/civitas/runtime/runs",
        json={
            "workspace_id": "ws_fictional_education",
            "execution_mode": "computational",
            "provider": "keyless",
            "objective": "Inspect fictional attendance CSV rows for missing values.",
            "preferred_tool": "csv_inspect",
            "fictional_input": {
                "rows": [
                    {"campus": "Willow", "pct": 94.0},
                    {"campus": "Willow", "pct": ""},
                    {"campus": "Oakridge", "pct": 82.0},
                ]
            },
        },
    )
    assert res_csv.status_code == 201
    csv_rec = res_csv.json()
    assert csv_rec["status"] == "completed"
    assert csv_rec["actual_model"] == "keyless-deterministic"
    assert csv_rec["computed_result"]["row_count"] == 3
    assert csv_rec["computed_result"]["total_missing_cells"] == 1
    assert csv_rec["recorded_fallback_used"] is False
    assert set(csv_rec["distinct_contexts"].keys()) == {
        "cognitive",
        "computational",
        "tool_sandbox",
    }

    # Route computation with closure
    res_route = client.post(
        "/api/civitas/runtime/runs",
        json={
            "workspace_id": "ws_fictional_education",
            "execution_mode": "computational",
            "provider": "keyless",
            "objective": "Compute shortest route avoiding Riverside Bridge.",
            "preferred_tool": "route_compute",
            "fictional_input": {
                "start": "Depot",
                "goal": "School",
                "closed_edges": ["Riverside Bridge"],
                "departure_minute": 480,
                "cutoff_minute": 510,
            },
        },
    )
    assert res_route.status_code == 201
    route_rec = res_route.json()
    assert route_rec["status"] == "completed"
    assert route_rec["computed_result"]["reachable"] is True
    assert route_rec["computed_result"]["path"] == [
        "Depot",
        "Oakridge",
        "CentralStop",
        "School",
    ]
    assert route_rec["computed_result"]["total_minutes"] == 28
    assert route_rec["computed_result"]["meets_cutoff"] is True

    # Evidence verify catches mismatch
    res_ver = client.post(
        "/api/civitas/runtime/runs",
        json={
            "execution_mode": "computational",
            "provider": "keyless",
            "objective": "Verify claimed seat total of 120.",
            "preferred_tool": "evidence_verify",
            "fictional_input": {
                "rows": [{"seats": 40}, {"seats": 35}, {"seats": 30}],
                "column": "seats",
                "operation": "sum",
                "claimed_value": 120,
            },
        },
    )
    assert res_ver.status_code == 201
    assert res_ver.json()["computed_result"]["verified"] is False
    assert res_ver.json()["computed_result"]["recomputed_value"] == 105.0
    assert res_ver.json()["computed_result"]["delta"] == -15.0

    # Safe arithmetic math_compute
    res_math = client.post(
        "/api/civitas/runtime/runs",
        json={
            "execution_mode": "computational",
            "provider": "keyless",
            "objective": "Calculate bus shortfall.",
            "preferred_tool": "math_compute",
            "fictional_input": {"expression": "(120 - 105) / 120 * 100"},
        },
    )
    assert res_math.status_code == 201
    assert res_math.json()["computed_result"]["result"] == 12.5

    # Explicit abstention when no matching tool/input exists
    res_abs = client.post(
        "/api/civitas/runtime/runs",
        json={
            "execution_mode": "computational",
            "provider": "keyless",
            "objective": "Tell me tomorrow's weather on Mars.",
            "fictional_input": {},
        },
    )
    assert res_abs.status_code == 201
    assert res_abs.json()["status"] == "abstained"
    assert res_abs.json()["abstention_reason"]


def test_agent_permission_denial_blocks_unauthorized_tool(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=str(tmp_path / "perm.db")))
    created = client.post(
        "/api/civitas/agents",
        json={
            "workspace_id": "ws_empty",
            "agent_owner": "tester",
            "handle": "csv-only-bot",
            "display_name": "CSV Only",
            "approved_tools": ["csv_inspect"],
        },
    )
    assert created.status_code == 201
    agent_id = created.json()["agent_id"]

    # Attempt route_compute despite agent only having csv_inspect
    res = client.post(
        "/api/civitas/runtime/runs",
        json={
            "workspace_id": "ws_empty",
            "agent_id": agent_id,
            "execution_mode": "computational",
            "provider": "keyless",
            "objective": "Compute route from Depot to School.",
            "preferred_tool": "route_compute",
            "allowed_tools": ["csv_inspect", "route_compute"],
            "fictional_input": {"start": "Depot", "goal": "School"},
        },
    )
    assert res.status_code == 201
    rec = res.json()
    assert rec["status"] == "permission_denied"
    assert rec["error_code"] == "permission_denied"
    assert rec["tool_receipts"][0]["authorized"] is False
    assert rec["tool_receipts"][0]["status"] == "denied"


def test_hybrid_execution_selects_tool_runs_it_and_replays_read_only(
    tmp_path: Path,
) -> None:
    client = TestClient(create_app(db_path=str(tmp_path / "hybrid.db")))
    calls: list[str] = []

    def fake_provider(**kwargs):
        calls.append(kwargs["system_prompt"][:25])
        if len(calls) == 1:
            return ProviderJSONResult(
                provider="ollama",
                actual_model="test-local-9b",
                raw_content='{"action":"call_tool","tool_name":"provenance_trace","arguments":{},"reason":"Collapse duplicate mirrors"}',
                parsed={
                    "action": "call_tool",
                    "tool_name": "provenance_trace",
                    "arguments": {},
                    "reason": "Collapse duplicate mirrors",
                },
                latency_ms=42.5,
                prompt_tokens=30,
                completion_tokens=22,
                total_tokens=52,
            )
        return ProviderJSONResult(
            provider="ollama",
            actual_model="test-local-9b",
            raw_content='{"action":"answer","final_answer":"3 reports collapse to 1 distinct origin (OBS-1).","reason":"Grounded in tool observation"}',
            parsed={
                "action": "answer",
                "final_answer": "3 reports collapse to 1 distinct origin (OBS-1).",
                "reason": "Grounded in tool observation",
            },
            latency_ms=31.0,
            prompt_tokens=50,
            completion_tokens=18,
            total_tokens=68,
        )

    with patch("backend.civitas.runtime.call_provider_json", side_effect=fake_provider):
        res = client.post(
            "/api/civitas/runtime/runs",
            json={
                "workspace_id": "ws_fictional_education",
                "execution_mode": "hybrid",
                "provider": "ollama",
                "model": "test-local-9b",
                "objective": "Count distinct origins across these 3 fictional reports.",
                "fictional_input": {
                    "reports": [
                        {"id": "R1", "origin_id": "OBS-1", "text": "Bridge slow"},
                        {"id": "R2", "origin_id": "OBS-1", "text": "Mirror 1"},
                        {"id": "R3", "origin_id": "OBS-1", "text": "Mirror 2"},
                    ]
                },
            },
        )
    assert res.status_code == 201
    rec = res.json()
    assert rec["status"] == "completed"
    assert rec["actual_model"] == "test-local-9b"
    assert rec["recorded_fallback_used"] is False
    assert rec["computed_result"]["distinct_origins"] == 1
    assert rec["computed_result"]["collapsed_mirrors"] == 2
    assert rec["usage"]["measured"] is True
    assert rec["usage"]["total_tokens"] == 120
    assert len(rec["tool_receipts"]) == 1
    assert rec["tool_receipts"][0]["status"] == "executed"
    assert len(calls) == 2

    # Replay MUST be read-only (zero extra model calls)
    rep = client.get(f"/api/civitas/runtime/runs/{rec['run_id']}/replay")
    assert rep.status_code == 200
    assert rep.json()["is_replay"] is True
    assert len(calls) == 2


def test_malformed_output_timeout_and_unavailable_fail_honestly(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=str(tmp_path / "faults.db")))

    # Malformed JSON retries up to max_retries then fails honestly
    r_mal = client.post(
        "/api/civitas/runtime/runs",
        json={
            "execution_mode": "hybrid",
            "provider": "ollama",
            "objective": "Test malformed output handling.",
            "max_retries": 2,
            "inject_fault": "malformed_json",
        },
    )
    assert r_mal.status_code == 201
    mal = r_mal.json()
    assert mal["status"] == "failed"
    assert mal["error_code"] == "malformed_output"
    assert mal["bounds"]["retries_used"] == 2
    assert mal["recorded_fallback_used"] is False

    # Timeout
    r_to = client.post(
        "/api/civitas/runtime/runs",
        json={
            "execution_mode": "cognitive",
            "provider": "ollama",
            "objective": "Test timeout handling.",
            "timeout_seconds": 2.0,
            "inject_fault": "timeout",
        },
    )
    assert r_to.status_code == 201
    assert r_to.json()["status"] == "timed_out"
    assert r_to.json()["recorded_fallback_used"] is False

    # Unavailable model
    r_un = client.post(
        "/api/civitas/runtime/runs",
        json={
            "execution_mode": "hybrid",
            "provider": "ollama",
            "model": "does-not-exist:99b",
            "objective": "Test unavailable model handling.",
            "inject_fault": "unavailable",
        },
    )
    assert r_un.status_code == 201
    assert r_un.json()["status"] == "failed"
    assert r_un.json()["error_code"] == "model_unavailable"
    assert r_un.json()["recorded_fallback_used"] is False


def test_cognitive_mode_abstains_when_model_requests_tool(tmp_path: Path) -> None:
    client = TestClient(create_app(db_path=str(tmp_path / "cog.db")))

    def fake_tool_request(**kwargs):
        return ProviderJSONResult(
            provider="ollama",
            actual_model="test-local-9b",
            raw_content='{"action":"call_tool","tool_name":"csv_inspect"}',
            parsed={"action": "call_tool", "tool_name": "csv_inspect"},
            latency_ms=10.0,
        )

    with patch("backend.civitas.runtime.call_provider_json", side_effect=fake_tool_request):
        res = client.post(
            "/api/civitas/runtime/runs",
            json={
                "execution_mode": "cognitive",
                "provider": "ollama",
                "objective": "Inspect CSV rows.",
            },
        )
    assert res.status_code == 201
    assert res.json()["status"] == "abstained"
    assert "Cognitive-only" in (res.json()["abstention_reason"] or "")


def test_cli_models_and_playground_keyless(tmp_path: Path, capsys) -> None:
    code_models = cli_main(["models", "--json"])
    assert code_models == 0
    out_m = json.loads(capsys.readouterr().out)
    assert "optional_providers" in out_m

    code_pg = cli_main(
        [
            "playground",
            "--mode",
            "computational",
            "--provider",
            "keyless",
            "--tool",
            "math_compute",
            "--objective",
            "Compute sum of fictional attendance.",
            "--input-json",
            json.dumps({"values": [90, 80, 100]}),
            "--db",
            str(tmp_path / "cli.db"),
            "--json",
        ]
    )
    assert code_pg == 0
    out_pg = json.loads(capsys.readouterr().out)
    assert out_pg["status"] == "completed"
    assert out_pg["computed_result"]["mean"] == 90.0
