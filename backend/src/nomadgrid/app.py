from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from nomadgrid.bookings.router import host_router as booking_host_router
from nomadgrid.bookings.router import router as bookings_router
from nomadgrid.identity.auth import (
    Authenticator,
    DevelopmentHeaderAuthenticator,
    UnconfiguredManagedAuthenticator,
)
from nomadgrid.identity.router import router as identity_router
from nomadgrid.inventory.router import hold_router, host_router, public_router
from nomadgrid.listings.router import admin_router as listing_admin_router
from nomadgrid.listings.router import router as listings_router
from nomadgrid.messaging.router import router as messaging_router
from nomadgrid.notifications.router import router as notifications_router
from nomadgrid.payments.fake import FakePaymentProvider
from nomadgrid.payments.provider import PaymentProvider, UnconfiguredPaymentProvider
from nomadgrid.payments.razorpay import RazorpayPaymentProvider
from nomadgrid.payments.router import admin_router as payment_admin_router
from nomadgrid.payments.router import router as payments_router
from nomadgrid.payments.router import webhook_router as payment_webhook_router
from nomadgrid.pricing.router import router as pricing_router
from nomadgrid.profiles.router import router as profiles_router
from nomadgrid.properties.router import router as properties_router
from nomadgrid.reviews.router import admin_router as review_admin_router
from nomadgrid.reviews.router import host_router as review_host_router
from nomadgrid.reviews.router import me_router as review_me_router
from nomadgrid.reviews.router import public_router as review_public_router
from nomadgrid.reviews.router import traveller_router as review_traveller_router
from nomadgrid.search.router import compatibility_router
from nomadgrid.search.router import router as search_router
from nomadgrid.shared.config import Settings, get_settings
from nomadgrid.shared.database import create_database_engine, create_session_factory
from nomadgrid.shared.errors import (
    ApiError,
    api_exception_handler,
    unexpected_exception_handler,
    validation_exception_handler,
)
from nomadgrid.shared.health import router as health_router
from nomadgrid.shared.logging import configure_logging
from nomadgrid.shared.middleware import RequestContextMiddleware
from nomadgrid.vehicles.router import router as vehicles_router


class MetaResponse(BaseModel):
    service: str
    api_version: str
    environment: str


def _default_authenticator() -> Authenticator:
    settings = get_settings()
    if settings.auth_mode.lower() == "development":
        if not settings.is_nonproduction:
            raise RuntimeError(
                "Development authentication cannot run outside non-production environments"
            )
        return DevelopmentHeaderAuthenticator()
    return UnconfiguredManagedAuthenticator()


def _default_payment_provider(settings: Settings) -> PaymentProvider:
    mode = settings.payment_provider.lower()
    if mode == "fake":
        if not settings.is_nonproduction:
            raise RuntimeError("Fake payments cannot run outside non-production environments")
        return FakePaymentProvider(settings.fake_payment_secret)
    if mode == "razorpay":
        if (
            not settings.razorpay_key_id
            or not settings.razorpay_key_secret
            or not settings.razorpay_webhook_secret
        ):
            return UnconfiguredPaymentProvider()
        return RazorpayPaymentProvider(
            key_id=settings.razorpay_key_id,
            key_secret=settings.razorpay_key_secret,
            webhook_secret=settings.razorpay_webhook_secret,
        )
    return UnconfiguredPaymentProvider()


def create_app(
    authenticator: Authenticator | None = None,
    payment_provider: PaymentProvider | None = None,
) -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db_engine = create_database_engine(settings)
        app.state.session_factory = create_session_factory(app.state.db_engine)
        app.state.authenticator = authenticator or _default_authenticator()
        app.state.payment_provider = payment_provider or _default_payment_provider(settings)
        try:
            yield
        finally:
            await app.state.db_engine.dispose()

    app = FastAPI(
        title="NomadGrid API",
        version="0.8.0",
        description="Production-oriented API foundation for NomadGrid.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "X-Dev-Auth-Email",
            "X-Dev-Auth-Subject",
            "X-Idempotency-Key",
            "X-Request-ID",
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
    app.include_router(review_traveller_router)
    app.include_router(review_host_router)
    app.include_router(review_public_router)
    app.include_router(review_me_router)
    app.include_router(review_admin_router)
    app.include_router(messaging_router)
    app.include_router(notifications_router)

    @app.get("/v1/meta", response_model=MetaResponse, tags=["meta"], operation_id="getMeta")
    async def meta() -> MetaResponse:
        return MetaResponse(
            service="nomadgrid-api",
            api_version="v1",
            environment=settings.environment,
        )

    return app


app = create_app()
