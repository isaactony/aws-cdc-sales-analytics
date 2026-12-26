"""Set the pipeline up and start it, in the one order that loses nothing."""

import json

from psycopg import sql

from cloud import aws
from transform.bronze import COLUMNS, TABLES, BadRecord, to_bronze

EXTRA = {
    "failed_records": "failed_at_us bigint, reason string",
    "reconciliation": "checked_at_us bigint, table_name string, source_rows bigint, target_rows bigint,"
    " missing bigint, extra bigint, different bigint",
}


def create_tables(replace: bool = False) -> None:
    """Athena makes these, because Firehose refuses Iceberg tables made through the Glue SDK."""
    spec = ", ".join(f"{name} {kind}" for name, kind in COLUMNS.items())
    for table, columns in {**dict.fromkeys(TABLES, spec), **EXTRA}.items():
        if replace:
            aws.execute(f"drop table if exists {aws.BRONZE}.{table}")
        aws.execute(
            f"create table if not exists {aws.BRONZE}.{table} ({columns})"
            f" location 's3://{aws.bucket()}/warehouse/{aws.BRONZE}/{table}/'"
            " tblproperties ('table_type' = 'ICEBERG', 'format' = 'parquet', 'write_compression' = 'zstd')"
        )
    print(f"{len(TABLES) + len(EXTRA)} bronze tables are ready")


def create_reader() -> None:
    """The DMS user. It can read the shop and the log, and write only to its own heartbeat schema."""
    password = json.loads(aws.secret("dms_secret_arn"))["password"]
    with aws.database() as conn:
        if not conn.execute("select 1 from pg_roles where rolname = 'dms_reader'").fetchone():
            conn.execute("create role dms_reader login")
        conn.execute(sql.SQL("alter role dms_reader password {}").format(sql.Literal(password)))
        for statement in (
            "grant rds_replication to dms_reader",
            "grant usage on schema shop to dms_reader",
            "grant select on all tables in schema shop to dms_reader",
            "create schema if not exists dms",
            "grant usage, create on schema dms to dms_reader",
        ):
            conn.execute(statement)
    print("dms_reader can read the shop and the change log")


def _task() -> dict:
    arn = aws.outputs("pipeline")["task_arn"]
    filters = [{"Name": "replication-task-arn", "Values": [arn]}]
    return aws.client("dms").describe_replication_tasks(Filters=filters)["ReplicationTasks"][0]


def _firehose_ready() -> bool:
    name = aws.outputs("pipeline")["firehose_name"]
    found = aws.client("firehose").describe_delivery_stream(DeliveryStreamName=name)["DeliveryStreamDescription"]
    return found["DeliveryStreamStatus"] == "ACTIVE"


def _test_connections() -> None:
    dms, task = aws.client("dms"), _task()
    instance = task["ReplicationInstanceArn"]
    ends = [task["SourceEndpointArn"], task["TargetEndpointArn"]]
    for end in ends:
        dms.test_connection(ReplicationInstanceArn=instance, EndpointArn=end)

    def tested():
        filters = [{"Name": "endpoint-arn", "Values": ends}]
        found = dms.describe_connections(Filters=filters)["Connections"]
        if failed := [c for c in found if c["Status"] == "failed"]:
            raise RuntimeError(f"DMS can't connect: {failed[0].get('LastFailureMessage')}")
        return len(found) == 2 and all(c["Status"] == "successful" for c in found)

    aws.wait_until("DMS reaches Postgres and Kinesis", tested, minutes=5)


def start(kind: str = "start-replication") -> None:
    aws.wait_until("Firehose is active", _firehose_ready, minutes=5)
    if kind == "start-replication":
        _test_connections()
    aws.client("dms").start_replication_task(
        ReplicationTaskArn=aws.outputs("pipeline")["task_arn"], StartReplicationTaskType=kind
    )
    aws.wait_until("DMS task is running", lambda: _running(), minutes=10)


