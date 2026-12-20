"""Recalculate the scores without the application, third-party packages or credentials."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

if __package__:
    from .oracle import grade, reference
else:
    from oracle import grade, reference

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARMS = ("fixed", "auto", "direct", "structured")
# Uncached equivalents per million, from https://fireworks.ai/pricing on 20 Dec 2026.
PRICES = {
    "deepseek-v4p1-flash-1214-ultrafast": (0.375, 1.50),
    "deepseek-v4p1-flash-1017-ultrafast": (1.20, 4.80),
    "glm-5p3": (1.40, 4.40),
    "kimi-k3p1-pro-ultrafast": (5, 25),
}


def require(predicate, message):
    if not predicate:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def groups():
    tasks = read(HERE / "tasks.json")
    keys, second = (read(HERE / name) for name in ("author.json", "review.json"))
    ids = {t["id"] for t in tasks}
    require(len(tasks) == len(ids) == 24 and ids == keys.keys() == second.keys(), "Incomplete labels")
    sheets = defaultdict(list)
    for task in tasks:
        i = task["id"]
        for k in (keys, second):
            grade(task, k[i], {})
        require(keys[i].get("mapping") == second[i].get("mapping"), "Disagreeing labels")
        if "mapping" in keys[i]:
            reference(task, keys[i]["mapping"])
            sheets[task["csv"]].append(i)
    pairs = [ids for ids in sheets.values() if len(ids) == 2]
    require(sorted(map(len, sheets.values())) == [1]*6 + [2]*6, "Expected six pairs, six controls, six stops")
    require(all(keys[a]["mapping"] != keys[b]["mapping"] for a, b in pairs), "Unchanged pair")
    return tasks, keys, pairs


def check_ledger(raw, tasks):
    require(raw["mode"] in ("fixed", "live"), "Never score simulations as evidence")
    live = raw["mode"] == "live"
    arms = ARMS if live else ARMS[:1]
    expected = [(t["id"], a) for i, t in enumerate(tasks) for a in (arms[i % len(arms):] + arms[:i % len(arms)])]
    records = raw["records"]
    require([(r["id"], r["arm"]) for r in records] == expected, "Wrong order, missing or duplicated result")
    budget = raw["budget"]
    sent = 0
    for r in records:
        require(isinstance(r["ms"], (float, int)) and math.isfinite(r["ms"]) and r["ms"] >= 0, "Invalid time")
        wire = r["wire"]
        if wire["sent"]:
            sent += 1
            require(r["arm"] != "fixed" and wire["index"] == sent and wire["requested"] == "auto", "Bad request")
        else:
            require(r["arm"] in ("fixed", "auto") or r["answer"]["action"] == "failed", "Missing request")
        reply = r["answer"]
        if reply["action"] == "answer":
            require(reply["mapping"] == r["choice"], "Reported answer changed the proposal")
        elif reply["action"] == "clarify":
            require(reply["reason"] in ("group", "stratum", "events", "total", "unavailable")
                    and r["status"] in ("rules", "validated") and not all(r["choice"].values()), "Unsubstantiated stop")
        else:
            require(reply["action"] == "failed" and reply["reason"], "Unknown decision")
        if reply["action"] != "failed":
            require(r["status"] == ("validated" if wire["sent"] else "rules"), "Unusable reply counted")
    require(sent == budget["sent"] <= budget["limit"] == (72 if live else 0) and not budget["blocked"], "Budget mismatch")
    return arms


def cost(calls):
    estimates, tokens = [], 0
    for c in calls:
        price = PRICES.get((c.get("returned") or "").removeprefix("accounts/fireworks/models/"))
        u = c.get("usage") or {}
        tokens += u.get("total_tokens", 0)
        if price and all(type(u.get(k)) is int and u[k] >= 0 for k in ("prompt_tokens", "completion_tokens")):
            estimates.append((u["prompt_tokens"] * price[0] + u["completion_tokens"] * price[1]) / 1e6)
    return {"calls": len(calls), "reported_tokens": tokens, "unpriced": len(calls) - len(estimates),
            "list_usd": round(sum(estimates), 8), "actual_usd": None if calls else 0}


def score(raw):
    tasks, keys, pairs = groups()
    arms = check_ledger(raw, tasks)
    by_id = {t["id"]: t for t in tasks}
    observations = {a: {} for a in arms}
    for row in raw["records"]:
        i = row["id"]
        mark = grade(by_id[i], keys[i], row["answer"])
        observations[row["arm"]][i] = {**row, "grade": mark}
    common = [i for i in keys if "mapping" in keys[i] and all(observations[a][i]["grade"]["correct"] for a in arms)]
    totals = {}
    for arm, rows in observations.items():
        successful = {i for i, r in rows.items() if r["grade"]["correct"]}
        completed = [i for i in successful if "mapping" in keys[i]]
        times = sorted(r["ms"] for r in rows.values())
        totals[arm] = {
            "correct": len(successful), "completed": len(completed), "required_stops": len(successful) - len(completed),
            "mapped": sum("mapping" in keys[i] and r.get("choice") == keys[i]["mapping"] for i, r in rows.items()),
            "pairs": sum(a in successful and b in successful for a, b in pairs),
            "controls": sum(all(i not in p for p in pairs) for i in completed),
            "unneeded_stops": sum("mapping" in keys[i] and r["grade"]["stop"] for i, r in rows.items()),
            "unsupported": [i for i, r in rows.items() if r["grade"]["unsupported"]],
            "failures": [i for i, r in rows.items() if r["answer"]["action"] == "failed"],
            "misses": [i for i in rows if i not in successful],
            "median_ms": round(statistics.median(times), 2), "p95_ms": times[math.ceil(.95*len(times))-1],
            "matched_median_ms": round(statistics.median(rows[i]["ms"] for i in common), 2) if common else None,
            **cost([r["wire"] for r in rows.values() if r["wire"]["sent"]]),
        }
    return {"totals": totals, "pairs": pairs, "matched": common, "observations": observations}


def verify(raw):
    freeze = read(HERE / "manifest.json")
    require(raw["manifest"] == digest(HERE / "manifest.json"), "Different collection protocol")
    for name, sha in {**freeze["files"], **freeze["keys"]}.items():
        # Later releases may change the application. Recollection checks its original version too.
        if name.startswith("evaluation/sheets/"):
            require(digest(ROOT / name) == sha, "Changed input " + name)
    return score(raw)


if __name__ == "__main__":
    report = verify(read(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "observations.json"))
    print(json.dumps({k: v for k, v in report.items() if k != "observations"}, indent=2))
