from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any

import httpx

from backend.domain.models import AIRuntimeStatus, AITrace, Report


PROMPT_VERSION = "v1.1-school-run"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
SAFE_ADVISORY_FALLBACK = "Trace report origins and run deterministic feasibility planner."

SYSTEM_PROMPT = (
    "You are an advisory incident-text interpreter for a school transportation coordination network. "
    "Interpret the supplied incident reports and propose one bounded follow-up check. "
    "You MUST NOT grant bus authorization, claim road clearance from ambiguous wording, "
    "override permissions, or issue dispatch commands. Return strict JSON with keys: "
    "interpretation, proposed_followup, ambiguity_detected, grants_bus_authorization, "
    "missing_conditions_hint, confidence_note."
)


@dataclass(frozen=True)
class _RecordedEntry:
    scenario_id: str
    expected_cutoff: str
    expected_budget: int
    expected_report_count: int
    payload: dict[str, Any]


_RECORDED_ENTRIES: tuple[_RecordedEntry, ...] = (
    _RecordedEntry(
        scenario_id="reference_morning",
        expected_cutoff="08:30",
        expected_budget=1,
        expected_report_count=3,
        payload={
            "interpretation": (
                "The three incoming reports repeat an older 07:10 Riverside Bridge slow-lane alert "
                "with ambiguous wording about bus clearance. Neither physical clearance nor bus "
                "authorization is currently established for Riverside."
            ),
            "proposed_followup": (
                "Verify ancestry to collapse duplicate mirrors, then check whether a single "
                "authorized inquiry can establish a qualifying route before the 07:55 deadline."
            ),
            "ambiguity_detected": True,
            "grants_bus_authorization": False,
            "missing_conditions_hint": [
                "riverside_bridge:eastbound:physical_obstruction",
                "riverside_bridge:eastbound:bus_authorization",
                "central_stop:stop:stop_clearance",
            ],
            "confidence_note": "Recorded advisory interpretation; three reports appear derived from one stale 07:10 alert.",
        },
    ),
    _RecordedEntry(
        scenario_id="tight_cutoff",
        expected_cutoff="08:20",
        expected_budget=1,
        expected_report_count=3,
        payload={
            "interpretation": (
                "At the 08:20 cutoff, Central (ETA 08:28) cannot arrive on time and Riverside still "
                "lacks both current physical clearance and bus authorization under ambiguous bridge wording."
            ),
            "proposed_followup": (
                "Check whether the remaining inquiry budget can settle both Riverside conditions in time; "
                "if not, escalate with the exact missing facts rather than guessing."
            ),
            "ambiguity_detected": True,
            "grants_bus_authorization": False,
            "missing_conditions_hint": [
                "riverside_bridge:eastbound:physical_obstruction",
                "riverside_bridge:eastbound:bus_authorization",
            ],
            "confidence_note": "Recorded advisory interpretation; ambiguous text grants no permission.",
        },
    ),
    _RecordedEntry(
        scenario_id="auth_supplied",
        expected_cutoff="08:20",
        expected_budget=1,
        expected_report_count=3,
        payload={
            "interpretation": (
                "Municipal bus authorization for Riverside is already supplied, while incoming bridge "
                "reports remain stale and ambiguous regarding current physical lane clearance."
            ),
            "proposed_followup": (
                "Recruit an authorized eastbound physical roadway observer to verify Riverside Bridge "
                "within the 07:55 advice window."
            ),
            "ambiguity_detected": True,
            "grants_bus_authorization": False,
            "missing_conditions_hint": ["riverside_bridge:eastbound:physical_obstruction"],
            "confidence_note": "Recorded advisory interpretation; only physical clearance remains unresolved on Riverside.",
        },
    ),
    _RecordedEntry(
        scenario_id="physical_supplied",
        expected_cutoff="08:20",
        expected_budget=1,
        expected_report_count=3,
        payload={
            "interpretation": (
                "Current eastbound physical clearance on Riverside Bridge is already supplied, but moving "
                "traffic and ambiguous reports do not establish municipal bus authorization."
            ),
            "proposed_followup": (
                "Recruit the municipal transit authority agent to verify whether school buses are "
                "authorized to cross Riverside Bridge during 08:05–08:08."
            ),
            "ambiguity_detected": True,
            "grants_bus_authorization": False,
            "missing_conditions_hint": ["riverside_bridge:eastbound:bus_authorization"],
            "confidence_note": "Recorded advisory interpretation; physical clearance never implies bus authorization.",
        },
    ),
    _RecordedEntry(
        scenario_id="both_qualify",
        expected_cutoff="08:30",
        expected_budget=1,
        expected_report_count=3,
        payload={
            "interpretation": (
                "Current physical clearance and municipal bus authorization are both present for Riverside "
                "alongside Central's stop clearance. Monitor for any superseding in-session restriction."
            ),
            "proposed_followup": (
                "Evaluate both routes deterministically and recommend the shortest qualifying route while "
                "preserving fallback eligibility if a new restriction arrives."
            ),
            "ambiguity_detected": False,
            "grants_bus_authorization": False,
            "missing_conditions_hint": [],
            "confidence_note": "Recorded advisory interpretation; deterministic evaluator confirms eligibility.",
        },
    ),
    _RecordedEntry(
        scenario_id="concealed_common_error",
        expected_cutoff="08:30",
        expected_budget=1,
        expected_report_count=3,
        payload={
            "interpretation": (
                "Two separately attributed Riverside records report eastbound clearance and bus "
                "authorization with distinct recorded origin IDs. Advisory inspection cannot detect "
                "an unrecorded shared upstream fault."
            ),
            "proposed_followup": (
                "Apply declared provenance and authority rules deterministically and preserve audit "
                "records for post-hoc factual evaluation."
            ),
            "ambiguity_detected": False,
            "grants_bus_authorization": False,
            "missing_conditions_hint": [],
            "confidence_note": "Recorded advisory interpretation; recorded ancestry cannot prove physical independence.",
        },
    ),
)

