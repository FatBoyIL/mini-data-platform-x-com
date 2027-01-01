-- Calendar dimension: first spend day -> 1 year after the last one
with bounds as (
    select
        min(activity_date) as d0,
        max(activity_date) + 365 as d1
    from {{ ref('stg_ad_spend_daily') }}
)

select
    cast(t.d as date) as date_day,
    year(t.d) as year_num,
    month(t.d) as month_num,
    cast(date_trunc('month', t.d) as date) as month_start,
    quarter(t.d) as quarter_num,
    dayofweek(t.d) as day_of_week,
    dayofweek(t.d) in (0, 6) as is_weekend
from bounds
cross join generate_series(bounds.d0, bounds.d1, interval 1 day) as t (d)
