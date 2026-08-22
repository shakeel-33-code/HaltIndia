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
    assert "ROUTING_PROVIDER" in message
    assert "OBJECT_STORAGE_PROVIDER" in message
    assert "wildcard CORS" in message


def _reviewed_production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "NOMADGRID_ENV": "production",
        "AUTH_MODE": "oidc",
        "OIDC_ISSUER": "https://identity.example.test",
        "OIDC_AUDIENCE": "nomadgrid-api",
        "OIDC_JWKS_URL": "https://identity.example.test/.well-known/jwks.json",
        "OIDC_ALLOWED_ALGORITHMS": "RS256",
        "PAYMENT_PROVIDER": "razorpay",
        "RAZORPAY_KEY_ID": "rzp_test_key",
        "RAZORPAY_KEY_SECRET": "secret",
        "RAZORPAY_WEBHOOK_SECRET": "webhook",
        "ROUTING_PROVIDER": "osrm",
        "ROUTING_OSRM_BASE_URL": "https://routing.example.test",
        "OBJECT_STORAGE_PROVIDER": "s3",
        "OBJECT_STORAGE_BUCKET": "nomadgrid-private",
        "CORS_ALLOWED_ORIGINS": "https://app.example.test",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_accepts_complete_reviewed_configuration() -> None:
    validate_production_configuration(_reviewed_production_settings())


def test_production_rejects_non_https_routing_endpoint() -> None:
    with pytest.raises(RuntimeError, match="ROUTING_OSRM_BASE_URL must be HTTPS"):
        validate_production_configuration(
            _reviewed_production_settings(ROUTING_OSRM_BASE_URL="http://routing.example.test")
        )


def test_enabled_production_pilot_requires_complete_valid_corridor() -> None:
    incomplete = _reviewed_production_settings(PILOT_ENABLED=True)
    with pytest.raises(RuntimeError, match="complete corridor configuration"):
        validate_production_configuration(incomplete)

    invalid_bounds = _reviewed_production_settings(
        PILOT_ENABLED=True,
        PILOT_CORRIDOR_CODE="pilot-a",
        PILOT_CORRIDOR_NAME="Reviewed pilot corridor",
        PILOT_MIN_LATITUDE=13.0,
        PILOT_MIN_LONGITUDE=77.7,
        PILOT_MAX_LATITUDE=12.9,
        PILOT_MAX_LONGITUDE=77.6,
    )
    with pytest.raises(RuntimeError, match="valid bounding box"):
        validate_production_configuration(invalid_bounds)

    complete = _reviewed_production_settings(
        PILOT_ENABLED=True,
        PILOT_CORRIDOR_CODE="pilot-a",
        PILOT_CORRIDOR_NAME="Reviewed pilot corridor",
        PILOT_MIN_LATITUDE=12.9,
        PILOT_MIN_LONGITUDE=77.5,
        PILOT_MAX_LATITUDE=13.1,
        PILOT_MAX_LONGITUDE=77.8,
    )
    validate_production_configuration(complete)
