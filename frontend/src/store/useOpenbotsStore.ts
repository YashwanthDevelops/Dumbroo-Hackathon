import { create } from "zustand";
import { civitasApi } from "../api/civitasClient";
import type { MissionDetail, MissionRecord } from "../types/civitas";

export type OpenbotsAppearance = "graphite" | "contrast" | "light";
export type OpenbotsProviderPref = "automatic" | "keyless" | "local" | "cloud";
export type OpenbotsPermissionPref = "ask" | "supervised" | "readonly";
export type OpenbotsNotificationPref = "decisions" | "all" | "off";
export type OpenbotsRetentionPref = "keep" | "session";
export type OpenbotsExecutionStyle = "parallel" | "sequential";

export interface OpenbotsPreferences {
  appearance: OpenbotsAppearance;
  modelProvider: OpenbotsProviderPref;
  modelId?: string;
  localOllamaUrl: string;
  enableBrowserLocalModels: boolean;
  permissions: OpenbotsPermissionPref;
  notifications: OpenbotsNotificationPref;
  dataRetention: OpenbotsRetentionPref;
  executionStyle: OpenbotsExecutionStyle;
  defaultPreviewPlan: boolean;
}

export interface BotAppearanceConfig {
  shape: 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;
  color: string;
  eyes: 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;
  accessory: "none" | "antenna" | "visor" | "crown";
}

const PREFS_KEY = "openbots.preferences.v2";
const ACTIVE_MISSION_KEY = "openbots.activeMissionId.v1";
const APPEARANCES_KEY = "openbots.botAppearances.v2";
const GROUPS_KEY = "openbots.groups.v3";

const DEFAULT_PREFERENCES: OpenbotsPreferences = {
  appearance: "graphite",
  modelProvider: "automatic",
  localOllamaUrl: "http://localhost:11434",
  enableBrowserLocalModels: true,
  permissions: "ask",
  notifications: "decisions",
  dataRetention: "keep",
  executionStyle: "parallel",
  defaultPreviewPlan: true,
};

function loadPreferences(): OpenbotsPreferences {
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const parsed = JSON.parse(raw) as Partial<OpenbotsPreferences>;
    return { ...DEFAULT_PREFERENCES, ...parsed };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

function saveJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
  }
}

function savePreferences(prefs: OpenbotsPreferences): void {
  saveJson(PREFS_KEY, prefs);
}

export function readStoredMissionId(): string | null {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("mission");
    if (fromUrl) return fromUrl;
    return window.localStorage.getItem(ACTIVE_MISSION_KEY);
  } catch {
    return null;
  }
}

function persistMissionId(missionId: string | null): void {
  try {
    if (missionId) {
      window.localStorage.setItem(ACTIVE_MISSION_KEY, missionId);
      const url = new URL(window.location.href);
      url.searchParams.set("mission", missionId);
      window.history.replaceState({}, "", url.toString());
    } else {
      window.localStorage.removeItem(ACTIVE_MISSION_KEY);
      const url = new URL(window.location.href);
      url.searchParams.delete("mission");
      window.history.replaceState({}, "", url.toString());
    }
  } catch {
  }
}

export interface OpenbotsGroup {
  id: string;
  name: string;
  subtitle: string;
  memberHandles: string[];
}

export const DEFAULT_GROUPS: OpenbotsGroup[] = [
  {
    id: "grp_research_validation",
    name: "Research Validation",
    subtitle: "8-agent roster for source discovery, counter-evidence, verification, and independent review",
    memberHandles: [
      "@scout",
      "@skeptic",
      "@verifier",
      "@quant",
      "@context",
      "@archivist",
      "@synthesizer",
      "@arbiter",
    ],
  },
];

function loadAppearances(): Record<string, BotAppearanceConfig> {
  try {
    const raw = window.localStorage.getItem(APPEARANCES_KEY);
    return raw ? (JSON.parse(raw) as Record<string, BotAppearanceConfig>) : {};
  } catch {
    return {};
  }
}

function saveAppearances(map: Record<string, BotAppearanceConfig>): void {
  saveJson(APPEARANCES_KEY, map);
}

function loadGroups(): OpenbotsGroup[] {
  try {
    const raw = window.localStorage.getItem(GROUPS_KEY);
    if (!raw) return DEFAULT_GROUPS;
    const parsed = JSON.parse(raw) as OpenbotsGroup[];
    const cleaned = parsed.map(group => ({
      ...group, memberHandles: group.memberHandles.filter(handle => !/^@?tmp-/i.test(handle)),
    }));
    if (cleaned.some((group,i) => group.memberHandles.length !== parsed[i].memberHandles.length)) saveGroups(cleaned);
    return cleaned.length > 0 ? cleaned : DEFAULT_GROUPS;
  } catch {
    return DEFAULT_GROUPS;
  }
}

function saveGroups(groups: OpenbotsGroup[]): void {
  saveJson(GROUPS_KEY, groups);
}

interface OpenbotsStore {
  preferences: OpenbotsPreferences;
  botAppearances: Record<string, BotAppearanceConfig>;
  groups: OpenbotsGroup[];
  sidebarOpen: boolean;
  paletteOpen: boolean;
  settingsOpen: boolean;
  settingsSection: string;
  selectedBotId: string | null;
  selectedGroupId: string | null;
  missions: MissionRecord[];
  activeMissionId: string | null;
  activeMissionDetail: MissionDetail | null;
  missionsLoading: boolean;
  missionsError: string | null;

