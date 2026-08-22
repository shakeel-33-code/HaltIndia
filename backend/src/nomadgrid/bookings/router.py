from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/bookings", tags=["bookings"])
host_router = APIRouter(prefix="/v1/me/host/bookings", tags=["host-bookings"])

BOOKING_PAYMENT_TTL = timedelta(minutes=30)


class BookingStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BookingCreate(BaseModel):
    hold_id: UUID
    vehicle_id: UUID
    acknowledge_unknown_compatibility: bool = False


class BookingResponse(BaseModel):
    id: UUID
    allocation_id: UUID
    hold_id: UUID
    traveller_user_id: UUID
    vehicle_id: UUID
    inventory_unit_id: UUID
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    expires_at: datetime
    unknown_compatibility_acknowledged: bool


def _booking_from_row(row: object) -> BookingResponse:
    return BookingResponse(**dict(row))  # type: ignore[arg-type]


async def _expire_due_bookings(session: SessionDep) -> None:
    due = await session.execute(
        text(
            "SELECT id, allocation_id FROM bookings "
            "WHERE status='pending_payment' AND expires_at <= now() FOR UPDATE"
        )
    )
    rows = due.mappings().all()
    if not rows:
        return
    ids = [row["id"] for row in rows]
    allocation_ids = [row["allocation_id"] for row in rows]
    await session.execute(
        text("UPDATE bookings SET status='expired', updated_at=now() WHERE id = ANY(:ids)"),
        {"ids": ids},
    )
    await session.execute(
        text("UPDATE inventory_allocations SET state='released' WHERE id = ANY(:ids)"),
        {"ids": allocation_ids},
    )


