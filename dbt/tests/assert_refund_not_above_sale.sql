-- Nobody gets back more than they paid for the item
select order_item_id from {{ ref('fct_order_items') }} where refund_amount > item_revenue
