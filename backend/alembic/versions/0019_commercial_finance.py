"""commercial policy, financial ledger, settlements and payouts

Revision ID: 0019
Revises: 0018
"""

from __future__ import annotations

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


BASELINE_PARKING_POLICY_ID = "00000000-0000-0000-0000-000000001901"
BASELINE_STAY_POLICY_ID = "00000000-0000-0000-0000-000000001902"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE commercial_policy_revisions (
            id uuid PRIMARY KEY,
            corridor_id uuid REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL CHECK (resource_type IN ('parking','stay')),
            version integer NOT NULL CHECK (version > 0),
            state varchar(16) NOT NULL CHECK (state IN ('draft','approved','retired')),
            traveller_fee_bps integer NOT NULL DEFAULT 0 CHECK (
                traveller_fee_bps BETWEEN 0 AND 10000
            ),
            supplier_fee_bps integer NOT NULL DEFAULT 0 CHECK (
                supplier_fee_bps BETWEEN 0 AND 10000
            ),
            tax_bps integer NOT NULL DEFAULT 0 CHECK (tax_bps BETWEEN 0 AND 10000),
            free_cancellation_hours_before integer NOT NULL DEFAULT 24 CHECK (
                free_cancellation_hours_before BETWEEN 0 AND 8760
            ),
            refund_percent_after_cutoff integer NOT NULL DEFAULT 100 CHECK (
                refund_percent_after_cutoff BETWEEN 0 AND 100
            ),
            refund_percent_after_start integer NOT NULL DEFAULT 0 CHECK (
                refund_percent_after_start BETWEEN 0 AND 100
            ),
            settlement_hold_hours integer NOT NULL DEFAULT 24 CHECK (
                settlement_hold_hours BETWEEN 0 AND 8760
            ),
            effective_at timestamptz NOT NULL DEFAULT now(),
            created_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (corridor_id, resource_type, version)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_commercial_policy_global_approved "
        "ON commercial_policy_revisions (resource_type) "
        "WHERE corridor_id IS NULL AND state='approved'"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_commercial_policy_corridor_approved "
        "ON commercial_policy_revisions (corridor_id, resource_type) "
        "WHERE corridor_id IS NOT NULL AND state='approved'"
    )
    op.execute(
        f"""
        INSERT INTO commercial_policy_revisions (
            id, corridor_id, resource_type, version, state,
            traveller_fee_bps, supplier_fee_bps, tax_bps,
            free_cancellation_hours_before, refund_percent_after_cutoff,
            refund_percent_after_start, settlement_hold_hours, effective_at
        ) VALUES
        ('{BASELINE_PARKING_POLICY_ID}', NULL, 'parking', 1, 'approved',
         0, 0, 0, 24, 100, 0, 24, now()),
        ('{BASELINE_STAY_POLICY_ID}', NULL, 'stay', 1, 'approved', 0, 0, 0, 24, 50, 0, 24, now())
        """
    )

    op.execute(
        """
        CREATE TABLE booking_commercial_snapshots (
            booking_id uuid PRIMARY KEY REFERENCES bookings(id) ON DELETE RESTRICT,
            policy_revision_id uuid NOT NULL
                REFERENCES commercial_policy_revisions(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL,
            supplier_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            base_amount_minor bigint NOT NULL CHECK (base_amount_minor > 0),
            traveller_fee_minor bigint NOT NULL CHECK (traveller_fee_minor >= 0),
            supplier_fee_minor bigint NOT NULL CHECK (supplier_fee_minor >= 0),
            tax_minor bigint NOT NULL CHECK (tax_minor >= 0),
            gross_collected_minor bigint NOT NULL CHECK (gross_collected_minor > 0),
            supplier_net_minor bigint NOT NULL CHECK (supplier_net_minor >= 0),
            platform_net_minor bigint NOT NULL CHECK (platform_net_minor >= 0),
            free_cancellation_hours_before integer NOT NULL,
            refund_percent_after_cutoff integer NOT NULL,
            refund_percent_after_start integer NOT NULL,
            settlement_hold_hours integer NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (gross_collected_minor = base_amount_minor + traveller_fee_minor + tax_minor),
            CHECK (supplier_net_minor = base_amount_minor - supplier_fee_minor),
            CHECK (platform_net_minor = traveller_fee_minor + supplier_fee_minor)
        )
        """
    )

    op.execute(
        """
        CREATE TABLE financial_journals (
            id uuid PRIMARY KEY,
            booking_id uuid REFERENCES bookings(id) ON DELETE RESTRICT,
            journal_type varchar(24) NOT NULL CHECK (
                journal_type IN ('capture','refund','payout','chargeback','adjustment')
            ),
            reference_type varchar(32) NOT NULL,
            reference_id uuid NOT NULL,
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (journal_type, reference_type, reference_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE financial_entries (
            id uuid PRIMARY KEY,
            journal_id uuid NOT NULL REFERENCES financial_journals(id) ON DELETE RESTRICT,
            account_code varchar(40) NOT NULL,
            direction varchar(8) NOT NULL CHECK (direction IN ('debit','credit')),
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            supplier_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_financial_entries_journal ON financial_entries (journal_id, id)")
    op.execute(
        "CREATE INDEX ix_financial_entries_supplier ON financial_entries "
        "(supplier_user_id, created_at DESC) WHERE supplier_user_id IS NOT NULL"
    )

    op.execute(
        """
        CREATE TABLE supplier_financial_accounts (
            supplier_user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
            payout_mode varchar(24) NOT NULL DEFAULT 'manual_external' CHECK (
                payout_mode IN ('manual_external')
            ),
            state varchar(16) NOT NULL DEFAULT 'pending' CHECK (
                state IN ('pending','verified','blocked')
            ),
            destination_reference varchar(240),
            verified_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            verified_at timestamptz,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE supplier_earnings (
            booking_id uuid PRIMARY KEY REFERENCES bookings(id) ON DELETE RESTRICT,
            supplier_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            earned_minor bigint NOT NULL CHECK (earned_minor >= 0),
            refunded_minor bigint NOT NULL DEFAULT 0 CHECK (refunded_minor >= 0),
            available_at timestamptz NOT NULL,
            state varchar(16) NOT NULL DEFAULT 'pending' CHECK (
                state IN ('pending','available','settling','settled','reversed')
            ),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CHECK (refunded_minor <= earned_minor)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_supplier_earnings_settlement ON supplier_earnings "
        "(supplier_user_id, currency, state, available_at, booking_id)"
    )

    op.execute(
        """
        CREATE TABLE settlement_runs (
            id uuid PRIMARY KEY,
            state varchar(16) NOT NULL CHECK (state IN ('created','ready','completed','failed')),
            created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            completed_at timestamptz
        )
        """
    )
    op.execute(
        """
        CREATE TABLE payouts (
            id uuid PRIMARY KEY,
            settlement_run_id uuid NOT NULL REFERENCES settlement_runs(id) ON DELETE RESTRICT,
            supplier_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            status varchar(24) NOT NULL CHECK (
                status IN ('pending_external','paid','failed')
            ),
            instruction_reference varchar(160) NOT NULL,
            external_reference varchar(240),
            confirmed_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            confirmed_at timestamptz,
            UNIQUE (instruction_reference)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE settlement_items (
            id uuid PRIMARY KEY,
            settlement_run_id uuid NOT NULL REFERENCES settlement_runs(id) ON DELETE RESTRICT,
            payout_id uuid NOT NULL REFERENCES payouts(id) ON DELETE RESTRICT,
            booking_id uuid NOT NULL UNIQUE REFERENCES bookings(id) ON DELETE RESTRICT,
            supplier_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            currency varchar(3) NOT NULL,
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE payment_disputes (
            id uuid PRIMARY KEY,
            booking_id uuid NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
            payment_transaction_id uuid NOT NULL
                REFERENCES payment_transactions(id) ON DELETE RESTRICT,
            provider_dispute_id varchar(160) NOT NULL,
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            currency varchar(3) NOT NULL,
            state varchar(24) NOT NULL CHECK (
                state IN ('opened','evidence_required','submitted','won','lost','expired')
            ),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (provider_dispute_id)
        )
        """
    )

    op.execute(
        """
        CREATE TABLE invoice_records (
            id uuid PRIMARY KEY,
            booking_id uuid NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
            document_type varchar(20) NOT NULL CHECK (document_type IN ('invoice','credit_note')),
            document_number varchar(80) NOT NULL UNIQUE,
            currency varchar(3) NOT NULL,
            taxable_amount_minor bigint NOT NULL CHECK (taxable_amount_minor >= 0),
            tax_minor bigint NOT NULL CHECK (tax_minor >= 0),
            total_minor bigint NOT NULL CHECK (total_minor >= 0),
            policy_revision_id uuid NOT NULL
                REFERENCES commercial_policy_revisions(id) ON DELETE RESTRICT,
            related_document_id uuid REFERENCES invoice_records(id) ON DELETE RESTRICT,
            issued_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            issued_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_commercial_immutable_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'commercial financial record is immutable';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table in (
        "booking_commercial_snapshots",
        "financial_journals",
        "financial_entries",
        "settlement_items",
        "invoice_records",
    ):
        op.execute(
            f"CREATE TRIGGER trg_{table}_immutable BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_commercial_immutable_mutation()"
        )


def downgrade() -> None:
    for table in (
        "invoice_records",
        "settlement_items",
        "financial_entries",
        "financial_journals",
        "booking_commercial_snapshots",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS reject_commercial_immutable_mutation()")
    op.execute("DROP TABLE IF EXISTS invoice_records")
    op.execute("DROP TABLE IF EXISTS payment_disputes")
    op.execute("DROP TABLE IF EXISTS settlement_items")
    op.execute("DROP TABLE IF EXISTS payouts")
    op.execute("DROP TABLE IF EXISTS settlement_runs")
    op.execute("DROP TABLE IF EXISTS supplier_earnings")
    op.execute("DROP TABLE IF EXISTS supplier_financial_accounts")
    op.execute("DROP TABLE IF EXISTS financial_entries")
    op.execute("DROP TABLE IF EXISTS financial_journals")
    op.execute("DROP TABLE IF EXISTS booking_commercial_snapshots")
    op.execute("DROP TABLE IF EXISTS commercial_policy_revisions")
