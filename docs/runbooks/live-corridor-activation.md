# Live corridor activation runbook

Milestone 16 treats corridor activation as an operational change with explicit prerequisites. Do not store provider secrets, identity credentials or private incident material in attestation evidence references.

## Preconditions

1. Deploy with managed OIDC and reviewed issuer/audience/JWKS settings.
2. Configure `ROUTING_PROVIDER=osrm` with an HTTPS OSRM-compatible endpoint.
3. Configure the reviewed payment processor and webhook secret.
4. Configure private S3-compatible object storage.
5. Manually onboard and verify anchor parking/stay supply inside the corridor.
6. Assign named support/moderation ownership and escalation coverage.

## Activation procedure

Create a versioned corridor through the admin activation API. Review the generated six attestations and approve each one with a non-secret evidence reference to the relevant deployment review, dashboard, ticket or signed operational checklist. Activation fails closed until every attestation is current.

Activate only one corridor at a time. The database enforces this invariant. After activation, public pilot events are attributed server-side to the active corridor.

## Stage-gate review

Review the corridor stage-gate endpoint over a fixed window. Expansion readiness currently considers published verified supply, search volume, search-success rate, confirmed bookings and unresolved critical pilot cases. These metrics are evidence only; they do not override authoritative booking, listing, trust, payment or routing state.

If a safety, payment, trust or operational condition becomes unacceptable, pause the corridor. Pausing immediately removes the active-corridor status while retaining all audit history and evidence for retrospective analysis.

## Rollback

Application rollback is independent of corridor pause. Before code rollback, pause the active corridor if the rollback could reduce traveller or operator safety. Database migration `0017` is reversible to `0016`; CI must prove `0017 -> 0016 -> 0017` before merge.