async def _load_booking_for_traveller(
    session: SessionDep, user_id: UUID, booking_id: UUID, *, for_update: bool = False
) -> dict[str, object]:
    suffix = " FOR UPDATE" if for_update else ""
    result = await session.execute(
        text(
            "SELECT b.id, b.allocation_id, b.hold_id, b.traveller_user_id, b.vehicle_id, "
            "a.inventory_unit_id, a.starts_at, a.ends_at, b.status, b.expires_at, "
            "b.unknown_compatibility_acknowledged "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id" + suffix
        ),
        {"booking_id": booking_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    return dict(row)


async def _compatibility_status(
    session: SessionDep, user_id: UUID, vehicle_id: UUID, inventory_unit_id: UUID
) -> str:
    result = await session.execute(
        text(
            "SELECT v.height_cm AS vh, v.width_cm AS vw, v.length_cm AS vl, v.weight_kg AS vk, "
            "l.max_height_cm AS mh, l.max_width_cm AS mw, l.max_length_cm AS ml, "
            "l.max_weight_kg AS mk, l.gate_width_cm AS gw "
            "FROM vehicles v CROSS JOIN inventory_units i "
            "JOIN parking_listings l ON l.id=i.listing_id "
            "WHERE v.id=:vehicle_id AND v.user_id=:user_id AND v.status='active' "
            "AND i.id=:inventory_id"
        ),
        {"vehicle_id": vehicle_id, "user_id": user_id, "inventory_id": inventory_unit_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="VEHICLE_NOT_FOUND", message="Vehicle not found.")
    pairs = [(row["vh"], row["mh"]), (row["vw"], row["mw"]), (row["vl"], row["ml"]), (row["vk"], row["mk"]), (row["vw"], row["gw"])]
    if any(actual is not None and limit is not None and actual > limit for actual, limit in pairs):
        return "incompatible"
    if any(actual is None or limit is None for actual, limit in pairs):
        return "unknown"
    return "compatible"


@router.post("", response_model=BookingResponse, status_code=201, operation_id="createMyBooking")
async def create_booking(
    payload: BookingCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> BookingResponse:
    await _expire_due_bookings(session)
    existing_result = await session.execute(
        text(
            "SELECT b.id, b.allocation_id, b.hold_id, b.traveller_user_id, b.vehicle_id, "
            "a.inventory_unit_id, a.starts_at, a.ends_at, b.status, b.expires_at, "
            "b.unknown_compatibility_acknowledged "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "WHERE b.traveller_user_id=:user_id AND b.idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if existing["hold_id"] != payload.hold_id or existing["vehicle_id"] != payload.vehicle_id:
            raise ApiError(status_code=409, code="IDEMPOTENCY_KEY_REUSED", message="Idempotency key was already used for a different booking request.")
        await session.commit()
        return _booking_from_row(existing)

    hold_result = await session.execute(
        text(
            "SELECT h.id, h.allocation_id, h.inventory_unit_id, h.user_id, h.starts_at, h.ends_at, h.expires_at, h.status "
            "FROM inventory_holds h WHERE h.id=:hold_id AND h.user_id=:user_id FOR UPDATE"
        ),
        {"hold_id": payload.hold_id, "user_id": current_user.id},
    )
    hold = hold_result.mappings().one_or_none()
    if hold is None:
        raise ApiError(status_code=404, code="HOLD_NOT_FOUND", message="Hold not found.")
    if hold["status"] != "active" or hold["expires_at"] <= datetime.now(UTC):
        if hold["status"] == "active":
            await session.execute(text("UPDATE inventory_holds SET status='expired' WHERE id=:id"), {"id": payload.hold_id})
        await session.commit()
        raise ApiError(status_code=409, code="HOLD_NOT_ACTIVE", message="Hold is no longer active.")

    compatibility = await _compatibility_status(session, current_user.id, payload.vehicle_id, hold["inventory_unit_id"])
    if compatibility == "incompatible":
        raise ApiError(status_code=409, code="VEHICLE_INCOMPATIBLE", message="Vehicle is incompatible with this parking listing.")
    if compatibility == "unknown" and not payload.acknowledge_unknown_compatibility:
        raise ApiError(status_code=409, code="COMPATIBILITY_ACK_REQUIRED", message="Vehicle compatibility is unknown and requires explicit acknowledgement.")

    booking_id = uuid4()
    expires_at = datetime.now(UTC) + BOOKING_PAYMENT_TTL
    try:
        await session.execute(
            text(
                "INSERT INTO bookings (id, allocation_id, hold_id, traveller_user_id, vehicle_id, status, expires_at, idempotency_key, unknown_compatibility_acknowledged) "
                "VALUES (:id, :allocation_id, :hold_id, :user_id, :vehicle_id, 'pending_payment', :expires_at, :key, :ack)"
            ),
            {"id": booking_id, "allocation_id": hold["allocation_id"], "hold_id": payload.hold_id, "user_id": current_user.id, "vehicle_id": payload.vehicle_id, "expires_at": expires_at, "key": idempotency_key, "ack": payload.acknowledge_unknown_compatibility},
        )
        await session.execute(text("UPDATE inventory_holds SET status='converted' WHERE id=:hold_id"), {"hold_id": payload.hold_id})
        await append_audit_record(session, actor_user_id=current_user.id, subject_user_id=current_user.id, action="booking.created", target_type="booking", target_id=booking_id, metadata={"hold_id": str(payload.hold_id)})
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(status_code=409, code="BOOKING_CONFLICT", message="Booking could not be created because the allocation changed.") from None

    return BookingResponse(id=booking_id, allocation_id=hold["allocation_id"], hold_id=payload.hold_id, traveller_user_id=current_user.id, vehicle_id=payload.vehicle_id, inventory_unit_id=hold["inventory_unit_id"], starts_at=hold["starts_at"], ends_at=hold["ends_at"], status=BookingStatus.PENDING_PAYMENT, expires_at=expires_at, unknown_compatibility_acknowledged=payload.acknowledge_unknown_compatibility)


@router.get("", response_model=list[BookingResponse], operation_id="listMyBookings")
async def list_bookings(session: SessionDep, current_user: CurrentUserDep) -> list[BookingResponse]:
    await _expire_due_bookings(session)
    await session.commit()
    result = await session.execute(
        text(
            "SELECT b.id, b.allocation_id, b.hold_id, b.traveller_user_id, b.vehicle_id, a.inventory_unit_id, a.starts_at, a.ends_at, b.status, b.expires_at, b.unknown_compatibility_acknowledged "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id WHERE b.traveller_user_id=:user_id ORDER BY b.created_at DESC, b.id"
        ),
        {"user_id": current_user.id},
    )
    return [_booking_from_row(row) for row in result.mappings().all()]


@router.get("/{booking_id}", response_model=BookingResponse, operation_id="getMyBooking")
async def get_booking(booking_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> BookingResponse:
    await _expire_due_bookings(session)
    await session.commit()
    return BookingResponse(**await _load_booking_for_traveller(session, current_user.id, booking_id))


@router.post("/{booking_id}/cancel", status_code=204, operation_id="cancelMyBooking")
async def cancel_booking(booking_id: UUID, session: SessionDep, current_user: CurrentUserDep) -> Response:
    await _expire_due_bookings(session)
    booking = await _load_booking_for_traveller(session, current_user.id, booking_id, for_update=True)
    if booking["status"] != "pending_payment":
        raise ApiError(status_code=409, code="BOOKING_NOT_CANCELLABLE", message="Booking is not cancellable in its current state.")
    await session.execute(text("UPDATE bookings SET status='cancelled', cancelled_at=now(), updated_at=now() WHERE id=:id"), {"id": booking_id})
    await session.execute(text("UPDATE inventory_allocations SET state='released' WHERE id=:id"), {"id": booking["allocation_id"]})
    await append_audit_record(session, actor_user_id=current_user.id, subject_user_id=current_user.id, action="booking.cancelled", target_type="booking", target_id=booking_id)
    await session.commit()
    return Response(status_code=204)


@host_router.get("", response_model=list[BookingResponse], operation_id="listMyHostBookings")
async def list_host_bookings(session: SessionDep, current_user: CurrentUserDep) -> list[BookingResponse]:
    await _expire_due_bookings(session)
    await session.commit()
    result = await session.execute(
        text(
            "SELECT b.id, b.allocation_id, b.hold_id, b.traveller_user_id, b.vehicle_id, a.inventory_unit_id, a.starts_at, a.ends_at, b.status, b.expires_at, b.unknown_compatibility_acknowledged "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id JOIN parking_listings l ON l.id=i.listing_id JOIN properties p ON p.id=l.property_id "
            "WHERE p.owner_user_id=:user_id ORDER BY b.created_at DESC, b.id"
        ),
        {"user_id": current_user.id},
    )
    return [_booking_from_row(row) for row in result.mappings().all()]
