-- Scenario 3. Customers grouped by the month they first bought, then the share who bought again each month after.
with purchases as (
    select distinct
        customer_id,
        cast(date_trunc('month', order_date) as date) as month_start
    from {{ ref('fct_orders') }}
    where is_sale
),

cohorts as (
    select customer_id, min(month_start) as cohort_month
    from purchases
    group by customer_id
),

sizes as (
    select cohort_month, count(*) as cohort_size
    from cohorts
    group by cohort_month
),

months as (
    select distinct month_start from {{ ref('dim_dates') }}
),

activity as (
    select c.cohort_month, p.month_start, count(*) as active_customers
    from cohorts as c
    inner join purchases as p on c.customer_id = p.customer_id
    group by c.cohort_month, p.month_start
)

select
    s.cohort_month,
    m.month_start as activity_month,
    cast(
        (extract(year from m.month_start) - extract(year from s.cohort_month)) * 12
        + extract(month from m.month_start) - extract(month from s.cohort_month) as integer
    ) as months_since_first,
    s.cohort_size,
    coalesce(a.active_customers, 0) as active_customers,
    cast(coalesce(a.active_customers, 0) as double) / s.cohort_size as retention,
    -- Customers in the first month may have bought before our history begins
    s.cohort_month > (select min(cohort_month) from sizes) as is_true_first_purchase,
    m.month_start < (select max(month_start) from months) as is_complete_month
from sizes as s
inner join months as m on m.month_start >= s.cohort_month
left join activity as a on s.cohort_month = a.cohort_month and m.month_start = a.month_start
