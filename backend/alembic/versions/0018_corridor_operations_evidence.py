"""corridor operations cohorts, evidence snapshots and launch decisions

Revision ID: 0018
Revises: 0017
"""

from __future__ import annotations

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE pilot_cases ADD COLUMN corridor_id uuid REFERENCES pilot_corridors(id)"
    )
    op.execute(
        "CREATE INDEX ix_pilot_cases_corridor_state_created "
        "ON pilot_cases (corridor_id, state, created_at DESC)"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION assign_active_corridor_to_pilot_case()
        RETURNS trigger AS $$
        BEGIN
            IF NEW.corridor_id IS NULL THEN
                SELECT id INTO NEW.corridor_id
                FROM pilot_corridors
                WHERE state = 'active'
                ORDER BY activated_at DESC
                LIMIT 1;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_pilot_cases_assign_corridor
        BEFORE INSERT ON pilot_cases
        FOR EACH ROW EXECUTE FUNCTION assign_active_corridor_to_pilot_case()
        """
    )
    op.execute(
        """
        CREATE TABLE pilot_participants (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            state varchar(16) NOT NULL DEFAULT 'invited',
            cohort_label varchar(80) NOT NULL,
            terms_version varchar(40) NOT NULL,
            invited_by_user_id uuid NOT NULL REFERENCES users(id),
            accepted_at timestamptz,
            completed_at timestamptz,
            withdrawn_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_pilot_participant UNIQUE (corridor_id, user_id),
            CONSTRAINT ck_pilot_participant_state CHECK (
                state IN ('invited','active','completed','withdrawn')
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_participants_corridor_state "
        "ON pilot_participants (corridor_id, state, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX ix_pilot_participants_user "
        "ON pilot_participants (user_id, created_at DESC)"
    )
    op.execute(
        """
        CREATE TABLE pilot_evidence_snapshots (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id),
            window_days integer NOT NULL,
            published_parking integer NOT NULL,
            published_stays integer NOT NULL,
            corridor_searches integer NOT NULL,
            corridor_zero_results integer NOT NULL,
            search_success_rate double precision,
            confirmed_bookings integer NOT NULL,
            cancelled_bookings integer NOT NULL,
            cancellation_rate double precision,
            critical_open_cases integer NOT NULL,
            invited_participants integer NOT NULL,
            active_participants integer NOT NULL,
            completed_participants integer NOT NULL,
            withdrawn_participants integer NOT NULL,
            min_published_supply integer NOT NULL,
            min_stage_gate_searches integer NOT NULL,
            min_search_success_rate double precision NOT NULL,
            min_confirmed_bookings integer NOT NULL,
            max_critical_open_cases integer NOT NULL,
            min_active_participants integer NOT NULL,
            min_completed_participants integer NOT NULL,
            max_cancellation_rate double precision NOT NULL,
            expansion_ready boolean NOT NULL,
            blockers text[] NOT NULL DEFAULT '{}',
            evidence_sha256 varchar(64) NOT NULL,
            created_by_user_id uuid NOT NULL REFERENCES users(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_pilot_evidence_window CHECK (window_days BETWEEN 1 AND 90),
            CONSTRAINT ck_pilot_evidence_search_rate CHECK (
                search_success_rate IS NULL OR search_success_rate BETWEEN 0 AND 1
            ),
            CONSTRAINT ck_pilot_evidence_cancel_rate CHECK (
                cancellation_rate IS NULL OR cancellation_rate BETWEEN 0 AND 1
            ),
            CONSTRAINT ck_pilot_evidence_digest CHECK (length(evidence_sha256) = 64)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_evidence_corridor_created "
        "ON pilot_evidence_snapshots (corridor_id, created_at DESC, id DESC)"
    )
    op.execute(
        """
        CREATE TABLE pilot_launch_decisions (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id),
            evidence_snapshot_id uuid NOT NULL REFERENCES pilot_evidence_snapshots(id),
            decision varchar(16) NOT NULL,
            rationale varchar(2000) NOT NULL,
            decided_by_user_id uuid NOT NULL REFERENCES users(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_pilot_launch_decision CHECK (
                decision IN ('continue','pause','expand','stop')
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_launch_decisions_corridor_created "
        "ON pilot_launch_decisions (corridor_id, created_at DESC, id DESC)"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_pilot_evidence_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'pilot evidence and launch decisions are append-only';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_pilot_evidence_immutable
        BEFORE UPDATE OR DELETE ON pilot_evidence_snapshots
        FOR EACH ROW EXECUTE FUNCTION reject_pilot_evidence_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_pilot_launch_decisions_immutable
        BEFORE UPDATE OR DELETE ON pilot_launch_decisions
        FOR EACH ROW EXECUTE FUNCTION reject_pilot_evidence_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_pilot_launch_decisions_immutable ON pilot_launch_decisions")
    op.execute("DROP TRIGGER IF EXISTS trg_pilot_evidence_immutable ON pilot_evidence_snapshots")
    op.execute("DROP FUNCTION IF EXISTS reject_pilot_evidence_mutation()")
    op.execute("DROP TABLE IF EXISTS pilot_launch_decisions")
    op.execute("DROP TABLE IF EXISTS pilot_evidence_snapshots")
    op.execute("DROP TABLE IF EXISTS pilot_participants")
    op.execute("DROP TRIGGER IF EXISTS trg_pilot_cases_assign_corridor ON pilot_cases")
    op.execute("DROP FUNCTION IF EXISTS assign_active_corridor_to_pilot_case()")
    op.execute("DROP INDEX IF EXISTS ix_pilot_cases_corridor_state_created")
    op.execute("ALTER TABLE pilot_cases DROP COLUMN IF EXISTS corridor_id")
