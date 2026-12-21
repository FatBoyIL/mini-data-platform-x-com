{# Only reprocess the last day already loaded + anything newer (1-day lookback for late data) #}
{% macro incremental_filter(date_col='activity_date') -%}
    {% if is_incremental() -%}
    where {{ date_col }} > (select max(activity_date) from {{ this }}) - 1
    {%- endif %}
{%- endmacro %}

{# Daily grain: one row per (activity_date, campaign_id). Shared by Star and Snowflake facts. #}
{% macro marketing_daily_core() -%}
with spend as (
    select activity_date, campaign_id, impressions, clicks, spend_usd
    from {{ ref('stg_ad_spend_daily') }}
    {{ incremental_filter('activity_date') }}
),
sess as (
    select activity_date, campaign_id, count(*) as sessions, count(distinct user_id) as users
    from {{ ref('stg_sessions') }}
    {{ incremental_filter('activity_date') }}
    group by 1, 2
),
ord as (
    select activity_date, campaign_id, count(*) as orders, sum(revenue_usd) as revenue_usd
    from {{ ref('stg_orders') }}
    {{ incremental_filter('activity_date') }}
    group by 1, 2
)
select
    s.activity_date,
    s.campaign_id,
    s.impressions,
    s.clicks,
    s.spend_usd,
    coalesce(se.sessions, 0) as sessions,
    coalesce(se.users, 0) as users,
    coalesce(o.orders, 0) as orders,
    coalesce(o.revenue_usd, 0)::decimal(18, 2) as revenue_usd
from spend s
left join sess se using (activity_date, campaign_id)
left join ord o using (activity_date, campaign_id)
{%- endmacro %}
