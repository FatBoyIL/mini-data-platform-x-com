select
    cast(channel_id as integer) as channel_id,
    cast(channel_group_id as integer) as channel_group_id,
    trim(channel_name) as channel_name
from {{ ref('brz_channels') }}
qualify row_number() over (partition by channel_id order by channel_name) = 1
