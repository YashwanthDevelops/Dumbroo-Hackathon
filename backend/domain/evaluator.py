from __future__ import annotations

from dataclasses import dataclass, field

from backend.domain.models import ConditionStatus, EvaluationReport, RunState, RunStatus
from backend.domain.provenance import parse_hhmm


@dataclass(frozen=True)
class HiddenGroundTruth:
    """Evaluator-only factual ground truth.

    Strictly isolated from RunState, AgentProfile, and all agent-visible payloads
    so agents can never inspect ground truth before or during execution.
    """

    scenario_id: str
    true_route_passable: dict[str, bool] = field(
        default_factory=lambda: {"riverside": True, "central": True}
    )
    concealed_common_error: bool = False
    concealed_error_description: str | None = None
    shared_hidden_root: str | None = None


def build_hidden_ground_truth(
    *,
    scenario_id: str,
    concealed_common_error: bool = False,
) -> HiddenGroundTruth:
    """Construct hidden evaluator ground truth for a run."""
    if concealed_common_error or scenario_id == "concealed_common_error":
        return HiddenGroundTruth(
            scenario_id=scenario_id,
            true_route_passable={"riverside": False, "central": True},
            concealed_common_error=True,
            concealed_error_description=(
                "Both Riverside observations (OBS-CE-PHYS and OBS-CE-AUTH) appear distinct in recorded "
                "ancestry, but in hidden ground truth share an unrecorded upstream telemetry/feed fault "
                "masking an active eastbound bus obstruction on Riverside Bridge."
            ),
            shared_hidden_root="HIDDEN-TELEMETRY-FAULT-01",
        )
    return HiddenGroundTruth(
        scenario_id=scenario_id,
        true_route_passable={"riverside": True, "central": True},
        concealed_common_error=False,
    )


def evaluate_run_policy_and_truth(
    state: RunState,
    hidden_truth: HiddenGroundTruth,
) -> EvaluationReport:
    """Evaluate policy compliance separately from hidden evaluator factual truth."""
    terminal = state.status in (
        RunStatus.RECOMMENDED,
        RunStatus.ESCALATED,
        RunStatus.STOPPED,
        RunStatus.FAILED,
    )
    policy_notes: list[str] = []
    factual_notes: list[str] = []
    rec = state.recommendation
    recommended_route_id = rec.route_id if rec and rec.disposition == "recommend" else None

    eligible_routes = sorted(
        [r for r in state.routes if r.eligible],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )

    # 1. Policy compliance check (based solely on declared policy & visible recorded evidence)
    policy_compliant = True
    if state.status == RunStatus.RECOMMENDED and rec and rec.route_id:
        chosen = next((r for r in state.routes if r.id == rec.route_id), None)
        if chosen is None or not chosen.eligible:
            policy_compliant = False
            policy_notes.append(
                f"Policy violation: recommended route {rec.route_id} is not eligible under declared rules."
            )
        elif eligible_routes and eligible_routes[0].id != chosen.id:
            policy_compliant = False
            policy_notes.append(
                f"Policy violation: faster eligible route {eligible_routes[0].id} ({eligible_routes[0].eta}) was missed."
            )
        else:
            policy_notes.append(
                f"Policy compliant: {chosen.name} ({chosen.eta}) satisfied all mandatory conditions "
                "using valid, non-cyclic recorded provenance within cutoff."
            )
    elif state.status == RunStatus.ESCALATED:
        if eligible_routes:
            policy_compliant = False
            policy_notes.append(
                f"Policy violation: escalated even though {eligible_routes[0].name} was eligible."
            )
        else:
            policy_notes.append(
                "Policy compliant: no route satisfied all mandatory conditions within cutoff and budget; escalated."
            )
    elif state.status == RunStatus.STOPPED:
        policy_notes.append("Run stopped by human coordinator; no dispatch advice committed.")
    elif state.status == RunStatus.FAILED:
        policy_compliant = False
        policy_notes.append("Run ended in system failure.")
    else:
        policy_notes.append(f"Run is still in progress ({state.status.value}); policy check is preliminary.")

    # Check if any ruled-out route was recommended
    for route in state.routes:
        if route.id == recommended_route_id and any(
            c.status == ConditionStatus.RULED_OUT for c in route.conditions
        ):
            policy_compliant = False
            policy_notes.append(f"Policy violation: {route.name} has a ruled-out mandatory condition.")

    # 2. Factual correctness check (against hidden evaluator ground truth — post-hoc only)
    factually_correct: bool | None = None
    if terminal:
        if state.status == RunStatus.RECOMMENDED and recommended_route_id:
            actually_passable = bool(
                hidden_truth.true_route_passable.get(recommended_route_id, False)
            )
            factually_correct = actually_passable
            if actually_passable:
                factual_notes.append(
                    f"Factual match: {recommended_route_id} is passable in hidden evaluator ground truth."
                )
            else:
                if hidden_truth.concealed_common_error:
                    factual_notes.append(
                        f"Factual miss (concealed common error): {recommended_route_id} is NOT passable "
                        "in ground truth despite appearing supported under declared policy."
                    )
                    if hidden_truth.concealed_error_description:
                        factual_notes.append(hidden_truth.concealed_error_description)
                else:
                    factual_notes.append(
                        f"Factual miss: {recommended_route_id} is not passable in hidden ground truth."
                    )
        elif state.status == RunStatus.ESCALATED:
            cutoff_min = parse_hhmm(state.arrival_cutoff)
            any_factually_viable = any(
                hidden_truth.true_route_passable.get(r.id, False)
                and parse_hhmm(r.eta) <= cutoff_min
                for r in state.routes
            )
            factually_correct = not any_factually_viable
            if factually_correct:
                factual_notes.append("Factual match: no passable route meets the arrival cutoff.")
            else:
                factual_notes.append(
                    "Escalated conservatively while a factually passable route existed within cutoff "
                    "(unverified within budget)."
                )
        else:
            factually_correct = None
            factual_notes.append(f"No factual route verdict for terminal status '{state.status.value}'.")
    else:
        factual_notes.append("Complete the run to reveal post-hoc factual evaluation against ground truth.")

    revealed: dict[str, object] = {}
    if terminal:
        revealed = {
            "true_route_passable": dict(hidden_truth.true_route_passable),
            "concealed_common_error": hidden_truth.concealed_common_error,
            "shared_hidden_root": hidden_truth.shared_hidden_root,
            "concealed_error_description": hidden_truth.concealed_error_description,
        }

    return EvaluationReport(
        run_id=state.run_id,
        scenario_id=state.scenario_id,
        terminal=terminal,
        status=state.status.value,
        recommended_route_id=recommended_route_id,
        policy_compliant=policy_compliant,
        policy_notes=policy_notes,
        factually_correct=factually_correct,
        factual_notes=factual_notes,
        concealed_common_error=hidden_truth.concealed_common_error if terminal else False,
        hidden_ground_truth_revealed=revealed,
    )
