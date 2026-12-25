with attempts as (
    select
        p.*,
        row_number() over (partition by p.order_id order by p.attempt_no desc) = 1 as is_last_attempt
    from {{ ref('int_payments_current') }} as p
    where not p.is_deleted
)

select
    a.payment_id,
    a.order_id,
    a.attempt_no,
    a.method,
    a.status,
    a.failure_reason,
    a.amount,
    a.created_at as attempted_at,
    cast({{ nairobi('a.created_at') }} as date) as attempt_date,
    a.is_last_attempt,
    -- The order was lost here: the final try failed and the shop cancelled it
    a.is_last_attempt and a.status = 'failed' and o.status = 'cancelled' as is_lost_order
from attempts as a
inner join {{ ref('int_orders_current') }} as o on a.order_id = o.order_id and not o.is_deleted
