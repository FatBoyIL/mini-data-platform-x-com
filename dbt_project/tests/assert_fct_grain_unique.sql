-- One row per (activity_date, campaign_id) in both facts
select activity_date, campaign_id, count(*) as n from {{ ref('fct_marketing_daily_star') }} group by 1, 2 having count(*) > 1
union all
select activity_date, campaign_id, count(*) as n from {{ ref('fct_marketing_daily_sf') }} group by 1, 2 having count(*) > 1
