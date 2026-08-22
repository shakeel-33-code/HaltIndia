from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from nomadgrid.identity.auth import authenticate_request, AuthPrincipal
from nomadgrid.identity.service import resolve_current_user
from nomadgrid.identity.types import CurrentUser
from nomadgrid.shared.database import get_session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
PrincipalDep = Annotated[AuthPrincipal, Depends(authenticate_request)]


async def get_current_user(session: SessionDep, principal: PrincipalDep) -> CurrentUser:
    return await resolve_current_user(session, principal)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
