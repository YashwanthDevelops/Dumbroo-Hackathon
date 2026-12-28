export async function requestJson<T>(
  url: string,
  init?: RequestInit,
  errorPrefix?: string,
): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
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
