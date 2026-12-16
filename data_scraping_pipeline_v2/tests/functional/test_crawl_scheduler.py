import threading
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from capterra_pipeline.config import Settings
from capterra_pipeline.domain.errors import BlockedError, TransientFetchError
from capterra_pipeline.domain.models import ProductCard
from capterra_pipeline.services.crawl_scheduler import CrawlScheduler


class Harness:
    def __init__(self, tmp_path, categories=("a",)):
        self.now = datetime(2028, 1, 31, 12, tzinfo=timezone.utc)
        self.settings = Settings(db_path=str(tmp_path / "catalog.db"), output_dir=str(tmp_path / "out"),
                                 max_retries=1, retry_backoff_base=10, site_cooldown_seconds=1800)
        self.calls = []
        self.errors = {}
        self.total = 4
        self.version = 1
        self.scheduler = self.restart()
        self.scheduler.repo.add_categories(["https://example.test/" + cat for cat in categories])

    def restart(self):
        return CrawlScheduler(self.settings, self, lambda: self.now)

    def scrape_listing_products(self, url, page, completed):
        self.calls.append((url, page, set(completed)))
        if err := self.errors.get(page):
            raise err
        pid = str(page)
        cards = [ProductCard(pid, pid, "App " + pid, url + "/" + pid, page)]
        records = [{"identity": {"product_id": pid}, "version": self.version}] if pid not in completed else []
        return cards, self.total, {"records": records, "error": None}

    def drain(self):
        for _ in range(60):
            if not self.scheduler.step():
                return
        raise AssertionError("Scheduler did not idle")


def test_sweep_retries_and_stops_after_initial_collection(tmp_path):
    h = Harness(tmp_path)
    h.errors[2] = TransientFetchError("timeout")
    h.drain()
    assert [p for _,p,_ in h.calls] == [1,2,3,4]
    assert h.scheduler.repo.schedule_status()[0]["gaps"] == "2"
    h.scheduler = h.restart()
    h.now += timedelta(seconds=10)
    h.errors.clear()
    h.drain()
    status = h.scheduler.repo.schedule_status()[0]
    assert status["done"] == 4 and status["kind"] == "INITIAL"
    assert not h.scheduler.step()


def test_refresh_is_a_placeholder_and_scheduler_does_not_open_refresh_passes(tmp_path):
    h = Harness(tmp_path)
    h.total = 2
    h.drain()
    assert len(h.calls) == 2
    assert not h.scheduler.step()
    assert all(row["kind"] == "INITIAL" for row in h.scheduler.repo.schedule_status())


def test_disabled_scraping_does_not_claim_a_page(tmp_path):
    h = Harness(tmp_path)
    h.scheduler.repo.set_meta("scraping_enabled", "off")

    assert h.scheduler.step() is False
    assert h.calls == []

    h.scheduler.repo.set_meta("scraping_enabled", "on")
    assert h.scheduler.step() is True
    assert [page for _, page, _ in h.calls] == [1]


def test_scheduler_saves_extracted_json_and_completes_page_checkpoint(tmp_path):
    h = Harness(tmp_path)
    h.total = 1
    expected = {
        "identity": {"product_id": "1", "name": "App 1"},
        "overview": {"what_is": ["A demo product"]},
        "features": {"catalog_entries": [{"name": "Reporting", "points": ["Custom reports"]}]},
    }

    def fetch(url, page, completed):
        h.calls.append((url, page, set(completed)))
        cards = [ProductCard("1", "1", "App 1", url + "/1", page)]
        return cards, 1, {"records": [expected] if "1" not in completed else [], "error": None}

    h.scrape_listing_products = fetch
    h.drain()

    product = h.scheduler.repo.products_of(1)[0]
    history = h.scheduler.repo.page_history(1, 1)[0]
    assert product.status.value == "DONE"
    assert product.file_path.endswith(".json")
    assert json.loads(Path(product.file_path).read_text(encoding="utf-8")) == expected
    assert history["status"] == "DONE" and history["saved"] == 1
    assert h.scheduler.repo.schedule_status()[0]["status"] == "DONE"


