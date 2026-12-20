"""Collect automated product and study-preview evidence, never participant data."""

import argparse
import json
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx
from rowproof import study, study_reports
from run import check_empty, original_preview

HERE = Path(__file__).resolve().parent
ENGINES = ("chromium", "firefox", "webkit")
SIZES = ((1440, 900), (820, 1180), (390, 844))
PRODUCT = ("airline", "campaign")
PREVIEW = ("insert", "csv-download", "reload", "repair-paste", "decimal-comma")
PATHS = PRODUCT + PREVIEW


def grade(row, session):
    """Keep only the task order, scoring outcomes and timings. Never export form bodies."""
    if row["path"] in PRODUCT:
        if session:
            raise ValueError("Unexpected preview submission")
        return
    tasks = session["tasks"]
    if (len(tasks) != 2 or {item["task"] for item in tasks} != {"A", "B"}
            or {item["tool"] for item in tasks} != {"calculator", "rowproof"}):
        raise ValueError("Invalid assignment")
    for order, (item, step) in enumerate(zip(tasks, row["steps"], strict=True), 1):
        answer = study.Answer.model_validate_json(json.dumps(item["body"]))
        result = study_reports.score(item["task"], answer)
        step.update(task=item["task"], tool=item["tool"], passed=result["correct"])
        if not result["correct"] or answer.order != order:
            raise ValueError(result["error_code"] or "Invalid order")


def collect(engine, width):
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with original_preview(root) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
            url = "/api/v1/study/results"
            initial = client.get(url).raise_for_status().json()
            before = check_empty(root)
            process = subprocess.run(["node", str(HERE / "matrix.cjs"), str(port), engine, str(width)],
                                     stdout=subprocess.PIPE, text=True, timeout=600)
            for line in process.stdout.splitlines():
                record = json.loads(line)
                row = record["row"]
                if not row.get("failure"):
                    try:
                        grade(row, record.get("session"))
                    except (ValueError, KeyError, TypeError) as exc:
                        row["failure"] = "Preview grading failed: " + type(exc).__name__
                rows.append(row)
            final = client.get(url).raise_for_status().json()
            after = check_empty(root)
            if initial != final:
                raise RuntimeError("Study results changed")
    return {"engine": engine, "width": width, "build": initial["build"], "before": before, "after": after,
            "grouped_results_unchanged": True, "exit_code": process.returncode, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New JSON file. Existing evidence is never overwritten.")
    args = parser.parse_args()
    if args.out.exists() or args.out.with_suffix(".partial.json").exists():
        parser.error("Choose a new output file")
    metadata = {
        "automated": True, "scope": "Local structured API. Desktop browser engines, emulated sizes. No human observations.",
        "started_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "host": [platform.system(), platform.machine()], "scheduled": len(ENGINES) * len(SIZES) * len(PATHS),
        "sha256": {f: sha256((HERE / f).read_bytes()).hexdigest() for f in
                   ("PROTOCOL.md", "matrix.cjs", "matrix.py", "sessions.cjs", "run.py")},
        "batches": [],
    }
    for engine in ENGINES:
        for width, _ in SIZES:
            metadata["batches"].append(collect(engine, width))
            args.out.with_suffix(".partial.json").write_text(json.dumps(metadata, indent=2) + "\n")
    metadata["ended_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
    with args.out.open("x") as stream:
        json.dump(metadata, stream, indent=2, allow_nan=False)
        stream.write("\n")
    args.out.with_suffix(".partial.json").unlink()
    rows = [r for batch in metadata["batches"] for r in batch["rows"]]
    passed = sum(not r.get("failure") for r in rows)
    print(f"{passed}/{metadata['scheduled']} cases passed. Saved {args.out}")
    return int(passed != metadata["scheduled"] or any(b["exit_code"] for b in metadata["batches"]))


if __name__ == "__main__":
    sys.exit(main())
