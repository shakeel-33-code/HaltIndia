from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.community.types import (
    CommunityCreate,
    CommunityMembershipUpdate,
    CommunityReportCreate,
    CommunityReportDecision,
    CommunityReportResponse,
    CommunityResponse,
    CommunityThreadCreate,
    CommunityThreadResponse,
    DirectConversationResponse,
    DirectMessageCreate,
    DirectMessagePage,
    DirectMessageResponse,
    SafetyAlertCreate,
    SafetyAlertDecision,
    SafetyAlertObservationCreate,
    SafetyAlertObservationDecision,
    SafetyAlertResponse,
)
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.notifications.outbox import enqueue_outbox_event
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.cursors import decode_time_cursor, encode_time_cursor
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/community", tags=["community"])
me_router = APIRouter(prefix="/v1/me/community", tags=["community"])
admin_router = APIRouter(prefix="/v1/admin/community", tags=["admin-community"])

_DIRECT_MESSAGE_RATE_LIMIT_PER_MINUTE = 20
_THREAD_RATE_LIMIT_PER_HOUR = 12
_ALERT_RATE_LIMIT_PER_HOUR = 6
_MAX_RADIUS_KM = 150.0


def _require_reviewer(current_user: CurrentUserDep) -> None:
    if not current_user.roles.intersection({UserRole.MODERATOR, UserRole.ADMIN}):
        raise ApiError(
            status_code=403,
            code="COMMUNITY_REVIEW_REQUIRED",
            message="Moderator or admin role required.",
        )


