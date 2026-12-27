from __future__ import annotations

from itertools import combinations

from backend.domain.identity import has_permission
from backend.domain.models import (
    AgentProfile,
    CandidateEvaluation,
    ConditionStatus,
    RouteCondition,
    RouteOption,
)
from backend.domain.provenance import parse_hhmm


def required_permission_for_condition(cond: RouteCondition) -> str:
    return f"verify:{cond.kind}"


def provider_resolvable_conditions(
    agent: AgentProfile,
    unresolved_conditions: list[RouteCondition],
    remaining_minutes: int,
) -> tuple[list[RouteCondition], str | None]:
    """Return which unresolved conditions an agent is authorized and able to verify in time."""
    if agent.role in ("Dispatcher", "Investigator"):
        return [], "Coordination role, not a field verification provider"
    if agent.is_mirror_only:
        return [], "Mirror-only feed republisher; cannot produce an independent primary observation"
    if not agent.available:
        return [], "Provider currently unavailable"
    if agent.response_minutes > remaining_minutes:
        return [], f"Response time ({agent.response_minutes}m) exceeds remaining window ({remaining_minutes}m)"

    matched: list[RouteCondition] = []
    missing_perm_reasons: list[str] = []

    for cond in unresolved_conditions:
        if cond.segment not in agent.coverage_segments:
            continue
        if cond.direction not in agent.coverage_directions and "both" not in agent.coverage_directions:
            continue
        if cond.kind not in agent.coverage_kinds:
            continue
        req_perm = required_permission_for_condition(cond)
        if not has_permission(agent, req_perm):
            missing_perm_reasons.append(f"Lacks live permission {req_perm}")
            continue
        if cond.kind not in agent.capabilities:
            missing_perm_reasons.append(f"Lacks capability {cond.kind}")
            continue
        matched.append(cond)

    if not matched:
        if missing_perm_reasons:
            return [], "; ".join(sorted(set(missing_perm_reasons)))
        return [], "Coverage does not match any unresolved condition on a feasible route"
    return matched, None


