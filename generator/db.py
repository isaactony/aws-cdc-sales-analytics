"""Load the generated tables into Postgres. Works for the local container and for RDS."""

import os
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

from generator.backfill import COLUMNS

LOCAL_URL = "postgresql://shop:local_only@localhost:5433/shop"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres"}


def url() -> str:
    return os.environ.get("DATABASE_URL", LOCAL_URL)


def is_local(database_url: str) -> bool:
    return urlsplit(database_url).hostname in LOCAL_HOSTS


def connect(database_url: str | None = None) -> psycopg.Connection:
    options = "-c search_path=shop -c timezone=UTC"
    return psycopg.connect(database_url or url(), options=options, autocommit=True)


def load(conn: psycopg.Connection, tables: dict[str, list[tuple]]) -> None:
    """Replace the whole shop schema in one transaction."""
    with conn.transaction():
        conn.execute(Path(__file__).with_name("schema.sql").read_text())
        for table, columns in COLUMNS.items():
            with conn.cursor().copy(f"copy shop.{table} ({', '.join(columns)}) from stdin") as copy:
                for row in tables[table]:
                    copy.write_row(row)
            if table != "inventory":
                key = columns[0]
                conn.execute(
                    f"select setval(pg_get_serial_sequence('shop.{table}', '{key}'), max({key})) from shop.{table}"
                )
    conn.execute("analyze")


def read(conn: psycopg.Connection) -> dict[str, list[tuple]]:
    return {
        table: conn.execute(f"select {', '.join(columns)} from shop.{table} order by 1").fetchall()
        for table, columns in COLUMNS.items()
    }
