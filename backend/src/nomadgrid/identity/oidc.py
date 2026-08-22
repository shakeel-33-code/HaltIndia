from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
from fastapi import Request
from jwt.algorithms import RSAAlgorithm

from nomadgrid.identity.auth import AuthPrincipal
from nomadgrid.shared.errors import ApiError

JWKSFetcher = Callable[[], Awaitable[dict[str, Any]]]


@dataclass(slots=True)
class _JWKSCache:
    keys: dict[str, Any]
    expires_at: datetime


class OIDCAuthenticator:
    """Standards-based bearer-token verifier using an issuer JWKS endpoint."""

    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str,
        allowed_algorithms: tuple[str, ...] = ("RS256",),
        jwks_cache_seconds: int = 300,
        fetcher: JWKSFetcher | None = None,
    ) -> None:
        self._issuer = issuer.rstrip("/")
        self._audience = audience
        self._jwks_url = jwks_url
        self._allowed_algorithms = allowed_algorithms
        self._jwks_cache_seconds = jwks_cache_seconds
        self._fetcher = fetcher or self._fetch_jwks
        self._cache: _JWKSCache | None = None
        self._cache_lock = asyncio.Lock()

    async def _fetch_jwks(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
            response = await client.get(self._jwks_url)
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("JWKS payload must be an object")
        return payload

    async def _keys(self, *, force: bool = False) -> dict[str, Any]:
        now = datetime.now(UTC)
        if not force and self._cache is not None and self._cache.expires_at > now:
            return self._cache.keys
        async with self._cache_lock:
            now = datetime.now(UTC)
            if not force and self._cache is not None and self._cache.expires_at > now:
                return self._cache.keys
            try:
                payload = await self._fetcher()
            except Exception as exc:
                raise ApiError(
                    status_code=503,
                    code="AUTH_PROVIDER_UNAVAILABLE",
                    message="Managed authentication is temporarily unavailable.",
                ) from exc
            raw_keys = payload.get("keys")
            if not isinstance(raw_keys, list):
                raise ApiError(
                    status_code=503,
                    code="AUTH_PROVIDER_INVALID_JWKS",
                    message="Managed authentication key configuration is invalid.",
                )
            keys: dict[str, Any] = {}
            for item in raw_keys:
                if not isinstance(item, dict):
                    continue
                kid = item.get("kid")
                if isinstance(kid, str) and kid:
                    keys[kid] = item
            self._cache = _JWKSCache(
                keys=keys,
                expires_at=now + timedelta(seconds=self._jwks_cache_seconds),
            )
            return keys

    async def _key_for_token(self, token: str) -> Any:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise self._invalid_auth() from exc
        alg = header.get("alg")
        kid = header.get("kid")
        if alg not in self._allowed_algorithms or not isinstance(kid, str) or not kid:
            raise self._invalid_auth()

        keys = await self._keys()
        jwk = keys.get(kid)
        if jwk is None:
            keys = await self._keys(force=True)
            jwk = keys.get(kid)
        if not isinstance(jwk, dict):
            raise self._invalid_auth()
        try:
            return RSAAlgorithm.from_jwk(jwk)
        except (TypeError, ValueError) as exc:
            raise self._invalid_auth() from exc

    @staticmethod
    def _invalid_auth() -> ApiError:
        return ApiError(
            status_code=401,
            code="INVALID_AUTHENTICATION",
            message="Authentication credentials are invalid.",
        )

    async def authenticate(self, request: Request) -> AuthPrincipal:
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise ApiError(
                status_code=401,
                code="AUTHENTICATION_REQUIRED",
                message="Authentication is required.",
            )
        key = await self._key_for_token(token)
        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=list(self._allowed_algorithms),
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iss", "sub", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise self._invalid_auth() from exc

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 255:
            raise self._invalid_auth()
        email_value = claims.get("email")
        email = email_value if isinstance(email_value, str) and len(email_value) <= 320 else None
        verified_value = claims.get("email_verified")
        email_verified = verified_value if isinstance(verified_value, bool) else None
        if email_verified is not True:
            email = None
        return AuthPrincipal(
            issuer=self._issuer,
            subject=subject,
            email=email,
            email_verified=email_verified,
        )
