"""Add reviews, booking messaging, notifications and transactional outbox.

Revision ID: 0008
Revises: 0007
"""

from __future__ import annotations

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE reviews (
          id uuid PRIMARY KEY,
          booking_id uuid NOT NULL REFERENCES bookings(id) ON DELETE RESTRICT,
          author_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          target_type varchar(32) NOT NULL CHECK (target_type IN ('listing','traveller')),
          target_listing_id uuid NULL REFERENCES parking_listings(id) ON DELETE RESTRICT,
          target_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          rating smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
          body text NULL CHECK (body IS NULL OR char_length(body) <= 2000),
          visibility varchar(16) NOT NULL DEFAULT 'visible'
            CHECK (visibility IN ('visible','hidden')),
          created_at timestamptz NOT NULL DEFAULT now(),
          moderated_at timestamptz NULL,
          moderated_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          CHECK (
            (target_type='listing' AND target_listing_id IS NOT NULL
              AND target_user_id IS NULL)
            OR
            (target_type='traveller' AND target_listing_id IS NULL
              AND target_user_id IS NOT NULL)
          )
        );
        CREATE UNIQUE INDEX uq_reviews_booking_target_type
          ON reviews (booking_id, target_type);
        CREATE INDEX ix_reviews_listing_created
          ON reviews (target_listing_id, created_at DESC, id DESC)
          WHERE target_type='listing';
        CREATE INDEX ix_reviews_user_created
          ON reviews (target_user_id, created_at DESC, id DESC)
          WHERE target_type='traveller';

        CREATE TABLE booking_conversations (
          id uuid PRIMARY KEY,
          booking_id uuid NOT NULL UNIQUE REFERENCES bookings(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE booking_messages (
          id uuid PRIMARY KEY,
          conversation_id uuid NOT NULL REFERENCES booking_conversations(id) ON DELETE RESTRICT,
          sender_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          idempotency_key varchar(120) NOT NULL,
          body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (conversation_id, sender_user_id, idempotency_key)
        );
        CREATE INDEX ix_booking_messages_conversation_created
          ON booking_messages (conversation_id, created_at DESC, id DESC);
        CREATE TABLE conversation_read_receipts (
          conversation_id uuid NOT NULL REFERENCES booking_conversations(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          last_read_message_id uuid NULL REFERENCES booking_messages(id) ON DELETE SET NULL,
          read_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (conversation_id, user_id)
        );

        CREATE TABLE outbox_events (
          id uuid PRIMARY KEY,
          event_type varchar(80) NOT NULL,
          aggregate_type varchar(40) NOT NULL,
          aggregate_id uuid NOT NULL,
          recipient_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          payload jsonb NOT NULL DEFAULT '{}'::jsonb,
          status varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending','processing','processed','failed')),
          attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
          available_at timestamptz NOT NULL DEFAULT now(),
          locked_at timestamptz NULL,
          last_error_code varchar(80) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          processed_at timestamptz NULL,
          UNIQUE (event_type, aggregate_id, recipient_user_id)
        );
        CREATE INDEX ix_outbox_pending
          ON outbox_events (available_at, created_at, id)
          WHERE status IN ('pending','failed');

        CREATE TABLE notifications (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          outbox_event_id uuid NOT NULL UNIQUE REFERENCES outbox_events(id) ON DELETE RESTRICT,
          kind varchar(80) NOT NULL,
          title varchar(160) NOT NULL,
          body varchar(500) NOT NULL,
          resource_type varchar(40) NOT NULL,
          resource_id uuid NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          read_at timestamptz NULL
        );
        CREATE INDEX ix_notifications_user_created
          ON notifications (user_id, created_at DESC, id DESC);
        CREATE INDEX ix_notifications_user_unread
          ON notifications (user_id, created_at DESC, id DESC)
          WHERE read_at IS NULL;

        CREATE TABLE notification_deliveries (
          id uuid PRIMARY KEY,
          notification_id uuid NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
          channel varchar(24) NOT NULL CHECK (channel IN ('in_app','fake')),
          status varchar(16) NOT NULL CHECK (status IN ('pending','sent','failed')),
          attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
          next_attempt_at timestamptz NOT NULL DEFAULT now(),
          last_error_code varchar(80) NULL,
          sent_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (notification_id, channel)
        );
        CREATE INDEX ix_notification_deliveries_due
          ON notification_deliveries (next_attempt_at, id)
          WHERE status IN ('pending','failed');
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION nomadgrid_booking_outbox() RETURNS trigger AS $$
        DECLARE host_id uuid;
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status
             AND NEW.status IN ('confirmed','cancelled') THEN
            SELECT p.owner_user_id INTO host_id
              FROM inventory_allocations a
              JOIN inventory_units i ON i.id=a.inventory_unit_id
              JOIN parking_listings l ON l.id=i.listing_id
              JOIN properties p ON p.id=l.property_id
             WHERE a.id=NEW.allocation_id;
            INSERT INTO outbox_events
              (id,event_type,aggregate_type,aggregate_id,recipient_user_id,payload)
            VALUES
              (md5(NEW.id::text || ':' || NEW.status || ':' || NEW.traveller_user_id::text)::uuid,
               'booking.' || NEW.status,'booking',NEW.id,NEW.traveller_user_id,
               jsonb_build_object('booking_id',NEW.id::text))
            ON CONFLICT (event_type, aggregate_id, recipient_user_id) DO NOTHING;
            IF host_id IS NOT NULL AND host_id <> NEW.traveller_user_id THEN
              INSERT INTO outbox_events
                (id,event_type,aggregate_type,aggregate_id,recipient_user_id,payload)
              VALUES
                (md5(NEW.id::text || ':' || NEW.status || ':' || host_id::text)::uuid,
                 'booking.' || NEW.status,'booking',NEW.id,host_id,
                 jsonb_build_object('booking_id',NEW.id::text))
              ON CONFLICT (event_type, aggregate_id, recipient_user_id) DO NOTHING;
            END IF;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_booking_outbox AFTER UPDATE OF status ON bookings
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_booking_outbox();

        CREATE OR REPLACE FUNCTION nomadgrid_refund_outbox() RETURNS trigger AS $$
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status AND NEW.status='processed' THEN
            INSERT INTO outbox_events
              (id,event_type,aggregate_type,aggregate_id,recipient_user_id,payload)
            VALUES
              (md5(NEW.id::text || '-refund.processed-' || NEW.traveller_user_id::text)::uuid,
               'refund.processed','refund',NEW.id,NEW.traveller_user_id,
               jsonb_build_object('booking_id',NEW.booking_id::text))
            ON CONFLICT (event_type, aggregate_id, recipient_user_id) DO NOTHING;
          END IF;
          RETURN NEW;
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_refund_outbox AFTER UPDATE OF status ON refunds
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_refund_outbox();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_refund_outbox ON refunds")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_refund_outbox()")
    op.execute("DROP TRIGGER IF EXISTS trg_booking_outbox ON bookings")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_booking_outbox()")
    op.execute("DROP TABLE IF EXISTS notification_deliveries")
    op.execute("DROP TABLE IF EXISTS notifications")
    op.execute("DROP TABLE IF EXISTS outbox_events")
    op.execute("DROP TABLE IF EXISTS conversation_read_receipts")
    op.execute("DROP TABLE IF EXISTS booking_messages")
    op.execute("DROP TABLE IF EXISTS booking_conversations")
    op.execute("DROP TABLE IF EXISTS reviews")
