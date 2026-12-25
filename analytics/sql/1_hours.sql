select order_hour, count(*) as sales, sum(revenue) as revenue
from gold.fct_orders
where is_sale
group by order_hour
order by order_hour
