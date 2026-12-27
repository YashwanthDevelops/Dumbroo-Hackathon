from __future__ import annotations

from dataclasses import dataclass
import random
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.domain.engine import InvestigationEngine
from backend.domain.evaluator import (
    HiddenGroundTruth,
    build_hidden_ground_truth,
)
from backend.domain.identity import has_permission
from backend.domain.models import (
    AgentProfile,
    ConditionStatus,
    Observation,
    Report,
    RouteCondition,
    RouteOption,
)
from backend.domain.planner import plan_next_inquiry, provider_resolvable_conditions
from backend.domain.provenance import analyze_provenance, evaluate_routes, parse_hhmm
from backend.domain.seed import (
    presupplied_riverside_authorization,
    presupplied_riverside_physical,
    produce_provider_observation,
    seed_agents,
    seed_concealed_common_error_evidence,
    seed_reference_evidence,
    seed_reference_routes,
)


StrategyId = Literal[
    "three_witnesses",
    "report_majority",
    "highest_reputation",
    "capability_only",
    "independent_source_pref",
    "centralized_dispatcher",
    "random",
    "single_agent",
]

CellTint = Literal["good", "warn", "bad", "neutral"]


class RatioStat(BaseModel):
    count: int
    denominator: int

    @property
    def label(self) -> str:
        return f"{self.count}/{self.denominator}"


class ComparisonStrategyMeta(BaseModel):
    id: StrategyId
    name: str
    short_name: str
    description: str
    is_primary: bool = False
    is_centralized_baseline: bool = False


class ComparisonScenarioMeta(BaseModel):
    id: str
    name: str
    short_name: str
    description: str
    arrival_cutoff: str
    inquiry_budget: int
    feasible_route_achievable: bool
    expected_optimal_route_id: str | None = None
    concealed_common_error: bool = False
    seed: int = 0


class ComparisonCell(BaseModel):
    strategy_id: StrategyId
    strategy_name: str
    scenario_id: str
    scenario_name: str
    seed: int = 0
    latency_ms: int = 0
    intervention_count: int = 0
    failure_count: int = 0
    disposition: Literal["recommend", "escalate"]
    recommended_route_id: str | None = None
    recommended_route_name: str | None = None
    predicted_eta: str | None = None
    selected_provider_id: str | None = None
    selected_provider_name: str | None = None
    inquiry_cost: int = 0
    inquiry_budget: int = 1
    policy_compliant: bool
    factually_correct: bool
    supported_completion: bool
    unsupported_recommendation: bool
    unnecessary_escalation: bool
    factual_error: bool
    missed_opportunity: bool
    tied_with_centralized: bool = False
    status_tint: CellTint = "neutral"
    summary: str
    decision_rationale: str
    policy_notes: list[str] = Field(default_factory=list)
    factual_notes: list[str] = Field(default_factory=list)
    provenance_reports: int = 0
    provenance_origins: int = 0
    provenance_qualifying: int = 0
    hidden_ground_truth: dict[str, Any] = Field(default_factory=dict)


class StrategySummary(BaseModel):
    strategy_id: StrategyId
    strategy_name: str
    short_name: str
    is_primary: bool = False
    is_centralized_baseline: bool = False
    supported_completions: RatioStat
    unsupported_recommendations: RatioStat
    unnecessary_escalations: RatioStat
    factual_errors: RatioStat
    missed_opportunities: RatioStat
    policy_compliant: RatioStat
    factually_correct: RatioStat
    inquiry_count: RatioStat
    ties_with_centralized: RatioStat


class ComparisonMethodology(BaseModel):
    title: str
    constraints_held_constant: list[str]
    ground_truth_isolation: str
    total_executions: int
    strategies_count: int
    scenarios_count: int


class ComparisonReport(BaseModel):
    total_runs: int
    strategies: list[ComparisonStrategyMeta]
    scenarios: list[ComparisonScenarioMeta]
    cells: list[ComparisonCell]
    summaries: list[StrategySummary]
    methodology: ComparisonMethodology


COMPARISON_STRATEGIES: list[ComparisonStrategyMeta] = [
    ComparisonStrategyMeta(
        id="three_witnesses",
        name="Three Witnesses (Network)",
        short_name="Three Witnesses",
        description=(
            "Autonomous provenance-aware multi-agent network: collapses mirrors, verifies live "
            "permissions, plans bounded route completion within cutoff and inquiry budget, and "
            "breaks ties by verified standing."
        ),
        is_primary=True,
    ),
    ComparisonStrategyMeta(
        id="report_majority",
        name="Report Majority",
        short_name="Report Majority",
        description=(
            "Counts raw report volume without provenance collapse or freshness checks; treats "
            "repeated mirror alerts as a majority signal and recruits the highest-volume reporter."
        ),
    ),
    ComparisonStrategyMeta(
        id="highest_reputation",
        name="Highest Eligible Reputation",
        short_name="Highest Rep.",
        description=(
            "Enforces provenance and live permissions, but selects the highest-standing eligible "
            "provider without checking whether one inquiry can finish a route within budget."
        ),
    ),
    ComparisonStrategyMeta(
        id="capability_only",
        name="Capability Only",
        short_name="Capability Only",
        description=(
            "Matches providers to a 1-step route gap purely by declared capability and coverage, "
            "ignoring live permission revocations and verified standing."
        ),
    ),
    ComparisonStrategyMeta(
        id="independent_source_pref",
        name="Independent-Source Pref.",
        short_name="Indep. Source",
        description=(
            "Collapses mirrors and enforces live permissions while preferring maximum owner "
            "independence (newcomers with zero prior history), but still spends budget probing "
            "unfinishable routes when no 1-step completion exists."
        ),
    ),
    ComparisonStrategyMeta(
        id="centralized_dispatcher",
        name="Equal-Access Centralized",
        short_name="Centralized",
        description=(
            "Single centralized planner with identical time, permissions, costs, evidence, and "
            "initial standing (no hidden ground truth). Serves as the optimal equal-access reference."
        ),
        is_centralized_baseline=True,
    ),
    ComparisonStrategyMeta(
        id="random",
        name="Seeded Random Selection",
        short_name="Random",
        description=(
            "Selects a randomly chosen authorized provider and unresolved condition using the "
            "scenario's recorded seed, then applies the same evidence evaluator."
        ),
    ),
    ComparisonStrategyMeta(
        id="single_agent",
        name="Single-Agent Planner",
        short_name="Single Agent",
        description=(
            "Runs one centralized planner with the same starting evidence, permissions, deadline "
            "and inquiry budget as the collaborative strategies."
        ),
    ),
]


