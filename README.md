# 🚀 mini-data-platform

> **A local data engineering playground inspired by how data actually flows at my company.**  
> Real-world workflow, synthetic data, and a few intentional shortcuts. 😂

This project is my attempt to recreate a simplified version of my company's data pipeline — from raw Marketing data to analytics-ready Gold models.

The workflow is inspired by the processes I see at work, but **roughly 70% is simulated, simplified, or adjusted** for learning purposes. It does not use company production data or reproduce the actual production infrastructure.

The goal is to understand how the pieces connect, not just learn each tool separately.

## 🎯 What I'm Trying to Learn

This is more than a collection of tools. I want to understand the full data lifecycle:

- How raw data gets ingested and stored.
- How Bronze and Silver layers are structured.
- How dbt transforms data into analytics-ready models.
- Why a Star Schema might perform differently from a Snowflake Schema.
- How incremental processing works compared with full refresh.
- How a workflow can eventually be orchestrated with Airflow.

**The main idea:** Build something that resembles a real company data pipeline, break it, fix it, benchmark it, and understand why each component exists.

*Local project. Synthetic data. Real learning. And yes, some parts are intentionally simplified. LOL.* 😎

## 🔄 Data Pipeline

```text
Synthetic Marketing Data
          │
          ▼
   📦 Raw Parquet Files
          │
          ▼
   🧊 Apache Iceberg
       Bronze Layer
          │
          ▼
     🛠️ dbt Silver
       Views & Cleaning
          │
          ▼
      🥇 dbt Gold
   Star Schema vs Snowflake
          │
          ▼
     📊 Benchmarks
 Full-refresh vs Incremental
          │
          ▼
    🌬️ Airflow Skeleton
    Pipeline Orchestration
```

## 🧰 Tech Stack

| Tool | What it does |
|---|---|
| 🦆 DuckDB | Local analytical warehouse |
| 🧊 Apache Iceberg | Bronze tables, snapshots, and time travel |
| 🪵 Apache Parquet | Columnar storage for raw data |
| 🛠️ dbt | Silver transformations and Gold data models |
| 📊 Python | Data generation, pipeline scripts, and benchmarks |
| 🌬️ Apache Airflow | Workflow orchestration skeleton |

## 📁 Project Structure

```text
mini-data-platform/
│
├── 📂 data/
│   ├── raw/                  # Generated raw Parquet files
│   ├── warehouse.duckdb      # Local DuckDB warehouse
│   ├── iceberg_*/            # Iceberg catalog + warehouse
│   └── benchmark_results.csv
│
├── 📂 dbt_project/
│   └── models/
│       ├── bronze/
│       ├── silver/
│       └── gold/
│           ├── star/
│           └── snowflake/
│
├── 📂 scripts/
│   ├── generate_data.py
│   ├── iceberg_bronze.py
│   └── benchmark.py
│
├── 📂 airflow/
│   ├── DAG
│   └── docker-compose.yml
│
└── 📂 docs/
    └── system-design.md
```

## ⚡ Getting Started

**Environment:** Windows + PyCharm Terminal + PowerShell

### 1. Read the system design

Start here before running anything:

```text
docs/system-design.md
```

### 2. Install dependencies

From the project root:

```powershell
uv sync
```

If PowerShell cannot find `uv`, add its scripts directory to your PATH:

```powershell
$env:Path += ";$env:APPDATA\Python\Scripts"
```

### 3. Generate raw data

```powershell
uv run python scripts/generate_data.py
```

Generates approximately 180 days of synthetic Marketing data in Parquet format.

### 4. Build the Iceberg Bronze layer

```powershell
uv run python scripts/iceberg_bronze.py
```

This script:
- Rebuilds the Iceberg catalog.
- Creates Bronze tables.
- Generates two snapshots per table.
- Demonstrates snapshot time travel and row counts.
- Reads the latest Iceberg data through DuckDB's `iceberg_scan`.

### 5. Run dbt

Move into the dbt project:

```powershell
cd dbt_project
```

Check the connection:

```powershell
uv run dbt debug
```

Expected result:

```text
All checks passed!
```

Build models and run tests:

```powershell
uv run dbt build
```

### 6. Benchmark the data models

Return to the project root:

```powershell
cd ..
```

Run:

```powershell
uv run python scripts/benchmark.py
```

The benchmark compares:

- Full-refresh vs incremental processing.
- Star schema vs Snowflake schema.

**Heads-up:** Each benchmark run adds one new day of data.

### 7. Simulate a new daily data load

Generate one additional day:

```powershell
uv run python scripts/generate_data.py --append-day
```

Then run dbt again:

```powershell
cd dbt_project
uv run dbt run
```

This simulates a basic daily data update.

## 🧊 Iceberg Notes

A few Windows-specific details worth remembering:

- `iceberg_bronze.py` rebuilds the catalog every time it runs.
- PyIceberg requires a plain warehouse path such as `C:/...`, not `file:///C:/...`.
- DuckDB reads the latest Iceberg metadata using the table's `metadata.json` path.

## 🌬️ Airflow — Optional / Later

Airflow is included as a basic orchestration skeleton. It is not required to run the core pipeline.

After installing Docker Desktop:

```powershell
cd airflow
docker compose up -d
```

Open the Airflow UI:

```text
http://localhost:8080
```

The intended DAG flow:

```text
generate_daily_data
        ↓
      dbt_run
        ↓
     dbt_test
        ↓
   run_benchmark
```
