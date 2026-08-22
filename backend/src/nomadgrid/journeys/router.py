from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.journeys.dependencies import RoutingProviderDep
from nomadgrid.journeys.provider import (
    RoutePoint,
    RouteRequest,
    RouteResult,
    RoutingProviderError,
    VehicleRoutingProfile,
)
from nomadgrid.journeys.types import (
    CorridorItem,
    CorridorSearchResponse,
    JourneyPoint,
    JourneyResourceType,
    OfflinePackResponse,
    RouteCorrectionCreate,
    RouteCorrectionDecision,
    RouteCorrectionResponse,
    TripCreate,
    TripResponse,
)
from nomadgrid.search.compatibility import (
    ParkingConstraints,
    VehicleDimensions,
    evaluate_compatibility,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

me_router = APIRouter(prefix="/v1/me/journeys", tags=["journeys"])
admin_router = APIRouter(prefix="/v1/admin/journeys", tags=["admin-journeys"])

_ROUTE_TTL = timedelta(hours=24)
_OFFLINE_PACK_TTL = timedelta(days=7)
_MAX_CORRIDOR_M = 50_000
_MAX_CORRIDOR_RESULTS = 100


def _point(value: JourneyPoint) -> RoutePoint:
    return RoutePoint(latitude=value.latitude, longitude=value.longitude)


def _wkt(points: tuple[RoutePoint, ...]) -> str:
    if len(points) < 2:
        raise ApiError(status_code=422, code="ROUTE_INVALID", message="Route requires two points.")
    return (
        "SRID=4326;LINESTRING("
        + ",".join(f"{point.longitude} {point.latitude}" for point in points)
        + ")"
    )


def _require_reviewer(current_user: CurrentUserDep) -> None:
    if not ({UserRole.MODERATOR, UserRole.ADMIN} & set(current_user.roles)):
        raise ApiError(
            status_code=403, code="REVIEWER_ROLE_REQUIRED", message="Reviewer role required."
        )


async def _vehicle_profile(
    session: SessionDep, user_id: UUID, vehicle_id: UUID | None
) -> VehicleRoutingProfile | None:
    if vehicle_id is None:
        return None
    result = await session.execute(
        text(
            "SELECT height_cm,width_cm,length_cm,weight_kg FROM vehicles "
            "WHERE id=:id AND user_id=:uid AND status='active'"
        ),
        {"id": vehicle_id, "uid": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="VEHICLE_NOT_FOUND", message="Vehicle not found.")
    return VehicleRoutingProfile(**dict(row))


async def _route(
    provider: RoutingProviderDep,
    payload: TripCreate,
    vehicle: VehicleRoutingProfile | None,
) -> RouteResult:
    try:
        return await provider.calculate_route(
            RouteRequest(
                origin=_point(payload.origin),
                destination=_point(payload.destination),
                waypoints=tuple(_point(item) for item in payload.waypoints),
                vehicle=vehicle,
            )
        )
    except RoutingProviderError as exc:
        raise ApiError(
            status_code=503,
            code="ROUTING_PROVIDER_UNAVAILABLE",
            message="Routing provider is unavailable.",
        ) from exc


async def _load_trip(session: SessionDep, trip_id: UUID, owner_user_id: UUID) -> TripResponse:
    result = await session.execute(
        text(
            "SELECT id,name,vehicle_id,state,"
            "ST_Y(origin::geometry)::float8 AS origin_lat,"
            "ST_X(origin::geometry)::float8 AS origin_lon,"
            "ST_Y(destination::geometry)::float8 AS destination_lat,"
            "ST_X(destination::geometry)::float8 AS destination_lon,"
            "route_distance_m,route_duration_s,routing_provider,routing_provider_version,"
            "route_revision,calculated_at,route_expires_at "
            "FROM journey_trips WHERE id=:id AND owner_user_id=:uid AND state<>'archived'"
        ),
        {"id": trip_id, "uid": owner_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="TRIP_NOT_FOUND", message="Trip not found.")
    waypoints_result = await session.execute(
        text(
            "SELECT ST_Y(location::geometry)::float8 AS latitude,"
            "ST_X(location::geometry)::float8 AS longitude,label "
            "FROM journey_waypoints WHERE trip_id=:id ORDER BY position"
        ),
        {"id": trip_id},
    )
    data = dict(row)
    return TripResponse(
        id=data["id"],
        name=data["name"],
        vehicle_id=data["vehicle_id"],
        state=data["state"],
        origin=JourneyPoint(latitude=data["origin_lat"], longitude=data["origin_lon"]),
        destination=JourneyPoint(
            latitude=data["destination_lat"], longitude=data["destination_lon"]
        ),
        waypoints=[JourneyPoint(**dict(item)) for item in waypoints_result.mappings().all()],
        route_distance_m=data["route_distance_m"],
        route_duration_s=data["route_duration_s"],
        routing_provider=data["routing_provider"],
        routing_provider_version=data["routing_provider_version"],
        route_revision=data["route_revision"],
        calculated_at=data["calculated_at"],
        route_expires_at=data["route_expires_at"],
    )


@me_router.post("/trips", response_model=TripResponse, status_code=201, operation_id="createMyTrip")
async def create_trip(
    payload: TripCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    routing_provider: RoutingProviderDep,
) -> TripResponse:
    vehicle = await _vehicle_profile(session, current_user.id, payload.vehicle_id)
    calculated = await _route(routing_provider, payload, vehicle)
    now = datetime.now(UTC)
    trip_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO journey_trips "
            "(id,owner_user_id,vehicle_id,name,origin,destination,route,route_distance_m,"
            "route_duration_s,routing_provider,routing_provider_version,"
            "calculated_at,route_expires_at) "
            "VALUES (:id,:uid,:vehicle_id,:name,ST_GeogFromText(:origin),"
            "ST_GeogFromText(:destination),"
            "ST_GeogFromText(:route),:distance,:duration,:provider,:provider_version,:calculated,:expires)"
        ),
        {
            "id": trip_id,
            "uid": current_user.id,
            "vehicle_id": payload.vehicle_id,
            "name": payload.name,
            "origin": f"SRID=4326;POINT({payload.origin.longitude} {payload.origin.latitude})",
            "destination": (
                f"SRID=4326;POINT({payload.destination.longitude} {payload.destination.latitude})"
            ),
            "route": _wkt(calculated.coordinates),
            "distance": calculated.distance_m,
            "duration": calculated.duration_s,
            "provider": calculated.provider,
            "provider_version": calculated.provider_version,
            "calculated": now,
            "expires": now + _ROUTE_TTL,
        },
    )
    for position, waypoint in enumerate(payload.waypoints, start=1):
        await session.execute(
            text(
                "INSERT INTO journey_waypoints (id,trip_id,position,location,label) "
                "VALUES (:id,:trip_id,:position,ST_GeogFromText(:location),:label)"
            ),
            {
                "id": uuid4(),
                "trip_id": trip_id,
                "position": position,
                "location": f"SRID=4326;POINT({waypoint.longitude} {waypoint.latitude})",
                "label": waypoint.label,
            },
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="journey.trip_created",
        target_type="journey_trip",
        target_id=trip_id,
        metadata={"routing_provider": calculated.provider},
    )
    await session.commit()
    return await _load_trip(session, trip_id, current_user.id)


@me_router.get("/trips", response_model=list[TripResponse], operation_id="listMyTrips")
async def list_trips(session: SessionDep, current_user: CurrentUserDep) -> list[TripResponse]:
    result = await session.execute(
        text(
            "SELECT id FROM journey_trips WHERE owner_user_id=:uid AND state='active' "
            "ORDER BY updated_at DESC,id DESC LIMIT 100"
        ),
        {"uid": current_user.id},
    )
    return [await _load_trip(session, row[0], current_user.id) for row in result.all()]


@me_router.get("/trips/{trip_id}", response_model=TripResponse, operation_id="getMyTrip")
async def get_trip(
    trip_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> TripResponse:
    return await _load_trip(session, trip_id, current_user.id)


@me_router.post(
    "/trips/{trip_id}/reroute", response_model=TripResponse, operation_id="rerouteMyTrip"
)
async def reroute_trip(
    trip_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    routing_provider: RoutingProviderDep,
) -> TripResponse:
    trip = await _load_trip(session, trip_id, current_user.id)
    vehicle = await _vehicle_profile(session, current_user.id, trip.vehicle_id)
    payload = TripCreate(
        name=trip.name,
        origin=trip.origin,
        destination=trip.destination,
        waypoints=trip.waypoints,
        vehicle_id=trip.vehicle_id,
    )
    calculated = await _route(routing_provider, payload, vehicle)
    now = datetime.now(UTC)
    await session.execute(
        text(
            "UPDATE journey_trips SET route=ST_GeogFromText(:route),route_distance_m=:distance,"
            "route_duration_s=:duration,routing_provider=:provider,"
            "routing_provider_version=:version,route_revision=route_revision+1,"
            "calculated_at=:calculated,route_expires_at=:expires,updated_at=now() WHERE id=:id"
        ),
        {
            "id": trip_id,
            "route": _wkt(calculated.coordinates),
            "distance": calculated.distance_m,
            "duration": calculated.duration_s,
            "provider": calculated.provider,
            "version": calculated.provider_version,
            "calculated": now,
            "expires": now + _ROUTE_TTL,
        },
    )
    await session.commit()
    return await _load_trip(session, trip_id, current_user.id)


async def _corridor_items(
    session: SessionDep,
    trip: TripResponse,
    max_detour_m: int,
    resource_types: set[JourneyResourceType],
) -> list[CorridorItem]:
    params: dict[str, object] = {"trip_id": trip.id, "radius": max_detour_m}
    items: list[CorridorItem] = []

    if JourneyResourceType.PARKING in resource_types:
        result = await session.execute(
            text(
                "SELECT l.id,l.title,l.parking_type AS category,"
                "ROUND(ST_Y(p.location::geometry)::numeric,3)::float8 AS latitude,"
                "ROUND(ST_X(p.location::geometry)::numeric,3)::float8 AS longitude,"
                "ST_Distance(p.location,t.route)::float8 AS route_distance_m,"
                "l.max_height_cm,l.max_width_cm,l.max_length_cm,l.max_weight_kg,l.gate_width_cm "
                "FROM journey_trips t JOIN parking_listings l ON true "
                "JOIN properties p ON p.id=l.property_id "
                "WHERE t.id=:trip_id AND l.state='published' AND l.verification_state='approved' "
                "AND l.approved_revision=l.verification_revision AND p.status='active' "
                "AND ST_DWithin(p.location,t.route,:radius) "
                "ORDER BY route_distance_m,l.id LIMIT 100"
            ),
            params,
        )
        vehicle: VehicleDimensions | None = None
        if trip.vehicle_id is not None:
            vehicle_row = await session.execute(
                text("SELECT height_cm,width_cm,length_cm,weight_kg FROM vehicles WHERE id=:id"),
                {"id": trip.vehicle_id},
            )
            value = vehicle_row.mappings().one_or_none()
            if value is not None:
                vehicle = VehicleDimensions(**dict(value))
        for row in result.mappings().all():
            data = dict(row)
            compatibility = None
            explanation = [f"{round(data['route_distance_m'])} m from route"]
            if vehicle is not None:
                compatibility = evaluate_compatibility(
                    vehicle,
                    ParkingConstraints(
                        max_height_cm=data["max_height_cm"],
                        max_width_cm=data["max_width_cm"],
                        max_length_cm=data["max_length_cm"],
                        max_weight_kg=data["max_weight_kg"],
                        gate_width_cm=data["gate_width_cm"],
                    ),
                ).status.value
                explanation.append(f"vehicle {compatibility}")
            items.append(
                CorridorItem(
                    resource_type=JourneyResourceType.PARKING,
                    resource_id=data["id"],
                    title=data["title"],
                    category=data["category"],
                    latitude=data["latitude"],
                    longitude=data["longitude"],
                    route_distance_m=data["route_distance_m"],
                    compatibility=compatibility,
                    explanation=explanation,
                )
            )

    if JourneyResourceType.STAY in resource_types:
        result = await session.execute(
            text(
                "SELECT s.id,s.title,s.stay_type AS category,"
                "ROUND(ST_Y(p.location::geometry)::numeric,3)::float8 AS latitude,"
                "ROUND(ST_X(p.location::geometry)::numeric,3)::float8 AS longitude,"
                "ST_Distance(p.location,t.route)::float8 AS route_distance_m "
                "FROM journey_trips t JOIN stay_listings s ON true "
                "JOIN properties p ON p.id=s.property_id WHERE t.id=:trip_id "
                "AND s.state='published' AND s.verification_state='approved' "
                "AND s.approved_revision=s.verification_revision AND p.status='active' "
                "AND ST_DWithin(p.location,t.route,:radius) "
                "ORDER BY route_distance_m,s.id LIMIT 100"
            ),
            params,
        )
        for row in result.mappings().all():
            data = dict(row)
            items.append(
                CorridorItem(
                    resource_type=JourneyResourceType.STAY,
                    resource_id=data["id"],
                    title=data["title"],
                    category=data["category"],
                    latitude=data["latitude"],
                    longitude=data["longitude"],
                    route_distance_m=data["route_distance_m"],
                    explanation=[
                        f"{round(data['route_distance_m'])} m from route",
                        "verified stay",
                    ],
                )
            )

    if JourneyResourceType.ROUTE_SERVICE in resource_types:
        result = await session.execute(
            text(
                "SELECT r.id,r.name AS title,r.category,"
                "ROUND(ST_Y(r.location::geometry)::numeric,4)::float8 AS latitude,"
                "ROUND(ST_X(r.location::geometry)::numeric,4)::float8 AS longitude,"
                "ST_Distance(r.location,t.route)::float8 AS route_distance_m,"
                "r.confidence_level AS confidence,"
                "CASE WHEN r.freshness_expires_at>now() THEN 'fresh' ELSE 'stale' END AS freshness "
                "FROM journey_trips t JOIN route_services r ON true WHERE t.id=:trip_id "
                "AND r.moderation_state='approved' AND r.operational_state='open' "
                "AND ST_DWithin(r.location,t.route,:radius) "
                "ORDER BY route_distance_m,r.id LIMIT 100"
            ),
            params,
        )
        for row in result.mappings().all():
            data = dict(row)
            items.append(
                CorridorItem(
                    resource_type=JourneyResourceType.ROUTE_SERVICE,
                    resource_id=data["id"],
                    title=data["title"],
                    category=data["category"],
                    latitude=data["latitude"],
                    longitude=data["longitude"],
                    route_distance_m=data["route_distance_m"],
                    confidence=data["confidence"],
                    freshness=data["freshness"],
                    explanation=[
                        f"{round(data['route_distance_m'])} m from route",
                        f"{data['freshness']} data",
                        f"{data['confidence']} confidence",
                    ],
                )
            )

    if JourneyResourceType.SAFETY_ALERT in resource_types:
        result = await session.execute(
            text(
                "SELECT a.id,a.title,a.category,"
                "ROUND(ST_Y(a.location::geometry)::numeric,4)::float8 AS latitude,"
                "ROUND(ST_X(a.location::geometry)::numeric,4)::float8 AS longitude,"
                "ST_Distance(a.location,t.route)::float8 AS route_distance_m,"
                "a.confidence_level AS confidence "
                "FROM journey_trips t JOIN safety_alerts a ON true WHERE t.id=:trip_id "
                "AND a.moderation_state='approved' AND a.starts_at<=now() AND a.expires_at>now() "
                "AND ST_DWithin(a.location,t.route,:radius) "
                "ORDER BY route_distance_m,a.id LIMIT 100"
            ),
            params,
        )
        for row in result.mappings().all():
            data = dict(row)
            items.append(
                CorridorItem(
                    resource_type=JourneyResourceType.SAFETY_ALERT,
                    resource_id=data["id"],
                    title=data["title"],
                    category=data["category"],
                    latitude=data["latitude"],
                    longitude=data["longitude"],
                    route_distance_m=data["route_distance_m"],
                    confidence=data["confidence"],
                    explanation=[
                        f"{round(data['route_distance_m'])} m from route",
                        "active moderated alert",
                    ],
                )
            )

    if JourneyResourceType.PROGRAM in resource_types:
        result = await session.execute(
            text(
                "SELECT p.id,p.title,p.category,"
                "ROUND(ST_Y(p.primary_location::geometry)::numeric,4)::float8 AS latitude,"
                "ROUND(ST_X(p.primary_location::geometry)::numeric,4)::float8 AS longitude,"
                "ST_Distance(p.primary_location,t.route)::float8 AS route_distance_m "
                "FROM journey_trips t JOIN travel_programs p ON true WHERE t.id=:trip_id "
                "AND p.state='published' AND p.approved_revision=p.verification_revision "
                "AND ST_DWithin(p.primary_location,t.route,:radius) "
                "ORDER BY route_distance_m,p.id LIMIT 100"
            ),
            params,
        )
        for row in result.mappings().all():
            data = dict(row)
            items.append(
                CorridorItem(
                    resource_type=JourneyResourceType.PROGRAM,
                    resource_id=data["id"],
                    title=data["title"],
                    category=data["category"],
                    latitude=data["latitude"],
                    longitude=data["longitude"],
                    route_distance_m=data["route_distance_m"],
                    explanation=[
                        f"{round(data['route_distance_m'])} m from route",
                        "verified program",
                    ],
                )
            )

    items.sort(
        key=lambda item: (item.route_distance_m, item.resource_type.value, str(item.resource_id))
    )
    return items[:_MAX_CORRIDOR_RESULTS]


@me_router.get(
    "/trips/{trip_id}/corridor",
    response_model=CorridorSearchResponse,
    operation_id="searchMyTripCorridor",
)
async def search_corridor(
    trip_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    max_detour_m: Annotated[int, Query(ge=100, le=_MAX_CORRIDOR_M)] = 5_000,
    resource_types: Annotated[str | None, Query(max_length=160)] = None,
) -> CorridorSearchResponse:
    trip = await _load_trip(session, trip_id, current_user.id)
    selected = set(JourneyResourceType)
    if resource_types:
        try:
            selected = {JourneyResourceType(value.strip()) for value in resource_types.split(",")}
        except ValueError:
            raise ApiError(
                status_code=422,
                code="JOURNEY_RESOURCE_TYPE_INVALID",
                message="Journey resource type is invalid.",
            ) from None
    if trip.route_expires_at <= datetime.now(UTC):
        raise ApiError(
            status_code=409,
            code="ROUTE_REFRESH_REQUIRED",
            message="Trip route has expired and must be recalculated.",
        )
    items = await _corridor_items(session, trip, max_detour_m, selected)
    return CorridorSearchResponse(
        trip_id=trip.id,
        route_revision=trip.route_revision,
        max_detour_m=max_detour_m,
        items=items,
    )


@me_router.post(
    "/route-corrections",
    response_model=RouteCorrectionResponse,
    status_code=201,
    operation_id="createMyRouteCorrection",
)
async def create_route_correction(
    payload: RouteCorrectionCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: Annotated[
        str, Header(alias="X-Idempotency-Key", min_length=1, max_length=120)
    ],
) -> RouteCorrectionResponse:
    if payload.trip_id is not None:
        await _load_trip(session, payload.trip_id, current_user.id)
    existing = await session.execute(
        text(
            "SELECT id FROM route_corrections WHERE reporter_user_id=:uid AND idempotency_key=:key"
        ),
        {"uid": current_user.id, "key": idempotency_key},
    )
    existing_id = existing.scalar_one_or_none()
    if existing_id is not None:
        return await _load_correction(session, existing_id)
    correction_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO route_corrections "
            "(id,trip_id,reporter_user_id,category,location,note,max_height_cm,max_width_cm,"
            "max_weight_kg,idempotency_key) VALUES "
            "(:id,:trip_id,:uid,:category,ST_GeogFromText(:location),:note,:height,:width,:weight,:key)"
        ),
        {
            "id": correction_id,
            "trip_id": payload.trip_id,
            "uid": current_user.id,
            "category": payload.category,
            "location": (
                f"SRID=4326;POINT({payload.location.longitude} {payload.location.latitude})"
            ),
            "note": payload.note,
            "height": payload.max_height_cm,
            "width": payload.max_width_cm,
            "weight": payload.max_weight_kg,
            "key": idempotency_key,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="journey.route_correction_submitted",
        target_type="route_correction",
        target_id=correction_id,
        metadata={"category": payload.category},
    )
    await session.commit()
    return await _load_correction(session, correction_id)


async def _load_correction(session: SessionDep, correction_id: UUID) -> RouteCorrectionResponse:
    result = await session.execute(
        text(
            "SELECT id,trip_id,category,note,moderation_state,max_height_cm,max_width_cm,"
            "max_weight_kg,"
            "created_at,ST_Y(location::geometry)::float8 AS latitude,"
            "ST_X(location::geometry)::float8 AS longitude FROM route_corrections WHERE id=:id"
        ),
        {"id": correction_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="ROUTE_CORRECTION_NOT_FOUND",
            message="Route correction not found.",
        )
    data = dict(row)
    return RouteCorrectionResponse(
        id=data["id"],
        trip_id=data["trip_id"],
        category=data["category"],
        location=JourneyPoint(latitude=data["latitude"], longitude=data["longitude"]),
        note=data["note"],
        moderation_state=data["moderation_state"],
        max_height_cm=data["max_height_cm"],
        max_width_cm=data["max_width_cm"],
        max_weight_kg=data["max_weight_kg"],
        created_at=data["created_at"],
    )


@admin_router.get(
    "/route-corrections/review-queue",
    response_model=list[RouteCorrectionResponse],
    operation_id="listRouteCorrectionReviewQueue",
)
async def correction_queue(
    session: SessionDep, current_user: CurrentUserDep
) -> list[RouteCorrectionResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT id FROM route_corrections WHERE moderation_state='pending' "
            "ORDER BY created_at,id LIMIT 100"
        )
    )
    return [await _load_correction(session, row[0]) for row in result.all()]


@admin_router.post(
    "/route-corrections/{correction_id}/review",
    response_model=RouteCorrectionResponse,
    operation_id="reviewRouteCorrection",
)
async def review_correction(
    correction_id: UUID,
    payload: RouteCorrectionDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> RouteCorrectionResponse:
    _require_reviewer(current_user)
    updated = await session.execute(
        text(
            "UPDATE route_corrections SET moderation_state=:state,resolution_note=:note,"
            "reviewed_by_user_id=:uid,reviewed_at=now(),updated_at=now() "
            "WHERE id=:id AND moderation_state='pending' RETURNING id"
        ),
        {
            "state": payload.state,
            "note": payload.resolution_note,
            "uid": current_user.id,
            "id": correction_id,
        },
    )
    if updated.scalar_one_or_none() is None:
        raise ApiError(
            status_code=409,
            code="ROUTE_CORRECTION_NOT_PENDING",
            message="Route correction is not pending review.",
        )
    await session.commit()
    return await _load_correction(session, correction_id)


@me_router.post(
    "/trips/{trip_id}/offline-pack",
    response_model=OfflinePackResponse,
    operation_id="buildMyOfflineTripPack",
)
async def build_offline_pack(
    trip_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> OfflinePackResponse:
    trip = await _load_trip(session, trip_id, current_user.id)
    if trip.route_expires_at <= datetime.now(UTC):
        raise ApiError(
            status_code=409,
            code="ROUTE_REFRESH_REQUIRED",
            message="Trip route has expired and must be recalculated.",
        )
    corridor = await _corridor_items(session, trip, 5_000, set(JourneyResourceType))
    bookings = await session.execute(
        text(
            "SELECT b.id,br.resource_type,b.status FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "WHERE b.traveller_user_id=:uid AND b.status='confirmed' ORDER BY b.created_at,b.id"
        ),
        {"uid": current_user.id},
    )
    snapshot: dict[str, object] = {
        "trip": trip.model_dump(mode="json"),
        "corridor": [item.model_dump(mode="json") for item in corridor],
        "confirmed_bookings": [
            {
                "id": str(row["id"]),
                "resource_type": row["resource_type"],
                "status": row["status"],
            }
            for row in bookings.mappings().all()
        ],
        "generated_for_route_revision": trip.route_revision,
    }
    existing = await session.execute(
        text(
            "SELECT id FROM offline_trip_packs WHERE trip_id=:trip_id AND route_revision=:revision"
        ),
        {"trip_id": trip_id, "revision": trip.route_revision},
    )
    pack_id = existing.scalar_one_or_none() or uuid4()
    await session.execute(
        text(
            "INSERT INTO offline_trip_packs "
            "(id,trip_id,owner_user_id,route_revision,snapshot,expires_at) "
            "VALUES (:id,:trip_id,:uid,:revision,CAST(:snapshot AS jsonb),:expires) "
            "ON CONFLICT (trip_id,route_revision) DO UPDATE SET snapshot=EXCLUDED.snapshot,"
            "generated_at=now(),expires_at=EXCLUDED.expires_at"
        ),
        {
            "id": pack_id,
            "trip_id": trip_id,
            "uid": current_user.id,
            "revision": trip.route_revision,
            "snapshot": json.dumps(snapshot, separators=(",", ":"), sort_keys=True),
            "expires": datetime.now(UTC) + _OFFLINE_PACK_TTL,
        },
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,trip_id,route_revision,snapshot,generated_at,expires_at "
            "FROM offline_trip_packs WHERE id=:id"
        ),
        {"id": pack_id},
    )
    return OfflinePackResponse.model_validate(dict(result.mappings().one()))
