-- SCD Type 2. Names, emails and phone numbers stop at silver, so nobody needs them to read gold.
select
    version_key as customer_key,
    customer_id,
    region,
    marketing_channel,
    created_at as joined_at,
    version_number,
    valid_from,
    valid_to,
    is_current
from {{ ref('int_customers_history') }}
