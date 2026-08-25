from __future__ import annotations

import pytest

from nomadgrid.journeys.fake import FakeRoutingProvider
from nomadgrid.journeys.provider import (
    RouteMatrixResult,
    RoutePoint,
    RouteRequest,
    RouteResult,
    RoutingProviderError,
    VehicleRoutingProfile,
)
from nomadgrid.journeys.resilient import FailoverRoutingProvider


class FailingRoutingProvider:
    name = "failing"
    version = "1"
    supports_vehicle_constraints = False

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        del request
        raise RoutingProviderError("primary unavailable")

    async def calculate_matrix(
        self,
        points: tuple[RoutePoint, ...],
        vehicle: VehicleRoutingProfile | None = None,
    ) -> RouteMatrixResult:
        del points, vehicle
        raise RoutingProviderError("primary unavailable")


@pytest.mark.asyncio
async def test_failover_provider_uses_next_provider_for_route_and_matrix() -> None:
    provider = FailoverRoutingProvider((FailingRoutingProvider(), FakeRoutingProvider()))
    origin = RoutePoint(latitude=12.0, longitude=77.0)
    destination = RoutePoint(latitude=12.1, longitude=77.1)

    route = await provider.calculate_route(RouteRequest(origin=origin, destination=destination))
    assert route.provider == "fake"
    assert route.distance_m > 0

    matrix = await provider.calculate_matrix((origin, destination))
    assert matrix.provider == "fake"
    assert matrix.distances_m[0][1] is not None
    assert matrix.distances_m[0][1] > 0
