"""Shared helpers: Terraform outputs, Athena, the RDS address, and saving results."""

import json
import os
import subprocess
import time
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from urllib.parse import quote

import boto3
import psycopg

from generator import db
from transform.bronze import TABLES

RESULTS = Path("results/aws")
BRONZE, SILVER, GOLD = "shop_bronze", "shop_silver", "shop_gold"


@cache
def outputs(layer: str) -> dict:
    command = ["terraform", f"-chdir=terraform/{layer}", "output", "-json"]
    found = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
    return {name: item["value"] for name, item in found.items()}


@cache
def session() -> boto3.Session:
    return boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "cdc"), region_name="us-east-1")


@cache
def client(name: str):
    return session().client(name)


def bucket() -> str:
    return outputs("base")["lake_bucket"]


def start_query(sql: str) -> str:
    group = outputs("base")["athena_workgroup"]
    return client("athena").start_query_execution(QueryString=sql, WorkGroup=group)["QueryExecutionId"]


def finish_query(query_id: str) -> dict:
    while True:
        found = client("athena").get_query_execution(QueryExecutionId=query_id)["QueryExecution"]
        state = found["Status"]["State"]
        if state == "SUCCEEDED":
            return found
        if state in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Athena: {found['Status'].get('StateChangeReason')}\n{found['Query'][:300]}")
        time.sleep(0.5)


def query(sql: str) -> list[dict]:
    """Run a small query. Every value comes back as text, or None."""
    query_id = start_query(sql)
    finish_query(query_id)
    rows = []
    for page in client("athena").get_paginator("get_query_results").paginate(QueryExecutionId=query_id):
        rows += [[cell.get("VarCharValue") for cell in row["Data"]] for row in page["ResultSet"]["Rows"]]
    return [dict(zip(rows[0], row, strict=True)) for row in rows[1:]] if rows else []


def execute(sql: str) -> None:
    """For statements that return no rows, such as CREATE and INSERT."""
    finish_query(start_query(sql))


def download(sql: str, folder: str, name: str) -> Path:
    """Run a large query and fetch its whole result as one CSV file."""
    location = finish_query(start_query(sql))["ResultConfiguration"]["OutputLocation"]
    where, key = location.removeprefix("s3://").split("/", 1)
    path = Path(folder) / f"{name}.csv"
    client("s3").download_file(where, key, str(path))
    return path


def secret(output_name: str) -> str:
    return client("secretsmanager").get_secret_value(SecretId=outputs("pipeline")[output_name])["SecretString"]


def database_url() -> str:
    host = outputs("pipeline")["database_host"]
    return f"postgresql://shop_admin:{quote(secret('admin_secret_arn'))}@{host}:5432/shop?sslmode=require"


def database() -> psycopg.Connection:
    return db.connect(database_url())


def dbt_env() -> dict:
    """The settings dbt and the dashboard need to use Athena."""
    lake = f"s3://{bucket()}"
    return {
        "AWS_PROFILE": os.environ.get("AWS_PROFILE", "cdc"),
        "AWS_REGION": "us-east-1",
        "ATHENA_WORKGROUP": outputs("base")["athena_workgroup"],
        "ATHENA_RESULTS": f"{lake}/athena-results/",
        "ATHENA_DATA": f"{lake}/warehouse/",
        "DBT_TARGET": "aws",
        "WAREHOUSE": "athena",
    }


def newest_commits() -> dict[str, int]:
    """The newest commit time that has reached each bronze table, in microseconds."""
    parts = [f"select '{t}' as name, coalesce(max(commit_ts_us), 0) as newest from {BRONZE}.{t}" for t in TABLES]
    return {row["name"]: int(row["newest"]) for row in query(" union all ".join(parts))}


def wait_until(what: str, check, minutes: float, every: float = 10):
    """Call check until it returns something true. Give up loudly, because waiting costs money."""
    started = time.monotonic()
    while time.monotonic() - started < minutes * 60:
        if answer := check():
            print(f"  {what}: ready after {time.monotonic() - started:.0f}s", flush=True)
            return answer
        time.sleep(every)
    raise TimeoutError(f"{what} did not happen within {minutes} minutes")


def drain(conn: psycopg.Connection) -> int:
    """Touch one row in all eight tables in one commit, then wait until every bronze table has it.

    Changes reach bronze in order, so once this commit is there, everything before it is too.
    """
    from cdc_simulator.capture import key_of

    with conn.transaction():
        for table in TABLES:
            key = key_of(table)
            conn.execute(
                f"update shop.{table} set updated_at = now() where {key} = (select max({key}) from shop.{table})"
            )
        now = conn.execute("select (extract(epoch from now()) * 1000000)::bigint").fetchone()[0]
    # now() is when the transaction began, so its commit is always later
    wait_until("last commit in all 8 bronze tables", lambda: min(newest_commits().values()) >= now, minutes=15)
    return now


def save(name: str, result) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    note = {"source": "AWS", "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"), "result": result}
    (RESULTS / f"{name}.json").write_text(json.dumps(note, indent=2, default=str) + "\n")
    print(f"  saved {RESULTS / name}.json", flush=True)
