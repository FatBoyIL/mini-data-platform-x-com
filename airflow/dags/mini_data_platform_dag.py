"""Daily orchestration of the mini data platform.

generate_daily_data >> dbt_run >> dbt_test >> run_benchmark
(Inside the container the project is mounted at /opt/airflow/project.)
"""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

PROJECT = "/opt/airflow/project"
ENV = (
    f"export DBT_PROFILES_DIR={PROJECT}/airflow "
    f"MDP_RAW_PATH={PROJECT}/data/raw && cd {PROJECT}/dbt_project && "
)

default_args = {
    "owner": "jack",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="mini_data_platform",
    description="Append a day of raw data, build + test dbt models, benchmark Star vs Snowflake schema",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    tags=["practice", "dbt", "duckdb"],
) as dag:
    generate_daily_data = BashOperator(
        task_id="generate_daily_data",
        bash_command=f"cd {PROJECT} && python scripts/generate_data.py --append-day",
    )
    dbt_run = BashOperator(task_id="dbt_run", bash_command=ENV + "dbt run")
    dbt_test = BashOperator(task_id="dbt_test", bash_command=ENV + "dbt test")
    run_benchmark = BashOperator(
        task_id="run_benchmark",
        bash_command=f"cd {PROJECT} && python scripts/benchmark.py --queries-only",
    )

    generate_daily_data >> dbt_run >> dbt_test >> run_benchmark
