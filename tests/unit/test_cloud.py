import base64
import json

import pytest

pytest.importorskip("boto3")
from cloud import experiments, pipeline


def test_percentile_is_a_measured_value():
    values = [float(n) for n in range(1, 101)]
    assert experiments.percentile(values, 0.50) == 50
    assert experiments.percentile(values, 0.95) == 95
    assert experiments.percentile([7.0], 0.95) == 7


def test_failures_get_their_reason_back():
    def failure(raw: bytes) -> str:
        return json.dumps({"errorCode": "Lambda.Failed", "rawData": base64.b64encode(raw).decode()})

    good = json.dumps(
        {
            "data": {"order_id": 1},
            "metadata": {"table-name": "orders", "operation": "load"},
        }
    ).encode()
    body = "\n".join([failure(b"nope"), failure(b'{"data": {}}'), failure(good), ""]).encode()
    assert pipeline.read_failures(body) == ["not valid JSON", "metadata is missing", "Lambda.Failed"]


def test_only_real_changes_are_replayed():
    def record(**meta) -> bytes:
        return json.dumps({"metadata": meta}).encode()

    assert experiments._is_change(record(**{"table-name": "orders", "operation": "update"}))
    assert not experiments._is_change(record(**{"table-name": "orders", "operation": "load"}))
    assert not experiments._is_change(b"broken")
