"""Make travel-program booking status use PostgreSQL text semantics.

Revision ID: 0014
Revises: 0013

The M13 cancellation path binds the same status value both to the booking status
column and to a CASE predicate. PostgreSQL/psycopg can otherwise infer the bind
as both varchar and text and reject the statement before execution. The status
domain is already closed by a CHECK constraint, so a length-limited varchar
adds no integrity beyond that constraint; text gives the bind one consistent
PostgreSQL type while preserving the allowed-state invariant.
"""

from __future__ import annotations

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE travel_program_bookings "
        "ALTER COLUMN status TYPE text USING status::text"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE travel_program_bookings "
        "ALTER COLUMN status TYPE varchar(24) USING status::varchar(24)"
    )
