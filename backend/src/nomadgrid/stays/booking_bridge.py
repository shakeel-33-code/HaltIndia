from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.payments.dependencies import PaymentProviderDep
from nomadgrid.payments.provider import PaymentProviderError
from nomadgrid.payments.service import apply_refund_result, provider_error
from nomadgrid.search.compatibility import (
    CompatibilityStatus,
    ParkingConstraints,
    VehicleDimensions,
    evaluate_compatibility,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/bookings", tags=["bookings"])
host_router = APIRouter(prefix="/v1/me/host/bookings", tags=["host-bookings"])
BOOKING_PAYMENT_TTL = timedelta(minutes=30)


class BookingStatus(StrEnum):
    PENDING_HOST = "pending_host"
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BookingCreate(BaseModel):
    hold_id: UUID
    vehicle_id: UUID | None = None
    guest_count: int | None = Field(default=None, ge=1, le=100)
    acknowledge_unknown_compatibility: bool = False


class BookingResponse(BaseModel):
    id: UUID
    allocation_id: UUID
    hold_id: UUID
    traveller_user_id: UUID
    vehicle_id: UUID | None
    guest_count: int | None
    inventory_unit_id: UUID
    resource_id: UUID
    resource_type: str
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    expires_at: datetime
    host_response_expires_at: datetime | None = None
    unknown_compatibility_acknowledged: bool


class ArrivalResponse(BaseModel):
    booking_id: UUID
    address_line1: str
    address_line2: str | None
    locality: str | None
    city: str
    region: str
    postal_code: str | None
    country_code: str
    latitude: float
    longitude: float
    arrival_instructions: str | None


class CancellationQuote(BaseModel):
    booking_id: UUID
    currency: str
    captured_amount_minor: int
    refund_minor: int
    refund_percent: int
    policy_version: int


class CancellationResult(BaseModel):
    booking_id: UUID
    cancellation_id: UUID
    refund_id: UUID | None
    refund_minor: int
    status: str


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


async def _expire_due(session: SessionDep) -> None:
    await session.execute(
        text(
            "UPDATE bookings b SET status='expired',updated_at=now() "
            "WHERE b.status='pending_host' AND b.host_response_expires_at<=now()"
        )
    )
    await session.execute(
        text(
            "UPDATE inventory_allocations a SET state='released' FROM bookings b "
            "WHERE b.allocation_id=a.id AND b.status='expired' AND a.state IN ('active','tentative')"
        )
    )
    await session.execute(
        text(
            "UPDATE bookings SET status='expired',updated_at=now() "
            "WHERE status='pending_payment' AND expires_at<=now()"
        )
    )
    await session.execute(
        text(
            "UPDATE inventory_allocations a SET state='released' FROM bookings b "
            "WHERE b.allocation_id=a.id AND b.status='expired' AND a.state='active'"
        )
    )


async def _booking_row(
    session: SessionDep,
    booking_id: UUID,
    *,
    traveller_user_id: UUID | None = None,
    host_user_id: UUID | None = None,
    for_update: bool = False,
) -> dict[str, Any]:
    predicates = ["b.id=:booking_id"]
    params: dict[str, object] = {"booking_id": booking_id}
    if traveller_user_id is not None:
        predicates.append("b.traveller_user_id=:traveller_user_id")
        params["traveller_user_id"] = traveller_user_id
    if host_user_id is not None:
        predicates.append("p.owner_user_id=:host_user_id")
        params["host_user_id"] = host_user_id
    lock = " FOR UPDATE OF b,a" if for_update else ""
    result = await session.execute(
        text(
            "SELECT b.id,b.allocation_id,b.hold_id,b.traveller_user_id,b.vehicle_id,b.guest_count,"
            "a.inventory_unit_id,i.resource_id,br.resource_type,a.starts_at,a.ends_at,b.status,"
            "b.expires_at,b.host_response_expires_at,b.unknown_compatibility_acknowledged "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id WHERE " + " AND ".join(predicates) + lock
        ),
        params,
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    return dict(row)


def _response(row: dict[str, Any]) -> BookingResponse:
    return BookingResponse.model_validate(row)


async def _parking_compatibility(
    session: SessionDep, user_id: UUID, vehicle_id: UUID, inventory_id: UUID
) -> CompatibilityStatus:
    result = await session.execute(
        text(
            "SELECT v.height_cm,v.width_cm,v.length_cm,v.weight_kg,l.max_height_cm,l.max_width_cm,"
            "l.max_length_cm,l.max_weight_kg,l.gate_width_cm FROM vehicles v "
            "CROSS JOIN inventory_units i JOIN parking_listings l ON l.id=i.resource_id "
            "WHERE v.id=:vehicle_id AND v.user_id=:user_id AND v.status='active' AND i.id=:inventory_id"
        ),
        {"vehicle_id": vehicle_id, "user_id": user_id, "inventory_id": inventory_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="VEHICLE_NOT_FOUND", message="Vehicle not found.")
    return evaluate_compatibility(
        VehicleDimensions(row["height_cm"], row["width_cm"], row["length_cm"], row["weight_kg"]),
        ParkingConstraints(
            row["max_height_cm"],
            row["max_width_cm"],
            row["max_length_cm"],
            row["max_weight_kg"],
            row["gate_width_cm"],
        ),
    ).status


@router.post("", response_model=BookingResponse, status_code=201, operation_id="createMyBooking")
async def create_booking(
    payload: BookingCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> BookingResponse:
    await _expire_due(session)
    existing = await session.execute(
        text("SELECT id FROM bookings WHERE traveller_user_id=:user_id AND idempotency_key=:key"),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing_id = existing.scalar_one_or_none()
    if existing_id is not None:
        row = await _booking_row(session, existing_id, traveller_user_id=current_user.id)
        if (
            row["hold_id"] != payload.hold_id
            or row["vehicle_id"] != payload.vehicle_id
            or row["guest_count"] != payload.guest_count
        ):
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was already used for a different booking request.",
            )
        return _response(row)

    hold_result = await session.execute(
        text(
            "SELECT h.id,h.allocation_id,h.inventory_unit_id,h.user_id,h.starts_at,h.ends_at,"
            "h.expires_at,h.status,i.resource_id,br.resource_type FROM inventory_holds h "
            "JOIN inventory_units i ON i.id=h.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "WHERE h.id=:hold_id AND h.user_id=:user_id FOR UPDATE OF h"
        ),
        {"hold_id": payload.hold_id, "user_id": current_user.id},
    )
    hold = hold_result.mappings().one_or_none()
    if hold is None:
        raise ApiError(status_code=404, code="HOLD_NOT_FOUND", message="Hold not found.")
    now = datetime.now(UTC)
    if hold["status"] != "active" or hold["expires_at"] <= now:
        raise ApiError(status_code=409, code="HOLD_NOT_ACTIVE", message="Hold is no longer active.")

    resource_type = str(hold["resource_type"])
    guest_count: int | None = None
    vehicle_id: UUID | None = None
    booking_mode = "instant"
    host_response_expires_at: datetime | None = None
    if resource_type == "parking":
        if payload.vehicle_id is None:
            raise ApiError(
                status_code=422,
                code="VEHICLE_REQUIRED",
                message="Parking bookings require a vehicle.",
            )
        vehicle_id = payload.vehicle_id
        compatibility = await _parking_compatibility(
            session, current_user.id, vehicle_id, hold["inventory_unit_id"]
        )
        if compatibility is CompatibilityStatus.INCOMPATIBLE:
            raise ApiError(
                status_code=409, code="VEHICLE_INCOMPATIBLE", message="Vehicle is incompatible."
            )
        if (
            compatibility is CompatibilityStatus.UNKNOWN
            and not payload.acknowledge_unknown_compatibility
        ):
            raise ApiError(
                status_code=409,
                code="COMPATIBILITY_ACK_REQUIRED",
                message="Unknown compatibility requires acknowledgement.",
            )
    elif resource_type == "stay":
        if payload.guest_count is None:
            raise ApiError(
                status_code=422,
                code="GUEST_COUNT_REQUIRED",
                message="Stay bookings require a guest count.",
            )
        guest_count = payload.guest_count
        stay_result = await session.execute(
            text(
                "SELECT d.max_guests,p.booking_mode,p.host_response_hours,p.minimum_nights,"
                "p.maximum_nights,s.id,prop.timezone FROM stay_inventory_details d "
                "JOIN inventory_units i ON i.id=d.inventory_unit_id "
                "JOIN stay_listings s ON s.id=i.resource_id JOIN stay_policies p ON p.stay_id=s.id "
                "JOIN properties prop ON prop.id=s.property_id "
                "WHERE d.inventory_unit_id=:inventory_id AND s.state='published' "
                "AND s.verification_state='approved' AND s.approved_revision=s.verification_revision"
            ),
            {"inventory_id": hold["inventory_unit_id"]},
        )
        stay = stay_result.mappings().one_or_none()
        if stay is None:
            raise ApiError(
                status_code=409, code="STAY_NOT_BOOKABLE", message="Stay is not bookable."
            )
        if guest_count > int(stay["max_guests"]):
            raise ApiError(
                status_code=409,
                code="STAY_CAPACITY_EXCEEDED",
                message="Guest count exceeds capacity.",
            )
        zone = ZoneInfo(str(stay["timezone"]))
        nights = max(
            1,
            (
                hold["ends_at"].astimezone(zone).date() - hold["starts_at"].astimezone(zone).date()
            ).days,
        )
        if nights < int(stay["minimum_nights"]) or nights > int(stay["maximum_nights"]):
            raise ApiError(
                status_code=409, code="STAY_LENGTH_INVALID", message="Stay length violates policy."
            )
        booking_mode = str(stay["booking_mode"])
        if booking_mode == "request":
            host_response_expires_at = min(
                now + timedelta(hours=int(stay["host_response_hours"])), hold["starts_at"]
            )
    else:
        raise ApiError(
            status_code=409, code="RESOURCE_NOT_BOOKABLE", message="Resource is not bookable."
        )

    booking_id = uuid4()
    status = (
        BookingStatus.PENDING_HOST if booking_mode == "request" else BookingStatus.PENDING_PAYMENT
    )
    expires_at = (
        host_response_expires_at
        if host_response_expires_at is not None
        else min(now + BOOKING_PAYMENT_TTL, hold["starts_at"])
    )
    try:
        await session.execute(
            text(
                "INSERT INTO bookings "
                "(id,allocation_id,hold_id,traveller_user_id,vehicle_id,guest_count,status,expires_at,"
                "host_response_expires_at,idempotency_key,unknown_compatibility_acknowledged) VALUES "
                "(:id,:allocation_id,:hold_id,:user_id,:vehicle_id,:guest_count,:status,:expires_at,"
                ":host_response_expires_at,:key,:ack)"
            ),
            {
                "id": booking_id,
                "allocation_id": hold["allocation_id"],
                "hold_id": payload.hold_id,
                "user_id": current_user.id,
                "vehicle_id": vehicle_id,
                "guest_count": guest_count,
                "status": status.value,
                "expires_at": expires_at,
                "host_response_expires_at": host_response_expires_at,
                "key": idempotency_key,
                "ack": payload.acknowledge_unknown_compatibility,
            },
        )
        await session.execute(
            text("UPDATE inventory_holds SET status='converted' WHERE id=:hold_id"),
            {"hold_id": payload.hold_id},
        )
        if status is BookingStatus.PENDING_HOST:
            await session.execute(
                text("UPDATE inventory_allocations SET state='tentative' WHERE id=:id"),
                {"id": hold["allocation_id"]},
            )
        if resource_type == "stay":
            await session.execute(
                text(
                    "INSERT INTO stay_booking_snapshots "
                    "(booking_id,stay_id,guest_count,check_in_from,check_in_until,check_out_by,"
                    "cancellation_policy_version,free_cancellation_hours_before,"
                    "refund_percent_after_cutoff,refund_percent_after_checkin) "
                    "SELECT :booking_id,p.stay_id,:guest_count,p.check_in_from,p.check_in_until,p.check_out_by,"
                    "p.policy_version,p.free_cancellation_hours_before,p.refund_percent_after_cutoff,"
                    "p.refund_percent_after_checkin FROM stay_policies p WHERE p.stay_id=:stay_id"
                ),
                {
                    "booking_id": booking_id,
                    "guest_count": guest_count,
                    "stay_id": hold["resource_id"],
                },
            )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="booking.created",
            target_type="booking",
            target_id=booking_id,
            metadata={"resource_type": resource_type, "status": status.value},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="BOOKING_CONFLICT",
            message="Booking could not be created because allocation state changed.",
        ) from None
    return _response(await _booking_row(session, booking_id, traveller_user_id=current_user.id))


@router.get("", response_model=list[BookingResponse], operation_id="listMyBookings")
async def list_bookings(session: SessionDep, current_user: CurrentUserDep) -> list[BookingResponse]:
    await _expire_due(session)
    await session.commit()
    result = await session.execute(
        text(
            "SELECT b.id FROM bookings b WHERE b.traveller_user_id=:user_id "
            "ORDER BY b.created_at DESC,b.id"
        ),
        {"user_id": current_user.id},
    )
    return [
        _response(await _booking_row(session, booking_id, traveller_user_id=current_user.id))
        for booking_id in result.scalars().all()
    ]


@router.get("/{booking_id}", response_model=BookingResponse, operation_id="getMyBooking")
async def get_booking(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> BookingResponse:
    await _expire_due(session)
    await session.commit()
    return _response(await _booking_row(session, booking_id, traveller_user_id=current_user.id))


@router.post("/{booking_id}/cancel", status_code=204, operation_id="cancelMyBooking")
async def cancel_booking(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    row = await _booking_row(
        session, booking_id, traveller_user_id=current_user.id, for_update=True
    )
    if row["status"] not in {"pending_host", "pending_payment"}:
        raise ApiError(
            status_code=409, code="BOOKING_NOT_CANCELLABLE", message="Booking is not cancellable."
        )
    await session.execute(
        text(
            "UPDATE bookings SET status='cancelled',cancelled_at=now(),updated_at=now() WHERE id=:id"
        ),
        {"id": booking_id},
    )
    await session.execute(
        text("UPDATE inventory_allocations SET state='released' WHERE id=:id"),
        {"id": row["allocation_id"]},
    )
    await session.commit()
    return Response(status_code=204)


@host_router.get("", response_model=list[BookingResponse], operation_id="listMyHostBookings")
async def list_host_bookings(
    session: SessionDep, current_user: CurrentUserDep
) -> list[BookingResponse]:
    _require_host(current_user)
    await _expire_due(session)
    await session.commit()
    result = await session.execute(
        text(
            "SELECT b.id FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id JOIN properties p ON p.id=br.property_id "
            "WHERE p.owner_user_id=:user_id ORDER BY b.created_at DESC,b.id"
        ),
        {"user_id": current_user.id},
    )
    return [
        _response(await _booking_row(session, booking_id, host_user_id=current_user.id))
        for booking_id in result.scalars().all()
    ]


@host_router.get("/{booking_id}", response_model=BookingResponse, operation_id="getMyHostBooking")
async def get_host_booking(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> BookingResponse:
    _require_host(current_user)
    return _response(await _booking_row(session, booking_id, host_user_id=current_user.id))


@host_router.post(
    "/{booking_id}/accept", response_model=BookingResponse, operation_id="acceptMyHostBooking"
)
async def accept_booking(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> BookingResponse:
    _require_host(current_user)
    await _expire_due(session)
    row = await _booking_row(session, booking_id, host_user_id=current_user.id, for_update=True)
    if row["resource_type"] != "stay" or row["status"] != "pending_host":
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_ACCEPTABLE",
            message="Booking is not awaiting host acceptance.",
        )
    now = datetime.now(UTC)
    expires_at = min(now + BOOKING_PAYMENT_TTL, cast(datetime, row["starts_at"]))
    try:
        await session.execute(
            text("UPDATE inventory_allocations SET state='active' WHERE id=:id"),
            {"id": row["allocation_id"]},
        )
        await session.execute(
            text(
                "UPDATE bookings SET status='pending_payment',accepted_at=now(),expires_at=:expires_at,"
                "updated_at=now() WHERE id=:id"
            ),
            {"id": booking_id, "expires_at": expires_at},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="BOOKING_ACCEPT_CONFLICT",
            message="Another active booking now occupies this inventory period.",
        ) from None
    return _response(await _booking_row(session, booking_id, host_user_id=current_user.id))


@host_router.post(
    "/{booking_id}/decline", response_model=BookingResponse, operation_id="declineMyHostBooking"
)
async def decline_booking(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> BookingResponse:
    _require_host(current_user)
    row = await _booking_row(session, booking_id, host_user_id=current_user.id, for_update=True)
    if row["resource_type"] != "stay" or row["status"] != "pending_host":
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_DECLINABLE",
            message="Booking is not awaiting host response.",
        )
    await session.execute(
        text(
            "UPDATE bookings SET status='declined',declined_at=now(),updated_at=now() WHERE id=:id"
        ),
        {"id": booking_id},
    )
    await session.execute(
        text("UPDATE inventory_allocations SET state='released' WHERE id=:id"),
        {"id": row["allocation_id"]},
    )
    await session.commit()
    return _response(await _booking_row(session, booking_id, host_user_id=current_user.id))


@router.get(
    "/{booking_id}/arrival", response_model=ArrivalResponse, operation_id="getMyStayArrival"
)
async def arrival(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> ArrivalResponse:
    result = await session.execute(
        text(
            "SELECT b.id AS booking_id,p.address_line1,p.address_line2,p.locality,p.city,p.region,"
            "p.postal_code,p.country_code,ST_Y(p.location::geometry)::float8 AS latitude,"
            "ST_X(p.location::geometry)::float8 AS longitude,s.arrival_instructions "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN stay_listings s ON s.id=i.resource_id JOIN properties p ON p.id=s.property_id "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id AND b.status='confirmed'"
        ),
        {"booking_id": booking_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="ARRIVAL_NOT_AVAILABLE",
            message="Arrival details are unavailable.",
        )
    return ArrivalResponse.model_validate(dict(row))


async def _cancellation_quote(
    session: SessionDep, booking_id: UUID, user_id: UUID
) -> CancellationQuote:
    result = await session.execute(
        text(
            "SELECT b.id,a.starts_at,sbs.cancellation_policy_version,sbs.free_cancellation_hours_before,"
            "sbs.refund_percent_after_cutoff,sbs.refund_percent_after_checkin,pt.amount_minor,pt.currency "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN stay_booking_snapshots sbs ON sbs.booking_id=b.id "
            "JOIN payment_orders po ON po.booking_id=b.id AND po.status='paid' "
            "JOIN payment_transactions pt ON pt.payment_order_id=po.id AND pt.status='captured' "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id AND b.status='confirmed'"
        ),
        {"booking_id": booking_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=409,
            code="STAY_CANCELLATION_UNAVAILABLE",
            message="Stay cannot be cancelled with refund.",
        )
    now = datetime.now(UTC)
    starts_at = cast(datetime, row["starts_at"])
    free_cutoff = starts_at - timedelta(hours=int(row["free_cancellation_hours_before"]))
    if now <= free_cutoff:
        percent = 100
    elif now < starts_at:
        percent = int(row["refund_percent_after_cutoff"])
    else:
        percent = int(row["refund_percent_after_checkin"])
    captured = int(row["amount_minor"])
    refund_minor = captured * percent // 100
    return CancellationQuote(
        booking_id=booking_id,
        currency=str(row["currency"]),
        captured_amount_minor=captured,
        refund_minor=refund_minor,
        refund_percent=percent,
        policy_version=int(row["cancellation_policy_version"]),
    )


@router.get(
    "/{booking_id}/cancellation-quote",
    response_model=CancellationQuote,
    operation_id="getMyStayCancellationQuote",
)
async def cancellation_quote(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> CancellationQuote:
    return await _cancellation_quote(session, booking_id, current_user.id)


@router.post(
    "/{booking_id}/cancel-with-refund",
    response_model=CancellationResult,
    operation_id="cancelMyStayWithRefund",
)
async def cancel_with_refund(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=10, max_length=120),
) -> CancellationResult:
    quote = await _cancellation_quote(session, booking_id, current_user.id)
    existing = await session.execute(
        text(
            "SELECT id,refund_id,quoted_refund_minor,status FROM booking_cancellations "
            "WHERE booking_id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        return CancellationResult(
            booking_id=booking_id,
            cancellation_id=existing_row["id"],
            refund_id=existing_row["refund_id"],
            refund_minor=int(existing_row["quoted_refund_minor"]),
            status=str(existing_row["status"]),
        )
    cancellation_id = uuid4()
    if quote.refund_minor == 0:
        row = await _booking_row(
            session, booking_id, traveller_user_id=current_user.id, for_update=True
        )
        await session.execute(
            text(
                "INSERT INTO booking_cancellations "
                "(id,booking_id,requested_by_user_id,quoted_refund_minor,currency,status,completed_at) "
                "VALUES (:id,:booking_id,:user_id,0,:currency,'completed',now())"
            ),
            {
                "id": cancellation_id,
                "booking_id": booking_id,
                "user_id": current_user.id,
                "currency": quote.currency,
            },
        )
        await session.execute(
            text(
                "UPDATE bookings SET status='cancelled',cancelled_at=now(),updated_at=now() WHERE id=:id"
            ),
            {"id": booking_id},
        )
        await session.execute(
            text("UPDATE inventory_allocations SET state='released' WHERE id=:id"),
            {"id": row["allocation_id"]},
        )
        await session.commit()
        return CancellationResult(
            booking_id=booking_id,
            cancellation_id=cancellation_id,
            refund_id=None,
            refund_minor=0,
            status="completed",
        )

    payment = await session.execute(
        text(
            "SELECT b.traveller_user_id,po.id AS payment_order_id,pt.id AS payment_transaction_id,"
            "pt.provider_payment_id,pt.amount_minor AS captured_amount_minor,pt.currency "
            "FROM bookings b JOIN payment_orders po ON po.booking_id=b.id AND po.status='paid' "
            "JOIN payment_transactions pt ON pt.payment_order_id=po.id AND pt.status='captured' "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id FOR UPDATE OF b,pt"
        ),
        {"booking_id": booking_id, "user_id": current_user.id},
    )
    payment_row = payment.mappings().one()
    refund_id = uuid4()
    try:
        provider_refund = await provider.create_refund(
            payment_id=str(payment_row["provider_payment_id"]),
            amount_minor=quote.refund_minor,
            idempotency_key=f"stay-cancel:{idempotency_key}",
            notes={"booking_id": str(booking_id), "reason": "stay_cancellation"},
        )
    except PaymentProviderError as exc:
        await session.rollback()
        raise provider_error(exc) from exc
    await session.execute(
        text(
            "INSERT INTO refunds "
            "(id,booking_id,payment_transaction_id,traveller_user_id,provider_refund_id,amount_minor,"
            "currency,status,idempotency_key,reason) VALUES "
            "(:id,:booking_id,:transaction_id,:user_id,:provider_refund_id,:amount,:currency,"
            ":status,:key,'stay_cancellation')"
        ),
        {
            "id": refund_id,
            "booking_id": booking_id,
            "transaction_id": payment_row["payment_transaction_id"],
            "user_id": current_user.id,
            "provider_refund_id": provider_refund.id,
            "amount": quote.refund_minor,
            "currency": quote.currency,
            "status": "pending",
            "key": f"stay-cancel:{idempotency_key}",
        },
    )
    await session.execute(
        text(
            "INSERT INTO booking_cancellations "
            "(id,booking_id,requested_by_user_id,quoted_refund_minor,currency,refund_id,status) "
            "VALUES (:id,:booking_id,:user_id,:amount,:currency,:refund_id,'refund_pending')"
        ),
        {
            "id": cancellation_id,
            "booking_id": booking_id,
            "user_id": current_user.id,
            "amount": quote.refund_minor,
            "currency": quote.currency,
            "refund_id": refund_id,
        },
    )
    refund_row = {
        "id": refund_id,
        "booking_id": booking_id,
        "payment_transaction_id": payment_row["payment_transaction_id"],
        "traveller_user_id": current_user.id,
        "amount_minor": quote.refund_minor,
        "currency": quote.currency,
        "status": "pending",
        "payment_order_id": payment_row["payment_order_id"],
        "provider_payment_id": payment_row["provider_payment_id"],
        "captured_amount_minor": payment_row["captured_amount_minor"],
    }
    processed = await apply_refund_result(
        session, refund_row=refund_row, provider_refund=provider_refund
    )
    if processed:
        booking = await _booking_row(
            session, booking_id, traveller_user_id=current_user.id, for_update=True
        )
        await session.execute(
            text(
                "UPDATE bookings SET status='cancelled',cancelled_at=now(),updated_at=now() WHERE id=:id"
            ),
            {"id": booking_id},
        )
        await session.execute(
            text("UPDATE inventory_allocations SET state='released' WHERE id=:id"),
            {"id": booking["allocation_id"]},
        )
        await session.execute(
            text(
                "UPDATE booking_cancellations SET status='completed',completed_at=now() WHERE id=:id"
            ),
            {"id": cancellation_id},
        )
    await session.commit()
    return CancellationResult(
        booking_id=booking_id,
        cancellation_id=cancellation_id,
        refund_id=refund_id,
        refund_minor=quote.refund_minor,
        status="completed" if processed else "refund_pending",
    )
