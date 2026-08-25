# ADR-0044: Routed detours, cache/failover and offline resilience

Status: Accepted

## Context

NomadGrid already owns trip geometry, route corrections, corridor discovery and revision-bound offline packs. The earlier corridor search deliberately used PostGIS distance-to-route as a fast proximity filter. That is useful for discovery but it is not the traveller question described in the product proposal: how much road distance and time must I actually add to reach a resource from my route?

The route-provider boundary also had a single route operation. Production OSRM could calculate a path, but could not provide a route matrix to rank many candidate resources by routed access cost. Route calls were uncached and there was no provider failover wrapper. Offline packs persisted a useful API snapshot but omitted the route geometry and exact confirmed-booking arrival information needed when connectivity drops.

## Decision

1. Extend the routing-provider contract with a distance/duration matrix operation.
2. Use PostGIS route proximity only as a bounded candidate prefilter. For each candidate, derive the closest anchor on the stored NomadGrid route and use the provider matrix to calculate an anchor-to-resource plus resource-to-anchor routed-access detour.
3. Keep the existing `/corridor` endpoint and its geometric semantics for backward compatibility. Expose routed access through a separate `/detour-corridor` endpoint so `route_distance_m` is not silently redefined for existing clients.
4. Use exact internal resource coordinates for provider calls while retaining the existing privacy-reduced public coordinates in responses.
5. Add a Valkey-backed cache wrapper for routes and matrices. Cache failure is fail-open: routing remains available and PostgreSQL remains authoritative for stored trip state.
6. Add ordered provider failover. A fallback is attempted only after the previous provider raises the routing-provider error boundary.
7. Do not claim that standard OSRM `driving` enforces arbitrary caravan/RV height, width or weight restrictions. The provider capability is explicit and traveller-facing route results disclose when vehicle road restrictions were not applied.
8. Treat approved route corrections near the saved route as advisories. M21 does not inject them into OSRM avoidance because the selected provider contract has no safe generic avoidance primitive.
9. Enrich the revision-bound offline pack with route GeoJSON, approved route advisories and exact arrival data for the authenticated traveller's confirmed bookings. Exact residential data remains restricted to confirmed-booking ownership.
10. Keep routing cache/failover operational state outside PostgreSQL. No M21 database migration is required because M14 already created the authoritative journey, correction and offline-pack tables.

## Consequences

- Route-service ranking can use routed access distance/time rather than straight-line proximity alone.
- Provider cost and rural-connectivity exposure is reduced by cache reuse, and a configured secondary OSRM-compatible endpoint can absorb primary-provider failure.
- Existing corridor clients retain their previous contract while new clients can opt into routed detours.
- Standard OSRM remains unsuitable as proof of vehicle-restriction-safe routing. Listing compatibility and approved route advisories remain separate safety signals.
- The detour calculation is a routed local access estimate from the closest saved-route anchor, not a full trip re-optimization with the candidate inserted into the journey.
- Offline packs become materially useful under weak connectivity without weakening access controls.

## Deferred

- A routing provider/data set that is contractually capable of enforcing motorhome/caravan road dimensions and restrictions.
- Turn-by-turn navigation and live vehicle tracking.
- Provider-specific route-avoidance polygons/corrections.
- Trip date windows that can narrow offline booking data to only bookings relevant to that journey.
- Persistent routing-cost analytics beyond the existing application observability layer.
