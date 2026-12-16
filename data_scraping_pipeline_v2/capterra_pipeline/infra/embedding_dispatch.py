"""Publish product embedding work to the AFOFA Django Celery worker."""

from __future__ import annotations

from functools import lru_cache

from celery import Celery

from ..config import Settings


@lru_cache(maxsize=1)
def _celery_app() -> Celery:
    settings = Settings.from_env()
    return Celery("capterra_embedding_dispatch", broker=settings.broker_url)


def enqueue_product_embeddings(product_ids: list[str]) -> int:
    settings = Settings.from_env()
    if not settings.embedding_tasks_enabled:
        return 0

    queued = 0
    for product_id in dict.fromkeys(product_ids):
        _celery_app().send_task(
            settings.embedding_task_name,
            args=[product_id],
            queue=settings.embedding_queue,
        )
        queued += 1
    return queued
