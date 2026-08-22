"""Add typed route services, freshness provenance and observations.

Revision ID: 0010
Revises: 0009
"""

from __future__ import annotations

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE route_services (
          id uuid PRIMARY KEY,
          created_by_user_id uuid NOT NULL REFERENCES users(id),
          reviewed_by_user_id uuid NULL REFERENCES users(id),
          category varchar(24) NOT NULL
            CHECK (
              category IN ('water','sanitation','mechanic','fuel','emergency')
            ),
          name varchar(180) NOT NULL,
          description text NULL,
          location geography(Point,4326) NOT NULL,
          city varchar(120) NOT NULL,
          region varchar(120) NOT NULL,
          country_code varchar(2) NOT NULL,
          moderation_state varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (moderation_state IN ('pending','approved','rejected')),
          operational_state varchar(24) NOT NULL DEFAULT 'open'
            CHECK (
              operational_state IN (
                'open','temporarily_closed','could_not_verify','retired'
              )
            ),
          seasonal_state varchar(16) NOT NULL DEFAULT 'unknown'
            CHECK (seasonal_state IN ('year_round','seasonal','unknown')),
          source_type varchar(24) NOT NULL
            CHECK (
              source_type IN (
                'nomadgrid_staff','business','community','government','partner'
              )
            ),
          source_reference varchar(512) NULL,
          verification_method varchar(32) NOT NULL
            CHECK (
              verification_method IN (
                'staff_checked','business_confirmed','community_confirmed',
                'government_source','partner_feed'
              )
            ),
          last_verified_at timestamptz NULL,
          freshness_expires_at timestamptz NULL,
          confidence_level varchar(16) NOT NULL DEFAULT 'low'
            CHECK (confidence_level IN ('low','medium','high')),
          confidence_reason varchar(120) NOT NULL DEFAULT 'unverified',
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          reviewed_at timestamptz NULL,
          CHECK (
            (moderation_state <> 'approved') OR last_verified_at IS NOT NULL
          ),
          CHECK (
            freshness_expires_at IS NULL OR (
              last_verified_at IS NOT NULL
              AND freshness_expires_at > last_verified_at
            )
          )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_route_services_location "
        "ON route_services USING gist (location)"
    )
    op.execute(
        "CREATE INDEX ix_route_services_public_search "
        "ON route_services (category, moderation_state, operational_state, "
        "freshness_expires_at, id)"
    )
    op.execute(
        "CREATE INDEX ix_route_services_review_queue "
        "ON route_services (moderation_state, created_at, id)"
    )

    op.execute(
        """
        CREATE TABLE water_service_details (
          route_service_id uuid PRIMARY KEY
            REFERENCES route_services(id) ON DELETE CASCADE,
          potable boolean NULL,
          refill_method varchar(24) NOT NULL
            CHECK (refill_method IN ('tap','bottle','tanker','pump','other')),
          vehicle_accessible boolean NOT NULL DEFAULT false
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sanitation_service_details (
          route_service_id uuid PRIMARY KEY
            REFERENCES route_services(id) ON DELETE CASCADE,
          toilet_available boolean NOT NULL DEFAULT false,
          shower_available boolean NOT NULL DEFAULT false,
          waste_disposal_available boolean NOT NULL DEFAULT false,
          grey_water_disposal boolean NOT NULL DEFAULT false,
          black_water_disposal boolean NOT NULL DEFAULT false
        )
        """
    )
    op.execute(
        """
        CREATE TABLE road_service_details (
          route_service_id uuid PRIMARY KEY
            REFERENCES route_services(id) ON DELETE CASCADE,
          service_kind varchar(24) NOT NULL
            CHECK (service_kind IN ('mechanic','fuel','emergency')),
          twenty_four_hours boolean NOT NULL DEFAULT false,
          roadside_assistance boolean NOT NULL DEFAULT false,
          fuel_types varchar(120) NULL,
          emergency_type varchar(80) NULL
        )
        """
    )

    op.execute(
        """
        CREATE TABLE route_service_observations (
          id uuid PRIMARY KEY,
          route_service_id uuid NOT NULL
            REFERENCES route_services(id) ON DELETE CASCADE,
          reporter_user_id uuid NOT NULL REFERENCES users(id),
          observation_type varchar(24) NOT NULL
            CHECK (
              observation_type IN (
                'confirm_open','report_closed','report_incorrect',
                'could_not_verify'
              )
            ),
          moderation_state varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (moderation_state IN ('pending','accepted','rejected')),
          note varchar(1000) NULL,
          idempotency_key varchar(128) NOT NULL,
          observed_at timestamptz NOT NULL DEFAULT now(),
          reviewed_by_user_id uuid NULL REFERENCES users(id),
          reviewed_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (reporter_user_id, idempotency_key)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_route_service_observations_queue "
        "ON route_service_observations (moderation_state, created_at, id)"
    )
    op.execute(
        "CREATE INDEX ix_route_service_observations_service "
        "ON route_service_observations "
        "(route_service_id, moderation_state, observed_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS route_service_observations")
    op.execute("DROP TABLE IF EXISTS road_service_details")
    op.execute("DROP TABLE IF EXISTS sanitation_service_details")
    op.execute("DROP TABLE IF EXISTS water_service_details")
    op.execute("DROP TABLE IF EXISTS route_services")
