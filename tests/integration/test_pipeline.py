"""Postgres to gold on a small shop: load, live changes, then duplicates, late events and broken records."""

import os
import random
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from cdc_simulator import capture, warehouse
from generator import backfill, db, live
from scripts.reconcile import compare, revenue

pytestmark = pytest.mark.integration


def dbt(path, *arguments):
    command = [str(Path(sys.executable).with_name("dbt")), *arguments, "--project-dir", "dbt", "--profiles-dir", "dbt"]
    target = str(path.parent / "target")
    env = os.environ | {"DUCKDB_PATH": str(path), "DBT_TARGET_PATH": target, "DBT_LOG_PATH": str(path.parent / "logs")}
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]


def gold(path):
    """Every silver and gold table, without the columns that say when or in which copy a row arrived."""
    with duckdb.connect(str(path), read_only=True) as conn:
        tables = conn.execute(
            "select table_schema, table_name from information_schema.tables"
            " where table_schema in ('silver', 'gold') order by 1, 2"
        ).fetchall()
        steady = "columns(lambda c: c not in ('ingested_at_us', 'kinesis_sequence'))"
        return {
            f"{schema}.{name}": sorted(map(repr, conn.execute(f"select {steady} from {schema}.{name}").fetchall()))
            for schema, name in tables
        }


@pytest.fixture(scope="module")
def pipeline(database_server, tmp_path_factory):
    path = tmp_path_factory.mktemp("warehouse") / "shop.duckdb"
    small = backfill.build(seed=5, days=300, n_customers=900, n_products=60, n_orders=3000)[0]
    with database_server("shop_pipeline_test") as source:
        db.load(source, small)
        capture.start(source)
        try:
            with duckdb.connect(str(path)) as target:
                warehouse.create(target)
                warehouse.append(target, map(capture.to_bytes, capture.full_load(source)))
            dbt(path, "build")
            live.run(source, seed=3, rate=10_000, events=400, quiet=True)
            events = [capture.to_bytes(m) for m in capture.changes(source)]
            # Deliver the second half first, repeat a fifth of the events, and slip in some rubbish
            half = len(events) // 2
            shuffle = random.Random(1)
            late, early = events[:half], events[half:]
            shuffle.shuffle(early)
            batches = [[*early, b"{broken", b"{}"], [*late, *shuffle.sample(events, len(events) // 5)]]
            failed = 0
            for batch in batches:
                with duckdb.connect(str(path)) as target:
                    failed += warehouse.append(target, batch).get("failed", 0)
                dbt(path, "run")
            dbt(path, "test")
            yield source, path, events, failed
        finally:
            capture.stop(source)


def test_silver_matches_postgres_exactly(pipeline):
    source, path, *_ = pipeline
    with duckdb.connect(str(path), read_only=True) as target:
        for row in compare(source, target):
            assert row["source"] == row["target"]
            assert (row["missing"], row["extra"], row["different"]) == (0, 0, 0), row
        want, have = revenue(source, target)
    assert want == have


def test_the_test_really_included_deletes_and_duplicates(pipeline):
    _, path, events, failed = pipeline
    assert failed == 2
    with duckdb.connect(str(path), read_only=True) as target:
        copies, distinct = target.execute(
            "select count(*), count(distinct event_id) from bronze.orders where operation <> 'load'"
        ).fetchone()
        deleted = target.execute("select count(*) from silver.int_orders_current where is_deleted").fetchone()[0]
    assert copies > distinct
    assert deleted > 0
    assert len(events) > 500


def test_history_keeps_every_customer_move(pipeline):
    _, path, *_ = pipeline
    with duckdb.connect(str(path), read_only=True) as target:
        moves = target.execute(
            "select count(distinct event_id) from bronze.customers where operation = 'update'"
        ).fetchone()[0]
        versions = target.execute("select count(*) from gold.dim_customers where version_number > 1").fetchone()[0]
    assert moves == versions > 0


def test_a_full_rebuild_gives_the_same_answer(pipeline):
    """Last, because it replaces the incremental tables."""
    _, path, *_ = pipeline
    before = gold(path)
    dbt(path, "run", "--full-refresh")
    after = gold(path)
    assert before.keys() == after.keys()
    for table in before:
        assert before[table] == after[table], table
