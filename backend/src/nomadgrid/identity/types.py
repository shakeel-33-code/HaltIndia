from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel


class UserRole(StrEnum):
    TRAVELLER = "traveller"
    HOST = "host"
    OPERATOR = "operator"
    CONTRIBUTOR = "contributor"
    MODERATOR = "moderator"
    ADMIN = "admin"


class CurrentUser(BaseModel):
    id: UUID
    email: str | None
    roles: frozenset[UserRole]
