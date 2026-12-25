{# The columns we read from each source table. Adding a new source column starts here. #}
{% macro source_tables() %}
  {{ return({
    'customers': {'key': 'customer_id', 'columns': [
      ['customer_id', 'bigint'], ['full_name', 'varchar'], ['email', 'varchar'], ['phone', 'varchar'],
      ['region', 'varchar'], ['marketing_channel', 'varchar'], ['created_at', 'timestamp'], ['updated_at', 'timestamp']]},
    'products': {'key': 'product_id', 'columns': [
      ['product_id', 'bigint'], ['sku', 'varchar'], ['product_name', 'varchar'], ['category', 'varchar'],
      ['unit_price', 'money'], ['unit_cost', 'money'], ['is_active', 'boolean'],
      ['created_at', 'timestamp'], ['updated_at', 'timestamp']]},
    'inventory': {'key': 'product_id', 'columns': [
      ['product_id', 'bigint'], ['quantity_on_hand', 'integer'], ['reorder_level', 'integer'],
      ['stockout_since', 'timestamp'], ['last_restocked_at', 'timestamp'], ['updated_at', 'timestamp']]},
    'orders': {'key': 'order_id', 'columns': [
      ['order_id', 'bigint'], ['customer_id', 'bigint'], ['order_ts', 'timestamp'], ['sales_channel', 'varchar'],
      ['status', 'varchar'], ['cancel_reason', 'varchar'], ['subtotal', 'money'], ['discount_amount', 'money'],
      ['delivery_fee', 'money'], ['total_amount', 'money'], ['updated_at', 'timestamp']]},
    'order_items': {'key': 'order_item_id', 'columns': [
      ['order_item_id', 'bigint'], ['order_id', 'bigint'], ['product_id', 'bigint'], ['quantity', 'integer'],
      ['unit_price', 'money'], ['unit_cost', 'money'], ['discount_amount', 'money'], ['line_total', 'money'],
      ['updated_at', 'timestamp']]},
    'payments': {'key': 'payment_id', 'columns': [
      ['payment_id', 'bigint'], ['order_id', 'bigint'], ['attempt_no', 'integer'], ['method', 'varchar'],
      ['status', 'varchar'], ['failure_reason', 'varchar'], ['amount', 'money'],
      ['created_at', 'timestamp'], ['updated_at', 'timestamp']]},
    'deliveries': {'key': 'delivery_id', 'columns': [
      ['delivery_id', 'bigint'], ['order_id', 'bigint'], ['region', 'varchar'], ['carrier', 'varchar'],
      ['status', 'varchar'], ['promised_at', 'timestamp'], ['shipped_at', 'timestamp'], ['delivered_at', 'timestamp'],
      ['updated_at', 'timestamp']]},
    'refunds': {'key': 'refund_id', 'columns': [
      ['refund_id', 'bigint'], ['order_item_id', 'bigint'], ['order_id', 'bigint'], ['amount', 'money'],
      ['reason', 'varchar'], ['created_at', 'timestamp'], ['updated_at', 'timestamp']]},
  }) }}
{% endmacro %}

{% macro typed(text, kind) %}
  {%- if kind == 'timestamp' -%}{{ text_to_timestamp(text) }}
  {%- elif kind == 'money' -%}cast({{ text }} as decimal(12, 2))
  {%- elif kind == 'boolean' -%}(lower({{ text }}) in ('true', 't', '1'))
  {%- else -%}cast({{ text }} as {{ kind }}){%- endif -%}
{% endmacro %}

{# Which event and where it sits in the order of changes #}
{% macro event_columns() %}
  {{ return(['event_id', 'operation', 'commit_ts_us', 'log_position', 'transaction_record_id',
             'kinesis_sequence', 'ingested_at_us']) }}
{% endmacro %}
