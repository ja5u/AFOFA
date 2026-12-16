"""Composition root: the only place where concrete classes are wired together."""
from __future__ import annotations

from .config import Settings
from .infra.db import Database
from .infra.dispatch import Dispatcher
from .infra.fetcher import Fetcher, PlaywrightFetcher
from .infra.repository import SqliteStateRepository
from .infra.storage import MarkdownStore
from .scraping.listing_parser import ListingParser
from .scraping.product_renderer import ProductMarkdownRenderer
from .services.orchestrator import Orchestrator


def build_repository(settings: Settings):
    if settings.database_url:
        from .infra.postgres_db import PostgresDatabase
        from .infra.postgres_repository import PostgresStateRepository
        db = PostgresDatabase(settings.database_url)
        db.init_schema()
        return PostgresStateRepository(db, settings.category_failure_limit)
    db = Database(settings.db_path)
    db.init_schema()
    return SqliteStateRepository(db, settings.category_failure_limit)


def build_orchestrator(settings: Settings, dispatcher: Dispatcher,
                       fetcher: Fetcher | None = None) -> Orchestrator:
    if settings.database_url:
        raise RuntimeError("The PostgreSQL backend currently runs through the page-injection scheduler. "
                           "Set PAGE_INJECTION=1 or clear DATABASE_URL to use the legacy SQLite pipeline.")
    return Orchestrator(
        repo=build_repository(settings),
        fetcher=fetcher or PlaywrightFetcher(settings),
        listing_parser=ListingParser(),
        renderer=ProductMarkdownRenderer(),
        store=MarkdownStore(settings.output_dir),
        dispatcher=dispatcher,
        settings=settings,
    )
