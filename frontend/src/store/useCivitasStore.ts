import { create } from "zustand";
import { civitasApi } from "../api/civitasClient";
import type {
  AgentRecord,
  CatalogResponse,
  CreateAgentPayload,
  DiagnosticsReport,
  WorkspaceRecord,
} from "../types/civitas";

interface CivitasStore {
  workspaces: WorkspaceRecord[];
  activeWorkspaceId: string;
  agents: AgentRecord[];
  catalog: CatalogResponse | null;
  diagnostics: DiagnosticsReport | null;
  searchQuery: string;
  filterOwner: string;
  filterSkill: string;
  filterPermission: string;
  filterAvailability: string;
  isLoading: boolean;
  error: string | null;

  initCivitas: () => Promise<void>;
  selectWorkspace: (workspaceId: string) => Promise<void>;
  dismissOnboarding: (workspaceId: string) => Promise<void>;
  resetWorkspace: (workspaceId: string) => Promise<void>;
  refreshAgents: () => Promise<void>;
  refreshDiagnostics: () => Promise<void>;
  setSearchFilters: (patch: {
    searchQuery?: string;
    filterOwner?: string;
    filterSkill?: string;
    filterPermission?: string;
    filterAvailability?: string;
  }) => Promise<void>;
  createAgent: (payload: CreateAgentPayload) => Promise<AgentRecord>;
  clearError: () => void;
}

export const useCivitasStore = create<CivitasStore>((set, get) => ({
  workspaces: [],
  activeWorkspaceId: "ws_fictional_education",
  agents: [],
  catalog: null,
  diagnostics: null,
  searchQuery: "",
  filterOwner: "",
  filterSkill: "",
  filterPermission: "",
  filterAvailability: "",
  isLoading: false,
  error: null,

  initCivitas: async () => {
    set({ isLoading: true, error: null });
    try {
      const [workspaces, catalog, diagnostics] = await Promise.all([
        civitasApi.listWorkspaces(),
        civitasApi.getCatalog(),
        civitasApi.getDiagnostics(true),
      ]);
      const currentId = get().activeWorkspaceId;
      const resolvedId = workspaces.some((w) => w.workspace_id === currentId)
        ? currentId
        : workspaces[0]?.workspace_id ?? "ws_fictional_education";
      const agents = await civitasApi.searchAgents({ workspace_id: resolvedId });
      set({
        workspaces,
        activeWorkspaceId: resolvedId,
        catalog,
        diagnostics,
        agents,
        isLoading: false,
      });
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  selectWorkspace: async (workspaceId) => {
    set({ activeWorkspaceId: workspaceId, isLoading: true, error: null });
    try {
      const agents = await civitasApi.searchAgents({
        workspace_id: workspaceId,
        q: get().searchQuery,
        agent_owner: get().filterOwner,
        skill: get().filterSkill,
        permission: get().filterPermission,
        availability: get().filterAvailability,
      });
      set({ agents, isLoading: false });
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  dismissOnboarding: async (workspaceId) => {
    try {
      const updated = await civitasApi.updateWorkspace(workspaceId, {
        onboarding_dismissed: true,
      });
      set((s) => ({
        workspaces: s.workspaces.map((w) =>
          w.workspace_id === workspaceId ? updated : w,
        ),
      }));
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  resetWorkspace: async (workspaceId) => {
    set({ isLoading: true, error: null });
    try {
      const updated = await civitasApi.resetWorkspace(workspaceId);
      const workspaces = get().workspaces.map((w) =>
        w.workspace_id === workspaceId ? updated : w,
      );
      const agents =
        get().activeWorkspaceId === workspaceId
          ? await civitasApi.searchAgents({ workspace_id: workspaceId })
          : get().agents;
      set({ workspaces, agents, isLoading: false });
    } catch (err) {
      set({
        isLoading: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  refreshAgents: async () => {
    const s = get();
    try {
      const [workspaces, agents] = await Promise.all([
        civitasApi.listWorkspaces(),
        civitasApi.searchAgents({
          workspace_id: s.activeWorkspaceId,
          q: s.searchQuery,
          agent_owner: s.filterOwner,
          skill: s.filterSkill,
          permission: s.filterPermission,
          availability: s.filterAvailability,
        }),
      ]);
      set({ workspaces, agents });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  refreshDiagnostics: async () => {
    try {
      const diagnostics = await civitasApi.getDiagnostics(true);
      set({ diagnostics });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  setSearchFilters: async (patch) => {
    set({ ...patch });
    await get().refreshAgents();
  },

  createAgent: async (payload) => {
    set({ isLoading: true, error: null });
    try {
      const created = await civitasApi.createAgent(payload);
      await get().refreshAgents();
      set({ isLoading: false });
      return created;
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      set({ isLoading: false, error: msg });
      throw err;
    }
  },

  clearError: () => set({ error: null }),
}));
