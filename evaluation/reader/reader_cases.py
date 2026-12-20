"""Verify the frozen key with the standard library. No product imports."""

from __future__ import annotations

import csv
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def schemas() -> dict:
    return {name: json.loads((ROOT / "data" / name / "manifest.json").read_text())
            for name in ("airlines", "carriers", "admissions", "campaign")}


def load() -> list[dict]:
    manifest = json.loads((HERE / "manifest.json").read_text())
    for name, checksum in manifest["sha256"].items():
        if digest(ROOT / name) != checksum:
            raise ValueError(f"The frozen file changed: {name}")
    cases = json.loads((HERE / "prompts.json").read_text())
    if len(cases) != 12 or len({x["id"] for x in cases}) != len(cases):
        raise ValueError("Missing or duplicate inputs")
    return cases


def verify(case: dict) -> Fraction | None:
    key, source = case["expected"], case["dataset"]
    if key.get("action") == "withhold":
        return None
    schema = schemas()[source]
    group, level = schema["group"]["column"], schema["stratum"]["column"]
    event, other = {"airlines": ("delayed", "on_time"), "admissions": ("admitted", "rejected"),
                    "campaign": ("converted", "not_converted"), "carriers": ("late", "on_time")}[source]
    with (ROOT / "data" / source / "data.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if r[level] != key.get("omit")]

    def rate(g, s=None):
        selected = [r for r in rows if r[group] == g and (s is None or r[level] == s)]
        hits = sum(int(r[event]) for r in selected)
        return Fraction(hits, hits + sum(int(r[other]) for r in selected))

    a, b = key["group_a"], key["group_b"]
    observed = rate(a) - rate(b)
    directed = 1 if key["operator"] == "gt" else -1
    gaps = [(rate(a, s) - rate(b, s)) * directed for s in sorted({r[level] for r in rows})]
    if key["scope"] == "overall":
        value = observed * directed
        holds = value > 0
        if key.get("magnitude"):
            if key["magnitude"]["kind"] != "percentage_points" or key["magnitude"]["comparator"] != "at_least":
                raise ValueError("Unexpected size test")
            holds = holds and value * 100 >= int(key["magnitude"]["value"])
    elif key["scope"] == "every_stratum":
        holds = min(gaps) > 0
    else:
        floor = Fraction(key["floor"])
        free = 1 - len(gaps) * floor
        # Enumerate all vertices of this constrained set of shared weights.
        limits = [sum(g * (floor + (free if i == j else 0)) for i, g in enumerate(gaps)) for j in range(len(gaps))]
        holds = (max(limits) if key["scope"] == "exists_shared" else min(limits)) > 0
    if ("supported" if holds else "contradicted") != key["verdict"]:
        raise ValueError(f"Incorrect expected verdict: {case['id']}")
    return observed * 100


if __name__ == "__main__":
    for item in load():
        points = verify(item)
        print(item["id"], f"observed gap {points} pp, verdict checked" if points is not None else "editorial judgment, external review pending")
