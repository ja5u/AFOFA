"""PostgreSQL state repository for category scraping and product records."""
from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Iterable

from ..domain.models import Category, CategoryStatus, Product, ProductStatus
from ..domain.urls import slug_from_url
from .embedding_dispatch import enqueue_product_embeddings
from .postgres_db import PostgresDatabase


def _now():
    return datetime.now(timezone.utc)


class PostgresStateRepository:
    """Implements the state contract used by category_page and the CLI."""

    def __init__(self, db: PostgresDatabase, category_failure_limit: int = 3):
        self._db = db
        self._failure_limit = category_failure_limit

    @staticmethod
    def _category(row) -> Category:
        states = {"NOT_STARTED": CategoryStatus.ACTIVE, "IN_PROGRESS": CategoryStatus.ACTIVE,
                  "PAUSED": CategoryStatus.ACTIVE, "COMPLETED": CategoryStatus.EXHAUSTED,
                  "PARTIAL": CategoryStatus.FAILED}
        return Category(row["category_id"], row["slug"], row["category_url"],
                        row["source_position"], row["next_page_to_scrape"], row["total_pages"],
                        states[row["status"]], 0)

    def set_meta(self, key: str, value) -> None:
        # Scraping enablement is represented per category in the five-table design.
        if key != "scraping_enabled":
            return
        with self._db.tx() as conn:
            if str(value).lower() == "off":
                conn.execute("UPDATE category_scrape_progress SET status='PAUSED',updated_at=NOW() "
                             "WHERE status <> 'COMPLETED'")
            else:
                # Imported catalogs may have categories without scraper checkpoints.
                conn.execute("""INSERT INTO category_scrape_progress(category_id)
                                SELECT category_id FROM categories WHERE is_active
                                ON CONFLICT (category_id) DO NOTHING""")
                conn.execute("UPDATE category_scrape_progress SET status='IN_PROGRESS',updated_at=NOW() "
                             "WHERE status='PAUSED'")

    def get_meta(self, key: str, default=None):
        if key != "crawl_pause_until":
            return default
        with self._db.tx() as conn:
            row = conn.execute("""SELECT MAX(a.retry_at) AS until FROM scrape_attempts a
                WHERE a.error_type='BLOCKED' AND a.status='FAILED' AND a.retry_at>NOW()
                  AND NOT EXISTS (SELECT 1 FROM scrape_attempts n WHERE n.category_id=a.category_id
                    AND n.page_number=a.page_number AND n.attempt_number>a.attempt_number)""").fetchone()
        return row["until"].isoformat(timespec="seconds") if row and row["until"] else default

    def add_categories(self, urls: Iterable[str]) -> int:
        added = 0
        with self._db.tx() as conn:
            pos = conn.execute("SELECT COALESCE(MAX(source_position),-1)+1 AS n FROM categories").fetchone()["n"]
            for url in urls:
                url = url.strip()
                if not url:
                    continue
                slug = slug_from_url(url)
                name = slug.replace("_", " ").title()
                row = conn.execute("""INSERT INTO categories(name,slug,category_url,source_position)
                    VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING category_id""",
                                   (name, slug, url, pos)).fetchone()
                if row:
                    conn.execute("INSERT INTO category_scrape_progress(category_id) VALUES(%s)",
                                 (row["category_id"],))
                    pos += 1
                    added += 1
        return added

    def list_categories(self) -> list[Category]:
        with self._db.tx() as conn:
            rows = conn.execute("""SELECT c.category_id,c.slug,c.category_url,c.source_position,
                p.next_page_to_scrape,p.total_pages,p.status FROM categories c
                JOIN category_scrape_progress p USING(category_id) ORDER BY c.source_position""").fetchall()
        return [self._category(row) for row in rows]

    def get_category(self, category_id: int) -> Category:
        with self._db.tx() as conn:
            row = conn.execute("""SELECT c.category_id,c.slug,c.category_url,c.source_position,
                p.next_page_to_scrape,p.total_pages,p.status FROM categories c
                JOIN category_scrape_progress p USING(category_id) WHERE c.category_id=%s""",
                               (category_id,)).fetchone()
        if row is None:
            raise KeyError(f"Unknown category_id {category_id}")
        return self._category(row)

    def start_page_attempt(self, category_id, page, pass_id=None, attempt_id=None):
        if attempt_id is not None:
            return attempt_id
        with self._db.tx() as conn:
            number = conn.execute("SELECT COALESCE(MAX(attempt_number),0)+1 AS n FROM scrape_attempts "
                                  "WHERE category_id=%s AND page_number=%s", (category_id, page)).fetchone()["n"]
            row = conn.execute("""INSERT INTO scrape_attempts(category_id,page_number,attempt_number,status,started_at)
                VALUES(%s,%s,%s,'RUNNING',NOW()) RETURNING attempt_id""",
                               (category_id, page, number)).fetchone()
        return row["attempt_id"]

    def page_history(self, category_id=None, page=None, completed_only=False, pass_id=None):
        clauses, args = [], []
        if category_id is not None:
            clauses.append("a.category_id=%s"); args.append(category_id)
        if page is not None:
            clauses.append("a.page_number=%s"); args.append(page)
        if completed_only:
            clauses.append("a.status='SUCCEEDED'")
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._db.tx() as conn:
            rows = conn.execute(f"""SELECT a.attempt_id AS id,a.category_id,a.page_number AS page,
                CASE a.status WHEN 'SUCCEEDED' THEN 'DONE' WHEN 'SAMPLED' THEN 'SAMPLED'
                  WHEN 'RUNNING' THEN 'STARTED' ELSE a.status END AS status,
                a.started_at,a.finished_at,a.products_found AS discovered,a.products_saved AS saved,
                p.total_pages,a.reached_end,a.error_message AS error,a.retry_at,a.attempt_number,
                a.http_status,a.error_type,c.slug,NULL::BIGINT AS pass_id
                FROM scrape_attempts a JOIN categories c USING(category_id)
                JOIN category_scrape_progress p USING(category_id){where}
                ORDER BY a.attempt_id DESC""", args).fetchall()
        return [dict(row) for row in rows]

    def saved_ids(self, category_id, pass_id=None):
        with self._db.tx() as conn:
            rows = conn.execute("SELECT product_id FROM product_categories WHERE category_id=%s",
                                (category_id,)).fetchall()
        return {row["product_id"] for row in rows}

    def previous_page_ids(self, category_id, page, pass_id=None):
        with self._db.tx() as conn:
            row = conn.execute("""SELECT product_ids FROM scrape_attempts WHERE category_id=%s
                AND page_number=%s AND status='SUCCEEDED' ORDER BY attempt_number DESC LIMIT 1""",
                               (category_id, page - 1)).fetchone()
        return set(row["product_ids"] or []) if row else set()

    @staticmethod
    def _product(row, category_id):
        return Product(category_id, row["product_id"], row["slug"], row["name"], row["product_url"],
                       1, "", "", "", "", "", ProductStatus.DONE, 1, None, None)

    def get_product(self, category_id: int, product_id: str) -> Product | None:
        with self._db.tx() as conn:
            row = conn.execute("""SELECT p.* FROM products p JOIN product_categories pc USING(product_id)
                WHERE pc.category_id=%s AND p.product_id=%s""", (category_id, product_id)).fetchone()
        return self._product(row, category_id) if row else None

    def _upsert_records(self, conn, category_id, cards, paths, records):
        from psycopg.types.json import Jsonb
        product_rows = []
        category_rows = []
        for card in cards:
            record = records.get(card.product_id)
            if record is None or card.product_id not in paths:
                continue
            product_rows.append((card.product_id, card.name, card.slug, card.url, Jsonb(record)))
            category_rows.append((card.product_id, category_id))
        if product_rows:
            with conn.cursor() as cursor:
                cursor.executemany("""INSERT INTO products(product_id,name,slug,product_url,product_details,scraped_at)
                    VALUES(%s,%s,%s,%s,%s,NOW()) ON CONFLICT(product_id) DO UPDATE SET
                    name=EXCLUDED.name,slug=EXCLUDED.slug,product_url=EXCLUDED.product_url,
                    product_details=EXCLUDED.product_details,scraped_at=NOW()""", product_rows)
                cursor.executemany("""INSERT INTO product_categories(product_id,category_id) VALUES(%s,%s)
                    ON CONFLICT DO NOTHING""", category_rows)
        return len(product_rows)

    def finish_page_attempt(self, attempt, category_id, page, cards, paths, total, reached_end,
                            error=None, sampled=False, pass_id=None, records=None,
                            error_type=None, http_status=None, retry_at=None):
        from psycopg.types.json import Jsonb
        if isinstance(records, list):
            records = {record.get("identity", {}).get("product_id"): record
                       for record in records if isinstance(record, dict)
                       and record.get("identity", {}).get("product_id")}
        else:
            records = records or {}
        ids = [card.product_id for card in cards]
        product_ids_to_embed = list(dict.fromkeys(
            card.product_id for card in cards
            if card.product_id in paths and records.get(card.product_id) is not None
        ))
        with self._db.tx() as conn:
            saved = self._upsert_records(conn, category_id, cards, paths, records)
            status = "FAILED" if error else ("SAMPLED" if sampled else "SUCCEEDED")
            conn.execute("""UPDATE scrape_attempts SET status=%s,error_type=%s,error_message=%s,
                http_status=%s,products_found=%s,products_saved=%s,product_ids=%s,reached_end=%s,retry_at=%s,
                finished_at=NOW() WHERE attempt_id=%s""",
                         (status, error_type, error, http_status, len(cards), saved, Jsonb(ids),
                          bool(reached_end), retry_at, attempt))
            old = conn.execute("SELECT status,total_pages,next_page_to_scrape FROM category_scrape_progress "
                               "WHERE category_id=%s FOR UPDATE", (category_id,)).fetchone()
            if old is None:
                return
            total_pages = total if total is not None else old["total_pages"]
            if total_pages is None and reached_end:
                total_pages = page if cards else max(1, page - 1)
            completed = conn.execute("""SELECT COUNT(DISTINCT page_number) AS n FROM scrape_attempts
                WHERE category_id=%s AND status='SUCCEEDED'""", (category_id,)).fetchone()["n"]
            next_page = old["next_page_to_scrape"]
            if next_page == page:
                prev_ok = page == 1 or conn.execute("""SELECT EXISTS(SELECT 1 FROM scrape_attempts
                    WHERE category_id=%s AND page_number=%s AND status='SUCCEEDED') AS ok""",
                    (category_id, page - 1)).fetchone()["ok"]
                if error_type == "BLOCKED" or not error or total_pages is not None or prev_ok:
                    next_page += 1
            if total_pages is not None and next_page > total_pages:
                next_page = total_pages + 1
            state = ("PAUSED" if old["status"] == "PAUSED" else
                     "COMPLETED" if total_pages is not None and completed >= total_pages else "IN_PROGRESS")
            conn.execute("""UPDATE category_scrape_progress SET total_pages=%s,pages_completed=%s,
                next_page_to_scrape=%s,status=%s,updated_at=NOW() WHERE category_id=%s""",
                         (total_pages, completed, next_page, state, category_id))

        # The product JSON is committed before the separate embedding worker reads it.
        if saved and product_ids_to_embed:
            try:
                enqueue_product_embeddings(product_ids_to_embed)
            except Exception:
                logging.getLogger("pipeline").exception(
                    "Could not queue embeddings for products saved on category %s page %s",
                    category_id,
                    page,
                )

    def schedule_retry(self, attempt_id: int, retry_at):
        with self._db.tx() as conn:
            conn.execute("UPDATE scrape_attempts SET retry_at=%s WHERE attempt_id=%s", (retry_at, attempt_id))

    def claim_page(self, now, max_retries: int):
        with self._db.tx() as conn:
            # Serialize only the short claim transaction. Browser scraping stays
            # parallel, while the unique running-attempt constraint cannot race
            # two workers into claiming the same category at once.
            conn.execute("""SELECT pg_advisory_xact_lock(
                hashtext(current_database()), hashtext('capterra_page_claim'))""")
            if conn.execute("""SELECT 1 FROM scrape_attempts a WHERE a.error_type='BLOCKED'
                AND a.status='FAILED' AND a.retry_at>%s AND NOT EXISTS(SELECT 1 FROM scrape_attempts n
                WHERE n.category_id=a.category_id AND n.page_number=a.page_number
                  AND n.attempt_number>a.attempt_number) LIMIT 1""", (now,)).fetchone():
                return None
            row = conn.execute("""SELECT c.category_id,c.slug,c.category_url,p.total_pages,
                p.next_page_to_scrape AS page,c.source_position FROM categories c
                JOIN category_scrape_progress p USING(category_id)
                WHERE c.is_active AND p.status IN ('NOT_STARTED','IN_PROGRESS','PARTIAL')
                  AND (p.total_pages IS NULL OR p.next_page_to_scrape<=p.total_pages)
                  AND NOT EXISTS(SELECT 1 FROM categories earlier_c
                    JOIN category_scrape_progress earlier_p USING(category_id)
                    WHERE earlier_c.is_active
                      AND earlier_p.status IN ('NOT_STARTED','IN_PROGRESS','PARTIAL')
                      AND earlier_p.next_page_to_scrape<p.next_page_to_scrape
                      AND (earlier_p.total_pages IS NULL OR
                           earlier_p.next_page_to_scrape<=earlier_p.total_pages))
                  AND NOT EXISTS(SELECT 1 FROM scrape_attempts a WHERE a.category_id=c.category_id
                    AND a.page_number=p.next_page_to_scrape)
                  AND NOT EXISTS(SELECT 1 FROM scrape_attempts r WHERE r.category_id=c.category_id
                    AND r.status='RUNNING')
                ORDER BY p.next_page_to_scrape,c.source_position LIMIT 1
                FOR UPDATE OF p SKIP LOCKED""").fetchone()
            is_retry = False
            if row is None:
                row = conn.execute("""SELECT c.category_id,c.slug,c.category_url,p.total_pages,
                    a.page_number AS page,c.source_position,a.attempt_number AS prior_attempt
                    FROM scrape_attempts a JOIN categories c USING(category_id)
                    JOIN category_scrape_progress p USING(category_id)
                    WHERE a.status IN ('FAILED','INTERRUPTED') AND a.retry_at<=%s
                      AND p.status IN ('NOT_STARTED','IN_PROGRESS','PARTIAL') AND c.is_active
                      AND NOT EXISTS(SELECT 1 FROM scrape_attempts n WHERE n.category_id=a.category_id
                        AND n.page_number=a.page_number AND n.attempt_number>a.attempt_number)
                      AND (SELECT COUNT(*) FROM scrape_attempts f WHERE f.category_id=a.category_id
                        AND f.page_number=a.page_number AND f.status IN ('FAILED','INTERRUPTED')
                        AND COALESCE(f.error_type,'')<>'BLOCKED')<=%s
                      AND NOT EXISTS(SELECT 1 FROM scrape_attempts r WHERE r.category_id=c.category_id
                        AND r.status='RUNNING')
                    ORDER BY a.page_number,c.source_position LIMIT 1
                    FOR UPDATE OF p SKIP LOCKED""", (now, max_retries)).fetchone()
                is_retry = row is not None
            if row is None:
                self._refresh_category_statuses(conn, max_retries, now)
                return None
            number = conn.execute("SELECT COALESCE(MAX(attempt_number),0)+1 AS n FROM scrape_attempts "
                                  "WHERE category_id=%s AND page_number=%s",
                                  (row["category_id"], row["page"])).fetchone()["n"]
            attempt = conn.execute("""INSERT INTO scrape_attempts(category_id,page_number,attempt_number,status,started_at)
                VALUES(%s,%s,%s,'RUNNING',%s) RETURNING attempt_id""",
                (row["category_id"], row["page"], number, now)).fetchone()["attempt_id"]
            conn.execute("UPDATE category_scrape_progress SET status='IN_PROGRESS',updated_at=%s "
                         "WHERE category_id=%s AND status<>'PAUSED'", (now, row["category_id"]))
            return {"attempt_id": attempt, "category_id": row["category_id"], "page": row["page"],
                    "total_pages": row["total_pages"], "tries": number - 1, "is_retry": is_retry}

    def recover_interrupted(self, now):
        with self._db.tx() as conn:
            conn.execute("""UPDATE scrape_attempts SET status='INTERRUPTED',finished_at=%s,retry_at=%s,
                error_type=COALESCE(error_type,'INTERRUPTED'),
                error_message=COALESCE(error_message,'Worker stopped during page attempt')
                WHERE status='RUNNING'""", (now, now))
            conn.execute("UPDATE category_scrape_progress SET status='IN_PROGRESS',updated_at=%s "
                         "WHERE status NOT IN ('PAUSED','COMPLETED')", (now,))

    def refresh_progress(self, max_retries: int, now):
        with self._db.tx() as conn:
            self._refresh_category_statuses(conn, max_retries, now)

    @staticmethod
    def _refresh_category_statuses(conn, max_retries, now):
        rows = conn.execute("""SELECT c.category_id,p.status,p.total_pages,p.next_page_to_scrape,
            p.pages_completed FROM categories c JOIN category_scrape_progress p USING(category_id)
            WHERE p.status<>'PAUSED' ORDER BY c.category_id""").fetchall()
        for row in rows:
            if row["total_pages"] is not None and row["pages_completed"] >= row["total_pages"]:
                status = "COMPLETED"
            elif row["total_pages"] is None or row["next_page_to_scrape"] <= row["total_pages"]:
                status = "IN_PROGRESS"
            else:
                pending = conn.execute("""SELECT EXISTS(SELECT 1 FROM scrape_attempts a
                    WHERE a.category_id=%s AND a.status IN ('FAILED','INTERRUPTED') AND a.retry_at IS NOT NULL
                    AND NOT EXISTS(SELECT 1 FROM scrape_attempts n WHERE n.category_id=a.category_id
                      AND n.page_number=a.page_number AND n.attempt_number>a.attempt_number)
                    AND (SELECT COUNT(*) FROM scrape_attempts f WHERE f.category_id=a.category_id
                      AND f.page_number=a.page_number AND f.status IN ('FAILED','INTERRUPTED')
                      AND COALESCE(f.error_type,'')<>'BLOCKED')<=%s) AS pending""",
                    (row["category_id"], max_retries)).fetchone()["pending"]
                status = "IN_PROGRESS" if pending else "PARTIAL"
            # Do not take row locks for no-op status refreshes. Parallel workers
            # may all reach this path together when the queue is temporarily idle.
            conn.execute("""UPDATE category_scrape_progress SET status=%s,updated_at=%s
                WHERE category_id=%s AND status IS DISTINCT FROM %s""",
                         (status, now, row["category_id"], status))

    def retry_partial(self, category_id: int):
        with self._db.tx() as conn:
            row = conn.execute("SELECT status FROM category_scrape_progress WHERE category_id=%s FOR UPDATE",
                               (category_id,)).fetchone()
            if not row or row["status"] != "PARTIAL":
                raise ValueError(f"Category {category_id} is not partial")
            conn.execute("""UPDATE scrape_attempts a SET retry_at=NOW() WHERE a.category_id=%s
                AND a.status IN ('FAILED','INTERRUPTED') AND a.retry_at IS NULL
                AND NOT EXISTS(SELECT 1 FROM scrape_attempts n WHERE n.category_id=a.category_id
                  AND n.page_number=a.page_number AND n.attempt_number>a.attempt_number)""", (category_id,))
            conn.execute("UPDATE category_scrape_progress SET status='IN_PROGRESS',updated_at=NOW() "
                         "WHERE category_id=%s", (category_id,))

    def schedule_status(self):
        with self._db.tx() as conn:
            rows = conn.execute("""SELECT c.slug,p.category_id AS id,'INITIAL' AS kind,p.status,
                p.total_pages,p.pages_completed AS done,p.next_page_to_scrape AS next_page,
                (SELECT MAX(finished_at) FROM scrape_attempts a WHERE a.category_id=c.category_id
                  AND a.status='SUCCEEDED') AS last_page_scrape,
                (SELECT string_agg(DISTINCT a.page_number::text,',' ORDER BY a.page_number::text)
                  FROM scrape_attempts a WHERE a.category_id=c.category_id AND a.status='FAILED'
                  AND NOT EXISTS(SELECT 1 FROM scrape_attempts n WHERE n.category_id=a.category_id
                    AND n.page_number=a.page_number AND n.attempt_number>a.attempt_number)) AS gaps
                FROM categories c JOIN category_scrape_progress p USING(category_id)
                ORDER BY c.source_position""").fetchall()
        return [dict(row) for row in rows]

    def progress(self):
        return [{"position": i, "slug": r["slug"], "status": r["status"],
                 "next_page": r["next_page"], "total_pages": r["total_pages"], "failures": 0,
                 "last_page_scrape": r["last_page_scrape"], "done": r["done"],
                 "pending": max(0, (r["total_pages"] or r["next_page"]) - r["done"]),
                 "failed": len(r["gaps"].split(",")) if r["gaps"] else 0}
                for i, r in enumerate(self.schedule_status(), 1)]

    def batch_history(self):
        return []

    def products_of(self, category_id: int) -> list[Product]:
        with self._db.tx() as conn:
            rows = conn.execute("""SELECT p.* FROM products p JOIN product_categories pc USING(product_id)
                WHERE pc.category_id=%s ORDER BY p.name""", (category_id,)).fetchall()
        return [self._product(row, category_id) for row in rows]
