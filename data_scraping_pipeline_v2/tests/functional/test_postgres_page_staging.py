import pytest

from capterra_pipeline.domain.models import ProductCard
from capterra_pipeline.infra.postgres_repository import PostgresStateRepository
from capterra_pipeline.infra.redis_page_stager import StagedPage
from capterra_pipeline.services.postgres_scheduler import PostgresCrawlScheduler


class BatchConnection:
    def __init__(self):
        self.batches = []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def executemany(self, query, rows):
        self.batches.append((query, list(rows)))


def test_postgres_page_uses_batched_upserts_inside_page_transaction():
    conn = BatchConnection()
    cards = [ProductCard("101", "demo", "Demo", "https://example.test/demo", 1)]
    records = {"101": {"identity": {"product_id": "101"}, "features": ["Reporting"]}}

    repo = object.__new__(PostgresStateRepository)
    saved = repo._upsert_records(conn, 7, cards, {"101": None}, records)

    assert saved == 1
    assert len(conn.batches) == 2
    assert "INSERT INTO products" in conn.batches[0][0]
    assert "INSERT INTO product_categories" in conn.batches[1][0]
    assert len(conn.batches[0][1]) == len(conn.batches[1][1]) == 1


class CommitRepo:
    def __init__(self, fail=False):
        self.fail = fail
        self.events = []

    def finish_page_attempt(self, *args, **kwargs):
        self.events.append(("postgres_commit", args, kwargs))
        if self.fail:
            raise RuntimeError("database unavailable")


class LeaseStore:
    def __init__(self):
        self.events = []

    def acknowledge(self, staged):
        self.events.append(("ack", staged))

    def release(self, staged):
        self.events.append(("release", staged))


def staged_page():
    payload = {
        "attempt_id": 99,
        "category_id": 7,
        "page": 2,
        "cards": [{"product_id": "101", "slug": "demo", "name": "Demo",
                   "url": "https://example.test/demo", "listing_page": 2}],
        "valid_product_ids": ["101"],
        "records": {"101": {"identity": {"product_id": "101"}}},
        "total": 4,
        "reached_end": False,
        "error": None,
        "error_type": None,
        "http_status": None,
        "sampled": False,
        "retry_at": None,
    }
    return StagedPage("stage:99", "lease", payload)


def test_replay_commits_then_acknowledges_staged_page():
    scheduler = object.__new__(PostgresCrawlScheduler)
    scheduler.repo = CommitRepo()
    scheduler.stager = LeaseStore()
    staged = staged_page()

    scheduler._replay_staged(staged)

    assert scheduler.repo.events[0][0] == "postgres_commit"
    args, kwargs = scheduler.repo.events[0][1:]
    assert args[0:3] == (99, 7, 2)
    assert args[4] == {"101": None}
    assert kwargs["records"] == {"101": {"identity": {"product_id": "101"}}}
    assert [event[0] for event in scheduler.stager.events] == ["ack"]


def test_replay_retains_staged_payload_if_postgres_commit_fails():
    scheduler = object.__new__(PostgresCrawlScheduler)
    scheduler.repo = CommitRepo(fail=True)
    scheduler.stager = LeaseStore()
    staged = staged_page()

    with pytest.raises(RuntimeError, match="database unavailable"):
        scheduler._replay_staged(staged)

    assert [event[0] for event in scheduler.stager.events] == ["release"]
