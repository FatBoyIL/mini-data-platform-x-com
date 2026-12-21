-- Bronze: raw channels.parquet exactly as landed (no cleaning)
select * from {{ raw_parquet('channels') }}
