"""Celery application factory for the compute worker.

Configured via environment variables with WATERSHEDIQ_ prefix.
Discovers tasks in the tasks/ package.
"""

import os

from celery import Celery

broker_url = os.environ.get("WATERSHEDIQ_CELERY_BROKER_URL", "redis://localhost:6379/1")
result_backend = os.environ.get("WATERSHEDIQ_CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

app = Celery(
    "watershediq_worker",
    broker=broker_url,
    backend=result_backend,
    include=["tasks.delineation"],
)

app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=50,
)
