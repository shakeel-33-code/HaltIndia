# ADR-0020 — Database-authoritative inventory holds

Status: Accepted

## Context

NomadGrid must prevent two travellers from reserving the same parking inventory for overlapping time ranges, including under concurrent requests. Application-level `check then insert` logic alone is race-prone. Availability schedules are expressed in property-local civil time, while allocations must compare absolute instants.

## Decision

- A parking listing may expose one or more `inventory_units`; booking logic will reserve an inventory unit, not the listing record itself.
- Properties store an IANA timezone. Weekly availability rules are interpreted in that timezone; allocation timestamps are timezone-aware instants.
- Temporary holds are PostgreSQL-authoritative and use a generated `tstzrange(starts_at, ends_at, '[)')` period.
- Active holds on the same inventory unit are protected by a PostgreSQL GiST exclusion constraint using range overlap (`&&`). Adjacent `[start,end)` periods do not conflict.
- Hold creation is idempotent per `(user_id, idempotency_key)`.
- Holds expire after a short TTL. Reads/mutations mark stale active holds expired before evaluating new availability, so correctness does not require a worker or Valkey to be available.
- Confirmed bookings are deliberately not introduced in this milestone. When booking is added, the allocation model must preserve the same database-authoritative overlap invariant.

## Consequences

The database is the final arbiter of conflicting allocations, so concurrent requests cannot both win even if they race after an availability read. PostgreSQL requires the `btree_gist` extension for the UUID equality operator used by the exclusion constraint. Availability logic must remain careful around IANA timezones and DST transitions. Background cleanup may improve hygiene later but cannot become the source of correctness.

## Rejected alternatives

- Redis/Valkey distributed locks as the sole booking guard: ephemeral coordination is not authoritative state.
- Application-only availability checks: vulnerable to TOCTOU races.
- One inventory row per clock slot: unnecessarily rigid and expensive for variable-duration stays.
- Treating missing or stale hold cleanup as availability: would make correctness depend on worker health.
