select
    cast(campaign_id as integer) as campaign_id,
    cast(channel_id as integer) as channel_id,
    trim(campaign_name) as campaign_name,
    objective as campaign_objective,
    cast(start_date as date) as start_date
from {{ ref('brz_campaigns') }}
qualify row_number() over (partition by campaign_id order by start_date desc) = 1
