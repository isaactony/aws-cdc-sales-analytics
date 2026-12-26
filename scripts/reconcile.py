"""Compare every column of every row in Postgres with the silver layer. Stop writing to the shop first."""

import os
import sys
import time
from datetime import UTC, datetime

import duckdb

from generator import db
from generator.backfill import COLUMNS

SOLD = "status in ('paid', 'shipped', 'delivered')"


def _same(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return value


def _rows(cursor) -> dict:
    return {row[0]: tuple(map(_same, row)) for row in cursor.fetchall()}


def compare(source, warehouse) -> list[dict]:
    report = []
    for table, columns in COLUMNS.items():
        names = ", ".join(columns)
        want = _rows(source.execute(f"select {names} from shop.{table}"))
        have = _rows(warehouse.execute(f"select {names} from silver.int_{table}_current where not is_deleted"))
        report.append(
            {
                "table": table,
                "source": len(want),
                "target": len(have),
                "missing": len(want.keys() - have.keys()),
                "extra": len(have.keys() - want.keys()),
                "different": sum(want[k] != have[k] for k in want.keys() & have.keys()),
            }
        )
    return report


def revenue(source, warehouse) -> tuple:
    want = source.execute(f"select sum(total_amount) from shop.orders where {SOLD}").fetchone()[0]
    have = warehouse.execute("select sum(revenue) from gold.mart_daily_sales").fetchone()[0]
    return want, have


def save(warehouse, report: list[dict]) -> None:
    """Keep the result, so the dashboard can show when the last check ran and what it found."""
    now = time.time_ns() // 1000
    warehouse.executemany(
        "insert into bronze.reconciliation values (?, ?, ?, ?, ?, ?, ?)", [(now, *row.values()) for row in report]
    )


def show(title: str, report: list[dict], want, have) -> bool:
    print(title)
    print(f"{'table':<13}{'Postgres':>10}{'silver':>10}{'missing':>9}{'extra':>7}{'different':>11}")
    for r in report:
        print(
            f"{r['table']:<13}{r['source']:>10,}{r['target']:>10,}"
            f"{r['missing']:>9,}{r['extra']:>7,}{r['different']:>11,}"
        )
    print(f"\nrevenue in Postgres  KES {want:>16,.2f}\nrevenue in gold      KES {have:>16,.2f}")
    good = want == have and not any(r["missing"] or r["extra"] or r["different"] for r in report)
    print("\nEverything matches" if good else "\nThey do NOT match")
    return good


def main() -> None:
    path = os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb")
    with db.connect() as source, duckdb.connect(path) as warehouse:
        report = compare(source, warehouse)
        want, have = revenue(source, warehouse)
        save(warehouse, report)
    sys.exit(not show("LOCAL reconciliation, Postgres against the warehouse", report, want, have))


if __name__ == "__main__":
    main()
