from __future__ import annotations

from backend.domain.models import AITrace, Report


PROMPT_VERSION = "v1.0-school-run"


def interpret_incident_reports(
    *,
    scenario_id: str,
    reports: list[Report],
    arrival_cutoff: str,
    inquiry_budget: int,
) -> AITrace:
    """Return a recorded AI interpretation and follow-up proposal.

    Deterministic policy rules always govern permissions, provenance, planning,
    deadlines, and reputation changes.
    """
    if scenario_id == "reference_morning":
        return AITrace(
            mode="recorded",
            model="gemini-2.5-flash (recorded)",
            prompt_version=PROMPT_VERSION,
            input_summary=(
                f"{len(reports)} incident reports on Riverside Bridge eastbound; "
                f"cutoff {arrival_cutoff}, budget {inquiry_budget}."
            ),
            interpretation=(
                "The three incoming reports repeat an older 07:10 Riverside Bridge slow-lane alert "
                "with ambiguous wording about bus clearance. Neither physical clearance nor bus "
                "authorization is currently established for Riverside."
            ),
            proposed_followup=(
                "Verify ancestry to collapse duplicate mirrors, then check whether a single "
                "authorized inquiry can establish a qualifying route before the 07:55 deadline."
            ),
            policy_validation=(
                "Proposal accepted as advisory only; deterministic provenance, permission, "
                "and planner rules govern candidate selection and evidence acceptance."
            ),
        )

    if scenario_id in ("tight_cutoff", "auth_supplied", "physical_supplied", "both_qualify"):
        return AITrace(
            mode="recorded",
            model="gemini-2.5-flash (recorded)",
            prompt_version=PROMPT_VERSION,
            input_summary=(
                f"Scenario {scenario_id}: {len(reports)} reports; "
                f"cutoff {arrival_cutoff}, budget {inquiry_budget}."
            ),
            interpretation=(
                "Incoming bridge wording remains ambiguous and grants no bus authorization on its own. "
                "Physical roadway observations and municipal bus restrictions must be evaluated independently."
            ),
            proposed_followup=(
                "Check which mandatory conditions remain unresolved under the active cutoff and budget, "
                "then recruit only authorized providers that can complete a feasible route in time."
            ),
            policy_validation=(
                "Proposal accepted as advisory only; deterministic provenance, restriction overlap, "
                "and bounded 2-step planner rules govern all decisions."
            ),
        )

    return AITrace(
        mode="fallback",
        model="deterministic-fallback",
        prompt_version=PROMPT_VERSION,
        input_summary=f"{len(reports)} reports; cutoff {arrival_cutoff}, budget {inquiry_budget}.",
        interpretation="Unmatched scenario input: conservative interpretation applied; no permissions assumed.",
        proposed_followup="Trace report origins and run deterministic feasibility planner.",
        policy_validation="Conservative fallback validated by deterministic policy.",
    )
