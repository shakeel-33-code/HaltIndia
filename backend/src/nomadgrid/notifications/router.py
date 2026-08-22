from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.shared.cursors import decode_time_cursor, encode_time_cursor
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/notifications", tags=["notifications"])


class NotificationResponse(BaseModel):
    id: UUID
    kind: str
    title: str
    body: str
    resource_type: str
    resource_id: UUID
    created_at: datetime
    read_at: datetime | None


class NotificationPage(BaseModel):
    items: list[NotificationResponse]
    next_cursor: str | None = None


class UnreadCountResponse(BaseModel):
    unread_count: int


@router.get("", response_model=NotificationPage, operation_id="listMyNotifications")
async def list_notifications(
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=30, ge=1, le=100),
    cursor: str | None = None,
) -> NotificationPage:
    decoded = decode_time_cursor(cursor)
    predicate = ""
    params: dict[str, object] = {"user_id": current_user.id, "limit": limit + 1}
    if decoded is not None:
        predicate = " AND (created_at, id)<(:created_at, :cursor_id)"
        params.update({"created_at": decoded[0], "cursor_id": decoded[1]})
    result = await session.execute(
        text(
            "SELECT id, kind, title, body, resource_type, resource_id, created_at, read_at "
            "FROM notifications WHERE user_id=:user_id"
            + predicate
            + " ORDER BY created_at DESC, id DESC LIMIT :limit"
        ),
        params,
    )
    rows = result.mappings().all()
    next_cursor = None
    if len(rows) > limit:
        edge = rows[limit - 1]
        next_cursor = encode_time_cursor(edge["created_at"], edge["id"])
        rows = rows[:limit]
    return NotificationPage(
        items=[NotificationResponse.model_validate(dict(row)) for row in rows],
        next_cursor=next_cursor,
    )


@router.get(
    "/unread-count", response_model=UnreadCountResponse, operation_id="getMyNotificationUnreadCount"
)
async def unread_count(session: SessionDep, current_user: CurrentUserDep) -> UnreadCountResponse:
    result = await session.execute(
        text("SELECT COUNT(*) FROM notifications WHERE user_id=:user_id AND read_at IS NULL"),
        {"user_id": current_user.id},
    )
    return UnreadCountResponse(unread_count=result.scalar_one())


@router.post("/{notification_id}/read", status_code=204, operation_id="markMyNotificationRead")
async def mark_notification_read(
    notification_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    result = await session.execute(
        text(
            "UPDATE notifications SET read_at=COALESCE(read_at, now()) "
            "WHERE id=:id AND user_id=:user_id RETURNING id"
        ),
        {"id": notification_id, "user_id": current_user.id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404, code="NOTIFICATION_NOT_FOUND", message="Notification not found."
        )
    await session.commit()
    return Response(status_code=204)


@router.post("/read-all", status_code=204, operation_id="markAllMyNotificationsRead")
async def mark_all_read(session: SessionDep, current_user: CurrentUserDep) -> Response:
    await session.execute(
        text("UPDATE notifications SET read_at=COALESCE(read_at, now()) WHERE user_id=:user_id"),
        {"user_id": current_user.id},
    )
    await session.commit()
    return Response(status_code=204)
