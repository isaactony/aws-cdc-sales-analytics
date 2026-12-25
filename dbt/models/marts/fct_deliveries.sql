select
    d.delivery_id,
    d.order_id,
    d.region,
    d.carrier,
    d.status,
    d.promised_at,
    d.shipped_at,
    d.delivered_at,
    cast({{ nairobi('d.promised_at') }} as date) as promised_date,
    d.delivered_at is not null as is_delivered,
    coalesce(d.delivered_at > d.promised_at, false) as is_late,
    case
        when d.delivered_at > d.promised_at then date_diff('second', d.promised_at, d.delivered_at) / 86400.0
        else 0
    end as days_late
from {{ ref('int_deliveries_current') }} as d
where not d.is_deleted
