"""corridor variable-cost ledger, fee experiments and economic evidence

Revision ID: 0020
Revises: 0019
"""

from __future__ import annotations

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE pilot_cost_events (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
            booking_id uuid REFERENCES bookings(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL CHECK (resource_type IN ('parking','stay')),
            cost_type varchar(40) NOT NULL CHECK (
                cost_type IN (
                    'payment_processing','support','verification','host_acquisition',
                    'traveller_acquisition','refund_handling','fraud','chargeback','other'
                )
            ),
            direction varchar(10) NOT NULL DEFAULT 'cost' CHECK (
                direction IN ('cost','reversal')
            ),
            reverses_event_id uuid REFERENCES pilot_cost_events(id) ON DELETE RESTRICT,
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            amount_minor bigint NOT NULL CHECK (amount_minor >= 0),
            support_minutes integer NOT NULL DEFAULT 0 CHECK (support_minutes >= 0),
            evidence_ref varchar(240) NOT NULL,
            note varchar(500),
            idempotency_key varchar(120) NOT NULL,
            request_sha256 varchar(64) NOT NULL CHECK (length(request_sha256) = 64),
            occurred_at timestamptz NOT NULL,
            recorded_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (amount_minor > 0 OR support_minutes > 0),
            CHECK (cost_type = 'support' OR support_minutes = 0),
            CHECK (
                (direction = 'cost' AND reverses_event_id IS NULL) OR
                (direction = 'reversal' AND reverses_event_id IS NOT NULL)
            ),
            UNIQUE (corridor_id, recorded_by_user_id, idempotency_key)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_pilot_cost_event_reversal "
        "ON pilot_cost_events (reverses_event_id) WHERE reverses_event_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX ix_pilot_cost_events_corridor_window "
        "ON pilot_cost_events (corridor_id, resource_type, currency, occurred_at DESC, id DESC)"
    )
    op.execute(
        "CREATE INDEX ix_pilot_cost_events_booking "
        "ON pilot_cost_events (booking_id, created_at DESC) WHERE booking_id IS NOT NULL"
    )

    op.execute(
        """
        CREATE TABLE pilot_fee_experiments (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL CHECK (resource_type IN ('parking','stay')),
            name varchar(120) NOT NULL,
            method varchar(32) NOT NULL CHECK (
                method IN (
                    'host_interview','traveller_interview','concierge_quote',
                    'sequential_policy_test'
                )
            ),
            hypothesis varchar(1000) NOT NULL,
            target_persona varchar(160) NOT NULL,
            state varchar(16) NOT NULL DEFAULT 'planned' CHECK (
                state IN ('planned','running','completed','cancelled')
            ),
            created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            started_at timestamptz,
            completed_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_fee_experiments_corridor_state "
        "ON pilot_fee_experiments (corridor_id, state, created_at DESC, id DESC)"
    )

    op.execute(
        """
        CREATE TABLE pilot_fee_experiment_observations (
            id uuid PRIMARY KEY,
            experiment_id uuid NOT NULL REFERENCES pilot_fee_experiments(id) ON DELETE RESTRICT,
            audience varchar(16) NOT NULL CHECK (audience IN ('host','traveller')),
            response varchar(16) NOT NULL CHECK (response IN ('accept','reject','neutral')),
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            quoted_order_value_minor bigint NOT NULL CHECK (quoted_order_value_minor > 0),
            quoted_traveller_fee_bps integer NOT NULL CHECK (
                quoted_traveller_fee_bps BETWEEN 0 AND 10000
            ),
            quoted_supplier_fee_bps integer NOT NULL CHECK (
                quoted_supplier_fee_bps BETWEEN 0 AND 10000
            ),
            evidence_ref varchar(240) NOT NULL,
            note varchar(500),
            idempotency_key varchar(120) NOT NULL,
            request_sha256 varchar(64) NOT NULL CHECK (length(request_sha256) = 64),
            observed_at timestamptz NOT NULL,
            recorded_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (experiment_id, recorded_by_user_id, idempotency_key)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_fee_observations_experiment_time "
        "ON pilot_fee_experiment_observations (experiment_id, observed_at DESC, id DESC)"
    )

    op.execute(
        """
        CREATE TABLE pilot_economic_snapshots (
            id uuid PRIMARY KEY,
            corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL CHECK (resource_type IN ('parking','stay')),
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            window_days integer NOT NULL CHECK (window_days BETWEEN 1 AND 90),
            booking_count integer NOT NULL CHECK (booking_count >= 0),
            gross_booking_value_minor bigint NOT NULL CHECK (gross_booking_value_minor >= 0),
            gross_collected_minor bigint NOT NULL CHECK (gross_collected_minor >= 0),
            realized_platform_revenue_minor bigint NOT NULL,
            refunded_booking_count integer NOT NULL CHECK (refunded_booking_count >= 0),
            refunded_minor bigint NOT NULL CHECK (refunded_minor >= 0),
            refund_rate double precision,
            payment_processing_cost_minor bigint NOT NULL CHECK (
                payment_processing_cost_minor >= 0
            ),
            support_cost_minor bigint NOT NULL CHECK (support_cost_minor >= 0),
            support_minutes integer NOT NULL CHECK (support_minutes >= 0),
            verification_cost_minor bigint NOT NULL CHECK (verification_cost_minor >= 0),
            host_acquisition_cost_minor bigint NOT NULL CHECK (
                host_acquisition_cost_minor >= 0
            ),
            traveller_acquisition_cost_minor bigint NOT NULL CHECK (
                traveller_acquisition_cost_minor >= 0
            ),
            refund_handling_cost_minor bigint NOT NULL CHECK (refund_handling_cost_minor >= 0),
            fraud_cost_minor bigint NOT NULL CHECK (fraud_cost_minor >= 0),
            chargeback_cost_minor bigint NOT NULL CHECK (chargeback_cost_minor >= 0),
            other_cost_minor bigint NOT NULL CHECK (other_cost_minor >= 0),
            variable_cost_minor bigint NOT NULL CHECK (variable_cost_minor >= 0),
            contribution_margin_minor bigint NOT NULL,
            contribution_margin_per_booking_minor double precision,
            payment_cost_bps double precision,
            support_minutes_per_booking double precision,
            fee_observation_count integer NOT NULL CHECK (fee_observation_count >= 0),
            fee_acceptance_rate double precision,
            min_economic_bookings integer NOT NULL CHECK (min_economic_bookings >= 0),
            min_contribution_margin_per_booking_minor bigint NOT NULL,
            max_payment_cost_bps integer NOT NULL CHECK (max_payment_cost_bps >= 0),
            max_support_minutes_per_booking double precision NOT NULL CHECK (
                max_support_minutes_per_booking >= 0
            ),
            max_refund_rate double precision NOT NULL CHECK (
                max_refund_rate BETWEEN 0 AND 1
            ),
            min_fee_observations integer NOT NULL CHECK (min_fee_observations >= 0),
            cost_capture_complete boolean NOT NULL,
            cost_capture_evidence_ref varchar(240),
            economics_ready boolean NOT NULL,
            blockers text[] NOT NULL DEFAULT '{}',
            evidence_sha256 varchar(64) NOT NULL CHECK (length(evidence_sha256) = 64),
            created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (refund_rate IS NULL OR refund_rate BETWEEN 0 AND 1),
            CHECK (fee_acceptance_rate IS NULL OR fee_acceptance_rate BETWEEN 0 AND 1)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_economic_snapshots_corridor_created "
        "ON pilot_economic_snapshots "
        "(corridor_id, resource_type, currency, created_at DESC, id DESC)"
    )

    op.execute(
        "ALTER TABLE pilot_launch_decisions ADD COLUMN economic_snapshot_id uuid "
        "REFERENCES pilot_economic_snapshots(id) ON DELETE RESTRICT"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_pilot_economics_immutable_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'pilot economics evidence is append-only';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table in (
        "pilot_cost_events",
        "pilot_fee_experiment_observations",
        "pilot_economic_snapshots",
    ):
        op.execute(
            f"CREATE TRIGGER trg_{table}_immutable BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_pilot_economics_immutable_mutation()"
        )


def downgrade() -> None:
    op.execute("ALTER TABLE pilot_launch_decisions DROP COLUMN IF EXISTS economic_snapshot_id")
    for table in (
        "pilot_economic_snapshots",
        "pilot_fee_experiment_observations",
        "pilot_cost_events",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS reject_pilot_economics_immutable_mutation()")
    op.execute("DROP TABLE IF EXISTS pilot_economic_snapshots")
    op.execute("DROP TABLE IF EXISTS pilot_fee_experiment_observations")
    op.execute("DROP TABLE IF EXISTS pilot_fee_experiments")
    op.execute("DROP TABLE IF EXISTS pilot_cost_events")
