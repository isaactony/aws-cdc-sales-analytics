select
    sum(placed) as placed,
    sum(tried_to_pay) as tried_to_pay,
    sum(paid) as paid,
    sum(delivered) as delivered
from gold.mart_checkout_funnel
