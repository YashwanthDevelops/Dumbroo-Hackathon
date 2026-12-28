import { Check, ChevronDown, Laptop, RefreshCw, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { civitasApi } from "../api/civitasClient";
import {
  isHostedOrigin,
  isLoopbackUrl,
  normalizeOllamaUrl,
  probeBrowserOllama,
} from "../api/localOllama";
import { useOpenbotsStore } from "../store/useOpenbotsStore";
import type { ProviderKind } from "../types/civitas";

export type PickerModel = {
  provider: ProviderKind;
  name: string;
  /** Where this model lives: cloud API, server-local Ollama, user's own device Ollama, or keyless tools */
  origin: "gemini" | "api" | "device" | "server-local" | "keyless";
  /** Optional custom/tunnel Ollama URL to send to the backend */
  ollamaUrl?: string;
  /** True when discovered directly from localhost in the browser on a hosted HTTPS page (needs tunnel for cloud missions) */
  loopbackOnHosted?: boolean;
};

const offline: PickerModel = {
  provider: "keyless",
  name: "Local tools",
  origin: "keyless",
};

const modelKey = (model: PickerModel) =>
  model.origin === "device"
    ? `device:${model.name}`
    : `${model.provider}:${model.name}`;

const badgeLabel = (model: PickerModel) => {
  if (model.origin === "gemini") return "Gemini";
  if (model.origin === "device") return "Your device";
  if (model.origin === "server-local") return "Local";
  if (model.origin === "api") {
    return model.provider === "openai" ? "OpenAI" : "API";
  }
  return "";
};

const pendingByKey = new Map<string, Promise<PickerModel[]>>();

function fetchCatalog(localOllamaUrl: string, enableBrowserLocal: boolean): Promise<PickerModel[]> {
  const normalizedUrl = normalizeOllamaUrl(localOllamaUrl);
  const remoteOllamaUrl = !isLoopbackUrl(normalizedUrl) ? normalizedUrl : undefined;
  const cacheKey = `${normalizedUrl}|${enableBrowserLocal}`;
  const existing = pendingByKey.get(cacheKey);
  if (existing) return existing;

  const probeTimeoutMs = isLoopbackUrl(normalizedUrl) ? 2500 : 8000;
  const promise = (async () => {
    const [serverReport, browserProbe] = await Promise.all([
      civitasApi.discoverModels(remoteOllamaUrl ? 8 : 3, true, remoteOllamaUrl).catch(() => null),
      enableBrowserLocal ? probeBrowserOllama(normalizedUrl, probeTimeoutMs) : Promise.resolve(null),
    ]);

    const available: PickerModel[] = [];

    if (serverReport) {
      for (const m of serverReport.models) {
        if (!m.available || /embed/i.test(m.name)) continue;
        if (m.provider === "gemini") {
          available.push({ provider: "gemini", name: m.name, origin: "gemini" });
        } else if (m.provider === "ollama") {
          available.push({
            provider: "ollama",
            name: m.name,
            origin: remoteOllamaUrl ? "device" : "server-local",
            ollamaUrl: remoteOllamaUrl,
          });
        } else if (m.provider !== "keyless") {
          available.push({ provider: m.provider, name: m.name, origin: "api" });
        }
      }

      for (const p of serverReport.optional_providers) {
        if (p.configured && p.provider !== "keyless" && !available.some((m) => m.provider === p.provider)) {
          available.push({
            provider: p.provider,
            name: p.default_model,
            origin: p.provider === "gemini" ? "gemini" : "api",
          });
        }
      }
    }

    if (browserProbe?.available) {
      const hostedLoopback = browserProbe.isLoopback && isHostedOrigin();
      for (const localModel of browserProbe.models) {
        const alreadyListed = available.some(
          (m) => m.provider === "ollama" && m.name === localModel.name,
        );
        if (!alreadyListed) {
          available.push({
            provider: "ollama",
            name: localModel.name,
            origin: "device",
            ollamaUrl: browserProbe.isLoopback ? undefined : browserProbe.url,
            loopbackOnHosted: hostedLoopback,
          });
        }
      }
    }

    // Prioritize Gemini default first, then other Gemini, other APIs, user device, server local
    const rank = (m: PickerModel): number => {
      if (m.origin === "gemini" && m.name === "gemini-3.5-flash-lite") return 0;
      if (m.origin === "gemini") return 1;
      if (m.origin === "api") return 2;
      if (m.origin === "device") return 3;
      return 4;
    };

    const deduped = [...new Map(available.map((m) => [modelKey(m), m])).values()];
    deduped.sort((a, b) => rank(a) - rank(b));
    return deduped;
  })().finally(() => {
    pendingByKey.delete(cacheKey);
  });

  pendingByKey.set(cacheKey, promise);
  return promise;
}

export function useModelPicker() {
  const { preferences, updatePreferences, setSettingsOpen } = useOpenbotsStore();
  const [models, setModels] = useState<PickerModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [revision, refresh] = useState(0);

  const localUrl = preferences.localOllamaUrl || "http://localhost:11434";
  const enableBrowserLocal = preferences.enableBrowserLocalModels ?? true;

  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchCatalog(localUrl, enableBrowserLocal)
      .then((items) => {
        if (active) {
          setModels(items);
          setError(false);
        }
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [revision, localUrl, enableBrowserLocal]);

  const preference = preferences.modelProvider;
  const geminiDefault =
    models.find((m) => m.origin === "gemini" && m.name === "gemini-3.5-flash-lite") ??
    models.find((m) => m.origin === "gemini");

  const explicitDeviceModel: PickerModel | undefined =
    preferences.modelId?.startsWith("device:")
      ? (() => {
          const name = preferences.modelId.slice("device:".length);
          const normalized = normalizeOllamaUrl(localUrl);
          const loopback = isLoopbackUrl(normalized);
          return {
            provider: "ollama",
            name,
            origin: "device",
            ollamaUrl: loopback ? undefined : normalized,
            loopbackOnHosted: loopback && isHostedOrigin(),
          };
        })()
      : undefined;

  const selected =
    preference === "keyless"
      ? offline
      : preferences.modelId
        ? models.find(
            (m) =>
              modelKey(m) === preferences.modelId ||
              `${m.provider}:${m.name}` === preferences.modelId,
          ) ?? explicitDeviceModel
        : preference === "local"
          ? models.find((m) => m.provider === "ollama") ?? geminiDefault ?? models[0]
          : geminiDefault ?? models.find((m) => m.origin === "api") ?? models[0];

  const unavailable = Boolean(preferences.modelId && !selected && !loading);
  const model = selected ?? offline;

  function choose(item: PickerModel) {
    updatePreferences({
      modelId: item === offline ? "" : modelKey(item),
      modelProvider:
        item.provider === "keyless"
          ? "keyless"
          : item.provider === "ollama"
            ? "local"
            : "cloud",
    });
  }

  return {
    models,
    model,
    loading,
    error,
    choose,
    unavailable,
    refresh: () => refresh((n) => n + 1),
    openLocalModelSettings: () => setSettingsOpen(true, "Local Models"),
  };
}

export function ModelPicker({ picker }: { picker: ReturnType<typeof useModelPicker> }) {
  const { model, models, loading, error, choose, unavailable, refresh, openLocalModelSettings } =
    picker;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [above, setAbove] = useState(false);

  useEffect(() => {
    if (!open) return;
    input.current?.focus({ preventScroll: true });
    const dismiss = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);

  function item(m: PickerModel) {
    const badge = badgeLabel(m);
    const isSelected = modelKey(m) === modelKey(model) && !unavailable;
    return (
      <button
        type="button"
        key={modelKey(m)}
        role="option"
        aria-selected={isSelected}
        onClick={() => {
          choose(m);
          setOpen(false);
          trigger.current?.focus();
        }}
      >
        <span>{m.name}</span>
        {badge && <small>{badge}</small>}
        {isSelected && <Check size={15} />}
      </button>
    );
  }

  const matches = models.filter(
    (m) =>
      m.name.toLowerCase().includes(query.trim().toLowerCase()) ||
      badgeLabel(m).toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <div
      ref={root}
      className="model-picker"
      onKeyDown={(e) => {
        if (!open) return;
        if (e.key === "Escape") {
          e.stopPropagation();
          e.preventDefault();
          setOpen(false);
          trigger.current?.focus();
        }
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          const items = Array.from(
            root.current!.querySelectorAll<HTMLButtonElement>("[role=option]"),
          );
          const index = items.indexOf(document.activeElement as HTMLButtonElement);
          if (items.length)
            items[
              index < 0
                ? e.key === "ArrowDown"
                  ? 0
                  : items.length - 1
                : (index + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length
            ].focus();
        }
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <button
        type="button"
        ref={trigger}
        className="model-trigger"
        aria-label="Choose model"
        aria-expanded={open}
        aria-haspopup="listbox"
        onClick={() => {
          const rect = trigger.current!.getBoundingClientRect();
          setAbove(rect.top > window.innerHeight - rect.bottom);
          setQuery("");
          setOpen(!open);
        }}
      >
        <span>
          {loading ? "Finding models..." : unavailable ? "Choose model" : model.name}
        </span>
        {!loading && !unavailable && badgeLabel(model) && (
          <small>{badgeLabel(model)}</small>
        )}
        <ChevronDown size={15} />
      </button>
      {open && (
        <div className="model-menu ob-popup" data-above={above}>
          <div className="model-search">
            <Search size={16} />
            <input
              ref={input}
              placeholder="Search models (Gemini, local...)"
              aria-label="Search models"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <button type="button" aria-label="Refresh models" onClick={refresh}>
              <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
            </button>
          </div>
          <div role="listbox" aria-label="Models">
            {matches.map(item)}
            {!matches.length && (
              <p>
                {loading
                  ? "Finding models..."
                  : error
                    ? "Could not load models. Try refresh."
                    : query
                      ? "No matching models"
                      : "No models connected"}
              </p>
            )}
            {!query && item(offline)}
            {!query && (
              <button
                type="button"
                role="option"
                aria-selected={false}
                onClick={() => {
                  setOpen(false);
                  openLocalModelSettings();
                }}
              >
                <span className="inline-flex items-center gap-1.5">
                  <Laptop size={14} />
                  Connect your local model...
                </span>
                <small>Ollama</small>
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
