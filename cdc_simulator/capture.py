"""Stand in for DMS on a laptop: a full load, then real changes from the Postgres log, in the DMS JSON format.

The changes are not invented. They come from a replication slot that uses test_decoding, as DMS will.
"""

import json
import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime

import psycopg

from transform.bronze import TABLES

KEYS = {"inventory": "product_id", "deliveries": "delivery_id"}
CHANGE = re.compile(r"^table shop\.(\w+): (INSERT|UPDATE|DELETE): (.*)$", re.S)
COMMIT = re.compile(r"^COMMIT (\d+) \(at (.+)\)$")
COLUMN = re.compile(r"(\w+)\[([^\]]+)\]:('(?:[^']|'')*'|[^ ]+)(?: |$)")


def key_of(table: str) -> str:
    return KEYS.get(table, table.removesuffix("s") + "_id")


def _iso(value) -> str:
    at = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _value(kind: str, text: str):
    if text == "null":
        return None
    if text.startswith("'"):
        text = text[1:-1].replace("''", "'")
    if kind == "timestamp with time zone":
        return _iso(text)
    if kind in ("bigint", "integer", "smallint"):
        return int(text)
    if kind == "numeric":
        return float(text)
    if kind == "boolean":
        return text in ("t", "true")
    return text


def _row(text: str) -> dict:
    return {name: _value(kind, value) for name, kind, value in COLUMN.findall(text)}


def _message(table: str, operation: str, data: dict, before: dict | None = None, **transaction) -> dict:
    meta = {
        "timestamp": _iso(datetime.now(UTC)),
        "record-type": "data",
        "operation": operation,
        "partition-key-type": "primary-key",
        "partition-key-value": f"shop.{table}.{data[key_of(table)]}",
        "schema-name": "shop",
        "table-name": table,
        **transaction,
    }
    message = {"data": data, "metadata": meta}
    if before:
        message["before-image"] = before
    return message


def slot(conn: psycopg.Connection) -> str:
    """Slots belong to the whole server, so each database needs its own name. Otherwise tests would take yours."""
    return f"cdc_{conn.info.dbname}"


def start(conn: psycopg.Connection) -> None:
    """Open the slot first and copy the tables second, so no change can fall between the two."""
    stop(conn)
    conn.execute("select pg_create_logical_replication_slot(%s, 'test_decoding')", (slot(conn),))


def stop(conn: psycopg.Connection) -> None:
    conn.execute(
        "select pg_drop_replication_slot(slot_name) from pg_replication_slots where slot_name = %s", (slot(conn),)
    )


def load_messages(table: str, columns: list[str], rows: Iterable[tuple]) -> Iterator[dict]:
    for values in rows:
        row = {}
        for name, value in zip(columns, values, strict=True):
            if isinstance(value, datetime):
                value = _iso(value)
            elif value is not None and not isinstance(value, bool | int | str):
                value = float(value)
            row[name] = value
        yield _message(table, "load", row)


def full_load(conn: psycopg.Connection) -> Iterator[dict]:
    for table in TABLES:
        cursor = conn.execute(f"select * from shop.{table} order by 1")
        yield from load_messages(table, [c.name for c in cursor.description], cursor)


def changes(conn: psycopg.Connection) -> list[dict]:
    """Read, and use up, everything committed since the last call."""
    rows = conn.execute(
        "select lsn::text, data from pg_logical_slot_get_changes(%s, null, null, 'include-timestamp', 'on')",
        (slot(conn),),
    )
    messages, open_transaction = [], []
    for position, text in rows:
        if match := CHANGE.match(text):
            table, operation, body = match.groups()
            old, new = {}, body
            if operation == "UPDATE" and body.startswith("old-key: "):
                old_text, new = body.removeprefix("old-key: ").split(" new-tuple: ", 1)
                old = _row(old_text)
            row = _row(new)
            if operation == "DELETE":
                # DMS sends the key as the data and the full row as the before-image
                old, row = row, {key_of(table): row[key_of(table)]}
            open_transaction.append((table, operation.lower(), row, old, position))
        elif match := COMMIT.match(text):
            for n, (table, operation, row, old, at) in enumerate(open_transaction, 1):
                transaction = {
                    "transaction-id": int(match[1]),
                    "transaction-record-id": n,
                    "commit-timestamp": _iso(match[2]),
                    "stream-position": at,
                }
                messages.append(_message(table, operation, row, old, **transaction))
            open_transaction = []
    return messages


def to_bytes(message: dict) -> bytes:
    return json.dumps(message).encode()
