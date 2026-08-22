from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from nomadgrid.identity.auth import AuthPrincipal
from nomadgrid.identity.types import CurrentUser, UserRole
from nomadgrid.shared.errors import ApiError


async def _load_roles(session: AsyncSession, user_id: UUID) -> frozenset[UserRole]:
    result = await session.execute(
        text("SELECT role FROM user_roles WHERE user_id = :user_id ORDER BY role"),
        {"user_id": user_id},
    )
    return frozenset(UserRole(str(row[0])) for row in result.all())


async def resolve_current_user(session: AsyncSession, principal: AuthPrincipal) -> CurrentUser:
    result = await session.execute(
        text(
            "SELECT id, email, status FROM users "
            "WHERE auth_issuer = :issuer AND auth_subject = :subject"
        ),
        {"issuer": principal.issuer, "subject": principal.subject},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="USER_NOT_ONBOARDED",
            message="The authenticated identity has not been onboarded to NomadGrid.",
        )
    if row["status"] != "active":
        raise ApiError(status_code=403, code="USER_INACTIVE", message="This user is inactive.")
    user_id = UUID(str(row["id"]))
    return CurrentUser(
        id=user_id,
        email=str(row["email"]) if row["email"] is not None else None,
        roles=await _load_roles(session, user_id),
    )


async def bootstrap_user(session: AsyncSession, principal: AuthPrincipal) -> CurrentUser:
    result = await session.execute(
        text(
            "SELECT id, email, status FROM users "
            "WHERE auth_issuer = :issuer AND auth_subject = :subject FOR UPDATE"
        ),
        {"issuer": principal.issuer, "subject": principal.subject},
    )
    row = result.mappings().one_or_none()
    if row is not None:
        user_id = UUID(str(row["id"]))
        if principal.email is not None and principal.email != row["email"]:
            await session.execute(
                text("UPDATE users SET email = :email, updated_at = now() WHERE id = :id"),
                {"email": principal.email, "id": user_id},
            )
        await session.commit()
        return await resolve_current_user(session, principal)

    user_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO users (id, auth_issuer, auth_subject, email, status) "
            "VALUES (:id, :issuer, :subject, :email, 'active')"
        ),
        {
            "id": user_id,
            "issuer": principal.issuer,
            "subject": principal.subject,
            "email": principal.email,
        },
    )
    await session.execute(
        text("INSERT INTO user_roles (user_id, role) VALUES (:user_id, 'traveller')"),
        {"user_id": user_id},
    )
    await session.execute(
        text(
            "INSERT INTO profiles (user_id, onboarding_state) "
            "VALUES (:user_id, 'started')"
        ),
        {"user_id": user_id},
    )
    await _audit(
        session,
        actor_user_id=user_id,
        subject_user_id=user_id,
        action="identity.user_bootstrapped",
        target_type="user",
        target_id=user_id,
    )
    await session.commit()
    return await resolve_current_user(session, principal)


async def activate_role(
    session: AsyncSession,
    current_user: CurrentUser,
    role: UserRole,
) -> CurrentUser:
    if role not in {UserRole.TRAVELLER, UserRole.HOST}:
        raise ApiError(
            status_code=403,
            code="ROLE_ACTIVATION_NOT_ALLOWED",
            message="This role cannot be self-activated.",
        )
    await session.execute(
        text(
            "INSERT INTO user_roles (user_id, role) VALUES (:user_id, :role) "
            "ON CONFLICT (user_id, role) DO NOTHING"
        ),
        {"user_id": current_user.id, "role": role.value},
    )
    await _audit(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="identity.role_activated",
        target_type="user",
        target_id=current_user.id,
        metadata={"role": role.value},
    )
    await session.commit()
    return CurrentUser(
        id=current_user.id,
        email=current_user.email,
        roles=await _load_roles(session, current_user.id),
    )


async def _audit(
    session: AsyncSession,
    *,
    actor_user_id: UUID | None,
    subject_user_id: UUID | None,
    action: str,
    target_type: str,
    target_id: UUID | None,
    metadata: dict[str, str] | None = None,
) -> None:
    await session.execute(
        text(
            "INSERT INTO audit_records "
            "(id, actor_user_id, subject_user_id, action, target_type, target_id, metadata) "
            "VALUES (:id, :actor_user_id, :subject_user_id, :action, :target_type, "
            ":target_id, CAST(:metadata AS jsonb))"
        ),
        {
            "id": uuid4(),
            "actor_user_id": actor_user_id,
            "subject_user_id": subject_user_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "metadata": __import__("json").dumps(metadata or {}),
        },
    )
