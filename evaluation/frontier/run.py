"""Freeze source and data or collect a new ledger. Paid requests require three explicit flags."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

from frontier_core import HERE, ROOT, digest, files, inputs, require, verify
from frontier_runtime import collect, fixture_csv
from rowproof.config import Settings


def freeze(folder, n):
    cases, keys = inputs(folder)
    for case in cases:
        mapping = keys[case["id"]].get("mapping")
        if mapping:
            rows = list(csv.reader(io.StringIO(fixture_csv(case).decode())))[1:]
            where = {role: ord(letter) - 65 for role, letter in mapping.items()}
            pairs = {(r[where["group"]], r[where["stratum"]]) for r in rows}
            require(
                len(pairs) == 4 and all(len(set(axis)) == 2 for axis in zip(*pairs, strict=True)),
                "The mapping fixture must cross two groups with two strata",
            )
            require(
                all(0 <= int(r[where["events"]]) <= int(r[where["total"]]) for r in rows),
                "The mapping fixture must have valid event and total counts",
            )
    require(len(cases) == n, "Wrong cohort size")
    manifest = {
        "cases": n,
        "max_calls": 3 * n,
        "files": {str(f.relative_to(ROOT)): digest(f) for f in files(folder)},
    }
    with (folder / "manifest.json").open("x") as stream:
        json.dump(manifest, stream, indent=2)
        stream.write("\n")
    print(n, "paired labels verified. Frozen at", digest(folder / "manifest.json"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixtures", choices=["reserve"], default=None)
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--freeze", action="store_true")
    cli.add_argument("--confirm-spend", action="store_true")
    cli.add_argument("--max-calls", type=int, default=0)
    args = cli.parse_args()
    folder, n = (HERE / "reserve", 10) if args.fixtures else (HERE, 20)
    if args.live:
        require(
            args.confirm_spend and args.max_calls == 3 * n,
            f"Spending requires --confirm-spend --max-calls {3 * n}",
        )
    else:
        require(not args.confirm_spend and args.max_calls == 0, "Use --live to grant spend")
    if args.freeze:
        return freeze(folder, n)
    require(args.out is not None, "Choose a fresh --out path")
    frozen = verify(folder, True)
    cases = json.loads((folder / "requests.json").read_text())
    require(len(cases) == n == frozen["cases"] and frozen["max_calls"] == 3 * n, "Wrong cohort")
    settings = Settings.from_env() if args.live else Settings(live_enabled=False)
    report = collect(settings, cases, args.out, folder / "manifest.json", args.max_calls)
    print(
        "Recorded",
        len(report["records"]),
        "rows. Sent",
        report["sent"],
        "requests. Blocked",
        report["blocked"],
    )


if __name__ == "__main__":
    main()
