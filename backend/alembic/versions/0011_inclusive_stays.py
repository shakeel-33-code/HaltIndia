"""Add resource-neutral booking substrate and inclusive stays.

Revision ID: 0011
Revises: 0010
"""

from __future__ import annotations

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE bookable_resources (
          id uuid PRIMARY KEY,
          resource_type varchar(24) NOT NULL CHECK (resource_type IN ('parking','stay')),
          property_id uuid NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (id, resource_type)
        );
        CREATE INDEX ix_bookable_resources_property_type
          ON bookable_resources (property_id, resource_type, id);
        INSERT INTO bookable_resources (id, resource_type, property_id, created_at)
          SELECT id, 'parking', property_id, created_at FROM parking_listings;

        ALTER TABLE inventory_units ADD COLUMN resource_id uuid NULL;
        UPDATE inventory_units SET resource_id=listing_id;
        ALTER TABLE inventory_units ALTER COLUMN resource_id SET NOT NULL;
        ALTER TABLE inventory_units
          ADD CONSTRAINT fk_inventory_units_resource
          FOREIGN KEY (resource_id) REFERENCES bookable_resources(id) ON DELETE RESTRICT;
        ALTER TABLE inventory_units ALTER COLUMN listing_id DROP NOT NULL;
        CREATE INDEX ix_inventory_resource_status ON inventory_units (resource_id, status, id);

        ALTER TABLE listing_media ADD COLUMN resource_id uuid NULL;
        UPDATE listing_media SET resource_id=listing_id;
        ALTER TABLE listing_media ALTER COLUMN resource_id SET NOT NULL;
        ALTER TABLE listing_media
          ADD CONSTRAINT fk_listing_media_resource
          FOREIGN KEY (resource_id) REFERENCES bookable_resources(id) ON DELETE RESTRICT;
        ALTER TABLE listing_media ALTER COLUMN listing_id DROP NOT NULL;
        ALTER TABLE listing_media ADD COLUMN visibility varchar(24) NOT NULL DEFAULT 'public'
          CHECK (visibility IN ('public','verification_only'));
        CREATE INDEX ix_listing_media_resource_state
          ON listing_media (resource_id, state, sort_order, created_at, id);

        ALTER TABLE inventory_holds ADD COLUMN guest_count smallint NULL
          CHECK (guest_count IS NULL OR guest_count BETWEEN 1 AND 100);
        ALTER TABLE bookings ALTER COLUMN vehicle_id DROP NOT NULL;
        ALTER TABLE bookings ADD COLUMN guest_count smallint NULL
          CHECK (guest_count IS NULL OR guest_count BETWEEN 1 AND 100);
        ALTER TABLE bookings ADD COLUMN host_response_expires_at timestamptz NULL;
        ALTER TABLE bookings ADD COLUMN accepted_at timestamptz NULL;
        ALTER TABLE bookings ADD COLUMN declined_at timestamptz NULL;
        ALTER TABLE bookings DROP CONSTRAINT ck_bookings_status;
        ALTER TABLE bookings ADD CONSTRAINT ck_bookings_status CHECK (
          status IN ('pending_host','pending_payment','confirmed','declined','cancelled','expired')
        );
        ALTER TABLE inventory_allocations DROP CONSTRAINT ck_allocation_state;
        ALTER TABLE inventory_allocations ADD CONSTRAINT ck_allocation_state
          CHECK (state IN ('active','tentative','released'));

        CREATE TABLE stay_listings (
          id uuid PRIMARY KEY REFERENCES bookable_resources(id) ON DELETE CASCADE,
          property_id uuid NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
          title varchar(140) NOT NULL,
          description text NULL CHECK (description IS NULL OR char_length(description) <= 4000),
          stay_type varchar(32) NOT NULL CHECK (stay_type IN (
            'private_room','entire_home','homestay','remote_household','hotel_room','lodge_room'
          )),
          quality_tier varchar(24) NOT NULL CHECK (quality_tier IN (
            'essential','comfort','managed','remote_host'
          )),
          state varchar(24) NOT NULL DEFAULT 'draft' CHECK (state IN (
            'draft','submitted','under_review','approved','rejected','published','paused','archived'
          )),
          verification_state varchar(24) NOT NULL DEFAULT 'unverified' CHECK (
            verification_state IN ('unverified','pending','approved','rejected')
          ),
          verification_revision integer NOT NULL DEFAULT 1 CHECK (verification_revision >= 1),
          approved_revision integer NULL CHECK (approved_revision IS NULL OR approved_revision >= 1),
          business_verification_state varchar(24) NOT NULL DEFAULT 'not_required' CHECK (
            business_verification_state IN ('not_required','pending','verified','rejected')
          ),
          business_verified_at timestamptz NULL,
          business_verified_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          arrival_instructions text NULL CHECK (
            arrival_instructions IS NULL OR char_length(arrival_instructions) <= 2000
          ),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (approved_revision IS NULL OR approved_revision <= verification_revision)
        );
        CREATE INDEX ix_stay_listings_property_state ON stay_listings (property_id, state, id);

        CREATE TABLE stay_quality_profiles (
          stay_id uuid PRIMARY KEY REFERENCES stay_listings(id) ON DELETE CASCADE,
          secure_access boolean NOT NULL,
          sleeping_area_clean boolean NOT NULL,
          sanitation_usable boolean NOT NULL,
          room_privacy varchar(24) NOT NULL CHECK (
            room_privacy IN ('private','shared','entire_place')
          ),
          bathroom_privacy varchar(24) NOT NULL CHECK (
            bathroom_privacy IN ('private','shared','none')
          ),
          climate_comfort varchar(24) NOT NULL DEFAULT 'not_disclosed' CHECK (
            climate_comfort IN ('fan','air_conditioning','heating','natural','not_disclosed')
          ),
          local_support_available boolean NOT NULL DEFAULT false,
          limitations text NULL CHECK (limitations IS NULL OR char_length(limitations) <= 2000),
          updated_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE stay_policies (
          stay_id uuid PRIMARY KEY REFERENCES stay_listings(id) ON DELETE CASCADE,
          check_in_from time NOT NULL,
          check_in_until time NULL,
          check_out_by time NOT NULL,
          minimum_nights smallint NOT NULL DEFAULT 1 CHECK (minimum_nights BETWEEN 1 AND 365),
          maximum_nights smallint NOT NULL DEFAULT 30 CHECK (maximum_nights BETWEEN 1 AND 365),
          booking_mode varchar(20) NOT NULL DEFAULT 'instant' CHECK (
            booking_mode IN ('instant','request')
          ),
          host_response_hours smallint NOT NULL DEFAULT 24 CHECK (host_response_hours BETWEEN 1 AND 72),
          free_cancellation_hours_before integer NOT NULL DEFAULT 24 CHECK (
            free_cancellation_hours_before BETWEEN 0 AND 8760
          ),
          refund_percent_after_cutoff smallint NOT NULL DEFAULT 50 CHECK (
            refund_percent_after_cutoff BETWEEN 0 AND 100
          ),
          refund_percent_after_checkin smallint NOT NULL DEFAULT 0 CHECK (
            refund_percent_after_checkin BETWEEN 0 AND 100
          ),
          policy_version integer NOT NULL DEFAULT 1 CHECK (policy_version >= 1),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (maximum_nights >= minimum_nights)
        );

        CREATE TABLE stay_listing_pricing (
          stay_id uuid PRIMARY KEY REFERENCES stay_listings(id) ON DELETE CASCADE,
          currency varchar(3) NOT NULL DEFAULT 'INR',
          nightly_rate_minor integer NOT NULL CHECK (nightly_rate_minor BETWEEN 1 AND 100000000),
          status varchar(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
          updated_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE stay_inventory_details (
          inventory_unit_id uuid PRIMARY KEY REFERENCES inventory_units(id) ON DELETE CASCADE,
          max_guests smallint NOT NULL CHECK (max_guests BETWEEN 1 AND 100),
          room_privacy varchar(24) NOT NULL CHECK (
            room_privacy IN ('private','shared','entire_place')
          ),
          bathroom_access varchar(24) NOT NULL CHECK (
            bathroom_access IN ('private','shared','none')
          ),
          bedroom_count smallint NOT NULL DEFAULT 1 CHECK (bedroom_count BETWEEN 0 AND 50)
        );
        CREATE TABLE stay_inventory_beds (
          id uuid PRIMARY KEY,
          inventory_unit_id uuid NOT NULL REFERENCES inventory_units(id) ON DELETE CASCADE,
          bed_type varchar(24) NOT NULL CHECK (bed_type IN (
            'single','double','queen','king','bunk','sofa_bed','floor_mattress'
          )),
          quantity smallint NOT NULL CHECK (quantity BETWEEN 1 AND 50),
          UNIQUE (inventory_unit_id, bed_type)
        );

        CREATE TABLE stay_verification_cases (
          id uuid PRIMARY KEY,
          stay_id uuid NOT NULL REFERENCES stay_listings(id) ON DELETE CASCADE,
          listing_revision integer NOT NULL CHECK (listing_revision >= 1),
          reviewer_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          state varchar(20) NOT NULL DEFAULT 'pending' CHECK (
            state IN ('pending','approved','rejected','superseded')
          ),
          reason text NULL CHECK (reason IS NULL OR char_length(reason) <= 1000),
          created_at timestamptz NOT NULL DEFAULT now(),
          reviewed_at timestamptz NULL
        );
        CREATE INDEX ix_stay_verification_queue
          ON stay_verification_cases (state, created_at, id);

        CREATE TABLE stay_booking_snapshots (
          booking_id uuid PRIMARY KEY REFERENCES bookings(id) ON DELETE RESTRICT,
          stay_id uuid NOT NULL REFERENCES stay_listings(id) ON DELETE RESTRICT,
          guest_count smallint NOT NULL CHECK (guest_count BETWEEN 1 AND 100),
          check_in_from time NOT NULL,
          check_in_until time NULL,
          check_out_by time NOT NULL,
          cancellation_policy_version integer NOT NULL,
          free_cancellation_hours_before integer NOT NULL,
          refund_percent_after_cutoff smallint NOT NULL,
          refund_percent_after_checkin smallint NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE booking_cancellations (
          id uuid PRIMARY KEY,
          booking_id uuid NOT NULL UNIQUE REFERENCES bookings(id) ON DELETE RESTRICT,
          requested_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          quoted_refund_minor integer NOT NULL CHECK (quoted_refund_minor >= 0),
          currency varchar(3) NOT NULL,
          refund_id uuid NULL REFERENCES refunds(id) ON DELETE RESTRICT,
          status varchar(24) NOT NULL CHECK (
            status IN ('quoted','refund_pending','completed','failed')
          ),
          created_at timestamptz NOT NULL DEFAULT now(),
          completed_at timestamptz NULL
        );

        CREATE TABLE stay_quality_followups (
          id uuid PRIMARY KEY,
          stay_id uuid NOT NULL REFERENCES stay_listings(id) ON DELETE RESTRICT,
          first_review_id uuid NOT NULL UNIQUE REFERENCES reviews(id) ON DELETE RESTRICT,
          state varchar(32) NOT NULL DEFAULT 'pending' CHECK (
            state IN ('pending','passed','remediation_required','resolved')
          ),
          reviewer_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          reason text NULL CHECK (reason IS NULL OR char_length(reason) <= 1000),
          created_at timestamptz NOT NULL DEFAULT now(),
          resolved_at timestamptz NULL
        );
        CREATE INDEX ix_stay_quality_followups_state
          ON stay_quality_followups (state, created_at, id);
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION nomadgrid_invalidate_stay_verification(
          p_stay_id uuid
        ) RETURNS void AS $$
        BEGIN
          UPDATE stay_listings
             SET verification_revision=verification_revision+1,
                 verification_state='unverified',
                 state=CASE WHEN state IN ('submitted','under_review','approved','published')
                   THEN 'paused' ELSE state END,
                 updated_at=now()
           WHERE id=p_stay_id AND state<>'archived';
          UPDATE stay_verification_cases SET state='superseded'
           WHERE stay_id=p_stay_id AND state='pending';
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        DO $$ DECLARE c record; BEGIN
          FOR c IN SELECT conname FROM pg_constraint
            WHERE conrelid='reviews'::regclass AND contype='c'
              AND pg_get_constraintdef(oid) LIKE '%target_listing_id%'
          LOOP EXECUTE format('ALTER TABLE reviews DROP CONSTRAINT %I', c.conname); END LOOP;
        END $$;
        ALTER TABLE reviews ADD COLUMN target_resource_id uuid NULL;
        UPDATE reviews SET target_resource_id=target_listing_id WHERE target_type='listing';
        ALTER TABLE reviews ADD CONSTRAINT fk_reviews_target_resource
          FOREIGN KEY (target_resource_id) REFERENCES bookable_resources(id) ON DELETE RESTRICT;
        ALTER TABLE reviews ADD CONSTRAINT ck_reviews_target CHECK (
          (target_type='listing' AND target_resource_id IS NOT NULL AND target_user_id IS NULL)
          OR
          (target_type='traveller' AND target_resource_id IS NULL AND target_user_id IS NOT NULL)
        );
        CREATE INDEX ix_reviews_resource_created
          ON reviews (target_resource_id, created_at DESC, id DESC)
          WHERE target_type='listing';
    """)

    op.execute("""
        ALTER TABLE booking_price_snapshots ADD COLUMN resource_id uuid NULL;
        ALTER TABLE booking_price_snapshots ADD COLUMN resource_type varchar(24) NULL;
        ALTER TABLE booking_price_snapshots DISABLE TRIGGER trg_booking_price_snapshot_immutable;
        UPDATE booking_price_snapshots
          SET resource_id=listing_id, resource_type='parking';
        ALTER TABLE booking_price_snapshots ENABLE TRIGGER trg_booking_price_snapshot_immutable;
        ALTER TABLE booking_price_snapshots ALTER COLUMN listing_id DROP NOT NULL;
        ALTER TABLE booking_price_snapshots ADD CONSTRAINT fk_price_snapshot_resource
          FOREIGN KEY (resource_id) REFERENCES bookable_resources(id) ON DELETE RESTRICT;
        ALTER TABLE booking_price_snapshots ADD CONSTRAINT ck_price_snapshot_resource_type
          CHECK (resource_type IS NULL OR resource_type IN ('parking','stay'));
        ALTER TABLE booking_price_snapshots DROP CONSTRAINT ck_booking_price_billing_unit;
        ALTER TABLE booking_price_snapshots ADD CONSTRAINT ck_booking_price_billing_unit
          CHECK (billing_unit IN ('flat','hour','day','night'));
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION nomadgrid_register_parking_resource() RETURNS trigger AS $$
        BEGIN
          INSERT INTO bookable_resources (id,resource_type,property_id,created_at)
          VALUES (NEW.id,'parking',NEW.property_id,NEW.created_at)
          ON CONFLICT (id) DO NOTHING;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_parking_bookable_resource
          AFTER INSERT ON parking_listings FOR EACH ROW
          EXECUTE FUNCTION nomadgrid_register_parking_resource();

        CREATE UNIQUE INDEX uq_stay_quality_followups_stay
          ON stay_quality_followups (stay_id);

        CREATE OR REPLACE FUNCTION nomadgrid_stay_cancellation_refund() RETURNS trigger AS $$
        DECLARE allocation uuid;
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status AND NEW.status='processed' THEN
            UPDATE booking_cancellations
               SET status='completed', completed_at=now()
             WHERE refund_id=NEW.id AND status<>'completed';
            IF FOUND THEN
              SELECT allocation_id INTO allocation
                FROM bookings WHERE id=NEW.booking_id FOR UPDATE;
              UPDATE bookings
                 SET status='cancelled',
                     cancelled_at=COALESCE(cancelled_at,now()),
                     updated_at=now()
               WHERE id=NEW.booking_id AND status='confirmed';
              UPDATE inventory_allocations SET state='released'
               WHERE id=allocation AND state='active';
            END IF;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_stay_cancellation_refund
          AFTER UPDATE OF status ON refunds FOR EACH ROW
          EXECUTE FUNCTION nomadgrid_stay_cancellation_refund();
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION nomadgrid_booking_outbox() RETURNS trigger AS $$
        DECLARE host_id uuid;
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status
             AND NEW.status IN ('confirmed','cancelled','pending_host','declined') THEN
            SELECT p.owner_user_id INTO host_id
              FROM inventory_allocations a
              JOIN inventory_units i ON i.id=a.inventory_unit_id
              JOIN bookable_resources br ON br.id=i.resource_id
              JOIN properties p ON p.id=br.property_id
             WHERE a.id=NEW.allocation_id;
            INSERT INTO outbox_events
              (id,event_type,aggregate_type,aggregate_id,recipient_user_id,payload)
            VALUES
              (md5(NEW.id::text || ':' || NEW.status || ':' || NEW.traveller_user_id::text)::uuid,
               'booking.' || NEW.status,'booking',NEW.id,NEW.traveller_user_id,
               jsonb_build_object('booking_id',NEW.id::text))
            ON CONFLICT (event_type,aggregate_id,recipient_user_id) DO NOTHING;
            IF host_id IS NOT NULL AND host_id<>NEW.traveller_user_id THEN
              INSERT INTO outbox_events
                (id,event_type,aggregate_type,aggregate_id,recipient_user_id,payload)
              VALUES
                (md5(NEW.id::text || ':' || NEW.status || ':' || host_id::text)::uuid,
                 'booking.' || NEW.status,'booking',NEW.id,host_id,
                 jsonb_build_object('booking_id',NEW.id::text))
              ON CONFLICT (event_type,aggregate_id,recipient_user_id) DO NOTHING;
            END IF;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_stay_cancellation_refund ON refunds")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_stay_cancellation_refund()")
    op.execute("DROP TRIGGER IF EXISTS trg_parking_bookable_resource ON parking_listings")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_register_parking_resource()")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_invalidate_stay_verification(uuid)")
    op.execute("DROP TABLE IF EXISTS stay_quality_followups")
    op.execute("DROP TABLE IF EXISTS booking_cancellations")
    op.execute("DROP TABLE IF EXISTS stay_booking_snapshots")
    op.execute("DROP TABLE IF EXISTS stay_verification_cases")
    op.execute("DROP TABLE IF EXISTS stay_inventory_beds")
    op.execute("DROP TABLE IF EXISTS stay_inventory_details")
    op.execute("DROP TABLE IF EXISTS stay_listing_pricing")
    op.execute("DROP TABLE IF EXISTS stay_policies")
    op.execute("DROP TABLE IF EXISTS stay_quality_profiles")
    op.execute("DROP TABLE IF EXISTS stay_listings")

    op.execute("DROP INDEX IF EXISTS ix_reviews_resource_created")
    op.execute("ALTER TABLE reviews DROP CONSTRAINT IF EXISTS ck_reviews_target")
    op.execute("ALTER TABLE reviews DROP CONSTRAINT IF EXISTS fk_reviews_target_resource")
    op.execute("ALTER TABLE reviews DROP COLUMN IF EXISTS target_resource_id")
    op.execute("""
        ALTER TABLE reviews ADD CONSTRAINT ck_reviews_target_legacy CHECK (
          (target_type='listing' AND target_listing_id IS NOT NULL AND target_user_id IS NULL)
          OR
          (target_type='traveller' AND target_listing_id IS NULL AND target_user_id IS NOT NULL)
        )
    """)

    op.execute(
        "ALTER TABLE booking_price_snapshots DROP CONSTRAINT IF EXISTS ck_price_snapshot_resource_type"
    )
    op.execute(
        "ALTER TABLE booking_price_snapshots DROP CONSTRAINT IF EXISTS fk_price_snapshot_resource"
    )
    op.execute("ALTER TABLE booking_price_snapshots DROP COLUMN IF EXISTS resource_type")
    op.execute("ALTER TABLE booking_price_snapshots DROP COLUMN IF EXISTS resource_id")
    op.execute("ALTER TABLE booking_price_snapshots ALTER COLUMN listing_id SET NOT NULL")

    op.execute("ALTER TABLE bookings DROP CONSTRAINT ck_bookings_status")
    op.execute("UPDATE bookings SET status='expired' WHERE status IN ('pending_host','declined')")
    op.execute(
        "ALTER TABLE bookings ADD CONSTRAINT ck_bookings_status "
        "CHECK (status IN ('pending_payment','confirmed','cancelled','expired'))"
    )
    op.execute("ALTER TABLE inventory_allocations DROP CONSTRAINT ck_allocation_state")
    op.execute("UPDATE inventory_allocations SET state='released' WHERE state='tentative'")
    op.execute(
        "ALTER TABLE inventory_allocations ADD CONSTRAINT ck_allocation_state "
        "CHECK (state IN ('active','released'))"
    )
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS declined_at")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS accepted_at")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS host_response_expires_at")
    op.execute("ALTER TABLE bookings DROP COLUMN IF EXISTS guest_count")
    op.execute("ALTER TABLE bookings ALTER COLUMN vehicle_id SET NOT NULL")
    op.execute("ALTER TABLE inventory_holds DROP COLUMN IF EXISTS guest_count")

    op.execute("DROP INDEX IF EXISTS ix_listing_media_resource_state")
    op.execute("ALTER TABLE listing_media DROP COLUMN IF EXISTS visibility")
    op.execute("ALTER TABLE listing_media DROP CONSTRAINT IF EXISTS fk_listing_media_resource")
    op.execute("ALTER TABLE listing_media DROP COLUMN IF EXISTS resource_id")
    op.execute("ALTER TABLE listing_media ALTER COLUMN listing_id SET NOT NULL")
    op.execute("DROP INDEX IF EXISTS ix_inventory_resource_status")
    op.execute("ALTER TABLE inventory_units DROP CONSTRAINT IF EXISTS fk_inventory_units_resource")
    op.execute("ALTER TABLE inventory_units DROP COLUMN IF EXISTS resource_id")
    op.execute("ALTER TABLE inventory_units ALTER COLUMN listing_id SET NOT NULL")
    op.execute("DROP TABLE IF EXISTS bookable_resources")
