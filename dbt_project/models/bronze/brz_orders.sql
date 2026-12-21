-- Bronze: raw orders.parquet exactly as landed (no cleaning)
select * from {{ raw_parquet('orders') }}
