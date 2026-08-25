# Subscription billing runbook

## Scope
This runbook covers traveller-membership renewal profiles and professional-host subscription billing. It does not describe automatic recurring debits because the current payment-provider contract does not support mandates.

## Professional subscription activation
1. Create and activate a reviewed professional subscription plan.
2. An organization owner/admin/finance user starts the organization subscription. This creates a pending billing profile and initial invoice.
3. Create a checkout for the invoice with an idempotency key.
4. Verify provider signature, captured payment state and exact amount/currency.
5. Only then does the profile become active and receive a paid period.

## Traveller membership renewal
A traveller must first have an active paid M22 membership. Enabling renewal creates a billing profile using the current plan price/currency/period/entitlements as a contract snapshot. Existing paid entitlement rows remain authoritative for the current membership period.

## Renewal cycle
Run `POST /v1/admin/billing/scan` on the billing operations cadence. At a period boundary the scan creates one invoice and suspends further invoice generation until that invoice is paid. The user completes checkout through the normal provider flow. Successful verification advances the period and schedules the next invoice.

## Past due and grace
An unpaid due invoice moves the profile to `past_due` with seven days of grace. After grace expires the profile becomes `expired`; for traveller membership the underlying membership is also expired. Operations should review failed checkouts and payment-provider incidents before manual intervention.

## Cancellation
`cancel-at-period-end` preserves the already-paid period, prevents a new renewal invoice and finalizes cancellation after current-period end. No prorated refund is implied.

## Financial boundaries
Subscription invoices are not marketplace booking invoices and do not alter booking commercial snapshots, supplier earnings or settlement ledgers. Add explicit subscription accounting/tax projections only after policy review.

## Local verification
Apply Alembic `0026`, run `backend/tests/test_m26_integration.py` with the full regression suite, and prove `0026 -> 0025 -> 0026` when local infrastructure is available. Verify that no period becomes active without a provider-verified captured payment.
