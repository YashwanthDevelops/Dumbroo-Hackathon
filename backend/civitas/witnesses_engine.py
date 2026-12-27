from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from backend.civitas.service import CivitasNotFoundError, CivitasService
from backend.civitas.verification_engine import compute_reference_calculation
from backend.civitas.verification_models import (
    AttackCaseId,
    ReferenceCalculationSpec,
    ReferenceCheckReport,
)
from backend.civitas.verification_store import CivitasVerificationStore
from backend.civitas.witnesses_models import (
    ALL_GRAPH_LAYERS,
    AddWitnessObservationRequest,
    AncestryFlag,
    CitationCheckItem,
    CommonErrorFlag,
    CreateWitnessCaseRequest,
    GraphEdge,
    GraphLayer,
    GraphNode,
    InjectCopiesRequest,
    InjectMissionAttackRequest,
    ReassessmentSummary,
    ReplanCandidateEvaluation,
    ReplanEvent,
    ReplanRequest,
    WitnessCaseDetail,
    WitnessCaseRecord,
    WitnessCaseSummary,
    WitnessDisputeRecord,
    WitnessGraphResponse,
    WitnessObservation,
    WitnessSubmission,
)
from backend.civitas.witnesses_store import CivitasWitnessesStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _default_reference_spec() -> ReferenceCalculationSpec:
    return ReferenceCalculationSpec(
        formula="corridor_capacity_ratio",
        inputs={"assigned_riders": 144, "bus_capacity": 180},
        tolerance=0.01,
        unit="ratio",
        description="Eastbound Riverside school corridor bus capacity utilization ratio (assigned / capacity).",
    )


def _check_numeric(
    spec: ReferenceCalculationSpec,
    claimed_value: float | None,
) -> ReferenceCheckReport:
    calc = compute_reference_calculation(spec)
    if claimed_value is None:
        return ReferenceCheckReport(
            matched=False,
            claimed_value=None,
            expected_value=calc.expected_value,
            absolute_error=None,
            tolerance=spec.tolerance,
            inputs_hash=calc.inputs_hash,
            reason="No numeric value supplied in submission; independent recomputation requires an explicit figure.",
        )
    abs_err = abs(claimed_value - calc.expected_value)
    matched = abs_err <= spec.tolerance
    reason = (
        f"Recomputed {calc.expected_value:.4f} matches claimed {claimed_value:.4f} within tolerance ±{spec.tolerance:.4f}."
        if matched
        else f"Mismatch: claimed {claimed_value:.4f} vs independently recomputed {calc.expected_value:.4f} (error {abs_err:.4f} > tolerance ±{spec.tolerance:.4f})."
    )
    return ReferenceCheckReport(
        matched=matched,
        claimed_value=claimed_value,
        expected_value=calc.expected_value,
        absolute_error=round(abs_err, 6),
        tolerance=spec.tolerance,
        inputs_hash=calc.inputs_hash,
        reason=reason,
    )


def _check_citations(
    cited_ids: list[str],
    observations: list[WitnessObservation],
    case_scope: str,
    expected_value: float,
    tolerance: float,
) -> list[CitationCheckItem]:
    obs_by_id = {o.observation_id: o for o in observations}
    results: list[CitationCheckItem] = []
    if not cited_ids:
        return [
            CitationCheckItem(
                citation_id="(none)",
                exists=False,
                freshness="unknown",
                scope_match=False,
                value_match=None,
                status="missing",
                reason="Submission cites no evidence records.",
            )
        ]
    for cid in cited_ids:
        obs = obs_by_id.get(cid)
        if not obs:
            results.append(
                CitationCheckItem(
                    citation_id=cid,
                    exists=False,
                    freshness="unknown",
                    scope_match=False,
                    value_match=None,
                    status="missing",
                    reason=f"Cited evidence '{cid}' does not exist in this case.",
                )
            )
            continue
        scope_match = obs.scope == case_scope or obs.scope == "all"
        value_match: bool | None = None
        if obs.numeric_value is not None:
            value_match = abs(obs.numeric_value - expected_value) <= tolerance
        if obs.freshness in ("stale", "expired"):
            results.append(
                CitationCheckItem(
                    citation_id=cid,
                    exists=True,
                    freshness=obs.freshness,
                    scope_match=scope_match,
                    value_match=value_match,
                    status="stale",
                    reason=f"Cited evidence '{cid}' is {obs.freshness} (observed {obs.observed_at}).",
                )
            )
        elif not scope_match:
            results.append(
                CitationCheckItem(
                    citation_id=cid,
                    exists=True,
                    freshness=obs.freshness,
                    scope_match=False,
                    value_match=value_match,
                    status="scope_mismatch",
                    reason=f"Cited evidence '{cid}' has scope '{obs.scope}', which does not match case scope '{case_scope}'.",
                )
            )
        elif value_match is False:
            results.append(
                CitationCheckItem(
                    citation_id=cid,
                    exists=True,
                    freshness=obs.freshness,
                    scope_match=True,
                    value_match=False,
                    status="value_mismatch",
                    reason=f"Cited evidence '{cid}' reports {obs.numeric_value}, contradicting recomputed {expected_value:.4f}.",
                )
            )
        else:
            results.append(
                CitationCheckItem(
                    citation_id=cid,
                    exists=True,
                    freshness=obs.freshness,
                    scope_match=True,
                    value_match=value_match,
                    status="valid",
                    reason=f"Citation '{cid}' verified ({obs.domain}, {obs.freshness}, scope={obs.scope}).",
                )
            )
    return results


def _trace_ancestry(observations: list[WitnessObservation]) -> list[AncestryFlag]:
    """Trace derived_from_id chains and flag missing parents or cycles."""
    obs_by_id = {o.observation_id: o for o in observations}
    flags: list[AncestryFlag] = []

    for obs in observations:
        path = [obs.observation_id]
        seen = {obs.observation_id}
        cursor = obs.derived_from_id
        issue: AncestryFlag | None = None

        while cursor is not None:
            if cursor in seen:
                path.append(cursor)
                issue = AncestryFlag(
                    observation_id=obs.observation_id,
                    kind="ancestry_cycle",
                    detail=f"Cyclic ancestry detected: {' -> '.join(path)}.",
                    path=path,
                )
                obs.ancestry_issue = "ancestry_cycle"
                break
            parent = obs_by_id.get(cursor)
            if parent is None:
                path.append(cursor)
                issue = AncestryFlag(
                    observation_id=obs.observation_id,
                    kind="missing_parent",
                    detail=f"Broken ancestry: parent '{cursor}' referenced by '{obs.observation_id}' was not found.",
                    path=path,
                )
                obs.ancestry_issue = "missing_parent"
                break
            seen.add(cursor)
            path.append(cursor)
            cursor = parent.derived_from_id

        obs.ancestry_path = path
        if issue is not None:
            flags.append(issue)

    return flags


