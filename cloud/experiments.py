"""Phases 5 to 7: follow two changes, break the pipeline six ways, and time it. Every number saved is measured."""

import json
import math
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta

from cloud import aws, pipeline
from generator import live
from transform.bronze import TABLES


def dbt(*arguments: str) -> None:
    result = subprocess.run([sys.executable, "-m", "cloud", "dbt", *arguments], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stdout[-3000:])


def now_us(conn) -> int:
    return conn.execute("select (extract(epoch from clock_timestamp()) * 1000000)::bigint").fetchone()[0]


# ---- Phase 5: one update and one delete, seen at every hop ----


def _bronze_events(table: str, key: str, value: int, since: int) -> list[dict]:
    return aws.query(
        f"select operation, commit_ts_us, kinesis_arrival_us, ingested_at_us, payload, before_payload"
        f" from {aws.BRONZE}.{table} where commit_ts_us >= {since}"
        f" and json_extract_scalar(coalesce(before_payload, payload), '$.{key}') = '{value}' order by commit_ts_us"
    )


def trace() -> bool:
    with aws.database() as conn:
        since = now_us(conn)
        product, price = conn.execute(
            "select product_id, unit_price from shop.products where is_active order by 1 limit 1"
        ).fetchone()
        conn.execute(
            "update shop.products set unit_price = unit_price + 10, updated_at = now() where product_id = %s",
            (product,),
        )
        customer = conn.execute(
            "select customer_id from shop.customers c where not exists"
            " (select 1 from shop.orders o where o.customer_id = c.customer_id) order by 1 limit 1"
        ).fetchone()[0]
        conn.execute("delete from shop.customers where customer_id = %s", (customer,))
        aws.drain(conn)
    update = _bronze_events("products", "product_id", product, since)
    delete = _bronze_events("customers", "customer_id", customer, since)
    dbt("run")
    silver_update = aws.query(
        f"select cast(unit_price as varchar) as unit_price, cast(is_deleted as varchar) as is_deleted"
        f" from {aws.SILVER}.int_products_current where product_id = {product}"
    )
    history = aws.query(
        f"select version_number, cast(unit_price as varchar) as unit_price, cast(valid_from as varchar) as valid_from,"
        f" cast(valid_to as varchar) as valid_to, cast(is_current as varchar) as is_current"
        f" from {aws.GOLD}.dim_products where product_id = {product} order by valid_from"
    )
    silver_delete = aws.query(
        f"select operation, cast(is_deleted as varchar) as is_deleted from {aws.SILVER}.int_customers_current"
        f" where customer_id = {customer}"
    )
    result = {
        "update": {
            "row": f"products {product}",
            "price_before": price,
            "price_after": price + 10,
            "bronze": update,
            "silver": silver_update,
            "gold_history": history,
        },
        "delete": {"row": f"customers {customer}", "bronze": delete, "silver": silver_delete},
    }
    good = (
        bool(update and delete)
        and update[0]["operation"] == "update"
        and delete[0]["operation"] == "delete"
        and float(silver_update[0]["unit_price"]) == float(price + 10)
        and silver_delete[0]["is_deleted"] == "true"
        and len(history) >= 2
    )
    print(json.dumps(result, indent=2, default=str))
    aws.save("trace", result | {"passed": good})
    return good


# ---- Phase 6: six ways to break it ----


def _put(records: list[bytes]) -> None:
    stream = aws.outputs("pipeline")["stream_name"]
    entries = [{"Data": r, "PartitionKey": "replay"} for r in records]
    for i in range(0, len(entries), 100):
        answer = aws.client("kinesis").put_records(StreamName=stream, Records=entries[i : i + 100])
        if answer["FailedRecordCount"]:
            raise RuntimeError("Kinesis refused some of the test records")


def read_stream(since: datetime) -> list[bytes]:
    """The real records DMS put on the stream."""
    kinesis, stream = aws.client("kinesis"), aws.outputs("pipeline")["stream_name"]
    shard = kinesis.list_shards(StreamName=stream)["Shards"][0]["ShardId"]
    place = kinesis.get_shard_iterator(
        StreamName=stream, ShardId=shard, ShardIteratorType="AT_TIMESTAMP", Timestamp=since
    )["ShardIterator"]
    records = []
    for _ in range(100):
        answer = kinesis.get_records(ShardIterator=place, Limit=1000)
        records += [r["Data"] for r in answer["Records"]]
        place = answer["NextShardIterator"]
        if not answer["MillisBehindLatest"]:
            break
        time.sleep(0.3)
    return records


def _is_change(raw: bytes) -> bool:
    try:
        meta = json.loads(raw)["metadata"]
    except (ValueError, KeyError):
        return False
    return meta.get("table-name") in TABLES and meta.get("operation") in ("insert", "update", "delete")


