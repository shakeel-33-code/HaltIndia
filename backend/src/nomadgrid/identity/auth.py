from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from fastapi import Request

from nomadgrid.shared.errors import ApiError


@dataclass(frozen=True, slots=True)
class AuthPrincipal:
    issuer: str
    subject: str
    email: str | None = None
    email_verified: bool | None = None


class Authenticator(Protocol):
    async def authenticate(self, request: Request) -> AuthPrincipal: ...


class UnconfiguredManagedAuthenticator:
    """Fail closed until a managed OIDC adapter is configured.

    NomadGrid deliberately does not implement passwords or a custom token protocol.
    A provider adapter can implement ``Authenticator`` and be injected into ``create_app``.
    """

    async def authenticate(self, request: Request) -> AuthPrincipal:
        raise ApiError(
            status_code=503,
            code="AUTH_PROVIDER_NOT_CONFIGURED",
            message="Managed authentication is not configured for this environment.",
        )


class DevelopmentHeaderAuthenticator:
    """Local/test-only fake identity provider.

    This exists only to exercise domain behavior without coupling tests to a real IdP.
    It must never be enabled in staging or production.
    """

    def __init__(self, issuer: str = "https://dev.nomadgrid.invalid") -> None:
        self._issuer = issuer

    async def authenticate(self, request: Request) -> AuthPrincipal:
        subject = request.headers.get("x-dev-auth-subject")
        if not subject:
            raise ApiError(
                status_code=401,
                code="AUTHENTICATION_REQUIRED",
                message="Authentication is required.",
            )
        if len(subject) > 255:
            raise ApiError(
                status_code=401,
                code="INVALID_AUTHENTICATION",
                message="Authentication credentials are invalid.",
            )
        email = request.headers.get("x-dev-auth-email")
        if email is not None and len(email) > 320:
            raise ApiError(
                status_code=401,
                code="INVALID_AUTHENTICATION",
                message="Authentication credentials are invalid.",
            )
        return AuthPrincipal(
            issuer=self._issuer,
            subject=subject,
            email=email,
            email_verified=True if email is not None else None,
        )


async def authenticate_request(request: Request) -> AuthPrincipal:
    authenticator: Authenticator = request.app.state.authenticator
    return await authenticator.authenticate(request)
