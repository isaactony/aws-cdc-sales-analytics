-- The method behind each number is in mart_payment_failures
select
    method,
    sum(lost_revenue) as lost_revenue,
    sum(orders_saved_by_cut) as orders_saved,
    sum(revenue_saved_by_cut) as revenue_saved
from gold.mart_payment_failures
group by method
order by revenue_saved desc
