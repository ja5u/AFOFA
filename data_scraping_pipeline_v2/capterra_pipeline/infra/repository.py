"""
State repository: the single source of truth for pipeline progress.

All state transitions that must be atomic (create batch, complete item, fail item)
run inside one BEGIN IMMEDIATE transaction, so duplicate/concurrent task deliveries
can never double-advance a cursor or open two batches.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Iterable

from ..domain.models import (
    Batch, BatchItem, BatchStatus, Category, CategoryStatus, Completion, ItemStatus,
    Product, ProductCard, ProductStatus, Window,
)
from ..domain.urls import slug_from_url
from .db import Database


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _category(r) -> Category:
    return Category(r["id"], r["slug"], r["url"], r["position"], r["next_page"],
                    r["total_pages"], CategoryStatus(r["status"]), r["failures"])


def _item(r) -> BatchItem:
    return BatchItem(r["id"], r["batch_id"], r["category_id"], r["start_page"], r["end_page"],
                     ItemStatus(r["status"]), bool(r["reached_end"]))


def _product(r) -> Product:
    return Product(r["category_id"], r["product_id"], r["slug"], r["name"], r["url"],
                   r["listing_page"], r["listing_rating"], r["listing_review_count"],
                   r["recommend_pct"], r["shortlist"], r["description"],
                   ProductStatus(r["status"]), r["attempts"], r["file_path"], r["error"])


def _close_batch_if_finished(c, batch_id: int) -> bool:
    """Marks the batch DONE when every item is terminal. True only for the closing call."""
    left = c.execute(
        "SELECT COUNT(*) FROM batch_items WHERE batch_id=? AND status NOT IN ('DONE','FAILED')",
        (batch_id,)).fetchone()[0]
    if left:
        return False
    cur = c.execute(
        "UPDATE batches SET status='DONE', finished_at=? WHERE id=? AND status='RUNNING'",
        (_now(), batch_id))
    return cur.rowcount > 0


class SqliteStateRepository:
    def __init__(self, db: Database, category_failure_limit: int = 3):
        self._db = db
        self._failure_limit = category_failure_limit

    # ------------------------------------------------------------------ meta
    def set_meta(self, key: str, value) -> None:
        with self._db.tx() as c:
            c.execute("INSERT INTO meta(key,value) VALUES(?,?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    def get_meta(self, key: str, default=None):
        with self._db.tx() as c:
            r = c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    # ------------------------------------------------------------ categories
    def add_categories(self, urls: Iterable[str]) -> int:
        added = 0
        with self._db.tx() as c:
            pos = c.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM categories").fetchone()[0]
            for url in urls:
                url = url.strip()
                if not url:
                    continue
                cur = c.execute(
                    "INSERT OR IGNORE INTO categories(slug,url,position) VALUES(?,?,?)",
                    (slug_from_url(url), url, pos))
                if cur.rowcount:
                    pos += 1
                    added += 1
        return added

    def list_categories(self) -> list[Category]:
        with self._db.tx() as c:
            return [_category(r) for r in c.execute("SELECT * FROM categories ORDER BY position")]

    def get_category(self, category_id: int) -> Category:
        with self._db.tx() as c:
            return _category(c.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone())

    # --------------------------------------------------------------- batches
    def try_create_batch(self, plan_fn: Callable[[list[Category]], list[Window]]) -> Batch | None:
        """Atomically: if no batch is RUNNING, ask the planner and persist its answer."""
        with self._db.tx() as c:
            if c.execute("SELECT 1 FROM batches WHERE status='RUNNING' LIMIT 1").fetchone():
                return None
            cats = [_category(r) for r in c.execute("SELECT * FROM categories ORDER BY position")]
            windows = plan_fn(cats)
            if not windows:
                return None
            bid = c.execute("INSERT INTO batches(status,created_at) VALUES('RUNNING',?)",
                            (_now(),)).lastrowid
            items = []
            for w in windows:
                iid = c.execute(
                    "INSERT INTO batch_items(batch_id,category_id,start_page,end_page,status) "
                    "VALUES(?,?,?,?, 'PLANNED')", (bid, w.category_id, w.start_page, w.end_page)).lastrowid
                items.append(BatchItem(iid, bid, w.category_id, w.start_page, w.end_page,
                                       ItemStatus.PLANNED, False))
            return Batch(bid, BatchStatus.RUNNING, tuple(items))

    def get_item(self, item_id: int) -> BatchItem:
        with self._db.tx() as c:
            return _item(c.execute("SELECT * FROM batch_items WHERE id=?", (item_id,)).fetchone())

    def running_items(self) -> list[BatchItem]:
        """Unfinished items of the RUNNING batch (used to resume after a restart)."""
        with self._db.tx() as c:
            rows = c.execute(
                "SELECT i.* FROM batch_items i JOIN batches b ON b.id=i.batch_id "
                "WHERE b.status='RUNNING' AND i.status IN ('PLANNED','SCRAPING') ORDER BY i.id")
            return [_item(r) for r in rows]

    def item_for_page(self, category_id: int, page: int) -> BatchItem | None:
        with self._db.tx() as c:
            r = c.execute(
                "SELECT * FROM batch_items WHERE category_id=? AND start_page<=? AND end_page>=? "
                "ORDER BY id DESC LIMIT 1", (category_id, page, page)).fetchone()
        return _item(r) if r else None

    # --------------------------------------------------------------- listing
    def start_page_attempt(self, category_id, page, pass_id=None):
        with self._db.tx() as c:
            return c.execute("INSERT INTO page_attempts(category_id,page,started_at,status,pass_id) "
                             "VALUES(?,?,?,'STARTED',?)", (category_id, page, _now(), pass_id)).lastrowid

    def page_history(self, category_id=None, page=None, completed_only=False, pass_id=None):
        with self._db.tx() as c:
            return [dict(row) for row in c.execute("""
                SELECT a.*, c.slug FROM page_attempts a JOIN categories c ON c.id=a.category_id
                WHERE (? IS NULL OR a.category_id=?) AND (? IS NULL OR a.page=?)
                AND (?=0 OR a.status='DONE') AND (? IS NULL OR a.pass_id=?) ORDER BY a.id DESC
            """, (category_id, category_id, page, page, completed_only, pass_id, pass_id))]

    def saved_ids(self, category_id, pass_id=None):
        with self._db.tx() as c:
            if pass_id is not None:
                return {r[0] for r in c.execute("SELECT product_id FROM pass_products WHERE pass_id=?", (pass_id,))}
            return {r[0] for r in c.execute("SELECT product_id FROM products WHERE category_id=? "
                                            "AND status='DONE' AND file_path LIKE '%.json'", (category_id,))}

    def previous_page_ids(self, category_id, page, pass_id=None):
        with self._db.tx() as c:
            return {r[0] for r in c.execute("""SELECT product_id FROM page_attempt_products
                WHERE attempt_id=(SELECT id FROM page_attempts WHERE category_id=? AND page=?
                AND (? IS NULL OR pass_id=?) AND status='DONE' ORDER BY id DESC LIMIT 1)""",
                (category_id, page - 1, pass_id, pass_id))}

    def finish_page_attempt(self, attempt, category_id, page, cards, paths, total, reached_end, error=None,
                            sampled=False, pass_id=None, records=None, error_type=None, http_status=None):
        # Only publish a completed page after every requested JSON file has been written.
        now = _now()
        with self._db.tx() as c:
            if pass_id is not None:
                c.executemany("INSERT OR IGNORE INTO pass_products VALUES(?,?)", [(pass_id, pid) for pid in paths])
            c.executemany("INSERT INTO page_attempt_products VALUES(?,?)",
                          [(attempt, card.product_id) for card in cards])
            for card in cards:
                if card.product_id not in paths:
                    continue
                c.execute("""INSERT INTO products(category_id,product_id,slug,name,url,listing_page,
                          listing_rating,listing_review_count,recommend_pct,shortlist,description,status,attempts,file_path)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,'DONE',1,?)
                          ON CONFLICT(category_id,product_id) DO UPDATE SET status='DONE', error=NULL,
                          slug=excluded.slug,name=excluded.name,url=excluded.url,listing_page=excluded.listing_page,
                          listing_rating=excluded.listing_rating,listing_review_count=excluded.listing_review_count,
                          recommend_pct=excluded.recommend_pct,shortlist=excluded.shortlist,description=excluded.description,
                          attempts=products.attempts+1,file_path=excluded.file_path""",
                          (category_id, card.product_id, card.slug, card.name, card.url, page, card.rating,
                           card.review_count, card.recommend_pct, card.shortlist, card.description, paths[card.product_id]))
            if not error and not sampled:
                c.execute("INSERT OR REPLACE INTO listing_pages VALUES(?,?,?,?)", (category_id, page, len(cards), now))
            status = "FAILED" if error else ("SAMPLED" if sampled else "DONE")
            c.execute("UPDATE page_attempts SET finished_at=?,status=?,discovered=?,saved=?,total_pages=?,"
                      "reached_end=?,error=? WHERE id=?", (now, status, len(cards), len(paths),
                                                          total, int(reached_end), error, attempt))

    def listing_page_done(self, category_id: int, page: int) -> bool:
        with self._db.tx() as c:
            return c.execute("SELECT 1 FROM listing_pages WHERE category_id=? AND page=?",
                             (category_id, page)).fetchone() is not None

    def save_listing_page(self, category_id: int, page: int, cards: list[ProductCard]) -> int:
        """Upserts products found on a page. Returns how many were NEW."""
        new = 0
        with self._db.tx() as c:
            for k in cards:
                cur = c.execute(
                    "INSERT OR IGNORE INTO products(category_id,product_id,slug,name,url,listing_page,"
                    "listing_rating,listing_review_count,recommend_pct,shortlist,description) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (category_id, k.product_id, k.slug, k.name, k.url, k.listing_page, k.rating,
                     k.review_count, k.recommend_pct, k.shortlist, k.description))
                new += cur.rowcount
            c.execute("INSERT OR REPLACE INTO listing_pages VALUES(?,?,?,?)",
                      (category_id, page, len(cards), _now()))
        return new

    def mark_item_listed(self, item_id: int, effective_end: int, reached_end: bool,
                         total_pages: int | None) -> None:
        with self._db.tx() as c:
            it = c.execute("SELECT * FROM batch_items WHERE id=?", (item_id,)).fetchone()
            c.execute("UPDATE batch_items SET status='SCRAPING', end_page=?, reached_end=? WHERE id=? AND status='PLANNED'",
                      (effective_end, int(reached_end), item_id))
            if total_pages:
                c.execute("UPDATE categories SET total_pages=? WHERE id=?", (total_pages, it["category_id"]))

    # -------------------------------------------------------------- products
    def pending_products(self, category_id: int, start_page: int, end_page: int) -> list[Product]:
        with self._db.tx() as c:
            rows = c.execute(
                "SELECT * FROM products WHERE category_id=? AND listing_page BETWEEN ? AND ? "
                "AND status='PENDING' ORDER BY listing_page, rowid", (category_id, start_page, end_page))
            return [_product(r) for r in rows]

    def get_product(self, category_id: int, product_id: str) -> Product | None:
        with self._db.tx() as c:
            r = c.execute("SELECT * FROM products WHERE category_id=? AND product_id=?",
                          (category_id, product_id)).fetchone()
        return _product(r) if r else None

    def mark_product_done(self, category_id: int, product_id: str, file_path: str) -> None:
        with self._db.tx() as c:
            c.execute("UPDATE products SET status='DONE', file_path=?, error=NULL, attempts=attempts+1 "
                      "WHERE category_id=? AND product_id=?", (file_path, category_id, product_id))

    def mark_product_failed(self, category_id: int, product_id: str, error: str) -> None:
        with self._db.tx() as c:
            c.execute("UPDATE products SET status='FAILED', error=?, attempts=attempts+1 "
                      "WHERE category_id=? AND product_id=?", (error[:500], category_id, product_id))

    # ------------------------------------------------- state transitions
    def complete_item_if_ready(self, item_id: int) -> Completion:
        """Item is DONE once listing finished and no product of its window is PENDING.
        Advances the category cursor in the same transaction."""
        with self._db.tx() as c:
            it = c.execute("SELECT * FROM batch_items WHERE id=?", (item_id,)).fetchone()
            if it["status"] != ItemStatus.SCRAPING.value:
                return Completion(False, False)
            pending = c.execute(
                "SELECT COUNT(*) FROM products WHERE category_id=? AND listing_page BETWEEN ? AND ? "
                "AND status='PENDING'", (it["category_id"], it["start_page"], it["end_page"])).fetchone()[0]
            if pending:
                return Completion(False, False)

            c.execute("UPDATE batch_items SET status='DONE' WHERE id=?", (item_id,))
            cat = c.execute("SELECT * FROM categories WHERE id=?", (it["category_id"],)).fetchone()
            next_page = it["end_page"] + 1
            exhausted = bool(it["reached_end"]) or (cat["total_pages"] and next_page > cat["total_pages"])
            c.execute("UPDATE categories SET next_page=?, failures=0, status=? WHERE id=?",
                      (next_page, "EXHAUSTED" if exhausted else "ACTIVE", cat["id"]))
            return Completion(True, _close_batch_if_finished(c, it["batch_id"]))

    def fail_item(self, item_id: int, reason: str) -> Completion:
        """Listing could not be fetched/parsed. Cursor is NOT advanced; the category is
        quarantined after `category_failure_limit` consecutive failures."""
        with self._db.tx() as c:
            it = c.execute("SELECT * FROM batch_items WHERE id=?", (item_id,)).fetchone()
            if it["status"] in (ItemStatus.DONE.value, ItemStatus.FAILED.value):
                return Completion(False, False)
            c.execute("UPDATE batch_items SET status='FAILED' WHERE id=?", (item_id,))
            c.execute("UPDATE categories SET failures=failures+1 WHERE id=?", (it["category_id"],))
            c.execute("UPDATE categories SET status='FAILED' WHERE id=? AND failures>=?",
                      (it["category_id"], self._failure_limit))
            return Completion(True, _close_batch_if_finished(c, it["batch_id"]))

    # ------------------------------------------------------------ reporting
    def schedule_status(self):
        with self._db.tx() as c:
            return [dict(row) for row in c.execute("""SELECT c.slug,p.id,p.kind,p.status,p.total_pages,
                (SELECT MAX(fetched_at) FROM listing_pages WHERE category_id=c.id) AS last_page_scrape,
                COUNT(CASE WHEN j.status='DONE' THEN 1 END) AS done,
                MIN(CASE WHEN j.status='PENDING' THEN j.page END) AS next_page,
                GROUP_CONCAT(CASE WHEN j.status IN ('RETRY','FAILED') THEN j.page END) AS gaps
                FROM categories c LEFT JOIN crawl_passes p ON p.id=(SELECT MAX(id) FROM crawl_passes
                    WHERE category_id=c.id) LEFT JOIN crawl_pages j ON j.pass_id=p.id
                GROUP BY c.id ORDER BY c.position""")]

    def progress(self) -> list[dict]:
        with self._db.tx() as c:
            rows = c.execute("""
                SELECT c.position, c.slug, c.status, c.next_page, c.total_pages, c.failures,
                  (SELECT MAX(fetched_at) FROM listing_pages WHERE category_id=c.id) AS last_page_scrape,
                  COALESCE(SUM(p.status='DONE'),0)    AS done,
                  COALESCE(SUM(p.status='PENDING'),0) AS pending,
                  COALESCE(SUM(p.status='FAILED'),0)  AS failed
                FROM categories c LEFT JOIN products p ON p.category_id=c.id
                GROUP BY c.id ORDER BY c.position""").fetchall()
        return [dict(r) for r in rows]

    def batch_history(self) -> list[dict]:
        with self._db.tx() as c:
            rows = c.execute("""
                SELECT b.id AS batch, b.status, c.slug, i.start_page, i.end_page, i.status AS item_status
                FROM batches b JOIN batch_items i ON i.batch_id=b.id
                JOIN categories c ON c.id=i.category_id ORDER BY b.id, c.position""").fetchall()
        return [dict(r) for r in rows]

    def products_of(self, category_id: int) -> list[Product]:
        with self._db.tx() as c:
            return [_product(r) for r in c.execute(
                "SELECT * FROM products WHERE category_id=? ORDER BY listing_page, rowid", (category_id,))]
