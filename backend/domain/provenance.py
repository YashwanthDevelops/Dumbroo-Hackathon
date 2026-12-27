from __future__ import annotations

from collections import defaultdict

from backend.domain.models import (
    ConditionStatus,
    Observation,
    OriginDetail,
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


def _resolve_observation_origin(
    obs: Observation,
    observations_by_id: dict[str, Observation],
) -> tuple[str | None, bool]:
    """Trace an observation's derivation chain to its root origin_id.

    Returns (origin_id, is_cyclic_or_missing).
    Missing ancestry (no origin_id and no valid derived_from_id) or citation cycles
    return (None, True) so they add zero corroboration.
    """
    visited: set[str] = {obs.id}
    curr = obs
    while curr.derived_from_id:
        parent_id = curr.derived_from_id
        if parent_id in visited:
            return None, True
        visited.add(parent_id)
        parent = observations_by_id.get(parent_id)
        if parent is None:
            return None, True
        curr = parent

    if not curr.origin_id:
        return None, True
    return curr.origin_id, False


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

    obs: Observation | None = None
    if curr.observation_id and curr.observation_id in observations_by_id:
        obs = observations_by_id[curr.observation_id]
    elif curr.origin_id and curr.origin_id in observations_by_id:
        obs = observations_by_id[curr.origin_id]

    if obs is None:
        return None, None, True

    root_origin, obs_invalid = _resolve_observation_origin(obs, observations_by_id)
    if obs_invalid or root_origin is None:
        return None, None, True
    return root_origin, obs.id, False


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
    reported_times_by_origin: dict[str, list[str]] = defaultdict(list)
    cyclic_or_missing_reports: list[str] = []
    cyclic_or_missing_observations: list[str] = []
    seen_origins: set[str] = set()
    origin_obs: dict[str, Observation] = {}

    for report in reports:
        origin_id, _obs_id, invalid = _resolve_report_origin(report, reports_by_id, obs_by_id)
        if invalid or origin_id is None:
            cyclic_or_missing_reports.append(report.id)
            continue
        seen_origins.add(origin_id)
        mirror_groups[origin_id].append(report.id)
        reported_times_by_origin[origin_id].append(report.reported_at)

    now_min = parse_hhmm(current_time)
    qualifying_origins: set[str] = set()
    for obs in observations:
        origin, invalid = _resolve_observation_origin(obs, obs_by_id)
        if invalid or origin is None:
            cyclic_or_missing_observations.append(obs.id)
            continue
        seen_origins.add(origin)
        existing = origin_obs.get(origin)
        if existing is None or parse_hhmm(obs.observed_at) >= parse_hhmm(existing.observed_at):
            origin_obs[origin] = obs
        age = now_min - parse_hhmm(obs.observed_at)
        if 0 <= age <= max_age_minutes:
            qualifying_origins.add(origin)

    origin_details: list[OriginDetail] = []
    for origin_id in sorted(seen_origins):
        obs = origin_obs.get(origin_id)
        if obs is None:
            continue
        age = now_min - parse_hhmm(obs.observed_at)
        is_qualifying = 0 <= age <= max_age_minutes
        stale_reason = (
            None
            if is_qualifying
            else (
                f"Observation from {obs.observed_at} is {age}m old (> {max_age_minutes}m limit)"
                if age > max_age_minutes
                else f"Observation timestamp {obs.observed_at} is in the future relative to {current_time}"
            )
        )
        rep_ids = mirror_groups.get(origin_id, [])
        rep_times = sorted(set(reported_times_by_origin.get(origin_id, [])))
        origin_details.append(
            OriginDetail(
                origin_id=origin_id,
                observation_id=obs.id,
                source_agent_id=obs.source_agent_id,
                segment=obs.segment,
                direction=obs.direction,
                kind=obs.kind,
                status=obs.status,
                observed_at=obs.observed_at,
                expires_at=obs.expires_at,
                authoritative=obs.authoritative,
                text=obs.text,
                report_ids=rep_ids,
                reported_times=rep_times,
                report_count=len(rep_ids),
                qualifying=is_qualifying,
                stale_reason=stale_reason,
            )
        )

    return ProvenanceSummary(
        total_reports=len(reports),
        distinct_origins=len(seen_origins),
        qualifying_observations=len(qualifying_origins),
        mirror_groups=dict(mirror_groups),
        cyclic_or_missing_reports=cyclic_or_missing_reports,
        cyclic_or_missing_observations=cyclic_or_missing_observations,
        origin_details=origin_details,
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
    obs_by_id = {o.id: o for o in observations}

    # Pre-resolve valid observations (missing or cyclic ancestry adds zero corroboration)
    valid_obs_with_origin: list[tuple[Observation, str]] = []
    for obs in observations:
        origin, invalid = _resolve_observation_origin(obs, obs_by_id)
        if not invalid and origin is not None:
            valid_obs_with_origin.append((obs, origin))

    for route in routes:
        for cond in route.conditions:
            # Find qualifying observations deduplicated by resolved root origin_id
            matching: dict[str, Observation] = {}
            for obs, origin in valid_obs_with_origin:
                if _observation_matches_condition(obs, cond, current_time):
                    existing = matching.get(origin)
                    if existing is None or parse_hhmm(obs.observed_at) >= parse_hhmm(existing.observed_at):
                        matching[origin] = obs

            if not matching:
                cond.status = ConditionStatus.UNRESOLVED
                cond.supporting_observation_id = None
                # Check if there is a stale valid-ancestry observation for clearer explanation
                stale = [
                    o
                    for o, _orig in valid_obs_with_origin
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
