select contact_id, full_name, lower(email) as email, phone, source from {{ source('raw', 'marketing_contacts') }}