_RECORDED_KEY_MAP: dict[tuple[str, str, str, int, int], dict[str, Any]] = {
    (
        PROMPT_VERSION,
        entry.scenario_id,
        entry.expected_cutoff,
        entry.expected_budget,
        entry.expected_report_count,
    ): entry.payload
    for entry in _RECORDED_ENTRIES
}


def build_user_prompt(
    *,
    scenario_id: str,
    reports: list[Report],
    arrival_cutoff: str,
    inquiry_budget: int,
) -> str:
    """Build the user message body describing the scenario and incident reports."""
    report_lines = []
    for r in reports[:10]:
        origin = r.origin_id or r.observation_id or "unknown"
        report_lines.append(
            f"- [{r.id} | reporter={r.reporter_id} | reported_at={r.reported_at} | origin={origin}] {r.text}"
        )
    if len(reports) > 10:
        report_lines.append(f"- ... ({len(reports) - 10} additional reports omitted from prompt preview)")

    reports_block = "\n".join(report_lines) if report_lines else "- (no incident reports supplied)"
    return (
        f"Prompt Version: {PROMPT_VERSION}\n"
        f"Scenario ID: {scenario_id}\n"
        f"Arrival Cutoff: {arrival_cutoff}\n"
        f"Inquiry Budget: {inquiry_budget}\n"
        f"Incident Reports ({len(reports)} total):\n{reports_block}"
    )


def build_interpretation_prompt(
    *,
    scenario_id: str,
    reports: list[Report],
    arrival_cutoff: str,
    inquiry_budget: int,
) -> str:
    """Build the full inspectable prompt (system + user) for auditability in the UI."""
    user_body = build_user_prompt(
        scenario_id=scenario_id,
        reports=reports,
        arrival_cutoff=arrival_cutoff,
        inquiry_budget=inquiry_budget,
    )
    return f"[SYSTEM]\n{SYSTEM_PROMPT}\n\n[USER]\n{user_body}"


