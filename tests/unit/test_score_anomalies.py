from datetime import date

from scripts.score_anomalies import not_covered, score

PLANTED = [
    {"kind": "sales_spike", "start_date": "2026-08-18"},
    {"kind": "sales_drop", "start_date": "2026-07-17"},
    {"kind": "price_glitch", "start_date": "2026-07-01"},
]


def test_counts_hits_misses_and_false_alarms():
    result = score([(date(2026, 8, 18), "orders"), (date(2026, 1, 1), "orders")], PLANTED)["orders"]
    assert (result["found"], result["planted"]) == (1, 2)
    assert (result["precision"], result["recall"]) == (0.5, 0.5)
    assert result["missed"] == ["2026-07-17"]
    assert result["false_alarms"] == ["2026-01-01"]


def test_no_flags_means_no_precision():
    assert score([], PLANTED)["orders"]["precision"] is None


def test_says_what_it_does_not_look_for():
    assert not_covered(PLANTED) == ["price_glitch"]
