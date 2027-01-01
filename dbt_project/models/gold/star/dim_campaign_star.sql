-- Star schema: ONE denormalized dimension (campaign + channel + channel group)
select
    c.campaign_id,
    c.campaign_name,
    c.campaign_objective,
    c.start_date,
    ch.channel_id,
    ch.channel_name,
    g.channel_group_id,
    g.channel_group_name
from {{ ref('stg_campaigns') }} c
inner join {{ ref('stg_channels') }} ch on c.channel_id = ch.channel_id
inner join {{ ref('stg_channel_groups') }} g on ch.channel_group_id = g.channel_group_id
