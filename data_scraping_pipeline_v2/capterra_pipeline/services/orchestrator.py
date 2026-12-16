"""
Orchestrator = the use-cases of the pipeline (framework-agnostic).

State machine
-------------
  tick ──► create Batch(N items, one per category window)          [atomic, only if none RUNNING]
              │
              ├─► run_listing(item)   fetch pages of the window ─► upsert products(PENDING)
              │        └─► enqueue run_product(...) for each pending product
              │
              └─► run_product(...)    fetch page ─► markdown ─► DONE
                       └─► item complete?  ──► cursor advances (category.next_page = end+1)
                                └─► batch complete? ──► tick  (next batch / next round)

Every step is idempotent and persisted, so crashes, restarts and duplicate task
deliveries are safe: a restart simply continues where the DB says it stopped.
"""
from __future__ import annotations

import logging

from ..config import Settings
from ..domain.errors import ParseError
from ..domain.models import Batch, ItemStatus, ProductStatus
from ..domain.planner import LeastProgressFirstPlanner
from ..domain.urls import base_of, with_page
from ..infra.dispatch import Dispatcher
from ..infra.fetcher import Fetcher
from ..infra.repository import SqliteStateRepository
from ..infra.storage import MarkdownStore
from ..scraping.listing_parser import ListingParser
from ..scraping.product_renderer import ProductMarkdownRenderer
from .category_page import collect_page

log = logging.getLogger("pipeline")