  updatePreferences: (patch: Partial<OpenbotsPreferences>) => void;
  setBotAppearance: (key: string, cfg: BotAppearanceConfig) => void;
  createGroup: (name: string, subtitle: string, memberHandles: string[]) => void;
  toggleGroupMember: (groupId: string, handle: string) => void;
  toggleAppearance: () => void;
  setSidebarOpen: (open: boolean) => void;
  toggleSidebar: () => void;
  setPaletteOpen: (open: boolean) => void;
  setSettingsOpen: (open: boolean, section?: string) => void;
  selectBot: (botId: string | null) => void;
  selectGroup: (groupId: string | null) => void;
  startNewChat: () => void;

  loadMissions: (workspaceId?: string) => Promise<void>;
  openMissionReadOnly: (missionId: string) => Promise<MissionDetail | null>;
  launchLive: (detail: MissionDetail) => Promise<void>;
  launchError: { id: string; message: string } | null;
  setActiveMissionDetail: (detail: MissionDetail | null) => void;
}

export const useOpenbotsStore = create<OpenbotsStore>((set, get) => ({
  preferences: typeof window !== "undefined" ? loadPreferences() : DEFAULT_PREFERENCES,
  botAppearances: typeof window !== "undefined" ? loadAppearances() : {},
  groups: typeof window !== "undefined" ? loadGroups() : DEFAULT_GROUPS,
  sidebarOpen: typeof window !== "undefined" ? window.innerWidth >= 768 : true,
  paletteOpen: false,
  settingsOpen: false,
  settingsSection: "General",
  selectedBotId: null,
  selectedGroupId: null,
  missions: [],
  activeMissionId: typeof window !== "undefined" ? readStoredMissionId() : null,
  activeMissionDetail: null,
  missionsLoading: false,
  missionsError: null,

  updatePreferences: (patch) => {
    const next = { ...get().preferences, ...patch };
    savePreferences(next);
    set({ preferences: next });
  },

  setBotAppearance: (key, cfg) => {
    const next = { ...get().botAppearances, [key]: cfg };
    saveAppearances(next);
    set({ botAppearances: next });
  },

  createGroup: (name, subtitle, memberHandles) => {
    const grp: OpenbotsGroup = {
      id: `grp_${Date.now().toString(36)}`,
      name: name.trim(),
      subtitle: subtitle.trim() || "Custom bot group",
      memberHandles,
    };
    const next = [...get().groups, grp];
    saveGroups(next);
    set({ groups: next });
  },

  toggleGroupMember: (groupId, handle) => {
    const next = get().groups.map((g) => {
      if (g.id !== groupId) return g;
      const exists = g.memberHandles.includes(handle);
      return {
        ...g,
        memberHandles: exists
          ? g.memberHandles.filter((h) => h !== handle)
          : [...g.memberHandles, handle],
      };
    });
    saveGroups(next);
    set({ groups: next });
  },

  toggleAppearance: () => {
    const cur = get().preferences.appearance;
    const next: OpenbotsAppearance = cur === "light" ? "graphite" : "light";
    get().updatePreferences({ appearance: next });
  },

  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  setPaletteOpen: (open) => set({ paletteOpen: open }),
  setSettingsOpen: (open, section) =>
    set((s) => ({
      settingsOpen: open,
      settingsSection: section ?? (open ? s.settingsSection : "General"),
    })),

  selectBot: (botId) => {
    persistMissionId(null);
    set({
      selectedBotId: botId,
      selectedGroupId: null,
      activeMissionId: null,
      activeMissionDetail: null,
    });
  },

  selectGroup: (groupId) => {
    persistMissionId(null);
    set({
      selectedGroupId: groupId,
      selectedBotId: null,
      activeMissionId: null,
      activeMissionDetail: null,
    });
  },

  startNewChat: () => {
    persistMissionId(null);
    set({
      selectedBotId: null,
      selectedGroupId: null,
      activeMissionId: null,
      activeMissionDetail: null,
    });
  },

  loadMissions: async (workspaceId) => {
    set({ missionsLoading: true, missionsError: null });
    try {
      const missions = await civitasApi.listMissions(workspaceId);
      set({ missions, missionsLoading: false });
    } catch (err) {
      set({
        missionsLoading: false,
        missionsError: err instanceof Error ? err.message : String(err),
      });
    }
  },

  openMissionReadOnly: async (missionId) => {
    set({ missionsLoading: true, missionsError: null });
    try {
      const detail = await civitasApi.getMission(missionId, 0);
      persistMissionId(missionId);
      set({
        activeMissionId: missionId,
        activeMissionDetail: detail,
        missionsLoading: false,
      });
      return detail;
    } catch (err) {
      set({
        missionsLoading: false,
        missionsError: err instanceof Error ? err.message : String(err),
      });
      return null;
    }
  },

  launchError: null,
  launchLive: async ({ mission }) => {
    const id = mission.mission_id;
    set({ launchError: null });
    try {
      const result = await civitasApi.launchMission(id);
      if (get().activeMissionId === id) {
        set({ activeMissionDetail: result });
        await get().loadMissions(mission.workspace_id);
      }
    } catch (err) {
      set({ launchError: { id, message: err instanceof Error ? err.message : String(err) } });
    }
  },
  setActiveMissionDetail: (detail) => {
    const id = detail?.mission.mission_id ?? null;
    persistMissionId(id);
    set({
      activeMissionId: id,
      activeMissionDetail: detail,
    });
  },
}));
