# Stay verification runbook

## Purpose

Review inclusive-stay supply without treating a low price point as permission for unsafe, misleading or undisclosed accommodation.

## Review sequence

1. Confirm the review case is still `pending` and its `listing_revision` equals the stay's current `verification_revision`. Never approve a superseded revision.
2. Review the selected stay type and quality tier against the typed quality disclosure.
3. Confirm secure access, sleeping-area cleanliness evidence and usable sanitation. Review room and bathroom privacy disclosures for consistency with supplied evidence.
4. For `comfort`, confirm the private/entire-space requirement and climate-comfort disclosure.
5. For `managed`, complete the approved external business-verification procedure and record only the decision state/audit reference in NomadGrid. Do not upload raw identity or registration documents to core application tables.
6. For `remote_host`, confirm local support, explicit limitations and usable arrival directions.
7. Review sanitized public photos and any `verification_only` evidence. Verification-only evidence must never be made public.
8. Approve or reject with a concise reason. Approval binds only to the current revision.

## Material-change behavior

Property address/location/timezone changes, stay quality/type/tier changes and ready-media changes invalidate existing stay approval. Published supply is paused and pending old review cases are superseded. Existing confirmed bookings are preserved.

## Privacy

Do not copy exact household addresses, arrival instructions, raw identity documents or verification-only media references into public review notes, notifications or general telemetry.
