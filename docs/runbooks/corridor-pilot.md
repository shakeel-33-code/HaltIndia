# Corridor pilot runbook

## Purpose

Operate the first NomadGrid corridor as a supervised marketplace experiment. The objective is to prove useful search, trustworthy supply, completed transactions and an operational model before expanding geography.

## Pre-launch gates

1. Select a corridor from field research and supply mapping; do not choose it from code defaults.
2. Configure `PILOT_CORRIDOR_CODE`, `PILOT_CORRIDOR_NAME` and validated min/max latitude/longitude bounds. Keep `PILOT_ENABLED=false` until all launch dependencies are reviewed.
3. Configure production OIDC, a reviewed non-fake routing provider, production payment credentials, private object storage, allowed CORS origins, telemetry export and support ownership.
4. Manually onboard anchor parking/stay/service supply. Every public resource must pass its existing verification/publication rules; pilot tooling does not bypass moderation.
5. Run migration `0016`, verify API/web/worker readiness, backup/restore capability and monitoring before enabling traffic.

## Pilot workflow

- Traveller: onboard profile and measured vehicle → create journey → inspect route corridor → proceed through existing availability/booking/payment flows → message/review/report as needed.
- Host: activate host role → create property/listing → submit for verification → publish only after approval.
- Concierge: monitor zero-result searches and operational cases, resolve blockers through the owning domain rather than editing derived telemetry.
- Moderator/admin: review supply, safety and route-correction evidence using existing queues; review pilot cases and stage-gate metrics through `/v1/admin/pilot`.

## Metrics to review daily

Treat metrics as operational evidence, not product truth. Review unique pilot sessions, corridor searches, zero-result rate/search success, booking funnel events, open cases and critical open cases. Pair these with authoritative domain data for host response, completed bookings, refunds, incidents and payment outcomes.

## Escalation

Critical safety, payment or trust cases require immediate human review and must be handled in the authoritative domain workflow. Pilot cases may link to a resource ID but must never contain credentials, private messages, card/payment secrets, unconfirmed residential arrival details or unnecessary personal data.

## Expansion gate

Do not activate a second geography merely because software checks are green. Require repeatable search success, responsive anchor supply, completed real transactions, acceptable support/refund burden and a documented operating playbook. If the corridor fails, capture the failure and change product, policy, supply or operations before expanding.
