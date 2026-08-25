"""Add controlled field-pilot execution and acquisition evidence.

Revision ID: 0027
Revises: 0026
"""

from __future__ import annotations

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE field_pilot_plans (
          id uuid PRIMARY KEY,
          corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
          version integer NOT NULL CHECK (version > 0),
          state varchar(16) NOT NULL DEFAULT 'draft'
            CHECK (state IN ('draft','approved','running','completed','cancelled')),
          primary_resource_type varchar(24) NOT NULL
            CHECK (primary_resource_type IN ('parking','stay')),
          primary_persona varchar(120) NOT NULL,
          acquisition_channel varchar(160) NOT NULL,
          hypothesis varchar(1000) NOT NULL,
          required_zones text[] NOT NULL,
          min_host_interviews integer NOT NULL DEFAULT 3 CHECK (min_host_interviews >= 1),
          min_traveller_interviews integer NOT NULL DEFAULT 5 CHECK (min_traveller_interviews >= 1),
          min_verified_supply integer NOT NULL DEFAULT 5 CHECK (min_verified_supply >= 1),
          min_supply_per_zone integer NOT NULL DEFAULT 1 CHECK (min_supply_per_zone >= 1),
          min_fallback_per_zone integer NOT NULL DEFAULT 1 CHECK (min_fallback_per_zone >= 0),
          min_active_participants integer NOT NULL DEFAULT 5 CHECK (min_active_participants >= 1),
          min_completed_concierge_sessions integer NOT NULL DEFAULT 3
            CHECK (min_completed_concierge_sessions >= 1),
          min_completed_bookings integer NOT NULL DEFAULT 3 CHECK (min_completed_bookings >= 1),
          target_start_at timestamptz NULL,
          target_end_at timestamptz NULL,
          approval_evidence_ref varchar(240) NULL,
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          approved_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          started_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          completed_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          approved_at timestamptz NULL,
          started_at timestamptz NULL,
          completed_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (corridor_id,version),
          CHECK (cardinality(required_zones) > 0),
          CHECK (min_fallback_per_zone <= min_supply_per_zone),
          CHECK (target_end_at IS NULL OR target_start_at IS NULL OR target_end_at > target_start_at)
        );
        CREATE UNIQUE INDEX uq_field_pilot_live_plan
          ON field_pilot_plans (corridor_id)
          WHERE state IN ('approved','running');
        CREATE INDEX ix_field_pilot_plans_corridor_state
          ON field_pilot_plans (corridor_id,state,created_at DESC,id);

        CREATE TABLE field_pilot_interviews (
          id uuid PRIMARY KEY,
          plan_id uuid NOT NULL REFERENCES field_pilot_plans(id) ON DELETE RESTRICT,
          audience varchar(16) NOT NULL CHECK (audience IN ('host','traveller')),
          topic varchar(24) NOT NULL CHECK (
            topic IN ('booking','safety','pricing','trust','routing','support','quality','other')
          ),
          persona varchar(120) NOT NULL,
          summary varchar(1000) NOT NULL,
          objections text[] NOT NULL DEFAULT '{}'::text[],
          evidence_ref varchar(240) NOT NULL,
          observed_at timestamptz NOT NULL,
          recorded_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_field_pilot_interviews_plan_audience
          ON field_pilot_interviews (plan_id,audience,observed_at DESC,id);

        CREATE TABLE field_supply_candidates (
          id uuid PRIMARY KEY,
          plan_id uuid NOT NULL REFERENCES field_pilot_plans(id) ON DELETE RESTRICT,
          zone_label varchar(120) NOT NULL,
          candidate_label varchar(160) NOT NULL,
          source_channel varchar(160) NOT NULL,
          resource_type varchar(24) NOT NULL CHECK (resource_type IN ('parking','stay')),
          state varchar(20) NOT NULL DEFAULT 'identified'
            CHECK (state IN ('identified','contacted','onboarding','linked','declined')),
          resource_id uuid NULL REFERENCES bookable_resources(id) ON DELETE RESTRICT,
          is_fallback boolean NOT NULL DEFAULT false,
          evidence_ref varchar(240) NULL,
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          updated_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (plan_id,candidate_label),
          CHECK (state <> 'linked' OR resource_id IS NOT NULL)
        );
        CREATE INDEX ix_field_supply_candidates_plan_state
          ON field_supply_candidates (plan_id,state,zone_label,id);
        CREATE UNIQUE INDEX uq_field_supply_candidate_resource
          ON field_supply_candidates (plan_id,resource_id)
          WHERE resource_id IS NOT NULL;

        CREATE TABLE field_concierge_sessions (
          id uuid PRIMARY KEY,
          plan_id uuid NOT NULL REFERENCES field_pilot_plans(id) ON DELETE RESTRICT,
          participant_id uuid NOT NULL REFERENCES pilot_participants(id) ON DELETE RESTRICT,
          booking_id uuid NULL REFERENCES bookings(id) ON DELETE RESTRICT,
          state varchar(16) NOT NULL DEFAULT 'planned'
            CHECK (state IN ('planned','active','completed','failed','cancelled')),
          failure_code varchar(80) NULL,
          evidence_ref varchar(240) NULL,
          notes varchar(1000) NULL,
          idempotency_key varchar(120) NOT NULL,
          supervisor_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          started_at timestamptz NULL,
          completed_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (plan_id,idempotency_key),
          CHECK (state <> 'failed' OR failure_code IS NOT NULL),
          CHECK (state NOT IN ('completed','failed') OR completed_at IS NOT NULL)
        );
        CREATE INDEX ix_field_concierge_sessions_plan_state
          ON field_concierge_sessions (plan_id,state,created_at DESC,id);
        CREATE UNIQUE INDEX uq_field_concierge_booking
          ON field_concierge_sessions (booking_id)
          WHERE booking_id IS NOT NULL;

        CREATE OR REPLACE FUNCTION nomadgrid_immutable_field_interview() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'field pilot interview evidence is append-only';
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_field_pilot_interviews_immutable
          BEFORE UPDATE OR DELETE ON field_pilot_interviews
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_immutable_field_interview();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_field_pilot_interviews_immutable ON field_pilot_interviews")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_immutable_field_interview()")
    op.execute("DROP TABLE IF EXISTS field_concierge_sessions")
    op.execute("DROP TABLE IF EXISTS field_supply_candidates")
    op.execute("DROP TABLE IF EXISTS field_pilot_interviews")
    op.execute("DROP TABLE IF EXISTS field_pilot_plans")
