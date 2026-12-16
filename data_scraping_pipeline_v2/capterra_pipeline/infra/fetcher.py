"""Page fetching. The rest of the system only knows the `Fetcher` protocol."""
from __future__ import annotations

import logging
import random
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit

from ..config import Settings
from ..domain.errors import BlockedError, PermanentFetchError, TransientFetchError
from ..domain.models import ProductPage
from ..domain.urls import base_of, with_page
from ..scraping.listing_parser import ListingParser


log = logging.getLogger("pipeline")


class Fetcher(Protocol):
    def scrape_listing_products(self, category_url: str, page: int, completed: set[str]): ...
    def fetch(self, url: str) -> str: ...                  # listing pages: HTML only
    def fetch_product(self, url: str, *, category_url: str | None = None) -> ProductPage: ...


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
WHO_USES_JS = Path(__file__).resolve().parent.parent / "scraping" / "product_Details_fetch.js"


def build_page_injection_script() -> str:
    """Compose category_products.js with product_Details_fetch.js for in-tab evaluation."""
    product = WHO_USES_JS.read_text(encoding="utf-8").strip().removesuffix(";")
    loop = WHO_USES_JS.with_name("category_products.js").read_text(encoding="utf-8")
    return "args => { const readProduct = (document, productContext, pageData) => (" + product + "); return (" + loop + ")(args); }"


def build_product_extraction_script() -> str:
    """Build a live-page extractor so UI-backed product sections can be expanded."""
    product = WHO_USES_JS.read_text(encoding="utf-8").strip().removesuffix(";")
    component_data = r"""
      const chunks = [];
      for (const script of document.scripts) {
        const match = /^\s*self\.__next_f\.push\(([\s\S]*)\);?\s*$/.exec(script.textContent);
        if (!match) continue;
        try { const [type, value] = JSON.parse(match[1]); if (type === 1 && typeof value === 'string') chunks.push(value); } catch {}
      }
      const out = {};
      for (const line of chunks.join('').split('\n')) {
        const row = /^[a-f\d]+:(\[.*|\{.*)$/i.exec(line);
        if (!row) continue;
        try {
          JSON.parse(row[1], (key, value) => {
            if (['usedFor','integrations'].includes(key) && Array.isArray(value) && value.some(x => x?.name)) out[key] = value;
            if (key === 'teamsUsageData' && Array.isArray(value?.teams)) out[key] = value;
            if (key === 'companySizeData' && Array.isArray(value?.data)) out[key] = value;
            if (key === 'topIndustriesData' && Array.isArray(value)) out[key] = value;
            if (value && Array.isArray(value.topIndustriesData)) out.industryReviews = value.totalReviews;
            return value;
          });
        } catch {}
      }
      return out;
    """
    return """async args => {
      window.productContext = args.productContext;
      window.pageData = (() => {""" + component_data + "})();\n" + \
        "const record = await (" + product + ");\n" + r"""
      const count = record.features?.reported_feature_count;
      const captured = record.features?.captured_feature_count ?? record.features?.catalog_entries?.length ?? 0;
      if (count && captured < count) return {error: `Incomplete feature catalog: captured ${captured} of ${count}`};
      if (record.integration_coverage?.complete === false)
        return {error: `Incomplete integrations: captured ${record.integration_coverage.captured} of ${record.integration_coverage.reported}`};
      const advertised = {company_size: pageData.companySizeData?.data?.length,
        top_job_functions: pageData.teamsUsageData?.teams?.length,
        top_industries: pageData.topIndustriesData?.length};
      if (document.querySelector('section#users') && !Object.values(advertised).some(Boolean) && !record.who_uses)
        return {error: 'Audience section present without readable chart data'};
      for (const [title,key] of [['Company size','company_size'],['Top job functions','top_job_functions'],['Top industries','top_industries']]) {
        if ((advertised[key] || document.querySelector('section#users')?.textContent.includes(title)) && !record.who_uses?.[key])
          return {error: `Incomplete chart: ${title}`};
      }
      return {record};
    }"""


