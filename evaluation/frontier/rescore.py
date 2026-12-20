"""Offline rescore using only the standard library and the independently implemented oracle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from frontier_core import (
    ARMS,
    HERE,
    check,
    digest,
    grade,
    inputs,
    key_plan,
    mapping_case,
    metrics,
    parsed,
    require,
    sequence,
    verify,
)


def classify(case, key):
    stop = key.get("action") == "withhold"
    tags = ["stop" if stop else "clear"]
    if mapping_case(case):
        tags.extend(["mapping", f"mapping_{tags[0]}"])
    else:
        kind = "follow_up" if "base" in case else "initial"
        tags.extend([kind, f"{kind}_{tags[0]}"])
        if not stop:
            tags.append("numeric")
    return tags


def compare(rows, other, field):
    wins, losses, ties = [], [], []
    for a, b in zip(rows, other, strict=True):
        require(a["id"] == b["id"], "Cases out of order")
        x, y = a["grade"][field], b["grade"][field]
        (ties if x == y else wins if x else losses).append(a["id"])
    return {"wins": wins, "losses": losses, "ties": ties}


def evaluate(report, cases, keys):
    mode = report["mode"]
    require(mode in ("fixed", "live", "simulation"), "Unexpected mode")
    paid = bool(report["limit"])
    require((paid or mode != "live") and (not paid or mode != "fixed"), "Spending metadata mismatch")
    require(report["limit"] == (3 * len(cases) if paid else 0) <= 60, "Unexpected cap")
    rows = {a: [] for a in (ARMS if paid else ARMS[:1])}
    schedule = list(sequence(cases, paid))
    raw = report["records"]
    require(len(raw) <= len(schedule), "Extra responses")
    sends = 0
    detail = {}
    for index, (case, arm) in enumerate(schedule):
        label = case["id"]
        row = raw[index] if index < len(raw) else {"id": label, "arm": arm, "state": "missing"}
        require((row["id"], row["arm"]) == (label, arm), "Missing, reordered, or duplicate record")
        wire = row.get("wire") or {}
        if wire.get("sent"):
            sends += 1
            require(
                arm != "fixed" and wire.get("index") == sends and wire.get("requested") == "auto",
                "Non-sequential send or unexpected provider",
            )
        if arm in ("direct", "structured") and not row.get("state"):
            row = {**row, **parsed(case, wire)}
        key = keys[label]
        score = grade(case, key, row)
        tags = classify(case, key)
        rows[arm].append({**row, "grade": score, "tags": tags})
        if label not in detail:
            detail[label] = {"tags": tags}
            if "numeric" in tags:
                detail[label]["oracle"] = check(case["dataset"], key_plan(key))
        detail[label][arm] = {
            **score,
            "state": row["state"],
            "provider": (row.get("provider") or {}).get("status"),
            "wire": wire.get("status"),
        }
    require(report["sent"] == sends <= report["limit"], "Inconsistent attempt ledger")
    return {
        "mode": mode,
        "planned": len(schedule),
        "missing": len(schedule) - len(raw),
        "sent": sends,
        "blocked": report["blocked"],
        "arms": {k: metrics(v) for k, v in rows.items()},
        "auto_vs_first": {a: compare(rows["auto"], rows[a], "first") for a in rows if paid and a != "auto"},
        "auto_vs": {a: compare(rows["auto"], rows[a], "completion") for a in rows if paid and a != "auto"},
        "cases": detail,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--fixtures", choices=["reserve"])
    args = parser.parse_args()
    folder = HERE / "reserve" if args.fixtures else HERE
    verify(folder, False)
    report = json.loads(args.raw.read_text())
    require(report["manifest"] == digest(folder / "manifest.json"), "Mismatched manifest")
    result = evaluate(report, *inputs(folder))
    result["raw_sha256"] = digest(args.raw)
    if args.out:
        require(args.out.resolve() != args.raw.resolve(), "Keep original captures")
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
