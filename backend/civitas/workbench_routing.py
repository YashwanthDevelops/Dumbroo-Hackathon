from __future__ import annotations

import copy
import heapq
from typing import Any

from backend.civitas.workbench_models import (
    GraphDeltaSummary,
    IneligibleEdgeExplanation,
    RoadEdge,
    RoadGraph,
    RoadNode,
    RouteOption,
    RouteSegmentStep,
    RoutingRequest,
    RoutingResult,
)

# Immutable reference case — never mutated when callers edit graphs.
_REFERENCE_GRAPH = RoadGraph(
    graph_id="fictional_school_corridor_v1",
    name="Fictional School Corridor (Reference)",
    nodes=[
        RoadNode(id="Depot", label="Bus Depot", x=80, y=180),
        RoadNode(id="Oakridge", label="Oakridge Junction", x=240, y=180),
        RoadNode(id="RiversideBridge", label="Riverside Bridge", x=420, y=90),
        RoadNode(id="CentralStop", label="Central Blvd Stop", x=420, y=260),
        RoadNode(id="NorthLoop", label="North Loop Gate", x=590, y=180),
        RoadNode(id="School", label="East Campus School", x=740, y=180),
    ],
    edges=[
        RoadEdge(
            id="E1",
            from_node="Depot",
            to_node="Oakridge",
            label="Oakridge Ave",
            minutes=8.0,
            distance_km=4.2,
            direction="bidirectional",
            allowed_vehicles=["bus", "van", "car", "ambulance", "bike"],
        ),
        RoadEdge(
            id="E2",
            from_node="Oakridge",
            to_node="RiversideBridge",
            label="Riverside Bridge (Eastbound)",
            minutes=6.0,
            distance_km=3.0,
            direction="one_way",
            allowed_vehicles=["bus", "van", "car", "ambulance"],
        ),
        RoadEdge(
            id="E3",
            from_node="RiversideBridge",
            to_node="School",
            label="East Campus Rd",
            minutes=5.0,
            distance_km=2.5,
            direction="bidirectional",
            allowed_vehicles=["bus", "van", "car", "ambulance", "bike"],
        ),
        RoadEdge(
            id="E4",
            from_node="Oakridge",
            to_node="CentralStop",
            label="Central Blvd",
            minutes=9.0,
            distance_km=5.1,
            direction="bidirectional",
            allowed_vehicles=["bus", "van", "car", "ambulance", "bike"],
        ),
        RoadEdge(
            id="E5",
            from_node="CentralStop",
            to_node="NorthLoop",
            label="Parkway Connector",
            minutes=7.0,
            distance_km=3.8,
            direction="bidirectional",
            allowed_vehicles=["bus", "van", "car", "ambulance"],
        ),
        RoadEdge(
            id="E6",
            from_node="NorthLoop",
            to_node="School",
            label="North Loop Drive",
            minutes=6.0,
            distance_km=3.1,
            direction="bidirectional",
            allowed_vehicles=["bus", "van", "car", "ambulance", "bike"],
        ),
        RoadEdge(
            id="E7",
            from_node="CentralStop",
            to_node="School",
            label="Canal Footpath Shortcut",
            minutes=4.0,
            distance_km=1.8,
            direction="bidirectional",
            allowed_vehicles=["bike"],
        ),
        RoadEdge(
            id="E8",
            from_node="Oakridge",
            to_node="NorthLoop",
            label="Service Bypass (One-Way)",
            minutes=11.0,
            distance_km=6.0,
            direction="one_way",
            allowed_vehicles=["van", "car", "ambulance"],
        ),
    ],
)


def get_reference_graph() -> RoadGraph:
    """Return a deep copy of the preserved reference graph."""
    return copy.deepcopy(_REFERENCE_GRAPH)


def _fmt_clock(minutes: float) -> str:
    total = int(round(minutes)) % 1440
    return f"{total // 60:02d}:{total % 60:02d}"


