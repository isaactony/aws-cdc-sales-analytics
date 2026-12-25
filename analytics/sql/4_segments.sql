select
    segment,
    count(*) as customers,
    sum(net_revenue) as net_revenue,
    avg(cast(days_since_last_order as double)) as days_since_last_order
from gold.mart_customer_segments
group by segment
order by net_revenue desc
