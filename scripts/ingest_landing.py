"""Create realistic multi-format Landing Zone files and ingest them into Bronze Parquet.

Landing formats demonstrated (data/landing/):
  1. Live HTTPS REST API JSON  -> fx_rates_api.json   (Frankfurter public FX API)
  2. Excel spreadsheet (.xlsx) -> channel_budgets.xlsx
  3. CSV export (.csv)         -> orders_sample.csv
  4. JSON Lines log (.jsonl)   -> email_events.jsonl
  5. Markdown table (.md)      -> channel_owners.md

Then converts every landing file into standardized Bronze Parquet under data/raw/.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import duckdb
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
LANDING = ROOT / "data" / "landing"
RAW = ROOT / "data" / "raw"
LANDING.mkdir(parents=True, exist_ok=True)
RAW.mkdir(parents=True, exist_ok=True)


def fetch_live_fx_api() -> Path:
    url = "https://api.frankfurter.app/2026-06-28..2026-12-24?from=USD&to=EUR,GBP,JPY"
    req = urllib.request.Request(url, headers={"User-Agent": "mini-data-platform/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        status = resp.status
        payload = json.loads(resp.read().decode("utf-8"))
    out = LANDING / "fx_rates_api.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[1/5 API JSON] HTTP {status} from {url} -> {out.name} ({len(payload.get('rates', {}))} dates)")
    return out


def create_excel_budgets() -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "channel_budgets"
    ws.append(["month", "channel_id", "planned_budget_usd", "owner"])
    rows = [
        ("2026-07", "CH01", 120000, "Paid Search Team"),
        ("2026-07", "CH02", 85000, "Paid Social Team"),
        ("2026-07", "CH03", 15000, "Lifecycle Email Team"),
        ("2026-08", "CH01", 125000, "Paid Search Team"),
        ("2026-08", "CH02", 90000, "Paid Social Team"),
        ("2026-08", "CH03", 18000, "Lifecycle Email Team"),
        ("2026-09", "CH01", 130000, "Paid Search Team"),
        ("2026-09", "CH02", 92000, "Paid Social Team"),
        ("2026-09", "CH03", 20000, "Lifecycle Email Team"),
    ]
    for r in rows:
        ws.append(list(r))
    out = LANDING / "channel_budgets.xlsx"
    wb.save(out)
    print(f"[2/5 Excel] Wrote {len(rows)} rows -> {out.name}")
    return out


def export_csv_and_jsonl() -> tuple[Path, Path]:
    con = duckdb.connect()
    csv_out = LANDING / "orders_export.csv"
    jsonl_out = LANDING / "email_events.jsonl"
    con.execute(
        f"COPY (SELECT * FROM read_parquet('{(RAW / 'orders.parquet').as_posix()}') LIMIT 1000) "
        f"TO '{csv_out.as_posix()}' (HEADER, DELIMITER ',')"
    )
    con.execute(
        f"COPY (SELECT * FROM read_parquet('{(RAW / 'email_events.parquet').as_posix()}') LIMIT 2000) "
        f"TO '{jsonl_out.as_posix()}' (FORMAT JSON)"
    )
    print(f"[3/5 CSV]   Wrote 1,000 rows -> {csv_out.name}")
    print(f"[4/5 JSONL] Wrote 2,000 rows -> {jsonl_out.name}")
    return csv_out, jsonl_out


def create_markdown_lookup() -> Path:
    md = """# Channel Owners & SLA Reference

| channel_code | team_name | target_roas | sla_hours |
| --- | --- | --- | --- |
| paid_search | Performance Marketing | 3.5 | 24 |
| paid_social | Demand Gen | 2.8 | 24 |
| email | Lifecycle Marketing | 5.0 | 12 |
| organic_search | SEO & Content | 6.0 | 48 |
"""
    out = LANDING / "channel_owners.md"
    out.write_text(md, encoding="utf-8")
    print(f"[5/5 Markdown] Wrote lookup table -> {out.name}")
    return out


def ingest_all_to_bronze(fx_json: Path, xlsx: Path, md_path: Path) -> None:
    con = duckdb.connect()

    # 1) Flatten nested live API JSON -> fx_rates.parquet
    payload = json.loads(fx_json.read_text(encoding="utf-8"))
    base = payload.get("base", "USD")
    flat_fx = []
    for rate_date, currencies in payload.get("rates", {}).items():
        for ccy, rate in currencies.items():
            flat_fx.append({"rate_date": rate_date, "base_currency": base, "target_currency": ccy, "fx_rate": float(rate)})
    flat_fx_tmp = LANDING / "_fx_flat_tmp.json"
    flat_fx_tmp.write_text(json.dumps(flat_fx), encoding="utf-8")
    con.execute(
        f"COPY (SELECT CAST(rate_date AS DATE) AS rate_date, base_currency, target_currency, CAST(fx_rate AS DOUBLE) AS fx_rate "
        f"FROM read_json_auto('{flat_fx_tmp.as_posix()}')) TO '{(RAW / 'fx_rates.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    flat_fx_tmp.unlink(missing_ok=True)

    # 2) Excel (.xlsx) -> channel_budgets.parquet
    from openpyxl import load_workbook
    wb = load_workbook(xlsx, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    headers = rows[0]
    budget_records = [dict(zip(headers, r)) for r in rows[1:]]
    tmp_b = LANDING / "_budgets_tmp.json"
    tmp_b.write_text(json.dumps(budget_records), encoding="utf-8")
    con.execute(
        f"COPY (SELECT month, channel_id, CAST(planned_budget_usd AS DOUBLE) AS planned_budget_usd, owner "
        f"FROM read_json_auto('{tmp_b.as_posix()}')) TO '{(RAW / 'channel_budgets.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    tmp_b.unlink(missing_ok=True)

    # 3) Markdown table (.md) -> channel_owners.parquet
    md_lines = [ln.strip() for ln in md_path.read_text(encoding="utf-8").splitlines() if ln.strip().startswith("|")]
    md_headers = [c.strip() for c in md_lines[0].strip("|").split("|")]
    md_records = []
    for ln in md_lines[2:]:
        vals = [c.strip() for c in ln.strip("|").split("|")]
        md_records.append(dict(zip(md_headers, vals)))
    tmp_m = LANDING / "_md_tmp.json"
    tmp_m.write_text(json.dumps(md_records), encoding="utf-8")
    con.execute(
        f"COPY (SELECT channel_code, team_name, CAST(target_roas AS DOUBLE) AS target_roas, CAST(sla_hours AS INTEGER) AS sla_hours "
        f"FROM read_json_auto('{tmp_m.as_posix()}')) TO '{(RAW / 'channel_owners.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    tmp_m.unlink(missing_ok=True)

    print("\nBronze Parquet outputs verified:")
    for name in ["fx_rates.parquet", "channel_budgets.parquet", "channel_owners.parquet"]:
        cnt = con.execute(f"SELECT COUNT(*) FROM read_parquet('{(RAW / name).as_posix()}')").fetchone()[0]
        print(f"  data/raw/{name}: {cnt} rows")


def main() -> None:
    fx_json = fetch_live_fx_api()
    xlsx = create_excel_budgets()
    export_csv_and_jsonl()
    md_path = create_markdown_lookup()
    ingest_all_to_bronze(fx_json, xlsx, md_path)


if __name__ == "__main__":
    main()
