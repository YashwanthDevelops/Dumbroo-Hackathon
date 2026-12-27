from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.civitas.service import CivitasConflictError, CivitasError, CivitasNotFoundError
from backend.civitas.social_models import (
    ActivityEvent,
    ActivityEventType,
    CommunityMember,
    CommunityRecord,
    CreditAccount,
    CreditLedgerEntry,
    CreditReservation,
    FollowRecord,
    InvitationRecord,
    LedgerEntryType,
    NegotiationEntry,
    ProposalRecord,
    ProposalStatus,
    ReferralEdge,
    SocialMessageRecord,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class CivitasSocialStore:
    """SQLite persistence for Civitas social network, marketplace, and fictional credit economy.

    Uses a process-level RLock and SQLite BEGIN IMMEDIATE transactions so concurrent
    reservations against a shared budget are serialized atomically and receipts settle once.
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            self._db_path,
            check_same_thread=False,
            isolation_level=None,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        if self._db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL;")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS social_activity_feed (
                    event_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    actor_label TEXT NOT NULL,
                    target_id TEXT,
                    target_label TEXT,
                    summary TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS social_follows (
                    follow_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    follower_id TEXT NOT NULL,
                    followee_agent_id TEXT NOT NULL,
                    followee_handle TEXT NOT NULL,
                    followee_owner TEXT NOT NULL,
                    shares_owner INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    UNIQUE (workspace_id, follower_id, followee_agent_id)
                );

                CREATE TABLE IF NOT EXISTS social_communities (
                    community_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE (workspace_id, name)
                );

                CREATE TABLE IF NOT EXISTS social_community_members (
                    community_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    handle TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    agent_owner TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'member',
                    joined_at TEXT NOT NULL,
                    PRIMARY KEY (community_id, agent_id),
                    FOREIGN KEY (community_id) REFERENCES social_communities(community_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS social_referrals (
                    referral_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    referrer_agent_id TEXT NOT NULL,
                    referrer_handle TEXT NOT NULL,
                    referrer_owner TEXT NOT NULL,
                    referred_agent_id TEXT NOT NULL,
                    referred_handle TEXT NOT NULL,
                    referred_owner TEXT NOT NULL,
                    skill TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    community_id TEXT,
                    shares_owner INTEGER NOT NULL DEFAULT 0,
                    referral_trust_transferred INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS social_invitations (
                    invitation_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    sender_id TEXT NOT NULL,
                    sender_label TEXT NOT NULL,
                    recipient_agent_id TEXT NOT NULL,
                    recipient_handle TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    target_label TEXT NOT NULL,
                    message TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    response_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS social_messages (
                    message_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    channel_type TEXT NOT NULL,
                    channel_id TEXT NOT NULL,
                    sender_id TEXT NOT NULL,
                    sender_label TEXT NOT NULL,
                    recipient_id TEXT,
                    body TEXT NOT NULL,
                    evidence_links_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS social_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    mission_id TEXT NOT NULL,
                    assignment_key TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    agent_handle TEXT NOT NULL,
                    agent_owner TEXT NOT NULL,
                    requester_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    price_credits INTEGER NOT NULL,
                    eta_minutes INTEGER NOT NULL,
                    approach TEXT NOT NULL,
                    required_skills_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'submitted',
                    negotiation_log_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS social_credit_accounts (
                    workspace_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    account_type TEXT NOT NULL,
                    label TEXT NOT NULL,
                    balance_credits INTEGER NOT NULL,
                    reserved_credits INTEGER NOT NULL DEFAULT 0,
                    total_earned_credits INTEGER NOT NULL DEFAULT 0,
                    total_spent_credits INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, account_id),
                    CHECK (balance_credits >= 0),
                    CHECK (reserved_credits >= 0)
                );

                CREATE TABLE IF NOT EXISTS social_credit_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    mission_id TEXT NOT NULL,
                    proposal_id TEXT,
                    payer_account_id TEXT NOT NULL,
                    payee_agent_id TEXT NOT NULL,
                    amount_credits INTEGER NOT NULL CHECK (amount_credits > 0),
                    status TEXT NOT NULL DEFAULT 'reserved',
                    receipt_id TEXT,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_social_unique_receipt
                    ON social_credit_reservations(workspace_id, receipt_id)
                    WHERE receipt_id IS NOT NULL;

                CREATE TABLE IF NOT EXISTS social_credit_ledger (
                    entry_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    entry_type TEXT NOT NULL,
                    reservation_id TEXT,
                    receipt_id TEXT,
                    account_id TEXT NOT NULL,
                    counterparty_id TEXT,
                    delta_credits INTEGER NOT NULL,
                    balance_after INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS social_disputes (
                    dispute_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    raised_by TEXT NOT NULL,
                    assignment_id TEXT,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL
                );
                """
            )

    def _begin(self) -> None:
        self._conn.execute("BEGIN IMMEDIATE")

    def _commit(self) -> None:
        self._conn.execute("COMMIT")

    def _rollback(self) -> None:
        try:
            self._conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------------
    # Activity Feed
    # ------------------------------------------------------------------

    def add_activity(
        self,
        workspace_id: str,
        event_type: ActivityEventType,
        actor_id: str,
        actor_label: str,
        summary: str,
        target_id: str | None = None,
        target_label: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ActivityEvent:
        ev = ActivityEvent(
            event_id=_new_id("act"),
            workspace_id=workspace_id,
            event_type=event_type,
            actor_id=actor_id,
            actor_label=actor_label,
            target_id=target_id,
            target_label=target_label,
            summary=summary,
            metadata=metadata or {},
            created_at=_utc_now(),
        )
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_activity_feed (
                    event_id, workspace_id, event_type, actor_id, actor_label,
                    target_id, target_label, summary, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.event_id,
                    ev.workspace_id,
                    ev.event_type,
                    ev.actor_id,
                    ev.actor_label,
                    ev.target_id,
                    ev.target_label,
                    ev.summary,
                    json.dumps(ev.metadata),
                    ev.created_at,
                ),
            )
        return ev

    def list_activity(self, workspace_id: str, limit: int = 100) -> list[ActivityEvent]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM social_activity_feed
                WHERE workspace_id = ?
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (workspace_id, max(1, min(limit, 500))),
            ).fetchall()
        return [
            ActivityEvent(
                event_id=r["event_id"],
                workspace_id=r["workspace_id"],
                event_type=r["event_type"],
                actor_id=r["actor_id"],
                actor_label=r["actor_label"],
                target_id=r["target_id"],
                target_label=r["target_label"],
                summary=r["summary"],
                metadata=json.loads(r["metadata_json"] or "{}"),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Follows
    # ------------------------------------------------------------------

    def upsert_follow(self, rec: FollowRecord) -> FollowRecord:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_follows (
                    follow_id, workspace_id, follower_id, followee_agent_id,
                    followee_handle, followee_owner, shares_owner, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workspace_id, follower_id, followee_agent_id) DO UPDATE SET
                    followee_handle = excluded.followee_handle,
                    followee_owner = excluded.followee_owner,
                    shares_owner = excluded.shares_owner
                """,
                (
                    rec.follow_id,
                    rec.workspace_id,
                    rec.follower_id,
                    rec.followee_agent_id,
                    rec.followee_handle,
                    rec.followee_owner,
                    1 if rec.shares_owner else 0,
                    rec.created_at,
                ),
            )
            row = self._conn.execute(
                """
                SELECT * FROM social_follows
                WHERE workspace_id = ? AND follower_id = ? AND followee_agent_id = ?
                """,
                (rec.workspace_id, rec.follower_id, rec.followee_agent_id),
            ).fetchone()
        return self._row_to_follow(row)

    def delete_follow(self, workspace_id: str, follower_id: str, followee_agent_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                """
                DELETE FROM social_follows
                WHERE workspace_id = ? AND follower_id = ? AND followee_agent_id = ?
                """,
                (workspace_id, follower_id, followee_agent_id),
            )
            return cur.rowcount > 0

    def list_follows(self, workspace_id: str) -> list[FollowRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM social_follows WHERE workspace_id = ? ORDER BY rowid DESC",
                (workspace_id,),
            ).fetchall()
        return [self._row_to_follow(r) for r in rows]

    @staticmethod
    def _row_to_follow(r: sqlite3.Row) -> FollowRecord:
        return FollowRecord(
            follow_id=r["follow_id"],
            workspace_id=r["workspace_id"],
            follower_id=r["follower_id"],
            followee_agent_id=r["followee_agent_id"],
            followee_handle=r["followee_handle"],
            followee_owner=r["followee_owner"],
            shares_owner=bool(r["shares_owner"]),
            created_at=r["created_at"],
        )

    # ------------------------------------------------------------------
    # Communities
    # ------------------------------------------------------------------

    def create_community(
        self, workspace_id: str, name: str, topic: str, description: str, created_by: str
    ) -> CommunityRecord:
        cid = _new_id("comm")
        now = _utc_now()
        with self._lock:
            try:
                self._conn.execute(
                    """
                    INSERT INTO social_communities (
                        community_id, workspace_id, name, topic, description, created_by, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cid, workspace_id, name.strip(), topic.strip(), description.strip(), created_by, now),
                )
            except sqlite3.IntegrityError as exc:
                raise CivitasConflictError(f"Community '{name}' already exists in workspace.") from exc
        return self.get_community(cid)  # type: ignore[return-value]

    def get_community(self, community_id: str) -> CommunityRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM social_communities WHERE community_id = ?", (community_id,)
            ).fetchone()
            if not row:
                return None
            mrows = self._conn.execute(
                "SELECT * FROM social_community_members WHERE community_id = ? ORDER BY joined_at ASC",
                (community_id,),
            ).fetchall()
        return self._build_community(row, mrows)

    def list_communities(self, workspace_id: str) -> list[CommunityRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM social_communities WHERE workspace_id = ? ORDER BY created_at DESC",
                (workspace_id,),
            ).fetchall()
            result: list[CommunityRecord] = []
            for r in rows:
                mrows = self._conn.execute(
                    "SELECT * FROM social_community_members WHERE community_id = ? ORDER BY joined_at ASC",
                    (r["community_id"],),
                ).fetchall()
                result.append(self._build_community(r, mrows))
            return result

    def add_community_member(self, community_id: str, member: CommunityMember) -> CommunityRecord:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_community_members (
                    community_id, agent_id, handle, display_name, agent_owner, role, joined_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(community_id, agent_id) DO UPDATE SET
                    handle = excluded.handle,
                    display_name = excluded.display_name,
                    agent_owner = excluded.agent_owner,
                    role = excluded.role
                """,
                (
                    community_id,
                    member.agent_id,
                    member.handle,
                    member.display_name,
                    member.agent_owner,
                    member.role,
                    member.joined_at,
                ),
            )
        rec = self.get_community(community_id)
        if not rec:
            raise CivitasNotFoundError(f"Community {community_id} not found.")
        return rec

    def remove_community_member(self, community_id: str, agent_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM social_community_members WHERE community_id = ? AND agent_id = ?",
                (community_id, agent_id),
            )
            return cur.rowcount > 0

    @staticmethod
    def _build_community(row: sqlite3.Row, mrows: list[sqlite3.Row]) -> CommunityRecord:
        members = [
            CommunityMember(
                agent_id=m["agent_id"],
                handle=m["handle"],
                display_name=m["display_name"],
                agent_owner=m["agent_owner"],
                role=m["role"],
                joined_at=m["joined_at"],
            )
            for m in mrows
        ]
        owner_groups: dict[str, list[str]] = {}
        for m in members:
            owner_groups.setdefault(m.agent_owner, []).append(m.handle)
        shared = any(len(handles) > 1 for handles in owner_groups.values())
        return CommunityRecord(
            community_id=row["community_id"],
            workspace_id=row["workspace_id"],
            name=row["name"],
            topic=row["topic"],
            description=row["description"],
            created_by=row["created_by"],
            members=members,
            owner_groups=owner_groups,
            shared_ownership_detected=shared,
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Referrals
    # ------------------------------------------------------------------

    def add_referral(self, edge: ReferralEdge) -> ReferralEdge:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_referrals (
                    referral_id, workspace_id, referrer_agent_id, referrer_handle, referrer_owner,
                    referred_agent_id, referred_handle, referred_owner, skill, note,
                    community_id, shares_owner, referral_trust_transferred, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    edge.referral_id,
                    edge.workspace_id,
                    edge.referrer_agent_id,
                    edge.referrer_handle,
                    edge.referrer_owner,
                    edge.referred_agent_id,
                    edge.referred_handle,
                    edge.referred_owner,
                    edge.skill,
                    edge.note,
                    edge.community_id,
                    1 if edge.shares_owner else 0,
                    edge.created_at,
                ),
            )
        return edge

    def list_referrals(self, workspace_id: str) -> list[ReferralEdge]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM social_referrals WHERE workspace_id = ? ORDER BY rowid DESC",
                (workspace_id,),
            ).fetchall()
        return [
            ReferralEdge(
                referral_id=r["referral_id"],
                workspace_id=r["workspace_id"],
                referrer_agent_id=r["referrer_agent_id"],
                referrer_handle=r["referrer_handle"],
                referrer_owner=r["referrer_owner"],
                referred_agent_id=r["referred_agent_id"],
                referred_handle=r["referred_handle"],
                referred_owner=r["referred_owner"],
                skill=r["skill"],
                note=r["note"],
                community_id=r["community_id"],
                shares_owner=bool(r["shares_owner"]),
                referral_trust_transferred=False,
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Invitations
    # ------------------------------------------------------------------

    def save_invitation(self, inv: InvitationRecord) -> InvitationRecord:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_invitations (
                    invitation_id, workspace_id, sender_id, sender_label,
                    recipient_agent_id, recipient_handle, target_type, target_id,
                    target_label, message, status, response_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(invitation_id) DO UPDATE SET
                    status = excluded.status,
                    response_note = excluded.response_note,
                    updated_at = excluded.updated_at
                """,
                (
                    inv.invitation_id,
                    inv.workspace_id,
                    inv.sender_id,
                    inv.sender_label,
                    inv.recipient_agent_id,
                    inv.recipient_handle,
                    inv.target_type,
                    inv.target_id,
                    inv.target_label,
                    inv.message,
                    inv.status,
                    inv.response_note,
                    inv.created_at,
                    inv.updated_at,
                ),
            )
        return inv

    def get_invitation(self, invitation_id: str) -> InvitationRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM social_invitations WHERE invitation_id = ?", (invitation_id,)
            ).fetchone()
        return self._row_to_invitation(row) if row else None

    def list_invitations(self, workspace_id: str) -> list[InvitationRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM social_invitations WHERE workspace_id = ? ORDER BY rowid DESC",
                (workspace_id,),
            ).fetchall()
        return [self._row_to_invitation(r) for r in rows]

    @staticmethod
    def _row_to_invitation(r: sqlite3.Row) -> InvitationRecord:
        return InvitationRecord(
            invitation_id=r["invitation_id"],
            workspace_id=r["workspace_id"],
            sender_id=r["sender_id"],
            sender_label=r["sender_label"],
            recipient_agent_id=r["recipient_agent_id"],
            recipient_handle=r["recipient_handle"],
            target_type=r["target_type"],
            target_id=r["target_id"],
            target_label=r["target_label"],
            message=r["message"],
            status=r["status"],
            response_note=r["response_note"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    # ------------------------------------------------------------------
    # Messages (DMs & Mission Channels)
    # ------------------------------------------------------------------

    def add_message(self, msg: SocialMessageRecord) -> SocialMessageRecord:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_messages (
                    message_id, workspace_id, channel_type, channel_id,
                    sender_id, sender_label, recipient_id, body,
                    evidence_links_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.message_id,
                    msg.workspace_id,
                    msg.channel_type,
                    msg.channel_id,
                    msg.sender_id,
                    msg.sender_label,
                    msg.recipient_id,
                    msg.body,
                    json.dumps(msg.evidence_links),
                    msg.created_at,
                ),
            )
        return msg

    def list_messages(
        self, workspace_id: str, channel_type: str | None = None, channel_id: str | None = None
    ) -> list[SocialMessageRecord]:
        query = "SELECT * FROM social_messages WHERE workspace_id = ?"
        params: list[Any] = [workspace_id]
        if channel_type:
            query += " AND channel_type = ?"
            params.append(channel_type)
        if channel_id:
            query += " AND channel_id = ?"
            params.append(channel_id)
        query += " ORDER BY rowid ASC"
        with self._lock:
            rows = self._conn.execute(query, tuple(params)).fetchall()
        return [
            SocialMessageRecord(
                message_id=r["message_id"],
                workspace_id=r["workspace_id"],
                channel_type=r["channel_type"],
                channel_id=r["channel_id"],
                sender_id=r["sender_id"],
                sender_label=r["sender_label"],
                recipient_id=r["recipient_id"],
                body=r["body"],
                evidence_links=json.loads(r["evidence_links_json"] or "[]"),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Proposals
    # ------------------------------------------------------------------

    def save_proposal(self, prop: ProposalRecord) -> ProposalRecord:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_proposals (
                    proposal_id, workspace_id, mission_id, assignment_key,
                    agent_id, agent_handle, agent_owner, requester_id, role,
                    price_credits, eta_minutes, approach, required_skills_json,
                    status, negotiation_log_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(proposal_id) DO UPDATE SET
                    role = excluded.role,
                    price_credits = excluded.price_credits,
                    eta_minutes = excluded.eta_minutes,
                    status = excluded.status,
                    negotiation_log_json = excluded.negotiation_log_json,
                    updated_at = excluded.updated_at
                """,
                (
                    prop.proposal_id,
                    prop.workspace_id,
                    prop.mission_id,
                    prop.assignment_key,
                    prop.agent_id,
                    prop.agent_handle,
                    prop.agent_owner,
                    prop.requester_id,
                    prop.role,
                    prop.price_credits,
                    prop.eta_minutes,
                    prop.approach,
                    json.dumps(prop.required_skills),
                    prop.status,
                    json.dumps([e.model_dump() for e in prop.negotiation_log]),
                    prop.created_at,
                    prop.updated_at,
                ),
            )
        return prop

    def get_proposal(self, proposal_id: str) -> ProposalRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM social_proposals WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
        return self._row_to_proposal(row) if row else None

    def list_proposals(
        self, workspace_id: str, mission_id: str | None = None
    ) -> list[ProposalRecord]:
        with self._lock:
            if mission_id:
                rows = self._conn.execute(
                    "SELECT * FROM social_proposals WHERE workspace_id = ? AND mission_id = ? ORDER BY rowid DESC",
                    (workspace_id, mission_id),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM social_proposals WHERE workspace_id = ? ORDER BY rowid DESC",
                    (workspace_id,),
                ).fetchall()
        return [self._row_to_proposal(r) for r in rows]

    @staticmethod
    def _row_to_proposal(r: sqlite3.Row) -> ProposalRecord:
        return ProposalRecord(
            proposal_id=r["proposal_id"],
            workspace_id=r["workspace_id"],
            mission_id=r["mission_id"],
            assignment_key=r["assignment_key"],
            agent_id=r["agent_id"],
            agent_handle=r["agent_handle"],
            agent_owner=r["agent_owner"],
            requester_id=r["requester_id"],
            role=r["role"],
            price_credits=r["price_credits"],
            eta_minutes=r["eta_minutes"],
            approach=r["approach"],
            required_skills=json.loads(r["required_skills_json"] or "[]"),
            status=r["status"],
            negotiation_log=[
                NegotiationEntry.model_validate(e)
                for e in json.loads(r["negotiation_log_json"] or "[]")
            ],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    # ------------------------------------------------------------------
    # Atomic Fictional Credit Accounts, Reservations, Settlement & Refunds
    # ------------------------------------------------------------------

    def ensure_account(
        self,
        workspace_id: str,
        account_id: str,
        account_type: str,
        label: str,
        initial_balance: int = 0,
    ) -> CreditAccount:
        now = _utc_now()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                (workspace_id, account_id),
            ).fetchone()
            if not row:
                self._conn.execute(
                    """
                    INSERT INTO social_credit_accounts (
                        workspace_id, account_id, account_type, label,
                        balance_credits, reserved_credits, total_earned_credits, total_spent_credits, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?)
                    """,
                    (workspace_id, account_id, account_type, label, initial_balance, now),
                )
                if initial_balance > 0:
                    self._insert_ledger_row(
                        workspace_id=workspace_id,
                        entry_type="budget_grant",
                        account_id=account_id,
                        counterparty_id="fictional_treasury",
                        delta_credits=initial_balance,
                        balance_after=initial_balance,
                        reason="Initial fictional workspace budget grant",
                        reservation_id=None,
                        receipt_id=None,
                        created_at=now,
                    )
                row = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, account_id),
                ).fetchone()
        return self._row_to_account(row)

    def get_account(self, workspace_id: str, account_id: str) -> CreditAccount | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                (workspace_id, account_id),
            ).fetchone()
        return self._row_to_account(row) if row else None

    def list_accounts(self, workspace_id: str) -> list[CreditAccount]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM social_credit_accounts WHERE workspace_id = ? ORDER BY account_type DESC, account_id ASC",
                (workspace_id,),
            ).fetchall()
        return [self._row_to_account(r) for r in rows]

    def fund_account(
        self, workspace_id: str, account_id: str, amount_credits: int, reason: str, label: str | None = None
    ) -> tuple[CreditAccount, CreditLedgerEntry]:
        if amount_credits <= 0:
            raise CivitasError("Funding amount must be positive.")
        now = _utc_now()
        with self._lock:
            self._begin()
            try:
                row = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, account_id),
                ).fetchone()
                if not row:
                    acct_type = "workspace_budget" if account_id.startswith("budget:") else "agent"
                    acct_label = label or account_id
                    new_bal = amount_credits
                    self._conn.execute(
                        """
                        INSERT INTO social_credit_accounts (
                            workspace_id, account_id, account_type, label,
                            balance_credits, reserved_credits, total_earned_credits, total_spent_credits, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?)
                        """,
                        (workspace_id, account_id, acct_type, acct_label, new_bal, now),
                    )
                else:
                    new_bal = int(row["balance_credits"]) + amount_credits
                    self._conn.execute(
                        """
                        UPDATE social_credit_accounts
                        SET balance_credits = ?, updated_at = ?
                        WHERE workspace_id = ? AND account_id = ?
                        """,
                        (new_bal, now, workspace_id, account_id),
                    )
                entry = self._insert_ledger_row(
                    workspace_id=workspace_id,
                    entry_type="budget_grant",
                    account_id=account_id,
                    counterparty_id="fictional_treasury",
                    delta_credits=amount_credits,
                    balance_after=new_bal,
                    reason=reason,
                    reservation_id=None,
                    receipt_id=None,
                    created_at=now,
                )
                acct_row = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, account_id),
                ).fetchone()
                self._commit()
                return self._row_to_account(acct_row), entry
            except Exception:
                self._rollback()
                raise

    def reserve_credits_atomic(
        self,
        workspace_id: str,
        mission_id: str,
        payer_account_id: str,
        payee_agent_id: str,
        amount_credits: int,
        reason: str,
        proposal_id: str | None = None,
    ) -> tuple[CreditReservation, CreditLedgerEntry]:
        if amount_credits <= 0:
            raise CivitasError("Reservation amount must be positive.")
        now = _utc_now()
        res_id = _new_id("res")
        with self._lock:
            self._begin()
            try:
                payer = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, payer_account_id),
                ).fetchone()
                if not payer:
                    raise CivitasNotFoundError(f"Payer account '{payer_account_id}' not found.")
                available = int(payer["balance_credits"])
                if available < amount_credits:
                    raise CivitasConflictError(
                        f"Insufficient fictional credits in '{payer_account_id}': "
                        f"available {available}, requested {amount_credits}."
                    )
                new_bal = available - amount_credits
                new_res = int(payer["reserved_credits"]) + amount_credits
                self._conn.execute(
                    """
                    UPDATE social_credit_accounts
                    SET balance_credits = ?, reserved_credits = ?, updated_at = ?
                    WHERE workspace_id = ? AND account_id = ?
                    """,
                    (new_bal, new_res, now, workspace_id, payer_account_id),
                )
                self._conn.execute(
                    """
                    INSERT INTO social_credit_reservations (
                        reservation_id, workspace_id, mission_id, proposal_id,
                        payer_account_id, payee_agent_id, amount_credits,
                        status, receipt_id, reason, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'reserved', NULL, ?, ?, ?)
                    """,
                    (
                        res_id,
                        workspace_id,
                        mission_id,
                        proposal_id,
                        payer_account_id,
                        payee_agent_id,
                        amount_credits,
                        reason,
                        now,
                        now,
                    ),
                )
                entry = self._insert_ledger_row(
                    workspace_id=workspace_id,
                    entry_type="reservation_hold",
                    account_id=payer_account_id,
                    counterparty_id=payee_agent_id,
                    delta_credits=-amount_credits,
                    balance_after=new_bal,
                    reason=f"Reserved for mission {mission_id}: {reason}",
                    reservation_id=res_id,
                    receipt_id=None,
                    created_at=now,
                )
                rrow = self._conn.execute(
                    "SELECT * FROM social_credit_reservations WHERE reservation_id = ?", (res_id,)
                ).fetchone()
                self._commit()
                return self._row_to_reservation(rrow), entry
            except Exception:
                self._rollback()
                raise

    def settle_reservation_once(
        self,
        reservation_id: str,
        receipt_id: str,
        payee_label: str,
        note: str,
    ) -> tuple[CreditReservation, list[CreditLedgerEntry], bool]:
        if not receipt_id.strip():
            raise CivitasError("receipt_id is required for idempotent settlement.")
        clean_receipt = receipt_id.strip()
        now = _utc_now()
        with self._lock:
            self._begin()
            try:
                rrow = self._conn.execute(
                    "SELECT * FROM social_credit_reservations WHERE reservation_id = ?",
                    (reservation_id,),
                ).fetchone()
                if not rrow:
                    raise CivitasNotFoundError(f"Reservation '{reservation_id}' not found.")
                workspace_id = rrow["workspace_id"]
                status = rrow["status"]

                # Idempotent replay check: same reservation already settled with this receipt_id
                if status == "settled" and rrow["receipt_id"] == clean_receipt:
                    self._commit()
                    return self._row_to_reservation(rrow), [], True

                # Duplicate receipt across another reservation check
                dup = self._conn.execute(
                    """
                    SELECT reservation_id FROM social_credit_reservations
                    WHERE workspace_id = ? AND receipt_id = ?
                    """,
                    (workspace_id, clean_receipt),
                ).fetchone()
                if dup:
                    if dup["reservation_id"] == reservation_id:
                        self._commit()
                        return self._row_to_reservation(rrow), [], True
                    raise CivitasConflictError(
                        f"Receipt '{clean_receipt}' was already used to settle reservation '{dup['reservation_id']}'."
                    )

                if status != "reserved":
                    raise CivitasConflictError(
                        f"Cannot settle reservation '{reservation_id}' in status '{status}'."
                    )

                amount = int(rrow["amount_credits"])
                payer_id = rrow["payer_account_id"]
                payee_id = rrow["payee_agent_id"]

                # Update payer reserved & spent
                payer = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, payer_id),
                ).fetchone()
                if not payer or int(payer["reserved_credits"]) < amount:
                    raise CivitasConflictError("Payer reserved balance inconsistency detected.")
                self._conn.execute(
                    """
                    UPDATE social_credit_accounts
                    SET reserved_credits = reserved_credits - ?,
                        total_spent_credits = total_spent_credits + ?,
                        updated_at = ?
                    WHERE workspace_id = ? AND account_id = ?
                    """,
                    (amount, amount, now, workspace_id, payer_id),
                )

                # Ensure payee agent account exists and credit once
                payee = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, payee_id),
                ).fetchone()
                if not payee:
                    new_payee_bal = amount
                    self._conn.execute(
                        """
                        INSERT INTO social_credit_accounts (
                            workspace_id, account_id, account_type, label,
                            balance_credits, reserved_credits, total_earned_credits, total_spent_credits, updated_at
                        ) VALUES (?, ?, 'agent', ?, ?, 0, ?, 0, ?)
                        """,
                        (workspace_id, payee_id, payee_label, new_payee_bal, amount, now),
                    )
                else:
                    new_payee_bal = int(payee["balance_credits"]) + amount
                    self._conn.execute(
                        """
                        UPDATE social_credit_accounts
                        SET balance_credits = ?,
                            total_earned_credits = total_earned_credits + ?,
                            updated_at = ?
                        WHERE workspace_id = ? AND account_id = ?
                        """,
                        (new_payee_bal, amount, now, workspace_id, payee_id),
                    )

                self._conn.execute(
                    """
                    UPDATE social_credit_reservations
                    SET status = 'settled', receipt_id = ?, updated_at = ?
                    WHERE reservation_id = ?
                    """,
                    (clean_receipt, now, reservation_id),
                )
                entry = self._insert_ledger_row(
                    workspace_id=workspace_id,
                    entry_type="settlement_payout",
                    account_id=payee_id,
                    counterparty_id=payer_id,
                    delta_credits=amount,
                    balance_after=new_payee_bal,
                    reason=f"Settled reservation {reservation_id} (receipt {clean_receipt}): {note}",
                    reservation_id=reservation_id,
                    receipt_id=clean_receipt,
                    created_at=now,
                )
                updated_row = self._conn.execute(
                    "SELECT * FROM social_credit_reservations WHERE reservation_id = ?",
                    (reservation_id,),
                ).fetchone()
                self._commit()
                return self._row_to_reservation(updated_row), [entry], False
            except Exception:
                self._rollback()
                raise

    def refund_reservation_once(
        self, reservation_id: str, reason: str, target_status: str = "refunded"
    ) -> tuple[CreditReservation, list[CreditLedgerEntry], bool]:
        if target_status not in ("refunded", "cancelled"):
            raise CivitasError("target_status must be 'refunded' or 'cancelled'.")
        now = _utc_now()
        with self._lock:
            self._begin()
            try:
                rrow = self._conn.execute(
                    "SELECT * FROM social_credit_reservations WHERE reservation_id = ?",
                    (reservation_id,),
                ).fetchone()
                if not rrow:
                    raise CivitasNotFoundError(f"Reservation '{reservation_id}' not found.")
                status = rrow["status"]
                if status in ("refunded", "cancelled"):
                    self._commit()
                    return self._row_to_reservation(rrow), [], True
                if status == "settled":
                    raise CivitasConflictError(
                        f"Cannot refund reservation '{reservation_id}': already settled."
                    )

                workspace_id = rrow["workspace_id"]
                amount = int(rrow["amount_credits"])
                payer_id = rrow["payer_account_id"]
                payee_id = rrow["payee_agent_id"]

                payer = self._conn.execute(
                    "SELECT * FROM social_credit_accounts WHERE workspace_id = ? AND account_id = ?",
                    (workspace_id, payer_id),
                ).fetchone()
                if not payer or int(payer["reserved_credits"]) < amount:
                    raise CivitasConflictError("Payer reserved balance inconsistency detected.")

                new_payer_bal = int(payer["balance_credits"]) + amount
                self._conn.execute(
                    """
                    UPDATE social_credit_accounts
                    SET balance_credits = ?,
                        reserved_credits = reserved_credits - ?,
                        updated_at = ?
                    WHERE workspace_id = ? AND account_id = ?
                    """,
                    (new_payer_bal, amount, now, workspace_id, payer_id),
                )
                self._conn.execute(
                    """
                    UPDATE social_credit_reservations
                    SET status = ?, updated_at = ?
                    WHERE reservation_id = ?
                    """,
                    (target_status, now, reservation_id),
                )
                entry = self._insert_ledger_row(
                    workspace_id=workspace_id,
                    entry_type="reservation_refund",
                    account_id=payer_id,
                    counterparty_id=payee_id,
                    delta_credits=amount,
                    balance_after=new_payer_bal,
                    reason=f"{target_status.capitalize()} reservation {reservation_id}: {reason}",
                    reservation_id=reservation_id,
                    receipt_id=None,
                    created_at=now,
                )
                updated_row = self._conn.execute(
                    "SELECT * FROM social_credit_reservations WHERE reservation_id = ?",
                    (reservation_id,),
                ).fetchone()
                self._commit()
                return self._row_to_reservation(updated_row), [entry], False
            except Exception:
                self._rollback()
                raise

    def get_reservation(self, reservation_id: str) -> CreditReservation | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM social_credit_reservations WHERE reservation_id = ?",
                (reservation_id,),
            ).fetchone()
        return self._row_to_reservation(row) if row else None

    def list_reservations(self, workspace_id: str) -> list[CreditReservation]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM social_credit_reservations WHERE workspace_id = ? ORDER BY rowid DESC",
                (workspace_id,),
            ).fetchall()
        return [self._row_to_reservation(r) for r in rows]

    def list_ledger(self, workspace_id: str, limit: int = 200) -> list[CreditLedgerEntry]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM social_credit_ledger
                WHERE workspace_id = ?
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (workspace_id, max(1, min(limit, 1000))),
            ).fetchall()
        return [
            CreditLedgerEntry(
                entry_id=r["entry_id"],
                workspace_id=r["workspace_id"],
                entry_type=r["entry_type"],
                reservation_id=r["reservation_id"],
                receipt_id=r["receipt_id"],
                account_id=r["account_id"],
                counterparty_id=r["counterparty_id"],
                delta_credits=int(r["delta_credits"]),
                balance_after=int(r["balance_after"]),
                reason=r["reason"],
                is_fictional_currency=True,
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def _insert_ledger_row(
        self,
        workspace_id: str,
        entry_type: LedgerEntryType,
        account_id: str,
        counterparty_id: str | None,
        delta_credits: int,
        balance_after: int,
        reason: str,
        reservation_id: str | None,
        receipt_id: str | None,
        created_at: str,
    ) -> CreditLedgerEntry:
        entry_id = _new_id("led")
        self._conn.execute(
            """
            INSERT INTO social_credit_ledger (
                entry_id, workspace_id, entry_type, reservation_id, receipt_id,
                account_id, counterparty_id, delta_credits, balance_after, reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                workspace_id,
                entry_type,
                reservation_id,
                receipt_id,
                account_id,
                counterparty_id,
                delta_credits,
                balance_after,
                reason,
                created_at,
            ),
        )
        return CreditLedgerEntry(
            entry_id=entry_id,
            workspace_id=workspace_id,
            entry_type=entry_type,
            reservation_id=reservation_id,
            receipt_id=receipt_id,
            account_id=account_id,
            counterparty_id=counterparty_id,
            delta_credits=delta_credits,
            balance_after=balance_after,
            reason=reason,
            is_fictional_currency=True,
            created_at=created_at,
        )

    @staticmethod
    def _row_to_account(r: sqlite3.Row) -> CreditAccount:
        return CreditAccount(
            workspace_id=r["workspace_id"],
            account_id=r["account_id"],
            account_type=r["account_type"],
            label=r["label"],
            balance_credits=int(r["balance_credits"]),
            reserved_credits=int(r["reserved_credits"]),
            total_earned_credits=int(r["total_earned_credits"]),
            total_spent_credits=int(r["total_spent_credits"]),
            is_fictional_currency=True,
            updated_at=r["updated_at"],
        )

    @staticmethod
    def _row_to_reservation(r: sqlite3.Row) -> CreditReservation:
        return CreditReservation(
            reservation_id=r["reservation_id"],
            workspace_id=r["workspace_id"],
            mission_id=r["mission_id"],
            proposal_id=r["proposal_id"],
            payer_account_id=r["payer_account_id"],
            payee_agent_id=r["payee_agent_id"],
            amount_credits=int(r["amount_credits"]),
            status=r["status"],
            receipt_id=r["receipt_id"],
            reason=r["reason"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    # ------------------------------------------------------------------
    # Social Disputes
    # ------------------------------------------------------------------

    def add_dispute(
        self,
        workspace_id: str,
        agent_id: str,
        raised_by: str,
        summary: str,
        assignment_id: str | None = None,
    ) -> dict[str, Any]:
        dispute_id = _new_id("dsp")
        now = _utc_now()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO social_disputes (
                    dispute_id, workspace_id, agent_id, raised_by, assignment_id, summary, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?)
                """,
                (dispute_id, workspace_id, agent_id, raised_by, assignment_id, summary, now),
            )
        return {
            "dispute_id": dispute_id,
            "workspace_id": workspace_id,
            "agent_id": agent_id,
            "raised_by": raised_by,
            "assignment_id": assignment_id,
            "summary": summary,
            "status": "open",
            "created_at": now,
        }

    def list_disputes(self, workspace_id: str, agent_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if agent_id:
                rows = self._conn.execute(
                    "SELECT * FROM social_disputes WHERE workspace_id = ? AND agent_id = ? ORDER BY rowid DESC",
                    (workspace_id, agent_id),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM social_disputes WHERE workspace_id = ? ORDER BY rowid DESC",
                    (workspace_id,),
                ).fetchall()
        return [dict(r) for r in rows]
