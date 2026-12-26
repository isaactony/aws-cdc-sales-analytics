"""Turn one DMS record into one bronze row. The Lambda and the local pipeline both use this file."""

import hashlib
import json
from datetime import UTC, datetime, timedelta

TABLES = (
    "customers",
    "products",
    "inventory",
    "orders",
    "order_items",
    "payments",
    "deliveries",
    "refunds",
)
OPERATIONS = ("load", "insert", "update", "delete")

# Every bronze table has these columns. The source row stays as JSON, so a new source column always fits.
COLUMNS = {
    "event_id": "string",  # the same change always gets the same ID, however often it is delivered
    "operation": "string",
    "commit_ts_us": "bigint",  # microseconds since 1970, because Athena timestamps stop at milliseconds
    "log_position": "bigint",
    "transaction_id": "bigint",
    "transaction_record_id": "bigint",
    "dms_ts_us": "bigint",
    "kinesis_arrival_us": "bigint",
    "kinesis_sequence": "string",
    "ingested_at_us": "bigint",
    "payload": "string",
    "before_payload": "string",
}
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class BadRecord(ValueError):
    """The record can't be trusted. It goes to the error prefix."""


def microseconds(value: str | None) -> int | None:
    if not value:
        return None
    try:
        at = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise BadRecord("a timestamp can't be read") from error
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return (at - EPOCH) // timedelta(microseconds=1)


def log_position(value) -> int | None:
    """DMS sends 00000000/1C063308.3.00000000/1C063E48. The last part is the record's own place in the log.
    As a number it sorts correctly."""
    try:
        high, low = str(value).rsplit(".", 1)[-1].split("/")
        return (int(high, 16) << 32) + int(low, 16)
    except ValueError:
        return None


def _compact(row: dict) -> str:
    return json.dumps(row, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def to_bronze(raw: bytes, sequence: str, arrival_us: int, now_us: int) -> tuple[str, dict] | None:
    """Return the bronze table and row, or None for records that carry no data. Raise BadRecord if broken."""
    try:
        record = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BadRecord("not valid JSON") from error
    meta = record.get("metadata") if isinstance(record, dict) else None
    if not isinstance(meta, dict):
        raise BadRecord("metadata is missing")
    if meta.get("record-type") == "control":
        return None

    table, operation = meta.get("table-name"), meta.get("operation")
    if table not in TABLES:
        raise BadRecord("unknown table")
    if operation not in OPERATIONS:
        raise BadRecord("unknown operation")
    data = record.get("data") or {}
    before = record.get("before-image") or {}
    if not isinstance(data, dict) or not isinstance(before, dict) or not (data or before):
        raise BadRecord("the row is missing")
    committed = microseconds(meta.get("commit-timestamp")) if operation != "load" else None
    if operation != "load" and committed is None:
        raise BadRecord("a change has no commit time")

    payload, before_payload = _compact(data), _compact(before) if before else None
    position = log_position(meta.get("stream-position"))
    identity = (table, operation, committed, position, meta.get("transaction-id"), meta.get("transaction-record-id"))
    fingerprint = "|".join(map(str, (*identity, payload, before_payload)))
    return table, {
        "event_id": hashlib.sha256(fingerprint.encode()).hexdigest(),
        "operation": operation,
        "commit_ts_us": committed,
        "log_position": position,
        "transaction_id": meta.get("transaction-id"),
        "transaction_record_id": meta.get("transaction-record-id"),
        "dms_ts_us": microseconds(meta.get("timestamp")),
        "kinesis_arrival_us": arrival_us,
        "kinesis_sequence": sequence.rjust(56, "0"),  # equal lengths, so text order is number order
        "ingested_at_us": now_us,
        "payload": payload,
        "before_payload": before_payload,
    }
