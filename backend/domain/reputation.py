from __future__ import annotations

import uuid

from backend.domain.models import AgentProfile, LedgerEntry


class ReputationLedger:
    """Append-only capability ledger bounded to [0, 100] with unique credit enforcement."""

    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []
        self._credited_obligations: set[tuple[str, str, str]] = set()
        self._penalized_incidents: set[tuple[str, str, str]] = set()

    @property
    def entries(self) -> list[LedgerEntry]:
        return list(self._entries)

    def award_completion(
        self,
        *,
        run_id: str,
        agent: AgentProfile,
        capability: str,
        obligation_id: str,
        timestamp: str,
        delta: int = 5,
        reason: str = "Independently verified completed obligation",
    ) -> LedgerEntry | None:
        """Award standing once per (run_id, obligation_id, agent_id)."""
        key = (run_id, obligation_id, agent.id)
        if key in self._credited_obligations:
            return None

        before = agent.standing
        after = max(0, min(100, before + delta))
        agent.standing = after
        agent.completed_checks += 1
        self._credited_obligations.add(key)

        entry = LedgerEntry(
            id=f"LED-{uuid.uuid4().hex[:8].upper()}",
            run_id=run_id,
            agent_id=agent.id,
            capability=capability,
            before=before,
            after=after,
            delta=after - before,
            reason=reason,
            obligation_id=obligation_id,
            timestamp=timestamp,
        )
        self._entries.append(entry)
        return entry

    def apply_penalty(
        self,
        *,
        run_id: str,
        agent: AgentProfile,
        capability: str,
        incident_id: str,
        timestamp: str,
        penalty: int,
        reason: str,
        obligation_id: str | None = None,
    ) -> LedgerEntry | None:
        """Apply account misconduct penalty once per (run_id, incident_id, agent_id)."""
        key = (run_id, incident_id, agent.id)
        if key in self._penalized_incidents:
            return None

        amount = abs(penalty)
        before = agent.standing
        after = max(0, min(100, before - amount))
        agent.standing = after
        self._penalized_incidents.add(key)

        entry = LedgerEntry(
            id=f"LED-{uuid.uuid4().hex[:8].upper()}",
            run_id=run_id,
            agent_id=agent.id,
            capability=capability,
            before=before,
            after=after,
            delta=after - before,
            reason=reason,
            obligation_id=obligation_id or incident_id,
            timestamp=timestamp,
        )
        self._entries.append(entry)
        return entry
