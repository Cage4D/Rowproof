"""Recompute browser totals and publish auditable CSV without running a browser."""

import argparse
import csv
import json
import math
import statistics
from datetime import datetime
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRODUCT = ("airline", "campaign")
PREVIEW = ("insert", "csv-download", "reload", "repair-paste", "decimal-comma")
ENGINES = ("chromium", "firefox", "webkit")
SIZES = ((1440, 900), (820, 1180), (390, 844))
MATRIX = {(e, w, h, p) for e in ENGINES for w, h in SIZES for p in PRODUCT + PREVIEW}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sequence(record, keys, limit):
    values = [record[k] for k in keys]
    require(all(type(x) is int and 0 < x <= limit for x in values) and values == sorted(values),
            f"Invalid stage order or duration: {keys}")


def audit_row(row):
    path, total = row["path"], row["elapsed_ms"]
    require(type(total) is int and total > 0 and row["version"] and row["playwright"], "Missing run metadata")
    require("body" not in row and all("body" not in step for step in row.get("steps", [])), "Raw form retained")
    if row.get("failure"):
        return
    env = row["environment"]
    require(env["viewport"] == [row["width"], row["height"]] and env["user_agent"], "Wrong viewport")
    require(env["language"] == ("de-DE" if path == "decimal-comma" else "en-GB"), "Wrong language")
    if path == "airline":
        sequence(row, ("ready_ms", "reversal_ms", "equal_mix_ms", "sourced_ms", "verified_ms"), total)
    elif path == "campaign":
        sequence(row, ("constant_ms", "rejected_ms", "corrected_ms"), total)
        require(row["error_cell"] == "C3" and row["invalid_status"] == 422, "Missing cell rejection")
    else:
        steps = row["steps"]
        require(row["cleared"] is True and row["posts"] == 10, "Incomplete preview")
        require(len(steps) == 2 and {s["task"] for s in steps} == {"A", "B"}
                and {s["tool"] for s in steps} == {"calculator", "rowproof"}, "Incomplete assignment")
        for step in steps:
            require(step["passed"] is True, "Grade missing")
            sequence(step, ("table_ms", "sentence_ms", "end_ms"), total)
            if path in ("csv-download", "repair-paste"):
                require(step["download_matched"] is True, "CSV differs")
            if path == "reload":
                require(step["resumed"] is True, "Session did not resume")
            if step["tool"] == "rowproof":
                sequence(step, ("check_ms",), step["sentence_ms"])
                method = "keyboard" if path == "reload" else "touch" if row["width"] < 1000 else "mouse"
                require(step["rates_checked"] == 8 and step["activation"] == method,
                        "Missing rate or activation check")
                if path == "repair-paste":
                    require(step["truncation_blocked"] is True, "Truncated CSV was accepted")


def audit(report):
    require(report["automated"] is True and report["scheduled"] == len(MATRIX), "Missing automation label or cases")
    require(len(report["batches"]) == len(ENGINES) * len(SIZES) and report["batches"][0]["build"]
            and len({b["build"] for b in report["batches"]}) == 1,
            "Mixed builds or missing engines")
    seen, rows = set(), []
    for batch in report["batches"]:
        require(batch["exit_code"] == 0 and batch["grouped_results_unchanged"] is True and
                batch["before"] == batch["after"] == {"participant_rows": 0, "provider_calls": 0},
                "Provider, storage or process isolation failed")
        for row in batch["rows"]:
            key = tuple(row[k] for k in ("engine", "width", "height", "path"))
            require(key not in seen and key in MATRIX and key[:2] == (batch["engine"], batch["width"]), f"Unexpected case: {key}")
            require(datetime.fromisoformat(report["started_utc"]) <= datetime.fromisoformat(row["started_utc"])
                    <= datetime.fromisoformat(report["ended_utc"]), "Timestamp outside batch")
            seen.add(key)
            audit_row(row)
            rows.append(row)
    require(seen == MATRIX, "Missing scheduled cases")
    return rows


def timing(values):
    if not values:
        return {"n": 0}
    values = sorted(values)
    return {"n": len(values), "median_ms": statistics.median(values),
            "p95_ms": values[math.ceil(len(values) * .95) - 1], "min_ms": values[0], "max_ms": values[-1]}


def summarize(rows):
    good = [r for r in rows if not r.get("failure")]
    preview = [r for r in good if r["path"] in PREVIEW]
    checks = [s for r in preview for s in r["steps"] if s["tool"] == "rowproof"]
    return {
        "automated": True, "scheduled": len(rows), "passed": len(good),
        "by_path": {path: {"passed": sum(r["path"] == path for r in good),
                           "scheduled": sum(r["path"] == path for r in rows)} for path in PRODUCT + PREVIEW},
        "by_engine": {e: {"passed": sum(r["engine"] == e for r in good),
                          "scheduled": sum(r["engine"] == e for r in rows)} for e in ENGINES},
        "preview_passed": len(preview),
        "preview_submissions": sum(len(r["steps"]) for r in preview),
        "rates_checked": sum(s["rates_checked"] for s in checks),
        "activation": {kind: sum(s["activation"] == kind for s in checks) for kind in ("keyboard", "touch", "mouse")},
        "preview_check": timing([s["check_ms"] for s in checks]),
        **{key: timing([r[key + "_ms"] for r in good if r["path"] == "airline"])
           for key in ("reversal", "sourced", "verified")},
        "repair": timing([r["corrected_ms"] - r["rejected_ms"] for r in good if r["path"] == "campaign"]),
        "failures": [{k: r[k] for k in ("engine", "width", "path", "failure")} for r in rows if r.get("failure")],
    }


def export(rows, build, path):
    flat = []
    for row in rows:
        item = {"automated": True, "build": build, "outcome": "fail" if row.get("failure") else "pass"}
        item.update({k: v for k, v in row.items() if k not in ("environment", "steps")})
        item.update({k: v for k, v in row.get("environment", {}).items() if k != "viewport"})
        for i, step in enumerate(row.get("steps", []), 1):
            item.update({f"step{i}_{k}": v for k, v in step.items()})
        flat.append(item)
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for item in flat for k in item)))
        writer.writeheader()
        writer.writerows(flat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="?", default=HERE / "matrix.json")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--html", type=Path, help="Write a self-contained, offline browser report")
    opt = parser.parse_args()
    report = json.loads(opt.report.read_text())
    for file in ("PROTOCOL.md", "matrix.py", "matrix.cjs", "sessions.cjs", "run.py"):
        source = HERE / file
        # The recorded 63-case run predates the four-table preview and leader column.
        if report["batches"][0]["build"] == "361d175551a43aea" and file in ("run.py", "matrix.py", "sessions.cjs"):
            source = HERE / "sources" / "361d175551a43aea" / (file + ".txt")
        require(sha256(source.read_bytes()).hexdigest() == report["sha256"][file], "Source changed: " + file)
    rows = audit(report)
    result = summarize(rows)
    print(json.dumps(result, indent=2))
    if opt.csv:
        export(rows, report["batches"][0]["build"], opt.csv)
    if opt.html:
        template = (HERE / "report.template.html").read_text()
        logo = (HERE.parents[1] / "apps/web/public/rowproof.svg").read_text()
        data = json.dumps({"report": report, "summary": result}).replace("<", "\\u003c")
        with opt.html.open("x") as stream:
            stream.write(template.replace("<!--LOGO-->", logo).replace("/*RESULTS*/", data))
    if result["failures"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
