-- Bronze: raw channel_groups.parquet exactly as landed (no cleaning)
select * from {{ raw_parquet('channel_groups') }}
