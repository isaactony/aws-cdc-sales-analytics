{{ config(unique_key='payment_id') }}

{{ current_state('payments') }}
