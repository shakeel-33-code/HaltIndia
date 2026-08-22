from __future__ import annotations

import re
from uuid import uuid4

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from structlog.contextvars import bind_contextvars, clear_contextvars

_SAFE_ID = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")
logger = structlog.get_logger(__name__)


def _safe_or_new(value: str | None) -> str:
    if value and _SAFE_ID.fullmatch(value):
        return value
    return str(uuid4())


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        clear_contextvars()
        request_id = _safe_or_new(request.headers.get("x-request-id"))
        correlation_id = _safe_or_new(request.headers.get("x-correlation-id"))
        request.state.request_id = request_id
        request.state.correlation_id = correlation_id
        bind_contextvars(request_id=request_id, correlation_id=correlation_id)

        logger.info("request_started", method=request.method, path=request.url.path)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
        )
        clear_contextvars()
        return response
