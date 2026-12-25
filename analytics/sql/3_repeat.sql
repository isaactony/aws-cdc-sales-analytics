select
    count(*) as buyers,
    sum(case when purchases > 1 then 1 else 0 end) as repeat_buyers
from gold.mart_customer_segments
