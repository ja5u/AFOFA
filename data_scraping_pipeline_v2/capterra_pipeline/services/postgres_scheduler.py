"""Page-sweep scheduler backed by PostgreSQL row locks and attempt history."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

from filelock import FileLock, Timeout

from ..domain.errors import BlockedError
from ..domain.models import ProductCard
from ..infra.postgres_db import PostgresDatabase
from ..infra.postgres_repository import PostgresStateRepository
from ..infra.redis_page_stager import RedisPageStager
from .category_page import collect_page

log = logging.getLogger("pipeline")


class PostgresCrawlScheduler:
    def __init__(self, settings, fetcher, clock=None, stager=None):
        if not settings.database_url:
            raise ValueError("DATABASE_URL is required for the PostgreSQL scheduler")
        self.settings = settings
        self.fetcher = fetcher
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.db = PostgresDatabase(settings.database_url)
        self.db.init_schema()
        self.repo = PostgresStateRepository(self.db, settings.category_failure_limit)
        self.stager = stager or RedisPageStager(settings.staging_url)
        self.store = None
        self.lock = FileLock(settings.db_path + ".scheduler.lock", timeout=0)
        self._recovery_lock = threading.Lock()
        self._recovered = False

    def recover_interrupted(self):
        with self._recovery_lock:
            if self._recovered:
                return
            self.repo.recover_interrupted(self.clock())
            self._recovered = True

    def _retry_at(self, error, tries):
        if isinstance(error, BlockedError):
            delay = max(1, self.settings.site_cooldown_seconds)
        elif tries < self.settings.max_retries:
            delay = self.settings.retry_backoff_base * 2 ** min(tries, 12)
        else:
            return None
        return self.clock() + timedelta(seconds=delay)

    def _replay_staged(self, staged):
        payload = staged.payload
        cards = [ProductCard(**card) for card in payload["cards"]]
        paths = {pid: None for pid in payload["valid_product_ids"]}
        retry_at = datetime.fromisoformat(payload["retry_at"]) if payload.get("retry_at") else None
        try:
            self.repo.finish_page_attempt(
                payload["attempt_id"], payload["category_id"], payload["page"], cards, paths,
                payload.get("total"), payload["reached_end"], payload.get("error"),
                sampled=payload.get("sampled", False), pass_id=None,
                records=payload.get("records", {}), error_type=payload.get("error_type"),
                http_status=payload.get("http_status"), retry_at=retry_at)
            self.stager.acknowledge(staged)
        except Exception:
            self.stager.release(staged)
            raise

    @staticmethod
    def _error_kind(error):
        if isinstance(error, BlockedError):
            return "BLOCKED"
        message = str(error).lower()
        if "timeout" in type(error).__name__.lower() or "timeout" in message:
            return "TIMEOUT"
        if "parse" in type(error).__name__.lower() or "incomplete" in message:
            return "PARSE_ERROR"
        if "http 4" in message or "http 5" in message:
            return "PAGE_LOAD"
        return "UNKNOWN"

    def step(self, fetcher=None, runner_lock_held=False):
        if not runner_lock_held:
            try:
                self.lock.acquire()
            except Timeout:
                return False
        try:
            self.recover_interrupted()
            now = self.clock()
            staged = self.stager.claim_pending()
            if staged is not None:
                try:
                    self._replay_staged(staged)
                except Exception as exc:
                    log.warning("Could not commit staged page %s: %s",
                                staged.payload.get("attempt_id"), exc)
                    return False
                return True
            job = self.repo.claim_page(now, self.settings.max_retries)
            if job is None:
                self.repo.refresh_progress(self.settings.max_retries, now)
                return False

            active_fetcher = fetcher or self.fetcher
            error = None
            try:
                collect_page(self.repo, self.store, self.repo.get_category(job["category_id"]),
                             job["page"], active_fetcher.scrape_listing_products,
                             known_total=job["total_pages"], attempt_id=job["attempt_id"],
                             stager=self.stager,
                             retry_at_for_error=lambda exc: self._retry_at(exc, job["tries"]))
            except Exception as exc:
                error = exc
                log.warning("Category %s page %s (%s): %s", job["category_id"], job["page"],
                            type(exc).__name__, exc)

            if error:
                try:
                    history = self.repo.page_history(job["category_id"], job["page"])
                    attempt_row = next((row for row in history if row["id"] == job["attempt_id"]), None)
                    # If staging or the DB commit failed, close the attempt without
                    # product rows. A staged copy remains in Redis and is replayed
                    # before any new page is claimed on the next scheduler tick.
                    if attempt_row and attempt_row["status"] in ("RUNNING", "STARTED"):
                        self.repo.finish_page_attempt(
                            job["attempt_id"], job["category_id"], job["page"], [], {}, None, False,
                            f"Page data was not confirmed in PostgreSQL: {type(error).__name__}: {error}",
                            error_type="STAGE_COMMIT_ERROR",
                            retry_at=self._retry_at(error, job["tries"]))
                except Exception as checkpoint_error:
                    log.warning("Could not checkpoint failed page %s: %s",
                                job["attempt_id"], checkpoint_error)
                self.repo.refresh_progress(self.settings.max_retries, self.clock())
            return True
        finally:
            if not runner_lock_held:
                self.lock.release()
