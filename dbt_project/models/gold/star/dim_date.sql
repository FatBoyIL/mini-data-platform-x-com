-- Calendar dimension: first spend day -> 1 year after the last one
with bounds as (
    select min(activity_date) as d0, max(activity_date) + 365 as d1 from {{ ref('stg_ad_spend_daily') }}
)
select
    cast(d as date) as date_day,
    year(d) as year_num,
    month(d) as month_num,
    cast(date_trunc('month', d) as date) as month_start,
    quarter(d) as quarter_num,
    dayofweek(d) as day_of_week,
    dayofweek(d) in (0, 6) as is_weekend
from bounds, generate_series(bounds.d0, bounds.d1, interval 1 day) as t(d)
