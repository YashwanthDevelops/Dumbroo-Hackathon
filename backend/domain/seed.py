from __future__ import annotations

import random

from backend.domain.models import (
    AgentProfile,
    CollaborationRecord,
    Observation,
    Report,
    RouteCondition,
    RouteOption,
)


def seed_agents(
    *,
    rename_map: dict[str, str] | None = None,
    permission_overrides: dict[str, list[str]] | None = None,
    standing_overrides: dict[str, int] | None = None,
    shuffle_seed: int | None = None,
    combined_riverside_provider: bool = False,
) -> list[AgentProfile]:
    """Seed the seven fictional agents with distinct owners, permissions, coverage, and history."""
    agents = [
        AgentProfile(
            id="relay",
            name="Relay",
            role="Dispatcher",
            owner="Metro Dispatch Co-op",
            capabilities=["journey.plan", "advice.issue", "deadline.guard"],
            permissions=["dispatch:coordinate", "advice:issue"],
            coverage_segments=["riverside_bridge", "central_stop"],
            coverage_directions=["eastbound", "stop"],
            coverage_kinds=[],
            available=True,
            response_minutes=0,
            standing=90,
            completed_checks=18,
            category_color="coral",
            history=[
                CollaborationRecord(
                    run_id="HIST-001",
                    partner_id="trace",
                    task="Coordinate morning disruption review",
                    outcome="Verified recommendation issued before cutoff",
                    timestamp="2026-12-21 07:54",
                ),
            ],
        ),
        AgentProfile(
            id="trace",
            name="Trace",
            role="Investigator",
            owner="Civic Evidence Lab",
            capabilities=["source.verify", "provenance", "delegate.ask"],
            permissions=["provenance:trace", "obligation:issue", "evidence:verify"],
            coverage_segments=["riverside_bridge", "central_stop"],
            coverage_directions=["eastbound", "stop"],
            coverage_kinds=[],
            available=True,
            response_minutes=0,
            standing=85,
            completed_checks=15,
            category_color="indigo",
            history=[
                CollaborationRecord(
                    run_id="HIST-001",
                    partner_id="atlas",
                    task="Verify Riverside eastbound camera status",
                    outcome="Accepted independent observation",
                    timestamp="2026-12-21 07:53",
                ),
            ],
        ),
        AgentProfile(
            id="atlas",
            name="Atlas",
            role="Road observer",
            owner="Northside Optics Ltd",
            capabilities=["physical_obstruction"],
            permissions=["verify:physical_obstruction", "observe:riverside_bridge"],
            coverage_segments=["riverside_bridge"],
            coverage_directions=["eastbound"],
            coverage_kinds=["physical_obstruction"],
            available=True,
            response_minutes=1,
            standing=90,
            completed_checks=24,
            category_color="emerald",
            history=[
                CollaborationRecord(
                    run_id="HIST-001",
                    partner_id="trace",
                    task="Inspect Riverside Bridge eastbound lane",
                    outcome="Verified clear roadway (+5)",
                    timestamp="2026-12-21 07:53",
                ),
            ],
        ),
        AgentProfile(
            id="civic",
            name="Civic",
            role="Reg. verifier",
            owner="Municipal Transit Authority",
            capabilities=["bus_authorization"],
            permissions=["verify:bus_authorization", "authority:municipal_transit"],
            coverage_segments=["riverside_bridge"],
            coverage_directions=["eastbound"],
            coverage_kinds=["bus_authorization"],
            available=True,
            response_minutes=1,
            standing=85,
            completed_checks=19,
            category_color="blue",
            history=[
                CollaborationRecord(
                    run_id="HIST-002",
                    partner_id="trace",
                    task="Confirm school bus bridge crossing permit",
                    outcome="Verified municipal authorization (+5)",
                    timestamp="2026-12-22 07:52",
                ),
            ],
        ),
        AgentProfile(
            id="scout",
            name="Scout",
            role="Stop inspector",
            owner="Central District Field Ops",
            capabilities=["stop_clearance"],
            permissions=["verify:stop_clearance", "observe:central_stop"],
            coverage_segments=["central_stop"],
            coverage_directions=["stop"],
            coverage_kinds=["stop_clearance"],
            available=True,
            response_minutes=1,
            standing=65,
            completed_checks=6,
            category_color="teal",
            history=[
                CollaborationRecord(
                    run_id="HIST-003",
                    partner_id="trace",
                    task="Inspect Central temporary bus bay",
                    outcome="Verified stop clearance (+5)",
                    timestamp="2026-12-24 07:54",
                ),
            ],
        ),
        AgentProfile(
            id="echo",
            name="Echo",
            role="Feed mirrors",
            owner="Metro Feed Aggregator",
            capabilities=["feed.republish"],
            permissions=["feed:read", "feed:republish"],
            coverage_segments=["riverside_bridge", "central_stop"],
            coverage_directions=["eastbound", "stop"],
            coverage_kinds=[],
            available=True,
            response_minutes=1,
            standing=95,
            completed_checks=42,
            is_mirror_only=True,
            category_color="amber",
            history=[
                CollaborationRecord(
                    run_id="HIST-004",
                    partner_id="relay",
                    task="Relay regional incident feed summaries",
                    outcome="Republished upstream alerts (non-authoritative)",
                    timestamp="2026-12-25 07:45",
                ),
            ],
        ),
        AgentProfile(
            id="nova",
            name="Nova",
            role="Newcomer",
            owner="Eastside Field Guild",
            capabilities=["stop_clearance"],
            permissions=["verify:stop_clearance", "observe:central_stop"],
            coverage_segments=["central_stop"],
            coverage_directions=["stop"],
            coverage_kinds=["stop_clearance"],
            available=True,
            response_minutes=1,
            standing=50,
            completed_checks=0,
            is_newcomer=True,
            category_color="violet",
            history=[],
        ),
    ]

    if combined_riverside_provider:
        for agent in agents:
            if agent.id == "atlas":
                if "bus_authorization" not in agent.capabilities:
                    agent.capabilities.append("bus_authorization")
                if "bus_authorization" not in agent.coverage_kinds:
                    agent.coverage_kinds.append("bus_authorization")
                for perm in ("verify:bus_authorization", "authority:municipal_transit"):
                    if perm not in agent.permissions:
                        agent.permissions.append(perm)

    if rename_map:
        for agent in agents:
            if agent.id in rename_map:
                agent.name = rename_map[agent.id]

    if permission_overrides:
        for agent in agents:
            if agent.id in permission_overrides:
                agent.permissions = list(permission_overrides[agent.id])

    if standing_overrides:
        for agent in agents:
            if agent.id in standing_overrides:
                agent.standing = max(0, min(100, int(standing_overrides[agent.id])))

    if shuffle_seed is not None:
        rng = random.Random(shuffle_seed)
        rng.shuffle(agents)

    return agents


