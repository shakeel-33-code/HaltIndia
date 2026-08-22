"""Add task-oriented communities, direct messaging and moderated safety alerts.

Revision ID: 0012
Revises: 0011
"""

from __future__ import annotations

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE communities (
          id uuid PRIMARY KEY,
          owner_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          name varchar(120) NOT NULL,
          slug varchar(140) NOT NULL UNIQUE,
          description text NULL CHECK (description IS NULL OR char_length(description) <= 2000),
          scope_type varchar(24) NOT NULL
            CHECK (scope_type IN ('route','destination','interest','trip')),
          visibility varchar(16) NOT NULL DEFAULT 'public'
            CHECK (visibility IN ('public','private')),
          location geography(Point,4326) NULL,
          radius_km numeric(7,2) NULL CHECK (radius_km IS NULL OR radius_km BETWEEN 0.1 AND 250),
          status varchar(16) NOT NULL DEFAULT 'active'
            CHECK (status IN ('active','archived')),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_communities_location ON communities USING gist (location);
        CREATE INDEX ix_communities_public_created
          ON communities (created_at DESC, id DESC)
          WHERE visibility='public' AND status='active';

        CREATE TABLE community_memberships (
          community_id uuid NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          role varchar(16) NOT NULL DEFAULT 'member'
            CHECK (role IN ('owner','moderator','member')),
          state varchar(16) NOT NULL DEFAULT 'active'
            CHECK (state IN ('active','banned')),
          joined_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (community_id, user_id)
        );
        CREATE INDEX ix_community_memberships_user
          ON community_memberships (user_id, joined_at DESC);

        CREATE TABLE community_threads (
          id uuid PRIMARY KEY,
          community_id uuid NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
          author_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          kind varchar(32) NOT NULL CHECK (kind IN (
            'local_verification','route_alert','destination_advice','meetup','safety_discussion'
          )),
          title varchar(180) NOT NULL,
          body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 5000),
          visibility varchar(16) NOT NULL DEFAULT 'visible'
            CHECK (visibility IN ('visible','hidden')),
          created_at timestamptz NOT NULL DEFAULT now(),
          moderated_at timestamptz NULL,
          moderated_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT
        );
        CREATE INDEX ix_community_threads_community_created
          ON community_threads (community_id, created_at DESC, id DESC);

        CREATE TABLE community_blocks (
          blocker_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          blocked_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (blocker_user_id, blocked_user_id),
          CHECK (blocker_user_id <> blocked_user_id)
        );

        CREATE TABLE direct_conversations (
          id uuid PRIMARY KEY,
          participant_low_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          participant_high_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (participant_low_id, participant_high_id),
          CHECK (participant_low_id <> participant_high_id)
        );
        CREATE INDEX ix_direct_conversations_low
          ON direct_conversations (participant_low_id, created_at DESC);
        CREATE INDEX ix_direct_conversations_high
          ON direct_conversations (participant_high_id, created_at DESC);

        CREATE TABLE direct_messages (
          id uuid PRIMARY KEY,
          conversation_id uuid NOT NULL REFERENCES direct_conversations(id) ON DELETE CASCADE,
          sender_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          idempotency_key varchar(120) NOT NULL,
          body text NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (conversation_id, sender_user_id, idempotency_key)
        );
        CREATE INDEX ix_direct_messages_conversation_created
          ON direct_messages (conversation_id, created_at DESC, id DESC);

        CREATE TABLE direct_read_receipts (
          conversation_id uuid NOT NULL REFERENCES direct_conversations(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          last_read_message_id uuid NULL REFERENCES direct_messages(id) ON DELETE SET NULL,
          read_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (conversation_id, user_id)
        );

        CREATE TABLE community_reports (
          id uuid PRIMARY KEY,
          reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          target_type varchar(24) NOT NULL
            CHECK (target_type IN ('user','thread','direct_message','safety_alert')),
          target_id uuid NOT NULL,
          reason varchar(32) NOT NULL CHECK (reason IN (
            'spam','harassment','unsafe_content','misinformation','privacy','other'
          )),
          details text NULL CHECK (details IS NULL OR char_length(details) <= 2000),
          state varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (state IN ('pending','resolved','dismissed')),
          created_at timestamptz NOT NULL DEFAULT now(),
          resolved_at timestamptz NULL,
          resolved_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT
        );
        CREATE INDEX ix_community_reports_pending
          ON community_reports (created_at, id) WHERE state='pending';

        CREATE TABLE safety_alerts (
          id uuid PRIMARY KEY,
          reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          category varchar(40) NOT NULL CHECK (category IN (
            'road_closed','hazard','weather_disruption','fuel_unavailable','unsafe_area_report',
            'vehicle_access_problem','facility_closed','medical_emergency_info',
            'regulatory_disruption','other'
          )),
          severity varchar(16) NOT NULL CHECK (severity IN ('low','medium','high','critical')),
          title varchar(180) NOT NULL,
          description text NOT NULL CHECK (char_length(description) BETWEEN 1 AND 4000),
          location geography(Point,4326) NOT NULL,
          route_context varchar(240) NULL,
          starts_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL,
          moderation_state varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (moderation_state IN ('pending','approved','rejected')),
          confidence_level varchar(16) NOT NULL DEFAULT 'low'
            CHECK (confidence_level IN ('low','medium','high')),
          reviewed_at timestamptz NULL,
          reviewed_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (expires_at > starts_at)
        );
        CREATE INDEX ix_safety_alerts_location ON safety_alerts USING gist (location);
        CREATE INDEX ix_safety_alerts_public_expiry
          ON safety_alerts (expires_at, created_at DESC, id DESC)
          WHERE moderation_state='approved';

        CREATE TABLE safety_alert_observations (
          id uuid PRIMARY KEY,
          alert_id uuid NOT NULL REFERENCES safety_alerts(id) ON DELETE CASCADE,
          reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          observation_type varchar(16) NOT NULL
            CHECK (observation_type IN ('confirm','dispute','resolved')),
          idempotency_key varchar(120) NOT NULL,
          note text NULL CHECK (note IS NULL OR char_length(note) <= 1000),
          state varchar(16) NOT NULL DEFAULT 'pending'
            CHECK (state IN ('pending','accepted','rejected')),
          created_at timestamptz NOT NULL DEFAULT now(),
          reviewed_at timestamptz NULL,
          reviewed_by_user_id uuid NULL REFERENCES users(id) ON DELETE RESTRICT,
          UNIQUE (alert_id, reporter_user_id, idempotency_key)
        );
        CREATE INDEX ix_safety_alert_observations_pending
          ON safety_alert_observations (created_at, id) WHERE state='pending';
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS safety_alert_observations")
    op.execute("DROP TABLE IF EXISTS safety_alerts")
    op.execute("DROP TABLE IF EXISTS community_reports")
    op.execute("DROP TABLE IF EXISTS direct_read_receipts")
    op.execute("DROP TABLE IF EXISTS direct_messages")
    op.execute("DROP TABLE IF EXISTS direct_conversations")
    op.execute("DROP TABLE IF EXISTS community_blocks")
    op.execute("DROP TABLE IF EXISTS community_threads")
    op.execute("DROP TABLE IF EXISTS community_memberships")
    op.execute("DROP TABLE IF EXISTS communities")
