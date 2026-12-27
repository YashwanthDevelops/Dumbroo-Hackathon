from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.civitas.providers import ProviderError, call_provider_json
from backend.civitas.runtime_models import (
    ExecutionMode,
    PlaygroundBounds,
    PlaygroundRunRecord,
    PlaygroundRunRequest,
    PlaygroundTiming,
    PlaygroundToolCallReceipt,
    PlaygroundTurn,
    PlaygroundUsage,
    QueueSnapshot,
    RunOutcomeStatus,
)
from backend.civitas.store import CivitasStore
from backend.civitas.tools import (
    PLAYGROUND_TOOL_IDS,
    check_tool_permission,
    execute_local_tool,
    list_playground_tools,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class _BoundedQueue:
    """Thread-safe bounded execution queue with live admission & waiting telemetry."""

    def __init__(self, name: ExecutionMode, max_size: int, max_concurrent: int) -> None:
        self.name = name
        self.max_size = max_size
        self.max_concurrent = max_concurrent
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(max_concurrent)
        self.active = 0
        self.waiting = 0
        self.total_completed = 0
        self.total_rejected = 0

    def snapshot(self, *, wait_ms: float = 0.0, rejected_due_to_full: bool = False) -> QueueSnapshot:
        with self._lock:
            return QueueSnapshot(
                queue_name=self.name,
                max_size=self.max_size,
                max_concurrent=self.max_concurrent,
                active=self.active,
                waiting=self.waiting,
                wait_ms=round(wait_ms, 2),
                total_completed=self.total_completed,
                total_rejected=self.total_rejected,
                rejected_due_to_full=rejected_due_to_full,
            )

    def acquire(self, timeout_seconds: float) -> tuple[bool, float, bool]:
        """Attempt to enter the bounded queue. Returns (acquired, wait_ms, rejected_due_to_full)."""
        t0 = time.perf_counter()
        with self._lock:
            if self.active + self.waiting >= self.max_size:
                self.total_rejected += 1
                return False, 0.0, True
            self.waiting += 1

        acquired = self._sem.acquire(timeout=timeout_seconds)
        wait_ms = (time.perf_counter() - t0) * 1000.0
        with self._lock:
            self.waiting = max(0, self.waiting - 1)
            if acquired:
                self.active += 1
                return True, wait_ms, False
            self.total_rejected += 1
            return False, wait_ms, False

    def release(self) -> None:
        with self._lock:
            self.active = max(0, self.active - 1)
            self.total_completed += 1
        self._sem.release()


def _infer_offline_tool(req: PlaygroundRunRequest, allowed: list[str]) -> tuple[str | None, dict[str, Any], str]:
    """Select an approved local tool deterministically for keyless offline execution."""
    if req.preferred_tool:
        return req.preferred_tool, dict(req.fictional_input), "Explicitly requested preferred_tool."

    obj = req.objective.lower()
    fi = req.fictional_input
    candidates: list[tuple[str, str]] = []
    if "csv" in obj or "attendance" in obj or "csv_text" in fi or ("rows" in fi and "claimed_value" not in fi):
        candidates.append(("csv_inspect", "Objective or input supplies tabular CSV/row data."))
    if "verify" in obj or "claim" in obj or "claimed_value" in fi:
        candidates.append(("evidence_verify", "Objective requests numeric claim verification."))
    if "route" in obj or "bridge" in obj or "eta" in obj or "edges" in fi or "closed_edges" in fi:
        candidates.append(("route_compute", "Objective involves fictional route/closure evaluation."))
    if "origin" in obj or "mirror" in obj or "provenance" in obj or "reports" in fi:
        candidates.append(("provenance_trace", "Objective involves duplicate/origin provenance tracing."))
    if "policy" in obj or "document" in obj or "search" in obj or "query" in fi or "documents" in fi:
        candidates.append(("doc_search", "Objective involves scoped policy/document search."))
    if "expression" in fi or "values" in fi or "sum" in obj or "calculate" in obj or "average" in obj:
        candidates.append(("math_compute", "Objective requests safe arithmetic computation."))

    for tool_id, reason in candidates:
        if tool_id in allowed:
            return tool_id, dict(fi), reason
    if candidates:
        return candidates[0][0], dict(fi), f"{candidates[0][1]} (checking permission)."
    return None, {}, "No matching approved local tool or structured input provided for keyless computation."


def _build_planner_system_prompt(allowed_tools: list[str], mode: ExecutionMode) -> str:
    tool_catalog = [
        {"id": t.id, "description": t.description, "input_schema": t.input_schema}
        for t in list_playground_tools()
        if t.id in allowed_tools
    ]
    if mode == "cognitive":
        return (
            "You are operating in COGNITIVE mode with NO local tool execution authority. "
            "Respond strictly as a JSON object with keys: "
            '{"action": "answer" | "abstain", "final_answer": "string", "reason": "string"}. '
            "If the objective requires exact calculation, inspecting external data not provided, or unavailable evidence, "
            'set "action": "abstain" and explain what is missing.'
        )

    return (
        "You are operating in HYBRID mode (cognitive planning + verified local computational tool). "
        f"Approved tools: {json.dumps(tool_catalog)}. "
        "Decide exactly ONE action as strict JSON:\n"
        '{"action": "call_tool", "tool_name": "<approved tool id>", "arguments": {}, "reason": "string"}\n'
        'OR {"action": "abstain", "reason": "string"}\n'
        'OR {"action": "answer", "final_answer": "string", "reason": "string"}.\n'
        "Use call_tool whenever a calculation, CSV profile, route check, document search, provenance trace, or verification is needed. "
        "If required evidence is missing or ambiguous, abstain explicitly."
    )


def _build_synthesis_system_prompt() -> str:
    return (
        "You received a verified local tool observation. Summarize the result accurately using ONLY the observed numbers and facts. "
        "Do NOT invent values or claim unverified facts. Return strict JSON:\n"
        '{"action": "answer" | "abstain", "final_answer": "string", "reason": "string"}.'
    )


class CivitasRuntimeService:
    """Bounded-queue AI Playground runtime with real providers, local tools, and read-only replay."""

    def __init__(self, store: CivitasStore) -> None:
        self._store = store
        self._db_path = store.db_path
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

        self._queues: dict[ExecutionMode, _BoundedQueue] = {
            "cognitive": _BoundedQueue("cognitive", max_size=2, max_concurrent=1),
            "computational": _BoundedQueue("computational", max_size=8, max_concurrent=4),
            "hybrid": _BoundedQueue("hybrid", max_size=4, max_concurrent=2),
        }
        self._cancel_lock = threading.Lock()
        self._cancel_events: dict[str, threading.Event] = {}

    def _init_schema(self) -> None:
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS civitas_runtime_runs (
                run_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                agent_id TEXT,
                execution_mode TEXT NOT NULL,
                provider TEXT NOT NULL,
                actual_model TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                record_json TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_civitas_runtime_ws ON civitas_runtime_runs(workspace_id, created_at DESC)"
        )
        self._conn.commit()

    def queue_snapshots(self) -> dict[str, QueueSnapshot]:
        return {name: q.snapshot() for name, q in self._queues.items()}

    def _persist_run(self, record: PlaygroundRunRecord) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO civitas_runtime_runs (
                run_id, workspace_id, agent_id, execution_mode, provider,
                actual_model, status, created_at, record_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.run_id,
                record.workspace_id,
                record.agent_id,
                record.execution_mode,
                record.provider,
                record.actual_model,
                record.status,
                record.timing.started_at,
                record.model_dump_json(),
            ),
        )
        self._conn.commit()

    def get_run(self, run_id: str) -> PlaygroundRunRecord | None:
        row = self._conn.execute(
            "SELECT record_json FROM civitas_runtime_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        return PlaygroundRunRecord.model_validate_json(row["record_json"])

    def list_runs(self, workspace_id: str | None = None, limit: int = 30) -> list[PlaygroundRunRecord]:
        if workspace_id:
            rows = self._conn.execute(
                "SELECT record_json FROM civitas_runtime_runs WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT record_json FROM civitas_runtime_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [PlaygroundRunRecord.model_validate_json(r["record_json"]) for r in rows]

    def replay_run(self, run_id: str) -> PlaygroundRunRecord | None:
        """Strictly read-only replay: returns saved record marked is_replay=True with zero DB writes or tool/model calls."""
        rec = self.get_run(run_id)
        if rec is None:
            return None
        return rec.model_copy(update={"is_replay": True})

    def cancel_run(self, run_id: str) -> bool:
        with self._cancel_lock:
            ev = self._cancel_events.get(run_id)
            if ev is not None:
                ev.set()
                return True
        return False

    def _resolve_permissions(
        self, req: PlaygroundRunRequest
    ) -> tuple[str | None, str | None, str, list[str], frozenset[str] | None]:
        """Resolve agent metadata, effective allowed tools, and allowed knowledge collections."""
        agent_id: str | None = req.agent_id
        agent_handle: str | None = None
        agent_instructions = ""
        approved_collections: frozenset[str] | None = None

        if req.agent_id:
            agent = self._store.get_agent(req.agent_id)
            if agent is not None:
                agent_handle = agent.handle
                agent_instructions = agent.instructions
                agent_tools = set(agent.approved_tools) & PLAYGROUND_TOOL_IDS
                if req.allowed_tools is not None:
                    # Agent's stored approvals strictly cap any request-level tool list.
                    effective_tools = sorted(agent_tools & set(req.allowed_tools))
                else:
                    effective_tools = sorted(agent_tools)
                approved_collections = frozenset(agent.approved_knowledge_collections)
                return agent_id, agent_handle, agent_instructions, effective_tools, approved_collections

        if req.allowed_tools is not None:
            effective_tools = sorted(set(req.allowed_tools) & PLAYGROUND_TOOL_IDS)
        else:
            effective_tools = sorted(PLAYGROUND_TOOL_IDS)
        return agent_id, agent_handle, agent_instructions, effective_tools, approved_collections

    def _invoke_model_with_retry(
        self,
        *,
        req: PlaygroundRunRequest,
        system_prompt: str,
        user_prompt: str,
        cancel_event: threading.Event,
        deadline: float,
    ) -> tuple[dict[str, Any] | None, str | None, str | None, float, int | None, int | None, int | None, int, str | None, str | None]:
        """Invoke configured live provider with bounded retries, timeout, and cancellation.

        Returns (parsed, raw_preview, actual_model, latency_ms, p_tok, c_tok, t_tok, retries_used, err_code, err_msg).
        Never substitutes recorded output.
        """
        if req.inject_fault == "unavailable":
            return (
                None,
                None,
                None,
                0.0,
                None,
                None,
                None,
                0,
                "model_unavailable",
                f"Injected fault: provider '{req.provider}' / model '{req.model or 'default'}' unavailable.",
            )
        if req.inject_fault == "timeout":
            return (
                None,
                None,
                None,
                round(req.timeout_seconds * 1000.0, 2),
                None,
                None,
                None,
                0,
                "timeout",
                f"Injected fault: live inference timed out after {req.timeout_seconds:.1f}s.",
            )

        total_latency = 0.0
        retries_used = 0
        last_code: str | None = None
        last_msg: str | None = None
        last_raw: str | None = None
        last_model: str | None = None

        for attempt in range(req.max_retries + 1):
            if cancel_event.is_set():
                return None, last_raw, last_model, total_latency, None, None, None, retries_used, "cancelled", "Run cancelled by operator."
            remaining = deadline - time.perf_counter()
            if remaining <= 0.1:
                return None, last_raw, last_model, total_latency, None, None, None, retries_used, "timed_out", f"Exceeded run timeout ({req.timeout_seconds:.1f}s)."

            if req.inject_fault == "malformed_json":
                last_code = "malformed_output"
                last_msg = "Injected fault: model returned non-JSON text '{not valid json'."
                last_raw = "{not valid json"
                last_model = req.model or "fault-injected"
                if attempt < req.max_retries:
                    retries_used += 1
                    continue
                break

            try:
                res = call_provider_json(
                    provider=req.provider,
                    model=req.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    timeout_seconds=min(req.timeout_seconds, remaining),
                )
                return (
                    res.parsed,
                    res.raw_content[:800],
                    res.actual_model,
                    total_latency + res.latency_ms,
                    res.prompt_tokens,
                    res.completion_tokens,
                    res.total_tokens,
                    retries_used,
                    None,
                    None,
                )
            except ProviderError as exc:
                total_latency += exc.latency_ms
                last_code = exc.error_code
                last_msg = exc.message
                last_raw = exc.raw_output
                last_model = exc.actual_model
                if exc.error_code == "malformed_output" and attempt < req.max_retries:
                    retries_used += 1
                    continue
                break

        return None, last_raw, last_model, round(total_latency, 2), None, None, None, retries_used, last_code, last_msg

    def run_playground(self, req: PlaygroundRunRequest) -> PlaygroundRunRecord:
        run_id = f"pg-{uuid.uuid4().hex[:10]}"
        started_at = _utc_now()
        t_start = time.perf_counter()
        deadline = t_start + req.timeout_seconds

        cancel_event = threading.Event()
        with self._cancel_lock:
            self._cancel_events[run_id] = cancel_event

        queue = self._queues[req.execution_mode]
        acquired, wait_ms, rejected_full = queue.acquire(req.queue_timeout_seconds)

        agent_id, agent_handle, agent_instructions, allowed_tools, approved_collections = self._resolve_permissions(req)
        permitted_summary: dict[str, Any] = {
            "objective_length": len(req.objective),
            "fictional_input_keys": sorted(req.fictional_input.keys()),
            "allowed_tools": allowed_tools,
            "approved_knowledge_collections": sorted(approved_collections) if approved_collections is not None else "all_fictional",
            "agent_instructions_included": bool(agent_instructions),
            "credentials_exposed": False,
        }
        distinct_contexts = {
            "cognitive": "Prompt/policy reasoning context (permitted objective, instructions, fictional input summary; no server secrets).",
            "computational": "Isolated deterministic local tool executor (strict AST math, CSV profiling, route graph, scoped doc search).",
            "tool_sandbox": f"Permission-gated tool boundary enforcing allowlist: {allowed_tools or ['none']}.",
        }

        if not acquired:
            q_snap = queue.snapshot(wait_ms=wait_ms, rejected_due_to_full=rejected_full)
            completed_at = _utc_now()
            rec = PlaygroundRunRecord(
                run_id=run_id,
                workspace_id=req.workspace_id,
                agent_id=agent_id,
                agent_handle=agent_handle,
                execution_mode=req.execution_mode,
                provider=req.provider,
                requested_model=req.model,
                actual_model=None,
                status="failed",
                objective=req.objective,
                permitted_inputs_summary=permitted_summary,
                distinct_contexts=distinct_contexts,
                queue_metrics=q_snap,
                error=(
                    f"Bounded queue '{req.execution_mode}' is full (max_size={queue.max_size})."
                    if rejected_full
                    else f"Timed out waiting in queue '{req.execution_mode}' after {wait_ms:.0f}ms."
                ),
                error_code="queue_full" if rejected_full else "queue_timeout",
                timing=PlaygroundTiming(
                    started_at=started_at,
                    completed_at=completed_at,
                    total_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
                    inference_ms=0.0,
                    tool_ms=0.0,
                ),
                usage=PlaygroundUsage(measured=False, note="No model call executed."),
                bounds=PlaygroundBounds(
                    max_turns=req.max_turns,
                    max_retries=req.max_retries,
                    timeout_seconds=req.timeout_seconds,
                    turns_used=0,
                    retries_used=0,
                ),
                recorded_fallback_used=False,
            )
            self._persist_run(rec)
            with self._cancel_lock:
                self._cancel_events.pop(run_id, None)
            return rec

        turns: list[PlaygroundTurn] = []
        receipts: list[PlaygroundToolCallReceipt] = []
        actual_model: str | None = None
        computed_result: dict[str, Any] | None = None
        final_answer: str | None = None
        abstention_reason: str | None = None
        error_msg: str | None = None
        error_code: str | None = None
        status: RunOutcomeStatus = "failed"
        inference_ms = 0.0
        tool_ms = 0.0
        total_retries = 0
        prompt_tokens_sum = 0
        completion_tokens_sum = 0
        any_measured_tokens = False

        try:
            if req.execution_mode == "computational":
                # Pure keyless offline deterministic execution.
                actual_model = "keyless-deterministic"
                tool_name, tool_args, reason = _infer_offline_tool(req, allowed_tools)
                if not tool_name:
                    status = "abstained"
                    abstention_reason = reason
                    turns.append(
                        PlaygroundTurn(
                            turn_index=1,
                            phase="abstain",
                            context_scope="computational",
                            input_preview=f"objective={req.objective[:200]}",
                            decision_summary=reason,
                            status="abstained",
                        )
                    )
                else:
                    authorized, decision_reason = check_tool_permission(tool_name, set(allowed_tools))
                    t_call_start = _utc_now()
                    tc0 = time.perf_counter()
                    if not authorized:
                        status = "permission_denied"
                        error_code = "permission_denied"
                        error_msg = decision_reason
                        receipts.append(
                            PlaygroundToolCallReceipt(
                                call_id=f"tc-{uuid.uuid4().hex[:8]}",
                                tool_name=tool_name,
                                arguments=tool_args,
                                authorized=False,
                                decision_reason=decision_reason,
                                status="denied",
                                error=decision_reason,
                                latency_ms=0.0,
                                started_at=t_call_start,
                                completed_at=_utc_now(),
                            )
                        )
                        turns.append(
                            PlaygroundTurn(
                                turn_index=1,
                                phase="tool_execution",
                                context_scope="tool_sandbox",
                                input_preview=f"tool={tool_name}",
                                parsed_action={"action": "call_tool", "tool_name": tool_name},
                                decision_summary=decision_reason,
                                status="denied",
                                error=decision_reason,
                            )
                        )
                    else:
                        try:
                            out = execute_local_tool(
                                tool_name,
                                tool_args,
                                fictional_input=req.fictional_input,
                                approved_collections=approved_collections,
                            )
                            t_elapsed = round((time.perf_counter() - tc0) * 1000.0, 2)
                            tool_ms += t_elapsed
                            computed_result = out
                            status = "completed"
                            final_answer = f"Computed offline via '{tool_name}': {json.dumps(out)[:400]}"
                            receipts.append(
                                PlaygroundToolCallReceipt(
                                    call_id=f"tc-{uuid.uuid4().hex[:8]}",
                                    tool_name=tool_name,
                                    arguments=tool_args,
                                    authorized=True,
                                    decision_reason=decision_reason,
                                    status="executed",
                                    result=out,
                                    latency_ms=t_elapsed,
                                    started_at=t_call_start,
                                    completed_at=_utc_now(),
                                )
                            )
                            turns.append(
                                PlaygroundTurn(
                                    turn_index=1,
                                    phase="tool_execution",
                                    context_scope="computational",
                                    input_preview=f"tool={tool_name} keys={sorted(tool_args.keys())}",
                                    parsed_action={"action": "call_tool", "tool_name": tool_name},
                                    decision_summary=f"Executed local tool '{tool_name}' ({reason}).",
                                    latency_ms=t_elapsed,
                                    status="ok",
                                )
                            )
                        except Exception as exc:
                            t_elapsed = round((time.perf_counter() - tc0) * 1000.0, 2)
                            tool_ms += t_elapsed
                            status = "failed"
                            error_code = "tool_error"
                            error_msg = str(exc)
                            receipts.append(
                                PlaygroundToolCallReceipt(
                                    call_id=f"tc-{uuid.uuid4().hex[:8]}",
                                    tool_name=tool_name,
                                    arguments=tool_args,
                                    authorized=True,
                                    decision_reason=decision_reason,
                                    status="error",
                                    error=str(exc),
                                    latency_ms=t_elapsed,
                                    started_at=t_call_start,
                                    completed_at=_utc_now(),
                                )
                            )
                            turns.append(
                                PlaygroundTurn(
                                    turn_index=1,
                                    phase="error",
                                    context_scope="computational",
                                    input_preview=f"tool={tool_name}",
                                    decision_summary=f"Tool '{tool_name}' failed: {exc}",
                                    latency_ms=t_elapsed,
                                    status="failed",
                                    error=str(exc),
                                )
                            )
            else:
                # COGNITIVE or HYBRID mode: real model call first.
                sys_prompt = _build_planner_system_prompt(allowed_tools, req.execution_mode)
                user_context = {
                    "objective": req.objective,
                    "agent_instructions": agent_instructions[:500] if agent_instructions else None,
                    "fictional_input": req.fictional_input,
                }
                user_prompt = json.dumps(user_context, indent=2)[:4000]

                parsed, raw_prev, mod, lat, p_tok, c_tok, t_tok, retries, e_code, e_msg = self._invoke_model_with_retry(
                    req=req,
                    system_prompt=sys_prompt,
                    user_prompt=user_prompt,
                    cancel_event=cancel_event,
                    deadline=deadline,
                )
                inference_ms += lat
                total_retries += retries
                if mod:
                    actual_model = mod
                if p_tok is not None:
                    prompt_tokens_sum += p_tok
                    any_measured_tokens = True
                if c_tok is not None:
                    completion_tokens_sum += c_tok
                    any_measured_tokens = True

                if e_code is not None or parsed is None:
                    if e_code == "cancelled":
                        status = "cancelled"
                    elif e_code in ("timeout", "timed_out"):
                        status = "timed_out"
                    else:
                        status = "failed"
                    error_code = e_code or "provider_error"
                    error_msg = e_msg or "Model call failed."
                    turns.append(
                        PlaygroundTurn(
                            turn_index=1,
                            phase="error",
                            context_scope="cognitive",
                            input_preview=user_prompt[:400],
                            raw_output_preview=raw_prev,
                            decision_summary=error_msg,
                            latency_ms=lat,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            retry_count=retries,
                            status=("cancelled" if status == "cancelled" else "timed_out" if status == "timed_out" else "failed"),
                            error=error_msg,
                        )
                    )
                else:
                    action = str(parsed.get("action") or "").strip().lower()
                    reason = str(parsed.get("reason") or "")
                    if action == "abstain":
                        status = "abstained"
                        abstention_reason = reason or str(parsed.get("final_answer") or "Model abstained due to insufficient evidence.")
                        turns.append(
                            PlaygroundTurn(
                                turn_index=1,
                                phase="abstain",
                                context_scope="cognitive",
                                input_preview=user_prompt[:400],
                                raw_output_preview=raw_prev,
                                parsed_action=parsed,
                                decision_summary=abstention_reason,
                                latency_ms=lat,
                                prompt_tokens=p_tok,
                                completion_tokens=c_tok,
                                total_tokens=t_tok,
                                retry_count=retries,
                                status="abstained",
                            )
                        )
                    elif action == "answer" or req.execution_mode == "cognitive":
                        if action == "call_tool" and req.execution_mode == "cognitive":
                            status = "abstained"
                            abstention_reason = "Cognitive-only mode cannot execute local tools; switch to Hybrid or Computational mode."
                            turns.append(
                                PlaygroundTurn(
                                    turn_index=1,
                                    phase="abstain",
                                    context_scope="cognitive",
                                    input_preview=user_prompt[:400],
                                    raw_output_preview=raw_prev,
                                    parsed_action=parsed,
                                    decision_summary=abstention_reason,
                                    latency_ms=lat,
                                    prompt_tokens=p_tok,
                                    completion_tokens=c_tok,
                                    total_tokens=t_tok,
                                    retry_count=retries,
                                    status="abstained",
                                )
                            )
                        else:
                            status = "completed"
                            final_answer = str(parsed.get("final_answer") or reason or raw_prev or "")
                            turns.append(
                                PlaygroundTurn(
                                    turn_index=1,
                                    phase="finalize",
                                    context_scope="cognitive",
                                    input_preview=user_prompt[:400],
                                    raw_output_preview=raw_prev,
                                    parsed_action=parsed,
                                    decision_summary=reason or "Model answered directly.",
                                    latency_ms=lat,
                                    prompt_tokens=p_tok,
                                    completion_tokens=c_tok,
                                    total_tokens=t_tok,
                                    retry_count=retries,
                                    status="ok",
                                )
                            )
                    elif action == "call_tool" and req.execution_mode == "hybrid":
                        tool_name = str(parsed.get("tool_name") or "").strip()
                        tool_args = parsed.get("arguments") if isinstance(parsed.get("arguments"), dict) else {}
                        turns.append(
                            PlaygroundTurn(
                                turn_index=1,
                                phase="plan",
                                context_scope="cognitive",
                                input_preview=user_prompt[:400],
                                raw_output_preview=raw_prev,
                                parsed_action=parsed,
                                decision_summary=f"Model selected tool '{tool_name}': {reason}",
                                latency_ms=lat,
                                prompt_tokens=p_tok,
                                completion_tokens=c_tok,
                                total_tokens=t_tok,
                                retry_count=retries,
                                status="ok",
                            )
                        )

                        # Validate permission in tool sandbox context
                        authorized, decision_reason = check_tool_permission(tool_name, set(allowed_tools))
                        t_call_start = _utc_now()
                        tc0 = time.perf_counter()
                        if not authorized:
                            status = "permission_denied"
                            error_code = "permission_denied"
                            error_msg = decision_reason
                            receipts.append(
                                PlaygroundToolCallReceipt(
                                    call_id=f"tc-{uuid.uuid4().hex[:8]}",
                                    tool_name=tool_name,
                                    arguments=tool_args,
                                    authorized=False,
                                    decision_reason=decision_reason,
                                    status="denied",
                                    error=decision_reason,
                                    latency_ms=0.0,
                                    started_at=t_call_start,
                                    completed_at=_utc_now(),
                                )
                            )
                            turns.append(
                                PlaygroundTurn(
                                    turn_index=2,
                                    phase="tool_execution",
                                    context_scope="tool_sandbox",
                                    input_preview=f"tool={tool_name}",
                                    parsed_action={"action": "call_tool", "tool_name": tool_name},
                                    decision_summary=decision_reason,
                                    status="denied",
                                    error=decision_reason,
                                )
                            )
                        else:
                            try:
                                out = execute_local_tool(
                                    tool_name,
                                    tool_args,
                                    fictional_input=req.fictional_input,
                                    approved_collections=approved_collections,
                                )
                                t_elapsed = round((time.perf_counter() - tc0) * 1000.0, 2)
                                tool_ms += t_elapsed
                                computed_result = out
                                receipts.append(
                                    PlaygroundToolCallReceipt(
                                        call_id=f"tc-{uuid.uuid4().hex[:8]}",
                                        tool_name=tool_name,
                                        arguments=tool_args,
                                        authorized=True,
                                        decision_reason=decision_reason,
                                        status="executed",
                                        result=out,
                                        latency_ms=t_elapsed,
                                        started_at=t_call_start,
                                        completed_at=_utc_now(),
                                    )
                                )
                                turns.append(
                                    PlaygroundTurn(
                                        turn_index=2,
                                        phase="tool_execution",
                                        context_scope="computational",
                                        input_preview=f"tool={tool_name} args={json.dumps(tool_args)[:200]}",
                                        parsed_action={"tool_name": tool_name, "result_keys": sorted(out.keys())},
                                        decision_summary=f"Executed local tool '{tool_name}' in {t_elapsed}ms.",
                                        latency_ms=t_elapsed,
                                        status="ok",
                                    )
                                )

                                # Turn 3: synthesize observation if turns allow & not cancelled
                                if req.max_turns >= 3 and not cancel_event.is_set() and (deadline - time.perf_counter()) > 0.5:
                                    obs_prompt = json.dumps(
                                        {
                                            "objective": req.objective,
                                            "tool_name": tool_name,
                                            "observation": out,
                                        },
                                        indent=2,
                                    )[:4000]
                                    s_parsed, s_raw, s_mod, s_lat, sp_tok, sc_tok, st_tok, s_ret, se_code, se_msg = self._invoke_model_with_retry(
                                        req=req,
                                        system_prompt=_build_synthesis_system_prompt(),
                                        user_prompt=obs_prompt,
                                        cancel_event=cancel_event,
                                        deadline=deadline,
                                    )
                                    inference_ms += s_lat
                                    total_retries += s_ret
                                    if s_mod:
                                        actual_model = s_mod
                                    if sp_tok is not None:
                                        prompt_tokens_sum += sp_tok
                                        any_measured_tokens = True
                                    if sc_tok is not None:
                                        completion_tokens_sum += sc_tok
                                        any_measured_tokens = True

                                    if se_code is not None or s_parsed is None:
                                        status = "completed"
                                        final_answer = (
                                            f"Tool '{tool_name}' succeeded, but follow-up synthesis failed ({se_msg}). "
                                            f"Raw computed result: {json.dumps(out)[:400]}"
                                        )
                                        turns.append(
                                            PlaygroundTurn(
                                                turn_index=3,
                                                phase="observe",
                                                context_scope="cognitive",
                                                input_preview=obs_prompt[:300],
                                                raw_output_preview=s_raw,
                                                decision_summary=f"Synthesis failed ({se_code}): {se_msg}",
                                                latency_ms=s_lat,
                                                retry_count=s_ret,
                                                status="failed",
                                                error=se_msg,
                                            )
                                        )
                                    elif str(s_parsed.get("action") or "").lower() == "abstain":
                                        status = "abstained"
                                        abstention_reason = str(s_parsed.get("reason") or s_parsed.get("final_answer") or "Model abstained after observing tool output.")
                                        turns.append(
                                            PlaygroundTurn(
                                                turn_index=3,
                                                phase="abstain",
                                                context_scope="cognitive",
                                                input_preview=obs_prompt[:300],
                                                raw_output_preview=s_raw,
                                                parsed_action=s_parsed,
                                                decision_summary=abstention_reason,
                                                latency_ms=s_lat,
                                                prompt_tokens=sp_tok,
                                                completion_tokens=sc_tok,
                                                total_tokens=st_tok,
                                                retry_count=s_ret,
                                                status="abstained",
                                            )
                                        )
                                    else:
                                        status = "completed"
                                        final_answer = str(s_parsed.get("final_answer") or s_parsed.get("reason") or "")
                                        turns.append(
                                            PlaygroundTurn(
                                                turn_index=3,
                                                phase="finalize",
                                                context_scope="cognitive",
                                                input_preview=obs_prompt[:300],
                                                raw_output_preview=s_raw,
                                                parsed_action=s_parsed,
                                                decision_summary=str(s_parsed.get("reason") or "Synthesized observation."),
                                                latency_ms=s_lat,
                                                prompt_tokens=sp_tok,
                                                completion_tokens=sc_tok,
                                                total_tokens=st_tok,
                                                retry_count=s_ret,
                                                status="ok",
                                            )
                                        )
                                else:
                                    status = "completed"
                                    final_answer = f"Executed '{tool_name}' (synthesis skipped due to turn/time bound)."
                            except Exception as exc:
                                t_elapsed = round((time.perf_counter() - tc0) * 1000.0, 2)
                                tool_ms += t_elapsed
                                status = "failed"
                                error_code = "tool_error"
                                error_msg = str(exc)
                                receipts.append(
                                    PlaygroundToolCallReceipt(
                                        call_id=f"tc-{uuid.uuid4().hex[:8]}",
                                        tool_name=tool_name,
                                        arguments=tool_args,
                                        authorized=True,
                                        decision_reason=decision_reason,
                                        status="error",
                                        error=str(exc),
                                        latency_ms=t_elapsed,
                                        started_at=t_call_start,
                                        completed_at=_utc_now(),
                                    )
                                )
                                turns.append(
                                    PlaygroundTurn(
                                        turn_index=2,
                                        phase="error",
                                        context_scope="computational",
                                        input_preview=f"tool={tool_name}",
                                        decision_summary=f"Tool '{tool_name}' failed: {exc}",
                                        latency_ms=t_elapsed,
                                        status="failed",
                                        error=str(exc),
                                    )
                                )
                    else:
                        status = "failed"
                        error_code = "invalid_action"
                        error_msg = f"Model returned unsupported action '{action or 'missing'}'."
                        turns.append(
                            PlaygroundTurn(
                                turn_index=1,
                                phase="error",
                                context_scope="cognitive",
                                input_preview=user_prompt[:400],
                                raw_output_preview=raw_prev,
                                parsed_action=parsed,
                                decision_summary=error_msg,
                                latency_ms=lat,
                                prompt_tokens=p_tok,
                                completion_tokens=c_tok,
                                total_tokens=t_tok,
                                retry_count=retries,
                                status="failed",
                                error=error_msg,
                            )
                        )
        finally:
            queue.release()
            with self._cancel_lock:
                self._cancel_events.pop(run_id, None)

        completed_at = _utc_now()
        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        q_snap = queue.snapshot(wait_ms=wait_ms, rejected_due_to_full=False)

        usage = PlaygroundUsage(
            prompt_tokens=prompt_tokens_sum if any_measured_tokens else None,
            completion_tokens=completion_tokens_sum if any_measured_tokens else None,
            total_tokens=(prompt_tokens_sum + completion_tokens_sum) if any_measured_tokens else None,
            measured=any_measured_tokens,
            note=(
                "Measured token counts returned by live provider."
                if any_measured_tokens
                else ("Keyless offline computation (no LLM tokens used)." if req.execution_mode == "computational" else "Provider did not report token counts.")
            ),
        )

        rec = PlaygroundRunRecord(
            run_id=run_id,
            workspace_id=req.workspace_id,
            agent_id=agent_id,
            agent_handle=agent_handle,
            execution_mode=req.execution_mode,
            provider=req.provider,
            requested_model=req.model,
            actual_model=actual_model,
            status=status,
            objective=req.objective,
            permitted_inputs_summary=permitted_summary,
            distinct_contexts=distinct_contexts,
            queue_metrics=q_snap,
            turns=turns,
            tool_receipts=receipts,
            computed_result=computed_result,
            final_answer=final_answer,
            abstention_reason=abstention_reason,
            error=error_msg,
            error_code=error_code,
            timing=PlaygroundTiming(
                started_at=started_at,
                completed_at=completed_at,
                total_ms=total_ms,
                inference_ms=round(inference_ms, 2),
                tool_ms=round(tool_ms, 2),
            ),
            usage=usage,
            bounds=PlaygroundBounds(
                max_turns=req.max_turns,
                max_retries=req.max_retries,
                timeout_seconds=req.timeout_seconds,
                turns_used=len(turns),
                retries_used=total_retries,
            ),
            is_replay=False,
            recorded_fallback_used=False,
        )
        self._persist_run(rec)
        return rec

    def close(self) -> None:
        self._conn.close()
