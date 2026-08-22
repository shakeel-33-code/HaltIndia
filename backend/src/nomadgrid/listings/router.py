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

router = APIRouter(prefix="/v1/me", tags=["listings"])
admin_router = APIRouter(prefix="/v1/admin/listings", tags=["admin-listings"])

_LISTING_SELECT = (
    "SELECT l.id, l.property_id, l.title, l.description, l.parking_type, l.state, "
    "l.verification_state, l.verification_revision, l.approved_revision, "
    "l.max_height_cm, l.max_width_cm, l.max_length_cm, "
    "l.max_weight_kg, l.gate_width_cm, l.covered, l.paved, l.lighting, l.cctv, "
    "l.ev_charging, l.access_24h, l.access_instructions FROM parking_listings l "
)


class ParkingType(StrEnum):
    DRIVEWAY = "driveway"
    GARAGE = "garage"
    COVERED = "covered"
    OPEN_LOT = "open_lot"
    OTHER = "other"


class ListingState(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    PAUSED = "paused"
    ARCHIVED = "archived"


class ParkingListingCreate(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=2000)
    parking_type: ParkingType
    max_height_cm: int | None = Field(default=None, ge=50, le=1000)
    max_width_cm: int | None = Field(default=None, ge=50, le=1000)
    max_length_cm: int | None = Field(default=None, ge=100, le=5000)
    max_weight_kg: int | None = Field(default=None, ge=20, le=100000)
    gate_width_cm: int | None = Field(default=None, ge=50, le=1500)
    covered: bool = False
    paved: bool = False
    lighting: bool = False
    cctv: bool = False
    ev_charging: bool = False
    access_24h: bool = False
    access_instructions: str | None = Field(default=None, max_length=1000)


class ParkingListingUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, max_length=2000)
    max_height_cm: int | None = Field(default=None, ge=50, le=1000)
    max_width_cm: int | None = Field(default=None, ge=50, le=1000)
    max_length_cm: int | None = Field(default=None, ge=100, le=5000)
    max_weight_kg: int | None = Field(default=None, ge=20, le=100000)
    gate_width_cm: int | None = Field(default=None, ge=50, le=1500)
    covered: bool | None = None
    paved: bool | None = None
    lighting: bool | None = None
    cctv: bool | None = None
    ev_charging: bool | None = None
    access_24h: bool | None = None
    access_instructions: str | None = Field(default=None, max_length=1000)


class ParkingListingResponse(BaseModel):
    id: UUID
    property_id: UUID
    title: str
    description: str | None
    parking_type: ParkingType
    state: ListingState
    verification_state: str
    verification_revision: int
    approved_revision: int | None
    max_height_cm: int | None
    max_width_cm: int | None
    max_length_cm: int | None
    max_weight_kg: int | None
    gate_width_cm: int | None
    covered: bool
    paved: bool
    lighting: bool
    cctv: bool
    ev_charging: bool
    access_24h: bool
    access_instructions: str | None


class MediaCreate(BaseModel):
    mime_type: str = Field(pattern=r"^image/(jpeg|png|webp)$", max_length=80)
    size_bytes: int = Field(gt=0, le=15_000_000)
    purpose: str = Field(default="listing_photo", max_length=40)
    sort_order: int = Field(default=0, ge=0, le=100)


class MediaResponse(BaseModel):
    id: UUID
    storage_key: str
    mime_type: str
    size_bytes: int
    purpose: str
    sort_order: int
    state: str


