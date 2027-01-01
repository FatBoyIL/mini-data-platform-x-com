-- Snowflake schema, level 3 (outermost): channel group
select
    channel_group_id,
    channel_group_name
from {{ ref('stg_channel_groups') }}
