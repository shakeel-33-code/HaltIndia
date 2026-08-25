"""Add production integration attestations and immutable readiness snapshots.

Revision ID: 0028
Revises: 0027
"""
from __future__ import annotations
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE production_integration_attestations (
      id uuid PRIMARY KEY,
      environment varchar(40) NOT NULL,
      integration_kind varchar(24) NOT NULL CHECK (integration_kind IN ('identity','routing','payments','storage','observability')),
      provider_name varchar(120) NOT NULL,
      state varchar(16) NOT NULL CHECK (state IN ('configured','verified','failed','expired')),
      config_fingerprint varchar(64) NOT NULL CHECK (length(config_fingerprint)=64),
      evidence_ref varchar(240) NOT NULL,
      notes varchar(1000),
      verified_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
      verified_at timestamptz NOT NULL DEFAULT now(),
      expires_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      CHECK (expires_at IS NULL OR expires_at > verified_at)
    );
    CREATE INDEX ix_production_integration_attestations_latest
      ON production_integration_attestations (environment,integration_kind,verified_at DESC,id DESC);

    CREATE TABLE production_readiness_snapshots (
      id uuid PRIMARY KEY,
      environment varchar(40) NOT NULL,
      identity_ready boolean NOT NULL,
      routing_ready boolean NOT NULL,
      payments_ready boolean NOT NULL,
      storage_ready boolean NOT NULL,
      observability_ready boolean NOT NULL,
      active_corridors integer NOT NULL CHECK (active_corridors>=0),
      active_policy_jurisdictions integer NOT NULL CHECK (active_policy_jurisdictions>=0),
      reviewed_policy_packs integer NOT NULL CHECK (reviewed_policy_packs>=0),
      open_critical_operation_items integer NOT NULL CHECK (open_critical_operation_items>=0),
      open_critical_safety_incidents integer NOT NULL CHECK (open_critical_safety_incidents>=0),
      running_field_pilots integer NOT NULL CHECK (running_field_pilots>=0),
      production_ready boolean NOT NULL,
      blockers text[] NOT NULL DEFAULT '{}'::text[],
      created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
      created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_production_readiness_snapshots_latest
      ON production_readiness_snapshots (environment,created_at DESC,id DESC);

    CREATE OR REPLACE FUNCTION nomadgrid_immutable_production_readiness() RETURNS trigger AS $$
    BEGIN RAISE EXCEPTION 'production readiness snapshots are immutable'; END; $$ LANGUAGE plpgsql;
    CREATE TRIGGER trg_production_readiness_immutable BEFORE UPDATE OR DELETE ON production_readiness_snapshots
      FOR EACH ROW EXECUTE FUNCTION nomadgrid_immutable_production_readiness();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_production_readiness_immutable ON production_readiness_snapshots")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_immutable_production_readiness()")
    op.execute("DROP TABLE IF EXISTS production_readiness_snapshots")
    op.execute("DROP TABLE IF EXISTS production_integration_attestations")
