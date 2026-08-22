"""live corridor activation and stage-gate attribution

Revision ID: 0017
Revises: 0016
"""

from __future__ import annotations

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE pilot_corridors (
            id uuid PRIMARY KEY,
            code varchar(40) NOT NULL,
            version integer NOT NULL,
            name varchar(160) NOT NULL,
            acquisition_cohort varchar(120) NOT NULL,
            state varchar(20) NOT NULL DEFAULT 'draft',
            min_latitude double precision NOT NULL,
            min_longitude double precision NOT NULL,
            max_latitude double precision NOT NULL,
            max_longitude double precision NOT NULL,
            created_by_user_id uuid NOT NULL REFERENCES users(id),
            activated_by_user_id uuid REFERENCES users(id),
            activated_at timestamptz,
            deactivated_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_pilot_corridors_code_version UNIQUE (code, version),
            CONSTRAINT ck_pilot_corridors_state CHECK (
                state IN ('draft','active','paused','retired')
            ),
            CONSTRAINT ck_pilot_corridors_version CHECK (version > 0),
            CONSTRAINT ck_pilot_corridors_latitude CHECK (
                min_latitude >= -90 AND max_latitude <= 90 AND min_latitude < max_latitude
            ),
            CONSTRAINT ck_pilot_corridors_longitude CHECK (
                min_longitude >= -180 AND max_longitude <= 180 AND min_longitude < max_longitude
            )
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_pilot_corridors_single_active "
        "ON pilot_corridors ((state)) WHERE state='active'"
    )
    op.execute(
        "CREATE INDEX ix_pilot_corridors_state_updated ON pilot_corridors (state, updated_at DESC)"
    )
    op.execute(
        """
        CREATE TABLE pilot_activation_attestations (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE CASCADE,
            kind varchar(32) NOT NULL,
            state varchar(16) NOT NULL DEFAULT 'pending',
            evidence_ref varchar(500),
            reviewer_user_id uuid REFERENCES users(id),
            expires_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_pilot_activation_attestation UNIQUE (corridor_id, kind),
            CONSTRAINT ck_pilot_activation_kind CHECK (
                kind IN ('identity','routing','payments','storage','anchor_supply','operations')
            ),
            CONSTRAINT ck_pilot_activation_state CHECK (
                state IN ('pending','approved','failed')
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_activation_attestations_corridor "
        "ON pilot_activation_attestations (corridor_id, kind)"
    )
    op.execute(
        "ALTER TABLE pilot_events ADD COLUMN corridor_id uuid REFERENCES pilot_corridors(id)"
    )
    op.execute(
        "CREATE INDEX ix_pilot_events_corridor_created "
        "ON pilot_events (corridor_id, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_pilot_events_corridor_created")
    op.execute("ALTER TABLE pilot_events DROP COLUMN IF EXISTS corridor_id")
    op.execute("DROP TABLE IF EXISTS pilot_activation_attestations")
    op.execute("DROP TABLE IF EXISTS pilot_corridors")
