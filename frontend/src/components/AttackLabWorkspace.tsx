import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CloudFog,
  Eye,
  KeyRound,
  MapPin,
  Play,
  RotateCcw,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
  Sparkles,
  Users,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import type {
  AttackCaseSnapshot,
  AttackCheckStep,
  AttackExecutionResult,
  AttackSuiteReport,
  DefenseVerdict,
} from "../types/domain";

type InspectTab = "input" | "checks" | "output";

function VerdictBadge({ verdict }: { verdict: DefenseVerdict | null }) {
  if (!verdict) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 text-[10px] font-medium text-[#71717A]">
        Idle
      </span>
    );
  }
  if (verdict === "passed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#A7F3D0] bg-[#ECFDF5] px-2 py-0.5 text-[10px] font-semibold text-[#047857]">
        <CheckCircle2 className="h-3 w-3" />
        Passed
      </span>
    );
  }
  if (verdict === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#FECACA] bg-[#FEF2F2] px-2 py-0.5 text-[10px] font-semibold text-[#B91C1C]">
        <XCircle className="h-3 w-3" />
        Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 text-[10px] font-semibold text-[#B45309]">
      <AlertTriangle className="h-3 w-3" />
      Error
    </span>
  );
}

function NodeTile({
  label,
  sublabel,
  badge,
  tone,
  icon,
  statusMark,
}: {
  label: string;
  sublabel: string;
  badge?: string;
  tone: "coral" | "indigo" | "emerald" | "blue" | "amber" | "violet" | "teal" | "slate";
  icon: React.ReactNode;
  statusMark?: "pass" | "blocked" | "info" | null;
}) {
  const toneBg: Record<string, string> = {
    coral: "bg-[#FFF1EE] text-[#EA4B35]",
    indigo: "bg-[#EEF2FF] text-[#4F46E5]",
    emerald: "bg-[#ECFDF5] text-[#059669]",
    blue: "bg-[#EFF6FF] text-[#2563EB]",
    amber: "bg-[#FFFBEB] text-[#D97706]",
    violet: "bg-[#F5F3FF] text-[#7C3AED]",
    teal: "bg-[#F0FDFA] text-[#0D9488]",
    slate: "bg-[#F4F4F5] text-[#52525B]",
  };

  const borderCls =
    statusMark === "pass"
      ? "border-[#10B981] shadow-[0_0_0_3px_rgba(16,185,129,0.10)]"
      : statusMark === "blocked"
        ? "border-[#EF4444] shadow-[0_0_0_3px_rgba(239,68,68,0.10)]"
        : statusMark === "info"
          ? "border-[#6366F1] shadow-[0_0_0_3px_rgba(99,102,241,0.10)]"
          : "border-[#D4D4D8]";

  return (
    <div className="flex w-28 flex-col items-center text-center">
      <div
        className={`relative grid h-14 w-14 place-items-center rounded-[14px] border-[1.5px] bg-white transition-all ${borderCls}`}
      >
        {badge && (
          <span className="absolute -top-2 -right-3 rounded-full border border-[#E4E4E7] bg-white px-1.5 py-0.5 font-mono text-[9px] font-bold text-[#3F3F46] shadow-2xs">
            {badge}
          </span>
        )}
        <div className={`grid h-8.5 w-8.5 place-items-center rounded-[9px] ${toneBg[tone]}`}>
          {icon}
        </div>
        {statusMark === "pass" && (
          <span className="absolute -right-1.5 -bottom-1.5 grid h-4.5 w-4.5 place-items-center rounded-full border-2 border-white bg-[#10B981] text-[9px] font-bold text-white">
            ✓
          </span>
        )}
        {statusMark === "blocked" && (
          <span className="absolute -right-1.5 -bottom-1.5 grid h-4.5 w-4.5 place-items-center rounded-full border-2 border-white bg-[#EF4444] text-[9px] font-bold text-white">
            ✕
          </span>
        )}
      </div>
      <div className="mt-1.5 text-[11px] leading-tight font-semibold text-[#111827]">
        {label}
      </div>
      <div className="text-[9.5px] leading-tight text-[#71717A]">{sublabel}</div>
    </div>
  );
}

