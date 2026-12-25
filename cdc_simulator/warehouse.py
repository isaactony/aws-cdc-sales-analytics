"""Stand in for Kinesis, Firehose and S3 on a laptop: number the records, transform them, append to bronze."""

import json
import tempfile
import time
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

import duckdb

from transform.bronze import COLUMNS, TABLES, BadRecord, to_bronze

DUCKDB_TYPES = {"string": "varchar", "bigint": "bigint"}


def create(warehouse: duckdb.DuckDBPyConnection) -> None:
    """Start with empty bronze tables, as every new full load must."""
    columns = ", ".join(f"{name} {DUCKDB_TYPES[kind]}" for name, kind in COLUMNS.items())
    warehouse.execute("create schema if not exists bronze")
    for table in TABLES:
        warehouse.execute(f"create or replace table bronze.{table} ({columns})")


def append(warehouse: duckdb.DuckDBPyConnection, records: Iterable[bytes]) -> dict[str, int]:
    """Deliver records in the order given. Returns how many rows each table got, and how many failed."""
    counts: dict[str, int] = defaultdict(int)
    first = time.time_ns()
    kinds = "{" + ", ".join(f"{name}: '{DUCKDB_TYPES[kind]}'" for name, kind in COLUMNS.items()) + "}"
    with tempfile.TemporaryDirectory() as folder:
        files = {table: (Path(folder) / f"{table}.jsonl").open("w") for table in TABLES}
        for n, raw in enumerate(records):
            now = time.time_ns() // 1000
            try:
                result = to_bronze(raw, sequence=str(first + n), arrival_us=now, now_us=now)
            except BadRecord:
                counts["failed"] += 1
                continue
            if result:
                table, row = result
                files[table].write(json.dumps(row) + "\n")
                counts[table] += 1
        for table, file in files.items():
            file.close()
            if counts[table]:
                warehouse.execute(
                    f"insert into bronze.{table} select {', '.join(COLUMNS)}"
                    f" from read_json('{file.name}', format = 'newline_delimited', columns = {kinds})"
                )
    return dict(counts)
