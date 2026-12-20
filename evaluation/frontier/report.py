"""Recompute every four-arm grade before exporting a compact, public browser report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from frontier_core import ARMS, HERE, ROOT, digest, inputs, require, verify
from rescore import evaluate

OUTPUT = ROOT / "apps/web/src/pages/comparison-results.json"
LABELS = {"fixed": "Fixed rules", "auto": "Rowproof + Nexus", "direct": "Direct Nexus", "structured": "Structured prompt"}


def read(path: Path):
    return json.loads(path.read_text())


def scorecard(grade):
    if grade["failed"]:
        return {"malformed": "Unusable reply", "timeout": "Timed out"}.get(grade["state"], "No result")
    if grade["recovered"]:
        return "Matched on selection"
    if grade["unsupported_answer"]:
        return "Unsupported answer"
    if not grade["completion"]:
        return "Missed first option" if grade["incorrect_first_option"] else "Unresolved"
    if grade["clarification"]:
        return "Withheld"
    return "Mapping ready" if grade["mapping_confirmation"] else "Correct"


def build(folder: Path):
    verify(folder, False)
    raw = read(folder / "live.json")
    require(raw["manifest"] == digest(folder / "manifest.json"), "Unexpected collection manifest")
    tasks, answers = inputs(folder)
    scored = evaluate(raw, tasks, answers)
    scored["raw_sha256"] = digest(folder / "live.json")
    require(scored == read(folder / "summary.json"), "Stored summary differs from offline rescore")
    require(not scored["missing"] and scored["mode"] == "live", "Incomplete comparison")
    records = {(r["id"], r["arm"]): r for r in raw["records"]}
    rows = []
    for arm in ARMS:
        metrics = scored["arms"][arm]
        rows.append({
            "label": LABELS[arm], "first": metrics["all"]["first"], "completed": metrics["all"]["completion"],
            "clarifications": metrics["clear"]["clarification"], "clear": metrics["clear"]["completion"],
            "stops": metrics["stop"]["completion"], "unsupported": metrics["all"]["unsupported_answer"],
            "failed": metrics["all"]["failed"], "ms": metrics["first_ms"]["p50"], "p95": metrics["first_ms"]["p95"],
            "calls": metrics["calls"], "estimated": metrics["cost"]["uncached_equivalent_usd"],
            "unpriced": metrics["cost"]["unpriced"], "fallbacks": metrics["fallbacks"],
        })
    items = []
    for task in tasks:
        key = task["id"]
        parts = []
        for arm in ARMS:
            grade = scored["cases"][key][arm]
            observation = records[key, arm]
            wire = observation.get("wire") or {}
            parts.append({
                "label": LABELS[arm], "success": grade["completion"], "result": scorecard(grade),
                "ms": observation["first_ms"], "model": wire.get("returned"), "called": bool(wire.get("sent")),
                "fallback": grade["provider"] == "degraded",
            })
        items.append({
            "id": key, "prompt": task.get("prompt") or "Match the headings · " + " / ".join(task["headers"]),
            "previous": task.get("base"), "rationale": answers[key]["rationale"], "roles": answers[key].get("mapping"),
            "task": "Spreadsheet" if "headers" in task else "Follow-up" if "base" in task else "Opening claim",
            "parts": parts,
        })
    return {"n": len(tasks), "calls": raw["sent"], "clear": scored["arms"]["fixed"]["clear"]["n"],
            "stops": scored["arms"]["fixed"]["stop"]["n"], "rows": rows, "cases": items}


def export():
    return [build(HERE), build(HERE / "reserve")]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    data = export()
    if args.write:
        OUTPUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    require(read(OUTPUT) == data, "Stale web report")
    for sample in data:
        print(f"{sample['n']} cases, {sample['calls']} sends")
        for row in sample["rows"]:
            print(f"  {row['label']:<19} {row['completed']:2}/{sample['n']}   "
                  f"immediate {row['first']:2}   unsupported {row['unsupported']}   "
                  f"median {row['ms']} ms   unpriced {row['unpriced']}")
