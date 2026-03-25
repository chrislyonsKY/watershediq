"""Celery client — connects to the same broker as the compute worker.

This is the API-side Celery instance used only for task submission and result polling.
It does NOT run a worker — the compute-worker container does that.
"""

from celery import Celery

from watershediq.db.config import settings

celery_app = Celery(
    "watershediq_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_broker_url.replace("/1", "/2"),
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
)
