"""Domain entities. Plain dataclasses: no I/O, no framework imports."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class CategoryStatus(str, Enum):
    ACTIVE = "ACTIVE"
    EXHAUSTED = "EXHAUSTED"     # every listing page has been scraped
    FAILED = "FAILED"           # quarantined after repeated failures


class BatchStatus(str, Enum):
    RUNNING = "RUNNING"
    DONE = "DONE"


class ItemStatus(str, Enum):
    PLANNED = "PLANNED"         # window chosen, listing not fetched yet
    SCRAPING = "SCRAPING"       # listing done, product pages in progress
    DONE = "DONE"
    FAILED = "FAILED"


class ProductStatus(str, Enum):
    PENDING = "PENDING"
    DONE = "DONE"
    FAILED = "FAILED"


@dataclass(frozen=True)
class Category:
    id: int
    slug: str
    url: str
    position: int               # stable order from the category input file
    next_page: int              # cursor: first listing page not yet scraped
    total_pages: int | None
    status: CategoryStatus
    failures: int


@dataclass(frozen=True)
class Window:
    """A slice of listing pages [start_page, end_page] of one category."""
    category_id: int
    start_page: int
    end_page: int


@dataclass(frozen=True)
class BatchItem:
    id: int
    batch_id: int
    category_id: int
    start_page: int
    end_page: int
    status: ItemStatus
    reached_end: bool


@dataclass(frozen=True)
class Batch:
    id: int
    status: BatchStatus
    items: tuple[BatchItem, ...] = ()


@dataclass(frozen=True)
class ProductCard:
    """What a listing page tells us about a product."""
    product_id: str
    slug: str
    name: str
    url: str
    listing_page: int
    rating: str = ""
    review_count: str = ""
    recommend_pct: str = ""
    shortlist: str = ""
    description: str = ""


@dataclass(frozen=True)
class Product:
    category_id: int
    product_id: str
    slug: str
    name: str
    url: str
    listing_page: int
    listing_rating: str
    listing_review_count: str
    recommend_pct: str
    shortlist: str
    description: str
    status: ProductStatus
    attempts: int
    file_path: str | None
    error: str | None


@dataclass(frozen=True)
class Completion:
    item_done: bool
    batch_finished: bool        # True exactly once per batch -> triggers the next tick


@dataclass(frozen=True)
class ProductPage:
    """What the browser returns for one product page."""
    html: str
    who_uses: dict | None = None    # chart data read from the live page; None = extraction not attempted