def scrape_category_page(tab, category_url, number, completed, delay_ms=0, limit=None, concurrency=1):
    """Read one listing page, then visit and expand each product in the same browser tab."""
    from playwright.sync_api import Error
    parts = urlsplit(category_url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "page"]
    first_page = parts._replace(query=urlencode(query), fragment="").geturl()
    url = first_page if number == 1 else with_page(first_page, number)
    try:
        response = tab.goto(url, wait_until="domcontentloaded", timeout=60000)
        PlaywrightFetcher._check_status(response.status if response else 0, url)
        final = urlsplit(tab.url)
        if (final.netloc != parts.netloc or final.path.rstrip("/") != parts.path.rstrip("/")
                or dict(parse_qsl(final.query)).get("page", "1") != str(number)):
            raise PermanentFetchError(f"Unexpected category redirect: {tab.url}")
        tab.locator("body").wait_for(state="attached")
        html = tab.content()
        PlaywrightFetcher._guard(html, url)
        listing = ListingParser().parse(html, base_of(url), number, confirmed_total_only=True)
        if not listing.cards:
            from playwright.sync_api import TimeoutError as PlaywrightTimeout
            try:
                tab.locator('a[href*="/p/"]').first.wait_for(state="attached", timeout=5000)
            except PlaywrightTimeout:
                pass
            html = tab.content()
            PlaywrightFetcher._guard(html, url)
            listing = ListingParser().parse(html, base_of(url), number, confirmed_total_only=True)
            if not listing.cards and not any(term in html.lower() for term in ("no products", "no results", "no matches")):
                raise TransientFetchError(f"No recognizable listing or empty-results message: {url}")
        cards = listing.cards[:limit] if limit is not None else listing.cards
        product_script = build_product_extraction_script()
        records, product_errors, blocking_error = [], [], None
        has_next = tab.evaluate("""() => [...document.querySelectorAll('a[rel~="next"], a[aria-label], button[aria-label]')]
            .some(el => (el.rel === 'next' || /^(?:go to )?next(?: page)?$/i.test(el.getAttribute('aria-label') || ''))
              && !el.matches(':disabled,[aria-disabled="true"]'))""")
        for card in cards:
            if card.product_id in completed:
                continue
            product_status = 0
            try:
                product_response = tab.goto(card.url, wait_until="domcontentloaded", timeout=60000,
                                            referer=first_page)
                product_status = product_response.status if product_response else 0
                PlaywrightFetcher._check_status(product_status, card.url)
                product_parts = urlsplit(tab.url)
                if (product_parts.netloc != urlsplit(card.url).netloc or
                        not product_parts.path.startswith(f"/p/{card.product_id}/")):
                    raise PermanentFetchError(f"Unexpected product redirect: {tab.url}")
                tab.locator("section#key-takeaways, section#features").first.wait_for(timeout=15000)
                product_html = tab.content()
                PlaywrightFetcher._guard(product_html, card.url)
                # Let the product page hydrate before clicking its expandable sections.
                tab.wait_for_timeout(2000)
                extracted = tab.evaluate(product_script, {"productContext": {
                    "product_id": card.product_id,
                    "name": card.name,
                    "url": card.url,
                    "source_category_page": category_url,
                    "listing_page": number,
                }})
                if extracted.get("error"):
                    raise TransientFetchError(f"{card.url}: {extracted['error']}")
                record = extracted.get("record")
                if not isinstance(record, dict) or record.get("identity", {}).get("product_id") != card.product_id:
                    raise TransientFetchError(f"{card.url}: product extractor returned no matching record")
                records.append(record)
            except Exception as exc:
                if isinstance(exc, Error):
                    exc = TransientFetchError(f"{card.url}: {exc}")
                error = {"url": card.url, "message": str(exc),
                         "status": product_status or getattr(exc, "status", 0)}
                # Stop immediately on an actual block; keep collecting other products for isolated errors.
                if isinstance(exc, BlockedError) or error["status"] in (403, 429):
                    blocking_error = error
                    break
                product_errors.append(error)
            if delay_ms and card is not cards[-1]:
                tab.wait_for_timeout(delay_ms)

        page_error = blocking_error or (product_errors[0] if product_errors else None)
        if product_errors and blocking_error:
            page_error["message"] += f"; {len(product_errors)} other product extraction error(s) were also recorded"
        result = {"records": records, "error": page_error, "has_next": has_next,
                  "sample_limited": len(cards) < len(listing.cards)}
        return cards, listing.total_pages, result
    except Error as exc:
        raise TransientFetchError(f"{url}: {exc}") from exc


