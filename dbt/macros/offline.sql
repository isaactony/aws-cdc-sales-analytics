{# dbt asks the warehouse whether a table exists before it builds an incremental model.
   scripts/check_athena_sql.py has no warehouse, so it gives the answer itself, and checks both. #}
{% macro is_incremental() %}
  {%- if var('offline', none) is not none -%}{{ return(var('offline') == 'incremental') }}
  {%- else -%}{{ return(dbt.is_incremental()) }}{%- endif -%}
{% endmacro %}
