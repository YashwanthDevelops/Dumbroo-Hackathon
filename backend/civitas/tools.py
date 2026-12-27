from __future__ import annotations

import ast
import csv
import io
import operator
import re
from collections import deque
from typing import Any

from backend.civitas.runtime_models import PlaygroundToolDefinition


PLAYGROUND_TOOLS: tuple[PlaygroundToolDefinition, ...] = (
    PlaygroundToolDefinition(
        id="csv_inspect",
        label="CSV Inspection & Profiling",
        description="Profile fictional CSV text or row objects: row count, columns, missing values, duplicates, and numeric stats.",
        input_schema={
            "type": "object",
            "properties": {
                "csv_text": {"type": "string", "description": "Optional inline fictional CSV text."},
                "rows": {"type": "array", "description": "Optional list of row dicts."},
                "numeric_column": {"type": "string", "description": "Optional column to summarize."},
            },
        },
        offline_capable=True,
    ),
    PlaygroundToolDefinition(
        id="math_compute",
        label="Safe Arithmetic Evaluator",
        description="Evaluate a safe arithmetic expression or summarize numeric values without eval().",
        input_schema={
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Arithmetic expression using + - * / ** ( )."},
                "values": {"type": "array", "description": "Optional list of numbers to aggregate."},
            },
        },
        offline_capable=True,
    ),
    PlaygroundToolDefinition(
        id="doc_search",
        label="Scoped Document Search",
        description="Search supplied fictional documents or authorized policy memos with citations.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords to search for."},
                "documents": {"type": "array", "description": "Optional list of {id, title, text} fictional docs."},
            },
            "required": ["query"],
        },
        offline_capable=True,
    ),
    PlaygroundToolDefinition(
        id="route_compute",
        label="Road Graph & Route Evaluator",
        description="Compute shortest eligible route across fictional road edges respecting closures and arrival cutoff.",
        input_schema={
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "goal": {"type": "string"},
                "edges": {"type": "array"},
                "closed_edges": {"type": "array"},
                "departure_minute": {"type": "integer"},
                "cutoff_minute": {"type": "integer"},
            },
        },
        offline_capable=True,
    ),
    PlaygroundToolDefinition(
        id="evidence_verify",
        label="Independent Evidence Verifier",
        description="Recompute a claimed numeric total or average from fictional rows and report exact delta.",
        input_schema={
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "column": {"type": "string"},
                "operation": {"type": "string", "enum": ["sum", "mean", "count", "max", "min"]},
                "claimed_value": {"type": "number"},
            },
            "required": ["column", "claimed_value"],
        },
        offline_capable=True,
    ),
    PlaygroundToolDefinition(
        id="provenance_trace",
        label="Three Witnesses Provenance Tracer",
        description="Collapse duplicate mirror reports by origin_id and count distinct evidence origins.",
        input_schema={
            "type": "object",
            "properties": {
                "reports": {"type": "array", "description": "List of {id, origin_id, text}."},
            },
        },
        offline_capable=True,
    ),
)

PLAYGROUND_TOOL_IDS: frozenset[str] = frozenset(t.id for t in PLAYGROUND_TOOLS)

# Built-in fictional policy documents scoped to authorized collection checks.
_FICTIONAL_POLICY_DOCS: tuple[dict[str, str], ...] = (
    {
        "id": "POL-BUS-01",
        "collection": "district_policies_fictional",
        "title": "Bridge Authorization Policy (Fictional)",
        "text": "School buses may cross Riverside Bridge only with both active physical roadway clearance and a verified municipal bus authorization record for the crossing window.",
    },
    {
        "id": "POL-ATT-02",
        "collection": "attendance_records_fictional",
        "title": "Attendance Anomaly Threshold (Fictional)",
        "text": "Any fictional campus with more than 10 percent missing attendance entries or a sudden drop exceeding 8 percentage points triggers an operator review.",
    },
    {
        "id": "POL-ESC-03",
        "collection": "district_policies_fictional",
        "title": "Abstention & Escalation Policy (Fictional)",
        "text": "When required evidence is missing, stale, or contradictory, agents must abstain explicitly and list the exact unresolved facts rather than guessing.",
    },
)

