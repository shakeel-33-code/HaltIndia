from __future__ import annotations

import os

from celery import Celery  # type: ignore[import-untyped]

from nomadgrid.notifications.worker import run_notification_cycle

broker_url = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
celery_app = Celery("nomadgrid-notifications", broker=broker_url)
celery_app.conf.update(
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    beat_schedule={
        "project-notification-outbox": {
            "task": "nomadgrid.notifications.cycle",
            "schedule": 10.0,
        }
    },
)


@celery_app.task(name="nomadgrid.notifications.cycle")  # type: ignore[untyped-decorator]
def notification_cycle() -> tuple[int, int]:
    return run_notification_cycle()
