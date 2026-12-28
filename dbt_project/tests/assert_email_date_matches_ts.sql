-- event_date must be the calendar date of event_ts
select *
from {{ ref('stg_email_events') }}
where event_date <> cast(event_ts as date)
