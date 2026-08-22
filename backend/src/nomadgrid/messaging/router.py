from __future__ import annotations

from datetime import datetime
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.notifications.outbox import enqueue_outbox_event
from nomadgrid.shared.cursors import decode_time_cursor, encode_time_cursor
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/booking-conversations", tags=["messaging"])
MESSAGE_RATE_LIMIT_PER_MINUTE = 20


class ConversationSummary(BaseModel):
    booking_id: UUID
    conversation_id: UUID | None
    booking_status: str
    starts_at: datetime
    ends_at: datetime
    resource_type: str
    unread_count: int
    last_message_at: datetime | None = None


class ConversationPage(BaseModel):
    items: list[ConversationSummary]


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_user_id: UUID
    body: str
    created_at: datetime


class MessagePage(BaseModel):
    items: list[MessageResponse]
    next_cursor: str | None = None


async def _booking_participants(
    session: SessionDep, booking_id: UUID, current_user_id: UUID
) -> dict[str, Any]:
    result = await session.execute(
        text(
            "SELECT b.id,b.traveller_user_id,b.status,a.starts_at,a.ends_at,br.resource_type,"
            "p.owner_user_id AS host_user_id FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id WHERE b.id=:booking_id "
            "AND (:user_id=b.traveller_user_id OR :user_id=p.owner_user_id)"
        ),
        {"booking_id": booking_id, "user_id": current_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    return dict(row)


def _other_participant(booking: dict[str, Any], current_user_id: UUID) -> UUID:
    if booking["traveller_user_id"] == current_user_id:
        return cast(UUID, booking["host_user_id"])
    return cast(UUID, booking["traveller_user_id"])


@router.get("", response_model=ConversationPage, operation_id="listMyBookingConversations")
async def list_conversations(session: SessionDep, current_user: CurrentUserDep) -> ConversationPage:
    result = await session.execute(
        text(
            "SELECT b.id AS booking_id,c.id AS conversation_id,b.status AS booking_status,"
            "a.starts_at,a.ends_at,br.resource_type,MAX(m.created_at) AS last_message_at,"
            "COUNT(m.id) FILTER (WHERE m.sender_user_id<>:user_id AND "
            "(rr.read_at IS NULL OR m.created_at>rr.read_at)) AS unread_count "
            "FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "LEFT JOIN booking_conversations c ON c.booking_id=b.id "
            "LEFT JOIN booking_messages m ON m.conversation_id=c.id "
            "LEFT JOIN conversation_read_receipts rr ON rr.conversation_id=c.id "
            "AND rr.user_id=:user_id "
            "WHERE (:user_id=b.traveller_user_id OR :user_id=p.owner_user_id) "
            "GROUP BY b.id,c.id,a.starts_at,a.ends_at,br.resource_type "
            "ORDER BY COALESCE(MAX(m.created_at),b.created_at) DESC"
        ),
        {"user_id": current_user.id},
    )
    return ConversationPage(
        items=[ConversationSummary.model_validate(dict(row)) for row in result.mappings()]
    )


@router.get(
    "/{booking_id}/messages", response_model=MessagePage, operation_id="listMyBookingMessages"
)
async def list_messages(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
) -> MessagePage:
    await _booking_participants(session, booking_id, current_user.id)
    decoded = decode_time_cursor(cursor)
    predicate = ""
    params: dict[str, object] = {"booking_id": booking_id, "limit": limit + 1}
    if decoded is not None:
        predicate = " AND (m.created_at,m.id)<(:created_at,:cursor_id)"
        params.update({"created_at": decoded[0], "cursor_id": decoded[1]})
    result = await session.execute(
        text(
            "SELECT m.id,m.conversation_id,m.sender_user_id,m.body,m.created_at "
            "FROM booking_messages m JOIN booking_conversations c ON c.id=m.conversation_id "
            "WHERE c.booking_id=:booking_id"
            + predicate
            + " ORDER BY m.created_at DESC,m.id DESC LIMIT :limit"
        ),
        params,
    )
    rows = result.mappings().all()
    next_cursor = None
    if len(rows) > limit:
        edge = rows[limit - 1]
        next_cursor = encode_time_cursor(edge["created_at"], edge["id"])
        rows = rows[:limit]
    return MessagePage(
        items=[MessageResponse.model_validate(dict(row)) for row in rows], next_cursor=next_cursor
    )


@router.post(
    "/{booking_id}/messages",
    response_model=MessageResponse,
    status_code=201,
    operation_id="createMyBookingMessage",
)
async def create_message(
    booking_id: UUID,
    payload: MessageCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> MessageResponse:
    booking = await _booking_participants(session, booking_id, current_user.id)
    if booking["status"] != "confirmed":
        raise ApiError(
            status_code=409,
            code="MESSAGING_NOT_ALLOWED",
            message="New messages are allowed only for confirmed bookings.",
        )
    conversation_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO booking_conversations (id,booking_id) VALUES (:id,:booking_id) "
            "ON CONFLICT (booking_id) DO NOTHING"
        ),
        {"id": conversation_id, "booking_id": booking_id},
    )
    conversation_result = await session.execute(
        text("SELECT id FROM booking_conversations WHERE booking_id=:booking_id"),
        {"booking_id": booking_id},
    )
    conversation_id = conversation_result.scalar_one()

    existing = await session.execute(
        text(
            "SELECT id,conversation_id,sender_user_id,body,created_at FROM booking_messages "
            "WHERE conversation_id=:conversation_id AND sender_user_id=:sender "
            "AND idempotency_key=:key"
        ),
        {"conversation_id": conversation_id, "sender": current_user.id, "key": idempotency_key},
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        if existing_row["body"] != payload.body:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was already used for a different message.",
            )
        await session.commit()
        return MessageResponse.model_validate(dict(existing_row))

    rate = await session.execute(
        text(
            "SELECT COUNT(*) FROM booking_messages WHERE conversation_id=:conversation_id "
            "AND sender_user_id=:sender AND created_at>=now()-interval '1 minute'"
        ),
        {"conversation_id": conversation_id, "sender": current_user.id},
    )
    if rate.scalar_one() >= MESSAGE_RATE_LIMIT_PER_MINUTE:
        raise ApiError(
            status_code=429,
            code="MESSAGE_RATE_LIMITED",
            message="Too many messages for this booking. Try again shortly.",
        )

    message_id = uuid4()
    try:
        result = await session.execute(
            text(
                "INSERT INTO booking_messages "
                "(id,conversation_id,sender_user_id,idempotency_key,body) "
                "VALUES (:id,:conversation_id,:sender,:key,:body) "
                "RETURNING id,conversation_id,sender_user_id,body,created_at"
            ),
            {
                "id": message_id,
                "conversation_id": conversation_id,
                "sender": current_user.id,
                "key": idempotency_key,
                "body": payload.body,
            },
        )
        row = result.mappings().one()
        await enqueue_outbox_event(
            session,
            event_type="message.created",
            aggregate_type="booking_message",
            aggregate_id=message_id,
            recipient_user_id=_other_participant(booking, current_user.id),
            payload={"booking_id": str(booking_id), "resource_type": str(booking["resource_type"])},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409, code="MESSAGE_CONFLICT", message="Message could not be created."
        ) from None
    return MessageResponse.model_validate(dict(row))


@router.post("/{booking_id}/read", status_code=204, operation_id="markMyBookingConversationRead")
async def mark_read(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    await _booking_participants(session, booking_id, current_user.id)
    result = await session.execute(
        text(
            "SELECT c.id AS conversation_id,m.id AS message_id FROM booking_conversations c "
            "LEFT JOIN LATERAL (SELECT id FROM booking_messages WHERE conversation_id=c.id "
            "ORDER BY created_at DESC,id DESC LIMIT 1) m ON true WHERE c.booking_id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        return Response(status_code=204)
    await session.execute(
        text(
            "INSERT INTO conversation_read_receipts "
            "(conversation_id,user_id,last_read_message_id,read_at) "
            "VALUES (:conversation_id,:user_id,:message_id,now()) "
            "ON CONFLICT (conversation_id,user_id) DO UPDATE SET "
            "last_read_message_id=EXCLUDED.last_read_message_id,read_at=now()"
        ),
        {
            "conversation_id": row["conversation_id"],
            "user_id": current_user.id,
            "message_id": row["message_id"],
        },
    )
    await session.commit()
    return Response(status_code=204)
