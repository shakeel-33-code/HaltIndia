from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Response
from sqlalchemy import text

from nomadgrid.community.types import CommunityMemberCreate
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/community", tags=["community"])


async def _require_community_moderator(
    session: SessionDep,
    community_id: UUID,
    current_user: CurrentUserDep,
) -> None:
    if current_user.roles.intersection({UserRole.MODERATOR, UserRole.ADMIN}):
        return
    result = await session.execute(
        text(
            "SELECT role,state FROM community_memberships "
            "WHERE community_id=:community_id AND user_id=:user_id"
        ),
        {"community_id": community_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None or row["state"] != "active" or row["role"] not in {"owner", "moderator"}:
        raise ApiError(
            status_code=403,
            code="COMMUNITY_MODERATOR_REQUIRED",
            message="Community moderator role required.",
        )


@router.post(
    "/communities/{community_id}/members/{user_id}",
    status_code=204,
    operation_id="addCommunityMember",
)
async def add_community_member(
    community_id: UUID,
    user_id: UUID,
    payload: CommunityMemberCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _require_community_moderator(session, community_id, current_user)
    community = await session.execute(
        text("SELECT 1 FROM communities WHERE id=:id AND status='active'"),
        {"id": community_id},
    )
    if community.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404,
            code="COMMUNITY_NOT_FOUND",
            message="Community not found.",
        )
    invitee = await session.execute(
        text("SELECT 1 FROM users WHERE id=:id AND status='active'"),
        {"id": user_id},
    )
    if invitee.scalar_one_or_none() is None:
        raise ApiError(
            status_code=404,
            code="COMMUNITY_INVITEE_NOT_FOUND",
            message="Active user not found.",
        )
    existing = await session.execute(
        text(
            "SELECT role FROM community_memberships "
            "WHERE community_id=:community_id AND user_id=:user_id"
        ),
        {"community_id": community_id, "user_id": user_id},
    )
    existing_role = existing.scalar_one_or_none()
    if existing_role == "owner":
        return Response(status_code=204)
    await session.execute(
        text(
            "INSERT INTO community_memberships (community_id,user_id,role,state) "
            "VALUES (:community_id,:user_id,:role,'active') "
            "ON CONFLICT (community_id,user_id) DO UPDATE SET "
            "role=EXCLUDED.role,state='active',updated_at=now()"
        ),
        {"community_id": community_id, "user_id": user_id, "role": payload.role},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=user_id,
        action="community.member_added",
        target_type="community",
        target_id=community_id,
        metadata={"role": payload.role},
    )
    await session.commit()
    return Response(status_code=204)
