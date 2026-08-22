"""Add properties, typed parking listings, media and verification review.

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

PROPERTY_TYPES = "'residential','commercial','hospitality','parking_facility','other'"
PARKING_TYPES = "'driveway','garage','covered','open_lot','other'"
LISTING_STATES = (
    "'draft','submitted','under_review','approved','rejected','published','paused','archived'"
)
VERIFICATION_STATES = "'unverified','pending','approved','rejected'"


def upgrade() -> None:
    op.create_table(
        "properties",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("property_type", sa.String(length=32), nullable=False),
        sa.Column("address_line1", sa.String(length=160), nullable=False),
        sa.Column("address_line2", sa.String(length=160), nullable=True),
        sa.Column("locality", sa.String(length=120), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("region", sa.String(length=120), nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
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
        sa.CheckConstraint(f"property_type IN ({PROPERTY_TYPES})", name="ck_properties_type"),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_properties_status"),
    )
    op.execute(
        "ALTER TABLE properties ALTER COLUMN location "
        "TYPE geography(Point,4326) USING location::geography"
    )
    op.create_index("ix_properties_owner_status", "properties", ["owner_user_id", "status"])
    op.execute("CREATE INDEX ix_properties_location_gist ON properties USING GIST (location)")

    op.create_table(
        "parking_listings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "property_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("properties.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=True),
        sa.Column("parking_type", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column(
            "verification_state", sa.String(length=32), nullable=False, server_default="unverified"
        ),
        sa.Column("max_height_cm", sa.Integer(), nullable=True),
        sa.Column("max_width_cm", sa.Integer(), nullable=True),
        sa.Column("max_length_cm", sa.Integer(), nullable=True),
        sa.Column("max_weight_kg", sa.Integer(), nullable=True),
        sa.Column("gate_width_cm", sa.Integer(), nullable=True),
        sa.Column("covered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("lighting", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cctv", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ev_charging", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("access_24h", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("access_instructions", sa.String(length=1000), nullable=True),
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
        sa.CheckConstraint(f"parking_type IN ({PARKING_TYPES})", name="ck_parking_listings_type"),
        sa.CheckConstraint(f"state IN ({LISTING_STATES})", name="ck_parking_listings_state"),
        sa.CheckConstraint(
            f"verification_state IN ({VERIFICATION_STATES})",
            name="ck_parking_listings_verification",
        ),
        sa.CheckConstraint(
            "max_height_cm IS NULL OR max_height_cm BETWEEN 50 AND 1000",
            name="ck_parking_max_height",
        ),
        sa.CheckConstraint(
            "max_width_cm IS NULL OR max_width_cm BETWEEN 50 AND 1000", name="ck_parking_max_width"
        ),
        sa.CheckConstraint(
            "max_length_cm IS NULL OR max_length_cm BETWEEN 100 AND 5000",
            name="ck_parking_max_length",
        ),
        sa.CheckConstraint(
            "max_weight_kg IS NULL OR max_weight_kg BETWEEN 20 AND 100000",
            name="ck_parking_max_weight",
        ),
        sa.CheckConstraint(
            "gate_width_cm IS NULL OR gate_width_cm BETWEEN 50 AND 1500",
            name="ck_parking_gate_width",
        ),
    )
    op.create_index(
        "ix_parking_listings_property_state", "parking_listings", ["property_id", "state"]
    )

    op.create_table(
        "listing_media",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "listing_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("parking_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=80), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("state", sa.String(length=24), nullable=False, server_default="registered"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 15000000", name="ck_listing_media_size"
        ),
        sa.CheckConstraint(
            "state IN ('registered','ready','rejected','archived')", name="ck_listing_media_state"
        ),
        sa.UniqueConstraint("storage_key", name="uq_listing_media_storage_key"),
    )
    op.create_index("ix_listing_media_listing_order", "listing_media", ["listing_id", "sort_order"])

    op.create_table(
        "verification_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "listing_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("parking_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "state IN ('pending','approved','rejected')", name="ck_verification_cases_state"
        ),
    )
    op.create_index(
        "ix_verification_cases_listing_created", "verification_cases", ["listing_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_verification_cases_listing_created", table_name="verification_cases")
    op.drop_table("verification_cases")
    op.drop_index("ix_listing_media_listing_order", table_name="listing_media")
    op.drop_table("listing_media")
    op.drop_index("ix_parking_listings_property_state", table_name="parking_listings")
    op.drop_table("parking_listings")
    op.execute("DROP INDEX IF EXISTS ix_properties_location_gist")
    op.drop_index("ix_properties_owner_status", table_name="properties")
    op.drop_table("properties")
