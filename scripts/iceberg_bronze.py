"""Apache Iceberg Bronze layer (local): SQLite catalog + file warehouse.

Writes raw.orders and raw.ad_spend_daily as real Iceberg tables in 2 batches (2 snapshots),
evolves the schema between batches, lists snapshots (time travel) and reads the table from DuckDB.

Usage (from project root, after generate_data.py):
    uv run python scripts/iceberg_bronze.py
"""
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow as pa
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.types import StringType

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CATALOG_DB = ROOT / "data" / "iceberg_catalog.db"
WAREHOUSE = ROOT / "data" / "iceberg_warehouse"
TABLES = {"orders": "order_date", "ad_spend_daily": "activity_date"}  # table -> partition-ish date column


def to_arrow(rel) -> pa.Table:
    for attr in ("to_arrow_table", "fetch_arrow_table", "arrow"):
        if hasattr(rel, attr):
            res = getattr(rel, attr)()
            return res.read_all() if hasattr(res, "read_all") else res
    raise RuntimeError("no arrow export on DuckDB relation")


def local_path(location: str) -> str:
    """Iceberg location (file:///C:/x/y or C:\\x\\y) -> plain forward-slash path usable by DuckDB."""
    loc = location.replace("\\", "/")
    if loc.startswith("file://"):
        loc = loc[len("file://"):]
    if re.match(r"^/[A-Za-z]:", loc):
        loc = loc[1:]
    return loc


def split_batches(name: str, date_col: str):
    """batch 1 = all days except the last one, batch 2 = the last day (a 'new arrival')."""
    con = duckdb.connect()
    src = (RAW / f"{name}.parquet").as_posix()
    last = con.execute(f"SELECT max({date_col}) FROM read_parquet('{src}')").fetchall()[0][0]
    b1 = to_arrow(con.sql(f"SELECT * FROM read_parquet('{src}') WHERE {date_col} < DATE '{last}'"))
    b2 = to_arrow(con.sql(f"SELECT * FROM read_parquet('{src}') WHERE {date_col} = DATE '{last}'"))
    con.close()
    return b1, b2, last


def main() -> None:
    if not (RAW / "orders.parquet").exists():
        sys.exit("Run 'uv run python scripts/generate_data.py' first.")
    # rebuild from scratch so the script is re-runnable
    CATALOG_DB.unlink(missing_ok=True)
    shutil.rmtree(WAREHOUSE, ignore_errors=True)
    WAREHOUSE.mkdir(parents=True, exist_ok=True)

    catalog = SqlCatalog(
        "local",
        uri=f"sqlite:///{CATALOG_DB.as_posix()}",
        # plain 'C:/...' path: PyIceberg 0.12 treats drive-letter paths as local files (file:///C:/ gives WinError 123)
        warehouse=WAREHOUSE.as_posix(),
    )
    catalog.create_namespace_if_not_exists("raw")
    print(f"Catalog : SQLite  {CATALOG_DB}")
    print(f"Warehouse: {WAREHOUSE}")

    tables = {}
    for name, date_col in TABLES.items():
        b1, b2, last = split_batches(name, date_col)
        t = catalog.create_table(f"raw.{name}", schema=b1.schema)
        t.append(b1)                                   # snapshot 1
        with t.update_schema() as upd:                 # schema evolution: add a column (metadata-only)
            upd.add_column("_ingest_batch", StringType(), doc="which load wrote the row")
        b2 = b2.append_column("_ingest_batch", pa.array(["batch_2"] * b2.num_rows, pa.string()))
        t.append(b2)                                   # snapshot 2
        tables[name] = t
        print(f"\nraw.{name}: batch1={b1.num_rows:,} rows, batch2={b2.num_rows:,} rows (day {last})")

    print("\n== Snapshots (time travel) ==")
    summary = {}
    for name, t in tables.items():
        snaps = t.snapshots()
        print(f"raw.{name}: {len(snaps)} snapshots; schema columns now: {[f.name for f in t.schema().fields]}")
        for s in snaps:
            props = getattr(s.summary, "additional_properties", None) or {}
            ts = datetime.fromtimestamp(s.timestamp_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            print(f"  snapshot_id={s.snapshot_id}  {ts}  op={s.summary.operation.value}  total-records={props.get('total-records')}")
        first, last_s = snaps[0], snaps[-1]
        n_first = t.scan(snapshot_id=first.snapshot_id).to_arrow().num_rows
        n_last = t.scan(snapshot_id=last_s.snapshot_id).to_arrow().num_rows
        print(f"  time travel: rows @snapshot1={n_first:,}  rows @latest={n_last:,}")
        summary[name] = (len(snaps), n_first, n_last)
        assert len(snaps) == 2 and n_last > n_first

    print("\n== DuckDB reads the Iceberg tables ==")
    con = duckdb.connect()
    con.execute("INSTALL iceberg")
    con.execute("LOAD iceberg")
    for name, t in tables.items():
        meta = local_path(t.metadata_location)
        n = con.execute(f"SELECT count(*) FROM iceberg_scan('{meta}')").fetchall()[0][0]
        nb = con.execute(
            f"SELECT count(*) FROM iceberg_scan('{meta}') WHERE _ingest_batch = 'batch_2'"
        ).fetchall()[0][0]
        print(f"raw.{name}: SELECT count(*) FROM iceberg_scan(...) = {n:,}  (rows from batch_2: {nb:,})")
        print(f"  metadata: {meta}")
        assert n == summary[name][2], f"DuckDB count {n} != PyIceberg latest {summary[name][2]}"
    con.close()
    print("\nIceberg Bronze OK")


if __name__ == "__main__":
    main()
