# Professional Host / B2B Operations Runbook

## Purpose

Milestone 23 adds organization-scoped team operations for professional hosts and managed inventory. This runbook covers local validation and safe calendar synchronization.

## Local validation

From the repository root:

```bash
cd backend
alembic upgrade head
ruff check src tests
mypy src
pytest -q tests/test_m23_integration.py
```

To prove migration reversibility locally:

```bash
alembic downgrade 0022
alembic upgrade 0023
```

## Organization setup

1. The owner must already have the global `host` capability and create the underlying properties/listings through the normal host flows.
2. Create a professional-host organization.
3. Assign owner-controlled properties to the organization.
4. Add team members with the narrowest required scoped role: `admin`, `inventory`, `finance`, `support` or `viewer`.
5. Use organization-scoped inventory APIs for team-managed weekly availability and manual exceptions.

Organization membership does not transfer legal property ownership, supplier identity, listing verification or payment ownership.

## External calendar synchronization

Create a calendar source for an inventory unit assigned to the organization. Integrations should parse provider/iCalendar data outside the NomadGrid request worker and submit normalized events containing an external UID, start, end and optional summary.

Do not store credentials, bearer tokens, signed feed URLs or private calendar secrets in `source_reference`; it is an opaque provider/account identifier only. M23 deliberately does not fetch arbitrary remote URLs.

Active external events are mirrored into unavailable availability exceptions by database trigger. This means public availability and hold creation use the same conflict truth as the rest of the inventory domain. Pausing a source removes its derived blocks; reactivation restores them.

## Calendar export

The organization inventory `.ics` endpoint exports future active/tentative NomadGrid allocations as generic reservation blocks. It intentionally excludes traveller identity, contact information, payment information and operational notes.

## Finance and support

Finance-role members may read the organization dashboard, which aggregates existing commercial snapshots by currency. It is not a settlement ledger and does not alter payouts or fee policy.

Support-role members may create internal organization notes for property, booking, inventory or general operations context. These notes are internal operational records and should not contain secrets or unnecessary sensitive data.

## Failure handling

If a channel import is suspected to be stale or corrupt, pause the calendar source first. Pausing removes derived availability blocks without deleting the imported source history. Correct the upstream adapter/feed mapping, import a clean normalized snapshot, then reactivate the source.

Never solve a channel conflict by directly editing NomadGrid booking/payment records. NomadGrid allocations remain authoritative for platform transactions, while external events only block availability.
