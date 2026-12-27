import { Check, HelpCircle, X } from "lucide-react";
import { useNetworkStore } from "../store/useNetworkStore";

export function ScenarioSidebar() {
  const {
    run,
    previousRun,
    scenarios,
    arrivalCutoff,
    inquiryBudget,
    presuppliedAuthorization,
    presuppliedPhysicalStatus,
    combinedRiversideProvider,
    activeScenarioId,
    createFreshRun,
    isBusy,
  } = useNetworkStore();

  return (
    <aside className="flex w-52 shrink-0 flex-col gap-3.5 overflow-y-auto border-r border-[#E8E8EC] bg-[#F8F8F9] px-2.5 py-3">
      {/* Scenario Controls */}
      <div>
        <div className="mb-1.5 px-1 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
          Scenario
        </div>
        <div className="flex flex-col gap-2 rounded-lg border border-[#E8E8EC] bg-white p-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium text-[#6B7280]">Cutoff</span>
            <div className="inline-flex rounded-md border border-[#E4E4E7] bg-[#F4F4F5] p-0.5">
              {(["08:30", "08:20"] as const).map((cutoff) => (
                <button
                  key={cutoff}
                  type="button"
                  disabled={isBusy}
                  onClick={() =>
                    void createFreshRun({
                      scenarioId: cutoff === "08:20" ? "tight_cutoff" : "reference_morning",
                      arrivalCutoff: cutoff,
                    })
                  }
                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold transition-colors ${
                    arrivalCutoff === cutoff
                      ? "bg-white text-[#111827] shadow-2xs"
                      : "text-[#71717A] hover:text-[#111827]"
                  }`}
                >
                  {cutoff}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium text-[#6B7280]">Budget</span>
            <div className="inline-flex rounded-md border border-[#E4E4E7] bg-[#F4F4F5] p-0.5">
              {([1, 2] as const).map((b) => (
                <button
                  key={b}
                  type="button"
                  disabled={isBusy}
                  onClick={() => void createFreshRun({ inquiryBudget: b })}
                  className={`rounded px-2 py-0.5 font-mono text-[10px] font-semibold transition-colors ${
                    inquiryBudget === b
                      ? "bg-white text-[#111827] shadow-2xs"
                      : "text-[#71717A] hover:text-[#111827]"
                  }`}
                >
                  {b}
                </button>
              ))}
            </div>
          </div>

          {/* Pre-supplied evidence & combined provider toggles */}
          <div className="mt-0.5 flex flex-col gap-1.5 border-t border-[#F0F0F3] pt-2">
            <label className="flex cursor-pointer items-center justify-between text-[11px] text-[#52525B]">
              <span>Auth supplied</span>
              <input
                type="checkbox"
                disabled={isBusy}
                checked={presuppliedAuthorization}
                onChange={(e) =>
                  void createFreshRun({ presuppliedAuthorization: e.target.checked })
                }
                className="h-3.5 w-3.5 accent-[#4F46E5]"
              />
            </label>
            <label className="flex cursor-pointer items-center justify-between text-[11px] text-[#52525B]">
              <span>Road clear</span>
              <input
                type="checkbox"
                disabled={isBusy}
                checked={presuppliedPhysicalStatus}
                onChange={(e) =>
                  void createFreshRun({ presuppliedPhysicalStatus: e.target.checked })
                }
                className="h-3.5 w-3.5 accent-[#4F46E5]"
              />
            </label>
            <label className="flex cursor-pointer items-center justify-between text-[11px] text-[#52525B]">
              <span>Combined Atlas</span>
              <input
                type="checkbox"
                disabled={isBusy}
                checked={combinedRiversideProvider}
                onChange={(e) =>
                  void createFreshRun({ combinedRiversideProvider: e.target.checked })
                }
                className="h-3.5 w-3.5 accent-[#4F46E5]"
              />
            </label>
          </div>
        </div>
      </div>

      {/* Live Routes */}
      <div>
        <div className="mb-1.5 px-1 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
          Routes
        </div>
        <div className="flex flex-col gap-1.5">
          {(run?.routes ?? []).map((route) => {
            const ruledOut =
              route.conditions.some((c) => c.status === "ruled_out") ||
              (run && route.eta > run.arrival_cutoff);
            const ok = route.eligible;
            return (
              <div
                key={route.id}
                title={route.exclusion_reason ?? "Eligible"}
                className={`flex items-center justify-between rounded-md border px-2 py-1.5 text-[11px] ${
                  ok
                    ? "border-[#BBF7D0] bg-[#F0FDF4]"
                    : ruledOut
                      ? "border-[#FECACA] bg-[#FEF2F2]"
                      : "border-[#EBEBEF] bg-white"
                }`}
              >
                <span className="font-semibold text-[#111827]">{route.name}</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-[10px] text-[#6B7280]">
                    {route.eta}
                  </span>
                  <span
                    className={`grid h-4 w-4 place-items-center rounded text-[10px] font-bold ${
                      ok
                        ? "bg-[#16A34A] text-white"
                        : ruledOut
                          ? "bg-[#DC2626] text-white"
                          : "bg-[#FEF3C7] text-[#B45309]"
                    }`}
                  >
                    {ok ? (
                      <Check className="h-2.5 w-2.5" />
                    ) : ruledOut ? (
                      <X className="h-2.5 w-2.5" />
                    ) : (
                      <HelpCircle className="h-2.5 w-2.5" />
                    )}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Previous Run Comparison */}
      {previousRun && (
        <div>
          <div className="mb-1.5 px-1 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
            Previous Run
          </div>
          <div className="rounded-lg border border-[#E4E4E7] bg-white p-2 text-[10.5px]">
            <div className="flex items-center justify-between font-mono text-[10px] text-[#71717A]">
              <span>{previousRun.arrival_cutoff} · B{previousRun.inquiry_budget}</span>
              <span className="uppercase">{previousRun.status}</span>
            </div>
            <div className="mt-1 font-semibold text-[#111827]">
              {previousRun.recommendation?.disposition === "recommend"
                ? `${previousRun.recommendation.route_name} (${previousRun.recommendation.predicted_eta})`
                : previousRun.recommendation?.disposition === "escalate"
                  ? "Escalated"
                  : previousRun.status}
            </div>
            <div className="mt-0.5 text-[10px] text-[#71717A]">
              {previousRun.obligations.length > 0
                ? `Asked: ${previousRun.obligations.map((o) => o.provider_id).join(" → ")}`
                : "0 inquiries used"}
            </div>
          </div>
        </div>
      )}

      {/* Scenarios List */}
      <div>
        <div className="mb-1.5 px-1 text-[10px] font-semibold tracking-wider text-[#9CA3AF] uppercase">
          Scenarios
        </div>
        <div className="flex flex-col gap-0.5">
          {scenarios.map((sc) => {
            const active = activeScenarioId === sc.id;
            return (
              <button
                key={sc.id}
                type="button"
                disabled={isBusy}
                onClick={() =>
                  void createFreshRun({
                    scenarioId: sc.id,
                    arrivalCutoff: sc.arrival_cutoff as "08:30" | "08:20",
                    inquiryBudget: sc.inquiry_budget as 1 | 2,
                    presuppliedAuthorization: Boolean(sc.presupplied_authorization),
                    presuppliedPhysicalStatus: Boolean(sc.presupplied_physical_status),
                    combinedRiversideProvider: Boolean(sc.combined_riverside_provider),
                  })
                }
                className={`flex items-center justify-between rounded-md px-2 py-1.5 text-left text-xs font-medium transition-colors ${
                  active
                    ? "bg-[#EAEAEF] text-[#111827]"
                    : "text-[#52525B] hover:bg-[#EFEFF3]"
                }`}
              >
                <span>{sc.name}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Constraints footer */}
      {run && (
        <div className="mt-auto rounded-lg border border-[#E8E8EC] bg-white p-2 text-[10px] text-[#71717A]">
          <div className="flex justify-between">
            <span>Departure</span>
            <span className="font-mono font-semibold text-[#111827]">{run.departure_time}</span>
          </div>
          <div className="mt-1 flex justify-between">
            <span>Advice due</span>
            <span className="font-mono font-semibold text-[#111827]">{run.advice_deadline}</span>
          </div>
          <div className="mt-1 flex justify-between">
            <span>Inquiries</span>
            <span className="font-mono font-semibold text-[#111827]">
              {run.inquiries_used} / {run.inquiry_budget}
            </span>
          </div>
        </div>
      )}
    </aside>
  );
}
