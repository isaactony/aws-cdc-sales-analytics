{{ config(unique_key='order_item_id') }}

{{ current_state('order_items') }}
