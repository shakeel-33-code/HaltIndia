from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from nomadgrid.shared.config import get_settings
from nomadgrid.shared.database import create_database_engine
from nomadgrid.shared.errors import unexpected_exception_handler, validation_exception_handler
from nomadgrid.shared.health import router as health_router
from nomadgrid.shared.logging import configure_logging
from nomadgrid.shared.middleware import RequestContextMiddleware


class MetaResponse(BaseModel):
    service: str
    api_version: str
    environment: str


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db_engine = create_database_engine(settings)
        try:
            yield
        finally:
            await app.state.db_engine.dispose()

    app = FastAPI(
        title="NomadGrid API",
        version="0.1.0",
        description="Production-oriented API foundation for NomadGrid.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "HEAD", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "X-Request-ID", "X-Correlation-ID"],
    )
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)
    app.include_router(health_router)

    @app.get("/v1/meta", response_model=MetaResponse, tags=["meta"], operation_id="getMeta")
    async def meta() -> MetaResponse:
        return MetaResponse(
            service="nomadgrid-api",
            api_version="v1",
            environment=settings.environment,
        )

    return app


app = create_app()