def _edge_eligibility(
    edge: RoadEdge,
    vehicle_type: str,
    enter_minute: float,
) -> tuple[bool, str | None, str | None]:
    if edge.closed:
        detail = edge.closure_reason or "Marked closed in graph scenario."
        return False, "edge_closed", f"Edge '{edge.label}' is closed: {detail}"
    allowed = {v.lower() for v in edge.allowed_vehicles}
    if vehicle_type.lower() not in allowed:
        return (
            False,
            "vehicle_restricted",
            f"Edge '{edge.label}' prohibits '{vehicle_type}' (allowed: {', '.join(sorted(allowed)) or 'none'}).",
        )
    if edge.open_after_minute is not None and enter_minute < edge.open_after_minute:
        return (
            False,
            "outside_time_window",
            f"Edge '{edge.label}' opens at {_fmt_clock(edge.open_after_minute)}, after arrival at {_fmt_clock(enter_minute)}.",
        )
    if edge.close_after_minute is not None and enter_minute > edge.close_after_minute:
        return (
            False,
            "outside_time_window",
            f"Edge '{edge.label}' closed at {_fmt_clock(edge.close_after_minute)}, before arrival at {_fmt_clock(enter_minute)}.",
        )
    return True, None, None


def _build_adj(
    graph: RoadGraph,
    vehicle_type: str,
) -> tuple[dict[str, list[tuple[str, RoadEdge]]], list[IneligibleEdgeExplanation]]:
    adj: dict[str, list[tuple[str, RoadEdge]]] = {}
    ineligible_edges: list[IneligibleEdgeExplanation] = []
    seen_edge_reasons: set[tuple[str, str]] = set()

    for edge in graph.edges:
        # Check static eligibility (closures + vehicle restrictions)
        ok, code, reason = _edge_eligibility(edge, vehicle_type, 0.0)
        if not ok and code in ("edge_closed", "vehicle_restricted"):
            key = (edge.id, code)
            if key not in seen_edge_reasons:
                seen_edge_reasons.add(key)
                ineligible_edges.append(
                    IneligibleEdgeExplanation(
                        edge_id=edge.id,
                        label=edge.label,
                        from_node=edge.from_node,
                        to_node=edge.to_node,
                        reason_code=code,  # type: ignore[arg-type]
                        explanation=reason or "",
                    )
                )
        adj.setdefault(edge.from_node, []).append((edge.to_node, edge))
        if edge.direction == "bidirectional":
            adj.setdefault(edge.to_node, []).append((edge.from_node, edge))
    return adj, ineligible_edges


