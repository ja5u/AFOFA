"""PostgreSQL integration coverage for concurrent page-number sweeps.

Set TEST_DATABASE_URL to a disposable PostgreSQL database to run this test.
It creates and drops an isolated schema and never touches the public schema.
"""
from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from capterra_pipeline.config import Settings
from capterra_pipeline.domain.models import ProductCard
from capterra_pipeline.infra.postgres_db import PostgresDatabase
from capterra_pipeline.services.postgres_scheduler import PostgresCrawlScheduler


class InMemoryStager:
    def stage(self, payload):
        return payload

    def acknowledge(self, staged):
        pass

    def release(self, staged):
        pass

    def claim_pending(self):
        return None


class PageFetcher:
    def __init__(self, db, category_count):
        self.db = db
        self.category_count = category_count
        self.early_page_twos = []
        self.calls = []
        self.lock = threading.Lock()

    def scrape_listing_products(self, url, page, completed):
        slug = url.rstrip("/").split("/")[-1]
        with self.db.tx() as conn:
            page_ones_committed = conn.execute(
                "SELECT COUNT(*) AS n FROM scrape_attempts "
                "WHERE page_number=1 AND status='SUCCEEDED'"
            ).fetchone()["n"]
        with self.lock:
            self.calls.append((slug, page))
            if page == 2 and page_ones_committed != self.category_count:
                self.early_page_twos.append((slug, page_ones_committed))

        product_id = f"{slug}-{page}"
        card = ProductCard(
            product_id, product_id, f"{slug} product {page}",
            f"https://example.test/p/{product_id}/", page,
        )
        record = {"identity": {"product_id": product_id, "name": card.name}}
        return [card], 2, {"records": [record], "error": None}


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="requires TEST_DATABASE_URL")
def test_postgres_parallel_workers_commit_all_categories_page_by_page(monkeypatch, tmp_path):
    psycopg = pytest.importorskip("psycopg")
    from psycopg.conninfo import make_conninfo

    monkeypatch.setenv("EMBEDDING_TASKS_ENABLED", "0")
    base_dsn = os.environ["TEST_DATABASE_URL"]
    schema = "pipeline_test_" + uuid.uuid4().hex
    with psycopg.connect(base_dsn, autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA "{schema}"')
    dsn = make_conninfo(base_dsn, options=f"-c search_path={schema}")
    db = PostgresDatabase(dsn)
    try:
        settings = Settings(
            database_url=dsn,
            db_path=str(tmp_path / "scheduler.db"),
            max_retries=2,
            retry_backoff_base=1,
            site_cooldown_seconds=2,
        )
        scheduler = PostgresCrawlScheduler(settings, None, stager=InMemoryStager())
        category_slugs = [f"category-{i}" for i in range(5)]
        scheduler.repo.add_categories(
            [f"https://example.test/{slug}/" for slug in category_slugs]
        )
        # Simulate a catalog restored without scraper state.
        with db.tx() as conn:
            conn.execute("DELETE FROM category_scrape_progress")
        scheduler.repo.set_meta("scraping_enabled", "on")
        fetcher = PageFetcher(db, len(category_slugs))

        def worker():
            while scheduler.step(fetcher=fetcher, runner_lock_held=True):
                pass

        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(lambda _: worker(), range(5)))

        scheduler.repo.set_meta("scraping_enabled", "on")
        states = scheduler.repo.schedule_status()
        with db.tx() as conn:
            attempts = conn.execute(
                "SELECT COUNT(*) AS n FROM scrape_attempts WHERE status='SUCCEEDED'"
            ).fetchone()["n"]
            products = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]

        assert len(states) == 5
        assert all(row["status"] == "COMPLETED" and row["done"] == 2 for row in states)
        assert attempts == products == 10
        assert fetcher.early_page_twos == []
    finally:
        with psycopg.connect(base_dsn, autocommit=True) as conn:
            conn.execute(f'DROP SCHEMA "{schema}" CASCADE')
