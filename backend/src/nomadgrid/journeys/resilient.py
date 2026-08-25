from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

import redis.asyncio as redis

from nomadgrid.journeys.provider import (
    RouteMatrixResult,
    RoutePoint,
    RouteRequest,
    RouteResult,
    RoutingProvider,
    RoutingProviderError,
    VehicleRoutingProfile,
)


class FailoverRoutingProvider:
    def __init__(self, providers: tuple[RoutingProvider, ...]) -> None:
        if not providers:
            raise ValueError("at least one routing provider is required")
        self._providers = providers
        self.name = "+".join(provider.name for provider in providers)
        self.version = "+".join(provider.version for provider in providers)
        self.supports_vehicle_constraints = any(
            provider.supports_vehicle_constraints for provider in providers
        )

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        last_error: RoutingProviderError | None = None
        for provider in self._providers:
            try:
                return await provider.calculate_route(request)
            except RoutingProviderError as exc:
                last_error = exc
        raise RoutingProviderError("all routing providers failed") from last_error

    async def calculate_matrix(
        self,
        points: tuple[RoutePoint, ...],
        vehicle: VehicleRoutingProfile | None = None,
    ) -> RouteMatrixResult:
        last_error: RoutingProviderError | None = None
        for provider in self._providers:
            try:
                return await provider.calculate_matrix(points, vehicle)
            except RoutingProviderError as exc:
                last_error = exc
        raise RoutingProviderError("all routing providers failed") from last_error


class CachedRoutingProvider:
    def __init__(
        self,
        provider: RoutingProvider,
        *,
        valkey_url: str,
        ttl_seconds: int = 900,
    ) -> None:
        self._provider = provider
        self._ttl_seconds = ttl_seconds
        self._redis: redis.Redis = redis.from_url(  # type: ignore[no-untyped-call]
            valkey_url,
            encoding="utf-8",
            decode_responses=True,
        )
        self.name = provider.name
        self.version = provider.version
        self.supports_vehicle_constraints = provider.supports_vehicle_constraints

    @staticmethod
    def _digest(kind: str, value: object) -> str:
        raw = json.dumps(value, separators=(",", ":"), sort_keys=True, default=str)
        return hashlib.sha256(f"{kind}:{raw}".encode()).hexdigest()

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        key = "nomadgrid:routing:route:" + self._digest("route", asdict(request))
        try:
            cached = await self._redis.get(key)
        except redis.RedisError:
            cached = None
        if cached:
            try:
                value = json.loads(cached)
                return RouteResult(
                    coordinates=tuple(RoutePoint(**point) for point in value["coordinates"]),
                    distance_m=int(value["distance_m"]),
                    duration_s=int(value["duration_s"]),
                    provider=str(value["provider"]),
                    provider_version=str(value["provider_version"]),
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                pass
        result = await self._provider.calculate_route(request)
        payload = {
            "coordinates": [asdict(point) for point in result.coordinates],
            "distance_m": result.distance_m,
            "duration_s": result.duration_s,
            "provider": result.provider,
            "provider_version": result.provider_version,
        }
        try:
            await self._redis.set(key, json.dumps(payload, separators=(",", ":")), ex=self._ttl_seconds)
        except redis.RedisError:
            pass
        return result

    async def calculate_matrix(
        self,
        points: tuple[RoutePoint, ...],
        vehicle: VehicleRoutingProfile | None = None,
    ) -> RouteMatrixResult:
        request_value = {
            "points": [asdict(point) for point in points],
            "vehicle": asdict(vehicle) if vehicle is not None else None,
        }
        key = "nomadgrid:routing:matrix:" + self._digest("matrix", request_value)
        try:
            cached = await self._redis.get(key)
        except redis.RedisError:
            cached = None
        if cached:
            try:
                value = json.loads(cached)
                return RouteMatrixResult(
                    points=points,
                    distances_m=tuple(tuple(item for item in row) for row in value["distances_m"]),
                    durations_s=tuple(tuple(item for item in row) for row in value["durations_s"]),
                    provider=str(value["provider"]),
                    provider_version=str(value["provider_version"]),
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                pass
        result = await self._provider.calculate_matrix(points, vehicle)
        payload = {
            "distances_m": result.distances_m,
            "durations_s": result.durations_s,
            "provider": result.provider,
            "provider_version": result.provider_version,
        }
        try:
            await self._redis.set(key, json.dumps(payload, separators=(",", ":")), ex=self._ttl_seconds)
        except redis.RedisError:
            pass
        return result

    async def aclose(self) -> None:
        await self._redis.aclose()
