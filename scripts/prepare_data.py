"""Rebuild the bundled datasets from the source tables. No network access.

    uv run python scripts/prepare_data.py          write data.csv, manifest.json, manifest.sha256
    uv run python scripts/prepare_data.py --check  fail if the committed files differ
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

from rowproof.canonical import digest, sha256_hex
from rowproof.registry import Manifest

ROOT = Path(__file__).resolve().parents[1] / "data"
AIRPORTS = {"Los Angeles": "LAX", "Phoenix": "PHX", "San Diego": "SAN", "San Francisco": "SFO", "Seattle": "SEA"}


def read_wide(name: str) -> list[dict[str, str]]:
    with (ROOT / name / "source" / "wide.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def airlines() -> tuple[list[str], list[list[str]], list[dict]]:
    wide = read_wide("airlines")
    cell = {(r["airline"], r["status"], city): r[city] for r in wide for city in AIRPORTS}
    line = {(r["airline"], r["status"]): i for i, r in enumerate(wide, start=2)}
    rows, refs = [], []
    for airline, prefix in (("Alaska", "AK"), ("America West", "AW")):
        for city, code in AIRPORTS.items():
            row_id = f"{prefix}-{code}"
            rows.append([row_id, airline, code, cell[airline, "On time", city], cell[airline, "Delayed", city]])
            refs.append({"row_id": row_id, "on_time": {"line": line[airline, "On time"], "column": city},
                         "delayed": {"line": line[airline, "Delayed"], "column": city}})
    return ["row_id", "airline", "airport", "on_time", "delayed"], rows, refs


def admissions() -> tuple[list[str], list[list[str]], list[dict]]:
    wide = read_wide("admissions")
    cell = {(r["admit"], r["gender"], d): r[d] for r in wide for d in "ABCDEF"}
    line = {(r["admit"], r["gender"]): i for i, r in enumerate(wide, start=2)}
    rows, refs = [], []
    for dept in "ABCDEF":
        for sex in ("Male", "Female"):
            row_id = f"{dept}-{sex[0]}"
            rows.append([row_id, dept, sex, cell["Admitted", sex, dept], cell["Rejected", sex, dept]])
            refs.append({"row_id": row_id, "admitted": {"line": line["Admitted", sex], "column": dept},
                         "rejected": {"line": line["Rejected", sex], "column": dept}})
    return ["row_id", "department", "group", "admitted", "rejected"], rows, refs


def carriers() -> tuple[list[str], list[list[str]], list[dict]]:
    with (ROOT / "carriers" / "source" / "counts.csv").open(encoding="utf-8", newline="") as handle:
        cells = list(csv.DictReader(handle))
    rows = [[f"{r['carrier']}-{r['origin']}", r["carrier"], r["origin"], r["on_time"], r["late"]] for r in cells]
    refs = [{"row_id": row[0], "counts": {"line": i}, "flights": {"Reporting_Airline": row[1], "Origin": row[2], "ArrDel15": "0 or 1"}}
            for i, row in enumerate(rows, start=2)]
    return ["row_id", "airline", "airport", "on_time", "late"], rows, refs


def campaign() -> tuple[list[str], list[list[str]], list[dict]]:
    wide = read_wide("campaign")
    rows = [[f"{r['campaign']}-{r['audience']}", r["campaign"], r["audience"], r["events"], str(int(r["total"]) - int(r["events"]))] for r in wide]
    return ["row_id", "campaign", "audience", "converted", "not_converted"], rows, [{"row_id": r[0], "line": i} for i, r in enumerate(rows, start=2)]


def build(name: str, maker) -> dict[str, bytes]:
    header, rows, refs = maker()
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows([header, *rows])
    data = buffer.getvalue().encode("utf-8")
    definition = json.loads((ROOT / name / "definition.json").read_text("utf-8"))
    manifest = Manifest.model_validate({
        **definition,
        "csv_header": header,
        "csv_sha256": sha256_hex(data),
        "row_count": len(rows),
        "represented_count": sum(int(r[-1]) + int(r[-2]) for r in rows),
    })
    return {
        "data.csv": data,
        "source/cells.json": (json.dumps(refs, indent=1) + "\n").encode(),
        "manifest.json": (json.dumps(manifest.dump(), indent=2, ensure_ascii=False) + "\n").encode(),
        "manifest.sha256": f"{digest(manifest.dump())}  manifest (canonical JSON)\n".encode(),
    }


def main() -> int:
    check, failed = "--check" in sys.argv, False
    for name, maker in (("airlines", airlines), ("admissions", admissions), ("carriers", carriers), ("campaign", campaign)):
        for relative, content in build(name, maker).items():
            path = ROOT / name / relative
            if check:
                same = path.exists() and path.read_bytes() == content
                failed |= not same
                print(f"{'ok  ' if same else 'DIFF'} {name}/{relative}")
            else:
                path.write_bytes(content)
                print(f"wrote {name}/{relative}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
