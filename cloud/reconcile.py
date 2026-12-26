"""Compare RDS with silver on Athena, row by row, with the same rules as the local check."""

import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import duckdb

from cloud import aws
from generator.backfill import COLUMNS
from scripts import reconcile

KINDS = {"numeric": "decimal(12, 2)", "text": "varchar", "timestamp with time zone": "timestamp"}


def kinds(conn, table: str) -> dict[str, str]:
    found = conn.execute(
        "select column_name, data_type from information_schema.columns where table_schema = 'shop' and table_name = %s",
        (table,),
    )
    return {name: KINDS.get(kind, kind) for name, kind in found if name in COLUMNS[table]}


def copy_silver(conn, folder: str) -> duckdb.DuckDBPyConnection:
    """Bring silver to the laptop, typed as Postgres types it, so the local comparison can run unchanged."""
    copy = duckdb.connect()
    copy.execute("create schema silver; create schema gold")
    aws.bucket(), aws.client("athena"), aws.client("s3")  # made once here, then shared by the threads

    def fetch(table: str):
        names = ", ".join(COLUMNS[table])
        return aws.download(f"select {names}, is_deleted from {aws.SILVER}.int_{table}_current", folder, table)

    with ThreadPoolExecutor(8) as pool:
        paths = dict(zip(COLUMNS, pool.map(fetch, COLUMNS), strict=True))
    for table, columns in COLUMNS.items():
        path = paths[table]
        types = kinds(conn, table)
        spec = ", ".join(f"'{c}': '{types[c]}'" for c in columns) + ", 'is_deleted': 'boolean'"
        copy.execute(
            f"create table silver.int_{table}_current as"
            f" select * from read_csv('{path}', header = true, columns = {{{spec}}})"
        )
    total = aws.query(f"select cast(sum(revenue) as varchar) as revenue from {aws.GOLD}.mart_daily_sales")[0]["revenue"]
    copy.execute("create table gold.mart_daily_sales as select cast(? as decimal(18, 2)) as revenue", (total,))
    return copy


def main() -> bool:
    with aws.database() as conn, tempfile.TemporaryDirectory() as folder:
        warehouse = copy_silver(conn, folder)
        report = reconcile.compare(conn, warehouse)
        want, have = reconcile.revenue(conn, warehouse)
    now = time.time_ns() // 1000
    values = ", ".join(
        f"({now}, '{r['table']}', {r['source']}, {r['target']}, {r['missing']}, {r['extra']}, {r['different']})"
        for r in report
    )
    aws.execute(f"insert into {aws.BRONZE}.reconciliation values {values}")
    good = reconcile.show("AWS reconciliation, RDS against Athena", report, want, have)
    aws.save("reconciliation", {"matches": good, "tables": report, "revenue_source": want, "revenue_gold": have})
    return good
