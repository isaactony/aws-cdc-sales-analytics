-- One row per source table: how fresh it is, how late changes arrive, and how many were delivered twice.
-- Latency counts changes only. A full load has no commit time.
with events as (
    {%- for table in source_tables() %}
    select '{{ table }}' as table_name, event_id, operation, commit_ts_us, ingested_at_us
    from {{ source('bronze', table) }}
    {%- if not loop.last %}
    union all
    {%- endif %}
    {%- endfor %}
),

first_copies as (
    select
        table_name,
        event_id,
        operation,
        min(ingested_at_us) as ingested_at_us,
        cast(min(ingested_at_us) - min(commit_ts_us) as double) / 1000000 as seconds_to_bronze,
        count(*) as copies
    from events
    group by table_name, event_id, operation
)

select
    table_name,
    sum(copies) as events,
    sum(copies) - count(*) as duplicates,
    sum(case when operation = 'load' then 1 else 0 end) as loaded,
    sum(case when operation = 'insert' then 1 else 0 end) as inserts,
    sum(case when operation = 'update' then 1 else 0 end) as updates,
    sum(case when operation = 'delete' then 1 else 0 end) as deletes,
    {{ microseconds_to_timestamp('max(ingested_at_us)') }} as last_arrival_at,
    {{ percentile('seconds_to_bronze', 0.5) }} as p50_seconds,
    {{ percentile('seconds_to_bronze', 0.95) }} as p95_seconds
from first_copies
group by table_name
