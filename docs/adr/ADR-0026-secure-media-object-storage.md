# ADR-0026: Private quarantine and sanitized listing media

## Status
Accepted for Milestone 9.

## Context
Milestone 3 stored only listing-media metadata. Accepting user-supplied image bytes introduces decompression, metadata/privacy, content-type and unsafe-byte-serving risks.

## Decision
Use an `ObjectStorageProvider` boundary with a production S3-compatible implementation and a local/test adapter. Uploads target private quarantine keys through short-lived authorizations. Upload completion verifies the object exists and is within the configured encoded-size limit, then creates a durable PostgreSQL media-processing job.

The worker treats declared MIME as advisory: it decodes only JPEG, PNG and WebP, enforces decoded pixel limits, rejects corrupt/unsupported images, strips metadata by re-encoding, and writes canonical WebP primary and thumbnail objects. Only `ready` sanitized objects are projected to public APIs. Quarantine objects never become public.

PostgreSQL owns processing/retry state; Celery/Valkey only schedules work. A newly ready image or deletion of approved media invalidates the listing's verification revision.

## Consequences
NomadGrid never serves arbitrary host-uploaded bytes as listing imagery. Storage outages are retryable without losing durable intent. Presigned PUT cannot prevent a malicious client from uploading an oversized quarantine object before completion, so storage lifecycle/cost controls remain an infrastructure responsibility; application completion refuses oversize objects.