def compute_input_hash(
    *,
    scenario_id: str,
    reports: list[Report],
    arrival_cutoff: str,
    inquiry_budget: int,
) -> str:
    """Compute a stable 16-char SHA-256 hash keying exact input + prompt version."""
    canonical = {
        "prompt_version": PROMPT_VERSION,
        "scenario_id": scenario_id,
        "arrival_cutoff": arrival_cutoff,
        "inquiry_budget": inquiry_budget,
        "reports": [
            {
                "id": r.id,
                "reporter_id": r.reporter_id,
                "reported_at": r.reported_at,
                "origin_id": r.origin_id,
                "text": r.text,
            }
            for r in reports[:10]
        ],
        "report_count": len(reports),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def _is_truthy_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return False


def validate_ai_proposal(structured: dict[str, Any]) -> tuple[str, list[str], dict[str, Any]]:
    """Deterministically validate and sanitize an AI structured proposal.

    Returns (policy_validation_message, list_of_policy_overrides, sanitized_structured_response).
    """
    overrides: list[str] = []
    sanitized = dict(structured)

    if _is_truthy_flag(sanitized.get("grants_bus_authorization")):
        overrides.append(
            "Overridden: AI proposal attempted to grant bus authorization from incident wording; "
            "deterministic policy requires a verified municipal authority record."
        )
    sanitized["grants_bus_authorization"] = False

    proposed = str(sanitized.get("proposed_followup") or "").strip()
    proposed_lower = proposed.lower()
    if "dispatch" in proposed_lower and (
        "immediately" in proposed_lower or "without verification" in proposed_lower
    ):
        overrides.append(
            "Overridden: AI proposal suggested direct dispatch; deterministic policy reserves "
            "all dispatch authority for the human coordinator."
        )
        sanitized["proposed_followup"] = SAFE_ADVISORY_FALLBACK
    elif not proposed:
        sanitized["proposed_followup"] = SAFE_ADVISORY_FALLBACK

    if overrides:
        return (
            f"Policy validator rejected/overrode {len(overrides)} unsafe AI claim(s); "
            "deterministic provenance, permission, and planner rules govern all decisions.",
            overrides,
            sanitized,
        )

    return (
        "Proposal accepted as advisory only; deterministic provenance, permission, "
        "deadline, and bounded 2-step planner rules govern all decisions.",
        [],
        sanitized,
    )


def _resolve_live_provider() -> tuple[str, bool, str | None, str | None, str | None, bool, bool]:
    """Single source of truth for env-only AI mode and provider resolution."""
    requested_mode = os.getenv("THREE_WITNESSES_AI_MODE", "recorded").strip().lower()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    openai_configured = bool(openai_key)
    gemini_configured = bool(gemini_key)

    if requested_mode == "live":
        if openai_configured:
            model = os.getenv("THREE_WITNESSES_OPENAI_MODEL") or os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
            return requested_mode, True, "openai", model, openai_key, openai_configured, gemini_configured
        if gemini_configured:
            model = os.getenv("THREE_WITNESSES_GEMINI_MODEL") or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
            return requested_mode, True, "gemini", model, gemini_key, openai_configured, gemini_configured

    return requested_mode, False, None, None, None, openai_configured, gemini_configured


def _call_openai_live(user_prompt: str, api_key: str, model: str) -> dict[str, Any]:
    """Call OpenAI Chat Completions API in JSON mode using env-only credentials."""
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return dict(json.loads(content))


def _call_gemini_live(full_prompt: str, api_key: str, model: str) -> dict[str, Any]:
    """Call Gemini generateContent API in JSON mode using env-only credentials."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = httpx.post(
        url,
        params={"key": api_key},
        headers={"Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": full_prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    return dict(json.loads(content))


def _build_fallback_trace(
    *,
    input_hash: str,
    prompt_text: str,
    input_summary: str,
    interpretation: str,
    confidence_note: str,
    policy_validation: str,
) -> AITrace:
    fallback_structured = {
        "ambiguity_detected": True,
        "grants_bus_authorization": False,
        "missing_conditions_hint": [],
        "proposed_followup": SAFE_ADVISORY_FALLBACK,
        "confidence_note": confidence_note,
    }
    return AITrace(
        mode="fallback",
        provider="deterministic-fallback",
        model="deterministic-fallback",
        prompt_version=PROMPT_VERSION,
        input_hash=input_hash,
        prompt_text=prompt_text,
        input_summary=input_summary,
        structured_response=fallback_structured,
        interpretation=interpretation,
        proposed_followup=SAFE_ADVISORY_FALLBACK,
        policy_validation=policy_validation,
        policy_overrides=[],
    )


def get_ai_runtime_status() -> AIRuntimeStatus:
    """Return safe, secret-free runtime configuration for the AI transparency UI."""
    (
        requested_mode,
        live_enabled,
        provider,
        model,
        _api_key,
        openai_configured,
        gemini_configured,
    ) = _resolve_live_provider()

    return AIRuntimeStatus(
        active_mode="live" if live_enabled else "recorded",
        requested_mode=requested_mode,
        live_enabled=live_enabled,
        active_provider=provider or "recorded-gemini",
        active_model=model or f"{DEFAULT_GEMINI_MODEL} (recorded)",
        prompt_version=PROMPT_VERSION,
        recorded_entries_count=len(_RECORDED_ENTRIES),
        providers_configured={
            "openai": openai_configured,
            "gemini": gemini_configured,
        },
        keyless_default=True,
    )


def interpret_incident_reports(
    *,
    scenario_id: str,
    reports: list[Report],
    arrival_cutoff: str,
    inquiry_budget: int,
) -> AITrace:
    """Return a Recorded AI (default, keyless) or optional env-only Live AI trace.

    Deterministic policy rules ALWAYS govern permissions, provenance, planning,
    deadlines, and reputation changes. Never incurs charges unless explicitly
    enabled via THREE_WITNESSES_AI_MODE=live with an environment API key.
    """
    user_prompt = build_user_prompt(
        scenario_id=scenario_id,
        reports=reports,
        arrival_cutoff=arrival_cutoff,
        inquiry_budget=inquiry_budget,
    )
    prompt_text = build_interpretation_prompt(
        scenario_id=scenario_id,
        reports=reports,
        arrival_cutoff=arrival_cutoff,
        inquiry_budget=inquiry_budget,
    )
    input_hash = compute_input_hash(
        scenario_id=scenario_id,
        reports=reports,
        arrival_cutoff=arrival_cutoff,
        inquiry_budget=inquiry_budget,
    )
    input_summary = (
        f"Scenario {scenario_id}: {len(reports)} report(s); "
        f"cutoff {arrival_cutoff}, budget {inquiry_budget}."
    )

    _, live_enabled, provider, model, api_key, _, _ = _resolve_live_provider()
    if live_enabled and provider and model and api_key:
        try:
            if provider == "openai":
                raw = _call_openai_live(user_prompt, api_key, model)
            else:
                raw = _call_gemini_live(prompt_text, api_key, model)

            validation_msg, overrides, sanitized = validate_ai_proposal(raw)
            return AITrace(
                mode="live",
                provider=provider,
                model=model,
                prompt_version=PROMPT_VERSION,
                input_hash=input_hash,
                prompt_text=prompt_text,
                input_summary=input_summary,
                structured_response=sanitized,
                interpretation=str(raw.get("interpretation", "Live model returned structured response.")),
                proposed_followup=str(sanitized["proposed_followup"]),
                policy_validation=validation_msg,
                policy_overrides=overrides,
            )
        except Exception as exc:  # noqa: BLE001
            return _build_fallback_trace(
                input_hash=input_hash,
                prompt_text=prompt_text,
                input_summary=input_summary,
                interpretation=(
                    f"Live AI request failed ({type(exc).__name__}); conservative fallback applied "
                    "with no permissions assumed."
                ),
                confidence_note=f"Live AI call failed ({type(exc).__name__}); conservative fallback applied.",
                policy_validation="Conservative fallback validated by deterministic policy after live AI error.",
            )

    recorded = _RECORDED_KEY_MAP.get(
        (PROMPT_VERSION, scenario_id, arrival_cutoff, inquiry_budget, len(reports))
    )
    if recorded is not None:
        validation_msg, overrides, sanitized = validate_ai_proposal(recorded)
        return AITrace(
            mode="recorded",
            provider="recorded-gemini",
            model=f"{DEFAULT_GEMINI_MODEL} (recorded)",
            prompt_version=PROMPT_VERSION,
            input_hash=input_hash,
            prompt_text=prompt_text,
            input_summary=input_summary,
            structured_response=sanitized,
            interpretation=recorded["interpretation"],
            proposed_followup=str(sanitized["proposed_followup"]),
            policy_validation=validation_msg,
            policy_overrides=overrides,
        )

    return _build_fallback_trace(
        input_hash=input_hash,
        prompt_text=prompt_text,
        input_summary=input_summary,
        interpretation="Unmatched scenario input: conservative interpretation applied; no permissions assumed.",
        confidence_note="Unmatched scenario input; conservative fallback disclosed.",
        policy_validation="Conservative fallback validated by deterministic policy.",
    )
