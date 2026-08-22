from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text

from nomadgrid.identity.dependencies import SessionDep
from nomadgrid.shared.errors import ApiError


class BillingUnit(StrEnum):
    FLAT = "flat"
    HOUR = "hour"
    DAY = "day"
    NIGHT = "night"


@dataclass(frozen=True)
class BookingPriceSnapshotData:
    booking_id: UUID
    resource_id: UUID
    resource_type: str
    listing_id: UUID | None
    currency: str
    billing_unit: BillingUnit
    unit_price_minor: int
    billable_units: int
    subtotal_minor: int
    total_minor: int


def calculate_billable_units(
    *, starts_at: datetime, ends_at: datetime, billing_unit: BillingUnit, minimum_units: int
) -> int:
    seconds = int((ends_at - starts_at).total_seconds())
    if seconds <= 0:
        raise ValueError("Booking duration must be positive")
    if billing_unit is BillingUnit.FLAT:
        calculated = 1
    elif billing_unit is BillingUnit.HOUR:
        calculated = (seconds + 3599) // 3600
    elif billing_unit is BillingUnit.DAY:
        calculated = (seconds + 86_399) // 86_400
    else:
        raise ValueError("Night billing requires a property-local timezone")
    return max(calculated, minimum_units)


def calculate_stay_nights(*, starts_at: datetime, ends_at: datetime, timezone_name: str) -> int:
    if ends_at <= starts_at:
        raise ValueError("Booking duration must be positive")
    timezone = ZoneInfo(timezone_name)
    local_start = starts_at.astimezone(timezone)
    local_end = ends_at.astimezone(timezone)
    nights = (local_end.date() - local_start.date()).days
    return max(1, nights)


def _snapshot(row: Mapping[str, object]) -> BookingPriceSnapshotData:
    resource_id = row.get("resource_id") or row.get("listing_id")
    if not isinstance(resource_id, UUID):
        raise ValueError("Booking price snapshot is missing a resource identifier")
    listing_value = row.get("listing_id")
    listing_id = cast(UUID, listing_value) if listing_value is not None else None
    resource_type = row.get("resource_type") or "parking"
    return BookingPriceSnapshotData(
        booking_id=cast(UUID, row["booking_id"]),
        resource_id=resource_id,
        resource_type=str(resource_type),
        listing_id=listing_id,
        currency=str(row["currency"]),
        billing_unit=BillingUnit(str(row["billing_unit"])),
        unit_price_minor=int(cast(int, row["unit_price_minor"])),
        billable_units=int(cast(int, row["billable_units"])),
        subtotal_minor=int(cast(int, row["subtotal_minor"])),
        total_minor=int(cast(int, row["total_minor"])),
    )


async def get_or_create_booking_price_snapshot(
    session: SessionDep, *, booking_id: UUID, traveller_user_id: UUID
) -> BookingPriceSnapshotData:
    existing = await session.execute(
        text(
            "SELECT booking_id,listing_id,resource_id,resource_type,currency,billing_unit,"
            "unit_price_minor,billable_units,subtotal_minor,total_minor FROM booking_price_snapshots "
            "WHERE booking_id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        return _snapshot(existing_row)

    resource_result = await session.execute(
        text(
            "SELECT b.id AS booking_id,b.status,a.starts_at,a.ends_at,i.resource_id,"
            "br.resource_type,p.timezone FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id"
        ),
        {"booking_id": booking_id, "user_id": traveller_user_id},
    )
    resource = resource_result.mappings().one_or_none()
    if resource is None:
        raise ApiError(
            status_code=409,
            code="BOOKING_PRICING_UNAVAILABLE",
            message="Booking has no bookable resource.",
        )
    if resource["status"] != "pending_payment":
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_PAYABLE",
            message="Booking is not payable in its current state.",
        )

    resource_id = resource["resource_id"]
    resource_type = str(resource["resource_type"])
    listing_id: UUID | None = None
    if resource_type == "parking":
        price_result = await session.execute(
            text(
                "SELECT currency,billing_unit,unit_price_minor,minimum_units "
                "FROM parking_listing_pricing WHERE listing_id=:resource_id AND status='active'"
            ),
            {"resource_id": resource_id},
        )
        price = price_result.mappings().one_or_none()
        if price is None:
            raise ApiError(
                status_code=409,
                code="BOOKING_PRICING_UNAVAILABLE",
                message="Booking has no active server-side listing price.",
            )
        billing_unit = BillingUnit(str(price["billing_unit"]))
        units = calculate_billable_units(
            starts_at=resource["starts_at"],
            ends_at=resource["ends_at"],
            billing_unit=billing_unit,
            minimum_units=int(price["minimum_units"]),
        )
        unit_price = int(price["unit_price_minor"])
        currency = str(price["currency"])
        listing_id = resource_id
    elif resource_type == "stay":
        price_result = await session.execute(
            text(
                "SELECT currency,nightly_rate_minor FROM stay_listing_pricing "
                "WHERE stay_id=:resource_id AND status='active'"
            ),
            {"resource_id": resource_id},
        )
        price = price_result.mappings().one_or_none()
        if price is None:
            raise ApiError(
                status_code=409,
                code="BOOKING_PRICING_UNAVAILABLE",
                message="Stay has no active server-side price.",
            )
        billing_unit = BillingUnit.NIGHT
        units = calculate_stay_nights(
            starts_at=resource["starts_at"],
            ends_at=resource["ends_at"],
            timezone_name=str(resource["timezone"]),
        )
        unit_price = int(price["nightly_rate_minor"])
        currency = str(price["currency"])
    else:
        raise ApiError(
            status_code=409,
            code="BOOKING_PRICING_UNAVAILABLE",
            message="Resource type has no pricing policy.",
        )

    subtotal = unit_price * units
    await session.execute(
        text(
            "INSERT INTO booking_price_snapshots "
            "(booking_id,listing_id,resource_id,resource_type,currency,billing_unit,unit_price_minor,"
            "billable_units,subtotal_minor,total_minor) VALUES "
            "(:booking_id,:listing_id,:resource_id,:resource_type,:currency,:billing_unit,"
            ":unit_price_minor,:billable_units,:subtotal_minor,:total_minor)"
        ),
        {
            "booking_id": booking_id,
            "listing_id": listing_id,
            "resource_id": resource_id,
            "resource_type": resource_type,
            "currency": currency,
            "billing_unit": billing_unit.value,
            "unit_price_minor": unit_price,
            "billable_units": units,
            "subtotal_minor": subtotal,
            "total_minor": subtotal,
        },
    )
    return BookingPriceSnapshotData(
        booking_id=booking_id,
        resource_id=resource_id,
        resource_type=resource_type,
        listing_id=listing_id,
        currency=currency,
        billing_unit=billing_unit,
        unit_price_minor=unit_price,
        billable_units=units,
        subtotal_minor=subtotal,
        total_minor=subtotal,
    )