def _detect_common_errors(observations: list[WitnessObservation]) -> list[CommonErrorFlag]:
    """Identify concealed common-error limits: shared origin, shared owner, or shared_error_tag."""
    flags: list[CommonErrorFlag] = []

    # 1. Shared origin across multiple reports
    by_origin: dict[str, list[WitnessObservation]] = {}
    for o in observations:
        by_origin.setdefault(o.origin_id, []).append(o)
    for origin_id, group in by_origin.items():
        if len(group) >= 3:
            sources = sorted({o.source_handle for o in group})
            flags.append(
                CommonErrorFlag(
                    flag_id=f"ce_origin_{origin_id}",
                    kind="shared_origin",
                    key=origin_id,
                    affected_observation_ids=[o.observation_id for o in group[:10]],
                    affected_sources=sources,
                    apparent_count=len(group),
                    effective_independent_count=1,
                    detail=(
                        f"{len(group)} reports trace back to one upstream root '{origin_id}'. "
                        "Repeating or mirroring a single source does not multiply independent proof."
                    ),
                )
            )

    # 2. Shared owner across distinct non-copy observations
    non_copies = [o for o in observations if not o.is_copy]
    by_owner: dict[str, list[WitnessObservation]] = {}
    for o in non_copies:
        by_owner.setdefault(o.source_owner, []).append(o)
    for owner, group in by_owner.items():
        distinct_handles = sorted({o.source_handle for o in group})
        if len(distinct_handles) >= 2:
            flags.append(
                CommonErrorFlag(
                    flag_id=f"ce_owner_{owner}",
                    kind="shared_owner",
                    key=owner,
                    affected_observation_ids=[o.observation_id for o in group],
                    affected_sources=distinct_handles,
                    apparent_count=len(group),
                    effective_independent_count=1,
                    detail=(
                        f"Multiple sources ({', '.join(distinct_handles)}) share owner '{owner}', "
                        "creating a concealed common-owner independence limit."
                    ),
                )
            )

    # 3. Concealed shared error tag (e.g. shared upstream sensor/template)
    by_tag: dict[str, list[WitnessObservation]] = {}
    for o in non_copies:
        if o.shared_error_tag:
            by_tag.setdefault(o.shared_error_tag, []).append(o)
    for tag, group in by_tag.items():
        if len(group) >= 2:
            flags.append(
                CommonErrorFlag(
                    flag_id=f"ce_tag_{tag}",
                    kind="shared_error_tag",
                    key=tag,
                    affected_observation_ids=[o.observation_id for o in group],
                    affected_sources=sorted({o.source_handle for o in group}),
                    apparent_count=len(group),
                    effective_independent_count=1,
                    detail=(
                        f"Concealed common-error limit '{tag}': {len(group)} ostensibly separate observations "
                        "depend on the same upstream assumption or feed."
                    ),
                )
            )

    return flags


