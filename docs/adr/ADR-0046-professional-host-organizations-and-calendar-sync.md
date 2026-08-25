# ADR-0046: Professional-host organizations and calendar synchronization

## Status

Accepted for Milestone 23.

## Context

NomadGrid's marketplace identity is user-centric, but professional hosts, managed parking operators and hospitality teams need multi-user operations across several properties. The platform also needs inventory synchronization with external channels to reduce double-booking risk without replacing NomadGrid's authoritative booking ledger.

The product proposal calls for professional-host tools and calendar imports/exports while preserving one identity with multiple activated capabilities.

## Decision

### Organization is an operational scope, not a second identity

`host_organizations` groups properties and staff under an owner user. Organization membership is separate from global account roles. The scoped roles are `owner`, `admin`, `inventory`, `finance`, `support` and `viewer`.

The existing `properties.owner_user_id` remains authoritative. Assigning a property to an organization delegates operational access; it does not transfer legal ownership, verification responsibility or supplier identity. A property may be assigned to only one organization at a time.

### Least-privilege organization permissions

Administrative membership/property changes require organization owner/admin access. Inventory staff can manage organization-scoped availability and channel calendars. Finance staff can read aggregated commercial metrics. Support staff can use organization operations notes. Viewer access does not imply mutation rights.

### Calendar imports use a normalized adapter boundary

M23 does not fetch arbitrary remote calendar URLs from API workers. Integrations normalize external calendar records into `external_calendar_events` and submit them through authenticated organization APIs. This avoids turning user-controlled URLs into an SSRF surface and keeps provider credentials outside the domain model.

`source_reference` is an opaque provider/account reference only. It must not contain signed feed URLs, passwords, API tokens or other secrets.

### External reservations block authoritative availability

For active calendar sources, each imported external event is mirrored into an unavailable `availability_exceptions` row by database trigger. The existing inventory availability engine therefore treats channel reservations as real conflicts without adding a parallel availability algorithm.

Pausing or archiving a source removes its derived blocks. Reactivating it reconstructs them. Deleting an external event removes its derived block through the foreign-key relationship.

NomadGrid bookings, holds and allocations remain authoritative for NomadGrid transactions; imported events never fabricate NomadGrid bookings or payments.

### Calendar export is privacy-minimized

The iCalendar export contains reservation time ranges and generic `Reserved` summaries only. Traveller identity, contact details, payment data and booking notes are not exported.

### Financial reporting remains read-only aggregation

The professional-host dashboard aggregates existing booking-commercial snapshots by organization property. It does not create a second ledger, mutate settlements or change fee policy.

## Consequences

- Existing single-host flows remain backward compatible and owner-scoped.
- Professional teams gain explicit organization-level delegation without weakening global identity or trust boundaries.
- Imported channel inventory participates in the same availability decision used by public search and holds.
- Remote provider adapters can be added later behind a reviewed outbound-network/security boundary.
- Professional-host subscription monetization is intentionally separate from this operational delegation layer; pricing must continue to respect category-level unit economics.
