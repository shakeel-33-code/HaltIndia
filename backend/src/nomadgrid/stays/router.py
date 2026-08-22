from __future__ import annotations

import base64
import json
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Annotated, Any, cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.inventory.availability import AvailabilityException, WeeklyRule, is_available
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.bookable_resources import load_bookable_resource
from nomadgrid.shared.errors import ApiError
from nomadgrid.stays.quality import QualityFacts, StayQualityTier, quality_failures

host_router = APIRouter(prefix="/v1/me", tags=["stays"])
public_router = APIRouter(prefix="/v1/search/stays", tags=["stay-search"])
admin_router = APIRouter(prefix="/v1/admin/stays", tags=["admin-stays"])

_MAX_RADIUS_KM = 100.0
_MAX_PAGE_SIZE = 100


class StayType(StrEnum):
    PRIVATE_ROOM = "private_room"
    ENTIRE_HOME = "entire_home"
    HOMESTAY = "homestay"
    REMOTE_HOUSEHOLD = "remote_household"
    HOTEL_ROOM = "hotel_room"
    LODGE_ROOM = "lodge_room"


class StayState(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    PAUSED = "paused"
    ARCHIVED = "archived"


class BookingMode(StrEnum):
    INSTANT = "instant"
    REQUEST = "request"


class StayCreate(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=4000)
    stay_type: StayType
    quality_tier: StayQualityTier
    arrival_instructions: str | None = Field(default=None, max_length=2000)


class StayUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=4000)
    stay_type: StayType | None = None
    quality_tier: StayQualityTier | None = None
    arrival_instructions: str | None = Field(default=None, max_length=2000)


class StayResponse(BaseModel):
    id: UUID
    property_id: UUID
    title: str
    description: str | None
    stay_type: StayType
    quality_tier: StayQualityTier
    state: StayState
    verification_state: str
    verification_revision: int
    approved_revision: int | None
    business_verification_state: str


class StayQualityUpdate(BaseModel):
    secure_access: bool
    sleeping_area_clean: bool
    sanitation_usable: bool
    room_privacy: str = Field(pattern=r"^(private|shared|entire_place)$")
    bathroom_privacy: str = Field(pattern=r"^(private|shared|none)$")
    climate_comfort: str = Field(
        default="not_disclosed",
        pattern=r"^(fan|air_conditioning|heating|natural|not_disclosed)$",
    )
    local_support_available: bool = False
    limitations: str | None = Field(default=None, max_length=2000)


class StayPolicyUpdate(BaseModel):
    check_in_from: time
    check_in_until: time | None = None
    check_out_by: time
    minimum_nights: int = Field(default=1, ge=1, le=365)
    maximum_nights: int = Field(default=30, ge=1, le=365)
    booking_mode: BookingMode = BookingMode.INSTANT
    host_response_hours: int = Field(default=24, ge=1, le=72)
    free_cancellation_hours_before: int = Field(default=24, ge=0, le=8760)
    refund_percent_after_cutoff: int = Field(default=50, ge=0, le=100)
    refund_percent_after_checkin: int = Field(default=0, ge=0, le=100)


class StayPricingUpdate(BaseModel):
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    nightly_rate_minor: int = Field(ge=1, le=100_000_000)
    status: str = Field(default="active", pattern=r"^(active|inactive)$")


class BedInput(BaseModel):
    bed_type: str = Field(pattern=r"^(single|double|queen|king|bunk|sofa_bed|floor_mattress)$")
    quantity: int = Field(ge=1, le=50)


