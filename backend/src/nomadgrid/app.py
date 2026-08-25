from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from nomadgrid.activation.router import admin_router as activation_admin_router
from nomadgrid.activation.router import public_router as activation_public_router
from nomadgrid.billing.router import admin_router as billing_admin_router
from nomadgrid.billing.router import me_router as billing_me_router
from nomadgrid.billing.router import public_router as billing_public_router
from nomadgrid.commercial.provider import ManualExternalPayoutProvider, PayoutProvider
from nomadgrid.commercial.router import admin_router as commercial_admin_router
from nomadgrid.commercial.router import host_router as commercial_host_router
from nomadgrid.commercial.router import me_router as commercial_me_router
from nomadgrid.community.membership import router as community_membership_router
from nomadgrid.community.router import admin_router as community_admin_router
from nomadgrid.community.router import me_router as community_me_router
from nomadgrid.community.router import public_router as community_public_router
from nomadgrid.economics.router import admin_router as economics_admin_router
from nomadgrid.evidence.router import admin_router as evidence_admin_router
from nomadgrid.evidence.router import me_router as evidence_me_router
from nomadgrid.field_pilot.router import router as field_pilot_admin_router
from nomadgrid.identity.auth import Authenticator, DevelopmentHeaderAuthenticator, UnconfiguredManagedAuthenticator
from nomadgrid.identity.oidc import OIDCAuthenticator
from nomadgrid.identity.router import router as identity_router
from nomadgrid.inventory.router import hold_router, host_router, public_router
from nomadgrid.journeys.advanced_router import router as journey_advanced_router
from nomadgrid.journeys.fake import FakeRoutingProvider
from nomadgrid.journeys.osrm import OSRMRoutingProvider
from nomadgrid.journeys.provider import RoutingProvider, UnconfiguredRoutingProvider
from nomadgrid.journeys.resilient import CachedRoutingProvider, FailoverRoutingProvider
from nomadgrid.journeys.router import admin_router as journey_admin_router
from nomadgrid.journeys.router import me_router as journey_me_router
from nomadgrid.launch.router import admin_router as launch_admin_router
from nomadgrid.launch.router import public_router as launch_public_router
from nomadgrid.listings.router import admin_router as listing_admin_router
from nomadgrid.listings.router import router as listings_router
from nomadgrid.media.local import LocalObjectStorageProvider
from nomadgrid.media.provider import ObjectStorageProvider
from nomadgrid.media.router import local_router as media_local_router
from nomadgrid.media.router import public_router as media_public_router
from nomadgrid.media.router import router as media_router
from nomadgrid.media.s3 import S3ObjectStorageProvider
from nomadgrid.membership.router import admin_router as membership_admin_router
from nomadgrid.membership.router import me_router as membership_me_router
from nomadgrid.membership.router import public_router as membership_public_router
from nomadgrid.membership.router import retention_router
from nomadgrid.messaging.router import router as messaging_router
from nomadgrid.notifications.router import router as notifications_router
from nomadgrid.operations.router import public_router as operations_public_router
from nomadgrid.operations.router import router as operations_admin_router
from nomadgrid.payments.fake import FakePaymentProvider
from nomadgrid.payments.provider import PaymentProvider, UnconfiguredPaymentProvider
from nomadgrid.payments.razorpay import RazorpayPaymentProvider
from nomadgrid.payments.router import admin_router as payment_admin_router
from nomadgrid.payments.router import router as payments_router
from nomadgrid.payments.router import webhook_router as payment_webhook_router
from nomadgrid.pilot.router import admin_router as pilot_admin_router
from nomadgrid.pilot.router import me_router as pilot_me_router
from nomadgrid.pilot.router import public_router as pilot_public_router
from nomadgrid.policy.router import admin_router as policy_admin_router
from nomadgrid.policy.router import public_router as policy_public_router
from nomadgrid.pricing.router import router as pricing_router
from nomadgrid.professional.finance_router import router as professional_finance_router
from nomadgrid.professional.inventory_router import router as professional_inventory_router
from nomadgrid.professional.router import router as professional_host_router
from nomadgrid.profiles.router import router as profiles_router
from nomadgrid.programs.router import admin_router as program_admin_router
from nomadgrid.programs.router import me_router as program_me_router
from nomadgrid.programs.router import public_router as program_public_router
from nomadgrid.properties.router import router as properties_router
from nomadgrid.reviews.router import admin_router as review_admin_router
from nomadgrid.reviews.router import host_router as review_host_router
from nomadgrid.reviews.router import me_router as review_me_router
from nomadgrid.reviews.router import public_router as review_public_router
from nomadgrid.reviews.router import stay_public_router as stay_review_public_router
from nomadgrid.reviews.router import traveller_router as review_traveller_router
from nomadgrid.route_services.router import admin_router as route_service_admin_router
from nomadgrid.route_services.router import me_router as route_service_me_router
from nomadgrid.route_services.router import public_router as route_service_public_router
from nomadgrid.safety.router import admin_router as safety_admin_router
from nomadgrid.safety.router import me_router as safety_me_router
from nomadgrid.safety.router import public_router as safety_public_router
from nomadgrid.search.router import compatibility_router
from nomadgrid.search.router import router as search_router
from nomadgrid.shared.config import Settings, get_settings
from nomadgrid.shared.database import create_database_engine, create_session_factory
from nomadgrid.shared.errors import ApiError, api_exception_handler, unexpected_exception_handler, validation_exception_handler
from nomadgrid.shared.health import router as health_router
from nomadgrid.shared.logging import configure_logging
from nomadgrid.shared.middleware import RequestContextMiddleware
from nomadgrid.shared.observability import configure_observability
from nomadgrid.shared.production_config import validate_production_configuration
from nomadgrid.shared.rate_limit import RateLimitMiddleware
from nomadgrid.stays.booking_bridge import host_router as booking_host_router
from nomadgrid.stays.booking_bridge import router as bookings_router
from nomadgrid.stays.media import public_router as stay_media_public_router
from nomadgrid.stays.media import router as stay_media_router
from nomadgrid.stays.router import admin_router as stay_admin_router
from nomadgrid.stays.router import host_router as stay_host_router
from nomadgrid.stays.router import public_router as stay_public_router
from nomadgrid.vehicles.router import router as vehicles_router


