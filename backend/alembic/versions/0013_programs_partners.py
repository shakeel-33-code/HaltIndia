"""Add travel-program operator, commerce, protection and partner tooling.

Revision ID: 0013
Revises: 0012
"""

from __future__ import annotations

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE operator_profiles (
          user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          business_name varchar(160) NOT NULL,
          legal_name varchar(200) NOT NULL,
          registration_number varchar(120) NOT NULL,
          license_reference varchar(160) NULL,
          insurance_reference varchar(160) NULL,
          insurance_expires_on date NULL,
          website_url text NULL,
          verification_state varchar(20) NOT NULL DEFAULT 'draft'
            CHECK (verification_state IN (
              'draft','pending','approved','rejected','suspended'
            )),
          verification_revision integer NOT NULL DEFAULT 1
            CHECK (verification_revision >= 1),
          approved_revision integer NULL CHECK (
            approved_revision IS NULL OR approved_revision >= 1
          ),
          reviewed_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          reviewed_at timestamptz NULL,
          rejection_reason text NULL CHECK (
            rejection_reason IS NULL OR char_length(rejection_reason) <= 1000
          ),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (
            approved_revision IS NULL
            OR approved_revision <= verification_revision
          )
        );
        CREATE INDEX ix_operator_profiles_verification
          ON operator_profiles (verification_state, updated_at, user_id);

        CREATE TABLE operator_verification_cases (
          id uuid PRIMARY KEY,
          operator_user_id uuid NOT NULL
            REFERENCES operator_profiles(user_id) ON DELETE CASCADE,
          profile_revision integer NOT NULL CHECK (profile_revision >= 1),
          state varchar(20) NOT NULL DEFAULT 'pending'
            CHECK (state IN ('pending','approved','rejected','superseded')),
          reviewer_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          reason text NULL CHECK (reason IS NULL OR char_length(reason) <= 1000),
          created_at timestamptz NOT NULL DEFAULT now(),
          reviewed_at timestamptz NULL
        );
        CREATE UNIQUE INDEX uq_operator_verification_pending
          ON operator_verification_cases (operator_user_id)
          WHERE state='pending';
        CREATE INDEX ix_operator_verification_queue
          ON operator_verification_cases (state, created_at, id);

        CREATE TABLE travel_programs (
          id uuid PRIMARY KEY,
          operator_user_id uuid NOT NULL
            REFERENCES operator_profiles(user_id) ON DELETE RESTRICT,
          slug varchar(140) NOT NULL UNIQUE,
          title varchar(180) NOT NULL,
          summary varchar(500) NOT NULL,
          description text NOT NULL CHECK (
            char_length(description) BETWEEN 20 AND 8000
          ),
          category varchar(24) NOT NULL CHECK (category IN (
            'tour','adventure','expedition','experience','retreat','other'
          )),
          commerce_mode varchar(24) NOT NULL CHECK (commerce_mode IN (
            'lead','affiliate','marketplace_booking'
          )),
          payment_control varchar(24) NOT NULL CHECK (payment_control IN (
            'operator','affiliate_partner','nomadgrid'
          )),
          refund_responsibility varchar(24) NOT NULL CHECK (
            refund_responsibility IN (
              'operator','affiliate_partner','nomadgrid'
            )
          ),
          primary_location geography(Point,4326) NOT NULL,
          route_context varchar(500) NULL,
          duration_minutes integer NOT NULL CHECK (
            duration_minutes BETWEEN 30 AND 43200
          ),
          minimum_age smallint NULL CHECK (
            minimum_age IS NULL OR minimum_age BETWEEN 0 AND 100
          ),
          maximum_party_size integer NOT NULL CHECK (
            maximum_party_size BETWEEN 1 AND 500
          ),
          external_booking_url text NULL,
          free_cancellation_hours_before integer NOT NULL DEFAULT 48
            CHECK (free_cancellation_hours_before BETWEEN 0 AND 8760),
          refund_percent_after_cutoff smallint NOT NULL DEFAULT 50
            CHECK (refund_percent_after_cutoff BETWEEN 0 AND 100),
          state varchar(24) NOT NULL DEFAULT 'draft' CHECK (state IN (
            'draft','submitted','under_review','approved','rejected',
            'published','paused','archived'
          )),
          verification_revision integer NOT NULL DEFAULT 1
            CHECK (verification_revision >= 1),
          approved_revision integer NULL CHECK (
            approved_revision IS NULL OR approved_revision >= 1
          ),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (
            approved_revision IS NULL
            OR approved_revision <= verification_revision
          ),
          CHECK (
            (commerce_mode='lead'
              AND payment_control='operator'
              AND refund_responsibility='operator'
              AND external_booking_url IS NULL)
            OR
            (commerce_mode='affiliate'
              AND payment_control='affiliate_partner'
              AND refund_responsibility='affiliate_partner'
              AND external_booking_url IS NOT NULL)
            OR
            (commerce_mode='marketplace_booking'
              AND payment_control='nomadgrid'
              AND refund_responsibility='nomadgrid'
              AND external_booking_url IS NULL)
          )
        );
        CREATE INDEX ix_travel_programs_location
          ON travel_programs USING gist (primary_location);
        CREATE INDEX ix_travel_programs_operator_state
          ON travel_programs (operator_user_id, state, updated_at DESC, id);
        CREATE INDEX ix_travel_programs_public
          ON travel_programs (created_at DESC, id DESC)
          WHERE state='published';

        CREATE TABLE travel_program_revisions (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE CASCADE,
          revision_no integer NOT NULL CHECK (revision_no >= 1),
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          snapshot jsonb NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (program_id, revision_no)
        );

        CREATE TABLE travel_program_verification_cases (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE CASCADE,
          program_revision integer NOT NULL CHECK (program_revision >= 1),
          state varchar(20) NOT NULL DEFAULT 'pending'
            CHECK (state IN ('pending','approved','rejected','superseded')),
          reviewer_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          reason text NULL CHECK (reason IS NULL OR char_length(reason) <= 1000),
          created_at timestamptz NOT NULL DEFAULT now(),
          reviewed_at timestamptz NULL
        );
        CREATE UNIQUE INDEX uq_travel_program_verification_pending
          ON travel_program_verification_cases (program_id)
          WHERE state='pending';
        CREATE INDEX ix_travel_program_verification_queue
          ON travel_program_verification_cases (state, created_at, id);

        CREATE TABLE travel_program_departures (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE CASCADE,
          starts_at timestamptz NOT NULL,
          ends_at timestamptz NOT NULL,
          capacity integer NOT NULL CHECK (capacity BETWEEN 1 AND 10000),
          unit_price_minor bigint NULL CHECK (
            unit_price_minor IS NULL OR unit_price_minor BETWEEN 1 AND 100000000
          ),
          currency varchar(3) NULL CHECK (
            currency IS NULL OR currency ~ '^[A-Z]{3}$'
          ),
          status varchar(20) NOT NULL DEFAULT 'scheduled'
            CHECK (status IN ('scheduled','cancelled','completed')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (ends_at > starts_at),
          UNIQUE (program_id, starts_at)
        );
        CREATE INDEX ix_travel_program_departures_public
          ON travel_program_departures (starts_at, program_id, id)
          WHERE status='scheduled';

        CREATE TABLE travel_program_leads (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE RESTRICT,
          traveller_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          departure_id uuid NULL
            REFERENCES travel_program_departures(id) ON DELETE SET NULL,
          idempotency_key varchar(120) NOT NULL,
          message text NULL CHECK (message IS NULL OR char_length(message) <= 2000),
          state varchar(20) NOT NULL DEFAULT 'new'
            CHECK (state IN ('new','acknowledged','converted','closed')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (traveller_user_id, idempotency_key)
        );
        CREATE INDEX ix_travel_program_leads_operator
          ON travel_program_leads (program_id, state, created_at DESC, id);

        CREATE TABLE travel_program_referrals (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE RESTRICT,
          traveller_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          departure_id uuid NULL
            REFERENCES travel_program_departures(id) ON DELETE SET NULL,
          attribution_token varchar(64) NOT NULL UNIQUE,
          idempotency_key varchar(120) NOT NULL,
          target_url_snapshot text NOT NULL,
          state varchar(20) NOT NULL DEFAULT 'created'
            CHECK (state IN ('created','converted','expired')),
          created_at timestamptz NOT NULL DEFAULT now(),
          converted_at timestamptz NULL,
          UNIQUE (traveller_user_id, idempotency_key)
        );
        CREATE INDEX ix_travel_program_referrals_program
          ON travel_program_referrals (program_id, created_at DESC, id);

        CREATE TABLE travel_program_bookings (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE RESTRICT,
          departure_id uuid NOT NULL
            REFERENCES travel_program_departures(id) ON DELETE RESTRICT,
          traveller_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          participant_count integer NOT NULL CHECK (
            participant_count BETWEEN 1 AND 500
          ),
          status varchar(24) NOT NULL DEFAULT 'pending_payment'
            CHECK (status IN (
              'pending_payment','confirmed','cancellation_pending',
              'cancelled','expired'
            )),
          idempotency_key varchar(120) NOT NULL,
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          unit_price_minor bigint NOT NULL CHECK (
            unit_price_minor BETWEEN 1 AND 100000000
          ),
          total_minor bigint NOT NULL CHECK (
            total_minor BETWEEN 1 AND 50000000000
          ),
          free_cancellation_hours_before integer NOT NULL CHECK (
            free_cancellation_hours_before BETWEEN 0 AND 8760
          ),
          refund_percent_after_cutoff smallint NOT NULL CHECK (
            refund_percent_after_cutoff BETWEEN 0 AND 100
          ),
          payment_expires_at timestamptz NOT NULL,
          confirmed_at timestamptz NULL,
          cancelled_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (traveller_user_id, idempotency_key)
        );
        CREATE INDEX ix_travel_program_bookings_departure
          ON travel_program_bookings (
            departure_id, status, payment_expires_at, created_at, id
          );
        CREATE INDEX ix_travel_program_bookings_traveller
          ON travel_program_bookings (traveller_user_id, created_at DESC, id);

        CREATE TABLE travel_program_payment_orders (
          id uuid PRIMARY KEY,
          program_booking_id uuid NOT NULL UNIQUE
            REFERENCES travel_program_bookings(id) ON DELETE RESTRICT,
          traveller_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          provider varchar(32) NOT NULL,
          provider_order_id varchar(120) NOT NULL UNIQUE,
          amount_minor bigint NOT NULL CHECK (amount_minor > 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          status varchar(20) NOT NULL DEFAULT 'created'
            CHECK (status IN ('created','paid','closed')),
          idempotency_key varchar(120) NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (traveller_user_id, idempotency_key)
        );

        CREATE TABLE travel_program_payment_transactions (
          id uuid PRIMARY KEY,
          program_payment_order_id uuid NOT NULL
            REFERENCES travel_program_payment_orders(id) ON DELETE RESTRICT,
          provider_payment_id varchar(120) NOT NULL UNIQUE,
          amount_minor bigint NOT NULL CHECK (amount_minor > 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          status varchar(20) NOT NULL CHECK (status IN ('captured','failed')),
          created_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE travel_program_refunds (
          id uuid PRIMARY KEY,
          program_booking_id uuid NOT NULL
            REFERENCES travel_program_bookings(id) ON DELETE RESTRICT,
          payment_transaction_id uuid NOT NULL
            REFERENCES travel_program_payment_transactions(id) ON DELETE RESTRICT,
          traveller_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          provider_refund_id varchar(120) NULL UNIQUE,
          amount_minor bigint NOT NULL CHECK (amount_minor > 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          status varchar(20) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending','processed','failed')),
          idempotency_key varchar(120) NOT NULL,
          reason varchar(500) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (traveller_user_id, idempotency_key)
        );
        CREATE INDEX ix_travel_program_refunds_booking
          ON travel_program_refunds (program_booking_id, status, created_at);

        CREATE TABLE travel_program_incidents (
          id uuid PRIMARY KEY,
          program_id uuid NOT NULL REFERENCES travel_programs(id) ON DELETE RESTRICT,
          booking_id uuid NULL
            REFERENCES travel_program_bookings(id) ON DELETE RESTRICT,
          reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          category varchar(32) NOT NULL CHECK (category IN (
            'operator_non_performance','safety','cancellation','refund',
            'misrepresentation','other'
          )),
          severity varchar(16) NOT NULL CHECK (
            severity IN ('low','medium','high','critical')
          ),
          description text NOT NULL CHECK (
            char_length(description) BETWEEN 5 AND 4000
          ),
          state varchar(20) NOT NULL DEFAULT 'pending'
            CHECK (state IN ('pending','in_review','resolved','dismissed')),
          assigned_to_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          resolution_note text NULL CHECK (
            resolution_note IS NULL OR char_length(resolution_note) <= 2000
          ),
          created_at timestamptz NOT NULL DEFAULT now(),
          resolved_at timestamptz NULL
        );
        CREATE INDEX ix_travel_program_incidents_queue
          ON travel_program_incidents (state, severity, created_at, id);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS travel_program_incidents")
    op.execute("DROP TABLE IF EXISTS travel_program_refunds")
    op.execute("DROP TABLE IF EXISTS travel_program_payment_transactions")
    op.execute("DROP TABLE IF EXISTS travel_program_payment_orders")
    op.execute("DROP TABLE IF EXISTS travel_program_bookings")
    op.execute("DROP TABLE IF EXISTS travel_program_referrals")
    op.execute("DROP TABLE IF EXISTS travel_program_leads")
    op.execute("DROP TABLE IF EXISTS travel_program_departures")
    op.execute("DROP TABLE IF EXISTS travel_program_verification_cases")
    op.execute("DROP TABLE IF EXISTS travel_program_revisions")
    op.execute("DROP TABLE IF EXISTS travel_programs")
    op.execute("DROP TABLE IF EXISTS operator_verification_cases")
    op.execute("DROP TABLE IF EXISTS operator_profiles")
