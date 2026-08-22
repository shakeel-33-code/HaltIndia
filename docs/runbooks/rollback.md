# Rollback runbook

## Milestone 0

Repository-foundation changes are rolled back through Git history/PR reversion. No production database schema or deployed runtime exists.

## Future requirements

Every release that changes application/database behavior must document:

- previous known-good revision;
- application rollback method;
- migration compatibility window;
- whether database downgrade is safe;
- feature-flag/provider fallback implications;
- verification steps after rollback.

A destructive migration without an explicit rollback/backup plan is not approved by default.
