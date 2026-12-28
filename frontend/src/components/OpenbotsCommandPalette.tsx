import { useEffect, useMemo, useRef, useState } from "react";
import { Search, X } from "lucide-react";
import { useCivitasStore } from "../store/useCivitasStore";
import { useNetworkStore, type WorkspaceMode } from "../store/useNetworkStore";
import { useOpenbotsStore } from "../store/useOpenbotsStore";
import { BotSprite } from "./BotSprite";

interface PaletteItem {
  id: string;
  label: string;
  category: "Mission" | "Bot" | "Artifact" | "Action" | "Preferences";
  keywords: string;
  seed?: string;
  run: () => void;
}

interface OpenbotsCommandPaletteProps {
  onOpenMission: (missionId: string) => void;
  onSelectHome: () => void;
}

export function OpenbotsCommandPalette({
  onOpenMission,
  onSelectHome,
}: OpenbotsCommandPaletteProps) {
  const { agents } = useCivitasStore();
  const { setActiveMode } = useNetworkStore();
  const {
    paletteOpen,
    setPaletteOpen,
    setSettingsOpen,
    missions,
    selectBot,
    startNewChat,
  } = useOpenbotsStore();

  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (paletteOpen) {
      previousFocusRef.current = document.activeElement as HTMLElement | null;
      setQuery("");
      setActiveIndex(0);
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [paletteOpen]);

  const closeAndRestoreFocus = () => {
    setPaletteOpen(false);
    requestAnimationFrame(() => {
      previousFocusRef.current?.focus();
    });
  };

  const items = useMemo<PaletteItem[]>(() => {
    const goMode = (mode: WorkspaceMode) => () => {
      setActiveMode(mode);
      setPaletteOpen(false);
    };

    const missionItems: PaletteItem[] = missions.map((m) => ({
      id: `mission-${m.mission_id}`,
      label: m.title,
      category: "Mission",
      keywords: `${m.title} ${m.objective} ${m.status}`,
      run: () => {
        setPaletteOpen(false);
        onOpenMission(m.mission_id);
      },
    }));

    const botItems: PaletteItem[] = agents.map((a) => ({
      id: `bot-${a.agent_id}`,
      label: a.display_name,
      category: "Bot",
      keywords: `${a.display_name} ${a.handle} ${a.agent_owner} ${a.declared_skills.join(" ")}`,
      seed: a.handle || a.display_name,
      run: () => {
        setPaletteOpen(false);
        selectBot(a.agent_id);
        onSelectHome();
      },
    }));

    const actionItems: PaletteItem[] = [
      {
        id: "act-new-chat",
        label: "New chat",
        category: "Action",
        keywords: "new chat home compose start mission",
        run: () => {
          setPaletteOpen(false);
          startNewChat();
          onSelectHome();
        },
      },
      {
        id: "act-results-artifact",
        label: "Mission results & artifacts (MD / JSON / CSV / PDF)",
        category: "Artifact",
        keywords: "artifact results export csv json markdown pdf report decision history",
        run: goMode("mission_control"),
      },
      {
        id: "act-mission-control",
        label: "Open Mission Control canvas",
        category: "Action",
        keywords: "canvas mission control graph live",
        run: goMode("mission_control"),
      },
      {
        id: "act-missions",
        label: "Open Missions workspace",
        category: "Action",
        keywords: "missions history list",
        run: goMode("missions"),
      },
      {
        id: "act-team",
        label: "Open Team Directory",
        category: "Action",
        keywords: "team directory agents bots discover",
        run: goMode("discover"),
      },
      
      {
        id: "act-settings",
        label: "Settings",
        category: "Preferences",
        keywords:
          "settings appearance theme providers permissions notifications shortcuts data execution",
        run: () => {
          setPaletteOpen(false);
          setSettingsOpen(true);
        },
      },
    ];

    const q = query.trim().toLowerCase();
    const all = [...missionItems, ...botItems, ...actionItems];
    if (!q) return all.slice(0, 14);
    return all
      .filter((item) =>
        `${item.label} ${item.category} ${item.keywords}`
          .toLowerCase()
          .includes(q),
      )
      .slice(0, 14);
  }, [
    agents,
    missions,
    onOpenMission,
    onSelectHome,
    query,
    selectBot,
    setActiveMode,
    setPaletteOpen,
    setSettingsOpen,
    startNewChat,
  ]);

  useEffect(() => {
    if (activeIndex >= items.length) {
      setActiveIndex(0);
    }
  }, [activeIndex, items.length]);

  if (!paletteOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Search Openbots"
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-20"
      onClick={closeAndRestoreFocus}
    >
      <div
        className="ob-popup w-[min(520px,94%)] rounded-[14px] border border-[var(--ob-edge)] bg-[var(--ob-rail)] p-4 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            e.preventDefault();
            closeAndRestoreFocus();
          } else if (e.key === "ArrowDown" && items.length > 0) {
            e.preventDefault();
            setActiveIndex((i) => (i + 1) % items.length);
          } else if (e.key === "ArrowUp" && items.length > 0) {
            e.preventDefault();
            setActiveIndex((i) => (i - 1 + items.length) % items.length);
          } else if (e.key === "Enter" && items[activeIndex]) {
            e.preventDefault();
            items[activeIndex].run();
          }
        }}
      >
        <div className="mb-3 flex items-center justify-between">
          <strong className="text-[14px] font-semibold text-[var(--ob-ink)]">
            Search Openbots
          </strong>
          <button
            type="button"
            aria-label="Close search"
            onClick={closeAndRestoreFocus}
            className="rounded-md p-1 text-[var(--ob-mut)] hover:bg-[var(--ob-hover)] hover:text-[var(--ob-ink)]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mb-3 flex items-center gap-2 rounded-[8px] border border-[var(--ob-edge)] bg-[var(--ob-well)] px-3 py-2">
          <Search className="h-4 w-4 text-[var(--ob-mut)]" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIndex(0);
            }}
            placeholder="Search missions, bots, settings and actions"
            aria-label="Search missions, bots, settings and actions"
            className="min-w-0 flex-1 bg-transparent text-[13px] text-[var(--ob-ink)] placeholder:text-[var(--ob-mut)] focus:outline-none"
          />
          <kbd className="rounded border border-[var(--ob-line)] px-1.5 py-0.5 text-[10px] text-[var(--ob-mut)]">
            Esc
          </kbd>
        </div>

        <div
          role="listbox"
          aria-label="Search results"
          className="max-h-72 overflow-y-auto"
        >
          {items.length === 0 ? (
            <p className="px-2 py-4 text-center text-[12px] text-[var(--ob-mut)]">
              No matches
            </p>
          ) : (
            items.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                role="option"
                aria-selected={idx === activeIndex}
                onClick={item.run}
                className={`flex w-full items-center justify-between gap-2 rounded-[7px] px-2.5 py-2 text-left text-[13px] transition-colors ${
                  idx === activeIndex
                    ? "bg-[var(--ob-soft)] text-[var(--ob-accent)]"
                    : "text-[var(--ob-ink)] hover:bg-[var(--ob-hover)]"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2 truncate">
                  {item.seed && <BotSprite seed={item.seed} size={18} />}
                  <span className="truncate">{item.label}</span>
                </span>
                <small className="flex-none text-[11px] text-[var(--ob-mut)]">
                  {item.category}
                </small>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
