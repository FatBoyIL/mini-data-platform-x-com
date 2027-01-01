"""Generate synthetic email_events.parquet for Exercise #1 (MKTIN-250 + MKTIN-75 pattern).

Usage:
    uv run python scripts/generate_email_events.py
"""
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def p(name: str) -> str:
    return (RAW / f"{name}.parquet").as_posix()


def main() -> None:
    for req in ("campaigns", "orders"):
        if not (RAW / f"{req}.parquet").exists():
            raise SystemExit(f"Missing {req}.parquet - run generate_data.py first.")

    con = duckdb.connect()
    con.execute("SELECT setseed(0.25)")
    con.execute(f"""
        COPY (
            WITH email_campaigns AS (
                SELECT campaign_id
                FROM read_parquet('{p("campaigns")}')
                WHERE channel_id = 7
            ),
            sends AS (
                SELECT
                    row_number() OVER () AS send_seq,
                    CAST(1 + floor(random() * 40000) AS BIGINT) AS user_id,
                    (SELECT campaign_id FROM email_campaigns OFFSET CAST(floor(random() * 30) AS INTEGER) LIMIT 1) AS campaign_id,
                    CAST(current_date - 180 + CAST(floor(random() * 180) AS INTEGER) AS TIMESTAMP)
                        + to_seconds(CAST(floor(random() * 86400) AS BIGINT)) AS send_ts,
                    CASE WHEN random() < 0.10 THEN NULL
                         ELSE 'email_' || lpad(CAST(1 + CAST(floor(random() * 50) AS INTEGER) AS VARCHAR), 3, '0')
                    END AS utm_content
                FROM range(1, 30001)
            ),
            events AS (
                SELECT send_seq * 10 + 1 AS event_id, user_id, campaign_id, 'SENT' AS event_type,
                       send_ts AS event_ts, CAST(send_ts AS DATE) AS event_date, utm_content
                FROM sends
                UNION ALL
                SELECT send_seq * 10 + 2 AS event_id, user_id, campaign_id, 'OPEN' AS event_type,
                       send_ts + to_seconds(CAST(300 + floor(random() * 86000) AS BIGINT)) AS event_ts,
                       CAST(send_ts + to_seconds(CAST(300 + floor(random() * 86000) AS BIGINT)) AS DATE) AS event_date,
                       utm_content
                FROM sends
                WHERE random() < 0.40
                UNION ALL
                SELECT send_seq * 10 + 3 AS event_id, user_id, campaign_id, 'CLICK' AS event_type,
                       send_ts + to_seconds(CAST(600 + floor(random() * 89000) AS BIGINT)) AS event_ts,
                       CAST(send_ts + to_seconds(CAST(600 + floor(random() * 89000) AS BIGINT)) AS DATE) AS event_date,
                       utm_content
                FROM sends
                WHERE random() < 0.12
            )
            SELECT * REPLACE (CAST(event_ts AS DATE) AS event_date) FROM events ORDER BY event_ts, event_id
        ) TO '{p("email_events")}' (FORMAT parquet)
    """)

    rows = con.execute(f"""
        SELECT event_type, count(*) AS n
        FROM read_parquet('{p("email_events")}')
        GROUP BY 1 ORDER BY 2 DESC
    """).fetchall()
    total = sum(r[1] for r in rows)
    overlap = con.execute(f"""
        SELECT count(DISTINCT o.order_id)
        FROM read_parquet('{p("orders")}') o
        JOIN read_parquet('{p("email_events")}') e
          ON e.user_id = o.user_id
         AND e.event_type = 'SENT'
         AND e.event_ts < o.order_ts
         AND o.order_ts <= e.event_ts + INTERVAL 30 DAY
    """).fetchone()[0]
    con.close()

    print(f"Created data/raw/email_events.parquet ({total:,} rows): {rows}")
    print(f"Orders with at least 1 email SENT within 30 days prior: {overlap:,}")


if __name__ == "__main__":
    main()
