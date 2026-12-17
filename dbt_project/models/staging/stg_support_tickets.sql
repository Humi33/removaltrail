select ticket_id, customer_id, contact_name, lower(contact_email) as contact_email, created_at
from {{ source('raw', 'support_tickets') }}