_DEFAULT_ROAD_EDGES: tuple[dict[str, Any], ...] = (
    {"from": "Depot", "to": "Oakridge", "minutes": 8, "label": "Oakridge Ave"},
    {"from": "Oakridge", "to": "RiversideBridge", "minutes": 6, "label": "Riverside Bridge"},
    {"from": "RiversideBridge", "to": "School", "minutes": 5, "label": "East Campus Rd"},
    {"from": "Oakridge", "to": "CentralStop", "minutes": 10, "label": "Central Blvd"},
    {"from": "CentralStop", "to": "School", "minutes": 10, "label": "North Loop"},
)

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def list_playground_tools() -> list[PlaygroundToolDefinition]:
    return list(PLAYGROUND_TOOLS)


def check_tool_permission(tool_name: str, allowed_tools: frozenset[str] | set[str]) -> tuple[bool, str]:
    if tool_name not in PLAYGROUND_TOOL_IDS:
        return False, f"Unknown tool '{tool_name}'. Only approved local tools can execute."
    if tool_name not in allowed_tools:
        return (
            False,
            f"Permission denied: tool '{tool_name}' is not in the active agent's approved tool list ({sorted(allowed_tools) or 'none'}).",
        )
    return True, f"Authorized: '{tool_name}' is in the approved local tool list."


