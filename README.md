# mini-data-platform

Personal practice project (local only): synthetic Marketing data -> **Apache Iceberg / Parquet Bronze** -> dbt **Silver** views -> **Gold** Star vs Snowflake schema -> benchmarks -> Airflow skeleton.
Read `docs/system-design.md` first.

## Layout
```
data/raw/            Parquet raw files (generated)        data/warehouse.duckdb   DuckDB warehouse
data/iceberg_*       Iceberg catalog + warehouse          data/benchmark_results.csv
dbt_project/         dbt models: bronze / silver / gold(star, snowflake)
scripts/             generate_data.py, iceberg_bronze.py, benchmark.py
airflow/             DAG + docker-compose (needs Docker Desktop)
docs/system-design.md
```

## Run (PyCharm terminal, PowerShell). First time only if `uv` is "not found":
```
$env:Path += ";$env:APPDATA\Python\Scripts"
```
Then, from the project root `C:\Users\huyng\mini-data-platform`:
```
uv sync
uv run python scripts/generate_data.py                 # make ~180 days of raw Parquet
uv run python scripts/iceberg_bronze.py                # Iceberg Bronze: 2 snapshots + DuckDB read
cd dbt_project
uv run dbt debug                                       # expect: All checks passed!
uv run dbt build                                       # models + tests
cd ..
uv run python scripts/benchmark.py                     # full-refresh vs incremental, Star vs Snowflake (adds 1 day each run)
uv run python scripts/generate_data.py --append-day    # add 1 new day manually, then: cd dbt_project; uv run dbt run
```
The dbt profile `mini_data_platform` lives in `~/.dbt/profiles.yml` (DuckDB file: `data/warehouse.duckdb`). Re-run `generate_data.py` without a flag to reset the raw data.

## Iceberg notes
- `iceberg_bronze.py` rebuilds the catalog each run. It prints 2 snapshots per table, time travel row counts, and a DuckDB `iceberg_scan` count.
- Windows: PyIceberg needs a plain `C:/...` warehouse path (not `file:///C:/...`), and DuckDB is given the table's latest `metadata.json` path.

## Airflow (optional, later)
Install Docker Desktop, then: `cd airflow; docker compose up -d` -> http://localhost:8080. DAG: `generate_daily_data >> dbt_run >> dbt_test >> run_benchmark`.
