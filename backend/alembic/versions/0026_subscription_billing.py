"""Add recurring billing profiles, invoices and professional plans.

Revision ID: 0026
Revises: 0025
"""

from __future__ import annotations

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE professional_subscription_plans (
          id uuid PRIMARY KEY,
          code varchar(64) NOT NULL UNIQUE,
          name varchar(160) NOT NULL,
          description text NULL,
          price_minor integer NOT NULL CHECK (price_minor >= 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          period_days integer NOT NULL CHECK (period_days BETWEEN 1 AND 730),
          entitlements jsonb NOT NULL DEFAULT '{}'::jsonb,
          state varchar(16) NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','active','retired')),
          created_by_user_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE subscription_billing_profiles (
          id uuid PRIMARY KEY,
          subject_type varchar(32) NOT NULL CHECK (subject_type IN ('traveller_membership','professional_host')),
          user_id uuid NULL REFERENCES users(id) ON DELETE CASCADE,
          membership_subscription_id uuid NULL UNIQUE REFERENCES membership_subscriptions(id) ON DELETE CASCADE,
          organization_id uuid NULL UNIQUE REFERENCES host_organizations(id) ON DELETE CASCADE,
          professional_plan_id uuid NULL REFERENCES professional_subscription_plans(id) ON DELETE RESTRICT,
          price_minor integer NOT NULL CHECK (price_minor >= 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          period_days integer NOT NULL CHECK (period_days BETWEEN 1 AND 730),
          entitlements jsonb NOT NULL DEFAULT '{}'::jsonb,
          state varchar(24) NOT NULL CHECK (state IN ('pending_payment','active','past_due','cancel_at_period_end','cancelled','expired')),
          current_period_start timestamptz NULL,
          current_period_end timestamptz NULL,
          next_invoice_at timestamptz NULL,
          grace_until timestamptz NULL,
          cancelled_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (
            (subject_type='traveller_membership' AND user_id IS NOT NULL AND membership_subscription_id IS NOT NULL AND organization_id IS NULL AND professional_plan_id IS NULL)
            OR
            (subject_type='professional_host' AND organization_id IS NOT NULL AND professional_plan_id IS NOT NULL AND membership_subscription_id IS NULL)
          ),
          CHECK ((current_period_start IS NULL AND current_period_end IS NULL) OR (current_period_start IS NOT NULL AND current_period_end>current_period_start))
        );
        CREATE INDEX ix_subscription_billing_profiles_state_due
          ON subscription_billing_profiles (state,next_invoice_at,id);

        CREATE TABLE subscription_invoices (
          id uuid PRIMARY KEY,
          profile_id uuid NOT NULL REFERENCES subscription_billing_profiles(id) ON DELETE CASCADE,
          period_start timestamptz NOT NULL,
          period_end timestamptz NOT NULL,
          amount_minor integer NOT NULL CHECK (amount_minor >= 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          state varchar(24) NOT NULL DEFAULT 'due' CHECK (state IN ('due','checkout_created','paid','void','failed')),
          due_at timestamptz NOT NULL,
          paid_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (period_end>period_start),
          UNIQUE (profile_id,period_start)
        );
        CREATE INDEX ix_subscription_invoices_due ON subscription_invoices (state,due_at,id);

        CREATE TABLE subscription_checkout_orders (
          id uuid PRIMARY KEY,
          invoice_id uuid NOT NULL UNIQUE REFERENCES subscription_invoices(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          provider varchar(64) NOT NULL,
          provider_order_id varchar(160) NOT NULL UNIQUE,
          amount_minor integer NOT NULL CHECK (amount_minor >= 0),
          currency varchar(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
          idempotency_key varchar(120) NOT NULL,
          status varchar(16) NOT NULL DEFAULT 'created' CHECK (status IN ('created','paid','failed')),
          provider_payment_id varchar(160) NULL,
          paid_at timestamptz NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (user_id,idempotency_key)
        );

        CREATE TABLE subscription_billing_events (
          id uuid PRIMARY KEY,
          profile_id uuid NOT NULL REFERENCES subscription_billing_profiles(id) ON DELETE CASCADE,
          actor_user_id uuid NULL REFERENCES users(id) ON DELETE SET NULL,
          event_type varchar(40) NOT NULL,
          invoice_id uuid NULL REFERENCES subscription_invoices(id) ON DELETE SET NULL,
          metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_subscription_billing_events_profile
          ON subscription_billing_events (profile_id,created_at,id);

        CREATE OR REPLACE FUNCTION nomadgrid_immutable_subscription_event() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'subscription billing events are append-only';
        END; $$ LANGUAGE plpgsql;
        CREATE TRIGGER trg_subscription_billing_events_immutable
          BEFORE UPDATE OR DELETE ON subscription_billing_events
          FOR EACH ROW EXECUTE FUNCTION nomadgrid_immutable_subscription_event();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_subscription_billing_events_immutable ON subscription_billing_events")
    op.execute("DROP FUNCTION IF EXISTS nomadgrid_immutable_subscription_event()")
    op.execute("DROP TABLE IF EXISTS subscription_billing_events")
    op.execute("DROP TABLE IF EXISTS subscription_checkout_orders")
    op.execute("DROP TABLE IF EXISTS subscription_invoices")
    op.execute("DROP TABLE IF EXISTS subscription_billing_profiles")
    op.execute("DROP TABLE IF EXISTS professional_subscription_plans")
