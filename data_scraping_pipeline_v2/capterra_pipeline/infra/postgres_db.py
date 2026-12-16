"""PostgreSQL connection and five-table schema initialization."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path


SCHEMA_PATH = Path(__file__).with_name("postgres_schema.sql")


class PostgresDatabase:
    def __init__(self, dsn: str):
        if not dsn:
            raise ValueError("DATABASE_URL must contain a PostgreSQL connection string")
        self.dsn = dsn

    def _connect(self):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("PostgreSQL support requires psycopg[binary]; install requirements.txt") from exc
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=10)

    def init_schema(self) -> None:
        statements = [statement.strip() for statement in SCHEMA_PATH.read_text(encoding="utf-8").split(";")
                      if statement.strip()]
        with self._connect() as conn:
            for statement in statements:
                conn.execute(statement)

    @contextmanager
    def tx(self):
        conn = self._connect()
        try:
            with conn.transaction():
                yield conn
        finally:
            conn.close()
