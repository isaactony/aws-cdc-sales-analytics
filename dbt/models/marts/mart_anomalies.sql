-- Scenario 8. Each day against its own past only, so it would work live.
-- Orders are compared with the same weekday, refunds and payment failures with the last four weeks.
-- Payment failures are a percentage of tries, or every busy day would look like an outage.
-- Few refunds or failures are good news, so only high values count for those two.
with series as (
    {%- for metric, column in [('orders', 'orders_placed'), ('refunds', 'refunds'), ('payment_failure_rate', '100.0 * payment_failures / nullif(payment_attempts, 0)')] %}
    select date_day, weekday_number, is_promotion_day, '{{ metric }}' as metric, coalesce(cast({{ column }} as double), 0) as actual
    from {{ ref('mart_daily_sales') }}
    where is_complete_day
    {%- if not loop.last %}
    union all
    {%- endif %}
    {%- endfor %}
),

expected as (
    select
        *,
        case
            when metric = 'orders' then {{ median('actual') }} over (
                partition by metric, weekday_number order by date_day rows between 6 preceding and 1 preceding
            )
            else {{ median('actual') }} over (
                partition by metric order by date_day rows between 28 preceding and 1 preceding
            )
        end as expected,
        row_number() over (partition by metric order by date_day) as days_seen
    from series
),

distance as (
    -- On a log scale, twice as many and half as many are equally strange
    select *, ln((actual + 1) / (expected + 1)) as surprise from expected
),

spread as (
    select
        *,
        1.4826 * {{ median('abs(surprise)') }} over (
            partition by metric order by date_day rows between 56 preceding and 1 preceding
        ) as usual_surprise
    from distance
),

scored as (
    select *, surprise / greatest(usual_surprise, 0.05) as score from spread
)

select
    date_day,
    metric,
    actual,
    expected,
    score,
    is_promotion_day,
    days_seen > 42 as has_enough_history,
    days_seen > 42 and not is_promotion_day
    and (score > {{ var('anomaly_threshold', 4) }} or (metric = 'orders' and score < -{{ var('anomaly_threshold', 4) }}))
        as is_anomaly,
    case when score > 0 then 'high' else 'low' end as direction
from scored
