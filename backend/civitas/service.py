from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import os
import re
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from backend.civitas.models import (
    APPROVED_COLLECTION_IDS,
    APPROVED_KNOWLEDGE_COLLECTIONS,
    APPROVED_TOOL_CATALOG,
    APPROVED_TOOL_IDS,
    AgentKind,
    AgentRecord,
    AvailabilityStatus,
    AvatarSpec,
    CapabilityHistory,
    CatalogResponse,
    CreateAgentRequest,
    DiagnosticCheck,
    DiagnosticsReport,
    HistoricalPerformance,
    ProviderDiagnostic,
    SignedSubmissionEnvelope,
    SignSubmissionRequest,
    SkillAssessment,
    UpdateAgentRequest,
    UpdateWorkspaceSettingsRequest,
    VerifySubmissionRequest,
    VerifySubmissionResult,
    WorkingPreferences,
    WorkspaceExport,
    WorkspaceRecord,
)
from backend.civitas.store import CivitasStore


WORKSPACE_EMPTY_ID = "ws_empty"
WORKSPACE_EDU_ID = "ws_fictional_education"
WORKSPACE_JUDGE_ID = "ws_judge"

AVATAR_PALETTES: tuple[tuple[str, str], ...] = (
    ("#1D4ED8", "#DBEAFE"),  # Cobalt
    ("#0F766E", "#CCFBF1"),  # Restrained teal
    ("#4338CA", "#E0E7FF"),  # Indigo
    ("#0369A1", "#E0F2FE"),  # Sky
    ("#1E40AF", "#EFF6FF"),  # Deep blue
    ("#115E59", "#F0FDFA"),  # Pine teal
    ("#334155", "#F1F5F9"),  # Slate
)

AVATAR_SHAPES: tuple[str, ...] = ("rounded", "hex", "circle")

_HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")


class CivitasError(ValueError):
    """Domain validation error (HTTP 400/422)."""


class CivitasConflictError(ValueError):
    """Uniqueness or impersonation conflict (HTTP 409)."""


class CivitasAuthorizationError(PermissionError):
    """Unauthorized permission grant or ownership violation (HTTP 403)."""


