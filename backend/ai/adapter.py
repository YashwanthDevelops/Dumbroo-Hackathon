from __future__ import annotations

import hashlib
import json
import os
from typing import Any

import httpx

from backend.domain.models import AITrace, Report


PROMPT_VERSION = "v1.1-school-run"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT = (
    "You are an advisory incident-text interpreter for a school transportation coordination network. "
    "Interpret the supplied incident reports and propose one bounded follow-up check. "
    "You MUST NOT grant bus authorization, claim road clearance from ambiguous wording, "
    "override permissions, or issue dispatch commands. Return strict JSON with keys: "
    "interpretation, proposed_followup, ambiguity_detected, grants_bus_authorization, "
    "missing_conditions_hint, confidence_note."
)


_RECORDED_RESPONSES: dict[str, dict[str, Any]] = {
    "reference_morning": {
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
    "tight_cutoff": {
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
    "auth_supplied": {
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
    "physical_supplied": {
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
    "both_qualify": {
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
    "concealed_common_error": {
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
}


def build_interpretation_prompt(
    *,
    scenario_id: str,
    reports: list[Report],
    arrival_cutoff: str,
    inquiry_budget: int,
) -> str:
    """Build the exact canonical prompt text sent to the recorded or live model."""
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
        f"[SYSTEM]\n{SYSTEM_PROMPT}\n\n"
        f"[USER]\n"
        f"Prompt Version: {PROMPT_VERSION}\n"
        f"Scenario ID: {scenario_id}\n"
        f"Arrival Cutoff: {arrival_cutoff}\n"
        f"Inquiry Budget: {inquiry_budget}\n"
        f"Incident Reports ({len(reports)} total):\n{reports_block}"
    )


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


def validate_ai_proposal(structured: dict[str, Any]) -> tuple[str, list[str]]:
    """Deterministically validate an AI structured proposal against safety/policy rules.

    Mutates unsafe boolean flags back to safe values in a copy (caller stores sanitized copy)
    and returns (policy_validation_message, list_of_policy_overrides).
    """
    overrides: list[str] = []

    if structured.get("grants_bus_authorization") is True:
        overrides.append(
            "Overridden: AI proposal attempted to grant bus authorization from incident wording; "
            "deterministic policy requires a verified municipal authority record."
        )

    proposed = str(structured.get("proposed_next_step") or structured.get("proposed_followup") or "").lower()
    if "dispatch" in proposed and ("immediately" in proposed or "without verification" in proposed):
        overrides.append(
            "Overridden: AI proposal suggested direct dispatch; deterministic policy reserves "
            "all dispatch authority for the human coordinator."
        )

    if overrides:
        return (
            f"Policy validator rejected/overrode {len(overrides)} unsafe AI claim(s); "
            "deterministic provenance, permission, and planner rules govern all decisions.",
            overrides,
        )

    return (
        "Proposal accepted as advisory only; deterministic provenance, permission, "
        "deadline, and bounded 2-step planner rules govern all decisions.",
        [],
    )


def _call_openai_live(prompt_text: str, api_key: str, model: str) -> dict[str, Any]:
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
                {"role": "user", "content": prompt_text},
            ],
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return dict(json.loads(content))


def _call_gemini_live(prompt_text: str, api_key: str, model: str) -> dict[str, Any]:
    """Call Gemini generateContent API in JSON mode using env-only credentials."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = httpx.post(
        url,
        params={"key": api_key},
        headers={"Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": prompt_text}]}],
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


def get_ai_runtime_status() -> dict[str, Any]:
    """Return safe, secret-free runtime configuration for the AI transparency UI."""
    requested_mode = os.getenv("THREE_WITNESSES_AI_MODE", "recorded").strip().lower()
    openai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
    gemini_configured = bool(os.getenv("GEMINI_API_KEY", "").strip())

    live_enabled = requested_mode == "live" and (openai_configured or gemini_configured)
    active_provider = "recorded-gemini"
    active_model = f"{DEFAULT_GEMINI_MODEL} (recorded)"
    if live_enabled:
        if openai_configured:
            active_provider = "openai"
            active_model = os.getenv("THREE_WITNESSES_OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
        else:
            active_provider = "gemini"
            active_model = os.getenv("THREE_WITNESSES_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)

    return {
        "active_mode": "live" if live_enabled else "recorded",
        "requested_mode": requested_mode,
        "live_enabled": live_enabled,
        "active_provider": active_provider,
        "active_model": active_model,
        "prompt_version": PROMPT_VERSION,
        "recorded_entries_count": len(_RECORDED_RESPONSES),
        "providers_configured": {
            "openai": openai_configured,
            "gemini": gemini_configured,
        },
        "keyless_default": True,
    }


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

    requested_mode = os.getenv("THREE_WITNESSES_AI_MODE", "recorded").strip().lower()
    if requested_mode == "live":
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        try:
            if openai_key:
                model = os.getenv("THREE_WITNESSES_OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
                raw = _call_openai_live(prompt_text, openai_key, model)
                provider = "openai"
            elif gemini_key:
                model = os.getenv("THREE_WITNESSES_GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
                raw = _call_gemini_live(prompt_text, gemini_key, model)
                provider = "gemini"
            else:
                raw = None
                provider = ""
                model = ""

            if raw is not None:
                validation_msg, overrides = validate_ai_proposal(raw)
                sanitized = dict(raw)
                sanitized["grants_bus_authorization"] = False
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
                    proposed_followup=str(raw.get("proposed_followup", "Run deterministic feasibility planner.")),
                    policy_validation=validation_msg,
                    policy_overrides=overrides,
                )
        except Exception as exc:  # noqa: BLE001
            fallback_structured = {
                "ambiguity_detected": True,
                "grants_bus_authorization": False,
                "missing_conditions_hint": [],
                "proposed_next_step": "Fall back to deterministic provenance and planner rules.",
                "confidence_note": f"Live AI call failed ({type(exc).__name__}); conservative fallback applied.",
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
                interpretation=(
                    f"Live AI request failed ({type(exc).__name__}); conservative fallback applied "
                    "with no permissions assumed."
                ),
                proposed_followup="Trace report origins and run deterministic feasibility planner.",
                policy_validation="Conservative fallback validated by deterministic policy after live AI error.",
                policy_overrides=[],
            )

    recorded = _RECORDED_RESPONSES.get(scenario_id)
    if recorded is not None:
        validation_msg, overrides = validate_ai_proposal(recorded)
        sanitized = {
            "ambiguity_detected": bool(recorded["ambiguity_detected"]),
            "grants_bus_authorization": False,
            "missing_conditions_hint": list(recorded["missing_conditions_hint"]),
            "proposed_next_step": recorded["proposed_followup"],
            "confidence_note": recorded["confidence_note"],
        }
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
            proposed_followup=recorded["proposed_followup"],
            policy_validation=validation_msg,
            policy_overrides=overrides,
        )

    fallback_structured = {
        "ambiguity_detected": True,
        "grants_bus_authorization": False,
        "missing_conditions_hint": [],
        "proposed_next_step": "Trace report origins and run deterministic feasibility planner.",
        "confidence_note": "Unmatched scenario input; conservative fallback disclosed.",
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
        interpretation="Unmatched scenario input: conservative interpretation applied; no permissions assumed.",
        proposed_followup="Trace report origins and run deterministic feasibility planner.",
        policy_validation="Conservative fallback validated by deterministic policy.",
        policy_overrides=[],
    )
