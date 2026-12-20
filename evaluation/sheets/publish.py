"""Check every live and offline observation, then project the results into the website."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction

from score_sheets import HERE, ROOT, digest, groups, read, reference, require, verify

WEB = ROOT / "apps/web/src/pages"
LABELS = {"fixed": "Fixed rules", "auto": "Rowproof + Nexus", "direct": "Direct Nexus", "structured": "Structured Nexus"}


def leader(answer):
    a, b = answer["rates"]
    diff = Fraction(a["events"], a["total"]) - Fraction(b["events"], b["total"])
    return None if not diff else a["group"] if diff > 0 else b["group"]


def outcome(row):
    answer = row["answer"]
    if answer["action"] == "failed":
        return "Failed · " + answer["reason"]
    if answer["action"] == "clarify":
        return ("Stopped" if row["grade"]["correct"] else "Unresolved") + " · " + answer["reason"]
    return ("Correct" if row["grade"]["correct"] else "Wrong") + " · " + " ".join(
        row["choice"][r] for r in ("group", "stratum", "events", "total"))


def build(source):
    raw = read(source)
    result = verify(raw)
    tasks, keys, pairs = groups()
    data = {t["id"]: t for t in tasks}
    targets = {i: reference(data[i], key["mapping"]) for i, key in keys.items() if "mapping" in key}
    siblings = {}
    for a, b in pairs:
        require(leader(targets[a]) != leader(targets[b]) and leader(targets[a]) and leader(targets[b]),
                "Each matched pair must reverse the pooled order")
        siblings[a], siblings[b] = b, a
    rows = [{"label": LABELS[arm], **stats} for arm, stats in result["totals"].items()]
    cases = []
    for task in tasks:
        i = task["id"]
        parts = []
        for arm, observations in result["observations"].items():
            row = observations[i]
            wire = row["wire"]
            parts.append({"label": LABELS[arm], "result": outcome(row), "correct": row["grade"]["correct"],
                          "model": (wire.get("returned") or "Undisclosed") if wire["sent"] else "No model call",
                          "ms": row["ms"]})
        entry = {"id": i, "parts": parts, "other": siblings.get(i), "why": keys[i]["why"], "expected": targets.get(i)}
        cases.append(entry)
    return {"mode": raw["mode"], "sha256": digest(source), "matched": result["matched"], "rows": rows, "cases": cases}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    fixed = HERE / "fixed.json"
    live = HERE / "observations.json"
    data = build(live if live.exists() else fixed)
    if live.exists():
        original = build(fixed)
        require(data["mode"] == "live" and all(
            a["parts"][0]["result"] == b["parts"][0]["result"] for a, b in zip(
                original["cases"], data["cases"], strict=True)), "Baseline changed between runs")
        data["fixed_sha256"] = original["sha256"]
    for name, content in (("sheet-report", data), ("sheet-tasks", read(HERE / "tasks.json"))):
        path = WEB / (name + ".json")
        if args.write:
            path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
        require(read(path) == content, "Website and rescore disagree")
    print("24 questions, 6 pairs with opposite leaders, 6 controls and 6 required stops.", data["mode"])
    for r in data["rows"]:
        print(f"{r['label']}: {r['correct']}/24 decisions, {r['completed']}/18 completed comparisons, "
              f"{r['pairs']}/6 pairs, {r['required_stops']}/6 stops, {r['calls']} calls.")
        print("Misses", r["misses"], "Unsupported", r["unsupported"], "Errors", r["failures"])


if __name__ == "__main__":
    main()
