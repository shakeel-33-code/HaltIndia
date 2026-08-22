from __future__ import annotations

import hashlib
import ipaddress
import time
from dataclasses import dataclass

import redis.asyncio as redis
import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from nomadgrid.shared.config import Settings
from nomadgrid.shared.errors import error_body

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RateLimitRule:
    name: str
    limit: int


def _client_ip(request: Request, trusted_proxy_cidrs: tuple[str, ...]) -> str:
    peer = request.client.host if request.client else "unknown"
    trusted = False
    try:
        peer_ip = ipaddress.ip_address(peer)
        trusted = any(peer_ip in ipaddress.ip_network(cidr) for cidr in trusted_proxy_cidrs)
    except ValueError:
        trusted = False
    if trusted:
        forwarded = request.headers.get("x-forwarded-for", "")
        candidate = forwarded.split(",", 1)[0].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass
    return peer


def _subject(request: Request, settings: Settings) -> str:
    authorization = request.headers.get("authorization")
    if authorization:
        digest = hashlib.sha256(authorization.encode()).hexdigest()[:32]
        return f"token:{digest}"
    return f"ip:{_client_ip(request, settings.trusted_proxy_networks)}"


def _rule(request: Request, settings: Settings) -> RateLimitRule | None:
    path = request.url.path
    if path.startswith("/health/"):
        return None
    if path.startswith("/v1/payments/webhooks/"):
        return RateLimitRule("webhook", 600)
    if path.startswith("/v1/search/"):
        return RateLimitRule("public", settings.rate_limit_public_per_minute)
    if path.startswith("/v1/me/") or path.startswith("/v1/admin/"):
        if any(segment in path for segment in ("payment", "refund")):
            return RateLimitRule("financial", settings.rate_limit_financial_per_minute)
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return RateLimitRule("auth-read", settings.rate_limit_authenticated_read_per_minute)
        return RateLimitRule("auth-write", settings.rate_limit_authenticated_write_per_minute)
    return RateLimitRule("public", settings.rate_limit_public_per_minute)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object, settings: Settings) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self._settings = settings
        self._redis: redis.Redis = redis.from_url(  # type: ignore[no-untyped-call]
            settings.valkey_url,
            encoding="utf-8",
            decode_responses=True,
        )

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self._settings.rate_limit_enabled:
            return await call_next(request)
        rule = _rule(request, self._settings)
        if rule is None:
            return await call_next(request)
        bucket = int(time.time() // 60)
        key = f"nomadgrid:rl:{rule.name}:{_subject(request, self._settings)}:{bucket}"
        try:
            pipeline = self._redis.pipeline(transaction=True)
            pipeline.incr(key)
            pipeline.expire(key, 90)
            count, _ = await pipeline.execute()
        except redis.RedisError:
            logger.warning("rate_limit_degraded", rule=rule.name)
            return await call_next(request)
        if int(count) <= rule.limit:
            return await call_next(request)
        request_id = getattr(request.state, "request_id", "unknown")
        return Response(
            content=__import__("json").dumps(
                error_body(
                    code="RATE_LIMITED",
                    message="Too many requests. Please retry later.",
                    request_id=request_id,
                )
            ),
            status_code=429,
            media_type="application/json",
            headers={"Retry-After": "60"},
        )
