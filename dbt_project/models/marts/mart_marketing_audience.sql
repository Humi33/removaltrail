-- Everyone marketing can email: customers plus event/web contacts.
select 'C-' || customer_id as audience_key, first_name || ' ' || last_name as full_name, email, phone, 'customer' as origin
from {{ ref('stg_customers') }}
union all
select 'M-' || contact_id, full_name, email, phone, source from {{ ref('stg_marketing_contacts') }}
