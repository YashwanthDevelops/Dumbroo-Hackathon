const TRANSIENT_STATUSES = new Set([502, 503, 504, 520, 521, 522, 523, 524]);
const MAX_TRANSIENT_RETRIES = 3;

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function requestJson<T>(
  url: string,
  init?: RequestInit,
  errorPrefix?: string,
): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const isIdempotent = method === "GET" || method === "HEAD";
  const maxAttempts = 1 + MAX_TRANSIENT_RETRIES;

  let res: Response | null = null;
  let lastNetworkError: unknown = null;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      res = await fetch(url, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(init?.headers ?? {}),
        },
      });
      lastNetworkError = null;
      if (res.ok || !TRANSIENT_STATUSES.has(res.status) || attempt === maxAttempts) {
        break;
      }
    } catch (err) {
      lastNetworkError = err;
      if (!isIdempotent || attempt === maxAttempts) {
        throw err;
      }
    }
    await sleep(600 * attempt);
  }

  if (!res) {
    throw lastNetworkError ?? new Error("Network request failed");
  }

  if (!res.ok) {
    let detail = await res.text().catch(() => "");
    try {
      const parsed = JSON.parse(detail) as { detail?: string };
      if (parsed.detail) detail = parsed.detail;
    } catch {
    }
    const message = detail || res.statusText || `HTTP ${res.status}`;
    throw new Error(errorPrefix ? `${errorPrefix} ${res.status}: ${message}` : message);
  }
  return (await res.json()) as T;
}
