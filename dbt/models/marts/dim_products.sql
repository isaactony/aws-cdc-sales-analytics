-- SCD Type 2. Price and cost are the list values while the version was valid.
select
    version_key as product_key,
    product_id,
    sku,
    product_name,
    category,
    unit_price,
    unit_cost,
    is_active,
    version_number,
    valid_from,
    valid_to,
    is_current
from {{ ref('int_products_history') }}
