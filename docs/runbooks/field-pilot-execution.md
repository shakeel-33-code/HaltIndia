# Controlled field-pilot execution runbook

## Purpose
Use this runbook after the product stack is technically available but before claiming corridor-market validation. The objective is to collect real field evidence for one corridor and one primary transaction.

## Operating sequence
1. Select a corridor and acquisition persona from interviews and supply mapping; do not hard-code a geography merely to exercise the software.
2. Create a versioned field-pilot plan with explicit required zones, interview targets, verified-supply density, fallback density, participant target, concierge-completion target and completed-booking target.
3. Store the review artefact outside the repository and approve the plan with a non-secret evidence reference.
4. Record host and traveller interviews as append-only observations. Store only concise summaries/objections and safe evidence references in NomadGrid.
5. Build the supply acquisition funnel. A candidate can move through identified/contacted/onboarding; only link it after the actual resource is verified, published and in the corridor.
6. Verify every required high-demand zone has the configured supply and fallback coverage.
7. Recruit travellers through the existing M17 participant workflow; acceptance remains traveller-controlled.
8. Start the plan only after the corridor itself is active and its production attestations have already passed the activation layer.
9. Create concierge sessions for active participants. The team may supervise discovery, host response, booking and support, but must not bypass authoritative booking/payment/trust APIs.
10. Record failures with a bounded failure code and evidence reference. Convert recurring failures into product, policy or operational work rather than editing historical evidence.
11. Use `GET /v1/admin/field-pilot/plans/{plan_id}/readiness` to inspect the field gate. Complete the plan only when all configured targets are met.
12. Continue with M17 operational snapshots and M19 economic snapshots. M28 completion alone is not an expansion decision.

## Privacy and security
Do not store payment credentials, government-ID images, authentication secrets, private interview transcripts, private-message content or unnecessary precise traveller location in field-pilot evidence. Use references to approved secure systems.

## Failure interpretation
A blocked readiness response is expected early in the pilot. `host_interviews_below_target`, `traveller_interviews_below_target`, `verified_supply_below_target`, `zone_supply_coverage_incomplete`, `fallback_coverage_incomplete`, `pilot_cohort_below_target`, `concierge_sessions_below_target` and `completed_bookings_below_target` identify execution gaps; they are not reasons to fabricate records.

## Exit condition
The field plan may be marked completed only when the configured field targets are met. Expansion still requires the existing operational/economic evidence gates and an explicit human launch decision.
