select
    cast(event_id as varchar) as event_id,
    cast(user_id as varchar) as user_id,
    cast(campaign_id as varchar) as campaign_id,
    upper(trim(cast(event_type as varchar))) as event_type,
    cast(event_ts as timestamp) as event_ts,
    cast(event_date as date) as event_date,
    cast(utm_content as varchar) as utm_content
from {{ ref('brz_email_events') }}
qualify row_number() over (partition by event_id order by event_ts desc) = 1
