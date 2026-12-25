-- Scenario 1. Item revenue by hour and category. It leaves out delivery fees, so it is lower than daily revenue.
select
    i.order_date,
    i.order_hour,
    p.category,
    count(distinct i.order_id) as sales,
    sum(i.quantity) as units,
    sum(i.item_revenue) as item_revenue
from {{ ref('fct_order_items') }} as i
inner join {{ ref('dim_products') }} as p on i.product_key = p.product_key
where i.is_sale
group by i.order_date, i.order_hour, p.category
