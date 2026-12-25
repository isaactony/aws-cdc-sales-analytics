select
    r.refund_id,
    r.order_item_id,
    r.order_id,
    i.product_id,
    i.product_key,
    r.reason,
    r.amount,
    r.created_at as refunded_at,
    cast({{ nairobi('r.created_at') }} as date) as refund_date
from {{ ref('int_refunds_current') }} as r
inner join {{ ref('fct_order_items') }} as i on r.order_item_id = i.order_item_id
where not r.is_deleted
