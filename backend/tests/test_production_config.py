from __future__ import annotations

import pytest

from nomadgrid.shared.config import Settings
from nomadgrid.shared.production_config import validate_production_configuration


def test_local_configuration_is_not_subject_to_production_gate() -> None:
    validate_production_configuration(Settings(NOMADGRID_ENV="local"))


def test_production_rejects_development_trust_boundaries() -> None:
    settings = Settings(
        NOMADGRID_ENV="production",
        AUTH_MODE="development",
        PAYMENT_PROVIDER="fake",
        ROUTING_PROVIDER="fake",
        OBJECT_STORAGE_PROVIDER="local",
        CORS_ALLOWED_ORIGINS="*",
    )
    with pytest.raises(RuntimeError) as exc_info:
        validate_production_configuration(settings)
    message = str(exc_info.value)
    assert "AUTH_MODE" in message
    assert "fake payments" in message
    assert "fake routing" in message
    assert "OBJECT_STORAGE_PROVIDER" in message
    assert "wildcard CORS" in message


def test_production_accepts_complete_reviewed_configuration() -> None:
    settings = Settings(
        NOMADGRID_ENV="production",
        AUTH_MODE="oidc",
        OIDC_ISSUER="https://identity.example.test",
        OIDC_AUDIENCE="nomadgrid-api",
        OIDC_JWKS_URL="https://identity.example.test/.well-known/jwks.json",
        OIDC_ALLOWED_ALGORITHMS="RS256",
        PAYMENT_PROVIDER="razorpay",
        RAZORPAY_KEY_ID="rzp_test_key",
        RAZORPAY_KEY_SECRET="secret",
        RAZORPAY_WEBHOOK_SECRET="webhook",
        ROUTING_PROVIDER="unconfigured",
        OBJECT_STORAGE_PROVIDER="s3",
        OBJECT_STORAGE_BUCKET="nomadgrid-private",
        CORS_ALLOWED_ORIGINS="https://app.example.test",
    )
    validate_production_configuration(settings)
