from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ExecutionMode = Literal["cognitive", "computational", "hybrid"]
ProviderKind = Literal["ollama", "openai", "gemini", "openai_compatible", "keyless"]
RunOutcomeStatus = Literal[
    "completed",
    "abstained",
    "failed",
    "cancelled",
    "timed_out",
    "permission_denied",
]
FaultInjectionMode = Literal["none", "malformed_json", "timeout", "unavailable"]


class DiscoveredModel(BaseModel):
    name: str
    provider: ProviderKind
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    context_length: int | None = None
    family: str | None = None
    runner: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    available: bool = True
    error: str | None = None


class OptionalProviderStatus(BaseModel):
    provider: Literal["openai", "gemini", "openai_compatible", "keyless"]
    configured: bool
    default_model: str
    base_url: str | None = None
    credential_env_vars: list[str] = Field(default_factory=list)
    summary: str


class ModelDiscoveryReport(BaseModel):
    checked_at: str
    ollama_url: str
    ollama_available: bool
    ollama_error: str | None = None
    models: list[DiscoveredModel] = Field(default_factory=list)
    optional_providers: list[OptionalProviderStatus] = Field(default_factory=list)


class BenchmarkCheckResult(BaseModel):
    case_name: str
    category: Literal["load", "latency", "structured_output", "tool_choice", "concurrency"]
    passed: bool
    latency_ms: float | None = None
    detail: str
    error: str | None = None


class ReliabilitySummary(BaseModel):
    passed: int
    total: int
    rate: float | None = None
    failures: list[str] = Field(default_factory=list)


class ConcurrencyBenchmark(BaseModel):
    concurrent_requests: int
    succeeded: int
    failed: int
    total_wall_ms: float | None = None
    errors: list[str] = Field(default_factory=list)


class ModelBenchmarkReport(BaseModel):
    benchmark_id: str
    provider: Literal["ollama"] = "ollama"
    model: str
    status: Literal["ok", "partial", "failed"]
    started_at: str
    completed_at: str
    load_time_ms: float | None = None
    cold_latency_ms: float | None = None
    warm_latency_ms: float | None = None
    memory_bytes_vram: int | None = None
    memory_bytes_total: int | None = None
    memory_note: str
    structured_output: ReliabilitySummary
    tool_choice: ReliabilitySummary
    concurrency: ConcurrencyBenchmark
    checks: list[BenchmarkCheckResult] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)


class BenchmarkRequest(BaseModel):
    model: str = Field(..., min_length=1)
    timeout_seconds: float = Field(default=90.0, ge=5.0, le=300.0)


class PlaygroundToolDefinition(BaseModel):
    id: str
    label: str
    description: str
    input_schema: dict[str, Any]
    offline_capable: bool = True


class PlaygroundToolCallReceipt(BaseModel):
    call_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    authorized: bool
    decision_reason: str
    status: Literal["executed", "denied", "error"]
    result: dict[str, Any] | None = None
    error: str | None = None
    latency_ms: float = 0.0
    started_at: str
    completed_at: str


class PlaygroundTurn(BaseModel):
    turn_index: int
    phase: Literal["plan", "tool_execution", "observe", "finalize", "abstain", "error"]
    context_scope: Literal["cognitive", "computational", "tool_sandbox"]
    input_preview: str
    raw_output_preview: str | None = None
    parsed_action: dict[str, Any] | None = None
    decision_summary: str
    latency_ms: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    retry_count: int = 0
    status: Literal["ok", "abstained", "denied", "failed", "cancelled", "timed_out"]
    error: str | None = None


class QueueSnapshot(BaseModel):
    queue_name: Literal["cognitive", "computational", "hybrid"]
    max_size: int
    max_concurrent: int
    active: int
    waiting: int
    wait_ms: float = 0.0
    total_completed: int = 0
    total_rejected: int = 0
    rejected_due_to_full: bool = False


class PlaygroundTiming(BaseModel):
    started_at: str
    completed_at: str
    total_ms: float
    inference_ms: float
    tool_ms: float


class PlaygroundUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    measured: bool = False
    note: str = ""


class PlaygroundBounds(BaseModel):
    max_turns: int
    max_retries: int
    timeout_seconds: float
    turns_used: int
    retries_used: int


class PlaygroundRunRequest(BaseModel):
    workspace_id: str = "ws_fictional_education"
    agent_id: str | None = None
    execution_mode: ExecutionMode = "hybrid"
    provider: ProviderKind = "ollama"
    model: str | None = None
    objective: str = Field(..., min_length=3, max_length=2000)
    fictional_input: dict[str, Any] = Field(default_factory=dict)
    allowed_tools: list[str] | None = None
    preferred_tool: str | None = None
    max_turns: int = Field(default=4, ge=1, le=8)
    max_retries: int = Field(default=1, ge=0, le=3)
    timeout_seconds: float = Field(default=60.0, ge=1.0, le=180.0)
    queue_timeout_seconds: float = Field(default=5.0, ge=0.2, le=30.0)
    inject_fault: FaultInjectionMode = "none"


class PlaygroundRunRecord(BaseModel):
    run_id: str
    workspace_id: str
    agent_id: str | None = None
    agent_handle: str | None = None
    execution_mode: ExecutionMode
    provider: ProviderKind
    requested_model: str | None = None
    actual_model: str | None = None
    status: RunOutcomeStatus
    objective: str
    permitted_inputs_summary: dict[str, Any] = Field(default_factory=dict)
    distinct_contexts: dict[str, str] = Field(default_factory=dict)
    queue_metrics: QueueSnapshot
    turns: list[PlaygroundTurn] = Field(default_factory=list)
    tool_receipts: list[PlaygroundToolCallReceipt] = Field(default_factory=list)
    computed_result: dict[str, Any] | None = None
    final_answer: str | None = None
    abstention_reason: str | None = None
    error: str | None = None
    error_code: str | None = None
    timing: PlaygroundTiming
    usage: PlaygroundUsage
    bounds: PlaygroundBounds
    is_replay: bool = False
    recorded_fallback_used: bool = False
