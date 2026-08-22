# ADR-0025: Verification revisions invalidate stale approvals

## Status
Accepted for Milestone 9.

## Context
A listing approval previously remained usable after a paused listing was materially edited, and property address/location changes did not invalidate approvals for child listings. Once bookings and payments exist, stale approval is an unacceptable trust gap.

## Decision
Each parking listing owns a monotonically increasing `verification_revision`; an approval records `approved_revision`. Public discovery and publication require `verification_state='approved'` and `approved_revision=verification_revision`.

Material listing edits, property address/location/timezone changes, and ready-media additions/deletions call a PostgreSQL invalidation function. Invalidation increments the revision, marks verification unverified, pauses supply that could otherwise be public, and supersedes pending review cases. Each verification case records the listing revision it evaluated, and moderators cannot approve a stale case.

Existing approved supply is backfilled with revision 1 approved at revision 1 so migration itself does not invalidate historical approvals.

## Consequences
Verification is tied to the facts actually reviewed. Existing confirmed bookings are not rewritten when supply becomes stale; only future publication/discovery is blocked until a current revision is reviewed.
