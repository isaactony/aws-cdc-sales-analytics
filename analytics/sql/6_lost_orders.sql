select count(*) as orders, sum(total_amount) as value
from gold.fct_orders
where cancel_reason = 'out_of_stock'
