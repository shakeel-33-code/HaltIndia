# ADR-0019 — PostGIS search and deterministic vehicle compatibility

## Status

Accepted for Milestone 4.

## Context

NomadGrid now stores host properties as PostGIS `geography(Point,4326)`, approved/published parking listings, and traveller-owned vehicle dimensions. The next capability must connect location discovery with safety-critical vehicle-fit constraints without introducing a dedicated search engine or ML ranking system.

## Decision

1. PostgreSQL/PostGIS remains the authoritative search substrate for nearby and map-viewport parking discovery.
2. Public discovery includes only active properties whose parking listings are both `published` and verification `approved`.
3. Nearby search uses `ST_DWithin` for radius filtering and `ST_Distance` for deterministic distance ordering. Bounding-box search uses PostGIS geography intersection against a viewport envelope.
4. The existing GiST index on `properties.location` remains the primary spatial index; no Elasticsearch/OpenSearch dependency is introduced.
5. Growing search collections use opaque cursor pagination. Nearby cursors encode the last `(distance, listing_id)` ordering key; bounding-box cursors encode the last listing ID.
6. Public pre-booking responses do not expose exact street addresses. Coordinates are coarsened to three decimal places and accompanied by city/region/country only.
7. Vehicle compatibility is a deterministic domain calculation, not an LLM/ML judgment. It compares vehicle height, width, length and weight against listing limits, plus vehicle width against gate width.
8. Missing safety-critical data is never interpreted as unlimited capacity. The compatibility contract is `compatible`, `incompatible`, or `unknown`.
9. Any exceeded known hard constraint yields `incompatible`. If none are exceeded but at least one required comparison is missing, the result is `unknown`. Only fully-known passing constraints yield `compatible`.
10. Vehicle compatibility endpoints authorize ownership of the vehicle. Public listing data remains discoverable without exposing another traveller's vehicle data.
11. Search ranking in Milestone 4 is intentionally simple: hard publication/verification eligibility first, then deterministic geographic ordering. Availability, pricing, ratings, route detour and learned ranking remain future inputs.

## Consequences

- PostGIS remains sufficient for the current scale and avoids a premature search-service dependency.
- The API can explain why a vehicle is incompatible or why compatibility is unknown.
- Conservative unknown semantics reduce the chance of presenting missing clearance data as safe.
- Public search protects private household location information better than returning exact host addresses before booking.
- The current viewport implementation does not support antimeridian-wrapping bounding boxes; that limitation must be addressed before global map use requires it.
- Route-corridor and detour search are not part of this ADR and require a later routing-provider boundary.
