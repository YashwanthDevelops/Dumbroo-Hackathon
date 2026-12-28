from __future__ import annotations

import json
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import httpx
from pydantic_core import from_json

from backend.civitas.runtime_models import (
    BenchmarkCheckResult,
    ConcurrencyBenchmark,
    DiscoveredModel,
    ModelBenchmarkReport,
    ModelDiscoveryReport,
    OptionalProviderStatus,
    ProviderKind,
    ReliabilitySummary,
)


DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_COMPATIBLE_MODEL = "gpt-4o-mini"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def get_ollama_url() -> str:
    return (os.getenv("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_URL).rstrip("/")


def default_live_provider() -> ProviderKind:
    if (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip():
        return "gemini"
    return "ollama"


def validate_user_ollama_url(raw_url: str | None) -> str | None:
    """Validate an optional user-supplied Ollama base URL (local or tunnel)."""
    if not raw_url or not raw_url.strip():
        return None
    cleaned = raw_url.strip().rstrip("/")
    from urllib.parse import urlparse

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ProviderError("invalid_url", "Local model URL must start with http:// or https://.")
    host = (parsed.hostname or "").lower()
    blocked_hosts = {"169.254.169.254", "metadata.google.internal", "metadata.goog"}
    if host in blocked_hosts or host.startswith("169.254."):
        raise ProviderError("invalid_url", "Blocked metadata endpoint for local model URL.")
    return cleaned


class ProviderError(Exception):
    def __init__(
        self,
        error_code: str,
        message: str,
        *,
        latency_ms: float = 0.0,
        raw_output: str | None = None,
        actual_model: str | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.latency_ms = latency_ms
        self.raw_output = raw_output
        self.actual_model = actual_model


@dataclass
class ProviderJSONResult:
    provider: ProviderKind
    actual_model: str
    raw_content: str
    parsed: dict[str, Any]
    latency_ms: float
    load_duration_ms: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if not text:
        raise ValueError("Model returned empty output.")
    # Strip optional markdown code fences if a provider wrapped JSON.
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # Gemini sometimes emits literal line breaks inside a Markdown answer.
        # Keep plans, tool requests and other structured payloads strict.
        parsed = json.loads(text, strict=False)
        if not (isinstance(parsed, dict) and set(parsed) == {"answer"}
                and isinstance(parsed["answer"], str)
                and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", parsed["answer"])):
            raise
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object, got {type(parsed).__name__}.")
    return parsed


def _optional_provider_statuses() -> list[OptionalProviderStatus]:
    openai_key = bool((os.getenv("OPENAI_API_KEY") or "").strip())
    gemini_key = bool((os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip())
    compat_key = bool((os.getenv("OPENAI_COMPATIBLE_API_KEY") or "").strip())
    compat_url = (os.getenv("OPENAI_COMPATIBLE_BASE_URL") or "").strip() or None
    compat_model = (os.getenv("OPENAI_COMPATIBLE_MODEL") or DEFAULT_COMPATIBLE_MODEL).strip()

    return [
        OptionalProviderStatus(
            provider="keyless",
            configured=True,
            default_model="keyless-deterministic",
            base_url="local://in-process",
            credential_env_vars=[],
            summary="Always available offline for deterministic computation and verification.",
        ),
        OptionalProviderStatus(
            provider="openai",
            configured=openai_key,
            default_model=os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
            base_url="https://api.openai.com/v1",
            credential_env_vars=["OPENAI_API_KEY"],
            summary=(
                "Server-side OPENAI_API_KEY configured."
                if openai_key
                else "Not configured. Set OPENAI_API_KEY on the server to enable."
            ),
        ),
        OptionalProviderStatus(
            provider="gemini",
            configured=gemini_key,
            default_model=os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
            base_url="https://generativelanguage.googleapis.com/v1beta",
            credential_env_vars=["GEMINI_API_KEY", "GOOGLE_API_KEY"],
            summary=(
                "Server-side Google Gemini API key configured."
                if gemini_key
                else "Not configured. Set GOOGLE_API_KEY or GEMINI_API_KEY on the server to enable."
            ),
        ),
        OptionalProviderStatus(
            provider="openai_compatible",
            configured=bool(compat_key and compat_url),
            default_model=compat_model,
            base_url=compat_url,
            credential_env_vars=["OPENAI_COMPATIBLE_API_KEY", "OPENAI_COMPATIBLE_BASE_URL"],
            summary=(
                f"Configured against server-side base URL ({compat_url})."
                if (compat_key and compat_url)
                else "Not configured. Set OPENAI_COMPATIBLE_API_KEY and OPENAI_COMPATIBLE_BASE_URL on the server."
            ),
        ),
    ]


def _api_model_names(status: OptionalProviderStatus, timeout: float) -> list[str]:
    """List text generation models without sending prompts or exposing credentials."""
    if not status.configured or status.provider == "keyless" or not status.base_url:
        return []
    key = next((os.getenv(var, "").strip() for var in status.credential_env_vars
                if os.getenv(var, "").strip()), "")
    gemini = status.provider == "gemini"
    headers = {"x-goog-api-key": key} if gemini else {"Authorization": f"Bearer {key}"}
    names: list[str] = []
    deadline = time.monotonic() + timeout
    token = None
    try:
        while time.monotonic() < deadline:
            params = {"pageSize": 1000} if gemini else {}
            if token:
                params["pageToken"] = token
            response = httpx.get(status.base_url.rstrip("/") + "/models", headers=headers,
                                 params=params, timeout=max(.1, deadline - time.monotonic()))
            response.raise_for_status()
            payload = response.json()
            for item in payload.get("models" if gemini else "data", []):
                if gemini and "generateContent" not in item.get("supportedGenerationMethods", []):
                    continue
                name = str(item.get("name" if gemini else "id") or "").removeprefix("models/")
                if not name or re.search(r"embed|tts|audio|image|realtime|transcrib|moderation|whisper|dall-e|robotics|computer-use|deep-research", name, re.I):
                    continue
                if status.provider == "openai" and not name.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-", "ft:")):
                    continue
                names.append(name)
            token = payload.get("nextPageToken") if gemini else None
            if not token:
                break
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        pass
    if gemini:
        # Only expose a listed text model. The catalog also contains music and image generators.
        eligible = {name for name in names if re.fullmatch(
            r"gemini-(?:[0-9.]+-)?(?:flash(?:-lite)?|pro)(?:-latest|-preview|-\d+)?", name
        )}
        for name in (status.default_model, "gemini-flash-lite-latest", "gemini-flash-latest", *sorted(eligible)):
            if name in eligible:
                return [name]
        return []
    return sorted(set(names), key=lambda name: (name != status.default_model, name)) or [status.default_model]


def discover_models(
    *,
    ollama_url: str | None = None,
    probe_timeout: float = 3.0,
    include_api: bool = False,
) -> ModelDiscoveryReport:
    url = (ollama_url or get_ollama_url()).rstrip("/")
    models: list[DiscoveredModel] = []
    ollama_available = False
    ollama_error: str | None = None

    try:
        resp = httpx.get(f"{url}/api/tags", timeout=probe_timeout)
        resp.raise_for_status()
        payload = resp.json()
        ollama_available = True
        for item in payload.get("models", []):
            details = item.get("details") or {}
            models.append(
                DiscoveredModel(
                    name=str(item.get("name") or item.get("model") or "unknown"),
                    provider="ollama",
                    size_bytes=item.get("size"),
                    parameter_size=details.get("parameter_size"),
                    quantization=details.get("quantization_level"),
                    context_length=details.get("context_length"),
                    family=details.get("family"),
                    runner=details.get("runner"),
                    capabilities=list(item.get("capabilities") or []),
                    available=True,
                )
            )
    except Exception as exc:
        ollama_error = f"Ollama unreachable at {url}: {exc}"

    providers = _optional_provider_statuses()
    default_gemini = (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    if include_api:
        for status in providers:
            for name in _api_model_names(status, probe_timeout):
                models.append(DiscoveredModel(name=name, provider=status.provider))

    def _model_sort_key(m: DiscoveredModel) -> tuple[int, int, str]:
        if m.provider == "gemini" and m.name == default_gemini:
            return (0, 0, m.name)
        if m.provider == "gemini":
            return (1, 0, m.name)
        if m.provider != "ollama":
            return (2, 0, m.name)
        return (3, 0 if m.name == "qwen3:1.7b" else 1, m.name)

    return ModelDiscoveryReport(
        checked_at=_utc_now(),
        ollama_url=url,
        ollama_available=ollama_available,
        ollama_error=ollama_error,
        models=sorted(models, key=_model_sort_key),
        optional_providers=providers,
    )


def _read_agent_stream(response: httpx.Response, publish: Callable[[str], None]) -> dict[str, Any]:
    """Forward only decoded answer text. The terminal frame owns the usage counters."""
    content = ""
    last = ""
    for line in response.iter_lines():
        if not line.strip():
            continue
        frame = json.loads(line)
        if not isinstance(frame, dict) or frame.get("error"):
            raise ProviderError("provider_error", str(frame.get("error") if isinstance(frame, dict) else "Invalid Ollama frame"))
        content += (frame.get("message") or {}).get("content") or ""
        try:
            partial = from_json(content, allow_partial="trailing-strings")
        except ValueError:
            partial = None  # A JSON escape or multibyte character can span chunks.
        answer = partial.get("answer") if isinstance(partial, dict) else None
        if isinstance(answer, str) and answer != last:
            publish(answer)
            last = answer
        if frame.get("done"):
            if frame.get("done_reason") == "length":
                raise ProviderError("malformed_output", "Agent response exceeded its generation limit.")
            return {**frame, "message": {"content": content}}
    raise ProviderError("unavailable", "Ollama disconnected before the agent completed its response.")


def _call_ollama_json(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float,
    ollama_url: str | None = None,
    on_answer: Callable[[str], None] | None = None,
) -> ProviderJSONResult:
    url = (ollama_url or get_ollama_url()).rstrip("/")
    t0 = time.perf_counter()
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "think": False,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        if on_answer is not None:
            body.update(stream=True, format={
                "type": "object", "properties": {"answer": {"type": "string"}},
                "required": ["answer"], "additionalProperties": False,
            })
            with httpx.stream("POST", f"{url}/api/chat", json=body, timeout=timeout_seconds) as resp:
                if resp.status_code >= 400:
                    resp.read()
                else:
                    try:
                        data = _read_agent_stream(resp, on_answer)
                    except ValueError as exc:
                        raise ProviderError("malformed_output", f"Invalid Ollama stream: {exc}") from exc
        else:
            resp = httpx.post(f"{url}/api/chat", json=body, timeout=timeout_seconds)
    except httpx.TimeoutException as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        raise ProviderError(
            "timeout",
            f"Ollama request timed out after {timeout_seconds:.1f}s for model '{model}': {exc}",
            latency_ms=elapsed,
        ) from exc
    except httpx.HTTPError as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        raise ProviderError(
            "unavailable",
            f"Ollama unreachable at {url}: {exc}",
            latency_ms=elapsed,
        ) from exc

    elapsed = (time.perf_counter() - t0) * 1000.0
    if resp.status_code == 404:
        raise ProviderError(
            "model_unavailable",
            f"Ollama model '{model}' not found (HTTP 404): {resp.text[:300]}",
            latency_ms=elapsed,
        )
    if resp.status_code >= 400:
        raise ProviderError(
            "provider_error",
            f"Ollama HTTP {resp.status_code}: {resp.text[:300]}",
            latency_ms=elapsed,
        )

    try:
        if on_answer is None:
            data = resp.json()
    except ValueError as exc:
        raise ProviderError(
            "malformed_output",
            f"Ollama returned non-JSON HTTP body: {exc}",
            latency_ms=elapsed,
            raw_output=resp.text[:500],
        ) from exc

    actual_model = str(data.get("model") or model)
    message = data.get("message") or {}
    raw_content = str(message.get("content") or "")
    load_ns = data.get("load_duration")
    load_ms = (float(load_ns) / 1_000_000.0) if isinstance(load_ns, (int, float)) else None
    p_tok = data.get("prompt_eval_count")
    c_tok = data.get("eval_count")
    prompt_tokens = int(p_tok) if isinstance(p_tok, int) else None
    completion_tokens = int(c_tok) if isinstance(c_tok, int) else None
    total_tokens = (
        prompt_tokens + completion_tokens
        if prompt_tokens is not None and completion_tokens is not None
        else None
    )

    try:
        parsed = _extract_json_object(raw_content)
    except ValueError as exc:
        raise ProviderError(
            "malformed_output",
            f"Model '{actual_model}' returned malformed JSON: {exc}",
            latency_ms=elapsed,
            raw_output=raw_content[:500],
            actual_model=actual_model,
        ) from exc

    return ProviderJSONResult(
        provider="ollama",
        actual_model=actual_model,
        raw_content=raw_content,
        parsed=parsed,
        latency_ms=round(elapsed, 2),
        load_duration_ms=round(load_ms, 2) if load_ms is not None else None,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
    )


def _call_openai_compat_json(
    *,
    provider: ProviderKind,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float,
) -> ProviderJSONResult:
    t0 = time.perf_counter()
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        resp = httpx.post(endpoint, headers=headers, json=body, timeout=timeout_seconds)
    except httpx.TimeoutException as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        raise ProviderError(
            "timeout",
            f"{provider} request timed out after {timeout_seconds:.1f}s.",
            latency_ms=elapsed,
        ) from exc
    except httpx.HTTPError as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        raise ProviderError(
            "unavailable",
            f"{provider} request failed: {exc}",
            latency_ms=elapsed,
        ) from exc

    elapsed = (time.perf_counter() - t0) * 1000.0
    if resp.status_code >= 400:
        raise ProviderError(
            "provider_error",
            f"{provider} HTTP {resp.status_code}: {resp.text[:300]}",
            latency_ms=elapsed,
        )

    data = resp.json()
    actual_model = str(data.get("model") or model)
    choices = data.get("choices") or []
    raw_content = str(((choices[0] if choices else {}).get("message") or {}).get("content") or "")
    usage = data.get("usage") or {}
    p_tok = usage.get("prompt_tokens")
    c_tok = usage.get("completion_tokens")
    t_tok = usage.get("total_tokens")

    try:
        parsed = _extract_json_object(raw_content)
    except ValueError as exc:
        raise ProviderError(
            "malformed_output",
            f"Model '{actual_model}' returned malformed JSON: {exc}",
            latency_ms=elapsed,
            raw_output=raw_content[:500],
            actual_model=actual_model,
        ) from exc

    return ProviderJSONResult(
        provider=provider,
        actual_model=actual_model,
        raw_content=raw_content,
        parsed=parsed,
        latency_ms=round(elapsed, 2),
        prompt_tokens=int(p_tok) if isinstance(p_tok, int) else None,
        completion_tokens=int(c_tok) if isinstance(c_tok, int) else None,
        total_tokens=int(t_tok) if isinstance(t_tok, int) else None,
    )


def _call_gemini_json(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float,
) -> ProviderJSONResult:
    t0 = time.perf_counter()
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    try:
        for attempt in range(3):
            remaining = timeout_seconds - (time.perf_counter() - t0)
            if remaining <= 0:
                raise httpx.TimeoutException("Gemini request deadline exceeded")
            resp = httpx.post(endpoint, params={"key": api_key}, json=body, timeout=remaining)
            if resp.status_code != 503 or attempt == 2:
                break
            retry_after = resp.headers.get("Retry-After", "")
            delay = int(retry_after) if retry_after.isdecimal() and len(retry_after) < 10 else 2 ** attempt
            if delay > 8 or time.perf_counter() - t0 + delay >= timeout_seconds:
                break
            time.sleep(delay)
    except httpx.TimeoutException as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        raise ProviderError(
            "timeout",
            f"Gemini request timed out after {timeout_seconds:.1f}s.",
            latency_ms=elapsed,
        ) from exc
    except httpx.HTTPError as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        raise ProviderError(
            "unavailable",
            f"Gemini request failed: {exc}",
            latency_ms=elapsed,
        ) from exc

    elapsed = (time.perf_counter() - t0) * 1000.0
    if resp.status_code == 503:
        raise ProviderError(
            "unavailable",
            "Gemini is busy. Please try again in a moment.",
            latency_ms=elapsed,
            actual_model=model,
        )
    if resp.status_code >= 400:
        raise ProviderError(
            "provider_error",
            f"Gemini HTTP {resp.status_code}: {resp.text[:300]}",
            latency_ms=elapsed,
        )

    data = resp.json()
    candidates = data.get("candidates") or []
    parts = (((candidates[0] if candidates else {}).get("content") or {}).get("parts")) or []
    raw_content = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
    meta = data.get("usageMetadata") or {}
    p_tok = meta.get("promptTokenCount")
    c_tok = meta.get("candidatesTokenCount")
    t_tok = meta.get("totalTokenCount")

    try:
        parsed = _extract_json_object(raw_content)
    except ValueError as exc:
        raise ProviderError(
            "malformed_output",
            f"Gemini model '{model}' returned malformed JSON: {exc}",
            latency_ms=elapsed,
            raw_output=raw_content[:500],
            actual_model=model,
        ) from exc

    return ProviderJSONResult(
        provider="gemini",
        actual_model=str(data.get("modelVersion") or model),
        raw_content=raw_content,
        parsed=parsed,
        latency_ms=round(elapsed, 2),
        prompt_tokens=int(p_tok) if isinstance(p_tok, int) else None,
        completion_tokens=int(c_tok) if isinstance(c_tok, int) else None,
        total_tokens=int(t_tok) if isinstance(t_tok, int) else None,
    )


def default_ollama_model(ollama_url: str | None = None) -> str:
    discovery = discover_models(ollama_url=ollama_url)
    if not discovery.ollama_available or not discovery.models:
        raise ProviderError("unavailable", discovery.ollama_error or "No Ollama models are installed locally.")
    return discovery.models[0].name


def call_provider_json(
    *,
    provider: ProviderKind,
    model: str | None,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: float = 60.0,
    ollama_url: str | None = None,
    on_answer: Callable[[str], None] | None = None,
) -> ProviderJSONResult:
    """Execute a genuine live provider JSON call using server-side credentials only.

    Never substitutes recorded output on failure.
    """
    if provider == "ollama":
        resolved_model = (model or "").strip() or default_ollama_model(ollama_url)
        return _call_ollama_json(
            model=resolved_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=timeout_seconds,
            on_answer=on_answer,
            ollama_url=ollama_url,
        )

    if provider == "openai":
        api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
        if not api_key:
            raise ProviderError(
                "not_configured",
                "OpenAI is not configured on the server. Set OPENAI_API_KEY in server environment.",
            )
        resolved_model = (model or os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL).strip()
        return _call_openai_compat_json(
            provider="openai",
            base_url="https://api.openai.com/v1",
            api_key=api_key,
            model=resolved_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=timeout_seconds,
        )

    if provider == "openai_compatible":
        api_key = (os.getenv("OPENAI_COMPATIBLE_API_KEY") or "").strip()
        base_url = (os.getenv("OPENAI_COMPATIBLE_BASE_URL") or "").strip()
        if not api_key or not base_url:
            raise ProviderError(
                "not_configured",
                "OpenAI-compatible provider is not configured on the server. Set OPENAI_COMPATIBLE_API_KEY and OPENAI_COMPATIBLE_BASE_URL.",
            )
        resolved_model = (model or os.getenv("OPENAI_COMPATIBLE_MODEL") or DEFAULT_COMPATIBLE_MODEL).strip()
        return _call_openai_compat_json(
            provider="openai_compatible",
            base_url=base_url,
            api_key=api_key,
            model=resolved_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=timeout_seconds,
        )

    if provider == "gemini":
        api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
        if not api_key:
            raise ProviderError(
                "not_configured",
                "Gemini is not configured on the server. Set GOOGLE_API_KEY or GEMINI_API_KEY in server environment.",
            )
        resolved_model = (model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
        return _call_gemini_json(
            api_key=api_key,
            model=resolved_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=timeout_seconds,
        )

    raise ProviderError(
        "unsupported_provider",
        f"Provider '{provider}' does not support live model inference.",
    )


def _read_ollama_memory(ollama_url: str, model: str, timeout: float = 3.0) -> tuple[int | None, int | None, str]:
    try:
        resp = httpx.get(f"{ollama_url}/api/ps", timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        for m in data.get("models", []):
            if m.get("name") == model or m.get("model") == model:
                size_vram = m.get("size_vram")
                size_total = m.get("size")
                return (
                    int(size_vram) if isinstance(size_vram, (int, float)) else None,
                    int(size_total) if isinstance(size_total, (int, float)) else None,
                    "Measured from Ollama /api/ps active runner.",
                )
        return None, None, f"Model '{model}' not listed in /api/ps after call."
    except Exception as exc:
        return None, None, f"Memory probe failed: {exc}"


def benchmark_ollama_model(
    model: str,
    *,
    ollama_url: str | None = None,
    timeout_seconds: float = 90.0,
) -> ModelBenchmarkReport:
    """Run live benchmarks against a local Ollama model without fabricated metrics."""
    url = (ollama_url or get_ollama_url()).rstrip("/")
    started_at = _utc_now()
    checks: list[BenchmarkCheckResult] = []
    failures: list[str] = []

    load_time_ms: float | None = None
    cold_latency_ms: float | None = None
    warm_latency_ms: float | None = None
    mem_vram: int | None = None
    mem_total: int | None = None
    mem_note = "Not measured."

    # 1. Cold load + latency
    try:
        res_cold = _call_ollama_json(
            model=model,
            system_prompt='Return strict JSON: {"status": "ready"}',
            user_prompt="Acknowledge readiness.",
            timeout_seconds=timeout_seconds,
            ollama_url=url,
        )
        cold_latency_ms = res_cold.latency_ms
        load_time_ms = res_cold.load_duration_ms
        mem_vram, mem_total, mem_note = _read_ollama_memory(url, model)
        checks.append(
            BenchmarkCheckResult(
                case_name="cold_load",
                category="load",
                passed=True,
                latency_ms=cold_latency_ms,
                detail=f"Loaded {res_cold.actual_model} (load_duration={load_time_ms}ms).",
            )
        )
    except ProviderError as exc:
        failures.append(f"cold_load: {exc.message}")
        checks.append(
            BenchmarkCheckResult(
                case_name="cold_load",
                category="load",
                passed=False,
                latency_ms=exc.latency_ms,
                detail="Cold load failed.",
                error=exc.message,
            )
        )
        return ModelBenchmarkReport(
            benchmark_id=f"bench-{uuid.uuid4().hex[:8]}",
            model=model,
            status="failed",
            started_at=started_at,
            completed_at=_utc_now(),
            load_time_ms=None,
            cold_latency_ms=exc.latency_ms,
            warm_latency_ms=None,
            memory_bytes_vram=None,
            memory_bytes_total=None,
            memory_note="Model failed to load.",
            structured_output=ReliabilitySummary(passed=0, total=2, rate=0.0, failures=["skipped: cold load failed"]),
            tool_choice=ReliabilitySummary(passed=0, total=2, rate=0.0, failures=["skipped: cold load failed"]),
            concurrency=ConcurrencyBenchmark(concurrent_requests=2, succeeded=0, failed=2, errors=["skipped: cold load failed"]),
            checks=checks,
            failures=failures,
        )

    # 2. Warm latency
    try:
        res_warm = _call_ollama_json(
            model=model,
            system_prompt='Return strict JSON: {"ok": true}',
            user_prompt="Ping.",
            timeout_seconds=timeout_seconds,
            ollama_url=url,
        )
        warm_latency_ms = res_warm.latency_ms
        checks.append(
            BenchmarkCheckResult(
                case_name="warm_latency",
                category="latency",
                passed=True,
                latency_ms=warm_latency_ms,
                detail=f"Warm JSON response in {warm_latency_ms}ms.",
            )
        )
    except ProviderError as exc:
        failures.append(f"warm_latency: {exc.message}")
        checks.append(
            BenchmarkCheckResult(
                case_name="warm_latency",
                category="latency",
                passed=False,
                latency_ms=exc.latency_ms,
                detail="Warm call failed.",
                error=exc.message,
            )
        )

    # 3. Structured output reliability (2 cases)
    so_cases = [
        (
            "structured_numeric_record",
            'Return strict JSON with keys "school" (string), "missing_count" (integer), "escalate" (boolean).',
            "Fictional report: Willow High has 4 missing attendance rows. Escalate is true.",
            lambda p: isinstance(p.get("school"), str)
            and isinstance(p.get("missing_count"), int)
            and not isinstance(p.get("missing_count"), bool)
            and isinstance(p.get("escalate"), bool),
        ),
        (
            "structured_list_record",
            'Return strict JSON with keys "route" (string), "blockers" (array of strings).',
            "Fictional route Riverside Bridge has two blockers: flooding and missing permit.",
            lambda p: isinstance(p.get("route"), str)
            and isinstance(p.get("blockers"), list)
            and len(p.get("blockers")) >= 1,
        ),
    ]
    so_passed = 0
    so_failures: list[str] = []
    for name, sys_p, usr_p, validator in so_cases:
        try:
            res = _call_ollama_json(
                model=model,
                system_prompt=sys_p,
                user_prompt=usr_p,
                timeout_seconds=timeout_seconds,
                ollama_url=url,
            )
            ok = bool(validator(res.parsed))
            if ok:
                so_passed += 1
            else:
                msg = f"{name}: schema mismatch {json.dumps(res.parsed)[:180]}"
                so_failures.append(msg)
                failures.append(msg)
            checks.append(
                BenchmarkCheckResult(
                    case_name=name,
                    category="structured_output",
                    passed=ok,
                    latency_ms=res.latency_ms,
                    detail="Matched expected JSON schema." if ok else "JSON parsed but failed schema check.",
                    error=None if ok else f"Got keys: {sorted(res.parsed.keys())}",
                )
            )
        except ProviderError as exc:
            so_failures.append(f"{name}: {exc.message}")
            failures.append(f"{name}: {exc.message}")
            checks.append(
                BenchmarkCheckResult(
                    case_name=name,
                    category="structured_output",
                    passed=False,
                    latency_ms=exc.latency_ms,
                    detail="Structured output request failed.",
                    error=exc.message,
                )
            )

    # 4. Tool choice reliability (2 cases)
    tool_sys = (
        'You select exactly one tool from ["csv_inspect", "route_compute", "doc_search"]. '
        'Return strict JSON: {"action": "call_tool", "tool_name": "<one of the 3>", "arguments": {}}.'
    )
    tc_cases = [
        ("tool_choice_csv", "Profile this fictional CSV table and count missing cells.", "csv_inspect"),
        ("tool_choice_route", "Compute the shortest open road route from Depot to School avoiding RiversideBridge.", "route_compute"),
    ]
    tc_passed = 0
    tc_failures: list[str] = []
    for name, usr_p, expected_tool in tc_cases:
        try:
            res = _call_ollama_json(
                model=model,
                system_prompt=tool_sys,
                user_prompt=usr_p,
                timeout_seconds=timeout_seconds,
                ollama_url=url,
            )
            chosen = str(res.parsed.get("tool_name") or "")
            ok = chosen == expected_tool
            if ok:
                tc_passed += 1
            else:
                msg = f"{name}: expected '{expected_tool}', got '{chosen or 'missing'}'"
                tc_failures.append(msg)
                failures.append(msg)
            checks.append(
                BenchmarkCheckResult(
                    case_name=name,
                    category="tool_choice",
                    passed=ok,
                    latency_ms=res.latency_ms,
                    detail=f"Model selected '{chosen}' (expected '{expected_tool}').",
                    error=None if ok else f"Unexpected tool '{chosen}'",
                )
            )
        except ProviderError as exc:
            tc_failures.append(f"{name}: {exc.message}")
            failures.append(f"{name}: {exc.message}")
            checks.append(
                BenchmarkCheckResult(
                    case_name=name,
                    category="tool_choice",
                    passed=False,
                    latency_ms=exc.latency_ms,
                    detail="Tool choice request failed.",
                    error=exc.message,
                )
            )

    # 5. Concurrency check (2 concurrent requests)
    c_t0 = time.perf_counter()
    c_succeeded = 0
    c_failed = 0
    c_errors: list[str] = []

    def _conc_worker(idx: int) -> None:
        _call_ollama_json(
            model=model,
            system_prompt='Return strict JSON: {"worker": <int>, "ok": true}',
            user_prompt=f"Return worker={idx} and ok=true.",
            timeout_seconds=timeout_seconds,
            ollama_url=url,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_conc_worker, i) for i in (1, 2)]
        for fut in as_completed(futs):
            try:
                fut.result()
                c_succeeded += 1
            except Exception as exc:
                c_failed += 1
                msg = str(exc)
                c_errors.append(msg)
                failures.append(f"concurrency: {msg}")
    c_wall = round((time.perf_counter() - c_t0) * 1000.0, 2)
    checks.append(
        BenchmarkCheckResult(
            case_name="concurrency_2x",
            category="concurrency",
            passed=(c_failed == 0),
            latency_ms=c_wall,
            detail=f"{c_succeeded}/2 concurrent calls succeeded in {c_wall}ms.",
            error="; ".join(c_errors) if c_errors else None,
        )
    )

    all_passed = not failures
    status: str = "ok" if all_passed else ("partial" if (so_passed > 0 or tc_passed > 0 or c_succeeded > 0) else "failed")

    return ModelBenchmarkReport(
        benchmark_id=f"bench-{uuid.uuid4().hex[:8]}",
        model=model,
        status=status,  # type: ignore[arg-type]
        started_at=started_at,
        completed_at=_utc_now(),
        load_time_ms=load_time_ms,
        cold_latency_ms=cold_latency_ms,
        warm_latency_ms=warm_latency_ms,
        memory_bytes_vram=mem_vram,
        memory_bytes_total=mem_total,
        memory_note=mem_note,
        structured_output=ReliabilitySummary(
            passed=so_passed,
            total=len(so_cases),
            rate=round(so_passed / len(so_cases), 3),
            failures=so_failures,
        ),
        tool_choice=ReliabilitySummary(
            passed=tc_passed,
            total=len(tc_cases),
            rate=round(tc_passed / len(tc_cases), 3),
            failures=tc_failures,
        ),
        concurrency=ConcurrencyBenchmark(
            concurrent_requests=2,
            succeeded=c_succeeded,
            failed=c_failed,
            total_wall_ms=c_wall,
            errors=c_errors,
        ),
        checks=checks,
        failures=failures,
    )
