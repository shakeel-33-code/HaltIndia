"""Harden payment capture and price snapshot invariants.

Revision ID: 0007
Revises: 0006
"""

from __future__ import annotations

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE UNIQUE INDEX uq_payment_transactions_one_capture_per_order "
        "ON payment_transactions (payment_order_id) WHERE status='captured'"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION nomadgrid_reject_price_snapshot_mutation() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'booking_price_snapshots are immutable';
        END; $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_booking_price_snapshot_immutable BEFORE UPDATE OR DELETE "
        "ON booking_price_snapshots FOR EACH ROW "
        "EXECUTE FUNCTION nomadgrid_reject_price_snapshot_mutation()"
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_booking_price_snapshot_immutable ON booking_price_snapshots"
    )
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_reject_price_snapshot_mutation()")
    op.execute("DROP INDEX IF EXISTS uq_payment_transactions_one_capture_per_order")
