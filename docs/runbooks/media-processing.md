# Media processing runbook

## Flow

Listing images upload to private quarantine object keys. The API verifies object presence/size on completion and inserts one durable `media_processing_jobs` row. Celery beat schedules processing; PostgreSQL remains authoritative if worker/Valkey is unavailable.

The worker decodes JPEG/PNG/WebP only, validates dimensions/pixel count, re-encodes a WebP primary and thumbnail with metadata removed, writes sanitized objects, marks media `ready`, and invalidates the listing's verification revision. Public APIs expose only ready sanitized objects on currently approved/published revisions.

## Production configuration

Use `OBJECT_STORAGE_PROVIDER=s3` with a private `OBJECT_STORAGE_BUCKET`; optionally configure region/endpoint for the chosen S3-compatible service. Credentials must come from workload identity/secret storage, never `.env` in deployed environments. Set appropriate object lifecycle rules for abandoned quarantine objects.

## Failure recovery

`media_processing_jobs` with `pending`/`failed` and attempts below the cap are retryable. Object-storage failures use durable backoff. Invalid/corrupt/unsupported images are terminally marked rejected rather than retried forever. Inspect safe error codes; do not place user image bytes into logs or tickets.

If processing is disabled during an incident, stop the worker/beat while preserving PostgreSQL rows and private objects. Resume after storage/decoder health is restored. Do not manually mark quarantine objects `ready`.
