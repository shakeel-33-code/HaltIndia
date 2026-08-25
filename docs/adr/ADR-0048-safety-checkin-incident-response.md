# ADR-0048 — Safety check-in and incident response

## Status
Accepted for Milestone 25.

## Context
NomadGrid already has moderated safety alerts, booking support and offline journey context, but travellers also need explicit trusted-contact sharing, arrival/check-in workflows and an auditable incident-response path. Safety features must not imply that NomadGrid is an emergency service.

## Decision
- Trusted contacts are user-owned PII and are never public directory data.
- Check-in expectations attach to confirmed bookings and can transition through expected, checked-in, missed, resolved or cancelled.
- Missed-check-in scanning creates a high-severity safety incident but does not contact emergency authorities automatically.
- Location reports are explicit traveller submissions. Only reports marked `shareable=true` can appear through a trusted-contact share link.
- Safety share links use high-entropy bearer tokens; only SHA-256 token digests are stored. Links expire and can be revoked.
- Shared location is privacy-reduced before disclosure.
- Safety incidents carry booking/trip context, severity, state and append-only event history. Staff assignment and state transitions are auditable.
- Regional emergency contacts require a reviewed source reference and optional expiry. The product distinguishes those contacts from NomadGrid support.

## Consequences
The platform can support missed check-ins and trusted-contact context without continuous covert tracking or pretending to dispatch emergency services. Incident history is reviewable, while sensitive free-text details remain non-public.

## Deferred
Automated calls/SMS to trusted contacts, emergency-authority dispatch integrations, continuous background location tracking and insurance/protection claims remain separate reviewed capabilities.