def _running() -> bool:
    task = _task()
    if task["Status"] == "failed":
        raise RuntimeError(f"DMS task failed: {task.get('LastFailureMessage')}")
    return task["Status"] == "running"


def stop() -> None:
    aws.client("dms").stop_replication_task(ReplicationTaskArn=aws.outputs("pipeline")["task_arn"])
    aws.wait_until("DMS task is stopped", lambda: _task()["Status"] == "stopped", minutes=10)


def source_counts(conn) -> dict[str, int]:
    return {t: conn.execute(f"select count(*) from shop.{t}").fetchone()[0] for t in TABLES}


def dms_counts() -> dict[str, dict]:
    arn = aws.outputs("pipeline")["task_arn"]
    found = aws.client("dms").describe_table_statistics(ReplicationTaskArn=arn)["TableStatistics"]
    keep = ("FullLoadRows", "Inserts", "Updates", "Deletes", "TableState")
    return {t["TableName"]: {k: t[k] for k in keep} for t in found if t["SchemaName"] == "shop"}


def bronze_counts() -> dict[str, dict]:
    parts = [
        f"select '{t}' as name, count(*) as records, count(distinct event_id) as events,"
        f" count_if(operation = 'load') as loaded from {aws.BRONZE}.{t}"
        for t in TABLES
    ]
    rows = aws.query(" union all ".join(parts))
    return {r["name"]: {k: int(r[k]) for k in ("records", "events", "loaded")} for r in rows}


def wait_for_load() -> None:
    """Wait until every row is in bronze, then show the counts at each hop."""
    with aws.database() as conn:
        want = source_counts(conn)

    def loaded():
        _running()
        have = bronze_counts()
        done = sum(h["loaded"] for h in have.values())
        print(f"    {done:>9,} of {sum(want.values()):,} rows in bronze", flush=True)
        return have if all(have[t]["loaded"] >= want[t] for t in TABLES) else None

    have = aws.wait_until("full load", loaded, minutes=45, every=30)
    dms = dms_counts()
    rows = [
        {"table": t, "postgres": want[t], "dms": dms[t]["FullLoadRows"], "bronze": have[t]["loaded"]} for t in TABLES
    ]
    print(f"\nAWS full load\n{'table':<13}{'Postgres':>10}{'DMS':>10}{'bronze':>10}")
    for r in rows:
        print(f"{r['table']:<13}{r['postgres']:>10,}{r['dms']:>10,}{r['bronze']:>10,}")
    aws.save("full_load", rows)


def copy_failures() -> dict[str, int]:
    """Firehose keeps refused records in S3 without a reason. Run each one again to learn why, and save that."""
    s3, now = aws.client("s3"), None
    reasons: list[tuple[int, str]] = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=aws.bucket(), Prefix="errors/"):
        for item in page.get("Contents", []):
            body = s3.get_object(Bucket=aws.bucket(), Key=item["Key"])["Body"].read()
            now = int(item["LastModified"].timestamp() * 1_000_000)
            reasons += [(now, reason) for reason in read_failures(body)]
    aws.execute(f"delete from {aws.BRONZE}.failed_records")
    if reasons:
        values = ", ".join(f"({at}, '{reason.replace(chr(39), chr(39) * 2)}')" for at, reason in reasons)
        aws.execute(f"insert into {aws.BRONZE}.failed_records values {values}")
    return {reason: sum(r == reason for _, r in reasons) for _, reason in reasons}


def read_failures(body: bytes) -> list[str]:
    import base64

    reasons = []
    for line in body.decode().splitlines():
        if not line.strip():
            continue
        failure = json.loads(line)
        try:
            to_bronze(base64.b64decode(failure.get("rawData", "")), sequence="", arrival_us=0, now_us=0)
            reasons.append(str(failure.get("errorCode", "delivery failed")))
        except BadRecord as error:
            reasons.append(str(error))
    return reasons
