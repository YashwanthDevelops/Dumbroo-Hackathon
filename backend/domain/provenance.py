from __future__ import annotations

from collections import defaultdict

from backend.domain.models import (
    ConditionStatus,
    Observation,
    ProvenanceSummary,
    Report,
    RouteCondition,
    RouteOption,
)


def parse_hhmm(value: str) -> int:
    hours_s, mins_s = value.strip().split(":")
    return int(hours_s) * 60 + int(mins_s)


def format_hhmm(minutes: int) -> str:
    hours = (minutes // 60) % 24
    mins = minutes % 60
    return f"{hours:02d}:{mins:02d}"


def _resolve_report_origin(
    report: Report,
    reports_by_id: dict[str, Report],
    observations_by_id: dict[str, Observation],
) -> tuple[str | None, str | None, bool]:
    """Trace a report to its root origin_id and underlying observation_id.

    Returns (origin_id, observation_id, is_cyclic_or_missing).
    """
    visited: set[str] = {report.id}
    curr = report
    while curr.derived_from_report_id:
        parent_id = curr.derived_from_report_id
        if parent_id in visited:
            return None, None, True
        visited.add(parent_id)
        parent = reports_by_id.get(parent_id)
        if parent is None:
            return None, None, True
        curr = parent

    obs_id = curr.observation_id
    origin_id = curr.origin_id
    if obs_id and obs_id in observations_by_id:
        obs = observations_by_id[obs_id]
        origin_id = obs.origin_id or obs.id
        return origin_id, obs.id, False

    if origin_id and origin_id in observations_by_id:
        obs = observations_by_id[origin_id]
        return obs.origin_id or obs.id, obs.id, False

    return None, None, True


def analyze_provenance(
    reports: list[Report],
    observations: list[Observation],
    current_time: str,
    max_age_minutes: int = 20,
) -> ProvenanceSummary:
    """Collapse duplicate reports to distinct upstream origins and count qualifying observations."""
    reports_by_id = {r.id: r for r in reports}
    obs_by_id = {o.id: o for o in observations}

    mirror_groups: dict[str, list[str]] = defaultdict(list)
    cyclic_or_missing: list[str] = []
    seen_origins: set[str] = set()

    for report in reports:
        origin_id, _obs_id, invalid = _resolve_report_origin(report, reports_by_id, obs_by_id)
        if invalid or origin_id is None:
            cyclic_or_missing.append(report.id)
            continue
        seen_origins.add(origin_id)
        mirror_groups[origin_id].append(report.id)

    now_min = parse_hhmm(current_time)
    qualifying_origins: set[str] = set()
    for obs in observations:
        origin = obs.origin_id or obs.id
        seen_origins.add(origin)
        age = now_min - parse_hhmm(obs.observed_at)
        if 0 <= age <= max_age_minutes:
            qualifying_origins.add(origin)

    return ProvenanceSummary(
        total_reports=len(reports),
        distinct_origins=len(seen_origins),
        qualifying_observations=len(qualifying_origins),
        mirror_groups=dict(mirror_groups),
        cyclic_or_missing_reports=cyclic_or_missing,
    )


def _observation_matches_condition(
    obs: Observation,
    cond: RouteCondition,
    current_time: str,
) -> bool:
    if obs.segment != cond.segment:
        return False
    if obs.direction != cond.direction and obs.direction != "both":
        return False
    if obs.kind != cond.kind:
        return False
    if cond.vehicle_class not in obs.vehicle_classes:
        return False
    if cond.requires_authority and not obs.authoritative:
        return False

    now_min = parse_hhmm(current_time)
    obs_min = parse_hhmm(obs.observed_at)
    age = now_min - obs_min
    if age < 0 or age > cond.max_age_minutes:
        return False

    if obs.expires_at is not None:
        exp_min = parse_hhmm(obs.expires_at)
        win_start = parse_hhmm(cond.window_start)
        win_end = parse_hhmm(cond.window_end)
        if obs.status in ("restricted", "blocked", "uncertain"):
            # Any overlap with the crossing window applies
            if exp_min < win_start:
                return False
        else:
            # A clearance must cover the entire crossing window
            if exp_min < win_end:
                return False

    return True


def evaluate_routes(
    routes: list[RouteOption],
    observations: list[Observation],
    current_time: str,
    arrival_cutoff: str,
) -> list[RouteOption]:
    """Evaluate mandatory conditions and eligibility for each route option."""
    cutoff_min = parse_hhmm(arrival_cutoff)

    for route in routes:
        for cond in route.conditions:
            # Find qualifying observations deduplicated by origin_id
            matching: dict[str, Observation] = {}
            for obs in observations:
                if _observation_matches_condition(obs, cond, current_time):
                    origin = obs.origin_id or obs.id
                    existing = matching.get(origin)
                    if existing is None or parse_hhmm(obs.observed_at) >= parse_hhmm(existing.observed_at):
                        matching[origin] = obs

            if not matching:
                cond.status = ConditionStatus.UNRESOLVED
                cond.supporting_observation_id = None
                # Check if there is a stale observation for clearer explanation
                stale = [
                    o
                    for o in observations
                    if o.segment == cond.segment and o.kind == cond.kind
                ]
                if stale:
                    latest_stale = max(stale, key=lambda o: parse_hhmm(o.observed_at))
                    age = parse_hhmm(current_time) - parse_hhmm(latest_stale.observed_at)
                    cond.reason = (
                        f"Only stale observation {latest_stale.id} from {latest_stale.observed_at} "
                        f"({age}m old > {cond.max_age_minutes}m limit)"
                    )
                else:
                    cond.reason = f"No qualifying {cond.kind.replace('_', ' ')} observation"
                continue

            statuses = {o.status for o in matching.values()}
            if "restricted" in statuses or "blocked" in statuses:
                ruling = next(
                    o for o in matching.values() if o.status in ("restricted", "blocked")
                )
                cond.status = ConditionStatus.RULED_OUT
                cond.supporting_observation_id = ruling.id
                cond.reason = f"Ruled out by {ruling.id}: {ruling.text}"
            elif statuses == {"clear"}:
                supporting = max(matching.values(), key=lambda o: parse_hhmm(o.observed_at))
                cond.status = ConditionStatus.SUPPORTED
                cond.supporting_observation_id = supporting.id
                cond.reason = f"Supported by {supporting.id} at {supporting.observed_at}"
            else:
                cond.status = ConditionStatus.UNRESOLVED
                cond.supporting_observation_id = None
                cond.reason = "Conflicting or uncertain observations"

        eta_min = parse_hhmm(route.eta)
        if eta_min > cutoff_min:
            route.eligible = False
            route.exclusion_reason = f"ETA {route.eta} exceeds arrival cutoff {arrival_cutoff}"
        elif any(c.status == ConditionStatus.RULED_OUT for c in route.conditions):
            route.eligible = False
            ruled = [c.id for c in route.conditions if c.status == ConditionStatus.RULED_OUT]
            route.exclusion_reason = f"Mandatory condition ruled out: {', '.join(ruled)}"
        elif all(c.status == ConditionStatus.SUPPORTED for c in route.conditions):
            route.eligible = True
            route.exclusion_reason = None
        else:
            route.eligible = False
            unresolved = [c.kind.replace("_", " ") for c in route.conditions if c.status == ConditionStatus.UNRESOLVED]
            route.exclusion_reason = f"Unresolved conditions: {', '.join(unresolved)}"

    return routes
