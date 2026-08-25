from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.journeys.dependencies import RoutingProviderDep
from nomadgrid.journeys.provider import RoutePoint, RoutingProviderError
from nomadgrid.journeys.router import (
    _MAX_CORRIDOR_M,
    _corridor_items,
    _load_trip,
    _vehicle_profile,
    build_offline_pack,
)
from nomadgrid.journeys.types import (
    CorridorItem,
    CorridorSearchResponse,
    JourneyResourceType,
    OfflinePackResponse,
)
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/journeys", tags=["journeys"])

_MATRIX_BATCH_ITEMS = 20
_ROUTE_ADVISORY_RADIUS_M = 120


class RouteAdvisory(BaseModel):
    correction_id: UUID
    category: str
    note: str
    distance_from_route_m: float
    max_height_cm: int | None
    max_width_cm: int | None
    max_weight_kg: int | None


class RouteAdvisoryResponse(BaseModel):
    trip_id: UUID
    route_revision: int
    vehicle_constraints_applied_by_provider: bool
    advisories: list[RouteAdvisory]


def _selected_resource_types(value: str | None) -> set[JourneyResourceType]:
    if not value:
        return set(JourneyResourceType)
    try:
        return {JourneyResourceType(item.strip()) for item in value.split(",")}
    except ValueError:
        raise ApiError(
            status_code=422,
            code="JOURNEY_RESOURCE_TYPE_INVALID",
            message="Journey resource type is invalid.",
        ) from None