def _duplicates() -> int:
    return sum(c["records"] - c["events"] for c in pipeline.bronze_counts().values())


def reliability() -> bool:
    checks: dict[str, dict] = {}
    began = datetime.now(UTC)
    with aws.database() as conn:
        print("1. A busy shop, so there are real records to replay", flush=True)
        live.run(conn, seed=11, rate=10, events=80, quiet=True)
        aws.drain(conn)
        real = [r for r in read_stream(began) if _is_change(r)]

        print("2. The same 100 records delivered again", flush=True)
        before = _duplicates()
        _put(real[:100])

        print("3. An old event that arrives after a newer one", flush=True)
        product = conn.execute("select max(product_id) - 1 from shop.inventory").fetchone()[0]
        conn.execute("update shop.inventory set updated_at = now() where product_id = %s", (product,))
        aws.drain(conn)
        newest = json.loads(
            next(
                r
                for r in reversed(read_stream(began))
                if _is_change(r)
                and json.loads(r)["metadata"]["table-name"] == "inventory"
                and json.loads(r)["data"].get("product_id") == product
            )
        )
        stale = json.loads(json.dumps(newest))
        at = datetime.fromisoformat(newest["metadata"]["commit-timestamp"]) - timedelta(minutes=1)
        stale["metadata"]["commit-timestamp"] = at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        stale["data"]["quantity_on_hand"] = 999_999
        _put([json.dumps(stale).encode()])

        print("4. Broken records", flush=True)
        _put([b"this is not json", b'{"data": {"order_id": 1}}', b'{"metadata": {"table-name": "nowhere"}}'])

        print("5. A new column in the source", flush=True)
        conn.execute("alter table shop.customers add column if not exists loyalty_tier text")
        member = conn.execute("select max(customer_id) - 1 from shop.customers").fetchone()[0]
        member = conn.execute(
            "update shop.customers set loyalty_tier = 'gold', updated_at = now()"
            " where customer_id = (select max(customer_id) from shop.customers where customer_id <= %s)"
            " returning customer_id",
            (member,),
        ).fetchone()[0]
        column_added = now_us(conn)
        aws.drain(conn)

        print("6. DMS stopped while the shop keeps selling", flush=True)
        pipeline.stop()
        while_down = live.run(conn, seed=12, rate=20, events=60, quiet=True)
        down_until = now_us(conn)
        behind = max(aws.newest_commits().values())
        pipeline.start("resume-processing")
        aws.drain(conn)
        deleted_orders = [
            json.loads(r)["metadata"].get("partition-key-value") or json.loads(r)["data"].get("order_id")
            for r in read_stream(began)
            if _is_change(r)
            and json.loads(r)["metadata"]["table-name"] == "orders"
            and json.loads(r)["metadata"]["operation"] == "delete"
        ]

    print("Building silver and gold, then checking", flush=True)
    failures = aws.wait_until("broken records in S3", pipeline.copy_failures, minutes=10, every=20)
    dbt("run")
    replayed = _duplicates() - before
    checks["duplicates"] = {"sent_again": 100, "extra_copies_in_bronze": replayed, "passed": replayed >= 100}
    stock = aws.query(
        f"select cast(quantity_on_hand as varchar) as n from {aws.SILVER}.int_inventory_current"
        f" where product_id = {product}"
    )[0]["n"]
    stale_in_bronze = aws.query(
        f"select count(*) as n from {aws.BRONZE}.inventory"
        f" where json_extract_scalar(payload, '$.quantity_on_hand') = '999999'"
    )[0]["n"]
    checks["out_of_order"] = {
        "stale_rows_in_bronze": int(stale_in_bronze),
        "stock_in_silver": int(stock),
        "passed": int(stale_in_bronze) == 1 and stock != "999999",
    }
    kept = aws.query(
        f"select count(*) as events,"
        f" count_if(json_extract_scalar(coalesce(before_payload, payload), '$.total_amount') is not null)"
        f" as with_amount from {aws.BRONZE}.orders where operation = 'delete'"
    )[0]
    gone = aws.query(f"select count(*) as n from {aws.SILVER}.int_orders_current where is_deleted")[0]["n"]
    checks["deletes"] = {
        "delete_records_seen": len(deleted_orders),
        "delete_events_in_bronze": int(kept["events"]),
        "still_carrying_the_amount": int(kept["with_amount"]),
        "marked_deleted_in_silver": int(gone),
        "passed": int(gone) > 0 and kept["events"] == kept["with_amount"],
    }
    tier = aws.query(
        f"select json_extract_scalar(payload, '$.loyalty_tier') as tier from {aws.BRONZE}.customers"
        f" where operation = 'update' and json_extract_scalar(payload, '$.customer_id') = '{member}'"
        f" and commit_ts_us > {column_added - 60_000_000} order by commit_ts_us desc limit 1"
    )
    checks["new_column"] = {
        "value_in_bronze": tier[0]["tier"] if tier else None,
        "row_arrived": bool(tier),
        "passed": bool(tier) and tier[0]["tier"] == "gold",
    }
    checks["malformed"] = {"kept_in_s3": failures, "passed": sum(failures.values()) >= 3}
    caught_up = min(aws.newest_commits().values())
    checks["restart"] = {
        "changes_written_while_down": while_down.writes.total(),
        "bronze_was_behind": behind < down_until,
        "caught_up": caught_up > down_until,
        "passed": behind < down_until < caught_up,
    }
    for name, check in checks.items():
        print(f"{'PASS' if check['passed'] else 'FAIL'}  {name:<14}{json.dumps(check)}")
    aws.save("reliability", checks)
    return all(c["passed"] for c in checks.values())


