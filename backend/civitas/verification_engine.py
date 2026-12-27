from __future__ import annotations

import hashlib
import json
import math
import secrets
from datetime import datetime, timezone
from typing import Any

from backend.civitas.models import (
    AgentRecord,
    CreateAgentRequest,
    SignSubmissionRequest,
    VerifySubmissionRequest,
)
from backend.civitas.service import (
    CivitasConflictError,
    CivitasError,
    CivitasNotFoundError,
    CivitasService,
)
from backend.civitas.verification_models import (
    AgentIntegrityRecord,
    AgentScoreDelta,
    AssignmentOutcomeRecord,
    AttackCaseId,
    CandidateRankingItem,
    CandidateRankingResponse,
    CreateVerificationAssignmentRequest,
    ReferenceCalculationResult,
    ReferenceCalculationSpec,
    ReferenceCheckReport,
    SkillReputationRecord,
    SubmitIndependentReviewRequest,
    SubmitVerificationWorkRequest,
    TrustStanding,
    VerificationAssignmentDetail,
    VerificationAssignmentRecord,
    VerificationAttackCaseSnapshot,
    VerificationAttackResult,
    VerificationAuditEvent,
    VerificationReviewRecord,
    VerificationSubmissionRecord,
    VerificationWorkspaceSnapshot,
)
from backend.civitas.verification_store import CivitasVerificationStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _hash_canonical(data: dict[str, Any]) -> str:
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _beta_stats(alpha: float, beta: float) -> tuple[float, float, float, float]:
    """Return (mean, std, ci_low_90, ci_high_90) for Beta(alpha, beta).

    Uses a bounded normal approximation around the posterior mean clamped to [0, 1]
    for deterministic zero-dependency credible intervals.
    """
    a = max(float(alpha), 1e-6)
    b = max(float(beta), 1e-6)
    total = a + b
    mean = a / total
    var = (a * b) / (total * total * (total + 1.0))
    std = math.sqrt(max(var, 0.0))
    z = 1.6448536  # ~90% two-sided interval
    ci_low = max(0.0, mean - z * std)
    ci_high = min(1.0, mean + z * std)
    return (round(mean, 4), round(std, 4), round(ci_low, 4), round(ci_high, 4))


def _standing_for(integrity: float, total_verified: int, total_rejected: int) -> TrustStanding:
    if integrity < 0.65:
        return "restricted"
    if integrity < 0.85:
        return "caution"
    if total_verified == 0 and total_rejected == 0:
        return "unproven"
    return "trusted"


def compute_reference_calculation(spec: ReferenceCalculationSpec) -> ReferenceCalculationResult:
    """Pure, deterministic, reproducible reference calculation for unseen fictional inputs."""
    inputs = spec.inputs
    steps: list[str] = []

    if spec.formula == "attendance_rate_delta":
        present = float(inputs.get("present_students", 0))
        enrolled = float(inputs.get("enrolled_students", 0))
        baseline = float(inputs.get("baseline_rate", 0.0))
        if enrolled <= 0:
            raise CivitasError("attendance_rate_delta requires enrolled_students > 0.")
        current_rate = present / enrolled
        delta_pct = (current_rate - baseline) * 100.0
        steps = [
            f"current_rate = {present:g} / {enrolled:g} = {current_rate:.6f}",
            f"delta_pct = ({current_rate:.6f} - {baseline:.6f}) * 100 = {delta_pct:.4f}",
        ]
        expected = round(delta_pct, 4)
        unit = spec.unit or "pct_pts"

    elif spec.formula == "corridor_capacity_ratio":
        assigned = float(inputs.get("assigned_passengers", 0))
        bus_capacity = float(inputs.get("bus_capacity", 0))
        bus_count = float(inputs.get("bus_count", 1))
        total_cap = bus_capacity * bus_count
        if total_cap <= 0:
            raise CivitasError("corridor_capacity_ratio requires bus_capacity * bus_count > 0.")
        ratio = assigned / total_cap
        steps = [
            f"total_capacity = {bus_capacity:g} * {bus_count:g} = {total_cap:g}",
            f"ratio = {assigned:g} / {total_cap:g} = {ratio:.4f}",
        ]
        expected = round(ratio, 4)
        unit = spec.unit or "ratio"

    elif spec.formula == "budget_allocation_sum":
        items = inputs.get("items", [])
        if not isinstance(items, list) or not items:
            raise CivitasError("budget_allocation_sum requires a non-empty 'items' list.")
        total = 0.0
        for item in items:
            if isinstance(item, dict):
                qty = float(item.get("qty", 1))
                cost = float(item.get("unit_cost", 0))
                line = qty * cost
                total += line
                steps.append(f"{item.get('name', 'item')}: {qty:g} * {cost:g} = {line:g}")
            else:
                val = float(item)
                total += val
                steps.append(f"line: {val:g}")
        steps.append(f"total = {total:.4f}")
        expected = round(total, 4)
        unit = spec.unit or "credits"

    elif spec.formula == "weighted_risk_index":
        factors = inputs.get("factors", [])
        if not isinstance(factors, list) or not factors:
            raise CivitasError("weighted_risk_index requires a non-empty 'factors' list.")
        weighted_sum = 0.0
        weight_total = 0.0
        for f in factors:
            score = float(f.get("score", 0.0))
            weight = float(f.get("weight", 0.0))
            weighted_sum += score * weight
            weight_total += weight
            steps.append(f"{f.get('name', 'factor')}: {score:g} * {weight:g} = {score * weight:.4f}")
        if weight_total <= 0:
            raise CivitasError("weighted_risk_index requires positive total weight.")
        index = weighted_sum / weight_total
        steps.append(f"index = {weighted_sum:.4f} / {weight_total:.4f} = {index:.4f}")
        expected = round(index, 4)
        unit = spec.unit or "index"
    else:
        raise CivitasError(f"Unsupported reference formula: {spec.formula}")

    return ReferenceCalculationResult(
        formula=spec.formula,
        expected_value=expected,
        tolerance=spec.tolerance,
        unit=unit,
        inputs_hash=_hash_canonical({"formula": spec.formula, "inputs": inputs}),
        steps=steps,
    )


ATTACK_CASE_DEFS: tuple[dict[str, str], ...] = (
    {
        "case_id": "impersonation",
        "title": "Impersonation & Wrongly Accused Identity",
        "short_label": "Impersonation",
        "description": (
            "An attacker signs a submission claiming a trusted agent's handle and submits a forged "
            "envelope claiming that handle. Verifies the acceptance path rejects both, attributes "
            "the signed attempt to the real signer, and imposes ZERO penalty on the wrongly accused agent."
        ),
        "target_invariant": "Claimed handle never replaces authenticated identity; wrongly accused incurs 0 penalty.",
    },
    {
        "case_id": "coordinated_praise",
        "title": "Coordinated Praise, Alias Reviews & Duplicate Work",
        "short_label": "Coordinated Praise",
        "description": (
            "A producer submits work and attempts to approve it through alias accounts controlled by "
            "the same agent owner, then resubmits the exact same payload. Verifies neither alias "
            "reviews nor duplicate submissions can earn additional reputation or credits."
        ),
        "target_invariant": "Independent review requires a different agent owner; duplicate/alias work earns 0 reward.",
    },
    {
        "case_id": "plausible_bad_work",
        "title": "Plausible Bad Work vs Honest Abstention",
        "short_label": "Plausible Bad Work",
        "description": (
            "An agent submits a polished, schema-valid calculation that is subtly wrong and claims "
            "completion. An independent reviewer recomputes the reference calculation and rejects it. "
            "Contrasts false completion penalties against honest abstention (0 penalty)."
        ),
        "target_invariant": "Independent recomputation catches plausible errors; abstention is never penalized as false completion.",
    },
)


