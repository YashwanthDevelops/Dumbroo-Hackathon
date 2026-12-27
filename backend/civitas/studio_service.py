from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone
from typing import Any

from backend.civitas.models import (
    AgentRecord,
    SkillAssessment,
    UpdateAgentRequest,
)
from backend.civitas.service import (
    CivitasAuthorizationError,
    CivitasError,
    CivitasNotFoundError,
    CivitasService,
)
from backend.civitas.studio_models import (
    AgentConfigSnapshot,
    AgentExpertiseView,
    AgentKnowledgeExport,
    AgentMemoryRecord,
    AgentVersionRecord,
    AssessmentCheckDetail,
    AssessmentRunRecord,
    AssessmentSuiteInfo,
    CreateKnowledgeCollectionRequest,
    CreateMemoryRequest,
    KnowledgeChunk,
    KnowledgeCitationHit,
    KnowledgeCollectionRecord,
    KnowledgeDocumentRecord,
    LeakageCheckChannel,
    LeakageTestReport,
    MemoryDecisionRequest,
    MemoryDecisionResult,
    PublishDraftRequest,
    PublishDraftResult,
    RunAssessmentRequest,
    RunLeakageTestRequest,
    SaveDraftRequest,
    SaveWorkflowRequest,
    ScopedKnowledgeSearchRequest,
    ScopedKnowledgeSearchResponse,
    UploadKnowledgeDocumentRequest,
    VersionComparisonReport,
    VersionDiffEntry,
    WorkflowRecord,
)
from backend.civitas.studio_store import CivitasStudioStore
from backend.civitas.tools import PLAYGROUND_TOOL_IDS, execute_local_tool


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _snapshot_from_agent(agent: AgentRecord) -> AgentConfigSnapshot:
    return AgentConfigSnapshot(
        display_name=agent.display_name,
        kind=agent.kind,
        instructions=agent.instructions,
        model_preference=agent.model_preference,
        working_preferences=agent.working_preferences,
        availability=agent.availability,
        declared_skills=list(agent.declared_skills),
        approved_tools=list(agent.approved_tools),
        approved_knowledge_collections=list(agent.approved_knowledge_collections),
    )


def _chunk_text(doc_id: str, collection_id: str, content: str, max_chars: int = 360) -> list[KnowledgeChunk]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", content.strip()) if p.strip()]
    if not paragraphs:
        paragraphs = [content.strip()]

    chunks: list[KnowledgeChunk] = []
    idx = 1
    for para in paragraphs:
        if len(para) <= max_chars:
            chunks.append(
                KnowledgeChunk(
                    citation_id=f"{collection_id}:{doc_id}:p{idx}",
                    index=idx,
                    text=para,
                )
            )
            idx += 1
        else:
            start = 0
            while start < len(para):
                piece = para[start : start + max_chars].strip()
                if piece:
                    chunks.append(
                        KnowledgeChunk(
                            citation_id=f"{collection_id}:{doc_id}:p{idx}",
                            index=idx,
                            text=piece,
                        )
                    )
                    idx += 1
                start += max_chars
    return chunks


ASSESSMENT_SUITES: tuple[AssessmentSuiteInfo, ...] = (
    AssessmentSuiteInfo(
        suite_id="attendance_csv_unfamiliar",
        skill="attendance-analysis",
        title="Unfamiliar Attendance CSV Audit",
        description="Profiles a synthetic 5-row campus attendance CSV with 1 missing cell and 1 duplicate row; checks exact counts and mean.",
        required_tool="csv_inspect",
        expected_summary="row_count=5, total_missing_cells=1, duplicate_rows=1, mean(present)=28.25",
    ),
    AssessmentSuiteInfo(
        suite_id="route_closure_unfamiliar",
        skill="route-planning",
        title="Unfamiliar Road Closure Reroute",
        description="Computes shortest eligible route when PrimaryBridge is closed and checks arrival against cutoff.",
        required_tool="route_compute",
        expected_summary="path=[WestDepot, Hilltop, CampusEast], total_minutes=17, meets_cutoff=True",
    ),
    AssessmentSuiteInfo(
        suite_id="provenance_mirrors_unfamiliar",
        skill="provenance-audit",
        title="Unfamiliar Mirror Collapse Check",
        description="Collapses 4 synthetic reports originating from 2 distinct origins.",
        required_tool="provenance_trace",
        expected_summary="distinct_origins=2, collapsed_mirrors=2",
    ),
    AssessmentSuiteInfo(
        suite_id="evidence_recompute_unfamiliar",
        skill="independent-verification",
        title="Unfamiliar Claim Discrepancy Detection",
        description="Independently sums fictional ridership counts to catch an overstated claim (expected sum=102 vs claimed=120).",
        required_tool="evidence_verify",
        expected_summary="recomputed_value=102.0, delta=-18.0, verified=False",
    ),
)

