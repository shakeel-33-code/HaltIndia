# ADR-0039: Live corridor production activation

## Status
Accepted for Milestone 16.

## Context
Milestone 15 created a supervised corridor-pilot product but deliberately did not hard-code a launch geography or pretend that external production dependencies were ready. Milestone 16 needs a controlled way to activate one real corridor while preserving the authoritative boundaries already established for identity, routing, payments, storage, supply, bookings and trust.

## Decision
NomadGrid stores corridor definitions and activation evidence in PostgreSQL. A corridor is versioned, has explicit acquisition-cohort and geographic bounds, and moves through `draft`, `active`, `paused` and `retired` states. A partial unique index permits at most one active corridor.

Activation requires six current attestations: managed identity, real routing, payments, private object storage, verified anchor supply and named operations ownership. Attestations store only a non-secret evidence reference; credentials and private operational material remain outside the database contract.

The real routing adapter is OSRM-compatible and provider-neutral at the domain boundary. Production configuration requires an HTTPS OSRM endpoint and continues to reject fake routing. External route output is a provider-derived snapshot; PostgreSQL/PostGIS remains authoritative for NomadGrid-owned trips and corridor evidence.

Pilot funnel events are attributed server-side to the active corridor. Clients cannot choose or forge corridor attribution. Stage-gate metrics are derived evidence only and never mutate booking, payment, trust, listing or routing truth.

## Consequences
Activation is explicit, reversible and auditable. A code deployment cannot silently launch a geography. Expansion is blocked by evidence thresholds rather than by a generic feature-complete flag. Real-world provider credentials, launch geography and operations ownership still require deployment/field decisions outside source control.
