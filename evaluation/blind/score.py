"""Re-grade recorded observations with Python's standard library, without product code."""

from __future__ import annotations

import hashlib
import json
import statistics
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

from oracle import check

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMPLEMENTS = {"delay_rate": "on_time_rate", "late_rate": "on_time_rate", "admission_rate": "rejection_rate"}


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fields(record):
    clean = {k: v for k, v in record.items() if k != "rationale"}
    if clean.get("scope") in ("every_shared", "exists_shared"):
        clean.setdefault("floor", "0/1")
    return clean


def cases():
    manifest = load(HERE / "manifest.json")
    for name, expected in manifest["sha256"].items():
        # Engine versions are recorded at collection. Scoring does not depend on the current engine.
        if not name.startswith("apps/") and digest(ROOT / name) != expected:
            raise ValueError(f"Frozen file mismatch: {name}")
    inputs = load(HERE / "requests.json")
    a, b = load(HERE / "author.json"), load(HERE / "review.json")
    if len(inputs) != 24 or {c["id"] for c in inputs} != set(a) or set(a) != set(b) or len(a) != 24:
        raise ValueError("Expected 24 unique requests with paired judgments")
    for case in inputs:
        key = case["id"]
        expected = fields(a[key])
        if expected != fields(b[key]):
            raise ValueError("Disagreement for " + key)
        if "action" not in expected:
            result = check(case["dataset"], {k: v for k, v in expected.items() if k != "verdict"})
            if result["verdict"] != expected["verdict"]:
                raise ValueError("Numerical disagreement for " + key)
            case["calculation"] = result
        case["expected"] = expected
    return inputs


def correct(case, row):
    plan = row.get("plan")
    key = case["expected"]
    if row.get("state") != "complete" or not plan or "action" in key:
        return False
    if case["dataset"] != plan["dataset_id"] or key["scope"] != plan["scope"] or key["verdict"] != row["verdict"]:
        return False
    if {plan["group_a"], plan["group_b"]} != {key["group_a"], key["group_b"]}:
        return False
    complement = plan["metric"] == COMPLEMENTS.get(key["metric"])
    if key["metric"] != plan["metric"] and not complement:
        return False
    reversed_sign = complement != (plan["group_a"] != key["group_a"])
    direction = {"lt": "gt", "gt": "lt"}[key["operator"]] if reversed_sign else key["operator"]
    if plan["operator"] != direction or plan.get("magnitude") != key.get("magnitude"):
        return False
    schema = load(ROOT / "data" / case["dataset"] / "manifest.json")
    if plan["dimension"] != schema["group"]["column"] or plan["stratify_by"] != schema["stratum"]["column"]:
        return False
    floor = plan.get("minimum_share")
    if floor and "floor" not in key:
        return False
    actual_floor = Fraction(int(floor["numerator"]), int(floor["denominator"])) if floor else Fraction(0)
    if actual_floor != Fraction(key.get("floor", "0")):
        return False
    needed = {s["value"] for s in schema["stratum"]["categories"]}
    filters = plan.get("filters", [])
    if len(filters) > 1 or (filters and (filters[0]["column"] != plan["stratify_by"] or filters[0]["op"] != "in")):
        return False
    if (set(filters[0]["values"]) if filters else needed) != needed - {key.get("omit")}:
        return False
    expected = case["calculation"]
    return (Fraction(row["gap"]) == Fraction(expected["gap"]) * (-1 if reversed_sign else 1)
            and sorted(row["row_ids"]) == sorted(expected["row_ids"]))


def grade(case, row):
    stop = "action" in case["expected"]
    asked = row["state"] == "awaiting_choice" and bool(row["issues"]) and not row["plan"] and not row["verdict"]
    first = asked if stop else correct(case, row)
    choice = row.get("selection", {})
    offered = bool(row.get("options"))
    if offered and choice.get("plan") and choice["plan"] != row["options"][0]:
        raise ValueError("Selection was not the first offer")
    recovered = bool(not stop and asked and offered and correct(case, choice))
    return {"first": first, "after_first_option": first or recovered,
            "wrong_automatic": not first and row["state"] in ("complete", "partial"),
            "unhelpful_first": bool(not stop and asked and offered and not recovered),
            "options_on_stop": bool(stop and asked and offered)}


