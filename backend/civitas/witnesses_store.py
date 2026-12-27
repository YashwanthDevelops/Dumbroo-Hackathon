from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from backend.civitas.verification_models import ReferenceCalculationSpec, ReferenceCheckReport
from backend.civitas.witnesses_models import (
    CitationCheckItem,
    ReplanCandidateEvaluation,
    ReplanEvent,
    WitnessCaseRecord,
    WitnessDisputeRecord,
    WitnessObservation,
    WitnessSubmission,
)


class CivitasWitnessesStore:
    """SQLite persistence layer for Three Witnesses cases, observations (including
    bulk mirrored copies), retained disputed submissions/corrections, disputes,
    and autonomous replanning events (#18).
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS civitas_witness_cases (
                case_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                mission_title TEXT NOT NULL,
                claim_statement TEXT NOT NULL,
                domain TEXT NOT NULL,
                scope TEXT NOT NULL,
                status TEXT NOT NULL,
                reference_spec_json TEXT NOT NULL,
                expected_value REAL NOT NULL,
                assigned_agent_id TEXT NOT NULL,
                assigned_handle TEXT NOT NULL,
                assigned_owner TEXT NOT NULL,
                failed_agent_ids_json TEXT NOT NULL DEFAULT '[]',
                revoked_agent_ids_json TEXT NOT NULL DEFAULT '[]',
                remaining_minutes INTEGER NOT NULL,
                remaining_budget INTEGER NOT NULL,
                initial_minutes INTEGER NOT NULL,
                initial_budget INTEGER NOT NULL,
                current_round INTEGER NOT NULL DEFAULT 1,
                max_dispute_rounds INTEGER NOT NULL DEFAULT 3,
                preset_kind TEXT NOT NULL DEFAULT 'custom',
                escalation_reasons_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_witness_observations (
                observation_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                source_agent_id TEXT NOT NULL,
                source_handle TEXT NOT NULL,
                source_owner TEXT NOT NULL,
                domain TEXT NOT NULL,
                claim_key TEXT NOT NULL,
                statement TEXT NOT NULL,
                polarity TEXT NOT NULL,
                origin_id TEXT NOT NULL,
                derived_from_id TEXT,
                is_copy INTEGER NOT NULL DEFAULT 0,
                copy_batch_id TEXT,
                freshness TEXT NOT NULL,
                scope TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                published_at TEXT NOT NULL,
                shared_error_tag TEXT,
                numeric_value REAL,
                unit TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (case_id) REFERENCES civitas_witness_cases(case_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_witness_obs_case
                ON civitas_witness_observations(case_id);

            CREATE TABLE IF NOT EXISTS civitas_witness_submissions (
                submission_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                round_number INTEGER NOT NULL DEFAULT 1,
                author_agent_id TEXT NOT NULL,
                author_handle TEXT NOT NULL,
                author_owner TEXT NOT NULL,
                claimed_handle TEXT NOT NULL,
                claimed_value REAL,
                cited_observation_ids_json TEXT NOT NULL DEFAULT '[]',
                narrative TEXT NOT NULL,
                attack_case_id TEXT,
                is_trusted_provider_bad_work INTEGER NOT NULL DEFAULT 0,
                supersedes_submission_id TEXT,
                reference_check_json TEXT,
                citation_checks_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL,
                retained_reason TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (case_id) REFERENCES civitas_witness_cases(case_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_witness_disputes (
                dispute_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                round_number INTEGER NOT NULL,
                submission_id TEXT,
                challenger_agent_id TEXT NOT NULL,
                challenger_handle TEXT NOT NULL,
                challenger_owner TEXT NOT NULL,
                trigger_type TEXT NOT NULL,
                attack_case_id TEXT,
                summary TEXT NOT NULL,
                findings_json TEXT NOT NULL DEFAULT '[]',
                claimed_identity TEXT,
                attributable_identity TEXT,
                wrongly_accused_penalized INTEGER NOT NULL DEFAULT 0,
                resolution_status TEXT NOT NULL DEFAULT 'open',
                correction_submission_id TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (case_id) REFERENCES civitas_witness_cases(case_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_witness_replans (
                event_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                round_number INTEGER NOT NULL,
                max_dispute_rounds INTEGER NOT NULL,
                failure_mode TEXT NOT NULL,
                failed_agent_id TEXT NOT NULL,
                failed_handle TEXT NOT NULL,
                reason TEXT NOT NULL,
                remaining_minutes_before INTEGER NOT NULL,
                remaining_minutes_after INTEGER NOT NULL,
                remaining_budget_before INTEGER NOT NULL,
                remaining_budget_after INTEGER NOT NULL,
                candidates_json TEXT NOT NULL DEFAULT '[]',
                selected_agent_id TEXT,
                selected_handle TEXT,
                outcome TEXT NOT NULL,
                escalation_reasons_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (case_id) REFERENCES civitas_witness_cases(case_id) ON DELETE CASCADE
            );
            """
        )
        self._conn.commit()

    def save_case(self, case: WitnessCaseRecord) -> None:
        self._conn.execute(
            """
            INSERT INTO civitas_witness_cases (
                case_id, workspace_id, mission_title, claim_statement, domain, scope,
                status, reference_spec_json, expected_value, assigned_agent_id,
                assigned_handle, assigned_owner, failed_agent_ids_json,
                revoked_agent_ids_json, remaining_minutes, remaining_budget,
                initial_minutes, initial_budget, current_round, max_dispute_rounds,
                preset_kind, escalation_reasons_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(case_id) DO UPDATE SET
                workspace_id = excluded.workspace_id,
                mission_title = excluded.mission_title,
                claim_statement = excluded.claim_statement,
                domain = excluded.domain,
                scope = excluded.scope,
                status = excluded.status,
                reference_spec_json = excluded.reference_spec_json,
                expected_value = excluded.expected_value,
                assigned_agent_id = excluded.assigned_agent_id,
                assigned_handle = excluded.assigned_handle,
                assigned_owner = excluded.assigned_owner,
                failed_agent_ids_json = excluded.failed_agent_ids_json,
                revoked_agent_ids_json = excluded.revoked_agent_ids_json,
                remaining_minutes = excluded.remaining_minutes,
                remaining_budget = excluded.remaining_budget,
                initial_minutes = excluded.initial_minutes,
                initial_budget = excluded.initial_budget,
                current_round = excluded.current_round,
                max_dispute_rounds = excluded.max_dispute_rounds,
                preset_kind = excluded.preset_kind,
                escalation_reasons_json = excluded.escalation_reasons_json,
                updated_at = excluded.updated_at
            """,
            (
                case.case_id,
                case.workspace_id,
                case.mission_title,
                case.claim_statement,
                case.domain,
                case.scope,
                case.status,
                case.reference_spec.model_dump_json(),
                case.expected_value,
                case.assigned_agent_id,
                case.assigned_handle,
                case.assigned_owner,
                json.dumps(case.failed_agent_ids),
                json.dumps(case.revoked_agent_ids),
                case.remaining_minutes,
                case.remaining_budget,
                case.initial_minutes,
                case.initial_budget,
                case.current_round,
                case.max_dispute_rounds,
                case.preset_kind,
                json.dumps(case.escalation_reasons),
                case.created_at,
                case.updated_at,
            ),
        )
        self._conn.commit()

    def get_case(self, case_id: str) -> WitnessCaseRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_witness_cases WHERE case_id = ?", (case_id,)
        ).fetchone()
        return self._row_to_case(row) if row else None

    def list_cases(self, workspace_id: str | None = None) -> list[WitnessCaseRecord]:
        if workspace_id:
            rows = self._conn.execute(
                "SELECT * FROM civitas_witness_cases WHERE workspace_id = ? ORDER BY updated_at DESC",
                (workspace_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM civitas_witness_cases ORDER BY updated_at DESC"
            ).fetchall()
        return [self._row_to_case(r) for r in rows]

    def save_observation(self, obs: WitnessObservation) -> None:
        self.save_observations_bulk([obs])

    def save_observations_bulk(self, observations: list[WitnessObservation]) -> None:
        if not observations:
            return
        self._conn.executemany(
            """
            INSERT OR REPLACE INTO civitas_witness_observations (
                observation_id, case_id, source_agent_id, source_handle, source_owner,
                domain, claim_key, statement, polarity, origin_id, derived_from_id,
                is_copy, copy_batch_id, freshness, scope, observed_at, published_at,
                shared_error_tag, numeric_value, unit, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    o.observation_id,
                    o.case_id,
                    o.source_agent_id,
                    o.source_handle,
                    o.source_owner,
                    o.domain,
                    o.claim_key,
                    o.statement,
                    o.polarity,
                    o.origin_id,
                    o.derived_from_id,
                    1 if o.is_copy else 0,
                    o.copy_batch_id,
                    o.freshness,
                    o.scope,
                    o.observed_at,
                    o.published_at,
                    o.shared_error_tag,
                    o.numeric_value,
                    o.unit,
                    o.created_at,
                )
                for o in observations
            ],
        )
        self._conn.commit()

    def list_observations(self, case_id: str) -> list[WitnessObservation]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_witness_observations WHERE case_id = ? ORDER BY created_at ASC, observation_id ASC",
            (case_id,),
        ).fetchall()
        return [self._row_to_observation(r) for r in rows]

    def save_submission(self, sub: WitnessSubmission) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO civitas_witness_submissions (
                submission_id, case_id, round_number, author_agent_id, author_handle,
                author_owner, claimed_handle, claimed_value, cited_observation_ids_json,
                narrative, attack_case_id, is_trusted_provider_bad_work,
                supersedes_submission_id, reference_check_json, citation_checks_json,
                status, retained_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub.submission_id,
                sub.case_id,
                sub.round_number,
                sub.author_agent_id,
                sub.author_handle,
                sub.author_owner,
                sub.claimed_handle,
                sub.claimed_value,
                json.dumps(sub.cited_observation_ids),
                sub.narrative,
                sub.attack_case_id,
                1 if sub.is_trusted_provider_bad_work else 0,
                sub.supersedes_submission_id,
                sub.reference_check.model_dump_json() if sub.reference_check else None,
                json.dumps([c.model_dump() for c in sub.citation_checks]),
                sub.status,
                sub.retained_reason,
                sub.created_at,
            ),
        )
        self._conn.commit()

    def list_submissions(self, case_id: str) -> list[WitnessSubmission]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_witness_submissions WHERE case_id = ? ORDER BY rowid ASC",
            (case_id,),
        ).fetchall()
        return [self._row_to_submission(r) for r in rows]

    def save_dispute(self, dispute: WitnessDisputeRecord) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO civitas_witness_disputes (
                dispute_id, case_id, round_number, submission_id, challenger_agent_id,
                challenger_handle, challenger_owner, trigger_type, attack_case_id,
                summary, findings_json, claimed_identity, attributable_identity,
                wrongly_accused_penalized, resolution_status, correction_submission_id,
                created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dispute.dispute_id,
                dispute.case_id,
                dispute.round_number,
                dispute.submission_id,
                dispute.challenger_agent_id,
                dispute.challenger_handle,
                dispute.challenger_owner,
                dispute.trigger_type,
                dispute.attack_case_id,
                dispute.summary,
                json.dumps(dispute.findings),
                dispute.claimed_identity,
                dispute.attributable_identity,
                1 if dispute.wrongly_accused_penalized else 0,
                dispute.resolution_status,
                dispute.correction_submission_id,
                dispute.created_at,
            ),
        )
        self._conn.commit()

    def list_disputes(self, case_id: str) -> list[WitnessDisputeRecord]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_witness_disputes WHERE case_id = ? ORDER BY rowid ASC",
            (case_id,),
        ).fetchall()
        return [self._row_to_dispute(r) for r in rows]

    def save_replan_event(self, event: ReplanEvent) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO civitas_witness_replans (
                event_id, case_id, round_number, max_dispute_rounds, failure_mode,
                failed_agent_id, failed_handle, reason, remaining_minutes_before,
                remaining_minutes_after, remaining_budget_before, remaining_budget_after,
                candidates_json, selected_agent_id, selected_handle, outcome,
                escalation_reasons_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.event_id,
                event.case_id,
                event.round_number,
                event.max_dispute_rounds,
                event.failure_mode,
                event.failed_agent_id,
                event.failed_handle,
                event.reason,
                event.remaining_minutes_before,
                event.remaining_minutes_after,
                event.remaining_budget_before,
                event.remaining_budget_after,
                json.dumps([c.model_dump() for c in event.candidates]),
                event.selected_agent_id,
                event.selected_handle,
                event.outcome,
                json.dumps(event.escalation_reasons),
                event.created_at,
            ),
        )
        self._conn.commit()

    def list_replan_events(self, case_id: str) -> list[ReplanEvent]:
        rows = self._conn.execute(
            "SELECT * FROM civitas_witness_replans WHERE case_id = ? ORDER BY rowid ASC",
            (case_id,),
        ).fetchall()
        return [self._row_to_replan(r) for r in rows]

    @staticmethod
    def _row_to_case(row: sqlite3.Row) -> WitnessCaseRecord:
        return WitnessCaseRecord(
            case_id=row["case_id"],
            workspace_id=row["workspace_id"],
            mission_title=row["mission_title"],
            claim_statement=row["claim_statement"],
            domain=row["domain"],
            scope=row["scope"],
            status=row["status"],
            reference_spec=ReferenceCalculationSpec.model_validate_json(row["reference_spec_json"]),
            expected_value=float(row["expected_value"]),
            assigned_agent_id=row["assigned_agent_id"],
            assigned_handle=row["assigned_handle"],
            assigned_owner=row["assigned_owner"],
            failed_agent_ids=json.loads(row["failed_agent_ids_json"] or "[]"),
            revoked_agent_ids=json.loads(row["revoked_agent_ids_json"] or "[]"),
            remaining_minutes=int(row["remaining_minutes"]),
            remaining_budget=int(row["remaining_budget"]),
            initial_minutes=int(row["initial_minutes"]),
            initial_budget=int(row["initial_budget"]),
            current_round=int(row["current_round"]),
            max_dispute_rounds=int(row["max_dispute_rounds"]),
            preset_kind=row["preset_kind"],
            escalation_reasons=json.loads(row["escalation_reasons_json"] or "[]"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_observation(row: sqlite3.Row) -> WitnessObservation:
        return WitnessObservation(
            observation_id=row["observation_id"],
            case_id=row["case_id"],
            source_agent_id=row["source_agent_id"],
            source_handle=row["source_handle"],
            source_owner=row["source_owner"],
            domain=row["domain"],
            claim_key=row["claim_key"],
            statement=row["statement"],
            polarity=row["polarity"],
            origin_id=row["origin_id"],
            derived_from_id=row["derived_from_id"],
            is_copy=bool(row["is_copy"]),
            copy_batch_id=row["copy_batch_id"],
            freshness=row["freshness"],
            scope=row["scope"],
            observed_at=row["observed_at"],
            published_at=row["published_at"],
            shared_error_tag=row["shared_error_tag"],
            numeric_value=row["numeric_value"],
            unit=row["unit"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_submission(row: sqlite3.Row) -> WitnessSubmission:
        ref = (
            ReferenceCheckReport.model_validate_json(row["reference_check_json"])
            if row["reference_check_json"]
            else None
        )
        cites = [CitationCheckItem(**c) for c in json.loads(row["citation_checks_json"] or "[]")]
        return WitnessSubmission(
            submission_id=row["submission_id"],
            case_id=row["case_id"],
            round_number=int(row["round_number"]),
            author_agent_id=row["author_agent_id"],
            author_handle=row["author_handle"],
            author_owner=row["author_owner"],
            claimed_handle=row["claimed_handle"],
            claimed_value=row["claimed_value"],
            cited_observation_ids=json.loads(row["cited_observation_ids_json"] or "[]"),
            narrative=row["narrative"],
            attack_case_id=row["attack_case_id"],
            is_trusted_provider_bad_work=bool(row["is_trusted_provider_bad_work"]),
            supersedes_submission_id=row["supersedes_submission_id"],
            reference_check=ref,
            citation_checks=cites,
            status=row["status"],
            retained_reason=row["retained_reason"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_dispute(row: sqlite3.Row) -> WitnessDisputeRecord:
        return WitnessDisputeRecord(
            dispute_id=row["dispute_id"],
            case_id=row["case_id"],
            round_number=int(row["round_number"]),
            submission_id=row["submission_id"],
            challenger_agent_id=row["challenger_agent_id"],
            challenger_handle=row["challenger_handle"],
            challenger_owner=row["challenger_owner"],
            trigger_type=row["trigger_type"],
            attack_case_id=row["attack_case_id"],
            summary=row["summary"],
            findings=json.loads(row["findings_json"] or "[]"),
            claimed_identity=row["claimed_identity"],
            attributable_identity=row["attributable_identity"],
            wrongly_accused_penalized=bool(row["wrongly_accused_penalized"]),
            resolution_status=row["resolution_status"],
            correction_submission_id=row["correction_submission_id"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _row_to_replan(row: sqlite3.Row) -> ReplanEvent:
        return ReplanEvent(
            event_id=row["event_id"],
            case_id=row["case_id"],
            round_number=int(row["round_number"]),
            max_dispute_rounds=int(row["max_dispute_rounds"]),
            failure_mode=row["failure_mode"],
            failed_agent_id=row["failed_agent_id"],
            failed_handle=row["failed_handle"],
            reason=row["reason"],
            remaining_minutes_before=int(row["remaining_minutes_before"]),
            remaining_minutes_after=int(row["remaining_minutes_after"]),
            remaining_budget_before=int(row["remaining_budget_before"]),
            remaining_budget_after=int(row["remaining_budget_after"]),
            candidates=[ReplanCandidateEvaluation(**c) for c in json.loads(row["candidates_json"] or "[]")],
            selected_agent_id=row["selected_agent_id"],
            selected_handle=row["selected_handle"],
            outcome=row["outcome"],
            escalation_reasons=json.loads(row["escalation_reasons_json"] or "[]"),
            created_at=row["created_at"],
        )
