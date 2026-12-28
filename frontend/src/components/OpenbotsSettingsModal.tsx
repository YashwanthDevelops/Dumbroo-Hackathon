import { ModelPicker, useModelPicker } from "./ModelPicker";
import { useEffect, useRef, useState } from "react";
import {
  Monitor,
  SlidersHorizontal,
  Bell,
  Keyboard,
  Laptop,
  X,
  Check,
  ChevronDown,
  RefreshCw,
} from "lucide-react";
import {
  DEFAULT_LOCAL_OLLAMA_URL,
  isHostedOrigin,
  isLoopbackUrl,
  normalizeOllamaUrl,
  probeBrowserOllama,
  testBrowserOllamaModel,
  type BrowserOllamaProbeResult,
} from "../api/localOllama";
import { useOpenbotsStore, type OpenbotsPreferences } from "../store/useOpenbotsStore";

const sections = [
  ["General", Monitor],
  ["Local Models", Laptop],
  ["Missions", SlidersHorizontal],
  ["Preferences", Bell],
  ["Shortcuts", Keyboard],
] as const;

function Choice({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Record<string, string>;
  value: string;
  onChange: (value: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [above, setAbove] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const keys = Object.keys(options);
  function show() {
    const button = trigger.current;
    if (!button) return;
    const bounds = button.getBoundingClientRect();
    const limit = button.closest("dialog")?.getBoundingClientRect().bottom ?? window.innerHeight;
    setAbove(limit - bounds.bottom < keys.length * 40 + 20 && bounds.top > keys.length * 40);
    setOpen(true);
  }
  useEffect(() => {
    if (open)
      list.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')?.focus({
        preventScroll: true,
      });
  }, [open]);
  function close() {
    setOpen(false);
    trigger.current?.focus({ preventScroll: true });
  }
  return (
    <div className="ob-choice-row">
      <span>{label}</span>
      <div
        className="ob-choice"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
        }}
        onKeyDown={(event) => {
          if (open && event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            close();
            return;
          }
          if (!["ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
          event.preventDefault();
          if (!open) {
            show();
            return;
          }
          const buttons = Array.from(list.current?.querySelectorAll("button") ?? []);
          const current = buttons.indexOf(document.activeElement as HTMLButtonElement);
          const next =
            event.key === "Home"
              ? 0
              : event.key === "End"
                ? buttons.length - 1
                : (current + (event.key === "ArrowDown" ? 1 : -1) + buttons.length) %
                  buttons.length;
          buttons[next]?.focus();
        }}
      >
        <button
          type="button"
          ref={trigger}
          className="ob-choice-trigger"
          aria-label={label}
          aria-haspopup="listbox"
          aria-expanded={open}
          onClick={() => (open ? close() : show())}
        >
          {options[value]}
          <ChevronDown size={15} />
        </button>
        {open && (
          <div className="ob-choice-list" ref={list} role="listbox" aria-label={label} data-above={above}>
            {keys.map((key) => (
              <button
                type="button"
                key={key}
                role="option"
                tabIndex={-1}
                aria-selected={key === value}
                onClick={() => {
                  onChange(key);
                  close();
                }}
              >
                {options[key]}
                {key === value && <Check size={15} />}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ModelSetting() {
  const picker = useModelPicker();
  return (
    <div className="ob-choice-row">
      <span>Model</span>
      <ModelPicker picker={picker} />
    </div>
  );
}

function LocalModelsPanel() {
  const { preferences, updatePreferences, setSettingsOpen } = useOpenbotsStore();
  const [urlDraft, setUrlDraft] = useState(
    preferences.localOllamaUrl || DEFAULT_LOCAL_OLLAMA_URL,
  );
  const [probing, setProbing] = useState(false);
  const [probe, setProbe] = useState<BrowserOllamaProbeResult | null>(null);
  const [testingModel, setTestingModel] = useState<string | null>(null);
  const [testNote, setTestNote] = useState<string | null>(null);

  const hosted = isHostedOrigin();

  const scan = async (targetUrl?: string) => {
    const resolved = normalizeOllamaUrl(targetUrl ?? urlDraft);
    setProbing(true);
    setTestNote(null);
    updatePreferences({ localOllamaUrl: resolved, enableBrowserLocalModels: true });
    const result = await probeBrowserOllama(resolved, isLoopbackUrl(resolved) ? 3000 : 8000);
    setProbe(result);
    setProbing(false);
  };

  useEffect(() => {
    void scan(preferences.localOllamaUrl || DEFAULT_LOCAL_OLLAMA_URL);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleTest = async (modelName: string) => {
    setTestingModel(modelName);
    setTestNote(null);
    const res = await testBrowserOllamaModel(urlDraft, modelName);
    setTestingModel(null);
    setTestNote(
      res.ok
        ? `${modelName} responded in ${res.latencyMs}ms: "${res.reply}"`
        : `Test failed (${res.error})`,
    );
  };

  return (
    <div className="space-y-4 text-sm">
      <p className="text-[var(--ob-sub)]">
        Use cloud <strong>Gemini</strong> by default, or connect <strong>Ollama</strong> running on your
        own computer so your local models appear in the model picker.
      </p>

      <label>
        Detect models on this device
        <input
          type="checkbox"
          role="switch"
          checked={preferences.enableBrowserLocalModels ?? true}
          onChange={(e) =>
            updatePreferences({ enableBrowserLocalModels: e.target.checked })
          }
        />
      </label>

      <div className="space-y-1.5">
        <div className="text-xs font-medium text-[var(--ob-sub)]">
          Your Ollama endpoint (localhost or tunnel URL)
        </div>
        <div className="flex gap-2">
          <input
            type="url"
            value={urlDraft}
            onChange={(e) => setUrlDraft(e.target.value)}
            placeholder="http://localhost:11434 or https://xxx.trycloudflare.com"
            className="flex-1 rounded-lg border border-[var(--ob-line)] bg-[var(--ob-bg)] px-3 py-1.5 text-sm text-[var(--ob-ink)] outline-none focus:border-[var(--ob-accent)]"
          />
          <button
            type="button"
            onClick={() => void scan(urlDraft)}
            disabled={probing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--ob-line)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--ob-surface-2)] disabled:opacity-60"
          >
            <RefreshCw size={13} className={probing ? "animate-spin" : ""} />
            Scan
          </button>
        </div>
      </div>

      {probe && (
        <div className="rounded-lg border border-[var(--ob-line)] bg-[var(--ob-bg)] p-3 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium">
              {probe.available
                ? `Connected to ${probe.url} (${probe.models.length} model${probe.models.length === 1 ? "" : "s"})`
                : `Not connected (${probe.url})`}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                probe.available
                  ? "bg-emerald-500/15 text-emerald-400"
                  : "bg-amber-500/15 text-amber-400"
              }`}
            >
              {probe.available ? "Online" : "Offline"}
            </span>
          </div>

          {probe.error && <p className="text-xs text-[var(--ob-sub)]">{probe.error}</p>}

          {probe.available && probe.models.length > 0 && (
            <div className="space-y-1.5 pt-1">
              {probe.models.slice(0, 8).map((m) => (
                <div
                  key={m.name}
                  className="flex items-center justify-between gap-2 rounded-md border border-[var(--ob-line)] px-2.5 py-1.5 text-xs"
                >
                  <span className="truncate font-mono">{m.name}</span>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => void handleTest(m.name)}
                      disabled={testingModel === m.name}
                      className="rounded border border-[var(--ob-line)] px-2 py-0.5 text-[11px] hover:bg-[var(--ob-surface-2)]"
                    >
                      {testingModel === m.name ? "Testing..." : "Test"}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        const resolved = normalizeOllamaUrl(urlDraft);
                        updatePreferences({
                          localOllamaUrl: resolved,
                          enableBrowserLocalModels: true,
                          modelId: `device:${m.name}`,
                          modelProvider: "local",
                        });
                        setSettingsOpen(false);
                      }}
                      className="rounded bg-[var(--ob-accent)] px-2 py-0.5 text-[11px] font-medium text-white"
                    >
                      {preferences.modelId === `device:${m.name}` ? "Active ✓" : "Use"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {testNote && (
            <p className="text-xs text-emerald-400">{testNote}</p>
          )}
        </div>
      )}

      {hosted && isLoopbackUrl(urlDraft) && (
        <div className="rounded-lg border border-[var(--ob-line)] bg-[var(--ob-bg)] p-3 space-y-2 text-xs text-[var(--ob-sub)]">
          <p className="font-medium text-[var(--ob-ink)]">
            How to connect your machine&apos;s Ollama to the hosted site:
          </p>
          <p>
            1. Allow browser discovery on your machine:
            <br />
            <code className="mt-1 inline-block rounded bg-[var(--ob-surface-2)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--ob-ink)]">
              OLLAMA_ORIGINS=&quot;*&quot; ollama serve
            </code>
          </p>
          <p>
            2. To run full multi-agent missions on your local GPU from Vercel, expose Ollama with a
            tunnel and paste the HTTPS URL above:
            <br />
            <code className="mt-1 inline-block rounded bg-[var(--ob-surface-2)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--ob-ink)]">
              cloudflared tunnel --url http://localhost:11434
            </code>
          </p>
        </div>
      )}
    </div>
  );
}

export function OpenbotsSettingsModal() {
  const { settingsOpen, settingsSection, setSettingsOpen, preferences, updatePreferences } =
    useOpenbotsStore();
  const [section, setSection] = useState(settingsSection || "General");
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (settingsOpen && settingsSection) {
      setSection(settingsSection);
    }
  }, [settingsOpen, settingsSection]);

  useEffect(() => {
    const el = dialog.current;
    if (!el || !settingsOpen) return;
    el.showModal();
    return () => el.close();
  }, [settingsOpen]);

  if (!settingsOpen) return null;
  const close = () => setSettingsOpen(false);
  function choice(
    key: Exclude<
      keyof OpenbotsPreferences,
      "defaultPreviewPlan" | "modelId" | "localOllamaUrl" | "enableBrowserLocalModels"
    >,
    label: string,
    options: Record<string, string>,
  ) {
    return (
      <Choice
        label={label}
        options={options}
        value={preferences[key]}
        onChange={(value) => updatePreferences({ [key]: value })}
      />
    );
  }
  return (
    <dialog
      ref={dialog}
      className="ob-settings"
      aria-label="Openbots Settings"
      onCancel={close}
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div className="ob-settings-inner">
        <nav aria-label="Settings categories">
          <strong>Settings</strong>
          {sections.map(([name, Icon]) => (
            <button
              key={name}
              aria-current={section === name ? "page" : undefined}
              onClick={() => setSection(name)}
            >
              <Icon size={17} />
              {name}
            </button>
          ))}
          <select
            aria-label="Settings category"
            value={section}
            onChange={(event) => setSection(event.target.value)}
          >
            {sections.map(([name]) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </nav>
        <section key={section}>
          <header>
            <h2>{section}</h2>
            <button aria-label="Close settings" onClick={close}>
              <X size={19} />
            </button>
          </header>
          {section === "General" && (
            <>
              {choice("appearance", "Appearance", {
                graphite: "Dark",
                light: "Light",
                contrast: "High contrast",
              })}
              <ModelSetting />
              {choice("notifications", "Notifications", {
                decisions: "Decisions only",
                all: "All updates",
                off: "Off",
              })}
            </>
          )}
          {section === "Local Models" && <LocalModelsPanel />}
          {section === "Missions" && (
            <>
              {choice("executionStyle", "Execution", {
                parallel: "Parallel",
                sequential: "Sequential",
              })}
              <label>
                Review plans before launch
                <input
                  type="checkbox"
                  role="switch"
                  checked={preferences.defaultPreviewPlan}
                  onChange={(e) =>
                    updatePreferences({ defaultPreviewPlan: e.target.checked })
                  }
                />
              </label>
              {choice("permissions", "Permissions", {
                ask: "Ask first",
                supervised: "Supervised",
                readonly: "Read only",
              })}
            </>
          )}
          {section === "Preferences" && (
            <>
              {choice("dataRetention", "Data management", {
                keep: "Keep history",
                session: "Session only",
              })}
              <p>
                Preferences are saved in this browser. Changing them does not delete existing
                missions.
              </p>
            </>
          )}
          {section === "Shortcuts" &&
            [
              ["Search", "Ctrl / Cmd + K"],
              ["Mention a bot", "@"],
              ["Send", "Enter"],
              ["New line", "Shift + Enter"],
              ["Close", "Esc"],
            ].map(([action, key]) => (
              <div className="ob-key" key={action}>
                {action}
                <kbd>{key}</kbd>
              </div>
            ))}
        </section>
      </div>
    </dialog>
  );
}
