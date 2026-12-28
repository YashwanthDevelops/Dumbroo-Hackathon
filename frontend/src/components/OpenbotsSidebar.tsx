import { useState } from "react";
import { ChevronDown, PanelLeft, Search, Settings, SquarePen, Users, History, Moon, Sun } from "lucide-react";
import { useCivitasStore } from "../store/useCivitasStore";
import { useNetworkStore } from "../store/useNetworkStore";
import { useOpenbotsStore } from "../store/useOpenbotsStore";
import { BotSprite } from "./BotSprite";

interface OpenbotsSidebarProps {
  onOpenMission: (missionId: string) => void;
  onSelectHome: () => void;
}

export function OpenbotsSidebar({onOpenMission, onSelectHome}: OpenbotsSidebarProps) {
  const { agents } = useCivitasStore();
  const { activeMode, setActiveMode } = useNetworkStore();
  const {preferences, toggleAppearance, sidebarOpen, setSidebarOpen, setPaletteOpen, setSettingsOpen, startNewChat, missions,
    activeMissionId, selectedBotId, selectBot, groups, selectGroup} = useOpenbotsStore();
  const [expanded, setExpanded] = useState(false);
  const [showGroups, setShowGroups] = useState(false);
  if (!sidebarOpen) return null;
  const closeMobile = () => { if (window.innerWidth < 768) setSidebarOpen(false); };
  const home = () => { startNewChat(); onSelectHome(); closeMobile(); };
  return <>
    <div className="fixed inset-0 z-20 bg-black/40 md:hidden" onClick={() => setSidebarOpen(false)} />
    <aside aria-label="Openbots navigation" className="ob-sidebar">
      <div className="ob-sidebar-head">
        <button className="ob-brand" onClick={home}>Openbots</button>
        <button aria-label="Collapse sidebar" title="Collapse sidebar" onClick={() => setSidebarOpen(false)}><PanelLeft size={18}/></button>
      </div>
      <nav aria-label="Workspace">
        <button aria-current={activeMode==="home" && !selectedBotId ? "page" : undefined} onClick={home}><SquarePen/>New mission</button>
        <button onClick={() => setPaletteOpen(true)}><Search/>Search<kbd>Ctrl K</kbd></button>
        <button aria-current={activeMode === "missions" ? "page" : undefined} onClick={() => {setActiveMode("missions");closeMobile();}}><History/>Missions</button>
        <button aria-current={activeMode === "discover" ? "page" : undefined} onClick={() => {setActiveMode("discover");closeMobile();}}><Users/>Bots</button>
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {agents.length > 0 && <section className="ob-roster">
          <h2>Team</h2>
          {agents.slice(0,expanded ? agents.length : 5).map(bot =>
            <button key={bot.agent_id} aria-current={activeMode === "home" && selectedBotId === bot.agent_id ? "page" : undefined}
              onClick={() => {selectBot(bot.agent_id);onSelectHome();closeMobile();}}>
              <BotSprite seed={bot.handle} size={30} blink/><span className="truncate">{bot.display_name}</span>
            </button>)}
          {agents.length > 5 && <button className="ob-more" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}><ChevronDown className={expanded ? "rotate-180" : ""}/>{expanded ? "Show less" : "Show all bots"}</button>}
        </section>}
        {groups.length > 0 && <>
          <button className="ob-more" aria-expanded={showGroups} onClick={() => setShowGroups(!showGroups)}><ChevronDown className={showGroups ? "rotate-180" : ""}/>Groups</button>
          {showGroups && groups.map(group => <button key={group.id} onClick={() => {selectGroup(group.id);onSelectHome();closeMobile();}}><span className="truncate">{group.name}</span></button>)}
        </>}
        {missions.length > 0 && <section><h2>Recent</h2>
          {missions.slice(0,12).map(m => <button key={m.mission_id} title={m.title}
            aria-current={activeMode === "mission_control" && activeMissionId === m.mission_id ? "page" : undefined}
            onClick={() => { onOpenMission(m.mission_id); closeMobile(); }}><span className="truncate">{m.title}</span></button>)}
        </section>}
      </div>
      <footer>
        <button onClick={() => {closeMobile();setSettingsOpen(true);}}><Settings/>Settings</button>
        <button className="ob-theme-switch" aria-label="Switch theme"
          title={preferences.appearance === "light" ? "Switch to dark" : "Switch to light"}
          onClick={toggleAppearance}>
          {preferences.appearance === "light" ? <Moon/> : <Sun/>}
        </button>
      </footer>
    </aside>
  </>;
}
