# Database migrations

No application migration exists in Milestone 0.

Beginning in Milestone 1:

1. Every schema modification is represented by an Alembic migration.
2. Migrations are reviewed as code.
3. CI verifies upgrade from an empty database.
4. When relevant, CI verifies upgrade from the previously released revision.
5. Destructive migrations require explicit approval, backup/rollback consideration, and staged rollout where needed.
6. Normal production workflow never relies on manually editing tables.

Data backfills that can be long-running or irreversible must be separated from simple DDL when operational safety requires it.
