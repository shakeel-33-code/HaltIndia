"""Add inventory, availability rules, exceptions and temporary holds.

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.add_column(
        "properties",
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
    )

    op.create_table(
        "inventory_units",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "listing_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("parking_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('active','disabled','archived')", name="ck_inventory_status"
        ),
    )
    op.create_index("ix_inventory_listing_status", "inventory_units", ["listing_id", "status"])

    op.create_table(
        "availability_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inventory_unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("start_local", sa.Time(), nullable=False),
        sa.Column("end_local", sa.Time(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_availability_weekday"),
        sa.UniqueConstraint(
            "inventory_unit_id",
            "weekday",
            "start_local",
            "end_local",
            name="uq_availability_rule_window",
        ),
    )
    op.create_index(
        "ix_availability_rules_unit_weekday",
        "availability_rules",
        ["inventory_unit_id", "weekday"],
    )

    op.create_table(
        "availability_exceptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "inventory_unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("inventory_units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(length=240), nullable=True),
        sa.CheckConstraint("ends_at > starts_at", name="ck_availability_exception_period"),
    )
    op.create_index(
        "ix_availability_exceptions_unit_period",
        "availability_exceptions",
        ["inventory_unit_id", "starts_at", "ends_at"],
    )

    op.create_table(
        "inventory_holds",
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
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_inventory_hold_period"),
        sa.CheckConstraint("expires_at > created_at", name="ck_inventory_hold_expiry"),
        sa.CheckConstraint(
            "status IN ('active','released','expired')", name="ck_inventory_hold_status"
        ),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_inventory_hold_idempotency"),
    )
    op.create_index("ix_inventory_holds_user_status", "inventory_holds", ["user_id", "status"])
    op.create_index(
        "ix_inventory_holds_unit_expiry",
        "inventory_holds",
        ["inventory_unit_id", "expires_at"],
    )
    op.execute(
        "ALTER TABLE inventory_holds ADD CONSTRAINT ex_inventory_holds_no_active_overlap "
        "EXCLUDE USING gist (inventory_unit_id WITH =, occupied_period WITH &&) "
        "WHERE (status = 'active')"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE inventory_holds DROP CONSTRAINT IF EXISTS ex_inventory_holds_no_active_overlap"
    )
    op.drop_index("ix_inventory_holds_unit_expiry", table_name="inventory_holds")
    op.drop_index("ix_inventory_holds_user_status", table_name="inventory_holds")
    op.drop_table("inventory_holds")
    op.drop_index("ix_availability_exceptions_unit_period", table_name="availability_exceptions")
    op.drop_table("availability_exceptions")
    op.drop_index("ix_availability_rules_unit_weekday", table_name="availability_rules")
    op.drop_table("availability_rules")
    op.drop_index("ix_inventory_listing_status", table_name="inventory_units")
    op.drop_table("inventory_units")
    op.drop_column("properties", "timezone")
