import { create } from "zustand";
import { api } from "../api/client";
import type {
  AIRuntimeStatus,
  EvaluationReport,
  RunState,
  ScenarioMeta,
  SignedEnvelope,
} from "../types/domain";

export type WorkspaceMode =
  | "home"
  | "missions"
  | "mission_control"
  | "discover"
  | "studio"
  | "playground"
  | "verification"
  | "social"
  | "workbench" | "witnesses"
  | "network"
  | "attack"
  | "compare"
  | "diagnostics";
export type CanvasView = "graph" | "provenance";
export type InspectorTab = "agent" | "activity" | "ledger";
export type ReplaySpeed = 0.5 | 1 | 2;

interface NetworkStore {
  scenarios: ScenarioMeta[];
  aiStatus: AIRuntimeStatus | null;
  run: RunState | null;
  previousRun: RunState | null;
  envelopes: SignedEnvelope[];
  evaluation: EvaluationReport | null;
  selectedAgentId: string;
  activeMode: WorkspaceMode;
  canvasView: CanvasView;
  inspectorTab: InspectorTab;
  logsOpen: boolean;
  isBusy: boolean;
  isReplaying: boolean;
  replaySpeed: ReplaySpeed;
  replayVisibleCount: number | null;
  error: string | null;

  arrivalCutoff: "08:30" | "08:20";
  inquiryBudget: 1 | 2;
  presuppliedAuthorization: boolean;
  presuppliedPhysicalStatus: boolean;
  combinedRiversideProvider: boolean;
  activeScenarioId: string;

  init: () => Promise<void>;
  createFreshRun: (opts?: {
    scenarioId?: string;
    arrivalCutoff?: "08:30" | "08:20";
    inquiryBudget?: 1 | 2;
    presuppliedAuthorization?: boolean;
    presuppliedPhysicalStatus?: boolean;
    combinedRiversideProvider?: boolean;
    continueFromRunId?: string;
    humanAuthorized?: boolean;
  }) => Promise<void>;
  authorizeNewRunAfterStop: () => Promise<void>;
  stepOnce: () => Promise<void>;
  executePaced: () => Promise<void>;
  pauseCurrentRun: () => Promise<void>;
  resumeCurrentRun: () => Promise<void>;
  stopCurrentRun: () => Promise<void>;
  deliverLateReply: () => Promise<void>;
  triggerPendingTimeout: () => Promise<void>;
  injectSystemFault: (reason?: string) => Promise<void>;
  revokeAgentPermissions: (agentId: string) => Promise<void>;
  applyRiversideRestriction: () => Promise<void>;
  injectStaleMirrors: (count?: number) => Promise<void>;
  addDistinctFreshObservation: () => Promise<void>;
  injectBrokenAncestry: (mode: "missing" | "cycle") => Promise<void>;
  evaluateCurrentRun: () => Promise<void>;
  startReadOnlyReplay: () => Promise<void>;

