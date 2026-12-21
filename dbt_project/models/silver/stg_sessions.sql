select
    cast(session_id as bigint) as session_id,
    cast(session_ts as timestamp) as session_ts,
    cast(activity_date as date) as activity_date,
    cast(campaign_id as integer) as campaign_id,
    cast(user_id as bigint) as user_id,
    lower(device_type) as device_type
from {{ ref('brz_sessions') }}
qualify row_number() over (partition by session_id order by session_ts) = 1
