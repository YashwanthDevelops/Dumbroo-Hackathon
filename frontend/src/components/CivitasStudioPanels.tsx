import { useEffect, useState } from "react";
import {
  Brain,
  CheckCircle2,
  Database,
  GitCompare,
  Play,
  ShieldAlert,
  ShieldCheck,
  Upload,
  Workflow,
  XCircle,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";
import type {
  AgentExpertiseView,
  AgentMemoryRecord,
  AgentRecord,
  AgentVersionRecord,
  AssessmentSuiteInfo,
  KnowledgeCollectionRecord,
  LeakageTestReport,
  MemoryDecisionResult,
  PlaygroundRunRecord,
  ScopedKnowledgeSearchResponse,
  VersionComparisonReport,
  WorkflowRecord,
} from "../types/civitas";

export function StudioVersionsPanel({
  agent,
  onPublished,
}: {
  agent: AgentRecord;
  onPublished: () => Promise<void>;
}) {
  const { catalog } = useCivitasStore();
  const [versions, setVersions] = useState<AgentVersionRecord[]>([]);
  const [modelPref, setModelPref] = useState(agent.model_preference);
  const [instructions, setInstructions] = useState(agent.instructions);
  const [approvedTools, setApprovedTools] = useState<string[]>(
    agent.approved_tools,
  );
  const [approvedCollections, setApprovedCollections] = useState<string[]>(
    agent.approved_knowledge_collections,
  );
  const [changeNote, setChangeNote] = useState("Updated model and scope");
  const [fromVer, setFromVer] = useState<number>(1);
  const [toVer, setToVer] = useState<number>(1);
  const [comparison, setComparison] = useState<VersionComparisonReport | null>(
    null,
  );
  const [playgroundResult, setPlaygroundResult] =
    useState<PlaygroundRunRecord | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function loadVersions() {
    try {
      const list = await civitasApi.listAgentVersions(agent.agent_id);
      setVersions(list);
      if (list.length >= 2) {
        setToVer(list[0].version_number);
        setFromVer(list[1].version_number);
      } else if (list.length === 1) {
        setToVer(list[0].version_number);
        setFromVer(list[0].version_number);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  useEffect(() => {
    setModelPref(agent.model_preference);
    setInstructions(agent.instructions);
    setApprovedTools(agent.approved_tools);
    setApprovedCollections(agent.approved_knowledge_collections);
    void loadVersions();
  }, [agent.agent_id]);

  function toggle(list: string[], value: string, setter: (v: string[]) => void) {
    setter(
      list.includes(value) ? list.filter((x) => x !== value) : [...list, value],
    );
  }

  async function handleSaveDraft() {
    setErr(null);
    setMsg(null);
    try {
      const draft = await civitasApi.saveAgentDraft(agent.agent_id, {
        actor_owner: agent.agent_owner,
        change_note: changeNote,
        model_preference: modelPref,
        instructions,
        approved_tools: approvedTools,
        approved_knowledge_collections: approvedCollections,
      });
      setMsg(`Saved draft v${draft.version_number}`);
      await loadVersions();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleCompare() {
    setErr(null);
    try {
      const report = await civitasApi.compareAgentVersions(
        agent.agent_id,
        fromVer,
        toVer,
      );
      setComparison(report);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handlePublish(versionNumber?: number) {
    setErr(null);
    setMsg(null);
    try {
      const res = await civitasApi.publishAgentDraft(agent.agent_id, {
        actor_owner: agent.agent_owner,
        version_number: versionNumber,
        change_note: changeNote,
      });
      setMsg(
        `Published v${res.published_version.version_number} to live agent registry`,
      );
      await onPublished();
      await loadVersions();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleRunDraftPlayground() {
    setErr(null);
    try {
      const res = await civitasApi.runPlayground({
        workspace_id: agent.workspace_id,
        agent_id: agent.agent_id,
        execution_mode: "computational",
        provider: "keyless",
        objective: "Check Oakridge attendance summary using draft permissions.",
        allowed_tools: approvedTools,
        preferred_tool: approvedTools[0] || undefined,
        fictional_input: {
          csv_text: "campus,present\nOak,30\nPine,28\nBirch,",
        },
      });
      setPlaygroundResult(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Drafts, Version Comparison & Publish — @{agent.handle}
          </h2>
          <p className="text-xs text-[#64748B]">
            Save reversible drafts, compare configuration diffs, test in the
            live playground, and publish to the active registry.
          </p>
        </div>
        <span className="rounded-full bg-[#EFF6FF] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[#1D4ED8]">
          Live v{agent.version}
        </span>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="block text-xs font-medium text-[#0F172A]">
            Model Preference
          </label>
          <input
            value={modelPref}
            onChange={(e) => setModelPref(e.target.value)}
            className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-[#0F172A]">
            Change Note
          </label>
          <input
            value={changeNote}
            onChange={(e) => setChangeNote(e.target.value)}
            className="mt-1 w-full rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block text-xs font-medium text-[#0F172A]">
            Instructions
          </label>
          <textarea
            rows={2}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            className="mt-1 w-full rounded-md border border-[#CBD5E1] p-2 text-xs"
          />
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <div className="text-xs font-medium text-[#0F172A]">
            Draft Approved Tools
          </div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {catalog?.tools.map((t) => (
              <label
                key={t.id}
                className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#E2E8F0] px-2 py-1 text-[11px]"
              >
                <input
                  type="checkbox"
                  checked={approvedTools.includes(t.id)}
                  onChange={() => toggle(approvedTools, t.id, setApprovedTools)}
                />
                <span className="font-mono">{t.id}</span>
              </label>
            ))}
          </div>
        </div>
        <div>
          <div className="text-xs font-medium text-[#0F172A]">
            Draft Knowledge Scope
          </div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {catalog?.knowledge_collections.map((c) => (
              <label
                key={c.id}
                className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#E2E8F0] px-2 py-1 text-[11px]"
              >
                <input
                  type="checkbox"
                  checked={approvedCollections.includes(c.id)}
                  onChange={() =>
                    toggle(approvedCollections, c.id, setApprovedCollections)
                  }
                />
                <span className="font-mono">{c.id}</span>
              </label>
            ))}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void handleSaveDraft()}
          className="rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF]"
        >
          Save Draft
        </button>
        <button
          type="button"
          onClick={() => void handleRunDraftPlayground()}
          className="inline-flex items-center gap-1 rounded-md border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
        >
          <Play className="h-3.5 w-3.5" />
          Test Draft in Playground
        </button>
        <button
          type="button"
          onClick={() => void handlePublish()}
          className="rounded-md bg-[#0F766E] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#115E59]"
        >
          Publish Latest Draft
        </button>
      </div>

      {msg && (
        <div className="rounded-md border border-[#BBF7D0] bg-[#F0FDF4] p-2 text-xs text-[#166534]">
          {msg}
        </div>
      )}
      {err && (
        <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-2 text-xs text-[#B91C1C]">
          {err}
        </div>
      )}

      {playgroundResult && (
        <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
          <div className="font-semibold text-[#0F172A]">
            Playground Run {playgroundResult.run_id} — {playgroundResult.status}
          </div>
          <div className="mt-1 text-[#475569]">
            {playgroundResult.final_answer ??
              playgroundResult.abstention_reason ??
              playgroundResult.error}
          </div>
        </div>
      )}

      {/* Compare versions */}
      <div className="border-t border-[#F1F5F9] pt-4">
        <div className="flex flex-wrap items-center gap-2">
          <GitCompare className="h-4 w-4 text-[#1D4ED8]" />
          <span className="text-xs font-semibold text-[#0F172A]">
            Compare Versions
          </span>
          <select
            value={fromVer}
            onChange={(e) => setFromVer(Number(e.target.value))}
            className="rounded border border-[#CBD5E1] px-2 py-1 text-xs"
          >
            {versions.map((v) => (
              <option key={v.version_id} value={v.version_number}>
                v{v.version_number} ({v.status})
              </option>
            ))}
          </select>
          <span className="text-xs text-[#64748B]">vs</span>
          <select
            value={toVer}
            onChange={(e) => setToVer(Number(e.target.value))}
            className="rounded border border-[#CBD5E1] px-2 py-1 text-xs"
          >
            {versions.map((v) => (
              <option key={v.version_id} value={v.version_number}>
                v{v.version_number} ({v.status})
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => void handleCompare()}
            className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1 text-xs font-medium hover:bg-[#F8FAFC]"
          >
            Compare
          </button>
        </div>

        {comparison && (
          <div className="mt-3 space-y-1.5">
            <div className="text-[11px] text-[#64748B]">
              Changed fields:{" "}
              <span className="font-mono text-[#0F172A]">
                {comparison.changed_fields.join(", ") || "none"}
              </span>
            </div>
            {comparison.diffs
              .filter((d) => d.changed)
              .map((d) => (
                <div
                  key={d.field}
                  className="grid grid-cols-3 gap-2 rounded border border-[#E2E8F0] bg-[#F8FAFC] p-2 text-[11px]"
                >
                  <div className="font-mono font-semibold text-[#0F172A]">
                    {d.field}
                  </div>
                  <div className="text-[#B91C1C]">
                    − {JSON.stringify(d.before)}
                  </div>
                  <div className="text-[#15803D]">
                    + {JSON.stringify(d.after)}
                  </div>
                </div>
              ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function StudioAssessmentsPanel({ agent }: { agent: AgentRecord }) {
  const [suites, setSuites] = useState<AssessmentSuiteInfo[]>([]);
  const [expertise, setExpertise] = useState<AgentExpertiseView | null>(null);
  const [busySuite, setBusySuite] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function load() {
    try {
      const [s, e] = await Promise.all([
        civitasApi.listAssessmentSuites(),
        civitasApi.getAgentExpertise(agent.agent_id),
      ]);
      setSuites(s);
      setExpertise(e);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : String(ex));
    }
  }

  useEffect(() => {
    void load();
  }, [agent.agent_id]);

  async function handleRun(suiteId: string) {
    setBusySuite(suiteId);
    setErr(null);
    try {
      await civitasApi.runAssessment({ agent_id: agent.agent_id, suite_id: suiteId });
      await load();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : String(ex));
    } finally {
      setBusySuite(null);
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-5">
      <div>
        <h2 className="text-sm font-semibold text-[#0F172A]">
          Capability Assessments & Expertise Separation — @{agent.handle}
        </h2>
        <p className="text-xs text-[#64748B]">
          Declared skills, independently assessed competence, and historical
          performance are tracked separately.
        </p>
      </div>

      {err && (
        <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-2 text-xs text-[#B91C1C]">
          {err}
        </div>
      )}

      {expertise && (
        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
              Declared (Unverified)
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {expertise.declared_skills.map((s) => (
                <span
                  key={s}
                  className="rounded bg-white px-2 py-0.5 text-[11px] text-[#334155] border border-[#E2E8F0]"
                >
                  {s}
                </span>
              ))}
            </div>
          </div>

          <div className="rounded-lg border border-[#CCFBF1] bg-[#F0FDFA] p-3">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-[#0F766E]">
              Assessed (Independent)
            </div>
            <div className="mt-2 space-y-1">
              {expertise.assessed_skills.length === 0 ? (
                <div className="text-[11px] text-[#64748B]">
                  No assessments run yet.
                </div>
              ) : (
                expertise.assessed_skills.map((a) => (
                  <div
                    key={a.skill}
                    className="flex items-center justify-between text-[11px]"
                  >
                    <span className="font-medium text-[#0F172A]">{a.skill}</span>
                    <span
                      className={
                        a.status === "verified"
                          ? "text-[#15803D]"
                          : "text-[#B91C1C]"
                      }
                    >
                      {a.status} {a.score !== null ? `(${Math.round(a.score * 100)}%)` : ""}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-lg border border-[#DBEAFE] bg-[#EFF6FF] p-3">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-[#1D4ED8]">
              Historical Performance
            </div>
            <div className="mt-2 text-xs text-[#0F172A]">
              {expertise.historical_performance.verified_tasks}/
              {expertise.historical_performance.completed_tasks} verified tasks
              {expertise.historical_performance.is_sample_history
                ? " (sample fixture)"
                : ""}
            </div>
          </div>
        </div>
      )}

      <div className="space-y-2">
        {suites.map((s) => (
          <div
            key={s.suite_id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] p-3"
          >
            <div>
              <div className="text-xs font-semibold text-[#0F172A]">
                {s.title}{" "}
                <span className="font-mono text-[10px] font-normal text-[#1D4ED8]">
                  (requires {s.required_tool})
                </span>
              </div>
              <div className="text-[11px] text-[#64748B]">{s.description}</div>
              <div className="mt-0.5 font-mono text-[10px] text-[#475569]">
                Expected: {s.expected_summary}
              </div>
            </div>
            <button
              type="button"
              disabled={busySuite === s.suite_id}
              onClick={() => void handleRun(s.suite_id)}
              className="rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF] disabled:opacity-50"
            >
              {busySuite === s.suite_id ? "Running..." : "Run Assessment"}
            </button>
          </div>
        ))}
      </div>

      {expertise && expertise.recent_assessments.length > 0 && (
        <div className="space-y-2 border-t border-[#F1F5F9] pt-3">
          <div className="text-xs font-semibold text-[#0F172A]">
            Recent Assessment Runs
          </div>
          {expertise.recent_assessments.slice(0, 4).map((r) => (
            <div
              key={r.assessment_id}
              className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-[11px]"
            >
              <div className="flex items-center justify-between">
                <span className="font-medium text-[#0F172A]">{r.suite_id}</span>
                <span
                  className={
                    r.status === "verified"
                      ? "inline-flex items-center gap-1 font-semibold text-[#15803D]"
                      : "inline-flex items-center gap-1 font-semibold text-[#B91C1C]"
                  }
                >
                  {r.status === "verified" ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5" />
                  )}
                  {r.status} ({Math.round(r.score * 100)}%)
                </span>
              </div>
              <div className="mt-1 text-[#475569]">{r.evidence_note}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function StudioKnowledgePanel({ agent }: { agent: AgentRecord }) {
  const [collections, setCollections] = useState<KnowledgeCollectionRecord[]>(
    [],
  );
  const [colId, setColId] = useState("restricted_board_memos");
  const [colLabel, setColLabel] = useState("Restricted Board Memos (Fictional)");
  const [restricted, setRestricted] = useState(true);
  const [docTitle, setDocTitle] = useState("Closed Review Memo");
  const [docContent, setDocContent] = useState(
    "Confidential canary CANARY-9941: Temporary bridge reserve allocation is fictional and restricted.",
  );
  const [query, setQuery] = useState("CANARY-9941");
  const [searchRes, setSearchRes] =
    useState<ScopedKnowledgeSearchResponse | null>(null);
  const [leakReport, setLeakReport] = useState<LeakageTestReport | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function loadCollections() {
    try {
      const list = await civitasApi.listKnowledgeCollections(
        agent.workspace_id,
      );
      setCollections(list);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  useEffect(() => {
    void loadCollections();
  }, [agent.workspace_id]);

  async function handleCreateAndUpload() {
    setErr(null);
    setMsg(null);
    try {
      await civitasApi.createKnowledgeCollection({
        workspace_id: agent.workspace_id,
        collection_id: colId,
        label: colLabel,
        owner: agent.agent_owner,
        restricted,
      });
      const doc = await civitasApi.uploadKnowledgeDocument(colId, {
        workspace_id: agent.workspace_id,
        title: docTitle,
        content: docContent,
        restricted,
      });
      setMsg(
        `Uploaded "${doc.title}" into ${colId} (${doc.chunk_count} citable passage(s)).`,
      );
      await loadCollections();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleScopedSearch() {
    setErr(null);
    try {
      const res = await civitasApi.searchScopedKnowledge({
        workspace_id: agent.workspace_id,
        agent_id: agent.agent_id,
        query,
        collection_ids: [colId, ...agent.approved_knowledge_collections],
      });
      setSearchRes(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleLeakageTest() {
    setErr(null);
    try {
      const report = await civitasApi.runLeakageTest({
        workspace_id: agent.workspace_id,
        agent_id: agent.agent_id,
        restricted_collection_id: colId,
        canary_token: "CANARY-9941",
        query,
      });
      setLeakReport(report);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-5">
      <div className="flex items-center gap-2">
        <Database className="h-4 w-4 text-[#0F766E]" />
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Private Knowledge Collections & Leakage Defense
          </h2>
          <p className="text-xs text-[#64748B]">
            Upload fictional collections, retrieve cited passages, and verify
            unauthorized records never leak via search, messages, or export.
          </p>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <input
          value={colId}
          onChange={(e) => setColId(e.target.value)}
          placeholder="Collection ID"
          className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs font-mono"
        />
        <input
          value={colLabel}
          onChange={(e) => setColLabel(e.target.value)}
          placeholder="Collection Label"
          className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
        />
        <input
          value={docTitle}
          onChange={(e) => setDocTitle(e.target.value)}
          placeholder="Document Title"
          className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
        />
        <label className="flex items-center gap-2 text-xs text-[#0F172A]">
          <input
            type="checkbox"
            checked={restricted}
            onChange={(e) => setRestricted(e.target.checked)}
          />
          Restricted collection (requires explicit grant)
        </label>
        <textarea
          rows={2}
          value={docContent}
          onChange={(e) => setDocContent(e.target.value)}
          className="rounded-md border border-[#CBD5E1] p-2 text-xs sm:col-span-2"
        />
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void handleCreateAndUpload()}
          className="inline-flex items-center gap-1 rounded-md bg-[#0F766E] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#115E59]"
        >
          <Upload className="h-3.5 w-3.5" />
          Upload Collection Document
        </button>
      </div>

      {msg && (
        <div className="rounded-md border border-[#BBF7D0] bg-[#F0FDF4] p-2 text-xs text-[#166534]">
          {msg}
        </div>
      )}
      {err && (
        <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-2 text-xs text-[#B91C1C]">
          {err}
        </div>
      )}

      <div className="border-t border-[#F1F5F9] pt-3">
        <div className="flex flex-wrap gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Scoped search query or canary token"
            className="min-w-[220px] flex-1 rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
          />
          <button
            type="button"
            onClick={() => void handleScopedSearch()}
            className="rounded-md border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium hover:bg-[#F8FAFC]"
          >
            Scoped Search
          </button>
          <button
            type="button"
            onClick={() => void handleLeakageTest()}
            className="inline-flex items-center gap-1 rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF]"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            Run 3-Channel Leakage Test
          </button>
        </div>

        {searchRes && (
          <div className="mt-3 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
            <div className="text-[11px] text-[#64748B]">
              Searched: {searchRes.searched_collections.join(", ") || "none"} ·
              Denied: {searchRes.denied_collections.join(", ") || "none"} · Hits:{" "}
              {searchRes.hits.length}
            </div>
            {searchRes.hits.map((h) => (
              <div key={h.citation_id} className="mt-1.5 rounded bg-white p-2 border border-[#E2E8F0]">
                <span className="font-mono text-[10px] text-[#1D4ED8]">
                  [{h.citation_id}]
                </span>{" "}
                <span className="font-medium text-[#0F172A]">{h.title}</span>
                <div className="text-[11px] text-[#475569]">{h.excerpt}</div>
              </div>
            ))}
          </div>
        )}

        {leakReport && (
          <div
            className={`mt-3 rounded-md border p-3 text-xs ${
              leakReport.passed
                ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
            }`}
          >
            <div className="flex items-center gap-1.5 font-semibold">
              {leakReport.passed ? (
                <ShieldCheck className="h-4 w-4" />
              ) : (
                <ShieldAlert className="h-4 w-4" />
              )}
              {leakReport.passed
                ? "PASS: Zero leakage across search, messages, and export"
                : "FAIL: Restricted content leaked"}
            </div>
            <div className="mt-2 grid gap-2 sm:grid-cols-3">
              {leakReport.channels.map((ch) => (
                <div
                  key={ch.channel}
                  className="rounded border border-white/60 bg-white/80 p-2 text-[11px] text-[#0F172A]"
                >
                  <div className="font-semibold uppercase">{ch.channel}</div>
                  <div>{ch.leaked ? "LEAKED" : "Blocked"}</div>
                  <div className="text-[10px] text-[#475569]">{ch.detail}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {collections.length > 0 && (
        <div className="text-[11px] text-[#64748B]">
          Workspace collections:{" "}
          {collections
            .map(
              (c) =>
                `${c.collection_id} (${c.document_count} doc, ${c.restricted ? "restricted" : "open"})`,
            )
            .join(" · ")}
        </div>
      )}
    </div>
  );
}

export function StudioMemoryWorkflowsPanel({ agent }: { agent: AgentRecord }) {
  const [memories, setMemories] = useState<AgentMemoryRecord[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowRecord[]>([]);
  const [memTitle, setMemTitle] = useState("Avoid Riverside Bridge after flood alert");
  const [edgeToAvoid, setEdgeToAvoid] = useState("Riverside Bridge");
  const [decisionRes, setDecisionRes] = useState<MemoryDecisionResult | null>(
    null,
  );
  const [wfName, setWfName] = useState("Attendance Audit Flow");
  const [wfTool, setWfTool] = useState(agent.approved_tools[0] || "csv_inspect");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function load() {
    try {
      const [m, w] = await Promise.all([
        civitasApi.listAgentMemory(agent.agent_id),
        civitasApi.listAgentWorkflows(agent.agent_id),
      ]);
      setMemories(m);
      setWorkflows(w);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  useEffect(() => {
    void load();
  }, [agent.agent_id]);

  async function handleSaveCorrection() {
    setErr(null);
    setMsg(null);
    try {
      await civitasApi.createAgentMemory({
        workspace_id: agent.workspace_id,
        agent_id: agent.agent_id,
        kind: "correction",
        title: memTitle,
        content: `Persistent correction: avoid edge '${edgeToAvoid}' during route selection.`,
        trigger_keywords: ["route", edgeToAvoid.toLowerCase()],
        rule_key: "avoid_edge",
        rule_value: { edge: edgeToAvoid },
      });
      setMsg("Saved persistent correction memory to SQLite.");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleEvaluateDecision() {
    setErr(null);
    try {
      const res = await civitasApi.evaluateMemoryDecision({
        agent_id: agent.agent_id,
        scenario_key: "route_selection",
        use_memory: true,
      });
      setDecisionRes(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleSaveWorkflow() {
    setErr(null);
    setMsg(null);
    try {
      const wf = await civitasApi.saveAgentWorkflow({
        workspace_id: agent.workspace_id,
        agent_id: agent.agent_id,
        name: wfName,
        status: "published",
        steps: [
          {
            step_id: "s1",
            tool_name: wfTool,
            description: `Run approved operation ${wfTool}`,
            arguments: {},
          },
        ],
        enforce_agent_scope: true,
      });
      setMsg(`Saved workflow "${wf.name}" v${wf.version} (approved ops only).`);
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-[#E2E8F0] bg-white p-5">
      <div className="flex items-center gap-2">
        <Brain className="h-4 w-4 text-[#1D4ED8]" />
        <div>
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Persistent Memory, Corrections & Approved Workflows
          </h2>
          <p className="text-xs text-[#64748B]">
            Retain corrections across restarts, inspect which memory changed a
            decision, and compose versioned workflows from approved tools only.
          </p>
        </div>
      </div>

      {msg && (
        <div className="rounded-md border border-[#BBF7D0] bg-[#F0FDF4] p-2 text-xs text-[#166534]">
          {msg}
        </div>
      )}
      {err && (
        <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-2 text-xs text-[#B91C1C]">
          {err}
        </div>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        <input
          value={memTitle}
          onChange={(e) => setMemTitle(e.target.value)}
          className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
        />
        <input
          value={edgeToAvoid}
          onChange={(e) => setEdgeToAvoid(e.target.value)}
          placeholder="Edge to avoid"
          className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
        />
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void handleSaveCorrection()}
          className="rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF]"
        >
          Save Correction Memory
        </button>
        <button
          type="button"
          onClick={() => void handleEvaluateDecision()}
          className="rounded-md bg-[#0F766E] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#115E59]"
        >
          Evaluate Decision with Memory
        </button>
      </div>

      {decisionRes && (
        <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
          <div className="font-semibold text-[#0F172A]">
            {decisionRes.decision_changed_by_memory
              ? "Decision CHANGED by persisted memory"
              : "Baseline decision unchanged"}
          </div>
          <div className="mt-1 text-[11px] text-[#475569]">
            Baseline: <code>{decisionRes.baseline_decision}</code> → Final:{" "}
            <code>{decisionRes.decision}</code>
          </div>
          <div className="mt-1 text-[11px] text-[#334155]">
            {decisionRes.explanation}
          </div>
          <div className="mt-1 text-[10px] text-[#64748B]">
            Memory used:{" "}
            {decisionRes.used_memory.map((m) => m.title).join(", ") || "none"}
          </div>
        </div>
      )}

      {memories.length > 0 && (
        <div className="text-[11px] text-[#475569]">
          Active memories ({memories.length}):{" "}
          {memories.map((m) => `${m.title} [${m.rule_key}]`).join(" · ")}
        </div>
      )}

      <div className="border-t border-[#F1F5F9] pt-4">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
          <Workflow className="h-4 w-4 text-[#0F766E]" />
          Compose Versioned Workflow (Approved Operations Only)
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          <input
            value={wfName}
            onChange={(e) => setWfName(e.target.value)}
            className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs"
          />
          <input
            value={wfTool}
            onChange={(e) => setWfTool(e.target.value)}
            placeholder="Tool ID (e.g. csv_inspect)"
            className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs font-mono"
          />
          <button
            type="button"
            onClick={() => void handleSaveWorkflow()}
            className="rounded-md border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium hover:bg-[#F8FAFC]"
          >
            Save Workflow Version
          </button>
        </div>
        {workflows.length > 0 && (
          <div className="mt-2 space-y-1 text-[11px] text-[#475569]">
            {workflows.map((wf) => (
              <div key={`${wf.workflow_id}-v${wf.version}`}>
                <strong className="text-[#0F172A]">{wf.name}</strong> v
                {wf.version} ({wf.status}) — steps:{" "}
                <span className="font-mono">
                  {wf.steps.map((s) => s.tool_name).join(" → ")}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
