"""Does the invented shop behave like a shop, and are the planted anomalies really there?"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean, median

import pytest

from generator import backfill
from generator import config as c


def rows(shop, table):
    return [dict(zip(backfill.COLUMNS[table], row, strict=True)) for row in shop[0][table]]


def local_day(at):
    return at.astimezone(c.NAIROBI).date()


def orders_by_day(shop):
    return Counter(local_day(o["order_ts"]) for o in rows(shop, "orders"))


def planted(shop, kind):
    found = [a for a in shop[1] if a["kind"] == kind]
    assert found
    return found


def test_same_seed_gives_the_same_shop():
    small = {"days": 300, "n_customers": 900, "n_products": 60, "n_orders": 3000}
    first, second = backfill.build(seed=7, **small), backfill.build(seed=7, **small)
    assert backfill.checksum(first[0]) == backfill.checksum(second[0])
    assert first[1] == second[1]
    assert backfill.checksum(backfill.build(seed=8, **small)[0]) != backfill.checksum(first[0])


def test_volume(shop):
    assert len(shop[0]["orders"]) == pytest.approx(c.ORDERS, rel=0.05)


def test_nothing_happens_after_the_history_ends(shop):
    end = c.day_start(c.AS_OF)
    for table, columns in backfill.COLUMNS.items():
        for row in rows(shop, table):
            for name in columns:
                if name.endswith("_at") and name != "promised_at" and row[name] is not None:
                    assert row[name] < end, (table, name, row)


def test_nobody_orders_before_joining(shop):
    joined = {r["customer_id"]: r["created_at"] for r in rows(shop, "customers")}
    assert all(o["order_ts"] > joined[o["customer_id"]] for o in rows(shop, "orders"))


def test_order_totals_match_their_items(shop):
    lines = defaultdict(int)
    for item in rows(shop, "order_items"):
        lines[item["order_id"]] += item["line_total"]
    for order in rows(shop, "orders"):
        assert lines[order["order_id"]] == order["subtotal"] - order["discount_amount"]


def test_only_paid_orders_are_sent_out(shop):
    paid = {p["order_id"] for p in rows(shop, "payments") if p["status"] == "succeeded"}
    sent = {d["order_id"] for d in rows(shop, "deliveries")}
    live = {o["order_id"] for o in rows(shop, "orders") if o["status"] != "cancelled"}
    assert paid == sent == live


def test_seasonality(shop):
    by_day = orders_by_day(shop)
    month = defaultdict(list)
    weekday = defaultdict(list)
    for day, n in by_day.items():
        month[day.year, day.month].append(n)
        weekday[day.weekday()].append(n)
    assert mean(month[2025, 12]) > 1.4 * mean(month[2026, 1])
    assert mean(weekday[5]) > 1.15 * mean(weekday[1])
    hours = Counter(o["order_ts"].astimezone(c.NAIROBI).hour for o in rows(shop, "orders"))
    assert hours[20] > 10 * hours[3]


def test_black_friday_is_busy_but_not_planted(shop):
    day = date(2025, 11, 28)
    by_day = orders_by_day(shop)
    around = [by_day[day + timedelta(days=7 * n)] for n in (-3, -2, -1)]
    assert by_day[day] > 1.5 * mean(around)
    assert all(not a["start_date"] <= day <= a["end_date"] for a in shop[1])


def test_most_buyers_come_back(shop):
    per_customer = Counter(o["customer_id"] for o in rows(shop, "orders"))
    repeat = sum(n > 1 for n in per_customer.values()) / len(per_customer)
    assert 0.45 < repeat < 0.85


def test_payment_failures(shop):
    attempts = rows(shop, "payments")
    failed = sum(p["status"] == "failed" for p in attempts) / len(attempts)
    assert 0.05 < failed < 0.13
    rate = {method: mean(p["status"] == "failed" for p in attempts if p["method"] == method) for method in c.METHODS}
    assert rate["card"] > rate["mpesa"]


def test_late_deliveries_lead_to_refunds(shop):
    done = [d for d in rows(shop, "deliveries") if d["delivered_at"]]
    late = {d["order_id"] for d in done if d["delivered_at"] > d["promised_at"]}
    assert 0.06 < len(late) / len(done) < 0.18
    refunded = {r["order_id"] for r in rows(shop, "refunds")}
    on_time = {d["order_id"] for d in done} - late
    assert len(refunded & late) / len(late) > 1.8 * len(refunded & on_time) / len(on_time)


def test_stock_runs_out_sometimes(shop):
    reasons = Counter(o["cancel_reason"] for o in rows(shop, "orders"))
    assert 0.005 < reasons["out_of_stock"] / len(shop[0]["orders"]) < 0.06
    assert any(i["quantity_on_hand"] == 0 for i in rows(shop, "inventory"))


# ---- planted anomalies --------------------------------------------------------------------------


def normal_orders(shop, day):
    by_day = orders_by_day(shop)
    return median(
        by_day[day + timedelta(days=7 * n)] for n in (-3, -2, -1, 1, 2, 3) if day + timedelta(7 * n) in by_day
    )


def test_sales_spikes_and_drops_show(shop):
    by_day = orders_by_day(shop)
    for a in planted(shop, "sales_spike"):
        assert by_day[a["start_date"]] > 1.7 * normal_orders(shop, a["start_date"])
    for a in planted(shop, "sales_drop"):
        assert by_day[a["start_date"]] < 0.6 * normal_orders(shop, a["start_date"])


def test_refund_spikes_show(shop):
    by_day = Counter(local_day(r["created_at"]) for r in rows(shop, "refunds"))
    for a in planted(shop, "refund_spike"):
        assert a["effect"]["extra_refunds"] >= 25
        assert by_day[a["start_date"]] > 3 * median(by_day.values())


def test_payment_outage_shows(shop):
    a = planted(shop, "payment_outage")[0]
    hit = [
        p["status"] == "failed"
        for p in rows(shop, "payments")
        if p["method"] == "mpesa"
        and local_day(p["created_at"]) == a["start_date"]
        and 17 <= p["created_at"].astimezone(c.NAIROBI).hour < 23
    ]
    assert len(hit) > 20 and mean(hit) > 0.75


def test_delivery_disruption_shows(shop):
    a = planted(shop, "delivery_disruption")[0]
    placed = {o["order_id"]: local_day(o["order_ts"]) for o in rows(shop, "orders")}
    late = [
        d["delivered_at"] > d["promised_at"]
        for d in rows(shop, "deliveries")
        if d["region"] == "Mombasa" and d["delivered_at"] and a["start_date"] <= placed[d["order_id"]] <= a["end_date"]
    ]
    assert mean(late) > 0.7


def test_price_glitch_shows(shop):
    a = planted(shop, "price_glitch")[0]
    placed = {o["order_id"]: local_day(o["order_ts"]) for o in rows(shop, "orders")}
    prices = defaultdict(set)
    for item in rows(shop, "order_items"):
        if item["product_id"] == a["effect"]["product_id"]:
            prices[placed[item["order_id"]] == a["start_date"]].add(item["unit_price"])
    assert prices[True] and max(prices[True]) < 0.2 * min(prices[False])