class MetaResponse(BaseModel):
    service: str
    api_version: str
    environment: str


def _default_authenticator(settings: Settings) -> Authenticator:
    mode = settings.auth_mode.lower()
    if mode == "development":
        if not settings.is_nonproduction:
            raise RuntimeError("Development authentication cannot run outside non-production environments")
        return DevelopmentHeaderAuthenticator()
    if mode == "oidc":
        if not settings.oidc_issuer or not settings.oidc_audience or not settings.oidc_jwks_url:
            return UnconfiguredManagedAuthenticator()
        return OIDCAuthenticator(
            issuer=settings.oidc_issuer,
            audience=settings.oidc_audience,
            jwks_url=settings.oidc_jwks_url,
            allowed_algorithms=settings.oidc_algorithms,
            jwks_cache_seconds=settings.oidc_jwks_cache_seconds,
        )
    return UnconfiguredManagedAuthenticator()


def _default_payment_provider(settings: Settings) -> PaymentProvider:
    mode = settings.payment_provider.lower()
    if mode == "fake":
        if not settings.is_nonproduction:
            raise RuntimeError("Fake payments cannot run outside non-production environments")
        return FakePaymentProvider(settings.fake_payment_secret)
    if mode == "razorpay":
        if not settings.razorpay_key_id or not settings.razorpay_key_secret or not settings.razorpay_webhook_secret:
            return UnconfiguredPaymentProvider()
        return RazorpayPaymentProvider(
            key_id=settings.razorpay_key_id,
            key_secret=settings.razorpay_key_secret,
            webhook_secret=settings.razorpay_webhook_secret,
        )
    return UnconfiguredPaymentProvider()


def _default_routing_provider(settings: Settings) -> RoutingProvider:
    mode = settings.routing_provider.lower()
    if mode == "fake":
        if not settings.is_nonproduction:
            raise RuntimeError("Fake routing cannot run in production")
        base: RoutingProvider = FakeRoutingProvider()
    elif mode == "osrm" and settings.routing_osrm_base_url:
        providers: list[RoutingProvider] = [
            OSRMRoutingProvider(
                base_url=settings.routing_osrm_base_url,
                profile=settings.routing_osrm_profile,
                timeout_seconds=settings.routing_timeout_seconds,
            )
        ]
        if settings.routing_osrm_fallback_base_url:
            providers.append(
                OSRMRoutingProvider(
                    base_url=settings.routing_osrm_fallback_base_url,
                    profile=settings.routing_osrm_profile,
                    timeout_seconds=settings.routing_timeout_seconds,
                )
            )
        base = providers[0] if len(providers) == 1 else FailoverRoutingProvider(tuple(providers))
    else:
        return UnconfiguredRoutingProvider()
    if settings.routing_cache_enabled:
        return CachedRoutingProvider(base, valkey_url=settings.valkey_url, ttl_seconds=settings.routing_cache_ttl_seconds)
    return base


def _default_object_storage_provider(settings: Settings) -> ObjectStorageProvider:
    mode = settings.object_storage_provider.lower()
    if mode == "local":
        if not settings.is_nonproduction:
            raise RuntimeError("Local object storage cannot run in production")
        return LocalObjectStorageProvider()
    if mode == "s3" and settings.object_storage_bucket:
        return S3ObjectStorageProvider(
            bucket=settings.object_storage_bucket,
            region=settings.object_storage_region,
            endpoint_url=settings.object_storage_endpoint_url,
            public_base_url=settings.object_storage_public_base_url,
        )
    raise RuntimeError("Object storage provider is not configured")


