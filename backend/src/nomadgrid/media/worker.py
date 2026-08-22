from __future__ import annotations

import os
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from nomadgrid.media.provider import ObjectStorageError, ObjectStorageProvider
from nomadgrid.media.s3 import S3ObjectStorageProvider
from nomadgrid.media.service import sanitize_image
from nomadgrid.shared.errors import ApiError

MAX_PROCESSING_ATTEMPTS = 5


def _database_url() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://nomadgrid:nomadgrid_local_only@localhost:5432/nomadgrid",
    ).replace("postgresql+psycopg://", "postgresql://")


def _provider_from_env() -> ObjectStorageProvider:
    mode = os.environ.get("OBJECT_STORAGE_PROVIDER", "local").lower()
    if mode != "s3":
        raise RuntimeError("Media worker requires S3-compatible object storage")
    bucket = os.environ.get("OBJECT_STORAGE_BUCKET")
    if not bucket:
        raise RuntimeError("OBJECT_STORAGE_BUCKET is required for media worker")
    return S3ObjectStorageProvider(
        bucket=bucket,
        region=os.environ.get("OBJECT_STORAGE_REGION"),
        endpoint_url=os.environ.get("OBJECT_STORAGE_ENDPOINT_URL"),
        public_base_url=os.environ.get("OBJECT_STORAGE_PUBLIC_BASE_URL"),
    )


def _fail_job(
    cursor: psycopg.Cursor[dict[str, object]],
    *,
    job_id: UUID,
    media_id: UUID,
    attempts: int,
    error_code: str,
) -> None:
    next_attempt = datetime.now(UTC) + timedelta(minutes=min(60, 2 ** min(attempts, 6)))
    cursor.execute(
        "UPDATE media_processing_jobs SET status='failed', attempts=%s, available_at=%s, "
        "locked_at=NULL, last_error_code=%s WHERE id=%s",
        (attempts, next_attempt, error_code, job_id),
    )
    cursor.execute(
        "UPDATE listing_media SET processing_attempts=%s, processing_error_code=%s WHERE id=%s",
        (attempts, error_code, media_id),
    )


def process_media_jobs(provider: ObjectStorageProvider, batch_size: int = 20) -> int:
    processed = 0
    max_pixels = int(os.environ.get("MEDIA_MAX_PIXELS", "40000000"))
    with (
        psycopg.connect(_database_url(), row_factory=dict_row) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute(
            "SELECT j.id AS job_id,j.media_id,j.attempts,m.resource_id,br.resource_type,"
            "m.quarantine_key FROM media_processing_jobs j "
            "JOIN listing_media m ON m.id=j.media_id "
            "JOIN bookable_resources br ON br.id=m.resource_id "
            "WHERE j.status IN ('pending','failed') AND j.available_at<=now() "
            "AND j.attempts<%s AND m.state='processing' "
            "ORDER BY j.created_at,j.id FOR UPDATE OF j SKIP LOCKED LIMIT %s",
            (MAX_PROCESSING_ATTEMPTS, batch_size),
        )
        rows = cursor.fetchall()
        for row in rows:
            job_id = UUID(str(row["job_id"]))
            media_id = UUID(str(row["media_id"]))
            resource_id = UUID(str(row["resource_id"]))
            resource_type = str(row["resource_type"])
            attempts = int(row["attempts"]) + 1
            quarantine_key = str(row["quarantine_key"])
            cursor.execute(
                "UPDATE media_processing_jobs SET status='processing',locked_at=now(),attempts=%s "
                "WHERE id=%s",
                (attempts, job_id),
            )
            try:
                source = provider.get_object(quarantine_key)
                sanitized = sanitize_image(source, max_pixels=max_pixels)
                prefix = "listings" if resource_type == "parking" else "stays"
                primary_key = f"sanitized/{prefix}/{resource_id}/{media_id}.webp"
                thumbnail_key = f"sanitized/{prefix}/{resource_id}/{media_id}-thumb.webp"
                provider.put_object(
                    key=primary_key, body=sanitized.primary, content_type="image/webp"
                )
                provider.put_object(
                    key=thumbnail_key,
                    body=sanitized.thumbnail,
                    content_type="image/webp",
                )
            except ApiError as exc:
                cursor.execute(
                    "UPDATE media_processing_jobs SET status='failed',processed_at=now(),"
                    "locked_at=NULL,last_error_code=%s WHERE id=%s",
                    (exc.code, job_id),
                )
                cursor.execute(
                    "UPDATE listing_media SET state='rejected',processing_attempts=%s,"
                    "processing_error_code=%s WHERE id=%s",
                    (attempts, exc.code, media_id),
                )
                continue
            except ObjectStorageError:
                _fail_job(
                    cursor,
                    job_id=job_id,
                    media_id=media_id,
                    attempts=attempts,
                    error_code="OBJECT_STORAGE_FAILURE",
                )
                continue

            cursor.execute(
                "UPDATE listing_media SET state='ready',processed_key=%s,thumbnail_key=%s,"
                "sha256=%s,width_px=%s,height_px=%s,processed_at=now(),processing_attempts=%s,"
                "processing_error_code=NULL WHERE id=%s",
                (
                    primary_key,
                    thumbnail_key,
                    sanitized.sha256,
                    sanitized.width_px,
                    sanitized.height_px,
                    attempts,
                    media_id,
                ),
            )
            cursor.execute(
                "UPDATE media_processing_jobs SET status='processed',processed_at=now(),"
                "locked_at=NULL,last_error_code=NULL WHERE id=%s",
                (job_id,),
            )
            if resource_type == "parking":
                cursor.execute(
                    "SELECT nomadgrid_invalidate_listing_verification(%s)",
                    (resource_id,),
                )
            else:
                cursor.execute(
                    "SELECT nomadgrid_invalidate_stay_verification(%s)",
                    (resource_id,),
                )
            with suppress(ObjectStorageError):
                provider.delete_object(quarantine_key)
            processed += 1
    return processed


def run_media_cycle() -> int:
    return process_media_jobs(_provider_from_env())
