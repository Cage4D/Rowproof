"""Check the dispatch key independently with CSV parsing, Decimal arithmetic and 101 discrete mixes."""

import csv
import io
import json
import re
from decimal import Decimal as D
from pathlib import Path

from author import generate

CASES = Path(__file__).with_name("cases.jsonl")


def verify(case):
    key, claim = case["expected"], case["claim"]
    rows = list(csv.DictReader(io.StringIO(case["table"])))
    groups = sorted({r["group"] for r in rows})
    levels = sorted({r["stratum"] for r in rows})
    pairs = {(r["group"], r["stratum"]) for r in rows}
    if len(rows) != len(pairs) or len(pairs) != len(groups) * len(levels) or any(int(r["total"]) == 0 for r in rows):
        assert key["verdict"] == "abstain" and not key["copy_eligible"]
        return "invalid"
    if key["verdict"] == "abstain":
        return "wording"
    groups.sort(key=claim.index)
    for c in key["citations"]:
        direct = [i for i, r in enumerate(rows, 2) if r["group"] == c["group"]]
        assert direct == c["lines"]
        assert all(c[field] == sum(int(rows[line - 2][field]) for line in direct) for field in ("events", "total"))

    def rate(group, level=None):
        subset = [row for row in rows if row["group"] == group and (not level or row["stratum"] == level)]
        return sum(D(r["events"]) for r in subset) / sum(D(r["total"]) for r in subset)
    a, b = groups
    delta = (rate(a) - rate(b)) * 100
    num, _, den = key["gap_pp"].partition("/")
    assert abs(delta * D(den or "1") - D(num)) < D("1e-20")
    direction = 1 if "higher" in claim else -1
    gaps = [(rate(a, level) - rate(b, level)) * 100 for level in levels]
    supports = delta * direction > 0
    warning = "none"
    if "shared" in claim:
        floor = int(re.search(r"(\d+)% for each", claim)[1])
        options = [(gaps[0] * weight + gaps[1] * (100 - weight)) / 100 for weight in range(floor, 101 - floor)]
        supports = (all if "every shared" in claim else any)(g * direction > 0 for g in options)
    elif "in every" in claim:
        supports = all(g * direction > 0 for g in gaps)
    elif m := re.search(r"(\d+)(%| percentage points)", claim):
        supports = supports and abs(delta) == D(m[1]) * (rate(b) if m[2] == "%" else 1)
    elif supports:
        opposite = sum(g * delta < 0 for g in gaps)
        warning = "complete_reversal" if opposite == len(gaps) else "mixed" if opposite else "none"
    assert key["verdict"] == ("supported" if supports else "contradicted")
    assert key["warning"] == warning
    return "numeric"


if __name__ == "__main__":
    frozen = [json.loads(row) for row in CASES.read_text().splitlines()]
    assert frozen == list(generate())
    results = [verify(case) for case in frozen]
    assert [results.count(k) for k in ("numeric", "invalid", "wording")] == [10, 3, 5]
    print("10 numeric keys and 3 invalid tables independently checked. Five wording judgments need an external reader.")
