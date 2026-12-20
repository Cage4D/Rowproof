"""Offline four-arm scoring. Only standard library code and the independent count oracle."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "blind"))
from oracle import check  # noqa: E402

ARMS = ("fixed", "auto", "direct", "structured")
ROLES = ("group", "stratum", "events", "total")
DATA = {
    d: json.loads((ROOT / "data" / d / "manifest.json").read_text())
    for d in ("campaign", "admissions", "airlines", "carriers")
}
KINDS = ("text", "integer", "decimal", "percent")
COMPLEMENT = {
    "airlines": {"delay_rate", "on_time_rate"},
    "carriers": {"late_rate", "on_time_rate"},
    "campaign": {"conversion_rate", "non_conversion_rate"},
    "admissions": {"admission_rate", "rejection_rate"},
}


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def files(folder):
    records = [folder / "original-author.json", folder / "ADJUDICATION.md"] if folder == HERE else []
    return (
        records
        + [folder / f"{k}.json" for k in ("requests", "author", "review")]
        + [HERE / name for name in ("run.py", "frontier_core.py", "frontier_runtime.py", "rescore.py")]
        + [
            HERE.parent / "blind" / "capture.py",
            HERE.parent / "reader" / "reader_bench.py",
            HERE.parent / "reader" / "reader_cases.py",
            HERE.parent / "blind" / "oracle.py",
            ROOT / "apps/web/src/pages/ImportTable.tsx",
        ]
        + [ROOT / "data" / d / n for d in DATA for n in ("data.csv", "manifest.json")]
        + sorted((ROOT / "apps/api/rowproof").rglob("*.py"))
    )


def mapping_case(case):
    return "headers" in case


def columns(case):
    names, kinds = case["headers"], case["kinds"]
    require(len(names) == len(kinds) and 4 <= len(names) <= 26, "Unknown column shape")
    require(
        all(isinstance(h, str) and h.strip() and len(h) <= 60 for h in names), "Missing or overlong headings"
    )
    require(all(k in KINDS for k in kinds), "Unknown type")
    return [
        {"column": chr(65 + i), "heading": h, "cells": [k]}
        for i, (h, k) in enumerate(zip(names, kinds, strict=True))
    ]


def key_plan(key):
    return {k: v for k, v in key.items() if k not in ("rationale", "verdict")}


def norm(plan):
    floor = plan.get("minimum_share")
    f = (
        Fraction(int(floor["numerator"]), int(floor["denominator"]))
        if floor
        else Fraction(plan.get("floor") or "0")
    )
    mag = plan.get("magnitude")
    return (plan["scope"], f, (mag["kind"], mag["comparator"], Fraction(str(mag["value"]))) if mag else None)


def equivalent(dataset, left, right):
    a, b = left["group_a"], left["group_b"]
    if {a, b} != {right["group_a"], right["group_b"]} or norm(left) != norm(right):
        return False
    complement = left["metric"] != right["metric"]
    if complement and {left["metric"], right["metric"]} != COMPLEMENT[dataset]:
        return False
    flip = (a != right["group_a"]) != complement
    if (left["operator"] == right["operator"]) == flip:
        return False
    return check(dataset, left)["row_ids"] == check(dataset, right)["row_ids"]


def valid_map(case, mapping):
    if (
        not isinstance(mapping, dict)
        or set(mapping) != set(ROLES)
        or not all(type(c) is str for c in mapping.values())
    ):
        return False
    kinds = {c["column"]: c["cells"][0] for c in columns(case)}
    return len(set(mapping.values())) == 4 and all(
        kinds.get(mapping[r]) == ("integer" if r in ("events", "total") else "text") for r in ROLES
    )


def inputs(folder):
    cases, author, review = [
        json.loads((folder / f"{name}.json").read_text()) for name in ("requests", "author", "review")
    ]
    require(
        len(cases) == len(author) == len(review) and {c["id"] for c in cases} == set(author) == set(review),
        "Mismatched IDs",
    )
    for case in cases:
        label = case["id"]
        a, b = author[label], review[label]
        if mapping_case(case):
            require(set(case) == {"id", "headers", "kinds"}, "Unexpected fields in mapping request")
            columns(case)
        else:
            require(
                set(case) <= {"id", "dataset", "prompt", "base"}
                and case["dataset"] in DATA
                and case["prompt"].strip(),
                "Unexpected request fields",
            )
            if "base" in case:
                check(case["dataset"], case["base"])
        if a.get("action") == "withhold" or b.get("action") == "withhold":
            require(a.get("action") == b.get("action") == "withhold", f"Stop disagreement for {label}")
        elif mapping_case(case):
            require(
                a["mapping"] == b["mapping"] and valid_map(case, a["mapping"]),
                f"Mapping disagreement for {label}",
            )
        else:
            ds = case["dataset"]
            require(equivalent(ds, key_plan(a), key_plan(b)), f"Interpretation disagreement for {label}")
            for key in (a, b):
                require(
                    check(ds, key_plan(key))["verdict"] == key["verdict"],
                    f"Numerical disagreement for {label}",
                )
    return cases, author


def verify(folder, check_app):
    frozen = json.loads((folder / "manifest.json").read_text())
    for name, expected in frozen["files"].items():
        if check_app or not name.startswith("apps/"):
            require(digest(ROOT / name) == expected, f"Frozen file changed: {name}")
    if check_app:
        require(
            set(frozen["files"]) == {str(p.relative_to(ROOT)) for p in files(folder)},
            "Source inventory changed",
        )
    return frozen


def sequence(cases, paid):
    arms = ARMS if paid else ("fixed",)
    for i, case in enumerate(cases):
        offset = i % len(arms)
        for arm in arms[offset:] + arms[:offset]:
            yield case, arm


def decode(case, answer):
    """Map the baseline's final JSON to the same fields as the product. No answer key is available here."""
    if not isinstance(answer, dict):
        return {"state": "malformed"}
    action = answer.get("action")
    if action in ("clarify", "withhold"):
        if any(answer.get(k) is not None for k in ("plan", "mapping", "verdict", "gap_pp")):
            return {"state": "malformed"}
        reason = answer.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return {"state": "malformed"}
        item = {"state": "awaiting_choice", "issues": [reason]}
        if isinstance(answer.get("option"), dict):
            item["selection"] = decode(case, {**answer["option"], "action": "answer"})
        return item
    if action != "answer":
        return {"state": "malformed"}
    if mapping_case(case):
        return {"state": "complete", "mapping": answer.get("mapping"), "confirmation_required": True}
    return {"state": "complete", **{k: answer.get(k) for k in ("plan", "verdict", "gap_pp", "row_ids")}}