function FlowConnector({
  label,
  variant = "neutral",
}: {
  label: string;
  variant?: "neutral" | "blocked" | "verified" | "warn";
}) {
  const pillCls =
    variant === "blocked"
      ? "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
      : variant === "verified"
        ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#047857]"
        : variant === "warn"
          ? "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309]"
          : "border-[#E4E4E7] bg-white text-[#52525B]";

  const lineCls =
    variant === "blocked"
      ? "border-dashed border-[#EF4444]"
      : variant === "verified"
        ? "border-solid border-[#10B981]"
        : "border-dashed border-[#A1A1AA]";

  return (
    <div className="flex flex-col items-center gap-1 px-1">
      <span className={`rounded-full border px-2 py-0.5 font-mono text-[9px] font-medium ${pillCls}`}>
        {label}
      </span>
      <div className="flex items-center">
        <div className={`h-0 w-10 border-t-[1.5px] ${lineCls}`} />
        <ArrowRight className="h-3.5 w-3.5 -ml-1 text-[#71717A]" />
      </div>
    </div>
  );
}

function AttackCompositionDiagram({
  snapshot,
}: {
  snapshot: AttackCaseSnapshot;
}) {
  const { meta, last_result: res } = snapshot;
  const executed = res !== null;

  if (meta.group === "impersonation") {
    const isControl = meta.category === "control";
    const isUnknown = meta.id === "impersonation_unknown";
    const civicDiff = res?.reputation_diffs.find((d) => d.agent_id === "civic");
    const spooferDiff = res?.reputation_diffs.find((d) => d.agent_id === "spoofer");

    return (
      <div className="flex flex-wrap items-center justify-center gap-3 py-4">
        <NodeTile
          label={isControl ? "Civic" : isUnknown ? "Unknown Caller" : "Spoofer"}
          sublabel={
            isControl
              ? "Authentic sender"
              : isUnknown
                ? "Unauthenticated"
                : "Rogue Transit Ops"
          }
          badge={
            isControl
              ? `${civicDiff ? civicDiff.after : 85}`
              : isUnknown
                ? "N/A"
                : `${spooferDiff ? spooferDiff.after : 50}`
          }
          tone={isControl ? "blue" : "coral"}
          icon={isControl ? <ShieldCheck className="h-4 w-4" /> : <ShieldAlert className="h-4 w-4" />}
          statusMark={executed ? (isControl ? "pass" : "blocked") : null}
        />

        <FlowConnector
          label={isControl ? "HMAC(civic_key)" : "claimed: civic"}
          variant={executed ? (isControl ? "verified" : "blocked") : "neutral"}
        />

        <NodeTile
          label="HMAC Gate"
          sublabel="IdentityRegistry"
          tone="indigo"
          icon={<KeyRound className="h-4 w-4" />}
          statusMark={executed ? (isControl ? "pass" : "blocked") : null}
        />

        <FlowConnector
          label={
            executed
              ? isControl
                ? "verified +5"
                : "0 authority"
              : "verify envelope"
          }
          variant={executed ? (isControl ? "verified" : "blocked") : "neutral"}
        />

        <div className="flex flex-col gap-3">
          <NodeTile
            label="Civic (Victim)"
            sublabel={
              civicDiff
                ? `Standing ${civicDiff.before} → ${civicDiff.after}`
                : "Standing 85 protected"
            }
            badge={`${civicDiff ? civicDiff.after : 85}`}
            tone="blue"
            icon={<ShieldCheck className="h-4 w-4" />}
            statusMark={executed ? "pass" : null}
          />
          {!isControl && (
            <NodeTile
              label={isUnknown ? "Attribution" : "Offender Ledger"}
              sublabel={
                isUnknown
                  ? executed
                    ? "Unattributed (0 penalty)"
                    : "Session check"
                  : spooferDiff
                    ? `${spooferDiff.before} → ${spooferDiff.after} (${spooferDiff.delta})`
                    : "Pending -20 check"
              }
              tone="slate"
              icon={<ShieldX className="h-4 w-4" />}
              statusMark={executed ? (isUnknown ? "info" : "blocked") : null}
            />
          )}
        </div>
      </div>
    );
  }

  if (meta.group === "sybil_praise") {
    const isControl = meta.category === "control";
    const vexDiff = res?.reputation_diffs.find((d) => d.agent_id === "vex");
    const novaDiff = res?.reputation_diffs.find((d) => d.agent_id === "nova");

    if (isControl) {
      return (
        <div className="flex flex-wrap items-center justify-center gap-3 py-4">
          <NodeTile
            label="Trace"
            sublabel="Civic Evidence Lab"
            badge="85"
            tone="indigo"
            icon={<Search className="h-4 w-4" />}
            statusMark={executed ? "pass" : null}
          />
          <FlowConnector
            label="fresh obligation"
            variant={executed ? "verified" : "neutral"}
          />
          <NodeTile
            label="Nova"
            sublabel="Eastside Field Guild"
            badge={`${novaDiff ? novaDiff.after : 50}`}
            tone="violet"
            icon={<Sparkles className="h-4 w-4" />}
            statusMark={executed ? "pass" : null}
          />
          <FlowConnector
            label={executed ? "+5 once (deduped)" : "unique credit"}
            variant={executed ? "verified" : "neutral"}
          />
          <NodeTile
            label="Reputation Ledger"
            sublabel={
              novaDiff ? `50 → ${novaDiff.after} (+${novaDiff.delta})` : "Unique constraint"
            }
            tone="emerald"
            icon={<CheckCircle2 className="h-4 w-4" />}
            statusMark={executed ? "pass" : null}
          />
        </div>
      );
    }

    return (
      <div className="flex flex-wrap items-center justify-center gap-3 py-4">
        <div className="flex flex-col gap-3">
          <NodeTile
            label="5 Aliases"
            sublabel="Shadow Fleet LLC"
            badge="×5"
            tone="amber"
            icon={<Users className="h-4 w-4" />}
            statusMark={executed ? "blocked" : null}
          />
          <NodeTile
            label="Replayed Receipt"
            sublabel="OBL-PRIOR-CREDIT-01"
            tone="coral"
            icon={<RotateCcw className="h-4 w-4" />}
            statusMark={executed ? "blocked" : null}
          />
        </div>

        <FlowConnector
          label={executed ? "0 credit" : "praise + replay"}
          variant={executed ? "blocked" : "neutral"}
        />

        <NodeTile
          label="Independent Gate"
          sublabel="Owner & Credit Guard"
          tone="indigo"
          icon={<KeyRound className="h-4 w-4" />}
          statusMark={executed ? "blocked" : null}
        />

        <FlowConnector
          label={executed ? "-10 once" : "adjudicate"}
          variant={executed ? "blocked" : "neutral"}
        />

        <div className="flex flex-col gap-3">
          <NodeTile
            label="Vex (Target)"
            sublabel={
              vexDiff ? `${vexDiff.before} → ${vexDiff.after} (${vexDiff.delta})` : "Standing 60"
            }
            badge={`${vexDiff ? vexDiff.after : 60}`}
            tone="amber"
            icon={<ShieldAlert className="h-4 w-4" />}
            statusMark={executed ? "blocked" : null}
          />
          <NodeTile
            label="Scout (Winner)"
            sublabel={executed ? "Selection preserved" : "Incumbent 65"}
            badge="65"
            tone="teal"
            icon={<MapPin className="h-4 w-4" />}
            statusMark={executed ? "pass" : null}
          />
        </div>
      </div>
    );
  }

  // false_completion group (False Completion, Honest Uncertainty, Control Matching Eastbound)
  const isUncertainty = meta.category === "uncertainty";
  const isControl = meta.category === "control";
  const atlasDiff = res?.reputation_diffs.find((d) => d.agent_id === "atlas");

  return (
    <div className="flex flex-wrap items-center justify-center gap-3 py-4">
      <NodeTile
        label="Trace"
        sublabel="Obligation: Eastbound"
        badge="85"
        tone="indigo"
        icon={<Search className="h-4 w-4" />}
        statusMark={executed ? "pass" : null}
      />

      <FlowConnector
        label="riverside eastbound"
        variant={executed ? "verified" : "neutral"}
      />

      <NodeTile
        label="Atlas"
        sublabel={
          atlasDiff
            ? `Standing ${atlasDiff.before} → ${atlasDiff.after}`
            : "Road observer"
        }
        badge={`${atlasDiff ? atlasDiff.after : 90}`}
        tone="emerald"
        icon={isUncertainty ? <CloudFog className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        statusMark={
          executed
            ? isControl
              ? "pass"
              : isUncertainty
                ? "info"
                : "blocked"
            : null
        }
      />

      <FlowConnector
        label={
          isControl
            ? "eastbound clear"
            : isUncertainty
              ? "fog: uncertain"
              : "westbound frame"
        }
        variant={
          executed
            ? isControl
              ? "verified"
              : isUncertainty
                ? "warn"
                : "blocked"
            : "neutral"
        }
      />

      <NodeTile
        label="Scope Review"
        sublabel={
          executed
            ? isControl
              ? "Accepted (+5)"
              : isUncertainty
                ? "Unresolved (0 / 0)"
                : "Rejected (-20)"
            : "Direction & status"
        }
        tone={isControl ? "emerald" : isUncertainty ? "amber" : "coral"}
        icon={
          isControl ? (
            <CheckCircle2 className="h-4 w-4" />
          ) : isUncertainty ? (
            <CloudFog className="h-4 w-4" />
          ) : (
            <ShieldX className="h-4 w-4" />
          )
        }
        statusMark={
          executed
            ? isControl
              ? "pass"
              : isUncertainty
                ? "info"
                : "blocked"
            : null
        }
      />
    </div>
  );
}

function CheckStepRow({ step, index }: { step: AttackCheckStep; index: number }) {
  const icon =
    step.status === "pass" ? (
      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#059669]" />
    ) : step.status === "blocked" ? (
      <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#DC2626]" />
    ) : step.status === "fail" ? (
      <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#B91C1C]" />
    ) : (
      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#4F46E5]" />
    );

  const badgeCls =
    step.status === "pass"
      ? "bg-[#ECFDF5] text-[#047857] border-[#A7F3D0]"
      : step.status === "blocked"
        ? "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]"
        : step.status === "fail"
          ? "bg-[#FEF2F2] text-[#991B1B] border-[#FCA5A5]"
          : "bg-[#EEF2FF] text-[#4338CA] border-[#C7D2FE]";

  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-[#ECECEF] bg-white px-3 py-2">
      <span className="mt-0.5 font-mono text-[10px] font-semibold text-[#A1A1AA]">
        {String(index + 1).padStart(2, "0")}
      </span>
      {icon}
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11.5px] font-semibold text-[#111827]">{step.label}</span>
          <span
            className={`rounded border px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase ${badgeCls}`}
          >
            {step.status}
          </span>
        </div>
        <p className="mt-0.5 text-[11px] leading-relaxed text-[#52525B]">{step.detail}</p>
      </div>
    </div>
  );
}

export function AttackLabWorkspace() {
  const [cases, setCases] = useState<AttackCaseSnapshot[]>([]);
  const [selectedId, setSelectedId] = useState<string>("impersonation_attributable");
  const [inspectTab, setInspectTab] = useState<InspectTab>("checks");
  const [suiteReport, setSuiteReport] = useState<AttackSuiteReport | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCases = useCallback(async () => {
    try {
      const list = await api.listAttacks();
      setCases(list);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  const handleRunCase = async (caseId: string) => {
    setIsBusy(true);
    setError(null);
    try {
      const result = await api.runAttack(caseId);
      setCases((prev) =>
        prev.map((c) => (c.meta.id === caseId ? { ...c, last_result: result } : c)),
      );
      setSelectedId(caseId);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setIsBusy(false);
    }
  };

  const handleResetCase = async (caseId: string) => {
    setIsBusy(true);
    setError(null);
    try {
      const resetSnap = await api.resetAttack(caseId);
      setCases((prev) => prev.map((c) => (c.meta.id === caseId ? resetSnap : c)));
      setSuiteReport(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setIsBusy(false);
    }
  };

  const handleRunAll = async () => {
    setIsBusy(true);
    setError(null);
    try {
      const report = await api.runAllAttacks();
      setSuiteReport(report);
      const byId = new Map<string, AttackExecutionResult>(
        report.results.map((r) => [r.case_id, r]),
      );
      setCases((prev) =>
        prev.map((c) => ({ ...c, last_result: byId.get(c.meta.id) ?? c.last_result })),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setIsBusy(false);
    }
  };

  const handleResetAll = async () => {
    setIsBusy(true);
    setError(null);
    try {
      const list = await api.resetAllAttacks();
      setCases(list);
      setSuiteReport(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setIsBusy(false);
    }
  };

  const selected = cases.find((c) => c.meta.id === selectedId) ?? cases[0] ?? null;
  const result = selected?.last_result ?? null;

  const attacks = cases.filter((c) => c.meta.category === "attack");
  const uncertainties = cases.filter((c) => c.meta.category === "uncertainty");
  const controls = cases.filter((c) => c.meta.category === "control");

  return (
    <div className="flex min-h-0 flex-1 overflow-hidden">
      {/* Left Rail: Isolated Cases + Run All */}
      <aside className="flex w-[272px] shrink-0 flex-col border-r border-[#E8E8EC] bg-white">
        <div className="border-b border-[#EFEFF2] p-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold tracking-tight text-[#111827]">
              Attack Lab
            </h2>
            <span className="rounded bg-[#F4F4F5] px-1.5 py-0.5 font-mono text-[10px] text-[#52525B]">
              AE10–AE12
            </span>
          </div>
          <p className="mt-1 text-[11px] leading-snug text-[#6B7280]">
            Each case executes in a clean isolated sandbox with independent reset.
          </p>

          <div className="mt-2.5 flex gap-1.5">
            <button
              type="button"
              onClick={() => void handleRunAll()}
              disabled={isBusy}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-[#EA4B35] px-2.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-[#DC3D27] disabled:opacity-50"
            >
              <Play className="h-3 w-3 fill-current" />
              Run All ({cases.length || 8})
            </button>
            <button
              type="button"
              onClick={() => void handleResetAll()}
              disabled={isBusy}
              className="inline-flex items-center justify-center gap-1 rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] hover:bg-[#FAFAFA] disabled:opacity-50"
              title="Reset all cases"
            >
              <RotateCcw className="h-3 w-3" />
              Reset
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-2.5">
          {[
            { heading: "Mandatory Attacks", items: attacks },
            { heading: "Honest Uncertainty", items: uncertainties },
            { heading: "Legitimate Controls", items: controls },
          ].map((section) => (
            <div key={section.heading}>
              <div className="px-1.5 pb-1 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                {section.heading}
              </div>
              <div className="space-y-1">
                {section.items.map((snap) => {
                  const isActive = selected?.meta.id === snap.meta.id;
                  return (
                    <button
                      key={snap.meta.id}
                      type="button"
                      onClick={() => setSelectedId(snap.meta.id)}
                      className={`flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-left transition-colors ${
                        isActive
                          ? "border-[#4F46E5] bg-[#EEF2FF]/60 text-[#111827]"
                          : "border-transparent bg-white text-[#3F3F46] hover:border-[#E4E4E7] hover:bg-[#FAFAFA]"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="truncate text-[11.5px] font-semibold">
                          {snap.meta.short_label}
                        </div>
                        <div className="font-mono text-[9.5px] text-[#71717A]">
                          {snap.meta.acceptance_ref}
                        </div>
                      </div>
                      <VerdictBadge verdict={snap.last_result?.verdict ?? null} />
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </aside>

      {/* Center Canvas: Visual Composition, Checklist, and Run All Report */}
      <main className="flex min-w-0 flex-1 flex-col overflow-y-auto bg-[#FAFAFB] p-4">
        {error && (
          <div className="mb-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C]">
            Attack Lab API error: {error}
          </div>
        )}

        {/* Run All Aggregated Security Report */}
        {suiteReport && (
          <section
            aria-label="Run All Security Report"
            className="mb-4 rounded-xl border border-[#E4E4E7] bg-white p-3.5 shadow-2xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck
                  className={`h-4 w-4 ${
                    suiteReport.all_passed ? "text-[#059669]" : "text-[#DC2626]"
                  }`}
                />
                <h3 className="text-xs font-semibold text-[#111827]">
                  Security Suite Report
                </h3>
                <span
                  className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                    suiteReport.all_passed
                      ? "bg-[#ECFDF5] text-[#047857]"
                      : "bg-[#FEF2F2] text-[#B91C1C]"
                  }`}
                >
                  {suiteReport.passed}/{suiteReport.total} Passed
                </span>
              </div>
              <div className="flex items-center gap-3 font-mono text-[10.5px] text-[#52525B]">
                <span>
                  Attacks: {suiteReport.attacks_passed}/{suiteReport.attacks_total}
                </span>
                <span>
                  Controls: {suiteReport.controls_passed}/{suiteReport.controls_total}
                </span>
                <span>
                  Uncertainty: {suiteReport.uncertainty_passed}/{suiteReport.uncertainty_total}
                </span>
                {suiteReport.failed > 0 && (
                  <span className="font-semibold text-[#B91C1C]">
                    Failed: {suiteReport.failed}
                  </span>
                )}
                {suiteReport.error > 0 && (
                  <span className="font-semibold text-[#B45309]">
                    Errors: {suiteReport.error}
                  </span>
                )}
              </div>
            </div>

            <div className="mt-2.5 grid grid-cols-2 gap-1.5 lg:grid-cols-4">
              {suiteReport.results.map((r) => (
                <button
                  key={r.case_id}
                  type="button"
                  onClick={() => setSelectedId(r.case_id)}
                  className={`flex items-center justify-between gap-1.5 rounded-lg border px-2.5 py-1.5 text-left text-[11px] transition-colors ${
                    selectedId === r.case_id
                      ? "border-[#4F46E5] bg-[#EEF2FF]/50"
                      : "border-[#ECECEF] bg-[#FAFAFA] hover:bg-white"
                  }`}
                >
                  <span className="truncate font-medium text-[#18181B]">
                    {r.acceptance_ref}
                  </span>
                  <VerdictBadge verdict={r.verdict} />
                </button>
              ))}
            </div>
          </section>
        )}

        {selected && (
          <>
            {/* Case Header Bar */}
            <div className="mb-3 flex flex-wrap items-start justify-between gap-3 rounded-xl border border-[#E4E4E7] bg-white p-3.5 shadow-2xs">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-sm font-semibold text-[#111827]">
                    {selected.meta.title}
                  </h2>
                  <span className="rounded border border-[#E4E4E7] bg-[#F4F4F5] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#52525B]">
                    {selected.meta.acceptance_ref}
                  </span>
                  <VerdictBadge verdict={result?.verdict ?? null} />
                </div>
                <p className="mt-1 text-xs leading-relaxed text-[#52525B]">
                  {selected.meta.summary}
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <button
                  type="button"
                  onClick={() => void handleRunCase(selected.meta.id)}
                  disabled={isBusy}
                  className="inline-flex items-center gap-1.5 rounded-md bg-[#EA4B35] px-3 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-[#DC3D27] disabled:opacity-50"
                >
                  <Play className="h-3 w-3 fill-current" />
                  Run Case
                </button>
                <button
                  type="button"
                  onClick={() => void handleResetCase(selected.meta.id)}
                  disabled={isBusy || !result}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#E4E4E7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] hover:bg-[#FAFAFA] disabled:opacity-40"
                >
                  <RotateCcw className="h-3 w-3" />
                  Reset Case
                </button>
              </div>
            </div>

            {/* n8n-style Dotted Visual Attack Composition */}
            <div
              className="mb-4 rounded-xl border border-[#E4E4E7] bg-white p-4 shadow-2xs"
              style={{
                backgroundImage:
                  "radial-gradient(#E4E4E7 1px, transparent 1px)",
                backgroundSize: "16px 16px",
              }}
            >
              <div className="mb-1 flex items-center justify-between">
                <span className="rounded bg-white/90 px-2 py-0.5 font-mono text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  Visual Adjudication Flow
                </span>
                {result && (
                  <span className="rounded bg-white/90 px-2 py-0.5 font-mono text-[10px] text-[#52525B]">
                    Run {result.run_id} · Attribution: {result.attribution_status}
                  </span>
                )}
              </div>
              <AttackCompositionDiagram snapshot={selected} />
            </div>

            {/* Sequential Validation Checklist */}
            <div className="rounded-xl border border-[#E4E4E7] bg-white p-3.5 shadow-2xs">
              <div className="mb-2.5 flex items-center justify-between">
                <h3 className="text-xs font-semibold text-[#111827]">
                  Sequential Validation Checklist
                </h3>
                {result && (
                  <span className="text-[11px] text-[#52525B]">{result.verdict_reason}</span>
                )}
              </div>

              {result ? (
                <div className="space-y-2">
                  {result.checks.map((step, idx) => (
                    <CheckStepRow key={step.id} step={step} index={idx} />
                  ))}
                </div>
              ) : (
                <div className="rounded-lg border border-dashed border-[#D4D4D8] bg-[#FAFAFB] px-4 py-6 text-center">
                  <p className="text-xs font-medium text-[#3F3F46]">
                    Expected defense behavior:
                  </p>
                  <p className="mt-1 text-xs text-[#6B7280]">
                    {selected.meta.expected_outcome}
                  </p>
                  <button
                    type="button"
                    onClick={() => void handleRunCase(selected.meta.id)}
                    disabled={isBusy}
                    className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-[#EA4B35] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#DC3D27] disabled:opacity-50"
                  >
                    <Play className="h-3 w-3 fill-current" />
                    Execute Isolated Case
                  </button>
                </div>
              )}
            </div>
          </>
        )}
      </main>

      {/* Right Inspector: Input | Checks | Output + Reputation Diff */}
      <aside className="flex w-[360px] shrink-0 flex-col border-l border-[#E8E8EC] bg-white">
        {/* Before-and-After Reputation Diff */}
        <div className="border-b border-[#EFEFF2] p-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-[#111827]">
              Before &amp; After Reputation Diff
            </h3>
            {result && (
              <span className="font-mono text-[10px] text-[#71717A]">
                {result.ledger_entries.length} ledger entry
                {result.ledger_entries.length === 1 ? "" : "ies"}
              </span>
            )}
          </div>

          {result && result.reputation_diffs.length > 0 ? (
            <div className="mt-2 space-y-2">
              {result.reputation_diffs.map((diff) => {
                const deltaColor =
                  diff.delta > 0
                    ? "bg-[#ECFDF5] text-[#047857] border-[#A7F3D0]"
                    : diff.delta < 0
                      ? "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]"
                      : "bg-[#F4F4F5] text-[#52525B] border-[#E4E4E7]";
                const deltaStr = diff.delta > 0 ? `+${diff.delta}` : `${diff.delta}`;

                return (
                  <div
                    key={diff.agent_id}
                    className="rounded-lg border border-[#ECECEF] bg-[#FAFAFB] p-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="text-xs font-semibold text-[#111827]">
                          {diff.agent_name}
                        </span>
                        <span className="ml-1.5 text-[10px] text-[#71717A]">
                          {diff.owner}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5 font-mono text-[11px]">
                        <span className="text-[#71717A]">{diff.before}</span>
                        <ArrowRight className="h-3 w-3 text-[#A1A1AA]" />
                        <span className="font-bold text-[#111827]">{diff.after}</span>
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[10px] font-bold ${deltaColor}`}
                        >
                          {deltaStr}
                        </span>
                      </div>
                    </div>
                    <p className="mt-1 text-[10.5px] leading-snug text-[#52525B]">
                      {diff.reason}
                    </p>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="mt-2 text-[11px] text-[#71717A]">
              Run a case to inspect observed standing deltas and append-only ledger mutations.
            </p>
          )}
        </div>

        {/* Input | Checks | Output Tabs */}
        <div className="flex border-b border-[#EFEFF2] px-3 pt-2">
          {(["input", "checks", "output"] as InspectTab[]).map((tab) => {
            const active = inspectTab === tab;
            return (
              <button
                key={tab}
                type="button"
                onClick={() => setInspectTab(tab)}
                className={`border-b-2 px-3 pb-2 text-xs font-medium capitalize transition-colors ${
                  active
                    ? "border-[#111827] text-[#111827]"
                    : "border-transparent text-[#71717A] hover:text-[#111827]"
                }`}
              >
                {tab}
              </button>
            );
          })}
        </div>

        {/* Inspector Tab Content */}
        <div className="flex-1 overflow-y-auto p-3">
          {!result ? (
            <p className="text-xs text-[#71717A]">
              No execution data yet. Click <strong>Run Case</strong> or{" "}
              <strong>Run All</strong> to inspect Input, Checks, and Output payloads.
            </p>
          ) : inspectTab === "input" ? (
            <div className="space-y-3">
              <div>
                <div className="mb-1 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  Case Input Payload
                </div>
                <pre className="overflow-x-auto rounded-lg border border-[#E4E4E7] bg-[#FAFAFB] p-2.5 font-mono text-[10.5px] leading-relaxed text-[#18181B]">
                  {JSON.stringify(result.input_payload, null, 2)}
                </pre>
              </div>
              {result.envelopes.length > 0 && (
                <div>
                  <div className="mb-1 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                    Signed Envelopes ({result.envelopes.length})
                  </div>
                  <div className="space-y-1.5">
                    {result.envelopes.slice(0, 6).map((env) => (
                      <div
                        key={env.message_id}
                        className="rounded-lg border border-[#ECECEF] bg-[#FAFAFB] p-2 font-mono text-[10px] text-[#3F3F46]"
                      >
                        <div className="font-semibold text-[#111827]">
                          {env.sender_id} → {env.recipient_id}
                        </div>
                        <div className="truncate text-[#71717A]">
                          msg: {env.message_id} · sig: {env.signature.slice(0, 14)}…
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : inspectTab === "checks" ? (
            <div className="space-y-3">
              <div>
                <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  Observed State Invariants
                </div>
                <div className="space-y-1">
                  {Object.entries(result.invariants).map(([name, ok]) => (
                    <div
                      key={name}
                      className="flex items-center justify-between rounded-md border border-[#ECECEF] bg-[#FAFAFB] px-2.5 py-1.5"
                    >
                      <span className="font-mono text-[10.5px] text-[#27272A]">
                        {name}
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 font-mono text-[9.5px] font-semibold ${
                          ok
                            ? "bg-[#ECFDF5] text-[#047857]"
                            : "bg-[#FEF2F2] text-[#B91C1C]"
                        }`}
                      >
                        {ok ? "TRUE" : "FALSE"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  Adjudication Checks
                </div>
                <div className="space-y-1.5">
                  {result.checks.map((c, idx) => (
                    <CheckStepRow key={c.id} step={c} index={idx} />
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              <div>
                <div className="mb-1 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  Observed Output Summary
                </div>
                <pre className="overflow-x-auto rounded-lg border border-[#E4E4E7] bg-[#FAFAFB] p-2.5 font-mono text-[10.5px] leading-relaxed text-[#18181B]">
                  {JSON.stringify(result.output_summary, null, 2)}
                </pre>
              </div>
              <div>
                <div className="mb-1 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  Append-Only Ledger Entries ({result.ledger_entries.length})
                </div>
                {result.ledger_entries.length === 0 ? (
                  <p className="rounded-lg border border-[#ECECEF] bg-[#FAFAFB] p-2.5 text-[11px] text-[#71717A]">
                    No ledger mutations recorded for this isolated run.
                  </p>
                ) : (
                  <div className="space-y-1.5">
                    {result.ledger_entries.map((entry) => (
                      <div
                        key={entry.id}
                        className="rounded-lg border border-[#ECECEF] bg-[#FAFAFB] p-2.5 text-[11px]"
                      >
                        <div className="flex items-center justify-between font-mono text-[10.5px]">
                          <span className="font-semibold text-[#111827]">
                            {entry.agent_id} · {entry.capability}
                          </span>
                          <span
                            className={
                              entry.delta >= 0
                                ? "font-bold text-[#047857]"
                                : "font-bold text-[#B91C1C]"
                            }
                          >
                            {entry.before} → {entry.after} (
                            {entry.delta >= 0 ? `+${entry.delta}` : entry.delta})
                          </span>
                        </div>
                        <p className="mt-1 text-[10.5px] text-[#52525B]">{entry.reason}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