def summary(rows, keys):
    out = {}
    for task in ("clear", "initial", "follow_up", "stop"):
        selected = [row for row in rows if keys[row["id"]] == task or task == "clear" and keys[row["id"]] != "stop"]
        out[task] = {"n": len(selected), **{k: sum(row["grade"][k] for row in selected)
                                         for k in ("first", "after_first_option", "wrong_automatic", "unhelpful_first", "options_on_stop")}}
    times = sorted(r["first_ms"] for r in rows if "first_ms" in r)
    trace = [t for r in rows for t in r.get("trace", [])]
    tokens = [t["usage"]["total_tokens"] for t in trace if (t["usage"] or {}).get("total_tokens") is not None]
    out.update(n=len(rows), timed=len(times), median_ms=round(statistics.median(times), 1) if times else None,
               range_ms=[min(times), max(times)] if times else None, calls=sum(r["calls"] for r in rows),
               failures=sum(r["state"] not in ("complete", "awaiting_choice") for r in rows),
               fallbacks=sum(r.get("provider", {}).get("status") == "degraded" for r in rows),
               calls_with_usage=len(tokens), reported_tokens=sum(tokens) if tokens else None,
               responses=dict(Counter(t["status"] for t in trace)),
               models=dict(Counter(t["returned"] or "undisclosed" for t in trace)))
    return out


def rescore(report):
    if report["manifest"] != digest(HERE / "manifest.json"):
        raise ValueError("Unexpected manifest")
    questions = cases()
    size = sum(r["arm"] == "auto" for r in report["records"])
    paired = questions[:size]
    keys = {c["id"]: "stop" if "action" in c["expected"] else "follow_up" if "base" in c else "initial" for c in questions}
    expected = [(c["id"], arm) for i, c in enumerate(questions)
                for arm in (("fixed", "auto") if i % 2 == 0 else ("auto", "fixed")) if i < size or arm == "fixed"]
    if expected != [(r["id"], r["arm"]) for r in report["records"]]:
        raise ValueError("Missing, reordered or duplicate observations")
    if report["mode"] not in ("live", "fixed", "simulation") or (report["mode"] == "fixed") != (size == 0):
        raise ValueError("Missing arm")
    if sum(r["calls"] for r in report["records"]) != report["sent"] or not 0 <= report["sent"] <= report["limit"] <= 48:
        raise ValueError("Inconsistent call accounting")
    arms = {}
    for name, inputs in [("fixed", questions), ("auto", paired)]:
        rows = [r for r in report["records"] if r["arm"] == name]
        for case, row in zip(inputs, rows, strict=True):
            if not 0 <= row["calls"] <= (2 if name == "auto" else 0) or row["calls"] != len(row.get("trace", [])):
                raise ValueError("Incomplete per-case attempt log")
            row["grade"] = grade(case, row)
        arms[name] = rows
    changes = {}
    for key in ("first", "after_first_option"):
        deltas = {a["id"]: int(b["grade"][key]) - int(a["grade"][key])
                  for a, b in zip(arms["fixed"][:size], arms["auto"], strict=True)}
        changes[key] = {group: [k for k, v in deltas.items() if v == n] for group, n in (("wins", 1), ("losses", -1), ("ties", 0))}
    return {"fixed_all": summary(arms["fixed"], keys), "fixed_paired": summary(arms["fixed"][:size], keys),
            "auto": summary(arms["auto"], keys), "paired": size, "not_run_live": 24 - size if report["mode"] == "live" else 24,
            "nexus_changes": changes}


if __name__ == "__main__":
    print(json.dumps(rescore(load(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "observations.json")), indent=2))
