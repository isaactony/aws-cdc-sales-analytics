-- Scenario 6. How many days the stock on hand will last at the pace of the last 28 complete days.
with newest as (
    select max(date_day) as last_day from {{ ref('dim_dates') }} where is_complete_day
),

demand as (
    select
        i.product_id,
        sum(i.quantity) / 28.0 as daily_units,
        cast(sum(i.item_revenue) as double) / 28 as daily_revenue
    from {{ ref('fct_order_items') }} as i
    cross join newest as n
    where i.is_sale and i.order_date > {{ add_days('n.last_day', -28) }} and i.order_date <= n.last_day
    group by i.product_id
),

stock as (
    select
        p.product_id,
        p.product_name,
        p.category,
        s.quantity_on_hand,
        s.reorder_level,
        s.stockout_since,
        coalesce(d.daily_units, 0) as daily_units,
        coalesce(d.daily_revenue, 0) as daily_revenue,
        case
            when s.stockout_since is not null
                then greatest(0, date_diff('day', cast({{ nairobi('s.stockout_since') }} as date), n.last_day))
            else 0
        end as days_out_of_stock,
        s.quantity_on_hand / nullif(coalesce(d.daily_units, 0), 0) as days_of_cover
    from {{ ref('int_inventory_current') }} as s
    inner join {{ ref('dim_products') }} as p on s.product_id = p.product_id and p.is_current
    left join demand as d on s.product_id = d.product_id
    cross join newest as n
    where not s.is_deleted
)

select
    *,
    case
        when quantity_on_hand = 0 then 'Out of stock'
        when days_of_cover < 7 then 'Under a week'
        when quantity_on_hand <= reorder_level then 'Time to reorder'
        else 'Fine'
    end as risk,
    -- An estimate, and a low one, because the 28-day pace already includes the empty days
    days_out_of_stock * daily_revenue as estimated_lost_sales
from stock
