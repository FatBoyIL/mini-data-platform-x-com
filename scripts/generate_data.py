"""Generate synthetic Marketing Parquet files (Bronze raw layer) with DuckDB.

Usage (from project root):
    uv run python scripts/generate_data.py               # full 180-day dataset
    uv run python scripts/generate_data.py --append-day  # add 1 new day (for incremental runs)
"""
import argparse
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DAYS = 180
N_CAMPAIGNS = 240
SESSIONS_PER_DAY = 600      # x weekday factor x noise  -> ~100k sessions over 180 days
ORDER_RATE = 0.15           # share of sessions that convert -> ~15k orders

CHANNEL_GROUPS = "(1,'Paid Search'),(2,'Paid Social'),(3,'Display'),(4,'Owned & Organic')"
CHANNELS = (
    "(1,1,'Google Ads'),(2,1,'Bing Ads'),(3,2,'Facebook'),(4,2,'LinkedIn'),"
    "(5,2,'TikTok'),(6,3,'Programmatic Display'),(7,4,'Email'),(8,4,'Organic Search')"
)


def p(name: str) -> str:
    return (RAW / f"{name}.parquet").as_posix()


def build_days(con, dates_sql: str, session_offset: int, order_offset: int) -> None:
    """Create temp tables new_spend / new_sessions / new_orders for the given dates."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE days AS {dates_sql}")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE new_spend AS
        SELECT activity_date, campaign_id,
               CAST(imp AS BIGINT) AS impressions,
               CAST(imp * ctr AS BIGINT) AS clicks,
               CAST(round(imp * ctr * cpc, 2) AS DECIMAL(18,2)) AS spend_usd
        FROM (
            SELECT d.activity_date, c.campaign_id,
                   (2000 + random() * 18000)
                     * (0.5 + (c.campaign_id % 7) / 7.0)
                     * CASE WHEN dayofweek(d.activity_date) IN (0, 6) THEN 0.7 ELSE 1.0 END AS imp,
                   0.01 + random() * 0.04 AS ctr,
                   CASE WHEN c.channel_id IN (7, 8) THEN 0.02
                        ELSE 0.4 + random() * 2.1 END AS cpc
            FROM days d CROSS JOIN read_parquet('__CAMP__') c
        )
    """.replace("__CAMP__", p("campaigns")))
    con.execute("""
        CREATE OR REPLACE TEMP TABLE new_sessions AS
        SELECT %d + row_number() OVER (ORDER BY activity_date, i) AS session_id,
               CAST(activity_date AS TIMESTAMP) + to_seconds(CAST(floor(random() * (86400 - 1800)) AS BIGINT)) AS session_ts,
               activity_date,
               CAST(1 + floor(random() * %d) AS BIGINT) AS campaign_id,
               CAST(1 + floor(random() * 40000) AS BIGINT) AS user_id,
               (['desktop', 'mobile', 'tablet'])[1 + CAST(floor(random() * 3) AS INTEGER)] AS device_type
        FROM (
            SELECT activity_date,
                   CAST(%d * CASE WHEN dayofweek(activity_date) IN (0, 6) THEN 0.75 ELSE 1.0 END
                        * (0.8 + 0.4 * random()) AS INTEGER) AS n
            FROM days
        ) d, unnest(range(1, d.n + 1)) AS u(i)
    """ % (session_offset, N_CAMPAIGNS, SESSIONS_PER_DAY))
    con.execute("""
        CREATE OR REPLACE TEMP TABLE new_orders AS
        SELECT %d + row_number() OVER (ORDER BY session_ts) AS order_id,
               session_id,
               session_ts + to_seconds(CAST(floor(random() * 1500) AS BIGINT)) AS order_ts,
               activity_date AS order_date,
               campaign_id, user_id,
               CAST(round(20 + pow(random(), 2) * 780, 2) AS DECIMAL(18,2)) AS revenue_usd
        FROM new_sessions
        WHERE random() < %s
    """ % (order_offset, ORDER_RATE))


