from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

from nomadgrid.journeys.provider import RoutePoint, RouteRequest, RouteResult


class FakeRoutingProvider:
    name = "fake"
    version = "1"

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        points = (request.origin, *request.waypoints, request.destination)
        distance = sum(
            _haversine_m(a, b) for a, b in zip(points, points[1:], strict=False)
        )
        speed_mps = 16.67
        return RouteResult(
            coordinates=tuple(points),
            distance_m=max(1, round(distance)),
            duration_s=max(1, round(distance / speed_mps)),
            provider=self.name,
            provider_version=self.version,
        )


def _haversine_m(a: RoutePoint, b: RoutePoint) -> float:
    radius_m = 6_371_000.0
    lat1 = radians(a.latitude)
    lat2 = radians(b.latitude)
    dlat = lat2 - lat1
    dlon = radians(b.longitude - a.longitude)
    hav = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * radius_m * asin(sqrt(hav))
