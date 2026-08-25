from __future__ import annotations

from collections.abc import Mapping

import httpx

from nomadgrid.journeys.provider import (
    RouteMatrixResult,
    RoutePoint,
    RouteRequest,
    RouteResult,
    RoutingProviderError,
    VehicleRoutingProfile,
)


class OSRMRoutingProvider:
    name = "osrm"
    version = "v1"
    supports_vehicle_constraints = False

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

    async def _get(self, url: str, *, params: dict[str, str]) -> object:
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RoutingProviderError("OSRM request failed") from exc

    async def calculate_route(self, request: RouteRequest) -> RouteResult:
        points = (request.origin, *request.waypoints, request.destination)
        coordinates = ";".join(f"{point.longitude},{point.latitude}" for point in points)
        url = f"{self._base_url}/route/v1/{self._profile}/{coordinates}"
        payload = await self._get(
            url,
            params={
                "overview": "full",
                "geometries": "geojson",
                "steps": "false",
            },
        )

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

    async def calculate_matrix(
        self,
        points: tuple[RoutePoint, ...],
        vehicle: VehicleRoutingProfile | None = None,
    ) -> RouteMatrixResult:
        del vehicle
        if len(points) < 2:
            raise RoutingProviderError("Routing matrix requires at least two points")
        coordinates = ";".join(f"{point.longitude},{point.latitude}" for point in points)
        url = f"{self._base_url}/table/v1/{self._profile}/{coordinates}"
        payload = await self._get(url, params={"annotations": "distance,duration"})
        if not isinstance(payload, Mapping) or payload.get("code") != "Ok":
            raise RoutingProviderError("OSRM did not return a successful matrix")
        raw_distances = payload.get("distances")
        raw_durations = payload.get("durations")
        if not isinstance(raw_distances, list) or not isinstance(raw_durations, list):
            raise RoutingProviderError("OSRM matrix payload is invalid")
        expected = len(points)
        if len(raw_distances) != expected or len(raw_durations) != expected:
            raise RoutingProviderError("OSRM matrix dimensions are invalid")

        def parse_rows(raw_rows: list[object], label: str) -> tuple[tuple[int | None, ...], ...]:
            parsed_rows: list[tuple[int | None, ...]] = []
            for raw_row in raw_rows:
                if not isinstance(raw_row, list) or len(raw_row) != expected:
                    raise RoutingProviderError(f"OSRM {label} matrix row is invalid")
                row: list[int | None] = []
                for value in raw_row:
                    if value is None:
                        row.append(None)
                    elif isinstance(value, (int, float)):
                        row.append(max(0, round(float(value))))
                    else:
                        raise RoutingProviderError(f"OSRM {label} matrix value is invalid")
                parsed_rows.append(tuple(row))
            return tuple(parsed_rows)

        return RouteMatrixResult(
            points=points,
            distances_m=parse_rows(raw_distances, "distance"),
            durations_s=parse_rows(raw_durations, "duration"),
            provider=self.name,
            provider_version=self.version,
        )
