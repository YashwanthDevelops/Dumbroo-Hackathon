import {
  ChevronRight,
  PanelLeft,
  Search,
  Settings,
  SquarePen,
} from "lucide-react";
import { useCivitasStore } from "../store/useCivitasStore";
import { useNetworkStore, type WorkspaceMode } from "../store/useNetworkStore";
import {
  DEFAULT_GROUPS,
  useOpenbotsStore,
} from "../store/useOpenbotsStore";
import { BotSprite } from "./BotSprite";

const MIGRATION_VIEWS: { mode: WorkspaceMode; label: string }[] = [
  { mode: "home", label: "Home" },
  { mode: "mission_control", label: "Live Workspace" },
  { mode: "discover", label: "Bots" },
  { mode: "network", label: "Network simulation" },
  { mode: "missions", label: "Missions" },
  { mode: "attack", label: "Attack Lab" },
  { mode: "diagnostics", label: "Diagnostics" },
];

interface OpenbotsHeaderProps {
  onNewChat: () => void;
  onOpenCanvas: () => void;
}

export function OpenbotsHeader({
  onNewChat,
  onOpenCanvas,
}: OpenbotsHeaderProps) {
  const { agents } = useCivitasStore();
  const { activeMode } = useNetworkStore();
  const {
    sidebarOpen,
    toggleSidebar,
    setPaletteOpen,
    setSettingsOpen,
    selectedBotId,
    selectedGroupId,
    activeMissionDetail,
  } = useOpenbotsStore();



  const selectedBot = agents.find((a) => a.agent_id === selectedBotId) ?? null;
  const selectedGroup =
    DEFAULT_GROUPS.find((g) => g.id === selectedGroupId) ?? null;

  const titleLabel =
    activeMode === "home"
      ? selectedBot
        ? selectedBot.display_name
        : selectedGroup
          ? selectedGroup.name
          : "New mission"
      : activeMissionDetail && (activeMode === "missions" || activeMode === "mission_control")
        ? activeMissionDetail.mission.title
        : MIGRATION_VIEWS.find((v) => v.mode === activeMode)?.label ?? "Workspace";

  return (
    <header className="flex h-[49px] flex-none items-center gap-2 border-b border-[var(--ob-line)] bg-[var(--ob-rail)] px-3 text-[var(--ob-ink)] sm:px-5">
      {!sidebarOpen && (
        <button
          type="button"
          title="Show sidebar"
          aria-label="Show sidebar"
          onClick={toggleSidebar}
          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)] focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)]"
        >
          <PanelLeft className="h-4 w-4" />
        </button>
      )}

      {!sidebarOpen && activeMode !== "home" && (
        <button
          type="button"
          title="New mission"
          aria-label="New mission"
          onClick={onNewChat}
          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)] focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)]"
        >
          <SquarePen className="h-4 w-4" />
        </button>
      )}

      {!sidebarOpen && <><span className="ob-brand hidden text-[18px] font-semibold tracking-tight sm:inline">
        Openbots
      </span>
      <ChevronRight className="hidden h-3.5 w-3.5 text-[var(--ob-mut)] sm:inline" /></>}

      <div className="flex min-w-0 flex-1 items-center gap-2">
        {activeMode === "home" && selectedBot && (
          <BotSprite seed={selectedBot.handle || selectedBot.display_name} size={20} blink />
        )}
        <span className="truncate text-[13px] font-medium text-[var(--ob-ink)]">
          {titleLabel}
        </span>
      </div>

      <div className="flex items-center gap-1">
        {activeMode === "home" && activeMissionDetail && (
          <button
            type="button"
            onClick={onOpenCanvas}
            className="rounded-md px-2.5 py-1 text-[12px] text-[var(--ob-sub)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)] focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)]"
          >
            Canvas
          </button>
        )}

        {!sidebarOpen && <>
        <button
          type="button"
          aria-label="Search"
          onClick={() => setPaletteOpen(true)}
          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[12px] text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)] focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)]"
        >
          <Search className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Search</span>
        </button>

        <button
          type="button"
          aria-label="Settings"
          onClick={() => setSettingsOpen(true)}
          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[12px] text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)] focus-visible:outline-2 focus-visible:outline-[var(--ob-accent)]"
        >
          <Settings className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Settings</span>
        </button>

        </>}
      </div>
    </header>
  );
}
