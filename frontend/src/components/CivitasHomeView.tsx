import {
  Activity,
  Bot,
  Compass,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { useCivitasStore } from "../store/useCivitasStore";
import { useNetworkStore } from "../store/useNetworkStore";

export function CivitasHomeView() {
  const {
    workspaces,
    activeWorkspaceId,
    selectWorkspace,
    dismissOnboarding,
    resetWorkspace,
    diagnostics,
    isLoading,
  } = useCivitasStore();
  const { setActiveMode } = useNetworkStore();

  const activeWs = workspaces.find((w) => w.workspace_id === activeWorkspaceId);

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto bg-[#F8FAFC] p-6">
      <div className="mx-auto w-full max-w-5xl space-y-6">
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full border border-[#DBEAFE] bg-[#EFF6FF] px-2.5 py-0.5 text-[11px] font-medium text-[#1D4ED8]">
              <Sparkles className="h-3 w-3" />
              Civitas Foundation · Persistent Local Agent Network
            </div>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight text-[#0F172A]">
              Choose your workspace & start collaborating
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-[#475569]">
              Switch between an empty workspace, the fictional Oakridge education
              network, or an isolated resettable judge sandbox. Agent identities,
              ownership, and settings persist in SQLite across restarts.
            </p>
          </div>

          {diagnostics && (
            <button
              type="button"
              onClick={() => setActiveMode("diagnostics")}
              className="inline-flex items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#334155] shadow-xs hover:bg-[#F8FAFC]"
            >
              <Activity className="h-3.5 w-3.5 text-[#0F766E]" />
              <span>System: {diagnostics.status.toUpperCase()}</span>
              <span className="rounded bg-[#F1F5F9] px-1.5 py-0.5 font-mono text-[10px] text-[#475569]">
                {diagnostics.storage.detail?.persistent ? "SQLite" : "Memory"}
              </span>
            </button>
          )}
        </div>

        {/* Skippable Onboarding Banner (US3) */}
        {activeWs && !activeWs.onboarding_dismissed && (
          <section
            aria-label="Quick start onboarding"
            className="rounded-xl border border-[#BFDBFE] bg-white p-5 shadow-xs"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-sm font-semibold text-[#0F172A]">
                  Quick Start — {activeWs.name}
                </h2>
                <p className="mt-1 text-xs text-[#475569]">
                  Jump straight into registering a specialist, inspecting
                  persisted identities, or running the Three Witnesses reference
                  scenario. You can skip this guide at any time.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void dismissOnboarding(activeWs.workspace_id)}
                className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] px-2 py-1 text-[11px] font-medium text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#0F172A]"
              >
                <X className="h-3 w-3" />
                Skip onboarding
              </button>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <button
                type="button"
                onClick={() => setActiveMode("studio")}
                className="flex items-start gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-left transition hover:border-[#1D4ED8] hover:bg-[#EFF6FF]/40"
              >
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[#1D4ED8] text-white">
                  <Bot className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-[#0F172A]">
                    Create an Agent
                  </div>
                  <div className="mt-0.5 text-[11px] text-[#475569]">
                    Register via natural language or manual settings with
                    explicit tool grants.
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setActiveMode("discover")}
                className="flex items-start gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-left transition hover:border-[#0F766E] hover:bg-[#F0FDFA]/50"
              >
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[#0F766E] text-white">
                  <Compass className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-[#0F172A]">
                    Explore the Network
                  </div>
                  <div className="mt-0.5 text-[11px] text-[#475569]">
                    Search persisted agents by owner, skills, approved tools,
                    and verify HMAC identities.
                  </div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setActiveMode("network")}
                className="flex items-start gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-left transition hover:border-[#EA4B35] hover:bg-[#FEF2F2]/40"
              >
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[#EA4B35] text-white">
                  <Play className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-[#0F172A]">
                    Launch Reference Mission
                  </div>
                  <div className="mt-0.5 text-[11px] text-[#475569]">
                    Open Three Witnesses transportation baseline, Attack Lab,
                    and 6×8 Compare.
                  </div>
                </div>
              </button>
            </div>
          </section>
        )}

        {/* Workspace Cards (US2) */}
        <section aria-label="Workspaces">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Local Workspaces
            </h2>
            <span className="text-xs text-[#64748B]">
              Resets are strictly isolated per workspace
            </span>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {workspaces.map((ws) => {
              const selected = ws.workspace_id === activeWorkspaceId;
              return (
                <div
                  key={ws.workspace_id}
                  className={`flex flex-col justify-between rounded-xl border bg-white p-4 shadow-xs transition ${
                    selected
                      ? "border-[#1D4ED8] ring-2 ring-[#DBEAFE]"
                      : "border-[#E2E8F0] hover:border-[#94A3B8]"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-[#0F172A]">
                        {ws.name}
                      </span>
                      {selected && (
                        <span className="rounded-full bg-[#DBEAFE] px-2 py-0.5 text-[10px] font-semibold text-[#1D4ED8]">
                          Active
                        </span>
                      )}
                    </div>

                    {ws.sample_label ? (
                      <div className="mt-1.5 inline-flex items-center gap-1 rounded border border-[#CCFBF1] bg-[#F0FDFA] px-2 py-0.5 text-[10px] font-medium text-[#0F766E]">
                        <ShieldCheck className="h-3 w-3" />
                        {ws.sample_label}
                      </div>
                    ) : (
                      <div className="mt-1.5 inline-flex items-center gap-1 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-0.5 text-[10px] font-medium text-[#475569]">
                        Zero Sample History
                      </div>
                    )}

                    <p className="mt-2.5 text-xs leading-relaxed text-[#475569]">
                      {ws.description}
                    </p>
                  </div>

                  <div className="mt-4 border-t border-[#F1F5F9] pt-3">
                    <div className="flex items-center justify-between text-[11px] text-[#64748B]">
                      <span>
                        Registered agents:{" "}
                        <strong className="text-[#0F172A]">
                          {ws.agent_count}
                        </strong>
                      </span>
                      <span>Resets: {ws.reset_count}</span>
                    </div>

                    <div className="mt-3 flex items-center gap-2">
                      <button
                        type="button"
                        disabled={isLoading}
                        onClick={() => void selectWorkspace(ws.workspace_id)}
                        className={`flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                          selected
                            ? "bg-[#1D4ED8] text-white"
                            : "border border-[#CBD5E1] bg-white text-[#0F172A] hover:bg-[#F8FAFC]"
                        }`}
                      >
                        {selected ? "Selected" : "Open Workspace"}
                      </button>

                      <button
                        type="button"
                        disabled={isLoading}
                        title={`Reset only ${ws.name} without affecting other workspaces`}
                        onClick={() => void resetWorkspace(ws.workspace_id)}
                        className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#475569] hover:border-[#CBD5E1] hover:bg-[#F8FAFC]"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Reset
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
