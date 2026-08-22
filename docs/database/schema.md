# Database schema

## Milestone 0 status

No NomadGrid application tables exist yet. Milestone 0 only provisions a local PostgreSQL/PostGIS runtime and verifies the PostGIS extension.

## Planned principles

- UUID/appropriate opaque identifiers rather than exposing sequential implementation details unnecessarily.
- Explicit foreign keys, uniqueness rules, check constraints, and indexes.
- Typed resource extensions instead of one giant nullable listings table.
- Separate identity/property/business/vehicle verification and reputation/safety concepts.
- Database-enforced booking overlap protection where inventory semantics permit range/exclusion constraints.
- Auditable payment/event records; no raw card data.
- Geospatial columns use PostGIS types and appropriate spatial indexes.

The first concrete ERD/entity inventory is added with Milestone 1/2 migrations and must reflect actual migration state rather than speculative tables.