def _enumerate_simple_paths(
    graph: RoadGraph,
    start: str,
    goal: str,
    vehicle_type: str,
    departure_minute: int,
    deadline_minute: int | None,
    max_paths: int = 12,
) -> tuple[list[RouteOption], list[RouteOption], list[IneligibleEdgeExplanation]]:
    adj, ineligible_edges = _build_adj(graph, vehicle_type)
    # Priority queue ordered by (total_minutes, tie_breaker, node, path, edge_ids, steps, reasons)
    counter = 0
    heap: list[tuple[float, int, str, list[str], list[str], list[RouteSegmentStep], list[str]]] = [
        (0.0, counter, start, [start], [], [], [])
    ]

    eligible_routes: list[RouteOption] = []
    ineligible_routes: list[RouteOption] = []
    seen_paths: set[tuple[str, ...]] = set()
    expansions = 0
    max_expansions = 2000

    while heap and expansions < max_expansions:
        expansions += 1
        cost, _, node, path, eids, steps, reasons = heapq.heappop(heap)
        if len(eligible_routes) >= max_paths and len(ineligible_routes) >= max_paths:
            break

        if node == goal:
            pkey = tuple(eids)
            if pkey in seen_paths:
                continue
            seen_paths.add(pkey)
            total_mins = round(cost, 2)
            total_km = round(sum(s.distance_km for s in steps), 2)
            eta = departure_minute + total_mins
            slack = round(deadline_minute - eta, 2) if deadline_minute is not None else None
            meets_deadline = True if deadline_minute is None else eta <= deadline_minute + 1e-6
            all_reasons = list(reasons)
            if not meets_deadline and deadline_minute is not None:
                all_reasons.append(
                    f"Misses deadline {_fmt_clock(deadline_minute)} (ETA {_fmt_clock(eta)}, late by {abs(slack or 0):.1f} min)."
                )
            opt = RouteOption(
                rank=0,
                path=path,
                edge_ids=eids,
                segments=steps,
                total_minutes=total_mins,
                total_distance_km=total_km,
                departure_minute=departure_minute,
                eta_minute=round(eta, 2),
                eta_clock=_fmt_clock(eta),
                meets_deadline=meets_deadline,
                deadline_slack_minutes=slack,
                eligible=len(all_reasons) == 0,
                ineligibility_reasons=all_reasons,
            )
            if opt.eligible:
                if len(eligible_routes) < max_paths:
                    eligible_routes.append(opt)
            else:
                if len(ineligible_routes) < max_paths:
                    ineligible_routes.append(opt)
            continue

        if len(path) > len(graph.nodes) + 1:
            continue

        enter_min = departure_minute + cost
        for nxt, edge in adj.get(node, []):
            if nxt in path:
                continue
            ok, code, reason = _edge_eligibility(edge, vehicle_type, enter_min)
            next_reasons = list(reasons)
            if not ok and reason:
                next_reasons.append(reason)
                if code == "outside_time_window":
                    ineligible_edges.append(
                        IneligibleEdgeExplanation(
                            edge_id=edge.id,
                            label=edge.label,
                            from_node=edge.from_node,
                            to_node=edge.to_node,
                            reason_code="outside_time_window",
                            explanation=reason,
                        )
                    )
            step = RouteSegmentStep(
                edge_id=edge.id,
                label=edge.label,
                from_node=node,
                to_node=nxt,
                minutes=round(edge.minutes, 2),
                distance_km=round(edge.distance_km, 2),
                enter_minute=round(enter_min, 2),
                exit_minute=round(enter_min + edge.minutes, 2),
            )
            counter += 1
            heapq.heappush(
                heap,
                (
                    cost + edge.minutes,
                    counter,
                    nxt,
                    path + [nxt],
                    eids + [edge.id],
                    steps + [step],
                    next_reasons,
                ),
            )

    eligible_routes.sort(key=lambda r: (r.total_minutes, r.total_distance_km))
    for i, r in enumerate(eligible_routes, start=1):
        r.rank = i
    ineligible_routes.sort(key=lambda r: (r.total_minutes, r.total_distance_km))
    for i, r in enumerate(ineligible_routes, start=1):
        r.rank = i

    return eligible_routes, ineligible_routes, ineligible_edges


def _diff_edges(ref: RoadGraph, edited: RoadGraph) -> list[dict[str, Any]]:
    ref_map = {e.id: e for e in ref.edges}
    ed_map = {e.id: e for e in edited.edges}
    changes: list[dict[str, Any]] = []
    for eid in sorted(set(ref_map) | set(ed_map)):
        if eid not in ref_map:
            changes.append({"edge_id": eid, "change": "added", "label": ed_map[eid].label})
        elif eid not in ed_map:
            changes.append({"edge_id": eid, "change": "removed", "label": ref_map[eid].label})
        else:
            r, e = ref_map[eid], ed_map[eid]
            diffs: dict[str, Any] = {}
            for field in (
                "minutes",
                "distance_km",
                "direction",
                "closed",
                "closure_reason",
                "open_after_minute",
                "close_after_minute",
            ):
                if getattr(r, field) != getattr(e, field):
                    diffs[field] = {"reference": getattr(r, field), "edited": getattr(e, field)}
            if sorted(r.allowed_vehicles) != sorted(e.allowed_vehicles):
                diffs["allowed_vehicles"] = {
                    "reference": sorted(r.allowed_vehicles),
                    "edited": sorted(e.allowed_vehicles),
                }
            if diffs:
                changes.append({"edge_id": eid, "label": e.label, "change": "modified", "fields": diffs})
    return changes


