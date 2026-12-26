import json

import pytest

from transform.bronze import COLUMNS, BadRecord, log_position, microseconds, to_bronze

UPDATE = {
    "data": {"refund_id": 1, "amount": 20.0},
    "before-image": {"refund_id": 1, "amount": 10.0},
    "metadata": {
        "timestamp": "2026-12-25T10:00:01.000000Z",
        "record-type": "data",
        "operation": "update",
        "table-name": "refunds",
        "transaction-id": 7,
        "transaction-record-id": 2,
        "commit-timestamp": "2026-12-25T10:00:00.123456Z",
        "stream-position": "16/B374D848",
    },
}


def convert(message, **options):
    raw = message if isinstance(message, bytes) else json.dumps(message).encode()
    return to_bronze(raw, **({"sequence": "42", "arrival_us": 1, "now_us": 2} | options))


def changed(**meta):
    return UPDATE | {"metadata": UPDATE["metadata"] | meta}


def test_update():
    table, row = convert(UPDATE)
    assert table == "refunds"
    assert list(row) == list(COLUMNS)
    assert row["commit_ts_us"] % 1_000_000 == 123_456
    assert json.loads(row["payload"])["amount"] == 20.0
    assert json.loads(row["before_payload"])["amount"] == 10.0
    assert len(row["kinesis_sequence"]) == 56


def test_same_change_delivered_twice_has_the_same_id():
    again = convert(changed(timestamp="2026-12-25T11:00:00Z"), sequence="43", now_us=99)[1]
    assert again["event_id"] == convert(UPDATE)[1]["event_id"]
    assert convert(changed(**{"transaction-record-id": 3}))[1]["event_id"] != again["event_id"]


def test_new_source_columns_are_kept():
    row = convert(UPDATE | {"data": UPDATE["data"] | {"gift_note": "Karibu"}})[1]
    assert json.loads(row["payload"])["gift_note"] == "Karibu"


def test_full_load_rows_have_no_commit_time():
    assert convert(changed(operation="load"))[1]["commit_ts_us"] is None


def test_control_records_are_skipped():
    assert convert(changed(**{"record-type": "control"})) is None


@pytest.mark.parametrize(
    "broken",
    [
        b"{not json",
        b"\xff\xfe",
        b"[]",
        {"data": {"a": 1}},
        changed(**{"table-name": "passwords"}),
        changed(operation="explode"),
        changed(**{"commit-timestamp": None}),
        changed(**{"commit-timestamp": "yesterday"}),
        UPDATE | {"data": None, "before-image": None},
    ],
)
def test_broken_records_are_refused(broken):
    with pytest.raises(BadRecord):
        convert(broken)


def test_log_positions_sort_as_numbers():
    assert log_position("9/FFFFFFFF") < log_position("A/0") < log_position("10/0")
    assert log_position(None) is None
    # The real shape, seen on AWS on 26 December 2026
    assert log_position("00000000/1C063308.3.00000000/1C063E48") == 0x1C063E48


def test_both_timestamp_styles():
    assert microseconds("2026-12-25 10:00:00.5+00") == microseconds("2026-12-25T10:00:00.500000Z")
