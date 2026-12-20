"""Derive every label a second way and compare. Standard library only, and shares no code with build_cases.py.

Counts are expanded into one record per event and recounted. Mixes are tried one by one on a grid
instead of using the closed-form limits. Claims are read here by their fixed wording.
"""

import csv
import io
import itertools
import json
import re
import sys
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal, getcontext
from pathlib import Path

getcontext().prec = 40
STEPS = 20  # shares move in steps of 5%, which contains every corner used by the frozen floors


def records(table):
    """One (group, stratum, happened) per unit, or None when the table cannot be counted."""
    rows, seen = list(csv.DictReader(io.StringIO(table))), set()
    units = Counter()
    for r in rows:
        if not (r["events"].isdigit() and r["total"].isdigit()) or (r["group"], r["stratum"]) in seen:
            return None
        e, n = int(r["events"]), int(r["total"])
        if n == 0 or e > n:
            return None
        seen.add((r["group"], r["stratum"]))
        for i in range(n):
            units[r["group"], r["stratum"], i < e] += 1
    groups, strata = {g for g, _ in seen}, {s for _, s in seen}
    return units if len(groups) == 2 and len(seen) == 2 * len(strata) else None


def rate(units, g, keep):
    yes = sum(n for (x, s, hit), n in units.items() if x == g and hit and keep(s))
    return Decimal(yes) / Decimal(sum(n for (x, s, _), n in units.items() if x == g and keep(s)))


def grid(k):
    return (c for c in itertools.product(range(STEPS + 1), repeat=k) if sum(c) == STEPS)


def derive(case):
    units, claim = records(case["table"]), case["claim"]
    if units is None:
        return {"verdict": "abstain"}
    if case["category"] in ("ambiguous", "causal", "unsupported"):
        return {"verdict": "abstain"}  # a judgement about wording: confirmed by reading, not by arithmetic
    groups = list(dict.fromkeys(r["group"] for r in csv.DictReader(io.StringIO(case["table"]))))
    a, b = sorted(groups, key=claim.index)
    strata = sorted({s for _, s, _ in units})
    ra, rb = rate(units, a, lambda s: True), rate(units, b, lambda s: True)
    by = {s: rate(units, a, lambda x, s=s: x == s) - rate(units, b, lambda x, s=s: x == s) for s in strata}
    way = Decimal(1 if "higher" in claim else -1)
    out = {"gap": (ra - rb) * 100, "warning": "none"}
    if "mix" in claim:
        least = int(m[1]) if (m := re.search(r"at least (\d+)% for each", claim)) else 0
        gaps = [sum(Decimal(c) / STEPS * by[s] for c, s in zip(w, strata, strict=True))
                for w in grid(len(strata)) if min(w) * 100 >= least * STEPS]
        holds = (all if "every shared" in claim else any)(g * way > 0 for g in gaps)
        return {**out, "verdict": "supported" if holds else "contradicted", "floor": Decimal(least) / 100,
                "limits_pp": [100 * min(gaps), 100 * max(gaps)]}
    if "in every" in claim:
        return {**out, "verdict": "supported" if all(d * way > 0 for d in by.values()) else "contradicted"}
    holds = (ra - rb) * way > 0
    size = re.search(r"(at least )?(\d+(?:\.\d+)?)(%| percentage points)", claim)
    if holds and size:
        actual = abs(ra - rb) * 100 / (rb if size[3] == "%" else 1)
        stated = Decimal(size[2])
        holds = actual >= stated if size[1] else actual.quantize(stated, ROUND_HALF_UP) == stated
    if not holds:
        return {**out, "verdict": "contradicted"}
    against = [d for d in by.values() if d * (ra - rb) < 0]
    if len(against) == len(by):
        out["warning"] = "complete_reversal"
    elif against:
        out["warning"] = "mixed"
    else:
        others = [sum(by.values()) / len(by)]
        size_of = {s: sum(n for (_, x, _), n in units.items() if x == s) for s in strata}
        others.append(sum(by[s] * size_of[s] for s in strata) / sum(size_of.values()))
        others += [rate(units, a, lambda x, s=s: x != s) - rate(units, b, lambda x, s=s: x != s) for s in strata]
        if any(d * (ra - rb) < 0 for d in others):
            out["warning"] = "mix_sensitive"
    return {**out, "verdict": "supported"}


def agrees(observed, fraction):
    top, _, bottom = fraction.partition("/")
    return abs(observed - Decimal(top) / Decimal(bottom or 1)) < Decimal("1e-20")


def main():
    cases = [json.loads(x) for x in (Path(__file__).parent / "cases.jsonl").read_text("utf-8").splitlines()]
    wrong, arithmetic, bounds = [], 0, 0
    for c in cases:
        mine, want = derive(c), c["expected"]
        arithmetic += c["category"] not in ("ambiguous", "causal", "unsupported")
        same = mine["verdict"] == want["verdict"] and mine.get("warning", "none") == want["warning"]
        if "gap" in mine and want["gap_pp"]:
            same &= agrees(mine["gap"], want["gap_pp"])
        if "limits_pp" in want:
            bounds += 1
            same &= agrees(mine["floor"], want["floor"])
            same &= all(agrees(got, expected) for got, expected in zip(mine["limits_pp"], want["limits_pp"], strict=True))
        if not same:
            wrong.append((c["id"], mine, want))
    for w in wrong:
        print("DIFFERS", *w)
    print(f"{arithmetic} labels derived again from expanded records including {bounds} floor and range checks, {len(wrong)} differ. "
          f"{len(cases) - arithmetic} wording labels need a human reader.")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
