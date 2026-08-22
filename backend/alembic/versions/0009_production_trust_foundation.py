"""Add production trust, verification freshness and media processing state.

Revision ID: 0009
Revises: 0008
"""

from __future__ import annotations

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN email_verified boolean NOT NULL DEFAULT false")

    op.execute(
        "ALTER TABLE parking_listings "
        "ADD COLUMN verification_revision integer NOT NULL DEFAULT 1, "
        "ADD COLUMN approved_revision integer NULL"
    )
    op.execute(
        "UPDATE parking_listings SET approved_revision=verification_revision "
        "WHERE verification_state='approved'"
    )
    op.execute(
        "ALTER TABLE parking_listings ADD CONSTRAINT ck_parking_listing_verification_revision "
        "CHECK (verification_revision >= 1 AND "
        "(approved_revision IS NULL OR "
        "(approved_revision >= 1 AND approved_revision <= verification_revision)))"
    )

    op.execute(
        "ALTER TABLE verification_cases ADD COLUMN listing_revision integer NOT NULL DEFAULT 1"
    )
    op.execute("ALTER TABLE verification_cases DROP CONSTRAINT ck_verification_cases_state")
    op.execute(
        "ALTER TABLE verification_cases ADD CONSTRAINT ck_verification_cases_state "
        "CHECK (state IN ('pending','approved','rejected','superseded'))"
    )
    op.execute(
        "CREATE INDEX ix_verification_cases_listing_revision_state "
        "ON verification_cases (listing_id, listing_revision, state, created_at DESC)"
    )

    op.execute(
        "ALTER TABLE listing_media "
        "ADD COLUMN quarantine_key varchar(512) NULL, "
        "ADD COLUMN processed_key varchar(512) NULL, "
        "ADD COLUMN thumbnail_key varchar(512) NULL, "
        "ADD COLUMN sha256 varchar(64) NULL, "
        "ADD COLUMN width_px integer NULL, "
        "ADD COLUMN height_px integer NULL, "
        "ADD COLUMN upload_expires_at timestamptz NULL, "
        "ADD COLUMN processed_at timestamptz NULL, "
        "ADD COLUMN processing_attempts integer NOT NULL DEFAULT 0, "
        "ADD COLUMN processing_error_code varchar(80) NULL"
    )
    op.execute("ALTER TABLE listing_media DROP CONSTRAINT ck_listing_media_state")
    op.execute(
        "ALTER TABLE listing_media ADD CONSTRAINT ck_listing_media_state "
        "CHECK (state IN "
        "('registered','uploading','processing','ready','rejected','archived','deleted'))"
    )
    op.execute(
        "ALTER TABLE listing_media ADD CONSTRAINT ck_listing_media_dimensions "
        "CHECK ((width_px IS NULL AND height_px IS NULL) OR "
        "(width_px > 0 AND height_px > 0))"
    )

    op.execute("""
        CREATE TABLE media_processing_jobs (
          id uuid PRIMARY KEY,
          media_id uuid NOT NULL UNIQUE REFERENCES listing_media(id) ON DELETE CASCADE,
          status varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending','processing','processed','failed')),
          attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
          available_at timestamptz NOT NULL DEFAULT now(),
          locked_at timestamptz NULL,
          last_error_code varchar(80) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          processed_at timestamptz NULL
        )
    """)
    op.execute(
        "CREATE INDEX ix_media_processing_jobs_due "
        "ON media_processing_jobs (available_at, created_at, id) "
        "WHERE status IN ('pending','failed')"
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION nomadgrid_invalidate_listing_verification(
          p_listing_id uuid
        ) RETURNS void AS $$
        BEGIN
          UPDATE parking_listings
             SET verification_revision = verification_revision + 1,
                 verification_state = 'unverified',
                 state = CASE
                   WHEN state IN ('submitted','under_review','approved','published')
                     THEN 'paused'
                   ELSE state
                 END,
                 updated_at = now()
           WHERE id = p_listing_id AND state <> 'archived';

          UPDATE verification_cases
             SET state = 'superseded'
           WHERE listing_id = p_listing_id AND state = 'pending';
        END;
        $$ LANGUAGE plpgsql
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_invalidate_listing_verification(uuid)")
    op.execute("DROP TABLE IF EXISTS media_processing_jobs")
    op.execute("ALTER TABLE listing_media DROP CONSTRAINT IF EXISTS ck_listing_media_dimensions")
    op.execute("ALTER TABLE listing_media DROP CONSTRAINT ck_listing_media_state")
    op.execute(
        "ALTER TABLE listing_media "
        "DROP COLUMN IF EXISTS processing_error_code, "
        "DROP COLUMN IF EXISTS processing_attempts, "
        "DROP COLUMN IF EXISTS processed_at, "
        "DROP COLUMN IF EXISTS upload_expires_at, "
        "DROP COLUMN IF EXISTS height_px, "
        "DROP COLUMN IF EXISTS width_px, "
        "DROP COLUMN IF EXISTS sha256, "
        "DROP COLUMN IF EXISTS thumbnail_key, "
        "DROP COLUMN IF EXISTS processed_key, "
        "DROP COLUMN IF EXISTS quarantine_key"
    )
    op.execute(
        "UPDATE listing_media SET state='archived' "
        "WHERE state IN ('uploading','processing','deleted')"
    )
    op.execute(
        "ALTER TABLE listing_media ADD CONSTRAINT ck_listing_media_state "
        "CHECK (state IN ('registered','ready','rejected','archived'))"
    )
    op.execute("DROP INDEX IF EXISTS ix_verification_cases_listing_revision_state")
    op.execute("ALTER TABLE verification_cases DROP CONSTRAINT ck_verification_cases_state")
    op.execute("UPDATE verification_cases SET state='rejected' WHERE state='superseded'")
    op.execute("ALTER TABLE verification_cases DROP COLUMN IF EXISTS listing_revision")
    op.execute(
        "ALTER TABLE verification_cases ADD CONSTRAINT ck_verification_cases_state "
        "CHECK (state IN ('pending','approved','rejected'))"
    )
    op.execute(
        "ALTER TABLE parking_listings DROP CONSTRAINT IF EXISTS "
        "ck_parking_listing_verification_revision"
    )
    op.execute(
        "ALTER TABLE parking_listings "
        "DROP COLUMN IF EXISTS approved_revision, "
        "DROP COLUMN IF EXISTS verification_revision"
    )
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS email_verified")
