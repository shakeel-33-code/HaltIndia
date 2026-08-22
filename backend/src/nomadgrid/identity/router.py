from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from nomadgrid.identity.auth import AuthPrincipal, authenticate_request
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.service import activate_role, bootstrap_user
from nomadgrid.identity.types import CurrentUser, UserRole

router = APIRouter(prefix="/v1/me", tags=["identity"])


class MeResponse(BaseModel):
    id: str
    email: str | None
    roles: list[str]


class ActivateRoleRequest(BaseModel):
    role: UserRole


def _response(user: CurrentUser) -> MeResponse:
    return MeResponse(
        id=str(user.id), email=user.email, roles=sorted(role.value for role in user.roles)
    )


@router.post("/bootstrap", response_model=MeResponse, operation_id="bootstrapMe")
async def bootstrap_me(
    session: SessionDep,
    principal: Annotated[AuthPrincipal, Depends(authenticate_request)],
) -> MeResponse:
    return _response(await bootstrap_user(session, principal))


@router.get("", response_model=MeResponse, operation_id="getMe")
async def get_me(current_user: CurrentUserDep) -> MeResponse:
    return _response(current_user)


@router.post("/roles", response_model=MeResponse, operation_id="activateMyRole")
async def activate_my_role(
    request: ActivateRoleRequest,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MeResponse:
    return _response(await activate_role(session, current_user, request.role))