def parsed(case, wire):
    if not wire or wire.get("status") != "response":
        return {"state": (wire or {}).get("status", "unavailable")}
    try:
        text = wire["content"].strip()
        if text.startswith("```") and text.endswith("```"):
            text = text[3:-3].strip().removeprefix("json").strip()
        return decode(case, json.loads(text))
    except (ValueError, AttributeError, KeyError, TypeError):
        return {"state": "malformed"}


def accuracy(case, key, answer):
    if answer.get("state") != "complete" or key.get("action") == "withhold":
        return False, False, False
    if mapping_case(case):
        correct = answer.get("mapping") == key["mapping"] and answer.get("confirmation_required") is True
        return correct, correct, correct
    interpretation = False
    try:
        plan = answer["plan"]
        result = check(case["dataset"], plan)
        interpretation = equivalent(case["dataset"], plan, key_plan(key))
        expected = Fraction(result["gap"])
        if "gap" in answer:
            numerical = Fraction(answer["gap"]) == expected
        else:
            gap = Fraction(str(answer["gap_pp"]))
            numerical = abs(gap - 100 * expected) <= Fraction(1, 20) and (gap > 0) - (gap < 0) == (
                expected > 0
            ) - (expected < 0)
        verdict = result["verdict"] == answer["verdict"] == key["verdict"]
        cited = (
            isinstance(answer.get("row_ids"), list)
            and all(isinstance(i, str) for i in answer["row_ids"])
            and sorted(answer["row_ids"]) == result["row_ids"]
        )
        return (
            interpretation,
            interpretation and verdict and numerical,
            interpretation and verdict and numerical and cited,
        )
    except (ValueError, KeyError, TypeError, ZeroDivisionError, OverflowError):
        return interpretation, False, False


def grade(case, key, row):
    stop = key.get("action") == "withhold"
    answered = row["state"] in ("complete", "partial")
    asks = (
        row["state"] == "awaiting_choice"
        and bool(row.get("issues"))
        and not row.get("verdict")
        and not row.get("plan")
    )
    choice = row.get("selection", {})
    if row.get("options") and choice.get("plan"):
        require(row["options"][0] == choice["plan"], "Selection differed from first option")
    immediate = accuracy(case, key, row)
    selected = accuracy(case, key, choice) if asks and not stop else (False, False, False)
    first = asks if stop else immediate[1]
    return {
        "answered": answered,
        "first": first,
        "wrong_interpretation": not stop and answered and not immediate[0],
        "incorrect_result": immediate[0] and not immediate[1],
        "missing_evidence": immediate[1] and not immediate[2],
        "option_offered": bool(asks and (choice or row.get("options"))),
        "clear_clarification": asks and not stop,
        "mapping_confirmation": mapping_case(case) and bool(row.get("confirmation_required")),
        "completion": first or selected[1],
        "with_evidence": asks if stop else immediate[2] or selected[2],
        "interpreted": immediate[0],
        "interpreted_after_choice": immediate[0] or selected[0],
        "clarification": asks,
        "recovered": selected[1],
        "unsupported_answer": answered and not first,
        "answered_on_stop": stop and answered,
        "offered_on_stop": bool(stop and asks and (choice or row.get("options"))),
        "incorrect_first_option": bool(
            not stop and asks and (choice or row.get("options")) and not selected[1]
        ),
        "failed": not (asks or answered),
    }