def full_load() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SELECT setseed(0.42)")
    con.execute(f"COPY (SELECT * FROM (VALUES {CHANNEL_GROUPS}) t(channel_group_id, channel_group_name)) "
                f"TO '{p('channel_groups')}' (FORMAT parquet)")
    con.execute(f"COPY (SELECT * FROM (VALUES {CHANNELS}) t(channel_id, channel_group_id, channel_name)) "
                f"TO '{p('channels')}' (FORMAT parquet)")
    con.execute(f"""
        COPY (
            SELECT CAST(i AS BIGINT) AS campaign_id,
                   CAST(((i - 1) % 8) + 1 AS BIGINT) AS channel_id,
                   ch.channel_name || ' - ' || obj || ' #' || CAST(i AS VARCHAR) AS campaign_name,
                   obj AS objective,
                   CAST(current_date - {DAYS + 60} + CAST(i %% 60 AS INTEGER) AS DATE) AS start_date
            FROM range(1, {N_CAMPAIGNS} + 1) r(i)
            JOIN (SELECT * FROM (VALUES {CHANNELS}) t(channel_id, channel_group_id, channel_name)) ch
              ON ch.channel_id = ((r.i - 1) %% 8) + 1
            CROSS JOIN LATERAL (SELECT (['Brand','Retargeting','Prospecting','Promo'])[1 + (r.i %% 4)] AS obj)
        ) TO '{p('campaigns')}' (FORMAT parquet)
    """.replace("%%", "%"))
    dates = (f"SELECT CAST(d AS DATE) AS activity_date FROM generate_series("
             f"current_date - {DAYS}, current_date - 1, INTERVAL 1 DAY) t(d)")
    build_days(con, dates, 0, 0)
    for src, name in (("new_spend", "ad_spend_daily"), ("new_sessions", "sessions"), ("new_orders", "orders")):
        con.execute(f"COPY (SELECT * FROM {src} ORDER BY 1) TO '{p(name)}' (FORMAT parquet)")
    report(con)
    con.close()


def append_day() -> None:
    for name in ("campaigns", "ad_spend_daily", "sessions", "orders"):
        if not (RAW / f"{name}.parquet").exists():
            sys.exit(f"Missing {name}.parquet - run 'uv run python scripts/generate_data.py' first.")
    con = duckdb.connect()
    last = con.execute(f"SELECT max(activity_date) FROM read_parquet('{p('ad_spend_daily')}')").fetchone()[0]
    s_off = con.execute(f"SELECT max(session_id) FROM read_parquet('{p('sessions')}')").fetchone()[0]
    o_off = con.execute(f"SELECT max(order_id) FROM read_parquet('{p('orders')}')").fetchone()[0]
    con.execute(f"SELECT setseed({(last.toordinal() % 1000) / 1000.0})")
    build_days(con, f"SELECT DATE '{last}' + 1 AS activity_date", s_off, o_off)
    new_day = con.execute("SELECT activity_date FROM days").fetchone()[0]
    for src, name in (("new_spend", "ad_spend_daily"), ("new_sessions", "sessions"), ("new_orders", "orders")):
        tmp = RAW / f"{name}.parquet.tmp"
        con.execute(f"COPY (SELECT * FROM read_parquet('{p(name)}') UNION ALL BY NAME SELECT * FROM {src}) "
                    f"TO '{tmp.as_posix()}' (FORMAT parquet)")
    con.close()  # release file handles before replacing files (Windows)
    for name in ("ad_spend_daily", "sessions", "orders"):
        os.replace(RAW / f"{name}.parquet.tmp", RAW / f"{name}.parquet")
    print(f"Appended day {new_day}")
    con = duckdb.connect()
    report(con)
    con.close()


def report(con) -> None:
    for name in ("channel_groups", "channels", "campaigns", "ad_spend_daily", "sessions", "orders"):
        n = con.execute(f"SELECT count(*) FROM read_parquet('{p(name)}')").fetchone()[0]
        print(f"  {name + '.parquet':28s} {n:>9,} rows")
    lo, hi = con.execute(f"SELECT min(activity_date), max(activity_date) FROM read_parquet('{p('ad_spend_daily')}')").fetchone()
    print(f"  date range: {lo} -> {hi}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--append-day", action="store_true", help="append 1 new day of data")
    args = ap.parse_args()
    print(f"Raw folder: {RAW}")
    append_day() if args.append_day else full_load()
