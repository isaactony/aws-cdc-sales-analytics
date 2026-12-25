-- Scenario 7. Late deliveries by region, and whether late orders are refunded more often.
select
    cast(date_trunc('month', d.promised_date) as date) as promised_month,
    d.region,
    count(*) as delivered,
    sum(case when d.is_late then 1 else 0 end) as late,
    sum(d.days_late) as total_days_late,
    sum(case when d.is_late and o.refund_amount > 0 then 1 else 0 end) as late_and_refunded,
    sum(case when not d.is_late and o.refund_amount > 0 then 1 else 0 end) as on_time_and_refunded,
    sum(case when d.is_late then o.refund_amount else 0 end) as refunds_on_late_orders
from {{ ref('fct_deliveries') }} as d
inner join {{ ref('fct_orders') }} as o on d.order_id = o.order_id
where d.is_delivered
group by date_trunc('month', d.promised_date), d.region
