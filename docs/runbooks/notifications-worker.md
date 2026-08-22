# Notification worker runbook

Milestone 8 uses PostgreSQL as the authoritative store for notification intent and delivery state. Celery and Valkey only schedule retryable work. If Valkey, Celery worker, or Celery beat is unavailable, API booking/payment/review/message transactions remain valid and pending outbox rows stay durable in PostgreSQL.

## Local services

```bash
docker compose up -d --wait postgres valkey api notification-worker notification-beat
```

The worker runs `nomadgrid.notifications.celery_app.celery_app`; beat schedules the notification cycle every 10 seconds. No Celery result backend is configured.

## Health checks

```bash
docker compose ps notification-worker notification-beat
docker compose exec -T notification-worker \
  celery -A nomadgrid.notifications.celery_app.celery_app inspect ping --timeout 10
```

Inspect logs without printing private message bodies or secrets:

```bash
docker compose logs --no-color notification-worker notification-beat
```

## PostgreSQL inspection

Pending or failed outbox work:

```sql
SELECT id, event_type, aggregate_type, aggregate_id, recipient_user_id,
       status, attempts, available_at, last_error_code, created_at
FROM outbox_events
WHERE status IN ('pending', 'failed')
ORDER BY available_at, created_at;
```

Due or exhausted fake-provider deliveries:

```sql
SELECT id, notification_id, channel, status, attempts,
       next_attempt_at, last_error_code, sent_at
FROM notification_deliveries
WHERE status <> 'sent'
ORDER BY next_attempt_at, id;
```

Do not query or copy `booking_messages.body` into operational tickets unless an approved incident/privacy workflow explicitly requires it.

## Failure behavior

- Valkey down: API remains available; Celery work waits. Do not delete outbox rows.
- Beat down: pending rows remain durable; restart beat or invoke a worker cycle through approved operational tooling.
- Worker down: pending rows remain durable; restart the worker.
- Provider failure: delivery rows transition to `failed`, increment attempts, and get a future retry time. M8 stops automatic attempts after the configured maximum so failure remains inspectable rather than retrying forever.
- Unknown event type: the outbox event remains failed/inspectable with `UNKNOWN_EVENT_TYPE`; add a reviewed template before retrying it.

## Recovery principle

Never make Valkey authoritative by manually marking PostgreSQL outbox rows processed because a broker task was observed. PostgreSQL state is the source of truth. Recovery should restart workers or forward-fix event/template handling while preserving the durable rows.
