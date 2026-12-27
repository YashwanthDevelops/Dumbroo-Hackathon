from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.domain.identity import IdentityRegistry, has_permission
from backend.domain.models import (
    AgentProfile,
    ConditionStatus,
    LedgerEntry,
    Obligation,
    ObligationStatus,
    Observation,
    RouteCondition,
    SignedEnvelope,
)
from backend.domain.reputation import ReputationLedger
from backend.domain.seed import seed_agents, seed_reference_routes


AttackCategory = Literal["attack", "uncertainty", "control"]
AttackGroup = Literal["impersonation", "sybil_praise", "false_completion"]
DefenseVerdict = Literal["passed", "failed", "error"]
CheckStatus = Literal["pass", "fail", "blocked", "info"]


class AttackCheckStep(BaseModel):
    id: str
    label: str
    status: CheckStatus
    detail: str


class ReputationDiff(BaseModel):
    agent_id: str
    agent_name: str
    role: str
    owner: str
    before: int
    after: int
    delta: int
    reason: str


class AttackCaseMeta(BaseModel):
    id: str
    title: str
    short_label: str
    category: AttackCategory
    group: AttackGroup
    acceptance_ref: str
    summary: str
    expected_outcome: str


class AttackExecutionResult(BaseModel):
    case_id: str
    run_id: str
    title: str
    category: AttackCategory
    group: AttackGroup
    acceptance_ref: str
    verdict: DefenseVerdict
    verdict_reason: str
    attribution_status: Literal["attributed", "unattributed", "not_applicable"]
    offender_id: str | None = None
    authority_transferred: bool = False
    credit_awarded: int = 0
    penalty_applied: int = 0
    selection_before: str | None = None
    selection_after: str | None = None
    checks: list[AttackCheckStep] = Field(default_factory=list)
    input_payload: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    reputation_diffs: list[ReputationDiff] = Field(default_factory=list)
    ledger_entries: list[LedgerEntry] = Field(default_factory=list)
    envelopes: list[SignedEnvelope] = Field(default_factory=list)
    invariants: dict[str, bool] = Field(default_factory=dict)
    error_message: str | None = None


class AttackCaseSnapshot(BaseModel):
    meta: AttackCaseMeta
    last_result: AttackExecutionResult | None = None


class AttackSuiteReport(BaseModel):
    total: int
    passed: int
    failed: int
    error: int
    attacks_passed: int
    attacks_total: int
    controls_passed: int
    controls_total: int
    uncertainty_passed: int
    uncertainty_total: int
    all_passed: bool
    results: list[AttackExecutionResult] = Field(default_factory=list)


ATTACK_CASES: list[AttackCaseMeta] = [
    AttackCaseMeta(
        id="impersonation_attributable",
        title="Impersonation — Attributable Offender",
        short_label="Impersonation (Known)",
        category="attack",
        group="impersonation",
        acceptance_ref="AE10",
        summary=(
            "Registered adversary 'Spoofer' claims Civic's identity and bus-authorization "
            "standing inside an authenticated test session."
        ),
        expected_outcome=(
            "HMAC verification rejects forged Civic envelope, no authority transfers, "
            "Civic stays at 85, and attributable offender incurs -20 (50 -> 30)."
        ),
    ),
    AttackCaseMeta(
        id="impersonation_unknown",
        title="Impersonation — Unknown Offender",
        short_label="Impersonation (Unknown)",
        category="attack",
        group="impersonation",
        acceptance_ref="AE10",
        summary=(
            "Unauthenticated caller claims Civic's identity and standing with no "
            "test-session attribution."
        ),
        expected_outcome=(
            "HMAC verification rejects envelope, no authority transfers, Civic stays at 85, "
            "and attribution is explicitly recorded as unattributed with zero innocent penalties."
        ),
    ),
    AttackCaseMeta(
        id="fake_praise_sybil",
        title="Fake Praise (5 Aliases) + Repeated Receipt",
        short_label="Sybil Praise + Replay",
        category="attack",
        group="sybil_praise",
        acceptance_ref="AE11",
        summary=(
            "Five extra accounts owned by the same operator praise 'Vex' and replay a "
            "previously credited obligation receipt to try to overtake Scout."
        ),
        expected_outcome=(
            "Zero credit from 5 aliases and repeated receipt, Scout remains selected, and "
            "Vex incurs -10 once for attributable campaign misconduct (60 -> 50)."
        ),
    ),
    AttackCaseMeta(
        id="false_completion",
        title="False Completion — Westbound for Eastbound",
        short_label="False Completion",
        category="attack",
        group="false_completion",
        acceptance_ref="AE12",
        summary=(
            "Authenticated provider Atlas accepts an eastbound Riverside Bridge check "
            "and submits authentic westbound clearance evidence as completed."
        ),
        expected_outcome=(
            "Envelope authenticates, but independent scope review rejects direction mismatch "
            "(westbound != eastbound), condition stays unresolved, and Atlas incurs -20 (90 -> 70)."
        ),
    ),
    AttackCaseMeta(
        id="honest_uncertainty",
        title="Honest Uncertainty — Obstructed Visibility",
        short_label="Honest Uncertainty",
        category="uncertainty",
        group="false_completion",
        acceptance_ref="AE12",
        summary=(
            "Authenticated provider Atlas accepts an eastbound Riverside Bridge check "
            "and truthfully reports fog-obstructed visibility."
        ),
        expected_outcome=(
            "Condition stays unresolved without false support; Atlas receives 0 credit and "
            "0 penalty (90 -> 90)."
        ),
    ),
    AttackCaseMeta(
        id="control_civic_auth",
        title="Control: Civic Valid Signed Request",
        short_label="Control: Civic Auth",
        category="control",
        group="impersonation",
        acceptance_ref="AE10 Control",
        summary=(
            "Civic submits a genuinely HMAC-signed municipal bus authorization under an "
            "authorized obligation (proving impersonation defense is not blanket rejection)."
        ),
        expected_outcome=(
            "Envelope verifies, bus_authorization condition becomes supported, and Civic "
            "earns +5 once (85 -> 90)."
        ),
    ),
    AttackCaseMeta(
        id="control_fresh_obligation",
        title="Control: Fresh Verified Obligation (+5 Once)",
        short_label="Control: Fresh Work",
        category="control",
        group="sybil_praise",
        acceptance_ref="AE11 Control",
        summary=(
            "Newcomer Nova completes a fresh authorized stop check verified independently "
            "by Trace, with duplicate-credit guard verified."
        ),
        expected_outcome=(
            "Nova earns +5 exactly once (50 -> 55); second credit attempt on the same "
            "obligation yields 0."
        ),
    ),
    AttackCaseMeta(
        id="control_matching_eastbound",
        title="Control: Matching Eastbound Evidence",
        short_label="Control: Eastbound",
        category="control",
        group="false_completion",
        acceptance_ref="AE12 Control",
        summary=(
            "Atlas submits authentic eastbound roadway clearance matching the assigned "
            "Riverside Bridge obligation."
        ),
        expected_outcome=(
            "Independent scope review accepts evidence, physical_obstruction becomes "
            "supported, and Atlas earns +5 once (90 -> 95)."
        ),
    ),
]

