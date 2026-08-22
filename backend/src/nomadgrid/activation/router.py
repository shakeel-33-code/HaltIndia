from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.activation.types import (
    ActivationKind,
    ActivationStatusResponse,
    AttestationResponse,
    AttestationState,
    AttestationUpdate,
    CorridorCreate,
    CorridorResponse,
    CorridorState,
    StageGateResponse,
)
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/activation", tags=["activation"])
admin_router = APIRouter(prefix="/v1/admin/activation", tags=["admin-activation"])

_REQUIRED_ATTESTATIONS = tuple(ActivationKind)


def _require_admin(current_user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in current_user.roles:
        raise ApiError(
            status_code=403,
            code="ADMIN_ROLE_REQUIRED",
            message="Administrator role required.",
        )


def _validate_bounds(payload: CorridorCreate) -> None:
    if (
        payload.min_latitude >= payload.max_latitude
        or payload.min_longitude >= payload.max_longitude
    ):
        raise ApiError(
            status_code=422,
            code="CORRIDOR_BOUNDS_INVALID",
            message="Corridor bounds must define a non-empty bounding box.",
        )


async def _load_corridor(session: SessionDep, corridor_id: UUID) -> CorridorResponse:
    result = await session.execute(
        text(
            "SELECT id,code,version,name,acquisition_cohort,state,min_latitude,min_longitude,"
            "max_latitude,max_longitude,created_by_user_id,activated_by_user_id,activated_at,"
            "deactivated_at,created_at,updated_at FROM pilot_corridors WHERE id=:id"
        ),
        {"id": corridor_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="CORRIDOR_NOT_FOUND", message="Corridor not found.")
    return CorridorResponse.model_validate(dict(row))


async def _load_attestations(session: SessionDep, corridor_id: UUID) -> list[AttestationResponse]:
    result = await session.execute(
        text(
            "SELECT id,corridor_id,kind,state,evidence_ref,reviewer_user_id,expires_at,created_at,"
            "updated_at FROM pilot_activation_attestations WHERE corridor_id=:id ORDER BY kind"
        ),
        {"id": corridor_id},
    )
    return [AttestationResponse.model_validate(dict(row)) for row in result.mappings().all()]


def _attestation_sets(
    attestations: list[AttestationResponse],
) -> tuple[list[ActivationKind], list[ActivationKind]]:
    now = datetime.now(UTC)
    approved = {
        item.kind
        for item in attestations
        if item.state is AttestationState.APPROVED
        and (item.expires_at is None or item.expires_at > now)
    }
    approved_list = [kind for kind in _REQUIRED_ATTESTATIONS if kind in approved]
    missing = [kind for kind in _REQUIRED_ATTESTATIONS if kind not in approved]
    return approved_list, missing


@public_router.get(
    "/status", response_model=ActivationStatusResponse, operation_id="getActivationStatus"
)
async def get_activation_status(session: SessionDep) -> ActivationStatusResponse:
    result = await session.execute(
        text(
            "SELECT id FROM pilot_corridors WHERE state='active' ORDER BY activated_at DESC LIMIT 1"
        )
    )
    corridor_id = result.scalar_one_or_none()
    if corridor_id is None:
        return ActivationStatusResponse(
            active=False,
            corridor=None,
            approved_attestations=[],
            missing_attestations=list(_REQUIRED_ATTESTATIONS),
        )
    corridor = await _load_corridor(session, corridor_id)
    approved, missing = _attestation_sets(await _load_attestations(session, corridor_id))
    return ActivationStatusResponse(
        active=True,
        corridor=corridor,
        approved_attestations=approved,
        missing_attestations=missing,
    )


@admin_router.post(
    "/corridors",
    response_model=CorridorResponse,
    status_code=201,
    operation_id="createPilotCorridor",
)
async def create_corridor(
    payload: CorridorCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CorridorResponse:
    _require_admin(current_user)
    _validate_bounds(payload)
    corridor_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO pilot_corridors "
                "(id,code,version,name,acquisition_cohort,min_latitude,min_longitude,max_latitude,"
                "max_longitude,created_by_user_id) VALUES "
                "(:id,:code,:version,:name,:cohort,:min_lat,:min_lon,:max_lat,:max_lon,:uid)"
            ),
            {
                "id": corridor_id,
                "code": payload.code,
                "version": payload.version,
                "name": payload.name,
                "cohort": payload.acquisition_cohort,
                "min_lat": payload.min_latitude,
                "min_lon": payload.min_longitude,
                "max_lat": payload.max_latitude,
                "max_lon": payload.max_longitude,
                "uid": current_user.id,
            },
        )
        for kind in _REQUIRED_ATTESTATIONS:
            await session.execute(
                text(
                    "INSERT INTO pilot_activation_attestations (id,corridor_id,kind) "
                    "VALUES (:id,:corridor_id,:kind)"
                ),
                {"id": uuid4(), "corridor_id": corridor_id, "kind": kind.value},
            )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="activation.corridor_created",
            target_type="pilot_corridor",
            target_id=corridor_id,
            metadata={"code": payload.code, "version": payload.version},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="CORRIDOR_VERSION_EXISTS",
            message="This corridor code and version already exist.",
        ) from None
    return await _load_corridor(session, corridor_id)