def test_category_pages_run_in_parallel_in_page_number_sweeps(tmp_path):
    categories = tuple(f"category-{number}" for number in range(5))
    h = Harness(tmp_path, categories)
    h.total = 2
    barrier = threading.Barrier(5)
    active_lock = threading.Lock()
    active = 0
    max_active = 0

    class ParallelFetcher:
        def scrape_listing_products(self, url, page, completed):
            nonlocal active, max_active
            with active_lock:
                active += 1
                max_active = max(max_active, active)
            try:
                barrier.wait(timeout=5)
                return h.scrape_listing_products(url, page, completed)
            finally:
                with active_lock:
                    active -= 1

    fetcher = ParallelFetcher()
    for expected_page in (1, 2):
        barrier.reset()
        with ThreadPoolExecutor(max_workers=5) as pool:
                results = list(pool.map(lambda _: h.scheduler.step(fetcher, runner_lock_held=True), range(5)))
        assert all(results)
        assert [page for _, page, _ in h.calls[-5:]] == [expected_page] * 5
    assert max_active == 5
    assert all(row["status"] == "DONE" for row in h.scheduler.repo.schedule_status())


def test_site_block_pauses_new_parallel_page_claims(tmp_path):
    h = Harness(tmp_path, ("a", "b"))
    h.total = 2
    barrier = threading.Barrier(2)

    class BlockingFetcher:
        def scrape_listing_products(self, url, page, completed):
            barrier.wait(timeout=5)
            if url.endswith("/a"):
                raise BlockedError("HTTP 403")
            return h.scrape_listing_products(url, page, completed)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(pool.map(lambda _: h.scheduler.step(BlockingFetcher(), runner_lock_held=True), range(2)))
    assert len(h.calls) == 1
    h.now += timedelta(seconds=10)
    assert not h.scheduler.step(BlockingFetcher())
    assert len(h.calls) == 1


def test_partial_and_requeue(tmp_path):
    h = Harness(tmp_path)
    h.errors[3] = TransientFetchError("missing content")
    h.drain()
    h.now += timedelta(seconds=11)
    h.drain()
    status = h.scheduler.repo.schedule_status()[0]
    assert status["status"] == "PARTIAL"
    h.errors.clear()
    h.scheduler.retry_partial(status["id"])
    h.drain()
    assert h.scheduler.repo.schedule_status()[0]["status"] == "DONE"
    assert [p for _,p,_ in h.calls] == [1,2,3,4,3,3]


def test_block_pauses_other_categories_across_restart(tmp_path):
    h = Harness(tmp_path, ("a","b"))
    h.errors[1] = BlockedError("HTTP 429")
    h.drain()
    assert len(h.calls) == 1
    h.scheduler = h.restart()
    h.now += timedelta(seconds=1799)
    assert not h.scheduler.step()
    h.now += timedelta(seconds=1)
    h.errors.clear()
    h.drain()
    assert all(r["status"] == "DONE" for r in h.scheduler.repo.schedule_status())


def test_all_categories_finish_initial_pass_without_refresh(tmp_path):
    h = Harness(tmp_path)
    h.total = 1
    h.drain()
    h.scheduler.repo.add_categories(["https://example.test/b"])
    h.total = 2
    h.errors[2] = TransientFetchError("timeout")
    h.drain()
    h.now += timedelta(seconds=11)
    h.scheduler = h.restart()
    h.drain()
    states = h.scheduler.repo.schedule_status()
    assert [(s["kind"], s["status"]) for s in states] == [("INITIAL","DONE"),("INITIAL","PARTIAL")]
    h.errors.clear()
    h.scheduler.retry_partial(states[1]["id"])
    h.drain()
    assert all(row["kind"] == "INITIAL" for row in h.scheduler.repo.schedule_status())

def test_interrupted_after_save_does_not_refetch_page(tmp_path):
    h = Harness(tmp_path)
    h.total = 1
    # Simulate a worker exit between committing the JSON checkpoint and
    # finalizing the scheduler job. The next worker recovers the saved attempt.
    from unittest.mock import patch
    import pytest
    with patch.object(h.scheduler, "_finish", side_effect=SystemExit), pytest.raises(SystemExit):
        h.scheduler.step()
    h.scheduler = h.restart()
    h.drain()
    assert len(h.calls) == 1
    assert h.scheduler.repo.schedule_status()[0]["status"] == "DONE"


def test_adopts_completed_legacy_page_without_starting_refresh(tmp_path):
    from capterra_pipeline.services.category_page import collect_page
    h = Harness(tmp_path)
    h.total = 1
    repo = h.scheduler.repo
    collect_page(repo, h.scheduler.store, repo.get_category(1), 1, h.scrape_listing_products)
    h.drain()
    assert len(h.calls) == 1
    row = repo.schedule_status()[0]
    assert row["status"] == "DONE" and row["kind"] == "INITIAL"
    assert not h.scheduler.step()
