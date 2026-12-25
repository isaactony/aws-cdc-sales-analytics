select
    category,
    sum(item_revenue) as item_revenue,
    sum(discounts) as discounts,
    sum(refunds) as refunds,
    sum(profit) as profit,
    cast(sum(profit) as double) / cast(sum(item_revenue) as double) as margin,
    sum(case when profit < 0 then 1 else 0 end) as losing_products
from gold.mart_product_profit
group by category
order by margin desc
