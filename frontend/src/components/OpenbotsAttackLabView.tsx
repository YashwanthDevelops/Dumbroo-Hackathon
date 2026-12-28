import { useState } from "react";
import { Play, ShieldAlert, ShieldCheck } from "lucide-react";
import { useCivitasStore } from "../store/useCivitasStore";
import { BotSprite } from "./BotSprite";

interface AttackSuiteResponse {
  overall_outcome: string;
  execution_mode_label: string;
  ordinary_workspace_unchanged: boolean;
  adversaries_isolated_from_cooperating: boolean;
  cases: {
    case_id: string;
    title: string;
    outcome: string;
    recovery: string;
    failed_checks: string[];
  }[];
}

export function OpenbotsAttackLabView() {
  const { activeWorkspaceId } = useCivitasStore();
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<AttackSuiteResponse | null>(null);

  const runSuite = async (scenario?: string) => {
    if (running) return;
    setRunning(true);
    setReport(null);
    setError(null);
    try {
      const res = await fetch("/api/civitas/missions/attack-proof/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ordinary_workspace_id: activeWorkspaceId,
          mode: scenario ?? "all_together",
        }),
      });
      if (!res.ok) {
        const text = await res.text();
        throw new Error(text || `Attack suite failed (${res.status})`);
      }
      const data = (await res.json()) as AttackSuiteResponse;
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setRunning(false);
    }
  };

  const cases = report?.cases ?? [];
  const defended = report?.overall_outcome === "defended";

  return (
    <div className="ob-canvas-grid flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-6 text-[var(--ob-ink)] sm:px-8">
      <div className="mx-auto w-full max-w-[820px] space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[11.5px] text-[var(--ob-mut)]">
              Isolated security sandbox · Ordinary missions remain unchanged
            </div>
            <h1 className="mt-1 text-[22px] font-semibold tracking-[-0.6px] text-[var(--ob-ink)]">
              Attack Lab
            </h1>
          </div>
          <button
            type="button"
            disabled={running}
            onClick={() => void runSuite()}
            className="inline-flex items-center gap-1.5 rounded-[7px] bg-[var(--ob-ink)] px-3.5 py-2 text-[12px] font-medium text-[var(--ob-paper)] hover:opacity-90 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            <span>{running ? "Running suite…" : "Run all 3 attacks + controls"}</span>
          </button>
        </div>

        {/* Individual attack triggers */}
        <div className="grid gap-2.5 sm:grid-cols-3">
          {[
            {
              id: "impersonation",
              name: "Impersonation",
              desc: "Forged handle / signature rejected; victim standing protected.",
            },
            {
              id: "fabricated_praise",
              name: "Same-owner alias & replay",
              desc: "Self-review and replayed receipts blocked by owner-diversity check.",
            },
            {
              id: "bad_work",
              name: "False completion",
              desc: "Fabricated output challenged by independent reviewer and penalized.",
            },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              disabled={running}
              onClick={() => void runSuite(item.id)}
              className="rounded-[10px] border border-[var(--ob-edge)] bg-[var(--ob-block)] p-3.5 text-left transition-colors hover:border-[var(--ob-accent)] disabled:opacity-50"
            >
              <div className="flex items-center gap-2">
                <BotSprite seed={item.id} size={20} colorOverride="#fc8985" state={running ? "working" : "idle"} />
                <strong className="text-[13px] text-[var(--ob-ink)]">
                  {item.name}
                </strong>
              </div>
              <p className="mt-1.5 text-[11.5px] leading-relaxed text-[var(--ob-mut)]">
                {item.desc}
              </p>
            </button>
          ))}
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-[9px] border border-[var(--ob-danger)]/50 bg-[var(--ob-danger)]/10 px-3.5 py-2.5 text-[12px] text-[var(--ob-ink)]"
          >
            {error}
          </div>
        )}

        {report && (
          <div className="space-y-3" data-attack-report="true">
            <div role="status" className={`flex items-center gap-2 rounded-[9px] border px-3.5 py-2.5 text-[12.5px] ${defended ? "border-[var(--ob-ok)]/40 text-[var(--ob-ok)]" : "border-[var(--ob-danger)] text-[var(--ob-danger)]"}`}>
              {defended ? <ShieldCheck size={16} /> : <ShieldAlert size={16} />}
              <strong>{defended ? "DEFENDED" : "FAILED"}</strong>
              <span>{report.execution_mode_label}</span>
            </div>
            <p className="text-xs text-[var(--ob-sub)]">
              {report.ordinary_workspace_unchanged ? "Workspace unchanged" : "Workspace changed"}
              {" / "}
              {report.adversaries_isolated_from_cooperating ? "Adversaries isolated" : "Isolation failed"}
            </p>

            {cases.length > 0 ? (
              <div className="space-y-2">
                {cases.map((c, idx) => (
                  <div
                    key={c.case_id ?? idx}
                    className="rounded-[10px] border border-[var(--ob-edge)] bg-[var(--ob-block)] p-3.5 text-[12px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <strong className="text-[var(--ob-ink)]">
                        {c.title}
                      </strong>
                      <span
                        className={
                          c.outcome === "defended"
                            ? "font-medium text-[var(--ob-ok)]"
                            : "font-medium text-[var(--ob-danger)]"
                        }
                      >
                        {c.outcome === "defended" ? "Defended" : "Failed"}
                      </span>
                    </div>
                    {c.outcome === "defended" ? (
                      <p className="mt-1 text-[var(--ob-sub)]">{c.recovery}</p>
                    ) : (
                      <p className="mt-1 text-[var(--ob-danger)]">{c.failed_checks.join(", ")}</p>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <pre className="max-h-72 overflow-auto rounded-[9px] border border-[var(--ob-edge)] bg-[var(--ob-well)] p-3 font-mono text-[11px] text-[var(--ob-sub)]">
                {JSON.stringify(report, null, 2)}
              </pre>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
