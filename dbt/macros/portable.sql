{# Every difference between DuckDB and Athena lives in this file. Models never name an engine. #}

{% macro json_text(column, key) %}{{ return(adapter.dispatch('json_text', 'shop')(column, key)) }}{% endmacro %}
{% macro duckdb__json_text(column, key) %}json_extract_string({{ column }}, '$.{{ key }}'){% endmacro %}
{% macro athena__json_text(column, key) %}json_extract_scalar({{ column }}, '$.{{ key }}'){% endmacro %}

{# DMS may send 2026-12-25T10:00:00.123456Z or 2026-12-25 10:00:00.123456+00. All times here are UTC.
   On Athena, only the _nanos function keeps the microseconds. The plain one cuts them to milliseconds. #}
{% macro text_to_timestamp(text) %}{{ return(adapter.dispatch('text_to_timestamp', 'shop')(text)) }}{% endmacro %}
{% macro duckdb__text_to_timestamp(text) %}cast(cast({{ text }} as timestamptz) at time zone 'UTC' as timestamp){% endmacro %}
{% macro athena__text_to_timestamp(text) %}cast(from_iso8601_timestamp_nanos(regexp_replace(replace({{ text }}, ' ', 'T'), '(Z|[+]00(:?00)?)?$', '') || 'Z') at time zone 'UTC' as timestamp(6)){% endmacro %}

{% macro microseconds_to_timestamp(column) %}{{ return(adapter.dispatch('microseconds_to_timestamp', 'shop')(column)) }}{% endmacro %}
{% macro duckdb__microseconds_to_timestamp(column) %}make_timestamp({{ column }}){% endmacro %}
{% macro athena__microseconds_to_timestamp(column) %}cast(from_unixtime_nanos({{ column }} * 1000) at time zone 'UTC' as timestamp(6)){% endmacro %}

{% macro median(column) %}{{ return(adapter.dispatch('median', 'shop')(column)) }}{% endmacro %}
{% macro duckdb__median(column) %}median({{ column }}){% endmacro %}
{% macro athena__median(column) %}approx_percentile({{ column }}, 0.5){% endmacro %}

{% macro percentile(column, share) %}{{ return(adapter.dispatch('percentile', 'shop')(column, share)) }}{% endmacro %}
{% macro duckdb__percentile(column, share) %}quantile_cont({{ column }}, {{ share }}){% endmacro %}
{% macro athena__percentile(column, share) %}approx_percentile({{ column }}, {{ share }}){% endmacro %}

{# Monday is 1 in both #}
{% macro weekday(column) %}{{ return(adapter.dispatch('weekday', 'shop')(column)) }}{% endmacro %}
{% macro duckdb__weekday(column) %}isodow({{ column }}){% endmacro %}
{% macro athena__weekday(column) %}day_of_week({{ column }}){% endmacro %}

{# One row per day between two date columns of a one-row relation #}
{% macro days_from(relation, start, end) %}{{ return(adapter.dispatch('days_from', 'shop')(relation, start, end)) }}{% endmacro %}
{% macro duckdb__days_from(relation, start, end) %}(select cast(t.d as date) as day from {{ relation }} cross join unnest(generate_series({{ start }}, {{ end }}, interval 1 day)) as t(d)){% endmacro %}
{% macro athena__days_from(relation, start, end) %}(select t.d as day from {{ relation }} cross join unnest(sequence({{ start }}, {{ end }}, interval '1' day)) as t(d)){% endmacro %}

{% macro add_days(column, n) %}cast({{ column }} + interval '{{ n }}' day as date){% endmacro %}

{# Kenya is UTC+3 all year, with no clock changes #}
{% macro nairobi(column) %}({{ column }} + interval '3' hour){% endmacro %}

{# Use one name for each layer's schema: shop_silver on AWS, silver on a laptop #}
{% macro generate_schema_name(custom_schema_name, node) %}
  {%- if custom_schema_name is none -%}{{ target.schema }}
  {%- elif target.type == 'athena' -%}{{ target.schema }}_{{ custom_schema_name | trim }}
  {%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{% endmacro %}
