select
    method,
    sum(attempts) as attempts,
    cast(sum(failures) as double) / sum(attempts) as failure_rate,
    sum(lost_orders) as lost_orders,
    sum(lost_revenue) as lost_revenue
from gold.mart_payment_failures
group by method
order by lost_revenue desc
