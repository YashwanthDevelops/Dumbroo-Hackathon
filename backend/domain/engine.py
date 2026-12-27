from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from backend.ai.adapter import interpret_incident_reports
from backend.domain.identity import IdentityRegistry, has_permission
from backend.domain.models import (
    ConditionStatus,
    Obligation,
    ObligationStatus,
    Recommendation,
    RunEvent,
    RunState,
    RunStatus,
    SignedEnvelope,
)
from backend.domain.planner import plan_next_inquiry, required_permission_for_condition
from backend.domain.provenance import analyze_provenance, evaluate_routes, format_hhmm, parse_hhmm
from backend.domain.reputation import ReputationLedger
from backend.domain.seed import (
    produce_provider_observation,
    seed_agents,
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
    },
    {
        "id": "tight_cutoff",
        "name": "Tight cutoff",
        "description": "08:20 cutoff, budget 1. Central is too late and Riverside needs two checks.",
        "arrival_cutoff": "08:20",
        "inquiry_budget": 1,
    },
]


@dataclass
class RunRuntime:
    state: RunState
    identity: IdentityRegistry = field(default_factory=IdentityRegistry)
    ledger: ReputationLedger = field(default_factory=ReputationLedger)
    envelopes: list[SignedEnvelope] = field(default_factory=list)
    snapshots: list[dict[str, Any]] = field(default_factory=list)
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
        rename_map: dict[str, str] | None = None,
        permission_overrides: dict[str, list[str]] | None = None,
        shuffle_seed: int | None = None,
    ) -> RunState:
        scenario_meta = next(
            (s for s in SCENARIOS if s["id"] == scenario_id),
            SCENARIOS[0],
        )
        run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"
        cutoff = arrival_cutoff or scenario_meta["arrival_cutoff"]
        budget = inquiry_budget if inquiry_budget is not None else scenario_meta["inquiry_budget"]

        agents = seed_agents(
            rename_map=rename_map,
            permission_overrides=permission_overrides,
            shuffle_seed=shuffle_seed,
        )
        routes = seed_reference_routes()
        reports, observations = seed_reference_evidence()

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
            routes=routes,
            agents=agents,
            reports=reports,
            observations=observations,
        )

        # Initial route evaluation before investigation
        state.provenance = analyze_provenance(state.reports, state.observations, state.current_time)
        evaluate_routes(state.routes, state.observations, state.current_time, state.arrival_cutoff)

        runtime = RunRuntime(state=state)
        for agent in state.agents:
            runtime.identity.register_agent(agent.id)

        self._record_event(
            runtime,
            event_type="run_created",
            actor="relay",
            target="trace",
            title="Disruption review initialized",
            detail=(
                f"Cutoff {state.arrival_cutoff}, advice deadline {state.advice_deadline}, "
                f"budget {state.inquiry_budget}. 2 routes, {len(state.reports)} incoming reports."
            ),
            data={"arrival_cutoff": state.arrival_cutoff, "inquiry_budget": state.inquiry_budget},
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

    def stop_run(self, run_id: str) -> RunState:
        """Human Stop: halts active work, cancels pending obligation, prevents further advice/credit."""
        rt = self._get_runtime(run_id)
        state = rt.state
        if state.status in (RunStatus.RECOMMENDED, RunStatus.ESCALATED, RunStatus.STOPPED, RunStatus.FAILED):
            return state.model_copy(deep=True)

        state.stop_requested = True
        if state.pending_obligation_id:
            for ob in state.obligations:
                if ob.id == state.pending_obligation_id and ob.status == ObligationStatus.OPEN:
                    ob.status = ObligationStatus.CANCELLED
            state.pending_obligation_id = None

        state.status = RunStatus.STOPPED
        state.recommendation = Recommendation(
            disposition="stopped",
            valid_until=state.advice_deadline,
            summary="Investigation stopped by human coordinator. Prior record preserved; no dispatch advice issued.",
            unresolved_facts=self._unresolved_summary(state),
        )
        self._record_event(
            rt,
            event_type="run_stopped",
            actor="coordinator",
            target="relay",
            title="Human Stop activated",
            detail="Further delegation, advice, automatic restart, and late credit blocked.",
        )
        return state.model_copy(deep=True)

    def step_run(self, run_id: str) -> RunState:
        """Advance the investigation by one deterministic state-machine step."""
        rt = self._get_runtime(run_id)
        state = rt.state

        if state.status in (RunStatus.RECOMMENDED, RunStatus.ESCALATED, RunStatus.STOPPED, RunStatus.FAILED):
            return state.model_copy(deep=True)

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
        """Advance the run until it reaches a terminal state."""
        rt = self._get_runtime(run_id)
        guard = 0
        while rt.state.status not in (
            RunStatus.RECOMMENDED,
            RunStatus.ESCALATED,
            RunStatus.STOPPED,
            RunStatus.FAILED,
        ) and guard < 25:
            self.step_run(run_id)
            guard += 1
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
            ),
            detail=(
                f"Echo mirrors ({', '.join(r.id for r in state.reports)}) share stale origin OBS-001 (07:10). "
                f"Qualifying current observations: {state.provenance.qualifying_observations}."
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
        obligation = Obligation(
            id=f"OBL-{uuid.uuid4().hex[:6].upper()}",
            run_id=state.run_id,
            issuer_id="trace",
            provider_id=provider.id,
            condition_ids=[c.id for c in target_conds],
            segment=primary.segment,
            direction=primary.direction,
            kind=primary.kind,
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
                "deadline": obligation.deadline,
            },
        )

        self._record_event(
            rt,
            event_type="obligation_assigned",
            actor="trace",
            target=provider.id,
            title=f"Delegated {obligation.kind.replace('_', ' ')} to {provider.name}",
            detail=(
                f"Signed obligation {obligation.id} for {obligation.segment} "
                f"(budget {state.inquiries_used}/{state.inquiry_budget})."
            ),
            data={
                "obligation_id": obligation.id,
                "message_id": env.message_id,
                "hmac_verified": True,
                "provider_id": provider.id,
            },
        )

    def _step_verify(self, rt: RunRuntime) -> None:
        state = rt.state
        if not state.pending_obligation_id:
            state.status = RunStatus.REASSESSING
            return

        obligation = next(o for o in state.obligations if o.id == state.pending_obligation_id)
        provider = self._find_agent(state, obligation.provider_id)

        # Advance simulated clock by provider response time
        new_min = parse_hhmm(state.current_time) + max(1, provider.response_minutes)
        state.current_time = format_hhmm(new_min)

        obs = produce_provider_observation(
            provider_id=provider.id,
            segment=obligation.segment,
            direction=obligation.direction,
            kind=obligation.kind,
            observed_at=state.current_time,
        )

        env = self._send_signed_message(
            rt,
            sender_id=provider.id,
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={
                "action": "submit_observation",
                "obligation_id": obligation.id,
                "observation": obs.model_dump(),
            },
        )

        # Enforce live permission at acceptance
        req_perm = f"verify:{obligation.kind}"
        if not has_permission(provider, req_perm):
            obligation.status = ObligationStatus.REJECTED
            state.pending_obligation_id = None
            state.status = RunStatus.REASSESSING
            self._record_event(
                rt,
                event_type="acceptance_rejected",
                actor="trace",
                target=provider.id,
                title=f"Rejected {provider.name}'s response (permission revoked)",
                detail=f"{provider.name} no longer holds live permission {req_perm} at acceptance.",
                data={"obligation_id": obligation.id, "message_id": env.message_id},
            )
            return

        # Independent review: provider owner != Trace owner
        trace_agent = self._find_agent(state, "trace")
        if provider.owner == trace_agent.owner:
            obligation.status = ObligationStatus.REJECTED
            state.pending_obligation_id = None
            state.status = RunStatus.REASSESSING
            self._record_event(
                rt,
                event_type="acceptance_rejected",
                actor="trace",
                target=provider.id,
                title="Rejected response: lacks independent review",
                detail="Provider shares an agent owner with the reviewer.",
            )
            return

        # Accept observation and award +5 standing once in append-only ledger
        state.observations.append(obs)
        obligation.status = ObligationStatus.ACCEPTED
        state.pending_obligation_id = None
        state.status = RunStatus.VERIFYING

        ledger_entry = rt.ledger.award_completion(
            run_id=state.run_id,
            agent=provider,
            capability=obligation.kind,
            obligation_id=obligation.id,
            timestamp=state.current_time,
            delta=5,
            reason=f"Verified {obligation.kind.replace('_', ' ')} via {obs.id} ({obligation.id})",
        )
        state.ledger = rt.ledger.entries

        self._record_event(
            rt,
            event_type="evidence_verified",
            actor=provider.id,
            target="trace",
            title=f"{provider.name} verified {obs.id} (+5 rep)",
            detail=(
                f"{obs.text} Standing {ledger_entry.before} -> {ledger_entry.after}."
                if ledger_entry
                else obs.text
            ),
            data={
                "observation_id": obs.id,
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

        if eligible_routes:
            winner = eligible_routes[0]
            losers = [r for r in state.routes if r.id != winner.id]
            reasons_lost = [
                f"{r.name} ({r.eta}): {r.exclusion_reason or 'Slower than recommended route'}"
                for r in losers
            ]
            unresolved = self._unresolved_summary(state)

            state.recommendation = Recommendation(
                disposition="recommend",
                route_id=winner.id,
                route_name=winner.name,
                predicted_eta=winner.eta,
                valid_until=state.advice_deadline,
                summary=(
                    f"Recommend {winner.name} (ETA {winner.eta}, within {state.arrival_cutoff} cutoff). "
                    + (
                        "Riverside remains unresolved (not confirmed closed) because both current physical "
                        "clearance and bus authorization are unverified."
                        if winner.id == "central"
                        else f"All mandatory conditions for {winner.name} are supported."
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
                data={"route_id": winner.id, "eta": winner.eta, "message_id": env.message_id},
            )
        else:
            unresolved = self._unresolved_summary(state)
            reasons_lost = [
                f"{r.name} ({r.eta}): {r.exclusion_reason}" for r in state.routes
            ]
            state.recommendation = Recommendation(
                disposition="escalate",
                valid_until=state.advice_deadline,
                summary=(
                    f"Escalate to human coordinator: no route qualifies within the {state.arrival_cutoff} "
                    f"cutoff and {state.inquiry_budget}-inquiry budget."
                ),
                reasons_alternatives_lost=reasons_lost,
                unresolved_facts=unresolved,
                next_useful_check=(
                    "Increase inquiry budget to 2 or obtain pre-existing Riverside authorization/physical clearance."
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
                data={"message_id": env.message_id},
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
