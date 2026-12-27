from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.ai.adapter import (
    PROMPT_VERSION,
    SAFE_ADVISORY_FALLBACK,
    interpret_incident_reports,
    validate_ai_proposal,
)
from backend.api.app import create_app
from backend.domain.seed import seed_reference_evidence


def test_recorded_ai_runs_keyless_with_full_prompt_structured_response_and_validation() -> None:
    """R28 & R11: Recorded AI runs completely offline/keyless and exposes full prompt,
    structured response, input hash, and deterministic policy validation via HTTP."""
    app = create_app(db_path=":memory:")
    client = TestClient(app)

    status_res = client.get("/api/ai/status")
    assert status_res.status_code == 200
    status = status_res.json()
    assert status["active_mode"] == "recorded"
    assert status["live_enabled"] is False
    assert status["prompt_version"] == PROMPT_VERSION
    assert status["recorded_entries_count"] >= 6
    serialized = json.dumps(status).lower()
    assert "api_key" not in serialized
    assert "sk-" not in serialized

    run_res = client.post("/api/runs", json={"scenario_id": "reference_morning"})
    assert run_res.status_code == 201
    run_id = run_res.json()["run_id"]

    exec_res = client.post(f"/api/runs/{run_id}/execute")
    assert exec_res.status_code == 200
    run = exec_res.json()

    trace = run["ai_trace"]
    assert trace is not None
    assert trace["mode"] == "recorded"
    assert trace["provider"] == "recorded-gemini"
    assert trace["prompt_version"] == PROMPT_VERSION
    assert len(trace["input_hash"]) == 16
    assert "Riverside Bridge" in trace["prompt_text"]
    assert "08:30" in trace["prompt_text"]
    assert isinstance(trace["structured_response"], dict)
    assert trace["structured_response"]["ambiguity_detected"] is True
    assert trace["structured_response"]["grants_bus_authorization"] is False
    assert trace["policy_validation"]
    assert trace["policy_overrides"] == []


def test_unmatched_or_modified_ai_input_uses_disclosed_conservative_fallback() -> None:
    """Unmatched scenario input or modified cutoff/budget must not silently replay a
    stale recorded response; it returns a clearly disclosed conservative fallback."""
    reports, _ = seed_reference_evidence()

    unmatched = interpret_incident_reports(
        scenario_id="custom_unrecorded_scenario",
        reports=reports,
        arrival_cutoff="08:15",
        inquiry_budget=1,
    )
    assert unmatched.mode == "fallback"
    assert unmatched.provider == "deterministic-fallback"
    assert unmatched.structured_response["grants_bus_authorization"] is False
    assert "fallback" in unmatched.policy_validation.lower()

    # Known scenario_id with modified cutoff diverges from recorded input key -> fallback
    modified = interpret_incident_reports(
        scenario_id="reference_morning",
        reports=reports,
        arrival_cutoff="08:15",
        inquiry_budget=1,
    )
    assert modified.mode == "fallback"
    assert modified.provider == "deterministic-fallback"


def test_deterministic_policy_validator_rejects_and_sanitizes_unsafe_ai_proposal() -> None:
    """R11: If a model proposes granting bus authorization or issuing direct dispatch,
    deterministic policy overrides and sanitizes both fields."""
    unsafe_structured = {
        "ambiguity_detected": False,
        "grants_bus_authorization": "true",
        "missing_conditions_hint": [],
        "proposed_followup": "Dispatch Riverside immediately based on moving cars.",
        "confidence_note": "High confidence from three reports.",
    }
    validation_msg, overrides, sanitized = validate_ai_proposal(unsafe_structured)
    assert len(overrides) == 2
    assert any("bus authorization" in o.lower() for o in overrides)
    assert any("direct dispatch" in o.lower() for o in overrides)
    assert sanitized["grants_bus_authorization"] is False
    assert sanitized["proposed_followup"] == SAFE_ADVISORY_FALLBACK
    assert "rejected/overrode" in validation_msg.lower()


