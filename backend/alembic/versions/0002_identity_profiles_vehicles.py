"""Add identity, role, profile, vehicle and audit foundations.

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


USER_ROLES = "'traveller','host','operator','contributor','moderator','admin'"
VEHICLE_KINDS = "'motorcycle','car','suv','van','campervan','motorhome','other'"


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("auth_issuer", sa.String(length=512), nullable=False),
        sa.Column("auth_subject", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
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
        sa.CheckConstraint("status IN ('active','suspended','deleted')", name="ck_users_status"),
        sa.UniqueConstraint("auth_issuer", "auth_subject", name="uq_users_auth_identity"),
    )
    op.execute("CREATE INDEX ix_users_email_lower ON users (lower(email)) WHERE email IS NOT NULL")

    op.create_table(
        "user_roles",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column(
            "activated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(f"role IN ({USER_ROLES})", name="ck_user_roles_role"),
        sa.PrimaryKeyConstraint("user_id", "role", name="pk_user_roles"),
    )

    op.create_table(
        "profiles",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("display_name", sa.String(length=80), nullable=True),
        sa.Column("bio", sa.String(length=500), nullable=True),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("locale", sa.String(length=20), nullable=True),
        sa.Column(
            "onboarding_state", sa.String(length=32), nullable=False, server_default="started"
        ),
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
            "onboarding_state IN ('started','profile_complete')",
            name="ck_profiles_onboarding_state",
        ),
    )

    op.create_table(
        "vehicles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("nickname", sa.String(length=80), nullable=True),
        sa.Column("make", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("height_cm", sa.Integer(), nullable=True),
        sa.Column("width_cm", sa.Integer(), nullable=True),
        sa.Column("length_cm", sa.Integer(), nullable=True),
        sa.Column("weight_kg", sa.Integer(), nullable=True),
        sa.Column("registration_country", sa.String(length=2), nullable=True),
        sa.Column("registration_suffix", sa.String(length=4), nullable=True),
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
        sa.CheckConstraint(f"kind IN ({VEHICLE_KINDS})", name="ck_vehicles_kind"),
        sa.CheckConstraint("status IN ('active','archived')", name="ck_vehicles_status"),
        sa.CheckConstraint(
            "height_cm IS NULL OR height_cm BETWEEN 50 AND 600", name="ck_vehicle_height"
        ),
        sa.CheckConstraint(
            "width_cm IS NULL OR width_cm BETWEEN 50 AND 400", name="ck_vehicle_width"
        ),
        sa.CheckConstraint(
            "length_cm IS NULL OR length_cm BETWEEN 100 AND 3000", name="ck_vehicle_length"
        ),
        sa.CheckConstraint(
            "weight_kg IS NULL OR weight_kg BETWEEN 20 AND 50000", name="ck_vehicle_weight"
        ),
    )
    op.create_index("ix_vehicles_user_status", "vehicles", ["user_id", "status"])

    op.create_table(
        "audit_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "subject_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("target_type", sa.String(length=80), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_audit_subject_created", "audit_records", ["subject_user_id", "created_at"])
    op.create_index("ix_audit_actor_created", "audit_records", ["actor_user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_actor_created", table_name="audit_records")
    op.drop_index("ix_audit_subject_created", table_name="audit_records")
    op.drop_table("audit_records")
    op.drop_index("ix_vehicles_user_status", table_name="vehicles")
    op.drop_table("vehicles")
    op.drop_table("profiles")
    op.drop_table("user_roles")
    op.execute("DROP INDEX IF EXISTS ix_users_email_lower")
    op.drop_table("users")
