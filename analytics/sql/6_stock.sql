select
    product_name,
    risk,
    quantity_on_hand,
    days_out_of_stock,
    daily_units,
    days_of_cover,
    daily_revenue,
    estimated_lost_sales
from gold.mart_stockout_risk
where risk in ('Out of stock', 'Under a week')
order by estimated_lost_sales desc, daily_revenue desc
