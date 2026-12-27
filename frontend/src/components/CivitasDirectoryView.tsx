import { useState } from "react";
import {
  CheckCircle2,
  KeyRound,
  Search,
  ShieldAlert,
  ShieldCheck,
  UserPlus,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";
import { useNetworkStore } from "../store/useNetworkStore";
import type { AgentRecord, VerifySubmissionResult } from "../types/civitas";
import { CivitasAvatar } from "./CivitasAvatar";

export function CivitasDirectoryView() {
  const {
    workspaces,
    activeWorkspaceId,
    selectWorkspace,
    agents,
    catalog,
    searchQuery,
    filterOwner,
    filterSkill,
    filterPermission,
    filterAvailability,
    setSearchFilters,
  } = useCivitasStore();
  const { setActiveMode } = useNetworkStore();

  const [selectedAgent, setSelectedAgent] = useState<AgentRecord | null>(null);
  const [authTool, setAuthTool] = useState("");
  const [claimedHandleOverride, setClaimedHandleOverride] = useState("");
  const [authResult, setAuthResult] = useState<VerifySubmissionResult | null>(
    null,
  );
  const [authError, setAuthError] = useState<string | null>(null);
  const [authBusy, setAuthBusy] = useState(false);

  const activeWs = workspaces.find((w) => w.workspace_id === activeWorkspaceId);
  const inspected =
    agents.find((a) => a.agent_id === selectedAgent?.agent_id) ??
    agents[0] ??
    null;

  async function runIdentityCheck(impersonate: boolean) {
    if (!inspected) return;
    setAuthBusy(true);
    setAuthError(null);
    setAuthResult(null);
    try {
      const targetHandle = impersonate
        ? claimedHandleOverride.trim() || "impostor-handle"
        : inspected.handle;
      const envelope = await civitasApi.signSubmission({
        workspace_id: inspected.workspace_id,
        agent_id: inspected.agent_id,
        actor_owner: inspected.agent_owner,
        claimed_handle: targetHandle,
        required_tool: authTool || undefined,
        payload: {
          check: "identity-verification",
          timestamp: new Date().toISOString(),
        },
      });
      const verified = await civitasApi.verifySubmission({
        envelope,
        expected_agent_id: inspected.agent_id,
        required_tool: authTool || undefined,
        record_nonce: true,
      });
      setAuthResult(verified);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : String(err));
    } finally {
      setAuthBusy(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden bg-[#F8FAFC]">
      {/* Left: Directory & Search */}
      <div className="flex min-w-0 flex-1 flex-col overflow-y-auto p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-[#0F172A]">
              Persistent Agent Directory
            </h1>
            <p className="text-xs text-[#64748B]">
              Workspace:{" "}
              <strong className="text-[#0F172A]">
                {activeWs?.name ?? activeWorkspaceId}
              </strong>
              {activeWs?.sample_label ? ` · ${activeWs.sample_label}` : ""}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <select
              aria-label="Workspace selector"
              value={activeWorkspaceId}
              onChange={(e) => void selectWorkspace(e.target.value)}
              className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
            >
              {workspaces.map((ws) => (
                <option key={ws.workspace_id} value={ws.workspace_id}>
                  {ws.name} ({ws.agent_count})
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => setActiveMode("studio")}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF]"
            >
              <UserPlus className="h-3.5 w-3.5" />
              Register Agent
            </button>
          </div>
        </div>

        {/* Search & Filter Bar */}
        <div className="mt-4 grid gap-2 rounded-xl border border-[#E2E8F0] bg-white p-3 sm:grid-cols-5">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#94A3B8]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) =>
                void setSearchFilters({ searchQuery: e.target.value })
              }
              placeholder="Search ID, @handle, owner, skill, or tool..."
              className="w-full rounded-md border border-[#CBD5E1] py-1.5 pr-2.5 pl-8 text-xs text-[#0F172A] placeholder:text-[#94A3B8]"
            />
          </div>

          <input
            type="text"
            value={filterOwner}
            onChange={(e) =>
              void setSearchFilters({ filterOwner: e.target.value })
            }
            placeholder="Filter by agent owner"
            className="rounded-md border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0F172A] placeholder:text-[#94A3B8]"
          />

          <select
            aria-label="Filter by approved tool"
            value={filterPermission}
            onChange={(e) =>
              void setSearchFilters({ filterPermission: e.target.value })
            }
            className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
          >
            <option value="">All approved tools</option>
            {catalog?.tools.map((t) => (
              <option key={t.id} value={t.id}>
                {t.id}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by availability"
            value={filterAvailability}
            onChange={(e) =>
              void setSearchFilters({ filterAvailability: e.target.value })
            }
            className="rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-xs text-[#0F172A]"
          >
            <option value="">Any availability</option>
            <option value="available">Available</option>
            <option value="busy">Busy</option>
            <option value="offline">Offline</option>
          </select>

          {filterSkill && (
            <button
              type="button"
              onClick={() => void setSearchFilters({ filterSkill: "" })}
              className="text-left text-[11px] text-[#1D4ED8] underline"
            >
              Clear skill filter: {filterSkill}
            </button>
          )}
        </div>

        {/* Agent Cards */}
        {agents.length === 0 ? (
          <div className="mt-6 rounded-xl border border-dashed border-[#CBD5E1] bg-white p-8 text-center">
            <p className="text-sm font-medium text-[#0F172A]">
              No agents match this workspace or filter
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              In an empty workspace, register your first agent in Agent Studio
              and verify its persisted identity across restarts.
            </p>
            <button
              type="button"
              onClick={() => setActiveMode("studio")}
              className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF]"
            >
              <UserPlus className="h-3.5 w-3.5" />
              Create Agent in Studio
            </button>
          </div>
        ) : (
          <div className="mt-4 grid gap-3 lg:grid-cols-2">
            {agents.map((agent) => {
              const isSelected = inspected?.agent_id === agent.agent_id;
              return (
                <button
                  key={agent.agent_id}
                  type="button"
                  onClick={() => {
                    setSelectedAgent(agent);
                    setAuthResult(null);
                    setAuthError(null);
                  }}
                  className={`flex flex-col rounded-xl border bg-white p-4 text-left shadow-xs transition ${
                    isSelected
                      ? "border-[#1D4ED8] ring-2 ring-[#DBEAFE]"
                      : "border-[#E2E8F0] hover:border-[#94A3B8]"
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <CivitasAvatar avatar={agent.avatar} />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-semibold text-[#0F172A]">
                          {agent.display_name}
                        </span>
                        <span className="font-mono text-[11px] text-[#1D4ED8]">
                          @{agent.handle}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            agent.availability === "available"
                              ? "bg-[#DCFCE7] text-[#166534]"
                              : agent.availability === "busy"
                                ? "bg-[#FEF3C7] text-[#92400E]"
                                : "bg-[#F1F5F9] text-[#475569]"
                          }`}
                        >
                          {agent.availability}
                        </span>
                      </div>

                      <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-[#64748B]">
                        <span>
                          Owner:{" "}
                          <strong className="text-[#334155]">
                            {agent.agent_owner}
                          </strong>
                        </span>
                        <span className="font-mono text-[10px]">
                          ID: {agent.agent_id}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Sample label if seeded */}
                  {agent.is_sample && (
                    <div className="mt-2 inline-flex w-fit items-center gap-1 rounded border border-[#CCFBF1] bg-[#F0FDFA] px-2 py-0.5 text-[10px] font-medium text-[#0F766E]">
                      Sample Fixture · {agent.sample_label}
                    </div>
                  )}

                  {/* Explicit distinction: Declared vs Assessed vs Approved Tools (US9, US6) */}
                  <div className="mt-3 grid grid-cols-2 gap-2 border-t border-[#F1F5F9] pt-2.5 text-[11px]">
                    <div>
                      <div className="font-medium text-[#64748B]">
                        Declared Skills (unverified)
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {agent.declared_skills.length > 0 ? (
                          agent.declared_skills.map((s) => (
                            <span
                              key={s}
                              className="rounded bg-[#F1F5F9] px-1.5 py-0.5 text-[10px] text-[#334155]"
                            >
                              {s}
                            </span>
                          ))
                        ) : (
                          <span className="text-[#94A3B8]">None</span>
                        )}
                      </div>
                    </div>

                    <div>
                      <div className="font-medium text-[#64748B]">
                        Approved Tools (enforced)
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {agent.approved_tools.length > 0 ? (
                          agent.approved_tools.map((t) => (
                            <span
                              key={t}
                              className="rounded bg-[#DBEAFE] px-1.5 py-0.5 font-mono text-[10px] text-[#1D4ED8]"
                            >
                              {t}
                            </span>
                          ))
                        ) : (
                          <span className="text-[#94A3B8]">No tools granted</span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="mt-2 flex items-center justify-between text-[11px] text-[#64748B]">
                    <span>
                      Assessed:{" "}
                      <strong className="text-[#0F172A]">
                        {agent.assessed_skills.length}
                      </strong>
                    </span>
                    <span>
                      History:{" "}
                      <strong className="text-[#0F172A]">
                        {agent.historical_performance.verified_tasks}/
                        {agent.historical_performance.completed_tasks} verified
                      </strong>
                      {agent.historical_performance.is_sample_history
                        ? " (sample)"
                        : ""}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Right: Selected Agent Inspector & Live HMAC Auth Check (US45) */}
      <aside className="w-96 shrink-0 overflow-y-auto border-l border-[#E2E8F0] bg-white p-4">
        {!inspected ? (
          <div className="text-xs text-[#64748B]">
            Select an agent to inspect its persisted identity, permissions, and
            run an HMAC authentication check.
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex items-start gap-3">
              <CivitasAvatar avatar={inspected.avatar} size="lg" />
              <div className="min-w-0 flex-1">
                <h2 className="truncate text-sm font-semibold text-[#0F172A]">
                  {inspected.display_name}
                </h2>
                <div className="font-mono text-xs text-[#1D4ED8]">
                  @{inspected.handle}
                </div>
                <div className="mt-1 font-mono text-[10px] text-[#64748B]">
                  {inspected.agent_id} · v{inspected.version}
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-[#64748B]">Agent Owner</span>
                <span className="font-medium text-[#0F172A]">
                  {inspected.agent_owner}
                </span>
              </div>
              <div className="mt-1.5 flex items-center justify-between">
                <span className="text-[#64748B]">Key Fingerprint</span>
                <span className="font-mono text-[11px] text-[#0F766E]">
                  {inspected.identity_fingerprint}
                </span>
              </div>
              <div className="mt-1.5 flex items-center justify-between">
                <span className="text-[#64748B]">Kind / Model</span>
                <span className="text-[#0F172A]">
                  {inspected.kind} · {inspected.model_preference}
                </span>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold text-[#0F172A]">
                Instructions
              </h3>
              <p className="mt-1 rounded-lg border border-[#F1F5F9] bg-[#F8FAFC] p-2.5 text-xs leading-relaxed text-[#334155]">
                {inspected.instructions || "No instructions set."}
              </p>
            </div>

            <div>
              <h3 className="text-xs font-semibold text-[#0F172A]">
                Assessed Skills vs. Historical Performance
              </h3>
              {inspected.assessed_skills.length > 0 ? (
                <ul className="mt-1.5 space-y-1">
                  {inspected.assessed_skills.map((s) => (
                    <li
                      key={s.skill}
                      className="rounded-md border border-[#CCFBF1] bg-[#F0FDFA] px-2.5 py-1.5 text-[11px] text-[#0F766E]"
                    >
                      <div className="flex items-center justify-between font-medium">
                        <span>{s.skill}</span>
                        <span>
                          {s.status}
                          {s.score !== null ? ` (${Math.round(s.score * 100)}%)` : ""}
                        </span>
                      </div>
                      {s.evidence_note && (
                        <div className="mt-0.5 text-[10px] text-[#115E59]">
                          {s.evidence_note}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-xs text-[#64748B]">
                  No verified assessments yet. Declared skills do not count as
                  assessed competence.
                </p>
              )}
            </div>

            <div>
              <h3 className="text-xs font-semibold text-[#0F172A]">
                Private Knowledge Collections
              </h3>
              <div className="mt-1 flex flex-wrap gap-1">
                {inspected.approved_knowledge_collections.length > 0 ? (
                  inspected.approved_knowledge_collections.map((c) => (
                    <span
                      key={c}
                      className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[10px] text-[#334155]"
                    >
                      {c}
                    </span>
                  ))
                ) : (
                  <span className="text-xs text-[#94A3B8]">
                    None granted (protected collections inaccessible)
                  </span>
                )}
              </div>
            </div>

            {/* Live Identity & Impersonation Verification Panel (US45) */}
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                <KeyRound className="h-3.5 w-3.5 text-[#1D4ED8]" />
                Verify Persisted Identity & Permissions
              </div>
              <p className="mt-1 text-[11px] text-[#64748B]">
                Sign a live HMAC-SHA256 envelope using the persisted secret and
                verify handle binding + tool authorization.
              </p>

              <div className="mt-2.5 space-y-2">
                <select
                  aria-label="Required tool check"
                  value={authTool}
                  onChange={(e) => setAuthTool(e.target.value)}
                  className="w-full rounded-md border border-[#CBD5E1] bg-white px-2 py-1.5 text-xs text-[#0F172A]"
                >
                  <option value="">No specific tool required</option>
                  {catalog?.tools.map((t) => (
                    <option key={t.id} value={t.id}>
                      Require tool: {t.id}
                    </option>
                  ))}
                </select>

                <input
                  type="text"
                  value={claimedHandleOverride}
                  onChange={(e) => setClaimedHandleOverride(e.target.value)}
                  placeholder="Optional spoofed handle (e.g. civic-policy)"
                  className="w-full rounded-md border border-[#CBD5E1] bg-white px-2 py-1.5 text-xs text-[#0F172A]"
                />

                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={authBusy}
                    onClick={() => void runIdentityCheck(false)}
                    className="inline-flex flex-1 items-center justify-center gap-1 rounded-md bg-[#0F766E] px-2.5 py-1.5 text-xs font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Verify Authentic
                  </button>
                  <button
                    type="button"
                    disabled={authBusy}
                    onClick={() => void runIdentityCheck(true)}
                    className="inline-flex flex-1 items-center justify-center gap-1 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1.5 text-xs font-medium text-[#B91C1C] hover:bg-[#FEE2E2] disabled:opacity-50"
                  >
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Test Spoof
                  </button>
                </div>
              </div>

              {authError && (
                <div className="mt-2.5 rounded-md border border-[#FECACA] bg-[#FEF2F2] p-2 text-[11px] text-[#B91C1C]">
                  {authError}
                </div>
              )}

              {authResult && (
                <div
                  className={`mt-2.5 rounded-md border p-2.5 text-[11px] ${
                    authResult.accepted
                      ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                      : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
                  }`}
                >
                  <div className="flex items-center gap-1.5 font-semibold">
                    {authResult.accepted ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <ShieldAlert className="h-3.5 w-3.5" />
                    )}
                    {authResult.accepted
                      ? "AUTHENTICATED & AUTHORIZED"
                      : `REJECTED (${authResult.error_code ?? "denied"})`}
                  </div>
                  <p className="mt-1">{authResult.reason}</p>
                </div>
              )}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
