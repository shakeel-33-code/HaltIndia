from __future__ import annotations

from pathlib import Path


def replace(path: str, old: str, new: str) -> None:
    file = Path(path)
    value = file.read_text()
    if old not in value:
        raise SystemExit(f"expected pattern missing in {path}: {old[:100]!r}")
    file.write_text(value.replace(old, new, 1))


def main() -> None:
    config = "backend/src/nomadgrid/shared/config.py"
    value = Path(config).read_text()
    if "pilot_min_active_participants" not in value:
        replace(
            config,
            "    pilot_max_critical_open_cases: int = Field(\n"
            "        default=0, alias=\"PILOT_MAX_CRITICAL_OPEN_CASES\", ge=0, le=10000\n"
            "    )\n",
            "    pilot_max_critical_open_cases: int = Field(\n"
            "        default=0, alias=\"PILOT_MAX_CRITICAL_OPEN_CASES\", ge=0, le=10000\n"
            "    )\n"
            "    pilot_min_active_participants: int = Field(\n"
            "        default=5, alias=\"PILOT_MIN_ACTIVE_PARTICIPANTS\", ge=0, le=100000\n"
            "    )\n"
            "    pilot_min_completed_participants: int = Field(\n"
            "        default=3, alias=\"PILOT_MIN_COMPLETED_PARTICIPANTS\", ge=0, le=100000\n"
            "    )\n"
            "    pilot_max_cancellation_rate: float = Field(\n"
            "        default=0.20, alias=\"PILOT_MAX_CANCELLATION_RATE\", ge=0, le=1\n"
            "    )\n",
        )

    app = "backend/src/nomadgrid/app.py"
    value = Path(app).read_text()
    if "evidence_admin_router" not in value:
        replace(
            app,
            "from nomadgrid.community.router import public_router as community_public_router\n",
            "from nomadgrid.community.router import public_router as community_public_router\n"
            "from nomadgrid.evidence.router import admin_router as evidence_admin_router\n"
            "from nomadgrid.evidence.router import me_router as evidence_me_router\n",
        )
    value = Path(app).read_text()
    if 'version="0.16.0"' in value:
        replace(app, '        version="0.16.0",\n', '        version="0.17.0",\n')
    value = Path(app).read_text()
    if "app.include_router(evidence_admin_router)" not in value:
        replace(
            app,
            "    app.include_router(activation_admin_router)\n",
            "    app.include_router(activation_admin_router)\n"
            "    app.include_router(evidence_me_router)\n"
            "    app.include_router(evidence_admin_router)\n",
        )

    env = ".env.example"
    value = Path(env).read_text()
    if "PILOT_MIN_ACTIVE_PARTICIPANTS" not in value:
        replace(
            env,
            "PILOT_MAX_CRITICAL_OPEN_CASES=0\n",
            "PILOT_MAX_CRITICAL_OPEN_CASES=0\n"
            "PILOT_MIN_ACTIVE_PARTICIPANTS=5\n"
            "PILOT_MIN_COMPLETED_PARTICIPANTS=3\n"
            "PILOT_MAX_CANCELLATION_RATE=0.20\n",
        )

    router = "backend/src/nomadgrid/evidence/router.py"
    value = Path(router).read_text()
    if "from typing import TypedDict\n" not in value:
        value = value.replace(
            "from uuid import UUID, uuid4\n",
            "from typing import TypedDict\nfrom uuid import UUID, uuid4\n",
            1,
        )
    if "class EvidenceMetrics(TypedDict):" not in value:
        value = value.replace(
            'me_router = APIRouter(prefix="/v1/me/evidence", tags=["evidence"])\n',
            'me_router = APIRouter(prefix="/v1/me/evidence", tags=["evidence"])\n\n\n'
            "class EvidenceMetrics(TypedDict):\n"
            "    published_parking: int\n"
            "    published_stays: int\n"
            "    corridor_searches: int\n"
            "    corridor_zero_results: int\n"
            "    search_success_rate: float | None\n"
            "    confirmed_bookings: int\n"
            "    cancelled_bookings: int\n"
            "    cancellation_rate: float | None\n"
            "    critical_open_cases: int\n"
            "    invited_participants: int\n"
            "    active_participants: int\n"
            "    completed_participants: int\n"
            "    withdrawn_participants: int\n",
            1,
        )
    value = value.replace(
        ") -> dict[str, object]:\n    corridor = await session.execute(\n",
        ") -> EvidenceMetrics:\n    corridor = await session.execute(\n",
        1,
    )
    value = value.replace(
        "def _blockers(metrics: dict[str, object]) -> list[str]:\n",
        "def _blockers(metrics: EvidenceMetrics) -> list[str]:\n",
        1,
    )
    old_accept = (
        "UPDATE pilot_participants SET state='active',accepted_at=COALESCE(accepted_at,now()),"
        '"\n            "withdrawn_at=NULL,updated_at=now() WHERE corridor_id=:corridor_id AND user_id=:uid "\n'
        '            "AND state=\'invited\' RETURNING id"'
    )
    new_accept = (
        "UPDATE pilot_participants p SET state='active',"
        '"\n            "accepted_at=COALESCE(p.accepted_at,now()),withdrawn_at=NULL,updated_at=now() "\n'
        '            "FROM pilot_corridors c WHERE p.corridor_id=:corridor_id AND p.user_id=:uid "\n'
        '            "AND p.state=\'invited\' AND c.id=p.corridor_id AND c.state=\'active\' "\n'
        '            "RETURNING p.id"'
    )
    if old_accept in value:
        value = value.replace(old_accept, new_accept, 1)
    value = value.replace(
        '            message="Expansion cannot be recorded until the selected evidence snapshot passes all gates.",\n',
        '            message=(\n'
        '                "Expansion cannot be recorded until the selected evidence snapshot "\n'
        '                "passes all gates."\n'
        '            ),\n',
    )
    Path(router).write_text(value)

    test = Path("backend/tests/test_m17_integration.py")
    value = test.read_text()
    value = value.replace(
        '                "rationale": "Continue concierge operations while collecting supply and booking evidence.",\n',
        '                "rationale": (\n'
        '                    "Continue concierge operations while collecting supply and "\n'
        '                    "booking evidence."\n'
        '                ),\n',
    )
    test.write_text(value)

    build = Path("docs/BUILD_LOG.md")
    value = build.read_text()
    marker = "Milestone 17 real corridor operations and evidence gate"
    if marker not in value:
        value += """

---

## 2026-08-23 — Milestone 17 real corridor operations and evidence gate

Added a controlled pilot cohort and append-only evidence gate on top of M16 production activation. Administrators explicitly invite users into a corridor cohort; travellers accept or withdraw through their own authenticated identity; completion is recorded only from active participation. Enrollment is operational evidence only and never grants listing, trust, booking or payment capability.

Operational pilot cases are now attributed server-side to the active corridor through a PostgreSQL insert trigger. Clients cannot choose corridor attribution. Alembic `0018` adds participant state, immutable evidence snapshots and immutable launch decisions.

Evidence snapshots materialize a bounded observation window from authoritative supply, corridor-search, booking, operational-case and cohort state. Each snapshot persists the exact thresholds used, blockers, expansion readiness and a SHA-256 digest of the normalized evidence payload. Historical snapshots cannot be edited or deleted.

Launch decisions reference one immutable snapshot. `expand` is rejected unless the selected snapshot passes every configured gate; `continue`, `pause` and `stop` remain explicit human decisions when evidence is incomplete or risk is unacceptable. The evidence layer never mutates booking, payment, listing, trust or routing truth.

Real geography selection, supplier acquisition, traveller recruitment, unit economics and field execution remain external pilot work. M17 records and gates the resulting evidence rather than fabricating it.
"""
        build.write_text(value)


if __name__ == "__main__":
    main()
