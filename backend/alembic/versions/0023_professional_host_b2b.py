"""Add professional-host organizations, team access and calendar synchronization.

Revision ID: 0023
Revises: 0022
"""

from __future__ import annotations

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE host_organizations (
          id uuid PRIMARY KEY,
          name varchar(160) NOT NULL,
          legal_name varchar(200) NULL,
          owner_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          state varchar(16) NOT NULL DEFAULT 'active'
            CHECK (state IN ('active','suspended','archived')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_host_organizations_owner_state
          ON host_organizations (owner_user_id,state,created_at,id);

        CREATE TABLE host_organization_members (
          organization_id uuid NOT NULL REFERENCES host_organizations(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          role varchar(24) NOT NULL CHECK (role IN ('owner','admin','inventory','finance','support','viewer')),
          state varchar(16) NOT NULL DEFAULT 'active' CHECK (state IN ('active','disabled')),
          invited_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (organization_id,user_id)
        );
        CREATE INDEX ix_host_organization_members_user
          ON host_organization_members (user_id,state,organization_id);

        CREATE TABLE host_organization_properties (
          organization_id uuid NOT NULL REFERENCES host_organizations(id) ON DELETE CASCADE,
          property_id uuid NOT NULL UNIQUE REFERENCES properties(id) ON DELETE RESTRICT,
          assigned_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (organization_id,property_id)
        );
        CREATE INDEX ix_host_organization_properties_org
          ON host_organization_properties (organization_id,property_id);

        CREATE TABLE external_calendar_sources (
          id uuid PRIMARY KEY,
          organization_id uuid NOT NULL REFERENCES host_organizations(id) ON DELETE CASCADE,
          inventory_unit_id uuid NOT NULL REFERENCES inventory_units(id) ON DELETE CASCADE,
          name varchar(160) NOT NULL,
          provider varchar(40) NOT NULL DEFAULT 'ical',
          source_reference varchar(500) NULL,
          state varchar(16) NOT NULL DEFAULT 'active' CHECK (state IN ('active','paused','archived')),
          last_imported_at timestamptz NULL,
          last_import_status varchar(16) NULL CHECK (last_import_status IS NULL OR last_import_status IN ('ok','failed')),
          last_error_code varchar(80) NULL,
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (inventory_unit_id,name)
        );
        CREATE INDEX ix_external_calendar_sources_org
          ON external_calendar_sources (organization_id,state,inventory_unit_id,id);

        CREATE TABLE external_calendar_events (
          id uuid PRIMARY KEY,
          source_id uuid NOT NULL REFERENCES external_calendar_sources(id) ON DELETE CASCADE,
          external_uid varchar(300) NOT NULL,
          starts_at timestamptz NOT NULL,
          ends_at timestamptz NOT NULL,
          summary varchar(300) NULL,
          imported_at timestamptz NOT NULL DEFAULT now(),
          CHECK (ends_at > starts_at),
          UNIQUE (source_id,external_uid)
        );
        CREATE INDEX ix_external_calendar_events_range
          ON external_calendar_events (source_id,starts_at,ends_at,id);

        ALTER TABLE availability_exceptions
          ADD COLUMN external_calendar_event_id uuid NULL
          REFERENCES external_calendar_events(id) ON DELETE CASCADE;
        CREATE UNIQUE INDEX uq_availability_exception_external_event
          ON availability_exceptions (external_calendar_event_id)
          WHERE external_calendar_event_id IS NOT NULL;

        CREATE TABLE host_organization_notes (
          id uuid PRIMARY KEY,
          organization_id uuid NOT NULL REFERENCES host_organizations(id) ON DELETE CASCADE,
          author_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          subject_type varchar(32) NOT NULL CHECK (subject_type IN ('property','booking','inventory','operations')),
          subject_id uuid NULL,
          body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 4000),
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_host_organization_notes_subject
          ON host_organization_notes (organization_id,subject_type,subject_id,created_at DESC,id);

        CREATE OR REPLACE FUNCTION nomadgrid_seed_host_org_owner() RETURNS trigger AS $$
        BEGIN
          INSERT INTO host_organization_members (organization_id,user_id,role,state,invited_by_user_id)
          VALUES (NEW.id,NEW.owner_user_id,'owner','active',NEW.owner_user_id)
          ON CONFLICT (organization_id,user_id) DO UPDATE SET role='owner',state='active';
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_host_org_seed_owner
          AFTER INSERT ON host_organizations
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_seed_host_org_owner();

        CREATE OR REPLACE FUNCTION nomadgrid_sync_external_calendar_event() RETURNS trigger AS $$
        DECLARE inventory_id uuid;
        BEGIN
          SELECT s.inventory_unit_id INTO inventory_id
            FROM external_calendar_sources s
           WHERE s.id=NEW.source_id AND s.state='active';
          IF inventory_id IS NULL THEN
            DELETE FROM availability_exceptions WHERE external_calendar_event_id=NEW.id;
            RETURN NEW;
          END IF;
          INSERT INTO availability_exceptions
            (id,inventory_unit_id,starts_at,ends_at,is_available,reason,external_calendar_event_id)
          VALUES
            (md5('external-calendar:' || NEW.id::text)::uuid,inventory_id,NEW.starts_at,NEW.ends_at,
             false,'External calendar reservation',NEW.id)
          ON CONFLICT (external_calendar_event_id) DO UPDATE SET
            inventory_unit_id=EXCLUDED.inventory_unit_id,
            starts_at=EXCLUDED.starts_at,
            ends_at=EXCLUDED.ends_at,
            is_available=false,
            reason='External calendar reservation';
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_external_calendar_event_sync
          AFTER INSERT OR UPDATE OF source_id,starts_at,ends_at ON external_calendar_events
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_sync_external_calendar_event();

        CREATE OR REPLACE FUNCTION nomadgrid_sync_external_calendar_source_state() RETURNS trigger AS $$
        BEGIN
          IF NEW.state='active' AND (
               OLD.state IS DISTINCT FROM NEW.state OR
               OLD.inventory_unit_id IS DISTINCT FROM NEW.inventory_unit_id
             ) THEN
            INSERT INTO availability_exceptions
              (id,inventory_unit_id,starts_at,ends_at,is_available,reason,external_calendar_event_id)
            SELECT md5('external-calendar:' || e.id::text)::uuid,NEW.inventory_unit_id,e.starts_at,e.ends_at,
                   false,'External calendar reservation',e.id
              FROM external_calendar_events e WHERE e.source_id=NEW.id
            ON CONFLICT (external_calendar_event_id) DO UPDATE SET
              inventory_unit_id=EXCLUDED.inventory_unit_id,
              starts_at=EXCLUDED.starts_at,
              ends_at=EXCLUDED.ends_at,
              is_available=false,
              reason='External calendar reservation';
          ELSIF NEW.state<>'active' THEN
            DELETE FROM availability_exceptions ae
             USING external_calendar_events e
             WHERE ae.external_calendar_event_id=e.id AND e.source_id=NEW.id;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_external_calendar_source_state_sync
          AFTER UPDATE OF state,inventory_unit_id ON external_calendar_sources
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_sync_external_calendar_source_state();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_external_calendar_source_state_sync ON external_calendar_sources")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_sync_external_calendar_source_state()")
    op.execute("DROP TRIGGER IF EXISTS trg_external_calendar_event_sync ON external_calendar_events")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_sync_external_calendar_event()")
    op.execute("DROP TRIGGER IF EXISTS trg_host_org_seed_owner ON host_organizations")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_seed_host_org_owner()")
    op.execute("DROP TABLE IF EXISTS host_organization_notes")
    op.execute("DROP INDEX IF EXISTS uq_availability_exception_external_event")
    op.execute("ALTER TABLE availability_exceptions DROP COLUMN IF EXISTS external_calendar_event_id")
    op.execute("DROP TABLE IF EXISTS external_calendar_events")
    op.execute("DROP TABLE IF EXISTS external_calendar_sources")
    op.execute("DROP TABLE IF EXISTS host_organization_properties")
    op.execute("DROP TABLE IF EXISTS host_organization_members")
    op.execute("DROP TABLE IF EXISTS host_organizations")
