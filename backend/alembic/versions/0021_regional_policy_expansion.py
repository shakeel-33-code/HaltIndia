"""regional policy packs, compliance evidence and gated expansion

Revision ID: 0021
Revises: 0020
"""

from __future__ import annotations

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE policy_jurisdictions (
            id uuid PRIMARY KEY,
            code varchar(80) NOT NULL UNIQUE,
            name varchar(160) NOT NULL,
            country_code varchar(2) NOT NULL CHECK (country_code ~ '^[A-Z]{2}$'),
            region_code varchar(40),
            bounds geometry(Polygon,4326) NOT NULL,
            state varchar(16) NOT NULL DEFAULT 'draft' CHECK (
                state IN ('draft','active','retired')
            ),
            legal_owner_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            legal_review_ref varchar(240),
            created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_policy_jurisdictions_bounds ON policy_jurisdictions USING gist (bounds)")
    op.execute(
        """
        CREATE TABLE jurisdiction_policy_packs (
            id uuid PRIMARY KEY,
            jurisdiction_id uuid NOT NULL REFERENCES policy_jurisdictions(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL CHECK (
                resource_type IN ('parking','stay','travel_program')
            ),
            version integer NOT NULL CHECK (version > 0),
            state varchar(16) NOT NULL DEFAULT 'draft' CHECK (
                state IN ('draft','approved','retired')
            ),
            launch_supported boolean NOT NULL DEFAULT false,
            requires_license boolean NOT NULL DEFAULT false,
            license_kind varchar(80),
            tax_bps integer NOT NULL DEFAULT 0 CHECK (tax_bps BETWEEN 0 AND 10000),
            invoice_required boolean NOT NULL DEFAULT false,
            requirements jsonb NOT NULL DEFAULT '{}'::jsonb,
            legal_review_ref varchar(240),
            effective_at timestamptz NOT NULL DEFAULT now(),
            created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (jurisdiction_id,resource_type,version),
            CHECK (NOT requires_license OR license_kind IS NOT NULL),
            CHECK (state <> 'approved' OR legal_review_ref IS NOT NULL)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_jurisdiction_policy_approved ON jurisdiction_policy_packs "
        "(jurisdiction_id,resource_type) WHERE state='approved'"
    )
    op.execute(
        """
        CREATE TABLE resource_compliance_evidence (
            id uuid PRIMARY KEY,
            jurisdiction_id uuid NOT NULL REFERENCES policy_jurisdictions(id) ON DELETE RESTRICT,
            resource_type varchar(24) NOT NULL CHECK (
                resource_type IN ('parking','stay','travel_program')
            ),
            resource_id uuid NOT NULL,
            evidence_type varchar(40) NOT NULL CHECK (
                evidence_type IN ('license','permit','registration','tax','insurance','other')
            ),
            license_kind varchar(80),
            license_reference varchar(160),
            evidence_ref varchar(240) NOT NULL,
            issued_on date,
            expires_on date,
            state varchar(16) NOT NULL DEFAULT 'pending' CHECK (
                state IN ('pending','approved','rejected','expired','revoked')
            ),
            submitted_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_at timestamptz,
            rejection_reason varchar(1000),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CHECK (expires_on IS NULL OR issued_on IS NULL OR expires_on >= issued_on)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_resource_compliance_lookup ON resource_compliance_evidence "
        "(jurisdiction_id,resource_type,resource_id,state,expires_on)"
    )
    op.execute(
        """
        CREATE TABLE corridor_expansion_plans (
            id uuid PRIMARY KEY,
            source_corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
            target_jurisdiction_id uuid NOT NULL REFERENCES policy_jurisdictions(id) ON DELETE RESTRICT,
            target_code varchar(80) NOT NULL,
            target_version integer NOT NULL CHECK (target_version > 0),
            target_name varchar(160) NOT NULL,
            acquisition_cohort varchar(160) NOT NULL,
            min_latitude double precision NOT NULL CHECK (min_latitude BETWEEN -90 AND 90),
            min_longitude double precision NOT NULL CHECK (min_longitude BETWEEN -180 AND 180),
            max_latitude double precision NOT NULL CHECK (max_latitude BETWEEN -90 AND 90),
            max_longitude double precision NOT NULL CHECK (max_longitude BETWEEN -180 AND 180),
            required_resource_types text[] NOT NULL DEFAULT ARRAY['parking']::text[],
            operational_snapshot_id uuid NOT NULL REFERENCES pilot_evidence_snapshots(id) ON DELETE RESTRICT,
            economic_snapshot_id uuid NOT NULL REFERENCES pilot_economic_snapshots(id) ON DELETE RESTRICT,
            compliance_review_ref varchar(240) NOT NULL,
            state varchar(16) NOT NULL DEFAULT 'draft' CHECK (
                state IN ('draft','approved','materialized','cancelled')
            ),
            created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            approved_by_user_id uuid REFERENCES users(id) ON DELETE RESTRICT,
            approved_at timestamptz,
            materialized_corridor_id uuid REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (target_code,target_version),
            CHECK (min_latitude < max_latitude),
            CHECK (min_longitude < max_longitude),
            CHECK (cardinality(required_resource_types) > 0),
            CHECK (required_resource_types <@ ARRAY['parking','stay','travel_program']::text[])
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_corridor_expansion_plans_state ON corridor_expansion_plans "
        "(state,created_at DESC,id DESC)"
    )

    op.execute(
        "ALTER TABLE booking_commercial_snapshots ADD COLUMN jurisdiction_policy_pack_id uuid "
        "REFERENCES jurisdiction_policy_packs(id) ON DELETE RESTRICT"
    )
    op.execute(
        "ALTER TABLE booking_commercial_snapshots ADD COLUMN invoice_required boolean "
        "NOT NULL DEFAULT false"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_policy_evidence_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'approved regional policy evidence is immutable';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_policy_pack_approved_immutable
        BEFORE UPDATE OR DELETE ON jurisdiction_policy_packs
        FOR EACH ROW WHEN (OLD.state='approved')
        EXECUTE FUNCTION reject_policy_evidence_mutation()
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE booking_commercial_snapshots DROP COLUMN IF EXISTS invoice_required")
    op.execute("ALTER TABLE booking_commercial_snapshots DROP COLUMN IF EXISTS jurisdiction_policy_pack_id")
    op.execute("DROP TRIGGER IF EXISTS trg_policy_pack_approved_immutable ON jurisdiction_policy_packs")
    op.execute("DROP FUNCTION IF EXISTS reject_policy_evidence_mutation()")
    op.execute("DROP TABLE IF EXISTS corridor_expansion_plans")
    op.execute("DROP TABLE IF EXISTS resource_compliance_evidence")
    op.execute("DROP TABLE IF EXISTS jurisdiction_policy_packs")
    op.execute("DROP TABLE IF EXISTS policy_jurisdictions")