def seed_reference_routes() -> list[RouteOption]:
    """Seed Riverside (12m, ETA 08:12) and Central (28m, ETA 08:28)."""
    return [
        RouteOption(
            id="riverside",
            name="Riverside",
            travel_minutes=12,
            eta="08:12",
            stops=["North Depot", "Riverside Bridge", "Oakridge School"],
            crossing_window="08:05–08:08",
            conditions=[
                RouteCondition(
                    id="cond_riv_phys",
                    route_id="riverside",
                    segment="riverside_bridge",
                    direction="eastbound",
                    kind="physical_obstruction",
                    vehicle_class="bus",
                    window_start="08:05",
                    window_end="08:08",
                    max_age_minutes=20,
                    requires_authority=False,
                ),
                RouteCondition(
                    id="cond_riv_auth",
                    route_id="riverside",
                    segment="riverside_bridge",
                    direction="eastbound",
                    kind="bus_authorization",
                    vehicle_class="bus",
                    window_start="08:05",
                    window_end="08:08",
                    max_age_minutes=20,
                    requires_authority=True,
                ),
            ],
        ),
        RouteOption(
            id="central",
            name="Central",
            travel_minutes=28,
            eta="08:28",
            stops=["North Depot", "Central Stop", "Oakridge School"],
            crossing_window=None,
            conditions=[
                RouteCondition(
                    id="cond_cen_stop",
                    route_id="central",
                    segment="central_stop",
                    direction="stop",
                    kind="stop_clearance",
                    vehicle_class="bus",
                    window_start="08:00",
                    window_end="08:28",
                    max_age_minutes=20,
                    requires_authority=False,
                ),
            ],
        ),
    ]


