"""Add multi-corridor operations, ownership and health evidence.

Revision ID: 0024
Revises: 0023
"""

from __future__ import annotations

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_pilot_corridors_single_active")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION nomadgrid_reject_overlapping_active_corridor() RETURNS trigger AS $$
        BEGIN
          IF NEW.state='active' AND EXISTS (
            SELECT 1 FROM pilot_corridors c
             WHERE c.id<>NEW.id AND c.state='active'
               AND c.min_latitude < NEW.max_latitude AND c.max_latitude > NEW.min_latitude
               AND c.min_longitude < NEW.max_longitude AND c.max_longitude > NEW.min_longitude
          ) THEN
            RAISE EXCEPTION 'active corridor overlaps another active corridor'
              USING ERRCODE='23514';
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_pilot_corridor_no_active_overlap
          BEFORE INSERT OR UPDATE OF state,min_latitude,max_latitude,min_longitude,max_longitude
          ON pilot_corridors FOR EACH ROW EXECUTE FUNCTION nomadgrid_reject_overlapping_active_corridor();

        ALTER TABLE bookings ADD COLUMN corridor_id uuid NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT;
        CREATE INDEX ix_bookings_corridor_created ON bookings (corridor_id,created_at DESC,id);

        CREATE OR REPLACE FUNCTION nomadgrid_assign_booking_corridor() RETURNS trigger AS $$
        DECLARE matched uuid;
        DECLARE matches integer;
        BEGIN
          SELECT min(c.id),count(*)::int INTO matched,matches
            FROM pilot_corridors c
            JOIN inventory_allocations a ON a.id=NEW.allocation_id
            JOIN inventory_units i ON i.id=a.inventory_unit_id
            JOIN bookable_resources br ON br.id=i.resource_id
            JOIN properties p ON p.id=br.property_id
           WHERE c.state='active'
             AND ST_Y(p.location::geometry) BETWEEN c.min_latitude AND c.max_latitude
             AND ST_X(p.location::geometry) BETWEEN c.min_longitude AND c.max_longitude;
          IF matches > 1 THEN
            RAISE EXCEPTION 'booking location maps to multiple active corridors' USING ERRCODE='23514';
          END IF;
          NEW.corridor_id := matched;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_booking_assign_corridor
          BEFORE INSERT OR UPDATE OF allocation_id ON bookings
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_assign_booking_corridor();

        CREATE TABLE corridor_operation_owners (
          corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE CASCADE,
          function varchar(24) NOT NULL CHECK (function IN ('operations','support','trust','finance','supply','compliance')),
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          assigned_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          assigned_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (corridor_id,function)
        );

        CREATE TABLE operation_work_items (
          id uuid PRIMARY KEY,
          corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE CASCADE,
          category varchar(32) NOT NULL CHECK (category IN ('activation','support','trust','finance','supply','compliance','calendar')),
          severity varchar(16) NOT NULL CHECK (severity IN ('info','warning','critical')),
          dedupe_key varchar(200) NOT NULL,
          title varchar(240) NOT NULL,
          source_type varchar(48) NULL,
          source_id uuid NULL,
          state varchar(20) NOT NULL DEFAULT 'open' CHECK (state IN ('open','in_progress','resolved','dismissed')),
          due_at timestamptz NULL,
          assigned_user_id uuid NULL REFERENCES users(id) ON DELETE SET NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          resolved_at timestamptz NULL
        );
        CREATE UNIQUE INDEX uq_operation_work_item_open_dedupe
          ON operation_work_items (corridor_id,dedupe_key)
          WHERE state IN ('open','in_progress');
        CREATE INDEX ix_operation_work_items_queue
          ON operation_work_items (corridor_id,state,severity,created_at,id);

        CREATE TABLE corridor_health_snapshots (
          id uuid PRIMARY KEY,
          corridor_id uuid NOT NULL REFERENCES pilot_corridors(id) ON DELETE RESTRICT,
          window_days integer NOT NULL CHECK (window_days BETWEEN 1 AND 90),
          active boolean NOT NULL,
          missing_attestations integer NOT NULL CHECK (missing_attestations>=0),
          open_critical_cases integer NOT NULL CHECK (open_critical_cases>=0),
          open_work_items integer NOT NULL CHECK (open_work_items>=0),
          confirmed_bookings integer NOT NULL CHECK (confirmed_bookings>=0),
          cancelled_bookings integer NOT NULL CHECK (cancelled_bookings>=0),
          published_supply integer NOT NULL CHECK (published_supply>=0),
          health_state varchar(16) NOT NULL CHECK (health_state IN ('healthy','watch','blocked')),
          blockers text[] NOT NULL DEFAULT '{}'::text[],
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_corridor_health_snapshots_corridor
          ON corridor_health_snapshots (corridor_id,created_at DESC,id);

        CREATE OR REPLACE FUNCTION nomadgrid_immutable_corridor_health() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'corridor health snapshots are immutable';
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_corridor_health_immutable
          BEFORE UPDATE OR DELETE ON corridor_health_snapshots
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_immutable_corridor_health();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_corridor_health_immutable ON corridor_health_snapshots")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_immutable_corridor_health()")
    op.execute("DROP TABLE IF EXISTS corridor_health_snapshots")
    op.execute("DROP TABLE IF EXISTS operation_work_items")
    op.execute("DROP TABLE IF EXISTS corridor_operation_owners")
    op.execute("DROP TRIGGER IF EXISTS trg_booking_assign_corridor ON bookings")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_assign_booking_corridor()")
    op.execute("DROP INDEX IF EXISTS ix_bookings_corridor_created")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS corridor_id")
    op.execute("DROP TRIGGER IF EXISTS trg_pilot_corridor_no_active_overlap ON pilot_corridors")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_reject_overlapping_active_corridor()")
    op.execute("CREATE UNIQUE INDEX uq_pilot_corridors_single_active ON pilot_corridors ((state)) WHERE state='active'")
