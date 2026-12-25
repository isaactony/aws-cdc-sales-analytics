-- Each version must end exactly where the next begins, and at most one may be current
{%- for table, key in [('customers', 'customer_id'), ('products', 'product_id')] %}
select '{{ table }}' as source_table, {{ key }} as id
from (
    select
        {{ key }},
        valid_from,
        valid_to,
        is_current,
        lead(valid_from) over (partition by {{ key }} order by version_number) as next_from
    from {{ ref('int_' ~ table ~ '_history') }}
) as versions
where valid_to < valid_from
    or (next_from is not null and (valid_to is null or valid_to <> next_from))
    or (next_from is not null and is_current)
{%- if not loop.last %}
union all
{%- endif %}
{%- endfor %}
