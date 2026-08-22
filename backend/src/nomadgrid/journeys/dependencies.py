from __future__ import annotations

from typing import Annotated, cast

from fastapi import Depends, Request

from nomadgrid.journeys.provider import RoutingProvider


def get_routing_provider(request: Request) -> RoutingProvider:
    return cast(RoutingProvider, request.app.state.routing_provider)


RoutingProviderDep = Annotated[RoutingProvider, Depends(get_routing_provider)]
