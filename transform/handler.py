"""The Lambda between Kinesis and the Iceberg tables. Firehose calls it with a batch of DMS records.

It logs counts and reasons, never record contents, because records hold names, emails and phone numbers.
"""

import base64
import json
import os
import time
from collections import Counter

from transform.bronze import BadRecord, to_bronze

DATABASE = os.environ.get("BRONZE_DATABASE", "shop_bronze")


def _transform(record: dict) -> tuple[dict, str | None]:
    """Return the answer for one record, and the reason if it was refused."""
    answer = {"recordId": record["recordId"], "result": "Ok", "data": record["data"]}
    source = record.get("kinesisRecordMetadata") or {}
    arrival_ms = source.get("approximateArrivalTimestamp") or record.get("approximateArrivalTimestamp") or 0
    try:
        result = to_bronze(
            base64.b64decode(record["data"]),
            sequence=str(source.get("sequenceNumber") or ""),
            arrival_us=int(arrival_ms) * 1000,
            now_us=time.time_ns() // 1000,
        )
    except BadRecord as error:
        return answer | {"result": "ProcessingFailed"}, str(error)
    except Exception as error:  # one odd record must not stop the whole batch, which Firehose would retry forever
        return answer | {"result": "ProcessingFailed"}, f"unexpected {type(error).__name__}"
    if result is None:
        return answer | {"result": "Dropped"}, None

    table, row = result
    line = json.dumps({name: value for name, value in row.items() if value is not None}, ensure_ascii=False)
    target = {"destinationDatabaseName": DATABASE, "destinationTableName": table, "operation": "insert"}
    return answer | {
        "data": base64.b64encode(line.encode()).decode(),
        "metadata": {"otfMetadata": target},
    }, None


def handler(event: dict, _context=None) -> dict:
    answers, reasons = [], Counter()
    for record in event["records"]:
        answer, reason = _transform(record)
        answers.append(answer)
        if reason:
            reasons[reason] += 1
    failed = sum(reasons.values())
    # CloudWatch turns this log line into the FailedRecords metric, and an alarm watches it
    metric = {"Namespace": "ShopAnalytics", "Dimensions": [[]], "Metrics": [{"Name": "FailedRecords", "Unit": "Count"}]}
    print(
        json.dumps(
            {
                "_aws": {"Timestamp": time.time_ns() // 1_000_000, "CloudWatchMetrics": [metric]},
                "FailedRecords": failed,
                "received": len(answers),
                "reasons": dict(reasons),
            }
        )
    )
    return {"records": answers}
