-- The current version in the history and the current state must agree, both ways
select coalesce(h.customer_id, c.customer_id) as customer_id
from (select * from {{ ref('int_customers_history') }} where is_current) as h
full outer join (select * from {{ ref('int_customers_current') }} where not is_deleted) as c
    on h.customer_id = c.customer_id
where h.customer_id is null or c.customer_id is null or h.region <> c.region