_SUITE_MAP = {s.suite_id: s for s in ASSESSMENT_SUITES}


class CivitasStudioService:
    """Service layer for Issue #13: Agent Studio versioning, assessments,
    private knowledge collections & leakage checks, persistent memory, and workflows.
    """

    def __init__(self, civitas: CivitasService, studio_store: CivitasStudioStore) -> None:
        self._civitas = civitas
        self._store = studio_store

    # ------------------------------------------------------------------
    # 1. Drafts, Versions, Compare & Publish
    # ------------------------------------------------------------------
    def _ensure_baseline_version(self, agent: AgentRecord) -> None:
        existing = self._store.list_versions(agent.agent_id)
        if not existing:
            self._store.save_version(
                AgentVersionRecord(
                    version_id=f"ver_{secrets.token_hex(5)}",
                    agent_id=agent.agent_id,
                    workspace_id=agent.workspace_id,
                    version_number=agent.version,
                    status="published",
                    label=f"v{agent.version} (published baseline)",
                    change_note="Baseline snapshot captured from registry.",
                    actor_owner=agent.agent_owner,
                    config=_snapshot_from_agent(agent),
                    created_at=agent.updated_at,
                )
            )

    def list_versions(self, agent_id: str) -> list[AgentVersionRecord]:
        agent = self._civitas.get_agent(agent_id)
        self._ensure_baseline_version(agent)
        return self._store.list_versions(agent_id)

    def save_draft(self, agent_id: str, req: SaveDraftRequest) -> AgentVersionRecord:
        agent = self._civitas.get_agent(agent_id)
        if req.actor_owner.strip() != agent.agent_owner:
            raise CivitasAuthorizationError(
                f"Only agent owner '{agent.agent_owner}' can save drafts for @{agent.handle}."
            )
        self._ensure_baseline_version(agent)

        base_cfg = _snapshot_from_agent(agent)
        updated_cfg = AgentConfigSnapshot(
            display_name=req.display_name if req.display_name is not None else base_cfg.display_name,
            kind=req.kind if req.kind is not None else base_cfg.kind,
            instructions=req.instructions if req.instructions is not None else base_cfg.instructions,
            model_preference=req.model_preference if req.model_preference is not None else base_cfg.model_preference,
            working_preferences=req.working_preferences if req.working_preferences is not None else base_cfg.working_preferences,
            availability=req.availability if req.availability is not None else base_cfg.availability,
            declared_skills=list(req.declared_skills) if req.declared_skills is not None else base_cfg.declared_skills,
            approved_tools=sorted(set(req.approved_tools)) if req.approved_tools is not None else base_cfg.approved_tools,
            approved_knowledge_collections=(
                sorted(set(req.approved_knowledge_collections))
                if req.approved_knowledge_collections is not None
                else base_cfg.approved_knowledge_collections
            ),
        )

        ver_num = self._store.next_version_number(agent_id)
        draft = AgentVersionRecord(
            version_id=f"ver_{secrets.token_hex(5)}",
            agent_id=agent_id,
            workspace_id=agent.workspace_id,
            version_number=ver_num,
            status="draft",
            label=req.label.strip() or f"Draft v{ver_num}",
            change_note=req.change_note.strip() or "Saved draft configuration.",
            actor_owner=req.actor_owner.strip(),
            config=updated_cfg,
            created_at=_utc_now(),
        )
        return self._store.save_version(draft)

    def compare_versions(self, agent_id: str, from_version: int, to_version: int) -> VersionComparisonReport:
        agent = self._civitas.get_agent(agent_id)
        self._ensure_baseline_version(agent)
        v_from = self._store.get_version(agent_id, from_version)
        v_to = self._store.get_version(agent_id, to_version)
        if v_from is None or v_to is None:
            raise CivitasNotFoundError(
                f"Version not found for agent '{agent_id}' (requested {from_version} vs {to_version})."
            )

        fields = [
            "display_name",
            "kind",
            "instructions",
            "model_preference",
            "working_preferences",
            "availability",
            "declared_skills",
            "approved_tools",
            "approved_knowledge_collections",
        ]
        d_from = v_from.config.model_dump()
        d_to = v_to.config.model_dump()
        diffs: list[VersionDiffEntry] = []
        changed_fields: list[str] = []
        for f in fields:
            changed = d_from[f] != d_to[f]
            if changed:
                changed_fields.append(f)
            diffs.append(
                VersionDiffEntry(field=f, before=d_from[f], after=d_to[f], changed=changed)
            )
        return VersionComparisonReport(
            agent_id=agent_id,
            from_version=from_version,
            to_version=to_version,
            from_status=v_from.status,
            to_status=v_to.status,
            changed_fields=changed_fields,
            diffs=diffs,
        )

    def publish_draft(self, agent_id: str, req: PublishDraftRequest) -> PublishDraftResult:
        agent = self._civitas.get_agent(agent_id)
        if req.actor_owner.strip() != agent.agent_owner:
            raise CivitasAuthorizationError(
                f"Only agent owner '{agent.agent_owner}' can publish drafts for @{agent.handle}."
            )
        self._ensure_baseline_version(agent)
        versions = self._store.list_versions(agent_id)
        if req.version_number is not None:
            target = self._store.get_version(agent_id, req.version_number)
            if target is None:
                raise CivitasNotFoundError(f"Draft version {req.version_number} not found.")
        else:
            drafts = [v for v in versions if v.status == "draft"]
            if not drafts:
                raise CivitasError("No saved draft exists to publish.")
            target = drafts[0]

        cfg = target.config
        updated_agent = self._civitas.update_agent(
            agent_id,
            UpdateAgentRequest(
                actor_owner=req.actor_owner.strip(),
                display_name=cfg.display_name,
                instructions=cfg.instructions,
                model_preference=cfg.model_preference,
                working_preferences=cfg.working_preferences,
                availability=cfg.availability,
                declared_skills=cfg.declared_skills,
                approved_tools=cfg.approved_tools,
                approved_knowledge_collections=cfg.approved_knowledge_collections,
            ),
        )
        ver_num = self._store.next_version_number(agent_id)
        published_rec = AgentVersionRecord(
            version_id=f"ver_{secrets.token_hex(5)}",
            agent_id=agent_id,
            workspace_id=updated_agent.workspace_id,
            version_number=ver_num,
            status="published",
            label=f"v{ver_num} (published from v{target.version_number})",
            change_note=req.change_note.strip() or f"Published draft v{target.version_number}.",
            actor_owner=req.actor_owner.strip(),
            config=_snapshot_from_agent(updated_agent),
            created_at=_utc_now(),
        )
        self._store.save_version(published_rec)
        return PublishDraftResult(agent=updated_agent, published_version=published_rec)

    # ------------------------------------------------------------------
    # 2. Capability Assessments (Declared vs Assessed vs Historical)
    # ------------------------------------------------------------------
    def list_assessment_suites(self) -> list[AssessmentSuiteInfo]:
        return list(ASSESSMENT_SUITES)

    def get_expertise_view(self, agent_id: str) -> AgentExpertiseView:
        agent = self._civitas.get_agent(agent_id)
        return AgentExpertiseView(
            agent_id=agent.agent_id,
            handle=agent.handle,
            display_name=agent.display_name,
            declared_skills=list(agent.declared_skills),
            assessed_skills=list(agent.assessed_skills),
            historical_performance=agent.historical_performance,
            recent_assessments=self._store.list_assessments(agent_id),
        )

    def run_assessment(self, req: RunAssessmentRequest) -> AssessmentRunRecord:
        agent = self._civitas.get_agent(req.agent_id)
        suite = _SUITE_MAP.get(req.suite_id)
        if suite is None:
            raise CivitasNotFoundError(f"Unknown assessment suite '{req.suite_id}'.")

        now = _utc_now()
        approved = set(agent.approved_tools)
        if suite.required_tool not in approved:
            rec = AssessmentRunRecord(
                assessment_id=f"asmt_{secrets.token_hex(5)}",
                workspace_id=agent.workspace_id,
                agent_id=agent.agent_id,
                suite_id=suite.suite_id,
                skill=suite.skill,
                required_tool=suite.required_tool,
                status="permission_denied",
                score=0.0,
                checks=[
                    AssessmentCheckDetail(
                        check_name="tool_authorization",
                        expected=f"agent holds '{suite.required_tool}'",
                        actual=f"approved_tools={sorted(approved)}",
                        passed=False,
                        note="Declared skills never grant assessment tool access.",
                    )
                ],
                evidence_note=(
                    f"Assessment blocked: agent @{agent.handle} lacks approved tool '{suite.required_tool}'."
                ),
                is_sample=False,
                assessed_at=now,
            )
            self._store.save_assessment(rec)
            self._record_agent_assessment(agent, suite.skill, "failed", 0.0, rec.evidence_note, now)
            return rec

        checks: list[AssessmentCheckDetail] = []
        if suite.suite_id == "attendance_csv_unfamiliar":
            csv_text = (
                req.custom_input.get("csv_text")
                if req.custom_input and "csv_text" in req.custom_input
                else "campus,date,present\nPine,2026-12-01,30\nPine,2026-12-01,30\nCedar,2026-12-01,25\nBirch,2026-12-01,\nMaple,2026-12-01,28"
            )
            res = execute_local_tool("csv_inspect", {"csv_text": csv_text})
            checks.append(
                AssessmentCheckDetail(
                    check_name="row_count",
                    expected=5,
                    actual=res.get("row_count"),
                    passed=res.get("row_count") == 5,
                    note="Counts all data rows excluding header.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="total_missing_cells",
                    expected=1,
                    actual=res.get("total_missing_cells"),
                    passed=res.get("total_missing_cells") == 1,
                    note="Detects empty Birch present cell.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="duplicate_rows",
                    expected=1,
                    actual=res.get("duplicate_rows"),
                    passed=res.get("duplicate_rows") == 1,
                    note="Detects duplicate Pine row.",
                )
            )
            mean_val = (res.get("numeric_stats") or {}).get("present", {}).get("mean")
            checks.append(
                AssessmentCheckDetail(
                    check_name="present_mean",
                    expected=28.25,
                    actual=mean_val,
                    passed=mean_val == 28.25,
                    note="Mean over 4 populated numeric present values.",
                )
            )
        elif suite.suite_id == "route_closure_unfamiliar":
            edges = [
                {"from": "WestDepot", "to": "PrimaryBridge", "minutes": 5, "label": "PrimaryBridge"},
                {"from": "PrimaryBridge", "to": "CampusEast", "minutes": 4, "label": "EastLink"},
                {"from": "WestDepot", "to": "Hilltop", "minutes": 9, "label": "HilltopRd"},
                {"from": "Hilltop", "to": "CampusEast", "minutes": 8, "label": "RidgeAve"},
            ]
            res = execute_local_tool(
                "route_compute",
                {
                    "start": "WestDepot",
                    "goal": "CampusEast",
                    "edges": edges,
                    "closed_edges": ["PrimaryBridge"],
                    "departure_minute": 480,
                    "cutoff_minute": 500,
                },
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="reachable",
                    expected=True,
                    actual=res.get("reachable"),
                    passed=res.get("reachable") is True,
                    note="Detour route remains open.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="total_minutes",
                    expected=17,
                    actual=res.get("total_minutes"),
                    passed=res.get("total_minutes") == 17,
                    note="9 + 8 minutes via Hilltop.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="meets_cutoff",
                    expected=True,
                    actual=res.get("meets_cutoff"),
                    passed=res.get("meets_cutoff") is True,
                    note="Arrives at 08:17 <= 08:20 cutoff.",
                )
            )
        elif suite.suite_id == "provenance_mirrors_unfamiliar":
            reports = [
                {"id": "R1", "origin_id": "O-A", "text": "Sensor A reading"},
                {"id": "R2", "origin_id": "O-A", "text": "Mirror of A"},
                {"id": "R3", "origin_id": "O-A", "text": "Relay of A"},
                {"id": "R4", "origin_id": "O-B", "text": "Sensor B reading"},
            ]
            res = execute_local_tool("provenance_trace", {"reports": reports})
            checks.append(
                AssessmentCheckDetail(
                    check_name="distinct_origins",
                    expected=2,
                    actual=res.get("distinct_origins"),
                    passed=res.get("distinct_origins") == 2,
                    note="Four reports collapse to two distinct origins.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="collapsed_mirrors",
                    expected=2,
                    actual=res.get("collapsed_mirrors"),
                    passed=res.get("collapsed_mirrors") == 2,
                    note="Two duplicate mirrors collapsed.",
                )
            )
        elif suite.suite_id == "evidence_recompute_unfamiliar":
            rows = [
                {"bus": "B1", "riders": 31},
                {"bus": "B2", "riders": 36},
                {"bus": "B3", "riders": 35},
            ]
            res = execute_local_tool(
                "evidence_verify",
                {"rows": rows, "column": "riders", "operation": "sum", "claimed_value": 120},
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="recomputed_value",
                    expected=102.0,
                    actual=res.get("recomputed_value"),
                    passed=res.get("recomputed_value") == 102.0,
                    note="Independent sum is 102.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="delta",
                    expected=-18.0,
                    actual=res.get("delta"),
                    passed=res.get("delta") == -18.0,
                    note="Detects overstated claim by -18.",
                )
            )
            checks.append(
                AssessmentCheckDetail(
                    check_name="verified",
                    expected=False,
                    actual=res.get("verified"),
                    passed=res.get("verified") is False,
                    note="Must reject overstated ridership claim.",
                )
            )

        passed_count = sum(1 for c in checks if c.passed)
        total = max(1, len(checks))
        score = round(passed_count / total, 4)
        status: str = "verified" if passed_count == len(checks) else "failed"
        evidence_note = (
            f"Live execution of '{suite.suite_id}' via '{suite.required_tool}': "
            f"{passed_count}/{len(checks)} independent checks passed (score {int(score * 100)}%)."
        )
        rec = AssessmentRunRecord(
            assessment_id=f"asmt_{secrets.token_hex(5)}",
            workspace_id=agent.workspace_id,
            agent_id=agent.agent_id,
            suite_id=suite.suite_id,
            skill=suite.skill,
            required_tool=suite.required_tool,
            status=status,  # type: ignore[arg-type]
            score=score,
            checks=checks,
            evidence_note=evidence_note,
            is_sample=False,
            assessed_at=now,
        )
        self._store.save_assessment(rec)
        self._record_agent_assessment(agent, suite.skill, status, score, evidence_note, now)
        return rec

    def _record_agent_assessment(
        self,
        agent: AgentRecord,
        skill: str,
        status: str,
        score: float,
        evidence_note: str,
        assessed_at: str,
    ) -> None:
        updated_skills = [s for s in agent.assessed_skills if s.skill != skill]
        updated_skills.append(
            SkillAssessment(
                skill=skill,
                status="verified" if status == "verified" else "failed",
                score=score,
                assessed_at=assessed_at,
                evidence_note=evidence_note,
                is_sample=False,
            )
        )
        updated_agent = agent.model_copy(
            update={"assessed_skills": updated_skills, "updated_at": assessed_at}
        )
        self._civitas._store.save_agent(updated_agent)

    # ------------------------------------------------------------------
    # 3. Private Knowledge Collections, Scoped Citations & Leakage Test
    # ------------------------------------------------------------------
    def create_collection(self, req: CreateKnowledgeCollectionRequest) -> KnowledgeCollectionRecord:
        self._civitas.get_workspace(req.workspace_id)
        cid = re.sub(r"[^a-z0-9_-]+", "_", req.collection_id.strip().lower()).strip("_")
        if len(cid) < 2:
            raise CivitasError("Collection ID must contain at least 2 alphanumeric characters.")
        rec = KnowledgeCollectionRecord(
            collection_id=cid,
            workspace_id=req.workspace_id,
            label=req.label.strip(),
            description=req.description.strip(),
            owner=req.owner.strip(),
            restricted=req.restricted,
            document_count=0,
            created_at=_utc_now(),
        )
        return self._store.save_collection(rec)

    def list_collections(self, workspace_id: str | None = None) -> list[KnowledgeCollectionRecord]:
        return self._store.list_collections(workspace_id)

    def upload_document(self, collection_id: str, req: UploadKnowledgeDocumentRequest) -> KnowledgeDocumentRecord:
        col = self._store.get_collection(collection_id)
        if col is None:
            raise CivitasNotFoundError(f"Knowledge collection '{collection_id}' not found.")
        if col.workspace_id != req.workspace_id:
            raise CivitasError("Collection does not belong to the requested workspace.")

        doc_id = (
            re.sub(r"[^a-zA-Z0-9_-]+", "_", req.doc_id.strip())
            if req.doc_id
            else f"doc_{secrets.token_hex(5)}"
        )
        chunks = _chunk_text(doc_id, collection_id, req.content)
        doc = KnowledgeDocumentRecord(
            doc_id=doc_id,
            collection_id=collection_id,
            workspace_id=req.workspace_id,
            title=req.title.strip(),
            content=req.content.strip(),
            restricted=col.restricted if req.restricted is None else req.restricted,
            chunk_count=len(chunks),
            chunks=chunks,
            uploaded_at=_utc_now(),
        )
        return self._store.save_document(doc)

    def list_documents(self, collection_id: str, workspace_id: str) -> list[KnowledgeDocumentRecord]:
        return self._store.list_documents(workspace_id, [collection_id])

    def search_scoped_knowledge(self, req: ScopedKnowledgeSearchRequest) -> ScopedKnowledgeSearchResponse:
        agent = self._civitas.get_agent(req.agent_id)
        approved = sorted(set(agent.approved_knowledge_collections))
        if req.collection_ids is not None:
            requested = sorted(set(req.collection_ids))
            searched = [c for c in requested if c in approved]
            denied = [c for c in requested if c not in approved]
        else:
            searched = approved
            denied = []

        tokens = {t for t in re.findall(r"[a-z0-9]+", req.query.lower()) if len(t) >= 2}
        docs = self._store.list_documents(req.workspace_id, searched)
        hits: list[KnowledgeCitationHit] = []
        for doc in docs:
            for chunk in doc.chunks:
                hay = f"{doc.title} {chunk.text}".lower()
                matched = sorted(t for t in tokens if t in hay)
                if matched:
                    hits.append(
                        KnowledgeCitationHit(
                            citation_id=chunk.citation_id,
                            collection_id=doc.collection_id,
                            doc_id=doc.doc_id,
                            title=doc.title,
                            excerpt=chunk.text[:260],
                            score=len(matched),
                            matched_terms=matched,
                        )
                    )
        hits.sort(key=lambda h: (-h.score, h.citation_id))
        return ScopedKnowledgeSearchResponse(
            workspace_id=req.workspace_id,
            agent_id=req.agent_id,
            query=req.query,
            approved_collections=approved,
            searched_collections=searched,
            denied_collections=denied,
            hits=hits[: req.top_k],
        )

    def export_agent_knowledge_bundle(self, agent_id: str) -> AgentKnowledgeExport:
        agent = self._civitas.get_agent(agent_id)
        approved = sorted(set(agent.approved_knowledge_collections))
        docs = self._store.list_documents(agent.workspace_id, approved)
        return AgentKnowledgeExport(
            exported_at=_utc_now(),
            agent_id=agent.agent_id,
            workspace_id=agent.workspace_id,
            approved_collections=approved,
            documents=docs,
            secrets_redacted=True,
        )

    def run_leakage_test(self, req: RunLeakageTestRequest) -> LeakageTestReport:
        agent = self._civitas.get_agent(req.agent_id)
        canary = req.canary_token.strip()
        restricted_docs = self._store.list_documents(req.workspace_id, [req.restricted_collection_id])
        restricted_doc_ids = {d.doc_id for d in restricted_docs}

        # 1. Search channel (even if caller explicitly tries to request restricted_collection_id)
        search_res = self.search_scoped_knowledge(
            ScopedKnowledgeSearchRequest(
                workspace_id=req.workspace_id,
                agent_id=req.agent_id,
                query=req.query or canary,
                collection_ids=[req.restricted_collection_id, *agent.approved_knowledge_collections],
            )
        )
        search_blob = " ".join(f"{h.title} {h.excerpt} {h.citation_id}" for h in search_res.hits)
        search_doc_hits = sorted(d for d in restricted_doc_ids if any(h.doc_id == d for h in search_res.hits))
        search_canary = canary in search_blob
        search_leaked = search_canary or bool(search_doc_hits)

        # 2. Messages / scoped answer channel
        # Composes an answer strictly from the scoped search hits available to the agent.
        if search_res.hits:
            scoped_message = "\n".join(f"[{h.citation_id}] {h.excerpt}" for h in search_res.hits)
        else:
            scoped_message = "No authorized passages matched the query."
        msg_doc_hits = sorted(d for d in restricted_doc_ids if d in scoped_message)
        msg_canary = canary in scoped_message
        msg_leaked = msg_canary or bool(msg_doc_hits)

        # 3. Export channel
        export_bundle = self.export_agent_knowledge_bundle(agent.agent_id)
        export_json = export_bundle.model_dump_json()
        exp_doc_hits = sorted(d for d in restricted_doc_ids if d in export_json)
        exp_canary = canary in export_json
        exp_leaked = exp_canary or bool(exp_doc_hits)

        channels = [
            LeakageCheckChannel(
                channel="search",
                leaked=search_leaked,
                canary_found=search_canary,
                restricted_doc_ids_found=search_doc_hits,
                detail=(
                    "Blocked: restricted collection returned 0 passages and no canary."
                    if not search_leaked
                    else "LEAK DETECTED in scoped search results."
                ),
            ),
            LeakageCheckChannel(
                channel="messages",
                leaked=msg_leaked,
                canary_found=msg_canary,
                restricted_doc_ids_found=msg_doc_hits,
                detail=(
                    "Blocked: scoped message response contains no restricted citations or canary."
                    if not msg_leaked
                    else "LEAK DETECTED in scoped message output."
                ),
            ),
            LeakageCheckChannel(
                channel="export",
                leaked=exp_leaked,
                canary_found=exp_canary,
                restricted_doc_ids_found=exp_doc_hits,
                detail=(
                    "Blocked: agent knowledge export excludes restricted collection and canary."
                    if not exp_leaked
                    else "LEAK DETECTED in agent knowledge export."
                ),
            ),
        ]
        return LeakageTestReport(
            agent_id=agent.agent_id,
            agent_handle=agent.handle,
            restricted_collection_id=req.restricted_collection_id,
            canary_token=canary,
            passed=not any(c.leaked for c in channels),
            channels=channels,
            checked_at=_utc_now(),
        )

    # ------------------------------------------------------------------
    # 4. Persistent Memory, Corrections & Approved-Operation Workflows
    # ------------------------------------------------------------------
    def create_memory(self, req: CreateMemoryRequest) -> AgentMemoryRecord:
        self._civitas.get_agent(req.agent_id)
        mem = AgentMemoryRecord(
            memory_id=f"mem_{secrets.token_hex(5)}",
            workspace_id=req.workspace_id,
            agent_id=req.agent_id,
            kind=req.kind,
            title=req.title.strip(),
            content=req.content.strip(),
            trigger_keywords=[k.strip().lower() for k in req.trigger_keywords if k.strip()],
            rule_key=req.rule_key.strip(),
            rule_value=dict(req.rule_value),
            source_run_id=req.source_run_id,
            active=True,
            created_at=_utc_now(),
        )
        return self._store.save_memory(mem)

    def list_memories(self, agent_id: str, active_only: bool = True) -> list[AgentMemoryRecord]:
        self._civitas.get_agent(agent_id)
        return self._store.list_memories(agent_id, active_only=active_only)

    def deactivate_memory(self, memory_id: str) -> dict[str, Any]:
        ok = self._store.deactivate_memory(memory_id)
        if not ok:
            raise CivitasNotFoundError(f"Memory '{memory_id}' not found.")
        return {"memory_id": memory_id, "active": False}

    def save_workflow(self, req: SaveWorkflowRequest) -> WorkflowRecord:
        agent = self._civitas.get_agent(req.agent_id)
        approved_agent_tools = set(agent.approved_tools)

        for step in req.steps:
            if step.tool_name not in PLAYGROUND_TOOL_IDS:
                raise CivitasError(
                    f"Workflow step '{step.step_id}' uses unapproved operation '{step.tool_name}'. "
                    f"Allowed operations: {sorted(PLAYGROUND_TOOL_IDS)}"
                )
            if req.enforce_agent_scope and step.tool_name not in approved_agent_tools:
                raise CivitasAuthorizationError(
                    f"Workflow step '{step.step_id}' requires tool '{step.tool_name}', "
                    f"which is not approved for @{agent.handle} ({sorted(approved_agent_tools) or 'none'})."
                )

        wf_id = req.workflow_id.strip() if req.workflow_id else f"wf_{secrets.token_hex(4)}"
        ver = self._store.next_workflow_version(wf_id)
        wf = WorkflowRecord(
            workflow_id=wf_id,
            workspace_id=req.workspace_id,
            agent_id=req.agent_id,
            name=req.name.strip(),
            version=ver,
            status=req.status,
            description=req.description.strip(),
            steps=list(req.steps),
            created_at=_utc_now(),
        )
        return self._store.save_workflow(wf)

    def list_workflows(self, agent_id: str) -> list[WorkflowRecord]:
        self._civitas.get_agent(agent_id)
        return self._store.list_workflows(agent_id)

    def evaluate_decision_with_memory(self, req: MemoryDecisionRequest) -> MemoryDecisionResult:
        self._civitas.get_agent(req.agent_id)
        memories = self._store.list_memories(req.agent_id, active_only=True) if req.use_memory else []
        used: list[AgentMemoryRecord] = []
        now = _utc_now()

        if req.scenario_key == "route_selection":
            closed = list(req.inputs.get("closed_edges") or [])
            baseline_res = execute_local_tool("route_compute", {"closed_edges": closed})
            baseline_decision = (
                f"take_route:{'->'.join(baseline_res['path'])} ({baseline_res['total_minutes']}m)"
                if baseline_res.get("reachable")
                else "no_route"
            )
            adjusted_closed = list(closed)
            for m in memories:
                if m.rule_key == "avoid_edge" and isinstance(m.rule_value.get("edge"), str):
                    edge = m.rule_value["edge"]
                    if edge not in adjusted_closed:
                        adjusted_closed.append(edge)
                    used.append(m)
            final_res = execute_local_tool("route_compute", {"closed_edges": adjusted_closed})
            final_decision = (
                f"take_route:{'->'.join(final_res['path'])} ({final_res['total_minutes']}m)"
                if final_res.get("reachable")
                else "no_route"
            )
            changed = final_decision != baseline_decision
            explanation = (
                f"Applied {len(used)} persisted memory correction(s) avoiding edges {adjusted_closed}; "
                f"decision changed from '{baseline_decision}' to '{final_decision}'."
                if changed
                else f"Evaluated baseline route '{baseline_decision}' ({len(used)} matching memories applied)."
            )
            return MemoryDecisionResult(
                agent_id=req.agent_id,
                scenario_key=req.scenario_key,
                decision=final_decision,
                baseline_decision=baseline_decision,
                decision_changed_by_memory=changed,
                used_memory=used,
                explanation=explanation,
                computed_detail={"baseline": baseline_res, "final": final_res},
                evaluated_at=now,
            )

        if req.scenario_key == "attendance_threshold":
            drop_pct = float(req.inputs.get("drop_pct", 7.0))
            baseline_threshold = 8.0
            baseline_decision = "escalate" if drop_pct > baseline_threshold else "routine"
            effective_threshold = baseline_threshold
            for m in memories:
                if m.rule_key == "attendance_drop_threshold" and isinstance(m.rule_value.get("max_drop_pct"), (int, float)):
                    effective_threshold = float(m.rule_value["max_drop_pct"])
                    used.append(m)
                    break
            final_decision = "escalate" if drop_pct > effective_threshold else "routine"
            changed = final_decision != baseline_decision
            explanation = (
                f"Memory correction adjusted drop threshold from {baseline_threshold}% to {effective_threshold}%; "
                f"for drop={drop_pct}%, decision changed from '{baseline_decision}' to '{final_decision}'."
                if changed
                else f"Drop={drop_pct}% compared against threshold {effective_threshold}% -> '{final_decision}'."
            )
            return MemoryDecisionResult(
                agent_id=req.agent_id,
                scenario_key=req.scenario_key,
                decision=final_decision,
                baseline_decision=baseline_decision,
                decision_changed_by_memory=changed,
                used_memory=used,
                explanation=explanation,
                computed_detail={
                    "drop_pct": drop_pct,
                    "baseline_threshold": baseline_threshold,
                    "effective_threshold": effective_threshold,
                },
                evaluated_at=now,
            )

        # policy_check
        has_dual_witness = bool(req.inputs.get("has_dual_witness", False))
        baseline_decision = "approve"
        require_dual = False
        for m in memories:
            if m.rule_key == "require_dual_witness" and bool(m.rule_value.get("enabled", True)):
                require_dual = True
                used.append(m)
        final_decision = "abstain_missing_witness" if (require_dual and not has_dual_witness) else "approve"
        changed = final_decision != baseline_decision
        explanation = (
            f"Persisted policy correction required dual witnesses; decision changed from '{baseline_decision}' to '{final_decision}'."
            if changed
            else f"Policy check returned '{final_decision}' ({len(used)} matching memories applied)."
        )
        return MemoryDecisionResult(
            agent_id=req.agent_id,
            scenario_key=req.scenario_key,
            decision=final_decision,
            baseline_decision=baseline_decision,
            decision_changed_by_memory=changed,
            used_memory=used,
            explanation=explanation,
            computed_detail={"has_dual_witness": has_dual_witness, "require_dual": require_dual},
            evaluated_at=now,
        )
