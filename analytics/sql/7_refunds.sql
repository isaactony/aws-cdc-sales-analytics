select
    cast(sum(late_and_refunded) as double) / sum(late) as late_refunded,
    cast(sum(on_time_and_refunded) as double) / (sum(delivered) - sum(late)) as on_time_refunded,
    sum(late) as late
from gold.mart_delivery_performance