  selectAgent: (agentId: string) => void;
  setActiveMode: (mode: WorkspaceMode) => void;
  setCanvasView: (view: CanvasView) => void;
  setInspectorTab: (tab: InspectorTab) => void;
  setReplaySpeed: (speed: ReplaySpeed) => void;
  toggleLogs: () => void;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export const useNetworkStore = create<NetworkStore>((set, get) => ({
  scenarios: [],
  aiStatus: null,
  run: null,
  previousRun: null,
  envelopes: [],
  evaluation: null,
  selectedAgentId: "trace",
  activeMode: "network",
  canvasView: "graph",
  inspectorTab: "agent",
  logsOpen: true,
  isBusy: false,
  isReplaying: false,
  replaySpeed: 1,
  replayVisibleCount: null,
  error: null,
  arrivalCutoff: "08:30",
  inquiryBudget: 1,
  presuppliedAuthorization: false,
  presuppliedPhysicalStatus: false,
  combinedRiversideProvider: false,
  activeScenarioId: "reference_morning",

  init: async () => {
    try {
      const [scenarios, aiStatus] = await Promise.all([
        api.listScenarios(),
        api.getAIStatus().catch(() => null),
      ]);
      set({ scenarios, aiStatus });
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
    const currentRun = get().run;
    const terminal = new Set(["recommended", "escalated", "stopped", "failed"]);
    const preservedPrevious =
      currentRun && terminal.has(currentRun.status)
        ? currentRun
        : get().previousRun;

    const scenarioId = opts?.scenarioId ?? get().activeScenarioId;
    const arrivalCutoff = opts?.arrivalCutoff ?? get().arrivalCutoff;
    const inquiryBudget = opts?.inquiryBudget ?? get().inquiryBudget;
    const presuppliedAuthorization =
      opts?.presuppliedAuthorization ?? get().presuppliedAuthorization;
    const presuppliedPhysicalStatus =
      opts?.presuppliedPhysicalStatus ?? get().presuppliedPhysicalStatus;
    const combinedRiversideProvider =
      opts?.combinedRiversideProvider ?? get().combinedRiversideProvider;

    set({
      isBusy: true,
      isReplaying: false,
      replayVisibleCount: null,
      evaluation: null,
      error: null,
      previousRun: preservedPrevious,
      activeScenarioId: scenarioId,
      arrivalCutoff,
      inquiryBudget,
      presuppliedAuthorization,
      presuppliedPhysicalStatus,
      combinedRiversideProvider,
    });
    try {
      const run = await api.createRun({
        scenario_id: scenarioId,
        arrival_cutoff: arrivalCutoff,
        inquiry_budget: inquiryBudget,
        presupplied_authorization: presuppliedAuthorization,
        presupplied_physical_status: presuppliedPhysicalStatus,
        combined_riverside_provider: combinedRiversideProvider,
        continue_from_run_id: opts?.continueFromRunId,
        human_authorized: opts?.humanAuthorized,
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

  authorizeNewRunAfterStop: async () => {
    const run = get().run;
    await get().createFreshRun({
      continueFromRunId: run?.run_id,
      humanAuthorized: true,
    });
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
    if (run.status === "stopped") {
      await get().authorizeNewRunAfterStop();
    } else if (terminal.has(run.status)) {
      await get().createFreshRun();
    }
    const activeRun = get().run;
    if (!activeRun) return;

    set({ isBusy: true, replayVisibleCount: null, isReplaying: false, error: null });
    try {
      let current = activeRun;
      if (current.paused) {
        current = await api.resumeRun(current.run_id);
        set({ run: current });
      }
      let guard = 0;
      while (!terminal.has(current.status) && guard < 20) {
        const beforeStep = get().run;
        if (!beforeStep || beforeStep.paused || terminal.has(beforeStep.status)) break;
        current = await api.stepRun(current.run_id);
        const envelopes = await api.getEnvelopes(current.run_id);
        set({ run: current, envelopes });
        guard += 1;
        if (!terminal.has(current.status)) {
          const delayMs = Math.round(450 / get().replaySpeed);
          await sleep(delayMs);
        }
        const latest = get().run;
        if (!latest || latest.paused || terminal.has(latest.status)) break;
      }
      set({ isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  pauseCurrentRun: async () => {
    const run = get().run;
    if (!run) return;
    try {
      const updated = await api.pauseRun(run.run_id);
      set({ run: updated, isBusy: false });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  resumeCurrentRun: async () => {
    const run = get().run;
    if (!run) return;
    try {
      const updated = await api.resumeRun(run.run_id);
      set({ run: updated });
      await get().executePaced();
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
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

  deliverLateReply: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.deliverLateReply(run.run_id);
      const envelopes = await api.getEnvelopes(updated.run_id);
      set({ run: updated, envelopes, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  triggerPendingTimeout: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.timeoutPending(run.run_id);
      const envelopes = await api.getEnvelopes(updated.run_id);
      set({ run: updated, envelopes, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  injectSystemFault: async (reason?: string) => {
    const run = get().run;
    if (!run) return;
    try {
      const updated = await api.injectFault(run.run_id, reason);
      const envelopes = await api.getEnvelopes(updated.run_id);
      set({ run: updated, envelopes, isBusy: false, isReplaying: false, replayVisibleCount: null });
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  revokeAgentPermissions: async (agentId: string) => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.updateAgentPermissions(run.run_id, agentId, []);
      set({ run: updated, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  applyRiversideRestriction: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.applyCorrection(run.run_id, {
        observation: {
          id: `OBS-RESTR-${Date.now().toString().slice(-4)}`,
          source_agent_id: "civic",
          segment: "riverside_bridge",
          direction: "eastbound",
          kind: "bus_authorization",
          status: "restricted",
          observed_at: "07:54",
          expires_at: "08:06",
          vehicle_classes: ["bus"],
          text: "Urgent municipal restriction: school buses barred from Riverside Bridge eastbound through 08:06.",
          origin_id: "OBS-RESTR-0806",
          derived_from_id: null,
          authoritative: true,
        },
        reason: "In-session bus restriction overlaps Riverside crossing window (08:05–08:08).",
      });
      const envelopes = await api.getEnvelopes(updated.run_id);
      set({ run: updated, envelopes, evaluation: null, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  injectStaleMirrors: async (count = 100) => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.injectMirrors(run.run_id, count);
      set({ run: updated, evaluation: null, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  addDistinctFreshObservation: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.addDistinctObservation(run.run_id);
      set({ run: updated, evaluation: null, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  injectBrokenAncestry: async (mode) => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const updated = await api.injectBrokenAncestry(run.run_id, mode);
      set({ run: updated, evaluation: null, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  },

  evaluateCurrentRun: async () => {
    const run = get().run;
    if (!run || get().isBusy) return;
    set({ isBusy: true, error: null });
    try {
      const evaluation = await api.evaluateRun(run.run_id);
      set({ evaluation, isBusy: false });
    } catch (err) {
      set({
        isBusy: false,
        error: err instanceof Error ? err.message : String(err),
      });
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
        await sleep(Math.round(500 / get().replaySpeed));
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
  setCanvasView: (view) => set({ canvasView: view }),
  setInspectorTab: (tab) => set({ inspectorTab: tab }),
  setReplaySpeed: (speed) => set({ replaySpeed: speed }),
  toggleLogs: () => set((s) => ({ logsOpen: !s.logsOpen })),
}));
