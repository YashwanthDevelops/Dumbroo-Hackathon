import { useState } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  Download,
  RefreshCw,
  Server,
  TriangleAlert,
} from "lucide-react";
import { civitasApi } from "../api/civitasClient";
import { useCivitasStore } from "../store/useCivitasStore";

export function CivitasDiagnosticsView() {
  const { diagnostics, refreshDiagnostics, activeWorkspaceId } =
    useCivitasStore();
  const [exportStatus, setExportStatus] = useState<string | null>(null);

  async function handleExport() {
    setExportStatus(null);
    try {
      const data = await civitasApi.exportWorkspace(activeWorkspaceId);
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `civitas-${activeWorkspaceId}-export.json`;
      a.click();
      URL.revokeObjectURL(url);
      setExportStatus(
        `Exported ${data.agents.length} agent(s) with secrets_redacted=${String(data.secrets_redacted)}.`,
      );
    } catch (err) {
      setExportStatus(
        `Export failed: ${err instanceof Error ? err.message : String(err)}`,
      );
    }
  }

  return (
    <div className="flex min-h-0 flex-1 overflow-y-auto bg-[#F8FAFC] p-6">
      <div className="mx-auto w-full max-w-5xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-[#0F172A]">
              System Diagnostics & Runtime Health
            </h1>
            <p className="text-xs text-[#64748B]">
              Live dependency, SQLite storage, loopback connectivity, model
              provider, and queue telemetry. No secrets are ever exposed.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void handleExport()}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
            >
              <Download className="h-3.5 w-3.5" />
              Export Workspace (Redacted)
            </button>
            <button
              type="button"
              onClick={() => void refreshDiagnostics()}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#1D4ED8] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#1E40AF]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Re-run Diagnostics
            </button>
          </div>
        </div>

        {exportStatus && (
          <div className="rounded-lg border border-[#BBF7D0] bg-[#F0FDF4] px-3 py-2 text-xs text-[#166534]">
            {exportStatus}
          </div>
        )}

        {!diagnostics ? (
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 text-xs text-[#64748B]">
            Loading diagnostics...
          </div>
        ) : (
          <>
            {/* Summary row */}
            <div className="grid gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
                  <Activity className="h-4 w-4 text-[#0F766E]" />
                  Overall Status
                </div>
                <div className="mt-2 text-lg font-semibold uppercase text-[#0F766E]">
                  {diagnostics.status}
                </div>
                <div className="mt-1 text-[11px] text-[#64748B]">
                  Python {diagnostics.python_version} · Checked{" "}
                  {diagnostics.checked_at}
                </div>
              </div>

              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
                  <Database className="h-4 w-4 text-[#1D4ED8]" />
                  Storage Health
                </div>
                <div className="mt-2 text-xs font-medium text-[#0F172A]">
                  {diagnostics.storage.summary}
                </div>
                <div className="mt-1 font-mono text-[11px] text-[#64748B]">
                  Workspaces:{" "}
                  {String(diagnostics.storage.detail?.workspaces_count ?? 0)} ·
                  Agents: {String(diagnostics.storage.detail?.agents_count ?? 0)}{" "}
                  · Nonces:{" "}
                  {String(diagnostics.storage.detail?.verified_nonces_count ?? 0)}
                </div>
              </div>

              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
                  <Server className="h-4 w-4 text-[#4338CA]" />
                  Runtime Queues & Auth Checks
                </div>
                <div className="mt-2 grid grid-cols-2 gap-1 text-[11px] text-[#334155]">
                  <span>
                    Active jobs:{" "}
                    <strong>
                      {String(diagnostics.runtime_queues.active_jobs ?? 0)}
                    </strong>
                  </span>
                  <span>
                    Queued:{" "}
                    <strong>
                      {String(diagnostics.runtime_queues.queued_jobs ?? 0)}
                    </strong>
                  </span>
                  <span>
                    Auth checks:{" "}
                    <strong>
                      {String(diagnostics.runtime_queues.auth_checks_total ?? 0)}
                    </strong>
                  </span>
                  <span>
                    Rejections:{" "}
                    <strong>
                      {String(
                        diagnostics.runtime_queues.auth_rejections_total ?? 0,
                      )}
                    </strong>
                  </span>
                </div>
              </div>
            </div>

            {/* Providers */}
            <section className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[#475569]">
                Model Providers
              </h2>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {diagnostics.providers.map((p) => (
                  <div
                    key={p.provider}
                    className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs font-semibold text-[#0F172A]">
                        {p.provider}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          p.status === "ready" || p.status === "configured"
                            ? "bg-[#DCFCE7] text-[#166534]"
                            : "bg-[#F1F5F9] text-[#475569]"
                        }`}
                      >
                        {p.status}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#475569]">{p.summary}</p>
                    {p.remediation && (
                      <p className="mt-1 text-[11px] text-[#64748B]">
                        {p.remediation}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </section>

            {/* Dependencies */}
            <section className="rounded-xl border border-[#E2E8F0] bg-white p-4 shadow-xs">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[#475569]">
                Dependencies & Connectivity
              </h2>
              <div className="mt-3 divide-y divide-[#F1F5F9]">
                {[...diagnostics.dependencies, diagnostics.connectivity].map(
                  (dep) => (
                    <div
                      key={dep.name}
                      className="flex items-center justify-between py-2 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        {dep.status === "ok" ? (
                          <CheckCircle2 className="h-4 w-4 text-[#16A34A]" />
                        ) : (
                          <TriangleAlert className="h-4 w-4 text-[#D97706]" />
                        )}
                        <span className="font-mono font-medium text-[#0F172A]">
                          {dep.name}
                        </span>
                        <span className="text-[#475569]">{dep.summary}</span>
                      </div>
                      <span className="font-mono text-[10px] uppercase text-[#64748B]">
                        {dep.status}
                      </span>
                    </div>
                  ),
                )}
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
