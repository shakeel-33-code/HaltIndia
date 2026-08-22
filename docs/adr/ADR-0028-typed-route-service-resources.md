# ADR-0028: Typed route-service resources

## Status
Accepted for Milestone 10.

## Context
NomadGrid needs traveller-facing water, sanitation, mechanic, fuel and emergency-service discovery. These resource types share location, provenance, freshness and moderation concerns but have materially different domain fields. A single arbitrary JSON resource table would weaken validation, indexing and future migration safety.

## Decision
Use a shared `route_services` table for identity, PostGIS location, provenance, moderation, operational state, seasonality, freshness and confidence. Store category-specific data in typed one-to-one tables: `water_service_details`, `sanitation_service_details` and `road_service_details`.

Application validation requires exactly the appropriate typed detail object for each category. PostgreSQL constraints remain authoritative for enumerated states and relational integrity.

## Consequences
Adding a materially new resource family may require a schema migration instead of accepting arbitrary JSON. This is intentional: the domain stays inspectable and strongly validated. External POI datasets are not imported by this milestone; future ingestion adapters must separately address licensing, attribution and provenance.
