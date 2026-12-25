from cdc_simulator.capture import _row


def test_reads_quotes_nulls_and_spaces():
    text = (
        "full_name[text]:'O''Neil [x]:y' reason[text]:null n[bigint]:5 price[numeric]:12.50 "
        "at[timestamp with time zone]:'2026-12-25 10:00:00.5+00' ok[boolean]:true"
    )
    assert _row(text) == {
        "full_name": "O'Neil [x]:y",
        "reason": None,
        "n": 5,
        "price": 12.5,
        "at": "2026-12-25T10:00:00.500000Z",
        "ok": True,
    }
