from __future__ import annotations

from urllib.parse import urlparse

from nomadgrid.shared.config import Settings


def validate_production_configuration(settings: Settings) -> None:
    """Fail closed on combinations that are unsafe for a production process."""

    if not settings.is_production:
        return

    errors: list[str] = []
    if settings.auth_mode.lower() != "oidc":
        errors.append("AUTH_MODE must be oidc in production")
    if not settings.oidc_issuer or not settings.oidc_audience or not settings.oidc_jwks_url:
        errors.append("OIDC issuer, audience and JWKS URL are required in production")
    if settings.oidc_jwks_url:
        parsed = urlparse(settings.oidc_jwks_url)
        if parsed.scheme != "https" or not parsed.netloc:
            errors.append("OIDC_JWKS_URL must be HTTPS in production")
    if settings.payment_provider.lower() == "fake":
        errors.append("fake payments are forbidden in production")
    if settings.routing_provider.lower() == "fake":
        errors.append("fake routing is forbidden in production")
    if settings.object_storage_provider.lower() != "s3":
        errors.append("OBJECT_STORAGE_PROVIDER must be s3 in production")
    if not settings.object_storage_bucket:
        errors.append("OBJECT_STORAGE_BUCKET is required in production")
    if any(origin == "*" for origin in settings.cors_origins):
        errors.append("wildcard CORS is forbidden in production")
    if not settings.oidc_algorithms or any(alg != "RS256" for alg in settings.oidc_algorithms):
        errors.append("production OIDC algorithms must be the reviewed RS256 allowlist")
    if settings.payment_provider.lower() == "razorpay" and (
        not settings.razorpay_key_id
        or not settings.razorpay_key_secret
        or not settings.razorpay_webhook_secret
    ):
        errors.append("Razorpay configuration is incomplete")
    if settings.pilot_enabled:
        pilot_values = (
            settings.pilot_corridor_code,
            settings.pilot_corridor_name,
            settings.pilot_min_latitude,
            settings.pilot_min_longitude,
            settings.pilot_max_latitude,
            settings.pilot_max_longitude,
        )
        if any(value is None for value in pilot_values):
            errors.append("enabled production pilot requires complete corridor configuration")
        elif (
            settings.pilot_min_latitude >= settings.pilot_max_latitude
            or settings.pilot_min_longitude >= settings.pilot_max_longitude
        ):
            errors.append("pilot corridor bounds must define a valid bounding box")

    if errors:
        raise RuntimeError("Unsafe production configuration: " + "; ".join(errors))
