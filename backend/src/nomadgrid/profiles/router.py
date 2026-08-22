from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.shared.audit import append_audit_record

router = APIRouter(prefix="/v1/me/profile", tags=["profiles"])


class ProfileResponse(BaseModel):
    display_name: str | None
    bio: str | None
    avatar_url: str | None
    locale: str | None
    onboarding_state: str


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    bio: str | None = Field(default=None, max_length=500)
    avatar_url: str | None = Field(default=None, max_length=500)
    locale: str | None = Field(default=None, min_length=2, max_length=20)


async def _get_profile(session: SessionDep, current_user: CurrentUserDep) -> ProfileResponse:
    result = await session.execute(
        text(
            "SELECT display_name, bio, avatar_url, locale, onboarding_state "
            "FROM profiles WHERE user_id = :user_id"
        ),
        {"user_id": current_user.id},
    )
    row = result.mappings().one()
    return ProfileResponse(**dict(row))


@router.get("", response_model=ProfileResponse, operation_id="getMyProfile")
async def get_profile(session: SessionDep, current_user: CurrentUserDep) -> ProfileResponse:
    return await _get_profile(session, current_user)


@router.patch("", response_model=ProfileResponse, operation_id="updateMyProfile")
async def update_profile(
    payload: ProfileUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ProfileResponse:
    values = payload.model_dump(exclude_unset=True)
    if values:
        assignments = ", ".join(f"{field} = :{field}" for field in values)
        state = "profile_complete" if values.get("display_name") else None
        params: dict[str, object] = {**values, "user_id": current_user.id}
        if state is not None:
            assignments += ", onboarding_state = :onboarding_state"
            params["onboarding_state"] = state
        assignments += ", updated_at = now()"
        await session.execute(
            text(f"UPDATE profiles SET {assignments} WHERE user_id = :user_id"),
            params,
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="profile.updated",
            target_type="profile",
            target_id=current_user.id,
            metadata={"fields": ",".join(sorted(values))},
        )
        await session.commit()
    return await _get_profile(session, current_user)
