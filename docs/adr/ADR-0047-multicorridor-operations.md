# ADR-0047 — Multi-corridor operations and automation

## Status
Accepted for Milestone 24.

## Context
The pilot architecture intentionally allowed only one active corridor while NomadGrid was proving a single market. Scale requires multiple markets to operate concurrently without making corridor attribution ambiguous or turning operational automation into authoritative marketplace truth.

## Decision
- Remove the single-active-corridor index.
- Active corridor bounding boxes may not overlap. PostgreSQL rejects overlap at activation-state mutation time.
- New bookings receive server-owned `corridor_id` attribution from the booked resource location and currently active corridor boundaries. Clients cannot choose this field.
- Corridor operation ownership is explicit for operations, support, trust, finance, supply and compliance.
- Operational scans create idempotent work items for expiring/incomplete activation attestations, high-severity pilot cases and stale/failed professional-host calendar sources.
- Work items are operational coordination only. They never mutate listing verification, booking, payment, policy or evidence truth.
- Corridor health snapshots are immutable evidence derived from current activation, cases, queue state, bookings and verified supply.

## Consequences
Multiple non-overlapping corridors can operate concurrently. Operational queues and health evidence are corridor-scoped. Existing single-corridor activation status remains backward compatible, while the M24 operations API exposes the complete active-corridor set.

## Deferred
Automated legal decisions, automated listing suspension, automated payout blocking and automated expansion remain out of scope. Those actions require explicit domain-owner decisions and evidence gates.