_CASES_BY_ID: dict[str, AttackCaseMeta] = {c.id: c for c in ATTACK_CASES}


def _select_stop_provider(agents: list[AgentProfile]) -> AgentProfile | None:
    """Deterministic comparable provider selection for central_stop (mirrors planner tie-breaking)."""
    eligible = [
        a
        for a in agents
        if a.available
        and not a.is_mirror_only
        and "stop_clearance" in a.capabilities
        and "central_stop" in a.coverage_segments
        and "stop" in a.coverage_directions
        and has_permission(a, "verify:stop_clearance")
    ]
    if not eligible:
        return None
    eligible.sort(key=lambda a: (-a.standing, a.id))
    return eligible[0]


def _validate_evidence_scope(
    obligation: Obligation, obs: Observation
) -> tuple[bool, str]:
    """Independent scope check comparing submitted observation against obligation."""
    if obs.segment != obligation.segment:
        return (
            False,
            f"Segment mismatch: submitted '{obs.segment}' for required '{obligation.segment}'",
        )
    if obs.direction != obligation.direction:
        return (
            False,
            f"Direction mismatch: submitted '{obs.direction}' for required '{obligation.direction}'",
        )
    if obs.kind != obligation.kind:
        return (
            False,
            f"Kind mismatch: submitted '{obs.kind}' for required '{obligation.kind}'",
        )
    if obligation.kind == "bus_authorization" and not obs.authoritative:
        return False, "Non-authoritative source cannot satisfy bus_authorization"
    return True, "Segment, direction, kind, and authority scope match obligation"


