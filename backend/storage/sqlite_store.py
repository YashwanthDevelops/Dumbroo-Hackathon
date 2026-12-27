from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from backend.domain.models import LedgerEntry, RunEvent, RunState


class SQLiteRunStore:
    """Lightweight SQLite store for persisting run state, ordered events, and ledger entries."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                scenario_id TEXT NOT NULL,
                status TEXT NOT NULL,
                state_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS run_events (
                run_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                event_json TEXT NOT NULL,
                PRIMARY KEY (run_id, seq)
            );

            CREATE TABLE IF NOT EXISTS ledger_entries (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                obligation_id TEXT,
                entry_json TEXT NOT NULL,
                UNIQUE (run_id, obligation_id, agent_id)
            );
            """
        )
        self._conn.commit()

    def save_run(self, state: RunState) -> None:
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO runs (run_id, scenario_id, status, state_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                status = excluded.status,
                state_json = excluded.state_json
            """,
            (state.run_id, state.scenario_id, state.status.value, state.model_dump_json()),
        )
        for ev in state.events:
            cur.execute(
                """
                INSERT OR IGNORE INTO run_events (run_id, seq, event_json)
                VALUES (?, ?, ?)
                """,
                (state.run_id, ev.seq, ev.model_dump_json()),
            )
        for entry in state.ledger:
            cur.execute(
                """
                INSERT OR IGNORE INTO ledger_entries (id, run_id, agent_id, obligation_id, entry_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (entry.id, entry.run_id, entry.agent_id, entry.obligation_id, entry.model_dump_json()),
            )
        self._conn.commit()

    def load_run(self, run_id: str) -> RunState | None:
        row = self._conn.execute(
            "SELECT state_json FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            return None
        return RunState.model_validate_json(row["state_json"])

    def load_events(self, run_id: str) -> list[RunEvent]:
        rows = self._conn.execute(
            "SELECT event_json FROM run_events WHERE run_id = ? ORDER BY seq ASC",
            (run_id,),
        ).fetchall()
        return [RunEvent.model_validate_json(r["event_json"]) for r in rows]

    def load_ledger(self, run_id: str) -> list[LedgerEntry]:
        rows = self._conn.execute(
            "SELECT entry_json FROM ledger_entries WHERE run_id = ? ORDER BY rowid ASC",
            (run_id,),
        ).fetchall()
        return [LedgerEntry.model_validate_json(r["entry_json"]) for r in rows]

    def close(self) -> None:
        self._conn.close()
