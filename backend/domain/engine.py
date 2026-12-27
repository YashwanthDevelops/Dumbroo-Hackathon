from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

from backend.ai.adapter import interpret_incident_reports
from backend.domain.evaluator import (
    HiddenGroundTruth,
    build_hidden_ground_truth,
    evaluate_run_policy_and_truth,
)
from backend.domain.identity import IdentityRegistry, has_permission
from backend.domain.models import (
    CollaborationRecord,
    ConditionStatus,
    EvaluationReport,
    Obligation,
    ObligationStatus,
    Observation,
    Recommendation,
    Report,
    RunEvent,
    RunState,
    RunStatus,
    SignedEnvelope,
)
from backend.domain.planner import plan_next_inquiry, required_permission_for_condition
from backend.domain.provenance import analyze_provenance, evaluate_routes, format_hhmm, parse_hhmm
from backend.domain.reputation import ReputationLedger
from backend.domain.seed import (
    presupplied_central_clearance,
    presupplied_riverside_authorization,
    presupplied_riverside_physical,
    produce_provider_observation,
    seed_agents,
    seed_concealed_common_error_evidence,
    seed_reference_evidence,
    seed_reference_routes,
)


SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "reference_morning",
        "name": "Morning run",
        "description": "08:30 cutoff, budget 1. Three stale Echo mirrors collapse to one source; Scout verifies Central.",
        "arrival_cutoff": "08:30",
        "inquiry_budget": 1,
        "presupplied_authorization": False,
        "presupplied_physical_status": False,
        "combined_riverside_provider": False,
    },
    {
        "id": "tight_cutoff",
        "name": "Tight cutoff",
        "description": "08:20 cutoff, budget 1. Central is too late and Riverside needs two checks; escalates with missing facts.",
        "arrival_cutoff": "08:20",
        "inquiry_budget": 1,
        "presupplied_authorization": False,
        "presupplied_physical_status": False,
        "combined_riverside_provider": False,
    },
    {
        "id": "auth_supplied",
        "name": "Auth known (08:20)",
        "description": "08:20 cutoff with pre-supplied Riverside bus authorization; Trace autonomously recruits Atlas.",
        "arrival_cutoff": "08:20",
        "inquiry_budget": 1,
        "presupplied_authorization": True,
        "presupplied_physical_status": False,
        "combined_riverside_provider": False,
    },
    {
        "id": "physical_supplied",
        "name": "Road clear (08:20)",
        "description": "08:20 cutoff with pre-supplied Riverside physical clearance; Trace autonomously recruits Civic.",
        "arrival_cutoff": "08:20",
        "inquiry_budget": 1,
        "presupplied_authorization": False,
        "presupplied_physical_status": True,
        "combined_riverside_provider": False,
    },
    {
        "id": "both_qualify",
        "name": "Both qualify (AE7)",
        "description": "08:30 cutoff where both Riverside (08:12) and Central (08:28) qualify; ready for in-session restriction supersession.",
        "arrival_cutoff": "08:30",
        "inquiry_budget": 1,
        "presupplied_authorization": True,
        "presupplied_physical_status": True,
        "combined_riverside_provider": False,
    },
    {
        "id": "concealed_common_error",
        "name": "Concealed error (AE5)",
        "description": "Two apparently distinct Riverside sources conceal a shared upstream error: passes policy, fails factual evaluation.",
        "arrival_cutoff": "08:30",
        "inquiry_budget": 1,
        "presupplied_authorization": False,
        "presupplied_physical_status": False,
        "combined_riverside_provider": False,
        "concealed_common_error": True,
    },
]


@dataclass
class RunRuntime:
    state: RunState
    hidden_truth: HiddenGroundTruth = field(
        default_factory=lambda: build_hidden_ground_truth(scenario_id="reference_morning")
    )
    identity: IdentityRegistry = field(default_factory=IdentityRegistry)
    ledger: ReputationLedger = field(default_factory=ReputationLedger)
    envelopes: list[SignedEnvelope] = field(default_factory=list)
    snapshots: list[dict[str, Any]] = field(default_factory=list)
    lock: threading.RLock = field(default_factory=threading.RLock)
    timeout_providers: set[str] = field(default_factory=set)
    timed_out_providers: set[str] = field(default_factory=set)
    inject_fault_at_step: str | None = None
    _seq: int = 0

    def next_seq(self) -> int:
        self._seq += 1
        return self._seq


