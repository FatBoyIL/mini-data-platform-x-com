-- Bronze: raw ad_spend_daily.parquet exactly as landed (no cleaning)
select * from {{ raw_parquet('ad_spend_daily') }}
