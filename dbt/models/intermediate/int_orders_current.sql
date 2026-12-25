{{ config(unique_key='order_id') }}

{{ current_state('orders') }}
