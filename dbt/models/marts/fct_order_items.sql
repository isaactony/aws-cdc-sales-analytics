with items as (
    select * from {{ ref('int_order_items_current') }} where not is_deleted
),

refunds as (
    select order_item_id, sum(amount) as refund_amount
    from {{ ref('int_refunds_current') }}
    where not is_deleted
    group by order_item_id
),

placed as (
    select
        i.*,
        o.order_ts,
        o.status in ('paid', 'shipped', 'delivered') as is_sale
    from items as i
    inner join {{ ref('int_orders_current') }} as o on i.order_id = o.order_id and not o.is_deleted
)

select
    p.order_item_id,
    p.order_id,
    p.product_id,
    h.version_key as product_key,
    cast({{ nairobi('p.order_ts') }} as date) as order_date,
    cast(extract(hour from {{ nairobi('p.order_ts') }}) as integer) as order_hour,
    p.is_sale,
    p.quantity,
    p.unit_price,
    p.unit_cost,
    p.discount_amount,
    p.line_total,
    case when p.is_sale then p.line_total else 0 end as item_revenue,
    case when p.is_sale then p.quantity * p.unit_cost else 0 end as item_cost,
    coalesce(r.refund_amount, 0) as refund_amount
from placed as p
left join {{ ref('int_products_history') }} as h
    on p.product_id = h.product_id
    and p.order_ts >= h.valid_from
    and (p.order_ts < h.valid_to or h.valid_to is null)
left join refunds as r on p.order_item_id = r.order_item_id
