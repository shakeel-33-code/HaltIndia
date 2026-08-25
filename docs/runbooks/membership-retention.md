# Membership & Traveller Retention runbook

## Purpose
Operate Milestone 22 membership and retention without conflating benefits with insurance, emergency response or automatic booking discounts.

## Plan lifecycle
1. An admin creates a plan in `draft` with price, currency, period length and explicit entitlement JSON.
2. Review the plan's economics and benefit wording before switching it to `active`.
3. Public plan discovery returns active plans only.
4. Retire a plan to stop new sales. Existing subscriptions retain the entitlement snapshot captured when their payment was verified.

Recommended entitlement names for the initial product are `premium_offline`, `priority_support`, `roadside_partner_access`, and `partner_discount_access`. Entitlements are eligibility flags/configuration, not automatic price or insurance policy mutations.

## Traveller checkout
1. Traveller creates a checkout with a unique `X-Idempotency-Key`.
2. API creates a provider order and a pending membership subscription.
3. Browser/provider checkout completes externally.
4. Traveller submits provider payment id + signed checkout proof.
5. API fetches the payment from the configured provider, verifies captured state, order, amount and currency, then activates the subscription and snapshots entitlements.
6. Cancellation marks `cancel_at_period_end`; benefits remain valid until the period end.

M22 intentionally does not fabricate recurring auto-charge, prorated refunds, chargeback automation or webhook-driven membership activation. Those require a dedicated recurring-billing contract.

## Retention surfaces
- Collections: save typed references to trips, parking, stays, route services, programs and communities.
- Journal: post-trip notes and optional expense records, optionally bound to one of the traveller's trips.
- Summary: active membership, collection/item counts, active trips, journal entries, reviews written and active community memberships.

These features support useful return behaviour across the traveller lifecycle rather than generic engagement feeds.

## Manual verification while Actions quota is unavailable
Run locally against Postgres/PostGIS + Valkey:

```bash
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run ruff format --check src/nomadgrid/membership tests/test_m22_integration.py
uv run ruff check src/nomadgrid/membership tests/test_m22_integration.py
uv run mypy src
uv run pytest tests/test_m22_integration.py
uv run alembic downgrade 0021
uv run alembic upgrade head
```

Also regenerate the OpenAPI/TypeScript client before treating generated-contract parity as restored.