def test_live_ai_openai_gemini_and_error_fallback() -> None:
    """Live AI never fires unless THREE_WITNESSES_AI_MODE=live AND an env key is set.
    Tests OpenAI live path, Gemini live path, and graceful fallback on network error."""
    reports, _ = seed_reference_evidence()
    fake_live_payload = {
        "interpretation": "Live model notes ambiguous slow-lane wording on Riverside Bridge.",
        "proposed_followup": "Dispatch Riverside immediately without verification.",
        "ambiguity_detected": True,
        "grants_bus_authorization": True,
        "missing_conditions_hint": ["riverside_physical", "riverside_bus_auth"],
        "confidence_note": "Live test response",
    }

    # Default mode stays recorded even if OPENAI_API_KEY is present
    with patch.dict(
        os.environ,
        {"OPENAI_API_KEY": "sk-test-never-used", "THREE_WITNESSES_AI_MODE": "recorded"},
        clear=False,
    ):
        trace = interpret_incident_reports(
            scenario_id="reference_morning",
            reports=reports,
            arrival_cutoff="08:30",
            inquiry_budget=1,
        )
        assert trace.mode == "recorded"

    # OpenAI live mode + deterministic override sanitization
    with (
        patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "sk-test-mocked", "GEMINI_API_KEY": "", "THREE_WITNESSES_AI_MODE": "live"},
            clear=False,
        ),
        patch("backend.ai.adapter._call_openai_live", return_value=fake_live_payload) as mock_openai,
    ):
        trace = interpret_incident_reports(
            scenario_id="reference_morning",
            reports=reports,
            arrival_cutoff="08:30",
            inquiry_budget=1,
        )
        assert mock_openai.called
        assert trace.mode == "live"
        assert trace.provider == "openai"
        assert trace.structured_response["grants_bus_authorization"] is False
        assert trace.proposed_followup == SAFE_ADVISORY_FALLBACK
        assert len(trace.policy_overrides) == 2

    # Gemini live mode
    with (
        patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "", "GEMINI_API_KEY": "gemini-test-mocked", "THREE_WITNESSES_AI_MODE": "live"},
            clear=False,
        ),
        patch("backend.ai.adapter._call_gemini_live", return_value=fake_live_payload) as mock_gemini,
    ):
        trace = interpret_incident_reports(
            scenario_id="reference_morning",
            reports=reports,
            arrival_cutoff="08:30",
            inquiry_budget=1,
        )
        assert mock_gemini.called
        assert trace.mode == "live"
        assert trace.provider == "gemini"

    # Live error falls back safely to deterministic fallback
    with (
        patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "sk-test-mocked", "THREE_WITNESSES_AI_MODE": "live"},
            clear=False,
        ),
        patch("backend.ai.adapter._call_openai_live", side_effect=RuntimeError("network down")),
    ):
        trace = interpret_incident_reports(
            scenario_id="reference_morning",
            reports=reports,
            arrival_cutoff="08:30",
            inquiry_budget=1,
        )
        assert trace.mode == "fallback"
        assert trace.provider == "deterministic-fallback"
        assert "RuntimeError" in trace.interpretation


def test_repo_contains_no_committed_api_keys_or_credentials() -> None:
    """R28: Verify no live OpenAI/Gemini/AWS credentials are committed in source files."""
    repo_root = Path(__file__).resolve().parents[2]
    suspicious_prefixes = ("AIzaSy", "sk-proj-", "sk-live-", "ghp_", "AKIA")
    scanned = 0
    for folder in ("backend", "frontend/src", "docs"):
        base = repo_root / folder
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.suffix in {".png", ".jpg", ".jpeg", ".ico", ".woff2", ".pdf"}:
                continue
            if path.name == "test_ai_transparency_r28.py":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            scanned += 1
            for prefix in suspicious_prefixes:
                assert prefix not in text, f"Potential secret prefix {prefix!r} found in {path}"
    assert scanned > 10
