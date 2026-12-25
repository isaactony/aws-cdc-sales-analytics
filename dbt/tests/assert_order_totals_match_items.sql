-- The items of an order must add up to what the order says
select o.order_id
from {{ ref('fct_orders') }} as o
left join {{ ref('fct_order_items') }} as i on o.order_id = i.order_id
group by o.order_id, o.subtotal, o.discount_amount
having coalesce(sum(i.line_total), 0) <> o.subtotal - o.discount_amount
