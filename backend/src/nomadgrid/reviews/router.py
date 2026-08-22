from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.notifications.outbox import enqueue_outbox_event
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.cursors import decode_time_cursor, encode_time_cursor
from nomadgrid.shared.errors import ApiError

traveller_router = APIRouter(prefix="/v1/me/bookings", tags=["reviews"])
host_router = APIRouter(prefix="/v1/me/host/bookings", tags=["host-reviews"])
public_router = APIRouter(prefix="/v1/search/parking", tags=["reviews"])
me_router = APIRouter(prefix="/v1/me/reviews", tags=["reviews"])
admin_router = APIRouter(prefix="/v1/admin/reviews", tags=["admin-reviews"])


class ReviewTarget(StrEnum):
    LISTING = "listing"
    TRAVELLER = "traveller"


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    body: str | None = Field(default=None, max_length=2000)


class ReviewResponse(BaseModel):
    id: UUID
    booking_id: UUID
    target_type: ReviewTarget
    rating: int
    body: str | None
    visibility: str
    author_display_name: str | None = None
    created_at: datetime


class ReviewPage(BaseModel):
    items: list[ReviewResponse]
    next_cursor: str | None = None


def _review(row: Any) -> ReviewResponse:
    return ReviewResponse.model_validate(dict(row))


def _require_moderator(current_user: CurrentUserDep) -> None:
    if not ({UserRole.MODERATOR, UserRole.ADMIN} & set(current_user.roles)):
        raise ApiError(
            status_code=403,
            code="MODERATOR_ROLE_REQUIRED",
            message="Moderator role required.",
        )


async def _create_review(
    *,
    session: SessionDep,
    author_user_id: UUID,
    booking_id: UUID,
    rating: int,
    body: str | None,
    as_host: bool,
) -> ReviewResponse:
    if as_host:
        result = await session.execute(
            text(
                "SELECT b.id, b.traveller_user_id, b.status, a.ends_at, p.owner_user_id "
                "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
                "JOIN inventory_units i ON i.id=a.inventory_unit_id "
                "JOIN parking_listings l ON l.id=i.listing_id "
                "JOIN properties p ON p.id=l.property_id "
                "WHERE b.id=:booking_id AND p.owner_user_id=:author"
            ),
            {"booking_id": booking_id, "author": author_user_id},
        )
        booking = result.mappings().one_or_none()
        if booking is None:
            raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
        target_type = ReviewTarget.TRAVELLER
        target_user_id: UUID | None = cast(UUID, booking["traveller_user_id"])
        target_listing_id: UUID | None = None
        recipient_user_id = cast(UUID, booking["traveller_user_id"])
    else:
        result = await session.execute(
            text(
                "SELECT b.id, b.traveller_user_id, b.status, a.ends_at, i.listing_id, "
                "p.owner_user_id FROM bookings b "
                "JOIN inventory_allocations a ON a.id=b.allocation_id "
                "JOIN inventory_units i ON i.id=a.inventory_unit_id "
                "JOIN parking_listings l ON l.id=i.listing_id "
                "JOIN properties p ON p.id=l.property_id "
                "WHERE b.id=:booking_id AND b.traveller_user_id=:author"
            ),
            {"booking_id": booking_id, "author": author_user_id},
        )
        booking = result.mappings().one_or_none()
        if booking is None:
            raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
        target_type = ReviewTarget.LISTING
        target_user_id = None
        target_listing_id = cast(UUID, booking["listing_id"])
        recipient_user_id = cast(UUID, booking["owner_user_id"])

    ends_at = cast(datetime, booking["ends_at"])
    if booking["status"] != "confirmed" or ends_at > datetime.now(UTC):
        raise ApiError(
            status_code=409,
            code="REVIEW_NOT_ELIGIBLE",
            message="Review is available only after a confirmed booking has ended.",
        )

    review_id = uuid4()
    created_at = datetime.now(UTC)
    try:
        await session.execute(
            text(
                "INSERT INTO reviews "
                "(id, booking_id, author_user_id, target_type, target_listing_id, "
                "target_user_id, rating, body, created_at) "
                "VALUES (:id, :booking_id, :author, :target_type, :listing_id, :user_id, "
                ":rating, :body, :created_at)"
            ),
            {
                "id": review_id,
                "booking_id": booking_id,
                "author": author_user_id,
                "target_type": target_type.value,
                "listing_id": target_listing_id,
                "user_id": target_user_id,
                "rating": rating,
                "body": body,
                "created_at": created_at,
            },
        )
        await enqueue_outbox_event(
            session,
            event_type="review.created",
            aggregate_type="review",
            aggregate_id=review_id,
            recipient_user_id=recipient_user_id,
            payload={"booking_id": str(booking_id), "target_type": target_type.value},
        )
        await append_audit_record(
            session,
            actor_user_id=author_user_id,
            subject_user_id=author_user_id,
            action="review.created",
            target_type="review",
            target_id=review_id,
            metadata={"booking_id": str(booking_id), "target_type": target_type.value},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="REVIEW_ALREADY_EXISTS",
            message="A review for this booking relationship already exists.",
        ) from None

    return ReviewResponse(
        id=review_id,
        booking_id=booking_id,
        target_type=target_type,
        rating=rating,
        body=body,
        visibility="visible",
        created_at=created_at,
    )


