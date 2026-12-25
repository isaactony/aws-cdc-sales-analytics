-- Every sale has one successful payment for the full amount, and nothing else does
select o.order_id
from {{ ref('fct_orders') }} as o
left join {{ ref('fct_payments') }} as p on o.order_id = p.order_id and p.status = 'succeeded'
group by o.order_id, o.is_sale, o.total_amount
having count(p.payment_id) <> case when o.is_sale then 1 else 0 end
    or (o.is_sale and max(p.amount) <> o.total_amount)
