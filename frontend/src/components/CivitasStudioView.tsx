import { useState } from "react";
import {
  Bot,
  Brain,
  CheckCircle2,
  ClipboardCheck,
  Database,
  GitCompare,
  Lock,
  Sparkles,
} from "lucide-react";
import { useCivitasStore } from "../store/useCivitasStore";
import { useNetworkStore } from "../store/useNetworkStore";
import type {
  AgentKind,
  AgentRecord,
  AvailabilityStatus,
} from "../types/civitas";
import { CivitasAvatar } from "./CivitasAvatar";
import {
  StudioAssessmentsPanel,
  StudioKnowledgePanel,
  StudioMemoryWorkflowsPanel,
  StudioVersionsPanel,
} from "./CivitasStudioPanels";

type StudioTab = "create" | "versions" | "assessments" | "knowledge" | "memory";

export function CivitasStudioView() {
  const {
    workspaces,
    activeWorkspaceId,
    selectWorkspace,
    agents,
    refreshAgents,
    catalog,
    createAgent,
    isLoading,
  } = useCivitasStore();
  const { setActiveMode } = useNetworkStore();

  const [studioTab, setStudioTab] = useState<StudioTab>("create");
  const [selectedAgentId, setSelectedAgentId] = useState<string>("");
  const [mode, setMode] = useState<"nl" | "manual">("nl");
  const [agentOwner, setAgentOwner] = useState("district-ops-lead");
  const [nlSpec, setNlSpec] = useState(
    "Create a computational attendance analyst named Cedar Pulse (@cedar-pulse) who audits school attendance CSV datasets and verifies anomaly statistics.",
  );
  const [handle, setHandle] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [kind, setKind] = useState<AgentKind>("hybrid");
  const [availability, setAvailability] =
    useState<AvailabilityStatus>("available");
  const [modelPreference, setModelPreference] = useState(
    "keyless-deterministic",
  );
  const [instructions, setInstructions] = useState("");
  const [declaredSkillsText, setDeclaredSkillsText] = useState(
    "attendance-analysis, independent-verification",
  );
  const [approvedTools, setApprovedTools] = useState<string[]>([]);
  const [approvedCollections, setApprovedCollections] = useState<string[]>([]);
  const [createdAgent, setCreatedAgent] = useState<AgentRecord | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  function toggleItem(list: string[], value: string, setter: (v: string[]) => void) {
    setter(
      list.includes(value) ? list.filter((x) => x !== value) : [...list, value],
    );
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitError(null);
    setCreatedAgent(null);
    try {
      const skills = declaredSkillsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);

      const agent = await createAgent({
        workspace_id: activeWorkspaceId,
        agent_owner: agentOwner,
        actor_owner: agentOwner,
        ...(mode === "nl"
          ? { natural_language_spec: nlSpec }
          : {
              handle,
              display_name: displayName,
              kind,
              availability,
              model_preference: modelPreference,
              instructions,
              declared_skills: skills,
            }),
        approved_tools: approvedTools,
        approved_knowledge_collections: approvedCollections,
      });
      setCreatedAgent(agent);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : String(err));
    }
  }

  const activeAgent =
    agents.find((a) => a.agent_id === selectedAgentId) ??
    createdAgent ??
    agents[0] ??
    null;

  return (
    <div className="flex min-h-0 flex-1 overflow-y-auto bg-[#F8FAFC] p-6">
      <div className="mx-auto w-full max-w-4xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-[#0F172A]">
              Agent Studio — Lifecycle, Knowledge, Memory & Skills
            </h1>
            <p className="text-xs text-[#64748B]">
              Create agents, version drafts, run capability assessments, test
              knowledge leakage defense, and inspect persistent memory.
            </p>
          </div>

          <select
            aria-label="Target workspace"
            value={activeWorkspaceId}
            onChange={(e) => void selectWorkspace(e.target.value)}
            className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
          >
            {workspaces.map((ws) => (
              <option key={ws.workspace_id} value={ws.workspace_id}>
                Target: {ws.name}
              </option>
            ))}
          </select>
        </div>

        {/* Studio Section Tabs */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex flex-wrap rounded-lg border border-[#E2E8F0] bg-white p-1">
            {(
              [
                ["create", "Create Agent", Bot],
                ["versions", "Drafts & Compare", GitCompare],
                ["assessments", "Assessments & Skills", ClipboardCheck],
                ["knowledge", "Knowledge & Leakage", Database],
                ["memory", "Memory & Workflows", Brain],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                onClick={() => setStudioTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium ${
                  studioTab === id
                    ? "bg-[#0F172A] text-white"
                    : "text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>

          {studioTab !== "create" && agents.length > 0 && (
            <select
              aria-label="Selected agent"
              value={activeAgent?.agent_id ?? ""}
              onChange={(e) => setSelectedAgentId(e.target.value)}
              className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
            >
              {agents.map((a) => (
                <option key={a.agent_id} value={a.agent_id}>
                  @{a.handle} ({a.display_name})
                </option>
              ))}
            </select>
          )}
        </div>

        {studioTab !== "create" ? (
          !activeAgent ? (
            <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-white p-6 text-center text-xs text-[#64748B]">
              Register an agent first in the{" "}
              <button
                type="button"
                onClick={() => setStudioTab("create")}
                className="font-medium text-[#1D4ED8] underline"
              >
                Create Agent
              </button>{" "}
              tab to manage versions, assessments, knowledge, and memory.
            </div>
          ) : studioTab === "versions" ? (
            <StudioVersionsPanel
              agent={activeAgent}
              onPublished={refreshAgents}
            />
          ) : studioTab === "assessments" ? (
            <StudioAssessmentsPanel agent={activeAgent} />
          ) : studioTab === "knowledge" ? (
            <StudioKnowledgePanel agent={activeAgent} />
          ) : (
            <StudioMemoryWorkflowsPanel agent={activeAgent} />
          )
        ) : (
          <>
        {/* Mode toggle */}
        <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-1">
          <button
            type="button"
            onClick={() => setMode("nl")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium ${
              mode === "nl"
                ? "bg-[#1D4ED8] text-white"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Natural Language
          </button>
          <button
            type="button"
            onClick={() => setMode("manual")}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium ${
              mode === "manual"
                ? "bg-[#1D4ED8] text-white"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <Bot className="h-3.5 w-3.5" />
            Manual Settings
          </button>
        </div>

        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="space-y-5 rounded-xl border border-[#E2E8F0] bg-white p-5 shadow-xs"
        >
          {/* Agent owner */}
          <div>
            <label className="block text-xs font-semibold text-[#0F172A]">
              Agent Owner (responsible party)
            </label>
            <input
              type="text"
              required
              value={agentOwner}
              onChange={(e) => setAgentOwner(e.target.value)}
              placeholder="e.g. oakridge-data-team"
              className="mt-1 w-full rounded-md border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A]"
            />
          </div>

          {mode === "nl" ? (
            <div>
              <label className="block text-xs font-semibold text-[#0F172A]">
                Describe your agent in natural language
              </label>
              <textarea
                rows={3}
                required
                value={nlSpec}
                onChange={(e) => setNlSpec(e.target.value)}
                className="mt-1 w-full rounded-md border border-[#CBD5E1] p-3 text-xs text-[#0F172A]"
              />
              <p className="mt-1 text-[11px] text-[#64748B]">
                Extracts handle, display name, kind, instructions, and declared
                skills. Tools and knowledge collections below still require
                explicit owner approval.
              </p>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Handle (unique per workspace)
                </label>
                <input
                  type="text"
                  required
                  value={handle}
                  onChange={(e) => setHandle(e.target.value)}
                  placeholder="e.g. river-analyst"
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Display Name
                </label>
                <input
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="e.g. River Analyst"
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Agent Kind
                </label>
                <select
                  value={kind}
                  onChange={(e) => setKind(e.target.value as AgentKind)}
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                >
                  <option value="hybrid">Hybrid</option>
                  <option value="computational">Computational</option>
                  <option value="cognitive">Cognitive</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Availability
                </label>
                <select
                  value={availability}
                  onChange={(e) =>
                    setAvailability(e.target.value as AvailabilityStatus)
                  }
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                >
                  <option value="available">Available</option>
                  <option value="busy">Busy</option>
                  <option value="offline">Offline</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Model Preference
                </label>
                <input
                  type="text"
                  value={modelPreference}
                  onChange={(e) => setModelPreference(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Declared Skills (comma-separated, advertised only)
                </label>
                <input
                  type="text"
                  value={declaredSkillsText}
                  onChange={(e) => setDeclaredSkillsText(e.target.value)}
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>

              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-[#0F172A]">
                  Instructions
                </label>
                <textarea
                  rows={2}
                  value={instructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  placeholder="Describe mission behavior, boundaries, and reporting expectations..."
                  className="mt-1 w-full rounded-md border border-[#CBD5E1] p-2.5 text-xs text-[#0F172A]"
                />
              </div>
            </div>
          )}

          {/* Explicit Permissions & Knowledge Grants (US6) */}
          <div className="grid gap-4 border-t border-[#F1F5F9] pt-4 sm:grid-cols-2">
            <div>
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                <Lock className="h-3.5 w-3.5 text-[#1D4ED8]" />
                Approved Tools (explicit owner grant)
              </div>
              <div className="mt-2 space-y-1.5">
                {catalog?.tools.map((tool) => (
                  <label
                    key={tool.id}
                    className="flex cursor-pointer items-start gap-2 rounded-md border border-[#E2E8F0] p-2 text-xs hover:bg-[#F8FAFC]"
                  >
                    <input
                      type="checkbox"
                      checked={approvedTools.includes(tool.id)}
                      onChange={() =>
                        toggleItem(approvedTools, tool.id, setApprovedTools)
                      }
                      className="mt-0.5"
                    />
                    <span>
                      <span className="font-mono font-medium text-[#0F172A]">
                        {tool.id}
                      </span>
                      <span className="block text-[11px] text-[#64748B]">
                        {tool.description}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            </div>

            <div>
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                <Lock className="h-3.5 w-3.5 text-[#0F766E]" />
                Private Knowledge Collections
              </div>
              <div className="mt-2 space-y-1.5">
                {catalog?.knowledge_collections.map((col) => (
                  <label
                    key={col.id}
                    className="flex cursor-pointer items-start gap-2 rounded-md border border-[#E2E8F0] p-2 text-xs hover:bg-[#F8FAFC]"
                  >
                    <input
                      type="checkbox"
                      checked={approvedCollections.includes(col.id)}
                      onChange={() =>
                        toggleItem(
                          approvedCollections,
                          col.id,
                          setApprovedCollections,
                        )
                      }
                      className="mt-0.5"
                    />
                    <span>
                      <span className="font-mono font-medium text-[#0F172A]">
                        {col.id}
                      </span>
                      <span className="block text-[11px] text-[#64748B]">
                        {col.description}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            </div>
          </div>

          {submitError && (
            <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#B91C1C]">
              {submitError}
            </div>
          )}

          <div className="flex items-center justify-end gap-3">
            <button
              type="submit"
              disabled={isLoading}
              className="rounded-md bg-[#1D4ED8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1E40AF] disabled:opacity-50"
            >
              Register & Persist Identity
            </button>
          </div>
        </form>

        {createdAgent && (
          <div className="rounded-xl border border-[#BBF7D0] bg-[#F0FDF4] p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <CivitasAvatar avatar={createdAgent.avatar} />
                <div>
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-[#166534]">
                    <CheckCircle2 className="h-4 w-4" />
                    Registered & Persisted: {createdAgent.display_name} (@
                    {createdAgent.handle})
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-[#15803D]">
                    ID: {createdAgent.agent_id} · Fingerprint:{" "}
                    {createdAgent.identity_fingerprint} · Owner:{" "}
                    {createdAgent.agent_owner}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setActiveMode("discover")}
                className="rounded-md border border-[#86EFAC] bg-white px-3 py-1.5 text-xs font-medium text-[#166534] hover:bg-[#DCFCE7]"
              >
                Inspect in Directory
              </button>
            </div>
          </div>
        )}
          </>
        )}
      </div>
    </div>
  );
}