@traveller_router.post("/{booking_id}/review", response_model=ReviewResponse, status_code=201)
async def create_traveller_review(
    booking_id: UUID, payload: ReviewCreate, session: SessionDep, current_user: CurrentUserDep
) -> ReviewResponse:
    return await _create_review(
        session=session,
        author_user_id=current_user.id,
        booking_id=booking_id,
        rating=payload.rating,
        body=payload.body,
        as_host=False,
    )


@host_router.post("/{booking_id}/review", response_model=ReviewResponse, status_code=201)
async def create_host_review(
    booking_id: UUID, payload: ReviewCreate, session: SessionDep, current_user: CurrentUserDep
) -> ReviewResponse:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")
    return await _create_review(
        session=session,
        author_user_id=current_user.id,
        booking_id=booking_id,
        rating=payload.rating,
        body=payload.body,
        as_host=True,
    )


@public_router.get("/{listing_id}/reviews", response_model=ReviewPage)
async def list_listing_reviews(
    listing_id: UUID,
    session: SessionDep,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
) -> ReviewPage:
    decoded = decode_time_cursor(cursor)
    predicate = ""
    params: dict[str, object] = {"listing_id": listing_id, "limit": limit + 1}
    if decoded is not None:
        predicate = " AND (r.created_at, r.id) < (:created_at, :cursor_id)"
        params.update({"created_at": decoded[0], "cursor_id": decoded[1]})
    result = await session.execute(
        text(
            "SELECT r.id, r.booking_id, r.target_type, r.rating, r.body, r.visibility, "
            "p.display_name AS author_display_name, r.created_at FROM reviews r "
            "LEFT JOIN profiles p ON p.user_id=r.author_user_id "
            "WHERE r.target_type='listing' AND r.target_listing_id=:listing_id "
            "AND r.visibility='visible'"
            + predicate
            + " ORDER BY r.created_at DESC, r.id DESC LIMIT :limit"
        ),
        params,
    )
    rows = result.mappings().all()
    next_cursor = None
    if len(rows) > limit:
        edge = rows[limit - 1]
        next_cursor = encode_time_cursor(edge["created_at"], edge["id"])
        rows = rows[:limit]
    return ReviewPage(items=[_review(row) for row in rows], next_cursor=next_cursor)


@me_router.get("/received", response_model=ReviewPage)
async def list_received_reviews(
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
) -> ReviewPage:
    decoded = decode_time_cursor(cursor)
    predicate = ""
    params: dict[str, object] = {"user_id": current_user.id, "limit": limit + 1}
    if decoded is not None:
        predicate = " AND (r.created_at, r.id) < (:created_at, :cursor_id)"
        params.update({"created_at": decoded[0], "cursor_id": decoded[1]})
    result = await session.execute(
        text(
            "SELECT r.id, r.booking_id, r.target_type, r.rating, r.body, r.visibility, "
            "p.display_name AS author_display_name, r.created_at FROM reviews r "
            "LEFT JOIN profiles p ON p.user_id=r.author_user_id "
            "WHERE r.target_type='traveller' AND r.target_user_id=:user_id"
            + predicate
            + " ORDER BY r.created_at DESC, r.id DESC LIMIT :limit"
        ),
        params,
    )
    rows = result.mappings().all()
    next_cursor = None
    if len(rows) > limit:
        edge = rows[limit - 1]
        next_cursor = encode_time_cursor(edge["created_at"], edge["id"])
        rows = rows[:limit]
    return ReviewPage(items=[_review(row) for row in rows], next_cursor=next_cursor)


async def _moderate_review(
    review_id: UUID, visibility: str, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    _require_moderator(current_user)
    result = await session.execute(
        text(
            "UPDATE reviews SET visibility=:visibility, moderated_at=now(), "
            "moderated_by_user_id=:moderator WHERE id=:id RETURNING author_user_id"
        ),
        {"visibility": visibility, "moderator": current_user.id, "id": review_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="REVIEW_NOT_FOUND", message="Review not found.")
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=cast(UUID, row["author_user_id"]),
        action=f"review.{visibility}",
        target_type="review",
        target_id=review_id,
    )
    await session.commit()
    return Response(status_code=204)


@admin_router.post("/{review_id}/hide", status_code=204)
async def hide_review(
    review_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    return await _moderate_review(review_id, "hidden", session, current_user)


@admin_router.post("/{review_id}/restore", status_code=204)
async def restore_review(
    review_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    return await _moderate_review(review_id, "visible", session, current_user)
