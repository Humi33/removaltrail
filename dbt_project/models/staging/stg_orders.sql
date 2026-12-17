select order_id, customer_id, amount_gbp, order_date from {{ source('raw', 'orders') }}
