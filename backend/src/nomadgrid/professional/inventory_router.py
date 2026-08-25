from __future__ import annotations

from datetime import datetime, time
from uuid import UUID, uuid4

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.professional.router import _assert_org_inventory, _organization_access
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/professional", tags=["professional-host-inventory"])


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


def _validate_period(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise ApiError(
            status_code=422,
            code="AVAILABILITY_PERIOD_INVALID",
            message="End time must be after start time.",
        )


@router.put(
    "/organizations/{organization_id}/inventory/{inventory_id}/availability",
    status_code=204,
    operation_id="replaceMyHostOrganizationInventoryAvailability",
)
async def replace_availability(
    organization_id: UUID,
    inventory_id: UUID,
    payload: AvailabilityRulesReplace,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _organization_access(session, organization_id, current_user.id, "inventory")
    await _assert_org_inventory(session, organization_id, inventory_id)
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
        action="professional.inventory_availability_replaced",
        target_type="inventory_unit",
        target_id=inventory_id,
        metadata={"organization_id": str(organization_id), "rule_count": str(len(payload.rules))},
    )
    await session.commit()
    return Response(status_code=204)


@router.post(
    "/organizations/{organization_id}/inventory/{inventory_id}/exceptions",
    response_model=AvailabilityExceptionResponse,
    status_code=201,
    operation_id="createMyHostOrganizationInventoryException",
)
async def create_exception(
    organization_id: UUID,
    inventory_id: UUID,
    payload: AvailabilityExceptionCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> AvailabilityExceptionResponse:
    await _organization_access(session, organization_id, current_user.id, "inventory")
    await _assert_org_inventory(session, organization_id, inventory_id)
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
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="professional.inventory_exception_created",
        target_type="availability_exception",
        target_id=exception_id,
        metadata={"organization_id": str(organization_id), "inventory_unit_id": str(inventory_id)},
    )
    await session.commit()
    return AvailabilityExceptionResponse(id=exception_id, **payload.model_dump())


@router.delete(
    "/organizations/{organization_id}/inventory/{inventory_id}/exceptions/{exception_id}",
    status_code=204,
    operation_id="deleteMyHostOrganizationInventoryException",
)
async def delete_exception(
    organization_id: UUID,
    inventory_id: UUID,
    exception_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _organization_access(session, organization_id, current_user.id, "inventory")
    await _assert_org_inventory(session, organization_id, inventory_id)
    result = await session.execute(
        text(
            "DELETE FROM availability_exceptions WHERE id=:exception_id "
            "AND inventory_unit_id=:inventory_id AND external_calendar_event_id IS NULL RETURNING id"
        ),
        {"exception_id": exception_id, "inventory_id": inventory_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404,
            code="AVAILABILITY_EXCEPTION_NOT_FOUND",
            message="Manual availability exception not found.",
        )
    await session.commit()
    return Response(status_code=204)
