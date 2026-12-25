select category, sum(item_revenue) as item_revenue
from gold.mart_category_sales
group by category
order by item_revenue desc
