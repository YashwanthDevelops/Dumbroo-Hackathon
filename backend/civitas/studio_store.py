from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from backend.civitas.studio_models import (
    AgentConfigSnapshot,
    AgentMemoryRecord,
    AgentVersionRecord,
    AssessmentCheckDetail,
    AssessmentRunRecord,
    KnowledgeChunk,
    KnowledgeCollectionRecord,
    KnowledgeDocumentRecord,
    WorkflowRecord,
    WorkflowStep,
)


class CivitasStudioStore:
    """SQLite persistence for Agent Studio drafts/versions, assessments, private knowledge,
    agent memories, and versioned workflows.
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS civitas_agent_versions (
                version_id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                version_number INTEGER NOT NULL,
                status TEXT NOT NULL,
                label TEXT NOT NULL DEFAULT '',
                change_note TEXT NOT NULL DEFAULT '',
                actor_owner TEXT NOT NULL,
                config_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (agent_id, version_number)
            );

            CREATE TABLE IF NOT EXISTS civitas_assessment_runs (
                assessment_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                suite_id TEXT NOT NULL,
                skill TEXT NOT NULL,
                required_tool TEXT NOT NULL,
                status TEXT NOT NULL,
                score REAL NOT NULL,
                checks_json TEXT NOT NULL,
                evidence_note TEXT NOT NULL,
                is_sample INTEGER NOT NULL DEFAULT 0,
                assessed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_knowledge_collections (
                collection_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                label TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                owner TEXT NOT NULL,
                restricted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_knowledge_documents (
                doc_id TEXT PRIMARY KEY,
                collection_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                restricted INTEGER NOT NULL DEFAULT 0,
                chunks_json TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                FOREIGN KEY (collection_id) REFERENCES civitas_knowledge_collections(collection_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_agent_memory (
                memory_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                trigger_keywords_json TEXT NOT NULL,
                rule_key TEXT NOT NULL DEFAULT '',
                rule_value_json TEXT NOT NULL,
                source_run_id TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_agent_workflows (
                row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                workflow_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                name TEXT NOT NULL,
                version INTEGER NOT NULL,
                status TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                steps_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (workflow_id, version)
            );
            """
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Agent Versions / Drafts
    # ------------------------------------------------------------------
    def _row_to_version(self, row: sqlite3.Row) -> AgentVersionRecord:
        return AgentVersionRecord(
            version_id=row["version_id"],
            agent_id=row["agent_id"],
            workspace_id=row["workspace_id"],
            version_number=int(row["version_number"]),
            status=row["status"],
            label=row["label"],
            change_note=row["change_note"],
            actor_owner=row["actor_owner"],
            config=AgentConfigSnapshot.model_validate_json(row["config_json"]),
            created_at=row["created_at"],
        )

    def next_version_number(self, agent_id: str) -> int:
        row = self._conn.execute(
            "SELECT MAX(version_number) AS max_v FROM civitas_agent_versions WHERE agent_id = ?",
            (agent_id,),
        ).fetchone()
        max_v = row["max_v"] if row and row["max_v"] is not None else 0
        return int(max_v) + 1

    def save_version(self, rec: AgentVersionRecord) -> AgentVersionRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_agent_versions (
                version_id, agent_id, workspace_id, version_number, status,
                label, change_note, actor_owner, config_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.version_id,
                rec.agent_id,
                rec.workspace_id,
                rec.version_number,
                rec.status,
                rec.label,
                rec.change_note,
                rec.actor_owner,
                rec.config.model_dump_json(),
                rec.created_at,
            ),
        )
        self._conn.commit()
        return rec

    def get_version(self, agent_id: str, version_number: int) -> AgentVersionRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_agent_versions WHERE agent_id = ? AND version_number = ?",
            (agent_id, version_number),
        ).fetchone()
        return self._row_to_version(row) if row else None

    def list_versions(self, agent_id: str) -> list[AgentVersionRecord]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_agent_versions WHERE agent_id = ? ORDER BY version_number DESC",
            (agent_id,),
        ).fetchall()
        return [self._row_to_version(r) for r in rows]

    # ------------------------------------------------------------------
    # Assessments
    # ------------------------------------------------------------------
    def _row_to_assessment(self, row: sqlite3.Row) -> AssessmentRunRecord:
        return AssessmentRunRecord(
            assessment_id=row["assessment_id"],
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            suite_id=row["suite_id"],
            skill=row["skill"],
            required_tool=row["required_tool"],
            status=row["status"],
            score=float(row["score"]),
            checks=[
                AssessmentCheckDetail.model_validate(c)
                for c in json.loads(row["checks_json"])
            ],
            evidence_note=row["evidence_note"],
            is_sample=bool(row["is_sample"]),
            assessed_at=row["assessed_at"],
        )

    def save_assessment(self, rec: AssessmentRunRecord) -> AssessmentRunRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_assessment_runs (
                assessment_id, workspace_id, agent_id, suite_id, skill,
                required_tool, status, score, checks_json, evidence_note,
                is_sample, assessed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.assessment_id,
                rec.workspace_id,
                rec.agent_id,
                rec.suite_id,
                rec.skill,
                rec.required_tool,
                rec.status,
                rec.score,
                json.dumps([c.model_dump() for c in rec.checks]),
                rec.evidence_note,
                int(rec.is_sample),
                rec.assessed_at,
            ),
        )
        self._conn.commit()
        return rec

    def list_assessments(self, agent_id: str) -> list[AssessmentRunRecord]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_assessment_runs WHERE agent_id = ? ORDER BY assessed_at DESC",
            (agent_id,),
        ).fetchall()
        return [self._row_to_assessment(r) for r in rows]

    # ------------------------------------------------------------------
    # Knowledge Collections & Documents
    # ------------------------------------------------------------------
    def _row_to_collection(self, row: sqlite3.Row) -> KnowledgeCollectionRecord:
        cnt = self._conn.execute(
            "SELECT COUNT(*) AS c FROM civitas_knowledge_documents WHERE collection_id = ?",
            (row["collection_id"],),
        ).fetchone()["c"]
        return KnowledgeCollectionRecord(
            collection_id=row["collection_id"],
            workspace_id=row["workspace_id"],
            label=row["label"],
            description=row["description"],
            owner=row["owner"],
            restricted=bool(row["restricted"]),
            document_count=int(cnt),
            created_at=row["created_at"],
        )

    def save_collection(self, rec: KnowledgeCollectionRecord) -> KnowledgeCollectionRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_knowledge_collections (
                collection_id, workspace_id, label, description, owner, restricted, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(collection_id) DO UPDATE SET
                label = excluded.label,
                description = excluded.description,
                restricted = excluded.restricted
            """,
            (
                rec.collection_id,
                rec.workspace_id,
                rec.label,
                rec.description,
                rec.owner,
                int(rec.restricted),
                rec.created_at,
            ),
        )
        self._conn.commit()
        loaded = self.get_collection(rec.collection_id)
        assert loaded is not None
        return loaded

    def get_collection(self, collection_id: str) -> KnowledgeCollectionRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_knowledge_collections WHERE collection_id = ?",
            (collection_id,),
        ).fetchone()
        return self._row_to_collection(row) if row else None

    def list_collections(self, workspace_id: str | None = None) -> list[KnowledgeCollectionRecord]:
        if workspace_id:
            rows = self._conn.execute(
                "SELECT * FROM civitas_knowledge_collections WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_knowledge_collections ORDER BY created_at DESC"
            ).fetchall()
        return [self._row_to_collection(r) for r in rows]

    def _row_to_document(self, row: sqlite3.Row) -> KnowledgeDocumentRecord:
        chunks = [
            KnowledgeChunk.model_validate(c)
            for c in json.loads(row["chunks_json"])
        ]
        return KnowledgeDocumentRecord(
            doc_id=row["doc_id"],
            collection_id=row["collection_id"],
            workspace_id=row["workspace_id"],
            title=row["title"],
            content=row["content"],
            restricted=bool(row["restricted"]),
            chunk_count=len(chunks),
            chunks=chunks,
            uploaded_at=row["uploaded_at"],
        )

    def save_document(self, doc: KnowledgeDocumentRecord) -> KnowledgeDocumentRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_knowledge_documents (
                doc_id, collection_id, workspace_id, title, content, restricted, chunks_json, uploaded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.doc_id,
                doc.collection_id,
                doc.workspace_id,
                doc.title,
                doc.content,
                int(doc.restricted),
                json.dumps([c.model_dump() for c in doc.chunks]),
                doc.uploaded_at,
            ),
        )
        self._conn.commit()
        return doc

    def list_documents(
        self, workspace_id: str, collection_ids: list[str] | None = None
    ) -> list[KnowledgeDocumentRecord]:
        if collection_ids is not None:
            if not collection_ids:
                return []
            placeholders = ",".join("?" for _ in collection_ids)
            rows = self._conn.execute(
                f"""
                SELECT * FROM civitas_knowledge_documents
                WHERE workspace_id = ? AND collection_id IN ({placeholders})
                ORDER BY uploaded_at DESC
                """,
                [workspace_id, *collection_ids],
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_knowledge_documents WHERE workspace_id = ? ORDER BY uploaded_at DESC",
                (workspace_id,),
            ).fetchall()
        return [self._row_to_document(r) for r in rows]

    # ------------------------------------------------------------------
    # Persistent Agent Memory
    # ------------------------------------------------------------------
    def _row_to_memory(self, row: sqlite3.Row) -> AgentMemoryRecord:
        return AgentMemoryRecord(
            memory_id=row["memory_id"],
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            kind=row["kind"],
            title=row["title"],
            content=row["content"],
            trigger_keywords=json.loads(row["trigger_keywords_json"]),
            rule_key=row["rule_key"],
            rule_value=json.loads(row["rule_value_json"]),
            source_run_id=row["source_run_id"],
            active=bool(row["active"]),
            created_at=row["created_at"],
        )

    def save_memory(self, mem: AgentMemoryRecord) -> AgentMemoryRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_agent_memory (
                memory_id, workspace_id, agent_id, kind, title, content,
                trigger_keywords_json, rule_key, rule_value_json,
                source_run_id, active, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mem.memory_id,
                mem.workspace_id,
                mem.agent_id,
                mem.kind,
                mem.title,
                mem.content,
                json.dumps(mem.trigger_keywords),
                mem.rule_key,
                json.dumps(mem.rule_value),
                mem.source_run_id,
                int(mem.active),
                mem.created_at,
            ),
        )
        self._conn.commit()
        return mem

    def list_memories(self, agent_id: str, active_only: bool = True) -> list[AgentMemoryRecord]:
        if active_only:
            rows = self._conn.execute(
                "SELECT * FROM civitas_agent_memory WHERE agent_id = ? AND active = 1 ORDER BY created_at DESC",
                (agent_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_agent_memory WHERE agent_id = ? ORDER BY created_at DESC",
                (agent_id,),
            ).fetchall()
        return [self._row_to_memory(r) for r in rows]

    def deactivate_memory(self, memory_id: str) -> bool:
        cur = self._conn.execute(
            "UPDATE civitas_agent_memory SET active = 0 WHERE memory_id = ?",
            (memory_id,),
        )
        self._conn.commit()
        return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Versioned Workflows
    # ------------------------------------------------------------------
    def _row_to_workflow(self, row: sqlite3.Row) -> WorkflowRecord:
        return WorkflowRecord(
            workflow_id=row["workflow_id"],
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            name=row["name"],
            version=int(row["version"]),
            status=row["status"],
            description=row["description"],
            steps=[WorkflowStep.model_validate(s) for s in json.loads(row["steps_json"])],
            created_at=row["created_at"],
        )

    def next_workflow_version(self, workflow_id: str) -> int:
        row = self._conn.execute(
            "SELECT MAX(version) AS max_v FROM civitas_agent_workflows WHERE workflow_id = ?",
            (workflow_id,),
        ).fetchone()
        max_v = row["max_v"] if row and row["max_v"] is not None else 0
        return int(max_v) + 1

    def save_workflow(self, wf: WorkflowRecord) -> WorkflowRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_agent_workflows (
                workflow_id, workspace_id, agent_id, name, version,
                status, description, steps_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                wf.workflow_id,
                wf.workspace_id,
                wf.agent_id,
                wf.name,
                wf.version,
                wf.status,
                wf.description,
                json.dumps([s.model_dump() for s in wf.steps]),
                wf.created_at,
            ),
        )
        self._conn.commit()
        return wf

    def list_workflows(self, agent_id: str) -> list[WorkflowRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_agent_workflows
            WHERE agent_id = ?
            ORDER BY workflow_id ASC, version DESC
            """,
            (agent_id,),
        ).fetchall()
        return [self._row_to_workflow(r) for r in rows]

    def close(self) -> None:
        self._conn.close()
