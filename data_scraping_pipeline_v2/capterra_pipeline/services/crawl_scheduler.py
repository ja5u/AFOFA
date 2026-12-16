"""Schedule one category page at a time. All times are UTC."""
import logging
import threading
from datetime import datetime, timedelta, timezone

from filelock import FileLock, Timeout

from ..domain.errors import BlockedError
from ..infra.db import Database
from ..infra.repository import SqliteStateRepository
from ..infra.storage import MarkdownStore
from .category_page import collect_page

log = logging.getLogger("pipeline")


def stamp(when):
    return when.isoformat(timespec="seconds")


class CrawlScheduler:
    def __init__(self, settings, fetcher, clock=None):
        self.settings = settings
        self.fetcher = fetcher
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.db = Database(settings.db_path)
        self.db.init_schema()
        self.repo = SqliteStateRepository(self.db)
        self.store = MarkdownStore(settings.output_dir)
        # Held by the process-level runner, allowing its worker threads to claim
        # distinct pages while excluding a second scraper process.
        self.lock = FileLock(settings.db_path + ".scheduler.lock", timeout=0)
        self._recovery_lock = threading.Lock()
        self._recovered = False

    def recover_interrupted(self):
        with self._recovery_lock:
            if self._recovered:
                return
            now = self.clock()
            with self.db.tx() as c:
                c.execute("UPDATE crawl_pages SET status='PENDING' WHERE status='RUNNING'")
                c.execute("""UPDATE page_attempts SET status='INTERRUPTED',finished_at=?
                             WHERE pass_id IS NOT NULL AND status='STARTED'""", (stamp(now),))
            self._recovered = True


    def _open_pass(self, c, category, kind, now):
        pid = c.execute("INSERT INTO crawl_passes(category_id,kind,started_at) VALUES(?,?,?)",
                        (category, kind, stamp(now))).lastrowid
        c.execute("INSERT INTO crawl_pages(pass_id,page) VALUES(?,1)", (pid,))
        if kind == "INITIAL":
            # Adopt completed JSON pages from the previous scheduler. Limited samples
            # and older Markdown-only outputs do not prove full JSON coverage.
            history = c.execute("""SELECT * FROM page_attempts WHERE category_id=? AND pass_id IS NULL
                AND status='DONE' ORDER BY id""", (category,)).fetchall()
            for row in history:
                c.execute("UPDATE page_attempts SET pass_id=? WHERE id=?", (pid, row["id"]))
                c.execute("INSERT OR REPLACE INTO crawl_pages(pass_id,page,status) VALUES(?,?,'DONE')",
                          (pid, row["page"]))
                c.execute("""INSERT OR IGNORE INTO pass_products SELECT ?,m.product_id
                    FROM page_attempt_products m JOIN products p ON p.category_id=? AND p.product_id=m.product_id
                    WHERE m.attempt_id=? AND p.status='DONE' AND p.file_path LIKE '%.json'""",
                          (pid, category, row["id"]))
            if history:
                total = next((r["total_pages"] or r["page"] for r in reversed(history)
                              if r["total_pages"] or r["reached_end"]), None)
                last = total or max(r["page"] for r in history) + 1
                self._add_pages(c, pid, last)
                c.execute("UPDATE crawl_passes SET total_pages=? WHERE id=?", (total, pid))
                self._settle(c, pid, datetime.fromisoformat(history[-1]["finished_at"]))

    @staticmethod
    def _add_pages(c, pid, last):
        c.executemany("INSERT OR IGNORE INTO crawl_pages(pass_id,page) VALUES(?,?)",
                      ((pid, page) for page in range(1, last + 1)))

    def _claim(self, now):
        with self.db.tx() as c:
            if c.execute("SELECT 1 FROM meta WHERE key='scraping_enabled' AND value='off'").fetchone():
                return None
            pause = c.execute("SELECT value FROM meta WHERE key='crawl_pause_until'").fetchone()
            if pause and pause[0] > stamp(now):
                return None
            for row in c.execute("""SELECT id FROM categories c WHERE NOT EXISTS
                    (SELECT 1 FROM crawl_passes p WHERE p.category_id=c.id) ORDER BY position""").fetchall():
                self._open_pass(c, row[0], "INITIAL", now)
            job = c.execute("""SELECT j.*, p.category_id, p.kind,p.total_pages FROM crawl_pages j
                JOIN crawl_passes p ON p.id=j.pass_id WHERE p.status='ACTIVE' AND p.kind='INITIAL' AND
                (j.status='PENDING' OR (j.status='RETRY' AND j.retry_at<=? AND NOT EXISTS
                  (SELECT 1 FROM crawl_pages q WHERE q.pass_id=j.pass_id AND q.status='PENDING'))) AND
                NOT EXISTS (SELECT 1 FROM crawl_pages earlier JOIN crawl_passes ep ON ep.id=earlier.pass_id
                  WHERE ep.status='ACTIVE' AND earlier.page<j.page
                    AND earlier.status IN ('PENDING','RUNNING'))
                ORDER BY (j.status='RETRY') ASC, j.page, p.category_id LIMIT 1""",
                            (stamp(now),)).fetchone()
            if job:
                c.execute("UPDATE crawl_pages SET status='RUNNING' WHERE pass_id=? AND page=?",
                          (job["pass_id"], job["page"]))
            return job

    @staticmethod
    def _settle(c, pid, now):
        statuses = {r[0] for r in c.execute("SELECT DISTINCT status FROM crawl_pages WHERE pass_id=?", (pid,))}
        if statuses & {"PENDING", "RETRY", "RUNNING"}:
            return
        status = "PARTIAL" if "FAILED" in statuses else "DONE"
        c.execute("UPDATE crawl_passes SET status=?,finished_at=? WHERE id=?",
                  (status, stamp(now), pid))

    def _finish(self, job, total, end, error, now):
        pid, page = job["pass_id"], job["page"]
        with self.db.tx() as c:
            known = c.execute("SELECT total_pages FROM crawl_passes WHERE id=?", (pid,)).fetchone()[0]
            # Freeze a confirmed count for this pass. Re-discover it on the next pass.
            if known is None:
                if total is None and error:
                    row = c.execute("SELECT total_pages FROM page_attempts WHERE pass_id=? AND page=? "
                                    "ORDER BY id DESC LIMIT 1", (pid, page)).fetchone()
                    total = row[0] if row else None
                known = total or (page if end else None)
                if known is not None:
                    self._add_pages(c, pid, known)
                    c.execute("UPDATE crawl_passes SET total_pages=? WHERE id=?", (known, pid))
            tries = job["tries"] + 1
            retry = None
            status = "DONE"
            if error:
                status = "RETRY" if tries <= self.settings.max_retries else "FAILED"
                delay = self.settings.retry_backoff_base * 2 ** min(tries-1, 12)
                if isinstance(error, BlockedError):
                    status = "RETRY"
                    tries = job["tries"]  # Site-wide cooldowns do not exhaust a page's retry budget.
                    delay = max(1, self.settings.site_cooldown_seconds)
                    c.execute("INSERT OR REPLACE INTO meta VALUES('crawl_pause_until',?)",
                              (stamp(now + timedelta(seconds=delay)),))
                if status == "RETRY":
                    retry = stamp(now + timedelta(seconds=delay))
            detail = f"{type(error).__name__}: {error}" if error else None
            c.execute("UPDATE crawl_pages SET status=?,tries=?,retry_at=?,error=? WHERE pass_id=? AND page=?",
                      (status, tries, retry, detail, pid, page))
            if known is None and not end:
                # With no advertised last page, allow one probe beyond an isolated
                # failure. Two consecutive unreadable pages must not create an infinite crawl.
                previous = c.execute("SELECT status FROM crawl_pages WHERE pass_id=? AND page=?",
                                     (pid, page-1)).fetchone()
                if not error or (previous and previous[0] == "DONE"):
                    c.execute("INSERT OR IGNORE INTO crawl_pages(pass_id,page) VALUES(?,?)", (pid, page+1))
            self._settle(c, pid, now)

    def step(self, fetcher=None, runner_lock_held=False):
        """Process one claimed page, optionally under a shared parallel-runner lock."""
        if not runner_lock_held:
            try:
                self.lock.acquire()
            except Timeout:
                return False
        try:
            self.recover_interrupted()
            job = self._claim(self.clock())
            if job is None:
                return False
            active_fetcher = fetcher or self.fetcher
            total, end, error = None, False, None
            try:
                total, end = collect_page(self.repo, self.store, self.repo.get_category(job["category_id"]),
                                          job["page"], active_fetcher.scrape_listing_products,
                                          pass_id=job["pass_id"], known_total=job["total_pages"])
            except Exception as exc:
                error = exc
                log.warning("Pass %s page %s (%s): %s", job["pass_id"], job["page"], type(exc).__name__, exc)
            self._finish(job, total, end, error, self.clock())
            return True
        finally:
            if not runner_lock_held:
                self.lock.release()

    def retry_partial(self, pid):
        with self.db.tx() as c:
            if not c.execute("SELECT 1 FROM crawl_passes WHERE id=? AND status='PARTIAL'", (pid,)).fetchone():
                raise ValueError(f"Pass {pid} is not partial")
            c.execute("UPDATE crawl_pages SET status='RETRY',retry_at=?,tries=0 WHERE pass_id=? AND status='FAILED'",
                      (stamp(self.clock()), pid))
            c.execute("UPDATE crawl_passes SET status='ACTIVE',finished_at=NULL WHERE id=?", (pid,))