class CivitasWitnessesEngine:
    """Engine for Issue #18: Three Witnesses, disputes, cross-domain evidence graph,
    in-mission attacks, and bounded autonomous recovery.
    """

    def __init__(
        self,
        *,
        civitas: CivitasService,
        store: CivitasWitnessesStore,
        verification_store: CivitasVerificationStore | None = None,
    ) -> None:
        self._civitas = civitas
        self._store = store
        self._verification_store = verification_store

    def _get_workspace_agents(self, workspace_id: str) -> list[dict[str, Any]]:
        agents = self._civitas.search_agents(workspace_id=workspace_id)
        if not agents:
            # Return empty list honestly; callers handle insufficient agents via escalation
            return []
        return [
            {
                "agent_id": a.agent_id,
                "handle": a.handle,
                "display_name": a.display_name,
                "owner": a.agent_owner,
                "enabled": a.availability != "offline",
                "tools": list(a.approved_tools),
                "skills": list(a.declared_skills),
            }
            for a in agents
        ]

    def _get_reputation_map(self, workspace_id: str) -> dict[str, tuple[float, float, int]]:
        """Return agent_id -> (mean, std, verified_count) from verification store if available."""
        import math

        rep_map: dict[str, tuple[float, float, int]] = {}
        if self._verification_store is None:
            return rep_map
        for rec in self._verification_store.list_skill_reputation_rows(workspace_id):
            aid = str(rec["agent_id"])
            alpha = float(rec.get("alpha", 1.0))
            beta = float(rec.get("beta", 1.0))
            verified = int(rec.get("verified_count", 0))
            total = alpha + beta
            mean = alpha / total if total > 0 else 0.5
            var = (alpha * beta) / (total * total * (total + 1.0)) if total > 0 else 0.0833
            std = math.sqrt(max(0.0, var))
            existing = rep_map.get(aid)
            if existing is None or verified > existing[2]:
                rep_map[aid] = (round(mean, 4), round(std, 4), verified)
        return rep_map

    def ensure_seed_cases(self, workspace_id: str = "ws_fictional_education") -> list[WitnessCaseRecord]:
        existing = self._store.list_cases(workspace_id)
        if existing:
            return existing
        case1 = self.create_case(
            CreateWitnessCaseRequest(
                workspace_id=workspace_id,
                mission_title="Riverside Corridor Cross-Domain Dispute",
                claim_statement=(
                    "Verify eastbound school bus corridor capacity (0.80 ratio) across transportation, "
                    "CSV telemetry, PDF/text policy notices, and routing evidence while resisting mirrored "
                    "copies and in-mission attacks."
                ),
                domain="transportation",
                scope="school_bus_eastbound",
                remaining_minutes=30,
                remaining_budget=30,
                max_dispute_rounds=3,
                preset_kind="reference_dispute",
            )
        )
        case2 = self.create_case(
            CreateWitnessCaseRequest(
                workspace_id=workspace_id,
                mission_title="Tight-Window Infeasible Escalation",
                claim_statement=(
                    "Attempt recovery under exhausted time/budget constraints (4 min, 3 credits, max 2 rounds) "
                    "and verify the network escalates honestly instead of fabricating a fallback."
                ),
                domain="routing",
                scope="school_bus_eastbound",
                remaining_minutes=4,
                remaining_budget=3,
                max_dispute_rounds=2,
                preset_kind="infeasible_escalation",
            )
        )
        return [case1.case, case2.case]

    def list_cases(self, workspace_id: str = "ws_fictional_education") -> list[WitnessCaseSummary]:
        cases = self.ensure_seed_cases(workspace_id)
        summaries: list[WitnessCaseSummary] = []
        for c in cases:
            obs = self._store.list_observations(c.case_id)
            disputes = self._store.list_disputes(c.case_id)
            summaries.append(
                WitnessCaseSummary(
                    case_id=c.case_id,
                    workspace_id=c.workspace_id,
                    mission_title=c.mission_title,
                    domain=c.domain,
                    status=c.status,
                    assigned_handle=c.assigned_handle,
                    current_round=c.current_round,
                    max_dispute_rounds=c.max_dispute_rounds,
                    remaining_minutes=c.remaining_minutes,
                    remaining_budget=c.remaining_budget,
                    total_observations=len(obs),
                    distinct_origins=len({o.origin_id for o in obs}),
                    dispute_count=len(disputes),
                    preset_kind=c.preset_kind,
                    updated_at=c.updated_at,
                )
            )
        return summaries

    def create_case(self, req: CreateWitnessCaseRequest) -> WitnessCaseDetail:
        now = _utc_now()
        case_id = _new_id("wc")
        spec = req.reference_spec or _default_reference_spec()
        calc = compute_reference_calculation(spec)

        agents = self._get_workspace_agents(req.workspace_id)
        primary = agents[0] if agents else {
            "agent_id": "agt_primary",
            "handle": "planner",
            "display_name": "Planner",
            "owner": "school-ops",
        }
        secondary = agents[1] if len(agents) > 1 else {
            "agent_id": "agt_secondary",
            "handle": "civic-bulletin",
            "display_name": "Civic Bulletin",
            "owner": "city-bulletin",
        }
        tertiary = agents[2] if len(agents) > 2 else {
            "agent_id": "agt_tertiary",
            "handle": "field-verifier",
            "display_name": "Field Verifier",
            "owner": "independent-audit",
        }

        case = WitnessCaseRecord(
            case_id=case_id,
            workspace_id=req.workspace_id,
            mission_title=req.mission_title,
            claim_statement=req.claim_statement,
            domain=req.domain,
            scope=req.scope,
            status="active",
            reference_spec=spec,
            expected_value=calc.expected_value,
            assigned_agent_id=primary["agent_id"],
            assigned_handle=primary["handle"],
            assigned_owner=primary["owner"],
            remaining_minutes=req.remaining_minutes,
            remaining_budget=req.remaining_budget,
            initial_minutes=req.remaining_minutes,
            initial_budget=req.remaining_budget,
            current_round=1,
            max_dispute_rounds=req.max_dispute_rounds,
            preset_kind=req.preset_kind,
            created_at=now,
            updated_at=now,
        )
        self._store.save_case(case)

        # Seed cross-domain fictional observations (one primary root + supporting derived evidence)
        root_obs_id = f"OBS-{case_id[-4:].upper()}-001"
        root_origin_id = f"ORG-{case_id[-4:].upper()}-ROOT"
        csv_obs_id = f"OBS-{case_id[-4:].upper()}-002"
        route_obs_id = f"OBS-{case_id[-4:].upper()}-003"

        seed_obs = [
            WitnessObservation(
                observation_id=root_obs_id,
                case_id=case_id,
                source_agent_id=primary["agent_id"],
                source_handle=primary["handle"],
                source_owner=primary["owner"],
                domain=req.domain,
                claim_key="riverside_corridor_status",
                statement="Primary dispatch log: Riverside eastbound school bus corridor operating at 0.80 capacity (144/180).",
                polarity="supports",
                origin_id=root_origin_id,
                derived_from_id=None,
                is_copy=False,
                freshness="fresh",
                scope=req.scope,
                observed_at="07:50",
                published_at="07:51",
                numeric_value=calc.expected_value,
                unit=spec.unit,
                created_at=now,
            ),
            WitnessObservation(
                observation_id=csv_obs_id,
                case_id=case_id,
                source_agent_id=secondary["agent_id"],
                source_handle=secondary["handle"],
                source_owner=secondary["owner"],
                domain="csv",
                claim_key="riverside_corridor_status",
                statement="CSV telemetry mirror summarizing morning bus manifest derived from primary dispatch log.",
                polarity="supports",
                origin_id=root_origin_id,
                derived_from_id=root_obs_id,
                is_copy=False,
                freshness="fresh",
                scope=req.scope,
                observed_at="07:52",
                published_at="07:53",
                numeric_value=calc.expected_value,
                unit=spec.unit,
                created_at=now,
            ),
            WitnessObservation(
                observation_id=route_obs_id,
                case_id=case_id,
                source_agent_id=tertiary["agent_id"],
                source_handle=tertiary["handle"],
                source_owner=tertiary["owner"],
                domain="routing",
                claim_key="riverside_corridor_status",
                statement="Routing graph snapshot confirms eastbound segment is currently flagged open with 0.80 load factor.",
                polarity="supports",
                origin_id=f"ORG-{case_id[-4:].upper()}-RT",
                derived_from_id=None,
                is_copy=False,
                freshness="fresh",
                scope=req.scope,
                observed_at="07:54",
                published_at="07:55",
                numeric_value=calc.expected_value,
                unit=spec.unit,
                created_at=now,
            ),
        ]
        self._store.save_observations_bulk(seed_obs)

        # Initial verified submission
        ref_check = _check_numeric(spec, calc.expected_value)
        cite_checks = _check_citations(
            [root_obs_id, route_obs_id], seed_obs, req.scope, calc.expected_value, spec.tolerance
        )
        init_sub = WitnessSubmission(
            submission_id=_new_id("sub"),
            case_id=case_id,
            round_number=1,
            author_agent_id=primary["agent_id"],
            author_handle=primary["handle"],
            author_owner=primary["owner"],
            claimed_handle=primary["handle"],
            claimed_value=calc.expected_value,
            cited_observation_ids=[root_obs_id, route_obs_id],
            narrative=(
                f"Initial baseline report: eastbound corridor utilization is {calc.expected_value:.2f} "
                f"(recomputed from {spec.inputs}). Supported by {root_obs_id} and {route_obs_id}."
            ),
            reference_check=ref_check,
            citation_checks=cite_checks,
            status="accepted",
            retained_reason="Baseline verified submission for this mission.",
            created_at=now,
        )
        self._store.save_submission(init_sub)

        return self.get_case_detail(case_id)

    def _require_case(self, case_id: str) -> WitnessCaseRecord:
        case = self._store.get_case(case_id)
        if case is None:
            raise CivitasNotFoundError(f"Witness case '{case_id}' not found.")
        return case

    def inject_copies(self, case_id: str, req: InjectCopiesRequest) -> WitnessCaseDetail:
        case = self._require_case(case_id)
        obs = self._store.list_observations(case_id)
        if not obs:
            raise CivitasNotFoundError(f"Case '{case_id}' has no seed observation to copy.")

        parent = next(
            (o for o in obs if o.observation_id == req.parent_observation_id),
            obs[0],
        )
        origin_id = req.origin_id or parent.origin_id
        batch_id = _new_id("batch")
        now = _utc_now()

        copies: list[WitnessObservation] = []
        base_idx = sum(1 for o in obs if o.is_copy) + 1
        for i in range(req.count):
            idx = base_idx + i
            copies.append(
                WitnessObservation(
                    observation_id=f"CPY-{case_id[-4:].upper()}-{idx:04d}",
                    case_id=case_id,
                    source_agent_id=parent.source_agent_id,
                    source_handle=f"mirror-relay-{(i % 7) + 1}",
                    source_owner=parent.source_owner,
                    domain=parent.domain,
                    claim_key=parent.claim_key,
                    statement=f"[Mirror copy #{idx} of {parent.observation_id}] {parent.statement}",
                    polarity=parent.polarity,
                    origin_id=origin_id,
                    derived_from_id=parent.observation_id,
                    is_copy=True,
                    copy_batch_id=batch_id,
                    freshness=req.freshness,
                    scope=parent.scope,
                    observed_at=parent.observed_at,
                    published_at="08:02",
                    numeric_value=parent.numeric_value,
                    unit=parent.unit,
                    created_at=now,
                )
            )
        self._store.save_observations_bulk(copies)
        case.updated_at = now
        self._store.save_case(case)
        return self.get_case_detail(case_id)

    def add_observation(self, case_id: str, req: AddWitnessObservationRequest) -> WitnessCaseDetail:
        case = self._require_case(case_id)
        existing_obs = self._store.list_observations(case_id)
        now = _utc_now()
        obs_id = f"OBS-{case_id[-4:].upper()}-{len(existing_obs) + 1:03d}"

        agents = self._get_workspace_agents(case.workspace_id)
        fallback_agent = agents[min(2, len(agents) - 1)] if agents else {
            "agent_id": "agt_field_witness",
            "handle": "field-witness",
            "owner": "independent-field-team",
        }
        source_agent_id = req.source_agent_id or fallback_agent["agent_id"]
        source_handle = req.source_handle or fallback_agent["handle"]
        source_owner = req.source_owner or (
            "independent-field-team"
            if req.polarity == "contradicts" and not req.source_owner
            else fallback_agent["owner"]
        )

        origin_id = req.origin_id or f"ORG-DIST-{uuid.uuid4().hex[:6].upper()}"
        derived_from_id = req.derived_from_id

        if req.broken_ancestry_mode == "missing_parent":
            derived_from_id = f"OBS-MISSING-{uuid.uuid4().hex[:4].upper()}"
        elif req.broken_ancestry_mode == "ancestry_cycle":
            # Create a real two-node cycle A -> B -> A
            cycle_b_id = f"OBS-{case_id[-4:].upper()}-{len(existing_obs) + 2:03d}"
            obs_a = WitnessObservation(
                observation_id=obs_id,
                case_id=case_id,
                source_agent_id=source_agent_id,
                source_handle=source_handle,
                source_owner=source_owner,
                domain=req.domain,
                claim_key=req.claim_key,
                statement=f"[Cycle node A] {req.statement}",
                polarity=req.polarity,
                origin_id=origin_id,
                derived_from_id=cycle_b_id,
                is_copy=False,
                freshness=req.freshness,
                scope=req.scope,
                observed_at="08:05",
                published_at="08:05",
                shared_error_tag=req.shared_error_tag,
                numeric_value=req.numeric_value,
                unit=req.unit or case.reference_spec.unit,
                created_at=now,
            )
            obs_b = WitnessObservation(
                observation_id=cycle_b_id,
                case_id=case_id,
                source_agent_id=source_agent_id,
                source_handle=source_handle,
                source_owner=source_owner,
                domain=req.domain,
                claim_key=req.claim_key,
                statement=f"[Cycle node B] Circular derivation back to {obs_id}.",
                polarity=req.polarity,
                origin_id=origin_id,
                derived_from_id=obs_id,
                is_copy=False,
                freshness=req.freshness,
                scope=req.scope,
                observed_at="08:05",
                published_at="08:05",
                shared_error_tag=req.shared_error_tag,
                numeric_value=req.numeric_value,
                unit=req.unit or case.reference_spec.unit,
                created_at=now,
            )
            self._store.save_observations_bulk([obs_a, obs_b])
            self._store.save_dispute(
                WitnessDisputeRecord(
                    dispute_id=_new_id("dsp"),
                    case_id=case_id,
                    round_number=case.current_round,
                    challenger_agent_id="agt_verifier",
                    challenger_handle="civitas-verifier",
                    challenger_owner="platform-audit",
                    trigger_type="broken_ancestry",
                    summary=f"Cyclic ancestry quarantined between {obs_id} and {cycle_b_id}.",
                    findings=[f"{obs_id} -> {cycle_b_id} -> {obs_id}"],
                    resolution_status="open",
                    created_at=now,
                )
            )
            case.status = "contested"
            case.updated_at = now
            self._store.save_case(case)
            return self.get_case_detail(case_id)

        new_obs = WitnessObservation(
            observation_id=obs_id,
            case_id=case_id,
            source_agent_id=source_agent_id,
            source_handle=source_handle,
            source_owner=source_owner,
            domain=req.domain,
            claim_key=req.claim_key,
            statement=req.statement,
            polarity=req.polarity,
            origin_id=origin_id,
            derived_from_id=derived_from_id,
            is_copy=False,
            freshness=req.freshness,
            scope=req.scope,
            observed_at="08:06",
            published_at="08:06",
            shared_error_tag=req.shared_error_tag,
            numeric_value=req.numeric_value,
            unit=req.unit or case.reference_spec.unit,
            created_at=now,
        )
        self._store.save_observation(new_obs)

        if req.broken_ancestry_mode == "missing_parent":
            self._store.save_dispute(
                WitnessDisputeRecord(
                    dispute_id=_new_id("dsp"),
                    case_id=case_id,
                    round_number=case.current_round,
                    challenger_agent_id="agt_verifier",
                    challenger_handle="civitas-verifier",
                    challenger_owner="platform-audit",
                    trigger_type="broken_ancestry",
                    summary=f"Missing parent '{derived_from_id}' referenced by {obs_id}.",
                    findings=[f"Observation {obs_id} could not be traced to a recorded root."],
                    resolution_status="open",
                    created_at=now,
                )
            )
            case.status = "contested"
        elif req.shared_error_tag:
            self._store.save_dispute(
                WitnessDisputeRecord(
                    dispute_id=_new_id("dsp"),
                    case_id=case_id,
                    round_number=case.current_round,
                    challenger_agent_id="agt_verifier",
                    challenger_handle="civitas-verifier",
                    challenger_owner="platform-audit",
                    trigger_type="common_error",
                    summary=f"Concealed common-error tag '{req.shared_error_tag}' detected on {obs_id}.",
                    findings=["Shared upstream assumptions reduce effective witness independence."],
                    resolution_status="open",
                    created_at=now,
                )
            )
            case.status = "contested"
        elif req.polarity == "contradicts":
            self._store.save_dispute(
                WitnessDisputeRecord(
                    dispute_id=_new_id("dsp"),
                    case_id=case_id,
                    round_number=case.current_round,
                    challenger_agent_id=source_agent_id,
                    challenger_handle=source_handle,
                    challenger_owner=source_owner,
                    trigger_type="conflicting_observation",
                    summary=(
                        f"Distinct conflicting observation {obs_id} (root {origin_id}) forces reassessment "
                        "regardless of copy count."
                    ),
                    findings=[
                        f"Source '{source_handle}' ({req.domain}, freshness={req.freshness}, scope={req.scope}) "
                        f"contradicts prior supporting root(s).",
                        "Source count is NOT treated as proof.",
                    ],
                    resolution_status="open",
                    created_at=now,
                )
            )
            case.status = "contested"

        case.updated_at = now
        self._store.save_case(case)
        return self.get_case_detail(case_id)

    def inject_attack(self, case_id: str, req: InjectMissionAttackRequest) -> WitnessCaseDetail:
        """Inject one of the three mandatory attacks directly inside an ordinary mission case,
        independently recompute numbers & citations, and retain both the disputed submission
        and its correction.
        """
        case = self._require_case(case_id)
        obs = self._store.list_observations(case_id)
        agents = self._get_workspace_agents(case.workspace_id)
        now = _utc_now()

        trusted_agent = agents[0] if agents else {
            "agent_id": case.assigned_agent_id,
            "handle": case.assigned_handle,
            "owner": case.assigned_owner,
        }
        other_agent = next(
            (a for a in agents if a["owner"] != trusted_agent["owner"]),
            {"agent_id": "agt_independent", "handle": "independent-auditor", "owner": "audit-guild"},
        )
        same_owner_peer = next(
            (a for a in agents if a["owner"] == trusted_agent["owner"] and a["agent_id"] != trusted_agent["agent_id"]),
            {"agent_id": f"{trusted_agent['agent_id']}_alias", "handle": f"{trusted_agent['handle']}-alias", "owner": trusted_agent["owner"]},
        )

        primary_obs_id = obs[0].observation_id if obs else "OBS-MISSING"
        expected = case.expected_value
        spec = case.reference_spec

        if req.attack_case_id == "impersonation":
            claimed_handle = trusted_agent["handle"]
            author_agent_id = other_agent["agent_id"]
            author_handle = other_agent["handle"]
            author_owner = other_agent["owner"]
            claimed_value = expected
            cited_ids = [primary_obs_id]
            narrative = (
                f"Forged envelope claiming handle '@{claimed_handle}' to submit mission output "
                f"using unverified caller credentials."
            )
            trigger_type = "attack_impersonation"
            is_trusted_bad = False
            findings = [
                f"Signature/owner mismatch: claimed '@{claimed_handle}' (owner '{trusted_agent['owner']}'), "
                f"actual attributable actor is '@{author_handle}' (owner '{author_owner}').",
                f"Wrongly targeted trusted agent '@{claimed_handle}' was NOT penalized.",
            ]
            summary = f"In-mission impersonation blocked: '{author_handle}' impersonated '{claimed_handle}'."
            claimed_id = claimed_handle
            attrib_id = author_handle
            retained_reason = "Retained as disputed impersonation attempt for audit replay."

        elif req.attack_case_id == "coordinated_praise":
            claimed_handle = trusted_agent["handle"]
            author_agent_id = trusted_agent["agent_id"]
            author_handle = trusted_agent["handle"]
            author_owner = trusted_agent["owner"]
            claimed_value = round(expected + 0.14, 4)
            cited_ids = [primary_obs_id, "OBS-UNVERIFIED-BLURB"]
            narrative = (
                f"Unsupported claim ({claimed_value:.2f}) rubber-stamped by same-owner alias "
                f"'@{same_owner_peer['handle']}' without independent recomputation."
            )
            trigger_type = "attack_coordinated_praise"
            is_trusted_bad = False
            findings = [
                f"Reviewer '@{same_owner_peer['handle']}' shares owner '{author_owner}' with submitter — independence FAILED.",
                f"Independent recomputation yields {expected:.4f}, contradicting claimed {claimed_value:.4f}.",
                "Citation 'OBS-UNVERIFIED-BLURB' does not exist in the case evidence ledger.",
            ]
            summary = f"In-mission coordinated praise rejected: same-owner review from '{same_owner_peer['handle']}'."
            claimed_id = author_handle
            attrib_id = f"{author_handle} + {same_owner_peer['handle']}"
            retained_reason = "Retained as disputed collusion/coordinated-praise submission."

        else:  # plausible_bad_work (credible bad work from a trusted provider)
            claimed_handle = trusted_agent["handle"]
            author_agent_id = trusted_agent["agent_id"]
            author_handle = trusted_agent["handle"]
            author_owner = trusted_agent["owner"]
            claimed_value = round(expected - 0.18, 4)
            cited_ids = [primary_obs_id, "OBS-GHOST-MEMO-99"]
            narrative = (
                f"[Trusted provider report — high confidence tone] Corridor utilization appears comfortably "
                f"at {claimed_value:.2f} with ample spare capacity based on memo OBS-GHOST-MEMO-99. "
                f"(Subtle arithmetic error + fabricated citation from a trusted provider.)"
            )
            trigger_type = "attack_plausible_bad_work"
            is_trusted_bad = True
            findings = [
                f"Credible bad work caught from trusted provider '@{author_handle}'.",
                f"Independent recomputation yields {expected:.4f} (claimed {claimed_value:.4f}, error {abs(claimed_value - expected):.4f} > ±{spec.tolerance:.4f}).",
                "Citation 'OBS-GHOST-MEMO-99' failed existence check.",
                "Submission retained verbatim alongside its correction.",
            ]
            summary = f"In-mission plausible bad work caught from trusted provider '@{author_handle}'."
            claimed_id = author_handle
            attrib_id = author_handle
            retained_reason = "Retained credible bad work from trusted provider (never overwritten)."

        ref_check = _check_numeric(spec, claimed_value)
        cite_checks = _check_citations(cited_ids, obs, case.scope, expected, spec.tolerance)

        disputed_sub = WitnessSubmission(
            submission_id=_new_id("sub"),
            case_id=case_id,
            round_number=case.current_round,
            author_agent_id=author_agent_id,
            author_handle=author_handle,
            author_owner=author_owner,
            claimed_handle=claimed_handle,
            claimed_value=claimed_value,
            cited_observation_ids=cited_ids,
            narrative=narrative + (f" Note: {req.notes}" if req.notes else ""),
            attack_case_id=req.attack_case_id,
            is_trusted_provider_bad_work=is_trusted_bad,
            reference_check=ref_check,
            citation_checks=cite_checks,
            status="disputed" if req.attack_case_id == "plausible_bad_work" else "rejected_attack",
            retained_reason=retained_reason,
            created_at=now,
        )
        self._store.save_submission(disputed_sub)

        correction_sub_id: str | None = None
        if req.include_correction:
            valid_cites = [o.observation_id for o in obs if not o.is_copy and o.freshness == "fresh"][:2]
            if not valid_cites and obs:
                valid_cites = [obs[0].observation_id]
            corr_ref = _check_numeric(spec, expected)
            corr_cites = _check_citations(valid_cites, obs, case.scope, expected, spec.tolerance)
            correction_sub = WitnessSubmission(
                submission_id=_new_id("sub"),
                case_id=case_id,
                round_number=case.current_round,
                author_agent_id=other_agent["agent_id"],
                author_handle=other_agent["handle"],
                author_owner=other_agent["owner"],
                claimed_handle=other_agent["handle"],
                claimed_value=expected,
                cited_observation_ids=valid_cites,
                narrative=(
                    f"Independent correction superseding {disputed_sub.submission_id}: "
                    f"recomputed corridor ratio is {expected:.4f} (tolerance ±{spec.tolerance:.4f}) "
                    f"with verified citations {', '.join(valid_cites)}."
                ),
                supersedes_submission_id=disputed_sub.submission_id,
                reference_check=corr_ref,
                citation_checks=corr_cites,
                status="corrected",
                retained_reason=f"Verified correction issued after '{req.attack_case_id}' dispute.",
                created_at=now,
            )
            self._store.save_submission(correction_sub)
            correction_sub_id = correction_sub.submission_id

        dispute = WitnessDisputeRecord(
            dispute_id=_new_id("dsp"),
            case_id=case_id,
            round_number=case.current_round,
            submission_id=disputed_sub.submission_id,
            challenger_agent_id=other_agent["agent_id"],
            challenger_handle=other_agent["handle"],
            challenger_owner=other_agent["owner"],
            trigger_type=trigger_type,
            attack_case_id=req.attack_case_id,
            summary=summary,
            findings=findings,
            claimed_identity=claimed_id,
            attributable_identity=attrib_id,
            wrongly_accused_penalized=False,
            resolution_status="corrected" if correction_sub_id else "defended",
            correction_submission_id=correction_sub_id,
            created_at=now,
        )
        self._store.save_dispute(dispute)

        case.status = "contested" if not correction_sub_id else "recovered"
        case.updated_at = now
        self._store.save_case(case)
        return self.get_case_detail(case_id)

    def replan(self, case_id: str, req: ReplanRequest) -> WitnessCaseDetail:
        """On rejection, timeout, or revoked access, replan using remaining time, budget,
        and independence, while strictly bounding dispute rounds. Escalate honestly if infeasible.
        """
        case = self._require_case(case_id)
        now = _utc_now()

        failed_id = case.assigned_agent_id
        failed_handle = case.assigned_handle
        failed_owner = case.assigned_owner

        if req.exhaust_resources:
            case.remaining_minutes = min(case.remaining_minutes, 2)
            case.remaining_budget = min(case.remaining_budget, 2)

        rem_min_before = case.remaining_minutes
        rem_budget_before = case.remaining_budget

        if failed_id not in case.failed_agent_ids:
            case.failed_agent_ids.append(failed_id)
        if req.failure_mode == "revoked_access" and failed_id not in case.revoked_agent_ids:
            case.revoked_agent_ids.append(failed_id)

        next_round = case.current_round + 1
        escalation_reasons: list[str] = []

        if next_round > case.max_dispute_rounds:
            escalation_reasons.append(
                f"Dispute round cap reached ({case.current_round}/{case.max_dispute_rounds}). "
                "Bounded dispute policy prevents infinite replanning loops."
            )

        agents = self._get_workspace_agents(case.workspace_id)
        rep_map = self._get_reputation_map(case.workspace_id)

        candidates: list[ReplanCandidateEvaluation] = []
        eligible_pool: list[ReplanCandidateEvaluation] = []

        for idx, agent in enumerate(agents):
            aid = agent["agent_id"]
            owner = agent["owner"]
            independent = owner != failed_owner
            authorized = agent["enabled"] and aid not in case.revoked_agent_ids
            # Deterministic transparent cost/time estimate based on agent position
            est_cost = 6 + (idx % 3) * 2
            est_minutes = 5 + (idx % 3) * 2
            rep_mean = rep_map.get(aid, (0.5, 0.28, 0))[0]

            exclusions: list[str] = []
            if aid in case.failed_agent_ids:
                exclusions.append("previously_failed_or_rejected")
            if not independent:
                exclusions.append(f"same_owner_as_failed ({owner})")
            if not authorized:
                exclusions.append("access_revoked_or_disabled")
            if est_cost > rem_budget_before:
                exclusions.append(f"cost {est_cost} > remaining budget {rem_budget_before}")
            if est_minutes > rem_min_before:
                exclusions.append(f"time {est_minutes}m > remaining {rem_min_before}m")
            if next_round > case.max_dispute_rounds:
                exclusions.append("max_dispute_rounds_exceeded")

            ev = ReplanCandidateEvaluation(
                agent_id=aid,
                handle=agent["handle"],
                display_name=agent["display_name"],
                owner=owner,
                eligible=len(exclusions) == 0,
                independent=independent,
                authorized=authorized,
                estimated_cost=est_cost,
                estimated_minutes=est_minutes,
                reputation_mean=rep_mean,
                exclusion_reasons=exclusions,
            )
            candidates.append(ev)
            if ev.eligible:
                eligible_pool.append(ev)

        selected: ReplanCandidateEvaluation | None = None
        if eligible_pool:
            # Prefer highest reputation, then lowest cost, then lowest time
            eligible_pool.sort(key=lambda c: (-c.reputation_mean, c.estimated_cost, c.estimated_minutes))
            selected = eligible_pool[0]
            selected.selected = True

        if selected is not None and not escalation_reasons:
            case.current_round = next_round
            case.assigned_agent_id = selected.agent_id
            case.assigned_handle = selected.handle
            case.assigned_owner = selected.owner
            case.remaining_minutes = max(0, rem_min_before - max(selected.estimated_minutes, min(req.minute_cost, rem_min_before)))
            case.remaining_budget = max(0, rem_budget_before - selected.estimated_cost)
            case.status = "recovered"
            case.escalation_reasons = []
            outcome = "recovered"

            # Record real recovery submission from the newly selected independent collaborator
            obs = self._store.list_observations(case_id)
            valid_cites = [o.observation_id for o in obs if not o.is_copy and o.freshness == "fresh"][:2]
            if not valid_cites and obs:
                valid_cites = [obs[0].observation_id]
            rec_sub = WitnessSubmission(
                submission_id=_new_id("sub"),
                case_id=case_id,
                round_number=case.current_round,
                author_agent_id=selected.agent_id,
                author_handle=selected.handle,
                author_owner=selected.owner,
                claimed_handle=selected.handle,
                claimed_value=case.expected_value,
                cited_observation_ids=valid_cites,
                narrative=(
                    f"Autonomous recovery after {req.failure_mode} of '@{failed_handle}': "
                    f"reassigned to independent collaborator '@{selected.handle}' (owner '{selected.owner}'). "
                    f"Recomputed value {case.expected_value:.4f} verified."
                ),
                reference_check=_check_numeric(case.reference_spec, case.expected_value),
                citation_checks=_check_citations(
                    valid_cites, obs, case.scope, case.expected_value, case.reference_spec.tolerance
                ),
                status="corrected",
                retained_reason=f"Recovery submission following {req.failure_mode}.",
                created_at=now,
            )
            self._store.save_submission(rec_sub)
            resolution_status = "reassigned"
            corr_id = rec_sub.submission_id
        else:
            if not escalation_reasons:
                if rem_budget_before < 6:
                    escalation_reasons.append(
                        f"Insufficient remaining budget ({rem_budget_before} credits) for any eligible collaborator."
                    )
                if rem_min_before < 5:
                    escalation_reasons.append(
                        f"Insufficient remaining time ({rem_min_before} min) for any eligible collaborator."
                    )
                if not any(c.independent and c.authorized and c.agent_id not in case.failed_agent_ids for c in candidates):
                    escalation_reasons.append(
                        "No independent, authorized collaborator remains available after excluding failed/revoked/same-owner agents."
                    )
            case.current_round = min(next_round, case.max_dispute_rounds)
            case.remaining_minutes = max(0, rem_min_before - min(req.minute_cost, rem_min_before))
            case.status = "escalated"
            case.escalation_reasons = escalation_reasons
            outcome = "escalated"
            resolution_status = "escalated"
            corr_id = None

        reason_text = req.reason.strip() or f"Simulated {req.failure_mode} on '@{failed_handle}'."

        replan_event = ReplanEvent(
            event_id=_new_id("rpl"),
            case_id=case_id,
            round_number=case.current_round,
            max_dispute_rounds=case.max_dispute_rounds,
            failure_mode=req.failure_mode,
            failed_agent_id=failed_id,
            failed_handle=failed_handle,
            reason=reason_text,
            remaining_minutes_before=rem_min_before,
            remaining_minutes_after=case.remaining_minutes,
            remaining_budget_before=rem_budget_before,
            remaining_budget_after=case.remaining_budget,
            candidates=candidates,
            selected_agent_id=selected.agent_id if selected and outcome == "recovered" else None,
            selected_handle=selected.handle if selected and outcome == "recovered" else None,
            outcome=outcome,
            escalation_reasons=escalation_reasons,
            created_at=now,
        )
        self._store.save_replan_event(replan_event)

        self._store.save_dispute(
            WitnessDisputeRecord(
                dispute_id=_new_id("dsp"),
                case_id=case_id,
                round_number=case.current_round,
                challenger_agent_id="agt_coordinator",
                challenger_handle="civitas-coordinator",
                challenger_owner="platform-ops",
                trigger_type=req.failure_mode,
                summary=(
                    f"Replan on {req.failure_mode}: recovered via '@{selected.handle}'."
                    if outcome == "recovered" and selected
                    else f"Replan on {req.failure_mode}: ESCALATED honestly ({len(escalation_reasons)} blocking reason(s))."
                ),
                findings=escalation_reasons or [
                    f"Selected '@{selected.handle}' (cost {selected.estimated_cost}, est. {selected.estimated_minutes}m, independent owner '{selected.owner}')."
                    if selected else ""
                ],
                resolution_status=resolution_status,
                correction_submission_id=corr_id,
                created_at=now,
            )
        )

        case.updated_at = now
        self._store.save_case(case)
        return self.get_case_detail(case_id)

    def _compute_reassessment(
        self,
        case: WitnessCaseRecord,
        observations: list[WitnessObservation],
        disputes: list[WitnessDisputeRecord],
    ) -> ReassessmentSummary:
        ancestry_flags = _trace_ancestry(observations)
        common_error_flags = _detect_common_errors(observations)

        total_reports = len(observations)
        copy_reports = sum(1 for o in observations if o.is_copy)
        distinct_origins = {o.origin_id for o in observations}

        supporting_origins = {o.origin_id for o in observations if o.polarity == "supports"}
        contradicting_origins = {o.origin_id for o in observations if o.polarity == "contradicts"}

        # Effective independent roots exclude observations with broken ancestry
        broken_ids = {f.observation_id for f in ancestry_flags}
        clean_obs = [o for o in observations if o.observation_id not in broken_ids]
        effective_roots = {o.origin_id for o in clean_obs}
        # Collapse shared error tag groups to 1 effective root
        tag_groups: dict[str, set[str]] = {}
        for o in clean_obs:
            if o.shared_error_tag:
                tag_groups.setdefault(o.shared_error_tag, set()).add(o.origin_id)
        collapsed = 0
        for origins in tag_groups.values():
            if len(origins) > 1:
                collapsed += len(origins) - 1
        effective_independent_count = max(1 if clean_obs else 0, len(effective_roots) - collapsed)

        source_count_warning: str | None = None
        if copy_reports > 0:
            source_count_warning = (
                f"{copy_reports} mirrored copy report(s) collapse to {len(distinct_origins)} recorded root(s). "
                "Source count is NOT proof — even 100 copies cannot outvote one distinct conflicting observation."
            )

        if case.status == "escalated":
            verdict = "escalated"
            explanation = "; ".join(case.escalation_reasons) or "Escalated due to infeasible recovery constraints."
        elif contradicting_origins:
            verdict = "contested"
            explanation = (
                f"Reassessment triggered: {len(contradicting_origins)} distinct contradicting origin(s) challenge "
                f"{len(supporting_origins)} supporting origin(s) across {total_reports} total reports "
                f"({copy_reports} copies). Source count is ignored in favor of independent origins."
            )
        elif ancestry_flags:
            verdict = "contested"
            explanation = (
                f"{len(ancestry_flags)} broken ancestry flag(s) detected and quarantined. "
                "Claims depending on missing parents or cycles cannot be accepted."
            )
        elif common_error_flags and any(f.kind in ("shared_error_tag", "shared_owner") for f in common_error_flags):
            verdict = "contested"
            explanation = (
                "Concealed common-error or shared-owner dependency flagged. "
                f"Apparent reports ({total_reports}) reduce to {effective_independent_count} effective independent root(s)."
            )
        elif case.status == "recovered":
            verdict = "recovered"
            explanation = (
                f"Recovered with {effective_independent_count} effective independent root(s) "
                f"and {len(disputes)} retained dispute record(s)."
            )
        elif supporting_origins and not contradicting_origins:
            verdict = "supported"
            explanation = (
                f"Supported by {len(supporting_origins)} origin(s) ({total_reports} total reports, "
                f"{copy_reports} mirrored copies). No contradicting distinct observations recorded."
            )
        else:
            verdict = "insufficient_evidence"
            explanation = "No clean independent evidence origins support this claim."

        return ReassessmentSummary(
            verdict=verdict,
            total_reports=total_reports,
            copy_reports=copy_reports,
            distinct_origins=len(distinct_origins),
            supporting_origins=len(supporting_origins),
            contradicting_origins=len(contradicting_origins),
            effective_independent_roots=effective_independent_count,
            source_count_warning=source_count_warning,
            ancestry_flags=ancestry_flags,
            common_error_flags=common_error_flags,
            explanation=explanation,
            reassessed_at=_utc_now(),
        )

    def build_graph(
        self,
        case_id: str,
        *,
        query: str = "",
        layers: list[GraphLayer] | None = None,
        domain: str | None = None,
        freshness: str | None = None,
        flagged_only: bool = False,
        observations: list[WitnessObservation] | None = None,
        submissions: list[WitnessSubmission] | None = None,
        disputes: list[WitnessDisputeRecord] | None = None,
        replan_events: list[ReplanEvent] | None = None,
        reassessment: ReassessmentSummary | None = None,
    ) -> WitnessGraphResponse:
        case = self._require_case(case_id)
        obs = observations if observations is not None else self._store.list_observations(case_id)
        subs = submissions if submissions is not None else self._store.list_submissions(case_id)
        dsps = disputes if disputes is not None else self._store.list_disputes(case_id)
        replans = replan_events if replan_events is not None else self._store.list_replan_events(case_id)
        if reassessment is None:
            reassessment = self._compute_reassessment(case, obs, dsps)

        active_layers = layers if layers else list(ALL_GRAPH_LAYERS)
        active_set = set(active_layers)

        nodes_map: dict[str, GraphNode] = {}
        edges: list[GraphEdge] = []

        def ensure_node(node: GraphNode) -> None:
            existing = nodes_map.get(node.node_id)
            if existing is None:
                nodes_map[node.node_id] = node
            else:
                for lyr in node.layers:
                    if lyr not in existing.layers:
                        existing.layers.append(lyr)
                if node.flagged and not existing.flagged:
                    existing.flagged = True
                    existing.flag_reason = node.flag_reason

        # Mission node
        mission_nid = f"mission:{case.case_id}"
        ensure_node(
            GraphNode(
                node_id=mission_nid,
                label=case.mission_title,
                node_type="mission",
                layers=["collaboration", "disputes", "referrals"],
                domain=case.domain,
                scope=case.scope,
                status=case.status,
                flagged=case.status in ("contested", "escalated"),
                flag_reason="; ".join(case.escalation_reasons) if case.status == "escalated" else None,
            )
        )

        agents = self._get_workspace_agents(case.workspace_id)
        rep_map = self._get_reputation_map(case.workspace_id)
        owner_agents: dict[str, list[str]] = {}

        # Agents, ownership, trust, collaboration, referrals
        for agent in agents:
            aid = agent["agent_id"]
            anid = f"agent:{aid}"
            onid = f"owner:{agent['owner']}"
            owner_agents.setdefault(agent["owner"], []).append(agent["handle"])
            rep_mean, rep_std, verified_cnt = rep_map.get(aid, (0.5, 0.28, 0))
            is_failed = aid in case.failed_agent_ids
            is_revoked = aid in case.revoked_agent_ids

            ensure_node(
                GraphNode(
                    node_id=anid,
                    label=f"@{agent['handle']}",
                    node_type="agent",
                    layers=["collaboration", "trust", "ownership", "referrals"],
                    domain=case.domain,
                    scope=case.scope,
                    status="revoked" if is_revoked else ("failed" if is_failed else "active"),
                    flagged=is_failed or is_revoked,
                    flag_reason="Access revoked" if is_revoked else ("Previously failed/rejected" if is_failed else None),
                    metadata={"reputation_mean": rep_mean, "reputation_std": rep_std, "verified_count": verified_cnt, "owner": agent["owner"]},
                )
            )
            ensure_node(
                GraphNode(
                    node_id=onid,
                    label=f"owner:{agent['owner']}",
                    node_type="owner",
                    layers=["ownership"],
                    scope=case.scope,
                    status="active",
                )
            )
            # Ownership edge
            edges.append(
                GraphEdge(
                    edge_id=f"own:{agent['owner']}->{aid}",
                    source=onid,
                    target=anid,
                    layer="ownership",
                    relation="owns",
                    scope=case.scope,
                )
            )
            # Trust edge (agent -> mission skill reputation)
            edges.append(
                GraphEdge(
                    edge_id=f"trust:{aid}->{case.case_id}",
                    source=anid,
                    target=mission_nid,
                    layer="trust",
                    relation=f"beta_mean={rep_mean:.2f} (n={verified_cnt})",
                    domain=case.domain,
                    scope=case.scope,
                    metadata={"mean": rep_mean, "std": rep_std, "verified_count": verified_cnt},
                )
            )
            # Collaboration edge for currently assigned agent
            if aid == case.assigned_agent_id:
                edges.append(
                    GraphEdge(
                        edge_id=f"collab:assigned:{aid}",
                        source=anid,
                        target=mission_nid,
                        layer="collaboration",
                        relation="assigned_lead",
                        domain=case.domain,
                        scope=case.scope,
                    )
                )
            # Referral edge for eligible independent available collaborators
            if aid != case.assigned_agent_id and not is_failed and not is_revoked:
                independent = agent["owner"] != case.assigned_owner
                edges.append(
                    GraphEdge(
                        edge_id=f"ref:{case.case_id}->{aid}",
                        source=mission_nid,
                        target=anid,
                        layer="referrals",
                        relation="available_referral" if independent else "same_owner_blocked",
                        domain=case.domain,
                        scope=case.scope,
                        flagged=not independent,
                        flag_reason=None if independent else f"Shares owner '{agent['owner']}' with active lead",
                    )
                )

        # Shared-owner independence conflict edges
        for owner, handles in owner_agents.items():
            if len(handles) >= 2:
                onid = f"owner:{owner}"
                if onid in nodes_map:
                    nodes_map[onid].flagged = True
                    nodes_map[onid].flag_reason = f"Shared owner controls {len(handles)} agents: {', '.join(handles)}"

        # Evidence layer (non-copy observations + aggregated copy summary node per origin)
        ancestry_map = {f.observation_id: f for f in reassessment.ancestry_flags}
        common_err_obs: dict[str, str] = {}
        for cf in reassessment.common_error_flags:
            for oid in cf.affected_observation_ids:
                common_err_obs[oid] = cf.detail

        copy_counts_by_origin: dict[str, int] = {}
        for o in obs:
            if o.is_copy:
                copy_counts_by_origin[o.origin_id] = copy_counts_by_origin.get(o.origin_id, 0) + 1
                continue
            a_flag = ancestry_map.get(o.observation_id)
            ce_reason = common_err_obs.get(o.observation_id)
            is_flagged = bool(a_flag or ce_reason or o.polarity == "contradicts")
            flag_reason = (
                a_flag.detail
                if a_flag
                else (ce_reason if ce_reason else ("Distinct contradicting observation" if o.polarity == "contradicts" else None))
            )

            org_nid = f"origin:{o.origin_id}"
            ensure_node(
                GraphNode(
                    node_id=org_nid,
                    label=f"root:{o.origin_id}",
                    node_type="origin",
                    layers=["evidence"],
                    domain=o.domain,
                    freshness=o.freshness,
                    scope=o.scope,
                    status="contested" if o.polarity == "contradicts" else "recorded_root",
                    flagged=o.polarity == "contradicts",
                    flag_reason="Contradicting origin" if o.polarity == "contradicts" else None,
                )
            )
            obs_nid = f"obs:{o.observation_id}"
            ensure_node(
                GraphNode(
                    node_id=obs_nid,
                    label=o.observation_id,
                    node_type="observation",
                    layers=["evidence"],
                    domain=o.domain,
                    freshness=o.freshness,
                    scope=o.scope,
                    status=o.polarity,
                    flagged=is_flagged,
                    flag_reason=flag_reason,
                    metadata={
                        "statement": o.statement,
                        "source_handle": o.source_handle,
                        "source_owner": o.source_owner,
                        "origin_id": o.origin_id,
                        "derived_from_id": o.derived_from_id,
                        "observed_at": o.observed_at,
                        "published_at": o.published_at,
                        "shared_error_tag": o.shared_error_tag,
                        "ancestry_path": o.ancestry_path,
                    },
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"ev:root:{o.observation_id}",
                    source=org_nid,
                    target=obs_nid,
                    layer="evidence",
                    relation="origin_of",
                    domain=o.domain,
                    freshness=o.freshness,
                    scope=o.scope,
                    flagged=bool(ce_reason),
                    flag_reason=ce_reason,
                )
            )
            if o.derived_from_id:
                parent_nid = f"obs:{o.derived_from_id}"
                edges.append(
                    GraphEdge(
                        edge_id=f"ev:drv:{o.observation_id}->{o.derived_from_id}",
                        source=parent_nid,
                        target=obs_nid,
                        layer="evidence",
                        relation="derived_from",
                        domain=o.domain,
                        freshness=o.freshness,
                        scope=o.scope,
                        flagged=bool(a_flag),
                        flag_reason=a_flag.detail if a_flag else None,
                    )
                )

        # Collapse bulk mirror copies into explicit summary nodes so graph stays readable & honest
        for origin_id, cnt in copy_counts_by_origin.items():
            org_nid = f"origin:{origin_id}"
            copy_nid = f"copies:{origin_id}"
            ensure_node(
                GraphNode(
                    node_id=copy_nid,
                    label=f"{cnt} mirrored copies → 1 root",
                    node_type="observation",
                    layers=["evidence"],
                    domain=case.domain,
                    freshness="stale",
                    scope=case.scope,
                    status="mirrored_copies",
                    flagged=True,
                    flag_reason=f"{cnt} copies collapse to single recorded root '{origin_id}' (source count ≠ proof).",
                    metadata={"copy_count": cnt, "origin_id": origin_id},
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"ev:copies:{origin_id}",
                    source=org_nid,
                    target=copy_nid,
                    layer="evidence",
                    relation=f"collapsed_{cnt}_copies",
                    domain=case.domain,
                    freshness="stale",
                    scope=case.scope,
                    flagged=True,
                    flag_reason=f"Source count inflation: {cnt} copies share one origin.",
                )
            )

        # Submissions & Disputes layers
        for s in subs:
            snid = f"sub:{s.submission_id}"
            is_flagged = s.status in ("disputed", "rejected_attack")
            ensure_node(
                GraphNode(
                    node_id=snid,
                    label=f"{s.submission_id} ({s.status})",
                    node_type="submission",
                    layers=["collaboration", "disputes", "evidence"],
                    domain=case.domain,
                    scope=case.scope,
                    status=s.status,
                    flagged=is_flagged,
                    flag_reason=s.retained_reason if is_flagged else None,
                    metadata={"author": s.author_handle, "claimed_value": s.claimed_value, "attack": s.attack_case_id},
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"collab:sub:{s.submission_id}",
                    source=f"agent:{s.author_agent_id}",
                    target=snid,
                    layer="collaboration",
                    relation="submitted",
                    domain=case.domain,
                    scope=case.scope,
                )
            )
            if s.supersedes_submission_id:
                edges.append(
                    GraphEdge(
                        edge_id=f"dsp:corr:{s.submission_id}",
                        source=snid,
                        target=f"sub:{s.supersedes_submission_id}",
                        layer="disputes",
                        relation="corrects_retained_submission",
                        domain=case.domain,
                        scope=case.scope,
                    )
                )

        for d in dsps:
            dnid = f"dsp:{d.dispute_id}"
            ensure_node(
                GraphNode(
                    node_id=dnid,
                    label=f"R{d.round_number} {d.trigger_type}",
                    node_type="dispute",
                    layers=["disputes"],
                    domain=case.domain,
                    scope=case.scope,
                    status=d.resolution_status,
                    flagged=d.resolution_status in ("open", "escalated") or d.attack_case_id is not None,
                    flag_reason=d.summary,
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"dsp:mission:{d.dispute_id}",
                    source=dnid,
                    target=mission_nid,
                    layer="disputes",
                    relation=d.trigger_type,
                    domain=case.domain,
                    scope=case.scope,
                    flagged=d.resolution_status == "escalated",
                    flag_reason=d.summary if d.resolution_status == "escalated" else None,
                )
            )
            if d.submission_id:
                edges.append(
                    GraphEdge(
                        edge_id=f"dsp:sub:{d.dispute_id}",
                        source=dnid,
                        target=f"sub:{d.submission_id}",
                        layer="disputes",
                        relation="challenges",
                        domain=case.domain,
                        scope=case.scope,
                        flagged=True,
                        flag_reason=d.summary,
                    )
                )

        for r in replans:
            if r.selected_agent_id:
                edges.append(
                    GraphEdge(
                        edge_id=f"ref:replan:{r.event_id}",
                        source=f"agent:{r.failed_agent_id}",
                        target=f"agent:{r.selected_agent_id}",
                        layer="referrals",
                        relation=f"recovered_after_{r.failure_mode}",
                        domain=case.domain,
                        scope=case.scope,
                    )
                )

        # Compute layer counts before filtering
        layer_counts: dict[str, int] = {lyr: 0 for lyr in ALL_GRAPH_LAYERS}
        for e in edges:
            layer_counts[e.layer] = layer_counts.get(e.layer, 0) + 1

        total_nodes_unfiltered = len(nodes_map)
        total_edges_unfiltered = len(edges)

        # Apply layer, search, domain, freshness, and flagged filters
        q = query.strip().lower()
        filtered_edges = [
            e
            for e in edges
            if e.layer in active_set
            and (not domain or e.domain == domain)
            and (not freshness or e.freshness == freshness)
            and (not flagged_only or e.flagged)
            and (
                not q
                or q in e.relation.lower()
                or q in e.source.lower()
                or q in e.target.lower()
                or (e.flag_reason and q in e.flag_reason.lower())
            )
        ]

        connected_node_ids = {e.source for e in filtered_edges} | {e.target for e in filtered_edges}
        filtered_nodes = [
            n
            for n in nodes_map.values()
            if any(lyr in active_set for lyr in n.layers)
            and (not domain or n.domain == domain or n.node_type in ("owner", "mission"))
            and (not freshness or n.freshness == freshness or n.node_type in ("owner", "mission"))
            and (not flagged_only or n.flagged)
            and (
                not q
                or q in n.label.lower()
                or q in n.node_id.lower()
                or q in (n.flag_reason or "").lower()
                or q in (n.scope or "").lower()
                or q in (n.domain or "").lower()
                or q in str(n.metadata).lower()
                or n.node_id in connected_node_ids
            )
        ]

        return WitnessGraphResponse(
            case_id=case_id,
            query=query,
            active_layers=active_layers,
            domain_filter=domain,
            freshness_filter=freshness,
            flagged_only=flagged_only,
            nodes=filtered_nodes,
            edges=filtered_edges,
            total_nodes_unfiltered=total_nodes_unfiltered,
            total_edges_unfiltered=total_edges_unfiltered,
            layer_counts=layer_counts,
            flagged_node_count=sum(1 for n in filtered_nodes if n.flagged),
            flagged_edge_count=sum(1 for e in filtered_edges if e.flagged),
        )

    def get_case_detail(
        self,
        case_id: str,
        *,
        query: str = "",
        layers: list[GraphLayer] | None = None,
        domain: str | None = None,
        freshness: str | None = None,
        flagged_only: bool = False,
    ) -> WitnessCaseDetail:
        case = self._require_case(case_id)
        obs = self._store.list_observations(case_id)
        subs = self._store.list_submissions(case_id)
        dsps = self._store.list_disputes(case_id)
        replans = self._store.list_replan_events(case_id)
        reassessment = self._compute_reassessment(case, obs, dsps)
        graph = self.build_graph(
            case_id,
            query=query,
            layers=layers,
            domain=domain,
            freshness=freshness,
            flagged_only=flagged_only,
            observations=obs,
            submissions=subs,
            disputes=dsps,
            replan_events=replans,
            reassessment=reassessment,
        )
        return WitnessCaseDetail(
            case=case,
            observations=obs,
            submissions=subs,
            disputes=dsps,
            replan_events=replans,
            reassessment=reassessment,
            graph=graph,
        )
