from __future__ import annotations

import base64
import json
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.search.compatibility import (
    CompatibilityStatus,
    ConstraintOutcome,
    ParkingConstraints,
    VehicleDimensions,
    evaluate_compatibility,
)
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/search/parking", tags=["parking-search"])
compatibility_router = APIRouter(prefix="/v1/me/vehicles", tags=["vehicle-compatibility"])

_MAX_RADIUS_KM = 100.0
_MAX_PAGE_SIZE = 100


class CompatibilityReasonResponse(BaseModel):
    constraint: str
    outcome: ConstraintOutcome
    vehicle_value: int | None
    listing_limit: int | None


class CompatibilityResponse(BaseModel):
    status: CompatibilityStatus
    reasons: list[CompatibilityReasonResponse]


class ParkingSearchItem(BaseModel):
    listing_id: UUID
    title: str
    parking_type: str
    city: str
    region: str
    country_code: str
    latitude: float
    longitude: float
    distance_m: float | None = None
    covered: bool
    paved: bool
    lighting: bool
    cctv: bool
    ev_charging: bool
    access_24h: bool


class ParkingSearchPage(BaseModel):
    items: list[ParkingSearchItem]
    next_cursor: str | None


class ParkingSearchDetail(ParkingSearchItem):
    max_height_cm: int | None
    max_width_cm: int | None
    max_length_cm: int | None
    max_weight_kg: int | None
    gate_width_cm: int | None


def _encode_cursor(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _invalid_cursor() -> ApiError:
    return ApiError(
        status_code=400,
        code="SEARCH_CURSOR_INVALID",
        message="Search cursor is invalid.",
    )


def _decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    if cursor is None:
        return None
    try:
        padding = "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(cursor + padding))
    except (UnicodeDecodeError, ValueError):
        raise _invalid_cursor() from None
    if not isinstance(value, dict):
        raise _invalid_cursor()
    return value


def _search_item(row: dict[str, Any]) -> ParkingSearchItem:
    return ParkingSearchItem(**row)


@router.get("/nearby", response_model=ParkingSearchPage, operation_id="searchParkingNearby")
async def search_nearby(
    session: SessionDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=_MAX_RADIUS_KM)] = 25.0,
    limit: Annotated[int, Query(ge=1, le=_MAX_PAGE_SIZE)] = 20,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> ParkingSearchPage:
    decoded = _decode_cursor(cursor)
    cursor_distance: float | None = None
    cursor_id: UUID | None = None
    if decoded is not None:
        try:
            cursor_distance = float(decoded["d"])
            cursor_id = UUID(str(decoded["i"]))
        except (KeyError, TypeError, ValueError):
            raise _invalid_cursor() from None

    distance_expr = (
        "ROUND(ST_Distance(p.location, "
        "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)::numeric, 3)::float8"
    )
    cursor_clause = ""
    params: dict[str, object] = {
        "lat": lat,
        "lon": lon,
        "radius_m": radius_km * 1000,
        "row_limit": limit + 1,
    }
    if cursor_distance is not None and cursor_id is not None:
        cursor_clause = (
            f"AND ({distance_expr} > :cursor_distance "
            f"OR ({distance_expr} = :cursor_distance AND l.id > :cursor_id))"
        )
        params.update({"cursor_distance": cursor_distance, "cursor_id": cursor_id})

    query = f"""
        SELECT l.id AS listing_id, l.title, l.parking_type,
               p.city, p.region, p.country_code,
               ROUND(ST_Y(p.location::geometry)::numeric, 3)::float8 AS latitude,
               ROUND(ST_X(p.location::geometry)::numeric, 3)::float8 AS longitude,
               {distance_expr} AS distance_m,
               l.covered, l.paved, l.lighting, l.cctv, l.ev_charging, l.access_24h
        FROM parking_listings l
        JOIN properties p ON p.id = l.property_id
        WHERE l.state = 'published'
          AND l.verification_state = 'approved'
          AND l.approved_revision = l.verification_revision
          AND p.status = 'active'
          AND ST_DWithin(
              p.location,
              ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
              :radius_m
          )
          {cursor_clause}
        ORDER BY distance_m ASC, l.id ASC
        LIMIT :row_limit
    """
    result = await session.execute(text(query), params)
    rows = [dict(row) for row in result.mappings().all()]
    visible = rows[:limit]
    next_cursor = None
    if len(rows) > limit and visible:
        last = visible[-1]
        next_cursor = _encode_cursor({"d": last["distance_m"], "i": str(last["listing_id"])})
    return ParkingSearchPage(items=[_search_item(row) for row in visible], next_cursor=next_cursor)