async def _exact_resource_point(session: SessionDep, item: CorridorItem) -> RoutePoint:
    queries = {
        JourneyResourceType.PARKING: (
            "SELECT ST_Y(p.location::geometry)::float8 AS latitude,"
            "ST_X(p.location::geometry)::float8 AS longitude FROM parking_listings l "
            "JOIN properties p ON p.id=l.property_id WHERE l.id=:id"
        ),
        JourneyResourceType.STAY: (
            "SELECT ST_Y(p.location::geometry)::float8 AS latitude,"
            "ST_X(p.location::geometry)::float8 AS longitude FROM stay_listings s "
            "JOIN properties p ON p.id=s.property_id WHERE s.id=:id"
        ),
        JourneyResourceType.ROUTE_SERVICE: (
            "SELECT ST_Y(location::geometry)::float8 AS latitude,"
            "ST_X(location::geometry)::float8 AS longitude FROM route_services WHERE id=:id"
        ),
        JourneyResourceType.SAFETY_ALERT: (
            "SELECT ST_Y(location::geometry)::float8 AS latitude,"
            "ST_X(location::geometry)::float8 AS longitude FROM safety_alerts WHERE id=:id"
        ),
        JourneyResourceType.PROGRAM: (
            "SELECT ST_Y(primary_location::geometry)::float8 AS latitude,"
            "ST_X(primary_location::geometry)::float8 AS longitude FROM travel_programs WHERE id=:id"
        ),
    }
    result = await session.execute(text(queries[item.resource_type]), {"id": item.resource_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=409,
            code="JOURNEY_RESOURCE_CHANGED",
            message="A route candidate changed during detour calculation.",
        )
    return RoutePoint(latitude=float(row["latitude"]), longitude=float(row["longitude"]))


async def _route_anchor(
    session: SessionDep,
    *,
    trip_id: UUID,
    point: RoutePoint,
) -> RoutePoint:
    result = await session.execute(
        text(
            "SELECT ST_Y(ST_ClosestPoint(t.route::geometry,"
            "ST_SetSRID(ST_MakePoint(:lon,:lat),4326)))::float8 AS latitude,"
            "ST_X(ST_ClosestPoint(t.route::geometry,"
            "ST_SetSRID(ST_MakePoint(:lon,:lat),4326)))::float8 AS longitude "
            "FROM journey_trips t WHERE t.id=:trip_id"
        ),
        {"trip_id": trip_id, "lat": point.latitude, "lon": point.longitude},
    )
    row = result.mappings().one()
    return RoutePoint(latitude=float(row["latitude"]), longitude=float(row["longitude"]))


async def _actual_detours(
    session: SessionDep,
    routing_provider: RoutingProviderDep,
    *,
    trip_id: UUID,
    items: list[CorridorItem],
    vehicle_id: UUID | None,
    owner_user_id: UUID,
    max_detour_m: int,
) -> list[CorridorItem]:
    vehicle = await _vehicle_profile(session, owner_user_id, vehicle_id)
    accepted: list[CorridorItem] = []
    for offset in range(0, len(items), _MATRIX_BATCH_ITEMS):
        batch = items[offset : offset + _MATRIX_BATCH_ITEMS]
        points: list[RoutePoint] = []
        for item in batch:
            candidate = await _exact_resource_point(session, item)
            anchor = await _route_anchor(session, trip_id=trip_id, point=candidate)
            points.extend([anchor, candidate])
        if not points:
            continue
        try:
            matrix = await routing_provider.calculate_matrix(tuple(points), vehicle)
        except RoutingProviderError as exc:
            raise ApiError(
                status_code=503,
                code="ROUTING_MATRIX_UNAVAILABLE",
                message="Route-detour calculation is temporarily unavailable.",
            ) from exc
        for index, item in enumerate(batch):
            anchor_index = index * 2
            candidate_index = anchor_index + 1
            outbound_distance = matrix.distances_m[anchor_index][candidate_index]
            return_distance = matrix.distances_m[candidate_index][anchor_index]
            outbound_duration = matrix.durations_s[anchor_index][candidate_index]
            return_duration = matrix.durations_s[candidate_index][anchor_index]
            if (
                outbound_distance is None
                or return_distance is None
                or outbound_duration is None
                or return_duration is None
            ):
                continue
            detour_m = outbound_distance + return_distance
            detour_s = outbound_duration + return_duration
            if detour_m > max_detour_m:
                continue
            explanation = [
                f"routed access detour {detour_m} m",
                f"estimated detour time {max(1, round(detour_s / 60))} min",
                *[line for line in item.explanation if "from route" not in line],
            ]
            if vehicle is not None and not routing_provider.supports_vehicle_constraints:
                explanation.append(
                    "route provider does not enforce vehicle height/width/weight road restrictions"
                )
            accepted.append(
                item.model_copy(
                    update={
                        "route_distance_m": float(detour_m),
                        "explanation": explanation,
                    }
                )
            )
    accepted.sort(
        key=lambda item: (item.route_distance_m, item.resource_type.value, str(item.resource_id))
    )
    return accepted


@router.get(
    "/trips/{trip_id}/detour-corridor",
    response_model=CorridorSearchResponse,
    operation_id="searchMyTripDetourCorridor",
)
async def search_detour_corridor(
    trip_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    routing_provider: RoutingProviderDep,
    max_detour_m: Annotated[int, Query(ge=100, le=_MAX_CORRIDOR_M)] = 5_000,
    resource_types: Annotated[str | None, Query(max_length=160)] = None,
) -> CorridorSearchResponse:
    trip = await _load_trip(session, trip_id, current_user.id)
    if trip.route_expires_at <= datetime.now(UTC):
        raise ApiError(
            status_code=409,
            code="ROUTE_REFRESH_REQUIRED",
            message="Trip route has expired and must be recalculated.",
        )
    candidates = await _corridor_items(
        session,
        trip,
        max_detour_m,
        _selected_resource_types(resource_types),
    )
    items = await _actual_detours(
        session,
        routing_provider,
        trip_id=trip.id,
        items=candidates,
        vehicle_id=trip.vehicle_id,
        owner_user_id=current_user.id,
        max_detour_m=max_detour_m,
    )
    return CorridorSearchResponse(
        trip_id=trip.id,
        route_revision=trip.route_revision,
        max_detour_m=max_detour_m,
        items=items,
    )


async def _route_advisories(session: SessionDep, trip_id: UUID) -> list[RouteAdvisory]:
    result = await session.execute(
        text(
            "SELECT c.id,c.category,c.note,c.max_height_cm,c.max_width_cm,c.max_weight_kg,"
            "ST_Distance(c.location,t.route)::float8 AS distance_from_route_m "
            "FROM journey_trips t JOIN route_corrections c ON true "
            "WHERE t.id=:trip_id AND c.moderation_state='approved' "
            "AND ST_DWithin(c.location,t.route,:radius) "
            "ORDER BY distance_from_route_m,c.created_at,c.id"
        ),
        {"trip_id": trip_id, "radius": _ROUTE_ADVISORY_RADIUS_M},
    )
    return [
        RouteAdvisory(
            correction_id=row["id"],
            category=str(row["category"]),
            note=str(row["note"]),
            distance_from_route_m=float(row["distance_from_route_m"]),
            max_height_cm=row["max_height_cm"],
            max_width_cm=row["max_width_cm"],
            max_weight_kg=row["max_weight_kg"],
        )
        for row in result.mappings().all()
    ]


@router.get(
    "/trips/{trip_id}/route-advisories",
    response_model=RouteAdvisoryResponse,
    operation_id="getMyTripRouteAdvisories",
)
async def get_route_advisories(
    trip_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    routing_provider: RoutingProviderDep,
) -> RouteAdvisoryResponse:
    trip = await _load_trip(session, trip_id, current_user.id)
    return RouteAdvisoryResponse(
        trip_id=trip.id,
        route_revision=trip.route_revision,
        vehicle_constraints_applied_by_provider=routing_provider.supports_vehicle_constraints,
        advisories=await _route_advisories(session, trip.id),
    )


async def _enriched_booking_snapshot(
    session: SessionDep,
    *,
    traveller_user_id: UUID,
) -> list[dict[str, object]]:
    result = await session.execute(
        text(
            "SELECT b.id,br.resource_type,a.starts_at,a.ends_at,p.address_line1,p.address_line2,"
            "p.locality,p.city,p.region,p.postal_code,p.country_code,"
            "ST_Y(p.location::geometry)::float8 AS latitude,"
            "ST_X(p.location::geometry)::float8 AS longitude,"
            "CASE WHEN br.resource_type='stay' THEN s.arrival_instructions "
            "WHEN br.resource_type='parking' THEN pl.access_instructions ELSE NULL END "
            "AS arrival_instructions "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "LEFT JOIN stay_listings s ON s.id=br.id AND br.resource_type='stay' "
            "LEFT JOIN parking_listings pl ON pl.id=br.id AND br.resource_type='parking' "
            "WHERE b.traveller_user_id=:uid AND b.status='confirmed' "
            "ORDER BY a.starts_at,b.id"
        ),
        {"uid": traveller_user_id},
    )
    return [
        {
            "id": str(row["id"]),
            "resource_type": str(row["resource_type"]),
            "starts_at": row["starts_at"].isoformat(),
            "ends_at": row["ends_at"].isoformat(),
            "address_line1": row["address_line1"],
            "address_line2": row["address_line2"],
            "locality": row["locality"],
            "city": row["city"],
            "region": row["region"],
            "postal_code": row["postal_code"],
            "country_code": row["country_code"],
            "latitude": float(row["latitude"]),
            "longitude": float(row["longitude"]),
            "arrival_instructions": row["arrival_instructions"],
        }
        for row in result.mappings().all()
    ]


@router.post(
    "/trips/{trip_id}/offline-pack/refresh",
    response_model=OfflinePackResponse,
    operation_id="refreshMyOfflineTripPack",
)
async def refresh_offline_pack(
    trip_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    routing_provider: RoutingProviderDep,
) -> OfflinePackResponse:
    pack = await build_offline_pack(trip_id, session, current_user)
    route_result = await session.execute(
        text(
            "SELECT ST_AsGeoJSON(route::geometry) AS route_geojson "
            "FROM journey_trips WHERE id=:id AND owner_user_id=:uid"
        ),
        {"id": trip_id, "uid": current_user.id},
    )
    route_geojson = route_result.scalar_one()
    snapshot = dict(pack.snapshot)
    snapshot["route_geometry"] = json.loads(str(route_geojson))
    snapshot["confirmed_bookings"] = await _enriched_booking_snapshot(
        session,
        traveller_user_id=current_user.id,
    )
    snapshot["route_advisories"] = [
        item.model_dump(mode="json") for item in await _route_advisories(session, trip_id)
    ]
    snapshot["vehicle_constraints_applied_by_provider"] = (
        routing_provider.supports_vehicle_constraints
    )
    snapshot["offline_scope_note"] = (
        "Confirmed bookings are traveller-scoped because journeys do not yet carry travel dates."
    )
    await session.execute(
        text(
            "UPDATE offline_trip_packs SET snapshot=CAST(:snapshot AS jsonb),generated_at=now() "
            "WHERE id=:id AND owner_user_id=:uid"
        ),
        {
            "id": pack.id,
            "uid": current_user.id,
            "snapshot": json.dumps(snapshot, separators=(",", ":"), sort_keys=True),
        },
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,trip_id,route_revision,snapshot,generated_at,expires_at "
            "FROM offline_trip_packs WHERE id=:id AND owner_user_id=:uid"
        ),
        {"id": pack.id, "uid": current_user.id},
    )
    return OfflinePackResponse.model_validate(dict(result.mappings().one()))


@router.get(
    "/trips/{trip_id}/offline-pack/latest",
    response_model=OfflinePackResponse,
    operation_id="getMyLatestOfflineTripPack",
)
async def latest_offline_pack(
    trip_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> OfflinePackResponse:
    await _load_trip(session, trip_id, current_user.id)
    result = await session.execute(
        text(
            "SELECT id,trip_id,route_revision,snapshot,generated_at,expires_at "
            "FROM offline_trip_packs WHERE trip_id=:trip_id AND owner_user_id=:uid "
            "ORDER BY route_revision DESC,generated_at DESC LIMIT 1"
        ),
        {"trip_id": trip_id, "uid": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="OFFLINE_PACK_NOT_FOUND",
            message="Offline trip pack has not been generated.",
        )
    return OfflinePackResponse.model_validate(dict(row))
