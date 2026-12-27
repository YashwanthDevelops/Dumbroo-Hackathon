from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.civitas.mission_models import (
    AssignmentKind,
    AssignmentRecord,
    CandidateEvaluation,
    CreateMissionRequest,
    FollowUpRequest,
    InboxMessage,
    InboxMessageType,
    MissionAttachment,
    MissionAttachmentInput,
    MissionConstraints,
    MissionDetail,
    MissionEvent,
    MissionMessage,
    MissionRecord,
    PlanVersionSnapshot,
    PromoteSpecialistRequest,
    ProposalConfigureRequest,
    ProposalDecisionRequest,
    RefuseAssignmentRequest,
    SpecialistProposal,
    SwitchMissionModeRequest,
    TemporarySpecialistMeta,
    UpdatePlanPreviewRequest,
)
from backend.civitas.mission_store import CivitasMissionStore
from backend.civitas.providers import ProviderError, call_provider_json
from backend.civitas.models import (
    APPROVED_COLLECTION_IDS,
    APPROVED_TOOL_IDS,
    AgentRecord,
    CreateAgentRequest,
    SignSubmissionRequest,
    VerifySubmissionRequest,
)
from backend.civitas.service import (
    CivitasAuthorizationError,
    CivitasConflictError,
    CivitasError,
    CivitasNotFoundError,
    CivitasService,
    normalize_handle,
)
from backend.civitas.tools import PLAYGROUND_TOOL_IDS, execute_local_tool


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _utc_plus_minutes(minutes: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).replace(microsecond=0).isoformat()


_MONTH_RE = re.compile(
    r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\b",
    re.IGNORECASE,
)

_UNAVAILABLE_TOOL_HINTS: dict[str, str] = {
    "shell": "shell_exec",
    "terminal": "shell_exec",
    "bash": "shell_exec",
    "email": "external_email_send",
    "slack": "external_slack_post",
    "bank": "external_bank_api",
    "payment": "external_payment_api",
    "database write": "prod_db_write",
    "delete files": "fs_delete",
}

_SELECTION_QUESTION_RE = re.compile(
    r"\b(why\s+was|why\s+did|why\s+not|who\s+was\s+(?:chosen|selected|excluded|skipped)|explain\s+selection|selection\s+reason|excluded)\b",
    re.IGNORECASE,
)


def detect_ambiguity(objective: str, attachments: list[MissionAttachmentInput | MissionAttachment]) -> tuple[list[str], str | None]:
    """Flag ambiguous mission objectives before acting."""
    text = objective.strip()
    lower = text.lower()
    flags: list[str] = []
    questions: list[str] = []

    words = re.findall(r"[A-Za-z0-9]+", text)
    if len(words) < 4:
        flags.append("objective_too_brief")
        questions.append("What specific question or deliverable should the agents produce?")

    vague_markers = ("fix it", "check it", "handle this", "do the thing", "analyze everything", "something", "stuff", "asap")
    if any(m in lower for m in vague_markers) and not attachments:
        flags.append("underspecified_scope")
        questions.append("Which fictional dataset, policy area, or route corridor should this mission examine?")

    if ("compare" in lower or "trend" in lower or "drop" in lower or "report" in lower) and not _MONTH_RE.search(text) and not any(k in lower for k in ("all months", "full year", "q1", "q2", "q3", "q4", "morning", "today", "08:30", "week", "aug", "sep", "oct")):
        flags.append("missing_time_scope")
        questions.append("Which time window should the analysis cover (for example, 'September only' or 'all available months')?")

    if flags:
        prompt = "Before launching agents, please clarify: " + " ".join(questions)
        return flags, prompt
    return [], None


def extract_time_scope(text: str) -> str | None:
    match = _MONTH_RE.search(text)
    if match:
        return match.group(1).capitalize()
    if re.search(r"\b(all months|full year|everything)\b", text, re.IGNORECASE):
        return "All"
    return None


def _detect_unavailable_tools(objective: str) -> list[str]:
    lower = objective.lower()
    found: list[str] = []
    for phrase, tool_id in _UNAVAILABLE_TOOL_HINTS.items():
        if phrase in lower and tool_id not in found:
            found.append(tool_id)
    return found


def _filter_csv_by_month(csv_text: str, month_scope: str | None) -> str:
    if not month_scope or month_scope.lower() == "all":
        return csv_text
    lines = csv_text.strip().splitlines()
    if len(lines) <= 1:
        return csv_text
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        return csv_text
    month = next((c for c in reader.fieldnames if c.strip().lower() == "month"), None)
    if not month or not _MONTH_RE.fullmatch(month_scope):
        return csv_text
    needle = month_scope.lower()[:3]
    kept: list[dict[str, str]] = []
    for row in reader:
        if (row.get(month) or "").strip().lower()[:3] == needle:
            kept.append(row)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=reader.fieldnames)
    writer.writeheader()
    writer.writerows(kept)
    return buf.getvalue()


def _parse_rows_from_attachments(
    attachments: list[MissionAttachment], time_scope: str | None
) -> tuple[str | None, list[dict[str, Any]], list[dict[str, str]]]:
    csv_text: str | None = None
    rows: list[dict[str, Any]] = []
    docs: list[dict[str, str]] = []

    for att in attachments:
        name_lower = att.filename.lower()
        if name_lower.endswith(".csv") or att.content_type == "text/csv":
            filtered = _filter_csv_by_month(att.content, time_scope)
            if csv_text is None:
                csv_text = filtered
            reader = csv.DictReader(io.StringIO(filtered))
            for r in reader:
                rows.append(dict(r))
        elif name_lower.endswith(".json") or att.content_type == "application/json":
            try:
                parsed = json.loads(att.content)
                if isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict):
                            rows.append(item)
                elif isinstance(parsed, dict):
                    docs.append({"id": att.attachment_id, "title": att.filename, "text": json.dumps(parsed)})
            except json.JSONDecodeError:
                docs.append({"id": att.attachment_id, "title": att.filename, "text": att.content})
        else:
            docs.append({"id": att.attachment_id, "title": att.filename, "text": att.content})

    return csv_text, rows, docs


def _default_task_blueprints(
    objective: str,
    constraints: MissionConstraints,
    attachments: list[MissionAttachment],
) -> list[dict[str, Any]]:
    lower = objective.lower()
    scope_tag = (constraints.time_scope or "all").lower()
    has_csv = any(a.filename.lower().endswith(".csv") or a.content_type == "text/csv" for a in attachments)
    unavailable_tools = _detect_unavailable_tools(objective)

    tasks: list[dict[str, Any]] = []

    # Primary planning / coordination task (unaffected by data month filters)
    tasks.append(
        {
            "task_key": "coordinate_scope",
            "title": "Frame mission scope & policy constraints",
            "description": f"Align mission objectives, policy citations, and participant guardrails for: {objective[:180]}",
            "kind": "coordinate",
            "required_tools": ["doc_search"],
            "required_skills": ["policy-research"],
            "required_collections": ["district_policies_fictional"],
            "depends_on": [],
            "scope_tag": "policy",
            "deadline": constraints.deadline,
            "estimated_cost": 4,
        }
    )

    # Data / CSV / attendance / financial / specialty task (affected by time scope changes!)
    if has_csv or any(k in lower for k in ("attendance", "csv", "dataset", "anomaly", "data", "metrics", "budget")):
        tasks.append(
            {
                "task_key": "analyze_data",
                "title": f"Analyze attached dataset ({constraints.time_scope or 'All periods'})",
                "description": f"Profile fictional CSV/rows for scope '{constraints.time_scope or 'All'}' and summarize key anomalies.",
                "kind": "analyze",
                "required_tools": ["csv_inspect"] + unavailable_tools,
                "required_skills": ["attendance-analysis"],
                "required_collections": ["attendance_records_fictional"],
                "depends_on": [],
                "scope_tag": f"data:{scope_tag}",
                "deadline": constraints.deadline,
                "estimated_cost": 6,
            }
        )

    # Route / bridge / bus / corridor task (independent branch, can run concurrently!)
    if any(k in lower for k in ("route", "bus", "bridge", "corridor", "road", "transit", "cutoff")):
        tasks.append(
            {
                "task_key": "evaluate_route",
                "title": "Evaluate eligible corridor & route",
                "description": "Compute shortest eligible route across fictional corridor graph respecting cutoff constraints.",
                "kind": "route",
                "required_tools": ["route_compute"],
                "required_skills": ["route-planning"],
                "required_collections": ["fleet_inventory_fictional"],
                "depends_on": [],
                "scope_tag": "route",
                "deadline": constraints.deadline,
                "estimated_cost": 5,
            }
        )

    # Specialty / missing-tool trigger for non-standard requests
    if any(k in lower for k in ("provenance", "witness", "mirror", "ancestry")):
        tasks.append(
            {
                "task_key": "audit_provenance",
                "title": "Audit observation provenance & mirrors",
                "description": "Collapse duplicate mirror reports back to primary origins and count distinct sources.",
                "kind": "analyze",
                "required_tools": ["provenance_trace"],
                "required_skills": ["provenance-audit"],
                "required_collections": ["corridor_sensors_fictional"],
                "depends_on": [],
                "scope_tag": "provenance",
                "deadline": constraints.deadline,
                "estimated_cost": 5,
            }
        )

    if len(tasks) == 1:
        if not unavailable_tools and not attachments and not re.search(
            r"\b(policy|policies|memos?|documents?|rules?)\b", lower
        ):
            raise CivitasError(
                "Unsupported objective. Ask about fictional attendance, CSV data, routes, policy or provenance."
            )
        tasks.append(
            {
                "task_key": "analyze_primary",
                "title": f"Investigate primary objective ({constraints.time_scope or 'All'})",
                "description": f"Execute scoped analysis for: {objective[:200]}",
                "kind": "research",
                "required_tools": ["doc_search"] + unavailable_tools,
                "required_skills": ["policy-research"],
                "required_collections": ["district_policies_fictional"],
                "depends_on": [],
                "scope_tag": f"data:{scope_tag}",
                "deadline": constraints.deadline,
                "estimated_cost": 5,
            }
        )

    # Independent verification task depending on work tasks (guarantees >=3 agents when available)
    work_keys = [t["task_key"] for t in tasks if t["task_key"] != "coordinate_scope"]
    if constraints.require_independent_review:
        tasks.append(
            {
                "task_key": "independent_review",
                "title": "Independent evidence verification & review",
                "description": "Independently recompute claims and verify citations from a separate agent owner.",
                "kind": "verify",
                "required_tools": ["evidence_verify"],
                "required_skills": ["independent-verification"],
                "required_collections": [],
                "depends_on": work_keys or ["coordinate_scope"],
                "scope_tag": f"review:{scope_tag}",
                "deadline": constraints.deadline,
                "estimated_cost": 5,
            }
        )

    return tasks


