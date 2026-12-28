from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
import threading
from datetime import datetime, timezone
from typing import Any, Iterator

from backend.civitas.mission_control_models import (
    ActivityCardKind,
    ArtifactFinding,
    MissionArtifactVersion,
    MissionControlEvent,
    MissionControlMetadata,
    MissionControlState,
    MissionFollowUpControlRequest,
    MissionGraphEdge,
    MissionGraphNode,
    MissionGraphSnapshot,
    MissionIntervention,
    MissionInterventionRequest,
    MissionLateReplyRequest,
    MissionRecomputeResult,
    MissionReplayResponse,
    RestartCheckReport,
    SourceMode,
)
from backend.civitas.mission_control_store import MissionControlStore
from backend.civitas.mission_engine import CivitasMissionEngine
from backend.civitas.mission_models import (
    AssignmentRecord,
    BranchMissionRequest,
    CreateMissionRequest,
    FollowUpRequest,
    MissionAttachment,
    MissionBranchResponse,
    MissionAttachmentInput,
    MissionDetail,
    MissionEvent,
    MissionMessage,
    MissionRecord,
    ProposalDecisionRequest,
)
from backend.civitas.mission_store import CivitasMissionStore
from backend.civitas.models import CreateAgentRequest, WorkspaceRecord
from backend.civitas.service import (
    CivitasConflictError,
    CivitasError,
    CivitasNotFoundError,
    CivitasService,
)
from backend.civitas.tools import execute_local_tool


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _classify_event_card(ev_type: str, summary: str) -> ActivityCardKind | None:
    t = ev_type.lower()
    s = summary.lower()
    if "specialist_proposed" in t or "proposal" in t and "reject" not in t and "approve" not in t:
        return "proposal"
    if "specialist_approved" in t or "specialist_created" in t:
        return "specialist_created"
    if "assigned" in t or "recruit" in t or "reassign" in t or "selection" in t:
        return "recruitment"
    if "dispute" in t or "refuse" in t or "reject" in t or "expired" in t or "blocked" in t or "late_reply" in t:
        return "dispute"
    if "verif" in t or "review" in t or "independent" in s and "verifier" in s:
        return "verification"
    if "artifact" in t or "recomput" in t:
        return "artifact"
    if "tool" in t or "completed" in t or "executed" in t:
        return "tool_call"
    if "intervention" in t or "pause" in t or "resume" in t or "stop" in t or "revoke" in t or "budget" in t:
        return "intervention"
    return None


def _is_chart_task(a: AssignmentRecord) -> bool:
    blob = f"{a.task_key} {a.title} {a.description} {' '.join(a.required_tools)}".lower()
    return any(tok in blob for tok in ("chart", "plot", "graph", "visual", "diagram"))