class ReviewDecision(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


def _require_reviewer(current_user: CurrentUserDep) -> None:
    allowed = {UserRole.MODERATOR, UserRole.ADMIN}
    if not current_user.roles.intersection(allowed):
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


async def _load_listing(
    session: SessionDep, user_id: UUID, listing_id: UUID
) -> ParkingListingResponse:
    query = _LISTING_SELECT + (
        "JOIN properties p ON p.id=l.property_id "
        "WHERE l.id=:id AND p.owner_user_id=:uid AND l.state <> 'archived'"
    )
    result = await session.execute(text(query), {"id": listing_id, "uid": user_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="LISTING_NOT_FOUND", message="Listing not found.")
    return ParkingListingResponse(**dict(row))


@router.post(
    "/properties/{property_id}/listings",
    response_model=ParkingListingResponse,
    status_code=201,
    operation_id="createMyParkingListing",
)
async def create_listing(
    property_id: UUID,
    payload: ParkingListingCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ParkingListingResponse:
    _require_host(current_user)
    await _owned_property(session, current_user.id, property_id)
    listing_id = uuid4()
    insert_sql = (
        "INSERT INTO parking_listings ("
        "id, property_id, title, description, parking_type, state, verification_state, "
        "max_height_cm, max_width_cm, max_length_cm, max_weight_kg, gate_width_cm, "
        "covered, paved, lighting, cctv, ev_charging, access_24h, access_instructions"
        ") VALUES ("
        ":id, :property_id, :title, :description, :parking_type, 'draft', 'unverified', "
        ":max_height_cm, :max_width_cm, :max_length_cm, :max_weight_kg, :gate_width_cm, "
        ":covered, :paved, :lighting, :cctv, :ev_charging, :access_24h, :access_instructions)"
    )
    await session.execute(
        text(insert_sql),
        {"id": listing_id, "property_id": property_id, **payload.model_dump()},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="listing.created",
        target_type="parking_listing",
        target_id=listing_id,
    )
    await session.commit()
    return await _load_listing(session, current_user.id, listing_id)


@router.get(
    "/listings",
    response_model=list[ParkingListingResponse],
    operation_id="listMyParkingListings",
)
async def list_listings(
    session: SessionDep, current_user: CurrentUserDep
) -> list[ParkingListingResponse]:
    _require_host(current_user)
    query = _LISTING_SELECT + (
        "JOIN properties p ON p.id=l.property_id "
        "WHERE p.owner_user_id=:uid AND l.state <> 'archived' "
        "ORDER BY l.created_at, l.id"
    )
    result = await session.execute(text(query), {"uid": current_user.id})
    return [ParkingListingResponse(**dict(row)) for row in result.mappings().all()]


@router.get(
    "/listings/{listing_id}",
    response_model=ParkingListingResponse,
    operation_id="getMyParkingListing",
)
async def get_listing(
    listing_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> ParkingListingResponse:
    _require_host(current_user)
    return await _load_listing(session, current_user.id, listing_id)


@router.patch(
    "/listings/{listing_id}",
    response_model=ParkingListingResponse,
    operation_id="updateMyParkingListing",
)
async def update_listing(
    listing_id: UUID,
    payload: ParkingListingUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ParkingListingResponse:
    _require_host(current_user)
    listing = await _load_listing(session, current_user.id, listing_id)
    editable_states = {ListingState.DRAFT, ListingState.REJECTED, ListingState.PAUSED}
    if listing.state not in editable_states:
        raise ApiError(
            status_code=409,
            code="LISTING_NOT_EDITABLE",
            message="Listing is not editable in its current state.",
        )
    values = payload.model_dump(exclude_unset=True)
    if values:
        assignments = ", ".join(f"{field}=:{field}" for field in values)
        await session.execute(
            text(f"UPDATE parking_listings SET {assignments}, updated_at=now() WHERE id=:id"),
            {**values, "id": listing_id},
        )
        await session.execute(
            text("SELECT nomadgrid_invalidate_listing_verification(:listing_id)"),
            {"listing_id": listing_id},
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="listing.updated",
            target_type="parking_listing",
            target_id=listing_id,
            metadata={"fields": ",".join(sorted(values))},
        )
        await session.commit()
    return await _load_listing(session, current_user.id, listing_id)


async def _transition(
    session: SessionDep,
    current_user: CurrentUserDep,
    listing_id: UUID,
    from_states: set[ListingState],
    to_state: ListingState,
) -> ParkingListingResponse:
    listing = await _load_listing(session, current_user.id, listing_id)
    if listing.state not in from_states:
        raise ApiError(
            status_code=409,
            code="LISTING_STATE_CONFLICT",
            message="Invalid listing state transition.",
        )
    if to_state is ListingState.PUBLISHED and (
        listing.verification_state != "approved"
        or listing.approved_revision != listing.verification_revision
    ):
        raise ApiError(
            status_code=409,
            code="LISTING_REVERIFICATION_REQUIRED",
            message="Listing must be approved for its current revision before publication.",
        )
    await session.execute(
        text("UPDATE parking_listings SET state=:state, updated_at=now() WHERE id=:id"),
        {"state": to_state.value, "id": listing_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action=f"listing.{to_state.value}",
        target_type="parking_listing",
        target_id=listing_id,
    )
    await session.commit()
    return await _load_listing(session, current_user.id, listing_id)


@router.post(
    "/listings/{listing_id}/submit",
    response_model=ParkingListingResponse,
    operation_id="submitMyParkingListing",
)
async def submit_listing(
    listing_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> ParkingListingResponse:
    _require_host(current_user)
    listing = await _load_listing(session, current_user.id, listing_id)
    if listing.state not in {ListingState.DRAFT, ListingState.REJECTED, ListingState.PAUSED}:
        raise ApiError(
            status_code=409,
            code="LISTING_STATE_CONFLICT",
            message="Invalid listing state transition.",
        )
    await session.execute(
        text(
            "UPDATE verification_cases SET state='superseded' "
            "WHERE listing_id=:id AND state='pending'"
        ),
        {"id": listing_id},
    )
    await session.execute(
        text(
            "UPDATE parking_listings SET state='submitted', verification_state='pending', "
            "updated_at=now() WHERE id=:id"
        ),
        {"id": listing_id},
    )
    await session.execute(
        text(
            "INSERT INTO verification_cases "
            "(id, listing_id, reviewer_user_id, state, reason, listing_revision) "
            "VALUES (:id, :listing_id, NULL, 'pending', NULL, :listing_revision)"
        ),
        {
            "id": uuid4(),
            "listing_id": listing_id,
            "listing_revision": listing.verification_revision,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="listing.submitted",
        target_type="parking_listing",
        target_id=listing_id,
        metadata={"verification_revision": listing.verification_revision},
    )
    await session.commit()
    return await _load_listing(session, current_user.id, listing_id)


@router.post(
    "/listings/{listing_id}/publish",
    response_model=ParkingListingResponse,
    operation_id="publishMyParkingListing",
)
async def publish_listing(
    listing_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> ParkingListingResponse:
    _require_host(current_user)
    return await _transition(
        session,
        current_user,
        listing_id,
        {ListingState.APPROVED, ListingState.PAUSED},
        ListingState.PUBLISHED,
    )


@router.post(
    "/listings/{listing_id}/pause",
    response_model=ParkingListingResponse,
    operation_id="pauseMyParkingListing",
)
async def pause_listing(
    listing_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> ParkingListingResponse:
    _require_host(current_user)
    return await _transition(
        session,
        current_user,
        listing_id,
        {ListingState.PUBLISHED},
        ListingState.PAUSED,
    )


@router.post(
    "/listings/{listing_id}/media",
    response_model=MediaResponse,
    status_code=409,
    operation_id="registerMyListingMedia",
    deprecated=True,
)
async def register_media(
    listing_id: UUID,
    payload: MediaCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MediaResponse:
    del payload
    _require_host(current_user)
    await _load_listing(session, current_user.id, listing_id)
    raise ApiError(
        status_code=409,
        code="MEDIA_UPLOAD_FLOW_REQUIRED",
        message="Use the secure media upload flow for listing media.",
    )


@admin_router.get(
    "/review-queue",
    response_model=list[ParkingListingResponse],
    operation_id="listParkingListingReviewQueue",
)
async def review_queue(
    session: SessionDep, current_user: CurrentUserDep
) -> list[ParkingListingResponse]:
    _require_reviewer(current_user)
    query = _LISTING_SELECT + (
        "WHERE l.state IN ('submitted','under_review') "
        "AND EXISTS (SELECT 1 FROM verification_cases vc WHERE vc.listing_id=l.id "
        "AND vc.state='pending' AND vc.listing_revision=l.verification_revision) "
        "ORDER BY l.created_at, l.id"
    )
    result = await session.execute(text(query))
    return [ParkingListingResponse(**dict(row)) for row in result.mappings().all()]


async def _review(
    session: SessionDep,
    current_user: CurrentUserDep,
    listing_id: UUID,
    approved: bool,
    reason: str | None,
) -> ParkingListingResponse:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT p.owner_user_id,l.verification_revision,vc.id AS case_id,"
            "vc.listing_revision FROM parking_listings l "
            "JOIN properties p ON p.id=l.property_id "
            "LEFT JOIN LATERAL (SELECT id,listing_revision FROM verification_cases "
            "WHERE listing_id=l.id AND state='pending' ORDER BY created_at DESC,id DESC LIMIT 1) "
            "vc ON true WHERE l.id=:id AND l.state IN ('submitted','under_review') FOR UPDATE OF l"
        ),
        {"id": listing_id},
    )
    row = result.mappings().one_or_none()
    if row is None or row["case_id"] is None:
        raise ApiError(
            status_code=404,
            code="LISTING_REVIEW_NOT_FOUND",
            message="Reviewable listing not found.",
        )
    if int(row["listing_revision"]) != int(row["verification_revision"]):
        await session.execute(
            text("UPDATE verification_cases SET state='superseded' WHERE id=:case_id"),
            {"case_id": row["case_id"]},
        )
        await session.commit()
        raise ApiError(
            status_code=409,
            code="VERIFICATION_CASE_SUPERSEDED",
            message="Listing changed after this verification case was created.",
        )
    state = "approved" if approved else "rejected"
    approved_revision = int(row["verification_revision"]) if approved else None
    await session.execute(
        text(
            "UPDATE parking_listings SET state=:state, verification_state=:state, "
            "approved_revision=:approved_revision, updated_at=now() WHERE id=:id"
        ),
        {
            "state": state,
            "approved_revision": approved_revision,
            "id": listing_id,
        },
    )
    await session.execute(
        text(
            "UPDATE verification_cases SET reviewer_user_id=:reviewer,state=:state,reason=:reason "
            "WHERE id=:case_id"
        ),
        {
            "reviewer": current_user.id,
            "state": state,
            "reason": reason,
            "case_id": row["case_id"],
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=UUID(str(row["owner_user_id"])),
        action=f"listing.review_{state}",
        target_type="parking_listing",
        target_id=listing_id,
        metadata={"verification_revision": int(row["verification_revision"])},
    )
    await session.commit()
    return await _load_listing(session, UUID(str(row["owner_user_id"])), listing_id)


@admin_router.post(
    "/{listing_id}/approve",
    response_model=ParkingListingResponse,
    operation_id="approveParkingListing",
)
async def approve_listing(
    listing_id: UUID,
    payload: ReviewDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ParkingListingResponse:
    return await _review(session, current_user, listing_id, True, payload.reason)


@admin_router.post(
    "/{listing_id}/reject",
    response_model=ParkingListingResponse,
    operation_id="rejectParkingListing",
)
async def reject_listing(
    listing_id: UUID,
    payload: ReviewDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ParkingListingResponse:
    return await _review(session, current_user, listing_id, False, payload.reason)