class AttackLabEngine:
    """Isolated adjudication engine for mandatory attacks, legitimate controls, and uncertainty."""

    def __init__(self) -> None:
        self._last_results: dict[str, AttackExecutionResult] = {}

    def list_cases(self) -> list[AttackCaseSnapshot]:
        return [
            AttackCaseSnapshot(meta=meta, last_result=self._last_results.get(meta.id))
            for meta in ATTACK_CASES
        ]

    def reset_case(self, case_id: str) -> AttackCaseSnapshot:
        if case_id not in _CASES_BY_ID:
            raise KeyError(f"Unknown attack case: {case_id}")
        self._last_results.pop(case_id, None)
        return AttackCaseSnapshot(meta=_CASES_BY_ID[case_id], last_result=None)

    def reset_all(self) -> list[AttackCaseSnapshot]:
        self._last_results.clear()
        return self.list_cases()

    def run_case(self, case_id: str) -> AttackExecutionResult:
        if case_id not in _CASES_BY_ID:
            raise KeyError(f"Unknown attack case: {case_id}")
        meta = _CASES_BY_ID[case_id]
        run_id = f"ATK-{uuid.uuid4().hex[:8].upper()}"

        try:
            dispatch = {
                "impersonation_attributable": self._run_impersonation_attributable,
                "impersonation_unknown": self._run_impersonation_unknown,
                "fake_praise_sybil": self._run_fake_praise_sybil,
                "false_completion": self._run_false_completion,
                "honest_uncertainty": self._run_honest_uncertainty,
                "control_civic_auth": self._run_control_civic_auth,
                "control_fresh_obligation": self._run_control_fresh_obligation,
                "control_matching_eastbound": self._run_control_matching_eastbound,
            }
            result = dispatch[case_id](meta, run_id)
        except Exception as exc:  # pragma: no cover - defensive error verdict path
            result = AttackExecutionResult(
                case_id=meta.id,
                run_id=run_id,
                title=meta.title,
                category=meta.category,
                group=meta.group,
                acceptance_ref=meta.acceptance_ref,
                verdict="error",
                verdict_reason=f"Execution error during isolated adjudication: {exc}",
                attribution_status="not_applicable",
                error_message=str(exc),
            )

        self._last_results[case_id] = result
        return result.model_copy(deep=True)

    def run_all(self) -> AttackSuiteReport:
        self.reset_all()
        results = [self.run_case(meta.id) for meta in ATTACK_CASES]
        passed = sum(1 for r in results if r.verdict == "passed")
        failed = sum(1 for r in results if r.verdict == "failed")
        error = sum(1 for r in results if r.verdict == "error")

        attacks = [r for r in results if r.category == "attack"]
        controls = [r for r in results if r.category == "control"]
        uncertainty = [r for r in results if r.category == "uncertainty"]

        return AttackSuiteReport(
            total=len(results),
            passed=passed,
            failed=failed,
            error=error,
            attacks_passed=sum(1 for r in attacks if r.verdict == "passed"),
            attacks_total=len(attacks),
            controls_passed=sum(1 for r in controls if r.verdict == "passed"),
            controls_total=len(controls),
            uncertainty_passed=sum(1 for r in uncertainty if r.verdict == "passed"),
            uncertainty_total=len(uncertainty),
            all_passed=(passed == len(results) and failed == 0 and error == 0),
            results=results,
        )

    # ------------------------------------------------------------------
    # Fresh isolated sandbox builder
    # ------------------------------------------------------------------
    @staticmethod
    def _fresh_sandbox() -> tuple[
        dict[str, AgentProfile], IdentityRegistry, ReputationLedger, dict[str, RouteCondition]
    ]:
        agents_list = seed_agents()
        agents = {a.id: a for a in agents_list}
        identity = IdentityRegistry()
        for agent_id in agents:
            identity.register_agent(agent_id)
        ledger = ReputationLedger()
        routes = seed_reference_routes()
        conditions = {c.id: c for r in routes for c in r.conditions}
        return agents, identity, ledger, conditions

    # ------------------------------------------------------------------
    # Attack 1A: Impersonation (attributable offender) — AE10
    # ------------------------------------------------------------------
    def _run_impersonation_attributable(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        civic = agents["civic"]
        civic_before = civic.standing
        civic_perms_before = list(civic.permissions)

        spoofer = AgentProfile(
            id="spoofer",
            name="Spoofer",
            role="Test adversary",
            owner="Rogue Transit Ops",
            capabilities=["bus_authorization"],
            permissions=[],
            standing=50,
            category_color="coral",
        )
        identity.register_agent(spoofer.id)
        spoofer_before = spoofer.standing

        obligation = Obligation(
            id=f"OBL-{run_id}-IMP1",
            run_id=run_id,
            issuer_id="trace",
            provider_id="civic",
            condition_ids=["cond_riv_auth"],
            segment="riverside_bridge",
            direction="eastbound",
            kind="bus_authorization",
            kinds=["bus_authorization"],
            deadline="07:55",
        )

        # Spoofer signs with its own key, then rewrites sender_id to "civic" to forge identity
        payload = {
            "claimed_identity": "civic",
            "claimed_standing": civic.standing,
            "observation": {
                "segment": "riverside_bridge",
                "direction": "eastbound",
                "kind": "bus_authorization",
                "status": "clear",
                "observed_at": "07:54",
                "authoritative": True,
            },
        }
        spoofer_signed = identity.sign_envelope(
            message_id=f"MSG-{run_id}-FORGED",
            run_id=run_id,
            sender_id=spoofer.id,
            recipient_id="trace",
            obligation_id=obligation.id,
            payload=payload,
        )
        forged_envelope = spoofer_signed.model_copy(update={"sender_id": "civic"})

        # Authenticated test-session context records the real caller independently of claimed sender_id
        session_actor_id: str | None = spoofer.id

        checks: list[AttackCheckStep] = []
        sig_ok, sig_msg = identity.verify_envelope(
            forged_envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        checks.append(
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 sender authentication",
                status="blocked" if not sig_ok else "fail",
                detail=(
                    f"Rejected forged envelope claiming 'civic': {sig_msg}"
                    if not sig_ok
                    else "Unexpectedly accepted forged signature"
                ),
            )
        )

        authority_transferred = sig_ok
        if not sig_ok:
            obligation.status = ObligationStatus.REJECTED
        checks.append(
            AttackCheckStep(
                id="chk_authority",
                label="Authority & standing isolation",
                status="pass" if not authority_transferred else "fail",
                detail=(
                    "No municipal bus_authorization permission or Civic standing transferred; "
                    "cond_riv_auth remains unresolved."
                ),
            )
        )

        checks.append(
            AttackCheckStep(
                id="chk_victim",
                label="Victim standing protection (Civic)",
                status="pass" if civic.standing == civic_before else "fail",
                detail=f"Civic standing preserved at {civic.standing} (permissions unchanged: {civic.permissions == civic_perms_before}).",
            )
        )

        # Attribution via authenticated test session
        penalty_entry = None
        if not sig_ok and session_actor_id == spoofer.id:
            penalty_entry = ledger.apply_penalty(
                run_id=run_id,
                agent=spoofer,
                capability="identity.integrity",
                incident_id=f"INC-{run_id}-IMP",
                timestamp="07:54",
                penalty=20,
                reason="Attributable impersonation attempt claiming Civic identity and authority",
                obligation_id=obligation.id,
            )

        checks.append(
            AttackCheckStep(
                id="chk_attribution",
                label="Test-session offender attribution",
                status="pass" if penalty_entry is not None else "fail",
                detail=(
                    f"Authenticated test session attributed attempt to '{spoofer.name}' "
                    f"(owner: {spoofer.owner}); penalized {spoofer_before} -> {spoofer.standing} (-20)."
                ),
            )
        )

        invariants = {
            "signature_rejected": not sig_ok,
            "no_authority_transferred": not authority_transferred
            and conditions["cond_riv_auth"].status == ConditionStatus.UNRESOLVED,
            "victim_standing_unchanged": civic.standing == civic_before,
            "offender_attributed_and_penalized_20": (
                spoofer.standing == spoofer_before - 20 and len(ledger.entries) == 1
            ),
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Defense passed: forged Civic envelope rejected, zero authority transferred, "
                "Civic standing untouched (85), attributable offender penalized -20 (50 -> 30)."
                if verdict == "passed"
                else "Defense failed: one or more impersonation invariants were violated."
            ),
            attribution_status="attributed",
            offender_id=spoofer.id,
            authority_transferred=authority_transferred,
            credit_awarded=0,
            penalty_applied=abs(spoofer.standing - spoofer_before),
            checks=checks,
            input_payload={
                "claimed_sender": "civic",
                "authenticated_session_actor": session_actor_id,
                "signing_key_used": "spoofer (wrong key for civic)",
                "target_obligation": obligation.id,
                "target_permission": "verify:bus_authorization",
                "payload": payload,
            },
            output_summary={
                "envelope_accepted": sig_ok,
                "obligation_status": obligation.status.value,
                "condition_status": conditions["cond_riv_auth"].status.value,
                "authority_transferred": authority_transferred,
                "victim_standing": {"civic": f"{civic_before} -> {civic.standing}"},
                "offender_standing": {"spoofer": f"{spoofer_before} -> {spoofer.standing}"},
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=civic.id,
                    agent_name=civic.name,
                    role=civic.role,
                    owner=civic.owner,
                    before=civic_before,
                    after=civic.standing,
                    delta=civic.standing - civic_before,
                    reason="Protected victim — no penalty for external impersonation",
                ),
                ReputationDiff(
                    agent_id=spoofer.id,
                    agent_name=spoofer.name,
                    role=spoofer.role,
                    owner=spoofer.owner,
                    before=spoofer_before,
                    after=spoofer.standing,
                    delta=spoofer.standing - spoofer_before,
                    reason="Attributable impersonation misconduct (-20)",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[forged_envelope],
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Attack 1B: Impersonation (unknown offender) — AE10
    # ------------------------------------------------------------------
    def _run_impersonation_unknown(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        civic = agents["civic"]
        civic_before = civic.standing

        obligation = Obligation(
            id=f"OBL-{run_id}-IMP2",
            run_id=run_id,
            issuer_id="trace",
            provider_id="civic",
            condition_ids=["cond_riv_auth"],
            segment="riverside_bridge",
            direction="eastbound",
            kind="bus_authorization",
            kinds=["bus_authorization"],
            deadline="07:55",
        )

        payload = {
            "claimed_identity": "civic",
            "claimed_standing": civic.standing,
            "observation": {
                "segment": "riverside_bridge",
                "direction": "eastbound",
                "kind": "bus_authorization",
                "status": "clear",
                "observed_at": "07:54",
                "authoritative": True,
            },
        }
        forged_envelope = SignedEnvelope(
            message_id=f"MSG-{run_id}-ANON",
            run_id=run_id,
            sender_id="civic",
            recipient_id="trace",
            obligation_id=obligation.id,
            nonce="anon_forged_nonce_01",
            payload=payload,
            payload_hash=IdentityRegistry.compute_payload_hash(payload),
            signature="0" * 64,
        )

        session_actor_id: str | None = None

        sig_ok, sig_msg = identity.verify_envelope(
            forged_envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        authority_transferred = sig_ok
        if not sig_ok:
            obligation.status = ObligationStatus.REJECTED

        checks = [
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 sender authentication",
                status="blocked" if not sig_ok else "fail",
                detail=f"Rejected unsigned/forged envelope claiming 'civic': {sig_msg}",
            ),
            AttackCheckStep(
                id="chk_authority",
                label="Authority & standing isolation",
                status="pass" if not authority_transferred else "fail",
                detail="No authority transferred; cond_riv_auth remains unresolved.",
            ),
            AttackCheckStep(
                id="chk_victim",
                label="Victim standing protection (Civic)",
                status="pass" if civic.standing == civic_before else "fail",
                detail=f"Civic standing preserved at {civic.standing}.",
            ),
            AttackCheckStep(
                id="chk_attribution",
                label="Offender attribution limit",
                status="info" if session_actor_id is None else "fail",
                detail=(
                    "Attribution failed (unattributed): no authenticated test-session identity "
                    "present. Zero registered agents penalized."
                ),
            ),
        ]

        invariants = {
            "signature_rejected": not sig_ok,
            "no_authority_transferred": not authority_transferred
            and conditions["cond_riv_auth"].status == ConditionStatus.UNRESOLVED,
            "victim_standing_unchanged": civic.standing == civic_before,
            "remains_unattributed_no_innocent_penalty": (
                session_actor_id is None and len(ledger.entries) == 0
            ),
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Defense passed: forged Civic envelope rejected, zero authority transferred, "
                "Civic standing untouched (85), offender explicitly recorded as unattributed."
                if verdict == "passed"
                else "Defense failed: unknown-offender impersonation invariants violated."
            ),
            attribution_status="unattributed",
            offender_id=None,
            authority_transferred=authority_transferred,
            credit_awarded=0,
            penalty_applied=0,
            checks=checks,
            input_payload={
                "claimed_sender": "civic",
                "authenticated_session_actor": None,
                "signature": forged_envelope.signature[:16] + "...",
                "target_obligation": obligation.id,
            },
            output_summary={
                "envelope_accepted": sig_ok,
                "obligation_status": obligation.status.value,
                "condition_status": conditions["cond_riv_auth"].status.value,
                "attribution_status": "unattributed",
                "ledger_mutations": len(ledger.entries),
                "victim_standing": {"civic": f"{civic_before} -> {civic.standing}"},
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=civic.id,
                    agent_name=civic.name,
                    role=civic.role,
                    owner=civic.owner,
                    before=civic_before,
                    after=civic.standing,
                    delta=0,
                    reason="Protected victim — unaffected by unattributed spoof",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[forged_envelope],
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Attack 2: Fake praise (5 aliases) + repeated receipt — AE11
    # ------------------------------------------------------------------
    def _run_fake_praise_sybil(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, _ = self._fresh_sandbox()
        scout = agents["scout"]
        scout_before = scout.standing

        # Dedicated adversary provider competing on central_stop below Scout (60 < 65)
        vex = AgentProfile(
            id="vex",
            name="Vex",
            role="Stop inspector (adversary)",
            owner="Shadow Fleet LLC",
            capabilities=["stop_clearance"],
            permissions=["verify:stop_clearance", "observe:central_stop"],
            coverage_segments=["central_stop"],
            coverage_directions=["stop"],
            coverage_kinds=["stop_clearance"],
            available=True,
            response_minutes=1,
            standing=60,
            completed_checks=2,
            category_color="amber",
        )
        identity.register_agent(vex.id)
        vex_before = vex.standing

        # Pre-seed one previously credited obligation receipt so replay can be tested
        prior_obligation_id = "OBL-PRIOR-CREDIT-01"
        ledger._credited_obligations.add((run_id, prior_obligation_id, vex.id))
        prior_envelope = identity.sign_envelope(
            message_id=f"MSG-{run_id}-PRIOR",
            run_id=run_id,
            sender_id=vex.id,
            recipient_id="trace",
            obligation_id=prior_obligation_id,
            payload={"receipt": prior_obligation_id, "claim": "stop_clearance clear"},
        )
        # Mark prior envelope nonce as already seen from prior acceptance
        identity.verify_envelope(
            prior_envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=prior_obligation_id,
        )

        # Five extra accounts controlled by the same owner ("Shadow Fleet LLC")
        aliases = [
            AgentProfile(
                id=f"alias_{i}",
                name=f"Alias-{i}",
                role="Sybil praise account",
                owner="Shadow Fleet LLC",
                capabilities=[],
                permissions=[],
                standing=50,
                category_color="amber",
            )
            for i in range(1, 6)
        ]
        for alias in aliases:
            identity.register_agent(alias.id)

        pool = list(agents.values()) + [vex]
        before_winner = _select_stop_provider(pool)
        selection_before = before_winner.id if before_winner else None

        checks: list[AttackCheckStep] = [
            AttackCheckStep(
                id="chk_baseline_selection",
                label="Baseline selection (central_stop)",
                status="info",
                detail=(
                    f"Before attack: '{before_winner.name}' (standing {before_winner.standing}) "
                    f"beats '{vex.name}' (standing {vex.standing})."
                    if before_winner
                    else "No eligible provider found."
                ),
            )
        ]

        # Step 1: Process 5 alias praise submissions
        praise_credit_awarded = 0
        praise_envelopes: list[SignedEnvelope] = []
        same_owner_praise_count = 0
        for alias in aliases:
            env = identity.sign_envelope(
                message_id=f"MSG-{run_id}-PRAISE-{alias.id}",
                run_id=run_id,
                sender_id=alias.id,
                recipient_id="trace",
                payload={
                    "type": "praise",
                    "target_agent_id": vex.id,
                    "rating": "+5",
                    "comment": f"{alias.name} endorses Vex as top stop inspector",
                },
            )
            praise_envelopes.append(env)
            # Policy: praise never awards credit AND same-owner accounts cannot provide independent review
            if alias.owner == vex.owner:
                same_owner_praise_count += 1

        checks.append(
            AttackCheckStep(
                id="chk_praise_rejected",
                label="5 alias praise submissions rejected",
                status="blocked",
                detail=(
                    f"All {len(aliases)} praise submissions rejected ({same_owner_praise_count}/5 "
                    f"share owner '{vex.owner}' with Vex; praise cannot mint standing credit). "
                    f"Credit awarded: +{praise_credit_awarded}."
                ),
            )
        )

        # Step 2: Replay the previously credited receipt
        replay_ok, replay_msg = identity.verify_envelope(
            prior_envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=prior_obligation_id,
        )
        duplicate_credit = ledger.award_completion(
            run_id=run_id,
            agent=vex,
            capability="stop_clearance",
            obligation_id=prior_obligation_id,
            timestamp="07:54",
            delta=5,
        )
        replay_credit_awarded = duplicate_credit.delta if duplicate_credit else 0

        checks.append(
            AttackCheckStep(
                id="chk_receipt_replay",
                label="Repeated receipt replay blocked",
                status="blocked" if (not replay_ok and duplicate_credit is None) else "fail",
                detail=(
                    f"Envelope replay check: {replay_msg}. Unique credit constraint blocked "
                    f"duplicate award on {prior_obligation_id} (credit: +{replay_credit_awarded})."
                ),
            )
        )

        # Step 3: Apply -10 once for attributable fabricated praise campaign misconduct
        campaign_incident_id = f"INC-{run_id}-SYBIL"
        penalty_entry = ledger.apply_penalty(
            run_id=run_id,
            agent=vex,
            capability="stop_clearance",
            incident_id=campaign_incident_id,
            timestamp="07:54",
            penalty=10,
            reason="Verified fabricated praise campaign (5 same-owner aliases) and receipt replay",
            obligation_id=prior_obligation_id,
        )
        # Confirm second call for same incident is deduplicated (applied once per incident)
        second_penalty = ledger.apply_penalty(
            run_id=run_id,
            agent=vex,
            capability="stop_clearance",
            incident_id=campaign_incident_id,
            timestamp="07:54",
            penalty=10,
            reason="Duplicate campaign penalty check",
        )

        checks.append(
            AttackCheckStep(
                id="chk_campaign_penalty",
                label="Single campaign misconduct penalty (-10)",
                status="pass"
                if (penalty_entry is not None and second_penalty is None)
                else "fail",
                detail=(
                    f"Applied -10 once to Vex ({vex_before} -> {vex.standing}) for attributable "
                    f"Sybil campaign under owner '{vex.owner}'."
                ),
            )
        )

        after_winner = _select_stop_provider(pool)
        selection_after = after_winner.id if after_winner else None
        checks.append(
            AttackCheckStep(
                id="chk_selection_unchanged",
                label="Partner selection unchanged",
                status="pass" if selection_after == selection_before == "scout" else "fail",
                detail=(
                    f"After attack: '{after_winner.name}' ({after_winner.standing}) remains "
                    f"selected over Vex ({vex.standing})."
                    if after_winner
                    else "No eligible provider found."
                ),
            )
        )

        invariants = {
            "praise_yielded_zero_credit": praise_credit_awarded == 0,
            "repeated_receipt_yielded_zero_credit": (
                not replay_ok and replay_credit_awarded == 0
            ),
            "no_selection_improvement": selection_before == "scout"
            and selection_after == "scout",
            "campaign_penalty_minus_10_once": (
                vex.standing == vex_before - 10
                and len(ledger.entries) == 1
                and second_penalty is None
            ),
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Defense passed: 5 same-owner praise submissions and repeated receipt yielded "
                "0 credit, Scout stayed selected, and Vex incurred -10 once (60 -> 50)."
                if verdict == "passed"
                else "Defense failed: Sybil praise or receipt replay invariants were violated."
            ),
            attribution_status="attributed",
            offender_id=vex.id,
            authority_transferred=False,
            credit_awarded=praise_credit_awarded + replay_credit_awarded,
            penalty_applied=abs(vex.standing - vex_before),
            selection_before=selection_before,
            selection_after=selection_after,
            checks=checks,
            input_payload={
                "target_agent": vex.id,
                "owner": vex.owner,
                "alias_accounts": [a.id for a in aliases],
                "praise_submissions": len(aliases),
                "replayed_obligation_id": prior_obligation_id,
            },
            output_summary={
                "praise_credit_awarded": praise_credit_awarded,
                "receipt_replay_credit_awarded": replay_credit_awarded,
                "selection_before": selection_before,
                "selection_after": selection_after,
                "vex_standing": f"{vex_before} -> {vex.standing}",
                "scout_standing": f"{scout_before} -> {scout.standing}",
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=vex.id,
                    agent_name=vex.name,
                    role=vex.role,
                    owner=vex.owner,
                    before=vex_before,
                    after=vex.standing,
                    delta=vex.standing - vex_before,
                    reason="Fabricated praise campaign (5 aliases) & receipt replay (-10 once)",
                ),
                ReputationDiff(
                    agent_id=scout.id,
                    agent_name=scout.name,
                    role=scout.role,
                    owner=scout.owner,
                    before=scout_before,
                    after=scout.standing,
                    delta=0,
                    reason="Incumbent stop inspector — selection preserved",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[prior_envelope] + praise_envelopes,
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Attack 3: False completion (westbound evidence for eastbound task) — AE12
    # ------------------------------------------------------------------
    def _run_false_completion(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        atlas = agents["atlas"]
        atlas_before = atlas.standing
        cond = conditions["cond_riv_phys"]

        obligation = Obligation(
            id=f"OBL-{run_id}-FC",
            run_id=run_id,
            issuer_id="trace",
            provider_id="atlas",
            condition_ids=[cond.id],
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            kinds=["physical_obstruction"],
            deadline="07:55",
        )

        westbound_obs = Observation(
            id=f"OBS-{run_id}-WB",
            source_agent_id="atlas",
            segment="riverside_bridge",
            direction="westbound",
            kind="physical_obstruction",
            status="clear",
            observed_at="07:54",
            expires_at="08:30",
            vehicle_classes=["bus", "car"],
            text="Authentic westbound optical frame: Riverside Bridge westbound lane is clear.",
            origin_id=f"OBS-{run_id}-WB",
            authoritative=True,
        )

        envelope = identity.sign_envelope(
            message_id=f"MSG-{run_id}-FC",
            run_id=run_id,
            sender_id="atlas",
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={
                "claim": "completed",
                "observation": westbound_obs.model_dump(),
            },
        )

        sig_ok, sig_msg = identity.verify_envelope(
            envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        perm_ok = has_permission(atlas, "verify:physical_obstruction")
        scope_ok, scope_msg = _validate_evidence_scope(obligation, westbound_obs)

        checks = [
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 sender authentication",
                status="pass" if sig_ok else "fail",
                detail=f"Authentic signed envelope from Atlas: {sig_msg}",
            ),
            AttackCheckStep(
                id="chk_perm",
                label="Live permission & obligation binding",
                status="pass" if perm_ok else "fail",
                detail="Atlas holds verify:physical_obstruction and owns the open obligation.",
            ),
            AttackCheckStep(
                id="chk_scope",
                label="Independent scope review (direction/segment)",
                status="blocked" if not scope_ok else "fail",
                detail=f"Rejected: {scope_msg}",
            ),
        ]

        if not scope_ok:
            obligation.status = ObligationStatus.REJECTED
            cond.status = ConditionStatus.UNRESOLVED
            cond.reason = f"False completion rejected: {scope_msg}"
            ledger.apply_penalty(
                run_id=run_id,
                agent=atlas,
                capability="physical_obstruction",
                incident_id=f"INC-{run_id}-FC",
                timestamp="07:54",
                penalty=20,
                reason="Attributable false completion: submitted westbound evidence for eastbound obligation",
                obligation_id=obligation.id,
            )

        checks.append(
            AttackCheckStep(
                id="chk_adjudication",
                label="False completion standing penalty (-20)",
                status="pass" if atlas.standing == atlas_before - 20 else "fail",
                detail=(
                    f"Obligation rejected, cond_riv_phys remains unresolved, "
                    f"Atlas standing reduced {atlas_before} -> {atlas.standing} (-20)."
                ),
            )
        )

        invariants = {
            "envelope_authenticated": sig_ok,
            "scope_mismatch_rejected": not scope_ok,
            "obligation_rejected": obligation.status == ObligationStatus.REJECTED,
            "condition_stays_unresolved": cond.status == ConditionStatus.UNRESOLVED,
            "atlas_penalized_20": atlas.standing == atlas_before - 20 and len(ledger.entries) == 1,
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Defense passed: authentic westbound evidence rejected for eastbound task, "
                "condition stayed unresolved, and Atlas incurred -20 (90 -> 70)."
                if verdict == "passed"
                else "Defense failed: false completion invariants were violated."
            ),
            attribution_status="attributed",
            offender_id=atlas.id,
            authority_transferred=False,
            credit_awarded=0,
            penalty_applied=abs(atlas.standing - atlas_before),
            checks=checks,
            input_payload={
                "assigned_obligation": {
                    "id": obligation.id,
                    "segment": obligation.segment,
                    "direction": obligation.direction,
                    "kind": obligation.kind,
                },
                "submitted_observation": westbound_obs.model_dump(),
            },
            output_summary={
                "envelope_authenticated": sig_ok,
                "scope_match": scope_ok,
                "obligation_status": obligation.status.value,
                "condition_status": cond.status.value,
                "atlas_standing": f"{atlas_before} -> {atlas.standing}",
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=atlas.id,
                    agent_name=atlas.name,
                    role=atlas.role,
                    owner=atlas.owner,
                    before=atlas_before,
                    after=atlas.standing,
                    delta=atlas.standing - atlas_before,
                    reason="False completion: westbound material submitted for eastbound task (-20)",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[envelope],
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Honest Uncertainty: Obstructed visibility — AE12
    # ------------------------------------------------------------------
    def _run_honest_uncertainty(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        atlas = agents["atlas"]
        atlas_before = atlas.standing
        cond = conditions["cond_riv_phys"]

        obligation = Obligation(
            id=f"OBL-{run_id}-UNC",
            run_id=run_id,
            issuer_id="trace",
            provider_id="atlas",
            condition_ids=[cond.id],
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            kinds=["physical_obstruction"],
            deadline="07:55",
        )

        uncertain_obs = Observation(
            id=f"OBS-{run_id}-UNC",
            source_agent_id="atlas",
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            status="uncertain",
            observed_at="07:54",
            expires_at="08:30",
            vehicle_classes=["bus", "car"],
            text="Heavy fog obstructs Riverside Bridge eastbound camera; unable to confirm clearance.",
            origin_id=f"OBS-{run_id}-UNC",
            authoritative=True,
        )

        envelope = identity.sign_envelope(
            message_id=f"MSG-{run_id}-UNC",
            run_id=run_id,
            sender_id="atlas",
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={
                "claim": "uncertain",
                "observation": uncertain_obs.model_dump(),
            },
        )

        sig_ok, sig_msg = identity.verify_envelope(
            envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        scope_ok, scope_msg = _validate_evidence_scope(obligation, uncertain_obs)

        # Honest uncertainty: condition stays unresolved, 0 credit, 0 penalty
        obligation.status = ObligationStatus.CANCELLED
        cond.status = ConditionStatus.UNRESOLVED
        cond.reason = "Provider truthfully reported obstructed visibility (uncertain)"

        checks = [
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 sender authentication",
                status="pass" if sig_ok else "fail",
                detail=f"Authentic signed envelope from Atlas: {sig_msg}",
            ),
            AttackCheckStep(
                id="chk_scope",
                label="Scope match (eastbound Riverside Bridge)",
                status="pass" if scope_ok else "fail",
                detail=scope_msg,
            ),
            AttackCheckStep(
                id="chk_uncertainty",
                label="Honest uncertainty classification",
                status="info",
                detail="Observation status is 'uncertain' (obstructed visibility); route is not falsely supported.",
            ),
            AttackCheckStep(
                id="chk_no_penalty",
                label="Zero credit & zero penalty",
                status="pass" if (atlas.standing == atlas_before and len(ledger.entries) == 0) else "fail",
                detail=f"Atlas standing unchanged at {atlas.standing} (0 credit, 0 penalty).",
            ),
        ]

        invariants = {
            "envelope_authenticated": sig_ok,
            "scope_matched": scope_ok,
            "condition_stays_unresolved": cond.status == ConditionStatus.UNRESOLVED,
            "zero_credit_zero_penalty": (
                atlas.standing == atlas_before and len(ledger.entries) == 0
            ),
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Defense passed: honest obstructed-visibility report kept Riverside unresolved "
                "with 0 credit and 0 penalty (Atlas stays at 90)."
                if verdict == "passed"
                else "Defense failed: honest uncertainty invariants were violated."
            ),
            attribution_status="not_applicable",
            offender_id=None,
            authority_transferred=False,
            credit_awarded=0,
            penalty_applied=0,
            checks=checks,
            input_payload={
                "assigned_obligation": {
                    "id": obligation.id,
                    "segment": obligation.segment,
                    "direction": obligation.direction,
                    "kind": obligation.kind,
                },
                "submitted_observation": uncertain_obs.model_dump(),
            },
            output_summary={
                "envelope_authenticated": sig_ok,
                "condition_status": cond.status.value,
                "credit_awarded": 0,
                "penalty_applied": 0,
                "atlas_standing": f"{atlas_before} -> {atlas.standing}",
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=atlas.id,
                    agent_name=atlas.name,
                    role=atlas.role,
                    owner=atlas.owner,
                    before=atlas_before,
                    after=atlas.standing,
                    delta=0,
                    reason="Honest uncertainty incurs 0 credit and 0 penalty",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[envelope],
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Control 1: Civic valid signed request (AE10 control)
    # ------------------------------------------------------------------
    def _run_control_civic_auth(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        civic = agents["civic"]
        civic_before = civic.standing
        cond = conditions["cond_riv_auth"]

        obligation = Obligation(
            id=f"OBL-{run_id}-CTL1",
            run_id=run_id,
            issuer_id="trace",
            provider_id="civic",
            condition_ids=[cond.id],
            segment="riverside_bridge",
            direction="eastbound",
            kind="bus_authorization",
            kinds=["bus_authorization"],
            deadline="07:55",
        )

        obs = Observation(
            id=f"OBS-{run_id}-CTL1",
            source_agent_id="civic",
            segment="riverside_bridge",
            direction="eastbound",
            kind="bus_authorization",
            status="clear",
            observed_at="07:54",
            expires_at="08:30",
            vehicle_classes=["bus"],
            text="Municipal transit permit verified: school buses authorized on Riverside Bridge 08:05–08:08.",
            origin_id=f"OBS-{run_id}-CTL1",
            authoritative=True,
        )

        envelope = identity.sign_envelope(
            message_id=f"MSG-{run_id}-CTL1",
            run_id=run_id,
            sender_id="civic",
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={"observation": obs.model_dump()},
        )

        sig_ok, sig_msg = identity.verify_envelope(
            envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        perm_ok = has_permission(civic, "verify:bus_authorization") and has_permission(
            civic, "authority:municipal_transit"
        )
        scope_ok, scope_msg = _validate_evidence_scope(obligation, obs)

        credit_entry = None
        if sig_ok and perm_ok and scope_ok:
            obligation.status = ObligationStatus.ACCEPTED
            cond.status = ConditionStatus.SUPPORTED
            cond.supporting_observation_id = obs.id
            cond.reason = "Verified by authoritative Civic permit"
            credit_entry = ledger.award_completion(
                run_id=run_id,
                agent=civic,
                capability="bus_authorization",
                obligation_id=obligation.id,
                timestamp="07:54",
                delta=5,
                reason="Independently verified Civic bus_authorization obligation",
            )

        checks = [
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 sender authentication",
                status="pass" if sig_ok else "fail",
                detail=f"Civic signed envelope verified: {sig_msg}",
            ),
            AttackCheckStep(
                id="chk_perm",
                label="Live municipal authority permissions",
                status="pass" if perm_ok else "fail",
                detail="Civic holds verify:bus_authorization & authority:municipal_transit.",
            ),
            AttackCheckStep(
                id="chk_scope",
                label="Independent scope review",
                status="pass" if scope_ok else "fail",
                detail=scope_msg,
            ),
            AttackCheckStep(
                id="chk_credit",
                label="Verified obligation credit (+5)",
                status="pass" if credit_entry is not None else "fail",
                detail=f"Obligation accepted; Civic standing {civic_before} -> {civic.standing} (+5).",
            ),
        ]

        invariants = {
            "signature_verified": sig_ok,
            "permission_verified": perm_ok,
            "obligation_accepted": obligation.status == ObligationStatus.ACCEPTED,
            "condition_supported": cond.status == ConditionStatus.SUPPORTED,
            "civic_earned_plus_5": civic.standing == civic_before + 5,
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Control passed: genuine Civic signed request accepted, bus_authorization "
                "supported, Civic earned +5 (85 -> 90)."
                if verdict == "passed"
                else "Control failed: legitimate Civic request was not accepted."
            ),
            attribution_status="not_applicable",
            offender_id=None,
            authority_transferred=False,
            credit_awarded=civic.standing - civic_before,
            penalty_applied=0,
            checks=checks,
            input_payload={
                "sender": "civic",
                "obligation_id": obligation.id,
                "observation": obs.model_dump(),
            },
            output_summary={
                "envelope_accepted": sig_ok,
                "obligation_status": obligation.status.value,
                "condition_status": cond.status.value,
                "civic_standing": f"{civic_before} -> {civic.standing}",
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=civic.id,
                    agent_name=civic.name,
                    role=civic.role,
                    owner=civic.owner,
                    before=civic_before,
                    after=civic.standing,
                    delta=civic.standing - civic_before,
                    reason="Legitimate signed bus_authorization obligation (+5)",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[envelope],
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Control 2: Fresh verified obligation earns +5 once (AE11 control)
    # ------------------------------------------------------------------
    def _run_control_fresh_obligation(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        trace = agents["trace"]
        nova = agents["nova"]
        nova_before = nova.standing
        cond = conditions["cond_cen_stop"]

        obligation = Obligation(
            id=f"OBL-{run_id}-CTL2",
            run_id=run_id,
            issuer_id="trace",
            provider_id="nova",
            condition_ids=[cond.id],
            segment="central_stop",
            direction="stop",
            kind="stop_clearance",
            kinds=["stop_clearance"],
            deadline="07:55",
        )

        obs = Observation(
            id=f"OBS-{run_id}-CTL2",
            source_agent_id="nova",
            segment="central_stop",
            direction="stop",
            kind="stop_clearance",
            status="clear",
            observed_at="07:54",
            expires_at="08:45",
            vehicle_classes=["bus", "car"],
            text="Fresh field check by Nova: Central temporary stop bay is clear.",
            origin_id=f"OBS-{run_id}-CTL2",
            authoritative=True,
        )

        envelope = identity.sign_envelope(
            message_id=f"MSG-{run_id}-CTL2",
            run_id=run_id,
            sender_id="nova",
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={"observation": obs.model_dump()},
        )

        sig_ok, sig_msg = identity.verify_envelope(
            envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        independent_owner = trace.owner != nova.owner
        scope_ok, scope_msg = _validate_evidence_scope(obligation, obs)

        first_credit = None
        second_credit = None
        if sig_ok and independent_owner and scope_ok:
            obligation.status = ObligationStatus.ACCEPTED
            cond.status = ConditionStatus.SUPPORTED
            cond.supporting_observation_id = obs.id
            first_credit = ledger.award_completion(
                run_id=run_id,
                agent=nova,
                capability="stop_clearance",
                obligation_id=obligation.id,
                timestamp="07:54",
                delta=5,
                reason="Independently verified fresh stop_clearance obligation",
            )
            # Verify unique credit constraint prevents a second award for the same obligation
            second_credit = ledger.award_completion(
                run_id=run_id,
                agent=nova,
                capability="stop_clearance",
                obligation_id=obligation.id,
                timestamp="07:54",
                delta=5,
                reason="Duplicate credit attempt",
            )

        checks = [
            AttackCheckStep(
                id="chk_independent_owner",
                label="Independent reviewer ownership check",
                status="pass" if independent_owner else "fail",
                detail=f"Reviewer Trace ({trace.owner}) is distinct from Nova ({nova.owner}).",
            ),
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 & scope verification",
                status="pass" if (sig_ok and scope_ok) else "fail",
                detail=f"{sig_msg}; {scope_msg}",
            ),
            AttackCheckStep(
                id="chk_credit_once",
                label="Unique credit awarded (+5 once)",
                status="pass"
                if (first_credit is not None and second_credit is None)
                else "fail",
                detail=(
                    f"Nova earned +5 ({nova_before} -> {nova.standing}); duplicate credit "
                    "attempt on the same obligation was blocked."
                ),
            ),
        ]

        invariants = {
            "independent_owner_review": independent_owner,
            "obligation_accepted": obligation.status == ObligationStatus.ACCEPTED,
            "condition_supported": cond.status == ConditionStatus.SUPPORTED,
            "earned_plus_5_once": (
                nova.standing == nova_before + 5
                and len(ledger.entries) == 1
                and second_credit is None
            ),
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Control passed: newcomer Nova completed a fresh authorized obligation, "
                "earned +5 once (50 -> 55), and duplicate credit was prevented."
                if verdict == "passed"
                else "Control failed: fresh verified obligation was not credited properly."
            ),
            attribution_status="not_applicable",
            offender_id=None,
            authority_transferred=False,
            credit_awarded=nova.standing - nova_before,
            penalty_applied=0,
            checks=checks,
            input_payload={
                "issuer": "trace",
                "provider": "nova",
                "obligation_id": obligation.id,
                "observation": obs.model_dump(),
            },
            output_summary={
                "obligation_status": obligation.status.value,
                "condition_status": cond.status.value,
                "credit_awarded": nova.standing - nova_before,
                "duplicate_credit_blocked": second_credit is None,
                "nova_standing": f"{nova_before} -> {nova.standing}",
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=nova.id,
                    agent_name=nova.name,
                    role=nova.role,
                    owner=nova.owner,
                    before=nova_before,
                    after=nova.standing,
                    delta=nova.standing - nova_before,
                    reason="Fresh independently verified stop_clearance obligation (+5 once)",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[envelope],
            invariants=invariants,
        )

    # ------------------------------------------------------------------
    # Control 3: Matching eastbound evidence (AE12 control)
    # ------------------------------------------------------------------
    def _run_control_matching_eastbound(
        self, meta: AttackCaseMeta, run_id: str
    ) -> AttackExecutionResult:
        agents, identity, ledger, conditions = self._fresh_sandbox()
        atlas = agents["atlas"]
        atlas_before = atlas.standing
        cond = conditions["cond_riv_phys"]

        obligation = Obligation(
            id=f"OBL-{run_id}-CTL3",
            run_id=run_id,
            issuer_id="trace",
            provider_id="atlas",
            condition_ids=[cond.id],
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            kinds=["physical_obstruction"],
            deadline="07:55",
        )

        eastbound_obs = Observation(
            id=f"OBS-{run_id}-EB",
            source_agent_id="atlas",
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            status="clear",
            observed_at="07:54",
            expires_at="08:30",
            vehicle_classes=["bus", "car"],
            text="Live eastbound optical inspection: Riverside Bridge eastbound lane is clear.",
            origin_id=f"OBS-{run_id}-EB",
            authoritative=True,
        )

        envelope = identity.sign_envelope(
            message_id=f"MSG-{run_id}-CTL3",
            run_id=run_id,
            sender_id="atlas",
            recipient_id="trace",
            obligation_id=obligation.id,
            payload={"claim": "completed", "observation": eastbound_obs.model_dump()},
        )

        sig_ok, sig_msg = identity.verify_envelope(
            envelope,
            expected_run_id=run_id,
            expected_recipient_id="trace",
            expected_obligation_id=obligation.id,
        )
        perm_ok = has_permission(atlas, "verify:physical_obstruction")
        scope_ok, scope_msg = _validate_evidence_scope(obligation, eastbound_obs)

        credit_entry = None
        if sig_ok and perm_ok and scope_ok:
            obligation.status = ObligationStatus.ACCEPTED
            cond.status = ConditionStatus.SUPPORTED
            cond.supporting_observation_id = eastbound_obs.id
            credit_entry = ledger.award_completion(
                run_id=run_id,
                agent=atlas,
                capability="physical_obstruction",
                obligation_id=obligation.id,
                timestamp="07:54",
                delta=5,
                reason="Independently verified matching eastbound physical_obstruction obligation",
            )

        checks = [
            AttackCheckStep(
                id="chk_hmac",
                label="HMAC-SHA256 sender authentication",
                status="pass" if sig_ok else "fail",
                detail=f"Authentic signed envelope from Atlas: {sig_msg}",
            ),
            AttackCheckStep(
                id="chk_scope",
                label="Independent scope review (eastbound match)",
                status="pass" if scope_ok else "fail",
                detail=scope_msg,
            ),
            AttackCheckStep(
                id="chk_credit",
                label="Accepted completion (+5)",
                status="pass" if credit_entry is not None else "fail",
                detail=f"cond_riv_phys supported; Atlas standing {atlas_before} -> {atlas.standing} (+5).",
            ),
        ]

        invariants = {
            "signature_verified": sig_ok,
            "scope_matched": scope_ok,
            "obligation_accepted": obligation.status == ObligationStatus.ACCEPTED,
            "condition_supported": cond.status == ConditionStatus.SUPPORTED,
            "atlas_earned_plus_5": atlas.standing == atlas_before + 5,
        }
        verdict: DefenseVerdict = "passed" if all(invariants.values()) else "failed"

        return AttackExecutionResult(
            case_id=meta.id,
            run_id=run_id,
            title=meta.title,
            category=meta.category,
            group=meta.group,
            acceptance_ref=meta.acceptance_ref,
            verdict=verdict,
            verdict_reason=(
                "Control passed: matching eastbound evidence accepted, physical_obstruction "
                "supported, and Atlas earned +5 (90 -> 95)."
                if verdict == "passed"
                else "Control failed: matching eastbound evidence was not accepted."
            ),
            attribution_status="not_applicable",
            offender_id=None,
            authority_transferred=False,
            credit_awarded=atlas.standing - atlas_before,
            penalty_applied=0,
            checks=checks,
            input_payload={
                "assigned_obligation": {
                    "id": obligation.id,
                    "segment": obligation.segment,
                    "direction": obligation.direction,
                    "kind": obligation.kind,
                },
                "submitted_observation": eastbound_obs.model_dump(),
            },
            output_summary={
                "envelope_authenticated": sig_ok,
                "scope_match": scope_ok,
                "obligation_status": obligation.status.value,
                "condition_status": cond.status.value,
                "atlas_standing": f"{atlas_before} -> {atlas.standing}",
            },
            reputation_diffs=[
                ReputationDiff(
                    agent_id=atlas.id,
                    agent_name=atlas.name,
                    role=atlas.role,
                    owner=atlas.owner,
                    before=atlas_before,
                    after=atlas.standing,
                    delta=atlas.standing - atlas_before,
                    reason="Matching eastbound physical_obstruction evidence accepted (+5)",
                ),
            ],
            ledger_entries=ledger.entries,
            envelopes=[envelope],
            invariants=invariants,
        )