async def _close_optional_provider(provider: object) -> None:
    closer: Any = getattr(provider, "aclose", None)
    if closer is not None:
        await closer()


def create_app(
    authenticator: Authenticator | None = None,
    payment_provider: PaymentProvider | None = None,
    object_storage_provider: ObjectStorageProvider | None = None,
    routing_provider: RoutingProvider | None = None,
    payout_provider: PayoutProvider | None = None,
) -> FastAPI:
    settings = get_settings()
    validate_production_configuration(settings)
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db_engine = create_database_engine(settings)
        app.state.session_factory = create_session_factory(app.state.db_engine)
        app.state.authenticator = authenticator or _default_authenticator(settings)
        app.state.payment_provider = payment_provider or _default_payment_provider(settings)
        app.state.payout_provider = payout_provider or ManualExternalPayoutProvider()
        app.state.routing_provider = routing_provider or _default_routing_provider(settings)
        app.state.object_storage_provider = object_storage_provider or _default_object_storage_provider(settings)
        try:
            yield
        finally:
            await _close_optional_provider(app.state.routing_provider)
            await app.state.db_engine.dispose()

    app = FastAPI(
        title="NomadGrid API",
        version="0.28.0",
        description="Production-oriented API foundation for NomadGrid.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        allow_headers=[
            "Accept", "Authorization", "Content-Type", "X-Correlation-ID",
            "X-Dev-Auth-Email", "X-Dev-Auth-Subject", "X-Idempotency-Key",
            "X-Request-ID", "X-Razorpay-Signature", "X-Razorpay-Event-Id",
        ],
    )
    app.add_exception_handler(ApiError, api_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)
    app.include_router(health_router)
    app.include_router(identity_router)
    app.include_router(profiles_router)
    app.include_router(vehicles_router)
    app.include_router(properties_router)
    app.include_router(listings_router)
    app.include_router(listing_admin_router)
    app.include_router(media_router)
    app.include_router(media_public_router)
    app.include_router(media_local_router)
    app.include_router(pricing_router)
    app.include_router(search_router)
    app.include_router(compatibility_router)
    app.include_router(host_router)
    app.include_router(public_router)
    app.include_router(hold_router)
    app.include_router(bookings_router)
    app.include_router(booking_host_router)
    app.include_router(payments_router)
    app.include_router(payment_webhook_router)
    app.include_router(payment_admin_router)
    app.include_router(commercial_me_router)
    app.include_router(commercial_host_router)
    app.include_router(commercial_admin_router)
    app.include_router(economics_admin_router)
    app.include_router(review_traveller_router)
    app.include_router(review_host_router)
    app.include_router(review_public_router)
    app.include_router(stay_review_public_router)
    app.include_router(review_me_router)
    app.include_router(review_admin_router)
    app.include_router(messaging_router)
    app.include_router(notifications_router)
    app.include_router(route_service_public_router)
    app.include_router(route_service_me_router)
    app.include_router(route_service_admin_router)
    app.include_router(community_public_router)
    app.include_router(community_me_router)
    app.include_router(community_membership_router)
    app.include_router(community_admin_router)
    app.include_router(program_public_router)
    app.include_router(program_me_router)
    app.include_router(program_admin_router)
    app.include_router(stay_public_router)
    app.include_router(stay_host_router)
    app.include_router(stay_admin_router)
    app.include_router(stay_media_router)
    app.include_router(stay_media_public_router)
    app.include_router(journey_me_router)
    app.include_router(journey_admin_router)
    app.include_router(journey_advanced_router)
    app.include_router(membership_public_router)
    app.include_router(membership_me_router)
    app.include_router(retention_router)
    app.include_router(membership_admin_router)
    app.include_router(professional_host_router)
    app.include_router(professional_inventory_router)
    app.include_router(professional_finance_router)
    app.include_router(operations_public_router)
    app.include_router(operations_admin_router)
    app.include_router(safety_me_router)
    app.include_router(safety_public_router)
    app.include_router(safety_admin_router)
    app.include_router(billing_public_router)
    app.include_router(billing_me_router)
    app.include_router(billing_admin_router)
    app.include_router(launch_public_router)
    app.include_router(launch_admin_router)
    app.include_router(field_pilot_admin_router)
    app.include_router(pilot_public_router)
    app.include_router(pilot_me_router)
    app.include_router(pilot_admin_router)
    app.include_router(activation_public_router)
    app.include_router(activation_admin_router)
    app.include_router(evidence_me_router)
    app.include_router(evidence_admin_router)
    app.include_router(policy_public_router)
    app.include_router(policy_admin_router)

    @app.get("/v1/meta", response_model=MetaResponse, tags=["meta"], operation_id="getMeta")
    async def meta() -> MetaResponse:
        return MetaResponse(service="nomadgrid-api", api_version="v1", environment=settings.environment)

    configure_observability(app, settings)
    return app


app = create_app()
