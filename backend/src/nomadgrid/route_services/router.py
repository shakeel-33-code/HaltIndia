from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.route_services.service import (
    confidence_for_verification,
    freshness_deadline,
    freshness_state,
)
from nomadgrid.route_services.types import (
    ObservationType,
    RouteServiceCategory,
    RouteServiceCreate,
    RouteServiceObservationCreate,
    RouteServiceObservationDecision,
    RouteServiceResponse,
    RouteServiceReviewDecision,
    RouteServiceSearchItem,
    RouteServiceSearchPage,
    SourceType,
    VerificationMethod,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(
    prefix="/v1/search/services",
    tags=["route-services-search"],
)
me_router = APIRouter(prefix="/v1/me/route-services", tags=["route-services"])
admin_router = APIRouter(
    prefix="/v1/admin/route-services",
    tags=["admin-route-services"],
)

_MAX_RADIUS_KM = 100.0
_MAX_PAGE_SIZE = 100

_BASE_SELECT = """
SELECT rs.id, rs.category, rs.name, rs.description, rs.city, rs.region,
       rs.country_code,
       ST_Y(rs.location::geometry)::float8 AS latitude,
       ST_X(rs.location::geometry)::float8 AS longitude,
       rs.moderation_state, rs.operational_state, rs.seasonal_state,
       rs.source_type, rs.verification_method, rs.last_verified_at,
       rs.freshness_expires_at, rs.confidence_level, rs.confidence_reason,
       w.potable, w.refill_method, w.vehicle_accessible,
       s.toilet_available, s.shower_available, s.waste_disposal_available,
       s.grey_water_disposal, s.black_water_disposal,
       r.twenty_four_hours, r.roadside_assistance,
       r.fuel_types, r.emergency_type
FROM route_services rs
LEFT JOIN water_service_details w ON w.route_service_id = rs.id
LEFT JOIN sanitation_service_details s ON s.route_service_id = rs.id
LEFT JOIN road_service_details r ON r.route_service_id = rs.id
"""

_DISTANCE_EXPR = """
ROUND(
  ST_Distance(
    rs.location,
    ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
  )::numeric,
  3
)::float8
""".strip()


def _require_contributor(current_user: CurrentUserDep) -> None:
    allowed = {UserRole.CONTRIBUTOR, UserRole.MODERATOR, UserRole.ADMIN}
    if not current_user.roles.intersection(allowed):
        raise ApiError(
            status_code=403,
            code="CONTRIBUTOR_ROLE_REQUIRED",
            message="Contributor role required.",
        )


def _require_reviewer(current_user: CurrentUserDep) -> None:
    if not current_user.roles.intersection({UserRole.MODERATOR, UserRole.ADMIN}):
        raise ApiError(
            status_code=403,
            code="ADMIN_REVIEW_REQUIRED",
            message="Moderator or admin role required.",
        )


def _validate_details(payload: RouteServiceCreate) -> None:
    if payload.category is RouteServiceCategory.WATER:
        valid = (
            payload.water is not None
            and payload.sanitation is None
            and payload.road is None
        )
        if not valid:
            raise ApiError(
                status_code=422,
                code="ROUTE_SERVICE_DETAILS_INVALID",
                message="Water details are required only for water services.",
            )
        return

    if payload.category is RouteServiceCategory.SANITATION:
        valid = (
            payload.sanitation is not None
            and payload.water is None
            and payload.road is None
        )
        if not valid:
            raise ApiError(
                status_code=422,
                code="ROUTE_SERVICE_DETAILS_INVALID",
                message=(
                    "Sanitation details are required only for sanitation services."
                ),
            )
        return

    valid = (
        payload.road is not None
        and payload.water is None
        and payload.sanitation is None
    )
    if not valid:
        raise ApiError(
            status_code=422,
            code="ROUTE_SERVICE_DETAILS_INVALID",
            message=(
                "Road-service details are required for mechanic, fuel and "
                "emergency services."
            ),
        )


def _response(row: dict[str, Any]) -> RouteServiceResponse:
    category = RouteServiceCategory(str(row["category"]))
    water: dict[str, object] | None = None
    sanitation: dict[str, object] | None = None
    road: dict[str, object] | None = None

    if category is RouteServiceCategory.WATER:
        water = {
            "potable": row["potable"],
            "refill_method": row["refill_method"],
            "vehicle_accessible": row["vehicle_accessible"],
        }
    elif category is RouteServiceCategory.SANITATION:
        sanitation = {
            "toilet_available": row["toilet_available"],
            "shower_available": row["shower_available"],
            "waste_disposal_available": row["waste_disposal_available"],
            "grey_water_disposal": row["grey_water_disposal"],
            "black_water_disposal": row["black_water_disposal"],
        }
    else:
        road = {
            "twenty_four_hours": row["twenty_four_hours"],
            "roadside_assistance": row["roadside_assistance"],
            "fuel_types": row["fuel_types"],
            "emergency_type": row["emergency_type"],
        }

    return RouteServiceResponse(
        id=row["id"],
        category=category,
        name=row["name"],
        description=row["description"],
        city=row["city"],
        region=row["region"],
        country_code=row["country_code"],
        latitude=float(row["latitude"]),
        longitude=float(row["longitude"]),
        moderation_state=row["moderation_state"],
        operational_state=row["operational_state"],
        seasonal_state=row["seasonal_state"],
        source_type=row["source_type"],
        verification_method=row["verification_method"],
        last_verified_at=row["last_verified_at"],
        freshness_expires_at=row["freshness_expires_at"],
        freshness_state=freshness_state(
            expires_at=row["freshness_expires_at"]
        ),
        confidence_level=row["confidence_level"],
        confidence_reason=row["confidence_reason"],
        water=water,
        sanitation=sanitation,
        road=road,
    )


def _encode_cursor(distance_m: float, service_id: UUID) -> str:
    raw = json.dumps(
        {"d": distance_m, "i": str(service_id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str | None) -> tuple[float, UUID] | None:
    if cursor is None:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded))
        return float(value["d"]), UUID(str(value["i"]))
    except (KeyError, TypeError, ValueError, UnicodeDecodeError):
        raise ApiError(
            status_code=400,
            code="SEARCH_CURSOR_INVALID",
            message="Search cursor is invalid.",
        ) from None


async def _load(
    session: SessionDep,
    service_id: UUID,
    *,
    public_only: bool = False,
) -> RouteServiceResponse:
    where = "WHERE rs.id = :id"
    if public_only:
        where += (
            " AND rs.moderation_state = 'approved' "
            "AND rs.operational_state <> 'retired'"
        )
    result = await session.execute(
        text(_BASE_SELECT + where),
        {"id": service_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="ROUTE_SERVICE_NOT_FOUND",
            message="Route service not found.",
        )
    return _response(dict(row))


@me_router.post(
    "",
    response_model=RouteServiceResponse,
    status_code=201,
    operation_id="createRouteServiceContribution",
)
async def create_route_service(
    payload: RouteServiceCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> RouteServiceResponse:
    _require_contributor(current_user)
    _validate_details(payload)
    service_id = uuid4()

    await session.execute(
        text(
            """
            INSERT INTO route_services (
              id, created_by_user_id, category, name, description,
              location, city, region, country_code, seasonal_state,
              source_type, source_reference, verification_method
            ) VALUES (
              :id, :user_id, :category, :name, :description,
              ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
              :city, :region, :country_code, :seasonal_state,
              :source_type, :source_reference, :verification_method
            )
            """
        ),
        {
            "id": service_id,
            "user_id": current_user.id,
            "category": payload.category.value,
            "name": payload.name,
            "description": payload.description,
            "lon": payload.longitude,
            "lat": payload.latitude,
            "city": payload.city,
            "region": payload.region,
            "country_code": payload.country_code.upper(),
            "seasonal_state": payload.seasonal_state.value,
            "source_type": payload.source_type.value,
            "source_reference": payload.source_reference,
            "verification_method": payload.verification_method.value,
        },
    )

    if payload.water is not None:
        await session.execute(
            text(
                """
                INSERT INTO water_service_details (
                  route_service_id, potable, refill_method,
                  vehicle_accessible
                ) VALUES (
                  :id, :potable, :refill_method, :vehicle_accessible
                )
                """
            ),
            {"id": service_id, **payload.water.model_dump()},
        )
    elif payload.sanitation is not None:
        await session.execute(
            text(
                """
                INSERT INTO sanitation_service_details (
                  route_service_id, toilet_available, shower_available,
                  waste_disposal_available, grey_water_disposal,
                  black_water_disposal
                ) VALUES (
                  :id, :toilet_available, :shower_available,
                  :waste_disposal_available, :grey_water_disposal,
                  :black_water_disposal
                )
                """
            ),
            {"id": service_id, **payload.sanitation.model_dump()},
        )
    elif payload.road is not None:
        await session.execute(
            text(
                """
                INSERT INTO road_service_details (
                  route_service_id, service_kind, twenty_four_hours,
                  roadside_assistance, fuel_types, emergency_type
                ) VALUES (
                  :id, :kind, :twenty_four_hours,
                  :roadside_assistance, :fuel_types, :emergency_type
                )
                """
            ),
            {
                "id": service_id,
                "kind": payload.category.value,
                **payload.road.model_dump(),
            },
        )

    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="route_service.contributed",
        target_type="route_service",
        target_id=service_id,
        metadata={"category": payload.category.value},
    )
    await session.commit()
    return await _load(session, service_id)


@public_router.get(
    "/nearby",
    response_model=RouteServiceSearchPage,
    operation_id="searchRouteServicesNearby",
)
async def search_route_services_nearby(
    session: SessionDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=_MAX_RADIUS_KM)] = 25.0,
    category: RouteServiceCategory | None = None,
    fresh_only: bool = True,
    limit: Annotated[int, Query(ge=1, le=_MAX_PAGE_SIZE)] = 20,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> RouteServiceSearchPage:
    decoded = _decode_cursor(cursor)
    params: dict[str, object] = {
        "lat": lat,
        "lon": lon,
        "radius_m": radius_km * 1000,
        "row_limit": limit + 1,
    }
    filters = [
        "rs.moderation_state = 'approved'",
        "rs.operational_state <> 'retired'",
        (
            "ST_DWithin("
            "rs.location, "
            "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, "
            ":radius_m)"
        ),
    ]

    if fresh_only:
        filters.append("rs.freshness_expires_at > now()")
    if category is not None:
        filters.append("rs.category = :category")
        params["category"] = category.value
    if decoded is not None:
        filters.append(
            f"({_DISTANCE_EXPR} > :cursor_distance OR "
            f"({_DISTANCE_EXPR} = :cursor_distance "
            "AND rs.id > :cursor_id))"
        )
        params["cursor_distance"], params["cursor_id"] = decoded

    query = _BASE_SELECT.replace(
        "FROM route_services rs",
        f", {_DISTANCE_EXPR} AS distance_m\nFROM route_services rs",
    )
    query += " WHERE " + " AND ".join(filters)
    query += " ORDER BY distance_m, rs.id LIMIT :row_limit"

    result = await session.execute(text(query), params)
    rows = [dict(row) for row in result.mappings().all()]
    visible = rows[:limit]
    items = [
        RouteServiceSearchItem(
            **_response(row).model_dump(),
            distance_m=float(row["distance_m"]),
        )
        for row in visible
    ]
    next_cursor = None
    if len(rows) > limit and visible:
        next_cursor = _encode_cursor(
            float(visible[-1]["distance_m"]),
            UUID(str(visible[-1]["id"])),
        )
    return RouteServiceSearchPage(items=items, next_cursor=next_cursor)


@public_router.get(
    "/{service_id}",
    response_model=RouteServiceResponse,
    operation_id="getRouteService",
)
async def get_route_service(
    service_id: UUID,
    session: SessionDep,
) -> RouteServiceResponse:
    return await _load(session, service_id, public_only=True)


@me_router.post(
    "/{service_id}/observations",
    status_code=201,
    operation_id="createRouteServiceObservation",
)
async def create_observation(
    service_id: UUID,
    payload: RouteServiceObservationCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: Annotated[
        str,
        Header(
            alias="X-Idempotency-Key",
            min_length=1,
            max_length=128,
        ),
    ],
) -> dict[str, str]:
    _require_contributor(current_user)
    await _load(session, service_id, public_only=True)

    existing = await session.execute(
        text(
            """
            SELECT id, moderation_state
            FROM route_service_observations
            WHERE reporter_user_id = :uid
              AND idempotency_key = :key
            """
        ),
        {"uid": current_user.id, "key": idempotency_key},
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        return {
            "id": str(existing_row["id"]),
            "state": str(existing_row["moderation_state"]),
        }

    observation_id = uuid4()
    await session.execute(
        text(
            """
            INSERT INTO route_service_observations (
              id, route_service_id, reporter_user_id,
              observation_type, note, idempotency_key
            ) VALUES (
              :id, :service_id, :uid,
              :observation_type, :note, :key
            )
            """
        ),
        {
            "id": observation_id,
            "service_id": service_id,
            "uid": current_user.id,
            "observation_type": payload.observation_type.value,
            "note": payload.note,
            "key": idempotency_key,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="route_service.observation_submitted",
        target_type="route_service",
        target_id=service_id,
        metadata={"observation_type": payload.observation_type.value},
    )
    await session.commit()
    return {"id": str(observation_id), "state": "pending"}


@admin_router.get(
    "/review-queue",
    response_model=list[RouteServiceResponse],
    operation_id="listRouteServiceReviewQueue",
)
async def review_queue(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[RouteServiceResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            _BASE_SELECT
            + " WHERE rs.moderation_state = 'pending'"
            + " ORDER BY rs.created_at, rs.id LIMIT 100"
        )
    )
    return [_response(dict(row)) for row in result.mappings().all()]


@admin_router.post(
    "/{service_id}/review",
    response_model=RouteServiceResponse,
    operation_id="reviewRouteService",
)
async def review_route_service(
    service_id: UUID,
    payload: RouteServiceReviewDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> RouteServiceResponse:
    _require_reviewer(current_user)
    service = await _load(session, service_id)
    if service.moderation_state.value != "pending":
        raise ApiError(
            status_code=409,
            code="ROUTE_SERVICE_REVIEW_CONFLICT",
            message="Route service is not pending review.",
        )

    if not payload.approve:
        await session.execute(
            text(
                """
                UPDATE route_services
                SET moderation_state = 'rejected',
                    reviewed_by_user_id = :uid,
                    reviewed_at = now(),
                    updated_at = now()
                WHERE id = :id
                """
            ),
            {"uid": current_user.id, "id": service_id},
        )
    else:
        source = SourceType(service.source_type.value)
        method = VerificationMethod(service.verification_method.value)
        confidence, reason = confidence_for_verification(
            source_type=source,
            verification_method=method,
        )
        verified_at = datetime.now(UTC)
        expires_at = freshness_deadline(
            service.category,
            verified_at=verified_at,
        )
        await session.execute(
            text(
                """
                UPDATE route_services
                SET moderation_state = 'approved',
                    operational_state = 'open',
                    reviewed_by_user_id = :uid,
                    reviewed_at = :verified,
                    last_verified_at = :verified,
                    freshness_expires_at = :expires,
                    confidence_level = :confidence,
                    confidence_reason = :reason,
                    updated_at = now()
                WHERE id = :id
                """
            ),
            {
                "uid": current_user.id,
                "verified": verified_at,
                "expires": expires_at,
                "confidence": confidence.value,
                "reason": reason,
                "id": service_id,
            },
        )

    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action=(
            "route_service.approved"
            if payload.approve
            else "route_service.rejected"
        ),
        target_type="route_service",
        target_id=service_id,
    )
    await session.commit()
    return await _load(session, service_id)


@admin_router.get(
    "/observation-review-queue",
    operation_id="listRouteServiceObservationReviewQueue",
)
async def observation_review_queue(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[dict[str, Any]]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            """
            SELECT id, route_service_id, observation_type,
                   note, observed_at
            FROM route_service_observations
            WHERE moderation_state = 'pending'
            ORDER BY created_at, id
            LIMIT 100
            """
        )
    )
    return [dict(row) for row in result.mappings().all()]


@admin_router.post(
    "/observations/{observation_id}/review",
    operation_id="reviewRouteServiceObservation",
)
async def review_observation(
    observation_id: UUID,
    payload: RouteServiceObservationDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict[str, str]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            """
            SELECT id, route_service_id, observation_type
            FROM route_service_observations
            WHERE id = :id
              AND moderation_state = 'pending'
            FOR UPDATE
            """
        ),
        {"id": observation_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="ROUTE_SERVICE_OBSERVATION_NOT_FOUND",
            message="Pending observation not found.",
        )

    state = "accepted" if payload.accept else "rejected"
    await session.execute(
        text(
            """
            UPDATE route_service_observations
            SET moderation_state = :state,
                reviewed_by_user_id = :uid,
                reviewed_at = now()
            WHERE id = :id
            """
        ),
        {
            "state": state,
            "uid": current_user.id,
            "id": observation_id,
        },
    )

    if payload.accept:
        service = await _load(
            session,
            UUID(str(row["route_service_id"])),
        )
        now = datetime.now(UTC)
        expires = freshness_deadline(service.category, verified_at=now)
        observation_type = ObservationType(str(row["observation_type"]))
        operational = service.operational_state.value
        confidence = "medium"
        reason = "moderated_community_confirmation"

        if observation_type is ObservationType.CONFIRM_OPEN:
            operational = "open"
        elif observation_type is ObservationType.REPORT_CLOSED:
            operational = "temporarily_closed"
            reason = "moderated_closure_report"
        elif observation_type in {
            ObservationType.REPORT_INCORRECT,
            ObservationType.COULD_NOT_VERIFY,
        }:
            operational = "could_not_verify"
            confidence = "low"
            reason = "verification_uncertain"
            expires = now

        await session.execute(
            text(
                """
                UPDATE route_services
                SET operational_state = :operational,
                    last_verified_at = :verified,
                    freshness_expires_at = :expires,
                    confidence_level = :confidence,
                    confidence_reason = :reason,
                    updated_at = now()
                WHERE id = :id
                """
            ),
            {
                "operational": operational,
                "verified": now,
                "expires": expires,
                "confidence": confidence,
                "reason": reason,
                "id": row["route_service_id"],
            },
        )

    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action=f"route_service.observation_{state}",
        target_type="route_service_observation",
        target_id=observation_id,
    )
    await session.commit()
    return {"id": str(observation_id), "state": state}