def compute_routes(req: RoutingRequest) -> RoutingResult:
    reference = get_reference_graph()
    graph = copy.deepcopy(req.graph) if req.graph is not None else get_reference_graph()
    node_ids = {n.id for n in graph.nodes}

    errors: list[str] = []
    warnings: list[str] = []
    if req.start not in node_ids:
        errors.append(f"Start node '{req.start}' not found in graph.")
    if req.goal not in node_ids:
        errors.append(f"Goal node '{req.goal}' not found in graph.")
    if errors:
        return RoutingResult(
            status="error",
            errors=errors,
            warnings=warnings,
            start=req.start,
            goal=req.goal,
            vehicle_type=req.vehicle_type,
            departure_minute=req.departure_minute,
            departure_clock=_fmt_clock(req.departure_minute),
            deadline_minute=req.deadline_minute,
            deadline_clock=_fmt_clock(req.deadline_minute) if req.deadline_minute is not None else None,
            reference_comparison=GraphDeltaSummary(
                reference_graph_id=reference.graph_id,
                reference_preserved=True,
                status="unreachable",
                changed_edges=_diff_edges(reference, graph),
            ),
            graph_snapshot=graph,
        )

    # Check if there's any one-way edge blocking direct reverse traversal
    eligible, ineligible, ineligible_edges = _enumerate_simple_paths(
        graph,
        req.start,
        req.goal,
        req.vehicle_type,
        req.departure_minute,
        req.deadline_minute,
        max_paths=max(req.max_alternatives, 4),
    )

    # Also document one-way constraints as explicit explanations when relevant
    for e in graph.edges:
        if e.direction == "one_way":
            if e.to_node == req.start or e.from_node == req.goal:
                ineligible_edges.append(
                    IneligibleEdgeExplanation(
                        edge_id=e.id,
                        label=e.label,
                        from_node=e.from_node,
                        to_node=e.to_node,
                        reason_code="wrong_direction",
                        explanation=f"Edge '{e.label}' is one-way ({e.from_node} → {e.to_node}); reverse travel is disallowed.",
                    )
                )

    # Run preserved reference case for direct comparison
    ref_eligible, _, _ = _enumerate_simple_paths(
        reference,
        req.start,
        req.goal,
        req.vehicle_type,
        req.departure_minute,
        req.deadline_minute,
        max_paths=2,
    )
    ref_best = ref_eligible[0] if ref_eligible else None
    ed_best = eligible[0] if eligible else None
    changed_edges = _diff_edges(reference, graph)

    if ref_best is None and ed_best is None:
        comp_status = "reference_unreachable"
        delta_mins = None
    elif ed_best is None:
        comp_status = "unreachable"
        delta_mins = None
    elif ref_best is None:
        comp_status = "rerouted"
        delta_mins = None
    else:
        delta_mins = round(ed_best.total_minutes - ref_best.total_minutes, 2)
        if ed_best.edge_ids == ref_best.edge_ids and abs(delta_mins) < 1e-6:
            comp_status = "unchanged"
        elif ed_best.edge_ids != ref_best.edge_ids:
            comp_status = "rerouted"
        elif delta_mins < 0:
            comp_status = "faster"
        else:
            comp_status = "slower"

    if ed_best is None:
        warnings.append(
            "No eligible route satisfies all active closures, vehicle restrictions, direction rules, and deadlines."
        )

    # Deduplicate ineligible edge explanations
    dedup_edges: list[IneligibleEdgeExplanation] = []
    seen_ie: set[tuple[str, str]] = set()
    for ie in ineligible_edges:
        k = (ie.edge_id, ie.reason_code)
        if k not in seen_ie:
            seen_ie.add(k)
            dedup_edges.append(ie)

    return RoutingResult(
        status="ok" if ed_best is not None else "no_eligible_route",
        errors=errors,
        warnings=warnings,
        start=req.start,
        goal=req.goal,
        vehicle_type=req.vehicle_type,
        departure_minute=req.departure_minute,
        departure_clock=_fmt_clock(req.departure_minute),
        deadline_minute=req.deadline_minute,
        deadline_clock=_fmt_clock(req.deadline_minute) if req.deadline_minute is not None else None,
        best_eligible_route=ed_best,
        alternative_routes=eligible[: req.max_alternatives],
        ineligible_routes=ineligible[: req.max_alternatives],
        ineligible_edges=dedup_edges,
        reference_comparison=GraphDeltaSummary(
            reference_graph_id=reference.graph_id,
            reference_preserved=True,
            reference_best_minutes=ref_best.total_minutes if ref_best else None,
            reference_best_path=ref_best.path if ref_best else [],
            edited_best_minutes=ed_best.total_minutes if ed_best else None,
            edited_best_path=ed_best.path if ed_best else [],
            delta_minutes=delta_mins,
            status=comp_status,  # type: ignore[arg-type]
            changed_edges=changed_edges,
        ),
        graph_snapshot=graph,
    )