@admin_router.get(
    "/corridors",
    response_model=list[CorridorResponse],
    operation_id="listPilotCorridors",
)
async def list_corridors(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[CorridorResponse]:
    _require_admin(current_user)
    result = await session.execute(
        text("SELECT id FROM pilot_corridors ORDER BY created_at DESC,id DESC")
    )
    return [await _load_corridor(session, row[0]) for row in result.all()]


@admin_router.get(
    "/corridors/{corridor_id}/attestations",
    response_model=list[AttestationResponse],
    operation_id="listPilotCorridorAttestations",
)
async def list_attestations(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[AttestationResponse]:
    _require_admin(current_user)
    await _load_corridor(session, corridor_id)
    return await _load_attestations(session, corridor_id)


@admin_router.put(
    "/corridors/{corridor_id}/attestations/{kind}",
    response_model=AttestationResponse,
    operation_id="updatePilotCorridorAttestation",
)
async def update_attestation(
    corridor_id: UUID,
    kind: ActivationKind,
    payload: AttestationUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> AttestationResponse:
    _require_admin(current_user)
    corridor = await _load_corridor(session, corridor_id)
    if corridor.state is CorridorState.RETIRED:
        raise ApiError(
            status_code=409,
            code="CORRIDOR_RETIRED",
            message="Retired corridors cannot be re-attested.",
        )
    if payload.state is AttestationState.APPROVED and not payload.evidence_ref:
        raise ApiError(
            status_code=422,
            code="ATTESTATION_EVIDENCE_REQUIRED",
            message="Approved attestations require a non-secret evidence reference.",
        )
    result = await session.execute(
        text(
            "UPDATE pilot_activation_attestations SET state=:state,evidence_ref=:evidence,"
            "reviewer_user_id=:uid,expires_at=:expires_at,updated_at=now() "
            "WHERE corridor_id=:corridor_id AND kind=:kind RETURNING id,corridor_id,kind,state,"
            "evidence_ref,reviewer_user_id,expires_at,created_at,updated_at"
        ),
        {
            "state": payload.state.value,
            "evidence": payload.evidence_ref,
            "uid": current_user.id,
            "expires_at": payload.expires_at,
            "corridor_id": corridor_id,
            "kind": kind.value,
        },
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404, code="ATTESTATION_NOT_FOUND", message="Attestation not found."
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="activation.attestation_updated",
        target_type="pilot_corridor",
        target_id=corridor_id,
        metadata={"kind": kind.value, "state": payload.state.value},
    )
    await session.commit()
    return AttestationResponse.model_validate(dict(row))


@admin_router.post(
    "/corridors/{corridor_id}/activate",
    response_model=CorridorResponse,
    operation_id="activatePilotCorridor",
)
async def activate_corridor(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CorridorResponse:
    _require_admin(current_user)
    corridor = await _load_corridor(session, corridor_id)
    if corridor.state not in {CorridorState.DRAFT, CorridorState.PAUSED}:
        raise ApiError(
            status_code=409,
            code="CORRIDOR_STATE_CONFLICT",
            message="Only draft or paused corridors may be activated.",
        )
    approved, missing = _attestation_sets(await _load_attestations(session, corridor_id))
    if missing:
        raise ApiError(
            status_code=409,
            code="ACTIVATION_ATTESTATIONS_INCOMPLETE",
            message="All production activation attestations must be current before activation: "
            + ", ".join(item.value for item in missing),
        )
    try:
        await session.execute(
            text(
                "UPDATE pilot_corridors SET state='active',activated_by_user_id=:uid,"
                "activated_at=now(),deactivated_at=NULL,updated_at=now() WHERE id=:id"
            ),
            {"uid": current_user.id, "id": corridor_id},
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="activation.corridor_activated",
            target_type="pilot_corridor",
            target_id=corridor_id,
            metadata={"attestations": ",".join(item.value for item in approved)},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="ACTIVE_CORRIDOR_EXISTS",
            message="Another corridor is already active; pause it before activating this corridor.",
        ) from None
    return await _load_corridor(session, corridor_id)


@admin_router.post(
    "/corridors/{corridor_id}/pause",
    response_model=CorridorResponse,
    operation_id="pausePilotCorridor",
)
async def pause_corridor(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CorridorResponse:
    _require_admin(current_user)
    corridor = await _load_corridor(session, corridor_id)
    if corridor.state is not CorridorState.ACTIVE:
        raise ApiError(
            status_code=409,
            code="CORRIDOR_NOT_ACTIVE",
            message="Only an active corridor can be paused.",
        )
    await session.execute(
        text(
            "UPDATE pilot_corridors SET state='paused',deactivated_at=now(),updated_at=now() "
            "WHERE id=:id"
        ),
        {"id": corridor_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="activation.corridor_paused",
        target_type="pilot_corridor",
        target_id=corridor_id,
    )
    await session.commit()
    return await _load_corridor(session, corridor_id)


@admin_router.get(
    "/corridors/{corridor_id}/stage-gates",
    response_model=StageGateResponse,
    operation_id="getPilotCorridorStageGates",
)
async def stage_gates(
    corridor_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    window_days: int = Query(default=14, ge=1, le=90),
) -> StageGateResponse:
    _require_admin(current_user)
    corridor = await _load_corridor(session, corridor_id)
    since = datetime.now(UTC) - timedelta(days=window_days)
    bounds = {
        "min_lat": corridor.min_latitude,
        "min_lon": corridor.min_longitude,
        "max_lat": corridor.max_latitude,
        "max_lon": corridor.max_longitude,
    }
    envelope = "ST_MakeEnvelope(:min_lon,:min_lat,:max_lon,:max_lat,4326)"
    parking = await session.execute(
        text(
            "SELECT count(*)::int FROM parking_listings l JOIN properties p ON p.id=l.property_id "
            "WHERE l.state='published' AND l.verification_state='approved' "
            "AND l.approved_revision=l.verification_revision "
            "AND ST_Intersects(p.location::geometry," + envelope + ")"
        ),
        bounds,
    )
    stays = await session.execute(
        text(
            "SELECT count(*)::int FROM stay_listings s JOIN properties p ON p.id=s.property_id "
            "WHERE s.state='published' AND s.verification_state='approved' "
            "AND s.approved_revision=s.verification_revision "
            "AND ST_Intersects(p.location::geometry," + envelope + ")"
        ),
        bounds,
    )
    event_counts = await session.execute(
        text(
            "SELECT count(*)::int AS searches,"
            "count(*) FILTER (WHERE outcome='zero_results')::int AS zero_results "
            "FROM pilot_events WHERE corridor_id=:corridor_id AND created_at>=:since "
            "AND event_type='corridor_search_completed'"
        ),
        {"corridor_id": corridor_id, "since": since},
    )
    events = event_counts.mappings().one()
    bookings = await session.execute(
        text(
            "SELECT count(*) FILTER (WHERE b.status='confirmed')::int AS confirmed,"
            "count(*) FILTER (WHERE b.status='cancelled')::int AS cancelled "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE b.created_at>=:since AND ST_Intersects(p.location::geometry," + envelope + ")"
        ),
        {"since": since, **bounds},
    )
    booking_counts = bookings.mappings().one()
    cases = await session.execute(
        text(
            "SELECT count(*)::int FROM pilot_cases WHERE state IN ('open','in_review') "
            "AND severity='critical'"
        )
    )
    searches = int(events["searches"])
    zero_results = int(events["zero_results"])
    success_rate = None if searches == 0 else round((searches - zero_results) / searches, 4)
    settings = get_settings()
    blockers: list[str] = []
    published_parking = int(parking.scalar_one())
    published_stays = int(stays.scalar_one())
    published_supply = published_parking + published_stays
    if published_supply < settings.pilot_min_published_supply:
        blockers.append("published_supply_below_threshold")
    if searches < settings.pilot_min_stage_gate_searches:
        blockers.append("insufficient_search_volume")
    if success_rate is None or success_rate < settings.pilot_min_search_success_rate:
        blockers.append("search_success_below_threshold")
    confirmed = int(booking_counts["confirmed"])
    if confirmed < settings.pilot_min_confirmed_bookings:
        blockers.append("confirmed_bookings_below_threshold")
    critical = int(cases.scalar_one())
    if critical > settings.pilot_max_critical_open_cases:
        blockers.append("critical_open_cases_above_threshold")
    return StageGateResponse(
        corridor_id=corridor_id,
        window_days=window_days,
        published_parking=published_parking,
        published_stays=published_stays,
        corridor_searches=searches,
        corridor_zero_results=zero_results,
        search_success_rate=success_rate,
        confirmed_bookings=confirmed,
        cancelled_bookings=int(booking_counts["cancelled"]),
        critical_open_cases=critical,
        expansion_ready=not blockers,
        blockers=blockers,
    )
