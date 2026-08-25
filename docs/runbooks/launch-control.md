# Marketplace launch-control runbook

## Purpose
Use the M27 launch surface to distinguish deployed product capability from evidence that a real corridor is safe and economically ready to expand.

## Product surfaces
- `/membership` — traveller membership and renewal billing status.
- `/professional` — professional-host organization operations and billing overview.
- `/safety` — trusted contacts and reviewed emergency-directory context.
- `/operations` — active corridors and operational work queue.
- `/launch` — aggregate corridor launch/readiness view.

## Readiness interpretation
`technically_configured=true` means a corridor is active and all activation attestations are current. It does not mean the market has been validated.

`field_validated_for_expansion=true` requires the latest operational evidence to pass, the latest economic evidence to pass, no open operations work, no open safety incidents and an explicit `expand` decision. Treat the flag as a read-only projection of underlying evidence, not as authority to mutate corridor state.

## Before real launch
Confirm production managed identity, routing, payments and private storage; reviewed regional policy; verified anchor supply; named operational owners; traveller recruitment; support escalation and reviewed emergency contacts. Never place credentials in evidence references, source control or chat.

## During the controlled pilot
Operate real searches, holds, bookings, captures/refunds, support cases, check-ins and costs. Create M17 operational, M19 economic and M24 corridor-health snapshots from real observations. Resolve material safety/operations items and record an explicit decision.

## Local verification
Run backend M27 integration coverage and the web lint/typecheck/build/test suite when local toolchain infrastructure is available. M27 adds no database migration; schema head remains `0026`.
