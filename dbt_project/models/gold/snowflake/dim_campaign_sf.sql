-- Snowflake schema, level 1: campaign -> points to dim_channel_sf
select
    c.campaign_id,
    c.campaign_name,
    c.campaign_objective,
    c.start_date,
    ch.channel_id
from {{ ref('stg_campaigns') }} c
inner join {{ ref('dim_channel_sf') }} ch on c.channel_id = ch.channel_id