def _safe_eval_expr(expression: str) -> float:
    node = ast.parse(expression, mode="eval")

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return _eval(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UNARY_OPS:
            return float(_UNARY_OPS[type(n.op)](_eval(n.operand)))
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN_OPS:
            left = _eval(n.left)
            right = _eval(n.right)
            if isinstance(n.op, ast.Pow) and abs(right) > 12:
                raise ValueError("Exponent magnitude exceeds safe limit (12).")
            return float(_BIN_OPS[type(n.op)](left, right))
        raise ValueError(f"Disallowed syntax in math expression: {ast.dump(n)}")

    return _eval(node)


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.strip()
        if not cleaned:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _run_csv_inspect(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if isinstance(args.get("rows"), list):
        rows = [r for r in args["rows"] if isinstance(r, dict)]
    elif isinstance(args.get("csv_text"), str) and args["csv_text"].strip():
        reader = csv.DictReader(io.StringIO(args["csv_text"].strip()))
        rows = list(reader)
    elif isinstance(fictional_input.get("rows"), list):
        rows = [r for r in fictional_input["rows"] if isinstance(r, dict)]
    elif isinstance(fictional_input.get("csv_text"), str) and fictional_input["csv_text"].strip():
        reader = csv.DictReader(io.StringIO(fictional_input["csv_text"].strip()))
        rows = list(reader)

    if not rows:
        return {
            "row_count": 0,
            "columns": [],
            "missing_counts": {},
            "duplicate_rows": 0,
            "numeric_stats": {},
            "note": "No CSV rows or inline csv_text supplied.",
        }

    columns: list[str] = []
    for r in rows:
        for k in r.keys():
            if k not in columns:
                columns.append(str(k))

    missing_counts: dict[str, int] = {c: 0 for c in columns}
    seen_sigs: set[tuple[tuple[str, str], ...]] = set()
    duplicates = 0
    numeric_buckets: dict[str, list[float]] = {c: [] for c in columns}

    for r in rows:
        sig = tuple(sorted((str(k), "" if v is None else str(v).strip()) for k, v in r.items()))
        if sig in seen_sigs:
            duplicates += 1
        seen_sigs.add(sig)
        for c in columns:
            raw = r.get(c)
            if raw is None or (isinstance(raw, str) and raw.strip() == ""):
                missing_counts[c] += 1
            else:
                num = _to_float(raw)
                if num is not None:
                    numeric_buckets[c].append(num)

    target_col = args.get("numeric_column")
    numeric_stats: dict[str, dict[str, float]] = {}
    for c, vals in numeric_buckets.items():
        if target_col and c != target_col:
            continue
        if vals:
            numeric_stats[c] = {
                "count": float(len(vals)),
                "min": round(min(vals), 4),
                "max": round(max(vals), 4),
                "sum": round(sum(vals), 4),
                "mean": round(sum(vals) / len(vals), 4),
            }

    return {
        "row_count": len(rows),
        "columns": columns,
        "missing_counts": missing_counts,
        "total_missing_cells": sum(missing_counts.values()),
        "duplicate_rows": duplicates,
        "numeric_stats": numeric_stats,
    }


def _run_math_compute(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    expr = args.get("expression") or fictional_input.get("expression")
    values_raw = args.get("values") if isinstance(args.get("values"), list) else fictional_input.get("values")

    out: dict[str, Any] = {}
    if isinstance(expr, str) and expr.strip():
        result = _safe_eval_expr(expr.strip())
        out["expression"] = expr.strip()
        out["result"] = round(result, 6)
    if isinstance(values_raw, list):
        nums = [n for x in values_raw if (n := _to_float(x)) is not None]
        out["count"] = len(nums)
        if nums:
            out["sum"] = round(sum(nums), 6)
            out["mean"] = round(sum(nums) / len(nums), 6)
            out["min"] = round(min(nums), 6)
            out["max"] = round(max(nums), 6)
    if not out:
        raise ValueError("Provide either 'expression' (arithmetic string) or 'values' (list of numbers).")
    return out


def _run_doc_search(
    args: dict[str, Any],
    fictional_input: dict[str, Any],
    approved_collections: frozenset[str] | None,
) -> dict[str, Any]:
    query = str(args.get("query") or fictional_input.get("query") or "").strip()
    if not query:
        raise ValueError("doc_search requires a non-empty 'query'.")
    tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2}

    supplied_docs = args.get("documents") or fictional_input.get("documents") or []
    pool: list[dict[str, str]] = []
    for d in supplied_docs:
        if isinstance(d, dict):
            pool.append(
                {
                    "id": str(d.get("id") or "SUPPLIED"),
                    "collection": str(d.get("collection") or "supplied_fictional"),
                    "title": str(d.get("title") or "Supplied Fictional Document"),
                    "text": str(d.get("text") or ""),
                }
            )
    for d in _FICTIONAL_POLICY_DOCS:
        if approved_collections is None or d["collection"] in approved_collections:
            pool.append(d)

    matches: list[dict[str, Any]] = []
    for doc in pool:
        hay = f"{doc['title']} {doc['text']}".lower()
        hits = [t for t in sorted(tokens) if t in hay]
        if hits:
            matches.append(
                {
                    "id": doc["id"],
                    "collection": doc["collection"],
                    "title": doc["title"],
                    "score": len(hits),
                    "matched_terms": hits,
                    "excerpt": doc["text"][:220],
                }
            )
    matches.sort(key=lambda m: (-m["score"], m["id"]))
    return {
        "query": query,
        "searched_docs": len(pool),
        "match_count": len(matches),
        "matches": matches[:5],
    }


def _run_route_compute(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    start = str(args.get("start") or fictional_input.get("start") or "Depot")
    goal = str(args.get("goal") or fictional_input.get("goal") or "School")
    edges = args.get("edges") or fictional_input.get("edges") or list(_DEFAULT_ROAD_EDGES)
    closed_raw = args.get("closed_edges") or fictional_input.get("closed_edges") or []
    closed_set = {str(c).lower() for c in closed_raw}
    departure_min = int(args.get("departure_minute") or fictional_input.get("departure_minute") or 480)
    cutoff_min = args.get("cutoff_minute") or fictional_input.get("cutoff_minute")

    adj: dict[str, list[tuple[str, int, str]]] = {}
    for e in edges:
        if not isinstance(e, dict):
            continue
        label = str(e.get("label") or f"{e.get('from')}->{e.get('to')}")
        if label.lower() in closed_set or f"{e.get('from')}->{e.get('to')}".lower() in closed_set:
            continue
        u = str(e.get("from"))
        v = str(e.get("to"))
        mins = int(e.get("minutes", 0))
        adj.setdefault(u, []).append((v, mins, label))

    best_cost: dict[str, int] = {start: 0}
    queue: deque[tuple[str, int, list[str], list[str]]] = deque([(start, 0, [start], [])])
    best_path: tuple[int, list[str], list[str]] | None = None

    while queue:
        node, cost, path, labels = queue.popleft()
        if node == goal:
            if best_path is None or cost < best_path[0]:
                best_path = (cost, path, labels)
            continue
        for nxt, w, lbl in adj.get(node, []):
            new_cost = cost + w
            if nxt not in path and (nxt not in best_cost or new_cost < best_cost[nxt]):
                best_cost[nxt] = new_cost
                queue.append((nxt, new_cost, path + [nxt], labels + [lbl]))

    if best_path is None:
        return {
            "start": start,
            "goal": goal,
            "reachable": False,
            "closed_edges": list(closed_raw),
            "note": "No open route connects start to goal under supplied closures.",
        }

    total_mins, path, labels = best_path
    eta_min = departure_min + total_mins
    meets_cutoff = True if cutoff_min is None else eta_min <= int(cutoff_min)
    return {
        "start": start,
        "goal": goal,
        "reachable": True,
        "path": path,
        "segments": labels,
        "total_minutes": total_mins,
        "departure_minute": departure_min,
        "eta_minute": eta_min,
        "eta_clock": f"{eta_min // 60:02d}:{eta_min % 60:02d}",
        "cutoff_minute": int(cutoff_min) if cutoff_min is not None else None,
        "meets_cutoff": meets_cutoff,
        "closed_edges": list(closed_raw),
    }


def _run_evidence_verify(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    rows = args.get("rows") if isinstance(args.get("rows"), list) else fictional_input.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("evidence_verify requires non-empty 'rows'.")
    column = str(args.get("column") or fictional_input.get("column") or "")
    if not column:
        raise ValueError("evidence_verify requires 'column'.")
    op = str(args.get("operation") or fictional_input.get("operation") or "sum").lower()
    claimed_raw = args.get("claimed_value") if "claimed_value" in args else fictional_input.get("claimed_value")
    claimed = _to_float(claimed_raw)
    if claimed is None:
        raise ValueError("evidence_verify requires numeric 'claimed_value'.")

    vals = [n for r in rows if isinstance(r, dict) and (n := _to_float(r.get(column))) is not None]
    if not vals:
        raise ValueError(f"No numeric values found in column '{column}'.")

    if op == "sum":
        computed = sum(vals)
    elif op == "mean":
        computed = sum(vals) / len(vals)
    elif op == "count":
        computed = float(len(vals))
    elif op == "max":
        computed = max(vals)
    elif op == "min":
        computed = min(vals)
    else:
        raise ValueError(f"Unsupported verification operation '{op}'.")

    delta = round(computed - claimed, 6)
    verified = abs(delta) <= 1e-4
    return {
        "column": column,
        "operation": op,
        "row_count_used": len(vals),
        "claimed_value": round(claimed, 6),
        "recomputed_value": round(computed, 6),
        "delta": delta,
        "verified": verified,
    }


def _run_provenance_trace(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    reports = args.get("reports") if isinstance(args.get("reports"), list) else fictional_input.get("reports")
    if not isinstance(reports, list):
        reports = []
    origins: dict[str, list[str]] = {}
    for idx, r in enumerate(reports):
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id") or f"R-{idx + 1}")
        origin = str(r.get("origin_id") or r.get("source_id") or rid)
        origins.setdefault(origin, []).append(rid)

    return {
        "total_reports": len(reports),
        "distinct_origins": len(origins),
        "collapsed_mirrors": max(0, len(reports) - len(origins)),
        "origin_groups": origins,
    }


def execute_local_tool(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    fictional_input: dict[str, Any] | None = None,
    approved_collections: frozenset[str] | None = None,
) -> dict[str, Any]:
    fi = fictional_input or {}
    if tool_name == "csv_inspect":
        return _run_csv_inspect(arguments, fi)
    if tool_name == "math_compute":
        return _run_math_compute(arguments, fi)
    if tool_name == "doc_search":
        return _run_doc_search(arguments, fi, approved_collections)
    if tool_name == "route_compute":
        return _run_route_compute(arguments, fi)
    if tool_name == "evidence_verify":
        return _run_evidence_verify(arguments, fi)
    if tool_name == "provenance_trace":
        return _run_provenance_trace(arguments, fi)
    raise ValueError(f"Unsupported local tool: {tool_name}")
