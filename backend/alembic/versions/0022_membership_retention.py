"""Add traveller membership, entitlements and retention artifacts.

Revision ID: 0022
Revises: 0021
"""

from __future__ import annotations

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE membership_plans (
          id uuid PRIMARY KEY,
          code varchar(64) NOT NULL UNIQUE,
          name varchar(160) NOT NULL,
          description text NULL,
          price_minor integer NOT NULL CHECK (price_minor >= 0),
          currency varchar(3) NOT NULL,
          period_days integer NOT NULL CHECK (period_days BETWEEN 1 AND 730),
          entitlements jsonb NOT NULL DEFAULT '{}'::jsonb,
          state varchar(16) NOT NULL DEFAULT 'draft'
            CHECK (state IN ('draft','active','retired')),
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_membership_plans_state_code ON membership_plans (state, code);

        CREATE TABLE membership_subscriptions (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          plan_id uuid NOT NULL REFERENCES membership_plans(id) ON DELETE RESTRICT,
          state varchar(24) NOT NULL DEFAULT 'pending_payment'
            CHECK (state IN ('pending_payment','active','cancel_at_period_end','cancelled','expired')),
          starts_at timestamptz NULL,
          current_period_end timestamptz NULL,
          cancelled_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK ((starts_at IS NULL AND current_period_end IS NULL) OR
                 (starts_at IS NOT NULL AND current_period_end > starts_at))
        );
        CREATE UNIQUE INDEX uq_membership_open_subscription_per_user
          ON membership_subscriptions (user_id)
          WHERE state IN ('pending_payment','active','cancel_at_period_end');
        CREATE INDEX ix_membership_subscriptions_user_state
          ON membership_subscriptions (user_id, state, updated_at DESC, id);

        CREATE TABLE membership_checkout_orders (
          id uuid PRIMARY KEY,
          subscription_id uuid NOT NULL UNIQUE REFERENCES membership_subscriptions(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          provider varchar(64) NOT NULL,
          provider_order_id varchar(160) NOT NULL UNIQUE,
          amount_minor integer NOT NULL CHECK (amount_minor >= 0),
          currency varchar(3) NOT NULL,
          status varchar(16) NOT NULL DEFAULT 'created'
            CHECK (status IN ('created','paid','failed')),
          idempotency_key varchar(120) NOT NULL,
          provider_payment_id varchar(160) NULL,
          paid_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (user_id, idempotency_key)
        );
        CREATE INDEX ix_membership_checkout_user_created
          ON membership_checkout_orders (user_id, created_at DESC, id);

        CREATE TABLE membership_subscription_entitlements (
          subscription_id uuid NOT NULL REFERENCES membership_subscriptions(id) ON DELETE CASCADE,
          entitlement_code varchar(64) NOT NULL,
          entitlement_value jsonb NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (subscription_id, entitlement_code)
        );

        CREATE TABLE traveller_collections (
          id uuid PRIMARY KEY,
          owner_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          name varchar(160) NOT NULL,
          description text NULL CHECK (description IS NULL OR char_length(description) <= 2000),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_traveller_collections_owner
          ON traveller_collections (owner_user_id, updated_at DESC, id);

        CREATE TABLE traveller_collection_items (
          id uuid PRIMARY KEY,
          collection_id uuid NOT NULL REFERENCES traveller_collections(id) ON DELETE CASCADE,
          resource_type varchar(32) NOT NULL CHECK (resource_type IN
            ('trip','parking','stay','route_service','program','community')),
          resource_id uuid NOT NULL,
          note varchar(500) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (collection_id, resource_type, resource_id)
        );
        CREATE INDEX ix_traveller_collection_items_collection
          ON traveller_collection_items (collection_id, created_at DESC, id);

        CREATE TABLE traveller_journal_entries (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          trip_id uuid NULL REFERENCES journey_trips(id) ON DELETE SET NULL,
          title varchar(160) NOT NULL,
          body text NULL CHECK (body IS NULL OR char_length(body) <= 10000),
          visited_at timestamptz NULL,
          expense_minor integer NULL CHECK (expense_minor IS NULL OR expense_minor >= 0),
          currency varchar(3) NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK ((expense_minor IS NULL AND currency IS NULL) OR
                 (expense_minor IS NOT NULL AND currency IS NOT NULL))
        );
        CREATE INDEX ix_traveller_journal_user
          ON traveller_journal_entries (user_id, created_at DESC, id);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS traveller_journal_entries")
    op.execute("DROP TABLE IF EXISTS traveller_collection_items")
    op.execute("DROP TABLE IF EXISTS traveller_collections")
    op.execute("DROP TABLE IF EXISTS membership_subscription_entitlements")
    op.execute("DROP TABLE IF EXISTS membership_checkout_orders")
    op.execute("DROP TABLE IF EXISTS membership_subscriptions")
    op.execute("DROP TABLE IF EXISTS membership_plans")