async def _require_verified_profile(session: SessionDep, user_id: UUID) -> None:
    result = await session.execute(
        text(
            "SELECT u.email_verified,p.display_name FROM users u "
            "JOIN profiles p ON p.user_id=u.id WHERE u.id=:user_id AND u.status='active'"
        ),
        {"user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None or row["email_verified"] is not True or not row["display_name"]:
        raise ApiError(
            status_code=403,
            code="VERIFIED_PROFILE_REQUIRED",
            message="A verified profile with a display name is required for community messaging.",
        )


def _community_response(row: dict[str, Any]) -> CommunityResponse:
    return CommunityResponse(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        description=row["description"],
        scope_type=row["scope_type"],
        visibility=row["visibility"],
        latitude=float(row["latitude"]) if row["latitude"] is not None else None,
        longitude=float(row["longitude"]) if row["longitude"] is not None else None,
        radius_km=float(row["radius_km"]) if row["radius_km"] is not None else None,
        member_count=int(row["member_count"]),
        created_at=row["created_at"],
    )


async def _load_community(
    session: SessionDep,
    community_id: UUID,
    *,
    public_only: bool = False,
) -> dict[str, Any]:
    where = "WHERE c.id=:community_id AND c.status='active'"
    if public_only:
        where += " AND c.visibility='public'"
    result = await session.execute(
        text(
            "SELECT c.id,c.owner_user_id,c.name,c.slug,c.description,c.scope_type,c.visibility,"
            "ST_Y(c.location::geometry)::float8 AS latitude,"
            "ST_X(c.location::geometry)::float8 AS longitude,c.radius_km,c.created_at,"
            "COUNT(cm.user_id) FILTER (WHERE cm.state='active') AS member_count "
            "FROM communities c LEFT JOIN community_memberships cm ON cm.community_id=c.id "
            + where
            + " GROUP BY c.id"
        ),
        {"community_id": community_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="COMMUNITY_NOT_FOUND",
            message="Community not found.",
        )
    return dict(row)


async def _membership(
    session: SessionDep, community_id: UUID, user_id: UUID
) -> dict[str, Any] | None:
    result = await session.execute(
        text(
            "SELECT role,state FROM community_memberships "
            "WHERE community_id=:community_id AND user_id=:user_id"
        ),
        {"community_id": community_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    return dict(row) if row is not None else None


async def _require_active_member(
    session: SessionDep, community_id: UUID, user_id: UUID
) -> dict[str, Any]:
    member = await _membership(session, community_id, user_id)
    if member is None or member["state"] != "active":
        raise ApiError(
            status_code=403,
            code="COMMUNITY_MEMBERSHIP_REQUIRED",
            message="Active community membership required.",
        )
    return member


async def _require_community_moderator(
    session: SessionDep,
    community_id: UUID,
    current_user: CurrentUserDep,
) -> dict[str, Any]:
    if current_user.roles.intersection({UserRole.MODERATOR, UserRole.ADMIN}):
        return {"role": "platform_moderator", "state": "active"}
    member = await _require_active_member(session, community_id, current_user.id)
    if member["role"] not in {"owner", "moderator"}:
        raise ApiError(
            status_code=403,
            code="COMMUNITY_MODERATOR_REQUIRED",
            message="Community moderator role required.",
        )
    return member


@public_router.get(
    "/communities", response_model=list[CommunityResponse], operation_id="listPublicCommunities"
)
async def list_public_communities(
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[CommunityResponse]:
    result = await session.execute(
        text(
            "SELECT c.id,c.name,c.slug,c.description,c.scope_type,c.visibility,"
            "ST_Y(c.location::geometry)::float8 AS latitude,"
            "ST_X(c.location::geometry)::float8 AS longitude,c.radius_km,c.created_at,"
            "COUNT(cm.user_id) FILTER (WHERE cm.state='active') AS member_count "
            "FROM communities c LEFT JOIN community_memberships cm ON cm.community_id=c.id "
            "WHERE c.status='active' AND c.visibility='public' GROUP BY c.id "
            "ORDER BY c.created_at DESC,c.id DESC LIMIT :limit"
        ),
        {"limit": limit},
    )
    return [_community_response(dict(row)) for row in result.mappings()]


@public_router.get(
    "/communities/{community_id}",
    response_model=CommunityResponse,
    operation_id="getPublicCommunity",
)
async def get_public_community(community_id: UUID, session: SessionDep) -> CommunityResponse:
    return _community_response(await _load_community(session, community_id, public_only=True))


@me_router.post(
    "/communities",
    response_model=CommunityResponse,
    status_code=201,
    operation_id="createMyCommunity",
)
async def create_community(
    payload: CommunityCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommunityResponse:
    if (payload.latitude is None) != (payload.longitude is None):
        raise ApiError(
            status_code=422,
            code="COMMUNITY_LOCATION_INVALID",
            message="Latitude and longitude must be supplied together.",
        )
    if payload.radius_km is not None and payload.latitude is None:
        raise ApiError(
            status_code=422,
            code="COMMUNITY_LOCATION_INVALID",
            message="A radius requires a community location.",
        )
    community_id = uuid4()
    location_sql = (
        "ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography"
        if payload.latitude is not None
        else "NULL"
    )
    try:
        await session.execute(
            text(
                "INSERT INTO communities "
                "(id,owner_user_id,name,slug,description,scope_type,visibility,location,radius_km) "
                "VALUES (:id,:owner,:name,:slug,:description,:scope_type,:visibility,"
                f"{location_sql},:radius_km)"
            ),
            {
                "id": community_id,
                "owner": current_user.id,
                "name": payload.name,
                "slug": payload.slug,
                "description": payload.description,
                "scope_type": payload.scope_type.value,
                "visibility": payload.visibility.value,
                "latitude": payload.latitude,
                "longitude": payload.longitude,
                "radius_km": payload.radius_km,
            },
        )
        await session.execute(
            text(
                "INSERT INTO community_memberships (community_id,user_id,role,state) "
                "VALUES (:community_id,:user_id,'owner','active')"
            ),
            {"community_id": community_id, "user_id": current_user.id},
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="community.created",
            target_type="community",
            target_id=community_id,
            metadata={
                "scope_type": payload.scope_type.value,
                "visibility": payload.visibility.value,
            },
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(
            status_code=409,
            code="COMMUNITY_SLUG_CONFLICT",
            message="That community slug is already in use.",
        ) from None
    return _community_response(await _load_community(session, community_id))


@me_router.post("/communities/{community_id}/join", status_code=204, operation_id="joinCommunity")
async def join_community(
    community_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    community = await _load_community(session, community_id)
    if community["visibility"] != "public":
        raise ApiError(
            status_code=403,
            code="COMMUNITY_INVITE_REQUIRED",
            message="Private communities require moderator-managed membership.",
        )
    existing = await _membership(session, community_id, current_user.id)
    if existing is not None and existing["state"] == "banned":
        raise ApiError(
            status_code=403,
            code="COMMUNITY_BANNED",
            message="This account is banned from the community.",
        )
    await session.execute(
        text(
            "INSERT INTO community_memberships (community_id,user_id,role,state) "
            "VALUES (:community_id,:user_id,'member','active') "
            "ON CONFLICT (community_id,user_id) DO UPDATE SET state='active',updated_at=now()"
        ),
        {"community_id": community_id, "user_id": current_user.id},
    )
    await session.commit()
    return Response(status_code=204)


@me_router.delete(
    "/communities/{community_id}/membership",
    status_code=204,
    operation_id="leaveCommunity",
)
async def leave_community(
    community_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    member = await _membership(session, community_id, current_user.id)
    if member is None:
        return Response(status_code=204)
    if member["role"] == "owner":
        raise ApiError(
            status_code=409,
            code="COMMUNITY_OWNER_CANNOT_LEAVE",
            message="Transfer or archive the community before the owner leaves.",
        )
    await session.execute(
        text(
            "DELETE FROM community_memberships "
            "WHERE community_id=:community_id AND user_id=:user_id"
        ),
        {"community_id": community_id, "user_id": current_user.id},
    )
    await session.commit()
    return Response(status_code=204)


@me_router.patch(
    "/communities/{community_id}/members/{user_id}",
    status_code=204,
    operation_id="moderateCommunityMember",
)
async def moderate_member(
    community_id: UUID,
    user_id: UUID,
    payload: CommunityMembershipUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    actor = await _require_community_moderator(session, community_id, current_user)
    target = await _membership(session, community_id, user_id)
    if target is None:
        raise ApiError(
            status_code=404, code="COMMUNITY_MEMBER_NOT_FOUND", message="Member not found."
        )
    if target["role"] == "owner":
        raise ApiError(
            status_code=409,
            code="COMMUNITY_OWNER_PROTECTED",
            message="The community owner cannot be banned or demoted here.",
        )
    if actor.get("role") == "moderator" and target["role"] == "moderator":
        raise ApiError(
            status_code=403,
            code="COMMUNITY_PEER_MODERATION_FORBIDDEN",
            message="Only the owner or platform moderation can modify another moderator.",
        )
    role = payload.role or target["role"]
    await session.execute(
        text(
            "UPDATE community_memberships SET state=:state,role=:role,updated_at=now() "
            "WHERE community_id=:community_id AND user_id=:user_id"
        ),
        {
            "state": payload.state,
            "role": role,
            "community_id": community_id,
            "user_id": user_id,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=user_id,
        action="community.membership_moderated",
        target_type="community",
        target_id=community_id,
        metadata={"state": payload.state, "role": role},
    )
    await session.commit()
    return Response(status_code=204)


@public_router.get(
    "/communities/{community_id}/threads",
    response_model=list[CommunityThreadResponse],
    operation_id="listPublicCommunityThreads",
)
async def list_public_threads(
    community_id: UUID,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[CommunityThreadResponse]:
    await _load_community(session, community_id, public_only=True)
    result = await session.execute(
        text(
            "SELECT t.id,t.community_id,t.author_user_id,p.display_name AS author_display_name,"
            "t.kind,t.title,t.body,t.created_at FROM community_threads t "
            "JOIN profiles p ON p.user_id=t.author_user_id "
            "WHERE t.community_id=:community_id AND t.visibility='visible' "
            "ORDER BY t.created_at DESC,t.id DESC LIMIT :limit"
        ),
        {"community_id": community_id, "limit": limit},
    )
    return [CommunityThreadResponse.model_validate(dict(row)) for row in result.mappings()]


@me_router.post(
    "/communities/{community_id}/threads",
    response_model=CommunityThreadResponse,
    status_code=201,
    operation_id="createCommunityThread",
)
async def create_thread(
    community_id: UUID,
    payload: CommunityThreadCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommunityThreadResponse:
    await _require_active_member(session, community_id, current_user.id)
    rate = await session.execute(
        text(
            "SELECT COUNT(*) FROM community_threads WHERE community_id=:community_id "
            "AND author_user_id=:user_id AND created_at>=now()-interval '1 hour'"
        ),
        {"community_id": community_id, "user_id": current_user.id},
    )
    if int(rate.scalar_one()) >= _THREAD_RATE_LIMIT_PER_HOUR:
        raise ApiError(
            status_code=429,
            code="COMMUNITY_THREAD_RATE_LIMITED",
            message="Too many community posts. Try again later.",
        )
    thread_id = uuid4()
    result = await session.execute(
        text(
            "INSERT INTO community_threads (id,community_id,author_user_id,kind,title,body) "
            "VALUES (:id,:community_id,:author,:kind,:title,:body) "
            "RETURNING id,community_id,author_user_id,kind,title,body,created_at"
        ),
        {
            "id": thread_id,
            "community_id": community_id,
            "author": current_user.id,
            "kind": payload.kind.value,
            "title": payload.title,
            "body": payload.body,
        },
    )
    row = dict(result.mappings().one())
    profile = await session.execute(
        text("SELECT display_name FROM profiles WHERE user_id=:user_id"),
        {"user_id": current_user.id},
    )
    row["author_display_name"] = profile.scalar_one_or_none()
    await session.commit()
    return CommunityThreadResponse.model_validate(row)


@me_router.post("/blocks/{user_id}", status_code=204, operation_id="blockCommunityUser")
async def block_user(
    user_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    if user_id == current_user.id:
        raise ApiError(
            status_code=422, code="SELF_BLOCK_INVALID", message="You cannot block yourself."
        )
    await session.execute(
        text(
            "INSERT INTO community_blocks (blocker_user_id,blocked_user_id) "
            "VALUES (:blocker,:blocked) ON CONFLICT DO NOTHING"
        ),
        {"blocker": current_user.id, "blocked": user_id},
    )
    await session.commit()
    return Response(status_code=204)


@me_router.delete("/blocks/{user_id}", status_code=204, operation_id="unblockCommunityUser")
async def unblock_user(
    user_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await session.execute(
        text(
            "DELETE FROM community_blocks WHERE blocker_user_id=:blocker "
            "AND blocked_user_id=:blocked"
        ),
        {"blocker": current_user.id, "blocked": user_id},
    )
    await session.commit()
    return Response(status_code=204)


def _ordered_pair(first: UUID, second: UUID) -> tuple[UUID, UUID]:
    return (first, second) if first.int < second.int else (second, first)


async def _ensure_not_blocked(session: SessionDep, first: UUID, second: UUID) -> None:
    result = await session.execute(
        text(
            "SELECT 1 FROM community_blocks WHERE "
            "(blocker_user_id=:first AND blocked_user_id=:second) OR "
            "(blocker_user_id=:second AND blocked_user_id=:first) LIMIT 1"
        ),
        {"first": first, "second": second},
    )
    if result.scalar_one_or_none() is not None:
        raise ApiError(
            status_code=403,
            code="DIRECT_MESSAGING_BLOCKED",
            message="Direct messaging is unavailable between these profiles.",
        )


async def _load_direct_conversation(
    session: SessionDep,
    conversation_id: UUID,
    current_user_id: UUID,
) -> dict[str, Any]:
    result = await session.execute(
        text(
            "SELECT id,participant_low_id,participant_high_id FROM direct_conversations "
            "WHERE id=:id AND (:user_id=participant_low_id OR :user_id=participant_high_id)"
        ),
        {"id": conversation_id, "user_id": current_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="DIRECT_CONVERSATION_NOT_FOUND",
            message="Direct conversation not found.",
        )
    return dict(row)


@me_router.post(
    "/direct-conversations/{other_user_id}",
    response_model=DirectConversationResponse,
    status_code=201,
    operation_id="createDirectConversation",
)
async def create_direct_conversation(
    other_user_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> DirectConversationResponse:
    if other_user_id == current_user.id:
        raise ApiError(
            status_code=422,
            code="DIRECT_CONVERSATION_SELF_INVALID",
            message="A direct conversation requires another user.",
        )
    await _require_verified_profile(session, current_user.id)
    await _require_verified_profile(session, other_user_id)
    await _ensure_not_blocked(session, current_user.id, other_user_id)
    low, high = _ordered_pair(current_user.id, other_user_id)
    proposed = uuid4()
    await session.execute(
        text(
            "INSERT INTO direct_conversations (id,participant_low_id,participant_high_id) "
            "VALUES (:id,:low,:high) "
            "ON CONFLICT (participant_low_id,participant_high_id) DO NOTHING"
        ),
        {"id": proposed, "low": low, "high": high},
    )
    result = await session.execute(
        text(
            "SELECT dc.id,p.display_name FROM direct_conversations dc "
            "JOIN profiles p ON p.user_id=:other_user_id "
            "WHERE dc.participant_low_id=:low AND dc.participant_high_id=:high"
        ),
        {"other_user_id": other_user_id, "low": low, "high": high},
    )
    row = result.mappings().one()
    await session.commit()
    return DirectConversationResponse(
        id=row["id"],
        other_user_id=other_user_id,
        other_display_name=row["display_name"],
        unread_count=0,
        last_message_at=None,
    )


@me_router.get(
    "/direct-conversations",
    response_model=list[DirectConversationResponse],
    operation_id="listMyDirectConversations",
)
async def list_direct_conversations(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[DirectConversationResponse]:
    result = await session.execute(
        text(
            "SELECT dc.id,CASE WHEN dc.participant_low_id=:user_id THEN dc.participant_high_id "
            "ELSE dc.participant_low_id END AS other_user_id,p.display_name AS other_display_name,"
            "MAX(dm.created_at) AS last_message_at,COUNT(dm.id) FILTER "
            "(WHERE dm.sender_user_id<>:user_id "
            "AND (rr.read_at IS NULL OR dm.created_at>rr.read_at)) AS unread_count "
            "FROM direct_conversations dc "
            "JOIN profiles p ON p.user_id=CASE WHEN dc.participant_low_id=:user_id "
            "THEN dc.participant_high_id ELSE dc.participant_low_id END "
            "LEFT JOIN direct_messages dm ON dm.conversation_id=dc.id "
            "LEFT JOIN direct_read_receipts rr ON rr.conversation_id=dc.id AND rr.user_id=:user_id "
            "WHERE :user_id IN (dc.participant_low_id,dc.participant_high_id) "
            "GROUP BY dc.id,p.display_name ORDER BY COALESCE(MAX(dm.created_at),dc.created_at) DESC"
        ),
        {"user_id": current_user.id},
    )
    return [DirectConversationResponse.model_validate(dict(row)) for row in result.mappings()]


@me_router.get(
    "/direct-conversations/{conversation_id}/messages",
    response_model=DirectMessagePage,
    operation_id="listDirectMessages",
)
async def list_direct_messages(
    conversation_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,
) -> DirectMessagePage:
    await _load_direct_conversation(session, conversation_id, current_user.id)
    decoded = decode_time_cursor(cursor)
    predicate = ""
    params: dict[str, object] = {"conversation_id": conversation_id, "limit": limit + 1}
    if decoded is not None:
        predicate = " AND (created_at,id)<(:created_at,:cursor_id)"
        params.update({"created_at": decoded[0], "cursor_id": decoded[1]})
    result = await session.execute(
        text(
            "SELECT id,conversation_id,sender_user_id,body,created_at FROM direct_messages "
            "WHERE conversation_id=:conversation_id"
            + predicate
            + " ORDER BY created_at DESC,id DESC LIMIT :limit"
        ),
        params,
    )
    rows = result.mappings().all()
    next_cursor = None
    if len(rows) > limit:
        edge = rows[limit - 1]
        next_cursor = encode_time_cursor(edge["created_at"], edge["id"])
        rows = rows[:limit]
    return DirectMessagePage(
        items=[DirectMessageResponse.model_validate(dict(row)) for row in rows],
        next_cursor=next_cursor,
    )


@me_router.post(
    "/direct-conversations/{conversation_id}/messages",
    response_model=DirectMessageResponse,
    status_code=201,
    operation_id="createDirectMessage",
)
async def create_direct_message(
    conversation_id: UUID,
    payload: DirectMessageCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> DirectMessageResponse:
    conversation = await _load_direct_conversation(session, conversation_id, current_user.id)
    other_user_id = (
        conversation["participant_high_id"]
        if conversation["participant_low_id"] == current_user.id
        else conversation["participant_low_id"]
    )
    await _require_verified_profile(session, current_user.id)
    await _ensure_not_blocked(session, current_user.id, other_user_id)
    existing = await session.execute(
        text(
            "SELECT id,conversation_id,sender_user_id,body,created_at FROM direct_messages "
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
        return DirectMessageResponse.model_validate(dict(existing_row))
    rate = await session.execute(
        text(
            "SELECT COUNT(*) FROM direct_messages WHERE conversation_id=:conversation_id "
            "AND sender_user_id=:sender AND created_at>=now()-interval '1 minute'"
        ),
        {"conversation_id": conversation_id, "sender": current_user.id},
    )
    if int(rate.scalar_one()) >= _DIRECT_MESSAGE_RATE_LIMIT_PER_MINUTE:
        raise ApiError(
            status_code=429,
            code="DIRECT_MESSAGE_RATE_LIMITED",
            message="Too many direct messages. Try again shortly.",
        )
    message_id = uuid4()
    result = await session.execute(
        text(
            "INSERT INTO direct_messages (id,conversation_id,sender_user_id,idempotency_key,body) "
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
        event_type="direct_message.created",
        aggregate_type="direct_message",
        aggregate_id=message_id,
        recipient_user_id=other_user_id,
        payload={"conversation_id": str(conversation_id)},
    )
    await session.commit()
    return DirectMessageResponse.model_validate(dict(row))


@me_router.post(
    "/direct-conversations/{conversation_id}/read",
    status_code=204,
    operation_id="markDirectConversationRead",
)
async def mark_direct_conversation_read(
    conversation_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _load_direct_conversation(session, conversation_id, current_user.id)
    result = await session.execute(
        text(
            "SELECT id FROM direct_messages WHERE conversation_id=:conversation_id "
            "ORDER BY created_at DESC,id DESC LIMIT 1"
        ),
        {"conversation_id": conversation_id},
    )
    last_message_id = result.scalar_one_or_none()
    await session.execute(
        text(
            "INSERT INTO direct_read_receipts "
            "(conversation_id,user_id,last_read_message_id,read_at) "
            "VALUES (:conversation_id,:user_id,:last_message_id,now()) "
            "ON CONFLICT (conversation_id,user_id) DO UPDATE SET "
            "last_read_message_id=EXCLUDED.last_read_message_id,read_at=now()"
        ),
        {
            "conversation_id": conversation_id,
            "user_id": current_user.id,
            "last_message_id": last_message_id,
        },
    )
    await session.commit()
    return Response(status_code=204)


def _alert_response(row: dict[str, Any]) -> SafetyAlertResponse:
    return SafetyAlertResponse(
        id=row["id"],
        category=row["category"],
        severity=row["severity"],
        title=row["title"],
        description=row["description"],
        latitude=float(row["latitude"]),
        longitude=float(row["longitude"]),
        route_context=row["route_context"],
        starts_at=row["starts_at"],
        expires_at=row["expires_at"],
        moderation_state=row["moderation_state"],
        confidence_level=row["confidence_level"],
        created_at=row["created_at"],
    )


_ALERT_SELECT = (
    "SELECT id,category,severity,title,description,route_context,starts_at,expires_at,"
    "moderation_state,confidence_level,created_at,"
    "ST_Y(location::geometry)::float8 AS latitude,"
    "ST_X(location::geometry)::float8 AS longitude FROM safety_alerts"
)


@me_router.post(
    "/safety-alerts",
    response_model=SafetyAlertResponse,
    status_code=201,
    operation_id="createSafetyAlert",
)
async def create_safety_alert(
    payload: SafetyAlertCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> SafetyAlertResponse:
    now = datetime.now(UTC)
    starts_at = payload.starts_at or now
    if starts_at.tzinfo is None or payload.expires_at.tzinfo is None:
        raise ApiError(
            status_code=422,
            code="SAFETY_ALERT_TIMEZONE_REQUIRED",
            message="Safety alert timestamps must include a timezone.",
        )
    if payload.expires_at <= starts_at:
        raise ApiError(
            status_code=422,
            code="SAFETY_ALERT_EXPIRY_INVALID",
            message="Safety alert expiry must be after its start time.",
        )
    if payload.expires_at > now + timedelta(days=366):
        raise ApiError(
            status_code=422,
            code="SAFETY_ALERT_EXPIRY_INVALID",
            message="Safety alerts cannot remain active for more than one year.",
        )
    rate = await session.execute(
        text(
            "SELECT COUNT(*) FROM safety_alerts WHERE reporter_user_id=:user_id "
            "AND created_at>=now()-interval '1 hour'"
        ),
        {"user_id": current_user.id},
    )
    if int(rate.scalar_one()) >= _ALERT_RATE_LIMIT_PER_HOUR:
        raise ApiError(
            status_code=429,
            code="SAFETY_ALERT_RATE_LIMITED",
            message="Too many safety alerts. Try again later.",
        )
    alert_id = uuid4()
    result = await session.execute(
        text(
            "INSERT INTO safety_alerts "
            "(id,reporter_user_id,category,severity,title,description,location,route_context,"
            "starts_at,expires_at) VALUES (:id,:reporter,:category,:severity,:title,:description,"
            "ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography,:route_context,"
            ":starts_at,:expires_at) RETURNING id"
        ),
        {
            "id": alert_id,
            "reporter": current_user.id,
            "category": payload.category.value,
            "severity": payload.severity.value,
            "title": payload.title,
            "description": payload.description,
            "longitude": payload.longitude,
            "latitude": payload.latitude,
            "route_context": payload.route_context,
            "starts_at": starts_at,
            "expires_at": payload.expires_at,
        },
    )
    result.scalar_one()
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="safety_alert.submitted",
        target_type="safety_alert",
        target_id=alert_id,
        metadata={"category": payload.category.value, "severity": payload.severity.value},
    )
    await session.commit()
    loaded = await session.execute(text(_ALERT_SELECT + " WHERE id=:id"), {"id": alert_id})
    return _alert_response(dict(loaded.mappings().one()))


@public_router.get(
    "/safety-alerts/nearby",
    response_model=list[SafetyAlertResponse],
    operation_id="searchSafetyAlertsNearby",
)
async def search_safety_alerts_nearby(
    session: SessionDep,
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=25, gt=0, le=_MAX_RADIUS_KM),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[SafetyAlertResponse]:
    result = await session.execute(
        text(
            _ALERT_SELECT
            + " WHERE moderation_state='approved' AND starts_at<=now() AND expires_at>now() "
            "AND ST_DWithin(location,ST_SetSRID(ST_MakePoint(:lon,:lat),4326)::geography,"
            ":radius_m) ORDER BY CASE severity WHEN 'critical' THEN 4 "
            "WHEN 'high' THEN 3 WHEN 'medium' THEN 2 ELSE 1 END DESC,"
            "created_at DESC,id DESC LIMIT :limit"
        ),
        {"lat": lat, "lon": lon, "radius_m": radius_km * 1000, "limit": limit},
    )
    return [_alert_response(dict(row)) for row in result.mappings()]


@me_router.post(
    "/safety-alerts/{alert_id}/observations",
    status_code=201,
    operation_id="createSafetyAlertObservation",
)
async def create_safety_alert_observation(
    alert_id: UUID,
    payload: SafetyAlertObservationCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> dict[str, object]:
    alert = await session.execute(
        text(
            "SELECT id FROM safety_alerts WHERE id=:id AND moderation_state='approved' "
            "AND starts_at<=now() AND expires_at>now()"
        ),
        {"id": alert_id},
    )
    if alert.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404, code="SAFETY_ALERT_NOT_FOUND", message="Safety alert not found."
        )
    existing = await session.execute(
        text(
            "SELECT id,state,observation_type,note FROM safety_alert_observations "
            "WHERE alert_id=:alert_id AND reporter_user_id=:user_id AND idempotency_key=:key"
        ),
        {"alert_id": alert_id, "user_id": current_user.id, "key": idempotency_key},
    )
    row = existing.mappings().one_or_none()
    if row is not None:
        if row["observation_type"] != payload.observation_type or row["note"] != payload.note:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was already used for different observation content.",
            )
        return {"id": row["id"], "state": row["state"]}
    observation_id = uuid4()
    result = await session.execute(
        text(
            "INSERT INTO safety_alert_observations "
            "(id,alert_id,reporter_user_id,observation_type,idempotency_key,note) "
            "VALUES (:id,:alert_id,:user_id,:observation_type,:key,:note) RETURNING id,state"
        ),
        {
            "id": observation_id,
            "alert_id": alert_id,
            "user_id": current_user.id,
            "observation_type": payload.observation_type,
            "key": idempotency_key,
            "note": payload.note,
        },
    )
    created = result.mappings().one()
    await session.commit()
    return {"id": created["id"], "state": created["state"]}


@me_router.post(
    "/reports",
    response_model=CommunityReportResponse,
    status_code=201,
    operation_id="createCommunityReport",
)
async def create_report(
    payload: CommunityReportCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommunityReportResponse:
    report_id = uuid4()
    result = await session.execute(
        text(
            "INSERT INTO community_reports "
            "(id,reporter_user_id,target_type,target_id,reason,details) "
            "VALUES (:id,:reporter,:target_type,:target_id,:reason,:details) "
            "RETURNING id,reporter_user_id,target_type,target_id,reason,details,state,created_at"
        ),
        {
            "id": report_id,
            "reporter": current_user.id,
            "target_type": payload.target_type,
            "target_id": payload.target_id,
            "reason": payload.reason,
            "details": payload.details,
        },
    )
    row = result.mappings().one()
    await session.commit()
    return CommunityReportResponse.model_validate(dict(row))


@admin_router.get(
    "/safety-alerts/review-queue",
    response_model=list[SafetyAlertResponse],
    operation_id="listSafetyAlertReviewQueue",
)
async def list_safety_alert_review_queue(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[SafetyAlertResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(_ALERT_SELECT + " WHERE moderation_state='pending' ORDER BY created_at,id LIMIT 100")
    )
    return [_alert_response(dict(row)) for row in result.mappings()]


@admin_router.post(
    "/safety-alerts/{alert_id}/review",
    response_model=SafetyAlertResponse,
    operation_id="reviewSafetyAlert",
)
async def review_safety_alert(
    alert_id: UUID,
    payload: SafetyAlertDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> SafetyAlertResponse:
    _require_reviewer(current_user)
    moderation_state = "approved" if payload.approve else "rejected"
    result = await session.execute(
        text(
            "UPDATE safety_alerts SET moderation_state=:state,confidence_level=:confidence,"
            "reviewed_at=now(),reviewed_by_user_id=:reviewer,updated_at=now() "
            "WHERE id=:id AND moderation_state='pending' RETURNING id"
        ),
        {
            "state": moderation_state,
            "confidence": payload.confidence_level,
            "reviewer": current_user.id,
            "id": alert_id,
        },
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404,
            code="SAFETY_ALERT_PENDING_NOT_FOUND",
            message="Pending safety alert not found.",
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=None,
        action="safety_alert.reviewed",
        target_type="safety_alert",
        target_id=alert_id,
        metadata={"decision": moderation_state, "confidence": payload.confidence_level},
    )
    await session.commit()
    loaded = await session.execute(text(_ALERT_SELECT + " WHERE id=:id"), {"id": alert_id})
    return _alert_response(dict(loaded.mappings().one()))


@admin_router.post(
    "/safety-alert-observations/{observation_id}/review",
    operation_id="reviewSafetyAlertObservation",
)
async def review_safety_alert_observation(
    observation_id: UUID,
    payload: SafetyAlertObservationDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> dict[str, object]:
    _require_reviewer(current_user)
    state = "accepted" if payload.accept else "rejected"
    result = await session.execute(
        text(
            "UPDATE safety_alert_observations SET state=:state,reviewed_at=now(),"
            "reviewed_by_user_id=:reviewer WHERE id=:id AND state='pending' "
            "RETURNING id,alert_id,observation_type,state"
        ),
        {"state": state, "reviewer": current_user.id, "id": observation_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="SAFETY_ALERT_OBSERVATION_NOT_FOUND",
            message="Pending observation not found.",
        )
    if payload.accept:
        if row["observation_type"] == "confirm":
            await session.execute(
                text(
                    "UPDATE safety_alerts SET confidence_level=CASE "
                    "WHEN confidence_level='low' THEN 'medium' ELSE confidence_level END,"
                    "updated_at=now() "
                    "WHERE id=:alert_id AND moderation_state='approved'"
                ),
                {"alert_id": row["alert_id"]},
            )
        elif row["observation_type"] == "resolved":
            await session.execute(
                text(
                    "UPDATE safety_alerts SET expires_at=LEAST(expires_at,now()),updated_at=now() "
                    "WHERE id=:alert_id AND moderation_state='approved'"
                ),
                {"alert_id": row["alert_id"]},
            )
    await session.commit()
    return {"id": row["id"], "state": state}


@admin_router.get(
    "/reports",
    response_model=list[CommunityReportResponse],
    operation_id="listCommunityReports",
)
async def list_reports(
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[CommunityReportResponse]:
    _require_reviewer(current_user)
    result = await session.execute(
        text(
            "SELECT id,reporter_user_id,target_type,target_id,reason,details,state,created_at "
            "FROM community_reports WHERE state='pending' ORDER BY created_at,id LIMIT 100"
        )
    )
    return [CommunityReportResponse.model_validate(dict(row)) for row in result.mappings()]


@admin_router.post(
    "/reports/{report_id}/decision",
    response_model=CommunityReportResponse,
    operation_id="decideCommunityReport",
)
async def decide_report(
    report_id: UUID,
    payload: CommunityReportDecision,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CommunityReportResponse:
    _require_reviewer(current_user)
    state = "resolved" if payload.resolve else "dismissed"
    result = await session.execute(
        text(
            "UPDATE community_reports SET state=:state,resolved_at=now(),"
            "resolved_by_user_id=:reviewer "
            "WHERE id=:id AND state='pending' RETURNING "
            "id,reporter_user_id,target_type,target_id,reason,details,state,created_at"
        ),
        {"state": state, "reviewer": current_user.id, "id": report_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="COMMUNITY_REPORT_NOT_FOUND",
            message="Pending community report not found.",
        )
    await session.commit()
    return CommunityReportResponse.model_validate(dict(row))


@admin_router.post(
    "/communities/{community_id}/threads/{thread_id}/hide",
    status_code=204,
    operation_id="hideCommunityThread",
)
async def hide_thread(
    community_id: UUID,
    thread_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _require_community_moderator(session, community_id, current_user)
    result = await session.execute(
        text(
            "UPDATE community_threads SET visibility='hidden',moderated_at=now(),"
            "moderated_by_user_id=:reviewer WHERE id=:thread_id AND community_id=:community_id "
            "AND visibility='visible' RETURNING id"
        ),
        {"reviewer": current_user.id, "thread_id": thread_id, "community_id": community_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404, code="COMMUNITY_THREAD_NOT_FOUND", message="Thread not found."
        )
    await session.commit()
    return Response(status_code=204)
