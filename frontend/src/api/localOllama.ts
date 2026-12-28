export const DEFAULT_LOCAL_OLLAMA_URL = "http://localhost:11434";

export interface BrowserLocalModel {
  name: string;
  sizeBytes?: number;
  parameterSize?: string;
  family?: string;
}

export interface BrowserOllamaProbeResult {
  url: string;
  available: boolean;
  isLoopback: boolean;
  models: BrowserLocalModel[];
  error?: string;
}

export function normalizeOllamaUrl(raw?: string | null): string {
  const trimmed = (raw ?? "").trim().replace(/\/+$/, "");
  return trimmed || DEFAULT_LOCAL_OLLAMA_URL;
}

export function isLoopbackUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.toLowerCase();
    return host === "localhost" || host === "127.0.0.1" || host === "::1" || host === "[::1]";
  } catch {
    return true;
  }
}

export function isHostedOrigin(): boolean {
  if (typeof window === "undefined") return false;
  const host = window.location.hostname.toLowerCase();
  return host !== "localhost" && host !== "127.0.0.1" && host !== "::1";
}

/**
 * Probe Ollama directly from the user's browser (their own machine or a custom tunnel URL).
 * Requires OLLAMA_ORIGINS to permit this web origin when running from a hosted URL.
 */
export async function probeBrowserOllama(
  rawUrl?: string | null,
  timeoutMs = 2200,
): Promise<BrowserOllamaProbeResult> {
  const url = normalizeOllamaUrl(rawUrl);
  const loopback = isLoopbackUrl(url);
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const res = await fetch(`${url}/api/tags`, {
      method: "GET",
      signal: controller.signal,
    });
    if (!res.ok) {
      return {
        url,
        available: false,
        isLoopback: loopback,
        models: [],
        error: `HTTP ${res.status} from ${url}`,
      };
    }
    const payload = (await res.json()) as {
      models?: Array<{
        name?: string;
        model?: string;
        size?: number;
        details?: { parameter_size?: string; family?: string };
      }>;
    };
    const models: BrowserLocalModel[] = (payload.models ?? [])
      .map((item) => ({
        name: String(item.name || item.model || "").trim(),
        sizeBytes: item.size,
        parameterSize: item.details?.parameter_size,
        family: item.details?.family,
      }))
      .filter((m) => m.name && !/embed/i.test(m.name));

    return {
      url,
      available: true,
      isLoopback: loopback,
      models,
    };
  } catch (err) {
    const msg =
      err instanceof Error && err.name === "AbortError"
        ? `Timed out reaching ${url}`
        : `Could not reach ${url}. Start Ollama with OLLAMA_ORIGINS="*" or enter a tunnel URL.`;
    return {
      url,
      available: false,
      isLoopback: loopback,
      models: [],
      error: msg,
    };
  } finally {
    window.clearTimeout(timer);
  }
}

export async function testBrowserOllamaModel(
  rawUrl: string,
  model: string,
): Promise<{ ok: boolean; reply?: string; error?: string; latencyMs: number }> {
  const url = normalizeOllamaUrl(rawUrl);
  const t0 = performance.now();
  try {
    const res = await fetch(`${url}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        stream: false,
        messages: [{ role: "user", content: "Reply with OK in 3 words or fewer." }],
      }),
    });
    const latencyMs = Math.round(performance.now() - t0);
    if (!res.ok) {
      return { ok: false, error: `HTTP ${res.status}`, latencyMs };
    }
    const data = (await res.json()) as { message?: { content?: string } };
    return {
      ok: true,
      reply: (data.message?.content ?? "OK").trim().slice(0, 120),
      latencyMs,
    };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : String(err),
      latencyMs: Math.round(performance.now() - t0),
    };
  }
}
