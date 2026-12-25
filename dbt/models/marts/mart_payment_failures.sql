-- Scenarios 2 and 9. An order is lost to the method of its last failed try.
-- What if every try were less likely to fail? An order with n failed tries is saved unless all n still fail.
{%- set cut = var('payment_failure_cut', 0.2) %}
with attempts as (
    select
        p.*,
        case when p.is_lost_order then 1.0 - power(1.0 - {{ cut }}, o.failed_attempts) else 0 end as chance_saved
    from {{ ref('fct_payments') }} as p
    inner join {{ ref('fct_orders') }} as o on p.order_id = o.order_id
)

select
    attempt_date,
    method,
    count(*) as attempts,
    sum(case when status = 'failed' then 1 else 0 end) as failures,
    sum(case when is_lost_order then 1 else 0 end) as lost_orders,
    sum(case when is_lost_order then amount else 0 end) as lost_revenue,
    sum(chance_saved) as orders_saved_by_cut,
    sum(chance_saved * cast(amount as double)) as revenue_saved_by_cut
from attempts
group by attempt_date, method
