"""Add trusted contacts, check-ins, safety sharing and incident response.

Revision ID: 0025
Revises: 0024
"""

from __future__ import annotations

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE traveller_trusted_contacts (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name varchar(160) NOT NULL,
          email varchar(320) NULL,
          phone varchar(40) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (email IS NOT NULL OR phone IS NOT NULL)
        );
        CREATE INDEX ix_trusted_contacts_user ON traveller_trusted_contacts (user_id,created_at,id);

        CREATE TABLE booking_checkins (
          booking_id uuid PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
          traveller_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          expected_at timestamptz NOT NULL,
          grace_minutes integer NOT NULL DEFAULT 60 CHECK (grace_minutes BETWEEN 5 AND 1440),
          state varchar(20) NOT NULL DEFAULT 'expected'
            CHECK (state IN ('expected','checked_in','missed','resolved','cancelled')),
          checked_in_at timestamptz NULL,
          missed_at timestamptz NULL,
          resolved_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_booking_checkins_due ON booking_checkins (state,expected_at,booking_id);

        CREATE TABLE traveller_location_reports (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          booking_id uuid NULL REFERENCES bookings(id) ON DELETE CASCADE,
          location geography(Point,4326) NOT NULL,
          accuracy_m integer NULL CHECK (accuracy_m IS NULL OR accuracy_m BETWEEN 0 AND 100000),
          shareable boolean NOT NULL DEFAULT false,
          reported_at timestamptz NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_traveller_location_reports_user ON traveller_location_reports (user_id,reported_at DESC,id);
        CREATE INDEX ix_traveller_location_reports_location ON traveller_location_reports USING GIST (location);

        CREATE TABLE safety_share_links (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          booking_id uuid NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
          trusted_contact_id uuid NOT NULL REFERENCES traveller_trusted_contacts(id) ON DELETE CASCADE,
          token_sha256 char(64) NOT NULL UNIQUE,
          expires_at timestamptz NOT NULL,
          revoked_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          CHECK (expires_at > created_at)
        );
        CREATE INDEX ix_safety_share_links_user ON safety_share_links (user_id,expires_at DESC,id);

        CREATE TABLE safety_incidents (
          id uuid PRIMARY KEY,
          corridor_id uuid NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
          booking_id uuid NULL REFERENCES bookings(id) ON DELETE SET NULL,
          trip_id uuid NULL REFERENCES journey_trips(id) ON DELETE SET NULL,
          reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          category varchar(32) NOT NULL CHECK (category IN ('missed_checkin','arrival_failure','harassment','medical','vehicle','property','route','other')),
          severity varchar(16) NOT NULL CHECK (severity IN ('low','medium','high','critical')),
          state varchar(24) NOT NULL DEFAULT 'open' CHECK (state IN ('open','acknowledged','escalated','resolved','closed')),
          summary varchar(240) NOT NULL,
          details text NULL CHECK (details IS NULL OR char_length(details)<=10000),
          assigned_user_id uuid NULL REFERENCES users(id) ON DELETE SET NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          resolved_at timestamptz NULL
        );
        CREATE INDEX ix_safety_incidents_queue ON safety_incidents (state,severity,created_at,id);
        CREATE INDEX ix_safety_incidents_corridor ON safety_incidents (corridor_id,state,created_at,id);

        CREATE TABLE safety_incident_events (
          id uuid PRIMARY KEY,
          incident_id uuid NOT NULL REFERENCES safety_incidents(id) ON DELETE CASCADE,
          actor_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          action varchar(40) NOT NULL,
          note varchar(2000) NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_safety_incident_events_incident ON safety_incident_events (incident_id,created_at,id);

        CREATE TABLE regional_emergency_contacts (
          id uuid PRIMARY KEY,
          country_code varchar(2) NOT NULL,
          region varchar(120) NULL,
          service varchar(40) NOT NULL CHECK (service IN ('general','police','ambulance','fire','roadside')),
          contact_value varchar(120) NOT NULL,
          source_ref varchar(500) NOT NULL,
          reviewed_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          reviewed_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NULL,
          UNIQUE (country_code,region,service)
        );

        CREATE OR REPLACE FUNCTION nomadgrid_immutable_incident_event() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'safety incident events are append-only';
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_safety_incident_events_immutable
          BEFORE UPDATE OR DELETE ON safety_incident_events
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_immutable_incident_event();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_safety_incident_events_immutable ON safety_incident_events")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_immutable_incident_event()")
    op.execute("DROP TABLE IF EXISTS regional_emergency_contacts")
    op.execute("DROP TABLE IF EXISTS safety_incident_events")
    op.execute("DROP TABLE IF EXISTS safety_incidents")
    op.execute("DROP TABLE IF EXISTS safety_share_links")
    op.execute("DROP TABLE IF EXISTS traveller_location_reports")
    op.execute("DROP TABLE IF EXISTS booking_checkins")
    op.execute("DROP TABLE IF EXISTS traveller_trusted_contacts")
