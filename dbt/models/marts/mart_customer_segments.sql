-- Scenario 4. Recency, frequency and money, each scored 1 to 5.
with today as (
    select max(date_day) as last_day from {{ ref('dim_dates') }}
),

customers as (
    select
        customer_id,
        max(order_date) as last_order_date,
        count(*) as purchases,
        sum(net_revenue) as net_revenue
    from {{ ref('fct_orders') }}
    where is_sale
    group by customer_id
),

scored as (
    select
        c.*,
        date_diff('day', c.last_order_date, t.last_day) as days_since_last_order,
        ntile(5) over (order by c.last_order_date, c.customer_id) as recency_score,
        -- Fixed bands, because so many customers share the same small counts
        case
            when c.purchases >= 9 then 5
            when c.purchases >= 5 then 4
            when c.purchases >= 3 then 3
            when c.purchases = 2 then 2
            else 1
        end as frequency_score,
        ntile(5) over (order by c.net_revenue, c.customer_id) as money_score
    from customers as c
    cross join today as t
)

select
    s.*,
    d.region,
    d.marketing_channel,
    case
        when s.recency_score >= 4 and s.frequency_score >= 4 then 'Champions'
        when s.recency_score >= 3 and s.frequency_score >= 3 then 'Loyal'
        when s.recency_score >= 4 then 'New or promising'
        when s.frequency_score >= 4 then 'Big buyers slipping away'
        when s.recency_score >= 2 then 'Cooling down'
        else 'Lost'
    end as segment
from scored as s
inner join {{ ref('dim_customers') }} as d on s.customer_id = d.customer_id and d.is_current
