# Multi-corridor operations runbook

## Purpose
Operate more than one NomadGrid corridor concurrently while preserving explicit ownership, unambiguous booking attribution and auditable operational evidence.

## Corridor activation
1. Create the corridor and complete all six activation attestations.
2. Confirm its bounding box does not overlap another active corridor.
3. Assign named owners for operations, support, trust, finance, supply and compliance.
4. Activate the corridor.
5. Confirm it appears in `GET /v1/operations/active-corridors`.

## Operational scan
Run `POST /v1/admin/operations/corridors/{corridor_id}/scan` on the operating cadence. The scan is idempotent for unresolved items and currently surfaces incomplete/expiring activation attestations, high-severity pilot cases and stale/failed professional-host calendar sources.

Assign, investigate and explicitly resolve or dismiss queue items. A queue item is not permission to mutate listing, booking, payment, policy or trust truth without the relevant domain workflow.

## Corridor health evidence
Create immutable snapshots using `POST /v1/admin/operations/corridors/{corridor_id}/health-snapshots`. A blocked snapshot indicates inactive corridor state, incomplete activation or open critical cases. Open lower-level operations work keeps a corridor under watch.

## Booking attribution
`bookings.corridor_id` is assigned by PostgreSQL from the booked property location and active corridor bounds. Clients do not provide it. If corridor geometry becomes ambiguous, correct corridor boundaries rather than overriding booking attribution.

## Local verification
Run migrations through `0024`, then execute `backend/tests/test_m24_integration.py` plus the full regression suite when local infrastructure is available. Verify downgrade `0024 -> 0023 -> 0024` before release.
