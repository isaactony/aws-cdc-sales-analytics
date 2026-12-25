-- Scenario 5. Profit after discounts and refunds. A refunded item earns nothing back and still costs us the goods.
select
    p.product_id,
    p.product_name,
    p.category,
    count(distinct i.order_id) as sales,
    sum(i.quantity) as units,
    sum(i.quantity * i.unit_price) as list_revenue,
    sum(i.discount_amount) as discounts,
    sum(i.item_revenue) as item_revenue,
    sum(i.item_cost) as item_cost,
    sum(i.refund_amount) as refunds,
    sum(i.item_revenue - i.item_cost - i.refund_amount) as profit,
    cast(sum(i.item_revenue - i.item_cost - i.refund_amount) as double)
    / nullif(cast(sum(i.item_revenue) as double), 0) as profit_margin,
    cast(sum(case when i.refund_amount > 0 then 1 else 0 end) as double) / count(*) as refund_rate
from {{ ref('fct_order_items') }} as i
inner join {{ ref('dim_products') }} as p on i.product_id = p.product_id and p.is_current
where i.is_sale
group by p.product_id, p.product_name, p.category
