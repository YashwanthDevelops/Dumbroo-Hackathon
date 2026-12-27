import { useEffect } from "react";
import { TopBar } from "./components/TopBar";
import { ScenarioSidebar } from "./components/ScenarioSidebar";
import { NetworkCanvas } from "./components/NetworkCanvas";
import { LogsDrawer } from "./components/LogsDrawer";
import { InspectorPanel } from "./components/InspectorPanel";
import { useNetworkStore } from "./store/useNetworkStore";

export function App() {
  const { init, activeMode, error } = useNetworkStore();

  useEffect(() => {
    void init();
  }, [init]);

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-white text-[#111827]">
      <TopBar />

      {error && (
        <div className="border-b border-[#FECACA] bg-[#FEF2F2] px-4 py-1.5 text-xs text-[#B91C1C]">
          API error: {error}
        </div>
      )}

      {activeMode === "network" ? (
        <div className="flex min-h-0 flex-1">
          <ScenarioSidebar />
          <main className="flex min-w-0 flex-1 flex-col bg-[#FBFBFB]">
            <NetworkCanvas />
            <LogsDrawer />
          </main>
          <InspectorPanel />
        </div>
      ) : (
        <div className="grid flex-1 place-items-center bg-[#FAFAFB] p-8">
          <div className="max-w-md rounded-xl border border-[#E4E4E7] bg-white p-6 text-center shadow-xs">
            <h2 className="text-sm font-semibold text-[#111827]">
              {activeMode === "attack" ? "Attack Lab" : "Comparison Workbench"}
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-[#6B7280]">
              {activeMode === "attack"
                ? "Scheduled for Issue #6 (impersonation, Sybil self-praise, false completion, and legitimate controls)."
                : "Scheduled for Issue #7 (6 strategies × 8 scenarios controlled comparison matrix)."}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
