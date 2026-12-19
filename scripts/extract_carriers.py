"""Rebuild data/carriers/source/counts.csv from the public US flight file, using the rule in SELECTION.md.

    curl -LO https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_10.zip
    uv run python scripts/extract_carriers.py On_Time_..._2026_10.zip          compare with the committed counts
    uv run python scripts/extract_carriers.py On_Time_..._2026_10.zip --write  replace them

Counts are taken twice, once with plain Python and once with DuckDB, and must agree.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import duckdb

OUT = Path(__file__).resolve().parents[1] / "data" / "carriers" / "source"
SHA256 = "7f876bd9087b402e9cb16cc9d91cca9a87f5b9f521ca60631512342e043b8b7a"
MINIMUM, KEEP = 100, 8


def by_hand(archive: zipfile.ZipFile, member: str) -> tuple[Counter, Counter, Counter]:
    scheduled, counted, late = Counter(), Counter(), Counter()
    with archive.open(member) as raw:
        for row in csv.DictReader(io.TextIOWrapper(raw, "utf-8", newline="")):
            carrier, origin, flag = row["Reporting_Airline"], row["Origin"], row["ArrDel15"]
            scheduled[carrier] += 1
            if flag:
                counted[carrier, origin] += 1
                late[carrier, origin] += flag.startswith("1")
    return scheduled, counted, late


def by_sql(path: str) -> dict:
    rows = duckdb.sql(
        "SELECT Reporting_Airline, Origin, count(*), count(*) FILTER (WHERE ArrDel15::DOUBLE = 1) "
        f"FROM read_csv('{path}', all_varchar=true, header=true, null_padding=true) WHERE coalesce(ArrDel15, '') <> '' GROUP BY 1, 2").fetchall()
    return {(c, o): (n, e) for c, o, n, e in rows}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    source = Path(sys.argv[1])
    if hashlib.sha256(source.read_bytes()).hexdigest() != SHA256:
        print("This is not the file the committed counts came from. The bureau may have revised it.")
        return 1
    with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory() as folder:
        member = next(n for n in archive.namelist() if n.endswith(".csv"))
        scheduled, counted, late = by_hand(archive, member)
        plain = Path(folder) / "flights.csv"
        plain.write_bytes(archive.read(member))
        second = by_sql(str(plain))
    if second != {k: (counted[k], late[k]) for k in counted}:
        print("The two counts disagree.")
        return 1
    pair = [c for c, _ in scheduled.most_common(2)]
    shared = [o for c, o in counted if c == pair[0] and all(counted[x, o] >= MINIMUM for x in pair)]
    chosen = sorted(shared, key=lambda o: (-sum(counted[x, o] for x in pair), o))[:KEEP]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["carrier", "origin", "late", "on_time"])
    writer.writerows([c, o, late[c, o], counted[c, o] - late[c, o]] for c in sorted(pair) for o in sorted(chosen))
    whole = {c: {"scheduled": scheduled[c], "counted": sum(n for (x, _), n in counted.items() if x == c),
                 "late": sum(n for (x, _), n in late.items() if x == c)} for c in pair}
    facts = {"file_sha256": SHA256, "flights_in_file": sum(scheduled.values()), "airports_both_serve": len(shared), "whole_network": whole}
    made = {"counts.csv": buffer.getvalue(), "extract.json": json.dumps(facts, indent=2) + "\n"}
    differs = False
    for name, text in made.items():
        if "--write" in sys.argv:
            (OUT / name).write_text(text, "utf-8")
        same = (OUT / name).is_file() and (OUT / name).read_text("utf-8") == text
        differs |= not same
        print("ok  " if same else "DIFF", name)
    return int(differs)


if __name__ == "__main__":
    sys.exit(main())
