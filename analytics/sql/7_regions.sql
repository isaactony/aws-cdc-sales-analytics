select
    region,
    sum(delivered) as delivered,
    cast(sum(late) as double) / sum(delivered) as late_rate
from gold.mart_delivery_performance
group by region
order by late_rate desc
