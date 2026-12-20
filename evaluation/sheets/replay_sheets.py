"""Replay by question AND prompt. If the reader changed, report a separate regression."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from rowproof.config import Settings

if __package__:
    from .collect_sheets import PROMPTS, collect, fingerprint
    from .score_sheets import HERE, groups, read, require, verify
else:
    from collect_sheets import PROMPTS, collect, fingerprint
    from score_sheets import HERE, groups, read, require, verify


def replay(raw):
    verify(raw)
    require(raw["mode"] == "live", "Need a live ledger to replay")
    tasks = read(HERE / "tasks.json")
    questions = {t["question"]: t["id"] for t in tasks}
    arms = {v: k for k, v in PROMPTS.items()}
    require(len(questions) == len(tasks) and len(arms) == 3, "Ambiguous key")
    replies = {(r["id"], r["arm"]): r["wire"] for r in raw["records"] if r["wire"]["sent"]}
    used = set()

    def playback(request):
        system, payload = json.loads(request.content)["messages"]
        key = (questions[json.loads(payload["content"])["question"]], arms[system["content"]])
        require(key in replies and key not in used, "No unique reply for this request")
        used.add(key)
        wire = replies[key]
        if wire["status"] == "timeout":
            raise httpx.ReadTimeout("Recorded timeout")
        if wire.get("http") != 200:
            if "http" not in wire:
                raise httpx.ConnectError("Recorded connection failure")
            return httpx.Response(wire["http"])
        return httpx.Response(200, json={
            "model": wire.get("returned"), "usage": wire.get("usage"),
            "choices": [{"message": {"content": wire.get("content")}, "finish_reason": wire.get("finish")}],
        })

    with TemporaryDirectory() as tmp:
        local = collect(tasks, Settings(api_key="in-memory-only"), Path(tmp) / "mock.json", 72, playback)
    require(len(used) == local["budget"]["sent"] and not local["budget"]["blocked"], "Unreplayable request")
    changes = []
    for a, b in zip(raw["records"], local["records"], strict=True):
        require((a["id"], a["arm"]) == (b["id"], b["arm"]), "Order mismatch")
        require(b["status"] != "error", "Replay error")
        if any(a.get(k) != b.get(k) for k in ("status", "answer", "choice")):
            require(a["arm"] in ("fixed", "auto"), "External control changed")
            changes.append({"id": a["id"], "arm": a["arm"], "choice": b["choice"],
                            "action": b["answer"], "used_reply": b["wire"]["sent"]})
    if fingerprint() == read(HERE / "manifest.json")["files"]:
        require(not changes and used == replies.keys(), "Frozen replay differs")
    return {"mode": "offline_regression", "replayed": len(local["records"]), "recorded_replies": len(used),
            "live_calls": 0, "changes": changes}


def regression(raw, replayed):
    """Grade only the differences against the same keys. No fresh cost or timing observations."""
    from copy import deepcopy

    from_oracle = verify(raw)
    # Preserve the original ledger. A revised observation cannot take credit for an unused call.
    observations = deepcopy(from_oracle["observations"])
    if __package__:
        from .oracle import grade
    else:
        from oracle import grade
    tasks, keys, pairs = groups()
    by_id = {t["id"]: t for t in tasks}
    for change in replayed["changes"]:
        i = change["id"]
        row = observations[change["arm"]][i]
        row["grade"] = grade(by_id[i], keys[i], change["action"])
        row["wire"]["sent"] = change["used_reply"]
    results = {}
    for arm in ("fixed", "auto"):
        rows = observations[arm]
        correct = {i for i, row in rows.items() if row["grade"]["correct"]}
        results[arm] = {
            "completed": sorted(i for i in correct if "mapping" in keys[i]),
            "pairs": [p for p in pairs if set(p) <= correct],
            "correct_stops": sorted(i for i in correct if keys[i].get("stop")),
            "unsupported": [i for i, row in rows.items() if row["grade"]["unsupported"]],
            "used_replies": sum(r["wire"]["sent"] for r in rows.values()),
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = read(HERE / "observations.json")
    result = replay(original)
    result["results"] = regression(original, result)
    output = HERE / "regression.json"
    if args.write:
        output.write_text(json.dumps(result, indent=2) + "\n")
    require(result == read(output), "Replayed observations changed")
    print("No network or live model calls.", result["replayed"], "decisions.", result["results"])
