-- One row per day from the first order to the last. The calendar holds only what the business knows ahead.
with bounds as (
    select
        min(cast({{ nairobi('order_ts') }} as date)) as first_day,
        max(cast({{ nairobi('order_ts') }} as date)) as last_day
    from {{ ref('int_orders_current') }}
),

days as (
    select day as date_day
    from {{ days_from('bounds', 'first_day', 'last_day') }} as spine
)

select
    date_day,
    cast(extract(year from date_day) as integer) as year_number,
    cast(extract(month from date_day) as integer) as month_number,
    cast(date_trunc('month', date_day) as date) as month_start,
    cast({{ weekday('date_day') }} as integer) as weekday_number,
    {{ weekday('date_day') }} in (6, 7) as is_weekend,
    -- Black Friday, the last Friday in November
    extract(month from date_day) = 11
    and {{ weekday('date_day') }} = 5
    and extract(month from {{ add_days('date_day', 7) }}) = 12 as is_promotion_day,
    -- The newest day may still be filling up
    date_day < (select last_day from bounds) as is_complete_day
from days
