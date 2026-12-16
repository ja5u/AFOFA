"""Scrape sample Capterra products in headless Camoufox using scraping/*.js."""
import argparse
import asyncio
import csv
import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from camoufox.async_api import AsyncCamoufox
from camoufox.sync_api import Camoufox
from playwright.async_api import Error as AsyncPlaywrightError, TimeoutError as AsyncPlaywrightTimeout
from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeout

from capterra_pipeline.domain.errors import BlockedError, PermanentFetchError, PipelineError, TransientFetchError
from capterra_pipeline.domain.models import Category, CategoryStatus, Product, ProductStatus
from capterra_pipeline.domain.urls import base_of, slug_from_url, slugify, with_page
from capterra_pipeline.infra.fetcher import PlaywrightFetcher, build_page_injection_script, scrape_category_page
from capterra_pipeline.bootstrap import build_repository
from capterra_pipeline.config import Settings
from capterra_pipeline.services.category_page import collect_page
from capterra_pipeline.infra.storage import MarkdownStore
from capterra_pipeline.scraping.listing_parser import ListingParser
from capterra_pipeline.scraping.product_renderer import ProductMarkdownRenderer


PROJECT = Path(__file__).resolve().parent
CARD_SCRIPT = PROJECT / "capterra_pipeline/scraping/visible_listing_cards.js"
WHO_USES_SCRIPT = PROJECT / "capterra_pipeline/scraping/product_Details_fetch.js"


def open_page(page, url):
    response = page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    if response:
        PlaywrightFetcher._check_status(response.status, url)
    PlaywrightFetcher._guard(page.content(), url)


def extract_listings(page, url, limit=None, number=1):
    open_page(page, url)
    try:
        page.locator('a[href*="/p/"]').first.wait_for(state="attached", timeout=15_000)
    except PlaywrightTimeout:
        PlaywrightFetcher._guard(page.content(), url)
        return []
    fragments = page.evaluate(CARD_SCRIPT.read_text(encoding="utf-8"), limit or 1000)
    parser = ListingParser()
    cards = []
    for fragment in fragments:
        parsed = parser.parse(fragment, base_of(page.url), number)
        cards.extend(parsed.cards[:1])
    return cards