def plan_next_inquiry(
    *,
    routes: list[RouteOption],
    agents: list[AgentProfile],
    current_time: str,
    advice_deadline: str,
    arrival_cutoff: str,
    remaining_budget: int,
) -> tuple[AgentProfile | None, list[RouteCondition], list[CandidateEvaluation]]:
    """Select the next verification partner autonomously without using display name or order.

    Rules:
    1. Consider only routes that can arrive by arrival_cutoff and are not ruled out.
    2. Identify routes that can become fully eligible within remaining_budget (up to 2 steps)
       and remaining_minutes before advice_deadline.
    3. Prioritize achieving at least one eligible route first (shortest ETA among achievable routes).
    4. Among providers that initiate the best feasible plan, break ties by:
       a) Highest standing
       b) Stable internal agent.id (never display name or registration order).
    """
    remaining_minutes = parse_hhmm(advice_deadline) - parse_hhmm(current_time)
    cutoff_min = parse_hhmm(arrival_cutoff)

    if remaining_budget <= 0 or remaining_minutes <= 0:
        evals = [
            CandidateEvaluation(
                agent_id=a.id,
                agent_name=a.name,
                standing=a.standing,
                eligible=False,
                selected=False,
                reason="No remaining inquiry budget or time before advice deadline",
            )
            for a in agents
            if a.role not in ("Dispatcher", "Investigator")
        ]
        return None, [], evals

    # Determine feasible candidate routes (not past cutoff, not ruled out, not already eligible)
    already_eligible_routes = [r for r in routes if r.eligible]
    best_eligible_eta = (
        min(parse_hhmm(r.eta) for r in already_eligible_routes)
        if already_eligible_routes
        else None
    )

    candidate_routes: list[RouteOption] = []
    for r in routes:
        if parse_hhmm(r.eta) > cutoff_min:
            continue
        if any(c.status == ConditionStatus.RULED_OUT for c in r.conditions):
            continue
        if r.eligible:
            continue
        # If an eligible route already exists, only investigate strictly faster routes
        # so we improve without risking or wasting budget on slower alternatives.
        if best_eligible_eta is not None and parse_hhmm(r.eta) >= best_eligible_eta:
            continue
        candidate_routes.append(r)

    all_unresolved = [
        c
        for r in candidate_routes
        for c in r.conditions
        if c.status == ConditionStatus.UNRESOLVED
    ]

    # Precompute what each provider can resolve
    provider_caps: dict[str, list[RouteCondition]] = {}
    provider_reject_reason: dict[str, str] = {}
    providers = [a for a in agents if a.role not in ("Dispatcher", "Investigator")]

    for agent in providers:
        matched, reason = provider_resolvable_conditions(agent, all_unresolved, remaining_minutes)
        if matched:
            provider_caps[agent.id] = matched
        else:
            provider_reject_reason[agent.id] = reason or "Not applicable"

    # Find achievable routes within min(remaining_budget, 2) steps
    max_steps = min(remaining_budget, 2)
    best_plans: list[tuple[int, int, int, str, AgentProfile, list[RouteCondition], RouteOption]] = []
    # Tuple sort key (ascending):
    #   (route_eta_min, steps_needed, -agent.standing, agent.id)
    # Wait: first seek ANY eligible route if none exists yet; if multiple routes are achievable,
    # prefer shortest ETA (fastest valid route).
    for route in candidate_routes:
        unresolved = [c for c in route.conditions if c.status == ConditionStatus.UNRESOLVED]
        unresolved_ids = {c.id for c in unresolved}
        if not unresolved_ids:
            continue

        # 1-step plans
        for agent in providers:
            matched = [c for c in provider_caps.get(agent.id, []) if c.id in unresolved_ids]
            if {c.id for c in matched} == unresolved_ids and agent.response_minutes <= remaining_minutes:
                best_plans.append(
                    (parse_hhmm(route.eta), 1, -agent.standing, agent.id, agent, matched, route)
                )

        # 2-step plans if budget allows
        if max_steps >= 2:
            eligible_for_route = [
                a for a in providers
                if any(c.id in unresolved_ids for c in provider_caps.get(a.id, []))
            ]
            for a1, a2 in combinations(eligible_for_route, 2):
                c1 = [c for c in provider_caps.get(a1.id, []) if c.id in unresolved_ids]
                c2 = [c for c in provider_caps.get(a2.id, []) if c.id in unresolved_ids]
                if ({c.id for c in c1} | {c.id for c in c2}) == unresolved_ids:
                    if a1.response_minutes + a2.response_minutes <= remaining_minutes:
                        # Order first inquiry deterministically by (response_minutes, -standing, id)
                        first, first_conds = (
                            (a1, c1)
                            if (a1.response_minutes, -a1.standing, a1.id)
                            <= (a2.response_minutes, -a2.standing, a2.id)
                            else (a2, c2)
                        )
                        best_plans.append(
                            (
                                parse_hhmm(route.eta),
                                2,
                                -first.standing,
                                first.id,
                                first,
                                first_conds,
                                route,
                            )
                        )

    selected_agent: AgentProfile | None = None
    selected_conditions: list[RouteCondition] = []
    selected_route: RouteOption | None = None

    if best_plans:
        best_plans.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        _, _, _, _, selected_agent, selected_conditions, selected_route = best_plans[0]

    # Build transparent candidate evaluations for every provider
    evaluations: list[CandidateEvaluation] = []
    for agent in sorted(providers, key=lambda a: (-a.standing, a.id)):
        matched = provider_caps.get(agent.id, [])
        if selected_agent and agent.id == selected_agent.id:
            reason = (
                f"Selected: resolves {', '.join(c.kind.replace('_', ' ') for c in selected_conditions)} "
                f"to make {selected_route.name} eligible within {remaining_budget} inquiry budget"
            )
            evaluations.append(
                CandidateEvaluation(
                    agent_id=agent.id,
                    agent_name=agent.name,
                    standing=agent.standing,
                    eligible=True,
                    selected=True,
                    resolves_conditions=[c.id for c in selected_conditions],
                    reason=reason,
                )
            )
        elif agent.id in provider_reject_reason:
            evaluations.append(
                CandidateEvaluation(
                    agent_id=agent.id,
                    agent_name=agent.name,
                    standing=agent.standing,
                    eligible=False,
                    selected=False,
                    resolves_conditions=[],
                    reason=provider_reject_reason[agent.id],
                )
            )
        else:
            # Provider can resolve something, but did not win
            matched_routes = {c.route_id for c in matched}
            if selected_agent and {c.id for c in matched} == {c.id for c in selected_conditions}:
                reason = (
                    f"Equally eligible for {selected_route.name}, but lower standing "
                    f"({agent.standing} vs {selected_agent.standing}) or tie-breaker"
                )
            else:
                reason = (
                    f"Can only resolve {len(matched)} of multiple unresolved gaps on "
                    f"{', '.join(sorted(matched_routes))}; insufficient within budget {remaining_budget}"
                )
            evaluations.append(
                CandidateEvaluation(
                    agent_id=agent.id,
                    agent_name=agent.name,
                    standing=agent.standing,
                    eligible=True,
                    selected=False,
                    resolves_conditions=[c.id for c in matched],
                    reason=reason,
                )
            )

    return selected_agent, selected_conditions, evaluations
