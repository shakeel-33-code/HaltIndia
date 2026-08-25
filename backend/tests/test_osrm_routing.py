from __future__ import annotations

import httpx
import pytest

from nomadgrid.journeys.osrm import OSRMRoutingProvider
from nomadgrid.journeys.provider import RoutePoint, RouteRequest, RoutingProviderError


@pytest.mark.asyncio
async def test_osrm_provider_parses_geojson_route() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "/route/v1/driving/77.0,12.0;77.5,12.5" in str(request.url)
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [
                    {
                        "distance": 12345.4,
                        "duration": 987.6,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[77.0, 12.0], [77.25, 12.25], [77.5, 12.5]],
                        },
                    }
                ],
            },
        )

    provider = OSRMRoutingProvider(
        base_url="https://routing.example.test",
        transport=httpx.MockTransport(handler),
    )
    result = await provider.calculate_route(
        RouteRequest(
            origin=RoutePoint(latitude=12.0, longitude=77.0),
            destination=RoutePoint(latitude=12.5, longitude=77.5),
        )
    )
    assert result.provider == "osrm"
    assert result.distance_m == 12345
    assert result.duration_s == 988
    assert len(result.coordinates) == 3


@pytest.mark.asyncio
async def test_osrm_provider_parses_distance_duration_matrix() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "/table/v1/driving/77.0,12.0;77.2,12.2;77.5,12.5" in str(request.url)
        assert request.url.params["annotations"] == "distance,duration"
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "distances": [
                    [0.0, 1200.2, 5000.4],
                    [1250.8, 0.0, 3900.1],
                    [5100.2, 4000.7, 0.0],
                ],
                "durations": [
                    [0.0, 100.4, 450.5],
                    [110.2, 0.0, 350.2],
                    [460.9, 360.7, 0.0],
                ],
            },
        )

    provider = OSRMRoutingProvider(
        base_url="https://routing.example.test",
        transport=httpx.MockTransport(handler),
    )
    points = (
        RoutePoint(latitude=12.0, longitude=77.0),
        RoutePoint(latitude=12.2, longitude=77.2),
        RoutePoint(latitude=12.5, longitude=77.5),
    )
    result = await provider.calculate_matrix(points)
    assert result.provider == "osrm"
    assert result.distances_m[0][1] == 1200
    assert result.distances_m[1][0] == 1251
    assert result.durations_s[2][1] == 361
    assert result.points == points


@pytest.mark.asyncio
async def test_osrm_provider_fails_closed_on_invalid_provider_response() -> None:
    provider = OSRMRoutingProvider(
        base_url="https://routing.example.test",
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(200, json={"code": "NoRoute"})
        ),
    )
    with pytest.raises(RoutingProviderError):
        await provider.calculate_route(
            RouteRequest(
                origin=RoutePoint(latitude=12.0, longitude=77.0),
                destination=RoutePoint(latitude=12.5, longitude=77.5),
            )
        )


@pytest.mark.asyncio
async def test_osrm_matrix_fails_closed_on_bad_dimensions() -> None:
    provider = OSRMRoutingProvider(
        base_url="https://routing.example.test",
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(
                200,
                json={
                    "code": "Ok",
                    "distances": [[0.0]],
                    "durations": [[0.0]],
                },
            )
        ),
    )
    with pytest.raises(RoutingProviderError):
        await provider.calculate_matrix(
            (
                RoutePoint(latitude=12.0, longitude=77.0),
                RoutePoint(latitude=12.5, longitude=77.5),
            )
        )
