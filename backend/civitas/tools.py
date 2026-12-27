from __future__ import annotations

import ast
import csv
import heapq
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
        id="school_plan_compute",
        label="School Continuity Planner",
        description="Combine fictional attendance, policy, flood, fleet, and road inputs into a sourced school-level plan for human review.",
        input_schema={"type": "object", "properties": {"scenario": {"type": "object"}}, "required": ["scenario"]},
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
    vehicle_type = str(args.get("vehicle_type") or fictional_input.get("vehicle_type") or "bus")

    adj: dict[str, list[tuple[str, int, str]]] = {}
    for e in edges:
        if not isinstance(e, dict):
            continue
        label = str(e.get("label") or f"{e.get('from')}->{e.get('to')}")
        if label.lower() in closed_set or f"{e.get('from')}->{e.get('to')}".lower() in closed_set:
            continue
        allowed_vehicles = e.get("allowed_vehicles")
        if isinstance(allowed_vehicles, list) and vehicle_type not in allowed_vehicles:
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
        "vehicle_type": vehicle_type,
        "closed_edges": list(closed_raw),
    }


def _shortest_school_route(
    start: str, goal: str, edges: list[dict[str, Any]], vehicle_type: str, closed_roads: set[str]
) -> tuple[list[str], list[str], int] | None:
    adjacency: dict[str, list[tuple[str, int, str]]] = {}
    for edge in edges:
        if not isinstance(edge, dict):
            continue
        label = str(edge.get("label") or edge.get("id") or "unnamed road")
        if label.lower() in closed_roads or str(edge.get("id", "")).lower() in closed_roads:
            continue
        allowed = edge.get("allowed_vehicles")
        if isinstance(allowed, list) and vehicle_type not in allowed:
            continue
        origin, destination = str(edge.get("from") or ""), str(edge.get("to") or "")
        try:
            minutes = int(edge.get("minutes", 0))
        except (TypeError, ValueError):
            continue
        if origin and destination and minutes > 0:
            adjacency.setdefault(origin, []).append((destination, minutes, label))
    queue: list[tuple[int, str, list[str], list[str]]] = [(0, start, [start], [])]
    best: dict[str, int] = {start: 0}
    while queue:
        minutes, node, path, road_names = heapq.heappop(queue)
        if node == goal:
            return path, road_names, minutes
        if minutes > best.get(node, minutes):
            continue
        for destination, edge_minutes, label in adjacency.get(node, []):
            total = minutes + edge_minutes
            if total < best.get(destination, 10**9):
                best[destination] = total
                heapq.heappush(queue, (total, destination, [*path, destination], [*road_names, label]))
    return None


