# Advanced routing and offline journey runbook

## Purpose

Milestone 21 adds routed-access detour intelligence, route/matrix cache reuse, optional routing-provider failover, approved route advisories and richer revision-bound offline trip packs.

## Configuration

Primary production routing remains an OSRM-compatible HTTPS endpoint:

- `ROUTING_PROVIDER=osrm`
- `ROUTING_OSRM_BASE_URL=https://...`
- `ROUTING_OSRM_FALLBACK_BASE_URL=https://...` is optional and is attempted only after the primary provider fails.
- `ROUTING_OSRM_PROFILE=driving`
- `ROUTING_TIMEOUT_SECONDS=8`
- `ROUTING_CACHE_ENABLED=true`
- `ROUTING_CACHE_TTL_SECONDS=900`
- `VALKEY_URL=redis://...`

The fallback endpoint is a reliability mechanism, not an automatic guarantee that two providers use independent map data. Operators should select infrastructure with appropriate failure-domain separation.

## Routed corridor search

Use `GET /v1/me/journeys/trips/{trip_id}/detour-corridor` when the product needs routed access cost instead of geometric distance-to-route.

The service first performs the existing PostGIS proximity prefilter, then calculates the road distance and duration between the nearest point on the saved route and each resource. The reported detour is the routed anchor-to-resource plus resource-to-anchor access cost. Candidates beyond the requested routed detour threshold are removed.

The legacy `/corridor` endpoint remains a geometric proximity endpoint and is intentionally unchanged.

## Vehicle limitations

`VehicleRoutingProfile` carries vehicle dimensions through the provider boundary, but standard OSRM driving profiles do not enforce arbitrary vehicle height, width, length or weight restrictions. `supports_vehicle_constraints=false` is therefore authoritative for the current OSRM adapter.

Do not present an OSRM route as clearance-safe for an RV/caravan solely because the traveller vehicle dimensions exist. Parking compatibility remains authoritative for resource fit. Approved route corrections can surface nearby low-clearance, narrow-access, weight or vehicle-restriction advisories.

## Cache behaviour

Route and matrix requests are hashed from their normalized request values and cached in Valkey for the configured TTL. Cache failures are ignored and the underlying routing provider is called directly. Transactional or trip correctness never depends on Valkey.

If a route appears stale after a known map/provider correction, reroute the trip after cache expiry or temporarily reduce the routing cache TTL. The saved trip route remains revisioned in PostgreSQL.

## Provider failover

When a fallback URL is configured, route and matrix requests try the primary provider first and then the fallback only when the provider boundary raises `RoutingProviderError`. Invalid or unavailable responses are not silently accepted.

If all providers fail, journey routing returns a service-unavailable error. Existing saved trips and offline packs remain readable because they are PostgreSQL-backed.

## Route advisories

`GET /v1/me/journeys/trips/{trip_id}/route-advisories` returns approved route corrections within the current advisory radius of the saved route. Pending/rejected corrections are not traveller-facing route truth.

M21 treats these as advisories and does not inject them into OSRM avoidance. An operator should not mark a correction approved unless evidence supports the conclusion.

## Offline trip pack

`POST /v1/me/journeys/trips/{trip_id}/offline-pack/refresh` enriches the existing revision-bound pack with:

- stored route GeoJSON;
- corridor resources;
- approved route advisories;
- exact address, coordinates and arrival instructions for the authenticated traveller's confirmed bookings;
- an explicit flag indicating whether the configured routing provider enforced vehicle road constraints.

`GET /v1/me/journeys/trips/{trip_id}/offline-pack/latest` reads the latest persisted pack without requiring another route-provider call.

Exact booking arrival data must never be exposed to other users or to unconfirmed bookings. Journeys currently do not carry a trip date window, so confirmed bookings in the enriched pack are traveller-scoped rather than automatically matched to a trip date.

## Manual verification commands

When a development machine has PostgreSQL/PostGIS and Valkey available, run:

```bash
cd backend
uv sync --frozen
uv run ruff format --check .
uv run ruff check .
uv run mypy src
uv run pytest tests/test_osrm_routing.py tests/test_m14_integration.py tests/test_m21_integration.py
```

Then exercise the API sequence: create a trip, call detour corridor, submit/review a route correction, retrieve route advisories, refresh an offline pack, and read the latest offline pack.
