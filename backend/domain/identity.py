from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from typing import Any

from backend.domain.models import AgentProfile, SignedEnvelope


class IdentityError(ValueError):
    """Raised when message authentication or replay checks fail."""


class IdentityRegistry:
    """Local per-agent HMAC-SHA256 authentication and replay protection."""

    def __init__(self) -> None:
        self._secrets: dict[str, bytes] = {}
        self._seen_nonces: set[tuple[str, str, str]] = set()
        self._seen_message_ids: set[str] = set()

    def register_agent(self, agent_id: str) -> None:
        if agent_id not in self._secrets:
            self._secrets[agent_id] = secrets.token_bytes(32)

    @staticmethod
    def compute_payload_hash(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _canonical_signing_input(
        *,
        message_id: str,
        run_id: str,
        sender_id: str,
        recipient_id: str,
        obligation_id: str | None,
        nonce: str,
        payload_hash: str,
    ) -> bytes:
        body = {
            "message_id": message_id,
            "run_id": run_id,
            "sender_id": sender_id,
            "recipient_id": recipient_id,
            "obligation_id": obligation_id,
            "nonce": nonce,
            "payload_hash": payload_hash,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def sign_envelope(
        self,
        *,
        message_id: str,
        run_id: str,
        sender_id: str,
        recipient_id: str,
        payload: dict[str, Any],
        obligation_id: str | None = None,
        nonce: str | None = None,
    ) -> SignedEnvelope:
        if sender_id not in self._secrets:
            raise IdentityError(f"Unregistered sender: {sender_id}")
        used_nonce = nonce or secrets.token_hex(12)
        payload_hash = self.compute_payload_hash(payload)
        signing_input = self._canonical_signing_input(
            message_id=message_id,
            run_id=run_id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            obligation_id=obligation_id,
            nonce=used_nonce,
            payload_hash=payload_hash,
        )
        sig = hmac.new(self._secrets[sender_id], signing_input, hashlib.sha256).hexdigest()
        return SignedEnvelope(
            message_id=message_id,
            run_id=run_id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            obligation_id=obligation_id,
            nonce=used_nonce,
            payload=payload,
            payload_hash=payload_hash,
            signature=sig,
        )

    def verify_envelope(
        self,
        envelope: SignedEnvelope,
        *,
        expected_run_id: str,
        expected_recipient_id: str | None = None,
        expected_obligation_id: str | None = None,
        record_nonce: bool = True,
    ) -> tuple[bool, str]:
        if envelope.sender_id not in self._secrets:
            return False, f"Unknown sender {envelope.sender_id}"
        if envelope.run_id != expected_run_id:
            return False, f"Cross-run envelope reuse ({envelope.run_id} != {expected_run_id})"
        if expected_recipient_id and envelope.recipient_id != expected_recipient_id:
            return False, f"Recipient mismatch ({envelope.recipient_id} != {expected_recipient_id})"
        if expected_obligation_id is not None and envelope.obligation_id != expected_obligation_id:
            return False, "Obligation binding mismatch"

        nonce_key = (envelope.run_id, envelope.sender_id, envelope.nonce)
        if envelope.message_id in self._seen_message_ids or nonce_key in self._seen_nonces:
            return False, "Duplicate message_id or replayed nonce"

        expected_hash = self.compute_payload_hash(envelope.payload)
        if not hmac.compare_digest(expected_hash, envelope.payload_hash):
            return False, "Payload hash mismatch"

        signing_input = self._canonical_signing_input(
            message_id=envelope.message_id,
            run_id=envelope.run_id,
            sender_id=envelope.sender_id,
            recipient_id=envelope.recipient_id,
            obligation_id=envelope.obligation_id,
            nonce=envelope.nonce,
            payload_hash=envelope.payload_hash,
        )
        expected_sig = hmac.new(
            self._secrets[envelope.sender_id], signing_input, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, envelope.signature):
            return False, "Invalid HMAC-SHA256 signature"

        if record_nonce:
            self._seen_message_ids.add(envelope.message_id)
            self._seen_nonces.add(nonce_key)
        return True, "HMAC-SHA256 verified"


def has_permission(agent: AgentProfile, required_permission: str) -> bool:
    """Check whether an agent currently holds a live permission."""
    return required_permission in agent.permissions
