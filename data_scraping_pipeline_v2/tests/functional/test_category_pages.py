import json
from pathlib import Path

import pytest

from capterra_pipeline.domain.errors import ParseError, TransientFetchError
from capterra_pipeline.domain.models import ProductCard
from capterra_pipeline.infra.db import Database
from capterra_pipeline.infra.repository import SqliteStateRepository
from capterra_pipeline.infra.storage import MarkdownStore
from capterra_pipeline.services.category_page import collect_page


@pytest.fixture
def page_state(tmp_path):
    db = Database(str(tmp_path / "state.db"))
    db.init_schema()
    repo = SqliteStateRepository(db)
    repo.add_categories(["https://example.test/category/"])
    with db.tx() as conn:
        pass_id = conn.execute(
            "INSERT INTO crawl_passes(category_id,kind,started_at) VALUES(1,'INITIAL','2026-01-01T00:00:00+00:00')"
        ).lastrowid
    return repo, MarkdownStore(str(tmp_path / "output")), repo.get_category(1), pass_id


def card(product_id="101", page=1):
    return ProductCard(product_id, "product-" + product_id, "Demo Product",
                       f"https://example.test/p/{product_id}/demo/", page)


def record(product_id="101"):
    return {
        "identity": {"product_id": product_id, "name": "Demo Product"},
        "overview": {"description": "A useful product"},
        "features": {"catalog_entries": [{"name": "Reporting", "points": ["Custom reports"]}]},
        "integrations": [{"name": "Slack"}],
    }


def test_collect_page_persists_extracted_json_and_page_checkpoint(page_state):
    repo, store, category, pass_id = page_state
    calls = []

    def fetch(url, page, completed):
        calls.append((url, page, completed))
        return [card()], 2, {"records": [record()], "error": None}

    total, reached_end = collect_page(repo, store, category, 1, fetch, pass_id=pass_id)

    product = repo.products_of(category.id)[0]
    saved = json.loads(Path(product.file_path).read_text(encoding="utf-8"))
    history = repo.page_history(category.id, 1, pass_id=pass_id)[0]
    assert (total, reached_end) == (2, False)
    assert calls == [(category.url, 1, set())]
    assert product.status.value == "DONE"
    assert saved == record()
    assert history["status"] == "DONE" and history["saved"] == 1 and history["discovered"] == 1


def test_collect_page_saves_completed_products_and_records_partial_error(page_state):
    repo, store, category, pass_id = page_state
    cards = [card("101"), card("202")]

    def fetch(_url, _page, _completed):
        return cards, 1, {"records": [record("101")], "error": {
            "url": cards[1].url, "message": "HTTP 429", "status": 429}}

    with pytest.raises(TransientFetchError, match="HTTP 429"):
        collect_page(repo, store, category, 1, fetch, pass_id=pass_id)

    products = repo.products_of(category.id)
    history = repo.page_history(category.id, 1, pass_id=pass_id)[0]
    assert [p.product_id for p in products] == ["101"]
    assert history["status"] == "FAILED" and history["saved"] == 1 and history["discovered"] == 2
    assert "HTTP 429" in history["error"]


def test_collect_page_rejects_records_not_present_in_listing(page_state):
    repo, store, category, pass_id = page_state

    def fetch(_url, _page, _completed):
        return [card("101")], 1, {"records": [record("999")], "error": None}

    with pytest.raises(ParseError, match="Unexpected product ID 999"):
        collect_page(repo, store, category, 1, fetch, pass_id=pass_id)

    assert repo.products_of(category.id) == []
    assert repo.page_history(category.id, 1, pass_id=pass_id)[0]["status"] == "FAILED"


def test_completed_page_checkpoint_prevents_refetch(page_state):
    repo, store, category, pass_id = page_state
    calls = []

    def fetch(_url, _page, _completed):
        calls.append(1)
        return [card()], 1, {"records": [record()], "error": None}

    first = collect_page(repo, store, category, 1, fetch, pass_id=pass_id)
    second = collect_page(repo, store, category, 1, fetch, pass_id=pass_id)

    assert first == second == (1, True)
    assert calls == [1]
    assert len(repo.page_history(category.id, 1, pass_id=pass_id)) == 1
