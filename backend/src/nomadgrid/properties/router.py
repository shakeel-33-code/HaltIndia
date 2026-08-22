from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/properties", tags=["properties"])


class PropertyType(StrEnum):
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    HOSPITALITY = "hospitality"
    PARKING_FACILITY = "parking_facility"
    OTHER = "other"


class PropertyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    property_type: PropertyType
    address_line1: str = Field(min_length=2, max_length=160)
    address_line2: str | None = Field(default=None, max_length=160)
    locality: str | None = Field(default=None, max_length=120)
    city: str = Field(min_length=2, max_length=120)
    region: str = Field(min_length=2, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    country_code: str = Field(min_length=2, max_length=2)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    address_line1: str | None = Field(default=None, min_length=2, max_length=160)
    address_line2: str | None = Field(default=None, max_length=160)
    locality: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, min_length=2, max_length=120)
    region: str | None = Field(default=None, min_length=2, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class PropertyResponse(BaseModel):
    id: UUID
    name: str
    property_type: PropertyType
    address_line1: str
    address_line2: str | None
    locality: str | None
    city: str
    region: str
    postal_code: str | None
    country_code: str
    latitude: float
    longitude: float
    status: str


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


async def _load_property(session: SessionDep, user_id: UUID, property_id: UUID) -> PropertyResponse:
    result = await session.execute(
        text(
            "SELECT id, name, property_type, address_line1, address_line2, locality, city, region, "
            "postal_code, country_code, ST_Y(location::geometry) AS latitude, "
            "ST_X(location::geometry) AS longitude, status FROM properties "
            "WHERE id = :id AND owner_user_id = :user_id AND status <> 'archived'"
        ),
        {"id": property_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="PROPERTY_NOT_FOUND", message="Property not found.")
    return PropertyResponse(**dict(row))


@router.get("", response_model=list[PropertyResponse], operation_id="listMyProperties")
async def list_properties(
    session: SessionDep, current_user: CurrentUserDep
) -> list[PropertyResponse]:
    _require_host(current_user)
    result = await session.execute(
        text(
            "SELECT id, name, property_type, address_line1, address_line2, locality, city, region, "
            "postal_code, country_code, ST_Y(location::geometry) AS latitude, "
            "ST_X(location::geometry) AS longitude, status FROM properties "
            "WHERE owner_user_id = :user_id AND status <> 'archived' ORDER BY created_at, id"
        ),
        {"user_id": current_user.id},
    )
    return [PropertyResponse(**dict(row)) for row in result.mappings().all()]


@router.post("", response_model=PropertyResponse, status_code=201, operation_id="createMyProperty")
async def create_property(
    payload: PropertyCreate, session: SessionDep, current_user: CurrentUserDep
) -> PropertyResponse:
    _require_host(current_user)
    property_id = uuid4()
    values = payload.model_dump()
    latitude = values.pop("latitude")
    longitude = values.pop("longitude")
    await session.execute(
        text(
            "INSERT INTO properties (id, owner_user_id, name, property_type, address_line1, "
            "address_line2, locality, city, region, postal_code, country_code, location, status) "
            "VALUES (:id, :owner_user_id, :name, :property_type, :address_line1, :address_line2, "
            ":locality, :city, :region, :postal_code, :country_code, "
            "ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography, 'active')"
        ),
        {
            "id": property_id,
            "owner_user_id": current_user.id,
            "latitude": latitude,
            "longitude": longitude,
            **values,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="property.created",
        target_type="property",
        target_id=property_id,
    )
    await session.commit()
    return await _load_property(session, current_user.id, property_id)


@router.get("/{property_id}", response_model=PropertyResponse, operation_id="getMyProperty")
async def get_property(
    property_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> PropertyResponse:
    _require_host(current_user)
    return await _load_property(session, current_user.id, property_id)


@router.patch("/{property_id}", response_model=PropertyResponse, operation_id="updateMyProperty")
async def update_property(
    property_id: UUID,
    payload: PropertyUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PropertyResponse:
    _require_host(current_user)
    await _load_property(session, current_user.id, property_id)
    values = payload.model_dump(exclude_unset=True)
    latitude = values.pop("latitude", None)
    longitude = values.pop("longitude", None)
    if (latitude is None) ^ (longitude is None):
        raise ApiError(
            status_code=422,
            code="PROPERTY_LOCATION_INCOMPLETE",
            message="Latitude and longitude must be updated together.",
        )
    assignments = [f"{field} = :{field}" for field in values]
    params: dict[str, object] = {**values, "id": property_id, "user_id": current_user.id}
    if latitude is not None and longitude is not None:
        assignments.append(
            "location = ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography"
        )
        params.update({"latitude": latitude, "longitude": longitude})
    if assignments:
        await session.execute(
            text(
                f"UPDATE properties SET {', '.join(assignments)}, updated_at = now() "
                "WHERE id = :id AND owner_user_id = :user_id AND status <> 'archived'"
            ),
            params,
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="property.updated",
            target_type="property",
            target_id=property_id,
            metadata={"fields": ",".join(sorted(payload.model_fields_set))},
        )
        await session.commit()
    return await _load_property(session, current_user.id, property_id)
