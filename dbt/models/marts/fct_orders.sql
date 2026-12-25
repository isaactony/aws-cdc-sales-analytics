with orders as (
    select
        *,
        status in ('paid', 'shipped', 'delivered') as is_sale
    from {{ ref('int_orders_current') }}
    where not is_deleted
),

items as (
    select order_id, sum(quantity) as units, sum(refund_amount) as refund_amount
    from {{ ref('fct_order_items') }}
    group by order_id
),

payments as (
    select
        order_id,
        count(*) as payment_attempts,
        sum(case when status = 'failed' then 1 else 0 end) as failed_attempts,
        max(case when is_last_attempt then method end) as last_payment_method
    from {{ ref('fct_payments') }}
    group by order_id
)

select
    o.order_id,
    o.customer_id,
    c.version_key as customer_key,
    o.order_ts,
    cast({{ nairobi('o.order_ts') }} as date) as order_date,
    cast(extract(hour from {{ nairobi('o.order_ts') }}) as integer) as order_hour,
    c.region as customer_region,
    o.sales_channel,
    o.status,
    o.cancel_reason,
    o.is_sale,
    coalesce(i.units, 0) as units,
    o.subtotal,
    o.discount_amount,
    o.delivery_fee,
    o.total_amount,
    -- Revenue is what a paid customer was charged, delivery included. Unpaid and cancelled orders count as zero
    case when o.is_sale then o.total_amount else 0 end as revenue,
    coalesce(i.refund_amount, 0) as refund_amount,
    case when o.is_sale then o.total_amount else 0 end - coalesce(i.refund_amount, 0) as net_revenue,
    coalesce(p.payment_attempts, 0) as payment_attempts,
    coalesce(p.failed_attempts, 0) as failed_attempts,
    p.last_payment_method,
    coalesce(d.is_delivered, false) as is_delivered,
    coalesce(d.is_late, false) as is_late
from orders as o
left join {{ ref('int_customers_history') }} as c
    on o.customer_id = c.customer_id
    and o.order_ts >= c.valid_from
    and (o.order_ts < c.valid_to or c.valid_to is null)
left join items as i on o.order_id = i.order_id
left join payments as p on o.order_id = p.order_id
left join {{ ref('fct_deliveries') }} as d on o.order_id = d.order_id
