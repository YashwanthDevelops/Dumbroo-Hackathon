import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Cpu,
  History,
  Play,
  RefreshCw,
  ShieldAlert,
  Wrench,
  XCircle,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";
import type {
  ExecutionMode,
  ModelBenchmarkReport,
  ModelDiscoveryReport,
  PlaygroundRunRecord,
  PlaygroundToolDefinition,
  ProviderKind,
  QueueSnapshot,
} from "../types/civitas";

const PRESETS: {
  id: string;
  label: string;
  mode: ExecutionMode;
  objective: string;
  preferredTool?: string;
  input: Record<string, unknown>;
}[] = [
  {
    id: "csv",
    label: "CSV Attendance Audit",
    mode: "hybrid",
    preferredTool: "csv_inspect",
    objective:
      "Inspect the fictional attendance CSV rows for missing values, duplicate rows, and average attendance rate.",
    input: {
      rows: [
        { campus: "Willow High", day: "Mon", attendance_pct: 94.2 },
        { campus: "Willow High", day: "Tue", attendance_pct: "" },
        { campus: "Oakridge Middle", day: "Mon", attendance_pct: 82.5 },
        { campus: "Oakridge Middle", day: "Mon", attendance_pct: 82.5 },
      ],
    },
  },
  {
    id: "route",
    label: "Closed Bridge Route",
    mode: "hybrid",
    preferredTool: "route_compute",
    objective:
      "Compute the shortest open route from Depot to School when Riverside Bridge is closed, checking the 08:25 cutoff (505 minutes).",
    input: {
      start: "Depot",
      goal: "School",
      closed_edges: ["Riverside Bridge"],
      departure_minute: 480,
      cutoff_minute: 505,
    },
  },
  {
    id: "verify",
    label: "Verify Claimed Sum",
    mode: "computational",
    preferredTool: "evidence_verify",
    objective: "Independently verify whether the claimed bus seat total of 120 matches the fictional fleet rows.",
    input: {
      rows: [
        { bus: "B-1", seats: 42 },
        { bus: "B-2", seats: 38 },
        { bus: "B-3", seats: 30 },
      ],
      column: "seats",
      operation: "sum",
      claimed_value: 120,
    },
  },
  {
    id: "abstain",
    label: "Missing Evidence Abstention",
    mode: "hybrid",
    objective:
      "Determine whether Riverside Bridge is legally authorized for school buses today based on the supplied empty evidence object. Abstain if evidence is missing.",
    input: {
      bridge_status_records: [],
      municipal_permits: [],
    },
  },
];

function formatBytes(bytes: number | null): string {
  if (bytes === null || bytes === undefined) return "n/a";
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  return `${bytes} B`;
}

function statusBadgeClass(status: string): string {
  switch (status) {
    case "completed":
    case "ok":
    case "executed":
      return "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]";
    case "abstained":
      return "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]";
    case "permission_denied":
    case "denied":
      return "border-[#FDBA74] bg-[#FFF7ED] text-[#9A3412]";
    case "timed_out":
    case "cancelled":
    case "partial":
      return "border-[#FED7AA] bg-[#FFFBEB] text-[#B45309]";
    default:
      return "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]";
  }
}