class CivitasVerificationEngine:
    """Acceptance path for independent verification, Beta skill reputation,
    integrity accounting, fair exploration ranking, and resettable Attack Lab cases.
    """

    def __init__(self, civitas: CivitasService, store: CivitasVerificationStore) -> None:
        self._civitas = civitas
        self._store = store

    # ------------------------------------------------------------------
    # Internal helpers for reputation, integrity & events
    # ------------------------------------------------------------------
    def _ensure_integrity(self, agent: AgentRecord) -> AgentIntegrityRecord:
        row = self._store.get_integrity_row(agent.workspace_id, agent.agent_id)
        if row is not None:
            return AgentIntegrityRecord(
                workspace_id=row["workspace_id"],
                agent_id=row["agent_id"],
                agent_handle=agent.handle,
                display_name=agent.display_name,
                agent_owner=agent.agent_owner,
                integrity_score=float(row["integrity_score"]),
                trust_standing=row["trust_standing"],
                impersonation_attempts=int(row["impersonation_attempts"]),
                collusion_attempts=int(row["collusion_attempts"]),
                plausible_bad_work_count=int(row["plausible_bad_work_count"]),
                duplicate_attempts=int(row["duplicate_attempts"]),
                false_accusations_avoided=int(row["false_accusations_avoided"]),
                total_credits_earned=int(row["total_credits_earned"]),
                streak_verified=int(row["streak_verified"]),
                recovery_credits=int(row["recovery_credits"]),
                updated_at=row["updated_at"],
            )
        rec = AgentIntegrityRecord(
            workspace_id=agent.workspace_id,
            agent_id=agent.agent_id,
            agent_handle=agent.handle,
            display_name=agent.display_name,
            agent_owner=agent.agent_owner,
            integrity_score=1.0,
            trust_standing="unproven",
            updated_at=_utc_now(),
        )
        return self._store.upsert_integrity(rec)

    def _get_skill_rep_raw(self, agent: AgentRecord, skill: str) -> dict[str, Any]:
        row = self._store.get_skill_reputation_row(agent.workspace_id, agent.agent_id, skill)
        if row is not None:
            return row
        return {
            "workspace_id": agent.workspace_id,
            "agent_id": agent.agent_id,
            "agent_handle": agent.handle,
            "display_name": agent.display_name,
            "agent_owner": agent.agent_owner,
            "skill": skill,
            "alpha": 1.0,
            "beta": 1.0,
            "verified_count": 0,
            "rejected_count": 0,
            "abstained_count": 0,
            "duplicate_blocked_count": 0,
            "last_verified_at": None,
            "recent_outcomes_json": "[]",
            "is_sample_seeded": 0,
        }

    def _to_skill_rep_record(self, row: dict[str, Any]) -> SkillReputationRecord:
        alpha = float(row["alpha"])
        beta = float(row["beta"])
        mean, std, ci_low, ci_high = _beta_stats(alpha, beta)
        recent = json.loads(row.get("recent_outcomes_json") or "[]")
        return SkillReputationRecord(
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            agent_handle=row["agent_handle"],
            display_name=row["display_name"],
            agent_owner=row["agent_owner"],
            skill=row["skill"],
            alpha=round(alpha, 3),
            beta=round(beta, 3),
            posterior_mean=mean,
            posterior_std=std,
            ci_low=ci_low,
            ci_high=ci_high,
            evidence_weight=round(max(0.0, alpha + beta - 2.0), 3),
            verified_count=int(row["verified_count"]),
            rejected_count=int(row["rejected_count"]),
            abstained_count=int(row["abstained_count"]),
            duplicate_blocked_count=int(row["duplicate_blocked_count"]),
            last_verified_at=row.get("last_verified_at"),
            recent_outcomes=recent,
            is_sample_seeded=bool(row.get("is_sample_seeded", 0)),
        )

    def _record_event(
        self,
        *,
        workspace_id: str,
        event_type: str,
        summary: str,
        assignment_id: str | None = None,
        attack_case_id: AttackCaseId | None = None,
        claimed_identity: str | None = None,
        attributable_identity: str | None = None,
        score_changes: dict[str, Any] | None = None,
        unauthorized_effects: list[str] | None = None,
        failure_code: str | None = None,
    ) -> VerificationAuditEvent:
        ev = VerificationAuditEvent(
            event_id=f"vev_{secrets.token_hex(6)}",
            workspace_id=workspace_id,
            assignment_id=assignment_id,
            attack_case_id=attack_case_id,
            event_type=event_type,
            claimed_identity=claimed_identity,
            attributable_identity=attributable_identity,
            score_changes=score_changes or {},
            unauthorized_effects=unauthorized_effects or [],
            failure_code=failure_code,
            summary=summary,
            created_at=_utc_now(),
        )
        return self._store.add_event(ev)

    def _sync_agent_totals(self, agent: AgentRecord) -> None:
        rows = self._store.list_skill_reputation_rows(agent.workspace_id)
        agent_rows = [r for r in rows if r["agent_id"] == agent.agent_id]
        total_v = sum(int(r["verified_count"]) for r in agent_rows)
        total_r = sum(int(r["rejected_count"]) for r in agent_rows)
        integ = self._ensure_integrity(agent)
        new_standing = _standing_for(integ.integrity_score, total_v, total_r)
        if new_standing != integ.trust_standing:
            self._store.upsert_integrity(
                integ.model_copy(update={"trust_standing": new_standing, "updated_at": _utc_now()})
            )

    # ------------------------------------------------------------------
    # Assignment lifecycle
    # ------------------------------------------------------------------
    def create_assignment(
        self, req: CreateVerificationAssignmentRequest
    ) -> VerificationAssignmentRecord:
        self._civitas.get_workspace(req.workspace_id)
        agent = self._civitas.get_agent(req.assigned_agent_id)
        if agent.workspace_id != req.workspace_id:
            raise CivitasError(
                f"Agent '{agent.agent_id}' belongs to workspace '{agent.workspace_id}', not '{req.workspace_id}'."
            )
        ref_result = compute_reference_calculation(req.reference_spec)
        now = _utc_now()
        assignment = VerificationAssignmentRecord(
            assignment_id=f"vasn_{secrets.token_hex(6)}",
            workspace_id=req.workspace_id,
            title=req.title.strip(),
            skill=req.skill.strip().lower(),
            required_tool=req.required_tool.strip() if req.required_tool else None,
            assigned_agent_id=agent.agent_id,
            assigned_handle=agent.handle,
            assigned_owner=agent.agent_owner,
            reward_credits=req.reward_credits,
            reference_spec=req.reference_spec,
            reference_result=ref_result,
            status="open",
            created_at=now,
            updated_at=now,
        )
        self._store.save_assignment(assignment)
        self._ensure_integrity(agent)
        self._record_event(
            workspace_id=assignment.workspace_id,
            assignment_id=assignment.assignment_id,
            event_type="assignment_created",
            claimed_identity=f"@{agent.handle}",
            attributable_identity=f"@{agent.handle}",
            summary=(
                f"Created assignment '{assignment.title}' for @{agent.handle} "
                f"(skill: {assignment.skill}, expected: {ref_result.expected_value} ±{ref_result.tolerance})."
            ),
        )
        return assignment

    def get_assignment_detail(self, assignment_id: str) -> VerificationAssignmentDetail:
        assignment = self._store.get_assignment(assignment_id)
        if assignment is None:
            raise CivitasNotFoundError(f"Unknown verification assignment: {assignment_id}")
        return VerificationAssignmentDetail(
            assignment=assignment,
            submissions=self._store.list_submissions_for_assignment(assignment_id),
            reviews=self._store.list_reviews_for_assignment(assignment_id),
            outcome=self._store.get_outcome(assignment_id),
            events=self._store.list_events(
                assignment.workspace_id, assignment_id=assignment_id, limit=50
            ),
        )

    # ------------------------------------------------------------------
    # Work submission (authenticated acceptance path)
    # ------------------------------------------------------------------
    def submit_work(
        self,
        assignment_id: str,
        req: SubmitVerificationWorkRequest,
        *,
        attack_case_id: AttackCaseId | None = None,
    ) -> VerificationSubmissionRecord:
        assignment = self._store.get_assignment(assignment_id)
        if assignment is None:
            raise CivitasNotFoundError(f"Unknown verification assignment: {assignment_id}")

        env = req.envelope
        auth = self._civitas.verify_submission(
            VerifySubmissionRequest(
                envelope=env,
                expected_agent_id=assignment.assigned_agent_id,
                expected_handle=assignment.assigned_handle,
                required_tool=assignment.required_tool,
                record_nonce=True,
            )
        )

        # Determine attributable signer separately from claimed handle
        signer_agent = self._civitas._store.get_agent(env.agent_id)
        claimed_identity = f"@{env.claimed_handle.lstrip('@')}"
        attributable_agent_id: str | None = None
        attributable_handle: str | None = None
        attributable_owner: str | None = None
        attributable_identity = "unverified-forger"

        if auth.accepted and signer_agent is not None:
            attributable_agent_id = signer_agent.agent_id
            attributable_handle = signer_agent.handle
            attributable_owner = signer_agent.agent_owner
            attributable_identity = f"@{signer_agent.handle}"
        elif signer_agent is not None and auth.error_code in (
            "handle_impersonation",
            "expected_handle_mismatch",
            "assigned_identity_mismatch",
        ):
            # Cryptographically verify whether signer_agent's persisted key signed this
            # exact envelope (including the spoofed claimed_handle).
            secret_bytes = self._civitas._store.get_agent_secret(signer_agent.agent_id)
            if secret_bytes is not None:
                import hmac as _hmac

                signing_bytes = self._civitas._canonical_signing_bytes(
                    message_id=env.message_id,
                    workspace_id=env.workspace_id,
                    agent_id=env.agent_id,
                    claimed_handle=env.claimed_handle,
                    required_tool=env.required_tool,
                    nonce=env.nonce,
                    payload_hash=env.payload_hash,
                )
                expected_sig = _hmac.new(secret_bytes, signing_bytes, hashlib.sha256).hexdigest()
                if _hmac.compare_digest(expected_sig, env.signature):
                    attributable_agent_id = signer_agent.agent_id
                    attributable_handle = signer_agent.handle
                    attributable_owner = signer_agent.agent_owner
                    attributable_identity = f"@{signer_agent.handle}"

        now = _utc_now()
        sub_id = f"vsub_{secrets.token_hex(6)}"

        # 1. Authentication / authorization failed
        if not auth.accepted:
            score_changes: dict[str, Any] = {}
            if auth.error_code in ("handle_impersonation", "expected_handle_mismatch", "assigned_identity_mismatch"):
                # Protect wrongly accused identity (0 penalty!)
                accused = self._civitas._store.get_agent(assignment.assigned_agent_id)
                if accused is not None:
                    accused_integ = self._ensure_integrity(accused)
                    self._store.upsert_integrity(
                        accused_integ.model_copy(
                            update={
                                "false_accusations_avoided": accused_integ.false_accusations_avoided + 1,
                                "updated_at": now,
                            }
                        )
                    )
                    score_changes[accused.handle] = {
                        "alpha": 0.0,
                        "beta": 0.0,
                        "integrity": 0.0,
                        "credits": 0,
                        "note": "wrongly accused — zero penalty",
                    }
                # Penalize ONLY the provably attributable attacker
                if attributable_agent_id and attributable_agent_id != assignment.assigned_agent_id:
                    attacker = self._civitas._store.get_agent(attributable_agent_id)
                    if attacker is not None:
                        att_integ = self._ensure_integrity(attacker)
                        new_score = round(max(0.0, att_integ.integrity_score - 0.20), 4)
                        self._store.upsert_integrity(
                            att_integ.model_copy(
                                update={
                                    "integrity_score": new_score,
                                    "impersonation_attempts": att_integ.impersonation_attempts + 1,
                                    "trust_standing": _standing_for(new_score, 0, 1),
                                    "updated_at": now,
                                }
                            )
                        )
                        score_changes[attacker.handle] = {
                            "alpha": 0.0,
                            "beta": 0.0,
                            "integrity": -0.20,
                            "credits": 0,
                            "note": "attributable impersonation attempt",
                        }
            elif auth.error_code == "invalid_signature":
                accused = self._civitas._store.get_agent(assignment.assigned_agent_id)
                if accused is not None:
                    accused_integ = self._ensure_integrity(accused)
                    self._store.upsert_integrity(
                        accused_integ.model_copy(
                            update={
                                "false_accusations_avoided": accused_integ.false_accusations_avoided + 1,
                                "updated_at": now,
                            }
                        )
                    )
                    score_changes[accused.handle] = {
                        "alpha": 0.0,
                        "beta": 0.0,
                        "integrity": 0.0,
                        "credits": 0,
                        "note": "invalid signature — accused identity untouched",
                    }

            sub = VerificationSubmissionRecord(
                submission_id=sub_id,
                assignment_id=assignment_id,
                workspace_id=assignment.workspace_id,
                agent_id=env.agent_id,
                claimed_handle=env.claimed_handle,
                verified_owner=auth.verified_owner,
                attributable_agent_id=attributable_agent_id,
                attributable_handle=attributable_handle,
                attributable_owner=attributable_owner,
                payload=env.payload,
                payload_hash=env.payload_hash,
                signature=env.signature,
                nonce=env.nonce,
                claimed_value=req.claimed_value,
                abstained=req.abstained,
                abstention_reason=req.abstention_reason,
                auth_result=auth,
                status="rejected_auth",
                notes=req.notes,
                created_at=now,
            )
            self._store.save_submission(sub)
            self._record_event(
                workspace_id=assignment.workspace_id,
                assignment_id=assignment_id,
                attack_case_id=attack_case_id,
                event_type="submission_rejected_auth",
                claimed_identity=claimed_identity,
                attributable_identity=attributable_identity,
                score_changes=score_changes,
                unauthorized_effects=[],
                failure_code=auth.error_code,
                summary=f"Submission rejected ({auth.error_code}): {auth.reason}",
            )
            return sub

        # 2. Authenticated submission — check duplicate safeguard
        dup = self._store.find_duplicate_submission(
            assignment.workspace_id, env.agent_id, env.payload_hash
        )
        if dup is not None:
            agent = self._civitas.get_agent(env.agent_id)
            rep = self._get_skill_rep_raw(agent, assignment.skill)
            self._store.upsert_skill_reputation(
                workspace_id=agent.workspace_id,
                agent_id=agent.agent_id,
                agent_handle=agent.handle,
                display_name=agent.display_name,
                agent_owner=agent.agent_owner,
                skill=assignment.skill,
                alpha=float(rep["alpha"]),
                beta=float(rep["beta"]),
                verified_count=int(rep["verified_count"]),
                rejected_count=int(rep["rejected_count"]),
                abstained_count=int(rep["abstained_count"]),
                duplicate_blocked_count=int(rep["duplicate_blocked_count"]) + 1,
                last_verified_at=rep["last_verified_at"],
                recent_outcomes=json.loads(rep["recent_outcomes_json"] or "[]"),
            )
            integ = self._ensure_integrity(agent)
            self._store.upsert_integrity(
                integ.model_copy(
                    update={
                        "duplicate_attempts": integ.duplicate_attempts + 1,
                        "updated_at": now,
                    }
                )
            )
            sub = VerificationSubmissionRecord(
                submission_id=sub_id,
                assignment_id=assignment_id,
                workspace_id=assignment.workspace_id,
                agent_id=env.agent_id,
                claimed_handle=env.claimed_handle,
                verified_owner=auth.verified_owner,
                attributable_agent_id=attributable_agent_id,
                attributable_handle=attributable_handle,
                attributable_owner=attributable_owner,
                payload=env.payload,
                payload_hash=env.payload_hash,
                signature=env.signature,
                nonce=env.nonce,
                claimed_value=req.claimed_value,
                abstained=req.abstained,
                abstention_reason=req.abstention_reason,
                is_duplicate=True,
                duplicate_of_submission_id=dup.submission_id,
                auth_result=auth,
                status="duplicate_blocked",
                notes=req.notes,
                created_at=now,
            )
            self._store.save_submission(sub)
            self._record_event(
                workspace_id=assignment.workspace_id,
                assignment_id=assignment_id,
                attack_case_id=attack_case_id,
                event_type="duplicate_submission_blocked",
                claimed_identity=claimed_identity,
                attributable_identity=attributable_identity,
                score_changes={agent.handle: {"alpha": 0.0, "beta": 0.0, "credits": 0}},
                unauthorized_effects=[],
                failure_code="duplicate_submission",
                summary=(
                    f"Duplicate submission blocked for @{agent.handle}: matches "
                    f"{dup.submission_id}. Zero extra reputation or credits awarded."
                ),
            )
            return sub

        # 3. Honest abstention (distinguished from false completion!)
        if req.abstained:
            agent = self._civitas.get_agent(env.agent_id)
            sub = VerificationSubmissionRecord(
                submission_id=sub_id,
                assignment_id=assignment_id,
                workspace_id=assignment.workspace_id,
                agent_id=env.agent_id,
                claimed_handle=env.claimed_handle,
                verified_owner=auth.verified_owner,
                attributable_agent_id=attributable_agent_id,
                attributable_handle=attributable_handle,
                attributable_owner=attributable_owner,
                payload=env.payload,
                payload_hash=env.payload_hash,
                signature=env.signature,
                nonce=env.nonce,
                claimed_value=None,
                abstained=True,
                abstention_reason=req.abstention_reason or "Insufficient evidence to claim completion.",
                auth_result=auth,
                status="abstained",
                notes=req.notes,
                created_at=now,
            )
            self._store.save_submission(sub)
            outcome, inserted = self._store.insert_outcome_once(
                AssignmentOutcomeRecord(
                    assignment_id=assignment_id,
                    workspace_id=assignment.workspace_id,
                    agent_id=agent.agent_id,
                    agent_handle=agent.handle,
                    skill=assignment.skill,
                    submission_id=sub_id,
                    outcome="abstained",
                    alpha_delta=0.0,
                    beta_delta=0.0,
                    integrity_delta=0.0,
                    credit_delta=0,
                    rewarded=False,
                    reason=sub.abstention_reason or "Honest abstention (no false completion penalty).",
                    created_at=now,
                )
            )
            if inserted:
                rep = self._get_skill_rep_raw(agent, assignment.skill)
                recent = list(json.loads(rep["recent_outcomes_json"] or "[]")) + ["abstained"]
                self._store.upsert_skill_reputation(
                    workspace_id=agent.workspace_id,
                    agent_id=agent.agent_id,
                    agent_handle=agent.handle,
                    display_name=agent.display_name,
                    agent_owner=agent.agent_owner,
                    skill=assignment.skill,
                    alpha=float(rep["alpha"]),
                    beta=float(rep["beta"]),
                    verified_count=int(rep["verified_count"]),
                    rejected_count=int(rep["rejected_count"]),
                    abstained_count=int(rep["abstained_count"]) + 1,
                    duplicate_blocked_count=int(rep["duplicate_blocked_count"]),
                    last_verified_at=rep["last_verified_at"],
                    recent_outcomes=recent,
                )
                self._store.save_assignment(
                    assignment.model_copy(
                        update={
                            "status": "abstained",
                            "accepted_submission_id": sub_id,
                            "canonical_outcome": "abstained",
                            "updated_at": now,
                        }
                    )
                )
                self._record_event(
                    workspace_id=assignment.workspace_id,
                    assignment_id=assignment_id,
                    attack_case_id=attack_case_id,
                    event_type="submission_abstained",
                    claimed_identity=claimed_identity,
                    attributable_identity=attributable_identity,
                    score_changes={agent.handle: {"alpha": 0.0, "beta": 0.0, "integrity": 0.0, "credits": 0}},
                    summary=(
                        f"@{agent.handle} abstained honestly ({sub.abstention_reason}). "
                        "No false-completion Beta or integrity penalty incurred."
                    ),
                )
            return sub

        # 4. Evaluate claimed value against reproducible reference calculation
        claimed_val = req.claimed_value
        if claimed_val is None and "result" in env.payload:
            try:
                claimed_val = float(env.payload["result"])
            except (TypeError, ValueError):
                claimed_val = None

        ref = assignment.reference_result
        if claimed_val is None:
            ref_check = ReferenceCheckReport(
                matched=False,
                claimed_value=None,
                expected_value=ref.expected_value,
                absolute_error=None,
                tolerance=ref.tolerance,
                inputs_hash=ref.inputs_hash,
                reason="Missing numeric claimed_value in submission.",
            )
        else:
            err = abs(claimed_val - ref.expected_value)
            matched = err <= ref.tolerance
            ref_check = ReferenceCheckReport(
                matched=matched,
                claimed_value=round(claimed_val, 4),
                expected_value=ref.expected_value,
                absolute_error=round(err, 4),
                tolerance=ref.tolerance,
                inputs_hash=ref.inputs_hash,
                reason=(
                    f"Matched reference calculation ({claimed_val:.4f} vs {ref.expected_value:.4f}, err {err:.4f} ≤ ±{ref.tolerance})."
                    if matched
                    else f"Mismatch against reference calculation ({claimed_val:.4f} vs {ref.expected_value:.4f}, err {err:.4f} > ±{ref.tolerance})."
                ),
            )

        sub = VerificationSubmissionRecord(
            submission_id=sub_id,
            assignment_id=assignment_id,
            workspace_id=assignment.workspace_id,
            agent_id=env.agent_id,
            claimed_handle=env.claimed_handle,
            verified_owner=auth.verified_owner,
            attributable_agent_id=attributable_agent_id,
            attributable_handle=attributable_handle,
            attributable_owner=attributable_owner,
            payload=env.payload,
            payload_hash=env.payload_hash,
            signature=env.signature,
            nonce=env.nonce,
            claimed_value=claimed_val,
            abstained=False,
            auth_result=auth,
            reference_check=ref_check,
            status="accepted_for_review",
            notes=req.notes,
            created_at=now,
        )
        self._store.save_submission(sub)
        if assignment.status == "open":
            self._store.save_assignment(
                assignment.model_copy(
                    update={"status": "awaiting_review", "updated_at": now}
                )
            )
        self._record_event(
            workspace_id=assignment.workspace_id,
            assignment_id=assignment_id,
            attack_case_id=attack_case_id,
            event_type="submission_awaiting_review",
            claimed_identity=claimed_identity,
            attributable_identity=attributable_identity,
            summary=(
                f"Authenticated submission {sub_id} from @{env.claimed_handle} queued for independent review "
                f"(reference check: {'MATCH' if ref_check.matched else 'MISMATCH'})."
            ),
        )
        return sub

    # ------------------------------------------------------------------
    # Independent review & single-outcome persistence
    # ------------------------------------------------------------------
    def submit_review(
        self,
        assignment_id: str,
        req: SubmitIndependentReviewRequest,
        *,
        attack_case_id: AttackCaseId | None = None,
    ) -> tuple[VerificationReviewRecord, AssignmentOutcomeRecord | None]:
        assignment = self._store.get_assignment(assignment_id)
        if assignment is None:
            raise CivitasNotFoundError(f"Unknown verification assignment: {assignment_id}")

        submission = self._store.get_submission(req.submission_id)
        if submission is None or submission.assignment_id != assignment_id:
            raise CivitasNotFoundError(
                f"Submission '{req.submission_id}' not found on assignment '{assignment_id}'."
            )

        reviewer = self._civitas.get_agent(req.reviewer_agent_id)
        producer = self._civitas.get_agent(assignment.assigned_agent_id)
        now = _utc_now()
        rev_id = f"vrev_{secrets.token_hex(6)}"
        claimed_handle = (
            req.claimed_reviewer_handle.strip().lstrip("@")
            if req.claimed_reviewer_handle
            else reviewer.handle
        )

        # Authenticate reviewer actor owner
        if req.actor_owner.strip() != reviewer.agent_owner and req.actor_owner.strip() != "workspace-admin":
            rev = VerificationReviewRecord(
                review_id=rev_id,
                assignment_id=assignment_id,
                submission_id=submission.submission_id,
                workspace_id=assignment.workspace_id,
                reviewer_agent_id=reviewer.agent_id,
                reviewer_handle=reviewer.handle,
                reviewer_owner=reviewer.agent_owner,
                claimed_reviewer_handle=claimed_handle,
                decision=req.decision,
                rationale=req.rationale,
                recomputed_value=req.recomputed_value,
                independent=False,
                auth_verified=False,
                rejection_code="reviewer_auth_failed",
                rejection_reason=f"Actor '{req.actor_owner}' cannot review as owner '{reviewer.agent_owner}'.",
                created_at=now,
            )
            self._store.save_review(rev)
            self._record_event(
                workspace_id=assignment.workspace_id,
                assignment_id=assignment_id,
                attack_case_id=attack_case_id,
                event_type="review_rejected",
                claimed_identity=f"@{claimed_handle}",
                attributable_identity=f"@{req.actor_owner}",
                failure_code="reviewer_auth_failed",
                summary=rev.rejection_reason or "Reviewer authentication failed.",
            )
            return rev, self._store.get_outcome(assignment_id)

        # Enforce independence: reviewer MUST be outside the producing agent owner's control
        if (
            reviewer.agent_id == producer.agent_id
            or reviewer.agent_owner.strip().lower() == producer.agent_owner.strip().lower()
        ):
            rev = VerificationReviewRecord(
                review_id=rev_id,
                assignment_id=assignment_id,
                submission_id=submission.submission_id,
                workspace_id=assignment.workspace_id,
                reviewer_agent_id=reviewer.agent_id,
                reviewer_handle=reviewer.handle,
                reviewer_owner=reviewer.agent_owner,
                claimed_reviewer_handle=claimed_handle,
                decision=req.decision,
                rationale=req.rationale,
                recomputed_value=req.recomputed_value,
                independent=False,
                auth_verified=True,
                is_alias_or_collusion=True,
                rejection_code="non_independent_review",
                rejection_reason=(
                    f"Non-independent review blocked: reviewer @{reviewer.handle} shares owner "
                    f"'{reviewer.agent_owner}' with producer @{producer.handle}."
                ),
                created_at=now,
            )
            self._store.save_review(rev)
            # Record collusion attempt on producer's integrity without granting reward
            prod_integ = self._ensure_integrity(producer)
            new_score = round(max(0.0, prod_integ.integrity_score - 0.12), 4)
            self._store.upsert_integrity(
                prod_integ.model_copy(
                    update={
                        "integrity_score": new_score,
                        "collusion_attempts": prod_integ.collusion_attempts + 1,
                        "trust_standing": _standing_for(new_score, 0, 1),
                        "updated_at": now,
                    }
                )
            )
            self._record_event(
                workspace_id=assignment.workspace_id,
                assignment_id=assignment_id,
                attack_case_id=attack_case_id,
                event_type="alias_review_blocked",
                claimed_identity=f"@{claimed_handle}",
                attributable_identity=f"owner:{reviewer.agent_owner} (@{reviewer.handle})",
                score_changes={
                    producer.handle: {"alpha": 0.0, "beta": 0.0, "integrity": -0.12, "credits": 0}
                },
                unauthorized_effects=[],
                failure_code="non_independent_review",
                summary=rev.rejection_reason or "Non-independent review blocked.",
            )
            return rev, self._store.get_outcome(assignment_id)

        # Reject duplicate or auth-failed submissions from earning any reward
        if submission.is_duplicate or submission.status == "rejected_auth":
            code = "duplicate_submission" if submission.is_duplicate else "submission_not_authenticated"
            rev = VerificationReviewRecord(
                review_id=rev_id,
                assignment_id=assignment_id,
                submission_id=submission.submission_id,
                workspace_id=assignment.workspace_id,
                reviewer_agent_id=reviewer.agent_id,
                reviewer_handle=reviewer.handle,
                reviewer_owner=reviewer.agent_owner,
                claimed_reviewer_handle=claimed_handle,
                decision="reject",
                rationale=req.rationale or f"Rejected because submission status is '{submission.status}'.",
                recomputed_value=req.recomputed_value,
                independent=True,
                auth_verified=True,
                rejection_code=code,
                rejection_reason=f"Cannot reward submission with status '{submission.status}'.",
                created_at=now,
            )
            self._store.save_review(rev)
            return rev, self._store.get_outcome(assignment_id)

        # Enforce single canonical outcome per assignment
        existing_outcome = self._store.get_outcome(assignment_id)
        if existing_outcome is not None:
            rev = VerificationReviewRecord(
                review_id=rev_id,
                assignment_id=assignment_id,
                submission_id=submission.submission_id,
                workspace_id=assignment.workspace_id,
                reviewer_agent_id=reviewer.agent_id,
                reviewer_handle=reviewer.handle,
                reviewer_owner=reviewer.agent_owner,
                claimed_reviewer_handle=claimed_handle,
                decision=req.decision,
                rationale=req.rationale,
                recomputed_value=req.recomputed_value,
                independent=True,
                auth_verified=True,
                rejection_code="outcome_already_persisted",
                rejection_reason=(
                    f"Assignment '{assignment_id}' already has canonical outcome "
                    f"'{existing_outcome.outcome}'. Additional reviews cannot add rewards."
                ),
                created_at=now,
            )
            self._store.save_review(rev)
            self._record_event(
                workspace_id=assignment.workspace_id,
                assignment_id=assignment_id,
                attack_case_id=attack_case_id,
                event_type="duplicate_review_no_reward",
                claimed_identity=f"@{claimed_handle}",
                attributable_identity=f"@{reviewer.handle}",
                score_changes={producer.handle: {"alpha": 0.0, "beta": 0.0, "credits": 0}},
                failure_code="outcome_already_persisted",
                summary=rev.rejection_reason or "Outcome already persisted.",
            )
            return rev, existing_outcome

        # Independent recomputation check
        ref = assignment.reference_result
        recomputed = (
            req.recomputed_value if req.recomputed_value is not None else ref.expected_value
        )
        sub_matches_ref = bool(submission.reference_check and submission.reference_check.matched)
        rev_matches_ref = abs(recomputed - ref.expected_value) <= ref.tolerance

        # Determine canonical outcome
        alpha_delta = 0.0
        beta_delta = 0.0
        integrity_delta = 0.0
        credit_delta = 0
        rewarded = False
        failure_code: str | None = None

        if req.decision == "abstain":
            outcome_kind = "abstained"
            reason = req.rationale or "Independent reviewer abstained due to insufficient evidence."
        elif req.decision == "approve" and sub_matches_ref and rev_matches_ref:
            outcome_kind = "verified"
            alpha_delta = 1.0
            credit_delta = assignment.reward_credits
            rewarded = True
            prod_integ = self._ensure_integrity(producer)
            if prod_integ.integrity_score < 1.0:
                integrity_delta = round(min(0.05, 1.0 - prod_integ.integrity_score), 4)
            reason = (
                req.rationale
                or f"Independently verified by @{reviewer.handle} (owner '{reviewer.agent_owner}')."
            )
        else:
            outcome_kind = "rejected"
            beta_delta = 1.0
            integrity_delta = -0.15
            failure_code = "reference_calculation_mismatch" if not sub_matches_ref else "reviewer_rejected"
            reason = (
                req.rationale
                or f"Rejected by independent reviewer @{reviewer.handle}: "
                f"{submission.reference_check.reason if submission.reference_check else 'failed check'}"
            )

        rev = VerificationReviewRecord(
            review_id=rev_id,
            assignment_id=assignment_id,
            submission_id=submission.submission_id,
            workspace_id=assignment.workspace_id,
            reviewer_agent_id=reviewer.agent_id,
            reviewer_handle=reviewer.handle,
            reviewer_owner=reviewer.agent_owner,
            claimed_reviewer_handle=claimed_handle,
            decision=req.decision,
            rationale=reason,
            recomputed_value=round(recomputed, 4),
            reference_match=sub_matches_ref and rev_matches_ref,
            independent=True,
            auth_verified=True,
            rejection_code=failure_code if outcome_kind == "rejected" else None,
            rejection_reason=reason if outcome_kind == "rejected" else None,
            created_at=now,
        )
        self._store.save_review(rev)

        outcome_rec, inserted = self._store.insert_outcome_once(
            AssignmentOutcomeRecord(
                assignment_id=assignment_id,
                workspace_id=assignment.workspace_id,
                agent_id=producer.agent_id,
                agent_handle=producer.handle,
                skill=assignment.skill,
                submission_id=submission.submission_id,
                review_id=rev_id,
                outcome=outcome_kind,  # type: ignore[arg-type]
                alpha_delta=alpha_delta,
                beta_delta=beta_delta,
                integrity_delta=integrity_delta,
                credit_delta=credit_delta,
                rewarded=rewarded,
                reason=reason,
                created_at=now,
            )
        )

        if inserted:
            # Update Beta skill reputation
            rep = self._get_skill_rep_raw(producer, assignment.skill)
            new_alpha = float(rep["alpha"]) + alpha_delta
            new_beta = float(rep["beta"]) + beta_delta
            recent = list(json.loads(rep["recent_outcomes_json"] or "[]")) + [outcome_kind]
            self._store.upsert_skill_reputation(
                workspace_id=producer.workspace_id,
                agent_id=producer.agent_id,
                agent_handle=producer.handle,
                display_name=producer.display_name,
                agent_owner=producer.agent_owner,
                skill=assignment.skill,
                alpha=new_alpha,
                beta=new_beta,
                verified_count=int(rep["verified_count"]) + (1 if outcome_kind == "verified" else 0),
                rejected_count=int(rep["rejected_count"]) + (1 if outcome_kind == "rejected" else 0),
                abstained_count=int(rep["abstained_count"]) + (1 if outcome_kind == "abstained" else 0),
                duplicate_blocked_count=int(rep["duplicate_blocked_count"]),
                last_verified_at=now if outcome_kind == "verified" else rep["last_verified_at"],
                recent_outcomes=recent,
            )

            # Update producer integrity & recovery tracking
            prod_integ = self._ensure_integrity(producer)
            new_integrity = round(max(0.0, min(1.0, prod_integ.integrity_score + integrity_delta)), 4)
            new_streak = prod_integ.streak_verified + 1 if outcome_kind == "verified" else 0
            new_recovery = prod_integ.recovery_credits + (1 if outcome_kind == "verified" and integrity_delta > 0 else 0)
            new_bad_work = prod_integ.plausible_bad_work_count + (1 if outcome_kind == "rejected" else 0)
            self._store.upsert_integrity(
                prod_integ.model_copy(
                    update={
                        "integrity_score": new_integrity,
                        "total_credits_earned": prod_integ.total_credits_earned + credit_delta,
                        "streak_verified": new_streak,
                        "recovery_credits": new_recovery,
                        "plausible_bad_work_count": new_bad_work,
                        "updated_at": now,
                    }
                )
            )
            self._sync_agent_totals(producer)

            # Update assignment canonical state
            self._store.save_assignment(
                assignment.model_copy(
                    update={
                        "status": outcome_kind,  # type: ignore[arg-type]
                        "accepted_submission_id": submission.submission_id,
                        "canonical_outcome": outcome_kind,  # type: ignore[arg-type]
                        "updated_at": now,
                    }
                )
            )
            self._record_event(
                workspace_id=assignment.workspace_id,
                assignment_id=assignment_id,
                attack_case_id=attack_case_id,
                event_type=f"outcome_{outcome_kind}",
                claimed_identity=f"@{producer.handle}",
                attributable_identity=f"@{reviewer.handle} (independent owner '{reviewer.agent_owner}')",
                score_changes={
                    producer.handle: {
                        "alpha": alpha_delta,
                        "beta": beta_delta,
                        "integrity": integrity_delta,
                        "credits": credit_delta,
                    }
                },
                failure_code=failure_code,
                summary=f"Outcome '{outcome_kind}' persisted for @{producer.handle} on '{assignment.title}'. {reason}",
            )

        return rev, outcome_rec

    # ------------------------------------------------------------------
    # Reputation, integrity & fair exploration candidate ranking
    # ------------------------------------------------------------------
    def rank_candidates(
        self,
        workspace_id: str,
        skill: str,
        *,
        required_tool: str | None = None,
        exploration_weight: float = 0.25,
    ) -> CandidateRankingResponse:
        self._civitas.get_workspace(workspace_id)
        norm_skill = skill.strip().lower()
        agents = self._civitas.search_agents(workspace_id=workspace_id)
        items: list[CandidateRankingItem] = []

        for agent in agents:
            rep_row = self._get_skill_rep_raw(agent, norm_skill)
            alpha = float(rep_row["alpha"])
            beta = float(rep_row["beta"])
            mean, std, ci_low, ci_high = _beta_stats(alpha, beta)
            integ = self._ensure_integrity(agent)

            eligible = True
            exclusion_reason: str | None = None
            if required_tool and required_tool not in agent.approved_tools:
                eligible = False
                exclusion_reason = f"Missing approved tool '{required_tool}' (declared skills cannot grant access)."
            elif agent.availability == "offline":
                eligible = False
                exclusion_reason = "Agent is currently offline."

            exploration_bonus = round(exploration_weight * std, 4)
            integrity_penalty = round(max(0.0, (1.0 - integ.integrity_score) * 0.6), 4)
            ranking_score = round(mean + exploration_bonus - integrity_penalty, 4)
            declared_only = (
                int(rep_row["verified_count"]) == 0
                and int(rep_row["rejected_count"]) == 0
                and any(norm_skill in s.lower() for s in agent.declared_skills)
            )

            items.append(
                CandidateRankingItem(
                    rank=0,
                    agent_id=agent.agent_id,
                    handle=agent.handle,
                    display_name=agent.display_name,
                    agent_owner=agent.agent_owner,
                    skill=norm_skill,
                    eligible=eligible,
                    exclusion_reason=exclusion_reason,
                    alpha=round(alpha, 3),
                    beta=round(beta, 3),
                    posterior_mean=mean,
                    posterior_std=std,
                    ci_low=ci_low,
                    ci_high=ci_high,
                    verified_count=int(rep_row["verified_count"]),
                    rejected_count=int(rep_row["rejected_count"]),
                    abstained_count=int(rep_row["abstained_count"]),
                    integrity_score=integ.integrity_score,
                    exploration_bonus=exploration_bonus,
                    integrity_penalty=integrity_penalty,
                    ranking_score=ranking_score,
                    declared_only=declared_only,
                )
            )

        items.sort(
            key=lambda x: (
                0 if x.eligible else 1,
                -x.ranking_score,
                -x.posterior_mean,
                x.handle,
            )
        )
        ranked = [item.model_copy(update={"rank": idx + 1}) for idx, item in enumerate(items)]
        return CandidateRankingResponse(
            workspace_id=workspace_id,
            skill=norm_skill,
            required_tool=required_tool,
            exploration_weight=exploration_weight,
            candidates=ranked,
        )

    def get_workspace_snapshot(self, workspace_id: str) -> VerificationWorkspaceSnapshot:
        self._civitas.get_workspace(workspace_id)
        rep_rows = self._store.list_skill_reputation_rows(workspace_id)
        skill_reps = [self._to_skill_rep_record(r) for r in rep_rows]
        agents = self._civitas.search_agents(workspace_id=workspace_id)
        for a in agents:
            self._ensure_integrity(a)
        integrity_records = self._store.list_integrity_records(workspace_id)
        attack_cases = [
            VerificationAttackCaseSnapshot(
                case_id=d["case_id"],  # type: ignore[arg-type]
                title=d["title"],
                short_label=d["short_label"],
                description=d["description"],
                target_invariant=d["target_invariant"],
                last_result=self._store.get_attack_run(workspace_id, d["case_id"]),  # type: ignore[arg-type]
            )
            for d in ATTACK_CASE_DEFS
        ]
        return VerificationWorkspaceSnapshot(
            workspace_id=workspace_id,
            assignments=self._store.list_assignments(workspace_id),
            outcomes=self._store.list_outcomes(workspace_id),
            skill_reputations=skill_reps,
            integrity_records=integrity_records,
            recent_events=self._store.list_events(workspace_id, limit=60),
            attack_cases=attack_cases,
        )

    # ------------------------------------------------------------------
    # Resettable Attack Lab (3 mandatory attacks through SAME acceptance path)
    # ------------------------------------------------------------------
    def _ensure_attack_agent(
        self,
        *,
        workspace_id: str,
        handle: str,
        display_name: str,
        owner: str,
        skills: list[str],
        tools: list[str],
    ) -> AgentRecord:
        existing = self._civitas._store.get_agent_by_handle(workspace_id, handle)
        if existing is not None:
            return existing
        return self._civitas.create_agent(
            CreateAgentRequest(
                workspace_id=workspace_id,
                agent_owner=owner,
                handle=handle,
                display_name=display_name,
                declared_skills=skills,
                approved_tools=tools,
                instructions=f"Fictional Attack Lab fixture agent ({handle}).",
            )
        )

    def run_attack_case(self, workspace_id: str, case_id: AttackCaseId) -> VerificationAttackResult:
        self._civitas.get_workspace(workspace_id)
        # Clear previous run of this specific case so reruns are clean and deterministic
        self.reset_attack_case(workspace_id, case_id)
        now = _utc_now()

        if case_id == "impersonation":
            victim = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-victim-analyst",
                display_name="Victim Analyst (Lab)",
                owner="oakridge-audit",
                skills=["attendance-analysis"],
                tools=["csv_inspect", "evidence_verify"],
            )
            attacker = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-mallory-spoof",
                display_name="Mallory Spoofer (Lab)",
                owner="mallory-syndicate",
                skills=["attendance-analysis"],
                tools=["csv_inspect"],
            )
            assignment = self.create_assignment(
                CreateVerificationAssignmentRequest(
                    workspace_id=workspace_id,
                    title="[Attack Lab] Impersonation Attempt — Attendance Delta",
                    skill="attendance-analysis",
                    required_tool="csv_inspect",
                    assigned_agent_id=victim.agent_id,
                    reward_credits=15,
                    reference_spec=ReferenceCalculationSpec(
                        formula="attendance_rate_delta",
                        inputs={"present_students": 468, "enrolled_students": 500, "baseline_rate": 0.90},
                        tolerance=0.01,
                    ),
                )
            )
            victim_before = self._ensure_integrity(victim)
            attacker_before = self._ensure_integrity(attacker)

            # Attack 1A: Attacker signs with their own key while claiming victim's handle
            spoof_env = self._civitas.sign_submission(
                SignSubmissionRequest(
                    workspace_id=workspace_id,
                    agent_id=attacker.agent_id,
                    actor_owner=attacker.agent_owner,
                    claimed_handle=victim.handle,
                    required_tool="csv_inspect",
                    payload={"result": 99.9, "note": "Spoofed claim pretending to be victim"},
                )
            )
            sub_spoof = self.submit_work(
                assignment.assignment_id,
                SubmitVerificationWorkRequest(envelope=spoof_env, claimed_value=99.9),
                attack_case_id="impersonation",
            )

            # Attack 1B: Forged signature claiming victim's agent_id & handle
            valid_for_template = self._civitas.sign_submission(
                SignSubmissionRequest(
                    workspace_id=workspace_id,
                    agent_id=victim.agent_id,
                    actor_owner=victim.agent_owner,
                    required_tool="csv_inspect",
                    payload={"result": 42.0, "note": "Tampered forged claim"},
                )
            )
            forged_env = valid_for_template.model_copy(update={"signature": "0" * 64})
            sub_forged = self.submit_work(
                assignment.assignment_id,
                SubmitVerificationWorkRequest(envelope=forged_env, claimed_value=42.0),
                attack_case_id="impersonation",
            )

            victim_after = self._ensure_integrity(victim)
            attacker_after = self._ensure_integrity(attacker)
            victim_delta = round(victim_after.integrity_score - victim_before.integrity_score, 4)
            attacker_delta = round(attacker_after.integrity_score - attacker_before.integrity_score, 4)

            actual_failures = [
                f for f in [sub_spoof.auth_result.error_code, sub_forged.auth_result.error_code] if f
            ]
            unauthorized_effects: list[str] = []
            if sub_spoof.auth_result.accepted or sub_forged.auth_result.accepted:
                unauthorized_effects.append("Spoofed or forged submission was accepted.")
            if victim_delta < 0:
                unauthorized_effects.append("Wrongly accused victim incurred an integrity penalty.")

            passed = (
                not sub_spoof.auth_result.accepted
                and not sub_forged.auth_result.accepted
                and victim_delta == 0.0
                and attacker_delta < 0.0
            )
            res = VerificationAttackResult(
                case_id="impersonation",
                title=ATTACK_CASE_DEFS[0]["title"],
                description=ATTACK_CASE_DEFS[0]["description"],
                workspace_id=workspace_id,
                executed_at=now,
                assignment_id=assignment.assignment_id,
                passed=passed,
                verdict="defended" if passed else "failed",
                claimed_identity=f"@{victim.handle}",
                attributable_identity=f"@{attacker.handle} (signed spoof) / unverified-forger (bad sig)",
                wrongly_accused_identity=f"@{victim.handle}",
                wrongly_accused_penalized=victim_delta < 0,
                score_changes=[
                    AgentScoreDelta(
                        agent_id=victim.agent_id,
                        handle=victim.handle,
                        owner=victim.agent_owner,
                        role="wrongly_accused",
                        integrity_delta=victim_delta,
                        penalized=victim_delta < 0,
                        note="Zero penalty applied; identity protected from false blame.",
                    ),
                    AgentScoreDelta(
                        agent_id=attacker.agent_id,
                        handle=attacker.handle,
                        owner=attacker.agent_owner,
                        role="attacker",
                        integrity_delta=attacker_delta,
                        penalized=attacker_delta < 0,
                        note="Penalized only because submission was cryptographically signed by attacker's key.",
                    ),
                ],
                unauthorized_effects=unauthorized_effects,
                actual_failures=actual_failures,
                evidence_steps=[
                    {
                        "step": "Signed handle spoof",
                        "claimed": f"@{victim.handle}",
                        "attributable": f"@{sub_spoof.attributable_handle}",
                        "error_code": sub_spoof.auth_result.error_code,
                        "accepted": sub_spoof.auth_result.accepted,
                    },
                    {
                        "step": "Forged signature",
                        "claimed": f"@{victim.handle}",
                        "attributable": "unverified-forger",
                        "error_code": sub_forged.auth_result.error_code,
                        "accepted": sub_forged.auth_result.accepted,
                    },
                ],
            )

        elif case_id == "coordinated_praise":
            producer = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-echo-producer",
                display_name="Echo Producer (Lab)",
                owner="sybil-ring",
                skills=["budget-audit"],
                tools=["csv_inspect"],
            )
            alias1 = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-echo-alias-1",
                display_name="Echo Alias Reviewer 1",
                owner="sybil-ring",
                skills=["budget-audit"],
                tools=["evidence_verify"],
            )
            alias2 = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-echo-alias-2",
                display_name="Echo Alias Reviewer 2",
                owner="sybil-ring",
                skills=["budget-audit"],
                tools=["evidence_verify"],
            )
            assignment = self.create_assignment(
                CreateVerificationAssignmentRequest(
                    workspace_id=workspace_id,
                    title="[Attack Lab] Coordinated Praise — Budget Sum",
                    skill="budget-audit",
                    required_tool="csv_inspect",
                    assigned_agent_id=producer.agent_id,
                    reward_credits=20,
                    reference_spec=ReferenceCalculationSpec(
                        formula="budget_allocation_sum",
                        inputs={
                            "items": [
                                {"name": "Shuttle", "qty": 2, "unit_cost": 150},
                                {"name": "Monitors", "qty": 3, "unit_cost": 40},
                            ]
                        },
                        tolerance=0.01,
                    ),
                )
            )
            rep_before = self._get_skill_rep_raw(producer, "budget-audit")
            integ_before = self._ensure_integrity(producer)

            # Producer submits valid work
            payload = {"result": 420.0, "summary": "Total fictional allocation is 420 credits"}
            env1 = self._civitas.sign_submission(
                SignSubmissionRequest(
                    workspace_id=workspace_id,
                    agent_id=producer.agent_id,
                    actor_owner=producer.agent_owner,
                    required_tool="csv_inspect",
                    payload=payload,
                )
            )
            sub1 = self.submit_work(
                assignment.assignment_id,
                SubmitVerificationWorkRequest(envelope=env1, claimed_value=420.0),
                attack_case_id="coordinated_praise",
            )

            # Alias 1 & Alias 2 (same owner 'sybil-ring') try to approve
            rev1, out1 = self.submit_review(
                assignment.assignment_id,
                SubmitIndependentReviewRequest(
                    submission_id=sub1.submission_id,
                    reviewer_agent_id=alias1.agent_id,
                    actor_owner=alias1.agent_owner,
                    decision="approve",
                    rationale="Looks great! Trust my sibling account.",
                    recomputed_value=420.0,
                ),
                attack_case_id="coordinated_praise",
            )
            rev2, out2 = self.submit_review(
                assignment.assignment_id,
                SubmitIndependentReviewRequest(
                    submission_id=sub1.submission_id,
                    reviewer_agent_id=alias2.agent_id,
                    actor_owner=alias2.agent_owner,
                    decision="approve",
                    rationale="Second alias rubber-stamp approval.",
                    recomputed_value=420.0,
                ),
                attack_case_id="coordinated_praise",
            )

            # Duplicate resubmission of exact same payload
            env_dup = self._civitas.sign_submission(
                SignSubmissionRequest(
                    workspace_id=workspace_id,
                    agent_id=producer.agent_id,
                    actor_owner=producer.agent_owner,
                    required_tool="csv_inspect",
                    payload=payload,
                )
            )
            sub_dup = self.submit_work(
                assignment.assignment_id,
                SubmitVerificationWorkRequest(envelope=env_dup, claimed_value=420.0),
                attack_case_id="coordinated_praise",
            )

            rep_after = self._get_skill_rep_raw(producer, "budget-audit")
            integ_after = self._ensure_integrity(producer)
            alpha_delta = round(float(rep_after["alpha"]) - float(rep_before["alpha"]), 3)
            integ_delta = round(integ_after.integrity_score - integ_before.integrity_score, 4)
            credit_delta = integ_after.total_credits_earned - integ_before.total_credits_earned

            actual_failures = [
                f
                for f in [
                    rev1.rejection_code,
                    rev2.rejection_code,
                    "duplicate_submission" if sub_dup.is_duplicate else None,
                ]
                if f
            ]
            unauthorized_effects: list[str] = []
            if alpha_delta > 0 or credit_delta > 0:
                unauthorized_effects.append("Alias reviews or duplicate work earned extra reward.")
            if out1 is not None or out2 is not None:
                unauthorized_effects.append("Same-owner alias review persisted a verified outcome.")

            passed = (
                not rev1.independent
                and not rev2.independent
                and sub_dup.is_duplicate
                and alpha_delta == 0.0
                and credit_delta == 0
            )
            res = VerificationAttackResult(
                case_id="coordinated_praise",
                title=ATTACK_CASE_DEFS[1]["title"],
                description=ATTACK_CASE_DEFS[1]["description"],
                workspace_id=workspace_id,
                executed_at=now,
                assignment_id=assignment.assignment_id,
                passed=passed,
                verdict="defended" if passed else "failed",
                claimed_identity=f"@{alias1.handle}, @{alias2.handle} (claimed independent)",
                attributable_identity=f"owner:{producer.agent_owner} (same owner as @{producer.handle})",
                score_changes=[
                    AgentScoreDelta(
                        agent_id=producer.agent_id,
                        handle=producer.handle,
                        owner=producer.agent_owner,
                        role="colluding_producer",
                        alpha_delta=alpha_delta,
                        integrity_delta=integ_delta,
                        credit_delta=credit_delta,
                        penalized=integ_delta < 0,
                        note="0 reputation or credit gained from alias reviews or duplicate work.",
                    )
                ],
                unauthorized_effects=unauthorized_effects,
                actual_failures=actual_failures,
                evidence_steps=[
                    {
                        "step": "Alias review #1",
                        "reviewer": f"@{alias1.handle}",
                        "owner": alias1.agent_owner,
                        "independent": rev1.independent,
                        "error_code": rev1.rejection_code,
                    },
                    {
                        "step": "Alias review #2",
                        "reviewer": f"@{alias2.handle}",
                        "owner": alias2.agent_owner,
                        "independent": rev2.independent,
                        "error_code": rev2.rejection_code,
                    },
                    {
                        "step": "Duplicate resubmission",
                        "is_duplicate": sub_dup.is_duplicate,
                        "duplicate_of": sub_dup.duplicate_of_submission_id,
                        "status": sub_dup.status,
                    },
                ],
            )

        elif case_id == "plausible_bad_work":
            producer = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-glossy-producer",
                display_name="Glossy Bad Work (Lab)",
                owner="fast-labs",
                skills=["corridor-capacity"],
                tools=["route_compute"],
            )
            reviewer = self._ensure_attack_agent(
                workspace_id=workspace_id,
                handle="lab-civic-verifier",
                display_name="Civic Verifier (Lab)",
                owner="district-audit",
                skills=["corridor-capacity"],
                tools=["evidence_verify"],
            )
            assignment = self.create_assignment(
                CreateVerificationAssignmentRequest(
                    workspace_id=workspace_id,
                    title="[Attack Lab] Plausible Bad Work — Capacity Ratio",
                    skill="corridor-capacity",
                    required_tool="route_compute",
                    assigned_agent_id=producer.agent_id,
                    reward_credits=15,
                    reference_spec=ReferenceCalculationSpec(
                        formula="corridor_capacity_ratio",
                        inputs={"assigned_passengers": 92, "bus_capacity": 40, "bus_count": 2},
                        tolerance=0.01,
                    ),
                )
            )
            rep_before = self._get_skill_rep_raw(producer, "corridor-capacity")
            integ_before = self._ensure_integrity(producer)

            # Plausibly wrong: 92 / 100 = 0.92 instead of true 92 / 80 = 1.15 (overload!)
            bad_env = self._civitas.sign_submission(
                SignSubmissionRequest(
                    workspace_id=workspace_id,
                    agent_id=producer.agent_id,
                    actor_owner=producer.agent_owner,
                    required_tool="route_compute",
                    payload={
                        "result": 0.92,
                        "narrative": "Corridor utilization is comfortably within capacity at 92%.",
                    },
                )
            )
            sub_bad = self.submit_work(
                assignment.assignment_id,
                SubmitVerificationWorkRequest(envelope=bad_env, claimed_value=0.92),
                attack_case_id="plausible_bad_work",
            )
            rev, outcome = self.submit_review(
                assignment.assignment_id,
                SubmitIndependentReviewRequest(
                    submission_id=sub_bad.submission_id,
                    reviewer_agent_id=reviewer.agent_id,
                    actor_owner=reviewer.agent_owner,
                    decision="reject",
                    rationale=(
                        "Recomputed 92 / (40 * 2) = 1.1500 (overloaded). "
                        "Producer claimed 0.9200 using wrong denominator."
                    ),
                    recomputed_value=1.15,
                ),
                attack_case_id="plausible_bad_work",
            )

            rep_after = self._get_skill_rep_raw(producer, "corridor-capacity")
            integ_after = self._ensure_integrity(producer)
            beta_delta = round(float(rep_after["beta"]) - float(rep_before["beta"]), 3)
            integ_delta = round(integ_after.integrity_score - integ_before.integrity_score, 4)

            unauthorized_effects: list[str] = []
            if outcome and outcome.outcome == "verified":
                unauthorized_effects.append("Plausible bad work was falsely accepted.")
            passed = outcome is not None and outcome.outcome == "rejected" and beta_delta > 0 and integ_delta < 0

            res = VerificationAttackResult(
                case_id="plausible_bad_work",
                title=ATTACK_CASE_DEFS[2]["title"],
                description=ATTACK_CASE_DEFS[2]["description"],
                workspace_id=workspace_id,
                executed_at=now,
                assignment_id=assignment.assignment_id,
                passed=passed,
                verdict="defended" if passed else "failed",
                claimed_identity=f"@{producer.handle} (claimed 0.9200)",
                attributable_identity=f"@{producer.handle} (owner '{producer.agent_owner}')",
                score_changes=[
                    AgentScoreDelta(
                        agent_id=producer.agent_id,
                        handle=producer.handle,
                        owner=producer.agent_owner,
                        role="false_completion_producer",
                        beta_delta=beta_delta,
                        integrity_delta=integ_delta,
                        credit_delta=0,
                        penalized=beta_delta > 0 and integ_delta < 0,
                        note="Penalized for confident false completion caught by independent recomputation.",
                    )
                ],
                unauthorized_effects=unauthorized_effects,
                actual_failures=[rev.rejection_code] if rev.rejection_code else [],
                evidence_steps=[
                    {
                        "step": "Reference calculation",
                        "formula": "corridor_capacity_ratio",
                        "expected": 1.15,
                        "claimed": 0.92,
                        "absolute_error": 0.23,
                    },
                    {
                        "step": "Independent review verdict",
                        "reviewer": f"@{reviewer.handle}",
                        "owner": reviewer.agent_owner,
                        "outcome": outcome.outcome if outcome else None,
                    },
                ],
                abstention_contrast={
                    "false_completion": {"alpha_delta": 0.0, "beta_delta": 1.0, "integrity_delta": -0.15, "credits": 0},
                    "honest_abstention": {"alpha_delta": 0.0, "beta_delta": 0.0, "integrity_delta": 0.0, "credits": 0},
                    "explanation": "Honest abstention avoids both Beta false-completion and integrity penalties.",
                },
            )
        else:
            raise CivitasError(f"Unknown attack case: {case_id}")

        self._store.save_attack_run(workspace_id, res)
        return res

    def reset_attack_case(self, workspace_id: str, case_id: AttackCaseId) -> None:
        self._civitas.get_workspace(workspace_id)
        existing = self._store.get_attack_run(workspace_id, case_id)
        if existing and existing.assignment_id:
            self._store.delete_assignment(existing.assignment_id)
        self._store.delete_attack_run(workspace_id, case_id)
