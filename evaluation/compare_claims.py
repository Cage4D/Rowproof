"""Regrade the archived dispatch runs and show where the decisions differ. No provider calls."""

import csv
import json
import sys
from pathlib import Path

from challenge import challenge, rescore

RESULTS = Path(__file__).resolve().parent / "results"


def compare(live, fixed):
    cases, _, _ = challenge()
    if not live["live"] or fixed["live"] or any(d["simulated"] or not d["complete"] for d in (live, fixed)):
        raise ValueError("Expected the completed live and fixed runs")
    if any(live[k] != fixed[k] for k in ("engine_version", "reader_sha256", "verdicts_sha256")):
        raise ValueError("The fixed and live runs used different checking rules")
    for report in (live, fixed):
        coverage = rescore(report, cases)["coverage"]
        if any(c["unattempted"] for c in coverage.values()):
            raise ValueError("Missing case in a comparison arm")

    records = {**live["outcomes"], **fixed["outcomes"]}
    for i, case in enumerate(cases):
        key = case["expected"]["verdict"]
        row = {"case": case["id"], "category": case["category"], "expected": key}
        for arm, answers in records.items():
            answer = answers[i]
            row[arm] = answer["got"]["verdict"] or "no usable answer"
            row[arm + "_correct"] = answer["score"]["all_right"]
            row[arm + "_wrong_acceptance"] = answer["score"]["unsupported_acceptance"]
        yield row


def saved():
    return list(compare(*(json.loads((RESULTS / f"challenge-{mode}.json").read_text())
                          for mode in ("live", "offline"))))


if __name__ == "__main__":
    rows = saved()
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
