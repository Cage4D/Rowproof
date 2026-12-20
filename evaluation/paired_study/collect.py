"""Run the balanced comparison in disposable preview servers. No live mode."""

import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

import httpx
from rowproof import study, study_reports

from evaluation.study_preview.run import check_empty, serve

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINES = ("chromium", "firefox", "webkit")
PATHS = ("insert", "csv-download", "reload", "repair-paste", "decimal-comma")
SIZES = ((1440, 900), (1280, 720), (820, 1180), (390, 844))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def schedule():
    for i, engine in enumerate(ENGINES):
        for j, path in enumerate(PATHS):
            n = len(PATHS) * i + j
            slots = [4, 5, 8, 9] if n % 2 == 0 else [6, 7, 10, 11]
            # Rotate viewport against order and use both subject orders.
            shift = (n // 2 + i) % 4
            yield engine, path, slots[shift:] + slots[:shift]


def independent_key(code):
    task = study.TASKS[code]
    raw = (ROOT / "docs/study" / f"task-{code.lower()}.csv").read_text()
    if raw != task["csv"]:
        raise ValueError("The task and handout differ")
    data = list(csv.DictReader(raw.splitlines()))
    groups = list(dict.fromkeys(r["group"] for r in data))
    if not task["draft"].startswith(groups[0] + " had a higher") or "in every" not in task["draft"]:
        raise ValueError("Unexpected claim scope")
    rates = []
    by_group = []
    for g in groups:
        rows = [r for r in data if r["group"] == g]
        by_group.append({r["stratum"]: Fraction(int(r["events"]), int(r["total"])) for r in rows})
        rates.append(round(10000 * Fraction(sum(int(r["events"]) for r in rows), sum(int(r["total"]) for r in rows))))
    a, b = by_group
    leads = tuple("a" if a[s] > b[s] else "b" if a[s] < b[s] else "tie" for s in a)
    decision = "publish" if all(x == "a" for x in leads) else "revise"
    return tuple(rates), leads, decision


def preflight():
    for line in (HERE / "manifest.sha256").read_text().splitlines():
        wanted, name = line.split("  ")
        if digest(ROOT / name) != wanted:
            raise ValueError("Frozen input changed: " + name)
    for code in study.TASKS:
        if independent_key(code) != study_reports.KEY[code]:
            raise ValueError(f"Independent scoring mismatch on {code}")


def grade(row, slot):
    steps = row.pop("steps")
    row["steps"] = []
    for order in (1, 2):
        code, tool = study._assignment({"slot": slot, "order": order})
        rates, leaders, decision = independent_key(code)
        step = steps[order - 1] if len(steps) >= order else {}
        result = dict(code=code, tool=tool, expected=decision, submitted=False, correct=False)
        row["steps"].append(result)
        if "body" not in step:
            row.setdefault("failure", "Incomplete submission")
            continue
        answer = study.Answer.model_validate_json(json.dumps(step["body"]))
        if (step["code"], step["tool"], answer.order) != (code, tool, order):
            raise ValueError("Wrong browser assignment")
        grade = study_reports.score(code, answer)
        independent = ((answer.first, answer.second), answer.leaders, answer.decision, answer.source)
        if grade["correct"] != (independent == (rates, leaders, decision, "table")):
            raise ValueError("Independent grade mismatch")
        result.update(submitted=True, correct=grade["correct"], decision=answer.decision,
                      error=grade["error_code"], sentence_ms=step["sentence_ms"], end_ms=step["end_ms"])


def collect(engine, path, slots):
    with tempfile.TemporaryDirectory() as tmp, patch.object(study, "_preview_slot", side_effect=slots):
        root = Path(tmp)
        with serve(root) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as c:
            url = "/api/v1/study/results"
            before = c.get(url).raise_for_status().json()
            check_empty(root)
            proc = subprocess.run(["node", str(HERE / "browser.cjs"), str(port), engine, path, json.dumps(SIZES)],
                                  stdout=subprocess.PIPE, text=True, timeout=240, check=True)
            rows = [json.loads(line) for line in proc.stdout.splitlines()]
            for row, slot in zip(rows, slots, strict=True):
                grade(row, slot)
            if before != c.get(url).raise_for_status().json():
                raise RuntimeError("Public report changed")
            isolation = check_empty(root)
    return dict(engine=engine, path=path, build=before["build"], rows=rows, **isolation)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    output = parser.parse_args().out
    partial = output.with_suffix(".partial.json")
    if output.exists() or partial.exists():
        parser.error("Use a new output path")
    preflight()
    data = dict(automated=True, scheduled=60, started=datetime.now(UTC).isoformat(),
                sha256={f: digest(HERE / f) for f in ("browser.cjs", "collect.py", "manifest.sha256")}, batches=[])
    failures = 0
    for engine, path, slots in schedule():
        batch = collect(engine, path, slots)
        data["batches"].append(batch)
        failures += sum(bool(r.get("failure")) for r in batch["rows"])
        partial.write_text(json.dumps(data, indent=2) + "\n")
        print(engine, path, len(data["batches"]) * 4, "sessions,", failures, "workflow failures", flush=True)
    data["ended"] = datetime.now(UTC).isoformat()
    with output.open("x") as stream:
        stream.write(json.dumps(data, indent=2) + "\n")
    partial.unlink()
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
