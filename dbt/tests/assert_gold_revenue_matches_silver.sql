-- Revenue must not change on its way from silver to the daily mart
with silver as (
    select sum(total_amount) as revenue from {{ ref('int_orders_current') }}
    where not is_deleted and status in ('paid', 'shipped', 'delivered')
),

gold as (
    select sum(revenue) as revenue from {{ ref('mart_daily_sales') }}
)

select silver.revenue as silver_revenue, gold.revenue as gold_revenue
from silver cross join gold
where silver.revenue <> gold.revenue