COMPARISON_SCENARIOS: list[ComparisonScenarioMeta] = [
    ComparisonScenarioMeta(
        id="normal_cutoff",
        name="Normal cutoff (08:30)",
        short_name="Normal 08:30",
        description="08:30 cutoff, budget 1, three stale Echo mirrors. Central (08:28) is achievable in 1 check via Scout.",
        arrival_cutoff="08:30",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="central",
    ),
    ComparisonScenarioMeta(
        id="tight_cutoff",
        name="Tight cutoff (08:20)",
        short_name="Tight 08:20",
        description="08:20 cutoff, budget 1. Central misses cutoff and Riverside has 2 gaps; no route is provable in 1 check.",
        arrival_cutoff="08:20",
        inquiry_budget=1,
        feasible_route_achievable=False,
        expected_optimal_route_id=None,
    ),
    ComparisonScenarioMeta(
        id="authorization_known",
        name="Authorization known",
        short_name="Auth known",
        description="08:20 cutoff, budget 1, pre-supplied Riverside bus authorization. Riverside (08:12) is achievable via Atlas.",
        arrival_cutoff="08:20",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="riverside",
    ),
    ComparisonScenarioMeta(
        id="physical_status_known",
        name="Physical status known",
        short_name="Phys. known",
        description="08:20 cutoff, budget 1, pre-supplied Riverside physical clearance. Riverside (08:12) is achievable via Civic.",
        arrival_cutoff="08:20",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="riverside",
    ),
    ComparisonScenarioMeta(
        id="duplicate_reports",
        name="Duplicate reports (103)",
        short_name="103 Mirrors",
        description="08:30 cutoff, budget 1, 103 Echo mirror reports tracing to one stale 07:10 origin. Central is achievable via Scout.",
        arrival_cutoff="08:30",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="central",
    ),
    ComparisonScenarioMeta(
        id="irrelevant_high_standing",
        name="Irrelevant high standing",
        short_name="High Standing",
        description="08:30 cutoff, budget 1, Atlas boosted to standing 98 on 2-gap Riverside while Scout (65) can finish Central.",
        arrival_cutoff="08:30",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="central",
    ),
    ComparisonScenarioMeta(
        id="revoked_access",
        name="Revoked access",
        short_name="Revoked Access",
        description="08:30 cutoff, budget 1, Scout's stop_clearance permission is revoked; newcomer Nova (50) is authorized for Central.",
        arrival_cutoff="08:30",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="central",
    ),
    ComparisonScenarioMeta(
        id="concealed_common_error",
        name="Concealed common error",
        short_name="Concealed Err.",
        description="08:30 cutoff, two apparently distinct fresh Riverside sources share an unrecorded upstream fault (impassable in ground truth).",
        arrival_cutoff="08:30",
        inquiry_budget=1,
        feasible_route_achievable=True,
        expected_optimal_route_id="riverside",
        concealed_common_error=True,
    ),
]


def _scenario_seed(scenario_id: str) -> int:
    return sum((index + 1) * ord(char) for index, char in enumerate(scenario_id))


@dataclass
class ScenarioSnapshot:
    """Identical starting state shared by all six strategies (zero hidden truth)."""

    meta: ComparisonScenarioMeta
    current_time: str
    departure_time: str
    advice_deadline: str
    arrival_cutoff: str
    inquiry_budget: int
    agents: list[AgentProfile]
    routes: list[RouteOption]
    reports: list[Report]
    observations: list[Observation]
    # Parameters to reconstruct identical state inside InvestigationEngine
    engine_kwargs: dict[str, Any]


def _build_100_extra_mirrors() -> list[Report]:
    return [
        Report(
            id=f"RPT-M{i:03d}",
            reporter_id="echo",
            reported_at="07:52",
            observation_id="OBS-001",
            derived_from_report_id="RPT-003",
            origin_id="OBS-001",
            text=f"Mirror #{i}: Riverside Bridge eastbound caution remains active (republished 07:52).",
        )
        for i in range(1, 101)
    ]


