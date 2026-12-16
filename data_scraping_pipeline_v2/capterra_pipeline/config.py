"""Central, immutable configuration (12-factor: everything overridable via env vars)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    # storage
    db_path: str = "data/pipeline.db"
    database_url: str = ""  # Set to use PostgreSQL instead of the local SQLite state store.
    output_dir: str = "output"
    # Celery / Redis
    broker_url: str = "redis://localhost:6379/0"
    backend_url: str = "redis://localhost:6379/1"
    staging_url: str = "redis://localhost:6379/2"  # durable, non-expiring page payloads
    embedding_queue: str = "embeddings"
    embedding_task_name: str = "app_catalog.embed_product_features"
    embedding_tasks_enabled: bool = True
    # scheduling (persisted in DB at `init`, so a restart can never change the plan mid-run)
    batch_size: int = 2            # categories processed together
    pages_per_window: int = 3      # listing pages scraped per category per round
    # politeness
    product_rate: str = "10/m"     # Celery rate limit for product tasks
    delay_min: float = 2.0
    delay_max: float = 5.0
    product_concurrency: int = 1   # concurrent in-tab product fetches per listing page (keep low, e.g. 2-4)
    category_concurrency: int = 5  # category pages in parallel; override with CATEGORY_CONCURRENCY
    # resilience
    max_retries: int = 5
    retry_backoff_base: int = 60   # seconds; doubles each retry
    site_cooldown_seconds: int = 5     # brief pause after a 403/429, then continue the sweep
    scheduler_poll_seconds: int = 60
    category_failure_limit: int = 3
    headless: bool = True
    browser_executable: str = ""
    fetch_listings_in_tab: bool = False
    category_tabs: bool = False
    page_injection: bool = True
    category_wait_min: float = 2.0
    category_wait_max: float = 3.0
    extract_charts: bool = True    # read the 'Who uses' charts (adds ~10 s per product); EXTRACT_CHARTS=0 to skip

    @classmethod
    def from_env(cls) -> "Settings":
        d = cls()

        def get(name: str, default):
            raw = os.getenv(name.upper())
            if raw is None:
                return default
            if isinstance(default, bool):
                return raw not in ("0", "false", "False", "")
            return type(default)(raw)

        return cls(**{f: get(f, getattr(d, f)) for f in d.__dataclass_fields__})
