from types import SimpleNamespace
from types import ModuleType
from unittest.mock import MagicMock
import sys

import pytest

from capterra_pipeline.config import Settings
from capterra_pipeline.domain.errors import BlockedError, PermanentFetchError, TransientFetchError
from capterra_pipeline.infra import fetcher as fetcher_module
from capterra_pipeline.infra.fetcher import PlaywrightFetcher, build_product_extraction_script, scrape_category_page


def listing_html():
    return """<html><body><p>Page 2 of 4</p><main>
      <div><h3><a href="/p/10/alpha/">Alpha</a></h3><a href="/p/10/alpha/reviews/">4.5 (21)</a></div>
      <div><h3><a href="/p/20/beta/">Beta</a></h3><a href="/p/20/beta/reviews/">4.2 (9)</a></div>
    </main></body></html>"""


def make_tab(html=None, status=200, url="https://example.test/catalog/?page=2"):
    tab = MagicMock()
    tab.url = url
    def goto(target, **kwargs):
        tab.url = target
        return SimpleNamespace(status=status)
    tab.goto.side_effect = goto
    tab.content.return_value = html or listing_html()
    tab.locator.return_value.wait_for.return_value = None
    return tab


def test_category_fetch_expands_products_in_live_tab_and_returns_records(monkeypatch):
    tab = make_tab()
    record = {"identity": {"product_id": "20", "name": "Beta"}, "integrations": []}
    tab.evaluate.side_effect = [True, {"record": record}]
    monkeypatch.setattr(fetcher_module, "build_product_extraction_script", lambda: "live-product-script")

    cards, total, extracted = scrape_category_page(
        tab, "https://example.test/catalog/?sort=rating&page=1", 2, {"10"}, concurrency=3)

    assert [card.product_id for card in cards] == ["10", "20"]
    assert [card.name for card in cards] == ["Alpha", "Beta"]
    assert total == 4
    assert extracted["records"] == [record]
    assert extracted["has_next"] is True
    assert tab.goto.call_args_list[0].args[0] == "https://example.test/catalog/?sort=rating&page=2"
    assert tab.goto.call_args_list[1].args[0] == "https://example.test/p/20/beta/"
    assert tab.goto.call_args_list[1].kwargs["referer"] == "https://example.test/catalog/?sort=rating"
    assert tab.evaluate.call_args_list[1].args == ("live-product-script", {
        "productContext": {
            "product_id": "20", "name": "Beta", "url": "https://example.test/p/20/beta/",
            "source_category_page": "https://example.test/catalog/?sort=rating&page=1", "listing_page": 2,
        }
    })


def test_category_fetch_rejects_redirect_to_wrong_page(monkeypatch):
    tab = make_tab(url="https://example.test/catalog/?page=1")
    tab.goto.side_effect = lambda *_args, **_kwargs: SimpleNamespace(status=200)

    with pytest.raises(PermanentFetchError, match="Unexpected category redirect"):
        scrape_category_page(tab, "https://example.test/catalog/", 2, set())
    tab.evaluate.assert_not_called()


def test_category_fetch_classifies_http_block_before_injection():
    tab = make_tab(status=403)
    with pytest.raises(BlockedError, match="HTTP 403"):
        scrape_category_page(tab, "https://example.test/catalog/", 1, set())
    tab.evaluate.assert_not_called()


def test_category_fetch_rejects_unrecognized_empty_page():
    tab = make_tab("<html><body><div>Loading...</div></body></html>", url="https://example.test/catalog/")
    with pytest.raises(TransientFetchError, match="No recognizable listing"):
        scrape_category_page(tab, "https://example.test/catalog/", 1, set())
    tab.evaluate.assert_not_called()


def test_product_extraction_script_runs_against_a_live_page_and_expands_integrations():
    script = build_product_extraction_script()
    assert script.startswith("async args =>")
    assert "window.productContext = args.productContext" in script
    assert "toggle.click()" in script
    assert "Incomplete integrations" in script


def test_fetcher_passes_configured_product_concurrency_to_active_path(monkeypatch):
    settings = Settings(browser_executable="test-browser", delay_min=0, delay_max=0, product_concurrency=4)
    fetcher = PlaywrightFetcher(settings)
    tab = object()
    monkeypatch.setattr(fetcher, "_get_tab", lambda: tab)
    expected = (["card"], 1, {"records": [], "error": None})
    calls = []

    def fake_scrape(active_tab, url, page, completed, delay_ms, concurrency):
        calls.append((active_tab, url, page, completed, delay_ms, concurrency))
        return expected

    monkeypatch.setattr(fetcher_module, "scrape_category_page", fake_scrape)
    assert fetcher.scrape_listing_products("https://example.test/catalog/", 1, {"done"}) == expected
    assert calls == [(tab, "https://example.test/catalog/", 1, {"done"}, 0, 4)]


def test_fetcher_uses_camoufox_and_closes_its_context(monkeypatch):
    session = MagicMock()
    browser = MagicMock()
    context = MagicMock()
    tab = MagicMock()
    session.__enter__.return_value = browser
    browser.new_context.return_value = context
    browser.is_connected.return_value = True
    context.new_page.return_value = tab
    camoufox = MagicMock(return_value=session)
    module = ModuleType("camoufox.sync_api")
    module.Camoufox = camoufox
    monkeypatch.setitem(sys.modules, "camoufox.sync_api", module)
    monkeypatch.setattr(fetcher_module, "scrape_category_page", lambda *args, **kwargs: ([], 1, {"records": [], "error": None}))
    fetcher = PlaywrightFetcher(Settings(delay_min=0, delay_max=0, product_concurrency=2))

    fetcher.scrape_listing_products("https://example.test/category/", 1, set())
    fetcher.close()

    camoufox.assert_called_once_with(headless=True)
    context.new_page.assert_called_once_with()
    context.close.assert_called_once_with()
    session.__exit__.assert_called_once()


@pytest.mark.parametrize(
    "status,error", [(403, BlockedError), (429, BlockedError), (503, TransientFetchError), (404, PermanentFetchError)]
)
def test_http_statuses_are_classified(status, error):
    with pytest.raises(error):
        PlaywrightFetcher._check_status(status, "https://example.test/catalog/")
