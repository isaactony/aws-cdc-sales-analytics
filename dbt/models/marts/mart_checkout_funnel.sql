-- Scenario 2. How far the orders placed each day got.
select
    order_date,
    sales_channel,
    count(*) as placed,
    sum(case when payment_attempts > 0 then 1 else 0 end) as tried_to_pay,
    sum(case when is_sale then 1 else 0 end) as paid,
    sum(case when status in ('shipped', 'delivered') then 1 else 0 end) as shipped,
    sum(case when status = 'delivered' then 1 else 0 end) as delivered
from {{ ref('fct_orders') }}
group by order_date, sales_channel
