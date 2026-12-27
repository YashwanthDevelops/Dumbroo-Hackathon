import { Share2, Square, RotateCcw } from "lucide-react";
import { useNetworkStore, type WorkspaceMode } from "../store/useNetworkStore";

const TABS: { id: WorkspaceMode; label: string }[] = [
  { id: "home", label: "Home" },
  { id: "missions", label: "Missions" },
  { id: "mission_control", label: "Live Control" },
  { id: "discover", label: "Discover" },
  { id: "studio", label: "Agent Studio" },
  { id: "playground", label: "Playground" },
  { id: "verification", label: "Trust & Review" },
  { id: "social", label: "Social" },
  { id: "workbench", label: "Workbench" }, { id: "witnesses", label: "Witnesses" },
  { id: "network", label: "Network" },
  { id: "attack", label: "Attack Lab" },
  { id: "compare", label: "Compare" },
  { id: "diagnostics", label: "Diagnostics" },
];

export function TopBar() {
  const {
    run,
    aiStatus,
    activeMode,
    setActiveMode,
    createFreshRun,
    authorizeNewRunAfterStop,
    stopCurrentRun,
    isBusy,
  } = useNetworkStore();

  const canStop =
    run !== null &&
    !["recommended", "escalated", "stopped", "failed"].includes(run.status);
  const isStopped = run?.status === "stopped";
  const isLiveAI =
    run?.ai_trace?.mode === "live" || Boolean(aiStatus?.live_enabled);

  return (
    <header className="flex h-11 shrink-0 items-center justify-between border-b border-[#E8E8EC] bg-white px-3.5">
      {/* Brand */}
      <div className="flex items-center gap-2">
        <div className="grid h-6 w-6 place-items-center rounded-md bg-[#EA4B35] text-white shadow-xs">
          <Share2 className="h-3.5 w-3.5" />
        </div>
        <span className="text-[13px] font-semibold tracking-tight text-[#111827]">
          Civitas
        </span>
        <span className="text-[#D4D4D8]">/</span>
        <span className="text-xs font-medium text-[#6B7280]">
          {run?.scenario_name ?? "Three Witnesses"}
        </span>
        {run && (
          <span
            className={`ml-1 rounded border px-1.5 py-0.5 font-mono text-[10px] ${
              run.status === "failed"
                ? "border-[#FCA5A5] bg-[#FEF2F2] font-semibold text-[#991B1B]"
                : run.status === "stopped"
                  ? "border-[#FECACA] bg-[#FEF2F2] font-semibold text-[#DC2626]"
                  : run.paused
                    ? "border-[#FDE68A] bg-[#FFFBEB] font-semibold text-[#B45309]"
                    : "border-[#E4E4E7] bg-[#FAFAFA] text-[#71717A]"
            }`}
          >
            {run.current_time} · {run.paused ? `${run.status} (paused)` : run.status}
          </span>
        )}
      </div>

      {/* Mode Tabs */}
      <nav
        aria-label="Workspace modes"
        className="flex items-center gap-0.5 rounded-lg border border-[#EBEBEF] bg-[#F4F4F5] p-0.5"
      >
        {TABS.map((tab) => {
          const active = activeMode === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveMode(tab.id)}
              className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                active
                  ? "bg-white text-[#111827] shadow-xs"
                  : "text-[#6B7280] hover:text-[#111827]"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>

      {/* Right actions */}
      <div className="flex items-center gap-2">
        <div
          title={
            aiStatus
              ? `${aiStatus.active_model} · ${aiStatus.prompt_version} (${aiStatus.live_enabled ? "Env Live AI" : "Offline Keyless"})`
              : "Offline Keyless Recorded AI"
          }
          className="inline-flex items-center gap-1.5 rounded-md border border-[#E4E4E7] bg-[#FAFAFA] px-2.5 py-1 text-[11px] font-medium text-[#52525B]"
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              isLiveAI ? "bg-[#2563EB]" : "bg-[#16A34A]"
            }`}
          />
          <span>
            {isLiveAI ? "Live AI (Env)" : "Recorded AI (Keyless)"}
          </span>
        </div>

        <button
          type="button"
          onClick={() =>
            void (isStopped ? authorizeNewRunAfterStop() : createFreshRun())
          }
          disabled={isBusy}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1 text-xs font-medium text-[#18181B] hover:bg-[#FAFAFA] disabled:opacity-50"
        >
          <RotateCcw className="h-3 w-3" />
          {isStopped ? "Authorize New Run" : "Reset"}
        </button>

        <button
          type="button"
          onClick={() => void stopCurrentRun()}
          disabled={!canStop}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2.5 py-1 text-xs font-medium text-[#DC2626] hover:bg-[#FEE2E2] disabled:opacity-40"
        >
          <Square className="h-3 w-3 fill-current" />
          Stop
        </button>
      </div>
    </header>
  );
}
