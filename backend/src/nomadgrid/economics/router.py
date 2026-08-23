from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.economics.types import (
    CostDirection,
    CostEventCreate,
    CostEventResponse,
    EconomicSnapshotCreate,
    EconomicSnapshotResponse,
    FeeExperimentCreate,
    FeeExperimentResponse,
    FeeExperimentState,
    FeeObservationCreate,
    FeeObservationResponse,
)
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

admin_router = APIRouter(prefix="/v1/admin/economics", tags=["admin-economics"])


def _require_admin(current_user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in current_user.roles:
        raise ApiError(status_code=403, code="ADMIN_REQUIRED", message="Admin role required.")


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


async def _require_corridor(session: SessionDep, corridor_id: UUID) -> dict[str, Any]:
    result = await session.execute(
        text(
            "SELECT id,state,min_latitude,min_longitude,max_latitude,max_longitude "
            "FROM pilot_corridors WHERE id=:id"
        ),
        {"id": corridor_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    return dict(row)


async def _load_cost_event(session: SessionDep, event_id: UUID) -> CostEventResponse:
    row = (
        await session.execute(
            text(
                "SELECT id,corridor_id,booking_id,resource_type,cost_type,direction,"
                "reverses_event_id,currency,amount_minor,support_minutes,evidence_ref,note,"
                "occurred_at,recorded_by_user_id,created_at FROM pilot_cost_events WHERE id=:id"
            ),
            {"id": event_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="COST_EVENT_NOT_FOUND", message="Cost event not found.")
    return CostEventResponse.model_validate(dict(row))


async def _validate_booking_scope(
    session: SessionDep,
    *,
    corridor_id: UUID,
    booking_id: UUID,
    resource_type: str,
    currency: str,
) -> None:
    result = await session.execute(
        text(
            "SELECT br.resource_type,bcs.currency FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "JOIN pilot_corridors pc ON pc.id=:corridor_id "
            "LEFT JOIN booking_commercial_snapshots bcs ON bcs.booking_id=b.id "
            "WHERE b.id=:booking_id AND ST_Intersects(p.location::geometry,"
            "ST_MakeEnvelope(pc.min_longitude,pc.min_latitude,pc.max_longitude,"
            "pc.max_latitude,4326))"
        ),
        {"corridor_id": corridor_id, "booking_id": booking_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=422,
            code="BOOKING_OUTSIDE_CORRIDOR",
            message="Booking does not belong to the selected corridor.",
        )
    if str(row["resource_type"]) != resource_type:
        raise ApiError(
            status_code=422,
            code="BOOKING_RESOURCE_TYPE_MISMATCH",
            message="Booking resource type does not match the cost event.",
        )
    if row["currency"] is not None and str(row["currency"]) != currency:
        raise ApiError(
            status_code=422,
            code="BOOKING_CURRENCY_MISMATCH",
            message="Booking currency does not match the cost event.",
        )


@admin_router.post(
    "/corridors/{corridor_id}/cost-events",
    response_model=CostEventResponse,
    status_code=201,
    operation_id="recordPilotCostEvent",
)
async def record_cost_event(
    corridor_id: UUID,
    payload: CostEventCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> CostEventResponse:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    normalized = payload.model_dump(mode="json")
    request_sha = _digest(normalized)
    existing = (
        await session.execute(
            text(
                "SELECT id,request_sha256 FROM pilot_cost_events WHERE corridor_id=:corridor_id "
                "AND recorded_by_user_id=:uid AND idempotency_key=:key"
            ),
            {"corridor_id": corridor_id, "uid": current_user.id, "key": idempotency_key},
        )
    ).mappings().one_or_none()
    if existing is not None:
        if str(existing["request_sha256"]) != request_sha:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was reused with a different cost event.",
            )
        return await _load_cost_event(session, existing["id"])

    if payload.booking_id is not None:
        await _validate_booking_scope(
            session,
            corridor_id=corridor_id,
            booking_id=payload.booking_id,
            resource_type=payload.resource_type.value,
            currency=payload.currency,
        )

    if payload.direction is CostDirection.REVERSAL:
        original = (
            await session.execute(
                text(
                    "SELECT corridor_id,booking_id,resource_type,cost_type,direction,currency,"
                    "amount_minor,support_minutes FROM pilot_cost_events WHERE id=:id"
                ),
                {"id": payload.reverses_event_id},
            )
        ).mappings().one_or_none()
        if original is None or str(original["direction"]) != "cost":
            raise ApiError(
                status_code=422,
                code="COST_REVERSAL_TARGET_INVALID",
                message="Reversal must reference an existing original cost event.",
            )
        expected = (
            corridor_id,
            payload.booking_id,
            payload.resource_type.value,
            payload.cost_type.value,
            payload.currency,
            payload.amount_minor,
            payload.support_minutes,
        )
        actual = (
            original["corridor_id"],
            original["booking_id"],
            str(original["resource_type"]),
            str(original["cost_type"]),
            str(original["currency"]),
            int(original["amount_minor"]),
            int(original["support_minutes"]),
        )
        if actual != expected:
            raise ApiError(
                status_code=422,
                code="COST_REVERSAL_MISMATCH",
                message="Reversal must exactly mirror the original cost event.",
            )

    event_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO pilot_cost_events "
                "(id,corridor_id,booking_id,resource_type,cost_type,direction,reverses_event_id,"
                "currency,amount_minor,support_minutes,evidence_ref,note,idempotency_key,"
                "request_sha256,occurred_at,recorded_by_user_id) VALUES "
                "(:id,:corridor_id,:booking_id,:resource_type,:cost_type,:direction,"
                ":reverses_event_id,:currency,:amount_minor,:support_minutes,:evidence_ref,"
                ":note,:idempotency_key,:request_sha256,:occurred_at,:uid)"
            ),
            {
                "id": event_id,
                "corridor_id": corridor_id,
                "booking_id": payload.booking_id,
                "resource_type": payload.resource_type.value,
                "cost_type": payload.cost_type.value,
                "direction": payload.direction.value,
                "reverses_event_id": payload.reverses_event_id,
                "currency": payload.currency,
                "amount_minor": payload.amount_minor,
                "support_minutes": payload.support_minutes,
                "evidence_ref": payload.evidence_ref,
                "note": payload.note,
                "idempotency_key": idempotency_key,
                "request_sha256": request_sha,
                "occurred_at": payload.occurred_at,
                "uid": current_user.id,
            },
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=None,
            action="pilot.cost_event_recorded",
            target_type="pilot_cost_event",
            target_id=event_id,
            metadata={
                "corridor_id": str(corridor_id),
                "cost_type": payload.cost_type.value,
                "direction": payload.direction.value,
            },
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="COST_EVENT_CONFLICT",
            message="Cost event conflicts with an existing immutable record.",
        ) from None
    return await _load_cost_event(session, event_id)


@admin_router.get(
    "/corridors/{corridor_id}/cost-events",
    response_model=list[CostEventResponse],
    operation_id="listPilotCostEvents",
)
async def list_cost_events(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[CostEventResponse]:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    rows = await session.execute(
        text(
            "SELECT id FROM pilot_cost_events WHERE corridor_id=:corridor_id "
            "ORDER BY occurred_at DESC,id DESC LIMIT 250"
        ),
        {"corridor_id": corridor_id},
    )
    return [await _load_cost_event(session, row[0]) for row in rows.all()]


async def _load_experiment(session: SessionDep, experiment_id: UUID) -> FeeExperimentResponse:
    row = (
        await session.execute(
            text("SELECT * FROM pilot_fee_experiments WHERE id=:id"), {"id": experiment_id}
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="FEE_EXPERIMENT_NOT_FOUND",
            message="Fee experiment not found.",
        )
    return FeeExperimentResponse.model_validate(dict(row))


@admin_router.post(
    "/corridors/{corridor_id}/experiments",
    response_model=FeeExperimentResponse,
    status_code=201,
    operation_id="createPilotFeeExperiment",
)
async def create_fee_experiment(
    corridor_id: UUID,
    payload: FeeExperimentCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> FeeExperimentResponse:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    experiment_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO pilot_fee_experiments "
            "(id,corridor_id,resource_type,name,method,hypothesis,target_persona,created_by_user_id) "
            "VALUES (:id,:corridor_id,:resource_type,:name,:method,:hypothesis,:persona,:uid)"
        ),
        {
            "id": experiment_id,
            "corridor_id": corridor_id,
            "resource_type": payload.resource_type.value,
            "name": payload.name,
            "method": payload.method.value,
            "hypothesis": payload.hypothesis,
            "persona": payload.target_persona,
            "uid": current_user.id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action="pilot.fee_experiment_created",
        target_type="pilot_fee_experiment",
        target_id=experiment_id,
        metadata={"corridor_id": str(corridor_id), "resource_type": payload.resource_type.value},
    )
    await session.commit()
    return await _load_experiment(session, experiment_id)


@admin_router.get(
    "/corridors/{corridor_id}/experiments",
    response_model=list[FeeExperimentResponse],
    operation_id="listPilotFeeExperiments",
)
async def list_fee_experiments(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[FeeExperimentResponse]:
    _require_admin(current_user)
    rows = await session.execute(
        text(
            "SELECT id FROM pilot_fee_experiments WHERE corridor_id=:corridor_id "
            "ORDER BY created_at DESC,id DESC LIMIT 100"
        ),
        {"corridor_id": corridor_id},
    )
    return [await _load_experiment(session, row[0]) for row in rows.all()]


async def _transition_experiment(
    session: SessionDep,
    experiment_id: UUID,
    from_states: tuple[str, ...],
    to_state: FeeExperimentState,
) -> UUID:
    started = "started_at=COALESCE(started_at,now())," if to_state is FeeExperimentState.RUNNING else ""
    completed = "completed_at=now()," if to_state is FeeExperimentState.COMPLETED else ""
    states = ",".join(f"'{state}'" for state in from_states)
    result = await session.execute(
        text(
            f"UPDATE pilot_fee_experiments SET state=:state,{started}{completed}updated_at=now() "
            f"WHERE id=:id AND state IN ({states}) RETURNING id"
        ),
        {"id": experiment_id, "state": to_state.value},
    )
    value = result.scalar_one_or_none()
    if value is None:
        raise ApiError(
            status_code=409,
            code="FEE_EXPERIMENT_STATE_INVALID",
            message="Fee experiment cannot transition from its current state.",
        )
    return value


@admin_router.post(
    "/experiments/{experiment_id}/start",
    response_model=FeeExperimentResponse,
    operation_id="startPilotFeeExperiment",
)
async def start_fee_experiment(
    experiment_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> FeeExperimentResponse:
    _require_admin(current_user)
    await _transition_experiment(
        session, experiment_id, ("planned",), FeeExperimentState.RUNNING
    )
    await session.commit()
    return await _load_experiment(session, experiment_id)


@admin_router.post(
    "/experiments/{experiment_id}/complete",
    response_model=FeeExperimentResponse,
    operation_id="completePilotFeeExperiment",
)
async def complete_fee_experiment(
    experiment_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> FeeExperimentResponse:
    _require_admin(current_user)
    await _transition_experiment(
        session, experiment_id, ("running",), FeeExperimentState.COMPLETED
    )
    await session.commit()
    return await _load_experiment(session, experiment_id)


async def _load_observation(session: SessionDep, observation_id: UUID) -> FeeObservationResponse:
    row = (
        await session.execute(
            text(
                "SELECT id,experiment_id,audience,response,currency,quoted_order_value_minor,"
                "quoted_traveller_fee_bps,quoted_supplier_fee_bps,evidence_ref,note,observed_at,"
                "recorded_by_user_id,created_at FROM pilot_fee_experiment_observations WHERE id=:id"
            ),
            {"id": observation_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="FEE_OBSERVATION_NOT_FOUND",
            message="Fee observation not found.",
        )
    return FeeObservationResponse.model_validate(dict(row))


@admin_router.post(
    "/experiments/{experiment_id}/observations",
    response_model=FeeObservationResponse,
    status_code=201,
    operation_id="recordPilotFeeObservation",
)
async def record_fee_observation(
    experiment_id: UUID,
    payload: FeeObservationCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> FeeObservationResponse:
    _require_admin(current_user)
    experiment = await _load_experiment(session, experiment_id)
    if experiment.state is not FeeExperimentState.RUNNING:
        raise ApiError(
            status_code=409,
            code="FEE_EXPERIMENT_NOT_RUNNING",
            message="Observations may only be recorded while the experiment is running.",
        )
    request_sha = _digest(payload.model_dump(mode="json"))
    existing = (
        await session.execute(
            text(
                "SELECT id,request_sha256 FROM pilot_fee_experiment_observations "
                "WHERE experiment_id=:experiment_id AND recorded_by_user_id=:uid "
                "AND idempotency_key=:key"
            ),
            {"experiment_id": experiment_id, "uid": current_user.id, "key": idempotency_key},
        )
    ).mappings().one_or_none()
    if existing is not None:
        if str(existing["request_sha256"]) != request_sha:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was reused with a different fee observation.",
            )
        return await _load_observation(session, existing["id"])
    observation_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO pilot_fee_experiment_observations "
            "(id,experiment_id,audience,response,currency,quoted_order_value_minor,"
            "quoted_traveller_fee_bps,quoted_supplier_fee_bps,evidence_ref,note,idempotency_key,"
            "request_sha256,observed_at,recorded_by_user_id) VALUES "
            "(:id,:experiment_id,:audience,:response,:currency,:order_value,:traveller_bps,"
            ":supplier_bps,:evidence_ref,:note,:key,:request_sha,:observed_at,:uid)"
        ),
        {
            "id": observation_id,
            "experiment_id": experiment_id,
            "audience": payload.audience.value,
            "response": payload.response.value,
            "currency": payload.currency,
            "order_value": payload.quoted_order_value_minor,
            "traveller_bps": payload.quoted_traveller_fee_bps,
            "supplier_bps": payload.quoted_supplier_fee_bps,
            "evidence_ref": payload.evidence_ref,
            "note": payload.note,
            "key": idempotency_key,
            "request_sha": request_sha,
            "observed_at": payload.observed_at,
            "uid": current_user.id,
        },
    )
    await session.commit()
    return await _load_observation(session, observation_id)


@admin_router.get(
    "/experiments/{experiment_id}/observations",
    response_model=list[FeeObservationResponse],
    operation_id="listPilotFeeObservations",
)
async def list_fee_observations(
    experiment_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[FeeObservationResponse]:
    _require_admin(current_user)
    await _load_experiment(session, experiment_id)
    rows = await session.execute(
        text(
            "SELECT id FROM pilot_fee_experiment_observations WHERE experiment_id=:id "
            "ORDER BY observed_at DESC,id DESC LIMIT 250"
        ),
        {"id": experiment_id},
    )
    return [await _load_observation(session, row[0]) for row in rows.all()]


async def _load_economic_snapshot(
    session: SessionDep, snapshot_id: UUID
) -> EconomicSnapshotResponse:
    row = (
        await session.execute(
            text("SELECT * FROM pilot_economic_snapshots WHERE id=:id"), {"id": snapshot_id}
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="ECONOMIC_SNAPSHOT_NOT_FOUND",
            message="Economic snapshot not found.",
        )
    return EconomicSnapshotResponse.model_validate(dict(row))


async def _economic_metrics(
    session: SessionDep,
    *,
    corridor_id: UUID,
    resource_type: str,
    currency: str,
    window_days: int,
) -> dict[str, int | float | None]:
    since = datetime.now(UTC) - timedelta(days=window_days)
    booking_rows = (
        await session.execute(
            text(
                "SELECT b.id,bcs.base_amount_minor,bcs.gross_collected_minor "
                "FROM booking_commercial_snapshots bcs JOIN bookings b ON b.id=bcs.booking_id "
                "JOIN inventory_allocations a ON a.id=b.allocation_id "
                "JOIN inventory_units i ON i.id=a.inventory_unit_id "
                "JOIN bookable_resources br ON br.id=i.resource_id "
                "JOIN properties p ON p.id=br.property_id JOIN pilot_corridors pc ON pc.id=:cid "
                "WHERE b.created_at>=:since AND bcs.resource_type=:resource_type "
                "AND bcs.currency=:currency AND ST_Intersects(p.location::geometry,"
                "ST_MakeEnvelope(pc.min_longitude,pc.min_latitude,pc.max_longitude,"
                "pc.max_latitude,4326))"
            ),
            {
                "cid": corridor_id,
                "since": since,
                "resource_type": resource_type,
                "currency": currency,
            },
        )
    ).mappings().all()
    booking_ids = [row["id"] for row in booking_rows]
    booking_count = len(booking_ids)
    base = sum(int(row["base_amount_minor"]) for row in booking_rows)
    gross = sum(int(row["gross_collected_minor"]) for row in booking_rows)

    if booking_ids:
        revenue = int(
            (
                await session.execute(
                    text(
                        "SELECT COALESCE(SUM(CASE WHEN fe.direction='credit' THEN fe.amount_minor "
                        "ELSE -fe.amount_minor END),0) FROM financial_entries fe "
                        "JOIN financial_journals fj ON fj.id=fe.journal_id "
                        "WHERE fe.account_code='platform_fee_revenue' AND fj.booking_id = ANY(:ids)"
                    ),
                    {"ids": booking_ids},
                )
            ).scalar_one()
        )
        refund_row = (
            await session.execute(
                text(
                    "SELECT COUNT(DISTINCT booking_id)::int AS bookings,"
                    "COALESCE(SUM(amount_minor),0)::bigint AS amount FROM refunds "
                    "WHERE status='processed' AND booking_id = ANY(:ids) AND created_at>=:since"
                ),
                {"ids": booking_ids, "since": since},
            )
        ).mappings().one()
        refunded_bookings = int(refund_row["bookings"])
        refunded_minor = int(refund_row["amount"])
    else:
        revenue = 0
        refunded_bookings = 0
        refunded_minor = 0

    costs = (
        await session.execute(
            text(
                "SELECT cost_type,"
                "COALESCE(SUM(CASE WHEN direction='cost' THEN amount_minor ELSE -amount_minor END),0) "
                "AS amount,COALESCE(SUM(CASE WHEN direction='cost' THEN support_minutes "
                "ELSE -support_minutes END),0) AS minutes FROM pilot_cost_events "
                "WHERE corridor_id=:cid AND resource_type=:resource_type AND currency=:currency "
                "AND occurred_at>=:since GROUP BY cost_type"
            ),
            {
                "cid": corridor_id,
                "resource_type": resource_type,
                "currency": currency,
                "since": since,
            },
        )
    ).mappings().all()
    cost_map = {str(row["cost_type"]): max(0, int(row["amount"])) for row in costs}
    support_minutes = max(
        0,
        sum(int(row["minutes"]) for row in costs if str(row["cost_type"]) == "support"),
    )

    fee_row = (
        await session.execute(
            text(
                "SELECT COUNT(*) FILTER (WHERE o.response IN ('accept','reject'))::int AS n,"
                "COUNT(*) FILTER (WHERE o.response='accept')::int AS accepted "
                "FROM pilot_fee_experiment_observations o JOIN pilot_fee_experiments e "
                "ON e.id=o.experiment_id WHERE e.corridor_id=:cid "
                "AND e.resource_type=:resource_type AND o.currency=:currency AND o.observed_at>=:since"
            ),
            {
                "cid": corridor_id,
                "resource_type": resource_type,
                "currency": currency,
                "since": since,
            },
        )
    ).mappings().one()
    fee_n = int(fee_row["n"])
    fee_accepts = int(fee_row["accepted"])
    variable_cost = sum(cost_map.values())
    margin = revenue - variable_cost
    return {
        "booking_count": booking_count,
        "gross_booking_value_minor": base,
        "gross_collected_minor": gross,
        "realized_platform_revenue_minor": revenue,
        "refunded_booking_count": refunded_bookings,
        "refunded_minor": refunded_minor,
        "refund_rate": (refunded_bookings / booking_count) if booking_count else None,
        "payment_processing_cost_minor": cost_map.get("payment_processing", 0),
        "support_cost_minor": cost_map.get("support", 0),
        "support_minutes": support_minutes,
        "verification_cost_minor": cost_map.get("verification", 0),
        "host_acquisition_cost_minor": cost_map.get("host_acquisition", 0),
        "traveller_acquisition_cost_minor": cost_map.get("traveller_acquisition", 0),
        "refund_handling_cost_minor": cost_map.get("refund_handling", 0),
        "fraud_cost_minor": cost_map.get("fraud", 0),
        "chargeback_cost_minor": cost_map.get("chargeback", 0),
        "other_cost_minor": cost_map.get("other", 0),
        "variable_cost_minor": variable_cost,
        "contribution_margin_minor": margin,
        "contribution_margin_per_booking_minor": (margin / booking_count) if booking_count else None,
        "payment_cost_bps": (
            cost_map.get("payment_processing", 0) * 10_000 / gross if gross else None
        ),
        "support_minutes_per_booking": (support_minutes / booking_count) if booking_count else None,
        "fee_observation_count": fee_n,
        "fee_acceptance_rate": (fee_accepts / fee_n) if fee_n else None,
    }


@admin_router.post(
    "/corridors/{corridor_id}/snapshots",
    response_model=EconomicSnapshotResponse,
    status_code=201,
    operation_id="createPilotEconomicSnapshot",
)
async def create_economic_snapshot(
    corridor_id: UUID,
    payload: EconomicSnapshotCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> EconomicSnapshotResponse:
    _require_admin(current_user)
    await _require_corridor(session, corridor_id)
    metrics = await _economic_metrics(
        session,
        corridor_id=corridor_id,
        resource_type=payload.resource_type.value,
        currency=payload.currency,
        window_days=payload.window_days,
    )
    settings = get_settings()
    thresholds = {
        "min_economic_bookings": settings.pilot_min_economic_bookings,
        "min_contribution_margin_per_booking_minor": (
            settings.pilot_min_contribution_margin_per_booking_minor
        ),
        "max_payment_cost_bps": settings.pilot_max_payment_cost_bps,
        "max_support_minutes_per_booking": settings.pilot_max_support_minutes_per_booking,
        "max_refund_rate": settings.pilot_max_economic_refund_rate,
        "min_fee_observations": settings.pilot_min_fee_observations,
    }
    blockers: list[str] = []
    if not payload.cost_capture_complete:
        blockers.append("cost_capture_incomplete")
    if int(metrics["booking_count"] or 0) < settings.pilot_min_economic_bookings:
        blockers.append("insufficient_economic_booking_volume")
    margin_per_booking = metrics["contribution_margin_per_booking_minor"]
    if (
        margin_per_booking is None
        or float(margin_per_booking) < settings.pilot_min_contribution_margin_per_booking_minor
    ):
        blockers.append("contribution_margin_below_threshold")
    payment_bps = metrics["payment_cost_bps"]
    if payment_bps is None or float(payment_bps) > settings.pilot_max_payment_cost_bps:
        blockers.append("payment_cost_above_threshold")
    support_per_booking = metrics["support_minutes_per_booking"]
    if (
        support_per_booking is None
        or float(support_per_booking) > settings.pilot_max_support_minutes_per_booking
    ):
        blockers.append("support_minutes_above_threshold")
    refund_rate = metrics["refund_rate"]
    if refund_rate is not None and float(refund_rate) > settings.pilot_max_economic_refund_rate:
        blockers.append("refund_rate_above_threshold")
    if int(metrics["fee_observation_count"] or 0) < settings.pilot_min_fee_observations:
        blockers.append("insufficient_fee_observations")

    digest_source = {
        "corridor_id": str(corridor_id),
        "resource_type": payload.resource_type.value,
        "currency": payload.currency,
        "window_days": payload.window_days,
        "metrics": metrics,
        "thresholds": thresholds,
        "cost_capture_complete": payload.cost_capture_complete,
        "cost_capture_evidence_ref": payload.cost_capture_evidence_ref,
        "blockers": blockers,
    }
    evidence_sha = _digest(digest_source)
    snapshot_id = uuid4()
    values = {
        "id": snapshot_id,
        "corridor_id": corridor_id,
        "resource_type": payload.resource_type.value,
        "currency": payload.currency,
        "window_days": payload.window_days,
        **metrics,
        **thresholds,
        "cost_capture_complete": payload.cost_capture_complete,
        "cost_capture_evidence_ref": payload.cost_capture_evidence_ref,
        "economics_ready": not blockers,
        "blockers": blockers,
        "evidence_sha256": evidence_sha,
        "uid": current_user.id,
    }
    columns = [
        "id","corridor_id","resource_type","currency","window_days","booking_count",
        "gross_booking_value_minor","gross_collected_minor","realized_platform_revenue_minor",
        "refunded_booking_count","refunded_minor","refund_rate","payment_processing_cost_minor",
        "support_cost_minor","support_minutes","verification_cost_minor",
        "host_acquisition_cost_minor","traveller_acquisition_cost_minor",
        "refund_handling_cost_minor","fraud_cost_minor","chargeback_cost_minor","other_cost_minor",
        "variable_cost_minor","contribution_margin_minor","contribution_margin_per_booking_minor",
        "payment_cost_bps","support_minutes_per_booking","fee_observation_count",
        "fee_acceptance_rate","min_economic_bookings",
        "min_contribution_margin_per_booking_minor","max_payment_cost_bps",
        "max_support_minutes_per_booking","max_refund_rate","min_fee_observations",
        "cost_capture_complete","cost_capture_evidence_ref","economics_ready","blockers",
        "evidence_sha256","created_by_user_id",
    ]
    params = ["uid" if column == "created_by_user_id" else column for column in columns]
    await session.execute(
        text(
            f"INSERT INTO pilot_economic_snapshots ({','.join(columns)}) VALUES "
            f"({','.join(':' + item for item in params)})"
        ),
        values,
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action="pilot.economic_snapshot_created",
        target_type="pilot_economic_snapshot",
        target_id=snapshot_id,
        metadata={
            "corridor_id": str(corridor_id),
            "resource_type": payload.resource_type.value,
            "economics_ready": not blockers,
            "evidence_sha256": evidence_sha,
        },
    )
    await session.commit()
    return await _load_economic_snapshot(session, snapshot_id)


@admin_router.get(
    "/corridors/{corridor_id}/snapshots",
    response_model=list[EconomicSnapshotResponse],
    operation_id="listPilotEconomicSnapshots",
)
async def list_economic_snapshots(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[EconomicSnapshotResponse]:
    _require_admin(current_user)
    rows = await session.execute(
        text(
            "SELECT id FROM pilot_economic_snapshots WHERE corridor_id=:corridor_id "
            "ORDER BY created_at DESC,id DESC LIMIT 100"
        ),
        {"corridor_id": corridor_id},
    )
    return [await _load_economic_snapshot(session, row[0]) for row in rows.all()]