# ---- Phase 7: how long a sale takes to show up ----


def percentile(values: list[float], share: float) -> float:
    """The nearest-rank percentile: always a time that was really measured."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def summary(values: list[float]) -> dict:
    return {
        "commits": len(values),
        "p50_seconds": round(percentile(values, 0.50), 1),
        "p95_seconds": round(percentile(values, 0.95), 1),
        "max_seconds": round(max(values), 1),
    }


def _visible_after(since: int) -> dict[str, tuple[int, int]]:
    """Each marked event's commit time, and the time of the first table snapshot that holds it."""
    snapshots = aws.query(
        f"select snapshot_id, cast(to_unixtime(committed_at) * 1000000 as bigint) as at"
        f' from "{aws.BRONZE}"."inventory$snapshots" where to_unixtime(committed_at) * 1000000 >= {since} order by 2'
    )
    first: dict[str, tuple[int, int]] = {}
    for snapshot in snapshots:
        rows = aws.query(
            f"select event_id, commit_ts_us from {aws.BRONZE}.inventory for version as of {snapshot['snapshot_id']}"
            f" where commit_ts_us >= {since}"
        )
        for row in rows:
            first.setdefault(row["event_id"], (int(row["commit_ts_us"]), int(snapshot["at"])))
    return first


def latency(commits: int = 240, every: float = 1.0) -> bool:
    """One small commit a second, each to a different product. dbt runs back to back until all are in gold."""
    import threading

    aws.dbt_env()  # fetch the Terraform outputs before the clock starts
    problems: list[Exception] = []
    finished = threading.Event()

    def write() -> None:
        try:
            with aws.database() as conn:
                ids = [r[0] for r in conn.execute("select product_id from shop.inventory order by 1")]
                started = time.monotonic()
                for n in range(commits):
                    conn.execute(
                        "update shop.inventory set updated_at = now() where product_id = %s", (ids[n % len(ids)],)
                    )
                    time.sleep(max(0.0, started + (n + 1) * every - time.monotonic()))
        except Exception as error:
            problems.append(error)
        finally:
            finished.set()

    with aws.database() as conn:
        since = now_us(conn)
        writer = threading.Thread(target=write)
        writer.start()
        gold: dict[str, int] = {}
        runs = []
        deadline = time.monotonic() + 40 * 60
        while (not finished.is_set() or len(gold) < commits) and time.monotonic() < deadline and not problems:
            began = now_us(conn)
            dbt("run")
            ended = now_us(conn)  # the same clock that stamped the commits
            runs.append(round((ended - began) / 1e6, 1))
            rows = aws.query(f"select event_id from {aws.SILVER}.int_inventory_current where commit_ts_us >= {since}")
            for row in rows:
                gold.setdefault(row["event_id"], ended)
            print(f"  dbt run {len(runs)}: {runs[-1]}s, {len(gold)} of {commits} commits in gold", flush=True)
        writer.join()
    if problems:
        raise problems[0]
    first = _visible_after(since)
    to_bronze = [(seen - commit) / 1e6 for commit, seen in first.values()]
    to_gold = [(gold[e] - first[e][0]) / 1e6 for e in gold if e in first]
    result = {
        "commit_to_bronze": summary(to_bronze),
        "commit_to_gold": summary(to_gold),
        "dbt_run_seconds": runs,
        "method": "Commit time comes from the Postgres log. Bronze time is the first Iceberg snapshot holding the"
        " event. Gold time is the end of the first dbt run that included it, by the Postgres clock."
        " One commit a second, dbt running back to back.",
        "raw": {e: {"commit_us": c, "bronze_us": b, "gold_us": gold.get(e)} for e, (c, b) in sorted(first.items())},
    }
    aws.save("latency", result)
    for name in ("commit_to_bronze", "commit_to_gold"):
        print(name, result[name])
    return len(to_bronze) >= 200 and len(to_gold) >= 200
