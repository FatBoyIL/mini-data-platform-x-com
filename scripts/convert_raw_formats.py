"""Convert data/raw/ from Parquet into realistic mixed file formats:
  - CSV:      orders.csv, ad_spend_daily.csv, channels.csv, channel_groups.csv
  - Excel:    campaigns.xlsx
  - JSONL:    sessions.jsonl, email_events.jsonl
  - API JSON: fx_rates.json (live HTTPS call to Frankfurter API)
  - Markdown: channel_owners.md
Removes old .parquet files in data/raw/ and removes data/landing/.
"""
from __future__ import annotations

import shutil
import urllib.request
from pathlib import Path

import duckdb
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
LANDING = ROOT / "data" / "landing"

con = duckdb.connect()

# 1. CSV files
for name in ["orders", "ad_spend_daily", "channels", "channel_groups"]:
    src = RAW / f"{name}.parquet"
    dst = RAW / f"{name}.csv"
    if src.exists():
        con.execute(f"COPY (SELECT * FROM read_parquet('{src.as_posix()}')) TO '{dst.as_posix()}' (HEADER, DELIMITER ',')")
        print(f"Created {dst.name}")

# 2. JSONL files
for name in ["sessions", "email_events"]:
    src = RAW / f"{name}.parquet"
    dst = RAW / f"{name}.jsonl"
    if src.exists():
        con.execute(f"COPY (SELECT * FROM read_parquet('{src.as_posix()}')) TO '{dst.as_posix()}' (FORMAT JSON)")
        print(f"Created {dst.name}")

# 3. Excel (.xlsx) for campaigns
camp_src = RAW / "campaigns.parquet"
camp_dst = RAW / "campaigns.xlsx"
if camp_src.exists():
    cols = [d[0] for d in con.execute(f"SELECT * FROM read_parquet('{camp_src.as_posix()}') LIMIT 0").description]
    rows = con.execute(f"SELECT * FROM read_parquet('{camp_src.as_posix()}')").fetchall()
    wb = Workbook()
    ws = wb.active
    ws.title = "campaigns"
    ws.append(cols)
    for r in rows:
        ws.append([str(v) if hasattr(v, "isoformat") else v for v in r])
    wb.save(camp_dst)
    print(f"Created {camp_dst.name} ({len(rows)} rows)")

# 4. Live API JSON (fx_rates.json)
fx_src = LANDING / "fx_rates_api.json"
fx_dst = RAW / "fx_rates.json"
if fx_src.exists():
    shutil.copy2(fx_src, fx_dst)
else:
    url = "https://api.frankfurter.app/2026-06-28..2026-12-24?from=USD&to=EUR,GBP,JPY"
    req = urllib.request.Request(url, headers={"User-Agent": "mini-data-platform/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        fx_dst.write_text(resp.read().decode("utf-8"), encoding="utf-8")
print(f"Created {fx_dst.name}")

# 5. Markdown lookup table (channel_owners.md)
md_dst = RAW / "channel_owners.md"
md_dst.write_text(
    """# Channel Owners & SLA Reference

| channel_code | team_name | target_roas | sla_hours |
| --- | --- | --- | --- |
| paid_search | Performance Marketing | 3.5 | 24 |
| paid_social | Demand Gen | 2.8 | 24 |
| email | Lifecycle Marketing | 5.0 | 12 |
| organic_search | SEO & Content | 6.0 | 48 |
""",
    encoding="utf-8",
)
print(f"Created {md_dst.name}")

# 6. Remove old parquet & mock json in data/raw/ and remove data/landing/
for p in list(RAW.glob("*.parquet")) + [RAW / "api_leads_raw.json"]:
    if p.exists():
        p.unlink()
if LANDING.exists():
    shutil.rmtree(LANDING)

# Verify DuckDB excel extension works on campaigns.xlsx
con.execute("INSTALL excel; LOAD excel;")
cnt = con.execute(f"SELECT COUNT(*) FROM read_xlsx('{camp_dst.as_posix()}', header=true)").fetchone()[0]
print(f"DuckDB read_xlsx verified on campaigns.xlsx: {cnt} rows")
