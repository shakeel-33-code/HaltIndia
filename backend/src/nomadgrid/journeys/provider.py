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


@dataclass(frozen=True, slots=True)
class RouteMatrixResult:
    points: tuple[RoutePoint, ...]
    distances_m: tuple[tuple[int | None, ...], ...]
    durations_s: tuple[tuple[int | None, ...], ...]
    provider: str
    provider_version: str


class RoutingProviderError(RuntimeError):
    pass


class RoutingProvider(Protocol):
    name: str
    version: str
    supports_vehicle_constraints: bool

    async def calculate_route(self, request: RouteRequest) -> RouteResult: ...

    async def calculate_matrix(
        self,
        points: tuple[RoutePoint, ...],
        vehicle: VehicleRoutingProfile | None = None,
    ) -> RouteMatrixResult: ...


class UnconfiguredRoutingProvider:
    name = "unconfigured"
    version = "0"
    supports_vehicle_constraints = False

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        del request
        raise RoutingProviderError("Routing provider is not configured")

    async def calculate_matrix(
        self,
        points: tuple[RoutePoint, ...],
        vehicle: VehicleRoutingProfile | None = None,
    ) -> RouteMatrixResult:
        del points, vehicle
        raise RoutingProviderError("Routing provider is not configured")
