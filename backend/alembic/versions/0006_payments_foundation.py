"""Add pricing, payment ledger, webhooks and refunds.

Revision ID: 0006
Revises: 0005
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_bookings_status", "bookings", type_="check")
    op.create_check_constraint(
        "ck_bookings_status",
        "bookings",
        "status IN ('pending_payment','confirmed','cancelled','expired')",
    )
    op.add_column("bookings", sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "parking_listing_pricing",
        sa.Column(
            "listing_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("parking_listings.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("billing_unit", sa.String(length=16), nullable=False),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False),
        sa.Column("minimum_units", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_listing_pricing_currency"),
        sa.CheckConstraint(
            "billing_unit IN ('flat','hour','day')", name="ck_listing_pricing_billing_unit"
        ),
        sa.CheckConstraint("unit_price_minor > 0", name="ck_listing_pricing_price"),
        sa.CheckConstraint(
            "minimum_units BETWEEN 1 AND 365", name="ck_listing_pricing_minimum_units"
        ),
        sa.CheckConstraint(
            "status IN ('active','inactive')", name="ck_listing_pricing_status"
        ),
    )

    op.create_table(
        "booking_price_snapshots",
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column(
            "listing_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("parking_listings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("billing_unit", sa.String(length=16), nullable=False),
        sa.Column("unit_price_minor", sa.BigInteger(), nullable=False),
        sa.Column("billable_units", sa.Integer(), nullable=False),
        sa.Column("subtotal_minor", sa.BigInteger(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_booking_price_currency"),
        sa.CheckConstraint(
            "billing_unit IN ('flat','hour','day')", name="ck_booking_price_billing_unit"
        ),
        sa.CheckConstraint("unit_price_minor > 0", name="ck_booking_price_unit_price"),
        sa.CheckConstraint("billable_units > 0", name="ck_booking_price_units"),
        sa.CheckConstraint(
            "subtotal_minor > 0 AND total_minor > 0", name="ck_booking_price_totals"
        ),
    )
    op.create_index(
        "ix_booking_price_snapshots_listing", "booking_price_snapshots", ["listing_id"]
    )

    op.create_table(
        "payment_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "traveller_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_order_id", sa.String(length=120), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="created"),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("amount_minor > 0", name="ck_payment_orders_amount"),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_payment_orders_currency"),
        sa.CheckConstraint(
            "status IN ('created','attempted','paid','closed')", name="ck_payment_orders_status"
        ),
        sa.UniqueConstraint("booking_id", name="uq_payment_orders_booking"),
        sa.UniqueConstraint("provider", "provider_order_id", name="uq_payment_orders_provider_id"),
        sa.UniqueConstraint(
            "traveller_user_id", "idempotency_key", name="uq_payment_orders_idempotency"
        ),
    )
    op.create_index(
        "ix_payment_orders_traveller_status", "payment_orders", ["traveller_user_id", "status"]
    )

    op.create_table(
        "payment_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "payment_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payment_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider_payment_id", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('authorized','captured','failed')",
            name="ck_payment_transactions_status",
        ),
        sa.CheckConstraint("amount_minor > 0", name="ck_payment_transactions_amount"),
        sa.CheckConstraint(
            "currency ~ '^[A-Z]{3}$'", name="ck_payment_transactions_currency"
        ),
        sa.UniqueConstraint("provider_payment_id", name="uq_payment_transactions_provider_id"),
    )
    op.create_index(
        "ix_payment_transactions_order_status",
        "payment_transactions",
        ["payment_order_id", "status"],
    )

    op.create_table(
        "refunds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "payment_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payment_transactions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "traveller_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("provider_refund_id", sa.String(length=120), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("amount_minor > 0", name="ck_refunds_amount"),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_refunds_currency"),
        sa.CheckConstraint(
            "status IN ('pending','processed','failed')", name="ck_refunds_status"
        ),
        sa.UniqueConstraint("provider_refund_id", name="uq_refunds_provider_id"),
        sa.UniqueConstraint(
            "traveller_user_id", "idempotency_key", name="uq_refunds_idempotency"
        ),
    )
    op.create_index("ix_refunds_booking_status", "refunds", ["booking_id", "status"])

    op.create_table(
        "payment_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("event_id", sa.String(length=160), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("last_error", sa.String(length=120), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('received','processed','ignored','failed')",
            name="ck_payment_webhook_events_status",
        ),
        sa.UniqueConstraint("provider", "event_id", name="uq_payment_webhook_event"),
    )
    op.create_index(
        "ix_payment_webhook_events_status", "payment_webhook_events", ["status", "received_at"]
    )

    op.create_table(
        "payment_ledger_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "booking_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bookings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "payment_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payment_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "payment_transaction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("payment_transactions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "refund_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("refunds.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("entry_type", sa.String(length=32), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("reference_type", sa.String(length=32), nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "entry_type IN ('payment_captured','refund_processed')",
            name="ck_payment_ledger_entry_type",
        ),
        sa.CheckConstraint("amount_minor > 0", name="ck_payment_ledger_amount"),
        sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name="ck_payment_ledger_currency"),
        sa.UniqueConstraint(
            "entry_type", "reference_type", "reference_id", name="uq_payment_ledger_reference"
        ),
    )
    op.create_index(
        "ix_payment_ledger_booking_created",
        "payment_ledger_entries",
        ["booking_id", "created_at"],
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION nomadgrid_reject_payment_ledger_mutation() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'payment_ledger_entries are immutable';
        END; $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_payment_ledger_immutable BEFORE UPDATE OR DELETE "
        "ON payment_ledger_entries FOR EACH ROW "
        "EXECUTE FUNCTION nomadgrid_reject_payment_ledger_mutation()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_payment_ledger_immutable ON payment_ledger_entries")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_reject_payment_ledger_mutation()")
    op.drop_index("ix_payment_ledger_booking_created", table_name="payment_ledger_entries")
    op.drop_table("payment_ledger_entries")
    op.drop_index("ix_payment_webhook_events_status", table_name="payment_webhook_events")
    op.drop_table("payment_webhook_events")
    op.drop_index("ix_refunds_booking_status", table_name="refunds")
    op.drop_table("refunds")
    op.drop_index("ix_payment_transactions_order_status", table_name="payment_transactions")
    op.drop_table("payment_transactions")
    op.drop_index("ix_payment_orders_traveller_status", table_name="payment_orders")
    op.drop_table("payment_orders")
    op.drop_index("ix_booking_price_snapshots_listing", table_name="booking_price_snapshots")
    op.drop_table("booking_price_snapshots")
    op.drop_table("parking_listing_pricing")
    op.drop_column("bookings", "confirmed_at")
    op.drop_constraint("ck_bookings_status", "bookings", type_="check")
    op.execute("UPDATE bookings SET status='expired' WHERE status='confirmed'")
    op.create_check_constraint(
        "ck_bookings_status",
        "bookings",
        "status IN ('pending_payment','cancelled','expired')",
    )
