from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from functools import wraps
from pathlib import Path
from typing import Any

from backend.civitas.models import (
    AgentRecord,
    AvatarSpec,
    HistoricalPerformance,
    SkillAssessment,
    WorkingPreferences,
    WorkspaceRecord,
)


def _serialized(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return run


class CivitasStore:
    """SQLite persistence layer for Civitas workspaces, agents, secrets, and replay nonces.

    Signing secrets are stored in a dedicated table and never serialized into AgentRecord,
    logs, or workspace exports.
    """

    SCHEMA_VERSION = 1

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

    @property
    def db_path(self) -> str:
        return self._db_path

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS civitas_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_workspaces (
                workspace_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                description TEXT NOT NULL,
                is_sample_seeded INTEGER NOT NULL DEFAULT 0,
                sample_label TEXT,
                onboarding_dismissed INTEGER NOT NULL DEFAULT 0,
                reset_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_agents (
                agent_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                handle TEXT NOT NULL,
                display_name TEXT NOT NULL,
                avatar_json TEXT NOT NULL,
                agent_owner TEXT NOT NULL,
                kind TEXT NOT NULL,
                instructions TEXT NOT NULL,
                model_preference TEXT NOT NULL,
                working_preferences_json TEXT NOT NULL,
                availability TEXT NOT NULL,
                declared_skills_json TEXT NOT NULL,
                assessed_skills_json TEXT NOT NULL,
                historical_performance_json TEXT NOT NULL,
                approved_tools_json TEXT NOT NULL,
                approved_knowledge_collections_json TEXT NOT NULL,
                is_sample INTEGER NOT NULL DEFAULT 0,
                sample_label TEXT,
                identity_fingerprint TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (workspace_id, handle),
                FOREIGN KEY (workspace_id) REFERENCES civitas_workspaces(workspace_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_agent_secrets (
                agent_id TEXT PRIMARY KEY,
                hmac_secret_hex TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (agent_id) REFERENCES civitas_agents(agent_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_seen_nonces (
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                nonce TEXT NOT NULL,
                message_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY (workspace_id, agent_id, nonce)
            );

            CREATE INDEX IF NOT EXISTS idx_civitas_agents_workspace
                ON civitas_agents(workspace_id);
            CREATE INDEX IF NOT EXISTS idx_civitas_agents_owner
                ON civitas_agents(workspace_id, agent_owner);
            """
        )
        cur.execute(
            "INSERT OR REPLACE INTO civitas_meta (key, value) VALUES ('schema_version', ?)",
            (str(self.SCHEMA_VERSION),),
        )
        self._conn.commit()

    @_serialized
    def check_writable(self) -> tuple[bool, str]:
        try:
            self._conn.execute(
                "INSERT OR REPLACE INTO civitas_meta (key, value) VALUES ('last_health_check', datetime('now'))"
            )
            self._conn.commit()
            return True, "SQLite storage is writable"
        except sqlite3.Error as exc:
            return False, f"SQLite write failed: {exc}"

    # ------------------------------------------------------------------
    # Workspaces
    # ------------------------------------------------------------------
    @_serialized
    def _row_to_workspace(self, row: sqlite3.Row) -> WorkspaceRecord:
        count_row = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM civitas_agents WHERE workspace_id = ?",
            (row["workspace_id"],),
        ).fetchone()
        return WorkspaceRecord(
            workspace_id=row["workspace_id"],
            name=row["name"],
            kind=row["kind"],
            description=row["description"],
            is_sample_seeded=bool(row["is_sample_seeded"]),
            sample_label=row["sample_label"],
            onboarding_dismissed=bool(row["onboarding_dismissed"]),
            reset_count=int(row["reset_count"]),
            agent_count=int(count_row["cnt"]) if count_row else 0,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @_serialized
    def upsert_workspace(self, ws: WorkspaceRecord) -> WorkspaceRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_workspaces (
                workspace_id, name, kind, description, is_sample_seeded, sample_label,
                onboarding_dismissed, reset_count, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id) DO UPDATE SET
                name = excluded.name,
                description = excluded.description,
                is_sample_seeded = excluded.is_sample_seeded,
                sample_label = excluded.sample_label,
                onboarding_dismissed = excluded.onboarding_dismissed,
                reset_count = excluded.reset_count,
                updated_at = excluded.updated_at
            """,
            (
                ws.workspace_id,
                ws.name,
                ws.kind,
                ws.description,
                int(ws.is_sample_seeded),
                ws.sample_label,
                int(ws.onboarding_dismissed),
                ws.reset_count,
                ws.created_at,
                ws.updated_at,
            ),
        )
        self._conn.commit()
        loaded = self.get_workspace(ws.workspace_id)
        assert loaded is not None
        return loaded

    @_serialized
    def get_workspace(self, workspace_id: str) -> WorkspaceRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_workspaces WHERE workspace_id = ?",
            (workspace_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_workspace(row)

    @_serialized
    def list_workspaces(self) -> list[WorkspaceRecord]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_workspaces ORDER BY created_at ASC, workspace_id ASC"
        ).fetchall()
        return [self._row_to_workspace(r) for r in rows]

    @_serialized
    def clear_workspace_agents(self, workspace_id: str) -> None:
        self._conn.execute(
            "DELETE FROM civitas_seen_nonces WHERE workspace_id = ?",
            (workspace_id,),
        )
        self._conn.execute(
            "DELETE FROM civitas_agents WHERE workspace_id = ?",
            (workspace_id,),
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Agents & secrets
    # ------------------------------------------------------------------
    @_serialized
    def _row_to_agent(self, row: sqlite3.Row) -> AgentRecord:
        return AgentRecord(
            agent_id=row["agent_id"],
            workspace_id=row["workspace_id"],
            handle=row["handle"],
            display_name=row["display_name"],
            avatar=AvatarSpec.model_validate_json(row["avatar_json"]),
            agent_owner=row["agent_owner"],
            kind=row["kind"],
            instructions=row["instructions"],
            model_preference=row["model_preference"],
            working_preferences=WorkingPreferences.model_validate_json(
                row["working_preferences_json"]
            ),
            availability=row["availability"],
            declared_skills=json.loads(row["declared_skills_json"]),
            assessed_skills=[
                SkillAssessment.model_validate(item)
                for item in json.loads(row["assessed_skills_json"])
            ],
            historical_performance=HistoricalPerformance.model_validate_json(
                row["historical_performance_json"]
            ),
            approved_tools=json.loads(row["approved_tools_json"]),
            approved_knowledge_collections=json.loads(
                row["approved_knowledge_collections_json"]
            ),
            is_sample=bool(row["is_sample"]),
            sample_label=row["sample_label"],
            identity_fingerprint=row["identity_fingerprint"],
            version=int(row["version"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @_serialized
    def save_agent(self, agent: AgentRecord, secret_bytes: bytes | None = None) -> AgentRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_agents (
                agent_id, workspace_id, handle, display_name, avatar_json,
                agent_owner, kind, instructions, model_preference,
                working_preferences_json, availability, declared_skills_json,
                assessed_skills_json, historical_performance_json,
                approved_tools_json, approved_knowledge_collections_json,
                is_sample, sample_label, identity_fingerprint, version,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(agent_id) DO UPDATE SET
                display_name = excluded.display_name,
                avatar_json = excluded.avatar_json,
                kind = excluded.kind,
                instructions = excluded.instructions,
                model_preference = excluded.model_preference,
                working_preferences_json = excluded.working_preferences_json,
                availability = excluded.availability,
                declared_skills_json = excluded.declared_skills_json,
                assessed_skills_json = excluded.assessed_skills_json,
                historical_performance_json = excluded.historical_performance_json,
                approved_tools_json = excluded.approved_tools_json,
                approved_knowledge_collections_json = excluded.approved_knowledge_collections_json,
                version = excluded.version,
                updated_at = excluded.updated_at
            """,
            (
                agent.agent_id,
                agent.workspace_id,
                agent.handle,
                agent.display_name,
                agent.avatar.model_dump_json(),
                agent.agent_owner,
                agent.kind,
                agent.instructions,
                agent.model_preference,
                agent.working_preferences.model_dump_json(),
                agent.availability,
                json.dumps(agent.declared_skills),
                json.dumps([s.model_dump() for s in agent.assessed_skills]),
                agent.historical_performance.model_dump_json(),
                json.dumps(agent.approved_tools),
                json.dumps(agent.approved_knowledge_collections),
                int(agent.is_sample),
                agent.sample_label,
                agent.identity_fingerprint,
                agent.version,
                agent.created_at,
                agent.updated_at,
            ),
        )
        if secret_bytes is not None:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO civitas_agent_secrets (agent_id, hmac_secret_hex, created_at)
                VALUES (?, ?, ?)
                """,
                (agent.agent_id, secret_bytes.hex(), agent.created_at),
            )
        self._conn.commit()
        loaded = self.get_agent(agent.agent_id)
        assert loaded is not None
        return loaded

    @_serialized
    def get_agent(self, agent_id: str) -> AgentRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_agents WHERE agent_id = ?",
            (agent_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_agent(row)

    @_serialized
    def get_agent_by_handle(self, workspace_id: str, handle: str) -> AgentRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_agents WHERE workspace_id = ? AND lower(handle) = lower(?)",
            (workspace_id, handle),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_agent(row)

    @_serialized
    def get_agent_secret(self, agent_id: str) -> bytes | None:
        row = self._conn.execute(
            "SELECT hmac_secret_hex FROM civitas_agent_secrets WHERE agent_id = ?",
            (agent_id,),
        ).fetchone()
        if row is None:
            return None
        return bytes.fromhex(row["hmac_secret_hex"])

    @_serialized
    def list_agents(self, workspace_id: str | None = None) -> list[AgentRecord]:
        if workspace_id:
            rows = self._conn.execute(
                "SELECT * FROM civitas_agents WHERE workspace_id = ? ORDER BY created_at ASC, handle ASC",
                (workspace_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_agents ORDER BY workspace_id ASC, created_at ASC, handle ASC"
            ).fetchall()
        return [self._row_to_agent(r) for r in rows]

    @_serialized
    def has_seen_nonce(self, workspace_id: str, agent_id: str, nonce: str, message_id: str) -> bool:
        row = self._conn.execute(
            """
            SELECT 1 FROM civitas_seen_nonces
            WHERE (workspace_id = ? AND agent_id = ? AND nonce = ?)
               OR message_id = ?
            LIMIT 1
            """,
            (workspace_id, agent_id, nonce, message_id),
        ).fetchone()
        return row is not None

    @_serialized
    def record_nonce(
        self, workspace_id: str, agent_id: str, nonce: str, message_id: str, recorded_at: str
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO civitas_seen_nonces (workspace_id, agent_id, nonce, message_id, recorded_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (workspace_id, agent_id, nonce, message_id, recorded_at),
        )
        self._conn.commit()

    @_serialized
    def stats(self) -> dict[str, Any]:
        ws_cnt = self._conn.execute("SELECT COUNT(*) AS c FROM civitas_workspaces").fetchone()["c"]
        ag_cnt = self._conn.execute("SELECT COUNT(*) AS c FROM civitas_agents").fetchone()["c"]
        nonce_cnt = self._conn.execute("SELECT COUNT(*) AS c FROM civitas_seen_nonces").fetchone()["c"]
        return {
            "schema_version": self.SCHEMA_VERSION,
            "workspaces_count": int(ws_cnt),
            "agents_count": int(ag_cnt),
            "verified_nonces_count": int(nonce_cnt),
        }

    @staticmethod
    def fingerprint_for_secret(secret_bytes: bytes) -> str:
        return hashlib.sha256(secret_bytes).hexdigest()[:16]

    @_serialized
    def close(self) -> None:
        self._conn.close()
