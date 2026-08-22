from __future__ import annotations

from collections.abc import Mapping

import httpx

from nomadgrid.journeys.provider import RoutePoint, RouteRequest, RouteResult, RoutingProviderError


class OSRMRoutingProvider:
    name = "osrm"
    version = "v1"

    def __init__(
        self,
        *,
        base_url: str,
        profile: str = "driving",
        timeout_seconds: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._profile = profile
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        points = (request.origin, *request.waypoints, request.destination)
        coordinates = ";".join(f"{point.longitude},{point.latitude}" for point in points)
        url = f"{self._base_url}/route/v1/{self._profile}/{coordinates}"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    url,
                    params={
                        "overview": "full",
                        "geometries": "geojson",
                        "steps": "false",
                    },
                )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RoutingProviderError("OSRM route request failed") from exc

        if not isinstance(payload, Mapping) or payload.get("code") != "Ok":
            raise RoutingProviderError("OSRM did not return a successful route")
        routes = payload.get("routes")
        if not isinstance(routes, list) or not routes:
            raise RoutingProviderError("OSRM returned no route")
        route = routes[0]
        if not isinstance(route, Mapping):
            raise RoutingProviderError("OSRM route payload is invalid")
        geometry = route.get("geometry")
        if not isinstance(geometry, Mapping) or geometry.get("type") != "LineString":
            raise RoutingProviderError("OSRM route geometry is invalid")
        raw_coordinates = geometry.get("coordinates")
        if not isinstance(raw_coordinates, list) or len(raw_coordinates) < 2:
            raise RoutingProviderError("OSRM route geometry is empty")

        parsed: list[RoutePoint] = []
        for coordinate in raw_coordinates:
            if (
                not isinstance(coordinate, list)
                or len(coordinate) < 2
                or not isinstance(coordinate[0], (int, float))
                or not isinstance(coordinate[1], (int, float))
            ):
                raise RoutingProviderError("OSRM route coordinate is invalid")
            parsed.append(RoutePoint(latitude=float(coordinate[1]), longitude=float(coordinate[0])))

        distance = route.get("distance")
        duration = route.get("duration")
        if not isinstance(distance, (int, float)) or not isinstance(duration, (int, float)):
            raise RoutingProviderError("OSRM route metrics are invalid")
        return RouteResult(
            coordinates=tuple(parsed),
            distance_m=max(0, round(float(distance))),
            duration_s=max(0, round(float(duration))),
            provider=self.name,
            provider_version=self.version,
        )
