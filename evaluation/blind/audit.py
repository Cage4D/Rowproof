"""Reproduce reader outcomes, failures and timing from the public files with no API key."""

from __future__ import annotations

import json
import math
from collections import defaultdict

from review_scores import review
from score import HERE, cases, load, rescore


def breakdown(report):
    tasks = {q["id"]: q for q in cases()}
    groups = defaultdict(lambda: {"fixed": 0, "auto": 0, "n": 0})
    costs = {"fixed": [], "auto": []}
    misses = defaultdict(list)
    for row in report["records"]:
        task = tasks[row["id"]]
        arm = row["arm"]
        if "first_ms" in row:
            costs[arm].append(row["first_ms"])
        if "action" in task["expected"]:
            continue
        groups[task["dataset"]]["n"] += int(arm == "fixed")
        groups[task["dataset"]][arm] += int(row["grade"]["after_first_option"])
        if not row["grade"]["after_first_option"]:
            misses[arm].append(row["id"])
    return {
        "by_table_clear_requests": dict(groups),
        "missed_clear_requests": dict(misses),
        "first_response_p95_ms": {arm: sorted(rows)[math.ceil(0.95 * len(rows)) - 1] if rows else None
                                  for arm, rows in costs.items()},
    }


def audit():
    results = review()
    recorded = results["observations"]["original"]
    if recorded != load(HERE / "summary.json"):
        raise ValueError("Published comparison does not match the recorded answers")
    report = load(HERE / "observations.json")

    rescore(report)
    if recorded["paired"] != len(cases()) or recorded["not_run_live"]:
        raise ValueError("Incomplete paired experiment")
    for batch in report["batches"]:
        sends = sum(r["calls"] for r in report["records"] if batch["first"] <= r["id"] <= batch["last"])
        if sends != batch["sent"] or sends > batch["limit"]:
            raise ValueError("Inconsistent batch total")
    if sum(b["sent"] for b in report["batches"]) != report["sent"]:
        raise ValueError("Inconsistent provider total")
    for name in ("observations", "regression"):
        if results[name]["original"] != results[name]["corrected"]:
            raise ValueError("Check the impact of the filter correction on " + name)
    transfer = results["transfer-results"]
    return {
        "recorded": {"fixed": recorded["fixed_paired"], "auto": recorded["auto"],
                     "change": recorded["nexus_changes"]["after_first_option"], **breakdown(report)},
        "known_paired_retest": rescore(load(HERE / "revised-results.json")),
        "known_fixed_retest": results["regression"]["original"]["fixed_all"],
        "additional_fixed_requests": transfer,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
