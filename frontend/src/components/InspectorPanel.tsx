import { AlertOctagon, CheckCircle2, Clock, Lock, ShieldAlert, UserCheck } from "lucide-react";
import { useNetworkStore, type InspectorTab } from "../store/useNetworkStore";

const TABS: { id: InspectorTab; label: string }[] = [
  { id: "agent", label: "Agent" },
  { id: "activity", label: "Activity" },
  { id: "ledger", label: "Ledger" },
];

export function InspectorPanel() {
  const {
    run,
    envelopes,
    selectedAgentId,
    inspectorTab,
    setInspectorTab,
    applyRiversideRestriction,
    authorizeNewRunAfterStop,
    deliverLateReply,
    triggerPendingTimeout,
    injectSystemFault,
    revokeAgentPermissions,
    createFreshRun,
    isBusy,
  } = useNetworkStore();

  const agent = run?.agents.find((a) => a.id === selectedAgentId) ?? run?.agents[0];
  const rec = run?.recommendation;
  const pendingObligation = run?.pending_obligation_id
    ? run.obligations.find((o) => o.id === run.pending_obligation_id) ?? null
    : null;
  const isTerminal =
    run !== null &&
    ["recommended", "escalated", "stopped", "failed"].includes(run.status);

  return (
    <aside className="flex w-72 shrink-0 flex-col border-l border-[#E8E8EC] bg-white">
      {/* Tabs */}
      <div className="flex items-center gap-1 border-b border-[#E8E8EC] px-2.5 py-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setInspectorTab(t.id)}
            className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
              inspectorTab === t.id
                ? "bg-[#F4F4F5] text-[#111827]"
                : "text-[#71717A] hover:text-[#111827]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Content */}
      <div className="flex flex-1 flex-col gap-3.5 overflow-y-auto p-3 text-xs">
        {inspectorTab === "agent" && agent && (
          <>
            {/* Agent header */}
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-semibold text-[#111827]">
                  {agent.name}
                </div>
                <div className="text-[11px] text-[#71717A]">
                  {agent.role} · Rep {agent.standing}
                </div>
              </div>
              <span className="rounded-full border border-[#E4E4E7] bg-[#FAFAFA] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#3F3F46]">
                {agent.id}
              </span>
            </div>

            {/* Decision card */}
            {rec && (
              <div
                className={`rounded-lg border p-2.5 ${
                  rec.disposition === "recommend"
                    ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#166534]"
                    : rec.disposition === "failed"
                      ? "border-[#FCA5A5] bg-[#FEF2F2] text-[#7F1D1D]"
                      : rec.disposition === "stopped"
                        ? "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
                        : "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
                }`}
              >
                <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold">
                  {rec.disposition === "recommend" ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-[#15803D]" />
                  ) : rec.disposition === "failed" ? (
                    <AlertOctagon className="h-3.5 w-3.5 text-[#B91C1C]" />
                  ) : (
                    <ShieldAlert className="h-3.5 w-3.5" />
                  )}
                  <span>
                    {rec.disposition === "recommend"
                      ? `Recommend ${rec.route_name} (${rec.predicted_eta})`
                      : rec.disposition === "failed"
                        ? "System Failure (Distinct from Escalation)"
                        : rec.disposition === "stopped"
                          ? "Stopped by Coordinator"
                          : "Escalate to Coordinator"}
                  </span>
                </div>
                <p className="text-[11px] leading-relaxed">{rec.summary}</p>
                {rec.disposition === "failed" && run?.error_message && (
                  <div className="mt-1.5 rounded bg-white/70 px-2 py-1 font-mono text-[10px] text-[#991B1B]">
                    fault: {run.error_message}
                  </div>
                )}
                {rec.unresolved_facts.length > 0 && rec.disposition === "escalate" && (
                  <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[10.5px]">
                    {rec.unresolved_facts.map((fact) => (
                      <li key={fact}>{fact}</li>
                    ))}
                  </ul>
                )}
                {rec.disposition === "recommend" && rec.route_id === "riverside" && (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void applyRiversideRestriction()}
                    className="mt-2 w-full rounded-md border border-[#F59E0B] bg-[#FFFBEB] px-2 py-1 text-[10.5px] font-semibold text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
                  >
                    Apply 08:06 bus restriction (AE7)
                  </button>
                )}
                {rec.disposition === "stopped" && (
                  <div className="mt-2 flex flex-col gap-1.5">
                    {run && run.obligations.length > 0 && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void deliverLateReply()}
                        className="w-full rounded-md border border-[#FCA5A5] bg-white px-2 py-1 text-[10.5px] font-semibold text-[#991B1B] hover:bg-[#FEE2E2] disabled:opacity-50"
                      >
                        Deliver valid late reply (AE9)
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void authorizeNewRunAfterStop()}
                      className="w-full rounded-md bg-[#DC2626] px-2 py-1 text-[10.5px] font-semibold text-white hover:bg-[#B91C1C] disabled:opacity-50"
                    >
                      Authorize New Run
                    </button>
                  </div>
                )}
                {rec.disposition === "failed" && (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void createFreshRun()}
                    className="mt-2 w-full rounded-md bg-[#991B1B] px-2 py-1 text-[10.5px] font-semibold text-white hover:bg-[#7F1D1D] disabled:opacity-50"
                  >
                    Retry in New Run
                  </button>
                )}
              </div>
            )}

            {/* Mid-flight Judge Controls (AE6 / AE8) */}
            {run && !isTerminal && (
              <div className="rounded-lg border border-[#E4E4E7] bg-[#FAFAFA] p-2.5">
                <div className="mb-1.5 flex items-center gap-1 text-[10px] font-semibold tracking-wider text-[#71717A] uppercase">
                  <Clock className="h-3 w-3" />
                  <span>Mid-Flight Controls</span>
                </div>
                <div className="flex flex-col gap-1.5">
                  {pendingObligation && (
                    <>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void revokeAgentPermissions(pendingObligation.provider_id)}
                        className="w-full rounded-md border border-[#F59E0B] bg-[#FFFBEB] px-2 py-1 text-[10.5px] font-semibold text-[#92400E] hover:bg-[#FEF3C7] disabled:opacity-50"
                      >
                        Revoke {pendingObligation.provider_id} access mid-flight (AE6)
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void triggerPendingTimeout()}
                        className="w-full rounded-md border border-[#D4D4D8] bg-white px-2 py-1 text-[10.5px] font-medium text-[#3F3F46] hover:bg-[#F4F4F5] disabled:opacity-50"
                      >
                        Simulate provider timeout (AE8)
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => void injectSystemFault()}
                    className="w-full rounded-md border border-[#FECACA] bg-[#FEF2F2] px-2 py-1 text-[10.5px] font-medium text-[#991B1B] hover:bg-[#FEE2E2] disabled:opacity-50"
                  >
                    Inject system fault (AE8)
                  </button>
                </div>
              </div>
            )}

            {/* Superseded Advice */}
            {run && run.superseded_recommendations.length > 0 && (
              <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-2.5 text-[#92400E]">
                <div className="mb-1 flex items-center justify-between text-[10.5px] font-semibold">
                  <span>Superseded Advice</span>
                  <span className="rounded bg-[#FEF3C7] px-1.5 py-0.5 font-mono text-[9.5px] uppercase">
                    Outdated
                  </span>
                </div>
                {run.superseded_recommendations.map((sup, idx) => (
                  <div key={`${sup.route_id ?? "none"}-${idx}`} className="text-[10.5px]">
                    <div className="font-medium line-through">
                      {sup.route_name} ({sup.predicted_eta})
                    </div>
                    {sup.superseded_reason && (
                      <div className="mt-0.5 text-[10px] leading-snug text-[#78350F]">
                        {sup.superseded_reason}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Run Summary */}
            {run && (
              <div>
                <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                  Profile &amp; Ownership
                </div>
                <div className="flex flex-col gap-1.5 rounded-lg border border-[#EBEBEF] bg-[#FAFAFA] p-2.5 text-[11px]">
                  <div className="flex justify-between gap-2">
                    <span className="text-[#71717A]">Agent owner</span>
                    <span className="truncate font-medium text-[#111827]">
                      {agent.owner}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#71717A]">Availability</span>
                    <span className="font-mono font-semibold text-[#111827]">
                      {agent.available ? `Online (${agent.response_minutes}m)` : "Offline"}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#71717A]">Verified checks</span>
                    <span className="font-mono font-semibold text-[#111827]">
                      {agent.completed_checks}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {/* Capabilities */}
            <div>
              <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                Capabilities
              </div>
              <div className="flex flex-wrap gap-1">
                {agent.capabilities.map((cap) => (
                  <span
                    key={cap}
                    className="rounded border border-[#E0E7FF] bg-[#EEF2FF] px-1.5 py-0.5 text-[10px] font-medium text-[#4338CA]"
                  >
                    {cap}
                  </span>
                ))}
              </div>
            </div>

            {/* Live Permissions */}
            <div>
              <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                Live Permissions
              </div>
              <div className="flex flex-wrap gap-1">
                {agent.permissions.map((perm) => (
                  <span
                    key={perm}
                    className="inline-flex items-center gap-1 rounded border border-[#E4E4E7] bg-[#FAFAFA] px-1.5 py-0.5 font-mono text-[10px] text-[#3F3F46]"
                  >
                    <Lock className="h-2.5 w-2.5 text-[#71717A]" />
                    {perm}
                  </span>
                ))}
              </div>
            </div>

            {/* Collaboration History */}
            <div>
              <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                Verified History
              </div>
              {agent.history.length === 0 ? (
                <div className="rounded-lg border border-dashed border-[#E4E4E7] p-2 text-[11px] text-[#71717A]">
                  Newcomer — no prior collaborations yet.
                </div>
              ) : (
                <div className="flex flex-col gap-1.5">
                  {agent.history.map((h) => (
                    <div
                      key={`${h.run_id}-${h.timestamp}`}
                      className="rounded-lg border border-[#EBEBEF] bg-[#FAFAFA] p-2 text-[10.5px]"
                    >
                      <div className="font-medium text-[#111827]">{h.task}</div>
                      <div className="mt-0.5 text-[#059669]">{h.outcome}</div>
                      <div className="mt-0.5 font-mono text-[9.5px] text-[#9CA3AF]">
                        {h.run_id} · {h.timestamp}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}

        {inspectorTab === "activity" && run && (
          <>
            {/* AI Trace */}
            {run.ai_trace && (
              <div data-testid="ai-trace-card">
                <div className="mb-1.5 flex items-center justify-between text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                  <span>AI Interpretation ({run.ai_trace.mode})</span>
                  <span className="font-mono text-[9.5px] font-normal text-[#71717A]">
                    {run.ai_trace.prompt_version}
                  </span>
                </div>
                <div className="flex flex-col gap-2 rounded-lg border border-[#EBEBEF] bg-[#FAFAFA] p-2.5 text-[11px]">
                  <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-[#52525B]">
                    <span className="font-mono font-semibold text-[#111827]">
                      {run.ai_trace.model}
                    </span>
                    {run.ai_trace.input_hash && (
                      <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[9.5px] text-[#71717A] ring-1 ring-[#E4E4E7]">
                        key:{run.ai_trace.input_hash}
                      </span>
                    )}
                  </div>
                  <div className="font-medium text-[#111827]">
                    {run.ai_trace.interpretation}
                  </div>
                  <div className="text-[10.5px] text-[#52525B]">
                    <strong>Proposal:</strong> {run.ai_trace.proposed_followup}
                  </div>
                  <div className="rounded border border-[#D1FAE5] bg-[#ECFDF5] px-2 py-1 text-[10px] text-[#065F46]">
                    <strong>Policy validation:</strong> {run.ai_trace.policy_validation}
                  </div>
                  {run.ai_trace.policy_overrides && run.ai_trace.policy_overrides.length > 0 && (
                    <div className="rounded border border-[#FDE68A] bg-[#FFFBEB] px-2 py-1 text-[10px] text-[#92400E]">
                      <div className="font-semibold">Deterministic Overrides:</div>
                      <ul className="mt-0.5 list-disc pl-3.5">
                        {run.ai_trace.policy_overrides.map((ov) => (
                          <li key={ov}>{ov}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {run.ai_trace.prompt_text && (
                    <details className="rounded border border-[#E4E4E7] bg-white px-2 py-1">
                      <summary className="cursor-pointer text-[10px] font-semibold text-[#3F3F46]">
                        Inspect Full Prompt
                      </summary>
                      <pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap break-words font-mono text-[9.5px] leading-relaxed text-[#52525B]">
                        {run.ai_trace.prompt_text}
                      </pre>
                    </details>
                  )}
                  {run.ai_trace.structured_response &&
                    Object.keys(run.ai_trace.structured_response).length > 0 && (
                      <details className="rounded border border-[#E4E4E7] bg-white px-2 py-1">
                        <summary className="cursor-pointer text-[10px] font-semibold text-[#3F3F46]">
                          Inspect Structured Response (JSON)
                        </summary>
                        <pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap break-words font-mono text-[9.5px] leading-relaxed text-[#52525B]">
                          {JSON.stringify(run.ai_trace.structured_response, null, 2)}
                        </pre>
                      </details>
                    )}
                </div>
              </div>
            )}

            {/* Candidate Evaluations */}
            <div>
              <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                Partner Discovery ({run.candidates.length})
              </div>
              {run.candidates.length === 0 ? (
                <div className="text-[11px] text-[#71717A]">
                  Execute or step the run to inspect autonomous partner selection.
                </div>
              ) : (
                <div className="flex flex-col gap-1.5">
                  {run.candidates.map((c) => (
                    <div
                      key={c.agent_id}
                      className={`rounded-lg border p-2 text-[11px] ${
                        c.selected
                          ? "border-[#BBF7D0] bg-[#F0FDF4]"
                          : "border-[#EBEBEF] bg-[#FAFAFA]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-[#111827]">
                          {c.agent_name}
                        </span>
                        <span className="font-mono text-[10px] text-[#52525B]">
                          Rep {c.standing} · {c.selected ? "SELECTED" : c.eligible ? "BACKUP" : "SKIPPED"}
                        </span>
                      </div>
                      <div className="mt-1 text-[10.5px] text-[#52525B]">
                        {c.reason}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Signed Envelopes */}
            <div>
              <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
                HMAC-SHA256 Envelopes ({envelopes.length})
              </div>
              <div className="flex flex-col gap-1.5">
                {envelopes.map((env) => (
                  <div
                    key={env.message_id}
                    className="rounded-lg border border-[#EBEBEF] bg-[#FAFAFA] p-2 font-mono text-[10px]"
                  >
                    <div className="flex items-center justify-between text-[#111827]">
                      <span>
                        {env.sender_id} → {env.recipient_id}
                      </span>
                      <span className="text-[#059669]">HMAC ✓</span>
                    </div>
                    <div className="mt-0.5 truncate text-[#71717A]">
                      sig: {env.signature.slice(0, 20)}…
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {inspectorTab === "ledger" && run && (
          <div>
            <div className="mb-1.5 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
              Append-Only Capability Ledger
            </div>
            {run.ledger.length === 0 ? (
              <div className="rounded-lg border border-dashed border-[#E4E4E7] p-3 text-[11px] text-[#71717A]">
                No standing changes recorded yet. Standing is awarded (+5) once per
                independently verified obligation.
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {run.ledger.map((entry) => (
                  <div
                    key={entry.id}
                    className="rounded-lg border border-[#BBF7D0] bg-[#F0FDF4] p-2.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1 font-semibold text-[#15803D]">
                        <UserCheck className="h-3.5 w-3.5" />
                        {entry.agent_id}
                      </span>
                      <span className="font-mono font-bold text-[#059669]">
                        {entry.before} → {entry.after} (+{entry.delta})
                      </span>
                    </div>
                    <div className="mt-1 text-[10.5px] text-[#166534]">
                      {entry.reason}
                    </div>
                    <div className="mt-1 font-mono text-[9.5px] text-[#4D7C0F]">
                      {entry.id} · {entry.capability} · {entry.timestamp}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