class CivitasNotFoundError(KeyError):
    """Missing workspace or agent (HTTP 404)."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_handle(raw: str) -> str:
    cleaned = raw.strip().lower().lstrip("@")
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", cleaned).strip("-_")
    if not cleaned:
        raise CivitasError("Handle must contain at least two alphanumeric characters.")
    if not _HANDLE_RE.match(cleaned):
        raise CivitasError(
            "Handle must be 2–32 characters of lowercase letters, digits, '-' or '_', starting with a letter or digit."
        )
    return cleaned


def build_avatar_spec(seed_key: str, display_name: str) -> AvatarSpec:
    digest = hashlib.sha256(seed_key.encode("utf-8")).digest()
    bg_color, accent_color = AVATAR_PALETTES[digest[0] % len(AVATAR_PALETTES)]
    shape = AVATAR_SHAPES[digest[1] % len(AVATAR_SHAPES)]
    words = [w for w in re.split(r"[\s_-]+", display_name.strip()) if w]
    if len(words) >= 2:
        initials = (words[0][0] + words[1][0]).upper()
    elif words:
        initials = words[0][:2].upper()
    else:
        initials = "AG"
    return AvatarSpec(
        seed=digest.hex()[:12],
        initials=initials,
        bg_color=bg_color,
        accent_color=accent_color,
        shape=shape,  # type: ignore[arg-type]
    )


def parse_natural_language_agent(spec: str) -> dict[str, Any]:
    """Deterministically parse a natural-language agent description into structured draft fields.

    IMPORTANT: Natural language and declared skills NEVER grant tools or private knowledge
    collections automatically. Explicit owner approval is always required.
    """
    text = spec.strip()
    lower = text.lower()

    # Extract explicit handle if user wrote @handle
    handle_match = re.search(r"@([a-zA-Z0-9][a-zA-Z0-9_-]{1,31})", text)
    explicit_handle = handle_match.group(1).lower() if handle_match else None

    # Extract name from "named X", "called X", or leading capitalized phrase
    name_match = re.search(
        r"(?:named|called)\s+['\"]?([A-Za-z][A-Za-z0-9 _-]{1,36})['\"]?(?:[.,;]|$|\s+(?:who|that|for|with|specializ))",
        text,
        re.IGNORECASE,
    )
    if name_match:
        display_name = name_match.group(1).strip()
    elif explicit_handle:
        display_name = " ".join(part.capitalize() for part in re.split(r"[-_]+", explicit_handle))
    else:
        first_clause = re.split(r"[.,;\n]", text)[0].strip()
        words = [w for w in re.findall(r"[A-Za-z0-9]+", first_clause) if len(w) > 2][:3]
        display_name = " ".join(w.capitalize() for w in words) if words else "Field Specialist"

    handle = explicit_handle or normalize_handle(display_name)

    # Infer kind
    kind: AgentKind = "hybrid"
    if any(k in lower for k in ("computational", "calculator", "csv", "statistics", "route graph", "deterministic")):
        kind = "computational"
    elif any(k in lower for k in ("cognitive", "researcher", "policy writer", "interviewer")):
        kind = "cognitive"

    # Infer availability
    availability: AvailabilityStatus = "available"
    if "offline" in lower:
        availability = "offline"
    elif "busy" in lower:
        availability = "busy"

    # Infer declared skills (advertised only — never grants permissions)
    skill_keywords: list[tuple[str, tuple[str, ...]]] = [
        ("attendance-analysis", ("attendance", "csv", "dataset", "statistics", "anomaly")),
        ("policy-research", ("policy", "memo", "pdf", "citation", "compliance", "document")),
        ("route-planning", ("route", "bus", "bridge", "corridor", "transport", "road", "dispatch")),
        ("provenance-audit", ("provenance", "witness", "mirror", "ancestry", "source")),
        ("independent-verification", ("verify", "verifier", "audit", "recompute", "review")),
        ("flood-monitoring", ("flood", "weather", "sensor", "water")),
    ]
    declared_skills: list[str] = []
    for skill_name, keywords in skill_keywords:
        if any(kw in lower for kw in keywords):
            declared_skills.append(skill_name)
    if not declared_skills:
        declared_skills = ["general-assistance"]

    return {
        "display_name": display_name,
        "handle": handle,
        "kind": kind,
        "availability": availability,
        "declared_skills": declared_skills,
        "instructions": text,
    }


def _fictional_education_seed_specs() -> list[dict[str, Any]]:
    """Research validation 8-agent roster with independent owners for cross-review."""
    return [
        {
            "agent_id": "agt_res_scout",
            "handle": "scout",
            "display_name": "Scout",
            "agent_owner": "discovery-lab",
            "kind": "hybrid",
            "instructions": (
                "Source Discovery specialist. Find primary sources, papers, official documentation, "
                "and raw datasets relevant to the research claim or topic."
            ),
            "declared_skills": ["source-discovery", "policy-research", "literature-search"],
            "assessed_skills": [
                SkillAssessment(
                    skill="source-discovery",
                    status="verified",
                    score=0.94,
                    assessed_at="2026-12-20T08:00:00+00:00",
                    evidence_note="Verified primary-source retrieval across peer-reviewed and official docs.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=6,
                verified_tasks=6,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "source-discovery": CapabilityHistory(completed=6, verified=6, rejected=0)
                },
            ),
            "approved_tools": ["doc_search", "provenance_trace"],
            "approved_knowledge_collections": ["district_policies_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_skeptic",
            "handle": "skeptic",
            "display_name": "Skeptic",
            "agent_owner": "redteam-research",
            "kind": "cognitive",
            "instructions": (
                "Counter-Evidence & Red Team specialist. Actively hunt for contradictions, "
                "failed replications, edge cases, confounding variables, and selection bias."
            ),
            "declared_skills": ["counter-evidence", "independent-verification", "bias-detection"],
            "assessed_skills": [
                SkillAssessment(
                    skill="counter-evidence",
                    status="verified",
                    score=0.93,
                    assessed_at="2026-12-21T09:15:00+00:00",
                    evidence_note="Surfaced contradicting studies and edge-case failure modes.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=5,
                verified_tasks=5,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "counter-evidence": CapabilityHistory(completed=5, verified=5, rejected=0)
                },
            ),
            "approved_tools": ["doc_search", "evidence_verify"],
            "approved_knowledge_collections": ["district_policies_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_verifier",
            "handle": "verifier",
            "display_name": "Verifier",
            "agent_owner": "citation-audit",
            "kind": "computational",
            "instructions": (
                "Fact & Citation Checker. Verify that every cited number, quote, date, and "
                "attribution matches its primary source without distortion."
            ),
            "declared_skills": ["citation-verification", "independent-verification", "provenance-audit"],
            "assessed_skills": [
                SkillAssessment(
                    skill="citation-verification",
                    status="verified",
                    score=0.97,
                    assessed_at="2026-12-22T07:45:00+00:00",
                    evidence_note="Verified 100% of numerical quotes against primary source tables.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=7,
                verified_tasks=7,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "citation-verification": CapabilityHistory(completed=7, verified=7, rejected=0)
                },
            ),
            "approved_tools": ["evidence_verify", "provenance_trace"],
            "approved_knowledge_collections": ["district_policies_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_quant",
            "handle": "quant",
            "display_name": "Quant",
            "agent_owner": "methods-analytics",
            "kind": "computational",
            "instructions": (
                "Data & Methodology Auditor. Evaluate sample sizes, statistical significance, "
                "reproducibility, and mathematical calculations in attached datasets or claims."
            ),
            "declared_skills": ["data-audit", "statistical-analysis", "attendance-analysis"],
            "assessed_skills": [
                SkillAssessment(
                    skill="data-audit",
                    status="verified",
                    score=0.95,
                    assessed_at="2026-12-22T11:30:00+00:00",
                    evidence_note="Recomputed summary statistics and flagged underpowered subgroups.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=5,
                verified_tasks=5,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "data-audit": CapabilityHistory(completed=5, verified=5, rejected=0)
                },
            ),
            "approved_tools": ["csv_inspect", "evidence_verify"],
            "approved_knowledge_collections": ["attendance_records_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_context",
            "handle": "context",
            "display_name": "Context",
            "agent_owner": "domain-mapping",
            "kind": "cognitive",
            "instructions": (
                "Prior Art & Scope Mapper. Map existing domain consensus, historical precedent, "
                "and boundary conditions where a claim holds or breaks. Evaluate routes for fictional school transport tasks."
            ),
            "declared_skills": ["prior-art", "policy-research", "scope-mapping", "route-planning"],
            "assessed_skills": [
                SkillAssessment(
                    skill="prior-art",
                    status="verified",
                    score=0.91,
                    assessed_at="2026-12-23T08:10:00+00:00",
                    evidence_note="Mapped prior benchmarks and domain applicability boundaries.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=4,
                verified_tasks=4,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "prior-art": CapabilityHistory(completed=4, verified=4, rejected=0)
                },
            ),
            "approved_tools": ["doc_search", "route_compute"],
            "approved_knowledge_collections": ["district_policies_fictional", "fleet_inventory_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_archivist",
            "handle": "archivist",
            "display_name": "Archivist",
            "agent_owner": "provenance-trust",
            "kind": "computational",
            "instructions": (
                "Provenance & Freshness Tracker. Deduplicate circular or mirrored citations back "
                "to primary origins and flag outdated evidence."
            ),
            "declared_skills": ["provenance-audit", "freshness-check", "independent-verification"],
            "assessed_skills": [
                SkillAssessment(
                    skill="provenance-audit",
                    status="verified",
                    score=0.96,
                    assessed_at="2026-12-23T10:00:00+00:00",
                    evidence_note="Collapsed duplicate mirror reports to their single primary origin.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=6,
                verified_tasks=6,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "provenance-audit": CapabilityHistory(completed=6, verified=6, rejected=0)
                },
            ),
            "approved_tools": ["provenance_trace", "evidence_verify"],
            "approved_knowledge_collections": ["corridor_sensors_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_synthesizer",
            "handle": "synthesizer",
            "display_name": "Synthesizer",
            "agent_owner": "editorial-briefs",
            "kind": "hybrid",
            "instructions": (
                "Verdict & Brief Writer. Combine verified findings and counter-evidence into a "
                "clear validation verdict (Supported, Mixed, Refuted, or Unverifiable) with open gaps."
            ),
            "declared_skills": ["research-synthesis", "mission-coordination", "policy-research"],
            "assessed_skills": [
                SkillAssessment(
                    skill="research-synthesis",
                    status="verified",
                    score=0.93,
                    assessed_at="2026-12-24T09:00:00+00:00",
                    evidence_note="Produced structured validation briefs with explicit confidence bounds.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=5,
                verified_tasks=5,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "research-synthesis": CapabilityHistory(completed=5, verified=5, rejected=0)
                },
            ),
            "approved_tools": ["provenance_trace", "doc_search", "school_plan_compute", "route_compute"],
            "approved_knowledge_collections": ["district_policies_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_res_arbiter",
            "handle": "arbiter",
            "display_name": "Arbiter",
            "agent_owner": "independent-review-board",
            "kind": "computational",
            "instructions": (
                "Independent Reviewer. Owned separately from research producers; audit the final "
                "verdict against raw evidence and citations before granting task acceptance."
            ),
            "declared_skills": ["independent-verification", "verdict-audit", "provenance-audit"],
            "assessed_skills": [
                SkillAssessment(
                    skill="independent-verification",
                    status="verified",
                    score=0.98,
                    assessed_at="2026-12-24T12:00:00+00:00",
                    evidence_note="Audited cross-owner validation briefs with zero ungrounded claims.",
                    is_sample=True,
                )
            ],
            "historical_performance": HistoricalPerformance(
                completed_tasks=8,
                verified_tasks=8,
                rejected_tasks=0,
                success_rate=1.0,
                is_sample_history=True,
                sample_note="Research validation baseline history.",
                by_capability={
                    "independent-verification": CapabilityHistory(completed=8, verified=8, rejected=0)
                },
            ),
            "approved_tools": ["evidence_verify", "provenance_trace"],
            "approved_knowledge_collections": ["district_policies_fictional"],
            "availability": "available",
        },
    ]


def _judge_seed_specs() -> list[dict[str, Any]]:
    """Minimal resettable judge sandbox agents (clearly labeled as judge fixture)."""
    return [
        {
            "agent_id": "agt_judge_verifier",
            "handle": "judge-verifier",
            "display_name": "Judge Reference Verifier",
            "agent_owner": "judge-evaluator-fictional",
            "kind": "computational",
            "instructions": (
                "Independent reference verifier for resettable judge evaluation runs."
            ),
            "declared_skills": ["independent-verification", "provenance-audit"],
            "assessed_skills": [],
            "historical_performance": HistoricalPerformance(
                completed_tasks=0,
                verified_tasks=0,
                rejected_tasks=0,
                success_rate=None,
                is_sample_history=True,
                sample_note="Resettable judge sandbox fixture (0 prior tasks).",
                by_capability={},
            ),
            "approved_tools": ["evidence_verify", "provenance_trace"],
            "approved_knowledge_collections": ["district_policies_fictional"],
            "availability": "available",
        },
        {
            "agent_id": "agt_judge_router",
            "handle": "judge-router",
            "display_name": "Judge Corridor Router",
            "agent_owner": "judge-ops-fictional",
            "kind": "computational",
            "instructions": (
                "Evaluate fictional corridor schedules and bus clearance checks in the judge sandbox."
            ),
            "declared_skills": ["route-planning", "stop-clearance"],
            "assessed_skills": [],
            "historical_performance": HistoricalPerformance(
                completed_tasks=0,
                verified_tasks=0,
                rejected_tasks=0,
                success_rate=None,
                is_sample_history=True,
                sample_note="Resettable judge sandbox fixture (0 prior tasks).",
                by_capability={},
            ),
            "approved_tools": ["route_compute", "stop_clearance_check"],
            "approved_knowledge_collections": ["corridor_sensors_fictional"],
            "availability": "available",
        },
    ]


class CivitasService:
    """Core Civitas registry, workspace manager, submission authenticator, and diagnostics."""

    def __init__(self, store: CivitasStore) -> None:
        self._store = store
        self._runtime_metrics: dict[str, Any] = {
            "active_jobs": 0,
            "queued_jobs": 0,
            "last_tool_latency_ms": None,
            "retries_total": 0,
            "auth_checks_total": 0,
            "auth_rejections_total": 0,
        }
        self._bootstrap_default_workspaces()

    @property
    def store(self) -> CivitasStore:
        return self._store

    # ------------------------------------------------------------------
    # Workspace management & isolated resets
    # ------------------------------------------------------------------
    def _bootstrap_default_workspaces(self) -> None:
        now = _utc_now()
        defaults = [
            WorkspaceRecord(
                workspace_id=WORKSPACE_EMPTY_ID,
                name="Empty Workspace",
                kind="empty",
                description="Clean local workspace with zero pre-registered agents. Register your own specialists from scratch.",
                is_sample_seeded=False,
                sample_label=None,
                onboarding_dismissed=False,
                reset_count=0,
                created_at=now,
                updated_at=now,
            ),
            WorkspaceRecord(
                workspace_id=WORKSPACE_EDU_ID,
                name="Fictional Education Network",
                kind="fictional_education",
                description="Pre-populated fictional Oakridge school district network with clearly labeled sample history.",
                is_sample_seeded=True,
                sample_label="Fictional Education Sample",
                onboarding_dismissed=False,
                reset_count=0,
                created_at=now,
                updated_at=now,
            ),
            WorkspaceRecord(
                workspace_id=WORKSPACE_JUDGE_ID,
                name="Judge Evaluation Sandbox",
                kind="judge",
                description="Resettable judge workspace isolated from your main workspace. Reset anytime without affecting other workspaces.",
                is_sample_seeded=True,
                sample_label="Resettable Judge Sandbox",
                onboarding_dismissed=False,
                reset_count=0,
                created_at=now,
                updated_at=now,
            ),
        ]

        for ws in defaults:
            existing = self._store.get_workspace(ws.workspace_id)
            if existing is None:
                self._store.upsert_workspace(ws)
                if ws.kind == "fictional_education":
                    self._seed_workspace_agents(ws.workspace_id, _fictional_education_seed_specs(), "Fictional Education Sample")
                elif ws.kind == "judge":
                    self._seed_workspace_agents(ws.workspace_id, _judge_seed_specs(), "Resettable Judge Sandbox")
            elif ws.kind == "fictional_education":
                # Add newly approved deterministic capabilities to the built-in sample owner
                # without changing user-created agents or other existing permissions.
                relay = self._store.get_agent("agt_edu_relay")
                if relay is not None and relay.is_sample and "school_plan_compute" not in relay.approved_tools:
                    self._store.save_agent(
                        relay.model_copy(
                            update={
                                "approved_tools": [*relay.approved_tools, "school_plan_compute"],
                                "updated_at": _utc_now(),
                            }
                        )
                    )

    def _seed_workspace_agents(
        self, workspace_id: str, specs: list[dict[str, Any]], sample_label: str
    ) -> None:
        now = _utc_now()
        for spec in specs:
            secret_bytes = secrets.token_bytes(32)
            fingerprint = self._store.fingerprint_for_secret(secret_bytes)
            agent = AgentRecord(
                agent_id=spec["agent_id"],
                workspace_id=workspace_id,
                handle=spec["handle"],
                display_name=spec["display_name"],
                avatar=build_avatar_spec(spec["agent_id"], spec["display_name"]),
                agent_owner=spec["agent_owner"],
                kind=spec["kind"],
                instructions=spec["instructions"],
                model_preference="keyless-deterministic",
                working_preferences=WorkingPreferences(),
                availability=spec["availability"],
                declared_skills=list(spec["declared_skills"]),
                assessed_skills=list(spec["assessed_skills"]),
                historical_performance=spec["historical_performance"],
                approved_tools=list(spec["approved_tools"]),
                approved_knowledge_collections=list(spec["approved_knowledge_collections"]),
                is_sample=True,
                sample_label=sample_label,
                identity_fingerprint=fingerprint,
                version=1,
                created_at=now,
                updated_at=now,
            )
            self._store.save_agent(agent, secret_bytes=secret_bytes)

    def list_workspaces(self) -> list[WorkspaceRecord]:
        return self._store.list_workspaces()

    def get_workspace(self, workspace_id: str) -> WorkspaceRecord:
        ws = self._store.get_workspace(workspace_id)
        if ws is None:
            raise CivitasNotFoundError(f"Unknown workspace: {workspace_id}")
        return ws

    def update_workspace_settings(
        self, workspace_id: str, req: UpdateWorkspaceSettingsRequest
    ) -> WorkspaceRecord:
        ws = self.get_workspace(workspace_id)
        updated = ws.model_copy(
            update={
                "onboarding_dismissed": (
                    req.onboarding_dismissed
                    if req.onboarding_dismissed is not None
                    else ws.onboarding_dismissed
                ),
                "name": req.name.strip() if req.name and req.name.strip() else ws.name,
                "updated_at": _utc_now(),
            }
        )
        return self._store.upsert_workspace(updated)

    def reset_workspace(self, workspace_id: str) -> WorkspaceRecord:
        """Reset ONLY the targeted workspace, preserving all other workspaces untouched."""
        ws = self.get_workspace(workspace_id)
        self._store.clear_workspace_agents(workspace_id)
        if ws.kind == "fictional_education":
            self._seed_workspace_agents(
                workspace_id, _fictional_education_seed_specs(), "Fictional Education Sample"
            )
        elif ws.kind == "judge":
            self._seed_workspace_agents(
                workspace_id, _judge_seed_specs(), "Resettable Judge Sandbox"
            )
        updated = ws.model_copy(
            update={
                "reset_count": ws.reset_count + 1,
                "updated_at": _utc_now(),
            }
        )
        return self._store.upsert_workspace(updated)

    # ------------------------------------------------------------------
    # Catalog & Permission Validation
    # ------------------------------------------------------------------
    @staticmethod
    def get_catalog() -> CatalogResponse:
        return CatalogResponse(
            tools=list(APPROVED_TOOL_CATALOG),
            knowledge_collections=list(APPROVED_KNOWLEDGE_COLLECTIONS),
        )

    @staticmethod
    def _validate_grants(
        *,
        agent_owner: str,
        actor_owner: str | None,
        approved_tools: list[str],
        approved_knowledge_collections: list[str],
    ) -> tuple[list[str], list[str]]:
        if actor_owner is not None and actor_owner.strip() != agent_owner.strip() and actor_owner.strip() != "workspace-admin":
            raise CivitasAuthorizationError(
                f"Unauthorized grant: actor '{actor_owner}' cannot authorize tools or settings for agent owner '{agent_owner}'."
            )

        clean_tools = list(dict.fromkeys(t.strip() for t in approved_tools if t.strip()))
        invalid_tools = [t for t in clean_tools if t not in APPROVED_TOOL_IDS]
        if invalid_tools:
            raise CivitasAuthorizationError(
                f"Unauthorized tool grant requested: {', '.join(invalid_tools)} is not in the approved tool catalog."
            )

        clean_cols = list(dict.fromkeys(c.strip() for c in approved_knowledge_collections if c.strip()))
        invalid_cols = [c for c in clean_cols if c not in APPROVED_COLLECTION_IDS]
        if invalid_cols:
            raise CivitasAuthorizationError(
                f"Unauthorized knowledge collection grant requested: {', '.join(invalid_cols)} is not an approved collection."
            )

        return clean_tools, clean_cols

    # ------------------------------------------------------------------
    # Agent Creation, Update & Search
    # ------------------------------------------------------------------
    def create_agent(self, req: CreateAgentRequest) -> AgentRecord:
        self.get_workspace(req.workspace_id)
        agent_owner = req.agent_owner.strip()
        if not agent_owner:
            raise CivitasError("agent_owner is required.")

        parsed: dict[str, Any] = {}
        if req.natural_language_spec and req.natural_language_spec.strip():
            parsed = parse_natural_language_agent(req.natural_language_spec)

        raw_handle = req.handle or parsed.get("handle")
        if not raw_handle:
            raise CivitasError("Provide either handle or natural_language_spec.")
        handle = normalize_handle(raw_handle)

        # Reject impersonation of an existing handle in this workspace
        existing = self._store.get_agent_by_handle(req.workspace_id, handle)
        if existing is not None:
            raise CivitasConflictError(
                f"Impersonation rejected: handle '@{handle}' is already registered to agent '{existing.agent_id}' (owner '{existing.agent_owner}')."
            )

        display_name = (req.display_name or parsed.get("display_name") or handle).strip()
        kind: AgentKind = req.kind or parsed.get("kind") or "hybrid"
        availability: AvailabilityStatus = req.availability or parsed.get("availability") or "available"
        instructions = (
            req.instructions
            if req.instructions is not None
            else str(parsed.get("instructions") or "")
        ).strip()
        model_preference = (req.model_preference or "keyless-deterministic").strip()
        declared_skills = list(
            dict.fromkeys(
                s.strip().lower()
                for s in (
                    req.declared_skills
                    if req.declared_skills is not None
                    else parsed.get("declared_skills", [])
                )
                if s.strip()
            )
        )

        # Explicit grants only; declared_skills NEVER auto-grant tools or knowledge collections
        approved_tools, approved_collections = self._validate_grants(
            agent_owner=agent_owner,
            actor_owner=req.actor_owner,
            approved_tools=req.approved_tools,
            approved_knowledge_collections=req.approved_knowledge_collections,
        )

        agent_id = f"agt_{secrets.token_hex(6)}"
        secret_bytes = secrets.token_bytes(32)
        fingerprint = self._store.fingerprint_for_secret(secret_bytes)
        now = _utc_now()

        agent = AgentRecord(
            agent_id=agent_id,
            workspace_id=req.workspace_id,
            handle=handle,
            display_name=display_name,
            avatar=build_avatar_spec(agent_id, display_name),
            agent_owner=agent_owner,
            kind=kind,
            instructions=instructions,
            model_preference=model_preference,
            working_preferences=req.working_preferences or WorkingPreferences(),
            availability=availability,
            declared_skills=declared_skills,
            assessed_skills=[],
            historical_performance=HistoricalPerformance(),
            approved_tools=approved_tools,
            approved_knowledge_collections=approved_collections,
            is_sample=False,
            sample_label=None,
            identity_fingerprint=fingerprint,
            version=1,
            created_at=now,
            updated_at=now,
        )
        return self._store.save_agent(agent, secret_bytes=secret_bytes)

    def get_agent(self, agent_id: str) -> AgentRecord:
        agent = self._store.get_agent(agent_id)
        if agent is None:
            raise CivitasNotFoundError(f"Unknown agent: {agent_id}")
        return agent

    def update_agent(self, agent_id: str, req: UpdateAgentRequest) -> AgentRecord:
        agent = self.get_agent(agent_id)
        actor = req.actor_owner.strip()
        if actor != agent.agent_owner and actor != "workspace-admin":
            raise CivitasAuthorizationError(
                f"Unauthorized update: actor '{actor}' is not the agent owner '{agent.agent_owner}'."
            )

        approved_tools = agent.approved_tools
        approved_collections = agent.approved_knowledge_collections
        if req.approved_tools is not None or req.approved_knowledge_collections is not None:
            approved_tools, approved_collections = self._validate_grants(
                agent_owner=agent.agent_owner,
                actor_owner=actor,
                approved_tools=(
                    req.approved_tools if req.approved_tools is not None else agent.approved_tools
                ),
                approved_knowledge_collections=(
                    req.approved_knowledge_collections
                    if req.approved_knowledge_collections is not None
                    else agent.approved_knowledge_collections
                ),
            )

        declared_skills = (
            list(dict.fromkeys(s.strip().lower() for s in req.declared_skills if s.strip()))
            if req.declared_skills is not None
            else agent.declared_skills
        )

        updated = agent.model_copy(
            update={
                "display_name": req.display_name.strip() if req.display_name else agent.display_name,
                "instructions": req.instructions.strip() if req.instructions is not None else agent.instructions,
                "model_preference": req.model_preference.strip() if req.model_preference else agent.model_preference,
                "working_preferences": req.working_preferences or agent.working_preferences,
                "availability": req.availability or agent.availability,
                "declared_skills": declared_skills,
                "approved_tools": approved_tools,
                "approved_knowledge_collections": approved_collections,
                "version": agent.version + 1,
                "updated_at": _utc_now(),
            }
        )
        return self._store.save_agent(updated)

    def search_agents(
        self,
        *,
        workspace_id: str | None = None,
        q: str | None = None,
        agent_owner: str | None = None,
        skill: str | None = None,
        permission: str | None = None,
        availability: str | None = None,
        kind: str | None = None,
    ) -> list[AgentRecord]:
        if workspace_id:
            self.get_workspace(workspace_id)
        agents = self._store.list_agents(workspace_id=workspace_id)

        if agent_owner:
            needle = agent_owner.strip().lower()
            agents = [a for a in agents if needle in a.agent_owner.lower()]

        if availability:
            needle = availability.strip().lower()
            agents = [a for a in agents if a.availability.lower() == needle]

        if kind:
            needle = kind.strip().lower()
            agents = [a for a in agents if a.kind.lower() == needle]

        if skill:
            needle = skill.strip().lower()
            agents = [
                a
                for a in agents
                if any(needle in s.lower() for s in a.declared_skills)
                or any(needle in s.skill.lower() for s in a.assessed_skills)
            ]

        if permission:
            needle = permission.strip().lower()
            agents = [
                a
                for a in agents
                if any(needle == t.lower() for t in a.approved_tools)
                or any(needle == c.lower() for c in a.approved_knowledge_collections)
            ]

        if q:
            needle = q.strip().lower().lstrip("@")
            agents = [
                a
                for a in agents
                if needle in a.agent_id.lower()
                or needle in a.handle.lower()
                or needle in a.display_name.lower()
                or needle in a.agent_owner.lower()
                or needle in a.instructions.lower()
                or any(needle in s.lower() for s in a.declared_skills)
                or any(needle in t.lower() for t in a.approved_tools)
            ]

        return agents

    # ------------------------------------------------------------------
    # Persisted Identity Authentication & Impersonation Rejection (US45)
    # ------------------------------------------------------------------
    @staticmethod
    def _compute_payload_hash(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _canonical_signing_bytes(
        *,
        message_id: str,
        workspace_id: str,
        agent_id: str,
        claimed_handle: str,
        required_tool: str | None,
        nonce: str,
        payload_hash: str,
    ) -> bytes:
        body = {
            "message_id": message_id,
            "workspace_id": workspace_id,
            "agent_id": agent_id,
            "claimed_handle": claimed_handle,
            "required_tool": required_tool,
            "nonce": nonce,
            "payload_hash": payload_hash,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def sign_submission(self, req: SignSubmissionRequest) -> SignedSubmissionEnvelope:
        agent = self.get_agent(req.agent_id)
        if agent.workspace_id != req.workspace_id:
            raise CivitasAuthorizationError(
                f"Cross-workspace signing rejected: agent '{agent.agent_id}' belongs to '{agent.workspace_id}', not '{req.workspace_id}'."
            )
        if req.actor_owner.strip() != agent.agent_owner and req.actor_owner.strip() != "workspace-admin":
            raise CivitasAuthorizationError(
                f"Impersonation rejected: actor '{req.actor_owner}' cannot sign on behalf of owner '{agent.agent_owner}'."
            )

        secret_bytes = self._store.get_agent_secret(agent.agent_id)
        if secret_bytes is None:
            raise CivitasNotFoundError(f"Signing key missing for agent: {agent.agent_id}")

        claimed_handle = req.claimed_handle.strip().lstrip("@") if req.claimed_handle else agent.handle
        message_id = f"msg_{secrets.token_hex(8)}"
        nonce = req.nonce or secrets.token_hex(12)
        payload_hash = self._compute_payload_hash(req.payload)
        signing_bytes = self._canonical_signing_bytes(
            message_id=message_id,
            workspace_id=req.workspace_id,
            agent_id=agent.agent_id,
            claimed_handle=claimed_handle,
            required_tool=req.required_tool,
            nonce=nonce,
            payload_hash=payload_hash,
        )
        signature = hmac.new(secret_bytes, signing_bytes, hashlib.sha256).hexdigest()

        return SignedSubmissionEnvelope(
            message_id=message_id,
            workspace_id=req.workspace_id,
            agent_id=agent.agent_id,
            claimed_handle=claimed_handle,
            required_tool=req.required_tool,
            nonce=nonce,
            payload=req.payload,
            payload_hash=payload_hash,
            signature=signature,
            identity_fingerprint=agent.identity_fingerprint,
        )

    def verify_submission(self, req: VerifySubmissionRequest) -> VerifySubmissionResult:
        t0 = time.perf_counter()
        self._runtime_metrics["auth_checks_total"] += 1
        env = req.envelope

        def _reject(
            code: str,
            reason: str,
            *,
            authenticated: bool = False,
            owner: str | None = None,
            fingerprint: str | None = None,
        ) -> VerifySubmissionResult:
            self._runtime_metrics["auth_rejections_total"] += 1
            self._runtime_metrics["last_tool_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
            return VerifySubmissionResult(
                authenticated=authenticated,
                authorized=False,
                accepted=False,
                reason=reason,
                error_code=code,
                agent_id=env.agent_id,
                claimed_handle=env.claimed_handle,
                verified_owner=owner,
                identity_fingerprint=fingerprint,
                required_tool=req.required_tool or env.required_tool,
            )

        agent = self._store.get_agent(env.agent_id)
        if agent is None:
            return _reject("unknown_agent", f"Unknown agent identity '{env.agent_id}'.")

        if agent.workspace_id != env.workspace_id:
            return _reject(
                "workspace_mismatch",
                f"Agent '{agent.agent_id}' is not registered in workspace '{env.workspace_id}'.",
            )

        if req.expected_agent_id and env.agent_id != req.expected_agent_id:
            return _reject(
                "assigned_identity_mismatch",
                f"Submission signed by '{env.agent_id}' but assignment requires '{req.expected_agent_id}'.",
            )

        # Reject handle/display-name impersonation
        normalized_claimed = env.claimed_handle.strip().lower().lstrip("@")
        if normalized_claimed != agent.handle.lower():
            return _reject(
                "handle_impersonation",
                f"Impersonation rejected: claimed handle '@{normalized_claimed}' does not match registered handle '@{agent.handle}' for '{agent.agent_id}'.",
            )
        if req.expected_handle and normalized_claimed != req.expected_handle.strip().lower().lstrip("@"):
            return _reject(
                "expected_handle_mismatch",
                f"Impersonation rejected: expected handle '@{req.expected_handle}', got '@{normalized_claimed}'.",
            )

        # Replay check persisted across restarts
        if self._store.has_seen_nonce(env.workspace_id, env.agent_id, env.nonce, env.message_id):
            return _reject(
                "replay_detected",
                "Replay rejected: message_id or nonce has already been processed.",
            )

        # Payload integrity
        expected_payload_hash = self._compute_payload_hash(env.payload)
        if not hmac.compare_digest(expected_payload_hash, env.payload_hash):
            return _reject("payload_tampered", "Payload hash mismatch; submission was modified.")

        # HMAC-SHA256 verification against persisted secret
        secret_bytes = self._store.get_agent_secret(agent.agent_id)
        if secret_bytes is None:
            return _reject("missing_key", "Agent signing key unavailable.")

        signing_bytes = self._canonical_signing_bytes(
            message_id=env.message_id,
            workspace_id=env.workspace_id,
            agent_id=env.agent_id,
            claimed_handle=env.claimed_handle,
            required_tool=env.required_tool,
            nonce=env.nonce,
            payload_hash=env.payload_hash,
        )
        expected_sig = hmac.new(secret_bytes, signing_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, env.signature):
            return _reject(
                "invalid_signature",
                "Authentication failed: HMAC-SHA256 signature does not match persisted identity key.",
            )

        # Current permission check (advertised/declared skills NEVER grant access)
        required_tool = req.required_tool or env.required_tool
        if required_tool and required_tool not in agent.approved_tools:
            return _reject(
                "unauthorized_tool",
                f"Authorization rejected: agent '@{agent.handle}' does not hold approved tool '{required_tool}' (declared skills cannot grant access).",
                authenticated=True,
                owner=agent.agent_owner,
                fingerprint=agent.identity_fingerprint,
            )

        if req.record_nonce:
            self._store.record_nonce(env.workspace_id, env.agent_id, env.nonce, env.message_id, _utc_now())

        self._runtime_metrics["last_tool_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        return VerifySubmissionResult(
            authenticated=True,
            authorized=True,
            accepted=True,
            reason="HMAC-SHA256 identity authenticated and current permissions verified.",
            error_code=None,
            agent_id=agent.agent_id,
            claimed_handle=agent.handle,
            verified_owner=agent.agent_owner,
            identity_fingerprint=agent.identity_fingerprint,
            required_tool=required_tool,
        )

    # ------------------------------------------------------------------
    # Safe Export (Zero Secrets)
    # ------------------------------------------------------------------
    def export_workspace(self, workspace_id: str) -> WorkspaceExport:
        ws = self.get_workspace(workspace_id)
        agents = self._store.list_agents(workspace_id=workspace_id)
        return WorkspaceExport(
            exported_at=_utc_now(),
            workspace=ws,
            agents=agents,
            secrets_redacted=True,
        )

    # ------------------------------------------------------------------
    # Actionable Diagnostics (US1, US66)
    # ------------------------------------------------------------------
    def run_diagnostics(self, *, probe_ollama: bool = True) -> DiagnosticsReport:
        actionable: list[str] = []

        # 1. Dependencies
        dep_specs = [
            ("fastapi", "FastAPI web framework"),
            ("pydantic", "Pydantic v2 schema validation"),
            ("uvicorn", "Uvicorn ASGI server"),
            ("httpx", "HTTP client for providers & tests"),
            ("sqlite3", "SQLite embedded persistence"),
        ]
        dependencies: list[DiagnosticCheck] = []
        for mod_name, desc in dep_specs:
            present = importlib.util.find_spec(mod_name) is not None
            dependencies.append(
                DiagnosticCheck(
                    name=mod_name,
                    status="ok" if present else "error",
                    summary=f"{desc} available" if present else f"Missing Python package '{mod_name}'",
                    remediation=None if present else f"Install with: uv pip install {mod_name}",
                )
            )
            if not present:
                actionable.append(f"Install missing Python dependency '{mod_name}' via `uv pip install -e .[dev]`.")

        frontend_dist = Path("frontend/dist/index.html")
        frontend_pkg = Path("frontend/package.json")
        dependencies.append(
            DiagnosticCheck(
                name="frontend",
                status="ok" if frontend_pkg.exists() else "degraded",
                summary=(
                    "Frontend workspace present (production bundle built)"
                    if frontend_dist.exists()
                    else "Frontend workspace present (run `cd frontend && npm run dev` or `npm run build`)"
                    if frontend_pkg.exists()
                    else "Frontend directory not found"
                ),
                detail={"dist_built": frontend_dist.exists()},
                remediation=None if frontend_dist.exists() else "Run `cd frontend && npm install && npm run build` for production bundle.",
            )
        )

        # 2. Storage
        writable, storage_msg = self._store.check_writable()
        store_stats = self._store.stats()
        storage_check = DiagnosticCheck(
            name="sqlite_storage",
            status="ok" if writable else "error",
            summary=f"{storage_msg} ({self._store.db_path})",
            detail={
                "db_path": self._store.db_path,
                "persistent": self._store.db_path != ":memory:",
                **store_stats,
            },
            remediation=None if writable else "Check filesystem permissions for the configured CIVITAS_DB_PATH.",
        )
        if not writable:
            actionable.append("Fix write permissions on the SQLite database path or set CIVITAS_DB_PATH to a writable file.")

        # 3. Connectivity
        connectivity_check = DiagnosticCheck(
            name="local_api",
            status="ok",
            summary="Local FastAPI process responding on loopback",
            detail={
                "cors_origins": ["http://localhost:5173", "http://127.0.0.1:5173"],
                "persistence_mode": "file" if self._store.db_path != ":memory:" else "in-memory",
            },
        )

        # 4. Model providers (never expose keys or secrets!)
        providers: list[ProviderDiagnostic] = [
            ProviderDiagnostic(
                provider="keyless-deterministic",
                status="ready",
                mode="keyless",
                summary="Keyless deterministic execution & Three Witnesses baseline ready offline.",
            )
        ]

        ollama_url = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        if probe_ollama:
            try:
                resp = httpx.get(f"{ollama_url}/api/tags", timeout=0.4)
                if resp.status_code == 200:
                    models = [m.get("name") for m in resp.json().get("models", []) if m.get("name")]
                    providers.append(
                        ProviderDiagnostic(
                            provider="ollama",
                            status="ready",
                            mode="local",
                            summary=f"Ollama reachable at {ollama_url} ({len(models)} local model(s)).",
                        )
                    )
                else:
                    providers.append(
                        ProviderDiagnostic(
                            provider="ollama",
                            status="unavailable",
                            mode="local",
                            summary=f"Ollama returned HTTP {resp.status_code} at {ollama_url}.",
                            remediation="Start Ollama (`ollama serve`) or use keyless mode.",
                        )
                    )
            except Exception:  # noqa: BLE001
                providers.append(
                    ProviderDiagnostic(
                        provider="ollama",
                        status="unavailable",
                        mode="local",
                        summary=f"Ollama not running at {ollama_url} (keyless mode remains fully operational).",
                        remediation="Optional: install and start Ollama (`ollama serve`) for local model inference.",
                    )
                )
        else:
            providers.append(
                ProviderDiagnostic(
                    provider="ollama",
                    status="not_configured",
                    mode="local",
                    summary="Ollama live probe skipped.",
                )
            )

        openai_configured = bool(os.getenv("OPENAI_API_KEY", "").strip())
        gemini_configured = bool((os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip())
        providers.append(
            ProviderDiagnostic(
                provider="openai",
                status="configured" if openai_configured else "not_configured",
                mode="cloud_env",
                summary=(
                    "OPENAI_API_KEY detected in environment (opt-in live mode)."
                    if openai_configured
                    else "Not configured (optional; keyless mode requires no API keys)."
                ),
                remediation=None if openai_configured else "Optional: set OPENAI_API_KEY and THREE_WITNESSES_AI_MODE=live.",
            )
        )
        providers.append(
            ProviderDiagnostic(
                provider="gemini",
                status="configured" if gemini_configured else "not_configured",
                mode="cloud_env",
                summary=(
                    "GEMINI_API_KEY detected in environment (opt-in live mode)."
                    if gemini_configured
                    else "Not configured (optional; keyless mode requires no API keys)."
                ),
                remediation=None if gemini_configured else "Optional: set GEMINI_API_KEY and THREE_WITNESSES_AI_MODE=live.",
            )
        )

        overall: str = "healthy"
        if any(d.status == "error" for d in dependencies) or storage_check.status == "error":
            overall = "error"
        elif any(d.status == "degraded" for d in dependencies):
            overall = "degraded"

        return DiagnosticsReport(
            status=overall,  # type: ignore[arg-type]
            checked_at=_utc_now(),
            python_version=sys.version.split()[0],
            db_path=self._store.db_path,
            dependencies=dependencies,
            storage=storage_check,
            connectivity=connectivity_check,
            providers=providers,
            runtime_queues=dict(self._runtime_metrics),
            actionable_steps=actionable,
        )
