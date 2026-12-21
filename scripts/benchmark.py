"""Benchmark: full-refresh vs incremental, and Star vs Snowflake schema query latency.

Usage (from project root):
    uv run python scripts/benchmark.py                 # full benchmark (appends 1 day of data!)
    uv run python scripts/benchmark.py --queries-only  # only Star vs Snowflake query timing
"""
import argparse
import csv
import os
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = ROOT / "dbt_project"
DB_PATH = ROOT / "data" / "warehouse.duckdb"
RESULTS = ROOT / "data" / "benchmark_results.csv"
FACTS = ["fct_marketing_daily_star", "fct_marketing_daily_sf"]
RUNS = 20

STAR_SQL = """
SELECT c.channel_group_name, dt.month_start,
       sum(f.spend_usd) AS spend, sum(f.sessions) AS sessions, sum(f.orders) AS orders,
       round(sum(f.revenue_usd) / nullif(sum(f.spend_usd), 0), 4) AS roas
FROM gold.fct_marketing_daily_star f
JOIN gold.dim_campaign_star c ON c.campaign_id = f.campaign_id
JOIN gold.dim_date dt ON dt.date_day = f.activity_date
GROUP BY 1, 2 ORDER BY 1, 2
"""
SF_SQL = """
SELECT g.channel_group_name, dt.month_start,
       sum(f.spend_usd) AS spend, sum(f.sessions) AS sessions, sum(f.orders) AS orders,
       round(sum(f.revenue_usd) / nullif(sum(f.spend_usd), 0), 4) AS roas
FROM gold.fct_marketing_daily_sf f
JOIN gold.dim_campaign_sf c ON c.campaign_id = f.campaign_id
JOIN gold.dim_channel_sf ch ON ch.channel_id = c.channel_id
JOIN gold.dim_channel_group_sf g ON g.channel_group_id = ch.channel_group_id
JOIN gold.dim_date dt ON dt.date_day = f.activity_date
GROUP BY 1, 2 ORDER BY 1, 2
"""


def dbt_cmd(*args):
    sibling = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
    if sibling.exists():
        base = [str(sibling)]
    elif shutil.which("dbt"):
        base = [shutil.which("dbt")]
    else:
        base = ["uv", "run", "dbt"]
    return base + list(args)


def timed_dbt(label, *args):
    start = time.perf_counter()
    proc = subprocess.run(dbt_cmd(*args), cwd=DBT_DIR, capture_output=True, text=True)
    secs = time.perf_counter() - start
    if proc.returncode != 0:
        print(proc.stdout[-3000:], proc.stderr[-2000:])
        sys.exit(f"dbt failed during: {label}")
    print(f"  {label:<52s} {secs:6.2f} s")
    return secs


def fact_exec_seconds():
    """Sum of the in-engine execution_time dbt wrote to target/run_results.json for the 2 fact models."""
    import json
    data = json.loads((DBT_DIR / "target" / "run_results.json").read_text(encoding="utf-8"))
    return sum(r["execution_time"] for r in data["results"] if "fct_marketing_daily" in r["unique_id"])


def fact_rows():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    out = {t: con.execute(f"SELECT count(*) FROM gold.{t}").fetchone()[0] for t in FACTS}
    con.close()
    return out


def time_query(con, sql):
    for _ in range(2):  # warm-up
        con.execute(sql).fetchall()
    times = []
    for _ in range(RUNS):
        t0 = time.perf_counter()
        rows = con.execute(sql).fetchall()
        times.append((time.perf_counter() - t0) * 1000)
    return times, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries-only", action="store_true")
    args = ap.parse_args()
    results = []  # (metric, variant, value, unit, detail)

    if not args.queries_only:
        print("dbt timings (wall clock, includes dbt startup):")
        t_full_all = timed_dbt("full-refresh, whole project", "run", "--full-refresh")
        t_full_fact = timed_dbt("full-refresh, 2 fact tables only", "run", "--full-refresh", "--select", *FACTS)
        e_full_fact = fact_exec_seconds()
        before = fact_rows()
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_data.py"), "--append-day"], check=True,
                       stdout=subprocess.DEVNULL)
        print("  (appended 1 new day of raw data)")
        t_inc_all = timed_dbt("incremental, whole project", "run")
        t_inc_fact = timed_dbt("incremental, 2 fact tables only", "run", "--select", *FACTS)
        e_inc_fact = fact_exec_seconds()
        after = fact_rows()
        results += [
            ("dbt_run_seconds", "full_refresh_all", round(t_full_all, 3), "s", "whole project"),
            ("dbt_run_seconds", "incremental_all", round(t_inc_all, 3), "s", "whole project after +1 day"),
            ("dbt_run_seconds", "full_refresh_facts", round(t_full_fact, 3), "s", "2 fact tables"),
            ("dbt_run_seconds", "incremental_facts", round(t_inc_fact, 3), "s", "2 fact tables after +1 day"),
            ("fact_model_exec_s", "full_refresh_facts", round(e_full_fact, 3), "s", "dbt-reported model time (no startup)"),
            ("fact_model_exec_s", "incremental_facts", round(e_inc_fact, 3), "s", "dbt-reported model time (no startup)"),
            ("fact_rows", "star_before_after", f"{before[FACTS[0]]}->{after[FACTS[0]]}", "rows", "delete+insert added the new day"),
            ("fact_rows", "snowflake_before_after", f"{before[FACTS[1]]}->{after[FACTS[1]]}", "rows", ""),
        ]
        print(f"  fact model time only (dbt-reported): full-refresh {e_full_fact:.3f} s vs incremental {e_inc_fact:.3f} s")
        print(f"  fact rows star: {before[FACTS[0]]:,} -> {after[FACTS[0]]:,}; snowflake: {before[FACTS[1]]:,} -> {after[FACTS[1]]:,}")

    con = duckdb.connect(str(DB_PATH), read_only=True)
    star_t, star_rows = time_query(con, STAR_SQL)
    sf_t, sf_rows = time_query(con, SF_SQL)
    con.close()
    if star_rows != sf_rows:
        sys.exit("Star and Snowflake queries returned different results!")
    print(f"\nQuery benchmark: spend/sessions/orders/ROAS by channel_group x month ({len(star_rows)} result rows, {RUNS} runs)")
    for name, t, joins in (("star", star_t, 2), ("snowflake", sf_t, 4)):
        results.append(("query_ms_mean", name, round(statistics.mean(t), 3), "ms", f"{joins} joins"))
        results.append(("query_ms_median", name, round(statistics.median(t), 3), "ms", f"{joins} joins"))
        results.append(("query_ms_min", name, round(min(t), 3), "ms", f"{joins} joins"))
        results.append(("join_count", name, joins, "joins", ""))

    print(f"\n{'metric':<18}{'variant':<24}{'value':>14}  unit   detail")
    print("-" * 86)
    for m, v, val, u, d in results:
        print(f"{m:<18}{v:<24}{str(val):>14}  {u:<6} {d}")

    run_ts = datetime.now().isoformat(timespec="seconds")
    with open(RESULTS, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["run_ts", "metric", "variant", "value", "unit", "detail"])
        for r in results:
            w.writerow([run_ts, *r])
    print(f"\nWrote {RESULTS}")


if __name__ == "__main__":
    main()
