"""SQLite connection + schema. Swap for Postgres by re-implementing `Database`/repository."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT NOT NULL UNIQUE,
    url         TEXT NOT NULL,
    position    INTEGER NOT NULL,
    next_page   INTEGER NOT NULL DEFAULT 1,
    total_pages INTEGER,
    status      TEXT NOT NULL DEFAULT 'ACTIVE',
    failures    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS batches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS batch_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id    INTEGER NOT NULL REFERENCES batches(id),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    start_page  INTEGER NOT NULL,
    end_page    INTEGER NOT NULL,
    status      TEXT NOT NULL,
    reached_end INTEGER NOT NULL DEFAULT 0,
    UNIQUE (batch_id, category_id)
);
CREATE TABLE IF NOT EXISTS listing_pages (
    category_id   INTEGER NOT NULL REFERENCES categories(id),
    page          INTEGER NOT NULL,
    product_count INTEGER NOT NULL,
    fetched_at    TEXT NOT NULL,
    PRIMARY KEY (category_id, page)
);
CREATE TABLE IF NOT EXISTS products (
    category_id          INTEGER NOT NULL REFERENCES categories(id),
    product_id           TEXT NOT NULL,
    slug                 TEXT NOT NULL,
    name                 TEXT NOT NULL,
    url                  TEXT NOT NULL,
    listing_page         INTEGER NOT NULL,
    listing_rating       TEXT NOT NULL DEFAULT '',
    listing_review_count TEXT NOT NULL DEFAULT '',
    recommend_pct        TEXT NOT NULL DEFAULT '',
    shortlist            TEXT NOT NULL DEFAULT '',
    description          TEXT NOT NULL DEFAULT '',
    status               TEXT NOT NULL DEFAULT 'PENDING',
    attempts             INTEGER NOT NULL DEFAULT 0,
    file_path            TEXT,
    error                TEXT,
    PRIMARY KEY (category_id, product_id)
);
CREATE INDEX IF NOT EXISTS idx_products_window
    ON products (category_id, listing_page, status);
CREATE TABLE IF NOT EXISTS page_attempts (
    id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL REFERENCES categories(id),
    page INTEGER NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
    status TEXT NOT NULL, discovered INTEGER, saved INTEGER, total_pages INTEGER,
    reached_end INTEGER, error TEXT
);
CREATE INDEX IF NOT EXISTS idx_page_attempts ON page_attempts(category_id,page,id);
CREATE TABLE IF NOT EXISTS page_attempt_products (
    attempt_id INTEGER NOT NULL REFERENCES page_attempts(id), product_id TEXT NOT NULL,
    PRIMARY KEY(attempt_id, product_id)
);
CREATE TABLE IF NOT EXISTS crawl_passes (
    id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL REFERENCES categories(id),
    kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ACTIVE', started_at TEXT NOT NULL,
    total_pages INTEGER, finished_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS active_category_pass ON crawl_passes(category_id) WHERE status='ACTIVE';
CREATE INDEX IF NOT EXISTS category_pass_history ON crawl_passes(category_id,id);
CREATE TABLE IF NOT EXISTS crawl_pages (
    pass_id INTEGER NOT NULL REFERENCES crawl_passes(id), page INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING', tries INTEGER NOT NULL DEFAULT 0,
    retry_at TEXT, error TEXT, PRIMARY KEY(pass_id,page)
);
CREATE TABLE IF NOT EXISTS pass_products (
    pass_id INTEGER NOT NULL REFERENCES crawl_passes(id), product_id TEXT NOT NULL,
    PRIMARY KEY(pass_id,product_id)
);
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(SCHEMA)
            conn.execute("BEGIN IMMEDIATE")
            if "pass_id" not in {row["name"] for row in conn.execute("PRAGMA table_info(page_attempts)")}:
                conn.execute("ALTER TABLE page_attempts ADD COLUMN pass_id INTEGER REFERENCES crawl_passes(id)")
            conn.execute("CREATE INDEX IF NOT EXISTS attempt_by_pass ON page_attempts(pass_id,page,id)")
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def tx(self):
        """One short, serialised write transaction (BEGIN IMMEDIATE = no lost updates)."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
