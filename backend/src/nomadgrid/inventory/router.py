from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from typing import Annotated
from uuid import UUID, uuid4
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Header, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.inventory.availability import AvailabilityException, WeeklyRule, is_available
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

host_router = APIRouter(prefix="/v1/me", tags=["inventory"])
public_router = APIRouter(prefix="/v1/search/parking", tags=["parking-availability"])
hold_router = APIRouter(prefix="/v1/me/holds", tags=["holds"])

HOLD_TTL = timedelta(minutes=10)
MAX_HOLD_DURATION = timedelta(days=30)


class InventoryStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ARCHIVED = "archived"


class HoldStatus(StrEnum):
    ACTIVE = "active"
    RELEASED = "released"
    EXPIRED = "expired"
    CONVERTED = "converted"


class InventoryCreate(BaseModel):
    label: str = Field(min_length=1, max_length=80)


class InventoryResponse(BaseModel):
    id: UUID
    listing_id: UUID
    label: str
    status: InventoryStatus


class AvailabilityRuleInput(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_local: time
    end_local: time


class AvailabilityRulesReplace(BaseModel):
    rules: list[AvailabilityRuleInput] = Field(max_length=28)


class AvailabilityExceptionCreate(BaseModel):
    starts_at: datetime
    ends_at: datetime
    is_available: bool
    reason: str | None = Field(default=None, max_length=240)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone offset")
        return value


class AvailabilityExceptionResponse(AvailabilityExceptionCreate):
    id: UUID


class AvailabilityResponse(BaseModel):
    inventory_unit_id: UUID
    available: bool


class HoldCreate(BaseModel):
    inventory_unit_id: UUID
    starts_at: datetime
    ends_at: datetime

    @field_validator("starts_at", "ends_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone offset")
        return value


class HoldResponse(BaseModel):
    id: UUID
    inventory_unit_id: UUID
    starts_at: datetime
    ends_at: datetime
    expires_at: datetime
    status: HoldStatus


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


async def _owned_listing(session: SessionDep, user_id: UUID, listing_id: UUID) -> None:
    result = await session.execute(
        text(
            "SELECT 1 FROM parking_listings l JOIN properties p ON p.id=l.property_id "
            "WHERE l.id=:listing_id AND p.owner_user_id=:user_id AND l.state<>'archived'"
        ),
        {"listing_id": listing_id, "user_id": user_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="LISTING_NOT_FOUND", message="Listing not found.")


async def _owned_inventory(
    session: SessionDep, user_id: UUID, inventory_id: UUID
) -> dict[str, object]:
    result = await session.execute(
        text(
            "SELECT i.id,i.listing_id,i.resource_id,i.label,i.status,p.timezone,br.resource_type "
            "FROM inventory_units i JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE i.id=:inventory_id AND p.owner_user_id=:user_id AND i.status<>'archived'"
        ),
        {"inventory_id": inventory_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="INVENTORY_NOT_FOUND", message="Inventory not found.")
    return dict(row)


async def _public_inventory(session: SessionDep, inventory_id: UUID) -> dict[str, object]:
    result = await session.execute(
        text(
            "SELECT i.id,i.listing_id,i.resource_id,i.label,i.status,p.timezone,br.resource_type "
            "FROM inventory_units i JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "LEFT JOIN parking_listings pl ON br.resource_type='parking' AND pl.id=br.id "
            "LEFT JOIN stay_listings s ON br.resource_type='stay' AND s.id=br.id "
            "WHERE i.id=:inventory_id AND i.status='active' AND p.status='active' AND ("
            "(br.resource_type='parking' AND pl.state='published' AND pl.verification_state='approved' "
            "AND pl.approved_revision=pl.verification_revision) OR "
            "(br.resource_type='stay' AND s.state='published' AND s.verification_state='approved' "
            "AND s.approved_revision=s.verification_revision))"
        ),
        {"inventory_id": inventory_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="INVENTORY_NOT_FOUND", message="Inventory not found.")
    return dict(row)


async def _load_availability_inputs(
    session: SessionDep, inventory_id: UUID
) -> tuple[list[WeeklyRule], list[AvailabilityException]]:
    rules_result = await session.execute(
        text(
            "SELECT weekday,start_local,end_local FROM availability_rules "
            "WHERE inventory_unit_id=:inventory_id AND enabled=true"
        ),
        {"inventory_id": inventory_id},
    )
    exceptions_result = await session.execute(
        text(
            "SELECT starts_at,ends_at,is_available FROM availability_exceptions "
            "WHERE inventory_unit_id=:inventory_id"
        ),
        {"inventory_id": inventory_id},
    )
    return (
        [WeeklyRule(**dict(row)) for row in rules_result.mappings().all()],
        [AvailabilityException(**dict(row)) for row in exceptions_result.mappings().all()],
    )


async def _is_inventory_available(
    session: SessionDep,
    inventory: dict[str, object],
    starts_at: datetime,
    ends_at: datetime,
) -> bool:
    rules, exceptions = await _load_availability_inputs(session, UUID(str(inventory["id"])))
    try:
        schedule_open = is_available(
            starts_at, ends_at, str(inventory["timezone"]), rules, exceptions
        )
    except ZoneInfoNotFoundError:
        raise ApiError(
            status_code=500,
            code="PROPERTY_TIMEZONE_INVALID",
            message="Property timezone configuration is invalid.",
        ) from None
    if not schedule_open:
        return False

    await session.execute(
        text(
            "UPDATE inventory_holds SET status='expired' WHERE inventory_unit_id=:inventory_id "
            "AND status='active' AND expires_at<=now()"
        ),
        {"inventory_id": inventory["id"]},
    )
    await session.execute(
        text(
            "UPDATE bookings SET status='expired',updated_at=now() WHERE "
            "(status='pending_payment' AND expires_at<=now()) OR "
            "(status='pending_host' AND host_response_expires_at<=now())"
        )
    )
    await session.execute(
        text(
            "UPDATE inventory_allocations a SET state='released' FROM bookings b "
            "WHERE b.allocation_id=a.id AND b.status='expired' AND a.state IN ('active','tentative')"
        )
    )
    conflict = await session.execute(
        text(
            "SELECT 1 FROM inventory_allocations WHERE inventory_unit_id=:inventory_id "
            "AND state='active' AND occupied_period && tstzrange(:starts_at,:ends_at,'[)') LIMIT 1"
        ),
        {"inventory_id": inventory["id"], "starts_at": starts_at, "ends_at": ends_at},
    )
    return conflict.scalar_one_or_none() is None


def _validate_period(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise ApiError(
            status_code=422,
            code="AVAILABILITY_PERIOD_INVALID",
            message="End time must be after start time.",
        )
    if ends_at - starts_at > MAX_HOLD_DURATION:
        raise ApiError(
            status_code=422,
            code="AVAILABILITY_PERIOD_TOO_LONG",
            message="Requested period exceeds the maximum supported duration.",
        )


@host_router.post(
    "/listings/{listing_id}/inventory",
    response_model=InventoryResponse,
    status_code=201,
    operation_id="createMyInventoryUnit",
)
async def create_inventory(
    listing_id: UUID,
    payload: InventoryCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> InventoryResponse:
    _require_host(current_user)
    await _owned_listing(session, current_user.id, listing_id)
    inventory_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO inventory_units (id,listing_id,resource_id,label,status) "
            "VALUES (:id,:listing_id,:listing_id,:label,'active')"
        ),
        {"id": inventory_id, "listing_id": listing_id, "label": payload.label},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="inventory.created",
        target_type="inventory_unit",
        target_id=inventory_id,
    )
    await session.commit()
    return InventoryResponse(
        id=inventory_id,
        listing_id=listing_id,
        label=payload.label,
        status=InventoryStatus.ACTIVE,
    )


@host_router.get(
    "/listings/{listing_id}/inventory",
    response_model=list[InventoryResponse],
    operation_id="listMyInventoryUnits",
)
async def list_inventory(
    listing_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[InventoryResponse]:
    _require_host(current_user)
    await _owned_listing(session, current_user.id, listing_id)
    result = await session.execute(
        text(
            "SELECT id,listing_id,label,status FROM inventory_units "
            "WHERE resource_id=:listing_id AND status<>'archived' ORDER BY created_at,id"
        ),
        {"listing_id": listing_id},
    )
    return [InventoryResponse.model_validate(dict(row)) for row in result.mappings().all()]


@host_router.put(
    "/inventory/{inventory_id}/availability",
    status_code=204,
    operation_id="replaceMyInventoryAvailability",
)
async def replace_availability(
    inventory_id: UUID,
    payload: AvailabilityRulesReplace,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    await _owned_inventory(session, current_user.id, inventory_id)
    await session.execute(
        text("DELETE FROM availability_rules WHERE inventory_unit_id=:inventory_id"),
        {"inventory_id": inventory_id},
    )
    for rule in payload.rules:
        await session.execute(
            text(
                "INSERT INTO availability_rules "
                "(id,inventory_unit_id,weekday,start_local,end_local,enabled) "
                "VALUES (:id,:inventory_id,:weekday,:start_local,:end_local,true)"
            ),
            {"id": uuid4(), "inventory_id": inventory_id, **rule.model_dump()},
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="inventory.availability_replaced",
        target_type="inventory_unit",
        target_id=inventory_id,
        metadata={"rule_count": str(len(payload.rules))},
    )
    await session.commit()
    return Response(status_code=204)


@host_router.post(
    "/inventory/{inventory_id}/exceptions",
    response_model=AvailabilityExceptionResponse,
    status_code=201,
    operation_id="createMyAvailabilityException",
)
async def create_exception(
    inventory_id: UUID,
    payload: AvailabilityExceptionCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> AvailabilityExceptionResponse:
    _require_host(current_user)
    await _owned_inventory(session, current_user.id, inventory_id)
    _validate_period(payload.starts_at, payload.ends_at)
    exception_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO availability_exceptions "
            "(id,inventory_unit_id,starts_at,ends_at,is_available,reason) "
            "VALUES (:id,:inventory_id,:starts_at,:ends_at,:is_available,:reason)"
        ),
        {"id": exception_id, "inventory_id": inventory_id, **payload.model_dump()},
    )
    await session.commit()
    return AvailabilityExceptionResponse(id=exception_id, **payload.model_dump())


@host_router.delete(
    "/inventory/{inventory_id}/exceptions/{exception_id}",
    status_code=204,
    operation_id="deleteMyAvailabilityException",
)
async def delete_exception(
    inventory_id: UUID,
    exception_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    await _owned_inventory(session, current_user.id, inventory_id)
    result = await session.execute(
        text(
            "DELETE FROM availability_exceptions WHERE id=:exception_id "
            "AND inventory_unit_id=:inventory_id RETURNING id"
        ),
        {"exception_id": exception_id, "inventory_id": inventory_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404,
            code="AVAILABILITY_EXCEPTION_NOT_FOUND",
            message="Availability exception not found.",
        )
    await session.commit()
    return Response(status_code=204)


@public_router.get(
    "/{listing_id}/availability",
    response_model=list[AvailabilityResponse],
    operation_id="getPublicParkingAvailability",
)
async def get_public_availability(
    listing_id: UUID,
    session: SessionDep,
    starts_at: Annotated[datetime, Query()],
    ends_at: Annotated[datetime, Query()],
) -> list[AvailabilityResponse]:
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise ApiError(
            status_code=422,
            code="AVAILABILITY_TIMEZONE_REQUIRED",
            message="Availability timestamps must include a timezone offset.",
        )
    _validate_period(starts_at, ends_at)
    result = await session.execute(
        text(
            "SELECT i.id,i.listing_id,i.resource_id,i.label,i.status,p.timezone,'parking' AS resource_type "
            "FROM inventory_units i JOIN parking_listings l ON l.id=i.resource_id "
            "JOIN properties p ON p.id=l.property_id WHERE l.id=:listing_id AND i.status='active' "
            "AND p.status='active' AND l.state='published' AND l.verification_state='approved' "
            "AND l.approved_revision=l.verification_revision ORDER BY i.id"
        ),
        {"listing_id": listing_id},
    )
    inventories = [dict(row) for row in result.mappings().all()]
    return [
        AvailabilityResponse(
            inventory_unit_id=UUID(str(inventory["id"])),
            available=await _is_inventory_available(session, inventory, starts_at, ends_at),
        )
        for inventory in inventories
    ]


@hold_router.post("", response_model=HoldResponse, status_code=201, operation_id="createMyHold")
async def create_hold(
    payload: HoldCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> HoldResponse:
    _validate_period(payload.starts_at, payload.ends_at)
    if payload.starts_at <= datetime.now(UTC):
        raise ApiError(
            status_code=422, code="HOLD_START_IN_PAST", message="Hold start must be future."
        )

    existing_result = await session.execute(
        text(
            "SELECT id,inventory_unit_id,starts_at,ends_at,expires_at,status FROM inventory_holds "
            "WHERE user_id=:user_id AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if (
            existing["inventory_unit_id"] != payload.inventory_unit_id
            or existing["starts_at"] != payload.starts_at
            or existing["ends_at"] != payload.ends_at
        ):
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was already used for a different hold.",
            )
        return HoldResponse.model_validate(dict(existing))

    inventory = await _public_inventory(session, payload.inventory_unit_id)
    if not await _is_inventory_available(session, inventory, payload.starts_at, payload.ends_at):
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="INVENTORY_UNAVAILABLE",
            message="Inventory is unavailable for the requested period.",
        )

    hold_id = uuid4()
    expires_at = datetime.now(UTC) + HOLD_TTL
    try:
        await session.execute(
            text(
                "INSERT INTO inventory_holds "
                "(id,inventory_unit_id,user_id,starts_at,ends_at,expires_at,status,idempotency_key) "
                "VALUES (:id,:inventory_id,:user_id,:starts_at,:ends_at,:expires_at,'active',:key)"
            ),
            {
                "id": hold_id,
                "inventory_id": payload.inventory_unit_id,
                "user_id": current_user.id,
                "starts_at": payload.starts_at,
                "ends_at": payload.ends_at,
                "expires_at": expires_at,
                "key": idempotency_key,
            },
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="hold.created",
            target_type="inventory_hold",
            target_id=hold_id,
            metadata={"resource_type": str(inventory["resource_type"])},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="INVENTORY_HOLD_CONFLICT",
            message="Another active allocation overlaps the requested period.",
        ) from None
    return HoldResponse(
        id=hold_id,
        inventory_unit_id=payload.inventory_unit_id,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        expires_at=expires_at,
        status=HoldStatus.ACTIVE,
    )


@hold_router.get("/{hold_id}", response_model=HoldResponse, operation_id="getMyHold")
async def get_hold(
    hold_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> HoldResponse:
    await session.execute(
        text(
            "UPDATE inventory_holds SET status='expired' WHERE id=:hold_id AND user_id=:user_id "
            "AND status='active' AND expires_at<=now()"
        ),
        {"hold_id": hold_id, "user_id": current_user.id},
    )
    await session.commit()
    result = await session.execute(
        text(
            "SELECT id,inventory_unit_id,starts_at,ends_at,expires_at,status FROM inventory_holds "
            "WHERE id=:hold_id AND user_id=:user_id"
        ),
        {"hold_id": hold_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="HOLD_NOT_FOUND", message="Hold not found.")
    return HoldResponse.model_validate(dict(row))


@hold_router.delete("/{hold_id}", status_code=204, operation_id="releaseMyHold")
async def release_hold(
    hold_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    result = await session.execute(
        text(
            "UPDATE inventory_holds SET status='released' WHERE id=:hold_id "
            "AND user_id=:user_id AND status='active' RETURNING id"
        ),
        {"hold_id": hold_id, "user_id": current_user.id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="HOLD_NOT_FOUND", message="Active hold not found.")
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="hold.released",
        target_type="inventory_hold",
        target_id=hold_id,
    )
    await session.commit()
    return Response(status_code=204)
