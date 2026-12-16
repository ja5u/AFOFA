"""Run independent category pages concurrently with one browser per worker."""
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from filelock import Timeout

from ..infra.fetcher import PlaywrightFetcher
from .crawl_scheduler import CrawlScheduler


def run_workers(settings, watch=False, should_run=lambda: True):
    if settings.database_url:
        from .postgres_scheduler import PostgresCrawlScheduler
        scheduler = PostgresCrawlScheduler(settings, None)
    else:
        scheduler = CrawlScheduler(settings, None)
    try:
        scheduler.lock.acquire()
    except Timeout:
        return False

    def worker():
        with closing(PlaywrightFetcher(settings)) as fetcher:
            while should_run():
                if scheduler.step(fetcher, runner_lock_held=True):
                    continue
                fetcher.close()
                if not watch:
                    return
                for _ in range(max(1, settings.scheduler_poll_seconds * 2)):
                    if not should_run():
                        return
                    time.sleep(0.5)

    try:
        with ThreadPoolExecutor(max_workers=max(1, settings.category_concurrency)) as pool:
            futures = [pool.submit(worker) for _ in range(max(1, settings.category_concurrency))]
            for future in futures:
                future.result()
    finally:
        scheduler.lock.release()
    return True
