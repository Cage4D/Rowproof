"""Recompute paired, automated browser results. No network access or participant data."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
TOOLS = ("usual", "rowproof")
ENGINES = ("chromium", "firefox", "webkit")
PATHS = ("insert", "csv-download", "reload", "repair-paste", "decimal-comma")
SIZES = ((1440, 900), (1280, 720), (820, 1180), (390, 844))


def require(valid, label):
    if not valid:
        raise ValueError(label)


def audit(data):
    require(data["automated"] is True and data["scheduled"] == 60, "Missing automation or denominator")
    require(len(data["batches"]) == 15 and len({b["build"] for b in data["batches"]}) == 1, "Mixed or missing runs")
    seen, rows = set(), []
    for batch in data["batches"]:
        require(batch["participant_rows"] == batch["provider_calls"] == 0, "Invalid isolation")
        for row in batch["rows"]:
            key = batch["engine"], batch["path"], row["width"], row["height"]
            require(key not in seen, "Duplicate run")
            seen.add(key)
            require(row.get("failure") or row.get("cleared") is True, "Preview left open")
            steps = row["steps"]
            require(len(steps) == 2 and {s["tool"] for s in steps} == set(TOOLS), "Missing tool")
            require({s["expected"] for s in steps} == {"publish", "revise"}, "Unbalanced session")
            require({s["code"] for s in steps} in ({"A", "D"}, {"C", "B"}), "Unexpected pair")
            for step in steps:
                require("body" not in step and step["expected"] == ("revise" if step["code"] in "AB" else "publish"),
                        "Raw form data or inconsistent task")
                if not step["submitted"]:
                    require(row.get("failure") and not step["correct"], "Unreported failure")
                    continue
                require(0 < step["sentence_ms"] <= step["end_ms"] and step["correct"] == (not step["error"]),
                        "Invalid time or grade")
                require(step["decision"] in ("revise", "publish"), "Missing decision")
                require(not step["correct"] or step["decision"] == step["expected"], "Erroneous success")
            rows.append(dict(automated=True, build=batch["build"], engine=key[0], path=key[1], **row))
    require(seen == {(e, p, w, h) for e in ENGINES for p in PATHS for w, h in SIZES}, "Missing configuration")
    require(Counter((s["tool"], s["code"]) for r in rows for s in r["steps"]) ==
            Counter({(t, c): 15 for t in TOOLS for c in "ABCD"}), "Unbalanced assignments")
    require(sum(r["steps"][0]["tool"] == "usual" for r in rows) == 30, "Unbalanced tool order")
    return rows


def middle(values):
    return median(values) if values else None


def summarize(rows):
    result = {"sessions": len(rows), "workflow_failures": sum(bool(r.get("failure")) for r in rows)}
    for tool in TOOLS:
        steps = [s for r in rows for s in r["steps"] if s["tool"] == tool]
        good = [s for s in steps if s["correct"]]
        result[tool] = {
            "attempts": len(steps), "submitted": sum(s["submitted"] for s in steps),
            "correct_decisions": sum(s.get("decision") == s["expected"] for s in steps),
            "publishable": sum(s["expected"] == "publish" for s in steps),
            "unnecessary_revisions": sum(s["expected"] == "publish" and s.get("decision") == "revise" for s in steps),
            "misleading": sum(s["expected"] == "revise" for s in steps),
            "wrong_approvals": sum(s["expected"] == "revise" and s.get("decision") == "publish" for s in steps),
            "correct_and_sourced": len(good),
            "median_sentence_ms": middle([s["sentence_ms"] for s in good]),
            "median_submitted_ms": middle([s["end_ms"] for s in good]),
        }
    pairs = [{s["tool"]: s["sentence_ms"] for s in r["steps"]} for r in rows if all(s["correct"] for s in r["steps"])]
    diffs = [p["usual"] - p["rowproof"] for p in pairs]
    result.update(correct_pairs=len(pairs), usual_minus_rowproof_median_ms=middle(diffs),
                  rowproof_faster=sum(x > 0 for x in diffs), tied=sum(x == 0 for x in diffs),
                  usual_faster=sum(x < 0 for x in diffs))
    return result


def write_csv(rows, path):
    pairs = []
    for row in rows:
        record = {k: row.get(k, "") for k in ("automated", "build", "engine", "version", "width", "height",
                                              "path", "started", "failure")}
        for i, step in enumerate(row["steps"], 1):
            for field in ("code", "expected", "decision", "submitted", "correct", "error", "sentence_ms", "end_ms"):
                record[f"step{i}_{field}"] = step.get(field, "")
            record[f"step{i}_tool"] = step["tool"]
        pairs.append(record)
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=HERE / "results.json")
    parser.add_argument("--csv", type=Path)
    opt = parser.parse_args()
    data = json.loads(opt.source.read_text())
    for name in ("collect.py", "browser.cjs", "manifest.sha256"):
        require(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == data["sha256"][name], "Changed " + name)
    rows = audit(data)
    result = summarize(rows)
    for group in ("path", "engine", "width"):
        result[group] = {k: summarize([r for r in rows if r[group] == k]) for k in sorted({r[group] for r in rows})}
    print(json.dumps(result, indent=2))
    if opt.csv:
        write_csv(rows, opt.csv)
    if result["workflow_failures"] or result["correct_pairs"] != 60:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