export function CivitasPlaygroundView() {
  const { activeWorkspaceId, agents } = useCivitasStore();
  const [discovery, setDiscovery] = useState<ModelDiscoveryReport | null>(null);
  const [tools, setTools] = useState<PlaygroundToolDefinition[]>([]);
  const [queues, setQueues] = useState<Record<string, QueueSnapshot>>({});
  const [history, setHistory] = useState<PlaygroundRunRecord[]>([]);
  const [selectedRun, setSelectedRun] = useState<PlaygroundRunRecord | null>(
    null,
  );
  const [benchmark, setBenchmark] = useState<ModelBenchmarkReport | null>(null);
  const [benchBusy, setBenchBusy] = useState(false);
  const [runBusy, setRunBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [selectedAgentId, setSelectedAgentId] = useState<string>("");
  const [mode, setMode] = useState<ExecutionMode>("hybrid");
  const [provider, setProvider] = useState<ProviderKind>("ollama");
  const [model, setModel] = useState<string>("");
  const [objective, setObjective] = useState(PRESETS[0].objective);
  const [inputJson, setInputJson] = useState(
    JSON.stringify(PRESETS[0].input, null, 2),
  );
  const [allowedTools, setAllowedTools] = useState<string[]>([]);
  const [preferredTool, setPreferredTool] = useState<string>("");
  const [maxTurns, setMaxTurns] = useState(4);
  const [maxRetries, setMaxRetries] = useState(1);
  const [timeoutSec, setTimeoutSec] = useState(60);
  const [injectFault, setInjectFault] = useState<
    "none" | "malformed_json" | "timeout" | "unavailable"
  >("none");

  const loadAll = useCallback(async () => {
    try {
      const [disc, toolList, qSnap, runs] = await Promise.all([
        civitasApi.discoverModels(3),
        civitasApi.listPlaygroundTools(),
        civitasApi.getRuntimeQueues(),
        civitasApi.listPlaygroundRuns(activeWorkspaceId),
      ]);
      setDiscovery(disc);
      setTools(toolList);
      setQueues(qSnap);
      setHistory(runs);
      if (disc.models.length > 0 && !model) {
        setModel(disc.models[0].name);
      }
      if (allowedTools.length === 0 && toolList.length > 0) {
        setAllowedTools(toolList.map((t) => t.id));
      }
      if (runs.length > 0 && !selectedRun) {
        setSelectedRun(runs[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [activeWorkspaceId, allowedTools.length, model, selectedRun]);

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeWorkspaceId]);

  function applyPreset(presetId: string) {
    const p = PRESETS.find((x) => x.id === presetId);
    if (!p) return;
    setMode(p.mode);
    if (p.mode === "computational") {
      setProvider("keyless");
    } else if (provider === "keyless") {
      setProvider("ollama");
    }
    setObjective(p.objective);
    setPreferredTool(p.preferredTool ?? "");
    setInputJson(JSON.stringify(p.input, null, 2));
    setInjectFault("none");
  }

  function toggleTool(id: string) {
    setAllowedTools((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }

  async function handleBenchmark() {
    if (!model) {
      setError("Select an Ollama model before running a benchmark.");
      return;
    }
    setError(null);
    setBenchBusy(true);
    try {
      const report = await civitasApi.benchmarkModel(model, 90);
      setBenchmark(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBenchBusy(false);
    }
  }

  async function handleRun() {
    setError(null);
    let parsedInput: Record<string, unknown> = {};
    try {
      const raw = JSON.parse(inputJson || "{}");
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
        throw new Error("Fictional input must be a JSON object.");
      }
      parsedInput = raw as Record<string, unknown>;
    } catch (err) {
      setError(
        `Invalid fictional input JSON: ${err instanceof Error ? err.message : String(err)}`,
      );
      return;
    }

    setRunBusy(true);
    try {
      const rec = await civitasApi.runPlayground({
        workspace_id: activeWorkspaceId,
        agent_id: selectedAgentId || null,
        execution_mode: mode,
        provider: mode === "computational" ? "keyless" : provider,
        model: mode === "computational" ? null : model || null,
        objective,
        fictional_input: parsedInput,
        allowed_tools: allowedTools,
        preferred_tool: preferredTool || null,
        max_turns: maxTurns,
        max_retries: maxRetries,
        timeout_seconds: timeoutSec,
        inject_fault: injectFault,
      });
      setSelectedRun(rec);
      const [runs, qSnap] = await Promise.all([
        civitasApi.listPlaygroundRuns(activeWorkspaceId),
        civitasApi.getRuntimeQueues(),
      ]);
      setHistory(runs);
      setQueues(qSnap);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunBusy(false);
    }
  }

  async function handleReplay(runId: string) {
    setError(null);
    try {
      const replayed = await civitasApi.replayPlaygroundRun(runId);
      setSelectedRun(replayed);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="flex min-h-0 flex-1 overflow-y-auto bg-[#F8FAFC] p-5">
      <div className="mx-auto w-full max-w-7xl space-y-5">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-[#0F172A]">
              AI Runtime Playground &amp; Model Benchmark
            </h1>
            <p className="text-xs text-[#64748B]">
              Execute genuine cognitive, computational (keyless offline), and
              hybrid objectives with permission-gated local tools, real usage
              telemetry, and read-only replay. No silent recorded fallbacks.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadAll()}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Discovery
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
            {error}
          </div>
        )}

        {/* Model Discovery & Optional Server-Side Providers */}
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
                <Cpu className="h-4 w-4 text-[#1D4ED8]" />
                Local Ollama Models
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                    discovery?.ollama_available
                      ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                      : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
                  }`}
                >
                  {discovery?.ollama_available ? "online" : "offline"}
                </span>
              </div>
              <button
                type="button"
                disabled={benchBusy || !discovery?.ollama_available || !model}
                onClick={() => void handleBenchmark()}
                className="inline-flex items-center gap-1.5 rounded-md bg-[#0F766E] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
              >
                <Activity className="h-3 w-3" />
                {benchBusy ? "Benchmarking..." : "Benchmark Selected Model"}
              </button>
            </div>
            {discovery?.ollama_error && (
              <div className="mt-2 rounded border border-[#FECACA] bg-[#FEF2F2] px-2 py-1 text-[11px] text-[#991B1B]">
                {discovery.ollama_error}
              </div>
            )}
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {(discovery?.models ?? []).map((m) => (
                <button
                  key={m.name}
                  type="button"
                  onClick={() => setModel(m.name)}
                  className={`rounded-lg border p-2.5 text-left transition-colors ${
                    model === m.name
                      ? "border-[#1D4ED8] bg-[#EFF6FF]"
                      : "border-[#E2E8F0] bg-[#F8FAFC] hover:bg-white"
                  }`}
                >
                  <div className="truncate font-mono text-[11px] font-semibold text-[#0F172A]">
                    {m.name}
                  </div>
                  <div className="mt-0.5 text-[10px] text-[#64748B]">
                    {m.parameter_size ?? "?"} · {m.quantization ?? "?"} ·{" "}
                    {formatBytes(m.size_bytes)}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {m.capabilities.map((c) => (
                      <span
                        key={c}
                        className="rounded border border-[#CBD5E1] bg-white px-1 py-0.2 font-mono text-[9px] text-[#475569]"
                      >
                        {c}
                      </span>
                    ))}
                  </div>
                </button>
              ))}
            </div>

            {benchmark && (
              <div className="mt-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-[11px]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-[#0F172A]">
                    Benchmark: <span className="font-mono">{benchmark.model}</span>
                  </span>
                  <span
                    className={`rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase ${statusBadgeClass(benchmark.status)}`}
                  >
                    {benchmark.status}
                  </span>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <div>
                    <div className="text-[10px] text-[#64748B]">Load / Cold / Warm</div>
                    <div className="font-mono font-semibold text-[#0F172A]">
                      {benchmark.load_time_ms ?? "n/a"} / {benchmark.cold_latency_ms ?? "n/a"} /{" "}
                      {benchmark.warm_latency_ms ?? "n/a"} ms
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[#64748B]">VRAM / Total</div>
                    <div className="font-mono font-semibold text-[#0F172A]">
                      {formatBytes(benchmark.memory_bytes_vram)} /{" "}
                      {formatBytes(benchmark.memory_bytes_total)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[#64748B]">Structured JSON</div>
                    <div className="font-mono font-semibold text-[#0F172A]">
                      {benchmark.structured_output.passed}/{benchmark.structured_output.total}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[#64748B]">Tool Choice / 2x Conc.</div>
                    <div className="font-mono font-semibold text-[#0F172A]">
                      {benchmark.tool_choice.passed}/{benchmark.tool_choice.total} ·{" "}
                      {benchmark.concurrency.succeeded}/{benchmark.concurrency.concurrent_requests}
                    </div>
                  </div>
                </div>
                {benchmark.failures.length > 0 && (
                  <ul className="mt-2 list-disc space-y-0.5 pl-4 text-[#991B1B]">
                    {benchmark.failures.map((f, idx) => (
                      <li key={idx}>{f}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>

          {/* Optional Server-Side Providers & Bounded Queues */}
          <div className="space-y-4">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
              <div className="text-xs font-semibold text-[#0F172A]">
                Server-Side Providers
              </div>
              <div className="mt-2 space-y-1.5">
                {(discovery?.optional_providers ?? []).map((p) => (
                  <div
                    key={p.provider}
                    className="flex items-center justify-between rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-[11px]"
                  >
                    <div>
                      <div className="font-semibold text-[#0F172A]">{p.provider}</div>
                      <div className="text-[10px] text-[#64748B]">{p.default_model}</div>
                    </div>
                    <span
                      className={`rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase ${
                        p.configured
                          ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                          : "border-[#E2E8F0] bg-white text-[#64748B]"
                      }`}
                    >
                      {p.configured ? "configured" : "not set"}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
              <div className="text-xs font-semibold text-[#0F172A]">
                Bounded Runtime Queues
              </div>
              <div className="mt-2 space-y-1.5">
                {Object.values(queues).map((q) => (
                  <div
                    key={q.queue_name}
                    className="flex items-center justify-between rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 font-mono text-[10px]"
                  >
                    <span className="font-semibold text-[#0F172A]">{q.queue_name}</span>
                    <span className="text-[#475569]">
                      active {q.active}/{q.max_concurrent} · max {q.max_size} · done{" "}
                      {q.total_completed}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Runner + Trace Inspector */}
        <div className="grid gap-4 lg:grid-cols-12">
          {/* Left: Form */}
          <div className="space-y-3 rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs lg:col-span-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Objective Playground
              </h2>
              <div className="flex flex-wrap gap-1">
                {PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => applyPreset(p.id)}
                    className="rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-0.5 text-[10px] font-medium text-[#334155] hover:bg-white"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <label className="space-y-1">
                <span className="font-medium text-[#334155]">Execution Mode</span>
                <select
                  value={mode}
                  onChange={(e) => {
                    const next = e.target.value as ExecutionMode;
                    setMode(next);
                    if (next === "computational") setProvider("keyless");
                    else if (provider === "keyless") setProvider("ollama");
                  }}
                  className="w-full rounded border border-[#CBD5E1] bg-white px-2 py-1.5"
                >
                  <option value="hybrid">hybrid (model + local tool)</option>
                  <option value="computational">computational (keyless offline)</option>
                  <option value="cognitive">cognitive (model only)</option>
                </select>
              </label>

              <label className="space-y-1">
                <span className="font-medium text-[#334155]">Provider</span>
                <select
                  value={mode === "computational" ? "keyless" : provider}
                  disabled={mode === "computational"}
                  onChange={(e) => setProvider(e.target.value as ProviderKind)}
                  className="w-full rounded border border-[#CBD5E1] bg-white px-2 py-1.5 disabled:bg-[#F1F5F9]"
                >
                  <option value="ollama">ollama (local)</option>
                  <option value="keyless">keyless (offline)</option>
                  <option value="openai">openai (server env)</option>
                  <option value="gemini">gemini (server env)</option>
                  <option value="openai_compatible">openai_compatible (server env)</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <label className="space-y-1">
                <span className="font-medium text-[#334155]">Agent (optional)</span>
                <select
                  value={selectedAgentId}
                  onChange={(e) => setSelectedAgentId(e.target.value)}
                  className="w-full rounded border border-[#CBD5E1] bg-white px-2 py-1.5"
                >
                  <option value="">No bound agent (use allowlist below)</option>
                  {agents.map((a) => (
                    <option key={a.agent_id} value={a.agent_id}>
                      @{a.handle} ({a.approved_tools.length} tools)
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="font-medium text-[#334155]">Fault Injection (test)</span>
                <select
                  value={injectFault}
                  onChange={(e) =>
                    setInjectFault(
                      e.target.value as
                        | "none"
                        | "malformed_json"
                        | "timeout"
                        | "unavailable",
                    )
                  }
                  className="w-full rounded border border-[#CBD5E1] bg-white px-2 py-1.5"
                >
                  <option value="none">none (genuine execution)</option>
                  <option value="malformed_json">malformed_json</option>
                  <option value="timeout">timeout</option>
                  <option value="unavailable">unavailable</option>
                </select>
              </label>
            </div>

            <label className="block space-y-1 text-xs">
              <span className="font-medium text-[#334155]">Objective</span>
              <textarea
                rows={2}
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                className="w-full rounded border border-[#CBD5E1] bg-white px-2 py-1.5 text-xs"
              />
            </label>

            <label className="block space-y-1 text-xs">
              <span className="font-medium text-[#334155]">
                Fictional Input (JSON)
              </span>
              <textarea
                rows={6}
                value={inputJson}
                onChange={(e) => setInputJson(e.target.value)}
                className="w-full rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1.5 font-mono text-[11px]"
              />
            </label>

            <div className="space-y-1.5 text-xs">
              <span className="font-medium text-[#334155]">
                Permitted Local Tools
              </span>
              <div className="grid grid-cols-2 gap-1.5">
                {tools.map((t) => (
                  <label
                    key={t.id}
                    className="flex cursor-pointer items-center gap-1.5 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1 text-[11px]"
                  >
                    <input
                      type="checkbox"
                      checked={allowedTools.includes(t.id)}
                      onChange={() => toggleTool(t.id)}
                    />
                    <span className="truncate font-mono">{t.id}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 text-[11px]">
              <label className="space-y-0.5">
                <span className="text-[#64748B]">Max Turns</span>
                <input
                  type="number"
                  min={1}
                  max={8}
                  value={maxTurns}
                  onChange={(e) => setMaxTurns(Number(e.target.value) || 4)}
                  className="w-full rounded border border-[#CBD5E1] px-2 py-1"
                />
              </label>
              <label className="space-y-0.5">
                <span className="text-[#64748B]">Max Retries</span>
                <input
                  type="number"
                  min={0}
                  max={3}
                  value={maxRetries}
                  onChange={(e) => setMaxRetries(Number(e.target.value) || 0)}
                  className="w-full rounded border border-[#CBD5E1] px-2 py-1"
                />
              </label>
              <label className="space-y-0.5">
                <span className="text-[#64748B]">Timeout (s)</span>
                <input
                  type="number"
                  min={1}
                  max={180}
                  value={timeoutSec}
                  onChange={(e) => setTimeoutSec(Number(e.target.value) || 60)}
                  className="w-full rounded border border-[#CBD5E1] px-2 py-1"
                />
              </label>
            </div>

            <button
              type="button"
              disabled={runBusy}
              onClick={() => void handleRun()}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-md bg-[#1D4ED8] px-3 py-2 text-xs font-semibold text-white hover:bg-[#1E40AF] disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              {runBusy ? "Executing..." : "Run Playground Objective"}
            </button>
          </div>

          {/* Right: Execution Receipt Inspector + History */}
          <div className="space-y-4 lg:col-span-7">
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
              {!selectedRun ? (
                <div className="py-10 text-center text-xs text-[#64748B]">
                  Run an objective (or pick a persisted run below) to inspect the
                  actual model, decisions, tool receipts, timing, and measured
                  usage.
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-[#0F172A]">
                        {selectedRun.run_id}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${statusBadgeClass(selectedRun.status)}`}
                      >
                        {selectedRun.status}
                      </span>
                      {selectedRun.is_replay && (
                        <span className="rounded border border-[#BFDBFE] bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#1D4ED8]">
                          READ-ONLY REPLAY
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-[10px] text-[#64748B]">
                      recorded_fallback_used={String(selectedRun.recorded_fallback_used)}
                    </span>
                  </div>

                  {/* Telemetry strip */}
                  <div className="grid grid-cols-2 gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-[11px] sm:grid-cols-4">
                    <div>
                      <div className="text-[10px] text-[#64748B]">Actual Model</div>
                      <div className="truncate font-mono font-semibold text-[#0F172A]">
                        {selectedRun.actual_model ?? "none"}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-[#64748B]">Mode / Provider</div>
                      <div className="font-mono font-semibold text-[#0F172A]">
                        {selectedRun.execution_mode} / {selectedRun.provider}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-[#64748B]">Timing (total/inf/tool)</div>
                      <div className="font-mono font-semibold text-[#0F172A]">
                        {selectedRun.timing.total_ms} / {selectedRun.timing.inference_ms} /{" "}
                        {selectedRun.timing.tool_ms} ms
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-[#64748B]">
                        Usage ({selectedRun.usage.measured ? "measured" : "none"})
                      </div>
                      <div className="font-mono font-semibold text-[#0F172A]">
                        {selectedRun.usage.total_tokens ?? "n/a"} tok
                      </div>
                    </div>
                  </div>

                  {/* Outcome */}
                  {selectedRun.final_answer && (
                    <div className="rounded-lg border border-[#BBF7D0] bg-[#F0FDF4] p-3 text-xs text-[#14532D]">
                      <div className="flex items-center gap-1.5 font-semibold">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Final Result
                      </div>
                      <p className="mt-1 whitespace-pre-wrap">{selectedRun.final_answer}</p>
                    </div>
                  )}
                  {selectedRun.abstention_reason && (
                    <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-3 text-xs text-[#92400E]">
                      <div className="flex items-center gap-1.5 font-semibold">
                        <ShieldAlert className="h-3.5 w-3.5" />
                        Explicit Abstention
                      </div>
                      <p className="mt-1">{selectedRun.abstention_reason}</p>
                    </div>
                  )}
                  {selectedRun.error && (
                    <div className="rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#991B1B]">
                      <div className="flex items-center gap-1.5 font-semibold">
                        <XCircle className="h-3.5 w-3.5" />
                        Error ({selectedRun.error_code ?? "runtime_error"})
                      </div>
                      <p className="mt-1">{selectedRun.error}</p>
                    </div>
                  )}

                  {/* Tool Receipts */}
                  {selectedRun.tool_receipts.length > 0 && (
                    <div className="space-y-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                        <Wrench className="h-3.5 w-3.5 text-[#0F766E]" />
                        Tool Receipts ({selectedRun.tool_receipts.length})
                      </div>
                      {selectedRun.tool_receipts.map((r) => (
                        <div
                          key={r.call_id}
                          className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-[11px]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-semibold text-[#0F172A]">
                              {r.tool_name} ({r.latency_ms} ms)
                            </span>
                            <span
                              className={`rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase ${statusBadgeClass(r.status)}`}
                            >
                              {r.status}
                            </span>
                          </div>
                          <div className="mt-1 text-[#475569]">{r.decision_reason}</div>
                          {r.result && (
                            <pre className="mt-1.5 max-h-40 overflow-auto rounded border border-[#E2E8F0] bg-white p-2 font-mono text-[10px]">
                              {JSON.stringify(r.result, null, 2)}
                            </pre>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Turns */}
                  <div className="space-y-1.5">
                    <div className="text-xs font-semibold text-[#0F172A]">
                      Turns ({selectedRun.bounds.turns_used}/{selectedRun.bounds.max_turns}, retries{" "}
                      {selectedRun.bounds.retries_used}/{selectedRun.bounds.max_retries})
                    </div>
                    {selectedRun.turns.map((t) => (
                      <div
                        key={`${selectedRun.run_id}-t-${t.turn_index}`}
                        className="rounded-lg border border-[#E2E8F0] bg-white p-2.5 text-[11px]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-[#0F172A]">
                            Turn {t.turn_index} · {t.phase} [{t.context_scope}]
                          </span>
                          <span className="font-mono text-[10px] text-[#64748B]">
                            {t.latency_ms} ms · {t.status}
                          </span>
                        </div>
                        <div className="mt-1 text-[#334155]">{t.decision_summary}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Persisted History with Read-Only Replay */}
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                <History className="h-3.5 w-3.5 text-[#1D4ED8]" />
                Persisted Runs (Read-Only Replay)
              </div>
              <div className="mt-2 space-y-1.5">
                {history.length === 0 ? (
                  <div className="text-[11px] text-[#64748B]">
                    No persisted playground runs in this workspace yet.
                  </div>
                ) : (
                  history.slice(0, 8).map((r) => (
                    <div
                      key={r.run_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-[11px]"
                    >
                      <div className="min-w-0">
                        <span className="font-mono font-semibold text-[#0F172A]">
                          {r.run_id}
                        </span>{" "}
                        <span className="text-[#64748B]">
                          · {r.execution_mode} · {r.actual_model ?? r.provider}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase ${statusBadgeClass(r.status)}`}
                        >
                          {r.status}
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleReplay(r.run_id)}
                          className="rounded border border-[#CBD5E1] bg-white px-2 py-0.5 text-[10px] font-medium text-[#1D4ED8] hover:bg-[#EFF6FF]"
                        >
                          Replay (Read-Only)
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
