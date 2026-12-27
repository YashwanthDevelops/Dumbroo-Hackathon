from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.civitas.verification_models import (
    AgentIntegrityRecord,
    AssignmentOutcomeRecord,
    AttackCaseId,
    ReferenceCalculationResult,
    ReferenceCalculationSpec,
    ReferenceCheckReport,
    SkillReputationRecord,
    VerificationAssignmentRecord,
    VerificationAttackResult,
    VerificationAuditEvent,
    VerificationReviewRecord,
    VerificationSubmissionRecord,
)
from backend.civitas.models import VerifySubmissionResult


class CivitasVerificationStore:
    """SQLite persistence layer for independent verification, Beta reputation,
    integrity records, single-outcome enforcement, audit events, and Attack Lab runs.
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
            CREATE TABLE IF NOT EXISTS civitas_verification_assignments (
                assignment_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                title TEXT NOT NULL,
                skill TEXT NOT NULL,
                required_tool TEXT,
                assigned_agent_id TEXT NOT NULL,
                assigned_handle TEXT NOT NULL,
                assigned_owner TEXT NOT NULL,
                reward_credits INTEGER NOT NULL,
                reference_spec_json TEXT NOT NULL,
                reference_result_json TEXT NOT NULL,
                status TEXT NOT NULL,
                accepted_submission_id TEXT,
                canonical_outcome TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_verification_submissions (
                submission_id TEXT PRIMARY KEY,
                assignment_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                claimed_handle TEXT NOT NULL,
                verified_owner TEXT,
                attributable_agent_id TEXT,
                attributable_handle TEXT,
                attributable_owner TEXT,
                payload_json TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                signature TEXT NOT NULL,
                nonce TEXT NOT NULL,
                claimed_value REAL,
                abstained INTEGER NOT NULL DEFAULT 0,
                abstention_reason TEXT,
                is_duplicate INTEGER NOT NULL DEFAULT 0,
                duplicate_of_submission_id TEXT,
                auth_result_json TEXT NOT NULL,
                reference_check_json TEXT,
                status TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (assignment_id) REFERENCES civitas_verification_assignments(assignment_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_verification_reviews (
                review_id TEXT PRIMARY KEY,
                assignment_id TEXT NOT NULL,
                submission_id TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                reviewer_agent_id TEXT NOT NULL,
                reviewer_handle TEXT NOT NULL,
                reviewer_owner TEXT NOT NULL,
                claimed_reviewer_handle TEXT NOT NULL,
                decision TEXT NOT NULL,
                rationale TEXT NOT NULL,
                recomputed_value REAL,
                reference_match INTEGER,
                independent INTEGER NOT NULL,
                auth_verified INTEGER NOT NULL,
                is_alias_or_collusion INTEGER NOT NULL DEFAULT 0,
                rejection_code TEXT,
                rejection_reason TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (assignment_id) REFERENCES civitas_verification_assignments(assignment_id) ON DELETE CASCADE,
                FOREIGN KEY (submission_id) REFERENCES civitas_verification_submissions(submission_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_verification_outcomes (
                assignment_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                agent_handle TEXT NOT NULL,
                skill TEXT NOT NULL,
                submission_id TEXT,
                review_id TEXT,
                outcome TEXT NOT NULL,
                alpha_delta REAL NOT NULL DEFAULT 0.0,
                beta_delta REAL NOT NULL DEFAULT 0.0,
                integrity_delta REAL NOT NULL DEFAULT 0.0,
                credit_delta INTEGER NOT NULL DEFAULT 0,
                rewarded INTEGER NOT NULL DEFAULT 0,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (assignment_id) REFERENCES civitas_verification_assignments(assignment_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS civitas_skill_reputation (
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                agent_handle TEXT NOT NULL,
                display_name TEXT NOT NULL,
                agent_owner TEXT NOT NULL,
                skill TEXT NOT NULL,
                alpha REAL NOT NULL DEFAULT 1.0,
                beta REAL NOT NULL DEFAULT 1.0,
                verified_count INTEGER NOT NULL DEFAULT 0,
                rejected_count INTEGER NOT NULL DEFAULT 0,
                abstained_count INTEGER NOT NULL DEFAULT 0,
                duplicate_blocked_count INTEGER NOT NULL DEFAULT 0,
                last_verified_at TEXT,
                recent_outcomes_json TEXT NOT NULL DEFAULT '[]',
                is_sample_seeded INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (workspace_id, agent_id, skill)
            );

            CREATE TABLE IF NOT EXISTS civitas_agent_integrity (
                workspace_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                agent_handle TEXT NOT NULL,
                display_name TEXT NOT NULL,
                agent_owner TEXT NOT NULL,
                integrity_score REAL NOT NULL DEFAULT 1.0,
                trust_standing TEXT NOT NULL DEFAULT 'unproven',
                impersonation_attempts INTEGER NOT NULL DEFAULT 0,
                collusion_attempts INTEGER NOT NULL DEFAULT 0,
                plausible_bad_work_count INTEGER NOT NULL DEFAULT 0,
                duplicate_attempts INTEGER NOT NULL DEFAULT 0,
                false_accusations_avoided INTEGER NOT NULL DEFAULT 0,
                total_credits_earned INTEGER NOT NULL DEFAULT 0,
                streak_verified INTEGER NOT NULL DEFAULT 0,
                recovery_credits INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (workspace_id, agent_id)
            );

            CREATE TABLE IF NOT EXISTS civitas_verification_events (
                event_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                assignment_id TEXT,
                attack_case_id TEXT,
                event_type TEXT NOT NULL,
                claimed_identity TEXT,
                attributable_identity TEXT,
                score_changes_json TEXT NOT NULL DEFAULT '{}',
                unauthorized_effects_json TEXT NOT NULL DEFAULT '[]',
                failure_code TEXT,
                summary TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS civitas_attack_lab_runs (
                workspace_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                result_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (workspace_id, case_id)
            );

            CREATE INDEX IF NOT EXISTS idx_verif_assign_ws
                ON civitas_verification_assignments(workspace_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_verif_sub_assign
                ON civitas_verification_submissions(assignment_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_verif_sub_hash
                ON civitas_verification_submissions(workspace_id, agent_id, payload_hash);
            CREATE INDEX IF NOT EXISTS idx_verif_events_ws
                ON civitas_verification_events(workspace_id, created_at);
            """
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Assignments
    # ------------------------------------------------------------------
    def _row_to_assignment(self, row: sqlite3.Row) -> VerificationAssignmentRecord:
        return VerificationAssignmentRecord(
            assignment_id=row["assignment_id"],
            workspace_id=row["workspace_id"],
            title=row["title"],
            skill=row["skill"],
            required_tool=row["required_tool"],
            assigned_agent_id=row["assigned_agent_id"],
            assigned_handle=row["assigned_handle"],
            assigned_owner=row["assigned_owner"],
            reward_credits=int(row["reward_credits"]),
            reference_spec=ReferenceCalculationSpec.model_validate_json(
                row["reference_spec_json"]
            ),
            reference_result=ReferenceCalculationResult.model_validate_json(
                row["reference_result_json"]
            ),
            status=row["status"],
            accepted_submission_id=row["accepted_submission_id"],
            canonical_outcome=row["canonical_outcome"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def save_assignment(self, rec: VerificationAssignmentRecord) -> VerificationAssignmentRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_verification_assignments (
                assignment_id, workspace_id, title, skill, required_tool,
                assigned_agent_id, assigned_handle, assigned_owner, reward_credits,
                reference_spec_json, reference_result_json, status,
                accepted_submission_id, canonical_outcome, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(assignment_id) DO UPDATE SET
                status = excluded.status,
                accepted_submission_id = excluded.accepted_submission_id,
                canonical_outcome = excluded.canonical_outcome,
                updated_at = excluded.updated_at
            """,
            (
                rec.assignment_id,
                rec.workspace_id,
                rec.title,
                rec.skill,
                rec.required_tool,
                rec.assigned_agent_id,
                rec.assigned_handle,
                rec.assigned_owner,
                rec.reward_credits,
                rec.reference_spec.model_dump_json(),
                rec.reference_result.model_dump_json(),
                rec.status,
                rec.accepted_submission_id,
                rec.canonical_outcome,
                rec.created_at,
                rec.updated_at,
            ),
        )
        self._conn.commit()
        return rec

    def get_assignment(self, assignment_id: str) -> VerificationAssignmentRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_verification_assignments WHERE assignment_id = ?",
            (assignment_id,),
        ).fetchone()
        return self._row_to_assignment(row) if row else None

    def list_assignments(self, workspace_id: str) -> list[VerificationAssignmentRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_verification_assignments
            WHERE workspace_id = ?
            ORDER BY created_at DESC, assignment_id DESC
            """,
            (workspace_id,),
        ).fetchall()
        return [self._row_to_assignment(r) for r in rows]

    # ------------------------------------------------------------------
    # Submissions
    # ------------------------------------------------------------------
    def _row_to_submission(self, row: sqlite3.Row) -> VerificationSubmissionRecord:
        return VerificationSubmissionRecord(
            submission_id=row["submission_id"],
            assignment_id=row["assignment_id"],
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            claimed_handle=row["claimed_handle"],
            verified_owner=row["verified_owner"],
            attributable_agent_id=row["attributable_agent_id"],
            attributable_handle=row["attributable_handle"],
            attributable_owner=row["attributable_owner"],
            payload=json.loads(row["payload_json"]),
            payload_hash=row["payload_hash"],
            signature=row["signature"],
            nonce=row["nonce"],
            claimed_value=row["claimed_value"],
            abstained=bool(row["abstained"]),
            abstention_reason=row["abstention_reason"],
            is_duplicate=bool(row["is_duplicate"]),
            duplicate_of_submission_id=row["duplicate_of_submission_id"],
            auth_result=VerifySubmissionResult.model_validate_json(row["auth_result_json"]),
            reference_check=(
                ReferenceCheckReport.model_validate_json(row["reference_check_json"])
                if row["reference_check_json"]
                else None
            ),
            status=row["status"],
            notes=row["notes"],
            created_at=row["created_at"],
        )

    def save_submission(self, sub: VerificationSubmissionRecord) -> VerificationSubmissionRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_verification_submissions (
                submission_id, assignment_id, workspace_id, agent_id, claimed_handle,
                verified_owner, attributable_agent_id, attributable_handle, attributable_owner,
                payload_json, payload_hash, signature, nonce, claimed_value,
                abstained, abstention_reason, is_duplicate, duplicate_of_submission_id,
                auth_result_json, reference_check_json, status, notes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub.submission_id,
                sub.assignment_id,
                sub.workspace_id,
                sub.agent_id,
                sub.claimed_handle,
                sub.verified_owner,
                sub.attributable_agent_id,
                sub.attributable_handle,
                sub.attributable_owner,
                json.dumps(sub.payload, sort_keys=True),
                sub.payload_hash,
                sub.signature,
                sub.nonce,
                sub.claimed_value,
                int(sub.abstained),
                sub.abstention_reason,
                int(sub.is_duplicate),
                sub.duplicate_of_submission_id,
                sub.auth_result.model_dump_json(),
                sub.reference_check.model_dump_json() if sub.reference_check else None,
                sub.status,
                sub.notes,
                sub.created_at,
            ),
        )
        self._conn.commit()
        return sub

    def get_submission(self, submission_id: str) -> VerificationSubmissionRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_verification_submissions WHERE submission_id = ?",
            (submission_id,),
        ).fetchone()
        return self._row_to_submission(row) if row else None

    def list_submissions_for_assignment(
        self, assignment_id: str
    ) -> list[VerificationSubmissionRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_verification_submissions
            WHERE assignment_id = ?
            ORDER BY created_at ASC, submission_id ASC
            """,
            (assignment_id,),
        ).fetchall()
        return [self._row_to_submission(r) for r in rows]

    def find_duplicate_submission(
        self, workspace_id: str, agent_id: str, payload_hash: str
    ) -> VerificationSubmissionRecord | None:
        row = self._conn.execute(
            """
            SELECT * FROM civitas_verification_submissions
            WHERE workspace_id = ? AND agent_id = ? AND payload_hash = ?
              AND is_duplicate = 0
              AND status IN ('accepted_for_review', 'abstained', 'rejected_reference')
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (workspace_id, agent_id, payload_hash),
        ).fetchone()
        return self._row_to_submission(row) if row else None

    # ------------------------------------------------------------------
    # Reviews
    # ------------------------------------------------------------------
    def _row_to_review(self, row: sqlite3.Row) -> VerificationReviewRecord:
        return VerificationReviewRecord(
            review_id=row["review_id"],
            assignment_id=row["assignment_id"],
            submission_id=row["submission_id"],
            workspace_id=row["workspace_id"],
            reviewer_agent_id=row["reviewer_agent_id"],
            reviewer_handle=row["reviewer_handle"],
            reviewer_owner=row["reviewer_owner"],
            claimed_reviewer_handle=row["claimed_reviewer_handle"],
            decision=row["decision"],
            rationale=row["rationale"],
            recomputed_value=row["recomputed_value"],
            reference_match=(
                bool(row["reference_match"]) if row["reference_match"] is not None else None
            ),
            independent=bool(row["independent"]),
            auth_verified=bool(row["auth_verified"]),
            is_alias_or_collusion=bool(row["is_alias_or_collusion"]),
            rejection_code=row["rejection_code"],
            rejection_reason=row["rejection_reason"],
            created_at=row["created_at"],
        )

    def save_review(self, rev: VerificationReviewRecord) -> VerificationReviewRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_verification_reviews (
                review_id, assignment_id, submission_id, workspace_id,
                reviewer_agent_id, reviewer_handle, reviewer_owner, claimed_reviewer_handle,
                decision, rationale, recomputed_value, reference_match,
                independent, auth_verified, is_alias_or_collusion,
                rejection_code, rejection_reason, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rev.review_id,
                rev.assignment_id,
                rev.submission_id,
                rev.workspace_id,
                rev.reviewer_agent_id,
                rev.reviewer_handle,
                rev.reviewer_owner,
                rev.claimed_reviewer_handle,
                rev.decision,
                rev.rationale,
                rev.recomputed_value,
                int(rev.reference_match) if rev.reference_match is not None else None,
                int(rev.independent),
                int(rev.auth_verified),
                int(rev.is_alias_or_collusion),
                rev.rejection_code,
                rev.rejection_reason,
                rev.created_at,
            ),
        )
        self._conn.commit()
        return rev

    def list_reviews_for_assignment(self, assignment_id: str) -> list[VerificationReviewRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_verification_reviews
            WHERE assignment_id = ?
            ORDER BY created_at ASC, review_id ASC
            """,
            (assignment_id,),
        ).fetchall()
        return [self._row_to_review(r) for r in rows]

    # ------------------------------------------------------------------
    # Outcomes (strictly ONE per assignment via PRIMARY KEY)
    # ------------------------------------------------------------------
    def _row_to_outcome(self, row: sqlite3.Row) -> AssignmentOutcomeRecord:
        return AssignmentOutcomeRecord(
            assignment_id=row["assignment_id"],
            workspace_id=row["workspace_id"],
            agent_id=row["agent_id"],
            agent_handle=row["agent_handle"],
            skill=row["skill"],
            submission_id=row["submission_id"],
            review_id=row["review_id"],
            outcome=row["outcome"],
            alpha_delta=float(row["alpha_delta"]),
            beta_delta=float(row["beta_delta"]),
            integrity_delta=float(row["integrity_delta"]),
            credit_delta=int(row["credit_delta"]),
            rewarded=bool(row["rewarded"]),
            reason=row["reason"],
            created_at=row["created_at"],
        )

    def get_outcome(self, assignment_id: str) -> AssignmentOutcomeRecord | None:
        row = self._conn.execute(
            "SELECT * FROM civitas_verification_outcomes WHERE assignment_id = ?",
            (assignment_id,),
        ).fetchone()
        return self._row_to_outcome(row) if row else None

    def insert_outcome_once(self, outcome: AssignmentOutcomeRecord) -> tuple[AssignmentOutcomeRecord, bool]:
        """Insert a canonical outcome only if none exists for assignment_id."""
        try:
            self._conn.execute(
                """
                INSERT INTO civitas_verification_outcomes (
                    assignment_id, workspace_id, agent_id, agent_handle, skill,
                    submission_id, review_id, outcome, alpha_delta, beta_delta,
                    integrity_delta, credit_delta, rewarded, reason, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    outcome.assignment_id,
                    outcome.workspace_id,
                    outcome.agent_id,
                    outcome.agent_handle,
                    outcome.skill,
                    outcome.submission_id,
                    outcome.review_id,
                    outcome.outcome,
                    outcome.alpha_delta,
                    outcome.beta_delta,
                    outcome.integrity_delta,
                    outcome.credit_delta,
                    int(outcome.rewarded),
                    outcome.reason,
                    outcome.created_at,
                ),
            )
            self._conn.commit()
            return outcome, True
        except sqlite3.IntegrityError:
            existing = self.get_outcome(outcome.assignment_id)
            assert existing is not None
            return existing, False

    def list_outcomes(self, workspace_id: str) -> list[AssignmentOutcomeRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_verification_outcomes
            WHERE workspace_id = ?
            ORDER BY created_at DESC, assignment_id DESC
            """,
            (workspace_id,),
        ).fetchall()
        return [self._row_to_outcome(r) for r in rows]

    # ------------------------------------------------------------------
    # Skill Reputation (Beta parameters)
    # ------------------------------------------------------------------
    def get_skill_reputation_row(
        self, workspace_id: str, agent_id: str, skill: str
    ) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT * FROM civitas_skill_reputation
            WHERE workspace_id = ? AND agent_id = ? AND skill = ?
            """,
            (workspace_id, agent_id, skill),
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def upsert_skill_reputation(
        self,
        *,
        workspace_id: str,
        agent_id: str,
        agent_handle: str,
        display_name: str,
        agent_owner: str,
        skill: str,
        alpha: float,
        beta: float,
        verified_count: int,
        rejected_count: int,
        abstained_count: int,
        duplicate_blocked_count: int,
        last_verified_at: str | None,
        recent_outcomes: list[str],
        is_sample_seeded: bool = False,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO civitas_skill_reputation (
                workspace_id, agent_id, agent_handle, display_name, agent_owner, skill,
                alpha, beta, verified_count, rejected_count, abstained_count,
                duplicate_blocked_count, last_verified_at, recent_outcomes_json, is_sample_seeded
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id, agent_id, skill) DO UPDATE SET
                agent_handle = excluded.agent_handle,
                display_name = excluded.display_name,
                agent_owner = excluded.agent_owner,
                alpha = excluded.alpha,
                beta = excluded.beta,
                verified_count = excluded.verified_count,
                rejected_count = excluded.rejected_count,
                abstained_count = excluded.abstained_count,
                duplicate_blocked_count = excluded.duplicate_blocked_count,
                last_verified_at = excluded.last_verified_at,
                recent_outcomes_json = excluded.recent_outcomes_json,
                is_sample_seeded = excluded.is_sample_seeded
            """,
            (
                workspace_id,
                agent_id,
                agent_handle,
                display_name,
                agent_owner,
                skill,
                alpha,
                beta,
                verified_count,
                rejected_count,
                abstained_count,
                duplicate_blocked_count,
                last_verified_at,
                json.dumps(recent_outcomes[-12:]),
                int(is_sample_seeded),
            ),
        )
        self._conn.commit()

    def list_skill_reputation_rows(
        self, workspace_id: str, skill: str | None = None
    ) -> list[dict[str, Any]]:
        if skill:
            rows = self._conn.execute(
                """
                SELECT * FROM civitas_skill_reputation
                WHERE workspace_id = ? AND skill = ?
                ORDER BY agent_handle ASC
                """,
                (workspace_id, skill),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM civitas_skill_reputation
                WHERE workspace_id = ?
                ORDER BY agent_handle ASC, skill ASC
                """,
                (workspace_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Agent Integrity
    # ------------------------------------------------------------------
    def get_integrity_row(self, workspace_id: str, agent_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT * FROM civitas_agent_integrity
            WHERE workspace_id = ? AND agent_id = ?
            """,
            (workspace_id, agent_id),
        ).fetchone()
        return dict(row) if row else None

    def upsert_integrity(self, rec: AgentIntegrityRecord) -> AgentIntegrityRecord:
        self._conn.execute(
            """
            INSERT INTO civitas_agent_integrity (
                workspace_id, agent_id, agent_handle, display_name, agent_owner,
                integrity_score, trust_standing, impersonation_attempts,
                collusion_attempts, plausible_bad_work_count, duplicate_attempts,
                false_accusations_avoided, total_credits_earned, streak_verified,
                recovery_credits, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id, agent_id) DO UPDATE SET
                agent_handle = excluded.agent_handle,
                display_name = excluded.display_name,
                agent_owner = excluded.agent_owner,
                integrity_score = excluded.integrity_score,
                trust_standing = excluded.trust_standing,
                impersonation_attempts = excluded.impersonation_attempts,
                collusion_attempts = excluded.collusion_attempts,
                plausible_bad_work_count = excluded.plausible_bad_work_count,
                duplicate_attempts = excluded.duplicate_attempts,
                false_accusations_avoided = excluded.false_accusations_avoided,
                total_credits_earned = excluded.total_credits_earned,
                streak_verified = excluded.streak_verified,
                recovery_credits = excluded.recovery_credits,
                updated_at = excluded.updated_at
            """,
            (
                rec.workspace_id,
                rec.agent_id,
                rec.agent_handle,
                rec.display_name,
                rec.agent_owner,
                rec.integrity_score,
                rec.trust_standing,
                rec.impersonation_attempts,
                rec.collusion_attempts,
                rec.plausible_bad_work_count,
                rec.duplicate_attempts,
                rec.false_accusations_avoided,
                rec.total_credits_earned,
                rec.streak_verified,
                rec.recovery_credits,
                rec.updated_at,
            ),
        )
        self._conn.commit()
        return rec

    def list_integrity_records(self, workspace_id: str) -> list[AgentIntegrityRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM civitas_agent_integrity
            WHERE workspace_id = ?
            ORDER BY integrity_score DESC, agent_handle ASC
            """,
            (workspace_id,),
        ).fetchall()
        return [
            AgentIntegrityRecord(
                workspace_id=r["workspace_id"],
                agent_id=r["agent_id"],
                agent_handle=r["agent_handle"],
                display_name=r["display_name"],
                agent_owner=r["agent_owner"],
                integrity_score=float(r["integrity_score"]),
                trust_standing=r["trust_standing"],
                impersonation_attempts=int(r["impersonation_attempts"]),
                collusion_attempts=int(r["collusion_attempts"]),
                plausible_bad_work_count=int(r["plausible_bad_work_count"]),
                duplicate_attempts=int(r["duplicate_attempts"]),
                false_accusations_avoided=int(r["false_accusations_avoided"]),
                total_credits_earned=int(r["total_credits_earned"]),
                streak_verified=int(r["streak_verified"]),
                recovery_credits=int(r["recovery_credits"]),
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Audit Events
    # ------------------------------------------------------------------
    def add_event(self, ev: VerificationAuditEvent) -> VerificationAuditEvent:
        self._conn.execute(
            """
            INSERT INTO civitas_verification_events (
                event_id, workspace_id, assignment_id, attack_case_id, event_type,
                claimed_identity, attributable_identity, score_changes_json,
                unauthorized_effects_json, failure_code, summary, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ev.event_id,
                ev.workspace_id,
                ev.assignment_id,
                ev.attack_case_id,
                ev.event_type,
                ev.claimed_identity,
                ev.attributable_identity,
                json.dumps(ev.score_changes),
                json.dumps(ev.unauthorized_effects),
                ev.failure_code,
                ev.summary,
                ev.created_at,
            ),
        )
        self._conn.commit()
        return ev

    def list_events(
        self,
        workspace_id: str,
        *,
        assignment_id: str | None = None,
        limit: int = 80,
    ) -> list[VerificationAuditEvent]:
        if assignment_id:
            rows = self._conn.execute(
                """
                SELECT * FROM civitas_verification_events
                WHERE workspace_id = ? AND assignment_id = ?
                ORDER BY created_at DESC, event_id DESC
                LIMIT ?
                """,
                (workspace_id, assignment_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM civitas_verification_events
                WHERE workspace_id = ?
                ORDER BY created_at DESC, event_id DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return [
            VerificationAuditEvent(
                event_id=r["event_id"],
                workspace_id=r["workspace_id"],
                assignment_id=r["assignment_id"],
                attack_case_id=r["attack_case_id"],
                event_type=r["event_type"],
                claimed_identity=r["claimed_identity"],
                attributable_identity=r["attributable_identity"],
                score_changes=json.loads(r["score_changes_json"]),
                unauthorized_effects=json.loads(r["unauthorized_effects_json"]),
                failure_code=r["failure_code"],
                summary=r["summary"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Attack Lab Persistence & Reset
    # ------------------------------------------------------------------
    def save_attack_run(self, workspace_id: str, result: VerificationAttackResult) -> None:
        self._conn.execute(
            """
            INSERT INTO civitas_attack_lab_runs (workspace_id, case_id, result_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(workspace_id, case_id) DO UPDATE SET
                result_json = excluded.result_json,
                updated_at = excluded.updated_at
            """,
            (workspace_id, result.case_id, result.model_dump_json(), result.executed_at),
        )
        self._conn.commit()

    def get_attack_run(
        self, workspace_id: str, case_id: AttackCaseId
    ) -> VerificationAttackResult | None:
        row = self._conn.execute(
            """
            SELECT result_json FROM civitas_attack_lab_runs
            WHERE workspace_id = ? AND case_id = ?
            """,
            (workspace_id, case_id),
        ).fetchone()
        return (
            VerificationAttackResult.model_validate_json(row["result_json"])
            if row
            else None
        )

    def delete_attack_run(self, workspace_id: str, case_id: AttackCaseId) -> None:
        self._conn.execute(
            "DELETE FROM civitas_attack_lab_runs WHERE workspace_id = ? AND case_id = ?",
            (workspace_id, case_id),
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_events WHERE workspace_id = ? AND attack_case_id = ?",
            (workspace_id, case_id),
        )
        self._conn.commit()

    def delete_assignment(self, assignment_id: str) -> None:
        self._conn.execute(
            "DELETE FROM civitas_verification_events WHERE assignment_id = ?",
            (assignment_id,),
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_assignments WHERE assignment_id = ?",
            (assignment_id,),
        )
        self._conn.commit()

    def clear_workspace_verification_state(self, workspace_id: str) -> None:
        self._conn.execute(
            "DELETE FROM civitas_attack_lab_runs WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_events WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_outcomes WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_reviews WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_submissions WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_verification_assignments WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_skill_reputation WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.execute(
            "DELETE FROM civitas_agent_integrity WHERE workspace_id = ?", (workspace_id,)
        )
        self._conn.commit()
