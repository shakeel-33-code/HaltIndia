"""Add shared allocations and booking engine.

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE inventory_holds DROP CONSTRAINT IF EXISTS ex_inventory_holds_no_active_overlap"
    )
    op.drop_constraint("ck_inventory_hold_status", "inventory_holds", type_="check")
    op.create_check_constraint(
        "ck_inventory_hold_status",
        "inventory_holds",
        "status IN ('active','released','expired','converted')",
    )

    op.create_table(
        "inventory_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inventory_unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_units.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "occupied_period",
            postgresql.TSTZRANGE(),
            sa.Computed("tstzrange(starts_at, ends_at, '[)')", persisted=True),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_allocation_period"),
        sa.CheckConstraint("kind IN ('hold','booking')", name="ck_allocation_kind"),
        sa.CheckConstraint("state IN ('active','released')", name="ck_allocation_state"),
    )
    op.execute(
        "ALTER TABLE inventory_allocations ADD CONSTRAINT "
        "ex_inventory_allocations_no_active_overlap EXCLUDE USING gist "
        "(inventory_unit_id WITH =, occupied_period WITH &&) WHERE (state = 'active')"
    )
    op.add_column(
        "inventory_holds",
        sa.Column("allocation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        "INSERT INTO inventory_allocations "
        "(id, inventory_unit_id, user_id, starts_at, ends_at, kind, state, created_at) "
        "SELECT id, inventory_unit_id, user_id, starts_at, ends_at, 'hold', "
        "CASE WHEN status='active' AND expires_at > now() THEN 'active' ELSE 'released' END, "
        "created_at FROM inventory_holds"
    )
    op.execute("UPDATE inventory_holds SET allocation_id=id")
    op.alter_column("inventory_holds", "allocation_id", nullable=False)
    op.create_foreign_key(
        "fk_inventory_holds_allocation",
        "inventory_holds",
        "inventory_allocations",
        ["allocation_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_inventory_holds_allocation", "inventory_holds", ["allocation_id"]
    )

    op.create_table(
        "bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "allocation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_allocations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "hold_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_holds.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "traveller_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default="pending_payment"
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column(
            "unknown_compatibility_acknowledged",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('pending_payment','cancelled','expired')", name="ck_bookings_status"
        ),
        sa.UniqueConstraint("hold_id", name="uq_bookings_hold"),
        sa.UniqueConstraint("allocation_id", name="uq_bookings_allocation"),
        sa.UniqueConstraint(
            "traveller_user_id", "idempotency_key", name="uq_bookings_idempotency"
        ),
    )
    op.create_index(
        "ix_bookings_traveller_status", "bookings", ["traveller_user_id", "status"]
    )
    op.create_index("ix_bookings_expiry", "bookings", ["status", "expires_at"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION nomadgrid_sync_hold_allocation() RETURNS trigger AS $$
        BEGIN
          IF TG_OP = 'INSERT' THEN
            IF NEW.allocation_id IS NULL THEN NEW.allocation_id := NEW.id; END IF;
            INSERT INTO inventory_allocations(
              id, inventory_unit_id, user_id, starts_at, ends_at, kind, state, created_at
            ) VALUES (
              NEW.allocation_id,
              NEW.inventory_unit_id,
              NEW.user_id,
              NEW.starts_at,
              NEW.ends_at,
              'hold',
              CASE WHEN NEW.status='active' THEN 'active' ELSE 'released' END,
              NEW.created_at
            );
          ELSE
            UPDATE inventory_allocations SET
              kind = CASE WHEN NEW.status='converted' THEN 'booking' ELSE kind END,
              state = CASE WHEN NEW.status IN ('active','converted') THEN 'active' ELSE 'released' END
            WHERE id=NEW.allocation_id;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_inventory_holds_allocation_insert BEFORE INSERT ON inventory_holds "
        "FOR EACH ROW EXECUTE FUNCTION nomadgrid_sync_hold_allocation()"
    )
    op.execute(
        "CREATE TRIGGER trg_inventory_holds_allocation_update AFTER UPDATE OF status ON "
        "inventory_holds FOR EACH ROW EXECUTE FUNCTION nomadgrid_sync_hold_allocation()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_inventory_holds_allocation_update ON inventory_holds")
    op.execute("DROP TRIGGER IF EXISTS trg_inventory_holds_allocation_insert ON inventory_holds")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_sync_hold_allocation()")
    op.drop_index("ix_bookings_expiry", table_name="bookings")
    op.drop_index("ix_bookings_traveller_status", table_name="bookings")
    op.drop_table("bookings")
    op.drop_constraint("uq_inventory_holds_allocation", "inventory_holds", type_="unique")
    op.drop_constraint("fk_inventory_holds_allocation", "inventory_holds", type_="foreignkey")
    op.drop_column("inventory_holds", "allocation_id")
    op.execute(
        "ALTER TABLE inventory_allocations DROP CONSTRAINT IF EXISTS "
        "ex_inventory_allocations_no_active_overlap"
    )
    op.drop_table("inventory_allocations")
    op.drop_constraint("ck_inventory_hold_status", "inventory_holds", type_="check")
    op.execute("UPDATE inventory_holds SET status='expired' WHERE status='converted'")
    op.create_check_constraint(
        "ck_inventory_hold_status",
        "inventory_holds",
        "status IN ('active','released','expired')",
    )
    op.execute(
        "ALTER TABLE inventory_holds ADD CONSTRAINT ex_inventory_holds_no_active_overlap "
        "EXCLUDE USING gist (inventory_unit_id WITH =, occupied_period WITH &&) "
        "WHERE (status = 'active')"
    )
