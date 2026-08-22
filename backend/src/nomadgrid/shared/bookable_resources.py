from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from nomadgrid.shared.errors import ApiError


@dataclass(frozen=True)
class BookableResourceContext:
    resource_id: UUID
    resource_type: str
    property_id: UUID
    owner_user_id: UUID
    timezone: str


async def load_bookable_resource(
    session: AsyncSession,
    resource_id: UUID,
    *,
    owner_user_id: UUID | None = None,
) -> BookableResourceContext:
    predicate = " AND p.owner_user_id=:owner_user_id" if owner_user_id is not None else ""
    params: dict[str, object] = {"resource_id": resource_id}
    if owner_user_id is not None:
        params["owner_user_id"] = owner_user_id
    result = await session.execute(
        text(
            "SELECT br.id AS resource_id, br.resource_type, br.property_id, "
            "p.owner_user_id, p.timezone FROM bookable_resources br "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE br.id=:resource_id AND p.status='active'" + predicate
        ),
        params,
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="RESOURCE_NOT_FOUND", message="Resource not found.")
    return BookableResourceContext(
        resource_id=row["resource_id"],
        resource_type=str(row["resource_type"]),
        property_id=row["property_id"],
        owner_user_id=row["owner_user_id"],
        timezone=str(row["timezone"]),
    )


async def booking_resource_context(
    session: AsyncSession,
    booking_id: UUID,
    *,
    participant_user_id: UUID | None = None,
) -> BookableResourceContext:
    predicate = ""
    params: dict[str, object] = {"booking_id": booking_id}
    if participant_user_id is not None:
        predicate = " AND (:user_id=b.traveller_user_id OR :user_id=p.owner_user_id)"
        params["user_id"] = participant_user_id
    result = await session.execute(
        text(
            "SELECT br.id AS resource_id, br.resource_type, br.property_id, "
            "p.owner_user_id, p.timezone FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE b.id=:booking_id" + predicate
        ),
        params,
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    return BookableResourceContext(
        resource_id=row["resource_id"],
        resource_type=str(row["resource_type"]),
        property_id=row["property_id"],
        owner_user_id=row["owner_user_id"],
        timezone=str(row["timezone"]),
    )
