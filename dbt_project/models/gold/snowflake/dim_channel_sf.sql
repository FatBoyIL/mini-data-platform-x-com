-- Snowflake schema, level 2: channel -> points to dim_channel_group_sf
select
    ch.channel_id,
    ch.channel_name,
    g.channel_group_id
from {{ ref('stg_channels') }} ch
inner join {{ ref('dim_channel_group_sf') }} g on ch.channel_group_id = g.channel_group_id