def render_route_svg(result: RoutingResult) -> str:
    """Render a deterministic SVG route diagram for downloadable artifacts."""
    g = result.graph_snapshot
    node_map = {n.id: n for n in g.nodes}
    best_eids = set(result.best_eligible_route.edge_ids) if result.best_eligible_route else set()
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 360" width="820" height="360" font-family="system-ui, sans-serif">',
        '<rect width="820" height="360" fill="#FAFAFA" stroke="#E4E4E7"/>',
        f'<text x="20" y="28" font-size="14" font-weight="600" fill="#18181B">{g.name} · vehicle={result.vehicle_type} · status={result.status}</text>',
    ]
    for e in g.edges:
        u = node_map.get(e.from_node)
        v = node_map.get(e.to_node)
        if not u or not v:
            continue
        is_best = e.id in best_eids
        color = "#16A34A" if is_best else ("#DC2626" if e.closed else "#A1A1AA")
        dash = ' stroke-dasharray="6,4"' if e.closed else ""
        width = "4" if is_best else "2"
        lines.append(
            f'<line x1="{u.x}" y1="{u.y}" x2="{v.x}" y2="{v.y}" stroke="{color}" stroke-width="{width}"{dash}/>'
        )
        mx, my = (u.x + v.x) / 2, (u.y + v.y) / 2 - 6
        lines.append(
            f'<text x="{mx:.1f}" y="{my:.1f}" font-size="10" text-anchor="middle" fill="{color}">{e.id} ({e.minutes:g}m)</text>'
        )
    for n in g.nodes:
        fill = "#2563EB" if n.id == result.start else ("#EA4B35" if n.id == result.goal else "#FFFFFF")
        txt_fill = "#FFFFFF" if n.id in (result.start, result.goal) else "#18181B"
        lines.append(f'<circle cx="{n.x}" cy="{n.y}" r="18" fill="{fill}" stroke="#18181B" stroke-width="1.5"/>')
        lines.append(f'<text x="{n.x}" y="{n.y + 4}" font-size="9" text-anchor="middle" fill="{txt_fill}">{n.id[:6]}</text>')
        lines.append(f'<text x="{n.x}" y="{n.y + 32}" font-size="10" text-anchor="middle" fill="#52525B">{n.label}</text>')
    lines.append("</svg>")
    return "\n".join(lines)
