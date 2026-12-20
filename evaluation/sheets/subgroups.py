"""Post-hoc subgroup audit. Replay recorded mappings locally before opening any labels."""

from __future__ import annotations

import argparse
import csv
import io
import json
import tempfile
import time
import uuid
from fractions import Fraction
from pathlib import Path

import httpx
from rowproof.config import Settings
from rowproof.engine import ENGINE_VERSION
from rowproof.main import create_app
from starlette.testclient import TestClient

if __package__:
    from .score_sheets import HERE, digest, read, require, verify
    from .workflow import _METADATA
else:
    from score_sheets import HERE, digest, read, require, verify
    from workflow import _METADATA

LEDGER = "5dd13ba8d513ed3dd0eae56ca84d1ceaf423452b5f43a6b19a0e16f5dd691cde"


def expected(text, mapping):
    """Independently parse physical records. Use cross-products for direction, never displayed rates."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(reader)
    index = {role: ord(letter) - ord("A") for role, letter in mapping.items()}
    require(
        len(set(index.values())) == 4 and min(index.values()) >= 0 and max(index.values()) < len(header),
        "Invalid role assignment",
    )
    groups, levels = set(), {}
    while True:
        line = reader.line_num + 1
        row = next(reader, None)
        if row is None:
            break
        if not row:
            continue
        require(len(row) == len(header), f"Ragged line {line}")
        group, level = row[index["group"]], row[index["stratum"]]
        events, total = int(row[index["events"]]), int(row[index["total"]])
        groups.add(group)
        entries = levels.setdefault(level, {})
        require(group not in entries and 0 <= events <= total and total > 0, f"Invalid line {line}")
        entries[group] = {"group": group, "events": events, "total": total, "line": line}
    require(len(groups) == 2 and len(levels) in (2, 3), "Incomplete comparison")
    rows = []
    for level, entries in sorted(levels.items()):
        require(entries.keys() == groups, "Unmatched level")
        a, b = (entries[g] for g in sorted(groups, key=str.casefold))
        cross = a["events"] * b["total"] - b["events"] * a["total"]
        gap = Fraction(cross, a["total"] * b["total"])
        rows.append(
            {
                "level": level,
                "rates": [a, b],
                "gap": str(gap),
                "direction": "higher" if cross > 0 else "lower" if cross < 0 else "tied",
                "higher_group": a["group"] if cross > 0 else b["group"] if cross < 0 else None,
            }
        )
    return rows


def execute(client, text, mapping):
    """Only the recording supplies the mapping. Reconfirm it and request the subgroup evidence drill-down."""
    client.cookies.clear()
    uploaded = (
        client.post(
            "/api/v1/imports", content=text.encode(), headers={"content-type": "application/octet-stream"}
        )
        .raise_for_status()
        .json()
    )
    snapshot = (
        client.post(
            f"/api/v1/imports/{uploaded['import_id']}/snapshot",
            json={"columns": mapping, "metadata": _METADATA, "header_row": 1, "confirmed": True},
        )
        .raise_for_status()
        .json()
    )
    require(
        {k: v["letter"] for k, v in snapshot["imported"]["columns"].items()} == mapping, "Changed mapping"
    )
    ds = snapshot["dataset"]
    a, b = (g["value"] for g in ds["group"]["categories"])
    plan = {
        "dataset_id": ds["id"],
        "dimension": "group",
        "group_a": a,
        "group_b": b,
        "stratify_by": "stratum",
        "metric": "event_rate",
        "operator": "compare",
        "scope": "overall",
    }
    body = {
        "snapshot_id": snapshot["snapshot_id"],
        "client_request_id": str(uuid.uuid4()),
        "plan": plan,
        "mode": "structured",
        "interpret_with_nexus": False,
    }
    run_id = client.post("/api/v1/runs", json=body).raise_for_status().json()["run_id"]
    url = f"/api/v1/runs/{run_id}"
    deadline = time.monotonic() + 20
    while True:
        run = client.get(url).raise_for_status().json()
        if run["state"] not in ("accepted", "computing", "interpreting"):
            break
        require(time.monotonic() < deadline, "Run timeout")
        time.sleep(0.005)
    require(
        run["state"] == "complete"
        and not run["trace"]
        and run["mode"] == "structured"
        and run["snapshot_id"] == snapshot["snapshot_id"]
        and run["data_sha256"] == ds["data_sha256"],
        "Unexpected run or inference",
    )
    result = run["result"]
    detail = {}
    for level in result["comparison"]["strata"]:
        fact_id = level["gap"]["fact_id"]
        detail[fact_id] = client.get(f"{url}/facts/{fact_id}").raise_for_status().json()
    return snapshot, result, detail


def compare(reference, mapping, snapshot, result, detail):
    facts, display = result["facts"], result["comparison"]
    levels = {row["value"]: row for row in display["strata"]}
    require(len(display["strata"]) == len(levels) == len(reference), "Different number of levels")
    require(set(levels) == {r["level"] for r in reference}, "Changed level name")

    def check_fact(cell, value, unit, ids, subject):
        fact = facts[cell["fact_id"]]
        require(
            fact["unit"] == unit
            and fact["subject"] == subject
            and fact["scale"] == ("1" if unit == "count" else "100")
            and fact["denominator"] == str(value.denominator)
            and fact["numerator"] == str(value.numerator),
            f"Wrong {unit} value",
        )
        require(sorted(fact["row_ids"]) == sorted(ids), f"Wrong {unit} citation")

    for expected_row in reference:
        row = levels[expected_row["level"]]
        require(row["label"] == expected_row["level"], "Incorrect category label")
        require(row["direction"] == expected_row["direction"], "Incorrect direction")
        ids = []
        drill = detail[row["gap"]["fact_id"]]
        require(drill["fact"] == facts[row["gap"]["fact_id"]], "Drill-down fact changed")
        sources = drill["rows"]["included"]
        require(len(sources) == 2, "Missing source row")
        for side, rate in zip(("a", "b"), expected_row["rates"], strict=True):
            require(display[side]["group"] == display[side]["label"] == rate["group"], "Group swapped")
            line = rate["line"]
            (row_id,) = (k for k, v in snapshot["line_map"].items() if v == line)
            ids.append(row_id)
            cells = {k: f"{letter}{line}" for k, letter in mapping.items()}
            require(snapshot["imported"]["cells"][row_id] == cells, "Wrong cell address")
            check_fact(row[side]["events"], rate["events"], "count", [row_id], side)
            check_fact(row[side]["eligible"], rate["total"], "count", [row_id], side)
            check_fact(row[side]["value"], Fraction(rate["events"], rate["total"]), "percent", [row_id], side)
            (source,) = (r for r in sources if r["row_id"] == row_id)
            require(
                source["original_line"] == line
                and source["stratum"] == row["value"]
                and all(source[k] == rate[k] for k in ("group", "events", "total"))
                and sorted(source["original_cells"].split(", ")) == sorted(cells.values()),
                "Incorrect drill-down",
            )
        check_fact(row["gap"], Fraction(expected_row["gap"]), "percentage_points", ids, "pair")


def audit():
    path = HERE / "observations.json"
    require(digest(path) == LEDGER, "Different recording")
    raw = read(path)
    tasks = read(HERE / "tasks.json")
    by_id = {t["id"]: t for t in tasks}
    hybrid = [r for r in raw["records"] if r["arm"] == "auto"]
    results = {}

    outbound = 0

    def no_network(_):
        nonlocal outbound
        outbound += 1
        raise RuntimeError("Unexpected inference")

    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(
            Settings(
                live_enabled=False, daily_call_limit=0, state_dir=Path(tmp), requests_per_minute_ip=10_000
            ),
            transport=httpx.MockTransport(no_network),
        )
        with TestClient(app, base_url="https://localhost") as client:
            for r in hybrid:
                if r["answer"]["action"] == "answer":
                    i = r["id"]
                    results[i] = execute(client, by_id[i]["csv"], r["choice"])
    # The six stop labels cannot influence which proposed mappings were submitted.
    require(outbound == 0, "Unexpected provider activity")
    verify(raw)
    keys = read(HERE / "author.json")
    clear = {i: k["mapping"] for i, k in keys.items() if "mapping" in k}
    require(len(clear) == 18 and set(clear) <= results.keys(), "Missing clear proposal")
    checks = {}
    for r in hybrid:
        i = r["id"]
        if i not in clear:
            continue
        require(r["choice"] == clear[i], f"{i} mapping differs")
        rows = expected(by_id[i]["csv"], clear[i])
        compare(rows, clear[i], *results[i])
        checks[i] = rows
    n = sum(len(rows) for rows in checks.values())
    lines = {
        (by_id[i]["csv"], rate["line"]) for i, rows in checks.items() for row in rows for rate in row["rates"]
    }
    return {
        "scope": "Post-hoc offline audit of the recorded hybrid's clear mappings. No new inference or scoring.",
        "ledger_sha256": LEDGER,
        "engine": ENGINE_VERSION,
        "recorded_proposals_replayed": len(results),
        "excluded_stops": sorted(set(keys) - set(clear)),
        "clear_questions": len(checks),
        "distinct_clear_tables": len({by_id[i]["csv"] for i in checks}),
        "subgroup_comparisons": n,
        "group_rates": 2 * n,
        "counts": 4 * n,
        "physical_lines_checked": 2 * n,
        "distinct_source_rows": len(lines),
        "provider_calls": outbound,
        "gap_definition": "First rate minus second rate as an exact fraction. Direction is relative to the first group.",
        "checks": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = audit()
    target = HERE / "subgroups.json"
    if args.write:
        target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    require(read(target) == report, "Stored subgroup evidence differs")
    print(json.dumps({k: v for k, v in report.items() if k != "checks"}, indent=2))
