from __future__ import annotations

import json
import sqlite3
import threading
from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.civitas.mission_models import (
    AssignmentRecord,
    CandidateEvaluation,
    CapabilityHistoryEntry,
    InboxMessage,
    MissionAttachment,
    MissionConstraints,
    MissionEvent,
    MissionMessage,
    MissionRecord,
    PlanVersionSnapshot,
    ResourceReservation,
    SpecialistProposal,
    TemporarySpecialistMeta,
    WithheldClaimRecord,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _serialized(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return run


class CivitasMissionStore:
    """SQLite persistence for persistent mission chat threads, assignments, proposals,
    typed agent inboxes, ordered events, and temporary specialist lifecycle metadata.
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._lock = threading.RLock()
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA busy_timeout = 30000;")
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS civitas_missions (
                mission_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                title TEXT NOT NULL,
                objective TEXT NOT NULL,
                input_mode TEXT NOT NULL,
                status TEXT NOT NULL,
                plan_version INTEGER NOT NULL DEFAULT 1,
                constraints_json TEXT NOT NULL,
                budget_used INTEGER NOT NULL DEFAULT 0,
                ambiguity_flags_json TEXT NOT NULL,
                clarification_prompt TEXT,
                plan_summary TEXT NOT NULL DEFAULT '',
                plan_versions_json TEXT NOT NULL DEFAULT '[]',
                final_synthesis TEXT,
                last_checkpoint_seq INTEGER NOT NULL DEFAULT 0,
                recovery_needed INTEGER NOT NULL DEFAULT 0,
                cycles_used INTEGER NOT NULL DEFAULT 0,
                created_by TEXT NOT NULL,
                branch_of_mission_id TEXT,
                excluded_agent_ids_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_attachments (
                attachment_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                content_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                content TEXT NOT NULL,
                is_fictional INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_messages (
                message_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                role TEXT NOT NULL,
                sender_label TEXT NOT NULL,
                agent_id TEXT,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                UNIQUE (mission_id, seq),
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_assignments (
                assignment_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                plan_version INTEGER NOT NULL DEFAULT 1,
                task_key TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                kind TEXT NOT NULL,
                required_tools_json TEXT NOT NULL,
                required_skills_json TEXT NOT NULL,
                required_collections_json TEXT NOT NULL,
                depends_on_json TEXT NOT NULL,
                scope_tag TEXT NOT NULL DEFAULT 'all',
                deadline TEXT,
                estimated_cost INTEGER NOT NULL DEFAULT 5,
                status TEXT NOT NULL,
                assigned_agent_id TEXT,
                assigned_handle TEXT,
                assigned_owner TEXT,
                review_of_assignment_id TEXT,
                candidate_evaluations_json TEXT NOT NULL DEFAULT '[]',
                refused_agent_ids_json TEXT NOT NULL DEFAULT '[]',
                refusal_reason TEXT,
                output_summary TEXT,
                output_data_json TEXT,
                submission_message_id TEXT,
                submission_verified INTEGER NOT NULL DEFAULT 0,
                review_verdict TEXT,
                review_notes TEXT,
                retries_used INTEGER NOT NULL DEFAULT 0,
                invalidated_by_version INTEGER,
                invalidation_reason TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_proposals (
                proposal_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                assignment_id TEXT NOT NULL,
                status TEXT NOT NULL,
                gap_description TEXT NOT NULL,
                role TEXT NOT NULL,
                display_name TEXT NOT NULL,
                handle TEXT NOT NULL,
                agent_owner TEXT NOT NULL,
                model_preference TEXT NOT NULL,
                requested_tools_json TEXT NOT NULL,
                authorized_tools_json TEXT NOT NULL,
                unavailable_tools_json TEXT NOT NULL,
                data_access_collections_json TEXT NOT NULL,
                data_access_attachments_json TEXT NOT NULL,
                estimated_cost INTEGER NOT NULL DEFAULT 6,
                ttl_minutes INTEGER NOT NULL DEFAULT 60,
                max_tasks INTEGER NOT NULL DEFAULT 3,
                limitation_note TEXT,
                created_agent_id TEXT,
                decided_by TEXT,
                decided_at TEXT,
                decision_note TEXT,
                idempotency_key TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_specialists (
                agent_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                mission_id TEXT NOT NULL,
                proposal_id TEXT NOT NULL,
                is_temporary INTEGER NOT NULL DEFAULT 1,
                promoted INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT NOT NULL,
                max_tasks INTEGER NOT NULL DEFAULT 3,
                tasks_completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                promoted_at TEXT,
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_inbox (
                inbox_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                to_agent_id TEXT NOT NULL,
                to_handle TEXT NOT NULL,
                from_agent_id TEXT,
                from_handle TEXT NOT NULL,
                message_type TEXT NOT NULL,
                assignment_id TEXT,
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                UNIQUE (mission_id, seq),
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_events (
                event_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                checkpoint_safe INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                UNIQUE (mission_id, seq),
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_mission_idempotency (
                idempotency_key TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                mission_id TEXT NOT NULL,
                result_ref TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_capability_history (
                entry_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                agent_handle TEXT NOT NULL,
                agent_owner TEXT NOT NULL,
                mission_id TEXT,
                assignment_id TEXT,
                obligation TEXT NOT NULL,
                evidence_json TEXT NOT NULL DEFAULT '{}',
                attribution TEXT NOT NULL,
                reason TEXT NOT NULL,
                delta INTEGER NOT NULL,
                before_standing INTEGER NOT NULL,
                after_standing INTEGER NOT NULL,
                controlled_fault INTEGER NOT NULL DEFAULT 0,
                idempotency_key TEXT UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_withheld_claims (
                claim_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                assignment_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                agent_handle TEXT NOT NULL,
                claim_type TEXT NOT NULL,
                claimed_summary TEXT NOT NULL,
                discrepancy TEXT NOT NULL,
                controlled_fault INTEGER NOT NULL DEFAULT 0,
                replacement_assignment_id TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_submission_nonces (
                nonce_key TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                assignment_id TEXT NOT NULL,
                message_id TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_capability_history_workspace_agent
                ON civitas_capability_history(workspace_id, agent_id, created_at ASC);
            CREATE INDEX IF NOT EXISTS idx_withheld_claims_mission
                ON civitas_withheld_claims(mission_id, created_at ASC);

            CREATE TABLE IF NOT EXISTS civitas_mission_reservations (
                reservation_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                assignment_id TEXT,
                proposal_id TEXT,
                amount INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'reserved',
                reason TEXT NOT NULL DEFAULT '',
                settled_at TEXT,
                released_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (mission_id) REFERENCES civitas_missions(mission_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_mission_reservations
                ON civitas_mission_reservations(mission_id, status);

            CREATE INDEX IF NOT EXISTS idx_missions_workspace
                ON civitas_missions(workspace_id, updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_mission_assignments
                ON civitas_mission_assignments(mission_id, plan_version);
            CREATE INDEX IF NOT EXISTS idx_mission_proposals
                ON civitas_mission_proposals(mission_id, status);
            CREATE INDEX IF NOT EXISTS idx_mission_events
                ON civitas_mission_events(mission_id, seq);
            """
        )
        columns = {
            row["name"] for row in self._conn.execute("PRAGMA table_info(civitas_missions)")
        }
        if "branch_of_mission_id" not in columns:
            self._conn.execute("ALTER TABLE civitas_missions ADD COLUMN branch_of_mission_id TEXT")
        if "excluded_agent_ids_json" not in columns:
            self._conn.execute(
                "ALTER TABLE civitas_missions ADD COLUMN excluded_agent_ids_json TEXT NOT NULL DEFAULT '[]'"
            )
        if "execution_mode" not in columns:
            self._conn.execute(
                "ALTER TABLE civitas_missions ADD COLUMN execution_mode TEXT NOT NULL DEFAULT 'keyless'"
            )
        if "interpretation_mode" not in columns:
            self._conn.execute(
                "ALTER TABLE civitas_missions ADD COLUMN interpretation_mode TEXT NOT NULL DEFAULT 'keyless_deterministic'"
            )
        if "interpretation_provider" not in columns:
            self._conn.execute("ALTER TABLE civitas_missions ADD COLUMN interpretation_provider TEXT")
        if "interpretation_model" not in columns:
            self._conn.execute("ALTER TABLE civitas_missions ADD COLUMN interpretation_model TEXT")
        if "interpretation_error" not in columns:
            self._conn.execute("ALTER TABLE civitas_missions ADD COLUMN interpretation_error TEXT")
        if "ollama_url" not in columns:
            self._conn.execute("ALTER TABLE civitas_missions ADD COLUMN ollama_url TEXT")
        if "requires_mode_switch_confirmation" not in columns:
            self._conn.execute(
                "ALTER TABLE civitas_missions ADD COLUMN requires_mode_switch_confirmation INTEGER NOT NULL DEFAULT 0"
            )
        if "budget_reserved" not in columns:
            self._conn.execute(
                "ALTER TABLE civitas_missions ADD COLUMN budget_reserved INTEGER NOT NULL DEFAULT 0"
            )
        prop_columns = {
            row["name"] for row in self._conn.execute("PRAGMA table_info(civitas_mission_proposals)")
        }
        if "gap_kind" not in prop_columns:
            self._conn.execute(
                "ALTER TABLE civitas_mission_proposals ADD COLUMN gap_kind TEXT NOT NULL DEFAULT 'unavailable_expertise'"
            )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Missions
    # ------------------------------------------------------------------
    @_serialized
    def _row_to_mission(self, row: sqlite3.Row) -> MissionRecord:
        return MissionRecord(
            mission_id=row["mission_id"],
            workspace_id=row["workspace_id"],
            title=row["title"],
            objective=row["objective"],
            input_mode=row["input_mode"],
            status=row["status"],
            plan_version=int(row["plan_version"]),
            constraints=MissionConstraints.model_validate_json(row["constraints_json"]),
            budget_used=int(row["budget_used"]),
            budget_reserved=int(row["budget_reserved"]) if "budget_reserved" in row.keys() else 0,
            ambiguity_flags=json.loads(row["ambiguity_flags_json"]),
            clarification_prompt=row["clarification_prompt"],
            plan_summary=row["plan_summary"],
            plan_versions=[
                PlanVersionSnapshot.model_validate(item)
                for item in json.loads(row["plan_versions_json"])
            ],
            final_synthesis=row["final_synthesis"],
            last_checkpoint_seq=int(row["last_checkpoint_seq"]),
            recovery_needed=bool(row["recovery_needed"]),
            cycles_used=int(row["cycles_used"]),
            created_by=row["created_by"],
            branch_of_mission_id=row["branch_of_mission_id"],
            excluded_agent_ids=json.loads(row["excluded_agent_ids_json"] or "[]"),
            execution_mode=row["execution_mode"] or "keyless",
            interpretation_mode=row["interpretation_mode"] or "keyless_deterministic",
            interpretation_provider=row["interpretation_provider"],
            interpretation_model=row["interpretation_model"],
            interpretation_error=row["interpretation_error"],
            ollama_url=row["ollama_url"] if "ollama_url" in row.keys() else None,
            requires_mode_switch_confirmation=bool(row["requires_mode_switch_confirmation"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @_serialized
    def save_mission(self, m: MissionRecord) -> MissionRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_missions (
                mission_id, workspace_id, title, objective, input_mode, status,
                plan_version, constraints_json, budget_used, budget_reserved, ambiguity_flags_json,
                clarification_prompt, plan_summary, plan_versions_json, final_synthesis,
                last_checkpoint_seq, recovery_needed, cycles_used, created_by,
                branch_of_mission_id, excluded_agent_ids_json,
                execution_mode, interpretation_mode, interpretation_provider,
                interpretation_model, interpretation_error, ollama_url, requires_mode_switch_confirmation,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(mission_id) DO UPDATE SET
                title = excluded.title,
                objective = excluded.objective,
                status = excluded.status,
                plan_version = excluded.plan_version,
                constraints_json = excluded.constraints_json,
                budget_used = excluded.budget_used,
                budget_reserved = excluded.budget_reserved,
                ambiguity_flags_json = excluded.ambiguity_flags_json,
                clarification_prompt = excluded.clarification_prompt,
                plan_summary = excluded.plan_summary,
                plan_versions_json = excluded.plan_versions_json,
                final_synthesis = excluded.final_synthesis,
                last_checkpoint_seq = excluded.last_checkpoint_seq,
                recovery_needed = excluded.recovery_needed,
                cycles_used = excluded.cycles_used,
                branch_of_mission_id = excluded.branch_of_mission_id,
                excluded_agent_ids_json = excluded.excluded_agent_ids_json,
                execution_mode = excluded.execution_mode,
                interpretation_mode = excluded.interpretation_mode,
                interpretation_provider = excluded.interpretation_provider,
                interpretation_model = excluded.interpretation_model,
                interpretation_error = excluded.interpretation_error,
                ollama_url = excluded.ollama_url,
                requires_mode_switch_confirmation = excluded.requires_mode_switch_confirmation,
                updated_at = excluded.updated_at
            WHERE civitas_missions.status != 'stopped' OR excluded.status = 'stopped'
            """,
            (
                m.mission_id,
                m.workspace_id,
                m.title,
                m.objective,
                m.input_mode,
                m.status,
                m.plan_version,
                m.constraints.model_dump_json(),
                m.budget_used,
                m.budget_reserved,
                json.dumps(m.ambiguity_flags),
                m.clarification_prompt,
                m.plan_summary,
                json.dumps([pv.model_dump() for pv in m.plan_versions]),
                m.final_synthesis,
                m.last_checkpoint_seq,
                int(m.recovery_needed),
                m.cycles_used,
                m.created_by,
                m.branch_of_mission_id,
                json.dumps(m.excluded_agent_ids),
                m.execution_mode,
                m.interpretation_mode,
                m.interpretation_provider,
                m.interpretation_model,
                m.interpretation_error,
                m.ollama_url,
                int(m.requires_mode_switch_confirmation),
                m.created_at,
                m.updated_at,
            ),
        )
        self._conn.commit()
        loaded = self.get_mission(m.mission_id)
        assert loaded is not None
        return loaded

    @_serialized
    def get_mission(self, mission_id: str) -> MissionRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_missions WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        return self._row_to_mission(row) if row else None

    @_serialized
    def list_missions(self, workspace_id: str | None = None) -> list[MissionRecord]:
        if workspace_id:
            rows = self._conn.execute(
                "SELECT * FROM civitas_missions WHERE workspace_id = ? ORDER BY updated_at DESC",
                (workspace_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_missions ORDER BY updated_at DESC"
            ).fetchall()
        return [self._row_to_mission(r) for r in rows]

    # ------------------------------------------------------------------
    # Attachments
    # ------------------------------------------------------------------
    @_serialized
    def save_attachment(self, att: MissionAttachment) -> MissionAttachment:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO civitas_mission_attachments (
                attachment_id, mission_id, filename, content_type, size_bytes,
                sha256, content, is_fictional, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                att.attachment_id,
                att.mission_id,
                att.filename,
                att.content_type,
                att.size_bytes,
                att.sha256,
                att.content,
                int(att.is_fictional),
                att.created_at,
            ),
        )
        self._conn.commit()
        return att

    @_serialized
    def list_attachments(self, mission_id: str) -> list[MissionAttachment]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_attachments WHERE mission_id = ? ORDER BY created_at ASC",
            (mission_id,),
        ).fetchall()
        return [
            MissionAttachment(
                attachment_id=r["attachment_id"],
                mission_id=r["mission_id"],
                filename=r["filename"],
                content_type=r["content_type"],
                size_bytes=int(r["size_bytes"]),
                sha256=r["sha256"],
                content=r["content"],
                is_fictional=bool(r["is_fictional"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------
    @_serialized
    def next_message_seq(self, mission_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS m FROM civitas_mission_messages WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        return int(row["m"]) + 1 if row else 1

    @_serialized
    def save_message(self, msg: MissionMessage) -> MissionMessage:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_messages (
                message_id, mission_id, seq, role, sender_label, agent_id,
                kind, content, metadata_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg.message_id,
                msg.mission_id,
                msg.seq,
                msg.role,
                msg.sender_label,
                msg.agent_id,
                msg.kind,
                msg.content,
                json.dumps(msg.metadata),
                msg.created_at,
            ),
        )
        self._conn.commit()
        return msg

    @_serialized
    def list_messages(self, mission_id: str) -> list[MissionMessage]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_messages WHERE mission_id = ? ORDER BY seq ASC",
            (mission_id,),
        ).fetchall()
        return [
            MissionMessage(
                message_id=r["message_id"],
                mission_id=r["mission_id"],
                seq=int(r["seq"]),
                role=r["role"],
                sender_label=r["sender_label"],
                agent_id=r["agent_id"],
                kind=r["kind"],
                content=r["content"],
                metadata=json.loads(r["metadata_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Assignments
    # ------------------------------------------------------------------
    @_serialized
    def _row_to_assignment(self, r: sqlite3.Row) -> AssignmentRecord:
        return AssignmentRecord(
            assignment_id=r["assignment_id"],
            mission_id=r["mission_id"],
            plan_version=int(r["plan_version"]),
            task_key=r["task_key"],
            title=r["title"],
            description=r["description"],
            kind=r["kind"],
            required_tools=json.loads(r["required_tools_json"]),
            required_skills=json.loads(r["required_skills_json"]),
            required_collections=json.loads(r["required_collections_json"]),
            depends_on=json.loads(r["depends_on_json"]),
            scope_tag=r["scope_tag"],
            deadline=r["deadline"],
            estimated_cost=int(r["estimated_cost"]),
            status=r["status"],
            assigned_agent_id=r["assigned_agent_id"],
            assigned_handle=r["assigned_handle"],
            assigned_owner=r["assigned_owner"],
            review_of_assignment_id=r["review_of_assignment_id"],
            candidate_evaluations=[
                CandidateEvaluation.model_validate(item)
                for item in json.loads(r["candidate_evaluations_json"])
            ],
            refused_agent_ids=json.loads(r["refused_agent_ids_json"]),
            refusal_reason=r["refusal_reason"],
            output_summary=r["output_summary"],
            output_data=json.loads(r["output_data_json"]) if r["output_data_json"] else None,
            submission_message_id=r["submission_message_id"],
            submission_verified=bool(r["submission_verified"]),
            review_verdict=r["review_verdict"],
            review_notes=r["review_notes"],
            retries_used=int(r["retries_used"]),
            invalidated_by_version=r["invalidated_by_version"],
            invalidation_reason=r["invalidation_reason"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    @_serialized
    def save_assignment(self, a: AssignmentRecord) -> AssignmentRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_assignments (
                assignment_id, mission_id, plan_version, task_key, title, description,
                kind, required_tools_json, required_skills_json, required_collections_json,
                depends_on_json, scope_tag, deadline, estimated_cost, status,
                assigned_agent_id, assigned_handle, assigned_owner, review_of_assignment_id,
                candidate_evaluations_json, refused_agent_ids_json, refusal_reason,
                output_summary, output_data_json, submission_message_id, submission_verified,
                review_verdict, review_notes, retries_used, invalidated_by_version,
                invalidation_reason, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(assignment_id) DO UPDATE SET
                title = excluded.title,
                description = excluded.description,
                required_tools_json = excluded.required_tools_json,
                required_skills_json = excluded.required_skills_json,
                required_collections_json = excluded.required_collections_json,
                depends_on_json = excluded.depends_on_json,
                scope_tag = excluded.scope_tag,
                deadline = excluded.deadline,
                estimated_cost = excluded.estimated_cost,
                status = excluded.status,
                assigned_agent_id = excluded.assigned_agent_id,
                assigned_handle = excluded.assigned_handle,
                assigned_owner = excluded.assigned_owner,
                candidate_evaluations_json = excluded.candidate_evaluations_json,
                refused_agent_ids_json = excluded.refused_agent_ids_json,
                refusal_reason = excluded.refusal_reason,
                output_summary = excluded.output_summary,
                output_data_json = excluded.output_data_json,
                submission_message_id = excluded.submission_message_id,
                submission_verified = excluded.submission_verified,
                review_verdict = excluded.review_verdict,
                review_notes = excluded.review_notes,
                retries_used = excluded.retries_used,
                invalidated_by_version = excluded.invalidated_by_version,
                invalidation_reason = excluded.invalidation_reason,
                updated_at = excluded.updated_at
            """,
            (
                a.assignment_id,
                a.mission_id,
                a.plan_version,
                a.task_key,
                a.title,
                a.description,
                a.kind,
                json.dumps(a.required_tools),
                json.dumps(a.required_skills),
                json.dumps(a.required_collections),
                json.dumps(a.depends_on),
                a.scope_tag,
                a.deadline,
                a.estimated_cost,
                a.status,
                a.assigned_agent_id,
                a.assigned_handle,
                a.assigned_owner,
                a.review_of_assignment_id,
                json.dumps([c.model_dump() for c in a.candidate_evaluations]),
                json.dumps(a.refused_agent_ids),
                a.refusal_reason,
                a.output_summary,
                json.dumps(a.output_data) if a.output_data is not None else None,
                a.submission_message_id,
                int(a.submission_verified),
                a.review_verdict,
                a.review_notes,
                a.retries_used,
                a.invalidated_by_version,
                a.invalidation_reason,
                a.created_at,
                a.updated_at,
            ),
        )
        self._conn.commit()
        return a

    @_serialized
    def record_tool_progress(self, assignment: AssignmentRecord, summary: str) -> None:
        # Publish evidence while Ollama runs, without reviving cancelled or reassigned work.
        self._conn.execute(
            """UPDATE civitas_mission_assignments SET output_summary = ?
               WHERE assignment_id = ? AND status = 'running' AND assigned_agent_id = ? AND plan_version = ?""",
            (summary, assignment.assignment_id, assignment.assigned_agent_id, assignment.plan_version),
        )
        self._conn.commit()

    @_serialized
    def get_assignment(self, assignment_id: str) -> AssignmentRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_mission_assignments WHERE assignment_id = ?",
            (assignment_id,),
        ).fetchone()
        return self._row_to_assignment(row) if row else None

    @_serialized
    def list_assignments(self, mission_id: str) -> list[AssignmentRecord]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_assignments WHERE mission_id = ? ORDER BY plan_version ASC, created_at ASC, assignment_id ASC",
            (mission_id,),
        ).fetchall()
        return [self._row_to_assignment(r) for r in rows]

    # ------------------------------------------------------------------
    # Specialist Proposals
    # ------------------------------------------------------------------
    @_serialized
    def _row_to_proposal(self, r: sqlite3.Row) -> SpecialistProposal:
        return SpecialistProposal(
            proposal_id=r["proposal_id"],
            mission_id=r["mission_id"],
            assignment_id=r["assignment_id"],
            status=r["status"],
            gap_kind=r["gap_kind"] if "gap_kind" in r.keys() and r["gap_kind"] else ("forbidden_tool" if json.loads(r["unavailable_tools_json"]) else "unavailable_expertise"),
            gap_description=r["gap_description"],
            role=r["role"],
            display_name=r["display_name"],
            handle=r["handle"],
            agent_owner=r["agent_owner"],
            model_preference=r["model_preference"],
            requested_tools=json.loads(r["requested_tools_json"]),
            authorized_tools=json.loads(r["authorized_tools_json"]),
            unavailable_tools=json.loads(r["unavailable_tools_json"]),
            data_access_collections=json.loads(r["data_access_collections_json"]),
            data_access_attachments=json.loads(r["data_access_attachments_json"]),
            estimated_cost=int(r["estimated_cost"]),
            ttl_minutes=int(r["ttl_minutes"]),
            max_tasks=int(r["max_tasks"]),
            limitation_note=r["limitation_note"],
            created_agent_id=r["created_agent_id"],
            decided_by=r["decided_by"],
            decided_at=r["decided_at"],
            decision_note=r["decision_note"],
            idempotency_key=r["idempotency_key"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    @_serialized
    def save_proposal(self, p: SpecialistProposal) -> SpecialistProposal:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_proposals (
                proposal_id, mission_id, assignment_id, status, gap_kind, gap_description,
                role, display_name, handle, agent_owner, model_preference,
                requested_tools_json, authorized_tools_json, unavailable_tools_json,
                data_access_collections_json, data_access_attachments_json,
                estimated_cost, ttl_minutes, max_tasks, limitation_note,
                created_agent_id, decided_by, decided_at, decision_note,
                idempotency_key, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(proposal_id) DO UPDATE SET
                status = excluded.status,
                gap_kind = excluded.gap_kind,
                display_name = excluded.display_name,
                handle = excluded.handle,
                agent_owner = excluded.agent_owner,
                model_preference = excluded.model_preference,
                authorized_tools_json = excluded.authorized_tools_json,
                unavailable_tools_json = excluded.unavailable_tools_json,
                data_access_collections_json = excluded.data_access_collections_json,
                data_access_attachments_json = excluded.data_access_attachments_json,
                estimated_cost = excluded.estimated_cost,
                ttl_minutes = excluded.ttl_minutes,
                max_tasks = excluded.max_tasks,
                limitation_note = excluded.limitation_note,
                created_agent_id = excluded.created_agent_id,
                decided_by = excluded.decided_by,
                decided_at = excluded.decided_at,
                decision_note = excluded.decision_note,
                idempotency_key = excluded.idempotency_key,
                updated_at = excluded.updated_at
            """,
            (
                p.proposal_id,
                p.mission_id,
                p.assignment_id,
                p.status,
                p.gap_kind,
                p.gap_description,
                p.role,
                p.display_name,
                p.handle,
                p.agent_owner,
                p.model_preference,
                json.dumps(p.requested_tools),
                json.dumps(p.authorized_tools),
                json.dumps(p.unavailable_tools),
                json.dumps(p.data_access_collections),
                json.dumps(p.data_access_attachments),
                p.estimated_cost,
                p.ttl_minutes,
                p.max_tasks,
                p.limitation_note,
                p.created_agent_id,
                p.decided_by,
                p.decided_at,
                p.decision_note,
                p.idempotency_key,
                p.created_at,
                p.updated_at,
            ),
        )
        self._conn.commit()
        return p

    @_serialized
    def get_proposal(self, proposal_id: str) -> SpecialistProposal | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_mission_proposals WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()
        return self._row_to_proposal(row) if row else None

    @_serialized
    def list_proposals(self, mission_id: str) -> list[SpecialistProposal]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_proposals WHERE mission_id = ? ORDER BY created_at ASC",
            (mission_id,),
        ).fetchall()
        return [self._row_to_proposal(r) for r in rows]

    # ------------------------------------------------------------------
    # Temporary Specialist Metadata
    # ------------------------------------------------------------------
    @_serialized
    def _row_to_specialist(self, r: sqlite3.Row) -> TemporarySpecialistMeta:
        now = _utc_now()
        promoted = bool(r["promoted"])
        expired = (not promoted) and (str(r["expires_at"]) <= now)
        return TemporarySpecialistMeta(
            agent_id=r["agent_id"],
            workspace_id=r["workspace_id"],
            mission_id=r["mission_id"],
            proposal_id=r["proposal_id"],
            is_temporary=bool(r["is_temporary"]),
            promoted=promoted,
            expires_at=r["expires_at"],
            max_tasks=int(r["max_tasks"]),
            tasks_completed=int(r["tasks_completed"]),
            created_at=r["created_at"],
            promoted_at=r["promoted_at"],
            expired=expired,
        )

    @_serialized
    def save_specialist_meta(self, meta: TemporarySpecialistMeta) -> TemporarySpecialistMeta:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_specialists (
                agent_id, workspace_id, mission_id, proposal_id, is_temporary,
                promoted, expires_at, max_tasks, tasks_completed, created_at, promoted_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(agent_id) DO UPDATE SET
                promoted = excluded.promoted,
                expires_at = excluded.expires_at,
                max_tasks = excluded.max_tasks,
                tasks_completed = excluded.tasks_completed,
                promoted_at = excluded.promoted_at
            """,
            (
                meta.agent_id,
                meta.workspace_id,
                meta.mission_id,
                meta.proposal_id,
                int(meta.is_temporary),
                int(meta.promoted),
                meta.expires_at,
                meta.max_tasks,
                meta.tasks_completed,
                meta.created_at,
                meta.promoted_at,
            ),
        )
        self._conn.commit()
        loaded = self.get_specialist_meta(meta.agent_id)
        assert loaded is not None
        return loaded

    @_serialized
    def get_specialist_meta(self, agent_id: str) -> TemporarySpecialistMeta | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_mission_specialists WHERE agent_id = ?",
            (agent_id,),
        ).fetchone()
        return self._row_to_specialist(row) if row else None

    @_serialized
    def list_specialists(self, mission_id: str | None = None) -> list[TemporarySpecialistMeta]:
        if mission_id:
            rows = self._conn.execute(
                "SELECT * FROM civitas_mission_specialists WHERE mission_id = ? ORDER BY created_at ASC",
                (mission_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_mission_specialists ORDER BY created_at ASC"
            ).fetchall()
        return [self._row_to_specialist(r) for r in rows]

    # ------------------------------------------------------------------
    # Typed Inbox
    # ------------------------------------------------------------------
    @_serialized
    def next_inbox_seq(self, mission_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS m FROM civitas_mission_inbox WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        return int(row["m"]) + 1 if row else 1

    @_serialized
    def save_inbox_message(self, msg: InboxMessage) -> InboxMessage:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_inbox (
                inbox_id, mission_id, seq, to_agent_id, to_handle,
                from_agent_id, from_handle, message_type, assignment_id,
                summary, payload_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                msg.inbox_id,
                msg.mission_id,
                msg.seq,
                msg.to_agent_id,
                msg.to_handle,
                msg.from_agent_id,
                msg.from_handle,
                msg.message_type,
                msg.assignment_id,
                msg.summary,
                json.dumps(msg.payload),
                msg.created_at,
            ),
        )
        self._conn.commit()
        return msg

    @_serialized
    def list_inbox_messages(self, mission_id: str) -> list[InboxMessage]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_inbox WHERE mission_id = ? ORDER BY seq ASC",
            (mission_id,),
        ).fetchall()
        return [
            InboxMessage(
                inbox_id=r["inbox_id"],
                mission_id=r["mission_id"],
                seq=int(r["seq"]),
                to_agent_id=r["to_agent_id"],
                to_handle=r["to_handle"],
                from_agent_id=r["from_agent_id"],
                from_handle=r["from_handle"],
                message_type=r["message_type"],
                assignment_id=r["assignment_id"],
                summary=r["summary"],
                payload=json.loads(r["payload_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Ordered Events & Checkpoints
    # ------------------------------------------------------------------
    @_serialized
    def next_event_seq(self, mission_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS m FROM civitas_mission_events WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        return int(row["m"]) + 1 if row else 1

    @_serialized
    def save_event(self, ev: MissionEvent) -> MissionEvent:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_events (
                event_id, mission_id, seq, event_type, actor, summary,
                payload_json, checkpoint_safe, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ev.event_id,
                ev.mission_id,
                ev.seq,
                ev.event_type,
                ev.actor,
                ev.summary,
                json.dumps(ev.payload),
                int(ev.checkpoint_safe),
                ev.created_at,
            ),
        )
        self._conn.commit()
        return ev

    @_serialized
    def list_events(self, mission_id: str, after_seq: int = 0) -> list[MissionEvent]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_events WHERE mission_id = ? AND seq > ? ORDER BY seq ASC",
            (mission_id, after_seq),
        ).fetchall()
        return [
            MissionEvent(
                event_id=r["event_id"],
                mission_id=r["mission_id"],
                seq=int(r["seq"]),
                event_type=r["event_type"],
                actor=r["actor"],
                summary=r["summary"],
                payload=json.loads(r["payload_json"]),
                checkpoint_safe=bool(r["checkpoint_safe"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    @_serialized
    def get_idempotency(self, idempotency_key: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_mission_idempotency WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if row is None:
            return None
        return {
            "idempotency_key": row["idempotency_key"],
            "action": row["action"],
            "mission_id": row["mission_id"],
            "result_ref": row["result_ref"],
            "created_at": row["created_at"],
        }

    @_serialized
    def save_idempotency(
        self,
        idempotency_key: str,
        action: str,
        mission_id: str,
        result_ref: str | None = None,
    ) -> None:
        self._conn.execute(
            """
            INSERT OR IGNORE INTO civitas_mission_idempotency (
                idempotency_key, action, mission_id, result_ref, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (idempotency_key, action, mission_id, result_ref, _utc_now()),
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Resource Reservations
    # ------------------------------------------------------------------
    @_serialized
    def save_reservation(self, r: ResourceReservation) -> ResourceReservation:
        self._conn.execute(
            """
            INSERT INTO civitas_mission_reservations (
                reservation_id, mission_id, assignment_id, proposal_id,
                amount, status, reason, settled_at, released_at, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reservation_id) DO UPDATE SET
                amount = excluded.amount,
                status = excluded.status,
                reason = excluded.reason,
                settled_at = excluded.settled_at,
                released_at = excluded.released_at,
                updated_at = excluded.updated_at
            """,
            (
                r.reservation_id,
                r.mission_id,
                r.assignment_id,
                r.proposal_id,
                r.amount,
                r.status,
                r.reason,
                r.settled_at,
                r.released_at,
                r.created_at,
                r.updated_at,
            ),
        )
        self._conn.commit()
        return r

    @_serialized
    def _row_to_reservation(self, row: sqlite3.Row) -> ResourceReservation:
        return ResourceReservation(
            reservation_id=row["reservation_id"],
            mission_id=row["mission_id"],
            assignment_id=row["assignment_id"],
            proposal_id=row["proposal_id"],
            amount=int(row["amount"]),
            status=row["status"],
            reason=row["reason"] or "",
            settled_at=row["settled_at"],
            released_at=row["released_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @_serialized
    def get_reservation(self, reservation_id: str) -> ResourceReservation | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_mission_reservations WHERE reservation_id = ?",
            (reservation_id,),
        ).fetchone()
        return self._row_to_reservation(row) if row is not None else None

    @_serialized
    def list_reservations(self, mission_id: str) -> list[ResourceReservation]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mission_reservations WHERE mission_id = ? ORDER BY created_at ASC",
            (mission_id,),
        ).fetchall()
        return [self._row_to_reservation(r) for r in rows]

    # ------------------------------------------------------------------
    # Capability History, Standing (0-100), Withheld Claims & Replay Nonces
    # ------------------------------------------------------------------
    @_serialized
    def get_agent_standing(self, workspace_id: str, agent_id: str) -> int:
        row = self._conn.execute(
            """
            SELECT after_standing FROM civitas_capability_history
            WHERE workspace_id = ? AND agent_id = ?
            ORDER BY rowid DESC LIMIT 1
            """,
            (workspace_id, agent_id),
        ).fetchone()
        if row is None:
            return 50
        return max(0, min(100, int(row["after_standing"])))

    @_serialized
    def list_workspace_standings(self, workspace_id: str) -> dict[str, int]:
        rows = self._conn.execute(
            """
            SELECT agent_id, after_standing
            FROM civitas_capability_history
            WHERE workspace_id = ?
            ORDER BY rowid ASC
            """,
            (workspace_id,),
        ).fetchall()
        standings: dict[str, int] = {}
        for r in rows:
            standings[r["agent_id"]] = max(0, min(100, int(r["after_standing"])))
        return standings

    @_serialized
    def append_capability_history(
        self,
        *,
        entry_id: str,
        workspace_id: str,
        agent_id: str,
        agent_handle: str,
        agent_owner: str,
        mission_id: str | None,
        assignment_id: str | None,
        obligation: str,
        evidence: dict[str, Any],
        attribution: str,
        reason: str,
        delta: int,
        controlled_fault: bool = False,
        idempotency_key: str | None = None,
    ) -> tuple[CapabilityHistoryEntry, bool]:
        if idempotency_key:
            existing = self._conn.execute(
                "SELECT * FROM civitas_capability_history WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing is not None:
                return (self._row_to_capability_entry(existing), False)

        before = self.get_agent_standing(workspace_id, agent_id)
        after = max(0, min(100, before + int(delta)))
        now = _utc_now()
        self._conn.execute(
            """
            INSERT INTO civitas_capability_history (
                entry_id, workspace_id, agent_id, agent_handle, agent_owner,
                mission_id, assignment_id, obligation, evidence_json, attribution,
                reason, delta, before_standing, after_standing, controlled_fault,
                idempotency_key, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                workspace_id,
                agent_id,
                agent_handle,
                agent_owner,
                mission_id,
                assignment_id,
                obligation,
                json.dumps(evidence),
                attribution,
                reason,
                int(delta),
                before,
                after,
                int(controlled_fault),
                idempotency_key,
                now,
            ),
        )
        self._conn.commit()
        return (
            CapabilityHistoryEntry(
                entry_id=entry_id,
                workspace_id=workspace_id,
                agent_id=agent_id,
                agent_handle=agent_handle,
                agent_owner=agent_owner,
                mission_id=mission_id,
                assignment_id=assignment_id,
                obligation=obligation,
                evidence=evidence,
                attribution=attribution,
                reason=reason,
                delta=int(delta),
                before_standing=before,
                after_standing=after,
                controlled_fault=controlled_fault,
                created_at=now,
            ),
            True,
        )

    def _row_to_capability_entry(self, row: sqlite3.Row) -> CapabilityHistoryEntry:
        return CapabilityHistoryEntry(
            entry_id=row["entry_id"],
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            agent_handle=row["agent_handle"],
            agent_owner=row["agent_owner"],
            mission_id=row["mission_id"],
            assignment_id=row["assignment_id"],
            obligation=row["obligation"],
            evidence=json.loads(row["evidence_json"]),
            attribution=row["attribution"],
            reason=row["reason"],
            delta=int(row["delta"]),
            before_standing=int(row["before_standing"]),
            after_standing=int(row["after_standing"]),
            controlled_fault=bool(row["controlled_fault"]),
            created_at=row["created_at"],
        )

    @_serialized
    def list_capability_history(
        self,
        workspace_id: str,
        *,
        agent_id: str | None = None,
        mission_id: str | None = None,
    ) -> list[CapabilityHistoryEntry]:
        clauses = ["workspace_id = ?"]
        params: list[Any] = [workspace_id]
        if agent_id:
            clauses.append("agent_id = ?")
            params.append(agent_id)
        if mission_id:
            clauses.append("mission_id = ?")
            params.append(mission_id)
        sql = f"SELECT * FROM civitas_capability_history WHERE {' AND '.join(clauses)} ORDER BY rowid ASC"
        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_capability_entry(r) for r in rows]

    @_serialized
    def save_withheld_claim(self, claim: WithheldClaimRecord) -> WithheldClaimRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_withheld_claims (
                claim_id, mission_id, assignment_id, agent_id, agent_handle,
                claim_type, claimed_summary, discrepancy, controlled_fault,
                replacement_assignment_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(claim_id) DO UPDATE SET
                replacement_assignment_id = excluded.replacement_assignment_id
            """,
            (
                claim.claim_id,
                claim.mission_id,
                claim.assignment_id,
                claim.agent_id,
                claim.agent_handle,
                claim.claim_type,
                claim.claimed_summary,
                claim.discrepancy,
                int(claim.controlled_fault),
                claim.replacement_assignment_id,
                claim.created_at,
            ),
        )
        self._conn.commit()
        return claim

    @_serialized
    def list_withheld_claims(self, mission_id: str) -> list[WithheldClaimRecord]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_withheld_claims WHERE mission_id = ? ORDER BY rowid ASC",
            (mission_id,),
        ).fetchall()
        return [
            WithheldClaimRecord(
                claim_id=r["claim_id"],
                mission_id=r["mission_id"],
                assignment_id=r["assignment_id"],
                agent_id=r["agent_id"],
                agent_handle=r["agent_handle"],
                claim_type=r["claim_type"],
                claimed_summary=r["claimed_summary"],
                discrepancy=r["discrepancy"],
                controlled_fault=bool(r["controlled_fault"]),
                replacement_assignment_id=r["replacement_assignment_id"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    @_serialized
    def record_submission_nonce(
        self,
        mission_id: str,
        assignment_id: str,
        nonce: str,
        message_id: str,
    ) -> bool:
        nonce_key = f"{mission_id}:{assignment_id}:{nonce}"
        existing = self._conn.execute(
            "SELECT 1 FROM civitas_submission_nonces WHERE nonce_key = ?",
            (nonce_key,),
        ).fetchone()
        if existing is not None:
            return False
        self._conn.execute(
            """
            INSERT INTO civitas_submission_nonces (nonce_key, mission_id, assignment_id, message_id, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (nonce_key, mission_id, assignment_id, message_id, _utc_now()),
        )
        self._conn.commit()
        return True

    @_serialized
    def close(self) -> None:
        self._conn.close()
