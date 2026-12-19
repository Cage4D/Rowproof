"""Load every bundled dataset exactly as the server does, and fail on any problem."""

from pathlib import Path

from rowproof.registry import Catalog

catalog = Catalog.load(Path(__file__).resolve().parents[1] / "data")
for name, dataset in catalog.datasets.items():
    m = dataset.manifest
    print(f"ok   {name}: {m.row_count} records, {m.represented_count:,} {m.represented_unit}, csv {m.csv_sha256[:12]}")
for name, reason in catalog.unavailable.items():
    print(f"FAIL {name}: {reason}")
raise SystemExit(1 if catalog.unavailable else 0)