@router.get("/bounds", response_model=ParkingSearchPage, operation_id="searchParkingBounds")
async def search_bounds(
    session: SessionDep,
    south: Annotated[float, Query(ge=-90, le=90)],
    west: Annotated[float, Query(ge=-180, le=180)],
    north: Annotated[float, Query(ge=-90, le=90)],
    east: Annotated[float, Query(ge=-180, le=180)],
    limit: Annotated[int, Query(ge=1, le=_MAX_PAGE_SIZE)] = 20,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> ParkingSearchPage:
    if south >= north or west >= east:
        raise ApiError(
            status_code=422,
            code="SEARCH_BOUNDS_INVALID",
            message="Search bounds must have south < north and west < east.",
        )
    decoded = _decode_cursor(cursor)
    cursor_id: UUID | None = None
    if decoded is not None:
        try:
            cursor_id = UUID(str(decoded["i"]))
        except (KeyError, TypeError, ValueError):
            raise _invalid_cursor() from None

    cursor_clause = ""
    params: dict[str, object] = {
        "south": south,
        "west": west,
        "north": north,
        "east": east,
        "row_limit": limit + 1,
    }
    if cursor_id is not None:
        cursor_clause = "AND l.id > :cursor_id"
        params["cursor_id"] = cursor_id

    result = await session.execute(
        text(
            f"""
            SELECT l.id AS listing_id, l.title, l.parking_type,
                   p.city, p.region, p.country_code,
                   ROUND(ST_Y(p.location::geometry)::numeric, 3)::float8 AS latitude,
                   ROUND(ST_X(p.location::geometry)::numeric, 3)::float8 AS longitude,
                   NULL::float8 AS distance_m,
                   l.covered, l.paved, l.lighting, l.cctv, l.ev_charging, l.access_24h
            FROM parking_listings l
            JOIN properties p ON p.id = l.property_id
            WHERE l.state = 'published'
              AND l.verification_state = 'approved'
              AND l.approved_revision = l.verification_revision
              AND p.status = 'active'
              AND ST_Intersects(
                  p.location,
                  ST_MakeEnvelope(:west, :south, :east, :north, 4326)::geography
              )
              {cursor_clause}
            ORDER BY l.id ASC
            LIMIT :row_limit
            """
        ),
        params,
    )
    rows = [dict(row) for row in result.mappings().all()]
    visible = rows[:limit]
    next_cursor = None
    if len(rows) > limit and visible:
        next_cursor = _encode_cursor({"i": str(visible[-1]["listing_id"])})
    return ParkingSearchPage(items=[_search_item(row) for row in visible], next_cursor=next_cursor)


@router.get(
    "/{listing_id}",
    response_model=ParkingSearchDetail,
    operation_id="getPublicParkingListing",
)
async def get_public_listing(listing_id: UUID, session: SessionDep) -> ParkingSearchDetail:
    result = await session.execute(
        text(
            """
            SELECT l.id AS listing_id, l.title, l.parking_type,
                   p.city, p.region, p.country_code,
                   ROUND(ST_Y(p.location::geometry)::numeric, 3)::float8 AS latitude,
                   ROUND(ST_X(p.location::geometry)::numeric, 3)::float8 AS longitude,
                   NULL::float8 AS distance_m,
                   l.covered, l.paved, l.lighting, l.cctv, l.ev_charging, l.access_24h,
                   l.max_height_cm, l.max_width_cm, l.max_length_cm,
                   l.max_weight_kg, l.gate_width_cm
            FROM parking_listings l
            JOIN properties p ON p.id = l.property_id
            WHERE l.id = :listing_id
              AND l.state = 'published'
              AND l.verification_state = 'approved'
              AND l.approved_revision = l.verification_revision
              AND p.status = 'active'
            """
        ),
        {"listing_id": listing_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PARKING_LISTING_NOT_FOUND",
            message="Parking listing not found.",
        )
    return ParkingSearchDetail(**dict(row))


@compatibility_router.get(
    "/{vehicle_id}/compatibility/{listing_id}",
    response_model=CompatibilityResponse,
    operation_id="checkMyVehicleParkingCompatibility",
)
async def check_vehicle_compatibility(
    vehicle_id: UUID,
    listing_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CompatibilityResponse:
    vehicle_result = await session.execute(
        text(
            "SELECT height_cm, width_cm, length_cm, weight_kg FROM vehicles "
            "WHERE id=:vehicle_id AND user_id=:user_id AND status='active'"
        ),
        {"vehicle_id": vehicle_id, "user_id": current_user.id},
    )
    vehicle = vehicle_result.mappings().one_or_none()
    if vehicle is None:
        raise ApiError(status_code=404, code="VEHICLE_NOT_FOUND", message="Vehicle not found.")

    listing_result = await session.execute(
        text(
            "SELECT l.max_height_cm, l.max_width_cm, l.max_length_cm, "
            "l.max_weight_kg, l.gate_width_cm FROM parking_listings l "
            "JOIN properties p ON p.id=l.property_id "
            "WHERE l.id=:listing_id AND l.state='published' "
            "AND l.verification_state='approved' "
            "AND l.approved_revision=l.verification_revision AND p.status='active'"
        ),
        {"listing_id": listing_id},
    )
    listing = listing_result.mappings().one_or_none()
    if listing is None:
        raise ApiError(
            status_code=404,
            code="PARKING_LISTING_NOT_FOUND",
            message="Parking listing not found.",
        )

    result = evaluate_compatibility(
        VehicleDimensions(**dict(vehicle)),
        ParkingConstraints(**dict(listing)),
    )
    reasons = [
        CompatibilityReasonResponse(
            constraint=reason.constraint,
            outcome=reason.outcome,
            vehicle_value=reason.vehicle_value,
            listing_limit=reason.listing_limit,
        )
        for reason in result.reasons
    ]
    return CompatibilityResponse(status=result.status, reasons=reasons)
