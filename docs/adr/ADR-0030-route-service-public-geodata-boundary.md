# ADR-0030: Route-service public geodata boundary

## Status
Accepted for Milestone 10.

## Context
Unlike host residential parking locations, public water, sanitation, fuel, mechanic and emergency-service resources are useful only when travellers can navigate to their actual service point. At the same time, reporter identities, moderation notes and internal provenance metadata must not leak through public discovery.

## Decision
Approved route services may expose their service-point latitude/longitude through the public route-service API. Public projections also include category, operating state, freshness state, last verification time and confidence level/reason.

Public responses never expose contributor/reporter user IDs, authentication identifiers, internal review metadata, idempotency keys or audit records. Contribution and observation APIs remain authenticated and role/ownership scoped; moderation is restricted to moderator/admin roles.

The existing parking-location privacy policy remains unchanged: this ADR applies only to public route-service POIs, not private host-property addresses.

## Consequences
Route-service points can later participate in route-corridor search without weakening parking privacy. Any future resource type with a private/residential location requires a separate reviewed projection policy rather than inheriting this rule automatically.
