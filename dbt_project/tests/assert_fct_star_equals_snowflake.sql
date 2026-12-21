-- Star and Snowflake facts must contain identical numbers (same source, same grain)
select 'mismatch' as problem
from (
    select count(*) as n, sum(spend_usd) as spend, sum(revenue_usd) as revenue, sum(sessions) as sessions from {{ ref('fct_marketing_daily_star') }}
) s
cross join (
    select count(*) as n, sum(spend_usd) as spend, sum(revenue_usd) as revenue, sum(sessions) as sessions from {{ ref('fct_marketing_daily_sf') }}
) f
where s.n <> f.n or s.spend <> f.spend or s.revenue <> f.revenue or s.sessions <> f.sessions
