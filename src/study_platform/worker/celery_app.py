"""Celery application factory."""

from __future__ import annotations

from celery import Celery

from study_platform.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "study_platform",
    broker=_settings.redis_url,
    backend=_settings.redis_url,
    include=["study_platform.worker.tasks"],
)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
)


def run() -> None:
    """Entry point for `study-worker`."""
    celery_app.worker_main(argv=["worker", "--loglevel=INFO"])
