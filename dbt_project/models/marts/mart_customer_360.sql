-- One row per customer with spend and ticket counts: a derived copy of personal data.
select c.customer_id, c.first_name || ' ' || c.last_name as full_name, c.email, c.phone, c.dob, c.city,
       coalesce(o.orders, 0) as orders, coalesce(o.spend_gbp, 0) as spend_gbp, coalesce(t.tickets, 0) as tickets
from {{ ref('stg_customers') }} c
left join (select customer_id, count(*) orders, sum(amount_gbp) spend_gbp from {{ ref('stg_orders') }} group by 1) o using (customer_id)
left join (select customer_id, count(*) tickets from {{ ref('stg_support_tickets') }} group by 1) t using (customer_id)
