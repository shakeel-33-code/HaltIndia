# ADR-0004: PostgreSQL/PostGIS is authoritative state

- Status: Accepted
- Date: 2026-08-22

## Decision

Use PostgreSQL as the transactional source of truth and PostGIS for NomadGrid-owned geospatial data. Valkey and future derived indexes are non-authoritative.

## Consequences

- Schema changes use Alembic migrations once the application schema begins.
- Booking overlap prevention is ultimately enforced in PostgreSQL.
- Payment/provider events and ledger state are durably persisted before downstream effects are considered complete.
- Spatial indexes and query plans are treated as first-class production concerns.
