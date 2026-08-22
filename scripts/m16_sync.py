from __future__ import annotations

from pathlib import Path


def replace(path: str, old: str, new: str) -> None:
    file = Path(path)
    value = file.read_text()
    if old not in value:
        raise SystemExit(f"expected pattern missing in {path}: {old[:80]!r}")
    file.write_text(value.replace(old, new, 1))


def main() -> None:
    config = "backend/src/nomadgrid/shared/config.py"
    replace(
        config,
        '    routing_provider: str = Field(default="fake", alias="ROUTING_PROVIDER")\n',
        '    routing_provider: str = Field(default="fake", alias="ROUTING_PROVIDER")\n'
        '    routing_osrm_base_url: str | None = Field(default=None, alias="ROUTING_OSRM_BASE_URL")\n'
        '    routing_osrm_profile: str = Field(default="driving", alias="ROUTING_OSRM_PROFILE")\n'
        '    routing_timeout_seconds: float = Field(\n'
        '        default=8.0, alias="ROUTING_TIMEOUT_SECONDS", ge=1.0, le=30.0\n'
        '    )\n',
    )
    replace(
        config,
        '    pilot_stage: str = Field(default="prelaunch", alias="PILOT_STAGE")\n',
        '    pilot_stage: str = Field(default="prelaunch", alias="PILOT_STAGE")\n'
        '    pilot_min_published_supply: int = Field(\n'
        '        default=5, alias="PILOT_MIN_PUBLISHED_SUPPLY", ge=0, le=100000\n'
        '    )\n'
        '    pilot_min_stage_gate_searches: int = Field(\n'
        '        default=20, alias="PILOT_MIN_STAGE_GATE_SEARCHES", ge=0, le=1000000\n'
        '    )\n'
        '    pilot_min_search_success_rate: float = Field(\n'
        '        default=0.70, alias="PILOT_MIN_SEARCH_SUCCESS_RATE", ge=0, le=1\n'
        '    )\n'
        '    pilot_min_confirmed_bookings: int = Field(\n'
        '        default=5, alias="PILOT_MIN_CONFIRMED_BOOKINGS", ge=0, le=1000000\n'
        '    )\n'
        '    pilot_max_critical_open_cases: int = Field(\n'
        '        default=0, alias="PILOT_MAX_CRITICAL_OPEN_CASES", ge=0, le=10000\n'
        '    )\n',
    )

    prod = "backend/src/nomadgrid/shared/production_config.py"
    replace(
        prod,
        '    if settings.routing_provider.lower() == "fake":\n'
        '        errors.append("fake routing is forbidden in production")\n',
        '    routing_mode = settings.routing_provider.lower()\n'
        '    if routing_mode != "osrm":\n'
        '        errors.append("ROUTING_PROVIDER must be osrm in production")\n'
        '    if routing_mode == "osrm":\n'
        '        if not settings.routing_osrm_base_url:\n'
        '            errors.append("ROUTING_OSRM_BASE_URL is required in production")\n'
        '        else:\n'
        '            parsed = urlparse(settings.routing_osrm_base_url)\n'
        '            if parsed.scheme != "https" or not parsed.netloc:\n'
        '                errors.append("ROUTING_OSRM_BASE_URL must be HTTPS in production")\n',
    )

    app = "backend/src/nomadgrid/app.py"
    replace(
        app,
        "from pydantic import BaseModel\n\n",
        "from pydantic import BaseModel\n\n"
        "from nomadgrid.activation.router import admin_router as activation_admin_router\n"
        "from nomadgrid.activation.router import public_router as activation_public_router\n",
    )
    replace(
        app,
        "from nomadgrid.journeys.provider import RoutingProvider, UnconfiguredRoutingProvider\n",
        "from nomadgrid.journeys.osrm import OSRMRoutingProvider\n"
        "from nomadgrid.journeys.provider import RoutingProvider, UnconfiguredRoutingProvider\n",
    )
    replace(
        app,
        '    if mode == "fake":\n'
        "        if not settings.is_nonproduction:\n"
        '            raise RuntimeError("Fake routing cannot run in production")\n'
        "        return FakeRoutingProvider()\n"
        "    return UnconfiguredRoutingProvider()\n",
        '    if mode == "fake":\n'
        "        if not settings.is_nonproduction:\n"
        '            raise RuntimeError("Fake routing cannot run in production")\n'
        "        return FakeRoutingProvider()\n"
        '    if mode == "osrm" and settings.routing_osrm_base_url:\n'
        "        return OSRMRoutingProvider(\n"
        "            base_url=settings.routing_osrm_base_url,\n"
        "            profile=settings.routing_osrm_profile,\n"
        "            timeout_seconds=settings.routing_timeout_seconds,\n"
        "        )\n"
        "    return UnconfiguredRoutingProvider()\n",
    )
    replace(app, '        version="0.15.0",\n', '        version="0.16.0",\n')
    replace(
        app,
        "    app.include_router(pilot_admin_router)\n",
        "    app.include_router(pilot_admin_router)\n"
        "    app.include_router(activation_public_router)\n"
        "    app.include_router(activation_admin_router)\n",
    )

    pilot = "backend/src/nomadgrid/pilot/router.py"
    replace(
        pilot,
        "    event_id = uuid4()\n    now = datetime.now(UTC)\n    await session.execute(\n",
        "    event_id = uuid4()\n"
        "    now = datetime.now(UTC)\n"
        "    active_corridor = await session.execute(\n"
        '        text("SELECT id FROM pilot_corridors WHERE state=\'active\' LIMIT 1")\n'
        "    )\n"
        "    corridor_id = active_corridor.scalar_one_or_none()\n"
        "    await session.execute(\n",
    )
    replace(
        pilot,
        '            "(id,anonymous_session_id,event_type,screen,resource_type,resource_id,outcome,"\n'
        '            "latency_ms,created_at) VALUES "\n'
        '            "(:id,:session_id,:event_type,:screen,:resource_type,:resource_id,:outcome,"\n'
        '            ":latency_ms,:created_at)"\n',
        '            "(id,anonymous_session_id,corridor_id,event_type,screen,resource_type,"\n'
        '            "resource_id,outcome,latency_ms,created_at) VALUES "\n'
        '            "(:id,:session_id,:corridor_id,:event_type,:screen,:resource_type,"\n'
        '            ":resource_id,:outcome,:latency_ms,:created_at)"\n',
    )
    replace(
        pilot,
        '            "session_id": payload.anonymous_session_id,\n',
        '            "session_id": payload.anonymous_session_id,\n'
        '            "corridor_id": corridor_id,\n',
    )

    activation = Path("backend/src/nomadgrid/activation/router.py")
    value = activation.read_text()
    value = value.replace(
        '            message="All production activation attestations must be current before activation.",\n'
        '            details={"missing": [item.value for item in missing]},\n',
        '            message="All production activation attestations must be current before activation: "\n'
        '            + ", ".join(item.value for item in missing),\n',
    )
    value = value.replace(
        "    published_supply = int(parking.scalar_one()) + int(stays.scalar_one())\n",
        "    published_parking = int(parking.scalar_one())\n"
        "    published_stays = int(stays.scalar_one())\n"
        "    published_supply = published_parking + published_stays\n",
    )
    value = value.replace(
        "        published_parking=int(parking.scalar_one()) if False else published_supply - int(stays.scalar_one()),\n"
        "        published_stays=int(stays.scalar_one()) if False else int(stays.scalar_one()),\n",
        "        published_parking=published_parking,\n"
        "        published_stays=published_stays,\n",
    )
    value = value.replace(
        '            "AND l.approved_revision=l.verification_revision AND ST_Intersects(p.location::geometry,"\n',
        '            "AND l.approved_revision=l.verification_revision "\n'
        '            "AND ST_Intersects(p.location::geometry,"\n',
    )
    value = value.replace(
        '            "AND s.approved_revision=s.verification_revision AND ST_Intersects(p.location::geometry,"\n',
        '            "AND s.approved_revision=s.verification_revision "\n'
        '            "AND ST_Intersects(p.location::geometry,"\n',
    )
    value = value.replace(
        '            "JOIN bookable_resources br ON br.id=i.resource_id JOIN properties p ON p.id=br.property_id "\n',
        '            "JOIN bookable_resources br ON br.id=i.resource_id "\n'
        '            "JOIN properties p ON p.id=br.property_id "\n',
    )
    activation.write_text(value)

    ci = ".github/workflows/ci.yml"
    replace(
        ci,
        "            tests/test_route_services.py \\\n            tests/test_stays.py\n",
        "            tests/test_route_services.py \\\n"
        "            tests/test_stays.py \\\n"
        "            tests/test_osrm_routing.py\n",
    )
    replace(
        ci,
        "      - name: Re-prove milestone 15 migration rollback\n",
        "      - name: Re-prove milestone 16 migration rollback\n",
    )
    replace(
        ci,
        "        run: cd backend && uv run alembic downgrade 0015 && uv run alembic upgrade head\n",
        "        run: cd backend && uv run alembic downgrade 0016 && uv run alembic upgrade head\n",
    )
    replace(
        ci,
        "            tests/test_m14_integration.py \\\n            tests/test_m15_integration.py\n",
        "            tests/test_m14_integration.py \\\n"
        "            tests/test_m15_integration.py \\\n"
        "            tests/test_m16_integration.py\n",
    )

    env = Path(".env.example")
    value = env.read_text()
    value = value.replace(
        "ROUTING_PROVIDER=fake\n",
        "ROUTING_PROVIDER=fake\n"
        "ROUTING_OSRM_BASE_URL=\n"
        "ROUTING_OSRM_PROFILE=driving\n"
        "ROUTING_TIMEOUT_SECONDS=8\n",
        1,
    )
    value = value.replace(
        "PILOT_STAGE=prelaunch\n",
        "PILOT_STAGE=prelaunch\n"
        "PILOT_MIN_PUBLISHED_SUPPLY=5\n"
        "PILOT_MIN_STAGE_GATE_SEARCHES=20\n"
        "PILOT_MIN_SEARCH_SUCCESS_RATE=0.70\n"
        "PILOT_MIN_CONFIRMED_BOOKINGS=5\n"
        "PILOT_MAX_CRITICAL_OPEN_CASES=0\n",
        1,
    )
    env.write_text(value)

    build = Path("docs/BUILD_LOG.md")
    value = build.read_text()
    marker = "Milestone 16 live corridor pilot and production activation"
    if marker not in value:
        value += """

---

## 2026-08-23 — Milestone 16 live corridor pilot and production activation

Added versioned PostgreSQL-backed corridor activation with one-active-corridor enforcement, explicit acquisition cohorts, six reviewed production attestations, pause semantics and server-owned event attribution. Added evidence-based stage gates over verified published supply, corridor search success, confirmed/cancelled bookings and unresolved critical pilot cases. Stage-gate data remains derived evidence and cannot mutate authoritative marketplace state.

Added a real OSRM-compatible routing adapter behind the existing routing-provider boundary. Production now requires an HTTPS OSRM endpoint rather than merely rejecting the fake provider. OIDC, payment, private object-storage and routing production gates continue to fail closed. Alembic `0017` carries activation state and corridor attribution. A real geography, provider credentials, verified supply and named operations ownership remain deployment/field inputs rather than source-code defaults.
"""
        build.write_text(value)

    boundaries = Path("docs/architecture/domain-boundaries.md")
    value = boundaries.read_text()
    marker = "## Live corridor activation"
    if marker not in value:
        value += """

## Live corridor activation

- The `activation` module owns corridor lifecycle, non-secret readiness attestations and derived expansion stage gates. It does not own identity, routing, listings, bookings, payments, storage or trust truth.
- At most one corridor can be active. Activation requires current attestations for identity, routing, payments, storage, anchor supply and operations; the database stores only evidence references, never provider credentials.
- Public pilot events are attributed server-side to the active corridor. Clients cannot choose corridor IDs for telemetry.
- Stage-gate metrics are decision evidence only. Their thresholds cannot auto-publish supply, confirm bookings, approve trust or change payment state.
- OSRM is a replaceable routing adapter. Provider responses remain derived route snapshots; PostgreSQL/PostGIS remains authoritative for NomadGrid-owned journey and corridor state.
"""
        boundaries.write_text(value)


if __name__ == "__main__":
    main()
