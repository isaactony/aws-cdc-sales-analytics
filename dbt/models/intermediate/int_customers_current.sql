{{ config(unique_key='customer_id') }}

{{ current_state('customers') }}
