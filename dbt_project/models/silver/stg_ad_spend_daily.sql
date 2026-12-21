select
    cast(activity_date as date) as activity_date,
    cast(campaign_id as integer) as campaign_id,
    cast(impressions as bigint) as impressions,
    cast(clicks as bigint) as clicks,
    cast(spend_usd as decimal(18, 2)) as spend_usd
from {{ ref('brz_ad_spend_daily') }}
qualify row_number() over (partition by activity_date, campaign_id order by impressions desc) = 1
