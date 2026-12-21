select
    cast(order_id as bigint) as order_id,
    cast(session_id as bigint) as session_id,
    cast(order_ts as timestamp) as order_ts,
    cast(order_date as date) as activity_date,
    cast(campaign_id as integer) as campaign_id,
    cast(user_id as bigint) as user_id,
    cast(revenue_usd as decimal(18, 2)) as revenue_usd
from {{ ref('brz_orders') }}
qualify row_number() over (partition by order_id order by order_ts) = 1