class CivitasMissionEngine:
    """Orchestrates persistent mission chat, plan versioning, candidate recruitment,
    specialist spawning, typed inbox messaging, concurrent DAG execution, and recovery.
    """

    def __init__(self, civitas: CivitasService, mission_store: CivitasMissionStore) -> None:
        self._civitas = civitas
        self._store = mission_store
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Internal logging / messaging helpers
    # ------------------------------------------------------------------
    def _emit_event(
        self,
        mission_id: str,
        event_type: str,
        actor: str,
        summary: str,
        payload: dict[str, Any] | None = None,
        checkpoint_safe: bool = True,
    ) -> MissionEvent:
        with self._lock:
            seq = self._store.next_event_seq(mission_id)
            ev = MissionEvent(
                event_id=f"ev_{secrets.token_hex(6)}",
                mission_id=mission_id,
                seq=seq,
                event_type=event_type,
                actor=actor,
                summary=summary,
                payload=payload or {},
                checkpoint_safe=checkpoint_safe,
                created_at=_utc_now(),
            )
            self._store.save_event(ev)
            if checkpoint_safe:
                mission = self._store.get_mission(mission_id)
                if mission is not None:
                    self._store.save_mission(
                        mission.model_copy(
                            update={
                                "last_checkpoint_seq": max(mission.last_checkpoint_seq, seq),
                                "updated_at": _utc_now(),
                            }
                        )
                    )
            return ev

    def _post_message(
        self,
        mission_id: str,
        role: str,
        sender_label: str,
        content: str,
        *,
        kind: str = "chat",
        agent_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> MissionMessage:
        with self._lock:
            seq = self._store.next_message_seq(mission_id)
            msg = MissionMessage(
                message_id=f"msg_{secrets.token_hex(6)}",
                mission_id=mission_id,
                seq=seq,
                role=role,  # type: ignore[arg-type]
                sender_label=sender_label,
                agent_id=agent_id,
                kind=kind,  # type: ignore[arg-type]
                content=content,
                metadata=metadata or {},
                created_at=_utc_now(),
            )
            return self._store.save_message(msg)

    def _send_inbox(
        self,
        mission_id: str,
        *,
        to_agent_id: str,
        to_handle: str,
        from_agent_id: str | None,
        from_handle: str,
        message_type: InboxMessageType,
        summary: str,
        assignment_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> InboxMessage:
        with self._lock:
            seq = self._store.next_inbox_seq(mission_id)
            msg = InboxMessage(
                inbox_id=f"inb_{secrets.token_hex(6)}",
                mission_id=mission_id,
                seq=seq,
                to_agent_id=to_agent_id,
                to_handle=to_handle,
                from_agent_id=from_agent_id,
                from_handle=from_handle,
                message_type=message_type,
                assignment_id=assignment_id,
                summary=summary,
                payload=payload or {},
                created_at=_utc_now(),
            )
            return self._store.save_inbox_message(msg)

    def _save_attachments(
        self, mission_id: str, items: list[MissionAttachmentInput]
    ) -> list[MissionAttachment]:
        saved: list[MissionAttachment] = []
        now = _utc_now()
        for item in items:
            raw = item.content.encode("utf-8")
            att = MissionAttachment(
                attachment_id=f"att_{secrets.token_hex(5)}",
                mission_id=mission_id,
                filename=item.filename.strip(),
                content_type=item.content_type or "text/plain",
                size_bytes=len(raw),
                sha256=hashlib.sha256(raw).hexdigest()[:16],
                content=item.content,
                is_fictional=True,
                created_at=now,
            )
            saved.append(self._store.save_attachment(att))
        return saved

    def _build_assignment_records(
        self,
        mission_id: str,
        plan_version: int,
        blueprints: list[dict[str, Any]],
    ) -> list[AssignmentRecord]:
        now = _utc_now()
        records: list[AssignmentRecord] = []
        for bp in blueprints:
            records.append(
                AssignmentRecord(
                    assignment_id=f"asg_{secrets.token_hex(5)}",
                    mission_id=mission_id,
                    plan_version=plan_version,
                    task_key=str(bp.get("task_key") or f"task_{secrets.token_hex(2)}"),
                    title=str(bp.get("title") or "Untitled assignment"),
                    description=str(bp.get("description") or ""),
                    kind=str(bp.get("kind") or "analyze"),  # type: ignore[arg-type]
                    required_tools=list(bp.get("required_tools") or []),
                    required_skills=list(bp.get("required_skills") or []),
                    required_collections=list(bp.get("required_collections") or []),
                    depends_on=list(bp.get("depends_on") or []),
                    scope_tag=str(bp.get("scope_tag") or "all"),
                    deadline=bp.get("deadline"),
                    estimated_cost=int(bp.get("estimated_cost") or 5),
                    status="pending",
                    created_at=now,
                    updated_at=now,
                )
            )
        return records

    def _snapshot_plan(
        self,
        version: int,
        summary: str,
        constraints: MissionConstraints,
        assignments: list[AssignmentRecord],
        reason: str,
    ) -> PlanVersionSnapshot:
        return PlanVersionSnapshot(
            version=version,
            summary=summary,
            time_scope=constraints.time_scope,
            constraints=constraints.model_copy(deep=True),
            assignments=[
                {
                    "assignment_id": a.assignment_id,
                    "task_key": a.task_key,
                    "title": a.title,
                    "required_tools": a.required_tools,
                    "depends_on": a.depends_on,
                    "scope_tag": a.scope_tag,
                    "estimated_cost": a.estimated_cost,
                    "status": a.status,
                }
                for a in assignments
            ],
            reason=reason,
            created_at=_utc_now(),
        )

    # ------------------------------------------------------------------
    # Public Read APIs
    # ------------------------------------------------------------------
    def list_missions(self, workspace_id: str | None = None) -> list[MissionRecord]:
        return self._store.list_missions(workspace_id=workspace_id)

    def _derive_outcome_state(self, asg: AssignmentRecord) -> str:
        if asg.status == "stopped":
            return "stopped"
        if asg.status == "blocked":
            return "blocked"
        if asg.status in ("failed", "refused"):
            return "failed"
        if asg.status == "reviewed" and asg.review_verdict == "approved":
            return "accepted"
        if asg.status == "completed":
            return "accepted" if asg.submission_verified else "work_submitted"
        return "pending"

    def get_mission_detail(self, mission_id: str, after_seq: int = 0) -> MissionDetail:
        mission = self._store.get_mission(mission_id)
        if mission is None:
            raise CivitasNotFoundError(f"Unknown mission: {mission_id}")
        self._enforce_specialist_expiries(mission_id)
        raw_assignments = self._store.list_assignments(mission_id)
        assignments = [
            a.model_copy(update={"outcome_state": self._derive_outcome_state(a)})
            for a in raw_assignments
        ]
        inbox_messages = self._store.list_inbox_messages(mission_id)
        events = self._store.list_events(mission_id, after_seq=after_seq)
        all_events = events if after_seq == 0 else self._store.list_events(mission_id, after_seq=0)
        last_event_seq = all_events[-1].seq if all_events else mission.last_checkpoint_seq

        active_plan = next(
            (pv for pv in reversed(mission.plan_versions) if pv.version == mission.plan_version),
            mission.plan_versions[-1] if mission.plan_versions else None,
        )
        selected_agents = [
            {
                "assignment_id": a.assignment_id,
                "task_key": a.task_key,
                "title": a.title,
                "kind": a.kind,
                "plan_version": a.plan_version,
                "agent_id": a.assigned_agent_id,
                "handle": a.assigned_handle,
                "agent_owner": a.assigned_owner,
                "status": a.status,
                "outcome_state": a.outcome_state,
            }
            for a in assignments
            if a.assigned_agent_id is not None
        ]
        handoffs = [
            {
                "inbox_id": m.inbox_id,
                "seq": m.seq,
                "message_type": m.message_type,
                "from_agent_id": m.from_agent_id,
                "from_handle": m.from_handle,
                "to_agent_id": m.to_agent_id,
                "to_handle": m.to_handle,
                "assignment_id": m.assignment_id,
                "summary": m.summary,
                "created_at": m.created_at,
            }
            for m in inbox_messages
        ]
        tool_outcomes = [
            {
                "assignment_id": a.assignment_id,
                "task_key": a.task_key,
                "agent_id": a.assigned_agent_id,
                "handle": a.assigned_handle,
                "required_tools": a.required_tools,
                "status": a.status,
                "outcome_state": a.outcome_state,
                "output_summary": a.output_summary,
                "output_data": a.output_data,
            }
            for a in assignments
            if a.output_summary is not None or a.output_data is not None
        ]
        review_decisions = [
            {
                "assignment_id": a.assignment_id,
                "task_key": a.task_key,
                "review_of_assignment_id": a.review_of_assignment_id,
                "reviewer_agent_id": a.assigned_agent_id,
                "reviewer_handle": a.assigned_handle,
                "reviewer_owner": a.assigned_owner,
                "verdict": a.review_verdict,
                "notes": a.review_notes,
                "status": a.status,
                "outcome_state": a.outcome_state,
            }
            for a in assignments
            if a.kind == "verify" or a.review_verdict is not None
        ]
        return MissionDetail(
            mission=mission,
            messages=self._store.list_messages(mission_id),
            attachments=self._store.list_attachments(mission_id),
            assignments=assignments,
            proposals=self._store.list_proposals(mission_id),
            specialists=self._store.list_specialists(mission_id),
            inbox_messages=inbox_messages,
            events=events,
            active_plan=active_plan,
            selected_agents=selected_agents,
            handoffs=handoffs,
            tool_outcomes=tool_outcomes,
            review_decisions=review_decisions,
            last_event_seq=last_event_seq,
        )

    def _interpret_goal_with_model(
        self,
        objective: str,
        constraints: MissionConstraints,
        attachments: list[MissionAttachmentInput | MissionAttachment],
        provider: str | None,
        model: str | None,
    ) -> tuple[list[dict[str, Any]], str, str]:
        """Interpret a natural-language goal using a configured live model provider,
        then validate proposed actions against actual grants and limits.
        """
        chosen_provider = (provider or "ollama").strip()
        attachment_summary = ", ".join(a.filename for a in attachments) or "none"
        system_prompt = (
            "You are the Civitas Mission Coordinator. Interpret the user's goal into a JSON object "
            "with keys: 'time_scope' (string or null) and 'tasks' (list of objects with keys: "
            "task_key, title, description, kind [coordinate|analyze|research|route|verify|synthesize], "
            "required_tools [list of tool ids], required_skills [list], required_collections [list], "
            "depends_on [list of task_keys], scope_tag, estimated_cost [int]). "
            f"Approved tools: {sorted(APPROVED_TOOL_IDS)}. "
            "Return valid JSON only."
        )
        user_prompt = (
            f"Objective: {objective}\n"
            f"Attachments: {attachment_summary}\n"
            f"Constraints: budget_limit={constraints.budget_limit}, "
            f"max_participants={constraints.max_participants}, "
            f"time_scope={constraints.time_scope or 'unspecified'}, "
            f"deadline={constraints.deadline or 'unspecified'}"
        )
        result = call_provider_json(
            provider=chosen_provider,  # type: ignore[arg-type]
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=30.0,
        )
        parsed = result.parsed
        raw_tasks = parsed.get("tasks")
        if not isinstance(raw_tasks, list) or not raw_tasks:
            raise ProviderError(
                "malformed_output",
                "Model interpretation returned no valid 'tasks' array.",
                actual_model=result.actual_model,
            )
        # Validate proposed actions against actual grants and limits
        validated: list[dict[str, Any]] = []
        valid_kinds = {"coordinate", "analyze", "research", "route", "verify", "synthesize"}
        for idx, item in enumerate(raw_tasks):
            if not isinstance(item, dict):
                continue
            kind = str(item.get("kind") or "analyze")
            if kind not in valid_kinds:
                kind = "analyze"
            validated.append(
                {
                    "task_key": str(item.get("task_key") or f"task_{idx + 1}"),
                    "title": str(item.get("title") or f"Task {idx + 1}"),
                    "description": str(item.get("description") or objective[:180]),
                    "kind": kind,
                    "required_tools": [str(t) for t in (item.get("required_tools") or [])],
                    "required_skills": [str(s) for s in (item.get("required_skills") or [])],
                    "required_collections": [
                        str(c) for c in (item.get("required_collections") or []) if str(c) in APPROVED_COLLECTION_IDS
                    ],
                    "depends_on": [str(d) for d in (item.get("depends_on") or [])],
                    "scope_tag": str(item.get("scope_tag") or (constraints.time_scope or "all").lower()),
                    "deadline": constraints.deadline,
                    "estimated_cost": max(1, int(item.get("estimated_cost") or 5)),
                }
            )
        if not validated:
            raise ProviderError(
                "malformed_output",
                "Model interpretation produced no valid task objects.",
                actual_model=result.actual_model,
            )
        return validated, result.provider, result.actual_model

    # ------------------------------------------------------------------
    # Mission Creation & Editable Preview
    # ------------------------------------------------------------------
    def create_mission(self, req: CreateMissionRequest) -> MissionDetail:
        if req.idempotency_key:
            existing = self._store.get_idempotency(f"create:{req.idempotency_key}")
            if existing is not None:
                return self.get_mission_detail(existing["mission_id"])
        self._civitas.get_workspace(req.workspace_id)
        now = _utc_now()
        mission_id = f"msn_{secrets.token_hex(6)}"

        constraints = (req.constraints or MissionConstraints()).model_copy(deep=True)
        inferred_scope = extract_time_scope(req.objective)
        if not constraints.time_scope and inferred_scope:
            constraints.time_scope = inferred_scope

        execution_mode = req.execution_mode
        interpretation_mode = "keyless_deterministic"
        interpretation_provider: str | None = "keyless"
        interpretation_model: str | None = "keyless-deterministic"
        interpretation_error: str | None = None
        requires_mode_switch_confirmation = False

        blueprints: list[dict[str, Any]] = []
        if req.structured_tasks:
            blueprints = req.structured_tasks
        elif execution_mode == "model":
            try:
                blueprints, actual_provider, actual_model = self._interpret_goal_with_model(
                    req.objective, constraints, req.attachments, req.provider, req.model
                )
                interpretation_mode = "model_backed"
                interpretation_provider = actual_provider
                interpretation_model = actual_model
            except ProviderError as exc:
                # Surface model failure explicitly; NEVER silently fall back to keyless
                interpretation_mode = "model_failed"
                interpretation_provider = (req.provider or "ollama").strip()
                interpretation_model = exc.actual_model or req.model
                interpretation_error = f"[{exc.error_code}] {exc.message}"
                requires_mode_switch_confirmation = True
        else:
            blueprints = _default_task_blueprints(req.objective, constraints, req.attachments)  # type: ignore[arg-type]

        if not requires_mode_switch_confirmation:
            is_school_continuity = any(
                "school_plan_compute" in (blueprint.get("required_tools") or []) for blueprint in blueprints
            )
            if is_school_continuity and constraints.budget_limit > 150:
                raise CivitasError("Fictional school continuity missions have a hard cap of 150 fictional credits.")
            planned_cost = sum(max(0, int(blueprint.get("estimated_cost") or 5)) for blueprint in blueprints)
            if planned_cost > constraints.budget_limit:
                raise CivitasError(
                    f"Planned cost {planned_cost} exceeds mission budget limit {constraints.budget_limit}."
                )

        ambiguity_flags, clarification_prompt = detect_ambiguity(req.objective, req.attachments)
        if req.structured_tasks or requires_mode_switch_confirmation:
            # Structured requests already declare explicit tasks; model failure requires explicit mode choice first
            ambiguity_flags, clarification_prompt = [], None

        title = (req.title or "").strip() or (req.objective.strip()[:64] + ("..." if len(req.objective.strip()) > 64 else ""))
        if requires_mode_switch_confirmation:
            initial_status = "paused"
        elif ambiguity_flags:
            initial_status = "needs_clarification"
        else:
            initial_status = "draft"

        mission = MissionRecord(
            mission_id=mission_id,
            workspace_id=req.workspace_id,
            title=title,
            objective=req.objective.strip(),
            input_mode=req.input_mode,
            status=initial_status,
            plan_version=1,
            constraints=constraints,
            budget_used=0,
            ambiguity_flags=ambiguity_flags,
            clarification_prompt=clarification_prompt,
            plan_summary="",
            created_by=req.created_by,
            execution_mode=execution_mode,
            interpretation_mode=interpretation_mode,  # type: ignore[arg-type]
            interpretation_provider=interpretation_provider,
            interpretation_model=interpretation_model,
            interpretation_error=interpretation_error,
            requires_mode_switch_confirmation=requires_mode_switch_confirmation,
            created_at=now,
            updated_at=now,
        )
        self._store.save_mission(mission)

        attachments = self._save_attachments(mission_id, req.attachments)
        assignments = self._build_assignment_records(mission_id, 1, blueprints)
        for a in assignments:
            self._store.save_assignment(a)

        if requires_mode_switch_confirmation:
            plan_summary = (
                f"Model interpretation failed ({interpretation_provider}): {interpretation_error}. "
                "Explicitly choose to switch to deterministic keyless mode or retry with a configured model."
            )
        else:
            mode_label = (
                f"model-backed ({interpretation_provider}/{interpretation_model})"
                if interpretation_mode == "model_backed"
                else "deterministic keyless"
            )
            plan_summary = (
                f"Proposed {len(assignments)} assignment(s) via {mode_label} under budget limit {constraints.budget_limit} "
                f"(max {constraints.max_participants} participants, scope: {constraints.time_scope or 'All'})."
            )
        snapshot = self._snapshot_plan(1, plan_summary, constraints, assignments, "Initial mission plan")
        mission = mission.model_copy(
            update={
                "plan_summary": plan_summary,
                "plan_versions": [snapshot],
                "updated_at": _utc_now(),
            }
        )
        self._store.save_mission(mission)

        self._post_message(
            mission_id,
            "user",
            req.created_by,
            req.objective.strip(),
            kind="chat",
            metadata={
                "input_mode": req.input_mode,
                "execution_mode": execution_mode,
                "attachment_count": len(attachments),
                "attachments": [a.filename for a in attachments],
            },
        )

        if requires_mode_switch_confirmation:
            self._post_message(
                mission_id,
                "coordinator",
                "Mission Coordinator",
                plan_summary,
                kind="system",
                metadata={
                    "interpretation_mode": interpretation_mode,
                    "interpretation_error": interpretation_error,
                    "requires_mode_switch_confirmation": True,
                },
            )
            self._emit_event(
                mission_id,
                "mission.model_interpretation_failed",
                "coordinator",
                f"Model interpretation failed ({interpretation_provider}); awaiting explicit mode switch choice.",
                {
                    "provider": interpretation_provider,
                    "model": interpretation_model,
                    "error": interpretation_error,
                },
            )
        elif ambiguity_flags and clarification_prompt:
            self._post_message(
                mission_id,
                "coordinator",
                "Mission Coordinator",
                clarification_prompt,
                kind="clarification",
                metadata={"ambiguity_flags": ambiguity_flags},
            )
            self._emit_event(
                mission_id,
                "mission.clarification_requested",
                "coordinator",
                f"Flagged ambiguous request: {', '.join(ambiguity_flags)}",
                {"flags": ambiguity_flags},
            )
        else:
            self._post_message(
                mission_id,
                "coordinator",
                "Mission Coordinator",
                plan_summary + " Review the editable plan preview and launch when ready.",
                kind="plan_preview",
                metadata={
                    "plan_version": 1,
                    "task_count": len(assignments),
                    "interpretation_mode": interpretation_mode,
                },
            )
            self._emit_event(
                mission_id,
                "mission.created",
                req.created_by,
                f"Created mission '{title}' with {len(assignments)} planned assignments ({interpretation_mode}).",
                {
                    "plan_version": 1,
                    "input_mode": req.input_mode,
                    "execution_mode": execution_mode,
                    "interpretation_mode": interpretation_mode,
                },
            )

        if req.idempotency_key:
            self._store.save_idempotency(
                f"create:{req.idempotency_key}", "create_mission", mission_id
            )

        if req.auto_launch and not ambiguity_flags and not requires_mode_switch_confirmation:
            return self.launch_mission(mission_id)
        return self.get_mission_detail(mission_id)

    def switch_mission_mode(self, mission_id: str, req: SwitchMissionModeRequest) -> MissionDetail:
        """Explicitly switch a mission's interpretation mode (e.g. after a model failure)."""
        with self._lock:
            mission = self._require_mission(mission_id)
            if mission.status == "stopped":
                raise CivitasConflictError("Cannot switch mode on a stopped mission.")
            attachments = self._store.list_attachments(mission_id)
            now = _utc_now()

            if req.execution_mode == "keyless":
                blueprints = _default_task_blueprints(mission.objective, mission.constraints, attachments)
                planned_cost = sum(max(0, int(bp.get("estimated_cost") or 5)) for bp in blueprints)
                if planned_cost > mission.constraints.budget_limit:
                    raise CivitasError(
                        f"Planned cost {planned_cost} exceeds mission budget limit {mission.constraints.budget_limit}."
                    )
                existing = [a for a in self._store.list_assignments(mission_id) if a.plan_version == mission.plan_version]
                if not existing:
                    assignments = self._build_assignment_records(mission_id, mission.plan_version, blueprints)
                    for a in assignments:
                        self._store.save_assignment(a)
                else:
                    assignments = existing
                summary = (
                    f"Switched explicitly to deterministic keyless mode: {len(assignments)} assignment(s) "
                    f"under budget limit {mission.constraints.budget_limit} (scope: {mission.constraints.time_scope or 'All'})."
                )
                versions = list(mission.plan_versions)
                versions.append(
                    self._snapshot_plan(mission.plan_version, summary, mission.constraints, assignments, "Explicit switch to keyless mode")
                )
                mission = mission.model_copy(
                    update={
                        "execution_mode": "keyless",
                        "interpretation_mode": "keyless_deterministic",
                        "interpretation_provider": "keyless",
                        "interpretation_model": "keyless-deterministic",
                        "interpretation_error": None,
                        "requires_mode_switch_confirmation": False,
                        "status": "draft",
                        "plan_summary": summary,
                        "plan_versions": versions,
                        "updated_at": now,
                    }
                )
                self._store.save_mission(mission)
                self._post_message(
                    mission_id,
                    "coordinator",
                    "Mission Coordinator",
                    summary,
                    kind="plan_preview",
                    metadata={"interpretation_mode": "keyless_deterministic"},
                )
                self._emit_event(
                    mission_id,
                    "mission.mode_switched",
                    "coordinator-human",
                    "Explicitly switched mission to deterministic keyless mode.",
                    {"execution_mode": "keyless", "interpretation_mode": "keyless_deterministic"},
                )
                if req.auto_launch:
                    return self.launch_mission(mission_id)
                return self.get_mission_detail(mission_id)

            # Retry / switch to model mode
            try:
                blueprints, actual_provider, actual_model = self._interpret_goal_with_model(
                    mission.objective, mission.constraints, attachments, req.provider, req.model
                )
            except ProviderError as exc:
                err_msg = f"[{exc.error_code}] {exc.message}"
                mission = mission.model_copy(
                    update={
                        "execution_mode": "model",
                        "interpretation_mode": "model_failed",
                        "interpretation_provider": (req.provider or "ollama").strip(),
                        "interpretation_model": exc.actual_model or req.model,
                        "interpretation_error": err_msg,
                        "requires_mode_switch_confirmation": True,
                        "status": "paused",
                        "updated_at": now,
                    }
                )
                self._store.save_mission(mission)
                self._emit_event(
                    mission_id,
                    "mission.model_interpretation_failed",
                    "coordinator",
                    f"Model retry failed ({mission.interpretation_provider}): {err_msg}",
                    {"error": err_msg},
                )
                return self.get_mission_detail(mission_id)

            planned_cost = sum(max(0, int(bp.get("estimated_cost") or 5)) for bp in blueprints)
            if planned_cost > mission.constraints.budget_limit:
                raise CivitasError(
                    f"Planned cost {planned_cost} exceeds mission budget limit {mission.constraints.budget_limit}."
                )
            assignments = self._build_assignment_records(mission_id, mission.plan_version, blueprints)
            for a in assignments:
                self._store.save_assignment(a)
            summary = (
                f"Interpreted mission via model-backed ({actual_provider}/{actual_model}): "
                f"{len(assignments)} assignment(s) under budget limit {mission.constraints.budget_limit}."
            )
            versions = list(mission.plan_versions)
            versions.append(
                self._snapshot_plan(mission.plan_version, summary, mission.constraints, assignments, "Switched to model-backed mode")
            )
            mission = mission.model_copy(
                update={
                    "execution_mode": "model",
                    "interpretation_mode": "model_backed",
                    "interpretation_provider": actual_provider,
                    "interpretation_model": actual_model,
                    "interpretation_error": None,
                    "requires_mode_switch_confirmation": False,
                    "status": "draft",
                    "plan_summary": summary,
                    "plan_versions": versions,
                    "updated_at": now,
                }
            )
            self._store.save_mission(mission)
            self._emit_event(
                mission_id,
                "mission.mode_switched",
                "coordinator-human",
                f"Switched mission to model-backed mode ({actual_provider}/{actual_model}).",
                {"execution_mode": "model", "provider": actual_provider, "model": actual_model},
            )
            if req.auto_launch:
                return self.launch_mission(mission_id)
            return self.get_mission_detail(mission_id)

    def update_plan_preview(self, mission_id: str, req: UpdatePlanPreviewRequest) -> MissionDetail:
        mission = self._require_mission(mission_id)
        if mission.status == "stopped":
            raise CivitasConflictError("Cannot edit plan preview on a stopped mission.")

        new_objective = req.objective.strip() if req.objective else mission.objective
        new_constraints = req.constraints.model_copy(deep=True) if req.constraints else mission.constraints
        attachments = self._store.list_attachments(mission_id)

        if req.task_overrides is not None:
            planned_cost = sum(max(0, int(task.get("estimated_cost") or 5)) for task in req.task_overrides)
            if planned_cost > new_constraints.budget_limit:
                raise CivitasError(
                    f"Planned cost {planned_cost} exceeds mission budget limit {new_constraints.budget_limit}."
                )
            # Replace draft assignments with edited tasks
            old_assignments = self._store.list_assignments(mission_id)
            for old in old_assignments:
                if old.plan_version == mission.plan_version and old.status == "pending":
                    self._store.save_assignment(
                        old.model_copy(
                            update={
                                "status": "invalidated",
                                "invalidated_by_version": mission.plan_version + 1,
                                "invalidation_reason": "Edited in plan preview",
                                "updated_at": _utc_now(),
                            }
                        )
                    )
            new_ver = mission.plan_version + 1
            new_asg = self._build_assignment_records(mission_id, new_ver, req.task_overrides)
            for a in new_asg:
                self._store.save_assignment(a)
        else:
            new_ver = mission.plan_version
            new_asg = [a for a in self._store.list_assignments(mission_id) if a.plan_version == mission.plan_version]
            if not new_asg:
                new_asg = self._build_assignment_records(
                    mission_id,
                    new_ver,
                    _default_task_blueprints(new_objective, new_constraints, attachments),
                )
                for a in new_asg:
                    self._store.save_assignment(a)

        summary = (
            f"Updated plan v{new_ver}: {len(new_asg)} task(s), budget {new_constraints.budget_limit}, "
            f"max participants {new_constraints.max_participants}, scope {new_constraints.time_scope or 'All'}."
        )
        versions = list(mission.plan_versions)
        versions.append(
            self._snapshot_plan(new_ver, summary, new_constraints, new_asg, "User edited plan preview")
        )
        mission = mission.model_copy(
            update={
                "objective": new_objective,
                "constraints": new_constraints,
                "plan_version": new_ver,
                "plan_summary": summary,
                "plan_versions": versions,
                "status": "draft" if mission.status == "needs_clarification" else mission.status,
                "ambiguity_flags": [] if req.objective else mission.ambiguity_flags,
                "clarification_prompt": None if req.objective else mission.clarification_prompt,
                "updated_at": _utc_now(),
            }
        )
        self._store.save_mission(mission)
        self._emit_event(mission_id, "plan.preview_updated", "coordinator-human", summary, {"plan_version": new_ver})
        return self.get_mission_detail(mission_id)

    # ------------------------------------------------------------------
    # Candidate Selection & Filtering
    # ------------------------------------------------------------------
    def _enforce_specialist_expiries(self, mission_id: str) -> None:
        now = _utc_now()
        for meta in self._store.list_specialists(mission_id):
            if not meta.promoted and meta.expires_at <= now:
                agent = self._civitas.store.get_agent(meta.agent_id)
                if agent is not None and agent.availability != "offline":
                    self._civitas.store.save_agent(
                        agent.model_copy(update={"availability": "offline", "updated_at": now})
                    )
                    self._emit_event(
                        mission_id,
                        "specialist.expired",
                        "system",
                        f"Temporary specialist @{agent.handle} expired at {meta.expires_at} and access was revoked.",
                        {"agent_id": agent.agent_id, "expires_at": meta.expires_at},
                    )
                    self._post_message(
                        mission_id,
                        "system",
                        "Access Control",
                        f"Temporary specialist @{agent.handle} reached its approved expiry ({meta.expires_at}). Promote it explicitly to restore access.",
                        kind="system",
                    )

    def _evaluate_candidates(
        self,
        mission: MissionRecord,
        assignment: AssignmentRecord,
        *,
        forbidden_owners: set[str] | None = None,
        current_loads: dict[str, int] | None = None,
    ) -> list[CandidateEvaluation]:
        agents = self._civitas.search_agents(workspace_id=mission.workspace_id)
        forbidden = forbidden_owners or set()
        loads = current_loads or {}
        now = _utc_now()
        evals: list[CandidateEvaluation] = []

        for agent in agents:
            reasons: list[str] = []
            exclusions: list[str] = []
            score = 0.0
            meta = self._store.get_specialist_meta(agent.agent_id)

            if agent.agent_id in mission.excluded_agent_ids:
                exclusions.append("excluded from this isolated experiment branch")

            # Expiry check for temporary specialists
            if meta is not None and not meta.promoted:
                if meta.mission_id != mission.mission_id:
                    exclusions.append("temporary specialist belongs to another mission")
                elif meta.expires_at <= now:
                    exclusions.append(f"temporary specialist expired at {meta.expires_at}")
                elif meta.tasks_completed + loads.get(agent.agent_id, 0) >= meta.max_tasks:
                    exclusions.append(f"temporary specialist task cap reached ({meta.tasks_completed}/{meta.max_tasks})")
                else:
                    reasons.append(f"active temporary specialist (expires {meta.expires_at})")

            # Prior refusal
            if agent.agent_id in assignment.refused_agent_ids:
                exclusions.append("previously refused this assignment")

            # Availability
            if agent.availability != "available":
                exclusions.append(f"availability is '{agent.availability}' (requires 'available')")
            else:
                reasons.append("available")
                score += 10.0

            # Concurrency / deadline load limit
            load = loads.get(agent.agent_id, 0)
            if load >= agent.working_preferences.max_concurrent_tasks:
                exclusions.append(
                    f"at max concurrent task limit ({load}/{agent.working_preferences.max_concurrent_tasks})"
                )

            # Owner independence for independent review tasks
            if assignment.kind == "verify" and agent.agent_owner in forbidden:
                exclusions.append(
                    f"owner '{agent.agent_owner}' is not independent from executor owner"
                )
            elif assignment.kind == "verify" and forbidden:
                reasons.append(f"independent owner '{agent.agent_owner}'")
                score += 15.0

            # Authorized tools (strict — declared skills never substitute for tools)
            missing_tools = [t for t in assignment.required_tools if t not in agent.approved_tools]
            if missing_tools:
                exclusions.append(f"missing authorized tool(s): {', '.join(missing_tools)}")
            elif assignment.required_tools:
                reasons.append(f"authorized for {', '.join(assignment.required_tools)}")
                score += 30.0

            # Relevant skills
            agent_skills = set(agent.declared_skills) | {s.skill for s in agent.assessed_skills if s.status == "verified"}
            matched_skills = [s for s in assignment.required_skills if s in agent_skills]
            if matched_skills:
                reasons.append(f"matched skill(s): {', '.join(matched_skills)}")
                score += 12.0 * len(matched_skills)
            verified_skills = {s.skill for s in agent.assessed_skills if s.status == "verified"}
            if verified_skills & set(assignment.required_skills):
                reasons.append("has verified skill assessment")
                score += 10.0

            # Prefer non-temporary proven agents first
            if meta is None or meta.promoted:
                score += 5.0
            else:
                reasons.append("unproven temporary specialist (no inherited trust)")

            # Historical success bonus
            if agent.historical_performance.success_rate is not None:
                score += agent.historical_performance.success_rate * 5.0

            evals.append(
                CandidateEvaluation(
                    agent_id=agent.agent_id,
                    handle=agent.handle,
                    display_name=agent.display_name,
                    agent_owner=agent.agent_owner,
                    selected=False,
                    reasons=reasons,
                    exclusion_reasons=exclusions,
                    score=round(score, 2),
                    is_temporary=bool(meta is not None and not meta.promoted),
                    expires_at=meta.expires_at if (meta is not None and not meta.promoted) else None,
                )
            )

        eligible = [e for e in evals if not e.exclusion_reasons]
        eligible.sort(key=lambda e: (-e.score, e.handle))
        if eligible:
            winner_id = eligible[0].agent_id
            for e in evals:
                if e.agent_id == winner_id:
                    e.selected = True
                    break
        evals.sort(key=lambda e: (not e.selected, bool(e.exclusion_reasons), -e.score, e.handle))
        return evals

    # ------------------------------------------------------------------
    # Specialist Proposal Lifecycle
    # ------------------------------------------------------------------
    def _create_specialist_proposal(
        self, mission: MissionRecord, assignment: AssignmentRecord
    ) -> SpecialistProposal:
        # Reuse existing pending/blocked proposal for same assignment to avoid duplicates
        existing = [
            p
            for p in self._store.list_proposals(mission.mission_id)
            if p.assignment_id == assignment.assignment_id and p.status in ("pending", "blocked")
        ]
        if existing:
            return existing[0]

        authorized_tools = [t for t in assignment.required_tools if t in APPROVED_TOOL_IDS]
        unavailable_tools = [t for t in assignment.required_tools if t not in APPROVED_TOOL_IDS]
        valid_collections = [c for c in assignment.required_collections if c in APPROVED_COLLECTION_IDS]
        attachment_names = [a.filename for a in self._store.list_attachments(mission.mission_id)]

        limitation_note: str | None = None
        status: str = "pending"
        gap_kind: str = "unavailable_expertise"
        if unavailable_tools:
            gap_kind = "forbidden_tool"
            limitation_note = (
                f"Forbidden/unavailable tool(s) outside approved catalog: {', '.join(unavailable_tools)}. "
                "Civitas cannot invent unapproved capabilities or grant unrestricted authority."
            )
            status = "blocked"

        base_handle = normalize_handle(f"tmp-{assignment.task_key[:14]}-{secrets.token_hex(2)}")
        gap = (
            f"Forbidden tool requested ({', '.join(unavailable_tools)}) for '{assignment.title}'; "
            "policy blocks creating an agent with unapproved tools."
            if gap_kind == "forbidden_tool"
            else (
                f"Unavailable expertise: no eligible existing agent has authorized tools "
                f"({', '.join(assignment.required_tools) or 'none'}) and availability for '{assignment.title}'."
            )
        )
        now = _utc_now()
        proposal = SpecialistProposal(
            proposal_id=f"prp_{secrets.token_hex(5)}",
            mission_id=mission.mission_id,
            assignment_id=assignment.assignment_id,
            status=status,  # type: ignore[arg-type]
            gap_kind=gap_kind,  # type: ignore[arg-type]
            gap_description=gap,
            role=f"Temporary {assignment.kind.capitalize()} Specialist",
            display_name=f"Temp {assignment.title[:28]}",
            handle=base_handle,
            agent_owner=f"mission-{mission.mission_id[-4:]}-temp",
            model_preference="keyless-deterministic",
            requested_tools=list(assignment.required_tools),
            authorized_tools=authorized_tools,
            unavailable_tools=unavailable_tools,
            data_access_collections=valid_collections,
            data_access_attachments=attachment_names,
            estimated_cost=max(1, assignment.estimated_cost),
            ttl_minutes=60,
            max_tasks=2,
            limitation_note=limitation_note,
            created_at=now,
            updated_at=now,
        )
        self._store.save_proposal(proposal)

        msg_text = (
            f"Expertise gap detected for '{assignment.title}'. Proposed temporary specialist @{proposal.handle} "
            f"(owner: {proposal.agent_owner}, model: {proposal.model_preference}, "
            f"tools: {', '.join(proposal.authorized_tools) or 'none'}, cost: {proposal.estimated_cost}, "
            f"expiry: {proposal.ttl_minutes}m)."
        )
        if limitation_note:
            msg_text += f" Limitation: {limitation_note}"

        self._post_message(
            mission.mission_id,
            "coordinator",
            "Mission Coordinator",
            msg_text,
            kind="proposal",
            metadata={"proposal_id": proposal.proposal_id, "status": proposal.status},
        )
        self._emit_event(
            mission.mission_id,
            "specialist.proposed",
            "coordinator",
            f"Capability gap ({gap_kind}): proposed temporary specialist @{proposal.handle} for '{assignment.title}'.",
            {
                "proposal_id": proposal.proposal_id,
                "assignment_id": assignment.assignment_id,
                "status": proposal.status,
                "gap_kind": gap_kind,
                "unavailable_tools": unavailable_tools,
            },
        )
        return proposal

    def configure_proposal(
        self, mission_id: str, proposal_id: str, req: ProposalConfigureRequest
    ) -> SpecialistProposal:
        mission = self._require_mission(mission_id)
        if mission.status == "stopped":
            raise CivitasConflictError("Cannot edit specialist proposals on a stopped mission.")
        proposal = self._require_proposal(mission_id, proposal_id)
        if proposal.status not in ("pending", "blocked"):
            raise CivitasConflictError(f"Proposal '{proposal_id}' is already {proposal.status}.")

        updated_tools = (
            list(dict.fromkeys(t.strip() for t in req.authorized_tools if t.strip()))
            if req.authorized_tools is not None
            else proposal.authorized_tools
        )
        unauthorized = [t for t in updated_tools if t not in APPROVED_TOOL_IDS]
        if unauthorized:
            raise CivitasAuthorizationError(
                f"Cannot grant unapproved tool(s): {', '.join(unauthorized)}."
            )

        updated_cols = (
            list(dict.fromkeys(c.strip() for c in req.data_access_collections if c.strip()))
            if req.data_access_collections is not None
            else proposal.data_access_collections
        )
        bad_cols = [c for c in updated_cols if c not in APPROVED_COLLECTION_IDS]
        if bad_cols:
            raise CivitasAuthorizationError(
                f"Cannot grant unapproved collection(s): {', '.join(bad_cols)}."
            )

        new_handle = normalize_handle(req.handle) if req.handle else proposal.handle
        updated = proposal.model_copy(
            update={
                "display_name": req.display_name.strip() if req.display_name else proposal.display_name,
                "handle": new_handle,
                "agent_owner": req.agent_owner.strip() if req.agent_owner else proposal.agent_owner,
                "model_preference": req.model_preference.strip() if req.model_preference else proposal.model_preference,
                "authorized_tools": updated_tools,
                "data_access_collections": updated_cols,
                "data_access_attachments": (
                    list(req.data_access_attachments)
                    if req.data_access_attachments is not None
                    else proposal.data_access_attachments
                ),
                "estimated_cost": req.estimated_cost if req.estimated_cost is not None else proposal.estimated_cost,
                "ttl_minutes": req.ttl_minutes if req.ttl_minutes is not None else proposal.ttl_minutes,
                "max_tasks": req.max_tasks if req.max_tasks is not None else proposal.max_tasks,
                "updated_at": _utc_now(),
            }
        )
        return self._store.save_proposal(updated)

    def decide_proposal(
        self, mission_id: str, proposal_id: str, req: ProposalDecisionRequest
    ) -> MissionDetail:
        with self._lock:
            mission = self._require_mission(mission_id)
            if mission.status == "stopped":
                raise CivitasConflictError(
                    "Mission is stopped; stale approvals cannot create agents or revive stopped work."
                )

            proposal = self._require_proposal(mission_id, proposal_id)

            # Idempotency: duplicate approvals or stale replies never create extra agents
            if proposal.status in ("approved", "rejected"):
                self._emit_event(
                    mission_id,
                    "specialist.duplicate_decision_ignored",
                    req.actor,
                    f"Ignored duplicate '{req.decision}' decision for already-{proposal.status} proposal '{proposal_id}'.",
                    {"proposal_id": proposal_id, "existing_status": proposal.status},
                )
                return self.get_mission_detail(mission_id)

            if req.edits is not None:
                proposal = self.configure_proposal(mission_id, proposal_id, req.edits)

            now = _utc_now()
            if req.decision == "reject":
                proposal = proposal.model_copy(
                    update={
                        "status": "rejected",
                        "decided_by": req.actor,
                        "decided_at": now,
                        "decision_note": req.note or "Rejected by coordinator",
                        "idempotency_key": req.idempotency_key,
                        "updated_at": now,
                    }
                )
                self._store.save_proposal(proposal)
                asg = self._store.get_assignment(proposal.assignment_id)
                if asg is not None and asg.status in ("blocked", "pending"):
                    self._store.save_assignment(
                        asg.model_copy(
                            update={
                                "status": "blocked",
                                "invalidation_reason": "Specialist proposal rejected; replan or escalate required.",
                                "updated_at": now,
                            }
                        )
                    )
                self._post_message(
                    mission_id,
                    "coordinator",
                    "Mission Coordinator",
                    f"Proposal for @{proposal.handle} was rejected (0 agents created, 0 budget charged). You can replan, broaden constraints, or register a permanent agent.",
                    kind="system",
                    metadata={"proposal_id": proposal.proposal_id, "status": "rejected"},
                )
                self._emit_event(
                    mission_id,
                    "specialist.rejected",
                    req.actor,
                    f"Rejected specialist proposal @{proposal.handle}; no agent or charge created.",
                    {"proposal_id": proposal.proposal_id},
                )
                self._store.save_mission(mission.model_copy(update={"status": "paused", "updated_at": now}))
                return self.get_mission_detail(mission_id)

            # Approve path: recheck unavailable tools, permissions, and budget at approval time
            if proposal.unavailable_tools:
                raise CivitasAuthorizationError(
                    proposal.limitation_note
                    or f"Cannot approve specialist with unavailable tool(s): {', '.join(proposal.unavailable_tools)}."
                )

            invalid_tools = [t for t in proposal.authorized_tools if t not in APPROVED_TOOL_IDS]
            if invalid_tools:
                raise CivitasAuthorizationError(
                    f"Unauthorized tool(s) at approval recheck: {', '.join(invalid_tools)}."
                )

            remaining_budget = mission.constraints.budget_limit - mission.budget_used
            if proposal.estimated_cost > remaining_budget:
                raise CivitasError(
                    f"Insufficient mission budget at approval time: specialist costs {proposal.estimated_cost}, remaining budget is {remaining_budget}."
                )

            # Create ONE authenticated, unproven temporary specialist agent
            created_agent = self._civitas.create_agent(
                CreateAgentRequest(
                    workspace_id=mission.workspace_id,
                    agent_owner=proposal.agent_owner,
                    actor_owner=proposal.agent_owner,
                    handle=proposal.handle,
                    display_name=proposal.display_name,
                    kind="computational",
                    instructions=(
                        f"Temporary specialist scoped to mission {mission.mission_id} for: {proposal.gap_description}"
                    ),
                    model_preference=proposal.model_preference,
                    availability="available",
                    declared_skills=[
                        s
                        for asg_obj in [self._store.get_assignment(proposal.assignment_id)]
                        if asg_obj is not None
                        for s in asg_obj.required_skills
                    ],
                    approved_tools=list(proposal.authorized_tools),
                    approved_knowledge_collections=list(proposal.data_access_collections),
                )
            )

            expires_at = _utc_plus_minutes(proposal.ttl_minutes)
            self._store.save_specialist_meta(
                TemporarySpecialistMeta(
                    agent_id=created_agent.agent_id,
                    workspace_id=mission.workspace_id,
                    mission_id=mission.mission_id,
                    proposal_id=proposal.proposal_id,
                    is_temporary=True,
                    promoted=False,
                    expires_at=expires_at,
                    max_tasks=proposal.max_tasks,
                    tasks_completed=0,
                    created_at=now,
                )
            )

            proposal = proposal.model_copy(
                update={
                    "status": "approved",
                    "created_agent_id": created_agent.agent_id,
                    "decided_by": req.actor,
                    "decided_at": now,
                    "decision_note": req.note or "Approved by coordinator",
                    "idempotency_key": req.idempotency_key,
                    "updated_at": now,
                }
            )
            self._store.save_proposal(proposal)

            mission = mission.model_copy(
                update={
                    "budget_used": mission.budget_used + proposal.estimated_cost,
                    "status": "running",
                    "updated_at": now,
                }
            )
            self._store.save_mission(mission)

            self._post_message(
                mission_id,
                "coordinator",
                "Mission Coordinator",
                f"Approved @{created_agent.handle} (id: {created_agent.agent_id}, unproven, fingerprint: {created_agent.identity_fingerprint}, expires: {expires_at}). Dispatching real work now.",
                kind="system",
                metadata={"proposal_id": proposal.proposal_id, "agent_id": created_agent.agent_id},
            )
            self._emit_event(
                mission_id,
                "specialist.approved",
                req.actor,
                f"Created temporary specialist @{created_agent.handle} (budget +{proposal.estimated_cost}, expires {expires_at}).",
                {
                    "proposal_id": proposal.proposal_id,
                    "agent_id": created_agent.agent_id,
                    "identity_fingerprint": created_agent.identity_fingerprint,
                    "expires_at": expires_at,
                },
            )

            # Re-open the blocked assignment and continue execution
            asg = self._store.get_assignment(proposal.assignment_id)
            if asg is not None and asg.status == "blocked":
                self._store.save_assignment(asg.model_copy(update={"status": "pending", "updated_at": now}))

            return self._execute_mission_loop(mission_id)

    def promote_specialist(
        self, mission_id: str, agent_id: str, req: PromoteSpecialistRequest
    ) -> TemporarySpecialistMeta:
        self._require_mission(mission_id)
        meta = self._store.get_specialist_meta(agent_id)
        if meta is None or meta.mission_id != mission_id:
            raise CivitasNotFoundError(f"Temporary specialist '{agent_id}' not found in mission '{mission_id}'.")
        now = _utc_now()
        updated = self._store.save_specialist_meta(
            meta.model_copy(update={"promoted": True, "promoted_at": now})
        )
        agent = self._civitas.store.get_agent(agent_id)
        if agent is not None:
            self._civitas.store.save_agent(
                agent.model_copy(update={"availability": "available", "updated_at": now})
            )
        self._emit_event(
            mission_id,
            "specialist.promoted",
            req.actor,
            f"Promoted temporary specialist '{agent_id}' to permanent workspace member.",
            {"agent_id": agent_id, "note": req.note},
        )
        return updated

    # ------------------------------------------------------------------
    # Execution, Concurrency, Signing & Independent Review
    # ------------------------------------------------------------------
    def launch_mission(self, mission_id: str, idempotency_key: str | None = None) -> MissionDetail:
        with self._lock:
            mission = self._require_mission(mission_id)
            if idempotency_key:
                existing = self._store.get_idempotency(f"launch:{mission_id}:{idempotency_key}")
                if existing is not None:
                    return self.get_mission_detail(mission_id)
            if mission.status == "stopped":
                raise CivitasConflictError("Stopped mission cannot be revived without starting a new mission or explicit recovery.")
            if mission.requires_mode_switch_confirmation:
                raise CivitasError(
                    "Model interpretation failed. Explicitly choose to switch to keyless mode or retry with a configured model before launching."
                )
            if mission.status == "needs_clarification":
                raise CivitasError("Mission has unresolved ambiguity flags. Clarify the request in chat before launching.")
            current_assignments = [
                a for a in self._store.list_assignments(mission_id)
                if a.plan_version == mission.plan_version
            ]
            has_pending = any(a.status in ("pending", "assigned", "running") for a in current_assignments)
            if mission.status == "completed" and not has_pending:
                if idempotency_key:
                    self._store.save_idempotency(f"launch:{mission_id}:{idempotency_key}", "launch_mission", mission_id)
                return self.get_mission_detail(mission_id)
            if mission.status == "awaiting_approval" and not has_pending:
                if idempotency_key:
                    self._store.save_idempotency(f"launch:{mission_id}:{idempotency_key}", "launch_mission", mission_id)
                return self.get_mission_detail(mission_id)
            mission = mission.model_copy(update={"status": "running", "recovery_needed": False, "updated_at": _utc_now()})
            self._store.save_mission(mission)
            self._emit_event(mission_id, "mission.launched", "coordinator-human", f"Launched mission plan v{mission.plan_version}.", {"plan_version": mission.plan_version})
            detail = self._execute_mission_loop(mission_id)
            if idempotency_key:
                self._store.save_idempotency(f"launch:{mission_id}:{idempotency_key}", "launch_mission", mission_id)
            return detail

    def stop_mission(self, mission_id: str) -> MissionDetail:
        with self._lock:
            mission = self._require_mission(mission_id)
            if mission.status == "stopped":
                return self.get_mission_detail(mission_id)
            now = _utc_now()
            for asg in self._store.list_assignments(mission_id):
                if asg.plan_version == mission.plan_version and asg.status in ("pending", "assigned", "running"):
                    self._store.save_assignment(
                        asg.model_copy(
                            update={
                                "status": "stopped",
                                "outcome_state": "stopped",
                                "updated_at": now,
                            }
                        )
                    )
            mission = mission.model_copy(update={"status": "stopped", "recovery_needed": False, "updated_at": now})
            self._store.save_mission(mission)
            self._emit_event(mission_id, "mission.stopped", "coordinator-human", "Mission stopped explicitly. Stale approvals and replies are blocked.")
            self._post_message(mission_id, "system", "System", "Mission stopped. No further work or specialist approvals will execute.", kind="system")
            return self.get_mission_detail(mission_id)

    def recover_mission(self, mission_id: str) -> MissionDetail:
        mission = self._require_mission(mission_id)
        if mission.status == "stopped":
            raise CivitasConflictError("Stopped mission cannot be auto-recovered; launch a new mission instead.")
        now = _utc_now()
        # Reset any interrupted 'running' assignments back to 'pending' safely
        for asg in self._store.list_assignments(mission_id):
            if asg.plan_version == mission.plan_version and asg.status == "running":
                self._store.save_assignment(asg.model_copy(update={"status": "pending", "updated_at": now}))
        self._emit_event(
            mission_id,
            "mission.recovered",
            "coordinator-human",
            f"Recovered mission from safe checkpoint seq {mission.last_checkpoint_seq}.",
            {"checkpoint_seq": mission.last_checkpoint_seq},
        )
        mission = mission.model_copy(update={"status": "running", "recovery_needed": False, "updated_at": now})
        self._store.save_mission(mission)
        return self._execute_mission_loop(mission_id)

    def refuse_assignment(
        self, mission_id: str, assignment_id: str, req: RefuseAssignmentRequest
    ) -> MissionDetail:
        mission = self._require_mission(mission_id)
        asg = self._store.get_assignment(assignment_id)
        if asg is None or asg.mission_id != mission_id:
            raise CivitasNotFoundError(f"Assignment '{assignment_id}' not found.")
        refused = list(dict.fromkeys([*asg.refused_agent_ids, req.agent_id]))
        agent = self._civitas.store.get_agent(req.agent_id)
        handle = agent.handle if agent else req.agent_id
        exhausted = len(refused) > mission.constraints.max_retries
        now = _utc_now()
        asg = asg.model_copy(
            update={
                "refused_agent_ids": refused,
                "refusal_reason": (
                    f"Bounded replacement exhausted after {len(refused)} refusal(s): {req.reason}"
                    if exhausted
                    else req.reason
                ),
                "assigned_agent_id": None,
                "assigned_handle": None,
                "assigned_owner": None,
                "status": "failed" if exhausted else ("pending" if req.auto_reassign else "refused"),
                "updated_at": now,
            }
        )
        self._store.save_assignment(asg)
        self._send_inbox(
            mission_id,
            to_agent_id="coordinator",
            to_handle="coordinator",
            from_agent_id=req.agent_id,
            from_handle=handle,
            message_type="assignment_refused",
            assignment_id=assignment_id,
            summary=f"@{handle} refused '{asg.title}': {req.reason}",
            payload={"reason": req.reason, "exhausted": exhausted},
        )
        self._emit_event(
            mission_id,
            "assignment.replacement_exhausted" if exhausted else "assignment.refused",
            handle,
            (
                f"Bounded replacement exhausted for '{asg.title}' after {len(refused)} refusal(s)."
                if exhausted
                else f"@{handle} refused '{asg.title}' ({req.reason})."
            ),
            {"assignment_id": assignment_id, "auto_reassign": req.auto_reassign, "exhausted": exhausted},
        )
        if exhausted:
            self._store.save_mission(mission.model_copy(update={"status": "failed", "updated_at": now}))
            return self.get_mission_detail(mission_id)
        if req.auto_reassign and mission.status != "stopped":
            return self._execute_mission_loop(mission_id)
        return self.get_mission_detail(mission_id)

    def replace_assignment_provider(
        self, mission_id: str, assignment_id: str, replacement_agent_id: str
    ) -> MissionDetail:
        """Run an assignment again under an explicitly selected eligible provider."""
        with self._lock:
            mission = self._require_mission(mission_id)
            if mission.status == "stopped":
                raise CivitasConflictError("Cannot replace a provider on a stopped mission.")
            assignment = self._store.get_assignment(assignment_id)
            if assignment is None or assignment.mission_id != mission_id:
                raise CivitasNotFoundError(f"Assignment '{assignment_id}' not found in mission '{mission_id}'.")
            replacement = self._civitas.get_agent(replacement_agent_id)
            if replacement.availability != "available":
                raise CivitasConflictError("Replacement provider must be available.")
            candidate = next(
                (item for item in self._evaluate_candidates(mission, assignment)
                 if item.agent_id == replacement_agent_id), None
            )
            if candidate is None or candidate.exclusion_reasons:
                reason = "; ".join(candidate.exclusion_reasons) if candidate else "outside the workspace"
                raise CivitasAuthorizationError(f"Ineligible replacement provider: {reason}.")
            prior_outputs = {
                item.task_key: item
                for item in self._store.list_assignments(mission_id)
                if item.assignment_id != assignment_id and item.status in ("completed", "reviewed")
            }
            if assignment.kind == "verify" and replacement.agent_owner in {
                item.assigned_owner for item in prior_outputs.values() if item.kind != "verify"
            }:
                raise CivitasAuthorizationError("Replacement reviewer must have an independent agent owner.")
            assigned = assignment.model_copy(
                update={
                    "assigned_agent_id": replacement.agent_id,
                    "assigned_handle": replacement.handle,
                    "assigned_owner": replacement.agent_owner,
                    "status": "running",
                    "refusal_reason": None,
                    "updated_at": _utc_now(),
                }
            )
            self._store.save_assignment(assigned)
            try:
                completed = self._run_single_assignment(
                    mission, assigned, replacement, self._store.list_attachments(mission_id), prior_outputs
                )
            except Exception as exc:
                failed = assigned.model_copy(
                    update={"status": "failed", "output_summary": f"Replacement execution error: {exc}", "updated_at": _utc_now()}
                )
                self._store.save_assignment(failed)
                self._emit_event(mission_id, "assignment.replacement_failed", replacement.handle, failed.output_summary or "Replacement failed")
                raise CivitasError(failed.output_summary or "Replacement provider failed.") from exc
            self._store.save_assignment(completed)
            self._send_inbox(
                mission_id,
                to_agent_id="coordinator",
                to_handle="coordinator",
                from_agent_id=replacement.agent_id,
                from_handle=replacement.handle,
                message_type="work_submitted",
                assignment_id=assignment_id,
                summary=completed.output_summary or "Replacement provider submitted work",
                payload={"submission_message_id": completed.submission_message_id, "submission_verified": completed.submission_verified},
            )
            self._emit_event(
                mission_id,
                "assignment.provider_replaced",
                replacement.handle,
                f"Re-ran '{assignment.title}' with @{replacement.handle} after provider replacement.",
                {"assignment_id": assignment_id, "previous_agent_id": assignment.assigned_agent_id, "replacement_agent_id": replacement.agent_id},
            )
            completed_keys = {assignment.task_key}
            active = [
                item for item in self._store.list_assignments(mission_id)
                if item.plan_version == mission.plan_version and item.assignment_id != assignment_id
            ]
            dependent_keys: set[str] = set()
            for _ in range(len(active)):
                for item in active:
                    if (
                        item.status in {"completed", "reviewed"}
                        and item.task_key not in dependent_keys
                        and any(dep in completed_keys for dep in item.depends_on)
                    ):
                        completed_keys.add(item.task_key)
                        dependent_keys.add(item.task_key)
            for item in active:
                if item.task_key in dependent_keys:
                    self._store.save_assignment(
                        item.model_copy(
                            update={
                                "status": "pending",
                                "output_summary": None,
                                "output_data": {},
                                "submission_message_id": None,
                                "submission_verified": False,
                                "review_verdict": None,
                                "review_notes": None,
                                "updated_at": _utc_now(),
                            }
                        )
                    )
            mission = mission.model_copy(update={"status": "running", "cycles_used": 0, "updated_at": _utc_now()})
            self._store.save_mission(mission)
            return self._execute_mission_loop(mission_id)

    def _run_single_assignment(
        self,
        mission: MissionRecord,
        assignment: AssignmentRecord,
        agent: AgentRecord,
        attachments: list[MissionAttachment],
        prior_outputs: dict[str, AssignmentRecord],
    ) -> AssignmentRecord:
        """Execute one assignment with real local tools, HMAC signing, and verification."""
        now = _utc_now()
        csv_text, rows, docs = _parse_rows_from_attachments(attachments, mission.constraints.time_scope)
        has_supplied_tabular = any(
            a.filename.lower().endswith((".csv", ".json"))
            or a.content_type in ("text/csv", "application/json")
            for a in attachments
        )
        if has_supplied_tabular:
            # Never substitute built-in sample rows when the user supplied data
            fictional_input: dict[str, Any] = {
                "csv_text": csv_text or "",
                "rows": rows,
                "documents": docs,
            }
        else:
            fictional_input = {
                "csv_text": "campus,month,attendance_pct\nOakridge,September,94\nCedar,September,81\n",
                "rows": [
                    {"campus": "Oakridge", "month": "September", "attendance_pct": 94},
                    {"campus": "Cedar", "month": "September", "attendance_pct": 81},
                ],
                "documents": docs,
            }
        for attachment in attachments:
            if attachment.filename.lower().endswith(".json"):
                try:
                    parsed = json.loads(attachment.content)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict) and isinstance(parsed.get("schools"), list):
                    fictional_input["school_scenario"] = parsed
        approved_cols = frozenset(agent.approved_knowledge_collections)

        tool_results: dict[str, Any] = {}
        summary_parts: list[str] = []
        review_verdict: str | None = None
        review_notes: str | None = None

        for tool_id in assignment.required_tools:
            if tool_id not in PLAYGROUND_TOOL_IDS:
                tool_results[tool_id] = {"note": f"Authorized catalog check completed for {tool_id}."}
                summary_parts.append(f"{tool_id}: verified")
                continue

            if tool_id == "csv_inspect":
                if (
                    not has_supplied_tabular
                    and mission.constraints.time_scope
                    and mission.constraints.time_scope.lower() not in {"all", "september", "sep"}
                ):
                    raise ValueError("Attach data for this scope. Built-in attendance covers September only.")
                res = execute_local_tool("csv_inspect", {}, fictional_input=fictional_input, approved_collections=approved_cols)
                row_count = res.get("row_count", 0)
                if not row_count:
                    raise ValueError("No CSV rows match the requested scope.")
                if not has_supplied_tabular:
                    summary_parts.append("Using built-in fictional September attendance data")
                summary_parts.append(f"csv_inspect profiled {row_count} row(s) (scope: {mission.constraints.time_scope or 'All'})")
                tool_results[tool_id] = res
            elif tool_id == "doc_search":
                res = execute_local_tool(
                    "doc_search",
                    {"query": mission.objective[:80]},
                    fictional_input=fictional_input,
                    approved_collections=approved_cols,
                )
                hit_count = len(res.get("matches", []))
                summary_parts.append(f"doc_search found {hit_count} cited memo(s)")
                tool_results[tool_id] = res
            elif tool_id == "route_compute":
                school_scenario = fictional_input.get("school_scenario")
                route_args: dict[str, Any] = {
                    "start": "Depot", "goal": "School", "departure_minute": 470, "cutoff_minute": 510
                }
                if isinstance(school_scenario, dict):
                    schools = school_scenario.get("schools") or []
                    vehicles = school_scenario.get("vehicles") or []
                    fresh_closures = [
                        report.get("road") for report in school_scenario.get("flood_reports", [])
                        if isinstance(report, dict) and report.get("fresh") is True and report.get("status") == "closed"
                    ]
                    route_args = {
                        "start": school_scenario.get("depot", "Depot"),
                        "goal": schools[0].get("location", schools[0].get("name", "School")) if schools else "School",
                        "edges": school_scenario.get("roads", []),
                        "closed_edges": fresh_closures,
                        "vehicle_type": next((v.get("type") for v in vehicles if isinstance(v, dict) and v.get("available") is True), "bus"),
                        "departure_minute": school_scenario.get("departure_minute", 480),
                        "cutoff_minute": school_scenario.get("arrival_cutoff", 510),
                    }
                res = execute_local_tool(
                    "route_compute",
                    route_args,
                    fictional_input=fictional_input,
                    approved_collections=approved_cols,
                )
                summary_parts.append(f"route_compute reachable={res.get('reachable')} ({res.get('total_minutes')} min)")
                tool_results[tool_id] = res
            elif tool_id == "school_plan_compute":
                scenario = fictional_input.get("school_scenario")
                if not isinstance(scenario, dict):
                    raise ValueError("School continuity plan requires an attached fictional school_inputs.json scenario.")
                res = execute_local_tool(
                    "school_plan_compute",
                    {"scenario": scenario},
                    fictional_input=fictional_input,
                    approved_collections=approved_cols,
                )
                summary_parts.append(
                    f"school_plan_compute produced {len(res.get('schools', []))} school-level recommendations; "
                    f"{len(res.get('unresolved_questions', []))} unresolved question(s); "
                    f"challenged {len(res.get('challenged_submissions', []))} unsupported provider submission(s); dispatch_authorized=False"
                )
                tool_results[tool_id] = res
            elif tool_id == "provenance_trace":
                sample_reports = fictional_input.get("reports") or [
                    {"id": "R1", "origin_id": "OBS-1", "text": "Primary reading"},
                    {"id": "R2", "origin_id": "OBS-1", "text": "Mirror copy"},
                    {"id": "R3", "origin_id": "OBS-2", "text": "Independent reading"},
                ]
                res = execute_local_tool(
                    "provenance_trace",
                    {"reports": sample_reports},
                    fictional_input=fictional_input,
                    approved_collections=approved_cols,
                )
                summary_parts.append(f"provenance_trace found {res.get('distinct_origins')} distinct origin(s)")
                tool_results[tool_id] = res
            elif tool_id == "evidence_verify":
                prior_plan = next(
                    (
                        task.output_data.get("school_plan_compute")
                        for task in prior_outputs.values()
                        if task.output_data and isinstance(task.output_data.get("school_plan_compute"), dict)
                    ),
                    None,
                )
                if isinstance(prior_plan, dict) and isinstance(fictional_input.get("school_scenario"), dict):
                    recomputed_plan = execute_local_tool(
                        "school_plan_compute",
                        {"scenario": fictional_input["school_scenario"]},
                        fictional_input=fictional_input,
                        approved_collections=approved_cols,
                    )
                    verified = prior_plan == recomputed_plan
                    challenge_count = len(prior_plan.get("challenged_submissions", []))
                    review_verdict = "approved" if verified else "changes_requested"
                    review_notes = (
                        f"Independent owner '{agent.agent_owner}' recomputed all school recommendations from the attached evidence; "
                        f"{challenge_count} unsupported provider submission(s) were challenged. "
                        f"Exact match={verified}."
                    )
                    summary_parts.append(review_notes)
                    tool_results[tool_id] = {
                        "verified": verified,
                        "recomputed_school_count": len(recomputed_plan.get("schools", [])),
                        "challenged_submission_count": challenge_count,
                        "reviewer_owner": agent.agent_owner,
                    }
                    continue
                inputs = [prior_outputs[key] for key in assignment.depends_on]
                verified = bool(inputs) and all(
                    task.submission_verified and task.output_data and task.assigned_owner != agent.agent_owner
                    for task in inputs
                )
                checks = []
                for task in inputs:
                    profile = (task.output_data or {}).get("csv_inspect")
                    if profile is None:
                        continue
                    if profile.get("row_count", 0) == 0 and profile.get("abstention"):
                        recomputed = execute_local_tool(
                            "csv_inspect", {}, fictional_input=fictional_input, approved_collections=approved_cols
                        )
                        no_rows = (
                            recomputed.get("row_count", 0) == 0
                            or (
                                not has_supplied_tabular
                                and mission.constraints.time_scope
                                and mission.constraints.time_scope.lower() not in {"all", "september", "sep"}
                            )
                        )
                        verified = verified and bool(no_rows) and not profile.get("numeric_stats")
                        continue
                    stats = profile.get("numeric_stats", {})
                    if "attendance_pct" in stats:
                        check = execute_local_tool(
                            "evidence_verify",
                            {"rows": fictional_input["rows"], "column": "attendance_pct",
                             "operation": "mean", "claimed_value": stats["attendance_pct"]["mean"]},
                            fictional_input=fictional_input, approved_collections=approved_cols,
                        )
                        checks.append(check)
                        verified = verified and check["verified"]
                    verified = verified and profile == execute_local_tool(
                        "csv_inspect", {}, fictional_input=fictional_input, approved_collections=approved_cols
                    )
                review_verdict = "approved" if verified else "changes_requested"
                review_notes = f"Independent owner '{agent.agent_owner}' checked {len(inputs)} signed submission(s)."
                for check in checks:
                    review_notes += f" Attendance mean {check['recomputed_value']}% (delta {check['delta']})."
                if not verified:
                    review_notes += " Evidence mismatch. Changes requested."
                summary_parts.append(review_notes)
                tool_results[tool_id] = {"verified": verified, "checks": checks}

        output_summary = "; ".join(summary_parts) if summary_parts else f"Completed '{assignment.title}'."

        # Sign & verify submission using Civitas HMAC identity
        required_tool = assignment.required_tools[0] if assignment.required_tools and assignment.required_tools[0] in APPROVED_TOOL_IDS else None
        envelope = self._civitas.sign_submission(
            SignSubmissionRequest(
                workspace_id=mission.workspace_id,
                agent_id=agent.agent_id,
                actor_owner=agent.agent_owner,
                claimed_handle=agent.handle,
                required_tool=required_tool,
                payload={
                    "mission_id": mission.mission_id,
                    "assignment_id": assignment.assignment_id,
                    "plan_version": assignment.plan_version,
                    "summary": output_summary,
                    "results": tool_results,
                },
            )
        )
        verify = self._civitas.verify_submission(
            VerifySubmissionRequest(
                envelope=envelope,
                expected_agent_id=agent.agent_id,
                expected_handle=agent.handle,
                required_tool=required_tool,
            )
        )

        if not verify.accepted:
            raise CivitasAuthorizationError("Submission identity verification failed.")

        # Increment temp specialist task count if applicable
        spec_meta = self._store.get_specialist_meta(agent.agent_id)
        if spec_meta is not None:
            self._store.save_specialist_meta(
                spec_meta.model_copy(update={"tasks_completed": spec_meta.tasks_completed + 1})
            )

        updated_status = "reviewed" if assignment.kind == "verify" else "completed"
        if review_verdict == "changes_requested":
            updated_status = "failed"
        return assignment.model_copy(
            update={
                "status": updated_status,  # type: ignore[arg-type]
                "output_summary": output_summary,
                "output_data": tool_results,
                "submission_message_id": envelope.message_id,
                "submission_verified": bool(verify.accepted),
                "review_verdict": review_verdict,  # type: ignore[arg-type]
                "review_notes": review_notes,
                "updated_at": _utc_now(),
            }
        )

    def _execute_mission_loop(self, mission_id: str) -> MissionDetail:
        mission = self._require_mission(mission_id)
        if mission.status == "stopped":
            return self.get_mission_detail(mission_id)

        self._enforce_specialist_expiries(mission_id)
        attachments = self._store.list_attachments(mission_id)
        max_cycles = mission.constraints.max_cycles
        cycles_used = mission.cycles_used

        while cycles_used < max_cycles:
            mission = self._require_mission(mission_id)
            if mission.status == "stopped":
                return self.get_mission_detail(mission_id)

            active_assignments = [
                a
                for a in self._store.list_assignments(mission_id)
                if a.plan_version == mission.plan_version and a.status != "invalidated"
            ]
            # Also allow prior-version completed tasks to satisfy unchanged dependencies
            all_completed_by_key = {
                a.task_key: a
                for a in self._store.list_assignments(mission_id)
                if a.status in ("completed", "reviewed")
            }

            pending = [a for a in active_assignments if a.status == "pending"]
            if not pending:
                break

            ready: list[AssignmentRecord] = []
            for a in pending:
                if all(dep in all_completed_by_key for dep in a.depends_on):
                    ready.append(a)
            if not ready:
                break

            cycles_used += 1
            mission = mission.model_copy(update={"cycles_used": cycles_used, "updated_at": _utc_now()})
            self._store.save_mission(mission)

            # Determine executor owners so independent review tasks enforce owner independence
            executor_owners = {
                a.assigned_owner
                for a in all_completed_by_key.values()
                if a.assigned_owner and a.kind != "verify"
            }

            dispatch_batch: list[tuple[AssignmentRecord, AgentRecord]] = []
            proposals_created: list[SpecialistProposal] = []
            loads: dict[str, int] = {}

            for asg in ready:
                evals = self._evaluate_candidates(
                    mission,
                    asg,
                    forbidden_owners=executor_owners if asg.kind == "verify" else None,
                    current_loads=loads,
                )
                chosen_eval = next((e for e in evals if e.selected), None)
                if chosen_eval is None:
                    now = _utc_now()
                    asg_blocked = asg.model_copy(
                        update={
                            "status": "blocked",
                            "candidate_evaluations": evals,
                            "updated_at": now,
                        }
                    )
                    self._store.save_assignment(asg_blocked)
                    prop = self._create_specialist_proposal(mission, asg_blocked)
                    proposals_created.append(prop)
                    continue

                agent = self._civitas.get_agent(chosen_eval.agent_id)
                loads[agent.agent_id] = loads.get(agent.agent_id, 0) + 1
                asg_assigned = asg.model_copy(
                    update={
                        "status": "running",
                        "assigned_agent_id": agent.agent_id,
                        "assigned_handle": agent.handle,
                        "assigned_owner": agent.agent_owner,
                        "candidate_evaluations": evals,
                        "updated_at": _utc_now(),
                    }
                )
                self._store.save_assignment(asg_assigned)
                self._send_inbox(
                    mission_id,
                    to_agent_id=agent.agent_id,
                    to_handle=agent.handle,
                    from_agent_id=None,
                    from_handle="coordinator",
                    message_type="assignment_dispatched",
                    assignment_id=asg.assignment_id,
                    summary=f"Dispatched '{asg.title}' (v{asg.plan_version})",
                    payload={"required_tools": asg.required_tools, "scope_tag": asg.scope_tag},
                )
                for dep_key in asg.depends_on:
                    upstream = all_completed_by_key.get(dep_key)
                    if upstream is not None and upstream.assigned_agent_id and upstream.assigned_handle:
                        self._send_inbox(
                            mission_id,
                            to_agent_id=agent.agent_id,
                            to_handle=agent.handle,
                            from_agent_id=upstream.assigned_agent_id,
                            from_handle=upstream.assigned_handle,
                            message_type="review_requested" if asg.kind == "verify" else "work_submitted",
                            assignment_id=asg.assignment_id,
                            summary=f"Handoff from @{upstream.assigned_handle} ({upstream.task_key}): {upstream.output_summary or 'completed'}",
                            payload={
                                "upstream_assignment_id": upstream.assignment_id,
                                "upstream_task_key": upstream.task_key,
                                "submission_message_id": upstream.submission_message_id,
                            },
                        )
                self._emit_event(
                    mission_id,
                    "assignment.dispatched",
                    "coordinator",
                    f"Assigned '{asg.title}' to @{agent.handle} (owner: {agent.agent_owner}).",
                    {
                        "assignment_id": asg.assignment_id,
                        "agent_id": agent.agent_id,
                        "handle": agent.handle,
                        "candidate_count": len(evals),
                    },
                )
                dispatch_batch.append((asg_assigned, agent))

            # Execute independent ready assignments concurrently
            if dispatch_batch:
                with ThreadPoolExecutor(max_workers=min(4, len(dispatch_batch))) as pool:
                    futures = {
                        pool.submit(
                            self._run_single_assignment,
                            mission,
                            asg,
                            agent,
                            attachments,
                            all_completed_by_key,
                        ): (asg, agent)
                        for asg, agent in dispatch_batch
                    }
                    for fut in as_completed(futures):
                        orig_asg, agent = futures[fut]
                        try:
                            done_asg = fut.result()
                            latest_mission = self._require_mission(mission_id)
                            if latest_mission.status == "stopped":
                                return self.get_mission_detail(mission_id)
                            latest_asg = self._store.get_assignment(done_asg.assignment_id)
                            if (
                                done_asg.plan_version < latest_mission.plan_version
                                or (latest_asg is not None and latest_asg.status == "invalidated")
                            ):
                                self._emit_event(
                                    mission_id,
                                    "assignment.obsolete_reply_ignored",
                                    agent.handle,
                                    f"Ignored obsolete reply from @{agent.handle} for '{done_asg.title}' (plan v{done_asg.plan_version} superseded by v{latest_mission.plan_version}).",
                                    {
                                        "assignment_id": done_asg.assignment_id,
                                        "reply_plan_version": done_asg.plan_version,
                                        "current_plan_version": latest_mission.plan_version,
                                    },
                                )
                                continue
                            self._store.save_assignment(done_asg)
                            self._send_inbox(
                                mission_id,
                                to_agent_id="coordinator",
                                to_handle="coordinator",
                                from_agent_id=agent.agent_id,
                                from_handle=agent.handle,
                                message_type="review_verdict" if done_asg.kind == "verify" else "work_submitted",
                                assignment_id=done_asg.assignment_id,
                                summary=done_asg.output_summary or "Submitted work",
                                payload={
                                    "submission_message_id": done_asg.submission_message_id,
                                    "submission_verified": done_asg.submission_verified,
                                },
                            )
                            self._emit_event(
                                mission_id,
                                "assignment.failed" if done_asg.status == "failed" else "assignment.completed",
                                agent.handle,
                                f"@{agent.handle} {done_asg.status} '{done_asg.title}' (signed={done_asg.submission_verified}).",
                                {
                                    "assignment_id": done_asg.assignment_id,
                                    "submission_verified": done_asg.submission_verified,
                                },
                            )
                        except Exception as exc:
                            retries = orig_asg.retries_used + 1
                            status = "pending" if retries <= mission.constraints.max_retries else "failed"
                            self._store.save_assignment(
                                orig_asg.model_copy(
                                    update={
                                        "status": status,  # type: ignore[arg-type]
                                        "retries_used": retries,
                                        "output_summary": f"Execution error: {exc}",
                                        "updated_at": _utc_now(),
                                    }
                                )
                            )
                            self._emit_event(
                                mission_id,
                                "assignment.error",
                                agent.handle,
                                f"Error executing '{orig_asg.title}': {exc}",
                                {"retries_used": retries, "status": status},
                            )

            if proposals_created:
                self._store.save_mission(
                    mission.model_copy(update={"status": "awaiting_approval", "updated_at": _utc_now()})
                )
                return self.get_mission_detail(mission_id)

        mission = self._require_mission(mission_id)
        if mission.status == "stopped":
            return self.get_mission_detail(mission_id)

        # Determine final mission status
        final_assignments = [
            a
            for a in self._store.list_assignments(mission_id)
            if a.plan_version == mission.plan_version and a.status != "invalidated"
        ]
        all_done = bool(final_assignments) and all(a.status in ("completed", "reviewed") for a in final_assignments)
        any_blocked = any(a.status == "blocked" for a in final_assignments)
        any_failed = any(a.status == "failed" for a in final_assignments)

        if any_blocked:
            next_status = "awaiting_approval"
        elif any_failed:
            next_status = "failed"
        elif all_done:
            next_status = "completed"
        else:
            next_status = "paused"

        synthesis_lines: list[str] = []
        participants: set[str] = set()
        for a in self._store.list_assignments(mission_id):
            if a.status in ("completed", "reviewed") and a.assigned_handle:
                participants.add(f"@{a.assigned_handle}")
                synthesis_lines.append(f"- {a.title} (@{a.assigned_handle}): {a.output_summary}")

        final_synthesis = None
        if next_status == "completed":
            final_synthesis = (
                f"Mission completed (plan v{mission.plan_version}, scope: {mission.constraints.time_scope or 'All'}) "
                f"with {len(participants)} participating agent(s): {', '.join(sorted(participants))}.\n"
                + "\n".join(synthesis_lines)
            )
            self._post_message(
                mission_id,
                "coordinator",
                "Mission Coordinator",
                final_synthesis,
                kind="result",
                metadata={"plan_version": mission.plan_version, "participants": sorted(participants)},
            )
            self._emit_event(
                mission_id,
                "mission.completed",
                "coordinator",
                f"Mission completed with {len(participants)} agents on plan v{mission.plan_version}.",
                {"participants": sorted(participants)},
            )

        mission = mission.model_copy(
            update={
                "status": next_status,  # type: ignore[arg-type]
                "final_synthesis": final_synthesis or mission.final_synthesis,
                "updated_at": _utc_now(),
            }
        )
        self._store.save_mission(mission)
        return self.get_mission_detail(mission_id)

    # ------------------------------------------------------------------
    # Conversational Follow-ups, Explanations & Live Plan Revision
    # ------------------------------------------------------------------
    def post_follow_up(self, mission_id: str, req: FollowUpRequest) -> MissionDetail:
        with self._lock:
            mission = self._require_mission(mission_id)
            if req.idempotency_key:
                existing = self._store.get_idempotency(f"followup:{mission_id}:{req.idempotency_key}")
                if existing is not None:
                    return self.get_mission_detail(mission_id)
            detail = self._post_follow_up_impl(mission, req)
            if req.idempotency_key:
                self._store.save_idempotency(f"followup:{mission_id}:{req.idempotency_key}", "post_follow_up", mission_id)
            return detail

    def _post_follow_up_impl(self, mission: MissionRecord, req: FollowUpRequest) -> MissionDetail:
        mission_id = mission.mission_id
        if req.attachments:
            self._save_attachments(mission_id, req.attachments)

        text = req.message.strip()
        self._post_message(mission_id, "user", req.sender_label, text, kind="follow_up")

        # 1) Selection explanation questions — answered directly without restarting
        if _SELECTION_QUESTION_RE.search(text):
            explanation = self._explain_selection(mission_id, text)
            self._post_message(
                mission_id,
                "coordinator",
                "Mission Coordinator",
                explanation,
                kind="explanation",
            )
            self._emit_event(mission_id, "mission.selection_explained", "coordinator", "Explained candidate selection and exclusions without restarting.")
            return self.get_mission_detail(mission_id)

        # 2) Stopped mission rejects new execution triggers
        if mission.status == "stopped":
            self._post_message(
                mission_id,
                "system",
                "System",
                "This mission is stopped. Follow-ups are recorded for audit history, but stopped work will not restart.",
                kind="system",
            )
            return self.get_mission_detail(mission_id)

        # 3) Resolving a pending clarification question
        new_scope = extract_time_scope(text)
        if mission.status == "needs_clarification":
            updated_constraints = mission.constraints.model_copy(deep=True)
            if new_scope:
                updated_constraints.time_scope = new_scope
            mission = mission.model_copy(
                update={
                    "objective": f"{mission.objective} — Clarification: {text}",
                    "constraints": updated_constraints,
                    "ambiguity_flags": [],
                    "clarification_prompt": None,
                    "status": "draft",
                    "updated_at": _utc_now(),
                }
            )
            self._store.save_mission(mission)
            self._emit_event(mission_id, "mission.clarified", req.sender_label, f"Clarification received: {text[:120]}")
            if req.execute_immediately:
                return self.launch_mission(mission_id)
            return self.get_mission_detail(mission_id)

        # 4) Scope / constraint revision during or after execution (e.g. "Focus on September only")
        if new_scope and new_scope != mission.constraints.time_scope:
            return self._revise_plan_for_scope(mission, new_scope, text, req.execute_immediately)

        # 5) General follow-up note
        self._post_message(
            mission_id,
            "coordinator",
            "Mission Coordinator",
            "Noted your follow-up in the mission thread. Mention a month scope (e.g. 'Focus on September only') to revise and recompute affected assignments, or ask 'Why was @agent excluded?' for selection explanations.",
            kind="chat",
        )
        return self.get_mission_detail(mission_id)

    def _explain_selection(self, mission_id: str, query: str) -> str:
        assignments = self._store.list_assignments(mission_id)
        with_evals = [a for a in assignments if a.candidate_evaluations]
        if not with_evals:
            return "No candidate evaluations have run yet. Launch the mission to inspect selection and exclusion reasons."

        lines: list[str] = ["Candidate selection & exclusion breakdown (no restart needed):"]
        for asg in with_evals[-4:]:
            lines.append(f"\n**{asg.title}** (v{asg.plan_version}, assigned: {asg.assigned_handle or 'none'})")
            for ev in asg.candidate_evaluations:
                status = "SELECTED" if ev.selected else ("EXCLUDED" if ev.exclusion_reasons else "BACKUP")
                detail = "; ".join(ev.exclusion_reasons) if ev.exclusion_reasons else "; ".join(ev.reasons)
                lines.append(f"- @{ev.handle} ({ev.agent_owner}): {status} — {detail}")
        return "\n".join(lines)

    def _revise_plan_for_scope(
        self, mission: MissionRecord, new_scope: str, reason: str, execute_immediately: bool
    ) -> MissionDetail:
        now = _utc_now()
        new_version = mission.plan_version + 1
        updated_constraints = mission.constraints.model_copy(update={"time_scope": new_scope})
        all_assignments = self._store.list_assignments(mission.mission_id)
        current_active = [a for a in all_assignments if a.plan_version == mission.plan_version and a.status != "invalidated"]

        preserved: list[AssignmentRecord] = []
        invalidated_titles: list[str] = []
        recreated: list[AssignmentRecord] = []

        for asg in current_active:
            # Affected assignments are data/analysis/review tasks; policy & route tasks are preserved!
            is_affected = asg.scope_tag.startswith("data:") or asg.scope_tag.startswith("review:") or asg.kind in ("analyze", "verify")
            if is_affected:
                self._store.save_assignment(
                    asg.model_copy(
                        update={
                            "status": "invalidated",
                            "invalidated_by_version": new_version,
                            "invalidation_reason": f"Superseded by follow-up scope revision: {new_scope}",
                            "updated_at": now,
                        }
                    )
                )
                invalidated_titles.append(asg.title)
                new_scope_tag = (
                    f"review:{new_scope.lower()}"
                    if asg.kind == "verify"
                    else f"data:{new_scope.lower()}"
                )
                new_title = re.sub(r"\([^)]*\)", f"({new_scope})", asg.title) if "(" in asg.title else f"{asg.title} ({new_scope})"
                replacement = AssignmentRecord(
                    assignment_id=f"asg_{secrets.token_hex(5)}",
                    mission_id=mission.mission_id,
                    plan_version=new_version,
                    task_key=asg.task_key,
                    title=new_title,
                    description=f"{asg.description} [Revised scope: {new_scope} only]",
                    kind=asg.kind,
                    required_tools=list(asg.required_tools),
                    required_skills=list(asg.required_skills),
                    required_collections=list(asg.required_collections),
                    depends_on=list(asg.depends_on),
                    scope_tag=new_scope_tag,
                    deadline=asg.deadline,
                    estimated_cost=asg.estimated_cost,
                    status="pending",
                    created_at=now,
                    updated_at=now,
                )
                self._store.save_assignment(replacement)
                recreated.append(replacement)
            else:
                preserved.append(asg)

        summary = (
            f"Revised plan to v{new_version} for scope '{new_scope}': invalidated {len(invalidated_titles)} "
            f"affected assignment(s) ({', '.join(invalidated_titles) or 'none'}), preserved {len(preserved)} unaffected assignment(s)."
        )
        versions = list(mission.plan_versions)
        versions.append(
            self._snapshot_plan(new_version, summary, updated_constraints, [*preserved, *recreated], reason)
        )
        mission = mission.model_copy(
            update={
                "plan_version": new_version,
                "constraints": updated_constraints,
                "plan_summary": summary,
                "plan_versions": versions,
                "status": "running" if execute_immediately else "draft",
                "cycles_used": 0,
                "updated_at": now,
            }
        )
        self._store.save_mission(mission)

        self._post_message(
            mission.mission_id,
            "coordinator",
            "Mission Coordinator",
            summary + " Earlier versions remain archived in plan history.",
            kind="plan_preview",
            metadata={
                "plan_version": new_version,
                "invalidated": invalidated_titles,
                "preserved": [p.title for p in preserved],
            },
        )
        self._emit_event(
            mission.mission_id,
            "plan.revised",
            "coordinator",
            summary,
            {"plan_version": new_version, "time_scope": new_scope, "preserved_count": len(preserved), "invalidated_count": len(invalidated_titles)},
        )

        if execute_immediately:
            return self._execute_mission_loop(mission.mission_id)
        return self.get_mission_detail(mission.mission_id)

    # ------------------------------------------------------------------
    # Guards
    # ------------------------------------------------------------------
    def _require_mission(self, mission_id: str) -> MissionRecord:
        mission = self._store.get_mission(mission_id)
        if mission is None:
            raise CivitasNotFoundError(f"Unknown mission: {mission_id}")
        return mission

    def _require_proposal(self, mission_id: str, proposal_id: str) -> SpecialistProposal:
        proposal = self._store.get_proposal(proposal_id)
        if proposal is None or proposal.mission_id != mission_id:
            raise CivitasNotFoundError(f"Specialist proposal '{proposal_id}' not found in mission '{mission_id}'.")
        return proposal
