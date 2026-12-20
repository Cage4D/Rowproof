"""Summarize one build's consented study attempts. No file writes or network calls."""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

TEMPLATE = Path(__file__).with_name("user-study.csv")
FIELDS = TEMPLATE.read_text(encoding="utf-8").strip().split(",")
TOOLS = ("usual", "rowproof")
ERRORS = {
    "timeout", "stopped", "tool_failure", "false_reassurance", "needless_revision", "wrong_direction",
    "wrong_subgroup", "wrong_denominator", "wrong_rates", "overreach", "source_error", "other",
}


def read_attempts(path):
    """Refuse inconsistent grading or duplicated attempts rather than silently dropping them."""
    people = defaultdict(dict)
    builds = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != FIELDS:
            raise ValueError("Use the column headings from user-study.csv")
        for line, row in enumerate(reader, 2):
            if None in row or None in row.values():
                raise ValueError(f"Line {line} has the wrong number of columns")
            try:
                person = int(row["anonymous_id"])
                seconds = float(row["seconds"])
            except ValueError as exc:
                raise ValueError(f"Line {line} needs a numeric ID and elapsed seconds") from exc
            if person < 1 or not 0 <= seconds <= 300:
                raise ValueError(f"Line {line} needs a positive ID and 0–300 seconds")
            if not row["role_category"].strip() or not row["build_sha"].strip():
                raise ValueError(f"Line {line} needs a build and broad role (or undisclosed)")
            builds.add(row["build_sha"])
            if len(builds) > 1:
                raise ValueError("Report each build separately")
            tool = row["tool"]
            if tool not in TOOLS or row["task"] not in ("A", "B", "C", "D") or row["order"] not in ("1", "2"):
                raise ValueError(f"Line {line} needs a valid tool, task and order")
            attempts = people[person]
            if tool in attempts or any(r["task"] == row["task"] or r["order"] == row["order"] for r in attempts.values()):
                raise ValueError(f"Line {line} repeats a tool, task or order for one person")
            if row["assisted"] not in ("yes", "no", "") or any(row[k] not in ("yes", "no") for k in ("completed", "correct", "source_resolves")):
                raise ValueError(f"Line {line} needs yes/no flags")
            if row["confidence"] not in ("", "1", "2", "3", "4", "5"):
                raise ValueError(f"Line {line} needs confidence 1–5 or a blank")
            error = row["error_code"]
            if row["correct"] == "yes":
                if row["completed"] != "yes" or row["source_resolves"] != "yes" or error:
                    raise ValueError(f"Line {line} cannot count as a correct, sourced completion")
            elif error not in ERRORS:
                raise ValueError(f"Line {line} needs a primary error code from the key")
            if error == "timeout" and (seconds != 300 or row["completed"] == "yes"):
                raise ValueError(f"Line {line} timeouts must be unfinished at 300 seconds")
            attempts[tool] = {**row, "seconds": seconds}
    return people


def report(people):
    print(f"Participants with attempts: {len(people)}. Recruitment {'incomplete' if len(people) < 10 else 'target reached'}.")
    if not people:
        print("Zero attempts. Accuracy, time and paired differences are unmeasured.")
        return
    for tool in TOOLS:
        rows = [p[tool] for p in people.values() if tool in p]
        completed = sum(r["completed"] == "yes" for r in rows)
        correct = [r for r in rows if r["correct"] == "yes"]
        helped = sum(r["assisted"] == "yes" for r in rows)
        unknown = sum(r["assisted"] == "" for r in rows)
        independent = sum(r["assisted"] == "no" for r in correct)
        print(f"{tool}: {completed}/{len(rows)} submitted, {len(correct)}/{len(rows)} correct and sourced, "
              f"{independent}/{len(rows)} correct without help, {helped} assisted, {unknown} undisclosed.")
        if correct:
            print(f"  Median correct time: {median(r['seconds'] for r in correct):g} s (n={len(correct)}).")
        failures = Counter(r["error_code"] for r in rows if r["error_code"])
        for code, n in sorted(failures.items()):
            print(f"  {code}: {n}")
    pairs = [p for p in people.values() if len(p) == 2]
    deltas = [p["usual"]["seconds"] - p["rowproof"]["seconds"] for p in pairs
              if all(r["correct"] == "yes" for r in p.values())]
    print(f"Both tasks attempted: {len(pairs)}/{len(people)}. Correct both ways: {len(deltas)}/{len(people)}.")
    if deltas:
        print(f"Median paired difference (usual minus Rowproof): {median(deltas):+g} s (n={len(deltas)}).")
    else:
        print("No correct pairs. No paired time estimate.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, default=TEMPLATE, help="Private copy of user-study.csv")
    args = parser.parse_args()
    try:
        report(read_attempts(args.csv))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
