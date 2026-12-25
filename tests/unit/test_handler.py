import base64
import importlib
import json
import sys

from scripts.build_lambda import build
from tests.unit.test_bronze import UPDATE
from transform.bronze import COLUMNS
from transform.handler import handler


def record(message, number=1):
    raw = message if isinstance(message, bytes) else json.dumps(message).encode()
    return {
        "recordId": f"r{number}",
        "approximateArrivalTimestamp": 1_798_000_000_000,
        "data": base64.b64encode(raw).decode(),
        "kinesisRecordMetadata": {"sequenceNumber": "4965", "approximateArrivalTimestamp": 1_798_000_000_123},
    }


def send(*messages):
    return handler({"records": [record(m, n) for n, m in enumerate(messages)]})["records"]


def test_a_change_goes_to_its_own_table():
    [answer] = send(UPDATE)
    assert answer["result"] == "Ok"
    target = answer["metadata"]["otfMetadata"]
    assert target == {
        "destinationDatabaseName": "shop_bronze",
        "destinationTableName": "refunds",
        "operation": "insert",
    }
    row = json.loads(base64.b64decode(answer["data"]))
    assert set(row) <= set(COLUMNS)
    assert row["kinesis_arrival_us"] == 1_798_000_000_123_000
    assert row["kinesis_sequence"].endswith("4965")


def test_every_record_gets_one_answer_in_order():
    control = {"metadata": {"record-type": "control", "operation": "create-table"}}
    answers = send(UPDATE, b"{broken", control, UPDATE)
    assert [a["recordId"] for a in answers] == ["r0", "r1", "r2", "r3"]
    assert [a["result"] for a in answers] == ["Ok", "ProcessingFailed", "Dropped", "Ok"]


def test_a_failed_record_keeps_its_original_data():
    [answer] = send(b"{broken")
    assert base64.b64decode(answer["data"]) == b"{broken"


def test_logs_count_failures_and_hold_no_personal_data(capsys):
    person = {"data": {"email": "wanjiru@example.com"}, "metadata": {"record-type": "data", "table-name": "nowhere"}}
    send(UPDATE, person)
    line = capsys.readouterr().out
    assert json.loads(line)["FailedRecords"] == 1
    assert json.loads(line)["reasons"] == {"unknown table": 1}
    assert "wanjiru" not in line


def test_the_zip_runs_alone_and_never_changes(tmp_path, monkeypatch):
    one, two = build(tmp_path / "one.zip"), build(tmp_path / "two.zip")
    assert one.read_bytes() == two.read_bytes()
    kept = {name: sys.modules.pop(name) for name in list(sys.modules) if name.split(".")[0] == "transform"}
    monkeypatch.syspath_prepend(str(one))
    try:
        module = importlib.import_module("transform.handler")
        assert "one.zip" in module.__file__
        assert module.handler({"records": [record(UPDATE)]})["records"][0]["result"] == "Ok"
    finally:
        for name in list(sys.modules):
            if name.split(".")[0] == "transform":
                del sys.modules[name]
        sys.modules.update(kept)