def _run_school_plan_compute(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    scenario = args.get("scenario") or fictional_input.get("school_scenario")
    if not isinstance(scenario, dict):
        raise ValueError("school_plan_compute requires a fictional scenario object.")
    schools = [item for item in scenario.get("schools", []) if isinstance(item, dict)]
    policies = [item for item in scenario.get("policies", []) if isinstance(item, dict)]
    flood_reports = [item for item in scenario.get("flood_reports", []) if isinstance(item, dict)]
    vehicles = [item for item in scenario.get("vehicles", []) if isinstance(item, dict)]
    roads = [item for item in scenario.get("roads", []) if isinstance(item, dict)]
    if not schools or not roads:
        raise ValueError("school_plan_compute requires at least one school and one road edge.")
    try:
        departure_minute = int(scenario.get("departure_minute", 480))
        cutoff_minute = int(scenario.get("arrival_cutoff", 510))
        attendance_threshold = float(scenario.get("minimum_attendance_pct", 90))
    except (TypeError, ValueError) as exc:
        raise ValueError("School plan time and attendance thresholds must be numeric.") from exc

    closed_roads = {
        str(report.get("road", "")).lower()
        for report in flood_reports
        if str(report.get("status", "")).lower() == "closed" and report.get("fresh") is True
    }
    policy_closed_roads: set[str] = set()
    cleared_roads = {str(road).lower() for road in scenario.get("cleared_roads", [])}
    authorized_roads = {str(road).lower() for road in scenario.get("authorized_crossings", [])}
    for policy in policies:
        policy_closed_roads.update(str(road).lower() for road in policy.get("closed_roads", []))
        if policy.get("requires_clearance"):
            for road in policy.get("restricted_roads", []):
                if str(road).lower() not in cleared_roads:
                    policy_closed_roads.add(str(road).lower())
        if policy.get("requires_authorization"):
            for road in policy.get("restricted_roads", []):
                if str(road).lower() not in authorized_roads:
                    policy_closed_roads.add(str(road).lower())
    closed_roads.update(policy_closed_roads)
    policy_ids = [str(item["id"]) for item in policies if item.get("id")]
    flood_ids = [str(item["id"]) for item in flood_reports if item.get("id")]
    available_vehicles = sorted(
        (item for item in vehicles if item.get("available") is True),
        key=lambda item: str(item.get("id", "")),
    )
    used_vehicle_ids: set[str] = set()
    school_plans: list[dict[str, Any]] = []
    unresolved: list[str] = []
    provider_challenges: list[dict[str, Any]] = []
    ordered_schools = sorted(
        schools, key=lambda item: (float(item.get("attendance_pct", 100)), str(item.get("id", "")))
    )
    for school in ordered_schools:
        school_id = str(school.get("id") or school.get("name") or "school")
        school_name = str(school.get("name") or school_id)
        location = str(school.get("location") or school_name)
        try:
            students_affected = int(school.get("students_affected", 0))
            attendance = float(school.get("attendance_pct", 100))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"School '{school_name}' has invalid attendance or affected-student data.") from exc
        vehicle = next(
            (
                item for item in available_vehicles
                if str(item.get("id", "")) not in used_vehicle_ids
                and int(item.get("capacity", 0)) >= students_affected
            ),
            None,
        )
        route = (
            _shortest_school_route(
                str(scenario.get("depot", "Depot")), location, roads,
                str(vehicle.get("type", "bus")), closed_roads,
            ) if vehicle is not None else None
        )
        arrival = departure_minute + route[2] if route else None
        if vehicle is None:
            unresolved.append(f"{school_name}: no available vehicle has capacity for {students_affected} students.")
        elif route is None:
            unresolved.append(f"{school_name}: no route is feasible for {vehicle.get('type')} with current flood closures.")
        elif arrival is not None and arrival > cutoff_minute:
            unresolved.append(f"{school_name}: fastest route arrives after the stated cutoff.")
        usable = vehicle is not None and route is not None and arrival is not None and arrival <= cutoff_minute
        if usable and vehicle is not None:
            used_vehicle_ids.add(str(vehicle.get("id", "")))
        school_plan = {
                "school_id": school_id,
                "school": school_name,
                "students_affected": students_affected,
                "attendance_pct": attendance,
                "attendance_action": "operator_review" if attendance < attendance_threshold else "monitor",
                "recommended_vehicle": str(vehicle.get("id")) if usable and vehicle else None,
                "recommended_route": (
                    {"nodes": route[0], "roads": route[1], "travel_minutes": route[2], "arrival_minute": arrival}
                    if usable and route else None
                ),
                "source_ids": [school_id, *policy_ids, *flood_ids, *[str(edge["id"]) for edge in roads if edge.get("id")]],
                "unresolved_questions": [question for question in unresolved if school_name in question],
            }
        school_plans.append(school_plan)
        for submission in scenario.get("provider_submissions", []):
            if not isinstance(submission, dict) or submission.get("school_id") != school_id:
                continue
            proposed_roads = submission.get("roads") if isinstance(submission.get("roads"), list) else []
            actual_roads = (school_plan["recommended_route"] or {}).get("roads", [])
            if proposed_roads != actual_roads:
                provider_challenges.append(
                    {
                        "provider_id": str(submission.get("provider_id", "unknown-provider")),
                        "school_id": school_id,
                        "submitted_roads": proposed_roads,
                        "verified_roads": actual_roads,
                        "reason": "Submitted route conflicts with current flood, vehicle, policy, or cutoff evidence.",
                        "action_required": "Replace the provider and rerun this assignment before accepting its submission.",
                    }
                )
    if not policies:
        unresolved.append("Policy restrictions were not supplied; a human must verify authorization before any decision.")
    return {
        "schools": school_plans,
        "policy_sources": policy_ids,
        "policy_restricted_roads": sorted(policy_closed_roads),
        "flood_sources": flood_ids,
        "challenged_submissions": provider_challenges,
        "unresolved_questions": unresolved,
        "human_decisions_required": [
            "A human coordinator must approve this plan and resolve listed evidence gaps.",
            "No vehicle dispatch or contact is authorized by this computation.",
        ],
        "dispatch_authorized": False,
        "fictional_inputs_only": True,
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


def verify_route_claim(
    claimed_route: dict[str, Any],
    *,
    edges: list[dict[str, Any]] | None = None,
    closed_edges: list[str] | None = None,
    vehicle_type: str = "bus",
    departure_minute: int = 480,
    cutoff_minute: int | None = 510,
    dispatch_authorized: bool = False,
) -> dict[str, Any]:
    """Verify a submitted route claim against direction, closure, cutoff, authorization, and vehicle restrictions."""
    road_edges = edges if edges is not None else list(_DEFAULT_ROAD_EDGES)
    closed_set = {str(c).lower() for c in (closed_edges or [])}
    violations: list[str] = []

    path = claimed_route.get("path") or []
    if not isinstance(path, list) or len(path) < 2:
        violations.append("Route path is missing or has fewer than 2 nodes.")
    else:
        edge_map: dict[tuple[str, str], dict[str, Any]] = {}
        reverse_map: dict[tuple[str, str], dict[str, Any]] = {}
        for e in road_edges:
            if not isinstance(e, dict):
                continue
            u, v = str(e.get("from")), str(e.get("to"))
            edge_map[(u, v)] = e
            reverse_map[(v, u)] = e

        total_minutes = 0
        for u, v in zip(path, path[1:]):
            u_s, v_s = str(u), str(v)
            edge = edge_map.get((u_s, v_s))
            if edge is None:
                if (u_s, v_s) in reverse_map:
                    violations.append(
                        f"Wrong-direction route segment '{u_s}->{v_s}': road is one-way in reverse direction '{v_s}->{u_s}'."
                    )
                else:
                    violations.append(f"Non-existent road segment '{u_s}->{v_s}'.")
                continue
            label = str(edge.get("label") or f"{u_s}->{v_s}")
            if label.lower() in closed_set or f"{u_s}->{v_s}".lower() in closed_set:
                violations.append(f"Route uses closed road '{label}' ({u_s}->{v_s}).")
            allowed_vehicles = edge.get("allowed_vehicles")
            if isinstance(allowed_vehicles, list) and vehicle_type not in allowed_vehicles:
                violations.append(
                    f"Vehicle '{vehicle_type}' is restricted on '{label}' (allowed: {', '.join(allowed_vehicles)})."
                )
            total_minutes += int(edge.get("minutes", 0))

        eta_minute = departure_minute + total_minutes
        if cutoff_minute is not None and eta_minute > int(cutoff_minute):
            violations.append(
                f"Route misses arrival cutoff: ETA {eta_minute} min exceeds cutoff {int(cutoff_minute)} min."
            )

    if claimed_route.get("dispatch_authorized") is True and not dispatch_authorized:
        violations.append("Unauthorized dispatch claim: dispatch_authorized must remain False without human approval.")

    return {
        "verified": len(violations) == 0,
        "violations": violations,
        "checked_conditions": ["direction", "closure", "cutoff", "authorization", "vehicle_restrictions"],
    }


def _run_provenance_trace(args: dict[str, Any], fictional_input: dict[str, Any]) -> dict[str, Any]:
    reports = args.get("reports") if isinstance(args.get("reports"), list) else fictional_input.get("reports")
    if not isinstance(reports, list):
        reports = []
    origins: dict[str, list[str]] = {}
    stale_origins: list[str] = []
    fresh_origins: list[str] = []
    unresolved_facts: list[str] = []

    by_id: dict[str, dict[str, Any]] = {}
    for idx, r in enumerate(reports):
        if isinstance(r, dict):
            rid = str(r.get("id") or f"R-{idx + 1}")
            by_id[rid] = r

    def _resolve_root(rep: dict[str, Any], fallback_id: str) -> str:
        seen: set[str] = set()
        curr = rep
        curr_id = fallback_id
        while True:
            parent = curr.get("copied_from") or curr.get("origin_id") or curr.get("source_id")
            if not parent or str(parent) == curr_id or str(parent) in seen:
                return str(parent) if parent else curr_id
            seen.add(curr_id)
            parent_str = str(parent)
            if parent_str in by_id:
                curr = by_id[parent_str]
                curr_id = parent_str
            else:
                return parent_str

    origin_freshness: dict[str, bool] = {}
    for idx, r in enumerate(reports):
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id") or f"R-{idx + 1}")
        root = _resolve_root(r, rid)
        origins.setdefault(root, []).append(rid)
        is_stale = bool(r.get("stale") is True or r.get("fresh") is False)
        if root not in origin_freshness:
            origin_freshness[root] = not is_stale
        elif is_stale:
            origin_freshness[root] = False
        if r.get("unknown_fact"):
            unresolved_facts.append(str(r["unknown_fact"]))

    for origin_id, is_fresh in origin_freshness.items():
        if is_fresh:
            fresh_origins.append(origin_id)
        else:
            stale_origins.append(origin_id)

    if stale_origins and not fresh_origins:
        unresolved_facts.append(
            f"Current ground truth remains unresolved: all {len(reports)} report(s) trace to stale origin(s) {', '.join(stale_origins)}."
        )

    return {
        "total_reports": len(reports),
        "distinct_origins": len(origins),
        "fresh_origins": fresh_origins,
        "stale_origins": stale_origins,
        "extra_corroboration": max(0, len(fresh_origins) - 1),
        "collapsed_mirrors": max(0, len(reports) - len(origins)),
        "origin_groups": origins,
        "unresolved_facts": unresolved_facts,
        "provenance_limits": (
            "Provenance tracing collapses copied or mirrored reports to their root source. "
            "Multiple copies of a single stale observation provide zero extra corroboration, "
            "and provenance cannot establish facts not present in fresh primary observations."
        ),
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
    if tool_name == "school_plan_compute":
        return _run_school_plan_compute(arguments, fi)
    if tool_name == "evidence_verify":
        return _run_evidence_verify(arguments, fi)
    if tool_name == "provenance_trace":
        return _run_provenance_trace(arguments, fi)
    raise ValueError(f"Unsupported local tool: {tool_name}")
