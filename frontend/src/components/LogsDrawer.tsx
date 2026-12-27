import { ChevronDown, ChevronUp } from "lucide-react";
import { useNetworkStore } from "../store/useNetworkStore";

function eventBadge(type: string): { label: string; cls: string } {
  switch (type) {
    case "provenance_collapsed":
      return { label: "DEDUP", cls: "bg-[#FEF3C7] text-[#B45309]" };
    case "partner_discovered":
      return { label: "DISCOVER", cls: "bg-[#EEF2FF] text-[#4338CA]" };
    case "obligation_assigned":
      return { label: "DELEGATE", cls: "bg-[#EEF2FF] text-[#4338CA]" };
    case "evidence_verified":
      return { label: "VERIFIED", cls: "bg-[#ECFDF5] text-[#047857]" };
    case "recommendation_issued":
      return { label: "ADVICE", cls: "bg-[#ECFDF5] text-[#047857]" };
    case "escalation_issued":
      return { label: "ESCALATE", cls: "bg-[#FEF3C7] text-[#B45309]" };
    case "run_paused":
      return { label: "PAUSED", cls: "bg-[#FEF3C7] text-[#B45309]" };
    case "run_resumed":
      return { label: "RESUMED", cls: "bg-[#EEF2FF] text-[#4338CA]" };
    case "run_stopped":
      return { label: "STOPPED", cls: "bg-[#FEE2E2] text-[#B91C1C]" };
    case "late_reply_audited":
      return { label: "LATE AUDIT", cls: "bg-[#FEE2E2] text-[#991B1B]" };
    case "acceptance_rejected":
      return { label: "REVOKED", cls: "bg-[#FEF3C7] text-[#92400E]" };
    case "provider_timeout":
      return { label: "TIMEOUT", cls: "bg-[#FEF3C7] text-[#B45309]" };
    case "system_fault":
      return { label: "FAULT", cls: "bg-[#FEE2E2] text-[#7F1D1D]" };
    case "reassess_continue":
      return { label: "REPLAN", cls: "bg-[#EEF2FF] text-[#4338CA]" };
    default:
      return { label: "EVENT", cls: "bg-[#F4F4F5] text-[#52525B]" };
  }
}

export function LogsDrawer() {
  const { run, logsOpen, toggleLogs, replayVisibleCount, isReplaying } =
    useNetworkStore();

  const allEvents = run?.events ?? [];
  const visibleEvents =
    replayVisibleCount !== null
      ? allEvents.slice(0, replayVisibleCount)
      : allEvents;

  const summaryMeta = run?.recommendation
    ? run.recommendation.disposition === "recommend"
      ? `✓ ${run.recommendation.route_name} recommended · ${run.inquiries_used} / ${run.inquiry_budget} budget`
      : `${run.recommendation.disposition.toUpperCase()} · ${run.inquiries_used} / ${run.inquiry_budget} budget`
    : `${visibleEvents.length} events · ${run?.inquiries_used ?? 0} / ${run?.inquiry_budget ?? 1} budget`;

  return (
    <section
      aria-label="Run event logs"
      className={`flex shrink-0 flex-col border-t border-[#E8E8EC] bg-white transition-all ${
        logsOpen ? "h-36" : "h-8"
      }`}
    >
      <button
        type="button"
        onClick={toggleLogs}
        className="flex h-8 shrink-0 items-center justify-between border-b border-[#F4F4F5] px-3.5 text-xs font-semibold text-[#3F3F46] hover:bg-[#FAFAFA]"
      >
        <div className="flex items-center gap-1.5">
          {logsOpen ? (
            <ChevronDown className="h-3.5 w-3.5 text-[#71717A]" />
          ) : (
            <ChevronUp className="h-3.5 w-3.5 text-[#71717A]" />
          )}
          <span>Logs</span>
          {isReplaying && (
            <span className="rounded bg-[#EEF2FF] px-1.5 py-0.5 text-[10px] font-medium text-[#4338CA]">
              Read-only replay
            </span>
          )}
        </div>
        <span className="font-mono text-[11px] font-medium text-[#059669]">
          {summaryMeta}
        </span>
      </button>

      {logsOpen && (
        <div className="flex flex-1 flex-col gap-1 overflow-y-auto px-3.5 py-2 font-mono text-[11px]">
          {visibleEvents.map((ev) => {
            const badge = eventBadge(ev.type);
            return (
              <div
                key={ev.seq}
                className="flex items-center gap-2 text-[#52525B]"
              >
                <span className="w-14 shrink-0 text-[#9CA3AF]">
                  {ev.timestamp}
                </span>
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 font-sans text-[9.5px] font-semibold ${badge.cls}`}
                >
                  {badge.label}
                </span>
                <span className="truncate font-medium text-[#18181B]">
                  {ev.title}
                </span>
                <span className="hidden truncate text-[#71717A] xl:inline">
                  — {ev.detail}
                </span>
              </div>
            );
          })}
          {visibleEvents.length === 0 && (
            <div className="text-[#9CA3AF]">No events recorded yet.</div>
          )}
        </div>
      )}
    </section>
  );
}
