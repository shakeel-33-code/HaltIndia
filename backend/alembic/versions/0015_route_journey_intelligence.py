"""Add first-class trips, route evidence and offline journey packs.

Revision ID: 0015
Revises: 0014
"""

from __future__ import annotations

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE journey_trips (
          id uuid PRIMARY KEY,
          owner_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          vehicle_id uuid NULL REFERENCES vehicles(id) ON DELETE SET NULL,
          name varchar(160) NOT NULL,
          state varchar(20) NOT NULL DEFAULT 'active'
            CHECK (state IN ('active','archived')),
          origin geography(Point,4326) NOT NULL,
          destination geography(Point,4326) NOT NULL,
          route geography(LineString,4326) NOT NULL,
          route_distance_m bigint NOT NULL CHECK (route_distance_m > 0),
          route_duration_s bigint NOT NULL CHECK (route_duration_s > 0),
          routing_provider varchar(64) NOT NULL,
          routing_provider_version varchar(64) NOT NULL,
          route_revision integer NOT NULL DEFAULT 1 CHECK (route_revision >= 1),
          calculated_at timestamptz NOT NULL DEFAULT now(),
          route_expires_at timestamptz NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (route_expires_at > calculated_at)
        );
        CREATE INDEX ix_journey_trips_owner
          ON journey_trips (owner_user_id, state, updated_at DESC, id);
        CREATE INDEX ix_journey_trips_route
          ON journey_trips USING gist (route);

        CREATE TABLE journey_waypoints (
          id uuid PRIMARY KEY,
          trip_id uuid NOT NULL REFERENCES journey_trips(id) ON DELETE CASCADE,
          position smallint NOT NULL CHECK (position BETWEEN 1 AND 50),
          location geography(Point,4326) NOT NULL,
          label varchar(160) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (trip_id, position)
        );
        CREATE INDEX ix_journey_waypoints_location
          ON journey_waypoints USING gist (location);

        CREATE TABLE route_corrections (
          id uuid PRIMARY KEY,
          trip_id uuid NULL REFERENCES journey_trips(id) ON DELETE SET NULL,
          reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          category varchar(32) NOT NULL CHECK (category IN (
            'road_closed','private_road','low_clearance','narrow_access',
            'poor_surface','seasonal_access','vehicle_restriction','wrong_location','other'
          )),
          location geography(Point,4326) NOT NULL,
          note text NOT NULL CHECK (char_length(note) BETWEEN 5 AND 2000),
          max_height_cm integer NULL CHECK (max_height_cm IS NULL OR max_height_cm > 0),
          max_width_cm integer NULL CHECK (max_width_cm IS NULL OR max_width_cm > 0),
          max_weight_kg integer NULL CHECK (max_weight_kg IS NULL OR max_weight_kg > 0),
          moderation_state varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (moderation_state IN ('pending','approved','rejected','resolved')),
          idempotency_key varchar(120) NOT NULL,
          reviewed_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          reviewed_at timestamptz NULL,
          resolution_note text NULL CHECK (
            resolution_note IS NULL OR char_length(resolution_note) <= 2000
          ),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (reporter_user_id, idempotency_key)
        );
        CREATE INDEX ix_route_corrections_location
          ON route_corrections USING gist (location);
        CREATE INDEX ix_route_corrections_review_queue
          ON route_corrections (moderation_state, created_at, id);

        CREATE TABLE offline_trip_packs (
          id uuid PRIMARY KEY,
          trip_id uuid NOT NULL REFERENCES journey_trips(id) ON DELETE CASCADE,
          owner_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          route_revision integer NOT NULL CHECK (route_revision >= 1),
          snapshot jsonb NOT NULL,
          generated_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL,
          CHECK (expires_at > generated_at),
          UNIQUE (trip_id, route_revision)
        );
        CREATE INDEX ix_offline_trip_packs_owner
          ON offline_trip_packs (owner_user_id, generated_at DESC, id);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS offline_trip_packs")
    op.execute("DROP TABLE IF EXISTS route_corrections")
    op.execute("DROP TABLE IF EXISTS journey_waypoints")
    op.execute("DROP TABLE IF EXISTS journey_trips")
