"""What the pages show must equal SQL written separately, against silver and not the tables the pages read."""

import duckdb
import pytest
import sqlglot
from streamlit.testing.v1 import AppTest

from dashboard import ui
from dashboard.app import PAGES
from dashboard.data import QUERIES

DAY = "cast(order_ts + interval 3 hour as date)"
LAST = "(select max(date_day) from gold.dim_dates where is_complete_day)"
SALE = "status in ('paid', 'shipped', 'delivered')"


def open_page(title: str, **state) -> AppTest:
    page = AppTest.from_string(f"from dashboard.app import draw\ndraw({title!r})", default_timeout=60)
    for key, value in state.items():
        page.session_state[key] = value
    page.run()
    assert not page.exception, page.exception
    return page


def shown(page: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in page.metric}


@pytest.fixture
def one(small_warehouse):
    with duckdb.connect(str(small_warehouse), read_only=True) as conn:
        yield lambda sql: conn.execute(sql).fetchone()


@pytest.mark.parametrize("title", PAGES)
@pytest.mark.parametrize("period", ["Last 7 days", "All history"])
def test_every_page_opens(title, period):
    page = open_page(title, period=period)
    assert page.title[0].value == title
    assert page.metric


@pytest.mark.parametrize("days, period", [(28, "Last 28 days"), (91, "Last 13 weeks")])
def test_sales_numbers_match_sql(one, days, period):
    revenue, orders, discounts = one(
        f"select sum(total_amount), count(*), sum(discount_amount) from silver.int_orders_current"
        f" where {SALE} and {DAY} > {LAST} - {days} and {DAY} <= {LAST}"
    )
    values = shown(open_page("Sales", period=period))
    assert values["Revenue"] == ui.kes(float(revenue))
    assert values["Paid orders"] == ui.count(orders)
    assert values["Average order"] == ui.kes(float(revenue) / orders)
    assert values["Discounts given"] == ui.kes(float(discounts))


def test_filters_and_change_match_sql(one):
    sql = (
        "select sum(o.total_amount) from silver.int_orders_current o"
        " join silver.int_customers_current c on o.customer_id = c.customer_id"
        f" where o.{SALE} and c.region = 'Nairobi' and o.sales_channel = 'app'"
    )
    now = one(f"{sql} and {DAY} > {LAST} - 28 and {DAY} <= {LAST}")[0]
    before = one(f"{sql} and {DAY} > {LAST} - 56 and {DAY} <= {LAST} - 28")[0]
    page = open_page("Sales", region=["Nairobi"], channel=["app"])
    revenue = next(m for m in page.metric if m.label == "Revenue")
    assert revenue.value == ui.kes(float(now))
    assert revenue.delta == ui.change(float(now), float(before))


def test_payment_numbers_match_sql(one):
    day = "cast(created_at + interval 3 hour as date)"
    inside = f"{day} > {LAST} - 91 and {day} <= {LAST}"
    rate = one(f"select avg((status = 'failed')::int) from silver.int_payments_current where {inside}")[0]
    # Every order cancelled for payment lost its last try, so the orders table alone gives the same answer
    lost, value = one(
        "select count(*), sum(o.total_amount) from silver.int_orders_current o join ("
        f"  select order_id, max(created_at) created_at from silver.int_payments_current group by 1) p using (order_id)"
        f" where o.cancel_reason = 'payment_failed' and {inside}"
    )
    values = shown(open_page("Payments and Delivery", period="Last 13 weeks"))
    assert values["Payment failures"] == ui.percent(rate)
    assert values["Orders lost to failures"] == ui.count(lost)
    assert values["Revenue lost to failures"] == ui.kes(float(value))


def test_what_if_slider_agrees_with_dbt(one):
    first, last = one("select min(date_day), max(date_day) from gold.dim_dates where is_complete_day")
    orders, revenue = one(
        "select sum(orders_saved_by_cut), sum(revenue_saved_by_cut) from gold.mart_payment_failures"
        f" where attempt_date between '{first}' and '{last}'"
    )
    page = open_page("Payments and Delivery", period="All history")
    assert (shown(page)["Orders saved"], shown(page)["Revenue saved"]) == (ui.count(orders), ui.kes(revenue))
    page.slider(key="cut_by").set_value(0).run()
    assert shown(page)["Orders saved"] == "0"


def test_product_numbers_match_sql(one):
    sold, cost, refunds = one(
        "select sum(i.line_total), sum(i.quantity * i.unit_cost), sum(coalesce(r.amount, 0))"
        " from silver.int_order_items_current i join silver.int_orders_current o using (order_id)"
        " left join silver.int_refunds_current r on r.order_item_id = i.order_item_id"
        f" where o.{SALE} and {DAY} > {LAST} - 28 and {DAY} <= {LAST}"
    )
    values = shown(open_page("Products and Inventory"))
    assert values["Profit"] == ui.kes(float(sold - cost - refunds))
    assert values["Margin"] == ui.percent(float(sold - cost - refunds) / float(sold))


def test_customer_numbers_match_sql(one):
    buyers, new = one(
        "with sales as (select customer_id, " + DAY + " as day from silver.int_orders_current where " + SALE + "),"
        " firsts as (select customer_id, min(day) as first_day from sales group by 1)"
        f" select count(distinct customer_id), count(distinct customer_id) filter (first_day > {LAST} - 28)"
        f" from sales join firsts using (customer_id) where day > {LAST} - 28 and day <= {LAST}"
    )
    values = shown(open_page("Customers"))
    assert (values["Buyers"], values["New buyers"]) == (ui.count(buyers), ui.count(new))


def test_nothing_to_show_is_said_plainly(one):
    day = one(
        "select date_day from gold.dim_dates d where is_complete_day and not exists (select 1 from gold.fct_orders o"
        " where o.order_date = d.date_day and o.customer_region = 'Garissa' and o.sales_channel = 'whatsapp') limit 1"
    )[0]
    page = open_page("Sales", period="Custom", dates=(day, day), region=["Garissa"], channel=["whatsapp"])
    assert not page.metric
    assert any("No orders for these filters" in box.value for box in page.info)


def test_no_history_before_means_no_change_shown():
    page = open_page("Sales", period="All history")
    assert all(not metric.delta for metric in page.metric)


def test_missing_warehouse_gives_a_next_step(monkeypatch, tmp_path):
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "nothing.duckdb"))
    page = open_page("Sales")
    assert "make local" in page.info[0].value


@pytest.mark.parametrize("name", QUERIES)
def test_queries_parse_as_athena(name):
    sqlglot.parse_one(QUERIES[name], dialect="athena", error_level=sqlglot.ErrorLevel.RAISE)


def test_amounts_read_well():
    assert [ui.kes(v) for v in (38_600_000, 595_500, 8_119, -2_188, None)] == [
        "KES 38.6M",
        "KES 595.5K",
        "KES 8,119",
        "-KES 2,188",
        "n/a",
    ]
