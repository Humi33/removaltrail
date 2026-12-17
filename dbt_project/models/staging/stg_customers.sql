select customer_id, first_name, last_name, lower(email) as email, phone, dob, postcode, city
from {{ source('raw', 'customers') }}
