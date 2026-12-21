-- Bronze: raw sessions.parquet exactly as landed (no cleaning)
select * from {{ raw_parquet('sessions') }}