class Orchestrator:
    def __init__(self, repo: SqliteStateRepository, fetcher: Fetcher, listing_parser: ListingParser,
                 renderer: ProductMarkdownRenderer, store: MarkdownStore, dispatcher: Dispatcher,
                 settings: Settings):
        self.repo, self.fetcher = repo, fetcher
        self.listing_parser, self.renderer, self.store = listing_parser, renderer, store
        self.dispatcher, self.settings = dispatcher, settings

    # --------------------------------------------------------- start / resume
    def recover(self) -> None:
        """Single entry point to start OR resume: re-dispatch whatever the DB says is
        unfinished (queues are volatile, the DB is not), then open a batch if none is running."""
        for item in self.repo.running_items():
            if item.status is ItemStatus.PLANNED:
                self.dispatcher.enqueue_listing(item.id)
            elif self.settings.page_injection:
                if self.repo.pending_products(item.category_id, item.start_page, item.end_page):
                    self.dispatcher.enqueue_listing(item.id)
                else:
                    self._advance(item.id)
            else:
                for p in self.repo.pending_products(item.category_id, item.start_page, item.end_page):
                    self.dispatcher.enqueue_product(item.category_id, p.product_id)
                self._advance(item.id)
        self.dispatcher.enqueue_tick()

    # ------------------------------------------------------------------ tick
    def tick(self) -> Batch | None:
        """Open the next batch (if the previous one is finished) and fan out its listing tasks."""
        planner = LeastProgressFirstPlanner(
            int(self.repo.get_meta("batch_size", self.settings.batch_size)),
            int(self.repo.get_meta("pages_per_window", self.settings.pages_per_window)))
        batch = self.repo.try_create_batch(planner.plan)
        if batch is None:
            log.info("tick: nothing to do (batch still running, or pipeline complete)")
            return None
        names = {c.id: c.slug for c in self.repo.list_categories()}
        log.info("batch %s: %s", batch.id, ", ".join(
            f"{names[i.category_id]}[p{i.start_page}-{i.end_page}]" for i in batch.items))
        for item in batch.items:
            self.dispatcher.enqueue_listing(item.id)
        return batch

    # --------------------------------------------------------------- listing
    def run_listing(self, item_id: int) -> None:
        item = self.repo.get_item(item_id)
        resume_old_window = self.settings.page_injection and item.status is ItemStatus.SCRAPING
        if item.status is not ItemStatus.PLANNED and not resume_old_window:
            return
        cat = self.repo.get_category(item.category_id)
        if self.settings.page_injection:
            total = cat.total_pages
            for number in range(item.start_page, item.end_page + 1):
                advertised, end = collect_page(self.repo, self.store, cat, number,
                                               self.fetcher.scrape_listing_products)
                if resume_old_window:
                    # Old queued rows can disappear from the listing between runs.
                    for pending in self.repo.pending_products(cat.id, number, number):
                        self.repo.mark_product_failed(cat.id, pending.product_id,
                                                      "Previously listed product absent on resumed page")
                total = advertised or total
                if end and not resume_old_window:
                    break
            if not resume_old_window:
                self.repo.mark_item_listed(item_id, number, end, total)
            self._advance(item_id)
            return
        base = base_of(cat.url)

        effective_end, reached_end, total = item.start_page - 1, False, cat.total_pages
        try:
            for page in range(item.start_page, item.end_page + 1):
                if self.repo.listing_page_done(cat.id, page):    # resume after a crash
                    effective_end = page
                    continue
                parsed = self.listing_parser.parse(
                    self.fetcher.fetch(with_page(cat.url, page)), base, page)
                total = parsed.total_pages or total
                if page == item.start_page == 1 and not parsed.cards:
                    raise ParseError(f"no products on first page of {cat.slug}")
                new = self.repo.save_listing_page(cat.id, page, parsed.cards)
                if not parsed.cards or new == 0:                 # past the end (empty/repeated page)
                    reached_end = True
                    break
                effective_end = page
                if total and page >= total:
                    reached_end = True
                    break
        except ParseError as e:
            self.fail_listing(item_id, str(e))
            return

        self.repo.mark_item_listed(item_id, effective_end, reached_end, total)
        for p in self.repo.pending_products(cat.id, item.start_page, effective_end):
            self.dispatcher.enqueue_product(cat.id, p.product_id)
        self._advance(item_id)                                   # completes at once if nothing pending

    def fail_listing(self, item_id: int, reason: str) -> None:
        log.warning("listing item %s failed: %s", item_id, reason)
        if self.repo.fail_item(item_id, reason).batch_finished:
            self.dispatcher.enqueue_tick()

    # --------------------------------------------------------------- product
    def run_product(self, category_id: int, product_id: str) -> None:
        product = self.repo.get_product(category_id, product_id)
        if product is None or product.status is not ProductStatus.PENDING:   # idempotent
            return
        if self.settings.page_injection:
            item = self.repo.item_for_page(category_id, product.listing_page)
            if item and item.status in (ItemStatus.PLANNED, ItemStatus.SCRAPING):
                self.dispatcher.enqueue_listing(item.id)
            return
        cat = self.repo.get_category(category_id)
        if self.settings.category_tabs:
            page = self.fetcher.fetch_product(product.url, category_url=cat.url)
        else:
            page = self.fetcher.fetch_product(product.url)
        try:
            md = self.renderer.render(page.html, product, cat.url, base_of(product.url), who_uses=page.who_uses)
        except ParseError as e:
            self.fail_product(category_id, product_id, str(e))
            return
        path = self.store.save(cat.slug, product, md)
        self.repo.mark_product_done(category_id, product_id, path)
        self._after_product(product.category_id, product.listing_page)

    def fail_product(self, category_id: int, product_id: str, reason: str) -> None:
        log.warning("product %s/%s failed: %s", category_id, product_id, reason)
        product = self.repo.get_product(category_id, product_id)
        self.repo.mark_product_failed(category_id, product_id, reason)
        if product:
            self._after_product(category_id, product.listing_page)

    # --------------------------------------------------------------- helpers
    def _after_product(self, category_id: int, listing_page: int) -> None:
        item = self.repo.item_for_page(category_id, listing_page)
        if item:
            self._advance(item.id)

    def _advance(self, item_id: int) -> None:
        if self.repo.complete_item_if_ready(item_id).batch_finished:
            self.dispatcher.enqueue_tick()                       # -> next batch / next round
