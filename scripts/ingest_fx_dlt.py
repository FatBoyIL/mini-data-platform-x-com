"""Replace raw_dlt.fx_rates with one row per USD rate date from Frankfurter."""

import json
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

import dlt
import duckdb

DATA = Path(__file__).resolve().parents[1] / "data"
WAREHOUSE = DATA / "warehouse.duckdb"
URL = "https://api.frankfurter.app/2026-06-28..2026-12-24?from=USD&to=EUR,GBP,JPY"


def main() -> None:
    request = Request(URL, headers={"User-Agent": "mini-data-platform/1.0"})
    with urlopen(request, timeout=30) as response:
        data = json.load(response)

    if data["base"] != "USD" or not data["rates"]:
        raise ValueError("Expected a non-empty set of USD rates from Frankfurter")

    rows = [
        {
            "rate_date": date.fromisoformat(day),
            "base_currency": data["base"],
            "eur": rates["EUR"],
            "gbp": rates["GBP"],
            "jpy": rates["JPY"],
        }
        for day, rates in data["rates"].items()
    ]

    DATA.mkdir(exist_ok=True)
    pipeline = dlt.pipeline(
        pipeline_name="frankfurter_fx",
        pipelines_dir=str(DATA / "dlt"),
        destination=dlt.destinations.duckdb(str(WAREHOUSE)),
        dataset_name="raw_dlt",
    )
    pipeline.run(rows, table_name="fx_rates", write_disposition="replace")

    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        count = con.execute("select count(*) from raw_dlt.fx_rates").fetchone()[0]
    if count != len(rows):
        raise RuntimeError(f"Expected {len(rows)} rate dates but found {count}")
    print(f"Loaded {count} rows into raw_dlt.fx_rates")


if __name__ == "__main__":
    main()
