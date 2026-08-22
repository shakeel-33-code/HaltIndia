from __future__ import annotations

import os

from celery import Celery  # type: ignore[import-untyped]

from nomadgrid.media.worker import run_media_cycle
from nomadgrid.notifications.worker import run_notification_cycle

broker_url = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
celery_app = Celery("nomadgrid-workers", broker=broker_url)
celery_app.conf.update(
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    beat_schedule={
        "project-notification-outbox": {
            "task": "nomadgrid.notifications.cycle",
            "schedule": 10.0,
        },
        "process-media-jobs": {
            "task": "nomadgrid.media.cycle",
            "schedule": 10.0,
        },
    },
)


@celery_app.task(name="nomadgrid.notifications.cycle")  # type: ignore[untyped-decorator]
def notification_cycle() -> tuple[int, int]:
    return run_notification_cycle()


@celery_app.task(name="nomadgrid.media.cycle")  # type: ignore[untyped-decorator]
def media_cycle() -> int:
    if os.environ.get("OBJECT_STORAGE_PROVIDER", "local").lower() != "s3":
        return 0
    return run_media_cycle()