class StayInventoryCreate(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    max_guests: int = Field(ge=1, le=100)
    room_privacy: str = Field(pattern=r"^(private|shared|entire_place)$")
    bathroom_access: str = Field(pattern=r"^(private|shared|none)$")
    bedroom_count: int = Field(default=1, ge=0, le=50)
    beds: list[BedInput] = Field(default_factory=list, max_length=10)


class StayInventoryResponse(BaseModel):
    id: UUID
    stay_id: UUID
    label: str
    status: str
    max_guests: int
    room_privacy: str
    bathroom_access: str
    bedroom_count: int
    beds: list[BedInput]


class StayCalendarBlock(BaseModel):
    starts_on: date
    ends_on: date
    available: bool = False
    reason: str | None = Field(default=None, max_length=240)

    @field_validator("ends_on")
    @classmethod
    def _end_not_before_start(cls, value: date, info: Any) -> date:
        starts = info.data.get("starts_on")
        if starts is not None and value < starts:
            raise ValueError("ends_on must be on or after starts_on")
        return value


class StayPublicItem(BaseModel):
    stay_id: UUID
    title: str
    stay_type: StayType
    quality_tier: StayQualityTier
    city: str
    region: str
    country_code: str
    latitude: float
    longitude: float
    distance_m: float | None = None
    room_privacy: str
    bathroom_privacy: str
    climate_comfort: str
    booking_mode: BookingMode
    minimum_nights: int
    maximum_nights: int
    currency: str
    nightly_rate_minor: int
    free_cancellation_hours_before: int
    refund_percent_after_cutoff: int
    refund_percent_after_checkin: int


class StaySearchPage(BaseModel):
    items: list[StayPublicItem]
    next_cursor: str | None = None


class StayAvailabilityItem(BaseModel):
    inventory_unit_id: UUID
    max_guests: int
    available: bool


class VerificationDecision(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)
    business_verified: bool = False


class StayReviewQueueItem(BaseModel):
    stay_id: UUID
    title: str
    quality_tier: StayQualityTier
    listing_revision: int
    case_id: UUID
    created_at: datetime


class QualityFollowupDecision(BaseModel):
    state: str = Field(pattern=r"^(passed|remediation_required|resolved)$")
    reason: str | None = Field(default=None, max_length=1000)


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


def _require_reviewer(current_user: CurrentUserDep) -> None:
    if not ({UserRole.MODERATOR, UserRole.ADMIN} & set(current_user.roles)):
        raise ApiError(
            status_code=403,
            code="ADMIN_REVIEW_REQUIRED",
            message="Reviewer role required.",
        )


async def _owned_property(session: SessionDep, user_id: UUID, property_id: UUID) -> None:
    result = await session.execute(
        text("SELECT 1 FROM properties WHERE id=:id AND owner_user_id=:uid AND status='active'"),
        {"id": property_id, "uid": user_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="PROPERTY_NOT_FOUND", message="Property not found.")


async def _load_stay(
    session: SessionDep, stay_id: UUID, user_id: UUID | None = None
) -> StayResponse:
    predicate = " AND p.owner_user_id=:user_id" if user_id is not None else ""
    params: dict[str, object] = {"stay_id": stay_id}
    if user_id is not None:
        params["user_id"] = user_id
    result = await session.execute(
        text(
            "SELECT s.id,s.property_id,s.title,s.description,s.stay_type,s.quality_tier,s.state,"
            "s.verification_state,s.verification_revision,s.approved_revision,"
            "s.business_verification_state FROM stay_listings s "
            "JOIN properties p ON p.id=s.property_id WHERE s.id=:stay_id "
            "AND s.state<>'archived'" + predicate
        ),
        params,
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="STAY_NOT_FOUND", message="Stay not found.")
    return StayResponse.model_validate(dict(row))


@host_router.post(
    "/properties/{property_id}/stays",
    response_model=StayResponse,
    status_code=201,
    operation_id="createMyStay",
)
async def create_stay(
    property_id: UUID,
    payload: StayCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> StayResponse:
    _require_host(current_user)
    await _owned_property(session, current_user.id, property_id)
    stay_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO bookable_resources (id,resource_type,property_id) "
            "VALUES (:id,'stay',:property_id)"
        ),
        {"id": stay_id, "property_id": property_id},
    )
    business_state = (
        "pending" if payload.quality_tier is StayQualityTier.MANAGED else "not_required"
    )
    await session.execute(
        text(
            "INSERT INTO stay_listings "
            "(id,property_id,title,description,stay_type,quality_tier,business_verification_state,"
            "arrival_instructions) VALUES "
            "(:id,:property_id,:title,:description,:stay_type,:quality_tier,:business_state,"
            ":arrival_instructions)"
        ),
        {
            "id": stay_id,
            "property_id": property_id,
            "business_state": business_state,
            **payload.model_dump(),
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="stay.created",
        target_type="stay_listing",
        target_id=stay_id,
    )
    await session.commit()
    return await _load_stay(session, stay_id, current_user.id)


@host_router.get("/stays", response_model=list[StayResponse], operation_id="listMyStays")
async def list_stays(session: SessionDep, current_user: CurrentUserDep) -> list[StayResponse]:
    _require_host(current_user)
    result = await session.execute(
        text(
            "SELECT s.id,s.property_id,s.title,s.description,s.stay_type,s.quality_tier,s.state,"
            "s.verification_state,s.verification_revision,s.approved_revision,"
            "s.business_verification_state FROM stay_listings s JOIN properties p ON p.id=s.property_id "
            "WHERE p.owner_user_id=:user_id AND s.state<>'archived' ORDER BY s.created_at,s.id"
        ),
        {"user_id": current_user.id},
    )
    return [StayResponse.model_validate(dict(row)) for row in result.mappings().all()]


@host_router.get("/stays/{stay_id}", response_model=StayResponse, operation_id="getMyStay")
async def get_stay(
    stay_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> StayResponse:
    _require_host(current_user)
    return await _load_stay(session, stay_id, current_user.id)


@host_router.patch("/stays/{stay_id}", response_model=StayResponse, operation_id="updateMyStay")
async def update_stay(
    stay_id: UUID,
    payload: StayUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> StayResponse:
    _require_host(current_user)
    stay = await _load_stay(session, stay_id, current_user.id)
    if stay.state not in {StayState.DRAFT, StayState.REJECTED, StayState.PAUSED}:
        raise ApiError(status_code=409, code="STAY_NOT_EDITABLE", message="Stay is not editable.")
    values = payload.model_dump(exclude_unset=True)
    if values:
        if payload.quality_tier is StayQualityTier.MANAGED:
            values["business_verification_state"] = "pending"
        assignments = ",".join(f"{name}=:{name}" for name in values)
        await session.execute(
            text(f"UPDATE stay_listings SET {assignments},updated_at=now() WHERE id=:id"),
            {"id": stay_id, **values},
        )
        await session.execute(
            text("SELECT nomadgrid_invalidate_stay_verification(:stay_id)"), {"stay_id": stay_id}
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="stay.updated",
            target_type="stay_listing",
            target_id=stay_id,
            metadata={"fields": ",".join(sorted(values))},
        )
        await session.commit()
    return await _load_stay(session, stay_id, current_user.id)


@host_router.put("/stays/{stay_id}/quality", status_code=204, operation_id="putMyStayQuality")
async def put_quality(
    stay_id: UUID,
    payload: StayQualityUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    await _load_stay(session, stay_id, current_user.id)
    await session.execute(
        text(
            "INSERT INTO stay_quality_profiles "
            "(stay_id,secure_access,sleeping_area_clean,sanitation_usable,room_privacy,"
            "bathroom_privacy,climate_comfort,local_support_available,limitations) VALUES "
            "(:stay_id,:secure_access,:sleeping_area_clean,:sanitation_usable,:room_privacy,"
            ":bathroom_privacy,:climate_comfort,:local_support_available,:limitations) "
            "ON CONFLICT (stay_id) DO UPDATE SET secure_access=EXCLUDED.secure_access,"
            "sleeping_area_clean=EXCLUDED.sleeping_area_clean,sanitation_usable=EXCLUDED.sanitation_usable,"
            "room_privacy=EXCLUDED.room_privacy,bathroom_privacy=EXCLUDED.bathroom_privacy,"
            "climate_comfort=EXCLUDED.climate_comfort,local_support_available=EXCLUDED.local_support_available,"
            "limitations=EXCLUDED.limitations,updated_at=now()"
        ),
        {"stay_id": stay_id, **payload.model_dump()},
    )
    await session.execute(
        text("SELECT nomadgrid_invalidate_stay_verification(:stay_id)"), {"stay_id": stay_id}
    )
    await session.commit()
    return Response(status_code=204)


@host_router.put("/stays/{stay_id}/policies", status_code=204, operation_id="putMyStayPolicies")
async def put_policies(
    stay_id: UUID,
    payload: StayPolicyUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    await _load_stay(session, stay_id, current_user.id)
    if payload.maximum_nights < payload.minimum_nights:
        raise ApiError(
            status_code=422,
            code="STAY_POLICY_INVALID",
            message="Maximum nights must be at least minimum nights.",
        )
    await session.execute(
        text(
            "INSERT INTO stay_policies "
            "(stay_id,check_in_from,check_in_until,check_out_by,minimum_nights,maximum_nights,"
            "booking_mode,host_response_hours,free_cancellation_hours_before,"
            "refund_percent_after_cutoff,refund_percent_after_checkin) VALUES "
            "(:stay_id,:check_in_from,:check_in_until,:check_out_by,:minimum_nights,:maximum_nights,"
            ":booking_mode,:host_response_hours,:free_cancellation_hours_before,"
            ":refund_percent_after_cutoff,:refund_percent_after_checkin) "
            "ON CONFLICT (stay_id) DO UPDATE SET check_in_from=EXCLUDED.check_in_from,"
            "check_in_until=EXCLUDED.check_in_until,check_out_by=EXCLUDED.check_out_by,"
            "minimum_nights=EXCLUDED.minimum_nights,maximum_nights=EXCLUDED.maximum_nights,"
            "booking_mode=EXCLUDED.booking_mode,host_response_hours=EXCLUDED.host_response_hours,"
            "free_cancellation_hours_before=EXCLUDED.free_cancellation_hours_before,"
            "refund_percent_after_cutoff=EXCLUDED.refund_percent_after_cutoff,"
            "refund_percent_after_checkin=EXCLUDED.refund_percent_after_checkin,"
            "policy_version=stay_policies.policy_version+1,updated_at=now()"
        ),
        {"stay_id": stay_id, **payload.model_dump()},
    )
    await session.commit()
    return Response(status_code=204)


@host_router.put("/stays/{stay_id}/pricing", status_code=204, operation_id="putMyStayPricing")
async def put_pricing(
    stay_id: UUID,
    payload: StayPricingUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    await _load_stay(session, stay_id, current_user.id)
    await session.execute(
        text(
            "INSERT INTO stay_listing_pricing (stay_id,currency,nightly_rate_minor,status) "
            "VALUES (:stay_id,:currency,:nightly_rate_minor,:status) "
            "ON CONFLICT (stay_id) DO UPDATE SET currency=EXCLUDED.currency,"
            "nightly_rate_minor=EXCLUDED.nightly_rate_minor,status=EXCLUDED.status,updated_at=now()"
        ),
        {"stay_id": stay_id, **payload.model_dump()},
    )
    await session.commit()
    return Response(status_code=204)


@host_router.post(
    "/stays/{stay_id}/inventory",
    response_model=StayInventoryResponse,
    status_code=201,
    operation_id="createMyStayInventoryUnit",
)
async def create_inventory(
    stay_id: UUID,
    payload: StayInventoryCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> StayInventoryResponse:
    _require_host(current_user)
    context = await load_bookable_resource(session, stay_id, owner_user_id=current_user.id)
    if context.resource_type != "stay":
        raise ApiError(status_code=404, code="STAY_NOT_FOUND", message="Stay not found.")
    inventory_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO inventory_units (id,listing_id,resource_id,label,status) "
            "VALUES (:id,NULL,:stay_id,:label,'active')"
        ),
        {"id": inventory_id, "stay_id": stay_id, "label": payload.label},
    )
    await session.execute(
        text(
            "INSERT INTO stay_inventory_details "
            "(inventory_unit_id,max_guests,room_privacy,bathroom_access,bedroom_count) "
            "VALUES (:id,:max_guests,:room_privacy,:bathroom_access,:bedroom_count)"
        ),
        {"id": inventory_id, **payload.model_dump(exclude={"label", "beds"})},
    )
    for bed in payload.beds:
        await session.execute(
            text(
                "INSERT INTO stay_inventory_beds (id,inventory_unit_id,bed_type,quantity) "
                "VALUES (:id,:inventory_id,:bed_type,:quantity)"
            ),
            {"id": uuid4(), "inventory_id": inventory_id, **bed.model_dump()},
        )
    for weekday in range(7):
        await session.execute(
            text(
                "INSERT INTO availability_rules "
                "(id,inventory_unit_id,weekday,start_local,end_local,enabled) "
                "VALUES (:id,:inventory_id,:weekday,'00:00','00:00',true)"
            ),
            {"id": uuid4(), "inventory_id": inventory_id, "weekday": weekday},
        )
    await session.commit()
    return StayInventoryResponse(
        id=inventory_id,
        stay_id=stay_id,
        label=payload.label,
        status="active",
        max_guests=payload.max_guests,
        room_privacy=payload.room_privacy,
        bathroom_access=payload.bathroom_access,
        bedroom_count=payload.bedroom_count,
        beds=payload.beds,
    )


@host_router.get(
    "/stays/{stay_id}/inventory",
    response_model=list[StayInventoryResponse],
    operation_id="listMyStayInventoryUnits",
)
async def list_inventory(
    stay_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> list[StayInventoryResponse]:
    _require_host(current_user)
    await load_bookable_resource(session, stay_id, owner_user_id=current_user.id)
    result = await session.execute(
        text(
            "SELECT i.id,i.label,i.status,d.max_guests,d.room_privacy,d.bathroom_access,d.bedroom_count "
            "FROM inventory_units i JOIN stay_inventory_details d ON d.inventory_unit_id=i.id "
            "WHERE i.resource_id=:stay_id AND i.status<>'archived' ORDER BY i.created_at,i.id"
        ),
        {"stay_id": stay_id},
    )
    items: list[StayInventoryResponse] = []
    for row in result.mappings().all():
        beds_result = await session.execute(
            text(
                "SELECT bed_type,quantity FROM stay_inventory_beds "
                "WHERE inventory_unit_id=:id ORDER BY bed_type"
            ),
            {"id": row["id"]},
        )
        items.append(
            StayInventoryResponse(
                id=row["id"],
                stay_id=stay_id,
                label=str(row["label"]),
                status=str(row["status"]),
                max_guests=int(row["max_guests"]),
                room_privacy=str(row["room_privacy"]),
                bathroom_access=str(row["bathroom_access"]),
                bedroom_count=int(row["bedroom_count"]),
                beds=[BedInput.model_validate(dict(bed)) for bed in beds_result.mappings().all()],
            )
        )
    return items


@host_router.put(
    "/stay-inventory/{inventory_id}/calendar",
    status_code=204,
    operation_id="putMyStayInventoryCalendarBlock",
)
async def put_calendar_block(
    inventory_id: UUID,
    payload: StayCalendarBlock,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    result = await session.execute(
        text(
            "SELECT p.timezone FROM inventory_units i "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE i.id=:inventory_id AND br.resource_type='stay' AND p.owner_user_id=:user_id"
        ),
        {"inventory_id": inventory_id, "user_id": current_user.id},
    )
    timezone_name = result.scalar_one_or_none()
    if timezone_name is None:
        raise ApiError(status_code=404, code="INVENTORY_NOT_FOUND", message="Inventory not found.")
    try:
        zone = ZoneInfo(str(timezone_name))
    except ZoneInfoNotFoundError:
        raise ApiError(
            status_code=500, code="PROPERTY_TIMEZONE_INVALID", message="Invalid timezone."
        ) from None
    starts_at = datetime.combine(payload.starts_on, time.min, tzinfo=zone)
    ends_at = datetime.combine(payload.ends_on + timedelta(days=1), time.min, tzinfo=zone)
    await session.execute(
        text(
            "INSERT INTO availability_exceptions "
            "(id,inventory_unit_id,starts_at,ends_at,is_available,reason) "
            "VALUES (:id,:inventory_id,:starts_at,:ends_at,:is_available,:reason)"
        ),
        {
            "id": uuid4(),
            "inventory_id": inventory_id,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "is_available": payload.available,
            "reason": payload.reason,
        },
    )
    await session.commit()
    return Response(status_code=204)


async def _quality_facts(session: SessionDep, stay_id: UUID) -> QualityFacts | None:
    result = await session.execute(
        text(
            "SELECT q.secure_access,q.sleeping_area_clean,q.sanitation_usable,q.room_privacy,"
            "q.bathroom_privacy,q.climate_comfort,q.local_support_available,q.limitations,"
            "s.business_verification_state,s.arrival_instructions FROM stay_listings s "
            "LEFT JOIN stay_quality_profiles q ON q.stay_id=s.id WHERE s.id=:stay_id"
        ),
        {"stay_id": stay_id},
    )
    row = result.mappings().one_or_none()
    if row is None or row["secure_access"] is None:
        return None
    return QualityFacts(
        secure_access=bool(row["secure_access"]),
        sleeping_area_clean=bool(row["sleeping_area_clean"]),
        sanitation_usable=bool(row["sanitation_usable"]),
        room_privacy=str(row["room_privacy"]),
        bathroom_privacy=str(row["bathroom_privacy"]),
        climate_comfort=str(row["climate_comfort"]),
        local_support_available=bool(row["local_support_available"]),
        limitations=cast(str | None, row["limitations"]),
        business_verification_state=str(row["business_verification_state"]),
        arrival_instructions=cast(str | None, row["arrival_instructions"]),
    )


@host_router.post(
    "/stays/{stay_id}/submit", response_model=StayResponse, operation_id="submitMyStay"
)
async def submit_stay(
    stay_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> StayResponse:
    _require_host(current_user)
    stay = await _load_stay(session, stay_id, current_user.id)
    if stay.state not in {StayState.DRAFT, StayState.REJECTED, StayState.PAUSED}:
        raise ApiError(status_code=409, code="STAY_STATE_CONFLICT", message="Invalid stay state.")
    facts = await _quality_facts(session, stay_id)
    if facts is None:
        raise ApiError(
            status_code=409, code="STAY_QUALITY_REQUIRED", message="Quality disclosure required."
        )
    failures = quality_failures(stay.quality_tier, facts)
    if failures:
        raise ApiError(
            status_code=409,
            code="STAY_QUALITY_REQUIREMENTS_NOT_MET",
            message="Stay quality requirements are not met: " + ", ".join(failures),
        )
    completeness = await session.execute(
        text(
            "SELECT EXISTS(SELECT 1 FROM stay_policies WHERE stay_id=:id) AND "
            "EXISTS(SELECT 1 FROM stay_listing_pricing WHERE stay_id=:id AND status='active') AND "
            "EXISTS(SELECT 1 FROM inventory_units WHERE resource_id=:id AND status='active')"
        ),
        {"id": stay_id},
    )
    if not bool(completeness.scalar_one()):
        raise ApiError(
            status_code=409,
            code="STAY_CONFIGURATION_INCOMPLETE",
            message="Policies, active pricing and inventory are required before submission.",
        )
    await session.execute(
        text(
            "UPDATE stay_verification_cases SET state='superseded' WHERE stay_id=:id AND state='pending'"
        ),
        {"id": stay_id},
    )
    case_id = uuid4()
    await session.execute(
        text(
            "UPDATE stay_listings SET state='submitted',verification_state='pending',updated_at=now() "
            "WHERE id=:id"
        ),
        {"id": stay_id},
    )
    await session.execute(
        text(
            "INSERT INTO stay_verification_cases (id,stay_id,listing_revision) "
            "VALUES (:case_id,:stay_id,:revision)"
        ),
        {"case_id": case_id, "stay_id": stay_id, "revision": stay.verification_revision},
    )
    await session.commit()
    return await _load_stay(session, stay_id, current_user.id)


@host_router.post(
    "/stays/{stay_id}/publish", response_model=StayResponse, operation_id="publishMyStay"
)
async def publish_stay(
    stay_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> StayResponse:
    _require_host(current_user)
    stay = await _load_stay(session, stay_id, current_user.id)
    if stay.state not in {StayState.APPROVED, StayState.PAUSED}:
        raise ApiError(
            status_code=409, code="STAY_STATE_CONFLICT", message="Stay cannot be published."
        )
    if (
        stay.verification_state != "approved"
        or stay.approved_revision != stay.verification_revision
    ):
        raise ApiError(
            status_code=409,
            code="STAY_REVERIFICATION_REQUIRED",
            message="Stay must be approved for its current revision.",
        )
    await session.execute(
        text("UPDATE stay_listings SET state='published',updated_at=now() WHERE id=:id"),
        {"id": stay_id},
    )
    await session.commit()
    return await _load_stay(session, stay_id, current_user.id)


@host_router.post("/stays/{stay_id}/pause", response_model=StayResponse, operation_id="pauseMyStay")
async def pause_stay(
    stay_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> StayResponse:
    _require_host(current_user)
    stay = await _load_stay(session, stay_id, current_user.id)
    if stay.state is not StayState.PUBLISHED:
        raise ApiError(
            status_code=409, code="STAY_STATE_CONFLICT", message="Stay is not published."
        )
    await session.execute(
        text("UPDATE stay_listings SET state='paused' WHERE id=:id"), {"id": stay_id}
    )
    await session.commit()
    return await _load_stay(session, stay_id, current_user.id)


def _encode_cursor(distance: float, stay_id: UUID) -> str:
    raw = json.dumps({"d": distance, "i": str(stay_id)}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str | None) -> tuple[float, UUID] | None:
    if cursor is None:
        return None
    try:
        padding = "=" * (-len(cursor) % 4)
        value = json.loads(base64.urlsafe_b64decode(cursor + padding))
        return float(value["d"]), UUID(str(value["i"]))
    except (KeyError, TypeError, ValueError, UnicodeDecodeError):
        raise ApiError(
            status_code=400, code="SEARCH_CURSOR_INVALID", message="Search cursor is invalid."
        ) from None


def _public_coordinate_precision(stay_type: str) -> int:
    return 2 if stay_type in {"private_room", "homestay", "remote_household", "entire_home"} else 3


def _public_item(row: dict[str, Any]) -> StayPublicItem:
    precision = _public_coordinate_precision(str(row["stay_type"]))
    row["latitude"] = round(float(row["latitude"]), precision)
    row["longitude"] = round(float(row["longitude"]), precision)
    return StayPublicItem.model_validate(row)


_PUBLIC_SELECT = """
    SELECT s.id AS stay_id,s.title,s.stay_type,s.quality_tier,p.city,p.region,p.country_code,
           ST_Y(p.location::geometry)::float8 AS latitude,
           ST_X(p.location::geometry)::float8 AS longitude,
           {distance_expr} AS distance_m,
           q.room_privacy,q.bathroom_privacy,q.climate_comfort,
           pol.booking_mode,pol.minimum_nights,pol.maximum_nights,
           pr.currency,pr.nightly_rate_minor,pol.free_cancellation_hours_before,
           pol.refund_percent_after_cutoff,pol.refund_percent_after_checkin
      FROM stay_listings s
      JOIN properties p ON p.id=s.property_id
      JOIN stay_quality_profiles q ON q.stay_id=s.id
      JOIN stay_policies pol ON pol.stay_id=s.id
      JOIN stay_listing_pricing pr ON pr.stay_id=s.id AND pr.status='active'
     WHERE s.state='published' AND s.verification_state='approved'
       AND s.approved_revision=s.verification_revision AND p.status='active'
"""


@public_router.get("/nearby", response_model=StaySearchPage, operation_id="searchStaysNearby")
async def search_stays_nearby(
    session: SessionDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lon: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=_MAX_RADIUS_KM)] = 25.0,
    limit: Annotated[int, Query(ge=1, le=_MAX_PAGE_SIZE)] = 20,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    quality_tier: StayQualityTier | None = None,
    stay_type: StayType | None = None,
) -> StaySearchPage:
    decoded = _decode_cursor(cursor)
    distance_expr = (
        "ROUND(ST_Distance(p.location,ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography)"
        "::numeric,3)::float8"
    )
    params: dict[str, object] = {
        "lat": lat,
        "lon": lon,
        "radius_m": radius_km * 1000,
        "row_limit": limit + 1,
    }
    filters = [
        "AND ST_DWithin(p.location,ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography,:radius_m)"
    ]
    if quality_tier is not None:
        filters.append("AND s.quality_tier=:quality_tier")
        params["quality_tier"] = quality_tier.value
    if stay_type is not None:
        filters.append("AND s.stay_type=:stay_type")
        params["stay_type"] = stay_type.value
    if decoded is not None:
        filters.append(
            f"AND ({distance_expr}>:cursor_distance OR "
            f"({distance_expr}=:cursor_distance AND s.id>:cursor_id))"
        )
        params["cursor_distance"] = decoded[0]
        params["cursor_id"] = decoded[1]
    query = _PUBLIC_SELECT.format(distance_expr=distance_expr) + " ".join(filters)
    query += " ORDER BY distance_m,s.id LIMIT :row_limit"
    result = await session.execute(text(query), params)
    rows = [dict(row) for row in result.mappings().all()]
    visible = rows[:limit]
    next_cursor = None
    if len(rows) > limit and visible:
        next_cursor = _encode_cursor(
            float(visible[-1]["distance_m"]), UUID(str(visible[-1]["stay_id"]))
        )
    return StaySearchPage(items=[_public_item(row) for row in visible], next_cursor=next_cursor)


@public_router.get("/{stay_id}", response_model=StayPublicItem, operation_id="getPublicStay")
async def get_public_stay(stay_id: UUID, session: SessionDep) -> StayPublicItem:
    query = _PUBLIC_SELECT.format(distance_expr="NULL::float8") + " AND s.id=:stay_id"
    result = await session.execute(text(query), {"stay_id": stay_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="STAY_NOT_FOUND", message="Stay not found.")
    return _public_item(dict(row))


async def _availability_inputs(
    session: SessionDep, inventory_id: UUID
) -> tuple[list[WeeklyRule], list[AvailabilityException]]:
    rules = await session.execute(
        text(
            "SELECT weekday,start_local,end_local FROM availability_rules "
            "WHERE inventory_unit_id=:id AND enabled=true"
        ),
        {"id": inventory_id},
    )
    exceptions = await session.execute(
        text(
            "SELECT starts_at,ends_at,is_available FROM availability_exceptions "
            "WHERE inventory_unit_id=:id"
        ),
        {"id": inventory_id},
    )
    return (
        [WeeklyRule(**dict(row)) for row in rules.mappings().all()],
        [AvailabilityException(**dict(row)) for row in exceptions.mappings().all()],
    )


@public_router.get(
    "/{stay_id}/availability",
    response_model=list[StayAvailabilityItem],
    operation_id="getPublicStayAvailability",
)
async def get_public_stay_availability(
    stay_id: UUID,
    session: SessionDep,
    starts_at: Annotated[datetime, Query()],
    ends_at: Annotated[datetime, Query()],
    guests: Annotated[int, Query(ge=1, le=100)] = 1,
) -> list[StayAvailabilityItem]:
    if starts_at.tzinfo is None or ends_at.tzinfo is None or ends_at <= starts_at:
        raise ApiError(
            status_code=422,
            code="AVAILABILITY_PERIOD_INVALID",
            message="Valid timezone-aware stay dates are required.",
        )
    result = await session.execute(
        text(
            "SELECT i.id,d.max_guests,p.timezone FROM inventory_units i "
            "JOIN stay_inventory_details d ON d.inventory_unit_id=i.id "
            "JOIN stay_listings s ON s.id=i.resource_id JOIN properties p ON p.id=s.property_id "
            "WHERE s.id=:stay_id AND i.status='active' AND d.max_guests>=:guests "
            "AND s.state='published' AND s.verification_state='approved' "
            "AND s.approved_revision=s.verification_revision"
        ),
        {"stay_id": stay_id, "guests": guests},
    )
    items: list[StayAvailabilityItem] = []
    for row in result.mappings().all():
        rules, exceptions = await _availability_inputs(session, row["id"])
        try:
            schedule = is_available(starts_at, ends_at, str(row["timezone"]), rules, exceptions)
        except ZoneInfoNotFoundError:
            schedule = False
        conflict = await session.execute(
            text(
                "SELECT 1 FROM inventory_allocations WHERE inventory_unit_id=:id AND state='active' "
                "AND occupied_period && tstzrange(:starts,:ends,'[)') LIMIT 1"
            ),
            {"id": row["id"], "starts": starts_at, "ends": ends_at},
        )
        items.append(
            StayAvailabilityItem(
                inventory_unit_id=row["id"],
                max_guests=int(row["max_guests"]),
                available=schedule and conflict.scalar_one_or_none() is None,
            )
        )
    return items


@admin_router.get(
    "/review-queue", response_model=list[StayReviewQueueItem], operation_id="listStayReviewQueue"
)
async def review_queue(
    session: SessionDep, current_user: CurrentUserDep
) -> list[StayReviewQueueItem]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT c.stay_id,s.title,s.quality_tier,c.listing_revision,c.id AS case_id,c.created_at "
            "FROM stay_verification_cases c JOIN stay_listings s ON s.id=c.stay_id "
            "WHERE c.state='pending' ORDER BY c.created_at,c.id"
        )
    )
    return [StayReviewQueueItem.model_validate(dict(row)) for row in result.mappings().all()]


async def _review_stay(
    stay_id: UUID,
    approved: bool,
    payload: VerificationDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT c.id,c.listing_revision,s.verification_revision,s.quality_tier "
            "FROM stay_verification_cases c JOIN stay_listings s ON s.id=c.stay_id "
            "WHERE c.stay_id=:stay_id AND c.state='pending' ORDER BY c.created_at DESC LIMIT 1 FOR UPDATE OF c,s"
        ),
        {"stay_id": stay_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404, code="STAY_REVIEW_NOT_FOUND", message="Review case not found."
        )
    if row["listing_revision"] != row["verification_revision"]:
        await session.execute(
            text("UPDATE stay_verification_cases SET state='superseded' WHERE id=:id"),
            {"id": row["id"]},
        )
        await session.commit()
        raise ApiError(
            status_code=409,
            code="VERIFICATION_CASE_SUPERSEDED",
            message="Stay changed after this review case was created.",
        )
    facts = await _quality_facts(session, stay_id)
    if (
        facts is not None
        and approved
        and row["quality_tier"] == "managed"
        and payload.business_verified
    ):
        facts = QualityFacts(
            secure_access=facts.secure_access,
            sleeping_area_clean=facts.sleeping_area_clean,
            sanitation_usable=facts.sanitation_usable,
            room_privacy=facts.room_privacy,
            bathroom_privacy=facts.bathroom_privacy,
            climate_comfort=facts.climate_comfort,
            local_support_available=facts.local_support_available,
            limitations=facts.limitations,
            business_verification_state="verified",
            arrival_instructions=facts.arrival_instructions,
        )
    failures = (
        [] if facts is None else quality_failures(StayQualityTier(str(row["quality_tier"])), facts)
    )
    if approved and (facts is None or failures):
        raise ApiError(
            status_code=409,
            code="STAY_QUALITY_REQUIREMENTS_NOT_MET",
            message="Stay does not satisfy the selected quality tier.",
        )
    state = "approved" if approved else "rejected"
    listing_state = "approved" if approved else "rejected"
    verification_state = "approved" if approved else "rejected"
    await session.execute(
        text(
            "UPDATE stay_verification_cases SET state=:state,reviewer_user_id=:reviewer,"
            "reason=:reason,reviewed_at=now() WHERE id=:id"
        ),
        {"state": state, "reviewer": current_user.id, "reason": payload.reason, "id": row["id"]},
    )
    business_update = ""
    if approved and row["quality_tier"] == "managed" and payload.business_verified:
        business_update = ",business_verification_state='verified',business_verified_at=now(),business_verified_by_user_id=:reviewer"
    await session.execute(
        text(
            "UPDATE stay_listings SET state=:listing_state,verification_state=:verification_state,"
            "approved_revision=:approved_revision,updated_at=now()"
            + business_update
            + " WHERE id=:stay_id"
        ),
        {
            "listing_state": listing_state,
            "verification_state": verification_state,
            "approved_revision": row["verification_revision"] if approved else None,
            "reviewer": current_user.id,
            "stay_id": stay_id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action=f"stay.verification_{state}",
        target_type="stay_listing",
        target_id=stay_id,
    )
    await session.commit()
    return Response(status_code=204)


@admin_router.post("/{stay_id}/approve", status_code=204, operation_id="approveStay")
async def approve_stay(
    stay_id: UUID,
    payload: VerificationDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    return await _review_stay(stay_id, True, payload, session, current_user)


@admin_router.post("/{stay_id}/reject", status_code=204, operation_id="rejectStay")
async def reject_stay(
    stay_id: UUID,
    payload: VerificationDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    return await _review_stay(stay_id, False, payload, session, current_user)


@admin_router.get("/quality-followups", operation_id="listStayQualityFollowups")
async def list_quality_followups(
    session: SessionDep, current_user: CurrentUserDep
) -> list[dict[str, Any]]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT id,stay_id,first_review_id,state,reason,created_at,resolved_at "
            "FROM stay_quality_followups WHERE state<>'resolved' ORDER BY created_at,id"
        )
    )
    return [dict(row) for row in result.mappings().all()]


@admin_router.post(
    "/quality-followups/{followup_id}/decision",
    status_code=204,
    operation_id="decideStayQualityFollowup",
)
async def decide_quality_followup(
    followup_id: UUID,
    payload: QualityFollowupDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "UPDATE stay_quality_followups SET state=:state,reason=:reason,reviewer_user_id=:reviewer,"
            "resolved_at=CASE WHEN :state='resolved' THEN now() ELSE resolved_at END "
            "WHERE id=:id RETURNING stay_id"
        ),
        {
            "state": payload.state,
            "reason": payload.reason,
            "reviewer": current_user.id,
            "id": followup_id,
        },
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404, code="QUALITY_FOLLOWUP_NOT_FOUND", message="Follow-up not found."
        )
    await session.commit()
    return Response(status_code=204)
