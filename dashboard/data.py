"""The only place that talks to the warehouse.

Each query returns a small summary, cached for ten minutes. Filters then work in memory, so moving one never
starts a query. That matters on Athena, which charges for at least 10 MB on every query.
"""

import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ON_AWS = os.environ.get("WAREHOUSE") == "athena"  # "make aws-dashboard" sets it
GOLD, BRONZE = ("shop_gold", "shop_bronze") if ON_AWS else ("gold", "bronze")
# Shown on every page, so a laptop result is never mistaken for an AWS one
SOURCE = "AWS data" if ON_AWS else "Local data"

QUERIES = {
    "days": f"select date_day as day, is_promotion_day, is_complete_day from {GOLD}.dim_dates order by date_day",
    "orders": f"""
        select order_date as day, order_hour as hour, customer_region as region, sales_channel as channel,
            count(*) as placed,
            sum(case when payment_attempts > 0 then 1 else 0 end) as tried_to_pay,
            sum(case when is_sale then 1 else 0 end) as sales,
            sum(case when status in ('shipped', 'delivered') then 1 else 0 end) as shipped,
            sum(case when status = 'delivered' then 1 else 0 end) as delivered,
            sum(revenue) as revenue,
            sum(case when is_sale then units else 0 end) as units,
            sum(case when is_sale then discount_amount else 0 end) as discounts,
            sum(case when cancel_reason = 'out_of_stock' then total_amount else 0 end) as lost_to_stockout
        from {GOLD}.fct_orders
        group by order_date, order_hour, customer_region, sales_channel""",
    "categories": f"""
        select i.order_date as day, p.category, o.customer_region as region, o.sales_channel as channel,
            sum(i.quantity) as units, sum(i.item_revenue) as item_revenue
        from {GOLD}.fct_order_items as i
        inner join {GOLD}.fct_orders as o on i.order_id = o.order_id
        inner join {GOLD}.dim_products as p on i.product_key = p.product_key
        where i.is_sale
        group by i.order_date, p.category, o.customer_region, o.sales_channel""",
    "refunds": f"""
        select r.refund_date as day, o.customer_region as region, o.sales_channel as channel, r.reason,
            count(*) as refunds, sum(r.amount) as amount
        from {GOLD}.fct_refunds as r
        inner join {GOLD}.fct_orders as o on r.order_id = o.order_id
        group by r.refund_date, o.customer_region, o.sales_channel, r.reason""",
    "payments": f"""
        select p.attempt_date as day, o.customer_region as region, o.sales_channel as channel, p.method,
            o.failed_attempts,
            count(*) as attempts,
            sum(case when p.status = 'failed' then 1 else 0 end) as failures,
            sum(case when p.is_lost_order then 1 else 0 end) as lost_orders,
            sum(case when p.is_lost_order then p.amount else 0 end) as lost_revenue
        from {GOLD}.fct_payments as p
        inner join {GOLD}.fct_orders as o on p.order_id = o.order_id
        group by p.attempt_date, o.customer_region, o.sales_channel, p.method, o.failed_attempts""",
    "failure_reasons": f"""
        select p.attempt_date as day, o.customer_region as region, o.sales_channel as channel,
            p.failure_reason as reason, count(*) as failures
        from {GOLD}.fct_payments as p
        inner join {GOLD}.fct_orders as o on p.order_id = o.order_id
        where p.status = 'failed'
        group by p.attempt_date, o.customer_region, o.sales_channel, p.failure_reason""",
    "deliveries": f"""
        select d.promised_date as day, d.region, o.sales_channel as channel, d.is_late,
            count(*) as delivered, sum(d.days_late) as days_late,
            sum(case when o.refund_amount > 0 then 1 else 0 end) as refunded
        from {GOLD}.fct_deliveries as d
        inner join {GOLD}.fct_orders as o on d.order_id = o.order_id
        where d.is_delivered
        group by d.promised_date, d.region, o.sales_channel, d.is_late""",
    "purchases": f"""
        select o.order_date as day, o.customer_id, o.customer_region as region, o.sales_channel as channel,
            o.revenue, f.first_day
        from {GOLD}.fct_orders as o
        inner join (
            select customer_id, min(order_date) as first_day from {GOLD}.fct_orders where is_sale group by customer_id
        ) as f on o.customer_id = f.customer_id
        where o.is_sale""",
    "products": f"""
        select i.order_date as day, i.product_id, p.product_name, p.category,
            sum(i.quantity) as units, sum(i.discount_amount) as discounts, sum(i.item_revenue) as item_revenue,
            sum(i.item_cost) as item_cost, sum(i.refund_amount) as refunds
        from {GOLD}.fct_order_items as i
        inner join {GOLD}.dim_products as p on i.product_id = p.product_id and p.is_current
        where i.is_sale
        group by i.order_date, i.product_id, p.product_name, p.category""",
    "cohorts": f"""
        select cohort_month, months_since_first, cohort_size, retention from {GOLD}.mart_cohort_retention
        where is_true_first_purchase and is_complete_month""",
    "segments": f"""
        select segment, count(*) as customers, sum(net_revenue) as net_revenue,
            avg(purchases) as purchases, avg(days_since_last_order) as days_since_last_order
        from {GOLD}.mart_customer_segments group by segment""",
    "stock": f"select * from {GOLD}.mart_stockout_risk",
    "anomalies": f"select * from {GOLD}.mart_anomalies where has_enough_history",
    "health": f"select * from {GOLD}.mart_pipeline_health",
    "failed_records": f"select reason, count(*) as records from {BRONZE}.failed_records group by reason",
    "reconciliation": f"""
        select * from {BRONZE}.reconciliation
        where checked_at_us = (select max(checked_at_us) from {BRONZE}.reconciliation)""",
}


class WarehouseNotReady(Exception):
    """There is nothing to show yet, or the warehouse is being rebuilt."""


def run_on_athena(sql: str) -> pd.DataFrame:
    from pyathena import connect
    from pyathena.error import Error
    from pyathena.pandas.cursor import PandasCursor

    try:
        with connect(
            work_group=os.environ["ATHENA_WORKGROUP"],
            region_name=os.environ["AWS_REGION"],
            profile_name=os.environ["AWS_PROFILE"],
            cursor_class=PandasCursor,
        ) as conn:
            return conn.cursor().execute(sql).as_pandas()
    except Error as error:
        raise WarehouseNotReady("Athena could not answer. Run `make aws-dbt` first.") from error


def run(sql: str) -> pd.DataFrame:
    if ON_AWS:
        return run_on_athena(sql)
    path = Path(os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb"))
    if not path.exists():
        raise WarehouseNotReady("There is no local warehouse yet. Run `make local` first.")
    try:
        # Open and close each time. A connection left open would stop dbt from writing
        with duckdb.connect(str(path), read_only=True) as conn:
            return conn.execute(sql).df()
    except duckdb.IOException as error:
        raise WarehouseNotReady("The warehouse is being rebuilt. Refresh in a few seconds.") from error
    except duckdb.CatalogException as error:
        raise WarehouseNotReady("The warehouse is missing tables. Run `make load dbt`.") from error


@st.cache_data(ttl=timedelta(minutes=10), show_spinner="Loading data…")
def load(name: str) -> pd.DataFrame:
    frame = run(QUERIES[name])
    for column in frame.columns:
        if len(frame) and isinstance(frame[column].iloc[0], Decimal):
            frame[column] = frame[column].astype(float)
    if "day" in frame:
        frame["day"] = pd.to_datetime(frame["day"])
    return frame
