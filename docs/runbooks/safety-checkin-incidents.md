# Safety, check-in and incident-response runbook

## Scope
This runbook covers traveller trusted contacts, booking check-ins, explicit location reports, share links, regional emergency directories and NomadGrid safety incidents.

## Traveller workflow
1. Add at least one trusted contact.
2. For a confirmed booking, set the expected arrival/check-in time and grace period.
3. Optionally submit a location report and explicitly mark it shareable.
4. Create a time-limited share link for one trusted contact. Treat the raw token as a bearer secret; it is shown only when created.
5. Confirm check-in on arrival. Revoke unused share links.

## Missed check-in
Run `POST /v1/admin/safety/scan-missed-checkins` on the operational cadence. A due expectation moves to `missed` and creates one open high-severity incident if no equivalent incident is already active.

The scan does not call police, ambulance, roadside services or a trusted contact. Staff must review context, use the regional emergency directory where appropriate and follow the organization's documented escalation process.

## Incident handling
- Acknowledge and assign an owner.
- Record significant transitions as incident events.
- Escalate only according to trained-support policy.
- Resolve/close explicitly; do not delete incident history.
- Keep sensitive narrative out of public channels and general analytics.

## Emergency contacts
Only publish reviewed emergency contact records with a non-secret source reference. Set expiry when the source needs periodic revalidation. Emergency-directory entries are external authority/service contacts, not NomadGrid support numbers.

## Privacy
Location reports require explicit user action. Only `shareable=true` reports linked to the shared booking are disclosed, and coordinates are reduced before disclosure. Do not repurpose this feature for passive tracking.

## Local verification
Apply migration `0025`, run `backend/tests/test_m25_integration.py`, exercise a confirmed-booking check-in/share workflow, then prove `0025 -> 0024 -> 0025` before release when local infrastructure is available.
