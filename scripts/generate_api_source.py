"""Generate a synthetic paginated REST API response (JSON) and write it to Bronze Parquet."""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    rng = random.Random(2026)
    base_date = datetime(2026, 6, 1, 9, 0, 0)
    sources = ["hubspot_api", "clearbit_api", "meta_lead_api", "linkedin_lead_api"]
    stages = ["subscriber", "lead", "mql", "sql", "opportunity", "customer"]

    records = []
    total = 5000
    page_size = 100
    for i in range(1, total + 1):
        created = base_date + timedelta(minutes=rng.randint(0, 180 * 24 * 60))
        updated = created + timedelta(hours=rng.randint(1, 240))
        records.append(
            {
                "lead_id": f"API-LEAD-{i:06d}",
                "user_id": f"user_{rng.randint(1, 8000):05d}",
                "api_source": rng.choice(sources),
                "lifecycle_stage": rng.choices(stages, weights=[25, 30, 20, 12, 8, 5])[0],
                "lead_score": rng.randint(1, 100),
                "api_page": ((i - 1) // page_size) + 1,
                "created_at": created.isoformat(),
                "updated_at": updated.isoformat(),
            }
        )

    json_path = RAW_DIR / "api_leads_raw.json"
    parquet_path = RAW_DIR / "api_leads.parquet"
    json_path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    con = duckdb.connect()
    con.execute(
        f"""
        COPY (
            SELECT
                lead_id,
                user_id,
                api_source,
                lifecycle_stage,
                CAST(lead_score AS INTEGER) AS lead_score,
                CAST(api_page AS INTEGER) AS api_page,
                CAST(created_at AS TIMESTAMP) AS created_at,
                CAST(updated_at AS TIMESTAMP) AS updated_at
            FROM read_json_auto('{json_path.as_posix()}')
        ) TO '{parquet_path.as_posix()}' (FORMAT PARQUET)
        """
    )
    count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{parquet_path.as_posix()}')").fetchone()[0]
    print(f"Wrote {count} API lead rows to {parquet_path}")


if __name__ == "__main__":
    main()