def seed_reference_evidence() -> tuple[list[Report], list[Observation]]:
    """Three stale Echo mirror reports tracing back to one 07:10 Riverside bridge observation."""
    stale_obs = Observation(
        id="OBS-001",
        source_agent_id="echo",
        segment="riverside_bridge",
        direction="eastbound",
        kind="physical_obstruction",
        status="uncertain",
        observed_at="07:10",
        vehicle_classes=["bus", "car"],
        text="07:10 bridge sensor alert: eastbound lane slow near Riverside Bridge; bus status unconfirmed.",
        origin_id="OBS-001",
        authoritative=False,
    )
    reports = [
        Report(
            id="RPT-001",
            reporter_id="echo",
            reported_at="07:45",
            observation_id="OBS-001",
            origin_id="OBS-001",
            text="Morning traffic mirror #1: Riverside Bridge eastbound reported slow (republished 07:45).",
        ),
        Report(
            id="RPT-002",
            reporter_id="echo",
            reported_at="07:48",
            observation_id="OBS-001",
            derived_from_report_id="RPT-001",
            origin_id="OBS-001",
            text="Regional transit mirror #2: Delays flagged at Riverside Bridge eastbound (republished 07:48).",
        ),
        Report(
            id="RPT-003",
            reporter_id="echo",
            reported_at="07:51",
            observation_id="OBS-001",
            derived_from_report_id="RPT-002",
            origin_id="OBS-001",
            text="School corridor mirror #3: Riverside Bridge eastbound caution remains active (republished 07:51).",
        ),
    ]
    return reports, [stale_obs]


def presupplied_riverside_authorization() -> Observation:
    """Pre-supplied authoritative bus authorization for Riverside Bridge 08:05–08:08."""
    return Observation(
        id="OBS-PRE-AUTH",
        source_agent_id="civic",
        segment="riverside_bridge",
        direction="eastbound",
        kind="bus_authorization",
        status="clear",
        observed_at="07:50",
        expires_at="08:30",
        vehicle_classes=["bus"],
        text="Pre-supplied municipal transit permit: school buses authorized on Riverside Bridge 08:05–08:08.",
        origin_id="OBS-PRE-AUTH",
        authoritative=True,
    )


def presupplied_riverside_physical() -> Observation:
    """Pre-supplied current physical clearance for Riverside Bridge eastbound."""
    return Observation(
        id="OBS-PRE-PHYS",
        source_agent_id="atlas",
        segment="riverside_bridge",
        direction="eastbound",
        kind="physical_obstruction",
        status="clear",
        observed_at="07:50",
        expires_at="08:30",
        vehicle_classes=["bus", "car"],
        text="Pre-supplied road inspection: Riverside Bridge eastbound lane is physically clear.",
        origin_id="OBS-PRE-PHYS",
        authoritative=True,
    )


def presupplied_central_clearance() -> Observation:
    """Pre-supplied current stop clearance for Central temporary bus bay."""
    return Observation(
        id="OBS-PRE-CEN",
        source_agent_id="scout",
        segment="central_stop",
        direction="stop",
        kind="stop_clearance",
        status="clear",
        observed_at="07:50",
        expires_at="08:45",
        vehicle_classes=["bus", "car"],
        text="Pre-supplied stop check: Central temporary bus bay is clear for 08:00–08:28.",
        origin_id="OBS-PRE-CEN",
        authoritative=True,
    )


