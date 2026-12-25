-- Scenario 1. Days without orders still get a row.
with orders as (
    select
        order_date,
        count(*) as orders_placed,
        sum(case when is_sale then 1 else 0 end) as sales,
        sum(revenue) as revenue,
        sum(case when cancel_reason = 'payment_failed' then total_amount else 0 end) as lost_to_payment,
        sum(case when cancel_reason = 'out_of_stock' then total_amount else 0 end) as lost_to_stockout
    from {{ ref('fct_orders') }}
    group by order_date
),

refunds as (
    select refund_date, count(*) as refunds, sum(amount) as refund_amount
    from {{ ref('fct_refunds') }}
    group by refund_date
),

payments as (
    select attempt_date, count(*) as payment_attempts, sum(case when status = 'failed' then 1 else 0 end) as payment_failures
    from {{ ref('fct_payments') }}
    group by attempt_date
)

select
    d.date_day,
    d.weekday_number,
    d.is_promotion_day,
    d.is_complete_day,
    coalesce(o.orders_placed, 0) as orders_placed,
    coalesce(o.sales, 0) as sales,
    coalesce(o.revenue, 0) as revenue,
    cast(o.revenue as double) / nullif(o.sales, 0) as average_order_value,
    coalesce(o.lost_to_payment, 0) as lost_to_payment,
    coalesce(o.lost_to_stockout, 0) as lost_to_stockout,
    coalesce(p.payment_attempts, 0) as payment_attempts,
    coalesce(p.payment_failures, 0) as payment_failures,
    -- Refunds sit on the day the money went back, not the day of the order
    coalesce(r.refunds, 0) as refunds,
    coalesce(r.refund_amount, 0) as refund_amount
from {{ ref('dim_dates') }} as d
left join orders as o on d.date_day = o.order_date
left join refunds as r on d.date_day = r.refund_date
left join payments as p on d.date_day = p.attempt_date
