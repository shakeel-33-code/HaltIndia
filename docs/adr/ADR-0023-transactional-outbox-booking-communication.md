# ADR-0023: Transactional outbox and booking-scoped communication

- Status: Accepted
- Date: 2026-08-22

## Context

NomadGrid now has durable confirmed bookings and payment/refund state. Reviews, private booking communication and notifications must build on those transaction boundaries without introducing general direct messaging, unauthenticated reputation, or a broker as a second source of truth.

A notification must not disappear because PostgreSQL commits immediately before a process crash, and a Valkey/Celery outage must not make a booking, payment, review or message transaction fail. Private message bodies also must not be copied into notification payloads or operational logs by default.

## Decision

1. Reviews are booking-backed. Traveller-to-listing and host-to-traveller reviews require a confirmed booking whose allocation end time has passed. Each relationship is unique per booking. Public listing reviews expose a privacy-reduced author projection; host-to-traveller reviews remain visible to the reviewed traveller rather than becoming a public reputation feed.
2. Messaging is scoped to one booking. Participants are derived from the booking traveller and property owner; there is no independent membership list. New messages require a confirmed booking. Historical messages remain readable after cancellation/refund, but posting stops. M8 supports bounded plain text only.
3. Domain transactions write durable `outbox_events` in PostgreSQL. Booking/refund lifecycle events are emitted by database triggers so existing payment/booking transactions gain the outbox invariant without introducing an application-level commit gap. Review/message services enqueue their outbox events using the same SQLAlchemy session before commit.
4. PostgreSQL owns notification intent and delivery state. Celery uses Valkey only as a broker/scheduler coordination mechanism. Celery result storage is not used. Worker or broker downtime delays projection/delivery but does not lose authoritative intent.
5. In-app notifications are the supported M8 channel. A provider-neutral notification boundary and deterministic fake provider exercise retry behavior. Production email, SMS and push providers remain deferred.
6. Outbox events and notification templates contain safe identifiers and generic summaries only; private message/review bodies are not copied into notification payloads.

## Consequences

- Duplicate worker execution is safe through uniqueness constraints and `FOR UPDATE SKIP LOCKED` processing.
- Broker loss is recoverable because pending work remains queryable in PostgreSQL.
- Messaging authorization stays aligned with booking ownership.
- Reviews cannot be created by arbitrary users without a transaction relationship.
- A future external notification provider can replace the fake adapter without changing booking/review/message truth.
- M8 introduces Celery plus its Redis-protocol transport dependency; exact locked versions and license posture are recorded in the OSS inventory.

## Deferred

General direct messaging, attachments, moderator access to private chat content, production email/SMS/push, sophisticated abuse scoring, review replies, public traveller reputation, and incident/report tooling are separate future decisions.
