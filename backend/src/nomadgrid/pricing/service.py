from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import text

from nomadgrid.identity.dependencies import SessionDep
from nomadgrid.shared.errors import ApiError


class BillingUnit(StrEnum):
    FLAT = "flat"
    HOUR = "hour"
    DAY = "day"


@dataclass(frozen=True)
class BookingPriceSnapshotData:
    booking_id: UUID
    listing_id: UUID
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
    else:
        calculated = (seconds + 86_399) // 86_400
    return max(calculated, minimum_units)


async def get_or_create_booking_price_snapshot(
    session: SessionDep, *, booking_id: UUID, traveller_user_id: UUID
) -> BookingPriceSnapshotData:
    existing = await session.execute(
        text(
            "SELECT booking_id, listing_id, currency, billing_unit, unit_price_minor, "
            "billable_units, subtotal_minor, total_minor FROM booking_price_snapshots "
            "WHERE booking_id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    row = existing.mappings().one_or_none()
    if row is not None:
        return BookingPriceSnapshotData(
            booking_id=row["booking_id"],
            listing_id=row["listing_id"],
            currency=row["currency"],
            billing_unit=BillingUnit(row["billing_unit"]),
            unit_price_minor=row["unit_price_minor"],
            billable_units=row["billable_units"],
            subtotal_minor=row["subtotal_minor"],
            total_minor=row["total_minor"],
        )

    result = await session.execute(
        text(
            "SELECT b.id AS booking_id, b.status, a.starts_at, a.ends_at, "
            "l.id AS listing_id, p.currency, p.billing_unit, p.unit_price_minor, "
            "p.minimum_units FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN parking_listings l ON l.id=i.listing_id "
            "JOIN parking_listing_pricing p ON p.listing_id=l.id AND p.status='active' "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id"
        ),
        {"booking_id": booking_id, "user_id": traveller_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=409,
            code="BOOKING_PRICING_UNAVAILABLE",
            message="Booking has no active server-side listing price.",
        )
    if row["status"] != "pending_payment":
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_PAYABLE",
            message="Booking is not payable in its current state.",
        )

    billing_unit = BillingUnit(row["billing_unit"])
    units = calculate_billable_units(
        starts_at=row["starts_at"],
        ends_at=row["ends_at"],
        billing_unit=billing_unit,
        minimum_units=row["minimum_units"],
    )
    subtotal = row["unit_price_minor"] * units
    await session.execute(
        text(
            "INSERT INTO booking_price_snapshots "
            "(booking_id, listing_id, currency, billing_unit, unit_price_minor, billable_units, "
            "subtotal_minor, total_minor) VALUES "
            "(:booking_id, :listing_id, :currency, :billing_unit, :unit_price_minor, "
            ":billable_units, :subtotal_minor, :total_minor)"
        ),
        {
            "booking_id": booking_id,
            "listing_id": row["listing_id"],
            "currency": row["currency"],
            "billing_unit": billing_unit.value,
            "unit_price_minor": row["unit_price_minor"],
            "billable_units": units,
            "subtotal_minor": subtotal,
            "total_minor": subtotal,
        },
    )
    return BookingPriceSnapshotData(
        booking_id=booking_id,
        listing_id=row["listing_id"],
        currency=row["currency"],
        billing_unit=billing_unit,
        unit_price_minor=row["unit_price_minor"],
        billable_units=units,
        subtotal_minor=subtotal,
        total_minor=subtotal,
    )
