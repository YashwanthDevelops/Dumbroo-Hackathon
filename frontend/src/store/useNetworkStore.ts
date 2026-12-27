import { create } from "zustand";
import { api } from "../api/client";
import type { RunState, ScenarioMeta, SignedEnvelope } from "../types/domain";

export type WorkspaceMode = "network" | "attack" | "compare";
export type InspectorTab = "agent" | "activity" | "ledger";

interface NetworkStore {
  scenarios: ScenarioMeta[];
  run: RunState | null;
  envelopes: SignedEnvelope[];
  selectedAgentId: string;
  activeMode: WorkspaceMode;
  inspectorTab: InspectorTab;
  logsOpen: boolean;
  isBusy: boolean;
  isReplaying: boolean;
  replayVisibleCount: number | null;
  error: string | null;

  arrivalCutoff: "08:30" | "08:20";
  inquiryBudget: 1 | 2;
  activeScenarioId: string;

  init: () => Promise<void>;
  createFreshRun: (opts?: {
    scenarioId?: string;
    arrivalCutoff?: "08:30" | "08:20";
    inquiryBudget?: 1 | 2;
  }) => Promise<void>;
  stepOnce: () => Promise<void>;
  executePaced: () => Promise<void>;
  stopCurrentRun: () => Promise<void>;
  startReadOnlyReplay: () => Promise<void>;

  selectAgent: (agentId: string) => void;
  setActiveMode: (mode: WorkspaceMode) => void;
  setInspectorTab: (tab: InspectorTab) => void;
  toggleLogs: () => void;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export const useNetworkStore = create<NetworkStore>((set, get) => ({
  scenarios: [],
  run: null,
  envelopes: [],
  selectedAgentId: "trace",
  activeMode: "network",
  inspectorTab: "agent",
  logsOpen: true,
  isBusy: false,
  isReplaying: false,
  replayVisibleCount: null,
  error: null,
  arrivalCutoff: "08:30",
  inquiryBudget: 1,
  activeScenarioId: "reference_morning",

  init: async () => {
    try {
      const scenarios = await api.listScenarios();
      set({ scenarios });
      await get().createFreshRun({
        scenarioId: "reference_morning",
        arrivalCutoff: "08:30",
        inquiryBudget: 1,
      });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  createFreshRun: async (opts) => {
    const scenarioId = opts?.scenarioId ?? get().activeScenarioId;
    const arrivalCutoff = opts?.arrivalCutoff ?? get().arrivalCutoff;
    const inquiryBudget = opts?.inquiryBudget ?? get().inquiryBudget;
    set({
      isBusy: true,
      isReplaying: false,
      replayVisibleCount: null,
      error: null,
      activeScenarioId: scenarioId,
      arrivalCutoff,
      inquiryBudget,
    });
    try {
      const run = await api.createRun({
        scenario_id: scenarioId,
        arrival_cutoff: arrivalCutoff,
        inquiry_budget: inquiryBudget,
      });
      const envelopes = await api.getEnvelopes(run.run_id);
      set({ run, envelopes, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  stepOnce: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, replayVisibleCount: null, isReplaying: false, error: null });
    try {
      const updated = await api.stepRun(run.run_id);
      const envelopes = await api.getEnvelopes(updated.run_id);
      set({ run: updated, envelopes, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  executePaced: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    const terminal = new Set(["recommended", "escalated", "stopped", "failed"]);
    if (terminal.has(run.status)) {
      await get().createFreshRun();
    }
    const activeRun = get().run;
    if (!activeRun) return;

    set({ isBusy: true, replayVisibleCount: null, isReplaying: false, error: null });
    try {
      let current = activeRun;
      let guard = 0;
      while (!terminal.has(current.status) && guard < 15) {
        current = await api.stepRun(current.run_id);
        const envelopes = await api.getEnvelopes(current.run_id);
        set({ run: current, envelopes });
        guard += 1;
        if (!terminal.has(current.status)) {
          await sleep(450);
        }
        // Check if Stop was clicked mid-execution
        const latest = get().run;
        if (latest && latest.status === "stopped") break;
      }
      set({ isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  stopCurrentRun: async () => {
    const run = get().run;
    if (!run) return;
    try {
      const updated = await api.stopRun(run.run_id);
      const envelopes = await api.getEnvelopes(updated.run_id);
      set({ run: updated, envelopes, isBusy: false, isReplaying: false, replayVisibleCount: null });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  startReadOnlyReplay: async () => {
    const run = get().run;
    if (!run || get().isBusy || get().isReplaying) return;
    set({ isReplaying: true, replayVisibleCount: 1 });
    try {
      const replay = await api.replayRun(run.run_id);
      for (let i = 1; i <= replay.events.length; i += 1) {
        if (!get().isReplaying) break;
        set({ replayVisibleCount: i });
        await sleep(500);
      }
      set({ isReplaying: false, replayVisibleCount: null });
    } catch (err) {
      set({
        isReplaying: false,
        replayVisibleCount: null,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  selectAgent: (agentId) => set({ selectedAgentId: agentId }),
  setActiveMode: (mode) => set({ activeMode: mode }),
  setInspectorTab: (tab) => set({ inspectorTab: tab }),
  toggleLogs: () => set((s) => ({ logsOpen: !s.logsOpen })),
}));
