from __future__ import annotations

from pathlib import Path


def replace_once(path: str, old: str, new: str) -> None:
    file = Path(path)
    value = file.read_text()
    if old not in value:
        raise SystemExit(f"expected pattern missing in {path}: {old[:120]!r}")
    file.write_text(value.replace(old, new, 1))


def main() -> None:
    config = Path("backend/src/nomadgrid/shared/config.py")
    value = config.read_text()
    if "pilot_min_economic_bookings" not in value:
        value = value.replace(
            "    pilot_max_cancellation_rate: float = Field(\n"
            "        default=0.20, alias=\"PILOT_MAX_CANCELLATION_RATE\", ge=0, le=1\n"
            "    )\n",
            "    pilot_max_cancellation_rate: float = Field(\n"
            "        default=0.20, alias=\"PILOT_MAX_CANCELLATION_RATE\", ge=0, le=1\n"
            "    )\n"
            "    pilot_min_economic_bookings: int = Field(\n"
            "        default=5, alias=\"PILOT_MIN_ECONOMIC_BOOKINGS\", ge=0, le=1000000\n"
            "    )\n"
            "    pilot_min_contribution_margin_per_booking_minor: int = Field(\n"
            "        default=0, alias=\"PILOT_MIN_CONTRIBUTION_MARGIN_PER_BOOKING_MINOR\",\n"
            "        ge=-1000000000, le=1000000000\n"
            "    )\n"
            "    pilot_max_payment_cost_bps: int = Field(\n"
            "        default=500, alias=\"PILOT_MAX_PAYMENT_COST_BPS\", ge=0, le=10000\n"
            "    )\n"
            "    pilot_max_support_minutes_per_booking: float = Field(\n"
            "        default=30.0, alias=\"PILOT_MAX_SUPPORT_MINUTES_PER_BOOKING\",\n"
            "        ge=0, le=100000\n"
            "    )\n"
            "    pilot_max_economic_refund_rate: float = Field(\n"
            "        default=0.20, alias=\"PILOT_MAX_ECONOMIC_REFUND_RATE\", ge=0, le=1\n"
            "    )\n"
            "    pilot_min_fee_observations: int = Field(\n"
            "        default=5, alias=\"PILOT_MIN_FEE_OBSERVATIONS\", ge=0, le=100000\n"
            "    )\n",
            1,
        )
        config.write_text(value)

    app = Path("backend/src/nomadgrid/app.py")
    value = app.read_text()
    if "economics_admin_router" not in value:
        value = value.replace(
            "from nomadgrid.evidence.router import admin_router as evidence_admin_router\n",
            "from nomadgrid.economics.router import admin_router as economics_admin_router\n"
            "from nomadgrid.evidence.router import admin_router as evidence_admin_router\n",
            1,
        )
    value = value.replace('        version="0.18.0",\n', '        version="0.19.0",\n', 1)
    if "app.include_router(economics_admin_router)" not in value:
        value = value.replace(
            "    app.include_router(commercial_admin_router)\n",
            "    app.include_router(commercial_admin_router)\n"
            "    app.include_router(economics_admin_router)\n",
            1,
        )
    app.write_text(value)

    evidence_types = Path("backend/src/nomadgrid/evidence/types.py")
    value = evidence_types.read_text()
    if "economic_snapshot_id" not in value:
        value = value.replace(
            "class LaunchDecisionCreate(BaseModel):\n    evidence_snapshot_id: UUID\n",
            "class LaunchDecisionCreate(BaseModel):\n"
            "    evidence_snapshot_id: UUID\n"
            "    economic_snapshot_id: UUID | None = None\n",
            1,
        )
        value = value.replace(
            "class LaunchDecisionResponse(BaseModel):\n"
            "    id: UUID\n"
            "    corridor_id: UUID\n"
            "    evidence_snapshot_id: UUID\n",
            "class LaunchDecisionResponse(BaseModel):\n"
            "    id: UUID\n"
            "    corridor_id: UUID\n"
            "    evidence_snapshot_id: UUID\n"
            "    economic_snapshot_id: UUID | None\n",
            1,
        )
        evidence_types.write_text(value)

    evidence = Path("backend/src/nomadgrid/evidence/router.py")
    value = evidence.read_text()
    value = value.replace(
        '            "SELECT id,corridor_id,evidence_snapshot_id,decision,rationale,decided_by_user_id,"\n',
        '            "SELECT id,corridor_id,evidence_snapshot_id,economic_snapshot_id,decision,rationale,"\n'
        '            "decided_by_user_id,"\n',
        1,
    )
    economic_gate = '''    if payload.decision is LaunchDecision.EXPAND and not snapshot.expansion_ready:\n        raise ApiError(\n            status_code=409,\n            code="PILOT_EXPANSION_GATE_NOT_MET",\n            message=(\n                "Expansion cannot be recorded until the selected evidence snapshot "\n                "passes all gates."\n            ),\n        )\n'''
    if "PILOT_ECONOMIC_EVIDENCE_REQUIRED" not in value:
        replacement = economic_gate + '''    if payload.decision is LaunchDecision.EXPAND:\n        if payload.economic_snapshot_id is None:\n            raise ApiError(\n                status_code=409,\n                code="PILOT_ECONOMIC_EVIDENCE_REQUIRED",\n                message="Expansion requires a corridor unit-economics snapshot.",\n            )\n        economics_result = await session.execute(\n            text(\n                "SELECT corridor_id,economics_ready FROM pilot_economic_snapshots WHERE id=:id"\n            ),\n            {"id": payload.economic_snapshot_id},\n        )\n        economics = economics_result.mappings().one_or_none()\n        if economics is None:\n            raise ApiError(\n                status_code=404,\n                code="PILOT_ECONOMIC_EVIDENCE_NOT_FOUND",\n                message="Economic snapshot not found.",\n            )\n        if economics["corridor_id"] != corridor_id:\n            raise ApiError(\n                status_code=422,\n                code="PILOT_ECONOMIC_CORRIDOR_MISMATCH",\n                message="Economic snapshot belongs to a different corridor.",\n            )\n        if not bool(economics["economics_ready"]):\n            raise ApiError(\n                status_code=409,\n                code="PILOT_ECONOMIC_GATE_NOT_MET",\n                message="Expansion requires a passing unit-economics snapshot.",\n            )\n'''
        value = value.replace(economic_gate, replacement, 1)
        value = value.replace(
            '            "(id,corridor_id,evidence_snapshot_id,decision,rationale,decided_by_user_id) VALUES "\n'
            '            "(:id,:corridor_id,:snapshot_id,:decision,:rationale,:uid)"\n',
            '            "(id,corridor_id,evidence_snapshot_id,economic_snapshot_id,decision,rationale,"\n'
            '            "decided_by_user_id) VALUES "\n'
            '            "(:id,:corridor_id,:snapshot_id,:economic_snapshot_id,:decision,:rationale,:uid)"\n',
            1,
        )
        value = value.replace(
            '            "snapshot_id": payload.evidence_snapshot_id,\n'
            '            "decision": payload.decision.value,\n',
            '            "snapshot_id": payload.evidence_snapshot_id,\n'
            '            "economic_snapshot_id": payload.economic_snapshot_id,\n'
            '            "decision": payload.decision.value,\n',
            1,
        )
        value = value.replace(
            '            "snapshot_id": str(payload.evidence_snapshot_id),\n'
            '            "decision": payload.decision.value,\n',
            '            "snapshot_id": str(payload.evidence_snapshot_id),\n'
            '            "economic_snapshot_id": (\n'
            '                str(payload.economic_snapshot_id) if payload.economic_snapshot_id else None\n'
            '            ),\n'
            '            "decision": payload.decision.value,\n',
            1,
        )
    evidence.write_text(value)

    economics = Path("backend/src/nomadgrid/economics/router.py")
    value = economics.read_text()
    old = '''    if int(metrics["booking_count"] or 0) < settings.pilot_min_economic_bookings:\n        blockers.append("insufficient_economic_booking_volume")\n    margin_per_booking = metrics["contribution_margin_per_booking_minor"]\n    if (\n        margin_per_booking is None\n        or float(margin_per_booking) < settings.pilot_min_contribution_margin_per_booking_minor\n    ):\n        blockers.append("contribution_margin_below_threshold")\n    payment_bps = metrics["payment_cost_bps"]\n    if payment_bps is None or float(payment_bps) > settings.pilot_max_payment_cost_bps:\n        blockers.append("payment_cost_above_threshold")\n    support_per_booking = metrics["support_minutes_per_booking"]\n    if (\n        support_per_booking is None\n        or float(support_per_booking) > settings.pilot_max_support_minutes_per_booking\n    ):\n        blockers.append("support_minutes_above_threshold")\n'''
    new = '''    booking_count = int(metrics["booking_count"] or 0)\n    if booking_count < settings.pilot_min_economic_bookings:\n        blockers.append("insufficient_economic_booking_volume")\n    if booking_count > 0:\n        margin_per_booking = metrics["contribution_margin_per_booking_minor"]\n        if (\n            margin_per_booking is None\n            or float(margin_per_booking)\n            < settings.pilot_min_contribution_margin_per_booking_minor\n        ):\n            blockers.append("contribution_margin_below_threshold")\n        payment_bps = metrics["payment_cost_bps"]\n        if payment_bps is None or float(payment_bps) > settings.pilot_max_payment_cost_bps:\n            blockers.append("payment_cost_above_threshold")\n        support_per_booking = metrics["support_minutes_per_booking"]\n        if (\n            support_per_booking is None\n            or float(support_per_booking) > settings.pilot_max_support_minutes_per_booking\n        ):\n            blockers.append("support_minutes_above_threshold")\n'''
    if old in value:
        economics.write_text(value.replace(old, new, 1))

    env = Path(".env.example")
    value = env.read_text()
    if "PILOT_MIN_ECONOMIC_BOOKINGS" not in value:
        value = value.replace(
            "PILOT_MAX_CANCELLATION_RATE=0.20\n",
            "PILOT_MAX_CANCELLATION_RATE=0.20\n"
            "# Economic expansion gates. These are pilot hypotheses, not fabricated results.\n"
            "PILOT_MIN_ECONOMIC_BOOKINGS=5\n"
            "PILOT_MIN_CONTRIBUTION_MARGIN_PER_BOOKING_MINOR=0\n"
            "PILOT_MAX_PAYMENT_COST_BPS=500\n"
            "PILOT_MAX_SUPPORT_MINUTES_PER_BOOKING=30\n"
            "PILOT_MAX_ECONOMIC_REFUND_RATE=0.20\n"
            "PILOT_MIN_FEE_OBSERVATIONS=5\n",
            1,
        )
        env.write_text(value)

    ops = Path("apps/web/src/app/pilot/ops/page.tsx")
    value = ops.read_text()
    if 'href="/pilot/economics"' not in value:
        value = value.replace(
            '<Link href="/pilot/trips" className="text-sm font-semibold underline">Journey console</Link>',
            '<div className="flex gap-4"><Link href="/pilot/economics" className="text-sm font-semibold underline">Unit economics</Link><Link href="/pilot/trips" className="text-sm font-semibold underline">Journey console</Link></div>',
            1,
        )
        ops.write_text(value)

    build = Path("docs/BUILD_LOG.md")
    value = build.read_text()
    marker = "Milestone 19 controlled corridor unit economics"
    if marker not in value:
        value += '''\n\n---\n\n## 2026-08-23 — Milestone 19 controlled corridor unit economics\n\nExtended the M17 evidence gate and M18 commercial ledger with field-evidence tooling for corridor-level unit economics. Operational costs are append-only, idempotent and evidence-referenced; corrections use exact immutable reversal events rather than editing history. Fee experiments record host/traveller acceptance observations but never mutate commercial policy automatically.\n\nEconomic snapshots derive booking value and realized platform fee revenue from authoritative commercial/financial records, combine those with reviewed variable-cost evidence, and persist contribution margin, payment-cost basis points, support minutes per booking, refund rate and fee-validation coverage together with the exact gate thresholds and a SHA-256 digest. Cost capture must be explicitly attested complete or the gate remains blocked.\n\nAn `expand` launch decision now requires both a passing M17 operational evidence snapshot and a passing corridor economic snapshot. Real geography, supplier acquisition, traveller recruitment, processor invoices, staffing costs and fee-test outcomes remain field inputs and are never fabricated by source code.\n'''
        build.write_text(value)

    boundaries = Path("docs/architecture/domain-boundaries.md")
    value = boundaries.read_text()
    marker = "Corridor unit economics"
    if marker not in value:
        value += '''\n\n### Corridor unit economics\n\nThe economics domain consumes immutable commercial, payment and booking truth plus explicitly reviewed field-cost evidence. It may compute unit-economics snapshots and expansion blockers, but it cannot rewrite booking totals, commercial policy, trust state, payment state, route truth or supply verification. Fee-test observations are evidence only; changing live fees requires the commercial-policy workflow.\n'''
        boundaries.write_text(value)


if __name__ == "__main__":
    main()
