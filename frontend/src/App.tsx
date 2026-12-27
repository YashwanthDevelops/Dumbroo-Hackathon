import { useEffect } from "react";
import { TopBar } from "./components/TopBar";
import { ScenarioSidebar } from "./components/ScenarioSidebar";
import { NetworkCanvas } from "./components/NetworkCanvas";
import { LogsDrawer } from "./components/LogsDrawer";
import { InspectorPanel } from "./components/InspectorPanel";
import { AttackLabWorkspace } from "./components/AttackLabWorkspace";
import { CompareWorkspace } from "./components/CompareWorkspace";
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
      ) : activeMode === "attack" ? (
        <AttackLabWorkspace />
      ) : (
        <CompareWorkspace />
      )}
    </div>
  );
}

export default App;