def build_category_script() -> str:
    """Compose category_fetch.js with who_uses.js for in-tab evaluation."""
    charts = WHO_USES_JS.read_text(encoding="utf-8").strip().removesuffix(";")
    reader = WHO_USES_JS.with_name("category_fetch.js").read_text(encoding="utf-8")
    return "args => { const readCharts = async document => (" + charts + "); return (" + reader + ")(args); }"


class PlaywrightFetcher:
    """One browser and one reusable tab per serial worker."""

    def __init__(self, settings: Settings):
        self._s = settings
        self._session = ExitStack()
        self._browser = self._ctx = self._tab = None
        self._who_uses_js: str | None = None
        self._categories = {}
        self._category_script = None

    # ------------------------------------------------------------ browser
    def close(self) -> None:
        self._categories.clear()
        self._browser = self._ctx = self._tab = None
        self._session.close()

    def scrape_listing_products(self, category_url, page, completed):
        if not self._s.browser_executable and (self._browser is None or not self._browser.is_connected()):
            from camoufox.sync_api import Camoufox
            self.close()
            with ExitStack() as session:
                browser = session.enter_context(Camoufox(headless=self._s.headless))
                context = browser.new_context()
                session.callback(context.close)
                self._browser, self._ctx = browser, context
                self._session = session.pop_all()
        delay_ms = int(1000 * random.uniform(self._s.delay_min, self._s.delay_max))
        return scrape_category_page(self._get_tab(), category_url, page, completed, delay_ms,
                                    concurrency=self._s.product_concurrency)

    def _get_tab(self):
        if self._browser is None or not self._browser.is_connected():
            from playwright.sync_api import sync_playwright

            self.close()
            with ExitStack() as session:
                pw = session.enter_context(sync_playwright())
                browser = pw.chromium.launch(headless=self._s.headless,
                                             executable_path=self._s.browser_executable or None)
                session.callback(browser.close)
                context = browser.new_context(
                    user_agent=None if self._s.browser_executable else UA,
                    locale="en-US", viewport={"width": 1366, "height": 900})
                session.callback(context.close)
                self._session = session.pop_all()
            self._browser, self._ctx = browser, context

        if self._tab is None or self._tab.is_closed():
            self._tab = self._ctx.new_page()
        return self._tab

    @contextmanager
    def _page(self, url: str):
        from playwright.sync_api import Error, TimeoutError as PlaywrightTimeout

        log.info("Fetching %s", url)
        page = self._get_tab()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            status = resp.status if resp else 0
            self._check_status(status, url)
            try:
                page.wait_for_selector("h2", timeout=15_000)
            except PlaywrightTimeout:
                pass
            for _ in range(6):                              # trigger lazy-loaded blocks
                page.mouse.wheel(0, 2500)
                page.wait_for_timeout(400)
            page.wait_for_timeout(1000)
            yield page
        except Error as exc:
            raise TransientFetchError(f"{url} ({type(exc).__name__}): {exc}") from exc

    @staticmethod
    def _check_status(status: int, url: str) -> None:
        if status in (403, 429):
            raise BlockedError(f"HTTP {status} for {url}")
        if status >= 500:
            raise TransientFetchError(f"HTTP {status} for {url}")
        if status >= 400:
            raise PermanentFetchError(f"HTTP {status} for {url}")

    @staticmethod
    def _guard(html: str, url: str) -> None:
        low = html.lower()
        markers = (
            "captcha-delivery",
            "<title>just a moment",
            "attention required! | cloudflare",
            "sorry, you have been blocked",
        )
        if any(m in low for m in markers) or "access denied" in low[:2000]:
            raise BlockedError(f"Bot challenge on {url}")

    def _pause(self) -> None:
        time.sleep(random.uniform(self._s.delay_min, self._s.delay_max))

    # ------------------------------------------------------------ public API
    def _category_tab(self, category_url: str):
        from playwright.sync_api import Error

        category = urlsplit(category_url)
        query = [(k, v) for k, v in parse_qsl(category.query, keep_blank_values=True) if k != "page"]
        base = category._replace(query=urlencode(query), fragment="").geturl()
        first_tab = self._get_tab()
        session = self._categories.get(base)
        if session is None or session.is_closed():
            tab = first_tab if first_tab.url == "about:blank" else self._ctx.new_page()
            try:
                log.info("Opening category %s", base)
                response = tab.goto(base, wait_until="domcontentloaded", timeout=60_000)
                self._check_status(response.status if response else 0, base)
                wait_ms = max(0, int(random.uniform(self._s.category_wait_min, self._s.category_wait_max) * 1000))
                if wait_ms:
                    tab.wait_for_timeout(wait_ms)
                self._guard(tab.content(), base)
                if self._category_script is None:
                    self._category_script = build_category_script()
                session = tab
                self._categories[base] = session
            except Exception as exc:
                tab.close()
                if isinstance(exc, Error):
                    raise TransientFetchError(f"{base}: {exc}") from exc
                raise
        return session

    def _category_fetch(self, category_url: str, url: str, charts: bool = False) -> ProductPage:
        from playwright.sync_api import Error

        tab = self._category_tab(category_url)
        log.info("Fetching %s from category tab", url)
        try:
            self._guard(tab.content(), tab.url)
            if urlsplit(tab.url)[:3] != urlsplit(category_url)[:3]:
                raise BlockedError(f"Category tab redirected to {tab.url}")
            status, html, who = tab.evaluate(self._category_script, {"url": url, "charts": charts})
        except Error as exc:
            raise TransientFetchError(f"{url}: {exc}") from exc
        self._check_status(status, url)
        self._guard(html, url)
        self._pause()
        return ProductPage(html=html, who_uses=who)

    def fetch(self, url: str) -> str:
        if self._s.category_tabs:
            if dict(parse_qsl(urlsplit(url).query)).get("page", "1") == "1":
                tab = self._category_tab(url)
                html = tab.content()
                self._guard(html, url)
                self._pause()
                return html
            return self._category_fetch(url, url).html
        if self._s.fetch_listings_in_tab:
            from playwright.sync_api import Error
            tab = self._get_tab()
            if urlsplit(tab.url)[:2] == urlsplit(url)[:2]:
                self._guard(tab.content(), tab.url)
                log.info("Fetching listing HTML %s", url)
                try:
                    status, html, has_cards = tab.evaluate("""async url => {
                        const response = await fetch(url, {mode: 'same-origin',
                            signal: AbortSignal.timeout(60000)});
                        const html = await response.text();
                        const doc = new DOMParser().parseFromString(html, 'text/html');
                        return [response.status, html, !!doc.querySelector('a[href*="/p/"]')];
                    }""", url)
                except Error as exc:
                    raise TransientFetchError(f"{url}: {exc}") from exc
                self._check_status(status, url)
                self._guard(html, url)
                if has_cards:
                    self._pause()
                    return html
                # A listing without static cards may need client-side rendering.
        with self._page(url) as page:
            html = page.content()
        self._guard(html, url)
        self._pause()
        return html

    def fetch_product(self, url: str, *, category_url: str | None = None) -> ProductPage:
        if self._s.category_tabs:
            if category_url is None:
                raise ValueError("Category tab extraction requires a category URL")
            return self._category_fetch(category_url, url, self._s.extract_charts)
        with self._page(url) as page:
            html = page.content()               # captured BEFORE the charts are clicked open
            self._guard(html, url)
            who = self._read_charts(page) if self._s.extract_charts else None
            if who and who.get("html"):
                html = who.pop("html")
        self._pause()
        return ProductPage(html=html, who_uses=who)

    def _read_charts(self, page) -> dict:
        """Run who_uses.js inside the page: expands the collapsed cards and reads the three charts."""
        if self._who_uses_js is None:
            self._who_uses_js = WHO_USES_JS.read_text(encoding="utf-8")
        try:
            return page.evaluate(self._who_uses_js)
        except Exception as e:                  # never lose the page because the charts failed
            return {"warnings": [f"chart extraction failed: {type(e).__name__}: {str(e)[:120]}"]}
