# System Design - Mini Data Platform (Marketing funnel)

Personal practice project. Local only: DuckDB + dbt + Apache Iceberg (+ Airflow skeleton). No company data or systems.

## 1. Business context
Marketing wants one daily view of the funnel: **Ad Spend -> Sessions -> Orders -> ROAS** by campaign, channel and channel group.
Synthetic data (180 days): 240 campaigns, ~43k ad-spend rows, ~100k sessions, ~15k orders.
Main question: *"What is spend, sessions, orders and ROAS per channel group per month?"*

## 2. Architecture

```mermaid
flowchart LR
    G[generate_data.py<br/>DuckDB] --> P[(Parquet<br/>data/raw)]
    P --> IB[(Iceberg Bronze<br/>raw.orders, raw.ad_spend_daily<br/>SQLite catalog)]
    P --> B[Bronze views<br/>brz_*]
    B --> S[Silver views<br/>stg_* clean + dedupe]
    S --> GS[Gold Star<br/>dim_campaign_star + fct]
    S --> GF[Gold Snowflake<br/>dim_campaign_sf -> dim_channel_sf -> dim_channel_group_sf + fct]
    GS --> BM[benchmark.py<br/>query latency, full vs incremental]
    GF --> BM
    AF[Airflow DAG<br/>generate_daily_data >> dbt_run >> dbt_test >> run_benchmark] -.-> G
    AF -.-> S
```

## 3. Medallion layers (dbt + DuckDB, one warehouse file)
| Layer | Schema | Materialization | What happens |
|---|---|---|---|
| Bronze | `bronze` | view | Reads raw Parquet as landed (`read_parquet`). No cleaning. |
| Silver | `silver` | **view** | Cast types, rename columns, trim text, de-duplicate (`qualify row_number()`). Tests: unique / not_null / relationships. |
| Gold | `gold` | table; facts = **incremental** | Business marts: Star and Snowflake models + `dim_date`. |

### Iceberg Bronze (raw layer as an open table format)
`scripts/iceberg_bronze.py` lands `raw.orders` and `raw.ad_spend_daily` as real **Apache Iceberg** tables
(SQLite catalog `data/iceberg_catalog.db`, files in `data/iceberg_warehouse/`).
- **Snapshots:** each append creates an immutable snapshot (batch 1 = history, batch 2 = newest day) -> **time travel**
  (read the table as of snapshot 1 vs latest) and safe rollback.
- **Schema evolution:** a column (`_ingest_batch`) is added between batches as a metadata-only change - old files are not rewritten, old rows read as NULL.
- **Open format + catalog:** data files (Parquet) + metadata (JSON/Avro) + a catalog = the same pattern modern platforms use for raw layers on object storage;
  any engine (PyIceberg, DuckDB `iceberg_scan`, Spark, Snowflake) can read it. Here DuckDB reads it with `INSTALL iceberg; LOAD iceberg;`.
- dbt Bronze currently reads Parquet so the main pipeline stays simple; next step = point `brz_*` at `iceberg_scan(...)`.

## 4. Modeling comparison (Gold)
| | Star | Snowflake schema |
|---|---|---|
| Campaign dimension | one denormalized `dim_campaign_star` (campaign + channel + channel group) | `dim_campaign_sf` -> `dim_channel_sf` -> `dim_channel_group_sf` |
| Joins for the ROAS query | 2 (campaign dim, date) | 4 (campaign, channel, group, date) |
| Pros | simpler SQL, fewer joins | less duplication, one place to change a channel group |
| Cons | repeated text values | more joins, harder for BI users |
Both facts hold identical numbers (checked by a dbt test); `benchmark.py` compares query latency.

## 5. Optimization & FinOps trade-offs
- **Silver `view` vs `table`:** view = zero storage, always fresh, but recomputes cleaning on every read; table = faster reads, costs storage + a refresh step. Start with view, switch a model to table only when it is slow or heavily reused.
- **`full-refresh` vs `incremental` (`delete+insert`, `unique_key=[activity_date, campaign_id]`):** full-refresh rebuilds all rows (simple, cost grows with history); incremental processes only the last day + 1 day lookback (cost ~constant, needs a correct key and filter). `--append-day` creates real new rows to test it.
- **Cost proxy locally:** runtime and rows processed. At 43k rows differences are tiny (dbt startup dominates); the pattern matters when the table reaches millions of rows.

## 6. Orchestration (Airflow)
`generate_daily_data >> dbt_run >> dbt_test >> run_benchmark`, daily, retries=2, retry_delay=5 min.
Failure handling: a failed task retries 2x; downstream tasks wait; `dbt_test` failing blocks the benchmark. Skeleton in `airflow/` (needs Docker; not yet run).
