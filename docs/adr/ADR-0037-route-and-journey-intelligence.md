# ADR-0037: Route and journey intelligence

## Status

Accepted for Milestone 14.

## Context

NomadGrid already owns verified marketplace geodata for parking, stays, route services, safety alerts and travel programs, but discovery is primarily point/radius based. A road-trip product needs a first-class trip domain that can connect those resources to a traveller's route without making a third-party map SDK the source of marketplace truth.

Routing computation and NomadGrid marketplace intelligence have different trust and lifecycle requirements. Provider routes can expire or be recalculated; NomadGrid-owned bookings, verification, freshness, safety evidence and vehicle data remain authoritative in PostgreSQL/PostGIS.

## Decision

Introduce a `journeys` bounded module and persist owner-scoped trip route snapshots in PostgreSQL/PostGIS. Each route records provider identity/version, distance, duration, revision, calculation timestamp and expiry. Route geometry is indexed with PostGIS and is the basis for corridor discovery.

Routing is accessed through a provider-neutral `RoutingProvider` protocol. A deterministic fake provider exists only for local/test use and production configuration rejects it. A production routing vendor is deliberately not selected in this milestone.

Journey corridor search composes existing domain truth rather than copying it. It may project published/approved parking and stays, fresh or explicitly labelled route-service data, active moderated safety alerts and published programs. Vehicle compatibility continues to use the existing deterministic compatibility engine. Results expose route distance and explanation facts; M14 does not introduce opaque ML ranking.

Traveller route corrections are append-oriented evidence. Reports can capture road closure, private-road, clearance, width, surface, seasonal and vehicle-restriction concerns, but they remain non-authoritative until moderator/admin review. A report never silently rewrites provider geometry or public marketplace truth.

Offline trip packs are owner-scoped, revision-bound snapshots derived from the route and current NomadGrid data. They may contain route metadata, public corridor projections and identifiers for the traveller's confirmed bookings. They must not copy direct-message text, private community content, credentials, payment secrets, or unconfirmed residential arrival instructions.

## Consequences

- PostgreSQL/PostGIS remains authoritative for NomadGrid trip metadata and marketplace geodata; Valkey is not route truth.
- Third-party routing outages can prevent route calculation but cannot corrupt existing marketplace state.
- Route expiry and explicit rerouting provide a deterministic freshness model for provider-derived geometry.
- Cross-domain corridor discovery becomes possible without merging domain ownership boundaries.
- A future routing adapter can be added without changing journey API semantics.

## Out of scope

M14 does not provide turn-by-turn navigation, redistribute offline map tiles, promise emergency dispatch, automatically accept community route reports, implement live location sharing, or select/contract a production map vendor. Those require separate product, licensing, privacy and operational review.
