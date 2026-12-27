from __future__ import annotations

import json
import sqlite3
import threading
from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.civitas.mission_control_models import (
    ArtifactFinding,
    MissionArtifactVersion,
    MissionControlEvent,
    MissionControlMetadata,
    MissionIntervention,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _serialized(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return run


class MissionControlStore:
    """SQLite persistence for Live Mission Control state, interventions,
    versioned artifacts, and reconnect-safe ordered control events.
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
            CREATE TABLE IF NOT EXISTS civitas_mc_state (
                mission_id TEXT PRIMARY KEY,
                operation_mode TEXT NOT NULL DEFAULT 'supervised',
                paused INTEGER NOT NULL DEFAULT 0,
                stopped_at TEXT,
                reputation_frozen INTEGER NOT NULL DEFAULT 0,
                credit_frozen INTEGER NOT NULL DEFAULT 0,
                revoked_agent_ids_json TEXT NOT NULL DEFAULT '[]',
                late_replies_blocked_json TEXT NOT NULL DEFAULT '[]',
                chart_generation_stopped INTEGER NOT NULL DEFAULT 0,
                last_event_seq INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_mc_interventions (
                intervention_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                intervention_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                reason TEXT NOT NULL,
                target_id TEXT,
                before_state_json TEXT NOT NULL DEFAULT '{}',
                after_state_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_mc_artifacts (
                artifact_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                filename TEXT NOT NULL,
                content_type TEXT NOT NULL,
                format TEXT NOT NULL,
                content TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                authors_json TEXT NOT NULL DEFAULT '[]',
                sources_json TEXT NOT NULL DEFAULT '[]',
                calculation_refs_json TEXT NOT NULL DEFAULT '[]',
                findings_json TEXT NOT NULL DEFAULT '[]',
                acceptance_status TEXT NOT NULL,
                parent_artifact_id TEXT,
                plan_version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                UNIQUE (mission_id, version)
            );

            CREATE TABLE IF NOT EXISTS civitas_mc_events (
                event_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                summary TEXT NOT NULL,
                card_kind TEXT,
                linked_agent_id TEXT,
                linked_assignment_id TEXT,
                linked_artifact_id TEXT,
                linked_proposal_id TEXT,
                source_mode TEXT NOT NULL DEFAULT 'keyless_deterministic',
                latency_ms INTEGER NOT NULL DEFAULT 0,
                elapsed_ms INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                UNIQUE (mission_id, seq)
            );

            CREATE INDEX IF NOT EXISTS idx_mc_interventions_mission
                ON civitas_mc_interventions(mission_id, created_at ASC);
            CREATE INDEX IF NOT EXISTS idx_mc_artifacts_mission
                ON civitas_mc_artifacts(mission_id, version DESC);
            CREATE INDEX IF NOT EXISTS idx_mc_events_mission
                ON civitas_mc_events(mission_id, seq ASC);
            """
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Control metadata
    # ------------------------------------------------------------------
    @_serialized
    def get_metadata(self, mission_id: str) -> MissionControlMetadata:
        row = self._conn.execute(
            "SELECT * FROM civitas_mc_state WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        if not row:
            meta = MissionControlMetadata(mission_id=mission_id, updated_at=_utc_now())
            return self.save_metadata(meta)
        return MissionControlMetadata(
            mission_id=row["mission_id"],
            operation_mode=row["operation_mode"],
            paused=bool(row["paused"]),
            stopped_at=row["stopped_at"],
            reputation_frozen=bool(row["reputation_frozen"]),
            credit_frozen=bool(row["credit_frozen"]),
            revoked_agent_ids=json.loads(row["revoked_agent_ids_json"]),
            late_replies_blocked=json.loads(row["late_replies_blocked_json"]),
            chart_generation_stopped=bool(row["chart_generation_stopped"]),
            last_event_seq=int(row["last_event_seq"]),
            updated_at=row["updated_at"],
        )

    @_serialized
    def save_metadata(self, meta: MissionControlMetadata) -> MissionControlMetadata:
        self._conn.execute(
            """
            INSERT INTO civitas_mc_state (
                mission_id, operation_mode, paused, stopped_at,
                reputation_frozen, credit_frozen, revoked_agent_ids_json,
                late_replies_blocked_json, chart_generation_stopped,
                last_event_seq, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(mission_id) DO UPDATE SET
                operation_mode = excluded.operation_mode,
                paused = excluded.paused,
                stopped_at = excluded.stopped_at,
                reputation_frozen = excluded.reputation_frozen,
                credit_frozen = excluded.credit_frozen,
                revoked_agent_ids_json = excluded.revoked_agent_ids_json,
                late_replies_blocked_json = excluded.late_replies_blocked_json,
                chart_generation_stopped = excluded.chart_generation_stopped,
                last_event_seq = excluded.last_event_seq,
                updated_at = excluded.updated_at
            """,
            (
                meta.mission_id,
                meta.operation_mode,
                int(meta.paused),
                meta.stopped_at,
                int(meta.reputation_frozen),
                int(meta.credit_frozen),
                json.dumps(meta.revoked_agent_ids),
                json.dumps(meta.late_replies_blocked),
                int(meta.chart_generation_stopped),
                meta.last_event_seq,
                meta.updated_at,
            ),
        )
        self._conn.commit()
        return meta

    # ------------------------------------------------------------------
    # Interventions
    # ------------------------------------------------------------------
    @_serialized
    def save_intervention(self, item: MissionIntervention) -> MissionIntervention:
        self._conn.execute(
            """
            INSERT INTO civitas_mc_interventions (
                intervention_id, mission_id, intervention_type, actor, reason,
                target_id, before_state_json, after_state_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item.intervention_id,
                item.mission_id,
                item.intervention_type,
                item.actor,
                item.reason,
                item.target_id,
                json.dumps(item.before_state),
                json.dumps(item.after_state),
                item.created_at,
            ),
        )
        self._conn.commit()
        return item

    @_serialized
    def list_interventions(self, mission_id: str) -> list[MissionIntervention]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mc_interventions WHERE mission_id = ? ORDER BY created_at ASC",
            (mission_id,),
        ).fetchall()
        return [
            MissionIntervention(
                intervention_id=r["intervention_id"],
                mission_id=r["mission_id"],
                intervention_type=r["intervention_type"],
                actor=r["actor"],
                reason=r["reason"],
                target_id=r["target_id"],
                before_state=json.loads(r["before_state_json"]),
                after_state=json.loads(r["after_state_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Artifacts
    # ------------------------------------------------------------------
    @_serialized
    def next_artifact_version(self, mission_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM civitas_mc_artifacts WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        return int(row["v"]) + 1 if row else 1

    def _row_to_artifact(self, r: sqlite3.Row) -> MissionArtifactVersion:
        return MissionArtifactVersion(
            artifact_id=r["artifact_id"],
            mission_id=r["mission_id"],
            version=int(r["version"]),
            title=r["title"],
            filename=r["filename"],
            content_type=r["content_type"],
            format=r["format"],
            content=r["content"],
            sha256=r["sha256"],
            authors=json.loads(r["authors_json"]),
            sources=json.loads(r["sources_json"]),
            calculation_refs=json.loads(r["calculation_refs_json"]),
            findings=[
                ArtifactFinding.model_validate(item)
                for item in json.loads(r["findings_json"])
            ],
            acceptance_status=r["acceptance_status"],
            parent_artifact_id=r["parent_artifact_id"],
            plan_version=int(r["plan_version"]),
            created_at=r["created_at"],
        )

    @_serialized
    def save_artifact(self, art: MissionArtifactVersion) -> MissionArtifactVersion:
        self._conn.execute(
            """
            INSERT INTO civitas_mc_artifacts (
                artifact_id, mission_id, version, title, filename, content_type,
                format, content, sha256, authors_json, sources_json,
                calculation_refs_json, findings_json, acceptance_status,
                parent_artifact_id, plan_version, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(artifact_id) DO UPDATE SET
                findings_json = excluded.findings_json,
                acceptance_status = excluded.acceptance_status
            """,
            (
                art.artifact_id,
                art.mission_id,
                art.version,
                art.title,
                art.filename,
                art.content_type,
                art.format,
                art.content,
                art.sha256,
                json.dumps(art.authors),
                json.dumps(art.sources),
                json.dumps(art.calculation_refs),
                json.dumps([f.model_dump() for f in art.findings]),
                art.acceptance_status,
                art.parent_artifact_id,
                art.plan_version,
                art.created_at,
            ),
        )
        self._conn.commit()
        return art

    @_serialized
    def get_artifact(self, mission_id: str, artifact_id: str) -> MissionArtifactVersion | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_mc_artifacts WHERE mission_id = ? AND artifact_id = ?",
            (mission_id, artifact_id),
        ).fetchone()
        return self._row_to_artifact(row) if row else None

    @_serialized
    def list_artifacts(self, mission_id: str) -> list[MissionArtifactVersion]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_mc_artifacts WHERE mission_id = ? ORDER BY version DESC",
            (mission_id,),
        ).fetchall()
        return [self._row_to_artifact(r) for r in rows]

    # ------------------------------------------------------------------
    # Ordered reconnect-safe events
    # ------------------------------------------------------------------
    @_serialized
    def next_event_seq(self, mission_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS s FROM civitas_mc_events WHERE mission_id = ?",
            (mission_id,),
        ).fetchone()
        return int(row["s"]) + 1 if row else 1

    @_serialized
    def save_event(self, ev: MissionControlEvent) -> MissionControlEvent:
        self._conn.execute(
            """
            INSERT INTO civitas_mc_events (
                event_id, mission_id, seq, event_type, actor, summary,
                card_kind, linked_agent_id, linked_assignment_id,
                linked_artifact_id, linked_proposal_id, source_mode,
                latency_ms, elapsed_ms, payload_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ev.event_id,
                ev.mission_id,
                ev.seq,
                ev.event_type,
                ev.actor,
                ev.summary,
                ev.card_kind,
                ev.linked_agent_id,
                ev.linked_assignment_id,
                ev.linked_artifact_id,
                ev.linked_proposal_id,
                ev.source_mode,
                ev.latency_ms,
                ev.elapsed_ms,
                json.dumps(ev.payload),
                ev.created_at,
            ),
        )
        self._conn.commit()
        return ev

    @_serialized
    def list_events(self, mission_id: str, since_seq: int = 0) -> list[MissionControlEvent]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_mc_events
            WHERE mission_id = ? AND seq > ?
            ORDER BY seq ASC
            """,
            (mission_id, since_seq),
        ).fetchall()
        return [
            MissionControlEvent(
                event_id=r["event_id"],
                mission_id=r["mission_id"],
                seq=int(r["seq"]),
                event_type=r["event_type"],
                actor=r["actor"],
                summary=r["summary"],
                card_kind=r["card_kind"],
                linked_agent_id=r["linked_agent_id"],
                linked_assignment_id=r["linked_assignment_id"],
                linked_artifact_id=r["linked_artifact_id"],
                linked_proposal_id=r["linked_proposal_id"],
                source_mode=r["source_mode"],
                latency_ms=int(r["latency_ms"]),
                elapsed_ms=int(r["elapsed_ms"]),
                payload=json.loads(r["payload_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    @_serialized
    def has_mission_event(self, mission_id: str, origin_event_id: str) -> bool:
        rows = self._conn.execute(
            "SELECT payload_json FROM civitas_mc_events WHERE mission_id = ?",
            (mission_id,),
        ).fetchall()
        for r in rows:
            try:
                p = json.loads(r["payload_json"])
                if p.get("origin_event_id") == origin_event_id:
                    return True
            except Exception:
                continue
        return False