class InvestigationEngine:
    """Step-by-step investigation orchestrator for Three Witnesses, One Source."""

    def __init__(self) -> None:
        self._runs: dict[str, RunRuntime] = {}

    def list_scenarios(self) -> list[dict[str, Any]]:
        return list(SCENARIOS)

    def create_run(
        self,
        *,
        scenario_id: str = "reference_morning",
        arrival_cutoff: str | None = None,
        inquiry_budget: int | None = None,
        presupplied_authorization: bool | None = None,
        presupplied_physical_status: bool | None = None,
        combined_riverside_provider: bool | None = None,
        concealed_common_error: bool | None = None,
        presupplied_observations: list[Observation] | None = None,
        presupplied_reports: list[Report] | None = None,
        rename_map: dict[str, str] | None = None,
        permission_overrides: dict[str, list[str]] | None = None,
        standing_overrides: dict[str, int] | None = None,
        timeout_providers: list[str] | None = None,
        inject_fault_at_step: str | None = None,
        continue_from_run_id: str | None = None,
        human_authorized: bool = False,
        shuffle_seed: int | None = None,
    ) -> RunState:
        prior_rt: RunRuntime | None = None
        if continue_from_run_id is not None:
            prior_rt = self._get_runtime(continue_from_run_id)
            if prior_rt.state.status == RunStatus.STOPPED and not human_authorized:
                raise PermissionError(
                    f"Run {continue_from_run_id} was stopped by human coordinator; "
                    "explicit human authorization (human_authorized=True) is required for a new run."
                )

        scenario_meta = next(
            (s for s in SCENARIOS if s["id"] == scenario_id),
            SCENARIOS[0],
        )
        run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        cutoff = arrival_cutoff or scenario_meta["arrival_cutoff"]
        budget = inquiry_budget if inquiry_budget is not None else scenario_meta["inquiry_budget"]
        pre_auth = (
            presupplied_authorization
            if presupplied_authorization is not None
            else bool(scenario_meta.get("presupplied_authorization", False))
        )
        pre_phys = (
            presupplied_physical_status
            if presupplied_physical_status is not None
            else bool(scenario_meta.get("presupplied_physical_status", False))
        )
        combined = (
            combined_riverside_provider
            if combined_riverside_provider is not None
            else bool(scenario_meta.get("combined_riverside_provider", False))
        )
        concealed = (
            concealed_common_error
            if concealed_common_error is not None
            else bool(scenario_meta.get("concealed_common_error", False))
        )

        agents = seed_agents(
            rename_map=rename_map,
            permission_overrides=permission_overrides,
            standing_overrides=None,
            shuffle_seed=shuffle_seed,
            combined_riverside_provider=combined,
        )

        # Carry forward earned standing & verified collaboration history on intentional continuation
        if prior_rt is not None:
            prior_by_id = {a.id: a for a in prior_rt.state.agents}
            for agent in agents:
                if agent.id in prior_by_id:
                    prior_agent = prior_by_id[agent.id]
                    agent.standing = prior_agent.standing
                    agent.completed_checks = prior_agent.completed_checks
                    agent.history = [h.model_copy(deep=True) for h in prior_agent.history]

        if standing_overrides:
            for agent in agents:
                if agent.id in standing_overrides:
                    agent.standing = max(0, min(100, int(standing_overrides[agent.id])))
        routes = seed_reference_routes()
        reports, observations = seed_reference_evidence()

        if pre_auth:
            observations.append(presupplied_riverside_authorization())
        if pre_phys:
            observations.append(presupplied_riverside_physical())
        if scenario_meta["id"] == "both_qualify":
            observations.append(presupplied_central_clearance())
        if concealed:
            ce_reports, ce_obs = seed_concealed_common_error_evidence()
            reports.extend(ce_reports)
            observations.extend(ce_obs)
        if presupplied_observations:
            observations.extend(presupplied_observations)
        if presupplied_reports:
            reports.extend(presupplied_reports)

        state = RunState(
            run_id=run_id,
            scenario_id=scenario_meta["id"],
            scenario_name=scenario_meta["name"],
            status=RunStatus.READY,
            current_time="07:53",
            departure_time="08:00",
            advice_deadline="07:55",
            arrival_cutoff=cutoff,
            inquiry_budget=budget,
            inquiries_used=0,
            presupplied_authorization=pre_auth,
            presupplied_physical_status=pre_phys,
            combined_riverside_provider=combined,
            routes=routes,
            agents=agents,
            reports=reports,
            observations=observations,
            continued_from_run_id=continue_from_run_id,
        )

        # Initial route evaluation before investigation
        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        hidden_truth = build_hidden_ground_truth(
            scenario_id=scenario_meta["id"],
            concealed_common_error=concealed,
        )
        runtime = RunRuntime(
            state=state,
            hidden_truth=hidden_truth,
            timeout_providers=set(timeout_providers or []),
            inject_fault_at_step=inject_fault_at_step,
        )
        for agent in state.agents:
            runtime.identity.register_agent(agent.id)

        self._record_event(
            runtime,
            event_type="run_created",
            actor="coordinator" if (prior_rt and prior_rt.state.status == RunStatus.STOPPED) else "relay",
            target="trace",
            title=(
                "Human-authorized new run initialized"
                if (prior_rt and prior_rt.state.status == RunStatus.STOPPED)
                else "Disruption review initialized"
            ),
            detail=(
                f"Cutoff {state.arrival_cutoff}, advice deadline {state.advice_deadline}, "
                f"budget {state.inquiry_budget}. 2 routes, {len(state.reports)} incoming reports."
                + (
                    f" Continued standing/history from {continue_from_run_id}."
                    if continue_from_run_id
                    else ""
                )
            ),
            data={
                "arrival_cutoff": state.arrival_cutoff,
                "inquiry_budget": state.inquiry_budget,
                "continued_from_run_id": continue_from_run_id,
                "human_authorized": human_authorized,
            },
        )
        self._runs[run_id] = runtime
        return runtime.state.model_copy(deep=True)

    def _get_runtime(self, run_id: str) -> RunRuntime:
        if run_id not in self._runs:
            raise KeyError(f"Unknown run_id: {run_id}")
        return self._runs[run_id]

    def get_run(self, run_id: str) -> RunState:
        return self._get_runtime(run_id).state.model_copy(deep=True)

    def get_events(self, run_id: str) -> list[RunEvent]:
        return [e.model_copy(deep=True) for e in self._get_runtime(run_id).state.events]

    def get_ledger(self, run_id: str) -> list[Any]:
        return [e.model_copy(deep=True) for e in self._get_runtime(run_id).ledger.entries]

    def get_envelopes(self, run_id: str) -> list[SignedEnvelope]:
        return [e.model_copy(deep=True) for e in self._get_runtime(run_id).envelopes]

    def evaluate_run(self, run_id: str) -> EvaluationReport:
        """Post-hoc evaluation comparing policy compliance against hidden evaluator ground truth."""
        rt = self._get_runtime(run_id)
        return evaluate_run_policy_and_truth(rt.state, rt.hidden_truth)

    def inject_stale_mirrors(
        self,
        run_id: str,
        *,
        count: int = 100,
        origin_id: str = "OBS-001",
    ) -> RunState:
        """AE4: Inject N stale mirror copies with refreshed publication times sharing the same origin."""
        rt = self._get_runtime(run_id)
        state = rt.state
        base_parent = next((r.id for r in reversed(state.reports) if r.origin_id == origin_id), None)
        start_idx = len(state.reports) + 1
        refreshed_times = ["07:52", "07:53"]

        for i in range(count):
            rep_num = start_idx + i
            rep_id = f"RPT-MIR-{rep_num:03d}"
            state.reports.append(
                Report(
                    id=rep_id,
                    reporter_id="echo",
                    reported_at=refreshed_times[i % len(refreshed_times)],
                    observation_id=origin_id,
                    derived_from_report_id=base_parent,
                    origin_id=origin_id,
                    text=(
                        f"Mirror copy #{i + 1}: Riverside Bridge eastbound caution "
                        f"(republished {refreshed_times[i % len(refreshed_times)]}, same upstream alert)."
                    ),
                )
            )

        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        self._record_event(
            rt,
            event_type="provenance_mutated",
            actor="echo",
            target="trace",
            title=f"Injected {count} stale mirror copies ({state.provenance.total_reports} total)",
            detail=(
                f"Collapsed {state.provenance.total_reports} reports -> "
                f"{state.provenance.distinct_origins} origin(s), "
                f"{state.provenance.qualifying_observations} qualifying current observation(s)."
            ),
            data={
                "action": "inject_stale_mirrors",
                "added": count,
                "total_reports": state.provenance.total_reports,
                "distinct_origins": state.provenance.distinct_origins,
                "qualifying_observations": state.provenance.qualifying_observations,
            },
        )
        return state.model_copy(deep=True)

    def add_distinct_observation(
        self,
        run_id: str,
        *,
        observation: Observation | None = None,
        report: Report | None = None,
    ) -> RunState:
        """AE4: Add a distinct current observation (defaulting to identical wording as RPT-001)."""
        rt = self._get_runtime(run_id)
        state = rt.state
        seq_n = len(state.observations) + 1
        identical_text = (
            state.reports[0].text
            if state.reports
            else "Morning traffic mirror #1: Riverside Bridge eastbound reported slow (republished 07:45)."
        )

        obs = observation or Observation(
            id=f"OBS-DISTINCT-{seq_n:02d}",
            source_agent_id="atlas",
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            status="clear",
            observed_at="07:52",
            expires_at="08:30",
            vehicle_classes=["bus", "car"],
            text=identical_text,
            origin_id=f"OBS-DISTINCT-{seq_n:02d}",
            authoritative=True,
        )
        rep = report or Report(
            id=f"RPT-DISTINCT-{len(state.reports) + 1:03d}",
            reporter_id=obs.source_agent_id,
            reported_at=obs.observed_at,
            observation_id=obs.id,
            origin_id=obs.origin_id or obs.id,
            text=obs.text,
        )

        state.observations.append(obs)
        state.reports.append(rep)
        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        self._record_event(
            rt,
            event_type="provenance_mutated",
            actor=obs.source_agent_id,
            target="trace",
            title=f"Added distinct current observation {obs.id} (identical wording)",
            detail=(
                f"Now {state.provenance.total_reports} reports, "
                f"{state.provenance.distinct_origins} distinct origins, "
                f"{state.provenance.qualifying_observations} qualifying current observation(s)."
            ),
            data={
                "action": "add_distinct_observation",
                "observation_id": obs.id,
                "report_id": rep.id,
                "total_reports": state.provenance.total_reports,
                "distinct_origins": state.provenance.distinct_origins,
                "qualifying_observations": state.provenance.qualifying_observations,
            },
        )
        return state.model_copy(deep=True)

    def inject_broken_ancestry(
        self,
        run_id: str,
        *,
        mode: str = "missing",
    ) -> RunState:
        """AE5: Inject missing or cyclic ancestry records; must add zero corroboration."""
        rt = self._get_runtime(run_id)
        state = rt.state
        suffix = uuid.uuid4().hex[:4].upper()

        if mode == "cycle":
            obs_a = f"OBS-CYC-A-{suffix}"
            obs_b = f"OBS-CYC-B-{suffix}"
            rpt_a = f"RPT-CYC-A-{suffix}"
            rpt_b = f"RPT-CYC-B-{suffix}"
            state.observations.extend(
                [
                    Observation(
                        id=obs_a,
                        source_agent_id="echo",
                        segment="riverside_bridge",
                        direction="eastbound",
                        kind="physical_obstruction",
                        status="clear",
                        observed_at="07:52",
                        expires_at="08:30",
                        vehicle_classes=["bus", "car"],
                        text="Circular claim A: Riverside Bridge eastbound clear (cites B).",
                        origin_id=None,
                        derived_from_id=obs_b,
                        authoritative=True,
                    ),
                    Observation(
                        id=obs_b,
                        source_agent_id="echo",
                        segment="riverside_bridge",
                        direction="eastbound",
                        kind="physical_obstruction",
                        status="clear",
                        observed_at="07:52",
                        expires_at="08:30",
                        vehicle_classes=["bus", "car"],
                        text="Circular claim B: Riverside Bridge eastbound clear (cites A).",
                        origin_id=None,
                        derived_from_id=obs_a,
                        authoritative=True,
                    ),
                ]
            )
            state.reports.extend(
                [
                    Report(
                        id=rpt_a,
                        reporter_id="echo",
                        reported_at="07:52",
                        observation_id=obs_a,
                        derived_from_report_id=rpt_b,
                        origin_id=None,
                        text="Circular report A citing report B.",
                    ),
                    Report(
                        id=rpt_b,
                        reporter_id="echo",
                        reported_at="07:52",
                        observation_id=obs_b,
                        derived_from_report_id=rpt_a,
                        origin_id=None,
                        text="Circular report B citing report A.",
                    ),
                ]
            )
            title = "Injected cyclic ancestry (2 reports, 2 observations)"
        else:
            obs_id = f"OBS-MISS-{suffix}"
            rpt_id = f"RPT-MISS-{suffix}"
            state.observations.append(
                Observation(
                    id=obs_id,
                    source_agent_id="echo",
                    segment="riverside_bridge",
                    direction="eastbound",
                    kind="physical_obstruction",
                    status="clear",
                    observed_at="07:52",
                    expires_at="08:30",
                    vehicle_classes=["bus", "car"],
                    text="Unattributed claim: Riverside Bridge eastbound clear (missing ancestry).",
                    origin_id=None,
                    derived_from_id=None,
                    authoritative=True,
                )
            )
            state.reports.append(
                Report(
                    id=rpt_id,
                    reporter_id="echo",
                    reported_at="07:52",
                    observation_id=None,
                    derived_from_report_id=None,
                    origin_id=None,
                    text="Unattributed report with missing upstream ancestry.",
                )
            )
            title = "Injected missing-ancestry claim (1 report, 1 observation)"

        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        self._record_event(
            rt,
            event_type="provenance_mutated",
            actor="trace",
            target="echo",
            title=title,
            detail=(
                f"Quarantined {len(state.provenance.cyclic_or_missing_reports)} report(s) and "
                f"{len(state.provenance.cyclic_or_missing_observations)} observation(s); "
                "zero corroboration added."
            ),
            data={
                "action": f"inject_{mode}_ancestry",
                "cyclic_or_missing_reports": state.provenance.cyclic_or_missing_reports,
                "cyclic_or_missing_observations": state.provenance.cyclic_or_missing_observations,
                "qualifying_observations": state.provenance.qualifying_observations,
            },
        )
        return state.model_copy(deep=True)

    def replay_run(self, run_id: str) -> dict[str, Any]:
        """Strictly read-only replay: returns ordered events and snapshots without mutating state."""
        rt = self._get_runtime(run_id)
        return {
            "run_id": rt.state.run_id,
            "read_only": True,
            "status": rt.state.status.value,
            "events": [e.model_copy(deep=True).model_dump() for e in rt.state.events],
            "ledger": [l.model_copy(deep=True).model_dump() for l in rt.ledger.entries],
            "snapshots": list(rt.snapshots),
        }

    def update_agent_permissions(
        self, run_id: str, agent_id: str, permissions: list[str]
    ) -> RunState:
        """Update an agent's live permissions (enforced at discovery, assignment, acceptance)."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            agent = self._find_agent(rt.state, agent_id)
            old_perms = list(agent.permissions)
            agent.permissions = list(permissions)
            self._record_event(
                rt,
                event_type="permissions_updated",
                actor="coordinator",
                target=agent.id,
                title=f"Permissions updated for {agent.name}",
                detail=f"{old_perms} -> {agent.permissions}",
                data={"agent_id": agent.id, "before": old_perms, "after": agent.permissions},
            )
            return rt.state.model_copy(deep=True)

    def apply_correction(
        self,
        run_id: str,
        observation: Observation,
        reason: str | None = None,
    ) -> RunState:
        """Apply an in-session material correction (e.g., new overlapping bus restriction).

        If the current recommendation is invalidated, marks it superseded, preserves it in
        `superseded_recommendations`, and falls back to an unaffected eligible route (e.g., Central)
        or escalates if no fallback route qualifies.
        """
        rt = self._get_runtime(run_id)
        state = rt.state

        if state.status in (RunStatus.STOPPED, RunStatus.FAILED):
            self._record_event(
                rt,
                event_type="correction_ignored_after_stop",
                actor=observation.source_agent_id,
                target="relay",
                title="Material correction audited without mutating stopped/failed run",
                detail=f"Ignored {observation.id} because run status is {state.status.value}.",
                data={"observation_id": observation.id},
            )
            return state.model_copy(deep=True)

        if parse_hhmm(observation.observed_at) > parse_hhmm(state.current_time):
            state.current_time = observation.observed_at

        state.observations.append(observation)
        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        self._record_event(
            rt,
            event_type="material_correction_received",
            actor=observation.source_agent_id,
            target="relay",
            title=f"Material correction received ({observation.id})",
            detail=observation.text,
            data={"observation_id": observation.id, "status": observation.status, "segment": observation.segment},
        )

        # Check if an active recommendation needs supersession
        if state.recommendation and state.recommendation.disposition == "recommend":
            current_route = next(
                (r for r in state.routes if r.id == state.recommendation.route_id), None
            )
            eligible_routes = sorted(
                [r for r in state.routes if r.eligible],
                key=lambda r: (parse_hhmm(r.eta), r.id),
            )
            best_eligible = eligible_routes[0] if eligible_routes else None

            invalidated = current_route is None or not current_route.eligible
            strictly_better_available = (
                best_eligible is not None
                and current_route is not None
                and best_eligible.id != current_route.id
                and parse_hhmm(best_eligible.eta) < parse_hhmm(current_route.eta)
            )

            if invalidated or strictly_better_available:
                superseded_reason = (
                    reason
                    or f"Superseded by material correction {observation.id}: {observation.text}"
                )
                prior = state.recommendation.model_copy(deep=True)
                prior.superseded = True
                prior.superseded_reason = superseded_reason
                state.superseded_recommendations.append(prior)

                self._record_event(
                    rt,
                    event_type="advice_superseded",
                    actor="relay",
                    target="coordinator",
                    title=f"Superseded {prior.route_name} ({prior.predicted_eta}) advice",
                    detail=superseded_reason,
                    data={"superseded_route_id": prior.route_id, "observation_id": observation.id},
                )

                if best_eligible is not None:
                    losers = [r for r in state.routes if r.id != best_eligible.id]
                    reasons_lost = [
                        f"{r.name} ({r.eta}): {r.exclusion_reason or 'Slower than recommended route'}"
                        for r in losers
                    ]
                    state.recommendation = Recommendation(
                        disposition="recommend",
                        route_id=best_eligible.id,
                        route_name=best_eligible.name,
                        predicted_eta=best_eligible.eta,
                        valid_until=state.advice_deadline,
                        summary=(
                            f"Fallback recommendation: {best_eligible.name} (ETA {best_eligible.eta}). "
                            f"Prior {prior.route_name} advice was superseded by {observation.id}; "
                            f"{best_eligible.name} remains unaffected and eligible."
                        ),
                        reasons_alternatives_lost=reasons_lost,
                        unresolved_facts=self._unresolved_summary(state),
                    )
                    state.status = RunStatus.RECOMMENDED
                    self._record_event(
                        rt,
                        event_type="recommendation_issued",
                        actor="relay",
                        target="coordinator",
                        title=f"Fallback: Recommend {best_eligible.name} (ETA {best_eligible.eta})",
                        detail=state.recommendation.summary,
                        data={"route_id": best_eligible.id, "eta": best_eligible.eta, "fallback": True},
                    )
                else:
                    reasons_lost = [
                        f"{r.name} ({r.eta}): {r.exclusion_reason}" for r in state.routes
                    ]
                    state.recommendation = Recommendation(
                        disposition="escalate",
                        valid_until=state.advice_deadline,
                        summary=(
                            f"Escalate to human coordinator: prior {prior.route_name} advice was "
                            f"superseded by {observation.id} and no unaffected fallback route qualifies."
                        ),
                        reasons_alternatives_lost=reasons_lost,
                        unresolved_facts=self._unresolved_summary(state),
                        next_useful_check=(
                            "Verify whether an unaffected alternate route can be cleared before departure."
                        ),
                    )
                    state.status = RunStatus.ESCALATED
                    self._record_event(
                        rt,
                        event_type="escalation_issued",
                        actor="relay",
                        target="coordinator",
                        title="Escalated after advice supersession",
                        detail=state.recommendation.summary,
                        data={"superseded_route_id": prior.route_id},
                    )

        return state.model_copy(deep=True)

    def pause_run(self, run_id: str) -> RunState:
        """Pause an active investigation without terminating or cancelling obligations."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state
            if state.status in (
                RunStatus.RECOMMENDED,
                RunStatus.ESCALATED,
                RunStatus.STOPPED,
                RunStatus.FAILED,
            ):
                return state.model_copy(deep=True)
            if not state.paused:
                state.paused = True
                self._record_event(
                    rt,
                    event_type="run_paused",
                    actor="coordinator",
                    target="relay",
                    title="Investigation paused",
                    detail=f"Paused at state '{state.status.value}'; step or resume to continue.",
                )
            return state.model_copy(deep=True)

    def resume_run(self, run_id: str) -> RunState:
        """Resume a paused investigation. Stopped runs cannot be resumed."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state
            if state.status == RunStatus.STOPPED:
                raise PermissionError(
                    "Cannot resume a stopped run; explicit human authorization is required for a new run."
                )
            if state.status in (RunStatus.RECOMMENDED, RunStatus.ESCALATED, RunStatus.FAILED):
                return state.model_copy(deep=True)
            if state.paused:
                state.paused = False
                self._record_event(
                    rt,
                    event_type="run_resumed",
                    actor="coordinator",
                    target="relay",
                    title="Investigation resumed",
                    detail=f"Resumed from state '{state.status.value}'.",
                )
            return state.model_copy(deep=True)

    def stop_run(self, run_id: str) -> RunState:
        """Human Stop: serialized against result commits; cancels pending work and blocks advice/credit."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state
            if state.status in (
                RunStatus.RECOMMENDED,
                RunStatus.ESCALATED,
                RunStatus.STOPPED,
                RunStatus.FAILED,
            ):
                return state.model_copy(deep=True)

            state.stop_requested = True
            state.paused = False
            state.requires_human_authorization = True
            cancelled_obligation_id: str | None = None
            if state.pending_obligation_id:
                for ob in state.obligations:
                    if ob.id == state.pending_obligation_id and ob.status == ObligationStatus.OPEN:
                        ob.status = ObligationStatus.CANCELLED
                        cancelled_obligation_id = ob.id
                state.pending_obligation_id = None

            state.status = RunStatus.STOPPED
            state.recommendation = Recommendation(
                disposition="stopped",
                valid_until=state.advice_deadline,
                summary=(
                    "Investigation stopped by human coordinator. Prior record preserved; "
                    "no dispatch advice issued. Explicit human authorization is required for a new run."
                ),
                unresolved_facts=self._unresolved_summary(state),
            )
            self._record_event(
                rt,
                event_type="run_stopped",
                actor="coordinator",
                target="relay",
                title="Human Stop activated",
                detail=(
                    f"Cancelled pending obligation {cancelled_obligation_id}; further delegation, "
                    "advice, automatic restart, and late credit blocked."
                    if cancelled_obligation_id
                    else "Further delegation, advice, automatic restart, and late credit blocked."
                ),
                data={
                    "cancelled_obligation_id": cancelled_obligation_id,
                    "requires_human_authorization": True,
                },
            )
            return state.model_copy(deep=True)

    def deliver_late_reply(
        self,
        run_id: str,
        *,
        obligation_id: str | None = None,
        provider_id: str | None = None,
        observation: Observation | None = None,
    ) -> RunState:
        """AE9: Deliver a valid HMAC-signed late reply after Stop/timeout/failure.

        Serialized under rt.lock so a late reply after Stop is audited cleanly without
        mutating disposition, routes, observations, standing/ledger, or triggering restart/replanning.
        """
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state
            target_ob: Obligation | None = None
            if obligation_id:
                target_ob = next((o for o in state.obligations if o.id == obligation_id), None)
            if target_ob is None:
                target_ob = next(
                    (
                        o
                        for o in reversed(state.obligations)
                        if o.status in (ObligationStatus.CANCELLED, ObligationStatus.TIMED_OUT)
                    ),
                    state.obligations[-1] if state.obligations else None,
                )

            resolved_provider_id = provider_id or (target_ob.provider_id if target_ob else "scout")
            provider = self._find_agent(state, resolved_provider_id)
            ob_id = target_ob.id if target_ob else obligation_id

            late_time = format_hhmm(parse_hhmm(state.current_time) + 1)
            obs = observation or produce_provider_observation(
                provider_id=provider.id,
                segment=target_ob.segment if target_ob else "central_stop",
                direction=target_ob.direction if target_ob else "stop",
                kind=target_ob.kind if target_ob else "stop_clearance",
                observed_at=late_time,
            )

            env = self._send_signed_message(
                rt,
                sender_id=provider.id,
                recipient_id="trace",
                obligation_id=ob_id,
                payload={
                    "action": "submit_late_observation",
                    "obligation_id": ob_id,
                    "observation": obs.model_dump(),
                },
            )

            effect = (
                "ignored_after_stop"
                if (state.status == RunStatus.STOPPED or state.stop_requested)
                else "ignored_after_terminal_or_timeout"
            )
            self._record_event(
                rt,
                event_type="late_reply_audited",
                actor=provider.id,
                target="trace",
                title=f"Audited valid late reply from {provider.name} (no effect)",
                detail=(
                    f"Valid HMAC-signed positive reply ({obs.id}) for {ob_id or 'cancelled check'} "
                    f"was audited under status '{state.status.value}'; no replacement delegation, "
                    "no recommendation change, no standing credit, and no restart occurred."
                ),
                data={
                    "obligation_id": ob_id,
                    "message_id": env.message_id,
                    "hmac_verified": True,
                    "observation_id": obs.id,
                    "provider_id": provider.id,
                    "effect": effect,
                    "credit_awarded": 0,
                },
            )
            return state.model_copy(deep=True)

    def timeout_pending_obligation(
        self,
        run_id: str,
        *,
        reason: str | None = None,
    ) -> RunState:
        """AE8: Trigger a provider timeout on the currently pending obligation."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state
            if state.status != RunStatus.AWAITING_RESPONSE or not state.pending_obligation_id:
                return state.model_copy(deep=True)
            self._handle_provider_timeout(rt, reason=reason)
            return state.model_copy(deep=True)

    def inject_fault(
        self,
        run_id: str,
        *,
        reason: str = "Injected system fault in verification pipeline",
    ) -> RunState:
        """AE8: Transition an active run into an explicit FAILED state distinct from escalation."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state
            if state.status in (RunStatus.STOPPED, RunStatus.FAILED):
                return state.model_copy(deep=True)

            cancelled_obligation_id: str | None = None
            if state.pending_obligation_id:
                for ob in state.obligations:
                    if ob.id == state.pending_obligation_id and ob.status == ObligationStatus.OPEN:
                        ob.status = ObligationStatus.CANCELLED
                        cancelled_obligation_id = ob.id
                state.pending_obligation_id = None

            state.paused = False
            state.status = RunStatus.FAILED
            state.error_message = reason
            state.recommendation = Recommendation(
                disposition="failed",
                valid_until=state.advice_deadline,
                summary=(
                    f"System failure: {reason}. This is a failed run distinct from escalation "
                    "and does not constitute route advice; retry in a new run."
                ),
                unresolved_facts=self._unresolved_summary(state),
            )
            self._record_event(
                rt,
                event_type="system_fault",
                actor="system",
                target="relay",
                title="System failure encountered",
                detail=reason,
                data={
                    "error_message": reason,
                    "cancelled_obligation_id": cancelled_obligation_id,
                    "distinct_from_escalation": True,
                },
            )
            return state.model_copy(deep=True)

    def step_run(self, run_id: str) -> RunState:
        """Advance the investigation by one deterministic state-machine step."""
        rt = self._get_runtime(run_id)
        with rt.lock:
            state = rt.state

            if state.status in (
                RunStatus.RECOMMENDED,
                RunStatus.ESCALATED,
                RunStatus.STOPPED,
                RunStatus.FAILED,
            ):
                return state.model_copy(deep=True)

            if rt.inject_fault_at_step and rt.inject_fault_at_step == state.status.value:
                return self.inject_fault(
                    run_id,
                    reason=f"Injected system fault during '{state.status.value}' stage",
                )

            if state.status == RunStatus.READY:
                self._step_interpret(rt)
            elif state.status == RunStatus.INTERPRETING:
                self._step_investigate(rt)
            elif state.status == RunStatus.INVESTIGATING:
                self._step_discover(rt)
            elif state.status == RunStatus.DISCOVERING:
                self._step_assign(rt)
            elif state.status == RunStatus.AWAITING_RESPONSE:
                self._step_verify(rt)
            elif state.status == RunStatus.VERIFYING:
                self._step_reassess(rt)
            elif state.status == RunStatus.REASSESSING:
                self._step_finalize(rt)

            return state.model_copy(deep=True)

    def execute_run(self, run_id: str) -> RunState:
        """Advance the run until it reaches a terminal state or is paused."""
        rt = self._get_runtime(run_id)
        guard = 0
        while guard < 25:
            with rt.lock:
                if rt.state.paused or rt.state.status in (
                    RunStatus.RECOMMENDED,
                    RunStatus.ESCALATED,
                    RunStatus.STOPPED,
                    RunStatus.FAILED,
                ):
                    return rt.state.model_copy(deep=True)
                self.step_run(run_id)
            guard += 1
        with rt.lock:
            return rt.state.model_copy(deep=True)

    # ── State-machine step implementations ─────────────────────────────

    def _step_interpret(self, rt: RunRuntime) -> None:
        state = rt.state
        state.status = RunStatus.INTERPRETING

        # Relay signs dispatch request to Trace
        env = self._send_signed_message(
            rt,
            sender_id="relay",
            recipient_id="trace",
            payload={
                "action": "start_investigation",
                "arrival_cutoff": state.arrival_cutoff,
                "advice_deadline": state.advice_deadline,
                "inquiry_budget": state.inquiry_budget,
            },
        )

        state.ai_trace = interpret_incident_reports(
            scenario_id=state.scenario_id,
            reports=state.reports,
            arrival_cutoff=state.arrival_cutoff,
            inquiry_budget=state.inquiry_budget,
        )

        self._record_event(
            rt,
            event_type="ai_interpreted",
            actor="relay",
            target="trace",
            title="Relay dispatched review to Trace",
            detail=state.ai_trace.interpretation,
            data={"message_id": env.message_id, "hmac_verified": True, "ai_mode": state.ai_trace.mode},
        )

    def _step_investigate(self, rt: RunRuntime) -> None:
        state = rt.state
        state.status = RunStatus.INVESTIGATING

        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        self._record_event(
            rt,
            event_type="provenance_collapsed",
            actor="trace",
            target="echo",
            title=(
                f"Collapsed {state.provenance.total_reports} reports to "
                f"{state.provenance.distinct_origins} upstream source"
                + ("s" if state.provenance.distinct_origins != 1 else "")
            ),
            detail=(
                f"{state.provenance.total_reports} report(s) traced to "
                f"{state.provenance.distinct_origins} distinct origin(s). "
                f"Qualifying current observations: {state.provenance.qualifying_observations}. "
                f"Quarantined cyclic/missing: "
                f"{len(state.provenance.cyclic_or_missing_reports)} report(s), "
                f"{len(state.provenance.cyclic_or_missing_observations)} observation(s)."
            ),
            data=state.provenance.model_dump(),
        )

    def _step_discover(self, rt: RunRuntime) -> None:
        state = rt.state
        state.status = RunStatus.DISCOVERING

        remaining_budget = state.inquiry_budget - state.inquiries_used
        selected, conditions, evaluations = plan_next_inquiry(
            routes=state.routes,
            agents=state.agents,
            current_time=state.current_time,
            advice_deadline=state.advice_deadline,
            arrival_cutoff=state.arrival_cutoff,
            remaining_budget=remaining_budget,
        )
        state.candidates = evaluations

        if selected is None:
            already_eligible = [r for r in state.routes if r.eligible]
            if already_eligible:
                best = min(already_eligible, key=lambda r: (parse_hhmm(r.eta), r.id))
                self._record_event(
                    rt,
                    event_type="discovery_none",
                    actor="trace",
                    target="relay",
                    title=f"{best.name} already qualifies; no faster inquiry needed",
                    detail=(
                        f"{best.name} (ETA {best.eta}) already meets all mandatory conditions "
                        f"and no strictly faster route can be established within budget {remaining_budget}."
                    ),
                    data={"candidates": [c.model_dump() for c in evaluations]},
                )
            else:
                self._record_event(
                    rt,
                    event_type="discovery_none",
                    actor="trace",
                    target="relay",
                    title="No feasible inquiry within cutoff and budget",
                    detail=(
                        f"With cutoff {state.arrival_cutoff} and remaining budget {remaining_budget}, "
                        "no authorized provider sequence can establish an eligible route in time."
                    ),
                    data={"candidates": [c.model_dump() for c in evaluations]},
                )
            state.status = RunStatus.REASSESSING
            return

        self._record_event(
            rt,
            event_type="partner_discovered",
            actor="trace",
            target=selected.id,
            title=f"Selected {selected.name} (rep {selected.standing})",
            detail=(
                f"Autonomous discovery chose {selected.name} to resolve "
                f"{', '.join(c.kind.replace('_', ' ') for c in conditions)} "
                f"within budget {remaining_budget}."
            ),
            data={
                "selected_agent_id": selected.id,
                "selected_agent_name": selected.name,
                "condition_ids": [c.id for c in conditions],
                "candidates": [c.model_dump() for c in evaluations],
            },
        )

    def _step_assign(self, rt: RunRuntime) -> None:
        state = rt.state
        selected_eval = next((c for c in state.candidates if c.selected), None)
        if selected_eval is None:
            state.status = RunStatus.REASSESSING
            return

        provider = self._find_agent(state, selected_eval.agent_id)
        trace_agent = self._find_agent(state, "trace")

        # Enforce live permissions at assignment
        if not has_permission(trace_agent, "obligation:issue"):
            state.status = RunStatus.REASSESSING
            self._record_event(
                rt,
                event_type="assignment_blocked",
                actor="trace",
                target=provider.id,
                title="Assignment blocked: Trace lacks obligation:issue",
                detail="Live permission check failed at assignment.",
            )
            return

        target_conds = [
            c
            for r in state.routes
            for c in r.conditions
            if c.id in selected_eval.resolves_conditions
        ]
        if not target_conds:
            state.status = RunStatus.REASSESSING
            return

        for cond in target_conds:
            req_perm = required_permission_for_condition(cond)
            if not has_permission(provider, req_perm):
                state.status = RunStatus.INVESTIGATING
                self._record_event(
                    rt,
                    event_type="assignment_blocked",
                    actor="trace",
                    target=provider.id,
                    title=f"Assignment blocked: {provider.name} lacks {req_perm}",
                    detail="Live permission check failed at assignment; re-evaluating candidates.",
                )
                return

        primary = target_conds[0]
        target_kinds = [c.kind for c in target_conds]
        obligation = Obligation(
            id=f"OBL-{uuid.uuid4().hex[:6].upper()}",
            run_id=state.run_id,
            issuer_id="trace",
            provider_id=provider.id,
            condition_ids=[c.id for c in target_conds],
            segment=primary.segment,
            direction=primary.direction,
            kind=primary.kind,
            kinds=target_kinds,
            deadline=state.advice_deadline,
            status=ObligationStatus.OPEN,
        )
        state.obligations.append(obligation)
        state.pending_obligation_id = obligation.id
        state.inquiries_used += 1
        state.status = RunStatus.AWAITING_RESPONSE

        env = self._send_signed_message(
            rt,
            sender_id="trace",
            recipient_id=provider.id,
            obligation_id=obligation.id,
            payload={
                "action": "verify_condition",
                "obligation_id": obligation.id,
                "segment": obligation.segment,
                "direction": obligation.direction,
                "kind": obligation.kind,
                "kinds": target_kinds,
                "deadline": obligation.deadline,
            },
        )

        kinds_label = " & ".join(k.replace("_", " ") for k in target_kinds)
        self._record_event(
            rt,
            event_type="obligation_assigned",
            actor="trace",
            target=provider.id,
            title=f"Delegated {kinds_label} to {provider.name}",
            detail=(
                f"Signed obligation {obligation.id} for {obligation.segment} "
                f"(budget {state.inquiries_used}/{state.inquiry_budget})."
            ),
            data={
                "obligation_id": obligation.id,
                "message_id": env.message_id,
                "hmac_verified": True,
                "provider_id": provider.id,
                "kinds": target_kinds,
            },
        )

    def _handle_provider_timeout(self, rt: RunRuntime, *, reason: str | None = None) -> None:
        state = rt.state
        if not state.pending_obligation_id:
            state.status = RunStatus.REASSESSING
            return

        obligation = next(o for o in state.obligations if o.id == state.pending_obligation_id)
        provider = self._find_agent(state, obligation.provider_id)

        new_min = parse_hhmm(state.current_time) + max(1, provider.response_minutes)
        state.current_time = format_hhmm(new_min)

        obligation.status = ObligationStatus.TIMED_OUT
        state.pending_obligation_id = None
        rt.timed_out_providers.add(provider.id)
        provider.available = False
        state.status = RunStatus.VERIFYING

        detail = reason or (
            f"{provider.name} did not respond before timeout on {obligation.id} "
            f"(budget {state.inquiries_used}/{state.inquiry_budget}); no evidence or credit recorded."
        )
        self._record_event(
            rt,
            event_type="provider_timeout",
            actor=provider.id,
            target="trace",
            title=f"{provider.name} timed out on {obligation.id}",
            detail=detail,
            data={
                "obligation_id": obligation.id,
                "provider_id": provider.id,
                "inquiries_used": state.inquiries_used,
                "inquiry_budget": state.inquiry_budget,
            },
        )

    def _step_verify(self, rt: RunRuntime) -> None:
        state = rt.state
        if not state.pending_obligation_id:
            state.status = RunStatus.REASSESSING
            return

        obligation = next(o for o in state.obligations if o.id == state.pending_obligation_id)
        provider = self._find_agent(state, obligation.provider_id)

        if provider.id in rt.timeout_providers:
            self._handle_provider_timeout(rt)
            return

        # Advance simulated clock by provider response time
        new_min = parse_hhmm(state.current_time) + max(1, provider.response_minutes)
        state.current_time = format_hhmm(new_min)

        target_conds = [
            c
            for r in state.routes
            for c in r.conditions
            if c.id in obligation.condition_ids
        ]
        target_kinds = obligation.kinds or [c.kind for c in target_conds] or [obligation.kind]

        produced_obs: list[Observation] = []
        for idx, cond in enumerate(target_conds):
            obs = produce_provider_observation(
                provider_id=provider.id,
                segment=cond.segment,
                direction=cond.direction,
                kind=cond.kind,
                observed_at=state.current_time,
            )
            produced_obs.append(obs)
        if not produced_obs:
            produced_obs.append(
                produce_provider_observation(
                    provider_id=provider.id,
                    segment=obligation.segment,
                    direction=obligation.direction,
                    kind=obligation.kind,
                    observed_at=state.current_time,
                )
            )

        primary_obs = produced_obs[0]
        env = self._send_signed_message(
            rt,
            sender_id=provider.id,
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={
                "action": "submit_observation",
                "obligation_id": obligation.id,
                "observation": primary_obs.model_dump(),
                "observations": [o.model_dump() for o in produced_obs],
            },
        )

        # Enforce live permission at acceptance for every condition in the obligation
        missing_perms = [
            f"verify:{k}" for k in target_kinds if not has_permission(provider, f"verify:{k}")
        ]
        if missing_perms:
            obligation.status = ObligationStatus.REJECTED
            state.pending_obligation_id = None
            # Transition to VERIFYING so _step_reassess evaluates replanning (e.g., Nova if timely)
            state.status = RunStatus.VERIFYING
            self._record_event(
                rt,
                event_type="acceptance_rejected",
                actor="trace",
                target=provider.id,
                title=f"Rejected {provider.name}'s response (permission revoked)",
                detail=(
                    f"{provider.name} no longer holds live permission {', '.join(missing_perms)} "
                    "at acceptance; triggering reassessment/replanning."
                ),
                data={
                    "obligation_id": obligation.id,
                    "message_id": env.message_id,
                    "missing_permissions": missing_perms,
                },
            )
            return

        # Independent review: provider owner != Trace owner
        trace_agent = self._find_agent(state, "trace")
        if provider.owner == trace_agent.owner:
            obligation.status = ObligationStatus.REJECTED
            state.pending_obligation_id = None
            state.status = RunStatus.VERIFYING
            self._record_event(
                rt,
                event_type="acceptance_rejected",
                actor="trace",
                target=provider.id,
                title="Rejected response: lacks independent review",
                detail="Provider shares an agent owner with the reviewer.",
            )
            return

        # Accept observations and award +5 standing once in append-only ledger
        state.observations.extend(produced_obs)
        obligation.status = ObligationStatus.ACCEPTED
        state.pending_obligation_id = None
        state.status = RunStatus.VERIFYING

        obs_ids_label = ", ".join(o.id for o in produced_obs)
        kinds_label = " & ".join(k.replace("_", " ") for k in target_kinds)
        ledger_entry = rt.ledger.award_completion(
            run_id=state.run_id,
            agent=provider,
            capability=obligation.kind,
            obligation_id=obligation.id,
            timestamp=state.current_time,
            delta=5,
            reason=f"Verified {kinds_label} via {obs_ids_label} ({obligation.id})",
        )
        state.ledger = rt.ledger.entries
        provider.history.append(
            CollaborationRecord(
                run_id=state.run_id,
                partner_id="trace",
                task=f"Verify {kinds_label} on {obligation.segment}",
                outcome=f"Verified {obs_ids_label} (+5)",
                timestamp=state.current_time,
            )
        )

        self._record_event(
            rt,
            event_type="evidence_verified",
            actor=provider.id,
            target="trace",
            title=f"{provider.name} verified {obs_ids_label} (+5 rep)",
            detail=(
                f"{'; '.join(o.text for o in produced_obs)} Standing {ledger_entry.before} -> {ledger_entry.after}."
                if ledger_entry
                else "; ".join(o.text for o in produced_obs)
            ),
            data={
                "observation_id": primary_obs.id,
                "observation_ids": [o.id for o in produced_obs],
                "obligation_id": obligation.id,
                "message_id": env.message_id,
                "hmac_verified": True,
                "ledger_entry": ledger_entry.model_dump() if ledger_entry else None,
            },
        )

    def _step_reassess(self, rt: RunRuntime) -> None:
        state = rt.state
        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        # If budget remains and a faster route could still be investigated, loop back to discovery
        remaining_budget = state.inquiry_budget - state.inquiries_used
        remaining_minutes = parse_hhmm(state.advice_deadline) - parse_hhmm(state.current_time)
        if remaining_budget > 0 and remaining_minutes > 0:
            eligible_routes = [r for r in state.routes if r.eligible]
            faster_unresolved = [
                r
                for r in state.routes
                if not r.eligible
                and parse_hhmm(r.eta) <= parse_hhmm(state.arrival_cutoff)
                and not any(c.status == ConditionStatus.RULED_OUT for c in r.conditions)
                and (not eligible_routes or parse_hhmm(r.eta) < min(parse_hhmm(e.eta) for e in eligible_routes))
            ]
            if faster_unresolved:
                state.status = RunStatus.INVESTIGATING
                self._record_event(
                    rt,
                    event_type="reassess_continue",
                    actor="trace",
                    target="relay",
                    title="Reassessing with remaining budget",
                    detail=f"{remaining_budget} inquiry remaining; checking if a faster route is achievable.",
                )
                return

        state.status = RunStatus.REASSESSING
        self._record_event(
            rt,
            event_type="routes_reassessed",
            actor="trace",
            target="relay",
            title="Routes reassessed with verified evidence",
            detail=", ".join(
                f"{r.name}: {'eligible' if r.eligible else r.exclusion_reason}"
                for r in state.routes
            ),
        )

    def _step_finalize(self, rt: RunRuntime) -> None:
        state = rt.state
        eligible_routes = sorted(
            [r for r in state.routes if r.eligible],
            key=lambda r: (parse_hhmm(r.eta), r.id),
        )

        # Trace sends signed final assessment to Relay
        env = self._send_signed_message(
            rt,
            sender_id="trace",
            recipient_id="relay",
            payload={
                "action": "final_assessment",
                "eligible_routes": [r.id for r in eligible_routes],
            },
        )

        timed_out_obs = [o for o in state.obligations if o.status == ObligationStatus.TIMED_OUT]

        if eligible_routes:
            winner = eligible_routes[0]
            losers = [r for r in state.routes if r.id != winner.id]
            reasons_lost = [
                f"{r.name} ({r.eta}): {r.exclusion_reason or 'Slower than recommended route'}"
                for r in losers
            ]
            unresolved = self._unresolved_summary(state)

            timeout_note = (
                f" Supported fallback after provider timeout ({', '.join(o.provider_id for o in timed_out_obs)})."
                if timed_out_obs
                else ""
            )
            state.recommendation = Recommendation(
                disposition="recommend",
                route_id=winner.id,
                route_name=winner.name,
                predicted_eta=winner.eta,
                valid_until=state.advice_deadline,
                summary=(
                    f"Recommend {winner.name} (ETA {winner.eta}, within {state.arrival_cutoff} cutoff)."
                    + timeout_note
                    + (
                        " Riverside remains unresolved (not confirmed closed) because both current physical "
                        "clearance and bus authorization are unverified."
                        if winner.id == "central" and not timed_out_obs
                        else (
                            f" All mandatory conditions for {winner.name} are supported."
                            if winner.id != "central"
                            else ""
                        )
                    )
                ),
                reasons_alternatives_lost=reasons_lost,
                unresolved_facts=unresolved,
            )
            state.status = RunStatus.RECOMMENDED
            self._record_event(
                rt,
                event_type="recommendation_issued",
                actor="relay",
                target="coordinator",
                title=f"Recommend {winner.name} (ETA {winner.eta})",
                detail=state.recommendation.summary,
                data={
                    "route_id": winner.id,
                    "eta": winner.eta,
                    "message_id": env.message_id,
                    "fallback_after_timeout": bool(timed_out_obs),
                },
            )
        else:
            unresolved = self._unresolved_summary(state)
            reasons_lost = [
                f"{r.name} ({r.eta}): {r.exclusion_reason}" for r in state.routes
            ]
            timeout_prefix = (
                f"Provider timeout ({', '.join(o.provider_id for o in timed_out_obs)}) exhausted "
                f"the {state.inquiry_budget}-inquiry budget; "
                if timed_out_obs
                else ""
            )
            state.recommendation = Recommendation(
                disposition="escalate",
                valid_until=state.advice_deadline,
                summary=(
                    f"Escalate to human coordinator: {timeout_prefix}no route qualifies within the "
                    f"{state.arrival_cutoff} cutoff and {state.inquiry_budget}-inquiry budget."
                ),
                reasons_alternatives_lost=reasons_lost,
                unresolved_facts=unresolved,
                next_useful_check=(
                    "Re-verify the timed-out check with an alternate authorized provider (e.g., Nova) or extend budget."
                    if timed_out_obs
                    else "Increase inquiry budget to 2 or obtain pre-existing Riverside authorization/physical clearance."
                ),
            )
            state.status = RunStatus.ESCALATED
            self._record_event(
                rt,
                event_type="escalation_issued",
                actor="relay",
                target="coordinator",
                title="Escalated: no qualifying route",
                detail=state.recommendation.summary,
                data={"message_id": env.message_id, "after_timeout": bool(timed_out_obs)},
            )

    # ── Helpers ────────────────────────────────────────────────────────

    def _send_signed_message(
        self,
        rt: RunRuntime,
        *,
        sender_id: str,
        recipient_id: str,
        payload: dict[str, Any],
        obligation_id: str | None = None,
    ) -> SignedEnvelope:
        msg_id = f"MSG-{uuid.uuid4().hex[:8].upper()}"
        env = rt.identity.sign_envelope(
            message_id=msg_id,
            run_id=rt.state.run_id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            obligation_id=obligation_id,
            payload=payload,
        )
        ok, reason = rt.identity.verify_envelope(
            env,
            expected_run_id=rt.state.run_id,
            expected_recipient_id=recipient_id,
            expected_obligation_id=obligation_id,
        )
        if not ok:
            raise RuntimeError(f"Internal envelope verification failed: {reason}")
        rt.envelopes.append(env)
        return env

    def _record_event(
        self,
        rt: RunRuntime,
        *,
        event_type: str,
        actor: str,
        target: str | None,
        title: str,
        detail: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        seq = rt.next_seq()
        ts = f"{rt.state.current_time}:{seq * 4:02d}"
        event = RunEvent(
            seq=seq,
            run_id=rt.state.run_id,
            timestamp=ts,
            type=event_type,
            actor=actor,
            target=target,
            title=title,
            detail=detail,
            data=data or {},
        )
        rt.state.events.append(event)
        rt.snapshots.append(
            {
                "seq": seq,
                "status": rt.state.status.value,
                "current_time": rt.state.current_time,
                "inquiries_used": rt.state.inquiries_used,
                "routes": [r.model_dump() for r in rt.state.routes],
            }
        )

    @staticmethod
    def _find_agent(state: RunState, agent_id: str):
        for a in state.agents:
            if a.id == agent_id:
                return a
        raise KeyError(f"Unknown agent_id: {agent_id}")

    @staticmethod
    def _unresolved_summary(state: RunState) -> list[str]:
        items: list[str] = []
        for route in state.routes:
            for cond in route.conditions:
                if cond.status == ConditionStatus.UNRESOLVED:
                    items.append(f"{route.name} {cond.kind.replace('_', ' ')}: {cond.reason}")
        return items