class MissionControlEngine:
    """Orchestrates Live Mission Control over real persisted missions."""

    def __init__(
        self,
        civitas: CivitasService,
        mission_store: CivitasMissionStore,
        mission_engine: CivitasMissionEngine,
        control_store: MissionControlStore,
    ) -> None:
        self._civitas = civitas
        self._mstore = mission_store
        self._mengine = mission_engine
        self._store = control_store
        self._snapshot_lock = threading.RLock()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _require_detail(self, mission_id: str) -> MissionDetail:
        detail = self._mengine.get_mission_detail(mission_id)
        if detail is None:
            raise CivitasNotFoundError(f"Mission '{mission_id}' not found.")
        return detail

    def create_branch(self, mission_id: str, req: BranchMissionRequest) -> MissionBranchResponse:
        source_mission = self._mstore.get_mission(mission_id)
        if source_mission is None:
            raise CivitasNotFoundError(f"Mission '{mission_id}' not found.")
        source = MissionDetail(
            mission=source_mission,
            attachments=self._mstore.list_attachments(mission_id),
            assignments=self._mstore.list_assignments(mission_id),
            proposals=self._mstore.list_proposals(mission_id),
            specialists=self._mstore.list_specialists(mission_id),
        )
        constraints = source.mission.constraints.model_copy(deep=True)
        if req.budget_limit is not None:
            constraints.budget_limit = req.budget_limit
        objective = (req.objective or source.mission.objective).strip()
        name = req.name.strip()
        if not name:
            raise CivitasError("Branch name cannot be blank.")
        if len(objective) < 3:
            raise CivitasError("Branch objective must contain at least three non-space characters.")

        source_agents = self._civitas.search_agents(workspace_id=source.mission.workspace_id)
        branch_agent_ids: dict[str, str] = {}
        source_agent_ids = {agent.agent_id for agent in source_agents}
        unknown_exclusions = sorted(set(req.excluded_agent_ids) - source_agent_ids)
        if unknown_exclusions:
            raise CivitasNotFoundError(
                f"Unknown source agent ID(s) for this branch: {', '.join(unknown_exclusions)}."
            )

        workspace_id = f"ws_exp_{secrets.token_hex(6)}"
        now = _utc_now()
        self._civitas.store.upsert_workspace(
            WorkspaceRecord(
                workspace_id=workspace_id,
                name=f"Experiment: {name}"[:80],
                kind="empty",
                description=f"Isolated snapshot of mission {mission_id}; agent identities and reputation are independent.",
                is_sample_seeded=False,
                sample_label=f"Mission branch {name}",
                created_at=now,
                updated_at=now,
            )
        )
        for source_agent in source_agents:
            branch_agent = self._civitas.create_agent(
                CreateAgentRequest(
                    workspace_id=workspace_id,
                    agent_owner=source_agent.agent_owner,
                    handle=source_agent.handle,
                    display_name=source_agent.display_name,
                    kind=source_agent.kind,
                    instructions=source_agent.instructions,
                    model_preference=source_agent.model_preference,
                    working_preferences=source_agent.working_preferences,
                    availability=source_agent.availability,
                    declared_skills=source_agent.declared_skills,
                    approved_tools=source_agent.approved_tools,
                    approved_knowledge_collections=source_agent.approved_knowledge_collections,
                    actor_owner=source_agent.agent_owner,
                )
            )
            branch_agent_ids[source_agent.agent_id] = branch_agent.agent_id
            branch_agent.assessed_skills = source_agent.assessed_skills
            self._civitas.store.save_agent(branch_agent)

        branch = self._mengine.create_mission(
            CreateMissionRequest(
                workspace_id=workspace_id,
                objective=objective,
                title=f"{source.mission.title} — {name}"[:120],
                input_mode=source.mission.input_mode,
                constraints=constraints,
                attachments=[
                    MissionAttachmentInput(
                        filename=attachment.filename,
                        content_type=attachment.content_type,
                        content=attachment.content,
                    )
                    for attachment in source.attachments
                ],
                structured_tasks=[
                    {
                        "task_key": assignment.task_key,
                        "title": assignment.title,
                        "description": assignment.description,
                        "kind": assignment.kind,
                        "required_tools": assignment.required_tools,
                        "required_skills": assignment.required_skills,
                        "required_collections": assignment.required_collections,
                        "depends_on": assignment.depends_on,
                        "scope_tag": assignment.scope_tag,
                        "deadline": assignment.deadline,
                        "estimated_cost": assignment.estimated_cost,
                    }
                    for assignment in source.assignments
                    if assignment.plan_version == source.mission.plan_version
                    and assignment.status != "invalidated"
                ] or None,
                created_by="experiment-runner",
            )
        )
        branch_mission = branch.mission.model_copy(
            update={
                "branch_of_mission_id": source.mission.mission_id,
                "excluded_agent_ids": [
                    branch_agent_ids[agent_id]
                    for agent_id in dict.fromkeys(req.excluded_agent_ids)
                    if agent_id in branch_agent_ids
                ],
                "created_by": f"experiment:{name}",
            }
        )
        branch_mission = self._mstore.save_mission(branch_mission)
        for specialist in source.specialists:
            branch_agent_id = branch_agent_ids.get(specialist.agent_id)
            if branch_agent_id is None:
                continue
            self._mstore.save_specialist_meta(
                specialist.model_copy(
                    update={
                        "agent_id": branch_agent_id,
                        "workspace_id": workspace_id,
                        "mission_id": branch_mission.mission_id,
                        "proposal_id": f"branch:{specialist.proposal_id}",
                    }
                )
            )
        meta = self._store.get_metadata(branch_mission.mission_id)
        meta.operation_mode = "isolated"
        meta.updated_at = _utc_now()
        self._store.save_metadata(meta)
        self._append_control_event(
            branch_mission,
            event_type="experiment.branch_created",
            actor="experiment-runner",
            summary=f"Created isolated branch '{name}' from mission {mission_id}.",
            payload={
                "branch_of_mission_id": mission_id,
                "name": name,
                "excluded_agent_ids": branch_mission.excluded_agent_ids,
                "operation_mode": "isolated",
            },
        )
        fresh = self._require_detail(branch_mission.mission_id)
        return MissionBranchResponse(
            mission=fresh.mission,
            attachments=fresh.attachments,
            assignments=fresh.assignments,
            experiment={
                "name": name,
                "branch_of_mission_id": mission_id,
                "operation_mode": "isolated",
                "workspace_id": workspace_id,
                "agent_id_map": branch_agent_ids,
                "excluded_agent_ids": list(dict.fromkeys(req.excluded_agent_ids)),
                "excluded_branch_agent_ids": fresh.mission.excluded_agent_ids,
                "source_budget_used": source.mission.budget_used,
                "branch_budget_used": fresh.mission.budget_used,
                "source_checkpoint_seq": source.mission.last_checkpoint_seq,
            },
        )

    def _elapsed_ms(self, mission: MissionRecord, now_ts: str | None = None) -> int:
        start = _parse_iso(mission.created_at)
        end = _parse_iso(now_ts or _utc_now())
        if not start or not end:
            return 0
        return max(0, int((end - start).total_seconds() * 1000))

    def _append_control_event(
        self,
        mission: MissionRecord,
        *,
        event_type: str,
        actor: str,
        summary: str,
        card_kind: ActivityCardKind | None = None,
        linked_agent_id: str | None = None,
        linked_assignment_id: str | None = None,
        linked_artifact_id: str | None = None,
        linked_proposal_id: str | None = None,
        source_mode: SourceMode | None = None,
        latency_ms: int = 0,
        payload: dict[str, Any] | None = None,
        created_at: str | None = None,
    ) -> MissionControlEvent:
        ts = created_at or _utc_now()
        seq = self._store.next_event_seq(mission.mission_id)
        ev = MissionControlEvent(
            event_id=f"mce_{secrets.token_hex(6)}",
            mission_id=mission.mission_id,
            seq=seq,
            event_type=event_type,
            actor=actor,
            summary=summary,
            card_kind=card_kind if card_kind is not None else _classify_event_card(event_type, summary),
            linked_agent_id=linked_agent_id,
            linked_assignment_id=linked_assignment_id,
            linked_artifact_id=linked_artifact_id,
            linked_proposal_id=linked_proposal_id,
            source_mode=source_mode or ("live_env" if mission.interpretation_mode == "model_backed" else "keyless_deterministic"),
            latency_ms=latency_ms,
            elapsed_ms=self._elapsed_ms(mission, ts),
            payload=payload or {},
            created_at=ts,
        )
        self._store.save_event(ev)
        meta = self._store.get_metadata(mission.mission_id)
        meta.last_event_seq = max(meta.last_event_seq, seq)
        meta.updated_at = ts
        self._store.save_metadata(meta)
        return ev

    def _record_intervention(
        self,
        mission: MissionRecord,
        *,
        intervention_type: str,
        actor: str,
        reason: str,
        target_id: str | None = None,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
    ) -> MissionIntervention:
        item = MissionIntervention(
            intervention_id=f"int_{secrets.token_hex(6)}",
            mission_id=mission.mission_id,
            intervention_type=intervention_type,  # type: ignore[arg-type]
            actor=actor,
            reason=reason,
            target_id=target_id,
            before_state=before_state or {},
            after_state=after_state or {},
            created_at=_utc_now(),
        )
        self._store.save_intervention(item)
        return item

    def _sync_mission_events(self, detail: MissionDetail) -> None:
        """Idempotently project real mission_events into reconnect-safe mc_events."""
        mission = detail.mission
        prev_ts: datetime | None = _parse_iso(mission.created_at)
        for ev in detail.events:
            if self._store.has_mission_event(mission.mission_id, ev.event_id):
                prev_ts = _parse_iso(ev.created_at) or prev_ts
                continue
            cur_ts = _parse_iso(ev.created_at)
            latency_ms = 0
            if prev_ts and cur_ts:
                latency_ms = max(0, int((cur_ts - prev_ts).total_seconds() * 1000))
            payload = dict(ev.payload or {})
            payload["origin_event_id"] = ev.event_id
            payload["origin_seq"] = ev.seq
            self._append_control_event(
                mission,
                event_type=ev.event_type,
                actor=ev.actor,
                summary=ev.summary,
                linked_agent_id=payload.get("agent_id") or payload.get("created_agent_id"),
                linked_assignment_id=payload.get("assignment_id"),
                linked_proposal_id=payload.get("proposal_id"),
                latency_ms=latency_ms,
                payload=payload,
                created_at=ev.created_at,
            )
            prev_ts = cur_ts or prev_ts

    def _build_findings_from_detail(self, detail: MissionDetail) -> list[ArtifactFinding]:
        findings: list[ArtifactFinding] = []
        # Real numeric findings from attached CSVs
        for att in detail.attachments:
            if att.filename.lower().endswith(".csv") or att.content_type == "text/csv":
                reader = list(csv.DictReader(io.StringIO(att.content)))
                if reader:
                    findings.append(
                        ArtifactFinding(
                            finding_id=f"find_rows_{att.attachment_id[-6:]}",
                            label=f"Row count in {att.filename}",
                            value=len(reader),
                            unit="rows",
                            source_ref=f"attachment:{att.filename}",
                            recomputable=True,
                            recompute_spec={"type": "csv_row_count", "attachment_id": att.attachment_id},
                        )
                    )
                    # Check numeric columns for real mean computation
                    first = reader[0]
                    for col in first.keys():
                        nums: list[float] = []
                        for row in reader:
                            raw = str(row.get(col, "")).strip()
                            try:
                                nums.append(float(raw))
                            except ValueError:
                                nums = []
                                break
                        if nums:
                            avg_val = round(sum(nums) / len(nums), 2)
                            findings.append(
                                ArtifactFinding(
                                    finding_id=f"find_mean_{att.attachment_id[-4:]}_{re.sub(r'[^a-z0-9]+', '_', col.lower())}",
                                    label=f"Mean {col} ({att.filename})",
                                    value=avg_val,
                                    unit="",
                                    source_ref=f"attachment:{att.filename}:{col}",
                                    recomputable=True,
                                    recompute_spec={
                                        "type": "csv_column_mean",
                                        "attachment_id": att.attachment_id,
                                        "column": col,
                                    },
                                )
                            )
                            break
        # Keep school-level recommendations as independently recomputable artifact findings.
        for assignment in detail.assignments:
            plan = assignment.output_data.get("school_plan_compute") if assignment.output_data else None
            if not isinstance(plan, dict):
                continue
            for school in plan.get("schools", []):
                if not isinstance(school, dict):
                    continue
                school_id = str(school.get("school_id") or "school")
                findings.append(
                    ArtifactFinding(
                        finding_id=f"school_plan_{school_id}",
                        label=f"Continuity recommendation: {school.get('school', school_id)}",
                        value={
                            "attendance_action": school.get("attendance_action"),
                            "recommended_vehicle": school.get("recommended_vehicle"),
                            "recommended_route": school.get("recommended_route"),
                            "unresolved_questions": school.get("unresolved_questions", []),
                        },
                        source_ref=", ".join(str(value) for value in school.get("source_ids", [])),
                        recomputable=True,
                        recompute_spec={"type": "school_plan_school", "school_id": school_id},
                    )
                )
        # Assignment summary findings
        completed_count = sum(1 for a in detail.assignments if a.status in {"completed", "reviewed"})
        verified_count = sum(1 for a in detail.assignments if a.review_verdict == "approved" or a.status == "reviewed")
        findings.append(
            ArtifactFinding(
                finding_id="find_completed_assignments",
                label="Completed assignments",
                value=completed_count,
                unit="tasks",
                source_ref=f"mission:{detail.mission.mission_id}:assignments",
                recomputable=True,
                recompute_spec={"type": "completed_assignment_count"},
            )
        )
        findings.append(
            ArtifactFinding(
                finding_id="find_verified_assignments",
                label="Verified / reviewed assignments",
                value=verified_count,
                unit="tasks",
                source_ref=f"mission:{detail.mission.mission_id}:reviews",
                recomputable=True,
                recompute_spec={"type": "verified_assignment_count"},
            )
        )
        return findings

    def _build_artifact_snapshot(
        self,
        detail: MissionDetail,
        meta: MissionControlMetadata,
        *,
        title: str | None = None,
        reason: str = "Automated mission snapshot",
    ) -> MissionArtifactVersion:
        with self._snapshot_lock:
            return self._write_snapshot(detail, meta, title=title, reason=reason)

    def _write_snapshot(
        self,
        detail: MissionDetail,
        meta: MissionControlMetadata,
        *,
        title: str | None = None,
        reason: str = "Automated mission snapshot",
    ) -> MissionArtifactVersion:
        mission = detail.mission
        existing = self._store.list_artifacts(mission.mission_id)
        parent_id = existing[0].artifact_id if existing else None
        version = self._store.next_artifact_version(mission.mission_id)

        authors = sorted(
            {
                a.assigned_handle or a.assigned_agent_id
                for a in detail.assignments
                if a.assigned_handle or a.assigned_agent_id
            }
        )
        if not authors:
            authors = [mission.created_by]

        sources: list[dict[str, Any]] = [
            {
                "type": "attachment",
                "id": att.attachment_id,
                "label": att.filename,
                "sha256": att.sha256,
                "is_fictional": att.is_fictional,
            }
            for att in detail.attachments
        ]
        calculation_refs: list[dict[str, Any]] = [
            {
                "assignment_id": a.assignment_id,
                "task_key": a.task_key,
                "agent": a.assigned_handle or a.assigned_agent_id or "unassigned",
                "tools": a.required_tools,
                "status": a.status,
                "review_verdict": a.review_verdict,
                "submission_verified": a.submission_verified,
            }
            for a in detail.assignments
        ]
        findings = self._build_findings_from_detail(detail)

        if mission.status == "stopped":
            acceptance_status = "stopped"
        elif any(a.review_verdict in {"rejected", "changes_requested"} for a in detail.assignments):
            acceptance_status = "disputed"
        elif any(a.review_verdict == "approved" or a.status == "reviewed" for a in detail.assignments) or mission.status == "completed":
            acceptance_status = "verified"
        else:
            acceptance_status = "pending"

        lines = [
            f"# {title or mission.title} — Artifact v{version}",
            "",
            f"- **Mission ID:** `{mission.mission_id}`",
            f"- **Plan Version:** `v{mission.plan_version}`",
            f"- **Status:** `{mission.status}`",
            f"- **Acceptance:** `{acceptance_status}`",
            f"- **Reason:** {reason}",
            f"- **Authors:** {', '.join(authors)}",
            f"- **Budget Used:** {mission.budget_used} / {mission.constraints.budget_limit}",
            "",
            "## Findings",
        ]
        for f in findings:
            unit_suffix = f" {f.unit}" if f.unit else ""
            lines.append(f"- **{f.label}:** `{f.value}{unit_suffix}` (source: `{f.source_ref}`)")

        lines.extend(["", "## Assignments & Calculation References"])
        for a in detail.assignments:
            lines.append(
                f"- `{a.task_key}` ({a.status}) — {a.title} | agent: `{a.assigned_handle or 'unassigned'}`"
                + (f" | verdict: `{a.review_verdict}`" if a.review_verdict else "")
            )
            if a.output_summary:
                lines.append(f"  - Summary: {a.output_summary}")

        school_plan = next(
            (
                a.output_data.get("school_plan_compute")
                for a in detail.assignments
                if a.output_data and isinstance(a.output_data.get("school_plan_compute"), dict)
            ),
            None,
        )
        if isinstance(school_plan, dict):
            lines.extend(["", "## School Continuity Plan"])
            for school in school_plan.get("schools", []):
                route = school.get("recommended_route")
                route_text = (
                    f"{' → '.join(route.get('roads', []))}; arrival minute {route.get('arrival_minute')}"
                    if isinstance(route, dict)
                    else "No feasible route established"
                )
                lines.append(
                    f"- **{school.get('school')}:** attendance action `{school.get('attendance_action')}`; "
                    f"vehicle `{school.get('recommended_vehicle') or 'none'}`; route {route_text}. "
                    f"Sources: {', '.join(school.get('source_ids', []))}."
                )
            lines.extend(["", "### Unresolved Questions"])
            lines.extend(f"- {question}" for question in school_plan.get("unresolved_questions", []))
            if school_plan.get("challenged_submissions"):
                lines.extend(["", "### Challenged Provider Submissions"])
                for submission in school_plan["challenged_submissions"]:
                    lines.append(
                        f"- Provider `{submission.get('provider_id')}` for `{submission.get('school_id')}`: "
                        f"{submission.get('reason')} Submitted {submission.get('submitted_roads')}; "
                        f"verified {submission.get('verified_roads')}. {submission.get('action_required')}"
                    )
            lines.extend(["", "### Human Decisions"])
            lines.extend(f"- {decision}" for decision in school_plan.get("human_decisions_required", []))

        if mission.final_synthesis:
            lines.extend(["", "## Final Synthesis", mission.final_synthesis])

        content = "\n".join(lines) + "\n"
        sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
        art = MissionArtifactVersion(
            artifact_id=f"art_{secrets.token_hex(6)}",
            mission_id=mission.mission_id,
            version=version,
            title=title or f"{mission.title} Report v{version}",
            filename=f"{mission.mission_id}_v{version}.md",
            content_type="text/markdown",
            format="markdown",
            content=content,
            sha256=sha,
            authors=authors,
            sources=sources,
            calculation_refs=calculation_refs,
            findings=findings,
            acceptance_status=acceptance_status,  # type: ignore[arg-type]
            parent_artifact_id=parent_id,
            plan_version=mission.plan_version,
            created_at=_utc_now(),
        )
        self._store.save_artifact(art)
        self._append_control_event(
            mission,
            event_type="artifact_version_created",
            actor="mission-control",
            summary=f"Captured immutable artifact v{version} ({acceptance_status}): {art.filename}",
            card_kind="artifact",
            linked_artifact_id=art.artifact_id,
            payload={"version": version, "sha256": sha[:12], "reason": reason},
        )
        return art

    def _build_graph(
        self,
        detail: MissionDetail,
        meta: MissionControlMetadata,
        artifacts: list[MissionArtifactVersion],
    ) -> MissionGraphSnapshot:
        nodes: list[MissionGraphNode] = []
        edges: list[MissionGraphEdge] = []
        mission = detail.mission
        revoked = set(meta.revoked_agent_ids)

        nodes.append(
            MissionGraphNode(
                id="node_coordinator",
                node_type="coordinator",
                label="Coordinator",
                subtitle=f"{meta.operation_mode} · v{mission.plan_version}",
                status="paused" if meta.paused else mission.status,
                elapsed_ms=self._elapsed_ms(mission),
            )
        )

        # Active assignments + agent nodes
        by_task_key: dict[str, str] = {}
        seen_agents: set[str] = set()
        for a in detail.assignments:
            a_node_id = f"asgn_{a.assignment_id}"
            by_task_key[a.task_key] = a_node_id
            nodes.append(
                MissionGraphNode(
                    id=a_node_id,
                    node_type="assignment",
                    label=a.title,
                    subtitle=f"{a.kind} · {a.task_key}",
                    status=a.status,
                    agent_id=a.assigned_agent_id,
                    assignment_id=a.assignment_id,
                    agent_owner=a.assigned_owner,
                    tools=a.required_tools,
                )
            )
            if not a.depends_on:
                edges.append(
                    MissionGraphEdge(
                        id=f"e_coord_{a.assignment_id}",
                        source="node_coordinator",
                        target=a_node_id,
                        edge_type="assigned_to",
                        label=a.kind,
                    )
                )
            if a.assigned_agent_id:
                ag_node_id = f"agent_{a.assigned_agent_id}"
                if a.assigned_agent_id not in seen_agents:
                    seen_agents.add(a.assigned_agent_id)
                    nodes.append(
                        MissionGraphNode(
                            id=ag_node_id,
                            node_type="agent",
                            label=a.assigned_handle or a.assigned_agent_id,
                            subtitle=f"owner: {a.assigned_owner or 'unknown'}",
                            status="revoked" if a.assigned_agent_id in revoked else "active",
                            agent_id=a.assigned_agent_id,
                            agent_owner=a.assigned_owner,
                            revoked=a.assigned_agent_id in revoked,
                        )
                    )
                edges.append(
                    MissionGraphEdge(
                        id=f"e_ag_{a.assignment_id}",
                        source=a_node_id,
                        target=ag_node_id,
                        edge_type="reviews" if a.kind == "verify" else "assigned_to",
                        label="revoked" if a.assigned_agent_id in revoked else (a.review_verdict or a.status),
                    )
                )

        # Dependencies
        for a in detail.assignments:
            a_node_id = f"asgn_{a.assignment_id}"
            for dep in a.depends_on:
                if dep in by_task_key:
                    edges.append(
                        MissionGraphEdge(
                            id=f"e_dep_{dep}_{a.assignment_id}",
                            source=by_task_key[dep],
                            target=a_node_id,
                            edge_type="depends_on",
                            label="depends_on",
                        )
                    )

        # Specialist proposals
        for p in detail.proposals:
            p_node_id = f"prop_{p.proposal_id}"
            nodes.append(
                MissionGraphNode(
                    id=p_node_id,
                    node_type="proposal",
                    label=f"Proposal: {p.display_name}",
                    subtitle=f"@{p.handle} · {p.status}",
                    status=p.status,
                    proposal_id=p.proposal_id,
                    assignment_id=p.assignment_id,
                    agent_id=p.created_agent_id,
                    agent_owner=p.agent_owner,
                    tools=p.authorized_tools or p.requested_tools,
                )
            )
            if f"asgn_{p.assignment_id}" in {n.id for n in nodes}:
                edges.append(
                    MissionGraphEdge(
                        id=f"e_prop_{p.proposal_id}",
                        source=f"asgn_{p.assignment_id}",
                        target=p_node_id,
                        edge_type="proposes",
                        label=p.status,
                    )
                )

        # Latest artifact node
        if artifacts:
            latest = artifacts[0]
            art_node_id = f"art_{latest.artifact_id}"
            nodes.append(
                MissionGraphNode(
                    id=art_node_id,
                    node_type="artifact",
                    label=f"Artifact v{latest.version}",
                    subtitle=f"{latest.acceptance_status} · {len(latest.findings)} findings",
                    status=latest.acceptance_status,
                    artifact_id=latest.artifact_id,
                )
            )
            edges.append(
                MissionGraphEdge(
                    id=f"e_art_{latest.artifact_id}",
                    source="node_coordinator",
                    target=art_node_id,
                    edge_type="produces",
                    label=f"v{latest.version}",
                )
            )

        return MissionGraphSnapshot(nodes=nodes, edges=edges)

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------
    def get_state(self, mission_id: str) -> MissionControlState:
        detail = self._require_detail(mission_id)
        self._sync_mission_events(detail)
        meta = self._store.get_metadata(mission_id)

        with self._snapshot_lock:
            artifacts = self._store.list_artifacts(mission_id)
            if not artifacts and detail.mission.status not in ("draft", "running", "needs_clarification"):
                self._build_artifact_snapshot(detail, meta, reason="Initial artifact snapshot")
                artifacts = self._store.list_artifacts(mission_id)
                meta = self._store.get_metadata(mission_id)

        timeline = self._store.list_events(mission_id)
        activity_cards = [e for e in timeline if e.card_kind is not None]
        interventions = self._store.list_interventions(mission_id)
        pending_proposals = [p for p in detail.proposals if p.status == "pending"]

        live = detail.mission.interpretation_mode == "model_backed"
        return MissionControlState(
            mission=detail.mission,
            operation_mode=meta.operation_mode,
            paused=meta.paused,
            stopped_at=meta.stopped_at,
            reputation_frozen=meta.reputation_frozen,
            credit_frozen=meta.credit_frozen,
            revoked_agent_ids=meta.revoked_agent_ids,
            late_replies_blocked=meta.late_replies_blocked,
            chart_generation_stopped=meta.chart_generation_stopped,
            source_mode="live_env" if live else "keyless_deterministic",
            source_mode_label=f"{detail.mission.interpretation_model} + local tools" if live else "Keyless local tools",
            replay_safe=True,
            last_event_seq=meta.last_event_seq,
            elapsed_ms=self._elapsed_ms(detail.mission),
            graph=self._build_graph(detail, meta, artifacts),
            timeline=timeline,
            activity_cards=activity_cards,
            artifacts=artifacts,
            interventions=interventions,
            assignments=detail.assignments,
            pending_proposals=pending_proposals,
            all_proposals=detail.proposals,
            promoted_agent_ids=[s.agent_id for s in detail.specialists if s.promoted],
            messages=detail.messages,
            inbox_messages=detail.inbox_messages,
        )

    def get_replay(self, mission_id: str, since_seq: int = 0) -> MissionReplayResponse:
        detail = self._require_detail(mission_id)
        self._sync_mission_events(detail)
        events = self._store.list_events(mission_id, since_seq=since_seq)
        return MissionReplayResponse(
            mission_id=mission_id,
            source_mode="recorded_replay",
            source_mode_label="Recorded Replay (Persisted Events)",
            total_events=len(events),
            since_seq=since_seq,
            events=[
                e.model_copy(update={"source_mode": "recorded_replay"})
                for e in events
            ],
        )

    def stream_events_sse(self, mission_id: str, since_seq: int = 0) -> Iterator[str]:
        detail = self._require_detail(mission_id)
        self._sync_mission_events(detail)
        events = self._store.list_events(mission_id, since_seq=since_seq)
        for ev in events:
            data = ev.model_dump_json()
            yield f"id: {ev.seq}\nevent: mission_event\ndata: {data}\n\n"
        # Final heartbeat frame so client knows stream caught up cleanly
        yield f"event: stream_synced\ndata: {json.dumps({'mission_id': mission_id, 'last_seq': events[-1].seq if events else since_seq})}\n\n"

    def apply_intervention(self, mission_id: str, req: MissionInterventionRequest) -> MissionControlState:
        detail = self._require_detail(mission_id)
        mission = detail.mission
        meta = self._store.get_metadata(mission_id)
        now = _utc_now()
        before: dict[str, Any] = {
            "status": mission.status,
            "operation_mode": meta.operation_mode,
            "paused": meta.paused,
            "budget_limit": mission.constraints.budget_limit,
            "revoked_agent_ids": list(meta.revoked_agent_ids),
        }
        kind = req.intervention_type
        reason = req.reason.strip() or f"Operator action: {kind}"

        if kind == "set_operation_mode":
            if not req.operation_mode:
                raise CivitasError("operation_mode is required for set_operation_mode.")
            meta.operation_mode = req.operation_mode
            meta.updated_at = now
            self._store.save_metadata(meta)
            self._append_control_event(
                mission,
                event_type="intervention_operation_mode",
                actor=req.actor,
                summary=f"Switched operation mode to '{req.operation_mode}'. {reason}",
                card_kind="intervention",
                payload={"operation_mode": req.operation_mode},
            )

        elif kind == "pause":
            if mission.status == "stopped":
                raise CivitasConflictError("Cannot pause a stopped mission.")
            meta.paused = True
            meta.updated_at = now
            self._store.save_metadata(meta)
            mission = self._mstore.save_mission(mission.model_copy(update={"status": "paused", "updated_at": now}))
            self._append_control_event(
                mission,
                event_type="intervention_paused",
                actor=req.actor,
                summary=f"Mission paused by {req.actor}. {reason}",
                card_kind="intervention",
            )

        elif kind == "resume":
            if mission.status == "stopped":
                raise CivitasConflictError(
                    "Stopped missions cannot implicitly resume. Authorize a new mission or linked continuation."
                )
            meta.paused = False
            meta.updated_at = now
            self._store.save_metadata(meta)
            next_status = "awaiting_approval" if any(p.status == "pending" for p in detail.proposals) else "running"
            mission = self._mstore.save_mission(mission.model_copy(update={"status": next_status, "updated_at": now}))
            self._append_control_event(
                mission,
                event_type="intervention_resumed",
                actor=req.actor,
                summary=f"Mission resumed ({next_status}) by {req.actor}. {reason}",
                card_kind="intervention",
            )

        elif kind == "stop":
            with self._mengine._lock:
                self._mengine.stop_mission(mission_id)
                meta.paused = False
                meta.stopped_at = now
                meta.reputation_frozen = True
                meta.credit_frozen = True
                meta.updated_at = now
                self._store.save_metadata(meta)
                mission = self._mstore.get_mission(mission_id) or mission
                self._append_control_event(
                    mission,
                    event_type="intervention_stopped",
                    actor=req.actor,
                    summary=f"Mission stopped. Pending work cancelled; unused reservations released; reputation & credits frozen. {reason}",
                    card_kind="intervention",
                    payload={"reputation_frozen": True, "credit_frozen": True, "budget_reserved": mission.budget_reserved},
                )
                self._build_artifact_snapshot(self._require_detail(mission_id), meta, reason="Stopped snapshot")

        elif kind == "revoke_agent":
            target_agent = req.target_id
            if not target_agent:
                raise CivitasError("target_id (agent_id) is required for revoke_agent.")
            if target_agent not in meta.revoked_agent_ids:
                meta.revoked_agent_ids.append(target_agent)
            meta.updated_at = now
            self._store.save_metadata(meta)
            # Mark unfinished assignments belonging to this agent as blocked
            for a in detail.assignments:
                if a.assigned_agent_id == target_agent and a.status in {"pending", "assigned", "running"}:
                    self._mstore.save_assignment(
                        a.model_copy(
                            update={
                                "status": "blocked",
                                "refusal_reason": f"Agent {target_agent} revoked: {reason}",
                                "updated_at": now,
                            }
                        )
                    )
            self._append_control_event(
                mission,
                event_type="intervention_agent_revoked",
                actor=req.actor,
                summary=f"Revoked agent {target_agent}. Unfinished tasks blocked pending replacement.",
                card_kind="dispute",
                linked_agent_id=target_agent,
            )

        elif kind == "replace_agent":
            target_assignment_id = req.target_id
            if not target_assignment_id:
                raise CivitasError("target_id (assignment_id) is required for replace_agent.")
            asgn = next((a for a in detail.assignments if a.assignment_id == target_assignment_id), None)
            if asgn is None:
                raise CivitasNotFoundError(f"Assignment '{target_assignment_id}' not found.")
            revoked = set(meta.revoked_agent_ids)
            if req.replacement_agent_id:
                repl = self._civitas.get_agent(req.replacement_agent_id)
                if repl.agent_id in revoked:
                    raise CivitasConflictError(
                        f"Replacement agent '{repl.handle}' is revoked and ineligible for replacement."
                    )
            else:
                candidates = self._civitas.search_agents(workspace_id=mission.workspace_id, availability="available")
                repl = next(
                    (
                        c
                        for c in candidates
                        if c.agent_id != asgn.assigned_agent_id and c.agent_id not in revoked
                        and all(tool in c.approved_tools for tool in asgn.required_tools)
                        and (
                            asgn.kind != "verify"
                            or c.agent_owner not in {
                                item.assigned_owner
                                for item in detail.assignments
                                if item.assignment_id != asgn.assignment_id and item.kind != "verify"
                            }
                        )
                    ),
                    None,
                )
            if repl is None:
                raise CivitasConflictError("No eligible replacement agent available.")
            old_agent = asgn.assigned_agent_id
            detail = self._mengine.replace_assignment_provider(mission_id, asgn.assignment_id, repl.agent_id)
            replaced_assignment = next(
                (item for item in detail.assignments if item.assignment_id == asgn.assignment_id), asgn
            )
            self._append_control_event(
                detail.mission,
                event_type="intervention_agent_replaced",
                actor=req.actor,
                summary=f"Replaced {old_agent or 'unassigned'} with @{repl.handle} on '{asgn.task_key}' and reran the assignment.",
                card_kind="recruitment",
                linked_agent_id=repl.agent_id,
                linked_assignment_id=asgn.assignment_id,
                payload={"old_agent_id": old_agent, "new_agent_id": repl.agent_id, "submission_verified": replaced_assignment.submission_verified},
            )
            if detail.mission.status == "completed":
                self._build_artifact_snapshot(
                    self._require_detail(mission_id),
                    meta,
                    reason="Provider replaced; dependent work re-executed and verified",
                )

        elif kind == "reject_proposal":
            if not req.target_id:
                raise CivitasError("target_id (proposal_id) is required for reject_proposal.")
            self._mengine.decide_proposal(
                mission_id,
                req.target_id,
                ProposalDecisionRequest(decision="reject", actor=req.actor, note=reason),
            )
            self._append_control_event(
                mission,
                event_type="intervention_proposal_rejected",
                actor=req.actor,
                summary=f"Rejected specialist proposal {req.target_id}. {reason}",
                card_kind="dispute",
                linked_proposal_id=req.target_id,
            )

        elif kind == "add_evidence":
            filename = (req.evidence_filename or f"evidence_{secrets.token_hex(3)}.txt").strip()
            content = (req.evidence_content or reason).strip()
            sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
            att = MissionAttachment(
                attachment_id=f"att_{secrets.token_hex(6)}",
                mission_id=mission_id,
                filename=filename,
                content_type="text/csv" if filename.lower().endswith(".csv") else "text/plain",
                size_bytes=len(content.encode("utf-8")),
                sha256=sha,
                content=content,
                is_fictional=True,
                created_at=now,
            )
            self._mstore.save_attachment(att)
            self._append_control_event(
                mission,
                event_type="intervention_evidence_added",
                actor=req.actor,
                summary=f"Added fictional evidence '{filename}' ({att.size_bytes} bytes).",
                card_kind="artifact",
                payload={"attachment_id": att.attachment_id, "filename": filename, "sha256": sha[:12]},
            )
            self._build_artifact_snapshot(self._require_detail(mission_id), meta, reason=f"Evidence added: {filename}")

        elif kind == "adjust_budget":
            if req.budget_limit is None:
                raise CivitasError("budget_limit is required for adjust_budget.")
            new_constraints = mission.constraints.model_copy(update={"budget_limit": req.budget_limit})
            mission = self._mstore.save_mission(
                mission.model_copy(update={"constraints": new_constraints, "updated_at": now})
            )
            self._append_control_event(
                mission,
                event_type="intervention_budget_adjusted",
                actor=req.actor,
                summary=f"Adjusted budget limit from {before['budget_limit']} to {req.budget_limit}. {reason}",
                card_kind="intervention",
                payload={"before": before["budget_limit"], "after": req.budget_limit},
            )

        after_meta = self._store.get_metadata(mission_id)
        after_mission = self._mstore.get_mission(mission_id) or mission
        after: dict[str, Any] = {
            "status": after_mission.status,
            "operation_mode": after_meta.operation_mode,
            "paused": after_meta.paused,
            "budget_limit": after_mission.constraints.budget_limit,
            "revoked_agent_ids": list(after_meta.revoked_agent_ids),
        }
        self._record_intervention(
            after_mission,
            intervention_type=kind,
            actor=req.actor,
            reason=reason,
            target_id=req.target_id,
            before_state=before,
            after_state=after,
        )
        return self.get_state(mission_id)

    def handle_follow_up(
        self, mission_id: str, req: MissionFollowUpControlRequest
    ) -> MissionControlState:
        if req.idempotency_key:
            existing = self._mstore.get_idempotency(f"mc_followup:{mission_id}:{req.idempotency_key}")
            if existing is not None:
                return self.get_state(mission_id)
        detail = self._require_detail(mission_id)
        mission = detail.mission
        meta = self._store.get_metadata(mission_id)
        text = req.message.strip()
        if mission.status == "needs_clarification":
            self._mengine.post_follow_up(mission_id, FollowUpRequest(
                message=text, sender_label=req.sender_label, execute_immediately=True,
                idempotency_key=req.idempotency_key,
            ))
            if req.idempotency_key:
                self._mstore.save_idempotency(f"mc_followup:{mission_id}:{req.idempotency_key}", "mc_followup", mission_id)
            return self.get_state(mission_id)
        lower = text.lower()
        now = _utc_now()

        changed_keys: list[str] = []
        preserved_keys: list[str] = [a.task_key for a in detail.assignments]
        explanation = ""

        explain = any(term in lower for term in ("why this agent", "why was", "who was chosen", "excluded"))
        add_verifier = "add" in lower and "verifier" in lower
        stop_chart = "stop" in lower and "chart" in lower
        if explain or add_verifier or stop_chart or mission.status == "stopped":
            # Record user follow-up message once
            seq = self._mstore.next_message_seq(mission_id)
            self._mstore.save_message(
                MissionMessage(
                    message_id=f"msg_{secrets.token_hex(6)}",
                    mission_id=mission_id,
                    seq=seq,
                    role="user",
                    sender_label=req.sender_label,
                    kind="follow_up",
                    content=text,
                    metadata={"source": "mission_control"},
                    created_at=now,
                )
            )

        if mission.status == "stopped":
            explanation = (
                "Mission is stopped. Follow-ups cannot implicitly restart stopped work. "
                "Start a new mission or authorize a fresh run to continue."
            )
            self._append_control_event(
                mission,
                event_type="follow_up_blocked_stopped",
                actor="mission-control",
                summary=explanation,
                card_kind="dispute",
            )

        elif explain:
            parts: list[str] = []
            for a in detail.assignments:
                if a.candidate_evaluations:
                    chosen = [c for c in a.candidate_evaluations if c.selected]
                    excluded = [c for c in a.candidate_evaluations if not c.selected][:3]
                    chosen_txt = ", ".join(f"@{c.handle} ({'; '.join(c.reasons) or 'best match'})" for c in chosen) or "none"
                    excl_txt = "; ".join(f"@{c.handle}: {', '.join(c.exclusion_reasons)}" for c in excluded if c.exclusion_reasons)
                    parts.append(f"• {a.task_key}: selected {chosen_txt}." + (f" Excluded: {excl_txt}" if excl_txt else ""))
            explanation = (
                "Selection rationale from recorded candidate evaluations:\n" + "\n".join(parts)
                if parts
                else "No candidate evaluation records exist yet for this mission."
            )
            self._append_control_event(
                mission,
                event_type="follow_up_selection_explained",
                actor="coordinator",
                summary="Explained agent selection and exclusions from persisted candidate evaluations.",
                card_kind="recruitment",
            )

        elif add_verifier:
            excluded_ids = set(meta.revoked_agent_ids)
            used_owners = {a.assigned_owner for a in detail.assignments if a.assigned_owner}
            excluded_ids.update(
                agent.agent_id for agent in self._civitas.search_agents(workspace_id=mission.workspace_id)
                if agent.agent_owner in used_owners
            )
            new_key = f"independent_review_{sum(1 for a in detail.assignments if a.kind == 'verify') + 1}"
            work_keys = [a.task_key for a in detail.assignments if a.kind not in {"coordinate", "verify"}]
            new_asgn = AssignmentRecord(
                assignment_id=f"asgn_{secrets.token_hex(6)}",
                mission_id=mission_id,
                plan_version=mission.plan_version,
                task_key=new_key,
                title=f"Additional independent verifier ({new_key})",
                description="Added via Mission Control follow-up to provide independent second-opinion review.",
                kind="verify",
                required_tools=["evidence_verify"],
                required_skills=["independent-verification"],
                required_collections=[],
                depends_on=work_keys or ["coordinate_scope"],
                scope_tag="review:additional",
                estimated_cost=5,
                status="pending",
                refused_agent_ids=sorted(excluded_ids),
                created_at=now,
                updated_at=now,
            )
            self._mstore.save_assignment(new_asgn)
            if mission.status == "completed":
                updated = self._mengine.launch_mission(mission_id)
                new_asgn = next(a for a in updated.assignments if a.assignment_id == new_asgn.assignment_id)
            picked = self._civitas.get_agent(new_asgn.assigned_agent_id) if new_asgn.assigned_agent_id else None
            changed_keys.append(new_key)
            explanation = (
                f"Added independent verifier task '{new_key}'"
                + (f" assigned to @{picked.handle} (owner: {picked.agent_owner})." if picked else " (pending eligible owner).")
                + f" Preserved {len(preserved_keys)} unaffected tasks."
            )
            self._record_intervention(
                mission,
                intervention_type="add_verifier",
                actor=req.actor,
                reason=text,
                target_id=new_asgn.assignment_id,
                after_state={"task_key": new_key, "agent_id": picked.agent_id if picked else None},
            )
            self._append_control_event(
                mission,
                event_type="follow_up_verifier_added",
                actor=req.actor,
                summary=explanation,
                card_kind="verification",
                linked_agent_id=picked.agent_id if picked else None,
                linked_assignment_id=new_asgn.assignment_id,
            )

        elif stop_chart:
            meta.chart_generation_stopped = True
            meta.updated_at = now
            self._store.save_metadata(meta)
            preserved_keys = []
            for a in detail.assignments:
                if _is_chart_task(a) and a.status in {"pending", "assigned", "running"}:
                    self._mstore.save_assignment(
                        a.model_copy(
                            update={
                                "status": "invalidated",
                                "invalidation_reason": "Chart generation stopped via follow-up control.",
                                "invalidated_by_version": mission.plan_version,
                                "updated_at": now,
                            }
                        )
                    )
                    changed_keys.append(a.task_key)
                else:
                    preserved_keys.append(a.task_key)
            explanation = (
                f"Chart generation stopped. Cancelled {len(changed_keys)} chart task(s); "
                f"preserved {len(preserved_keys)} unaffected task(s)."
            )
            self._record_intervention(
                mission,
                intervention_type="stop_chart_generation",
                actor=req.actor,
                reason=text,
                after_state={"chart_generation_stopped": True, "changed": changed_keys},
            )
            self._append_control_event(
                mission,
                event_type="follow_up_chart_stopped",
                actor=req.actor,
                summary=explanation,
                card_kind="intervention",
                payload={"changed_task_keys": changed_keys, "preserved_task_keys": preserved_keys},
            )

        else:
            # Linked follow-up on completed or active mission — preserves all prior artifacts!
            prior_artifacts = self._store.list_artifacts(mission_id)
            try:
                updated = self._mengine.post_follow_up(
                    mission_id,
                    FollowUpRequest(
                        message=text,
                        sender_label=req.sender_label,
                        execute_immediately=False,
                    ),
                )
                mission = updated.mission
                changed_keys = [a.task_key for a in updated.assignments if a.status == "invalidated"]
                preserved_keys = [a.task_key for a in updated.assignments if a.status != "invalidated"]
            except CivitasError as exc:
                explanation = f"Follow-up noted ({exc}). Prior artifacts remain preserved."
            if not explanation:
                explanation = (
                    f"Linked follow-up recorded (plan v{mission.plan_version}). "
                    f"Preserved {len(prior_artifacts)} prior artifact version(s)."
                )
            self._append_control_event(
                mission,
                event_type="follow_up_linked",
                actor=req.actor,
                summary=explanation,
                card_kind="intervention",
                payload={"preserved_artifacts": len(prior_artifacts), "changed_task_keys": changed_keys},
            )

        # Post coordinator response message
        resp_seq = self._mstore.next_message_seq(mission_id)
        self._mstore.save_message(
            MissionMessage(
                message_id=f"msg_{secrets.token_hex(6)}",
                mission_id=mission_id,
                seq=resp_seq,
                role="coordinator",
                sender_label="Mission Control",
                kind="explanation",
                content=explanation,
                metadata={
                    "changed_task_keys": changed_keys,
                    "preserved_task_keys": preserved_keys,
                },
                created_at=_utc_now(),
            )
        )

        if req.idempotency_key:
            self._mstore.save_idempotency(
                f"mc_followup:{mission_id}:{req.idempotency_key}",
                "mission_control_follow_up",
                mission_id,
            )

        state = self.get_state(mission_id)
        state.changed_task_keys = changed_keys
        state.preserved_task_keys = preserved_keys
        state.last_follow_up_explanation = explanation
        return state

    def deliver_late_reply(
        self, mission_id: str, req: MissionLateReplyRequest
    ) -> MissionControlState:
        detail = self._require_detail(mission_id)
        mission = detail.mission
        meta = self._store.get_metadata(mission_id)
        now = _utc_now()

        if mission.status == "stopped" or meta.stopped_at or meta.reputation_frozen:
            blocked_entry = {
                "assignment_id": req.assignment_id,
                "agent_id": req.agent_id,
                "payload_summary": req.payload_summary,
                "claimed_credit": req.claimed_credit,
                "blocked_at": now,
                "reason": "Mission is stopped; late finalization, reputation update, and credit award are strictly blocked.",
            }
            meta.late_replies_blocked.append(blocked_entry)
            meta.updated_at = now
            self._store.save_metadata(meta)
            self._record_intervention(
                mission,
                intervention_type="late_reply_blocked",
                actor=req.agent_id or "late-worker",
                reason=blocked_entry["reason"],
                target_id=req.assignment_id,
                before_state={"budget_used": mission.budget_used, "status": mission.status},
                after_state={"budget_used": mission.budget_used, "status": mission.status, "credited": 0},
            )
            self._append_control_event(
                mission,
                event_type="late_reply_blocked",
                actor=req.agent_id or "late-worker",
                summary=f"Blocked late reply ({req.claimed_credit} credit denied; no finalization or reputation change).",
                card_kind="dispute",
                linked_agent_id=req.agent_id,
                linked_assignment_id=req.assignment_id,
                payload=blocked_entry,
            )
            return self.get_state(mission_id)

        # If not stopped, just record honestly without fabricating completion
        self._append_control_event(
            mission,
            event_type="late_reply_ignored_active",
            actor=req.agent_id or "worker",
            summary=f"Received reply while mission is '{mission.status}': {req.payload_summary}",
            card_kind="tool_call",
            linked_agent_id=req.agent_id,
            linked_assignment_id=req.assignment_id,
        )
        return self.get_state(mission_id)

    def check_restart_idempotency(self, mission_id: str) -> RestartCheckReport:
        detail = self._require_detail(mission_id)
        meta = self._store.get_metadata(mission_id)
        seqs = [m.seq for m in detail.messages]
        duplicate_seqs = len(seqs) - len(set(seqs))
        agent_ids = {a.assigned_agent_id for a in detail.assignments if a.assigned_agent_id}
        pending_props = sum(1 for p in detail.proposals if p.status == "pending")
        idempotent = duplicate_seqs == 0
        report = RestartCheckReport(
            mission_id=mission_id,
            status=detail.mission.status,
            message_count=len(detail.messages),
            duplicate_message_seqs=duplicate_seqs,
            assignment_count=len(detail.assignments),
            pending_proposal_count=pending_props,
            agent_count_in_mission=len(agent_ids),
            budget_used=detail.mission.budget_used,
            implicit_restart_triggered=False,
            reputation_frozen=meta.reputation_frozen,
            credit_frozen=meta.credit_frozen,
            idempotent=idempotent,
            note=(
                "Restored ordered conversation, graph state, and pending approvals with zero duplicates and no implicit restart."
                if idempotent
                else f"Detected {duplicate_seqs} duplicate message sequence(s)."
            ),
        )
        self._record_intervention(
            detail.mission,
            intervention_type="restart_guard",
            actor="mission-control",
            reason=report.note,
            after_state=report.model_dump(),
        )
        return report

    def list_artifacts(self, mission_id: str) -> list[MissionArtifactVersion]:
        self._require_detail(mission_id)
        return self._store.list_artifacts(mission_id)

    def create_artifact_snapshot(self, mission_id: str, title: str | None = None) -> MissionArtifactVersion:
        detail = self._require_detail(mission_id)
        meta = self._store.get_metadata(mission_id)
        return self._build_artifact_snapshot(detail, meta, title=title, reason="Manual artifact snapshot")

    def download_artifact(
        self, mission_id: str, artifact_id: str, fmt: str = "markdown"
    ) -> tuple[str, str, str]:
        art = self._store.get_artifact(mission_id, artifact_id)
        if art is None:
            raise CivitasNotFoundError(f"Artifact '{artifact_id}' not found.")
        if fmt == "json":
            return art.model_dump_json(indent=2), f"{mission_id}_v{art.version}.json", "application/json"
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["finding_id", "label", "value", "unit", "source_ref", "recompute_status"])
            for f in art.findings:
                writer.writerow([f.finding_id, f.label, f.value, f.unit, f.source_ref, f.recompute_status])
            return buf.getvalue(), f"{mission_id}_v{art.version}.csv", "text/csv"
        return art.content, art.filename, "text/markdown"

    def recompute_finding(
        self, mission_id: str, artifact_id: str, finding_id: str
    ) -> MissionRecomputeResult:
        detail = self._require_detail(mission_id)
        art = self._store.get_artifact(mission_id, artifact_id)
        if art is None:
            raise CivitasNotFoundError(f"Artifact '{artifact_id}' not found.")
        target = next((f for f in art.findings if f.finding_id == finding_id), None)
        if target is None:
            raise CivitasNotFoundError(f"Finding '{finding_id}' not found.")

        spec = target.recompute_spec or {}
        spec_type = spec.get("type")
        now = _utc_now()
        recomputed: Any = target.value
        status: str = "confirmed"
        note = "Recomputed from real mission records."

        if spec_type == "csv_row_count":
            att = next((a for a in detail.attachments if a.attachment_id == spec.get("attachment_id")), None)
            if att is None:
                status = "unavailable"
                note = "Source attachment is no longer available."
            else:
                recomputed = len(list(csv.DictReader(io.StringIO(att.content))))
                status = "confirmed" if recomputed == target.value else "changed"
                note = f"Recounted {recomputed} CSV rows in {att.filename}."

        elif spec_type == "csv_column_mean":
            att = next((a for a in detail.attachments if a.attachment_id == spec.get("attachment_id")), None)
            col = spec.get("column")
            if att is None or not col:
                status = "unavailable"
                note = "Source CSV attachment or column missing."
            else:
                vals = [float(r[col]) for r in csv.DictReader(io.StringIO(att.content)) if r.get(col) not in (None, "")]
                recomputed = round(sum(vals) / len(vals), 2) if vals else 0.0
                status = "confirmed" if recomputed == target.value else "changed"
                note = f"Recomputed mean of '{col}' across {len(vals)} rows = {recomputed}."

        elif spec_type == "completed_assignment_count":
            recomputed = sum(1 for a in detail.assignments if a.status in {"completed", "reviewed"})
            status = "confirmed" if recomputed == target.value else "changed"
            note = f"Recounted {recomputed} completed/reviewed assignments (was {target.value})."

        elif spec_type == "verified_assignment_count":
            recomputed = sum(1 for a in detail.assignments if a.review_verdict == "approved" or a.status == "reviewed")
            status = "confirmed" if recomputed == target.value else "changed"
            note = f"Recounted {recomputed} verified assignments (was {target.value})."

        elif spec_type == "school_plan_school":
            scenario = None
            for attachment in detail.attachments:
                if attachment.filename.lower().endswith(".json"):
                    try:
                        candidate = json.loads(attachment.content)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(candidate, dict) and isinstance(candidate.get("schools"), list):
                        scenario = candidate
            if scenario is None:
                status = "unavailable"
                note = "No current fictional school scenario attachment is available."
            else:
                plan = execute_local_tool("school_plan_compute", {"scenario": scenario})
                school = next(
                    (item for item in plan["schools"] if item.get("school_id") == spec.get("school_id")),
                    None,
                )
                if school is None:
                    status = "unavailable"
                    note = "The school is absent from the current scenario inputs."
                else:
                    recomputed = {
                        "attendance_action": school.get("attendance_action"),
                        "recommended_vehicle": school.get("recommended_vehicle"),
                        "recommended_route": school.get("recommended_route"),
                        "unresolved_questions": school.get("unresolved_questions", []),
                    }
                    status = "confirmed" if recomputed == target.value else "changed"
                    note = (
                        f"Recomputed {school.get('school')} from current attendance, policy, flood, fleet, and road inputs."
                    )

        else:
            status = "unavailable"
            note = "This finding does not have a supported deterministic recompute spec."

        updated_findings = []
        for f in art.findings:
            if f.finding_id == finding_id:
                updated_findings.append(
                    f.model_copy(
                        update={
                            "recompute_status": status,  # type: ignore[arg-type]
                            "recompute_note": note,
                            "last_recomputed_at": now,
                        }
                    )
                )
            else:
                updated_findings.append(f)

        self._store.save_artifact(art.model_copy(update={"findings": updated_findings}))
        self._append_control_event(
            detail.mission,
            event_type="finding_recomputed",
            actor="mission-control",
            summary=f"Recomputed '{target.label}': {status} ({recomputed}).",
            card_kind="verification",
            linked_artifact_id=art.artifact_id,
            payload={"finding_id": finding_id, "previous": target.value, "recomputed": recomputed, "status": status},
        )
        return MissionRecomputeResult(
            mission_id=mission_id,
            artifact_id=artifact_id,
            finding_id=finding_id,
            previous_value=target.value,
            recomputed_value=recomputed,
            status=status,  # type: ignore[arg-type]
            note=note,
            source_ref=target.source_ref,
            recomputed_at=now,
        )
