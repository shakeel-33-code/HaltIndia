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
