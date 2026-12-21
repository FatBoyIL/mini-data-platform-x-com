-- Bronze: raw campaigns.parquet exactly as landed (no cleaning)
select * from {{ raw_parquet('campaigns') }}