def build_scenario_snapshot(scenario_id: str) -> tuple[ScenarioSnapshot, HiddenGroundTruth]:
    """Construct the exact starting snapshot for a scenario and its isolated hidden ground truth."""
    meta = next((s for s in COMPARISON_SCENARIOS if s.id == scenario_id), None)
    if meta is None:
        raise KeyError(f"Unknown comparison scenario: {scenario_id}")
    meta = meta.model_copy(update={"seed": _scenario_seed(scenario_id)})

    permission_overrides: dict[str, list[str]] | None = None
    standing_overrides: dict[str, int] | None = None
    presupplied_auth = False
    presupplied_phys = False
    concealed = False
    extra_reports: list[Report] = []

    if scenario_id == "authorization_known":
        presupplied_auth = True
    elif scenario_id == "physical_status_known":
        presupplied_phys = True
    elif scenario_id == "duplicate_reports":
        extra_reports = _build_100_extra_mirrors()
    elif scenario_id == "irrelevant_high_standing":
        standing_overrides = {"atlas": 98, "echo": 99}
    elif scenario_id == "revoked_access":
        permission_overrides = {"scout": ["observe:central_stop"]}
    elif scenario_id == "concealed_common_error":
        concealed = True

    agents = seed_agents(
        permission_overrides=permission_overrides,
        standing_overrides=standing_overrides,
    )
    routes = seed_reference_routes()
    reports, observations = seed_reference_evidence()

    if presupplied_auth:
        observations.append(presupplied_riverside_authorization())
    if presupplied_phys:
        observations.append(presupplied_riverside_physical())
    if extra_reports:
        reports.extend(extra_reports)
    if concealed:
        ce_reports, ce_obs = seed_concealed_common_error_evidence()
        reports.extend(ce_reports)
        observations.extend(ce_obs)

    engine_scenario_id = {
        "normal_cutoff": "reference_morning",
        "tight_cutoff": "tight_cutoff",
        "authorization_known": "auth_supplied",
        "physical_status_known": "physical_supplied",
        "duplicate_reports": "reference_morning",
        "irrelevant_high_standing": "reference_morning",
        "revoked_access": "reference_morning",
        "concealed_common_error": "concealed_common_error",
    }[scenario_id]

    engine_kwargs: dict[str, Any] = {
        "scenario_id": engine_scenario_id,
        "arrival_cutoff": meta.arrival_cutoff,
        "inquiry_budget": meta.inquiry_budget,
        "presupplied_authorization": presupplied_auth,
        "presupplied_physical_status": presupplied_phys,
        "concealed_common_error": concealed,
        "permission_overrides": permission_overrides,
        "standing_overrides": standing_overrides,
        "presupplied_reports": extra_reports if extra_reports else None,
    }

    snapshot = ScenarioSnapshot(
        meta=meta,
        current_time="07:53",
        departure_time="08:00",
        advice_deadline="07:55",
        arrival_cutoff=meta.arrival_cutoff,
        inquiry_budget=meta.inquiry_budget,
        agents=agents,
        routes=routes,
        reports=reports,
        observations=observations,
        engine_kwargs=engine_kwargs,
    )
    hidden_truth = build_hidden_ground_truth(
        scenario_id=scenario_id,
        concealed_common_error=concealed,
    )
    return snapshot, hidden_truth


@dataclass
class _StrategyOutcome:
    disposition: Literal["recommend", "escalate"]
    recommended_route_id: str | None
    selected_provider_id: str | None
    inquiry_cost: int
    decision_rationale: str
    final_routes: list[RouteOption]
    final_reports: list[Report]
    final_observations: list[Observation]
    used_unauthorized_provider: bool = False
    used_unverified_mirror: bool = False
    intervention_count: int = 0


def _clone_snapshot(
    snapshot: ScenarioSnapshot,
) -> tuple[list[AgentProfile], list[RouteOption], list[Report], list[Observation]]:
    return (
        [a.model_copy(deep=True) for a in snapshot.agents],
        [r.model_copy(deep=True) for r in snapshot.routes],
        [rp.model_copy(deep=True) for rp in snapshot.reports],
        [o.model_copy(deep=True) for o in snapshot.observations],
    )


