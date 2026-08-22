from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RoutePoint:
    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class VehicleRoutingProfile:
    height_cm: int | None = None
    width_cm: int | None = None
    length_cm: int | None = None
    weight_kg: int | None = None


@dataclass(frozen=True, slots=True)
class RouteRequest:
    origin: RoutePoint
    destination: RoutePoint
    waypoints: tuple[RoutePoint, ...] = ()
    vehicle: VehicleRoutingProfile | None = None


@dataclass(frozen=True, slots=True)
class RouteResult:
    coordinates: tuple[RoutePoint, ...]
    distance_m: int
    duration_s: int
    provider: str
    provider_version: str


class RoutingProviderError(RuntimeError):
    pass


class RoutingProvider(Protocol):
    name: str
    version: str

    async def calculate_route(self, request: RouteRequest) -> RouteResult: ...


class UnconfiguredRoutingProvider:
    name = "unconfigured"
    version = "0"

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        del request
        raise RoutingProviderError("Routing provider is not configured")
