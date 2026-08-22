# Corridor evidence-gate runbook

## Purpose

Use this runbook after Milestone 16 production activation to operate one controlled NomadGrid corridor and preserve the evidence behind a `continue`, `pause`, `expand`, or `stop` decision.

## Preconditions

- The corridor exists in PostgreSQL and has the intended geographic bounds and acquisition cohort.
- Production identity, routing, payments, storage, anchor supply and operations attestations are reviewed before activation.
- Real credentials and sensitive operational documents stay in the deployment/secret-management systems, not in corridor evidence records.
- Named operators own traveller support, supplier escalation, trust/safety review and payment/refund escalation.

## Cohort operation

1. Invite only users who are intentionally part of the controlled pilot cohort.
2. The traveller accepts participation through their own authenticated account.
3. Run normal NomadGrid flows. Pilot enrollment never bypasses listing verification, vehicle compatibility, booking allocation, payment capture or safety controls.
4. Support cases opened during an active corridor are attributed server-side to that corridor.
5. Mark a participant complete only after the agreed observation period or journey is finished. Travellers may withdraw while invited or active.

## Evidence snapshots

Create snapshots on a fixed review cadence, normally weekly, using the same observation window when comparing periods. A snapshot persists:

- verified published parking and stay supply inside corridor bounds;
- corridor search count, zero-result count and search-success rate;
- confirmed/cancelled bookings and cancellation rate;
- critical open operational cases attributed to the corridor;
- invited, active, completed and withdrawn participant counts;
- every configured threshold used for that evaluation;
- blockers, expansion readiness and a SHA-256 digest of the normalized evidence payload.

Snapshots are append-only. Do not attempt to repair a historical snapshot. If source data or policy was wrong, correct the source/policy and create a new snapshot with a documented rationale.

## Decision rules

- `continue`: evidence is incomplete or below threshold but the pilot should keep collecting data.
- `pause`: stop new pilot activity while an operational, safety, supplier or provider issue is corrected.
- `stop`: terminate the pilot when the corridor thesis or risk posture is no longer acceptable.
- `expand`: permitted by the API only when the referenced immutable snapshot passes all configured gates.

A passing snapshot is necessary but not sufficient for expansion. Human review must also confirm legal/compliance posture, unit economics, supplier quality, support load and acquisition assumptions that are not yet authoritative platform facts.

## Incident response

For a safety, fraud, severe compatibility, payment or support incident, use the existing authoritative domain workflow first. The evidence layer only summarizes outcomes. Pause the corridor through the activation API when continuing the pilot would create unacceptable risk.

## Data handling

Do not place credentials, payment secrets, private message text, government identifiers or unrestricted incident narratives into evidence metadata. Evidence records reference authoritative domain state and keep only bounded operational facts and non-secret audit metadata.
