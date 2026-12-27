import { useEffect } from "react";
import { TopBar } from "./components/TopBar";
import { ScenarioSidebar } from "./components/ScenarioSidebar";
import { NetworkCanvas } from "./components/NetworkCanvas";
import { LogsDrawer } from "./components/LogsDrawer";
import { InspectorPanel } from "./components/InspectorPanel";
import { AttackLabWorkspace } from "./components/AttackLabWorkspace";
import { CompareWorkspace } from "./components/CompareWorkspace";
import { CivitasHomeView } from "./components/CivitasHomeView";
import { CivitasDirectoryView } from "./components/CivitasDirectoryView";
import { CivitasStudioView } from "./components/CivitasStudioView";
import { CivitasPlaygroundView } from "./components/CivitasPlaygroundView";
import { CivitasDiagnosticsView } from "./components/CivitasDiagnosticsView";
import { CivitasMissionsView } from "./components/CivitasMissionsView";
import { CivitasMissionControlView } from "./components/CivitasMissionControlView";
import { CivitasVerificationView } from "./components/CivitasVerificationView";
import { CivitasSocialView } from "./components/CivitasSocialView";
import { CivitasWorkbenchView } from "./components/CivitasWorkbenchView";
import { CivitasWitnessesView } from "./components/CivitasWitnessesView";
import { useNetworkStore } from "./store/useNetworkStore";
import { useCivitasStore } from "./store/useCivitasStore";

export function App() {
  const { init, activeMode, error } = useNetworkStore();
  const { initCivitas, error: civitasError } = useCivitasStore();

  useEffect(() => {
    void init();
    void initCivitas();
  }, [init, initCivitas]);

  const activeError = error || civitasError;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-white text-[#111827]">
      <TopBar />

      {activeError && (
        <div className="border-b border-[#FECACA] bg-[#FEF2F2] px-4 py-1.5 text-xs text-[#B91C1C]">
          API error: {activeError}
        </div>
      )}

      {activeMode === "home" ? (
        <CivitasHomeView />
      ) : activeMode === "missions" ? (
        <CivitasMissionsView />
      ) : activeMode === "mission_control" ? (
        <CivitasMissionControlView />
      ) : activeMode === "discover" ? (
        <CivitasDirectoryView />
      ) : activeMode === "studio" ? (
        <CivitasStudioView />
      ) : activeMode === "playground" ? (
        <CivitasPlaygroundView />
      ) : activeMode === "verification" ? (
        <CivitasVerificationView />
      ) : activeMode === "social" ? (
        <CivitasSocialView />
      ) : activeMode === "workbench" ? (
        <CivitasWorkbenchView />
      ) : activeMode === "witnesses" ? (
        <CivitasWitnessesView />
      ) : activeMode === "diagnostics" ? (
        <CivitasDiagnosticsView />
      ) : activeMode === "network" ? (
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
