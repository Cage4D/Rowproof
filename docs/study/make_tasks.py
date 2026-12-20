"""Build the matched study tables and work out the answers without using Rowproof.

    python3 docs/study/make_tasks.py            check the committed files
    python3 docs/study/make_tasks.py --write    write them again
"""

import random
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS = {
    "a": {"seed": 11, "groups": ("Harbour", "Hillside"), "strata": ("Walk-in", "Phone", "Online")},
    "b": {"seed": 27, "groups": ("Larch", "Rowan"), "strata": ("Laptop", "Phone", "Tablet"), "exception": "Phone"},
}
TASKS["c"] = {**TASKS["a"], "seed": 65, "publishable": True}
TASKS["d"] = {**TASKS["b"], "seed": 86, "publishable": True}


def pct(x):
    return f"{float(100 * x):.2f}%"


def build(seed, groups, strata, exception=None, publishable=False):
    """Match the overall gaps while varying which rows contradict the draft."""
    rng = random.Random(seed)
    while True:
        cells = {}
        for s in strata:
            base = rng.randint(30, 88)
            delta = rng.randint(3, 6) * (-1 if publishable or s == exception else 1)
            for g, lift in zip(groups, (0, delta), strict=True):
                total = rng.choice((60, 80, 120, 150, 200, 300, 450, 600))
                cells[g, s] = (round(Fraction(total * (base + lift), 100)), total)
        rate = {g: Fraction(sum(cells[g, s][0] for s in strata), sum(cells[g, s][1] for s in strata)) for g in groups}
        gaps = [Fraction(*cells[groups[0], s]) - Fraction(*cells[groups[1], s]) for s in strata]
        if all(Fraction(2, 100) < abs(x) < Fraction(7, 100) for x in gaps) and Fraction(8, 100) < rate[groups[0]] - rate[groups[1]] < Fraction(10, 100):
            return cells, rate, gaps


def main():
    stale = []
    for name, task in TASKS.items():
        cells, rate, gaps = build(**task)
        one, two = task["groups"]
        lines = ["group,stratum,events,total"] + [f"{g},{s},{cells[g, s][0]},{cells[g, s][1]}" for g in task["groups"] for s in task["strata"]]
        table = "\n".join(lines) + "\n"
        path = HERE / f"task-{name}.csv"
        if "--write" in sys.argv:
            path.write_text(table, "utf-8")
        if not path.is_file() or path.read_text("utf-8") != table:
            stale.append(path.name)
        mean = {g: sum(Fraction(*cells[g, s]) for s in task["strata"]) / len(task["strata"]) for g in task["groups"]}
        print(f"Task {name.upper()}: overall {one} {pct(rate[one])}, {two} {pct(rate[two])}. Gap {float(100 * (rate[one] - rate[two])):+.2f} points")
        print(f"  by row ({one} minus {two}): " + ", ".join(f"{s} {float(100 * x):+.2f}" for s, x in zip(task["strata"], gaps, strict=True)))
        print(f"  same mix, equal weights: {one} {pct(mean[one])}, {two} {pct(mean[two])}")
    if stale:
        print("DIFFERS:", ", ".join(stale))
    return bool(stale)


if __name__ == "__main__":
    sys.exit(main())
