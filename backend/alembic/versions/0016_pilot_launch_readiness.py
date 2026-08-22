"""pilot launch readiness telemetry and concierge cases

Revision ID: 0016
Revises: 0015
"""

from __future__ import annotations

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE pilot_events (
            id uuid PRIMARY KEY,
            anonymous_session_id uuid NOT NULL,
            event_type varchar(64) NOT NULL,
            screen varchar(80),
            resource_type varchar(40),
            resource_id uuid,
            outcome varchar(32),
            latency_ms integer,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_pilot_events_event_type CHECK (
                event_type IN (
                    'landing_view','onboarding_started','onboarding_completed',
                    'vehicle_completed','trip_created','corridor_search_completed',
                    'booking_started','booking_confirmed','booking_cancelled',
                    'support_opened','review_submitted'
                )
            ),
            CONSTRAINT ck_pilot_events_outcome CHECK (
                outcome IS NULL OR outcome IN (
                    'success','results','zero_results','error','abandoned'
                )
            ),
            CONSTRAINT ck_pilot_events_latency CHECK (
                latency_ms IS NULL OR latency_ms >= 0
            )
        )
        """
    )
    op.execute("CREATE INDEX ix_pilot_events_created_at ON pilot_events (created_at DESC)")
    op.execute(
        "CREATE INDEX ix_pilot_events_type_created ON pilot_events (event_type, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX ix_pilot_events_session_created "
        "ON pilot_events (anonymous_session_id, created_at DESC)"
    )
    op.execute(
        """
        CREATE TABLE pilot_cases (
            id uuid PRIMARY KEY,
            opened_by_user_id uuid NOT NULL REFERENCES users(id),
            case_type varchar(40) NOT NULL,
            severity varchar(16) NOT NULL,
            state varchar(20) NOT NULL DEFAULT 'open',
            resource_type varchar(40),
            resource_id uuid,
            summary varchar(1000) NOT NULL,
            resolution_note varchar(2000),
            resolved_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_pilot_cases_type CHECK (
                case_type IN (
                    'search_gap','supply','booking','payment','support',
                    'trust','safety','routing','data_freshness','other'
                )
            ),
            CONSTRAINT ck_pilot_cases_severity CHECK (
                severity IN ('low','medium','high','critical')
            ),
            CONSTRAINT ck_pilot_cases_state CHECK (
                state IN ('open','in_review','resolved','dismissed')
            )
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_pilot_cases_state_created ON pilot_cases (state, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pilot_cases")
    op.execute("DROP TABLE IF EXISTS pilot_events")
