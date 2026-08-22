# Database restore runbook

## Milestone 0 status

Only disposable local-development PostgreSQL data exists. Production backup/restore infrastructure is intentionally not implemented.

## Production acceptance requirements for the infrastructure milestone

- automated backups with documented retention;
- encryption and least-privilege restore permissions;
- point-in-time recovery where supported;
- a staging restore drill using representative non-production-safe data;
- measured RPO/RTO;
- integrity checks after restore;
- evidence that PostGIS extensions and migrations are compatible with the restored snapshot.

A backup that has never been restore-tested is not considered an operationally proven backup strategy.