def save_listings(cards, output, category_url):
    folder = output / slug_from_url(category_url)
    folder.mkdir(parents=True, exist_ok=True)
    index = folder / "_index.csv"
    with index.open("w", newline="", encoding="utf-8-sig") as stream:
        fields = ["listing_page", "product_id", "name", "listing_rating", "listing_review_count",
                  "recommend_pct", "shortlist", "description", "url", "source", "listing_file"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for card in cards:
            path = folder / f"{card.product_id}_{slugify(card.name)}.listing.md"
            lines = [f"# {card.name}", "", "Source: category listing", "", card.url, ""]
            for label, value in (("Listing rating", card.rating), ("Review count", card.review_count),
                                 ("Recommended (%)", card.recommend_pct), ("Shortlist", card.shortlist)):
                if value:
                    lines.append(f"- {label}: {value}")
            if card.description:
                lines.extend(["", card.description])
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            writer.writerow(dict(listing_page=card.listing_page, product_id=card.product_id, name=card.name,
                                 listing_rating=card.rating, listing_review_count=card.review_count,
                                 recommend_pct=card.recommend_pct, shortlist=card.shortlist,
                                 description=card.description, url=card.url, source=category_url,
                                 listing_file=path.name))
    return index


def export_products(page, cards, output, category_url, *, single_md=False, direct_json=False):
    """Open each product page and extract HTML + 'Who uses' charts in a single product_Details_fetch.js injection."""
    script = WHO_USES_SCRIPT.read_text(encoding="utf-8")
    renderer = ProductMarkdownRenderer()
    store = MarkdownStore(str(output))
    category = Category(
        id=1, slug=slug_from_url(category_url), url=category_url, position=1,
        next_page=1, total_pages=None, status=CategoryStatus.ACTIVE, failures=0,
    )
    saved, combined = [], []
    for card in cards:
        open_page(page, card.url)
        try:
            page.locator("h2").first.wait_for(state="attached", timeout=15_000)
        except PlaywrightTimeout:
            pass
        if direct_json:
            context = {"product_id": str(card.product_id), "name": card.name, "url": card.url,
                       "source_category_page": category_url, "listing_page": card.listing_page}
            record = page.evaluate("productContext => " + script.rstrip().removesuffix(";"), context)
            folder = output / category.slug
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{card.product_id}_{slugify(card.name)}.json"
            temporary = path.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(path)
            print(f"Saved {path}", flush=True)
            continue
        who = page.evaluate(script)
        html = who.pop("html", None) or page.content()
        PlaywrightFetcher._guard(html, card.url)
        product = Product(
            category_id=1, product_id=card.product_id, slug=card.slug, name=card.name,
            url=card.url, listing_page=card.listing_page, listing_rating=card.rating,
            listing_review_count=card.review_count, recommend_pct=card.recommend_pct,
            shortlist=card.shortlist, description=card.description,
            status=ProductStatus.DONE, attempts=1, file_path=None, error=None,
        )
        md = renderer.render(html, product, category_url, base_of(card.url), who_uses=who)
        combined.append(md)
        file_path = store.save(category.slug, product, md)
        saved.append(replace(product, file_path=file_path))
        print(f"Saved {file_path}", flush=True)
    if direct_json:
        return output / category.slug
    if single_md and combined:
        merged = store.root / category.slug / "all_products.md"
        merged.write_text("\n\n".join(combined), encoding="utf-8")
        print(f"Saved merged markdown to {merged}", flush=True)
    index = store.write_index(category, saved)
    print(f"Saved index to {index}", flush=True)
    return index


def _resolve_category_url(category: str | None, index: int) -> str:
    if category and category.startswith(("http://", "https://")):
        return category.strip()
    with (PROJECT / "capterra_category_links.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if category:
        needle = category.strip().lower()
        match = next(
            (r["url"].strip() for r in rows
             if r["name"].strip().lower() == needle or needle in r["url"].strip().lower() or needle in r["name"].strip().lower()),
            None,
        )
        if not match:
            raise SystemExit(f"Category not found in capterra_category_links.csv: {category}")
        return match
    if index < 0 or index >= len(rows):
        raise SystemExit(f"Category index {index} out of range (0..{len(rows) - 1}).")
    return rows[index]["url"].strip()


def _resolve_category_urls(category: str | None, categories: str | None, index: int, count: int) -> list[str]:
    if categories:
        return [_resolve_category_url(part.strip(), 0) for part in categories.split(",") if part.strip()]
    if category or count <= 1:
        return [_resolve_category_url(category, index)]
    with (PROJECT / "capterra_category_links.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if index < 0 or index + count > len(rows):
        raise SystemExit(f"Category slice {index}..{index + count - 1} out of range (0..{len(rows) - 1}).")
    return [rows[i]["url"].strip() for i in range(index, index + count)]


async def _scrape_category_page_async(tab, category_url, number, completed, limit=None, concurrency=1):
    """Async counterpart to scrape_category_page so multiple category tabs run concurrently."""
    parts = urlsplit(category_url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "page"]
    first_page = parts._replace(query=urlencode(query), fragment="").geturl()
    url = first_page if number == 1 else with_page(first_page, number)
    try:
        response = await tab.goto(url, wait_until="domcontentloaded", timeout=60000)
        PlaywrightFetcher._check_status(response.status if response else 0, url)
        final = urlsplit(tab.url)
        if (final.netloc != parts.netloc or final.path.rstrip("/") != parts.path.rstrip("/")
                or dict(parse_qsl(final.query)).get("page", "1") != str(number)):
            raise PermanentFetchError(f"Unexpected category redirect: {tab.url}")
        await tab.locator("body").wait_for(state="attached")
        html = await tab.content()
        PlaywrightFetcher._guard(html, url)
        listing = ListingParser().parse(html, base_of(url), number, confirmed_total_only=True)
        if not listing.cards:
            try:
                await tab.locator('a[href*="/p/"]').first.wait_for(state="attached", timeout=5000)
            except AsyncPlaywrightTimeout:
                pass
            html = await tab.content()
            PlaywrightFetcher._guard(html, url)
            listing = ListingParser().parse(html, base_of(url), number, confirmed_total_only=True)
            if not listing.cards and not any(t in html.lower() for t in ("no products", "no results", "no matches")):
                raise TransientFetchError(f"No recognizable listing or empty-results message: {url}")
        cards = listing.cards[:limit]
        targets = [{"product_id": c.product_id, "name": c.name, "url": c.url}
                   for c in cards if c.product_id not in completed]
        script = build_page_injection_script()
        result = await tab.evaluate(script, {"cards": targets, "categoryUrl": category_url,
                                             "pageNumber": number, "delayMs": 0,
                                             "concurrency": max(1, int(concurrency))})
        result["sample_limited"] = len(cards) < len(listing.cards)
        return cards, listing.total_pages, result
    except AsyncPlaywrightError as exc:
        raise TransientFetchError(f"{url}: {exc}") from exc


async def _run_parallel_categories(category_urls, output, page_num, limit, concurrency, camoufox_opts):
    repo = build_repository(Settings(db_path=str(output / "sample.db"), database_url=Settings.from_env().database_url,
                                    output_dir=str(output)))
    repo.add_categories(category_urls)
    store = MarkdownStore(str(output))
    requested_urls = set(category_urls)
    categories = [category for category in repo.list_categories() if category.url in requested_urls]

    async with AsyncCamoufox(**camoufox_opts) as browser:
        context = await browser.new_context()
        try:
            errors = []
            site_blocked = asyncio.Event()
            category_tasks = []

            async def run_one(cat):
                if site_blocked.is_set():
                    return
                tab = None
                try:
                    tab = await context.new_page()
                    saved = repo.saved_ids(cat.id)
                    cards, total, result = await _scrape_category_page_async(
                        tab, cat.url, page_num, saved, limit=limit, concurrency=concurrency)
                    collect_page(repo, store, cat, page_num, lambda *_args: (cards, total, result))
                    print(f"Finished {cat.slug} ({len(result.get('records', []))} products)", flush=True)
                except BlockedError as exc:
                    errors.append((cat.slug, str(exc)))
                    site_blocked.set()
                    print(f"Site block detected at {cat.slug}: {exc}. Stopping other category requests.", flush=True)
                    for task in category_tasks:
                        if task is not asyncio.current_task() and not task.done():
                            task.cancel()
                except (PipelineError, AsyncPlaywrightError) as exc:
                    errors.append((cat.slug, str(exc)))
                    print(f"Failed {cat.slug}: {exc}", flush=True)
                finally:
                    if tab is not None:
                        await tab.close()

            category_tasks = [asyncio.create_task(run_one(cat)) for cat in categories]
            await asyncio.gather(*category_tasks, return_exceptions=True)
            if errors and len(errors) == len(categories):
                raise SystemExit("All categories failed.")
        finally:
            await context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listings-only", action="store_true", help="Only save category listing cards.")
    parser.add_argument("--limit", type=int, default=None, help="Max products per category page (default: all on page).")
    parser.add_argument("--category", help="Category URL, name, or slug substring (default: first row in CSV).")
    parser.add_argument("--categories", help="Comma-separated categories to scrape in parallel.")
    parser.add_argument("--category-count", type=int, default=1, help="Number of categories from CSV to scrape in parallel.")
    parser.add_argument("--category-index", type=int, default=0, help="0-based category row in CSV (default: 0).")
    parser.add_argument("--single-md", action="store_true", help="Also write one combined all_products.md file.")
    parser.add_argument("--direct-json", action="store_true", help="Extract product JSON in the browser without a Markdown step.")
    parser.add_argument("--legacy-product-pages", action="store_true", help="Use the previous product navigation workflow.")
    parser.add_argument("--page", type=int, default=1, help="Category listing page to sample.")
    parser.add_argument("--concurrency", type=int, default=1, help="Parallel in-tab product fetches (default: 1).")
    parser.add_argument("--headed", action="store_true", help="Show the browser window instead of running headless.")
    parser.add_argument("--probe-gpu", action="store_true", help="Allow Camoufox's initial GPU-probe launch when --headed.")
    args = parser.parse_args()
    if args.page < 1 or (args.limit is not None and args.limit < 1) or args.concurrency < 1 or args.category_count < 1:
        parser.error("--page, --limit, --concurrency and --category-count must be positive")
    if args.direct_json and (args.single_md or args.listings_only):
        parser.error("--direct-json applies to product extraction and cannot be combined with Markdown output options")
    output = PROJECT / "sample_output" / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    output.mkdir(parents=True, exist_ok=True)
    category_urls = _resolve_category_urls(args.category, args.categories, args.category_index, args.category_count)
    camoufox_opts = {"headless": not args.headed}
    if args.headed and not args.probe_gpu:
        # Skip Camoufox's pre-launch host_gpu() probe, which otherwise opens and closes a second headed window.
        camoufox_opts.update({"canvas_noise": True, "i_know_what_im_doing": True})
    try:
        if len(category_urls) > 1:
            if args.listings_only or args.single_md or args.legacy_product_pages:
                parser.error("Multi-category parallel run supports the default JSON extraction mode only")
            asyncio.run(_run_parallel_categories(
                category_urls, output, args.page, args.limit, args.concurrency, camoufox_opts))
            print(f"Saved JSON and sample page history under {output}")
            return
        category_url = category_urls[0]
        with Camoufox(**camoufox_opts) as browser:
            page = browser.new_page()
            if not (args.listings_only or args.single_md or args.legacy_product_pages):
                repo = build_repository(Settings(db_path=str(output / "sample.db"), database_url=Settings.from_env().database_url,
                                                output_dir=str(output)))
                repo.add_categories([category_url])
                collect_page(repo, MarkdownStore(str(output)), repo.list_categories()[0], args.page,
                             lambda url, number, saved: scrape_category_page(
                                 page, url, number, saved, limit=args.limit, concurrency=args.concurrency))
                print(f"Saved JSON and sample page history under {output}")
                return
            cards = extract_listings(page, with_page(category_url, args.page), limit=args.limit, number=args.page)
            if not cards:
                raise SystemExit("No product listings found on category page 1.")
            if args.listings_only:
                print(f"Saved listings to {save_listings(cards, output, category_url)}")
                return
            export_products(page, cards, output, category_url, single_md=args.single_md, direct_json=args.direct_json)
    except (PipelineError, PlaywrightError, AsyncPlaywrightError) as exc:
        raise SystemExit(f"Sample stopped. {exc}") from None


if __name__ == "__main__":
    main()
