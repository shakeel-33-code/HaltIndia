from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from nomadgrid.identity.auth import AuthPrincipal
from nomadgrid.identity.types import CurrentUser, UserRole
from nomadgrid.shared.audit import append_audit_record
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
    proposed_id = uuid4()
    trusted_email = principal.email if principal.email_verified is True else None
    inserted = await session.execute(
        text(
            "INSERT INTO users "
            "(id, auth_issuer, auth_subject, email, email_verified, status) "
            "VALUES (:id, :issuer, :subject, :email, :email_verified, 'active') "
            "ON CONFLICT (auth_issuer, auth_subject) DO NOTHING RETURNING id"
        ),
        {
            "id": proposed_id,
            "issuer": principal.issuer,
            "subject": principal.subject,
            "email": trusted_email,
            "email_verified": principal.email_verified is True,
        },
    )
    created_id = inserted.scalar_one_or_none()
    created = created_id is not None

    if created:
        user_id = UUID(str(created_id))
    else:
        existing = await session.execute(
            text("SELECT id FROM users WHERE auth_issuer = :issuer AND auth_subject = :subject"),
            {"issuer": principal.issuer, "subject": principal.subject},
        )
        user_id = UUID(str(existing.scalar_one()))
        if trusted_email is not None:
            await session.execute(
                text(
                    "UPDATE users SET email = :email, email_verified=true, updated_at = now() "
                    "WHERE id = :id"
                ),
                {"email": trusted_email, "id": user_id},
            )

    await session.execute(
        text(
            "INSERT INTO user_roles (user_id, role) VALUES (:user_id, 'traveller') "
            "ON CONFLICT (user_id, role) DO NOTHING"
        ),
        {"user_id": user_id},
    )
    await session.execute(
        text(
            "INSERT INTO profiles (user_id, onboarding_state) VALUES (:user_id, 'started') "
            "ON CONFLICT (user_id) DO NOTHING"
        ),
        {"user_id": user_id},
    )
    if created:
        await append_audit_record(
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
    inserted = await session.execute(
        text(
            "INSERT INTO user_roles (user_id, role) VALUES (:user_id, :role) "
            "ON CONFLICT (user_id, role) DO NOTHING RETURNING role"
        ),
        {"user_id": current_user.id, "role": role.value},
    )
    if inserted.scalar_one_or_none() is not None:
        await append_audit_record(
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
