from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Request
from jwt.algorithms import RSAAlgorithm

from nomadgrid.identity.oidc import OIDCAuthenticator
from nomadgrid.shared.errors import ApiError

ISSUER = "https://identity.example.test"
AUDIENCE = "nomadgrid-api"


def _request(token: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/v1/me",
            "headers": [(b"authorization", f"Bearer {token}".encode())],
            "client": ("127.0.0.1", 1234),
            "server": ("testserver", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def _token_and_jwks(
    *, email_verified: bool = True, audience: str = AUDIENCE
) -> tuple[str, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    public_jwk.update({"kid": "key-1", "alg": "RS256", "use": "sig"})
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": "oidc-user-1",
            "aud": audience,
            "exp": now + timedelta(minutes=5),
            "iat": now,
            "email": "verified@example.test",
            "email_verified": email_verified,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "key-1"},
    )
    return token, {"keys": [public_jwk]}


@pytest.mark.asyncio
async def test_oidc_validates_signature_claims_and_verified_email() -> None:
    token, jwks = _token_and_jwks()

    async def fetcher() -> dict[str, Any]:
        return jwks

    authenticator = OIDCAuthenticator(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_url=f"{ISSUER}/.well-known/jwks.json",
        fetcher=fetcher,
    )
    principal = await authenticator.authenticate(_request(token))
    assert principal.issuer == ISSUER
    assert principal.subject == "oidc-user-1"
    assert principal.email == "verified@example.test"
    assert principal.email_verified is True


@pytest.mark.asyncio
async def test_oidc_does_not_trust_unverified_email() -> None:
    token, jwks = _token_and_jwks(email_verified=False)

    async def fetcher() -> dict[str, Any]:
        return jwks

    authenticator = OIDCAuthenticator(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_url=f"{ISSUER}/jwks",
        fetcher=fetcher,
    )
    principal = await authenticator.authenticate(_request(token))
    assert principal.email is None
    assert principal.email_verified is False


@pytest.mark.asyncio
async def test_oidc_rejects_wrong_audience() -> None:
    token, jwks = _token_and_jwks(audience="different-api")

    async def fetcher() -> dict[str, Any]:
        return jwks

    authenticator = OIDCAuthenticator(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_url=f"{ISSUER}/jwks",
        fetcher=fetcher,
    )
    with pytest.raises(ApiError) as exc_info:
        await authenticator.authenticate(_request(token))
    assert exc_info.value.code == "INVALID_AUTHENTICATION"
