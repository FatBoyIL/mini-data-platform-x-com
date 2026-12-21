select
    cast(channel_group_id as integer) as channel_group_id,
    trim(channel_group_name) as channel_group_name
from {{ ref('brz_channel_groups') }}
qualify row_number() over (partition by channel_group_id order by channel_group_name) = 1
