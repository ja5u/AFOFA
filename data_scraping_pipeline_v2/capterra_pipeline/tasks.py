"""
Celery adapter - deliberately thin. All logic lives in Orchestrator.

    celery -A capterra_pipeline.tasks worker --pool=solo -l info

--pool=solo => one task at a time (polite, and Playwright-safe).
Retries use exponential backoff; after `max_retries` the item is marked FAILED in the
DB so the pipeline never stalls on one bad page.
"""
from __future__ import annotations

import functools
import logging
from pathlib import Path

from celery import Celery, signals

from .bootstrap import build_orchestrator
from .config import Settings
from .domain.errors import TransientFetchError
from .infra.fetcher import PlaywrightFetcher
from .services.parallel_runner import run_workers

log = logging.getLogger("pipeline")
settings = Settings.from_env()
worker_fetcher = PlaywrightFetcher(settings)

app = Celery("capterra_pipeline", broker=settings.broker_url, backend=settings.backend_url)
app.conf.update(
    task_acks_late=True,                 # a crashed worker's task is redelivered
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    result_expires=86_400,
    timezone="UTC",
    beat_schedule_filename=str(Path(__file__).resolve().parents[1] / "data" / "celerybeat-schedule"),
)

if settings.page_injection:
    interval = max(1, settings.scheduler_poll_seconds)
    app.conf.beat_schedule = {"catalog-page-scheduler": {
        "task": "pipeline.tick", "schedule": interval, "options": {"expires": interval}}}


class CeleryDispatcher:
    def enqueue_tick(self) -> None:
        tick.delay()

    def enqueue_listing(self, item_id: int) -> None:
        scrape_listing.delay(item_id)

    def enqueue_product(self, category_id: int, product_id: str) -> None:
        scrape_product.delay(category_id, product_id)


@functools.lru_cache(maxsize=1)
def orchestrator():
    return build_orchestrator(settings, CeleryDispatcher(), fetcher=worker_fetcher)


@signals.worker_process_shutdown.connect
@signals.worker_shutdown.connect
def _close_browser(**kwargs):
    worker_fetcher.close()


def _resilient(give_up):
    """Retry TransientFetchError with exponential backoff, then give up gracefully."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(self, *args):
            try:
                return fn(self, *args)
            except TransientFetchError as exc:
                if self.request.retries >= settings.max_retries:
                    give_up(*args, str(exc))
                    return
                delay = settings.retry_backoff_base * 2 ** self.request.retries
                log.warning("Retrying %s in %g seconds (retry %d/%d). %s",
                            self.name, delay, self.request.retries + 1, settings.max_retries, exc)
                raise self.retry(exc=exc, countdown=delay, max_retries=settings.max_retries)
            except Exception as exc:                            # permanent/unexpected: don't loop
                give_up(*args, f"{type(exc).__name__}: {exc}")
                raise
        return wrapper
    return deco


@app.task(name="pipeline.recover")
def recover():
    if settings.page_injection:
        tick.delay()
    else:
        orchestrator().recover()


@app.task(name="pipeline.tick")
def tick():
    if settings.page_injection:
        run_workers(settings, watch=False)
    else:
        orchestrator().tick()


@app.task(bind=True, name="pipeline.scrape_listing")
@_resilient(lambda item_id, reason: orchestrator().fail_listing(item_id, reason))
def scrape_listing(self, item_id: int):
    if settings.page_injection:
        return tick.delay().id
    orchestrator().run_listing(item_id)


@app.task(bind=True, name="pipeline.scrape_product", rate_limit=settings.product_rate)
@_resilient(lambda cat_id, pid, reason: orchestrator().fail_product(cat_id, pid, reason))
def scrape_product(self, category_id: int, product_id: str):
    if settings.page_injection:
        return tick.delay().id
    orchestrator().run_product(category_id, product_id)