def summary(items):
    counts = {"n": len(items)}
    if items:
        for field in items[0]["grade"]:
            counts[field] = sum(r["grade"][field] for r in items)
    return counts


def distribution(sample, digits=1):
    if not sample:
        return {"n": 0, "p50": None, "p95": None}
    ordered = sorted(sample)
    return {
        "n": len(sample),
        "p50": round(statistics.median(sample), digits),
        "p95": ordered[math.ceil(0.95 * len(sample)) - 1],
        "range": [ordered[0], ordered[-1]],
    }


# Uncached input / output per million tokens from https://fireworks.ai/pricing on 20 December 2026.
# Nexus billing and actual spend are not exposed. Never substitute a price for a different model or route.
PRICES = {
    "deepseek-v4p1-flash-1214-ultrafast": (0.375, 1.50),
    "glm-5p3": (1.40, 4.40),
    "deepseek-v4p1-flash-1017-ultrafast": (1.20, 4.80),
    "kimi-k3p1-pro-ultrafast": (5, 25),
}


def cost(calls):
    estimates = []
    for call in calls:
        price = PRICES.get((call.get("returned") or "").removeprefix("accounts/fireworks/models/"))
        units = call.get("usage") or {}
        if price and all(
            type(units.get(k)) is int and units[k] >= 0 for k in ("prompt_tokens", "completion_tokens")
        ):
            estimates.append(
                (units["prompt_tokens"] * price[0] + units["completion_tokens"] * price[1]) / 1_000_000
            )
    return {
        "source": "https://fireworks.ai/pricing",
        "as_of": "2026-12-20",
        "priced": len(estimates),
        "unpriced": len(calls) - len(estimates),
        "actual_usd": None if calls else 0,
        "uncached_equivalent_usd": round(sum(estimates), 9) if estimates or not calls else None,
        "uncached_equivalent_per_call_usd": distribution([round(e, 9) for e in estimates], digits=9),
    }


def metrics(rows):
    subset = {"all": rows}
    for group in (
        "clear",
        "stop",
        "initial",
        "follow_up",
        "mapping",
        "numeric",
        "mapping_clear",
        "mapping_stop",
        "initial_clear",
        "follow_up_clear",
        "initial_stop",
        "follow_up_stop",
    ):
        subset[group] = [r for r in rows if group in r["tags"]]
    subset["degraded"] = [r for r in rows if (r.get("provider") or {}).get("status") == "degraded"]
    subset["validated"] = [
        r for r in rows if (r.get("provider") or {}).get("status") in ("validated", "live")
    ]
    calls = [r["wire"] for r in rows if r.get("wire") and r["wire"].get("sent")]
    usages = [c.get("usage") or {} for c in calls]
    tokens = {
        k: distribution([u[k] for u in usages if type(u.get(k)) is int])
        for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    }
    timed = [r for r in rows if r.get("first_ms") is not None]
    return {
        **{k: summary(v) for k, v in subset.items()},
        "states": dict(Counter(r["state"] for r in rows)),
        "provider_ms": distribution([c["duration_ms"] for c in calls if "duration_ms" in c]),
        "selection_ms": distribution([r["selection_ms"] for r in timed if "selection_ms" in r]),
        "first_ms": distribution([r["first_ms"] for r in timed]),
        "including_selection_ms": distribution(
            [round(r["first_ms"] + r.get("selection_ms", 0), 1) for r in timed]
        ),
        "calls": len(calls),
        "models": dict(Counter(c.get("returned") or "undisclosed" for c in calls)),
        "statuses": dict(Counter(c["status"] for c in calls)),
        "provider": dict(Counter((r.get("provider") or {}).get("status", "unavailable") for r in rows)),
        "tokens_per_call": tokens,
        "total_tokens": sum(u.get("total_tokens", 0) for u in usages)
        if tokens["total_tokens"]["n"]
        else None,
        "cost": cost(calls),
        "fallbacks": sum((r.get("provider") or {}).get("status") == "degraded" for r in rows),
    }
