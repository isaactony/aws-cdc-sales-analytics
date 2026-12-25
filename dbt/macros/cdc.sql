{# Read one bronze table as typed events. Deleted rows are read from the before-image. #}
{% macro typed_events(table) %}
{%- set spec = source_tables()[table] %}
with events as (
    select
        *,
        case when operation = 'delete' then coalesce(before_payload, payload) else payload end as source_row
    from {{ source('bronze', table) }}
)

select
    event_id,
    operation,
    -- A full load row has no commit time. Any real change is newer, so the load sorts first
    coalesce(commit_ts_us, 0) as commit_ts_us,
    coalesce(log_position, 0) as log_position,
    coalesce(transaction_record_id, 0) as transaction_record_id,
    kinesis_sequence,
    ingested_at_us,
    operation = 'delete' as is_deleted
    {%- for name, kind in spec['columns'] %},
    {{ typed(json_text('source_row', name), kind) }} as {{ name }}
    {%- endfor %}
from events
{% endmacro %}

{# Commit times can tie, so each step breaks the ties of the one before it #}
{% macro newest_first() %}commit_ts_us desc, log_position desc, transaction_record_id desc, kinesis_sequence desc, ingested_at_us desc{% endmacro %}
{% macro oldest_first() %}commit_ts_us, log_position, transaction_record_id, kinesis_sequence, ingested_at_us{% endmacro %}

{% macro new_events(table) %}
select * from {{ ref('stg_shop__' ~ table) }}
{%- if is_incremental() %}
where ingested_at_us > (
    select coalesce(max(ingested_at_us), 0) - {{ var('lookback_minutes') }} * 60000000 from {{ this }}
)
{%- endif %}
{% endmacro %}

{# One row per key, holding its newest state. A late, older event can never replace a newer one,
   because the row already stored competes with the new events. Deleted rows stay, marked as deleted. #}
{% macro current_state(table) %}
{%- set spec = source_tables()[table] %}
{%- set columns = event_columns() + ['is_deleted'] + spec['columns'] | map(attribute=0) | list %}
with incoming as (
    {{ new_events(table) }}
),

candidates as (
    select {{ columns | join(', ') }} from incoming
    {%- if is_incremental() %}
    union all
    select {{ columns | join(', ') }} from {{ this }}
    where {{ spec['key'] }} in (select {{ spec['key'] }} from incoming)
    {%- endif %}
),

ranked as (
    select
        *,
        row_number() over (partition by {{ spec['key'] }} order by {{ newest_first() }}) as recency
    from candidates
)

select {{ columns | join(', ') }}
from ranked
where recency = 1
{% endmacro %}

{# SCD Type 2 from the change log: one row per change, so nothing is missed between runs.
   When a key gets a new event its whole history is rebuilt, which also repairs late arrivals. #}
{% macro change_history(table) %}
{%- set spec = source_tables()[table] %}
{%- set columns = spec['columns'] | map(attribute=0) | list %}
with incoming as (
    {{ new_events(table) }}
),

events as (
    select * from {{ ref('stg_shop__' ~ table) }}
    where {{ spec['key'] }} in (select {{ spec['key'] }} from incoming)
),

first_copies as (
    select *, row_number() over (partition by event_id order by kinesis_sequence, ingested_at_us) as copy_number
    from events
),

ordered as (
    select
        *,
        lead(commit_ts_us) over (partition by {{ spec['key'] }} order by {{ oldest_first() }}) as next_commit_ts_us,
        row_number() over (partition by {{ spec['key'] }} order by {{ oldest_first() }}) as version_number
    from first_copies
    where copy_number = 1
)

select
    event_id as version_key,
    {{ columns | join(', ') }},
    version_number,
    case when version_number = 1 then created_at else {{ microseconds_to_timestamp('commit_ts_us') }} end as valid_from,
    {{ microseconds_to_timestamp('next_commit_ts_us') }} as valid_to,
    next_commit_ts_us is null as is_current,
    ingested_at_us
from ordered
where not is_deleted
{% endmacro %}