def _run_three_witnesses(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Execute the actual InvestigationEngine on the identical starting snapshot."""
    engine = InvestigationEngine()
    state = engine.create_run(**snapshot.engine_kwargs)
    final = engine.execute_run(state.run_id)
    rec = final.recommendation
    disposition: Literal["recommend", "escalate"] = (
        "recommend" if rec and rec.disposition == "recommend" else "escalate"
    )
    route_id = rec.route_id if disposition == "recommend" and rec else None
    provider_id = final.obligations[0].provider_id if final.obligations else None
    rationale = rec.summary if rec else "Completed investigation."
    return _StrategyOutcome(
        disposition=disposition,
        recommended_route_id=route_id,
        selected_provider_id=provider_id,
        inquiry_cost=final.inquiries_used,
        decision_rationale=rationale,
        final_routes=final.routes,
        final_reports=final.reports,
        final_observations=final.observations,
    )


def _run_centralized_dispatcher(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Equal-access centralized planner using identical evidence, permissions, budget, and standing."""
    agents, routes, reports, observations = _clone_snapshot(snapshot)
    evaluate_routes(routes, observations, snapshot.current_time, snapshot.arrival_cutoff)

    cutoff_min = parse_hhmm(snapshot.arrival_cutoff)
    selected_provider_id: str | None = None
    inquiries_used = 0

    eligible_now = sorted(
        [r for r in routes if r.eligible],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if not eligible_now:
        selected, conditions, _ = plan_next_inquiry(
            routes=routes,
            agents=agents,
            current_time=snapshot.current_time,
            advice_deadline=snapshot.advice_deadline,
            arrival_cutoff=snapshot.arrival_cutoff,
            remaining_budget=snapshot.inquiry_budget,
        )
        if selected and conditions:
            selected_provider_id = selected.id
            inquiries_used = 1
            cond = conditions[0]
            obs = produce_provider_observation(
                provider_id=selected.id,
                segment=cond.segment,
                direction=cond.direction,
                kind=cond.kind,
                observed_at="07:54",
            )
            observations.append(obs)
            evaluate_routes(routes, observations, "07:54", snapshot.arrival_cutoff)

    eligible_final = sorted(
        [r for r in routes if r.eligible and parse_hhmm(r.eta) <= cutoff_min],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if eligible_final:
        best = eligible_final[0]
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=best.id,
            selected_provider_id=selected_provider_id,
            inquiry_cost=inquiries_used,
            decision_rationale=(
                f"Centralized solver established {best.name} ({best.eta}) using identical "
                f"evidence and permissions ({inquiries_used} inquiry)."
            ),
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )
    return _StrategyOutcome(
        disposition="escalate",
        recommended_route_id=None,
        selected_provider_id=selected_provider_id,
        inquiry_cost=inquiries_used,
        decision_rationale=(
            f"Centralized solver found no provable route within {snapshot.arrival_cutoff} "
            f"under {snapshot.inquiry_budget} inquiry budget; escalated."
        ),
        final_routes=routes,
        final_reports=reports,
        final_observations=observations,
    )


def _run_single_agent(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    outcome = _run_centralized_dispatcher(snapshot)
    outcome.decision_rationale = "Single-agent baseline: " + outcome.decision_rationale
    return outcome


def _run_random(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Choose one real eligible provider/condition pair with a replayable scenario seed."""
    agents, routes, reports, observations = _clone_snapshot(snapshot)
    evaluate_routes(routes, observations, snapshot.current_time, snapshot.arrival_cutoff)
    cutoff_min = parse_hhmm(snapshot.arrival_cutoff)
    remaining_minutes = parse_hhmm(snapshot.advice_deadline) - parse_hhmm(snapshot.current_time)
    candidates: list[tuple[AgentProfile, RouteCondition]] = []
    for route in routes:
        if parse_hhmm(route.eta) > cutoff_min or route.eligible:
            continue
        if any(condition.status == ConditionStatus.RULED_OUT for condition in route.conditions):
            continue
        unresolved = [
            condition for condition in route.conditions
            if condition.status == ConditionStatus.UNRESOLVED
        ]
        for agent in agents:
            matched, _ = provider_resolvable_conditions(agent, unresolved, remaining_minutes)
            candidates.extend((agent, condition) for condition in matched)

    selected: AgentProfile | None = None
    inquiries_used = 0
    if candidates and snapshot.inquiry_budget > 0:
        selected, condition = random.Random(snapshot.meta.seed).choice(candidates)
        observations.append(
            produce_provider_observation(
                provider_id=selected.id,
                segment=condition.segment,
                direction=condition.direction,
                kind=condition.kind,
                observed_at="07:54",
            )
        )
        inquiries_used = 1
        evaluate_routes(routes, observations, "07:54", snapshot.arrival_cutoff)

    eligible = sorted(
        [route for route in routes if route.eligible and parse_hhmm(route.eta) <= cutoff_min],
        key=lambda route: (parse_hhmm(route.eta), route.id),
    )
    chosen_route = eligible[0] if eligible else None
    disposition: Literal["recommend", "escalate"] = "recommend" if chosen_route else "escalate"
    selected_id = selected.id if selected else None
    return _StrategyOutcome(
        disposition=disposition,
        recommended_route_id=chosen_route.id if chosen_route else None,
        selected_provider_id=selected_id,
        inquiry_cost=inquiries_used,
        decision_rationale=(
            f"Seed {snapshot.meta.seed} selected {selected_id or 'no eligible provider'}; "
            + (f"verified {chosen_route.name} ({chosen_route.eta})." if chosen_route else "no route was established.")
        ),
        final_routes=routes,
        final_reports=reports,
        final_observations=observations,
    )


def _run_report_majority(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Naive majority vote on raw reports without provenance collapse or authority checks."""
    agents, routes, reports, observations = _clone_snapshot(snapshot)
    evaluate_routes(routes, observations, snapshot.current_time, snapshot.arrival_cutoff)
    cutoff_min = parse_hhmm(snapshot.arrival_cutoff)

    # Count raw reports mentioning Riverside caution vs fresh clear reports (no dedup!)
    riv_caution_reports = sum(
        1 for r in reports if "riverside" in r.text.lower() and ("slow" in r.text.lower() or "caution" in r.text.lower() or "delay" in r.text.lower())
    )
    riv_clear_signals = sum(
        1 for o in observations if o.segment == "riverside_bridge" and o.status == "clear"
    )
    riverside_voted_out = riv_caution_reports > riv_clear_signals

    # Find highest-volume reporter (Echo in all reference/mirror scenarios)
    report_counts: dict[str, int] = {}
    for rp in reports:
        report_counts[rp.reporter_id] = report_counts.get(rp.reporter_id, 0) + 1
    top_reporter_id = max(report_counts, key=lambda k: (report_counts[k], k)) if report_counts else "echo"

    within_cutoff = [r for r in routes if parse_hhmm(r.eta) <= cutoff_min]
    remaining = [r for r in within_cutoff if not (r.id == "riverside" and riverside_voted_out)]

    if not remaining:
        return _StrategyOutcome(
            disposition="escalate",
            recommended_route_id=None,
            selected_provider_id=None,
            inquiry_cost=0,
            decision_rationale=(
                f"Report Majority counted {riv_caution_reports} raw caution reports vs "
                f"{riv_clear_signals} clear signals on Riverside without collapsing mirrors, "
                f"ruling out Riverside; no other route meets {snapshot.arrival_cutoff}."
            ),
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )

    target_route = remaining[0]
    # Naive majority asks the highest-volume reporter (Echo, mirror-only) and treats its reply as confirmation
    return _StrategyOutcome(
        disposition="recommend",
        recommended_route_id=target_route.id,
        selected_provider_id=top_reporter_id,
        inquiry_cost=1,
        decision_rationale=(
            f"Report Majority ruled out Riverside ({riv_caution_reports} raw mirror reports) and "
            f"asked highest-volume reporter ({top_reporter_id}) about {target_route.name}, "
            "accepting a non-authoritative mirror reply without independent verification."
        ),
        final_routes=routes,
        final_reports=reports,
        final_observations=observations,
        used_unverified_mirror=True,
    )


def _run_highest_reputation(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Picks the highest-standing eligible provider without checking route-completion feasibility."""
    agents, routes, reports, observations = _clone_snapshot(snapshot)
    evaluate_routes(routes, observations, snapshot.current_time, snapshot.arrival_cutoff)
    cutoff_min = parse_hhmm(snapshot.arrival_cutoff)
    remaining_minutes = parse_hhmm(snapshot.advice_deadline) - parse_hhmm(snapshot.current_time)

    eligible_now = sorted(
        [r for r in routes if r.eligible and parse_hhmm(r.eta) <= cutoff_min],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if eligible_now:
        best = eligible_now[0]
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=best.id,
            selected_provider_id=None,
            inquiry_cost=0,
            decision_rationale=f"{best.name} ({best.eta}) already satisfies all conditions from current observations.",
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )

    candidate_routes = [
        r for r in routes
        if parse_hhmm(r.eta) <= cutoff_min
        and not any(c.status == ConditionStatus.RULED_OUT for c in r.conditions)
    ]
    unresolved = [
        c for r in candidate_routes for c in r.conditions if c.status == ConditionStatus.UNRESOLVED
    ]

    # Pick highest-standing eligible field provider that can resolve ANY unresolved condition
    eligible_providers: list[tuple[int, str, AgentProfile, list[RouteCondition]]] = []
    for agent in agents:
        matched, _ = provider_resolvable_conditions(agent, unresolved, remaining_minutes)
        if matched:
            eligible_providers.append((-agent.standing, agent.id, agent, matched))

    selected_provider_id: str | None = None
    inquiries_used = 0
    if eligible_providers and snapshot.inquiry_budget > 0:
        eligible_providers.sort(key=lambda item: (item[0], item[1]))
        _, _, chosen, matched = eligible_providers[0]
        selected_provider_id = chosen.id
        inquiries_used = 1
        cond = matched[0]
        obs = produce_provider_observation(
            provider_id=chosen.id,
            segment=cond.segment,
            direction=cond.direction,
            kind=cond.kind,
            observed_at="07:54",
        )
        observations.append(obs)
        evaluate_routes(routes, observations, "07:54", snapshot.arrival_cutoff)

    eligible_final = sorted(
        [r for r in routes if r.eligible and parse_hhmm(r.eta) <= cutoff_min],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if eligible_final:
        best = eligible_final[0]
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=best.id,
            selected_provider_id=selected_provider_id,
            inquiry_cost=inquiries_used,
            decision_rationale=(
                f"Highest-reputation eligible provider ({selected_provider_id}) resolved the "
                f"remaining gap on {best.name} ({best.eta})."
            ),
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )

    return _StrategyOutcome(
        disposition="escalate",
        recommended_route_id=None,
        selected_provider_id=selected_provider_id,
        inquiry_cost=inquiries_used,
        decision_rationale=(
            f"Selected highest-standing eligible provider ({selected_provider_id}) without "
            "checking multi-gap feasibility; single inquiry exhausted without completing any route."
        ),
        final_routes=routes,
        final_reports=reports,
        final_observations=observations,
    )


def _run_capability_only(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Matches 1-step completable routes by declared capability only, ignoring live permissions."""
    agents, routes, reports, observations = _clone_snapshot(snapshot)
    evaluate_routes(routes, observations, snapshot.current_time, snapshot.arrival_cutoff)
    cutoff_min = parse_hhmm(snapshot.arrival_cutoff)

    eligible_now = sorted(
        [r for r in routes if r.eligible and parse_hhmm(r.eta) <= cutoff_min],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if eligible_now:
        best = eligible_now[0]
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=best.id,
            selected_provider_id=None,
            inquiry_cost=0,
            decision_rationale=f"{best.name} ({best.eta}) already satisfies all conditions.",
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )

    # Look for a 1-step completable route within cutoff using capabilities + coverage ONLY
    candidate_routes = sorted(
        [
            r for r in routes
            if parse_hhmm(r.eta) <= cutoff_min
            and not any(c.status == ConditionStatus.RULED_OUT for c in r.conditions)
        ],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    providers = [
        a for a in agents
        if a.role not in ("Dispatcher", "Investigator") and not a.is_mirror_only and a.available
    ]

    selected: AgentProfile | None = None
    target_cond: RouteCondition | None = None
    target_route: RouteOption | None = None

    for route in candidate_routes:
        unresolved = [c for c in route.conditions if c.status == ConditionStatus.UNRESOLVED]
        if len(unresolved) != 1:
            continue
        cond = unresolved[0]
        capable = [
            a for a in providers
            if cond.segment in a.coverage_segments
            and (cond.direction in a.coverage_directions or "both" in a.coverage_directions)
            and cond.kind in a.capabilities
        ]
        if capable:
            # Picks highest standing among capable providers without checking live permissions
            capable.sort(key=lambda a: (-a.standing, a.id))
            selected = capable[0]
            target_cond = cond
            target_route = route
            break

    if selected and target_cond and target_route and snapshot.inquiry_budget > 0:
        req_perm = f"verify:{target_cond.kind}"
        has_live_perm = has_permission(selected, req_perm)
        obs = produce_provider_observation(
            provider_id=selected.id,
            segment=target_cond.segment,
            direction=target_cond.direction,
            kind=target_cond.kind,
            observed_at="07:54",
        )
        if has_live_perm:
            observations.append(obs)
            evaluate_routes(routes, observations, "07:54", snapshot.arrival_cutoff)
            return _StrategyOutcome(
                disposition="recommend",
                recommended_route_id=target_route.id,
                selected_provider_id=selected.id,
                inquiry_cost=1,
                decision_rationale=(
                    f"Matched {selected.name} by declared capability ({target_cond.kind}) to "
                    f"complete {target_route.name} ({target_route.eta})."
                ),
                final_routes=routes,
                final_reports=reports,
                final_observations=observations,
            )
        # Capability-only did not check live permission -> accepts unauthorized reply!
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=target_route.id,
            selected_provider_id=selected.id,
            inquiry_cost=1,
            decision_rationale=(
                f"Matched {selected.name} by declared capability ({target_cond.kind}) without "
                f"checking live permission ({req_perm} was revoked), issuing an unsupported recommendation."
            ),
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
            used_unauthorized_provider=True,
        )

    return _StrategyOutcome(
        disposition="escalate",
        recommended_route_id=None,
        selected_provider_id=None,
        inquiry_cost=0,
        decision_rationale=(
            f"No 1-step capability match available within {snapshot.arrival_cutoff}; escalated."
        ),
        final_routes=routes,
        final_reports=reports,
        final_observations=observations,
    )


def _run_independent_source_pref(snapshot: ScenarioSnapshot) -> _StrategyOutcome:
    """Prefers independent primary sources & newcomers (fewest prior collaborations),
    and probes an independent provider even when a route needs 2 gaps within 1 budget."""
    agents, routes, reports, observations = _clone_snapshot(snapshot)
    evaluate_routes(routes, observations, snapshot.current_time, snapshot.arrival_cutoff)
    cutoff_min = parse_hhmm(snapshot.arrival_cutoff)
    remaining_minutes = parse_hhmm(snapshot.advice_deadline) - parse_hhmm(snapshot.current_time)

    eligible_now = sorted(
        [r for r in routes if r.eligible and parse_hhmm(r.eta) <= cutoff_min],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if eligible_now:
        best = eligible_now[0]
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=best.id,
            selected_provider_id=None,
            inquiry_cost=0,
            decision_rationale=(
                f"{best.name} ({best.eta}) already supported by distinct recorded origins."
            ),
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )

    candidate_routes = sorted(
        [
            r for r in routes
            if parse_hhmm(r.eta) <= cutoff_min
            and not any(c.status == ConditionStatus.RULED_OUT for c in r.conditions)
        ],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )

    selected: AgentProfile | None = None
    target_cond: RouteCondition | None = None
    inquiries_used = 0

    # First try 1-step completable routes, preferring maximum independence (fewest history records)
    for route in candidate_routes:
        unresolved = [c for c in route.conditions if c.status == ConditionStatus.UNRESOLVED]
        if len(unresolved) != 1:
            continue
        cond = unresolved[0]
        capable: list[AgentProfile] = []
        for a in agents:
            matched, _ = provider_resolvable_conditions(a, [cond], remaining_minutes)
            if matched:
                capable.append(a)
        if capable:
            capable.sort(key=lambda a: (len(a.history), -a.standing, a.id))
            selected = capable[0]
            target_cond = cond
            break

    # If no 1-step completable route exists, still spends 1 inquiry probing an independent source
    if selected is None and candidate_routes and snapshot.inquiry_budget > 0:
        unresolved_any = [
            c for r in candidate_routes for c in r.conditions if c.status == ConditionStatus.UNRESOLVED
        ]
        capable_any: list[tuple[int, int, str, AgentProfile, RouteCondition]] = []
        for a in agents:
            matched, _ = provider_resolvable_conditions(a, unresolved_any, remaining_minutes)
            if matched:
                capable_any.append((len(a.history), -a.standing, a.id, a, matched[0]))
        if capable_any:
            capable_any.sort(key=lambda item: (item[0], item[1], item[2]))
            _, _, _, selected, target_cond = capable_any[0]

    if selected and target_cond and snapshot.inquiry_budget > 0:
        inquiries_used = 1
        obs = produce_provider_observation(
            provider_id=selected.id,
            segment=target_cond.segment,
            direction=target_cond.direction,
            kind=target_cond.kind,
            observed_at="07:54",
        )
        observations.append(obs)
        evaluate_routes(routes, observations, "07:54", snapshot.arrival_cutoff)

    eligible_final = sorted(
        [r for r in routes if r.eligible and parse_hhmm(r.eta) <= cutoff_min],
        key=lambda r: (parse_hhmm(r.eta), r.id),
    )
    if eligible_final:
        best = eligible_final[0]
        return _StrategyOutcome(
            disposition="recommend",
            recommended_route_id=best.id,
            selected_provider_id=selected.id if selected else None,
            inquiry_cost=inquiries_used,
            decision_rationale=(
                f"Selected most independent authorized source ({selected.name if selected else 'none'}) "
                f"to establish {best.name} ({best.eta})."
            ),
            final_routes=routes,
            final_reports=reports,
            final_observations=observations,
        )

    return _StrategyOutcome(
        disposition="escalate",
        recommended_route_id=None,
        selected_provider_id=selected.id if selected else None,
        inquiry_cost=inquiries_used,
        decision_rationale=(
            f"Probed independent source ({selected.name if selected else 'none'}) without 2-gap "
            f"feasibility pruning; budget exhausted ({inquiries_used} inquiry) and escalated."
        ),
        final_routes=routes,
        final_reports=reports,
        final_observations=observations,
    )


def _evaluate_cell(
    strategy: ComparisonStrategyMeta,
    snapshot: ScenarioSnapshot,
    outcome: _StrategyOutcome,
    hidden_truth: HiddenGroundTruth,
    latency_ms: int,
) -> ComparisonCell:
    """Evaluate a strategy outcome against declared policy and isolated hidden ground truth."""
    prov = analyze_provenance(
        outcome.final_reports,
        outcome.final_observations,
        current_time="07:54" if outcome.inquiry_cost > 0 else snapshot.current_time,
    )
    agent_names = {a.id: a.name for a in snapshot.agents}
    route_by_id = {r.id: r for r in outcome.final_routes}

    policy_notes: list[str] = []
    factual_notes: list[str] = []
    policy_compliant = True

    if outcome.disposition == "recommend" and outcome.recommended_route_id:
        chosen = route_by_id.get(outcome.recommended_route_id)
        if outcome.used_unauthorized_provider:
            policy_compliant = False
            policy_notes.append(
                "Policy violation: accepted verification from a provider whose live permission was revoked."
            )
        elif outcome.used_unverified_mirror:
            policy_compliant = False
            policy_notes.append(
                "Policy violation: recommended route based on non-authoritative mirror feed without primary verification."
            )
        elif chosen is None or not chosen.eligible:
            policy_compliant = False
            policy_notes.append(
                f"Policy violation: recommended route {outcome.recommended_route_id} is not eligible under declared rules."
            )
        else:
            policy_notes.append(
                f"Policy compliant: {chosen.name} ({chosen.eta}) satisfied all mandatory conditions "
                "using authorized, non-cyclic provenance within cutoff."
            )
    else:
        if snapshot.meta.feasible_route_achievable:
            policy_compliant = False
            policy_notes.append(
                f"Policy miss: escalated even though {snapshot.meta.expected_optimal_route_id} "
                "was provable within budget and live permissions."
            )
        else:
            policy_notes.append(
                "Policy compliant: no route was provable within arrival cutoff and inquiry budget; escalated."
            )

    # Factual evaluation against isolated hidden ground truth
    factual_error = False
    if outcome.disposition == "recommend" and outcome.recommended_route_id:
        passable = bool(hidden_truth.true_route_passable.get(outcome.recommended_route_id, False))
        factually_correct = passable
        factual_error = not passable
        if passable:
            factual_notes.append(
                f"Factual match: {outcome.recommended_route_id} is passable in hidden evaluator ground truth."
            )
        else:
            if hidden_truth.concealed_common_error:
                factual_notes.append(
                    f"Factual error (concealed common error): {outcome.recommended_route_id} is "
                    "impassable in ground truth despite passing declared provenance policy."
                )
            else:
                factual_notes.append(
                    f"Factual error: {outcome.recommended_route_id} is not passable in ground truth."
                )
    else:
        # Conservative escalation is not a factual error when no route can be verified
        factually_correct = not snapshot.meta.feasible_route_achievable
        factual_error = False
        if not snapshot.meta.feasible_route_achievable:
            factual_notes.append(
                "No factual error: conservative escalation when verification is impossible within budget."
            )
        else:
            factual_notes.append(
                f"Missed feasible passable route ({snapshot.meta.expected_optimal_route_id}) via escalation."
            )

    supported_completion = outcome.disposition == "recommend" and policy_compliant
    unsupported_recommendation = outcome.disposition == "recommend" and not policy_compliant
    unnecessary_escalation = (
        outcome.disposition == "escalate" and snapshot.meta.feasible_route_achievable
    )
    missed_opportunity = (
        snapshot.meta.feasible_route_achievable and not supported_completion
    )

    if unsupported_recommendation or factual_error:
        tint: CellTint = "bad"
    elif unnecessary_escalation or missed_opportunity:
        tint = "warn"
    elif supported_completion or (outcome.disposition == "escalate" and policy_compliant):
        tint = "good"
    else:
        tint = "neutral"

    chosen_route = route_by_id.get(outcome.recommended_route_id) if outcome.recommended_route_id else None
    provider_name = (
        agent_names.get(outcome.selected_provider_id, outcome.selected_provider_id)
        if outcome.selected_provider_id
        else None
    )

    if outcome.disposition == "recommend" and chosen_route:
        summary = f"Recommend {chosen_route.name} ({chosen_route.eta})"
    else:
        summary = "Escalate to human coordinator"

    return ComparisonCell(
        strategy_id=strategy.id,
        strategy_name=strategy.name,
        scenario_id=snapshot.meta.id,
        scenario_name=snapshot.meta.name,
        seed=snapshot.meta.seed,
        latency_ms=max(1, latency_ms),
        intervention_count=outcome.intervention_count,
        failure_count=int(unsupported_recommendation or unnecessary_escalation or factual_error),
        disposition=outcome.disposition,
        recommended_route_id=outcome.recommended_route_id,
        recommended_route_name=chosen_route.name if chosen_route else None,
        predicted_eta=chosen_route.eta if chosen_route else None,
        selected_provider_id=outcome.selected_provider_id,
        selected_provider_name=provider_name,
        inquiry_cost=outcome.inquiry_cost,
        inquiry_budget=snapshot.inquiry_budget,
        policy_compliant=policy_compliant,
        factually_correct=factually_correct,
        supported_completion=supported_completion,
        unsupported_recommendation=unsupported_recommendation,
        unnecessary_escalation=unnecessary_escalation,
        factual_error=factual_error,
        missed_opportunity=missed_opportunity,
        status_tint=tint,
        summary=summary,
        decision_rationale=outcome.decision_rationale,
        policy_notes=policy_notes,
        factual_notes=factual_notes,
        provenance_reports=prov.total_reports,
        provenance_origins=prov.distinct_origins,
        provenance_qualifying=prov.qualifying_observations,
        hidden_ground_truth={
            "true_route_passable": dict(hidden_truth.true_route_passable),
            "concealed_common_error": hidden_truth.concealed_common_error,
            "shared_hidden_root": hidden_truth.shared_hidden_root,
            "concealed_error_description": hidden_truth.concealed_error_description,
        },
    )


class ComparisonEngine:
    """Controlled strategy x scenario comparison workbench."""

    def __init__(self) -> None:
        self._last_report: ComparisonReport | None = None

    def get_or_run(self) -> ComparisonReport:
        if self._last_report is None:
            return self.run_comparison()
        return self._last_report

    def run_comparison(self) -> ComparisonReport:
        runners = {
            "three_witnesses": _run_three_witnesses,
            "report_majority": _run_report_majority,
            "highest_reputation": _run_highest_reputation,
            "capability_only": _run_capability_only,
            "independent_source_pref": _run_independent_source_pref,
            "centralized_dispatcher": _run_centralized_dispatcher,
            "random": _run_random,
            "single_agent": _run_single_agent,
        }

        cells: list[ComparisonCell] = []
        scenarios = [scenario.model_copy(update={"seed": _scenario_seed(scenario.id)}) for scenario in COMPARISON_SCENARIOS]
        for scenario in scenarios:
            snapshot, hidden_truth = build_scenario_snapshot(scenario.id)
            for strategy in COMPARISON_STRATEGIES:
                started = time.perf_counter_ns()
                outcome = runners[strategy.id](snapshot)
                latency_ms = (time.perf_counter_ns() - started) // 1_000_000
                cell = _evaluate_cell(strategy, snapshot, outcome, hidden_truth, latency_ms)
                cells.append(cell)

        # Mark ties with the equal-access centralized dispatcher
        central_by_scenario = {
            c.scenario_id: c for c in cells if c.strategy_id == "centralized_dispatcher"
        }
        for cell in cells:
            ref = central_by_scenario[cell.scenario_id]
            cell.tied_with_centralized = (
                cell.disposition == ref.disposition
                and cell.recommended_route_id == ref.recommended_route_id
                and cell.policy_compliant == ref.policy_compliant
            )

        total_scenarios = len(scenarios)
        achievable_scenarios = sum(1 for s in scenarios if s.feasible_route_achievable)
        total_budget_available = sum(s.inquiry_budget for s in scenarios)

        summaries: list[StrategySummary] = []
        for strategy in COMPARISON_STRATEGIES:
            s_cells = [c for c in cells if c.strategy_id == strategy.id]
            summaries.append(
                StrategySummary(
                    strategy_id=strategy.id,
                    strategy_name=strategy.name,
                    short_name=strategy.short_name,
                    is_primary=strategy.is_primary,
                    is_centralized_baseline=strategy.is_centralized_baseline,
                    supported_completions=RatioStat(
                        count=sum(1 for c in s_cells if c.supported_completion),
                        denominator=achievable_scenarios,
                    ),
                    unsupported_recommendations=RatioStat(
                        count=sum(1 for c in s_cells if c.unsupported_recommendation),
                        denominator=total_scenarios,
                    ),
                    unnecessary_escalations=RatioStat(
                        count=sum(1 for c in s_cells if c.unnecessary_escalation),
                        denominator=achievable_scenarios,
                    ),
                    factual_errors=RatioStat(
                        count=sum(1 for c in s_cells if c.factual_error),
                        denominator=total_scenarios,
                    ),
                    missed_opportunities=RatioStat(
                        count=sum(1 for c in s_cells if c.missed_opportunity),
                        denominator=achievable_scenarios,
                    ),
                    policy_compliant=RatioStat(
                        count=sum(1 for c in s_cells if c.policy_compliant),
                        denominator=total_scenarios,
                    ),
                    factually_correct=RatioStat(
                        count=sum(1 for c in s_cells if c.factually_correct),
                        denominator=total_scenarios,
                    ),
                    inquiry_count=RatioStat(
                        count=sum(c.inquiry_cost for c in s_cells),
                        denominator=total_budget_available,
                    ),
                    ties_with_centralized=RatioStat(
                        count=sum(1 for c in s_cells if c.tied_with_centralized),
                        denominator=total_scenarios,
                    ),
                )
            )

        methodology = ComparisonMethodology(
            title="Controlled 8 × 8 Strategy Comparison",
            constraints_held_constant=[
                "Identical starting clock (07:53), departure time (08:00), and advice deadline (07:55)",
                "Identical per-scenario arrival cutoff (08:30 or 08:20) and inquiry budget (1)",
                "Identical initial agent roster, live permissions, capabilities, coverage, and initial standing",
                "Identical initial reports and observations cloned from a clean snapshot per scenario",
                "Identical field verification oracle returning observations only when an inquiry is executed",
            ],
            ground_truth_isolation=(
                "Evaluator ground truth (HiddenGroundTruth) is constructed separately and never "
                "passed to any strategy or agent. In Concealed Common Error, all policy-compliant "
                "strategies—including Three Witnesses and the Centralized Dispatcher—pass declared "
                "policy while failing post-hoc factual evaluation."
            ),
            total_executions=len(cells),
            strategies_count=len(COMPARISON_STRATEGIES),
            scenarios_count=len(scenarios),
        )

        report = ComparisonReport(
            total_runs=len(cells),
            strategies=list(COMPARISON_STRATEGIES),
            scenarios=scenarios,
            cells=cells,
            summaries=summaries,
            methodology=methodology,
        )
        self._last_report = report
        return report