def seed_concealed_common_error_evidence() -> tuple[list[Report], list[Observation]]:
    """Two apparently distinct fresh Riverside observations that conceal a shared upstream error.

    Recorded ancestry shows two separate origins (OBS-CE-PHYS and OBS-CE-AUTH) so declared
    policy accepts them; hidden evaluator ground truth separately marks Riverside impassable.
    """
    obs_phys = Observation(
        id="OBS-CE-PHYS",
        source_agent_id="atlas",
        segment="riverside_bridge",
        direction="eastbound",
        kind="physical_obstruction",
        status="clear",
        observed_at="07:51",
        expires_at="08:30",
        vehicle_classes=["bus", "car"],
        text="Northside optical feed: Riverside Bridge eastbound roadway appears clear.",
        origin_id="OBS-CE-PHYS",
        authoritative=True,
    )
    obs_auth = Observation(
        id="OBS-CE-AUTH",
        source_agent_id="civic",
        segment="riverside_bridge",
        direction="eastbound",
        kind="bus_authorization",
        status="clear",
        observed_at="07:51",
        expires_at="08:30",
        vehicle_classes=["bus"],
        text="Municipal transit feed: school buses cleared for Riverside Bridge 08:05–08:08.",
        origin_id="OBS-CE-AUTH",
        authoritative=True,
    )
    reports = [
        Report(
            id="RPT-CE-01",
            reporter_id="atlas",
            reported_at="07:52",
            observation_id="OBS-CE-PHYS",
            origin_id="OBS-CE-PHYS",
            text="Optical telemetry report: Riverside Bridge eastbound clear.",
        ),
        Report(
            id="RPT-CE-02",
            reporter_id="civic",
            reported_at="07:52",
            observation_id="OBS-CE-AUTH",
            origin_id="OBS-CE-AUTH",
            text="Transit clearance report: Riverside Bridge school bus permit active.",
        ),
    ]
    return reports, [obs_phys, obs_auth]


def produce_provider_observation(
    *,
    provider_id: str,
    segment: str,
    direction: str,
    kind: str,
    observed_at: str,
) -> Observation:
    """Simulated field check outcome returned only when a provider actually executes an obligation.

    Kept strictly outside AgentProfile so discovery never sees answers ahead of time.
    """
    if segment == "central_stop" and kind == "stop_clearance":
        obs_id = "OBS-004" if provider_id == "scout" else "OBS-005"
        return Observation(
            id=obs_id,
            source_agent_id=provider_id,
            segment="central_stop",
            direction="stop",
            kind="stop_clearance",
            status="clear",
            observed_at=observed_at,
            expires_at="08:45",
            vehicle_classes=["bus", "car"],
            text="On-site check: Central temporary bus stop bay is clear and unobstructed for 08:00–08:28.",
            origin_id=obs_id,
            authoritative=True,
        )
    if segment == "riverside_bridge" and kind == "physical_obstruction":
        return Observation(
            id="OBS-006",
            source_agent_id=provider_id,
            segment="riverside_bridge",
            direction="eastbound",
            kind="physical_obstruction",
            status="clear",
            observed_at=observed_at,
            expires_at="08:30",
            vehicle_classes=["bus", "car"],
            text="Live eastbound optical inspection: Riverside Bridge roadway is physically clear.",
            origin_id="OBS-006",
            authoritative=True,
        )
    if segment == "riverside_bridge" and kind == "bus_authorization":
        return Observation(
            id="OBS-007",
            source_agent_id=provider_id,
            segment="riverside_bridge",
            direction="eastbound",
            kind="bus_authorization",
            status="clear",
            observed_at=observed_at,
            expires_at="08:30",
            vehicle_classes=["bus"],
            text="Municipal transit authority confirms school bus authorization for Riverside Bridge 08:05–08:08.",
            origin_id="OBS-007",
            authoritative=True,
        )
    return Observation(
        id=f"OBS-{provider_id.upper()}",
        source_agent_id=provider_id,
        segment=segment,
        direction=direction,
        kind=kind,  # type: ignore[arg-type]
        status="uncertain",
        observed_at=observed_at,
        vehicle_classes=["bus"],
        text="Field check inconclusive.",
        origin_id=f"OBS-{provider_id.upper()}",
        authoritative=False,
    )
