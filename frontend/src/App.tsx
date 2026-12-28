import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { OpenbotsSidebar } from "./components/OpenbotsSidebar";
import { OpenbotsHeader } from "./components/OpenbotsHeader";
import { OpenbotsHomeView } from "./components/OpenbotsHomeView";
import { OpenbotsCommandPalette } from "./components/OpenbotsCommandPalette";
import { OpenbotsSettingsModal } from "./components/OpenbotsSettingsModal";
import { useNetworkStore } from "./store/useNetworkStore";
import { useCivitasStore } from "./store/useCivitasStore";
import { readStoredMissionId, useOpenbotsStore } from "./store/useOpenbotsStore";

const OpenbotsMissionWorkspace = lazy(() => import("./components/OpenbotsMissionWorkspace").then(module => ({ default: module.OpenbotsMissionWorkspace })));
const OpenbotsTeamView = lazy(() => import("./components/OpenbotsTeamView").then(module => ({ default: module.OpenbotsTeamView })));

export function App() {
  const { activeMode, setActiveMode } = useNetworkStore();
  const [historyQuery, setHistoryQuery] = useState("");
  const {
    initCivitas,
    activeWorkspaceId,
    error: civitasError,
  } = useCivitasStore();
  const {
    preferences,
    setPaletteOpen,
    loadMissions,
    openMissionReadOnly,
    startNewChat,
    missions,
  } = useOpenbotsStore();

  useEffect(() => {
    void initCivitas();
  }, [initCivitas]);

  useEffect(() => {
    void loadMissions(activeWorkspaceId);
  }, [activeWorkspaceId, loadMissions]);

  const restoredRef = useRef(false);
  useEffect(() => {
    if (restoredRef.current) return;
    restoredRef.current = true;
    const storedId = readStoredMissionId();
    if (storedId) {
      void openMissionReadOnly(storedId).then((detail) => {
        if (detail) {
          setActiveMode("mission_control");
        }
      });
    }
  }, [openMissionReadOnly, setActiveMode]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setPaletteOpen]);

  const activeError = civitasError;
  const matchingMissions = missions.filter(mission =>
    (mission.title + " " + mission.objective).toLowerCase().includes(historyQuery.trim().toLowerCase())
  );

  const handleOpenMission = (missionId: string) => {
    void openMissionReadOnly(missionId).then((detail) => {
      if (detail) {
        setActiveMode("mission_control");
      }
    });
  };

  const handleOpenCanvas = () => {
    const latest = missions[0];
    if (latest) {
      void openMissionReadOnly(latest.mission_id);
    }
    setActiveMode("mission_control");
  };

  return (
    <div
      className={`openbots-theme-${preferences.appearance} flex h-dvh w-full overflow-hidden bg-[var(--ob-paper)] text-[var(--ob-ink)]`}
    >
      <OpenbotsSidebar
        onOpenMission={handleOpenMission}
        onSelectHome={() => setActiveMode("home")}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <OpenbotsHeader
          onNewChat={() => {
            startNewChat();
            setActiveMode("home");
          }}
          onOpenCanvas={handleOpenCanvas}
        />

        {activeError && (
          <div className="border-b border-[var(--ob-danger)]/40 bg-[var(--ob-danger)]/10 px-4 py-1.5 text-xs text-[var(--ob-ink)]">
            API error: {activeError}
          </div>
        )}

        <div key={activeMode} className="ob-page flex min-h-0 flex-1 flex-col overflow-hidden">
          <Suspense fallback={<div role="status" className="m-auto text-[var(--ob-mut)]">Loading workspace...</div>}>
          {activeMode === "home" ? (
            <OpenbotsHomeView
              onMissionLaunched={() => {
                setActiveMode("mission_control");
              }}
            />
          ) : activeMode === "missions" ? (
            <section className="mx-auto w-full max-w-[820px] overflow-y-auto px-5 py-10">
              <h1 className="mb-6 text-3xl font-semibold tracking-tight">Missions</h1>
              <input type="search" aria-label="Search mission history" placeholder="Search missions"
                value={historyQuery} onChange={event => setHistoryQuery(event.target.value)}
                className="mb-5 w-full rounded-2xl border border-[var(--ob-edge)] bg-[var(--ob-block)] px-4 py-3 text-sm" />
              {matchingMissions.map(mission =>
                <button key={mission.mission_id} onClick={() => handleOpenMission(mission.mission_id)}
                  className="flex w-full items-center gap-4 border-b border-[var(--ob-line)] px-2 py-4 text-left hover:bg-[var(--ob-hover)]">
                  <span className="min-w-0 flex-1">
                    <strong className="block truncate text-[15px] font-medium">{mission.title}</strong>
                    {mission.title !== mission.objective && <span className="mt-1 block truncate text-[var(--ob-mut)]">{mission.objective}</span>}
                  </span>
                  <span className="text-xs capitalize text-[var(--ob-sub)]">{mission.status.replaceAll("_"," ")}</span>
                </button>
              )}
              {!matchingMissions.length && <p className="py-8 text-center text-[var(--ob-mut)]">{historyQuery ? "No matching missions" : "Your missions will appear here."}</p>}
            </section>
          ) : activeMode === "mission_control" ? (
            <OpenbotsMissionWorkspace />
          ) : activeMode === "discover" ? (
            <OpenbotsTeamView />
          ) : (
            <OpenbotsHomeView onMissionLaunched={() => setActiveMode("mission_control")} />
          )}
          </Suspense>
        </div>
      </div>

      <OpenbotsCommandPalette
        onOpenMission={handleOpenMission}
        onSelectHome={() => setActiveMode("home")}
      />
      <OpenbotsSettingsModal />
    </div>
  );
}

export default App;
